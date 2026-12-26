"""Kontrollerer filene bygget vil skrive, mot docs/datakontrakt.md. Brukes av bygg/bygg_data.py.

To deler:
  Form      hver fil kontrolleres mot formen i kontrakten punkt 2–8 før den gjøres om til byte:
            nøkler i fast rekkefølge, celler, serier, perioder, og at alle enheter har side.
  Innhold   det som aldri skal stå i filene (kontrakten punkt 9), kontrollert på de ferdige bytene:
            alle tekster og nøkler i alle filene hentes ut og sjekkes.

Formkontrollen ser også på tvers av filene: raden en skole har i en tabell eller liste, skal være lik
skolefilen, et tall for en kommune eller et fylke skal ikke stå åpent når det ville latt leseren regne
ut et skjermet skoletall, og hver «x» skal ha en grunn. Der den kan, regner den etter av tallene i filene og av inndataene, ikke av
byggets egne mellomregninger.

Kontrollene endrer ingenting. De gir lister med avvik, og bygget stopper når en liste ikke er tom.
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter

from bygg import data_regler as regler

CELLETEGN = ("s", "u", "g", "x")
NIVAAORD = (None, "over", "som", "under")
BIDRAG_TRINN = ("1-4", "5-7", "8-10")
STATUS_MED_TALL = ("over", "som", "under")
STATUS = STATUS_MED_TALL + ("ikke_beregnet", "privat")
# Kontrollen finner selv hvilke indikatorer som er mobbetall, av id, navn og korttekst, og bruker ikke
# byggets liste. Får indikatoren nytt navn, ser kontrollen etter det samme som bygget skulle ha gjort.
MOBBING_MONSTER, MOBBING_FRA = re.compile(r"mobb", re.IGNORECASE), "2023-24"
SVARPROSENT = "svarprosent"
DELROLLER = ("studieforberedende", "yrkesfag")
TETTHET_ENHET, TETTHET_MIN, TETTHET_MAKS = "elever per lærer", 1, 40      # docs/beslutninger.md punkt 5
# Skolenavn og eiernavn uten noe ord som viser at det er en skole eller organisasjon, stopper bygget, så
# noen må lese navnet. Er det i orden, legges navnet til her.
GODKJENTE_NAVN = frozenset()

_DATO = re.compile(r"\d{4}-\d{2}-\d{2}")
_PERIODE = re.compile(r"\d{4}(?:-\d{2}|\+\d{4})?")
_BIDRAGPERIODE = re.compile(r"\d{4}\+\d{4}")
_POSTNR = re.compile(r"\d{4}")
_NETT = re.compile(r"https?://[^\s\"<>]+")
_VERSJON = re.compile(r"[0-9a-f]{12}")
_JSONTEKST = re.compile(rb'"([^"\\]*(?:\\.[^"\\]*)*)"')
_ENHETSNUMMER = re.compile(r"(?<![\dA-Za-z])(?:\d{9}|U\d{8})(?![\dA-Za-z])")          # ikke versjonen i meta.json (tolv tegn 0–9 og a–f)
_TALLNOKKEL = re.compile(r"[a-zæøå][a-zæøå0-9_.]*\|[^|\s]+")
_RANGORD = re.compile(r"(?:plass|plassnummer|plassering|rangering|rangert|rank|ranking)", re.IGNORECASE)
_STYRETEGN = re.compile(r"[\x00-\x1f\x7f\ufeff]")


def _heltall(x):
    return type(x) is int


def _tall(x):
    return type(x) in (int, float) and math.isfinite(x)


class Formkontroll:
    """Samler avvik fra formen i datakontrakten. bygg er byggeobjektet (nøkler, sider, register)."""

    def __init__(self, bygg):
        self.b = bygg
        self.feil = []
        self.navnefelt = {}           # tekst -> første sted, for navn, eier og gateadresse
        self.nokkel = {nk.id: nk for nk in bygg.nokler}
        self.rekke = {nk.id: nr for nr, nk in enumerate(bygg.nokler)}
        self.sti = ""
        self.teller = Counter()       # hva som er kontrollert, til byggrapporten
        self.vis_fra = {}             # ind -> første periode som vises for skoler og kommuner
        for i, post in bygg.ind.items():
            fra = post.get("visFra")
            if fra is None and any(MOBBING_MONSTER.search(x or "") for x in (i, bygg.katalog[i]["navn"], post.get("kort"))):
                fra = MOBBING_FRA
            if fra is not None:
                self.vis_fra[i] = fra
        self.svar_ind = {i for i, post in bygg.ind.items() if post.get("rolle") == SVARPROSENT}
        self.prosent_ind = {i for i in bygg.ind if bygg.katalog[i]["maaleenhet"] == "prosent"}
        self.median_ind = {i for i, post in bygg.ind.items() if post.get("maal") == "median"}
        # nøkkel -> [nøkkelen for studieforberedende, nøkkelen for yrkesfag] for tall som er samlet for begge.
        self.deler = {}
        for nk in bygg.nokler:
            under = {bygg.ind[i]["rolle"]: f"{i}|{nk.variant}" for i, post in bygg.ind.items()
                     if post.get("til") == nk.ind and post.get("rolle") in DELROLLER}
            for par in ([under.get(x) for x in DELROLLER], [f"{nk.id}.SFB", f"{nk.id}.YRK"]):
                if all(x in self.nokkel for x in par):
                    self.deler[nk.id] = par
        # nøkkel -> (antall spørsmål, [enkeltspørsmålene vi viser]) for tall i Elevundersøkelsen med enkeltspørsmål i oppsettet.
        self.sporsmaal = {}
        for i, post in bygg.ind.items():
            for nk in bygg.nokler if post.get("inngaarI") else ():
                if nk.ind == i:
                    til, antall = post["inngaarI"]
                    self.sporsmaal.setdefault(f"{til}|{nk.variant}", (antall, []))[1].append(nk.id)
        # Andeler i prosent som ikke er mobbetall, vises ikke når nevneren er under 5 personer.
        self.andel_ind = {i for i, post in bygg.ind.items() if bygg.katalog[i]["maaleenhet"] == "prosent"
                          and not any(MOBBING_MONSTER.search(x or "") for x in (i, bygg.katalog[i]["navn"], post.get("kort")))}
        # Fylker som består av én kommune, følger kommunens regel for eldre mobbetall.
        self.en_kommune = {f for f, antall in Counter(k["fylke"] for k in bygg.kommuner.values()).items() if antall == 1}
        # (bokstav, nr) -> {(nøkkel, periode): [skjermede, synlige, åpne linjer, de skjermede enhetene]}, av inndataene
        self.skjermede = None
        self.vist = {}                # (bokstav, nr, nøkkel, periode) -> [skoler som står som skjermet, skoler med tall], av skolefilene
        # Andelene for fritatt og ikke deltatt på samme trinn, i alle prøvene: nøkkel -> de andre nøklene.
        ikke_deltok = [nk for nk in bygg.nokler if bygg.ind[nk.ind].get("rolle") in ("fritatt", "ikke_deltatt")]
        self.sammen = {nk.id: [x for x in ikke_deltok if x.variant == nk.variant and x is not nk] for nk in ikke_deltok}
        # Studieforberedende og yrkesfag: nøkkel -> (det samlede tallet, den andre delen). Ikke medianer.
        self.andre_del = {par[i]: (samlet, par[1 - i]) for samlet, par in self.deler.items()
                          if self.nokkel[samlet].ind not in self.median_ind for i in (0, 1)}
        self.svarlukkede = None       # regnes når alle skolefilene er lest
        self.svar_lukket = {}         # orgnr -> {(nøkkel, periode)} der skolefilen har «x» fordi et skjermet spørsmål er nesten kjent
        self.svar_x = {}              # orgnr -> {(nøkkel, periode)} der skolefilen har svarprosenten som «x»
        self.tetthet = {i for i in bygg.ind if bygg.katalog[i]["maaleenhet"] == TETTHET_ENHET}
        self.skolenavn = {}           # skolenavn og eiernavn -> første sted
        self.siste = {}               # orgnr -> {nøkkel: raden for siste periode i skolefilen}
        self.skolefelt = {}           # orgnr -> (egen, elever grunnskole, elever videregående) i skolefilen
        self._land = {}

    def regel_x(self, nk, periode, enhetsslag):
        """Sann når cellen skal være «x» etter regelen om eldre mobbetall. enhetsslag er «S» skole, «K»
        kommune, «F» fylke, «f» fylke med bare én kommune eller «I» landet."""
        fra = self.vis_fra.get(nk.ind)
        return fra is not None and periode < fra and enhetsslag in "SKf"

    def roeper_del(self, nk, enhet, periode, v):
        """Sann når det samlede tallet er 0 eller 100 prosent og en av de to delene er skjermet i inndataene."""
        if nk.ind not in self.prosent_ind or nk.id not in self.deler or 0 < v < 100:
            return False
        return any(self.linje(self.nokkel[d].par, enhet, periode)[0] == "s" for d in self.deler[nk.id])

    def roeper_andre_del(self, nk, enhet, periode):
        """Sann når det samlede tallet er åpent i kilden, og den andre delen gjelder færre enn 5 personer."""
        if nk.id not in self.andre_del:
            return False
        samlet, andre = (self.nokkel[x] for x in self.andre_del[nk.id])
        t = self.linje(andre.par, enhet, periode)
        return self.linje(samlet.par, enhet, periode)[0] == "t" and t[0] == "t" and t[2] is not None and t[2] < regler.MINSTE_NEVNER

    def roeper_ikke_deltok(self, nk, enhet, periode):
        """Sann når en av de andre andelene for fritatt og ikke deltatt på trinnet er skjermet i inndataene."""
        return any(self.linje(x.par, enhet, periode)[0] == "s" for x in self.sammen.get(nk.id, ()))

    def svarene(self, nk, enhet, periode):
        """(minst ett enkeltspørsmål i tallet er skjermet, de åpne enkeltspørsmålene) i inndataene."""
        linjer = [self.linje(self.nokkel[x].par, enhet, periode) for x in self.sporsmaal[nk.id][1]]
        return "s" in [t[0] for t in linjer], [regler.avrund(t[1], nk.des) for t in linjer if t[0] == "t"]

    def roeper_svar(self, nk, enhet, periode, v):
        """Sann når tallet og de åpne spørsmålene i det gjør et skjermet spørsmål nesten kjent."""
        if nk.id not in self.sporsmaal:
            return False
        skjermet, aapne = self.svarene(nk, enhet, periode)
        return skjermet and regler.roper_et_svar(v, self.sporsmaal[nk.id][0], aapne)

    def omraadets_skoler(self, nk, bokstav, nr, periode):
        for enhet, linjer in self.b.tall.get(nk.par, {}).items():
            knr = self.b.enhet_kommune.get(enhet)
            if knr is not None and nr == (knr if bokstav == "K" else self.b.kommuner[knr]["fylke"]):
                yield enhet, linjer.get(periode, ("o",))

    def lag_svarlukkede(self):
        """{(nøkkel, område, periode): [enheter der tallet er lukket fordi et skjermet spørsmål er nesten kjent]}. For skolene
        med side er det det som står i skolefilen, for andre enheter regnes det av inndataene."""
        self.svarlukkede = {}
        for nid in self.sporsmaal:
            nk = self.nokkel[nid]
            for enhet, linjer in self.b.tall.get(nk.par, {}).items():
                knr = self.b.enhet_kommune.get(enhet)
                for p, t in linjer.items() if knr is not None else ():
                    if (nid, p) in self.svar_lukket.get(enhet, ()) or (enhet not in self.skolefelt and t[0] == "t" and self.roeper_svar(
                            nk, enhet, p, regler.avrund(t[1], nk.des))):
                        for omr in (("K", knr), ("F", self.b.kommuner[knr]["fylke"])):
                            self.svarlukkede.setdefault((nid, *omr, p), []).append(enhet)

    def roeper_svarskole(self, nk, bokstav, nr, periode, t):
        """Sann når områdets tall gir det skjermede spørsmålet ved den ene skolen som har tallet lukket av den grunnen."""
        if self.svarlukkede is None:
            self.lag_svarlukkede()
        lukket = self.svarlukkede.get((nk.id, bokstav, nr, periode), ())
        if len(lukket) != 1 or t[2] is None:
            return False
        andre = [x for enhet, x in self.omraadets_skoler(nk, bokstav, nr, periode) if enhet != lukket[0]]
        if any(x[0] == "s" or (x[0] == "t" and x[2] is None) for x in andre):
            return False
        return regler.omraadet_roper_et_svar(t[1], t[2], [(x[1], x[2]) for x in andre if x[0] == "t"], self.sporsmaal[nk.id][0],
                                             self.svarene(nk, lukket[0], periode)[1])

    def linje(self, par, enhet, periode):
        """Linjen i inndataene, eller en tom linje når den mangler."""
        if enhet[0] in "KF":
            t = self.b.omraadelinjer(self.b.tall, par, enhet[0], enhet[1:], tell=False).get(periode)
        else:
            t = self.b.tall.get(par, {}).get(enhet, {}).get(periode)
        return t if t is not None else ("o",)

    def skjermede_enheter(self, bokstav, nr):
        """{(nøkkel, periode): [antall skjermede enheter, de av dem som er skjermet i en periode som vises, åpne linjer,
        de skjermede enhetene]} for området, regnet av inndataene."""
        if self.skjermede is None:
            self.skjermede = {}
            for nk in self.b.nokler:
                fra = self.vis_fra.get(nk.ind, "")
                aapne = []
                for enhet, linjer in self.b.tall.get(nk.par, {}).items():
                    knr = self.b.enhet_kommune.get(enhet)
                    if knr is None:
                        continue
                    omraader = (("K", knr), ("F", self.b.kommuner[knr]["fylke"]))
                    for p, t in linjer.items():
                        if t[0] == "s" or (t[0] == "t" and (
                                (nk.id in self.deler and self.roeper_del(nk, enhet, p, regler.avrund(t[1], nk.des)))
                                or (nk.id in self.sammen and self.roeper_ikke_deltok(nk, enhet, p)))):
                            for omraade in omraader:
                                post = self.skjermede.setdefault(omraade, {}).setdefault((nk.id, p), [0, 0, [], []])
                                post[0] += 1
                                post[1] += p >= fra
                                post[3].append(enhet)
                        elif t[0] == "t":
                            aapne.append((omraader, p, t))
                for omraader, p, t in aapne:
                    for omraade in omraader:
                        post = self.skjermede.get(omraade, {}).get((nk.id, p))
                        if post is not None:
                            post[2].append(t)
        return self.skjermede.get((bokstav, nr), {})

    def grunn_til_x(self, nk, periode, post, enhet):
        """Hvorfor områdets tall ikke skal vises, eller None. post er fra skjermede_enheter()."""
        if post is None:
            return None
        skjermede, synlige, aapne, enheter = post
        if synlige == 1 and not (nk.ind in self.median_ind and len(aapne) >= 2):
            return "nøyaktig én skole i området har skjermet tall"
        t = self.linje(nk.par, enhet, periode)
        if t[0] != "t":
            return None
        if self.vist.get((enhet[0], enhet[1:], nk.id, periode)) == [1, 0]:
            return "siden viser bare én skole med tallet, og den er skjermet"
        if nk.ind not in self.prosent_ind:
            skala = regler.SNITTSKALAER.get(self.b.katalog[nk.ind]["maaleenhet"])
            if skala and synlige and regler.omraadet_roper_et_snitt(
                    regler.avrund(t[1], nk.des), t[2], [(x[1], x[2]) for x in aapne], [self.flest(nk, e, periode) for e in enheter], skala):
                return "snittet til en skjermet skole er da nesten kjent"
            return None
        if not 0 < regler.avrund(t[1], nk.des) < 100:
            return "områdets andel er 0 eller 100 og minst én skole i området har skjermet tall"
        if synlige and regler.rest_er_ytterandel(t[1], t[2], [(x[1], x[2]) for x in aapne]):
            return "områdets antall minus de åpne skolene viser hva de skjermede har"
        return None

    def flest(self, nk, enhet, periode):
        """Elevtallet på trinnet, eller None når det ikke er kjent eller tallet gjelder flere trinn."""
        if len(nk.trinn) != 1:
            return None
        ind = "velever" if nk.gruppe == "vgs" else "elever"
        t = self.linje((ind, nk.trinn[0]), enhet, periode)
        if t[0] == "t":
            return t[1]
        return 0 if t[0] == "o" and self.linje((ind, "alle"), enhet, periode)[0] == "t" else None

    def nevner(self, nk, enhet, periode):
        """Nevneren for en andel: antallet i kilden, ellers det største av elevtallet på trinnet samme skoleår og
        antallet som svarte eller deltok. None når ukjent."""
        t = self.linje(nk.par, enhet, periode)
        if t[0] == "t" and t[2] is not None:
            return t[2]
        if self.b.katalog[nk.ind]["n_betyr"] is not None or len(nk.trinn) != 1:
            return None
        kjente = []
        ind = "velever" if nk.gruppe == "vgs" else "elever"
        t = self.linje((ind, nk.trinn[0]), enhet, periode)
        if t[0] == "t":
            kjente.append(t[1])
        elif t[0] == "o" and self.linje((ind, "alle"), enhet, periode)[0] == "t":
            kjente.append(0)                      # enheten har elevtall for året, men ingen elever på trinnet
        if nk.ind in self.svar_ind:
            andre = [n2.par for n2 in self.b.nokler if n2.variant == nk.variant and n2.ind not in self.svar_ind
                     and n2.ind.split(".")[0] == nk.ind.split(".")[0]]
        else:
            andre = [(self.b.ind[nk.ind].get("til"), nk.variant)]
        for par in andre:
            t = self.linje(par, enhet, periode) if f"{par[0]}|{par[1]}" in self.nokkel else ("o",)
            if t[0] == "t" and t[2] is not None:
                kjente.append(t[2])
        return max(kjente) if kjente else None

    def landstall(self, nk):
        """Landets tall i siste periode, avrundet som i filene. Hentet fra inndataene."""
        if nk.id not in self._land:
            t = self.b.tall.get(nk.par, {}).get("I", {}).get(nk.siste)
            self._land[nk.id] = regler.avrund(t[1], nk.des) if t is not None and t[0] == "t" else None
        return self._land[nk.id]

    @staticmethod
    def _rader(post):
        """{periode: (celle, n)} for radene med riktig form i en post med serie."""
        serie = post.get("s") if isinstance(post, dict) else None
        if type(serie) is not list:
            return {}
        return {r[0]: (r[1], r[2]) for r in serie if type(r) is list and len(r) == 3 and isinstance(r[0], str)}

    # ---------------------------------------------------------- hjelpere

    def f(self, hvor, melding):
        if len(self.feil) < 2000:
            self.feil.append(f"{self.sti}: {hvor}: {melding}")

    def nokler(self, hvor, obj, ventet, valgfrie=()):
        if not isinstance(obj, dict):
            self.f(hvor, "skal være et objekt")
            return False
        faktiske = [k for k in obj if k not in valgfrie]
        if faktiske != list(ventet):
            self.f(hvor, f"nøklene er {list(obj)}, skulle vært {list(ventet)}")
            return False
        return True

    def tekst(self, hvor, v, tom_ok=False, navnefelt=False):
        if not isinstance(v, str) or (not v and not tom_ok) or v != v.strip() or _STYRETEGN.search(v):
            self.f(hvor, f"skal være en tekst uten styretegn og uten mellomrom i endene, er {v!r}")
            return False
        if navnefelt:
            self.navnefelt.setdefault(v, f"{self.sti}: {hvor}")
        return True

    def tekst_eller_null(self, hvor, v, navnefelt=False):
        return v is None or self.tekst(hvor, v, navnefelt=navnefelt)

    def liste(self, hvor, v, lengde=None):
        if not isinstance(v, list) or (lengde is not None and len(v) != lengde):
            self.f(hvor, "skal være en liste" + (f" med {lengde} ledd" if lengde is not None else ""))
            return False
        return True

    def verdi(self, hvor, v, des):
        """Et tall avrundet til des desimaler: heltall når des er 0, ellers desimaltall."""
        if des == 0:
            if not _heltall(v):
                self.f(hvor, f"skal være et heltall, er {v!r}")
                return False
            return True
        if type(v) is not float or not math.isfinite(v) or round(v * 10 ** des) / 10 ** des != v:
            self.f(hvor, f"skal være et tall med {des} desimaler, er {v!r}")
            return False
        return True

    def antall(self, hvor, n, null_ok=True):
        if n is None and null_ok:
            return True
        if not _heltall(n) or n < 0:
            self.f(hvor, f"skal være et antall, er {n!r}")
            return False
        return True

    def rad(self, hvor, rad, nk, periode, skole, enhetsslag):
        """En rad [periode, celle, n]. enhetsslag er «S» (skole), «K», «F», «f» (fylke med én kommune) eller «I»."""
        if type(rad) is not list or len(rad) != 3:
            self.f(hvor, "raden skal være [periode, celle, n]")
            return
        p, c, n = rad
        if p != periode:
            self.f(hvor, f"perioden er {p!r}, skulle vært {periode!r}")
            return
        self.teller["celler"] += 1
        er_x = type(c) is str and c == "x"
        if self.regel_x(nk, p, enhetsslag):
            if not er_x:
                self.f(hvor, f"{p}: mobbetall før {self.vis_fra[nk.ind]} skal være «x» for skoler, kommuner og fylker med "
                       "bare én kommune")
        elif er_x and not (enhetsslag in "KFf" or (enhetsslag == "S" and (nk.ind in self.andel_ind or nk.id in self.sporsmaal or (
                nk.ind in self.prosent_ind and nk.id in self.deler)))):
            # Ellers brukes «x» bare for et kommune- eller fylkestall som ville røpet et skjermet skoletall,
            # for andeler med under 5 personer i nevneren, for svarprosenten, og for et tall som ville røpet et
            # skjermet tall for studieforberedende, yrkesfag eller et enkeltspørsmål.
            self.f(hvor, f"{p}: «x» står et sted regelen ikke tillater")
        if c is None or c in CELLETEGN and type(c) is str:
            self.teller["ikke_tall"] += 1
            if n is not None:
                self.f(hvor, f"{p}: n skal være null når cellen ikke er et tall")
            if c == "g" and not skole:
                self.f(hvor, f"{p}: «g» brukes bare for skoler")
        elif self.verdi(f"{hvor} {p}", c, nk.des):
            self.antall(f"{hvor} {p} n", n)
            if nk.ind in self.andel_ind and n is not None and n < regler.MINSTE_NEVNER and enhetsslag != "I":
                self.f(hvor, f"{p}: andelen er regnet av {n} personer og skulle vært «x»")
            if nk.ind in self.tetthet and not TETTHET_MIN <= c <= TETTHET_MAKS:
                self.f(hvor, f"{p}: lærertettheten {c} ligger utenfor {TETTHET_MIN}–{TETTHET_MAKS} og skulle vært «u»")

    def serie(self, hvor, serie, nk, skole, enhetsslag):
        if type(serie) is not list or len(serie) != len(nk.perioder):
            self.f(hvor, f"serien skal ha én rad for hver av de {len(nk.perioder)} periodene landet har tall for")
            return
        for rad, periode in zip(serie, nk.perioder):
            self.rad(hvor, rad, nk, periode, skole, enhetsslag)

    def fordeling(self, hvor, v, des):
        if v is None:
            return
        if not self.liste(hvor, v, 4):
            return
        ok = all([self.verdi(hvor, x, des) for x in v[:3]])
        if not _heltall(v[3]) or v[3] < regler.MINSTE_FORDELING:
            self.f(hvor, f"antallet i en fordeling skal være minst {regler.MINSTE_FORDELING}, er {v[3]!r}")
        if ok and not v[0] <= v[1] <= v[2]:
            self.f(hvor, f"prosentilene skal stige: {v[:3]}")

    def telling(self, hvor, v, null_ok=False):
        if v is None and null_ok:
            return
        if not self.liste(hvor, v, 4) or not all(_heltall(x) and x >= 0 for x in v):
            self.f(hvor, f"skal være [over, som, under, uten tall] med antall, er {v!r}")

    def tallnokler(self, hvor, tall, gjelder=None):
        """Nøklene i et tall-objekt: fra oppsettet, i oppsettets rekkefølge, og for riktige grupper."""
        if not isinstance(tall, dict):
            self.f(hvor, "skal være et objekt")
            return []
        ut, forrige = [], -1
        for nid in tall:
            nk = self.nokkel.get(nid)
            if nk is None:
                self.f(hvor, f"nøkkelen {nid!r} står ikke i oppsettet")
                continue
            if self.rekke[nid] < forrige:
                self.f(hvor, f"nøkkelen {nid!r} står ikke i oppsettets rekkefølge")
            forrige = self.rekke[nid]
            if gjelder is not None and not gjelder(nk):
                self.f(hvor, f"nøkkelen {nid!r} gjelder ikke gruppene til enheten")
                continue
            ut.append(nk)
        return ut

    def bidragstall(self, hvor, post, felt=("v", "lav", "hoy")):
        """v, lav, hoy og n i en post eller rad for skolebidrag med status over, som eller under."""
        status, v, lav, hoy, n = post
        ok = all([self.verdi(f"{hvor} {navn}", x, 1) for navn, x in zip(felt, (v, lav, hoy))])
        self.antall(f"{hvor} n", n)
        if ok:
            if not lav <= v <= hoy:
                self.f(hvor, f"verdien {v} ligger ikke i intervallet {lav} til {hoy}")
            # Kontrakten: «over» når hele intervallet ligger over null, «under» når hele ligger under.
            if (status == "over" and lav <= 0) or (status == "under" and hoy >= 0) or (status == "som" and not lav <= 0 <= hoy):
                self.f(hvor, f"status {status!r} passer ikke med intervallet {lav} til {hoy}")

    def historikk(self, hvor, rader, siste):
        if not self.liste(hvor, rader):
            return
        forrige = ""
        for rad in rader:
            if type(rad) is not list or len(rad) != 6:
                self.f(hvor, "raden skal være [periode, status, verdi, nedre, øvre, antall]")
                continue
            p, status = rad[0], rad[1]
            if not isinstance(p, str) or not _BIDRAGPERIODE.fullmatch(p) or p <= forrige or (siste and p >= siste):
                self.f(hvor, f"perioden {p!r} skal være eldre enn {siste} og stå i stigende rekkefølge")
                continue
            forrige = p
            if status not in STATUS_MED_TALL:
                self.f(hvor, f"{p}: status i historikken skal være over, som eller under, er {status!r}")
                continue
            self.bidragstall(f"{hvor} {p}", rad[1:])

    def orgnr(self, hvor, o):
        if o not in self.b.sider:
            self.f(hvor, f"{o!r} er ikke en skole med side")
            return False
        return True

    def grupper(self, hvor, g, o):
        if g != self.b.grupper.get(o):
            self.f(hvor, f"gruppene er {g!r}, skulle vært {self.b.grupper.get(o)!r}")

    def kommunepost(self, hvor, post):
        if self.nokler(hvor, post, ("nr", "navn")):
            k = self.b.kommuner.get(post["nr"])
            if k is None or k["navn"] != post["navn"]:
                self.f(hvor, f"{post!r} stemmer ikke med kommuneregisteret")

    def fylkepost(self, hvor, post):
        if self.nokler(hvor, post, ("nr", "navn")):
            f = self.b.fylker.get(post["nr"])
            if f is None or f["navn"] != post["navn"]:
                self.f(hvor, f"{post!r} stemmer ikke med fylkesregisteret")

    # ---------------------------------------------------------- skole

    def skole(self, o, d):
        b = self.b
        if not self.nokler("filen", d, ("orgnr", "navn", "registernavn", "kommune", "fylke", "eierform", "eier", "egen", "adr", "pos",
                                        "nett", "maalform", "grupper", "elever", "like", "bidrag", "bidragGrunn",
                                        "tall", "mestring", "tilbud", "naer")):
            return
        if d["orgnr"] != o or not self.orgnr("orgnr", o):
            self.f("orgnr", "stemmer ikke med filnavnet, eller skolen har ikke side")
            return
        s = b.sider[o]
        if d["navn"] != s["navn"]:
            self.f("navn", "stemmer ikke med registeret")
        self.tekst("navn", d["navn"], navnefelt=True)
        self.tekst_eller_null("registernavn", d["registernavn"], navnefelt=True)
        ventet = {p["orgnr"]: (p["visningsnavn"], p["registernavn"]) for p in b.tekster.visningsnavn}.get(o, (d["navn"], None))
        if (d["navn"], d["registernavn"]) != ventet:
            self.f("registernavn", f"navnet er {d['navn']!r} og registernavnet {d['registernavn']!r}, skulle vært {ventet}")
        self.kommunepost("kommune", d["kommune"])
        self.fylkepost("fylke", d["fylke"])
        if isinstance(d["kommune"], dict) and isinstance(d["fylke"], dict):
            k = b.kommuner.get(d["kommune"].get("nr"))
            if d["kommune"].get("nr") != s["kommune"] or k is None or k["fylke"] != d["fylke"].get("nr"):
                self.f("kommune", "skolen står ikke i registerets kommune og fylke")
        if d["eierform"] not in ("O", "P"):
            self.f("eierform", f"skal være O eller P, er {d['eierform']!r}")
        self.tekst_eller_null("eier", d["eier"], navnefelt=True)
        for navn in (d["navn"], d["eier"]):
            if isinstance(navn, str):
                self.skolenavn.setdefault(navn, f"{self.sti}")
        if type(d["egen"]) is not bool:
            self.f("egen", "skal være sann eller usann")
        elif isinstance(d["navn"], str) and d["egen"] != bool(b.eiermonster.search(d["registernavn"] or d["navn"])):
            self.f("egen", f"er {d['egen']}, men mønsteret i oppsett/eier.json sier det motsatte om navnet "
                   f"{d['registernavn'] or d['navn']!r}")
        if self.nokler("adr", d["adr"], ("gate", "postnr", "sted")):
            self.tekst_eller_null("adr.gate", d["adr"]["gate"], navnefelt=True)
            self.tekst_eller_null("adr.sted", d["adr"]["sted"])
            postnr = d["adr"]["postnr"]
            if postnr is not None and not (isinstance(postnr, str) and _POSTNR.fullmatch(postnr)):
                self.f("adr.postnr", f"skal være fire siffer, er {postnr!r}")
            sted = d["adr"]["sted"]
            if isinstance(sted, str) and sted != regler.pent_sted(sted):
                self.f("adr.sted", f"{sted!r} er ikke skrevet med stor forbokstav i hvert ord")
        pos = d["pos"]
        if pos is not None and not (type(pos) is list and len(pos) == 2 and all(type(x) is float for x in pos)
                                    and -90 <= pos[0] <= 90 and -180 <= pos[1] <= 180):
            self.f("pos", f"skal være [breddegrad, lengdegrad] eller null, er {pos!r}")
        if d["nett"] is not None and not (isinstance(d["nett"], str) and _NETT.fullmatch(d["nett"])):
            self.f("nett", f"skal være en nettadresse eller null, er {d['nett']!r}")
        if d["maalform"] not in (None, "B", "N"):
            self.f("maalform", f"skal være B, N eller null, er {d['maalform']!r}")
        self.grupper("grupper", d["grupper"], o)
        grupper = b.grupper[o]
        gs = "b" in grupper or "u" in grupper
        self.elever("elever", d["elever"], "vgs" if not gs else "gs", tillegg=gs and "vgs" in grupper)
        e = d["elever"] if isinstance(d["elever"], dict) else {}
        e_vgs = e.get("vgs") if isinstance(e.get("vgs"), dict) else {}
        self.skolefelt[o] = (d["egen"], e.get("alle") if gs else None,
                             (e_vgs.get("alle") if gs else e.get("alle")) if "vgs" in grupper else None)

        ventet_like = [g for g in regler.ALLE_GRUPPER if g in grupper or (g == "gs" and gs)]
        if self.nokler("like", d["like"], ventet_like):
            for g, post in d["like"].items():
                hvor = f"like.{g}"
                if not self.nokler(hvor, post, ("regel", "utvidet", "antall", "skoler")):
                    continue
                self.tekst(f"{hvor}.regel", post["regel"])
                if isinstance(post["regel"], str) and ") (" in post["regel"]:
                    self.f(f"{hvor}.regel", "har to parenteser etter hverandre")
                if post["utvidet"] not in (0, 1, 2) or type(post["utvidet"]) is not int:
                    self.f(hvor, f"utvidet skal være 0, 1 eller 2, er {post['utvidet']!r}")
                if not _heltall(post["antall"]) or post["antall"] < 1:
                    self.f(hvor, f"antall skal telle skolen selv, er {post['antall']!r}")
                elif post["antall"] < regler.MINSTE_LIKE and post["utvidet"] != 2:
                    self.f(hvor, f"gruppen har {post['antall']} skoler uten at regelen er utvidet helt")
                if self.liste(f"{hvor}.skoler", post["skoler"]):
                    if len(post["skoler"]) > 8:
                        self.f(hvor, "skal ha høyst åtte andre skoler")
                    for rad in post["skoler"]:
                        if type(rad) is not list or len(rad) != 4:
                            self.f(hvor, "raden skal være [orgnr, navn, kommunenavn, elevtall]")
                            continue
                        if self.orgnr(f"{hvor}.skoler", rad[0]):
                            if rad[0] == o:
                                self.f(hvor, "skolen står blant sine egne like skoler")
                            andre = b.grupper[rad[0]]
                            if not (g in andre or (g == "gs" and ("b" in andre or "u" in andre))):
                                self.f(hvor, f"{rad[0]} hører ikke til gruppen {g}")
                            if rad[1] != b.sider[rad[0]]["navn"]:
                                self.f(hvor, f"navnet på {rad[0]} stemmer ikke med registeret")
                        self.tekst(f"{hvor}.skoler kommunenavn", rad[2])
                        self.antall(f"{hvor}.skoler elevtall", rad[3], null_ok=False)

        self.bidrag_skole(o, d)

        def gjelder(nk):
            return nk.gruppe in grupper or (nk.gruppe == "gs" and gs)

        if isinstance(d["tall"], dict):
            # Skolen skal ha en post for hvert tall i oppsettet som gjelder gruppene dens og som den har
            # linjer for i mellomlageret. Regnet av inndataene, ikke av det bygget kom fram til.
            ventede = [nk.id for nk in b.nokler if gjelder(nk) and b.tall.get(nk.par, {}).get(o)]
            if list(d["tall"]) != ventede:
                mangler = [x for x in ventede if x not in d["tall"]]
                self.f("tall", "skal ha en post for hvert tall skolen har linjer for"
                       + (f". Mangler {mangler[:5]}" if mangler else ""))
            self.x_og_g(o, d["tall"])
            for nid, post in d["tall"].items():
                for p, (c, _) in self._rader(post).items():
                    if c == "s" or _tall(c):
                        for omr in (("K", s["kommune"]), ("F", b.kommuner[s["kommune"]]["fylke"])):
                            self.vist.setdefault((*omr, nid, p), [0, 0])[c != "s"] += 1
            self.siste[o] = {nid: post["s"][-1] for nid, post in d["tall"].items()
                             if isinstance(post, dict) and type(post.get("s")) is list and post["s"]}
            self.svarprosent("tall", d["tall"], "S", o)
            for nk in self.tallnokler("tall", d["tall"], gjelder):
                post = d["tall"][nk.id]
                hvor = f"tall.{nk.id}"
                ventet = ("s", "iv", "nv", "faa", "like") if nk.nivaa == "intervall" else ("s", "nv", "faa", "like")
                if not self.nokler(hvor, post, ventet):
                    continue
                self.serie(hvor, post["s"], nk, True, "S")
                siste = post["s"][-1] if type(post["s"]) is list and post["s"] and type(post["s"][-1]) is list \
                    and len(post["s"][-1]) == 3 else [None, None, None]
                har_tall = _tall(siste[1])
                if "iv" in post and post["iv"] is not None:
                    iv = post["iv"]
                    if not (self.liste(f"{hvor}.iv", iv, 2) and all([self.verdi(f"{hvor}.iv", x, 1) for x in iv])
                            and iv[0] <= iv[1]):
                        self.f(f"{hvor}.iv", f"skal være [nedre, øvre] eller null, er {iv!r}")
                    elif not har_tall:
                        self.f(f"{hvor}.iv", "intervall uten tall i siste periode")
                if post["nv"] not in NIVAAORD:
                    self.f(f"{hvor}.nv", f"ukjent nivåord {post['nv']!r}")
                elif post["nv"] is not None and (nk.nivaa is None or not har_tall or siste[2] is None
                                                 or siste[2] < regler.MINSTE_ANTALL):
                    self.f(f"{hvor}.nv", "nivåord uten nivåregel, uten tall i siste periode eller med n under 20")
                else:
                    self.nivaa_av_filen(hvor, nk, post["nv"], siste, post.get("iv"))
                if type(post["faa"]) is not bool:
                    self.f(f"{hvor}.faa", "skal være sann eller usann")
                elif post["faa"] != (har_tall and siste[2] is not None and siste[2] < regler.MINSTE_ANTALL
                                     and regler.teller_elever_eller_svar(b.katalog[nk.ind]["n_betyr"])):
                    self.f(f"{hvor}.faa", "skal være sann nøyaktig når n i siste periode er kjent, teller elever eller svar "
                           "og er under 20")
                self.fordeling(f"{hvor}.like", post["like"], nk.des)
            self.tredelt("tall", d["tall"], "S", o)
        else:
            self.f("tall", "skal være et objekt")
        self.mestring("mestring", d["mestring"], o, d["tall"] if isinstance(d["tall"], dict) else {})
        self.tilbud(o, d["tilbud"])

        if self.liste("naer", d["naer"]):
            if len(d["naer"]) > 6 or (pos is None and d["naer"]):
                self.f("naer", "skal ha høyst seks skoler, og ingen når skolen mangler koordinat")
            forrige = -1.0
            for rad in d["naer"]:
                if type(rad) is not list or len(rad) != 3:
                    self.f("naer", "raden skal være [orgnr, navn, km]")
                    continue
                if self.orgnr("naer", rad[0]):
                    if rad[0] == o or rad[1] != b.sider[rad[0]]["navn"]:
                        self.f("naer", f"{rad[0]}: skolen selv eller feil navn")
                    if not set(grupper) & set(b.grupper[rad[0]]):
                        self.f("naer", f"{rad[0]} deler ingen gruppe med skolen")
                if self.verdi("naer km", rad[2], 1):
                    if rad[2] < forrige or rad[2] < 0:
                        self.f("naer", "avstandene skal stige")
                    if rad[2] > regler.MAKS_NAER_KM:
                        self.f("naer", f"{rad[0]} ligger {rad[2]} km unna, over grensen på {regler.MAKS_NAER_KM} km")
                    forrige = rad[2]

    def svarprosenten(self, nk, orgnr):
        """Svarprosenten i siste periode for trinnet, i inndataene, når tallet er fra en undersøkelse med svarprosent."""
        for ind in self.svar_ind:
            par = (ind, nk.variant.split(".")[0])
            if ind.split(".")[0] == nk.ind.split(".")[0] and ind != nk.ind and f"{par[0]}|{par[1]}" in self.nokkel:
                t = self.linje(par, orgnr, nk.siste)
                return regler.avrund(t[1], self.nokkel[f"{par[0]}|{par[1]}"].des) if t[0] == "t" else None
        return None

    def nivaa_av_filen(self, hvor, nk, nv, siste, iv):
        """Regner nivåordet etter av tallene slik de står i filen og av landets tall.

        Andeler og intervaller kan regnes helt etter. For snitt står ikke standardavviket i filen: der
        kontrolleres det at «over» og «under» har en forskjell på minst 0,3 i riktig retning.
        """
        c, n = siste[1], siste[2]
        land = self.landstall(nk)
        svarte = self.svarprosenten(nk, self.sti[6:15])
        if svarte is not None and svarte < regler.MINSTE_SVARPROSENT:
            if nv is not None:
                self.f(f"{hvor}.nv", f"er {nv!r}, men bare {svarte} prosent svarte på undersøkelsen. Da skal det ikke stå noe nivåord")
            return
        if nk.nivaa is None or not _tall(c) or land is None:
            return
        self.teller["nivaaord"] += 1
        if nk.nivaa == "andel":
            ventet = regler.nivaa_andel(c, n, land)
        elif nk.nivaa == "intervall":
            ok = type(iv) is list and len(iv) == 2 and all(_tall(x) for x in iv)
            ventet = regler.nivaa_intervall(iv[0], iv[1], n, land) if ok else None
        else:
            d = regler.desimal(c) - regler.desimal(land)
            if (nv == "over" and d < regler.desimal(0.3)) or (nv == "under" and d > -regler.desimal(0.3)):
                self.f(f"{hvor}.nv", f"er {nv!r}, men tallet {c} mot landets {land} er ikke minst 0,3 {nv}")
            return
        if nv != ventet:
            self.f(f"{hvor}.nv", f"er {nv!r}, men tallet {c} (n {n}) mot landets {land} gir {ventet!r}")

    def x_og_g(self, o, tall):
        """Hver «x» og «g» i skolefilen skal ha en grunn, og hver andel med for liten nevner skal være «x».

        «g» skal ikke stå for et trinn der skolen har et tall eller et skjermet tall samme periode, og et
        elevtall på 0 skal bare stå der skolen har et slikt tall. Svarprosenten kontrolleres for seg.
        """
        rader = {nid: self._rader(post) for nid, post in tall.items() if nid in self.nokkel}
        bevis = {}
        for nid, r in rader.items():
            nk = self.nokkel[nid]
            if not nk.ind.startswith(("elever", "velever")):
                for p, (c, _) in r.items():
                    if _tall(c) or (type(c) is str and c == "s"):
                        bevis.setdefault(p, set()).add(nk.trinn)
        for nid, r in rader.items():
            nk = self.nokkel[nid]
            for p, (c, _) in r.items():
                if type(c) is str and c == "g":
                    if any(set(trinn) <= set(nk.trinn) for trinn in bevis.get(p, ())):
                        self.f(f"tall.{nid}", f"{p}: «g» (skolen har ikke trinnet), men skolen har tall eller skjermet tall for "
                               "trinnet samme periode")
                elif _tall(c) and c == 0 and nk.ind in ("elever", "velever") and len(nk.trinn) == 1 \
                        and not any(set(trinn) <= set(nk.trinn) for trinn in bevis.get(p, ())) \
                        and self.b.elevtall(o, p, "vgs" if nk.gruppe == "vgs" else "gs") is not None \
                        and not any(self.ikke_viste_tall_i_kilden(o, nk, p)):
                    self.f(f"tall.{nid}", f"{p}: elevtallet er 0 uten at skolen har tall for trinnet, og skulle vært «g»")
                if self.regel_x(nk, p, "S"):
                    continue
                er_x = type(c) is str and c == "x"
                if nk.id in self.sporsmaal and (er_x or _tall(c)):
                    self.teller["sporsmaalsceller"] += 1
                    if er_x:
                        self.svar_lukket.setdefault(o, set()).add((nid, p))
                    t = self.linje(nk.par, o, p)
                    if er_x != (t[0] == "t" and self.roeper_svar(nk, o, p, regler.avrund(t[1], nk.des))):
                        self.f(f"tall.{nid}", f"{p}: er {c!r}. Tallet skal være «x» når, og bare når, det gjør et skjermet spørsmål nesten kjent")
                    continue
                if nk.id in self.deler and nk.ind in self.prosent_ind and (er_x or _tall(c)):
                    t = self.linje(nk.par, o, p)
                    roeper = t[0] == "t" and self.roeper_del(nk, o, p, regler.avrund(t[1], nk.des))
                    if roeper and not er_x:
                        self.f(f"tall.{nid}", f"{p}: er {c!r}, og en av de to delene er skjermet. Da har den også {c!r}, og det "
                               "samlede tallet skulle vært «x»")
                    if roeper:
                        continue
                    if er_x and nk.ind not in self.andel_ind:
                        self.f(f"tall.{nid}", f"{p}: «x» uten grunn")
                if nk.ind not in self.andel_ind or nk.ind in self.svar_ind:
                    continue
                if er_x or _tall(c):
                    n = self.nevner(nk, o, p)
                    liten = n is not None and n < regler.MINSTE_NEVNER
                    if not liten and (self.roeper_andre_del(nk, o, p) or self.roeper_ikke_deltok(nk, o, p)):
                        self.teller["sammen"] += 1
                        if not er_x:
                            self.f(f"tall.{nid}", f"{p}: er {c!r}, og skulle vært «x»: en andel som hører sammen med den, vises ikke, "
                                   "og kunne da regnes ut")
                    elif er_x != liten:
                        self.f(f"tall.{nid}", f"{p}: er {c!r}, og nevneren er {'ukjent' if n is None else n}. Andeler vises ikke "
                               f"når nevneren er under {regler.MINSTE_NEVNER}, og ellers skal de vises")

    def ikke_viste_tall_i_kilden(self, o, nk, periode):
        """Tall og skjermede tall i kilden som ikke vises («x»): eldre mobbetall og andeler av få personer. De er også et
        bevis på at skolen hadde trinnet."""
        for nk2 in self.b.nokler:
            if (nk2.ind in self.andel_ind or periode < self.vis_fra.get(nk2.ind, "")) and set(nk2.trinn) <= set(nk.trinn):
                t = self.b.tall.get(nk2.par, {}).get(o, {}).get(periode)
                yield t is not None and t[0] in "ts"

    def svarprosent(self, hvor, tall, enhetsslag, enhet, skoler=()):
        """Svarprosenten skal være «x» der den ville røpet antallet bak et skjermet tall, og bare der.

        Den røper antallet når ingen av de andre tallene fra samme undersøkelse, variant og periode står
        åpent med antall, og minst ett av dem er skjermet. I en kommune eller et fylke teller også et tall
        som er satt til «x» fordi det kunne regnes ut. Den er også «x» når trinnet hadde under 5 elever, og i
        en kommune eller et fylke når nøyaktig én av skolene (skoler) har den som «x». Regnet av filene.
        """
        for nid, post in tall.items():
            nk = self.nokkel.get(nid)
            if nk is None or nk.ind not in self.svar_ind:
                continue
            foran = nk.ind.split(".")[0]
            andre = [(nk2, self._rader(tall[nk2.id])) for nk2 in self.b.nokler
                     if nk2.id in tall and nk2.variant == nk.variant and nk2.ind not in self.svar_ind
                     and nk2.ind.split(".")[0] == foran]
            for p, (c, _) in self._rader(post).items():
                er_x = type(c) is str and c == "x"
                if not (_tall(c) or er_x) or self.regel_x(nk, p, enhetsslag):
                    continue
                self.teller["svarceller"] += 1
                if er_x and enhetsslag == "S":
                    self.svar_x.setdefault(enhet, set()).add((nid, p))
                aapent = skjermet = False
                for nk2, rader in andre:
                    c2, n2 = rader.get(p, (None, None))
                    if _tall(c2) and n2 is not None:
                        aapent = True
                    elif type(c2) is str and (c2 == "s" or (c2 == "x" and enhetsslag in "KFf"
                                                            and not self.regel_x(nk2, p, enhetsslag))):
                        skjermet = True
                roper = skjermet and not aapent
                uten = sum((nid, p) in self.svar_x.get(o, ()) for o in skoler)
                t = self.linje(nk.par, enhet, p)
                ytter = t[0] == "t" and not 0 < regler.avrund(t[1], nk.des) < 100
                en_skole = uten == 1
                n = self.nevner(nk, enhet, p)
                liten = n is not None and n < regler.MINSTE_NEVNER
                if roper and not er_x:
                    self.f(f"{hvor}.{nid}", f"{p}: svarprosenten står åpent ved siden av et skjermet tall uten at noe "
                           "antall svar står åpent. Sammen med elevtallet røper den antallet bak det skjermede tallet")
                elif en_skole and not er_x:
                    self.f(f"{hvor}.{nid}", f"{p}: svarprosenten står åpent, men nøyaktig én skole i området har den som «x»")
                elif uten and ytter and not er_x:
                    self.f(f"{hvor}.{nid}", f"{p}: svarprosenten er {c!r}, så alle skolene i området har den, også de {uten} som "
                           "har den som «x»")
                elif liten and not er_x:
                    self.f(f"{hvor}.{nid}", f"{p}: svarprosenten er regnet av {n} elever og skulle vært «x»")
                elif er_x and not (roper or en_skole or liten or (uten and ytter)):
                    self.f(f"{hvor}.{nid}", f"{p}: svarprosenten er «x» uten at regelen gir grunn til det")

    def elever(self, hvor, e, nivaa, tillegg=False):
        if not self.nokler(hvor, e, ("periode", "alle", "trinn", "program", "serie"), valgfrie=("vgs",)):
            return
        if ("vgs" in e) != tillegg:
            self.f(hvor, "tillegget «vgs» skal finnes nøyaktig for skoler med både grunnskole og videregående")
        elif tillegg:
            if list(e)[-1] != "vgs":
                self.f(hvor, "tillegget «vgs» skal stå sist")
            self.elever(f"{hvor}.vgs", e["vgs"], "vgs")
        vgs = nivaa == "vgs"
        b = self.b
        if e["periode"] != (b.vgs_siste if vgs else b.gs_siste):
            self.f(hvor, f"perioden {e['periode']!r} er ikke siste elevtall")
        self.antall(f"{hvor}.alle", e["alle"])
        trinnene = regler.VGS_TRINN if vgs else regler.B_TRINN + regler.U_TRINN
        if not isinstance(e["trinn"], dict) or [t for t in trinnene if t in e["trinn"]] != list(e["trinn"]):
            self.f(f"{hvor}.trinn", f"skal ha trinn blant {list(trinnene)} i rekkefølge")
        elif not all(_heltall(n) and n > 0 for n in e["trinn"].values()):
            self.f(f"{hvor}.trinn", "skal bare ha trinn med elever")
        elif e["trinn"] and e["alle"] is not None and sum(e["trinn"].values()) != e["alle"]:
            self.f(f"{hvor}.trinn", f"trinnene summerer til {sum(e['trinn'].values())}, ikke {e['alle']}")
        if self.liste(f"{hvor}.program", e["program"]):
            if e["program"] and not vgs:
                self.f(f"{hvor}.program", "skal være tom for grunnskolen")
            for p in e["program"]:
                if self.nokler(f"{hvor}.program", p, ("kode", "navn", "elever")):
                    self.tekst(f"{hvor}.program.kode", p["kode"])
                    self.tekst(f"{hvor}.program.navn", p["navn"])
                    if not _heltall(p["elever"]) or p["elever"] <= 0:
                        self.f(f"{hvor}.program", "skal bare ha program med elever")
        nk = b.nokkel.get(("velever" if vgs else "elever", "alle"))
        if nk is None:
            if e["serie"] != []:
                self.f(f"{hvor}.serie", "skal være tom når elevtallet ikke står i oppsettet")
        else:
            self.serie(f"{hvor}.serie", e["serie"], nk, False, "S")

    def bidrag_skole(self, o, d):
        b = self.b
        grupper = b.grupper[o]
        if d["bidragGrunn"] != ("vgs" if grupper == ["vgs"] else None):
            self.f("bidragGrunn", "skal være «vgs» for rene videregående skoler og ellers null")
        if not self.liste("bidrag", d["bidrag"]):
            return
        if grupper == ["vgs"] and d["bidrag"]:
            self.f("bidrag", "rene videregående skoler har ingen skolebidrag")
        trinnene = [p.get("trinn") if isinstance(p, dict) else None for p in d["bidrag"]]
        if trinnene != [t for t in BIDRAG_TRINN if t in trinnene]:
            self.f("bidrag", f"trinngruppene skal stå i rekkefølgen 1-4, 5-7, 8-10 uten gjentak: {trinnene}")
            return
        # Én post for hver trinngruppe skolen har: trinngruppen hører til en av skolens grupper, og skolen
        # har elever på trinnene i siste elevtall eller tall i siste periode. Regnet av skolefilens eget
        # elevtall og av linjene i mellomlageret.
        e = d["elever"] if isinstance(d["elever"], dict) else {}
        med_elever = e.get("trinn") if isinstance(e.get("trinn"), dict) else {}
        ventede = []
        for trinn in BIDRAG_TRINN:
            t = b.bidrag["alle"].get(("bidrag", trinn), {}).get(o, {}).get(b.bidragsiste[trinn])
            har_tall = t is not None and t[0] == "t"
            if regler.GRUPPE_FOR_TRINNGRUPPE[trinn] in grupper and (
                    har_tall or any(x in med_elever for x in regler.TRINNGRUPPER[trinn])):
                ventede.append(trinn)
        if trinnene != ventede:
            self.f("bidrag", f"skal ha én post for hver trinngruppe skolen har, {ventede}, har {trinnene}")
        for post in d["bidrag"]:
            trinn = post["trinn"]
            hvor = f"bidrag.{trinn}"
            if not self.nokler(hvor, post, ("trinn", "status", "periode", "v", "lav", "hoy", "n", "faktisk",
                                            "forventet", "historikk", "fordeling")):
                continue
            if regler.GRUPPE_FOR_TRINNGRUPPE[trinn] not in grupper:
                self.f(hvor, "skolen har ikke gruppen trinngruppen hører til")
            siste = b.bidragsiste[trinn]
            if post["periode"] != siste:
                self.f(hvor, f"perioden {post['periode']!r} er ikke siste periode {siste!r}")
            status = post["status"]
            if status in STATUS_MED_TALL:
                self.bidragstall(hvor, (status, post["v"], post["lav"], post["hoy"], post["n"]))
                for felt in ("faktisk", "forventet"):
                    if post[felt] is not None:
                        self.verdi(f"{hvor}.{felt}", post[felt], 1)
            elif status in ("ikke_beregnet", "privat"):
                if any(post[felt] is not None for felt in ("v", "lav", "hoy", "n", "faktisk", "forventet")):
                    self.f(hvor, f"status {status!r} skal ikke ha tall")
                if (status == "privat") != (b.sider[o]["eierform"] == "P"):
                    self.f(hvor, f"status {status!r} passer ikke med eierformen")
            else:
                self.f(hvor, f"ukjent status {status!r}")
            self.historikk(f"{hvor}.historikk", post["historikk"], siste)
            if self.nokler(f"{hvor}.fordeling", post["fordeling"], ("kommune", "fylke", "land", "like")):
                for omraade in ("kommune", "fylke", "land"):
                    self.telling(f"{hvor}.fordeling.{omraade}", post["fordeling"][omraade])
                self.telling(f"{hvor}.fordeling.like", post["fordeling"]["like"], null_ok=True)
                ford = post["fordeling"]
                if all(type(ford[x]) is list and len(ford[x]) == 4 for x in ("kommune", "fylke", "land")):
                    if not sum(ford["kommune"]) <= sum(ford["fylke"]) <= sum(ford["land"]) or sum(ford["kommune"]) < 1:
                        self.f(f"{hvor}.fordeling", "tellingene skal vokse fra kommune til land og telle skolen selv")

    # ---------------------------------------------------------- kommune, fylke og land

    def bidrag_omraade(self, bidrag, utvalg):
        if not self.liste("bidrag", bidrag):
            return
        rekke = [(t, u) for t in BIDRAG_TRINN for u in utvalg]
        sett = []
        for post in bidrag:
            if not self.nokler("bidrag", post, ("trinn", "utvalg", "status", "periode", "v", "lav", "hoy", "n", "historikk")):
                return
            sett.append((post["trinn"], post["utvalg"]))
        if sett != [x for x in rekke if x in sett]:
            self.f("bidrag", f"postene skal stå i rekkefølgen {rekke} uten gjentak, er {sett}")
            return
        for post in bidrag:
            hvor = f"bidrag.{post['trinn']}.{post['utvalg']}"
            siste = self.b.bidragsiste[post["trinn"]]
            if post["periode"] != siste:
                self.f(hvor, f"perioden {post['periode']!r} er ikke siste periode {siste!r}")
            if post["status"] in STATUS_MED_TALL:
                self.bidragstall(hvor, (post["status"], post["v"], post["lav"], post["hoy"], post["n"]))
            elif post["status"] == "ikke_beregnet":
                if any(post[felt] is not None for felt in ("v", "lav", "hoy", "n")):
                    self.f(hvor, "status «ikke_beregnet» skal ikke ha tall")
            else:
                self.f(hvor, f"status for et område skal være over, som, under eller ikke_beregnet, er {post['status']!r}")
            self.historikk(f"{hvor}.historikk", post["historikk"], siste)

    def bidragfordeling(self, ford):
        if self.nokler("bidragFordeling", ford, BIDRAG_TRINN):
            for trinn in BIDRAG_TRINN:
                self.telling(f"bidragFordeling.{trinn}", ford[trinn])

    def omraadetall(self, hvor, tall, enhetsslag, skoler=None, nr=None):
        """skoler er skolene med side i kommunen eller fylket. Med dem kontrolleres det at ingen tall for
        området lar leseren regne ut et skjermet skoletall, og at hver «x» har en grunn."""
        if not isinstance(tall, dict):
            self.f(hvor, "skal være et objekt")
            return
        for nk in self.tallnokler(hvor, tall):
            post = tall[nk.id]
            if self.nokler(f"{hvor}.{nk.id}", post, ("s",)):
                self.serie(f"{hvor}.{nk.id}", post["s"], nk, False, enhetsslag)
        if skoler is None:
            return
        enhet = enhetsslag.upper() + nr
        # Et områdetall skal være «x» når, og bare når, det gjør at et skjermet skoletall kan regnes ut. Regnet av
        # inndataene. tredelt() ser etter om ett av tre samlede og delte tall står åpent når de to andre gir det.
        skjermede = self.skjermede_enheter(enhetsslag.upper(), nr)
        for nid, post in tall.items():
            nk = self.nokkel.get(nid)
            if nk is None:
                continue
            for p, (c, _) in self._rader(post).items():
                self.teller["omraadeceller"] += 1
                er_x = type(c) is str and c == "x"
                if not (er_x or _tall(c)) or self.regel_x(nk, p, enhetsslag) or nk.ind in self.svar_ind:
                    continue
                grunn = self.grunn_til_x(nk, p, skjermede.get((nid, p)), enhet)
                if nk.id in self.deler and nk.ind in self.prosent_ind:
                    t = self.linje(nk.par, enhet, p)
                    if t[0] == "t" and self.roeper_del(nk, enhet, p, regler.avrund(t[1], nk.des)):
                        grunn = grunn or "områdets samlede tall viser hva den skjermede delen har"
                if nk.id in self.sporsmaal:
                    self.teller["sporsmaalsceller"] += 1
                    t = self.linje(nk.par, enhet, p)
                    if t[0] == "t" and self.roeper_svar(nk, enhet, p, regler.avrund(t[1], nk.des)):
                        grunn = grunn or "et skjermet spørsmål i tallet er da nesten kjent"
                    elif t[0] == "t" and not grunn and self.roeper_svarskole(nk, enhetsslag.upper(), nr, p, t):
                        grunn = "et skjermet spørsmål ved den ene skolen som ikke viser tallet, er da nesten kjent"
                if _tall(c) and grunn:
                    self.f(f"{hvor}.{nid}", f"{p}: tallet står åpent, men {grunn}. Et skjermet tall kan da regnes ut")
                if not grunn and (self.roeper_andre_del(nk, enhet, p) or any(
                        self._celle_i(tall, x.id, p) in ("s", "x") for x in self.sammen.get(nid, ()) if not self.kjent_liten(x, enhet, p))):
                    grunn = "en andel som hører sammen med den, vises ikke"
                    if _tall(c):
                        self.f(f"{hvor}.{nid}", f"{p}: tallet står åpent, men {grunn}. Den kan da regnes ut")
                n = self.nevner(nk, enhet, p) if nk.ind in self.andel_ind else None
                liten = n is not None and n < regler.MINSTE_NEVNER
                if liten and not er_x:
                    self.f(f"{hvor}.{nid}", f"{p}: andelen er regnet av {n} personer og skulle vært «x»")
                elif er_x and not (liten or grunn or self.lukket_del(tall, nid, p)):
                    self.f(f"{hvor}.{nid}", f"{p}: «x» uten grunn: {(skjermede.get((nid, p)) or [0])[0]} enheter i området er "
                           "skjermet, og ingen av dem kan regnes ut av områdets tall")
        self.tredelt(hvor, tall, enhetsslag, enhet)
        self.svarprosent(hvor, tall, enhetsslag, enhet, skoler)

    def kjent_liten(self, nk, enhet, periode):
        n = self.nevner(nk, enhet, periode)
        return n is not None and n < regler.MINSTE_NEVNER

    def _celle_i(self, tall, nid, periode):
        return self._rader(tall.get(nid) or {}).get(periode, (None, None))[0]

    def sumgrupper(self):
        """{nøkkel: nøklene som summerer til den} for utfallene av overgangene."""
        ut = {}
        for ind, utfall in regler.SUMGRUPPER.items():
            for nk in self.b.nokler:
                par = [f"{i}|{nk.variant}" for i in utfall]
                if nk.ind == ind and all(x in self.nokkel for x in par):
                    ut[nk.id] = par
        return ut

    def lukket_del(self, tall, nid, periode):
        """Sann når nøkkelen hører til et samlet tall med deler der ett av de andre også er lukket."""
        for samlet, deler in list(self.deler.items()) + list(self.sumgrupper().items()):
            tre = [samlet] + deler
            if nid in tre:
                andre = [self._celle_i(tall, x, periode) for x in tre if x != nid]
                if any(type(c) is str and c in "sx" for c in andre):
                    return True
        return False

    def tredelt(self, hvor, tall, enhetsslag, enhet):
        """Nøyaktig ett av tre kan ikke være lukket: det samlede tallet, studieforberedende og yrkesfag.

        For skoler gjelder det kildens skjerming og alle tall, også medianer: står det samlede tallet og den ene
        delen åpent mens den andre er skjermet, eller begge delene mens det samlede er skjermet, stopper
        bygget. Kilden har ingen slike tilfeller. For områder og for andeler teller også «x».
        """
        for samlet, deler in self.deler.items():
            if samlet not in tall:
                continue
            nk = self.nokkel[samlet]
            if enhetsslag != "S" and nk.ind in self.median_ind:
                continue
            for p in nk.perioder:
                if self.regel_x(nk, p, enhetsslag):
                    continue
                self.teller["tredelte"] += 1
                c, sfb, yrk = (self._celle_i(tall, x, p) for x in [samlet] + deler)

                l = [x == "s" or (x == "x" and (enhetsslag != "S" or nk.ind in self.andel_ind)) for x in (c, sfb, yrk)]
                galt = (l == [True, False, False] and (_tall(sfb) or _tall(yrk))) or (sum(l[1:]) == 1 and not l[0] and _tall(c))
                if galt:
                    self.f(f"{hvor}.{samlet}", f"{p}: nøyaktig ett av tallene for alle, studieforberedende og yrkesfag er lukket "
                           f"({c!r}, {sfb!r}, {yrk!r}), og kan regnes ut av de to andre")

        # Er tallet for en del lukket fordi et skjermet spørsmål ellers er nesten kjent, skal det samlede tallet og den
        # andre delen heller ikke gi det.
        for samlet, deler in self.deler.items():
            if samlet not in self.sporsmaal or samlet not in tall or not all(d in tall for d in deler):
                continue
            rader = [self._rader(tall[x]) for x in [samlet] + deler]
            for p in rader[0]:
                (c, n), *delene = (r.get(p, (None, None)) for r in rader)
                lukket = [i for i, x in enumerate(delene) if x[0] == "x"]
                if _tall(c) and n is not None and len(lukket) == 1 and _tall(delene[1 - lukket[0]][0]):
                    nid = deler[lukket[0]]
                    if regler.omraadet_roper_et_svar(c, n, [delene[1 - lukket[0]]], self.sporsmaal[nid][0],
                                                     self.svarene(self.nokkel[nid], enhet, p)[1]):
                        self.f(f"{hvor}.{samlet}", f"{p}: det samlede tallet og den ene delen gjør et skjermet spørsmål for {nid} nesten kjent")

        for samlet, utfall in self.sumgrupper().items():
            for p in self.nokkel[samlet].perioder if samlet in tall else ():
                celler = [self._celle_i(tall, x, p) for x in [samlet] + utfall]
                if sum(1 for c in celler if type(c) is str and c in "sx") == 1 and sum(1 for c in celler if _tall(c)) == len(celler) - 1:
                    self.f(f"{hvor}.{samlet}", f"{p}: nøyaktig ett av tallene {[samlet] + utfall} er lukket ({celler}), og kan regnes ut "
                           "av de andre")

    # ---------------------------------------------------------- mestringsnivå og tilbud

    def mestring(self, hvor, d, enhet, tall=None):
        """Fordelingene på mestringsnivå: hele eller ingenting, aldri for kommuner. Regnet etter av inndataene."""
        m = self.b.tilbud
        if not isinstance(d, dict):
            self.f(hvor, "skal være et objekt")
            return
        ventet = [nid for nid, (hoved, parene) in m.mestring.items()
                  if any(self.b.ekstra.get(par, {}).get(enhet) for par in parene)
                  and (len(enhet) != 9 or self.b.i_gruppe(enhet, self.b.nokkel[hoved].gruppe))]
        if list(d) != [nid for nid in m.mestring if nid in d] or any(nid not in ventet for nid in d) or (
                len(enhet) == 9 and list(d) != ventet):
            self.f(hvor, f"skal ha fordelingene enheten har linjer for, i oppsettets rekkefølge: {ventet}, har {list(d)}")
        for nid, post in d.items():
            if nid not in m.mestring or not self.nokler(f"{hvor}.{nid}", post, ("s",)):
                continue
            parene, perioder = m.mestring[nid][1], m.mestring_perioder[nid]
            if type(post["s"]) is not list or [r[0] if type(r) is list and len(r) == 3 else None for r in post["s"]] != perioder:
                self.f(f"{hvor}.{nid}", f"skal ha én rad [periode, fordeling, n] for hver av periodene {perioder}")
                continue
            for p, c, n in post["s"]:
                self.teller["fordelinger"] += 1
                linjer = [self.b.ekstra.get(par, {}).get(enhet, {}).get(p) or ("o",) for par in parene]
                tilstander = [t[0] for t in linjer]
                if type(c) is list:
                    if tilstander != ["t"] * len(parene) or len(c) != len(parene):
                        self.f(f"{hvor}.{nid}", f"{p}: fordelingen vises, men ikke alle nivåene er åpne i kilden")
                        continue
                    if c != [regler.avrund(t[1], 1) for t in linjer] or not all(type(x) is float for x in c) or not 98 < sum(c) < 102:
                        self.f(f"{hvor}.{nid}", f"{p}: andelene {c} er ikke lik kilden, eller summerer ikke til 100")
                    if not _heltall(n) or n != linjer[0][2] or n < regler.MINSTE_NEVNER:
                        self.f(f"{hvor}.{nid}", f"{p}: antallet er {n!r}, kilden har {linjer[0][2]!r}")
                    continue
                if n is not None:
                    self.f(f"{hvor}.{nid}", f"{p}: n skal være null når fordelingen ikke vises")
                if c is not None and c not in CELLETEGN:
                    self.f(f"{hvor}.{nid}", f"{p}: ukjent verdi {c!r}")
                elif ("s" in tilstander) != (c == "s") and not (c == "x" and enhet[0] == "F"):
                    self.f(f"{hvor}.{nid}", f"{p}: er {c!r}, men kilden har {tilstander}")
                elif c == "g" and (tall is None or self._celle_i(tall, nid, p) != "g"):
                    self.f(f"{hvor}.{nid}", f"{p}: «g» uten at hovedtallet har det")

    def tilbud(self, o, d):
        """Programområder, fag og SFO for en skole, sammenlignet med inndataene."""
        m, b = self.b.tilbud, self.b
        if not self.nokler("tilbud", d, ("programomraader", "fag", "sfo")):
            return
        grupper = b.grupper[o]

        def raa(ind, variant, periode):
            return b.ekstra.get((ind, variant), {}).get(o, {}).get(periode)
        omr = d["programomraader"]
        if omr is not None and self.nokler("tilbud.programomraader", omr, ("periode", "omraader")):
            if "vgs" not in grupper or omr["periode"] != m.omr_periode:
                self.f("tilbud.programomraader", "skolen har ikke videregående, eller feil periode")
            ventet = {}
            for ind, (kode, navn, trinn, program) in m.omraader.items():
                t = raa(ind, trinn, m.omr_periode)
                if t is not None and t[0] == "t" and t[1] > 0:
                    ventet[kode] = [kode, navn, trinn, program]
            if type(omr["omraader"]) is not list or sorted(omr["omraader"], key=str) != sorted(ventet.values(), key=str):
                self.f("tilbud.programomraader", "skal ha nøyaktig områdene med elever, uten antall: "
                       f"{list(ventet.values())[:4]}, har {str(omr['omraader'])[:200]}")
            else:
                rekke = [(regler.VGS_TRINN.index(x[2]), b.programrekke.index(x[3]), regler.sorteringsnokkel(x[1])) for x in omr["omraader"]]
                if rekke != sorted(rekke):
                    self.f("tilbud.programomraader", "skal stå etter trinn, utdanningsprogram og navn")
        fag = d["fag"]
        if (fag is not None) != ("u" in grupper):
            self.f("tilbud.fag", "skal finnes nøyaktig for skoler med ungdomstrinn")
        elif fag is not None and self.nokler("tilbud.fag", fag, ("periode",) + tuple(gid for gid, _ in m.faggrupper)):
            et = b.elevtall(o, b.gs_siste, "gs")
            faa = et is not None and sum(et[t] for t in regler.U_TRINN) < regler.MINSTE_ELEVER_VIST
            for gid, fagene in m.faggrupper:
                linjer = {navn: raa(ind, m.fagvariant, m.fag_periode) for ind, navn in fagene}
                if all(t is None for t in linjer.values()):
                    if fag[gid] is not None:
                        self.f(f"tilbud.fag.{gid}", "skal være null når kilden ikke har noen linje for skolen")
                elif faa or fag[gid] == "x":
                    if not faa or fag[gid] != "x":
                        self.f(f"tilbud.fag.{gid}", f"er {fag[gid]!r}. Fagene er «x» når, og bare når, færre enn "
                               f"{regler.MINSTE_ELEVER_VIST} elever går på 8.–10. trinn")
                elif self.nokler(f"tilbud.fag.{gid}", fag[gid], ("har", "ingen")):
                    for felt, test in (("har", lambda v: v > 0), ("ingen", lambda v: v == 0)):
                        ventet = [navn for navn, t in linjer.items() if t is not None and t[0] == "t" and test(t[1])]
                        if fag[gid][felt] != ventet:
                            self.f(f"tilbud.fag.{gid}.{felt}", f"er {fag[gid][felt]!r}, kilden gir {ventet}. Bare navn, aldri antall")
        sfo = d["sfo"]
        if sfo is not None and self.nokler("tilbud.sfo", sfo, ("periode", "pris", "timer", "barn")):
            for del_, parene in (("pris", m.sfo_pris), ("timer", m.sfo_timer)):
                if not self.nokler(f"tilbud.sfo.{del_}", sfo[del_], tuple(felt for felt, _ in parene)):
                    continue
                for felt, par in parene:
                    t, c = raa(*par, m.sfo_periode), sfo[del_][felt]
                    ventet = t[1] if t is not None and t[0] == "t" else "u" if t is not None and t[0] == "u" else None
                    if c != ventet or not (c is None or c == "u" or _heltall(c)):
                        self.f(f"tilbud.sfo.{del_}.{felt}", f"er {c!r}, kilden gir {ventet!r}")
            t, c = raa(*m.sfo_barn, m.sfo_periode), sfo["barn"]
            ventet = None if t is None or t[0] != "t" else t[1] if t[1] >= regler.MINSTE_ELEVER_VIST else "x"
            if c != ventet or not (c is None or c == "x" or _heltall(c)):
                self.f("tilbud.sfo.barn", f"er {c!r}, skulle vært {ventet!r}")
        elif sfo is None and any(raa(*par, m.sfo_periode) is not None for _, par in m.sfo_pris + m.sfo_timer):
            self.f("tilbud.sfo", "er null, men kilden har linjer for skolen")

    def skoleliste(self, skoler, ventet, med_kommune):
        """Tabellen med skoler i en kommune eller et fylke. ventet er organisasjonsnumrene som skal stå der."""
        b = self.b
        if not self.liste("skoler", skoler):
            return
        felt = ("orgnr", "navn", "grupper", "eierform", "egen", "elever", "bidrag", "t") + (("kommune",) if med_kommune else ())
        funnet = []
        for rad in skoler:
            if not self.nokler("skoler", rad, felt, valgfrie=("eleverVgs",)):
                return
            o = rad["orgnr"]
            if not self.orgnr("skoler", o):
                continue
            funnet.append(o)
            hvor = f"skoler.{o}"
            s = b.sider[o]
            grupper = b.grupper[o]
            gs = "b" in grupper or "u" in grupper
            if rad["navn"] != s["navn"] or rad["eierform"] != s["eierform"] or type(rad["egen"]) is not bool:
                self.f(hvor, "navn, eierform eller egen stemmer ikke med registeret")
            self.grupper(f"{hvor}.grupper", rad["grupper"], o)
            self.antall(f"{hvor}.elever", rad["elever"])
            # «eleverVgs» er et tillegg for skoler med både grunnskole og videregående: «elever» er da
            # grunnskolens elevtall, og «eleverVgs» elevtallet i videregående.
            kombinert = gs and "vgs" in grupper
            if ("eleverVgs" in rad) != kombinert:
                self.f(hvor, "«eleverVgs» skal finnes nøyaktig for skoler med både grunnskole og videregående")
            elif kombinert:
                self.antall(f"{hvor}.eleverVgs", rad["eleverVgs"])
                if list(rad).index("eleverVgs") != list(rad).index("elever") + 1:
                    self.f(hvor, "«eleverVgs» skal stå rett etter «elever»")
            if o in self.skolefelt:
                egen, e_gs, e_vgs = self.skolefelt[o]
                if rad["egen"] != egen:
                    self.f(hvor, f"egen er {rad['egen']!r}, skolefilen har {egen!r}")
                if rad["elever"] != (e_gs if gs else e_vgs):
                    self.f(hvor, f"elever er {rad['elever']!r}, skolefilen har {(e_gs if gs else e_vgs)!r}")
                if kombinert and rad.get("eleverVgs") != e_vgs:
                    self.f(hvor, f"eleverVgs er {rad.get('eleverVgs')!r}, skolefilen har {e_vgs!r}")
            if med_kommune and rad["kommune"] != s["kommune"]:
                self.f(hvor, "kommunen stemmer ikke med registeret")
            if not isinstance(rad["bidrag"], dict) or list(rad["bidrag"]) != [t for t in BIDRAG_TRINN if t in rad["bidrag"]] \
                    or any(v not in STATUS for v in rad["bidrag"].values()):
                self.f(f"{hvor}.bidrag", f"skal være trinngruppe og status, er {rad['bidrag']!r}")
            elif rad["bidrag"] != b.bstatus[o]:
                self.f(f"{hvor}.bidrag", "stemmer ikke med skolefilen")
            ventede = [nk.id for nk in b.t_nokler(grupper)]
            if not isinstance(rad["t"], dict) or list(rad["t"]) != ventede:
                self.f(f"{hvor}.t", "skal ha alle hovedtall og listetall for skolens grupper, i oppsettets rekkefølge")
                continue
            for nid, celle in rad["t"].items():
                nk = self.nokkel[nid]
                self.rad(f"{hvor}.t.{nid}", celle, nk, nk.siste, True, "S")
                self.samme_som_skolefilen(f"{hvor}.t.{nid}", o, nid, celle)
        if sorted(funnet) != sorted(ventet):
            self.f("skoler", "listen har ikke nøyaktig skolene med side i området")
        nokler = [(regler.sorteringsnokkel(b.sider[o]["navn"]), o) for o in funnet]
        if nokler != sorted(nokler):
            self.f("skoler", "skolene er ikke sortert på navn")

    def samme_som_skolefilen(self, hvor, o, nid, rad):
        """Raden i en tabell eller liste skal være lik siste periode i skolefilen."""
        if o not in self.siste or type(rad) is not list or len(rad) != 3:
            return
        self.teller["tabellceller"] += 1
        i_fil = self.siste[o].get(nid)
        if i_fil is not None:
            if rad != i_fil or type(rad[1]) is not type(i_fil[1]):
                self.f(hvor, f"er {rad}, skolefilen har {i_fil}")
        elif not (rad[1] is None or (type(rad[1]) is str and rad[1] in ("g", "x"))) or rad[2] is not None:
            self.f(hvor, f"er {rad}, men skolefilen har ikke tallet")

    def andre_navn(self, v):
        if not self.liste("andreNavn", v):
            return
        for post in v:
            if self.nokler("andreNavn", post, ("navn", "sprak")):
                self.tekst("andreNavn.navn", post["navn"], navnefelt=True)
                self.tekst_eller_null("andreNavn.sprak", post["sprak"])

    def kommune(self, nr, d):
        b = self.b
        if not self.nokler("filen", d, ("nr", "navn", "andreNavn", "fylke", "tall", "bidrag", "bidragFordeling", "skoler")):
            return
        k = b.kommuner.get(nr)
        if k is None or d["nr"] != nr or d["navn"] != k["navn"]:
            self.f("nr", "kommunen stemmer ikke med registeret eller filnavnet")
            return
        self.tekst("navn", d["navn"], navnefelt=True)
        self.andre_navn(d["andreNavn"])
        self.fylkepost("fylke", d["fylke"])
        if isinstance(d["fylke"], dict) and d["fylke"].get("nr") != k["fylke"]:
            self.f("fylke", "fylket stemmer ikke med registeret")
        self.omraadetall("tall", d["tall"], "K", b.i_kommune.get(nr, []), nr)
        self.bidrag_omraade(d["bidrag"], ("off",))
        self.bidragfordeling(d["bidragFordeling"])
        self.skoleliste(d["skoler"], b.i_kommune.get(nr, []), med_kommune=False)

    def ford(self, ford):
        if not self.nokler("ford", ford, regler.ALLE_GRUPPER):
            return
        for gruppe in regler.ALLE_GRUPPER:
            ventet = [nk.id for nk in self.b.nokler if nk.gruppe == gruppe]
            if not isinstance(ford[gruppe], dict) or list(ford[gruppe]) != ventet:
                self.f(f"ford.{gruppe}", "skal ha alle nøklene for gruppen, i oppsettets rekkefølge")
                continue
            for nid, v in ford[gruppe].items():
                self.fordeling(f"ford.{gruppe}.{nid}", v, self.nokkel[nid].des)

    def utdanningsprogram(self, d, nr):
        """De videregående skolene i fylket med programområdene sine, regnet ut på nytt av linjene i mellomlageret."""
        b, m = self.b, self.b.tilbud
        vgs = [o for o in b.i_fylke.get(nr, []) if "vgs" in b.grupper[o]]
        if not vgs:
            if d is not None:
                self.f("utdanningsprogram", "skal være null når fylket ikke har videregående skoler med side")
            return
        if not self.nokler("utdanningsprogram", d, ("periode", "skoler", "uten")):
            return
        ventet = {}
        for ind, (_, navn, trinn, program) in m.omraader.items():
            for o in vgs:
                t = b.ekstra.get((ind, trinn), {}).get(o, {}).get(m.omr_periode)
                if t is not None and t[0] == "t" and t[1] > 0:
                    ventet.setdefault(o, []).append([program, trinn, navn])
        if d["periode"] != m.omr_periode or [x[0] for x in d["skoler"]] != [o for o in vgs if o in ventet] \
                or d["uten"] != [o for o in vgs if o not in ventet]:
            self.f("utdanningsprogram", "skal ha alle de videregående skolene i fylket én gang, med eller uten programområder")
        for o, omr in d["skoler"]:
            if sorted(omr) != sorted(ventet.get(o, [])):
                self.f("utdanningsprogram", f"{o}: skal ha nøyaktig områdene med elever, uten antall, har {str(omr)[:200]}")

    def fylke(self, nr, d):
        b = self.b
        if not self.nokler("filen", d, ("nr", "navn", "andreNavn", "kommuner", "tall", "mestring", "gjennomforing",
                                        "utdanningsprogram", "bidrag", "bidragFordeling", "ford", "skoler")):
            return
        f = b.fylker.get(nr)
        if f is None or d["nr"] != nr or d["navn"] != f["navn"]:
            self.f("nr", "fylket stemmer ikke med registeret eller filnavnet")
            return
        self.tekst("navn", d["navn"], navnefelt=True)
        self.andre_navn(d["andreNavn"])
        if self.liste("kommuner", d["kommuner"]):
            ventet = sorted((regler.sorteringsnokkel(k["navn"]), k["nr"]) for k in b.kommuner.values() if k["fylke"] == nr)
            funnet = []
            for post in d["kommuner"]:
                if self.nokler("kommuner", post, ("nr", "navn", "skoler")):
                    k = b.kommuner.get(post["nr"])
                    if k is None or k["navn"] != post["navn"] or post["skoler"] != len(b.i_kommune.get(post["nr"], [])) \
                            or not _heltall(post["skoler"]):
                        self.f("kommuner", f"{post!r} stemmer ikke med registeret eller antallet skoler med side")
                    else:
                        funnet.append((regler.sorteringsnokkel(k["navn"]), k["nr"]))
            if funnet != ventet:
                self.f("kommuner", "skal ha alle kommunene i fylket, sortert på navn")
        self.omraadetall("tall", d["tall"], "f" if nr in self.en_kommune else "F", b.i_fylke.get(nr, []), nr)
        self.mestring("mestring", d["mestring"], "F" + nr)
        self.gjennomforing(d["gjennomforing"], nr)
        self.utdanningsprogram(d["utdanningsprogram"], nr)
        self.bidrag_omraade(d["bidrag"], ("off", "priv"))
        # Samletallet for private skoler krever minst fem private skoler med trinnene og side i fylket.
        for post in d["bidrag"] if isinstance(d["bidrag"], list) else []:
            if isinstance(post, dict) and post.get("utvalg") == "priv":
                antall = sum(1 for rad in d["skoler"] if isinstance(rad, dict) and rad.get("eierform") == "P"
                             and post.get("trinn") in (rad.get("bidrag") or {}))
                if antall < regler.MINSTE_PRIVATE:
                    self.f(f"bidrag.{post.get('trinn')}.priv", f"samletallet for private skoler vises, men bare {antall} private skoler "
                           "med trinnene har side i fylket")
        self.bidragfordeling(d["bidragFordeling"])
        self.ford(d["ford"])
        self.skoleliste(d["skoler"], b.i_fylke.get(nr, []), med_kommune=True)

    def land(self, d):
        if not self.nokler("filen", d, ("tall", "utvalg", "mestring", "tilbud", "gjennomforing", "bidrag", "bidragFordeling",
                                        "ford")):
            return
        self.mestring("mestring", d["mestring"], "I")
        if isinstance(d["mestring"], dict) and list(d["mestring"]) != list(self.b.tilbud.mestring):
            self.f("mestring", "landet skal ha alle fordelingene")
        if d["tilbud"] != self.b.tilbud.tilbud_land():
            self.f("tilbud", "stemmer ikke med inndataene")
        self.gjennomforing(d["gjennomforing"], None)
        self.omraadetall("tall", d["tall"], "I")
        if isinstance(d["tall"], dict) and list(d["tall"]) != [nk.id for nk in self.b.nokler]:
            self.f("tall", "landet skal ha alle nøklene i oppsettet")
        if self.nokler("utvalg", d["utvalg"], ("off", "priv")):
            for utvalg in ("off", "priv"):
                self.omraadetall(f"utvalg.{utvalg}", d["utvalg"][utvalg], "I")
        self.bidrag_omraade(d["bidrag"], ("off", "priv"))
        self.bidragfordeling(d["bidragFordeling"])
        self.ford(d["ford"])

    def gjennomforing(self, d, nr):
        """Tallene fra SSB for et fylke (nr) eller landet (None), sammenlignet med linjene i mellomlageret."""
        g = self.b.gjennomforing
        post = g.kobling.get(nr)
        if nr is not None and post is None:
            if d is not None:
                self.f("gjennomforing", "skal være null for et fylke uten tall fra SSB")
            return
        if not self.nokler("gjennomforing", d, ("tekster", "omraader")) or not self.liste("gjennomforing.tekster", d["tekster"]) \
                or not self.liste("gjennomforing.omraader", d["omraader"]):
            return
        for t in d["tekster"]:
            self.tekst("gjennomforing.tekster", t)
        ventet = [("Hele landet", "I", g.perioder)] if nr is None else [(x["navn"], x["enhet"], x["kull"]) for x in post["ssb"]]
        if [x.get("navn") for x in d["omraader"]] != [x[0] for x in ventet]:
            self.f("gjennomforing.omraader", f"skal være {[x[0] for x in ventet]}")
            return
        for omr, (navn, enhet, kull) in zip(d["omraader"], ventet):
            hvor = f"gjennomforing.{navn}"
            if not self.nokler(hvor, omr, ("navn", "tall")) or not self.nokler(f"{hvor}.tall", omr["tall"], [
                    f"{i}|{v}" for i in g.inder for v in g.varianter]):
                continue
            for nid, serie in omr["tall"].items():
                linjer = self.b.ekstra.get(tuple(nid.split("|")), {}).get(enhet, {})
                fasit = [[p, regler.avrund(linjer[p][1], 1), linjer[p][2]] for p in kull]
                self.teller["ssb_celler"] += len(kull)
                if serie != {"s": fasit} or not all(_tall(v) and 0 <= v <= 100 and _heltall(n) and n > 0 for _, v, n in fasit):
                    self.f(f"{hvor}.{nid}", f"er {str(serie)[:200]}, SSB har {fasit}")

    # ---------------------------------------------------------- liste, søk og meta

    def listefil(self, gruppe, d):
        b = self.b
        if not self.nokler("filen", d, ("gruppe", "kolonner", "periode", "egne", "skoler")):
            return
        if d["gruppe"] != gruppe:
            self.f("gruppe", "stemmer ikke med filnavnet")
        kolonner = d["kolonner"]
        if not self.liste("kolonner", kolonner):
            return
        nokler = []
        for nid in kolonner:
            nk = self.nokkel.get(nid)
            if nk is None or not b.ind[nk.ind]["liste"] or nk.visrolle != "hoved" or nk.gruppe not in (gruppe, "gs") \
                    or (nk.gruppe == "gs" and gruppe == "vgs"):
                self.f("kolonner", f"{nid!r} er ikke en hovedvariant med liste for gruppen")
                return
            nokler.append(nk)
        ventet = [nk.id for nk in b.nokler if b.ind[nk.ind]["liste"] and nk.visrolle == "hoved"
                  and (nk.gruppe == gruppe or (nk.gruppe == "gs" and gruppe != "vgs"))]
        if kolonner != ventet:
            self.f("kolonner", "skal være alle nøkler med liste som er hovedvariant for gruppen, i oppsettets rekkefølge")
        if d["periode"] != {nk.id: nk.siste for nk in nokler} or (isinstance(d["periode"], dict) and list(d["periode"]) != kolonner):
            self.f("periode", "skal ha siste periode for hver kolonne, i kolonnenes rekkefølge")
        if d["egne"] != sorted(o for o, s in b.sider.items() if b.eiermonster.search(regler.registernavn(s)) and gruppe in b.grupper[o]):
            self.f("egne", "skal være organisasjonsnumrene til skolene i gruppen som treffer mønsteret i oppsett/eier.json, sortert")
        if not self.liste("skoler", d["skoler"]):
            return
        funnet = []
        for rad in d["skoler"]:
            if type(rad) is not list or len(rad) != 7:
                self.f("skoler", "raden skal være [orgnr, navn, kommunenr, eierform, elevtall, celler, antall]")
                continue
            o = rad[0]
            if not self.orgnr("skoler", o):
                continue
            funnet.append(o)
            s = b.sider[o]
            if rad[1] != s["navn"] or rad[2] != s["kommune"] or rad[3] != s["eierform"]:
                self.f(f"skoler.{o}", "navn, kommune eller eierform stemmer ikke med registeret")
            self.antall(f"skoler.{o} elevtall", rad[4])
            if o in self.skolefelt and rad[4] != self.skolefelt[o][2 if gruppe == "vgs" else 1]:
                self.f(f"skoler.{o}", f"elevtallet er {rad[4]!r}, skolefilen har {self.skolefelt[o][2 if gruppe == 'vgs' else 1]!r}")
            if type(rad[5]) is not list or type(rad[6]) is not list or len(rad[5]) != len(nokler) or len(rad[6]) != len(nokler):
                self.f(f"skoler.{o}", "celler og antall skal ha ett ledd for hver kolonne")
                continue
            for nk, c, n in zip(nokler, rad[5], rad[6]):
                self.rad(f"skoler.{o}.{nk.id}", [nk.siste, c, n], nk, nk.siste, True, "S")
                self.samme_som_skolefilen(f"skoler.{o}.{nk.id}", o, nk.id, [nk.siste, c, n])
        if funnet != [o for o in b.navnerekke if gruppe in b.grupper[o]]:
            self.f("skoler", "skal ha alle skolene i gruppen, sortert på navn og så organisasjonsnummer")

    def sok(self, d):
        b = self.b
        if not self.nokler("filen", d, ("skoler", "kommuner", "fylker", "registernavn")):
            return
        if d["registernavn"] != {p["orgnr"]: p["registernavn"] for p in b.tekster.visningsnavn if p["orgnr"] in b.sider}:
            self.f("registernavn", "skal ha registernavnet til skolene som vises med et annet navn")
        ventet = [[o, b.sider[o]["navn"], b.sider[o]["kommune"], regler.gruppetegn(b.grupper[o]), b.sider[o]["eierform"]]
                  for o in sorted(b.sider, key=lambda o: (regler.sorteringsnokkel(b.sider[o]["navn"]), o))]
        if d["skoler"] != ventet:
            self.f("skoler", "skal være alle skolene med side som [orgnr, navn, kommunenr, grupper, eierform], sortert på navn")
        kommuner = sorted(b.kommuner.values(), key=lambda k: (regler.sorteringsnokkel(k["navn"]), k["nr"]))
        if d["kommuner"] != [[k["nr"], k["navn"], k["fylke"]] for k in kommuner]:
            self.f("kommuner", "skal være alle kommunene som [nr, navn, fylkenr], sortert på navn")
        if d["fylker"] != [[nr, b.fylker[nr]["navn"]] for nr in sorted(b.fylker)]:
            self.f("fylker", "skal være alle fylkene som [nr, navn]")

    def meta(self, d):
        b = self.b
        if not self.nokler("filen", d, ("proveversjon", "hentet", "versjon", "eier", "kilder", "antall", "deler", "merker",
                                        "variantnavn", "grupper", "celletekst", "fylker", "ind", "bidrag", "mestring", "tilbud",
                                        "gjennomforing", "fellesForbehold")):
            return
        if type(d["proveversjon"]) is not bool:
            self.f("proveversjon", "skal være sann eller usann")
        if not (isinstance(d["versjon"], str) and _VERSJON.fullmatch(d["versjon"])):
            self.f("versjon", f"skal være 12 heksadesimale tegn, er {d['versjon']!r}")
        if self.nokler("eier", d["eier"], ("navn", "bunntekst", "skoletekst", "skoler")):
            if d["eier"]["skoler"] != sorted(o for o, felt in self.skolefelt.items() if felt[0]):
                self.f("eier.skoler", "skal være organisasjonsnumrene til skolene der «egen» er sann, sortert")
            for felt in ("navn", "bunntekst", "skoletekst"):
                self.tekst(f"eier.{felt}", d["eier"][felt])
        datoer = []
        if self.liste("kilder", d["kilder"]) and d["kilder"]:
            for k in d["kilder"]:
                if self.nokler("kilder", k, ("id", "navn", "utgiver", "hentet", "versjon", "lisens")):
                    if self.nokler("kilder.lisens", k["lisens"], ("navn", "lenke")):
                        self.tekst("kilder.lisens.navn", k["lisens"]["navn"])
                        if not (isinstance(k["lisens"]["lenke"], str) and _NETT.fullmatch(k["lisens"]["lenke"])):
                            self.f("kilder.lisens.lenke", "skal være en nettadresse")
                    for felt in ("id", "navn", "utgiver"):
                        self.tekst(f"kilder.{felt}", k[felt])
                    self.tekst_eller_null("kilder.versjon", k["versjon"])
                    if not (isinstance(k["hentet"], str) and _DATO.fullmatch(k["hentet"])):
                        self.f("kilder.hentet", f"skal være en dato, er {k['hentet']!r}")
                    else:
                        datoer.append(k["hentet"])
        else:
            self.f("kilder", "skal ha minst én kilde")
        if not datoer or d["hentet"] != max(datoer):
            self.f("hentet", "skal være den nyeste datoen en kilde ble hentet")
        if self.nokler("antall", d["antall"], ("skoler", "b", "u", "vgs", "kommuner", "fylker")):
            a = d["antall"]
            if a["skoler"] != len(b.sider) or any(a[g] != len(b.medlemmer[g]) for g in regler.GRUPPER) \
                    or not all(_heltall(v) for v in a.values()):
                self.f("antall", "stemmer ikke med skolene som har side")
        if self.liste("deler", d["deler"]):
            for post in d["deler"]:
                if self.nokler("deler", post, ("id", "navn", "ingress")):
                    self.tekst("deler.id", post["id"])
                    self.tekst("deler.navn", post["navn"])
                    self.tekst("deler.ingress", post["ingress"], tom_ok=True)
        for felt in ("merker", "variantnavn", "celletekst"):
            if not isinstance(d[felt], dict) or not all(isinstance(v, str) and v for v in d[felt].values()):
                self.f(felt, "skal være et objekt med tekster")
        if isinstance(d["celletekst"], dict) and list(d["celletekst"]) != ["s", "u", "g", "x", "null"]:
            self.f("celletekst", "skal ha tekst for s, u, g, x og null")
        if self.nokler("grupper", d["grupper"], regler.ALLE_GRUPPER):
            for g, post in d["grupper"].items():
                if self.nokler(f"grupper.{g}", post, ("navn", "flertall")):
                    self.tekst(f"grupper.{g}.navn", post["navn"])
                    self.tekst(f"grupper.{g}.flertall", post["flertall"])
        if d["fylker"] != [{"nr": nr, "navn": b.fylker[nr]["navn"], "skoler": len(b.i_fylke.get(nr, []))}
                           for nr in sorted(b.fylker)]:
            self.f("fylker", "skal være alle fylkene med antall skoler med side")
        if not isinstance(d["ind"], dict) or list(d["ind"]) != list(b.ind):
            self.f("ind", "skal inneholde nøyaktig indikatorene i oppsettet, i oppsettets rekkefølge")
        else:
            varianter_brukt = set()
            for i, post in d["ind"].items():
                hvor = f"ind.{i}"
                if not self.nokler(hvor, post, ("navn", "kort", "forklaring", "enhet", "des", "lavBedre", "del", "rang",
                                                "rolle", "til", "nivaa", "liste", "merke", "vis", "kilde", "nBetyr",
                                                "forbehold", "aarForbehold", "perioder", "siste", "land")):
                    continue
                for felt in ("navn", "kort", "forklaring", "enhet", "del", "rang", "kilde"):
                    self.tekst(f"{hvor}.{felt}", post[felt])
                for felt in ("rolle", "til", "nBetyr"):
                    self.tekst_eller_null(f"{hvor}.{felt}", post[felt])
                if type(post["des"]) is not int or not 0 <= post["des"] <= 3:
                    self.f(f"{hvor}.des", "skal være et antall desimaler")
                if post["lavBedre"] not in (True, False, None) or type(post["liste"]) is not bool:
                    self.f(hvor, "lavBedre og liste skal være sann eller usann")
                if post["nivaa"] not in (None, "snitt", "intervall", "andel"):
                    self.f(f"{hvor}.nivaa", "ukjent nivåregel")
                if not (isinstance(post["merke"], list) and all(m in d["merker"] for m in post["merke"])):
                    self.f(f"{hvor}.merke", "merkene skal stå i «merker»")
                if not (isinstance(post["forbehold"], list) and all(isinstance(t, str) and t for t in post["forbehold"])) \
                        or len(set(post["forbehold"])) != len(post["forbehold"]) or len(post["forbehold"]) > 3:
                    self.f(f"{hvor}.forbehold", "skal være en liste med høyst tre ulike tekster")
                if not (isinstance(post["aarForbehold"], dict) and all(
                        isinstance(p, str) and _PERIODE.fullmatch(p) and isinstance(t, list) and t
                        and all(isinstance(x, str) and x for x in t) for p, t in post["aarForbehold"].items())):
                    self.f(f"{hvor}.aarForbehold", "skal være periode og en liste med tekster")
                ventede = [nk for nk in b.nokler if nk.ind == i]
                if not isinstance(post["perioder"], dict) or post["perioder"] != {nk.variant: nk.perioder for nk in ventede} \
                        or list(post["perioder"]) != [nk.variant for nk in ventede]:
                    self.f(f"{hvor}.perioder", "skal ha periodene med landstall for hver variant i oppsettet")
                if post["siste"] != {nk.variant: nk.siste for nk in ventede}:
                    self.f(f"{hvor}.siste", "skal ha siste periode med landstall for hver variant")
                if post["land"] != {nk.variant: self.landstall(nk) for nk in ventede} or None in post["land"].values():
                    self.f(f"{hvor}.land", "skal ha landets tall i siste periode for hver variant")
                varianter_brukt.update(nk.variant for nk in ventede)
                if post["del"] not in [x.get("id") for x in d["deler"] if isinstance(x, dict)]:
                    self.f(f"{hvor}.del", "delen finnes ikke")
            if isinstance(d["variantnavn"], dict):
                mangler = sorted(varianter_brukt - set(d["variantnavn"]))
                if mangler:
                    self.f("variantnavn", f"mangler navn på variantene {', '.join(mangler)}")
        if self.nokler("mestring", d["mestring"], ("navn", "forklaring", "nBetyr", "merke", "nivaaer", "perioder", "siste", "land",
                                                   "kilde", "forbehold", "aarForbehold")):
            if list(d["mestring"]["nivaaer"]) != list(b.tilbud.mestring) or list(d["mestring"]["land"]) != list(b.tilbud.mestring) \
                    or any(m not in d["merker"] for m in d["mestring"]["merke"]):
                self.f("mestring", "nivaaer og land skal ha alle fordelingene, og merkene skal stå i «merker»")
        if self.nokler("tilbud", d["tilbud"], ("programomraader", "fag", "sfo")):
            for navn, felt in (("programomraader", ("utdanningsprogram",)), ("fag", ("grupper",)), ("sfo", ("pris", "timer", "barn"))):
                post = d["tilbud"][navn]
                if self.nokler(f"tilbud.{navn}", post, ("navn", "forklaring", "periode") + felt + ("kilde", "forbehold")
                               + (("medianForbehold",) if navn == "sfo" else ())):
                    for x in ("navn", "forklaring", "kilde"):
                        self.tekst(f"tilbud.{navn}.{x}", post[x])
        g = d["gjennomforing"]
        if self.nokler("gjennomforing", g, ("navn", "forklaring", "ind", "variantnavn", "perioder", "periodenavn", "siste", "land", "kilde",
                                            "lenke", "lisens", "forbehold")):
            for x in ("navn", "forklaring", "kilde", "lenke"):
                self.tekst(f"gjennomforing.{x}", g[x])
            if "Statistisk sentralbyrå" not in g["kilde"] or g["lisens"]["navn"] not in g["kilde"]:
                self.f("gjennomforing.kilde", "skal nevne Statistisk sentralbyrå og lisensen")
            if g["siste"] != g["perioder"][-1] or list(g["periodenavn"]) != g["perioder"]:
                self.f("gjennomforing", "siste skal være det nyeste kullet, og alle kullene skal ha navn")
            for i, post in g["ind"].items():
                if self.nokler(f"gjennomforing.ind.{i}", post, ("navn", "kort", "forklaring", "enhet", "des", "lavBedre", "nBetyr", "forbehold",
                                                                "aarForbehold")):
                    for x in ("navn", "kort", "forklaring", "nBetyr"):
                        self.tekst(f"gjennomforing.ind.{i}.{x}", post[x])
                    if len(post["forbehold"]) > 3:
                        self.f(f"gjennomforing.ind.{i}.forbehold", "skal ha høyst tre tekster")
        if not isinstance(d["fellesForbehold"], dict) or not all(isinstance(t, str) and t for t in d["fellesForbehold"].values()):
            self.f("fellesForbehold", "skal være et objekt med tekster")
        if self.nokler("bidrag", d["bidrag"], ("perioder", "siste", "enhet", "kilde", "forbehold")):
            bd = d["bidrag"]
            if bd["perioder"] != b.bidragperioder or bd["siste"] != b.bidragsiste or list(bd["perioder"]) != list(BIDRAG_TRINN):
                self.f("bidrag", "perioder og siste skal gjelde landstallet for offentlige skoler")
            if not isinstance(bd["enhet"], dict) or list(bd["enhet"]) != list(BIDRAG_TRINN):
                self.f("bidrag.enhet", "skal ha enhet for 1-4, 5-7 og 8-10")
            self.tekst("bidrag.kilde", bd["kilde"])
            if not (isinstance(bd["forbehold"], list) and all(isinstance(t, str) and t for t in bd["forbehold"])):
                self.f("bidrag.forbehold", "skal være en liste med tekster")

    # ---------------------------------------------------------- inngang

    def fil(self, sti, obj):
        """Kontrollerer én fil. sti er den relative stien, obj det som skal skrives."""
        self.sti = sti
        mappe, _, navn = sti.rpartition("/")
        stamme = navn[:-5] if navn.endswith(".json") else navn
        if mappe == "skole":
            self.skole(stamme, obj)
        elif mappe == "kommune":
            self.kommune(stamme, obj)
        elif mappe == "fylke":
            self.fylke(stamme, obj)
        elif mappe == "liste" and stamme in regler.GRUPPER:
            self.listefil(stamme, obj)
        elif sti == "land.json":
            self.land(obj)
        elif sti == "sok.json":
            self.sok(obj)
        elif sti == "meta.json":
            self.meta(obj)
        else:
            self.f("filen", "står ikke i datakontrakten")


def ventede_filer(bygg):
    """Stiene bygget skal skrive: én fil per skole med side, kommune og fylke, og de faste filene."""
    return sorted([f"skole/{o}.json" for o in bygg.sider] + [f"kommune/{nr}.json" for nr in bygg.kommuner]
                  + [f"fylke/{nr}.json" for nr in bygg.fylker] + [f"liste/{g}.json" for g in regler.GRUPPER]
                  + ["land.json", "sok.json", "meta.json"])


def tekster_i(data):
    """Alle tekster (nøkler og verdier) i en fil med JSON, hentet rett fra bytene."""
    ut = set()
    for raa in set(_JSONTEKST.findall(data)):
        ut.add(raa.decode("utf-8") if b"\\" not in raa else _avkod(raa))
    return ut


def _avkod(raa):
    return json.loads(b'"' + raa + b'"')


def kontroller_innhold(byte, bygg, form):
    """Det som aldri skal stå i filene (datakontrakten punkt 9). Gir [(kontroll, grunnlag, avvik)].

    byte er {relativ sti: byte}, form er formkontrollen som har gått gjennom de samme filene.
    """
    ut = []
    # Krøllalfa: i selve bytene, så ingenting slipper unna (også e-postadresser).
    avvik = [sti for sti in sorted(byte) if b"@" in byte[sti] or b"\\u0040" in byte[sti].lower()]
    ut.append(("Ingen krøllalfa (og dermed ingen e-postadresser) i noen fil", f"{len(byte)} filer", avvik))

    avvik = []
    for sti in sorted(byte):
        try:
            tekst = byte[sti].decode("utf-8")
        except UnicodeDecodeError:
            avvik.append(f"{sti} er ikke UTF-8")
            continue
        if tekst.startswith("\ufeff") or not tekst.endswith("\n"):
            avvik.append(f"{sti} har byterekkefølgemerke eller mangler linjeskift til slutt")
    ut.append(("Alle filer er UTF-8 uten byterekkefølgemerke", f"{len(byte)} filer", avvik))

    ventet = ventede_filer(bygg)
    avvik = [f"mangler {s}" for s in ventet if s not in byte] + [f"uventet {s}" for s in sorted(byte) if s not in set(ventet)]
    ut.append(("Nøyaktig én fil per skole med side, kommune og fylke, og de faste filene", f"{len(ventet)} filer", avvik))

    # Alle tekster og nøkler i alt som skal skrives.
    i_data, i_meta = set(), set()
    for sti, data in byte.items():
        (i_meta if sti == "meta.json" else i_data).update(tekster_i(data))
    alle = i_data | i_meta

    oppdiktet = {n.casefold() for n in bygg.oppdiktet.get("skoler", [])}
    avvik = sorted(t for t in alle if t.casefold() in oppdiktet)
    # Også når navnet står som hele ord inne i en lengre tekst («Nye Havnes skole»).
    smaa = [(n, n.casefold()) for n in bygg.oppdiktet.get("skoler", [])]
    for t in sorted(alle):
        if len(t) < 200 and t.casefold() not in oppdiktet:
            lav = t.casefold()
            avvik.extend(f"{t!r} inneholder «{n}»" for n, liten in smaa if liten in lav and regler.oppdiktet_i_tekst(t, n))
    omraader = {n.casefold() for n in bygg.oppdiktet.get("kommuner", []) + bygg.oppdiktet.get("fylker", [])}
    for slag, register in (("kommune", bygg.kommuner), ("fylke", bygg.fylker)):
        for nr, post in sorted(register.items()):
            navn = [post["navn"]] + [a["navn"] for a in post.get("andreNavn") or []]
            avvik.extend(f"{slag} {nr}: {n}" for n in navn if n.casefold() in omraader)
    ut.append(("Ingen navn fra oppsett/oppdiktet.json", f"{len(alle)} ulike tekster og nøkler, og navnene i "
               "kommune- og fylkesregisteret", avvik))

    # Organisasjonsnumre: alle tall med ni siffer i alle tekster, også midt i en setning.
    numre = {nr for t in alle for nr in _ENHETSNUMMER.findall(t)}
    avvik = sorted(nr for nr in numre if nr not in bygg.sider)
    ut.append(("Ingen enheter uten side: alle organisasjonsnumre i filene hører til skoler med side",
               f"{len(numre)} ulike numre, også de som står inne i en tekst", avvik))

    kjente = {nk.id for nk in bygg.nokler} | set(bygg.tilbud.mestring) | {f"{i}|{v}" for i, v in bygg.gjennomforing.lesepar()}
    avvik = sorted(t for t in alle if _TALLNOKKEL.fullmatch(t) and t not in kjente)
    ut.append(("Bare tall fra oppsettet: ingen antall som oppgir mobbing og ingen indikatorer som ikke skal vises",
               f"{sum(1 for t in alle if t in kjente)} ulike nøkler for tall", avvik))

    avvik = sorted(t for t in alle if _RANGORD.fullmatch(t))
    ut.append(("Ingen plassnummer eller rangering", "ingen nøkkel eller tekst som heter plass, rangering eller lignende",
               avvik))

    # Telefonnumre: alle tekster i datafilene. I meta.json sjekkes alt unntatt katalogens kildetekster,
    # som har filnavn med åtte siffer.
    avvik = sorted(t for t in i_data if regler.ser_ut_som_telefon(t))
    avvik += sorted(f"meta.json: {t}" for t in bygg.metatekster_uten_katalog() if regler.ser_ut_som_telefon(t))
    ut.append(("Ingen telefonnumre", f"{len(i_data)} ulike tekster i datafilene, og tekstene i meta.json som ikke "
               "er katalogens kildetekster", avvik))

    avvik = sorted(f"{hvor}: {t}" for t, hvor in form.navnefelt.items()
                   if regler.har_person_eller_postledd(t) or regler.ser_ut_som_telefon(t))
    ut.append(("Ingen postadresser eller personledd (postboks, c/o, v/, att, kontaktperson, tittel) i navn, eier og "
               "gateadresse", f"{len(form.navnefelt)} ulike navn og adresser", avvik))

    avvik = sorted(f"{hvor}: {t}" for t, hvor in form.skolenavn.items()
                   if regler.mangler_organisasjonsord(t) and t not in GODKJENTE_NAVN)
    ut.append(("Skolenavn og eiernavn har et ord som viser at det er en skole eller en organisasjon, ikke en person "
               "(les navnet, og legg det i GODKJENTE_NAVN i bygg/data_kontroll.py hvis det er i orden)",
               f"{len(form.skolenavn)} ulike skolenavn og eiernavn", avvik))
    return ut
