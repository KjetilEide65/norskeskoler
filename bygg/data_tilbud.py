"""Det som ikke er vanlige tall i serier: mestringsnivå, programområder, fag og SFO.

Brukes av bygg/bygg_data.py. Hva som er med, og tekstene, står i oppsett/tilbud.json. Reglene står i
docs/beslutninger.md punkt 7, og formen på feltene i docs/datakontrakt.md punkt 4, 6 og 7:

  mestring    fordelingen på mestringsnivå i nasjonale prøver, som serie. Vises bare når alle nivåene er
              åpne. Er ett av dem skjermet, er hele fordelingen «s», uten antall. Landet og fylkene har
              også fordelinger. Kommunene har det ikke.
  tilbud      siste år, bare for skoler: programområder med elever, fag med elever (uten antall), og pris,
              timer og antall barn i SFO. Ved svært få elever på 8.–10. trinn vises ikke fagene.
  utdanningsprogram   bare for fylker: de videregående skolene med programområdene fra skolefilene, uten antall,
              så leseren kan finne skoler ut fra et utdanningsprogram.

Klassen gjør ingenting med de andre tallene. Feil i inndata gir regler.Regelfeil, og da stopper bygget.
"""
from __future__ import annotations

import re
from decimal import Decimal

from bygg import data_regler as regler

_TRINN_BAK = re.compile(r", Vg[123](?: i skole)?$")
VGS_TRINN = regler.VGS_TRINN
PROGRAM, PROGRAM_NAVN_FORAN = "velever.prog.", "Elever på utdanningsprogrammet "
PROGRAM_SAMLET = ("sfb", "yrk")           # samleposter, ikke egne utdanningsprogram
PROGRAMSLAG = ("yrkesfag", "studieforberedende")
SFO_TRINN = ("1", "2", "3", "4")
FORBEHOLD_FAA_DELTOK = "Fordelingen vises ikke når færre enn 5 elever deltok på prøven."
FORBEHOLD_OMRAADE = ("Fordelingen for et fylke vises ikke når den ville gjort det mulig å regne ut et tall "
                     "Utdanningsdirektoratet har skjermet for en skole der.")


class Tilbud:
    """b er byggeobjektet, oppsett er oppsett/tilbud.json."""

    def __init__(self, b, oppsett):
        self.b, self.o = b, oppsett
        try:
            self._les_oppsett()
        except (KeyError, TypeError, ValueError) as feil:
            raise regler.Regelfeil(f"oppsett/tilbud.json har ikke riktig form ({type(feil).__name__}: {feil})") from None

    # ------------------------------------------------------------ oppsett

    def _les_oppsett(self):
        o, kat = self.o, self.b.katalog
        self.omraader = {}            # indikator -> (kode, navn, trinn, utdanningsprogram)
        post = o["programomraader"]
        for ind in sorted(kat):
            if ind.startswith(post["forstavelse"]):
                kode = ind[len(post["forstavelse"]):]
                navn = kat[ind]["navn"]
                if navn.startswith(post["navnFoer"]):
                    navn = navn[len(post["navnFoer"]):]
                if len(kat[ind]["varianter"]) != 1 or kat[ind]["varianter"][0] not in VGS_TRINN:
                    raise regler.Regelfeil(f"programområdet {ind} skal ha ett trinn, har {kat[ind]['varianter']}")
                self.omraader[ind] = (kode, _TRINN_BAK.sub("", navn), kat[ind]["varianter"][0],
                                      post["program"].get(kode, kode[:2]))
        self.programmer = [(kode, slag) for slag, koder in post["utdanningsprogram"].items() for kode in koder]
        ventet = sorted(p for p in self.b.programrekke if p not in PROGRAM_SAMLET)
        if sorted(kode for kode, _ in self.programmer) != ventet or set(post["utdanningsprogram"]) != set(PROGRAMSLAG):
            raise regler.Regelfeil(f"utdanningsprogram i oppsett/tilbud.json skal ha nøyaktig disse, hvert én gang: {', '.join(ventet)}")
        self.faggrupper = [(g["id"], [(ind, navn) for ind, navn in g["fag"]]) for g in o["fag"]["grupper"]]
        self.fagvariant = o["fag"]["variant"]
        self.sfo_pris = [(felt, (ind, variant)) for felt, ind, variant, _ in o["sfo"]["pris"]]
        self.sfo_timer = [(felt, (ind, variant)) for felt, ind, variant, _ in o["sfo"]["timer"]]
        self.sfo_barn = tuple(o["sfo"]["barn"][:2])
        self.mestring = {}            # nøkkel -> (nøkkelen til hovedtallet, [par for hvert nivå])
        for ind, variant in o["mestring"]["nokler"]:
            nivaaer = o["mestring"]["nivaaer"][variant]
            self.mestring[f"{ind}|{variant}"] = ((ind, variant), [(f"{ind}.nivaa{i}", variant) for i in range(1, nivaaer + 1)])
        # Kilden kan ikke ha flere nivåer enn oppsettet sier, ellers ville en delvis fordeling sett hel ut.
        for nid, (hoved, parene) in self.mestring.items():
            neste = f"{hoved[0]}.nivaa{len(parene) + 1}"
            if neste in kat and hoved[1] in kat[neste]["varianter"]:
                raise regler.Regelfeil(f"mestringsnivå for {nid}: katalogen har flere nivåer enn oppsett/tilbud.json")
        # Fagene og områdene i katalogen skal enten vises eller stå som ikke vist, så et nytt fag ikke blir borte.
        kjente = {ind for _, fag in self.faggrupper for ind, _ in fag} | set(o["fag"]["ikkeVist"])
        forstavelser = {ind.split(".")[0] for ind in kjente}
        nye = sorted(ind for ind in kat if ind.split(".")[0] in forstavelser and ind not in kjente)
        if nye:
            raise regler.Regelfeil(f"fag i katalogen som ikke står i oppsett/tilbud.json: {', '.join(nye)}")
        mangler = sorted({ind for ind, _ in self.lesepar() if ind not in kat})
        if mangler or not self.omraader:
            raise regler.Regelfeil("oppsett/tilbud.json har indikatorer som ikke står i noen katalog: "
                                   + (", ".join(mangler) or "programområdene"))

    def lesepar(self):
        ut = {(ind, omr[2]) for ind, omr in self.omraader.items()}
        ut.update((ind, self.fagvariant) for _, fag in self.faggrupper for ind, _ in fag)
        ut.update(par for _, par in self.sfo_pris + self.sfo_timer)
        ut.add(self.sfo_barn)
        ut.update(par for _, parene in self.mestring.values() for par in parene)
        return ut

    # ------------------------------------------------------------ perioder

    def _siste(self, parene):
        """Nyeste periode en skole har linje for."""
        aar = {p for par in parene for enhet, linjer in self.b.ekstra.get(par, {}).items() if len(enhet) == 9 for p in linjer}
        if not aar:
            raise regler.Regelfeil(f"ingen skole har linjer for {parene[0][0]} og de andre tallene i samme gruppe")
        return max(aar)

    def forbered(self):
        """Finner periodene. Kalles når linjene er lest."""
        self.omr_periode = self._siste([(ind, omr[2]) for ind, omr in self.omraader.items()])
        self.fag_periode = self._siste([(ind, self.fagvariant) for _, fag in self.faggrupper for ind, _ in fag])
        self.sfo_periode = self._siste([par for _, par in self.sfo_pris + self.sfo_timer] + [self.sfo_barn])
        self.mestring_perioder = {}
        for nid, (hoved, parene) in self.mestring.items():
            land = [self.b.ekstra.get(par, {}).get("I", {}) for par in parene]
            self.mestring_perioder[nid] = sorted(p for p in land[0] if all(l.get(p, (None,))[0] == "t" for l in land))
            if not self.mestring_perioder[nid]:
                raise regler.Regelfeil(f"landet mangler mestringsnivå for {nid}")
        self.stat = {"hel": 0, "skjermet": 0, "delvis": 0, "faa_deltok": 0, "fylke_skjult": 0, "fag_faa": 0,
                     "barn_faa": 0, "sfo_feil": 0, "sfo": 0, "fag": 0, "omr": 0}

    # ------------------------------------------------------------ mestringsnivå

    def _linjer(self, parene, enhet, periode):
        return [self.b.ekstra.get(par, {}).get(enhet, {}).get(periode) for par in parene]

    def _fordeling(self, linjer):
        """(celle, n) for en fordeling: listen med andeler når alle nivåene er åpne, ellers «s», «u» eller None."""
        tilstander = {t[0] if t is not None else "o" for t in linjer}
        if tilstander == {"t"}:
            antall = {t[2] for t in linjer}
            if len(antall) != 1 or None in antall:
                raise regler.Regelfeil("nivåene i samme fordeling har ulikt eller ukjent antall elever")
            n = antall.pop()
            if n < regler.MINSTE_NEVNER:
                return "x", None
            return [regler.avrund(t[1], 1) for t in linjer], n
        if "s" in tilstander:
            return "s", None
        return ("u" if "u" in tilstander else None), None

    def _serie(self, nid, enhet):
        _, parene = self.mestring[nid]
        return [[p, *self._fordeling(self._linjer(parene, enhet, p))] for p in self.mestring_perioder[nid]]

    def mestring_skole(self, o, serier):
        """Fordelingene for en skole. serier er skolens tall, så «g» settes der hovedtallet har det."""
        ut = {}
        for nid, (hoved, parene) in self.mestring.items():
            nk = self.b.nokkel.get(hoved)
            if nk is None or not self.b.i_gruppe(o, nk.gruppe):
                continue
            if not any(self.b.ekstra.get(par, {}).get(o) for par in parene):
                continue
            serie = self._serie(nid, o)
            hovedserie = {r[0]: r[1] for r in serier.get(nid, {}).get("s", ())}
            for rad in serie:
                if rad[1] is None and hovedserie.get(rad[0]) == "g":
                    rad[1] = "g"
                elif rad[1] == "x":
                    self.stat["faa_deltok"] += 1
                elif rad[1] == "s":
                    self.stat["skjermet"] += 1
                    self.stat["delvis"] += any(t is not None and t[0] == "t" for t in self._linjer(parene, o, rad[0]))
                elif isinstance(rad[1], list):
                    self.stat["hel"] += 1
            ut[nid] = {"s": serie}
        return ut

    def mestring_omraade(self, bokstav, nr):
        """Fordelingene for landet eller et fylke, kildens egne tall."""
        ut = {}
        for nid, (_, parene) in self.mestring.items():
            serie = self._serie(nid, bokstav + (nr or ""))
            if bokstav == "F":
                for rad in serie:
                    if isinstance(rad[1], list) and self.roper_en_skole(parene, nr, rad[0]):
                        rad[1], rad[2] = "x", None
                        self.stat["fylke_skjult"] += 1
            if any(r[1] is not None for r in serie):
                ut[nid] = {"s": serie}
        return ut

    def roper_en_skole(self, parene, fnr, periode):
        """Sann når fylkets fordeling ville latt leseren regne ut et nivå som er skjermet for en skole.

        Det gjelder når nøyaktig én enhet ikke har hel fordeling, når et nivå er skjermet for nøyaktig én
        enhet, og når fylkets antall på et nivå minus de åpne enhetene er 0 eller alle som er igjen."""
        b = self.b
        enheter = [e for e in b.ekstra.get(parene[0], {}) if len(e) == 9 and b.enhet_kommune.get(e) is not None
                   and b.kommuner[b.enhet_kommune[e]]["fylke"] == fnr]
        alle = [(e, self._linjer(parene, e, periode)) for e in enheter]
        if sum(1 for _, l in alle if any(t is not None and t[0] == "s" for t in l)) == 1:
            return True
        fylket = self._linjer(parene, "F" + fnr, periode)
        for i, t in enumerate(fylket):
            skjermet = sum(1 for _, l in alle if l[i] is not None and l[i][0] == "s")
            if skjermet == 1:
                return True
            aapne = [(l[i][1], l[i][2]) for _, l in alle if l[i] is not None and l[i][0] == "t"]
            if skjermet and (regler.er_ytterandel(t[1]) or regler.rest_er_ytterandel(t[1], t[2], aapne)):
                return True
        return False

    # ------------------------------------------------------------ tilbudet ved skolen

    def _tall(self, par, o, periode):
        """Linjen for en skole. Kilden skjermer ikke disse tallene. Begynner den med det, må reglene ses på."""
        t = self.b.ekstra.get(par, {}).get(o, {}).get(periode)
        if t is not None and t[0] == "s":
            raise regler.Regelfeil(f"{par[0]}|{par[1]} er skjermet for {o} i {periode}. Reglene for fag, programområder og SFO "
                                   "forutsetter at kilden ikke skjermer dem")
        return t

    def tilbud_skole(self, o):
        grupper = self.b.grupper[o]
        return {"programomraader": self._programomraader(o) if "vgs" in grupper else None,
                "fag": self._fag(o) if "u" in grupper else None,
                "sfo": self._sfo(o)}

    def _programomraader(self, o, tell=True):
        """Områdene skolen har elever på, sortert på trinn, utdanningsprogram og navn. Aldri antall: kilden skjermer ikke
        små tall her, og et skjult antall kunne vært regnet ut av elevtallet på utdanningsprogrammet."""
        rekke = {p: nr for nr, p in enumerate(self.b.programrekke)}
        funnet, har_linje = [], False
        for ind, (kode, navn, trinn, program) in self.omraader.items():
            t = self._tall((ind, trinn), o, self.omr_periode)
            if t is None:
                continue
            har_linje = True
            if t[0] == "t" and t[1] > 0:
                if program not in rekke:
                    raise regler.Regelfeil(f"programområdet {kode} hører til programmet {program!r}, som ikke står i oppsettet")
                funnet.append(((VGS_TRINN.index(trinn), rekke[program], regler.sorteringsnokkel(navn), kode),
                               [kode, navn, trinn, program]))
        if not har_linje:
            return None
        self.stat["omr"] += tell
        return {"periode": self.omr_periode, "omraader": [rad for _, rad in sorted(funnet)]}

    def utdanningsprogram_fylke(self, skoler):
        """De videregående skolene i fylket med programområdene sine, så siden kan vise hvilke skoler som hadde elever på et
        utdanningsprogram. Det samme som står i skolefilene, uten antall. skoler står i rekkefølgen filen skal ha."""
        vgs = [(o, self._programomraader(o, tell=False)) for o in skoler if "vgs" in self.b.grupper[o]]
        if not vgs:
            return None
        return {"periode": self.omr_periode,
                "skoler": [[o, [[program, trinn, navn] for _, navn, trinn, program in p["omraader"]]] for o, p in vgs if p and p["omraader"]],
                "uten": [o for o, p in vgs if not p or not p["omraader"]]}

    def _programnavn(self, kode):
        navn = self.b.katalog[PROGRAM + kode]["navn"]
        foran = PROGRAM_NAVN_FORAN
        return navn[len(foran):] if navn.startswith(foran) else navn

    def _fag(self, o):
        """For hver faggruppe: fagene med elever, og fagene kilden viser at ingen har. Aldri antall. Har skolen svært få
        elever på 8.–10. trinn, er gruppene «x»: listen ville sagt hvilke fag bestemte elever har."""
        ut = {"periode": self.fag_periode}
        elever = self.b.elevtall(o, self.b.gs_siste, "gs")
        faa = elever is not None and sum(elever[t] for t in regler.U_TRINN) < regler.MINSTE_ELEVER_VIST
        for gid, fag in self.faggrupper:
            linjer = [(navn, self._tall((ind, self.fagvariant), o, self.fag_periode)) for ind, navn in fag]
            if all(t is None for _, t in linjer):
                ut[gid] = None
                continue
            if faa:
                ut[gid] = "x"
                continue
            ut[gid] = {"har": [navn for navn, t in linjer if t is not None and t[0] == "t" and t[1] > 0],
                       "ingen": [navn for navn, t in linjer if t is not None and t[0] == "t" and t[1] == 0]}
        self.stat["fag"] += any(isinstance(ut[gid], dict) for gid, _ in self.faggrupper)
        self.stat["fag_faa"] += any(ut[gid] == "x" for gid, _ in self.faggrupper)
        return ut

    def _sfo(self, o):
        def celle(par):
            c, _ = regler.celle(self._tall(par, o, self.sfo_periode), 0)
            self.stat["sfo_feil"] += c == "u"
            return c
        elever = self.b.elevtall(o, self.b.gs_siste, "gs") if self.b.har_gs(o) else None
        parene = [par for _, par in self.sfo_pris + self.sfo_timer] + [self.sfo_barn]
        har_linje = any(self._tall(par, o, self.sfo_periode) is not None for par in parene)
        if not har_linje and not (elever and sum(elever[t] for t in SFO_TRINN) > 0):
            return None
        self.stat["sfo"] += har_linje
        barn = celle(self.sfo_barn)
        if regler.er_tall(barn) and barn < regler.MINSTE_ELEVER_VIST:
            barn = "x"
            self.stat["barn_faa"] += 1
        return {"periode": self.sfo_periode, "pris": {felt: celle(par) for felt, par in self.sfo_pris},
                "timer": {felt: celle(par) for felt, par in self.sfo_timer}, "barn": barn}

    def tilbud_land(self):
        """Den midterste verdien blant skolene med side og tall. Vår beregning, fordi kildens eget snitt er trukket
        skjevt av åpenbare feil. Prisen for 1.–3. trinn er ikke med: skolene har regnet den ulikt."""
        def median(par):
            verdier = []
            for o in self.b.sider:
                t = self._tall(par, o, self.sfo_periode)
                if t is not None and t[0] == "t":
                    verdier.append(regler.desimal(t[1]))
            if len(verdier) < regler.MINSTE_FORDELING:
                return None
            x, m = sorted(verdier), len(verdier) // 2
            midt = x[m] if len(x) % 2 else (x[m - 1] + x[m]) / Decimal(2)
            return [regler.avrund_desimal(midt, 0), len(verdier)]
        return {"sfo": {"periode": self.sfo_periode,
                        "pris": {felt: median(par) for felt, par in self.sfo_pris if felt != "heltid13"},
                        "timer": {felt: median(par) for felt, par in self.sfo_timer}}}

    # ------------------------------------------------------------ meta.json

    def _kilde(self, inder):
        ut = []
        for ind in inder:
            tekst = self.b.katalog[ind]["kilde"]["rapport"]
            if tekst not in ut:
                ut.append(tekst)
        return ut

    def les_tekster(self, tekster):
        """Finner de ferdige tekstene for det katalogene sier om kilde, antall og enkeltår (oppsett/tekster.json)."""
        def kilde(hvem, inder):
            """Kildelinjen. Er det flere tabeller fra samme kilde, står kilden én gang: «Kilden, «A» og «B».»"""
            ut = {}
            for t in (tekster.slaa_opp("kilde", hvem, g) for g in self._kilde(inder)):
                if t:
                    navn, skille, tabell = t.rstrip(".").partition(", «")
                    ut.setdefault(navn, []).append(skille[2:] + tabell)
            return " ".join(navn + (", " + ", ".join(tab[:-1]) + (" og " if tab[:-1] else "") + tab[-1] if tab[0] else "") + "."
                            for navn, tab in ut.items())
        forste = [parene[0][0] for _, parene in self.mestring.values()]
        aar = {}
        for ind in forste:
            for p, t in self.b.katalog[ind]["aar_forbehold"].items():
                for gammel in t if isinstance(t, list) else [t]:
                    ny = tekster.slaa_opp("aarForbehold", "mestring", gammel)
                    if ny is not None and ny not in aar.setdefault(p, []):
                        aar[p].append(ny)
        self.kildetekst = {
            "mestring": kilde("mestring", forste), "programomraader": kilde("tilbud.programomraader", [next(iter(self.omraader))]),
            "fag": kilde("tilbud.fag", [f[0][0] for _, f in self.faggrupper]),
            "sfo": kilde("tilbud.sfo", [self.sfo_pris[0][1][0], self.sfo_barn[0]])}
        self.mestring_n = tekster.slaa_opp("nBetyr", "mestring", self.b.katalog[forste[0]]["n_betyr"])
        self.mestring_aar = {p: t for p, t in sorted(aar.items()) if t}

    def meta_mestring(self):
        post = self.o["mestring"]
        forbehold = list(post["forbehold"])
        if self.stat["faa_deltok"]:
            forbehold.append(FORBEHOLD_FAA_DELTOK)
        if self.stat["fylke_skjult"]:
            forbehold.append(FORBEHOLD_OMRAADE)
        land = {nid: self._serie(nid, "I")[-1] for nid in self.mestring}
        return {"navn": post["navn"], "forklaring": post["forklaring"], "nBetyr": self.mestring_n,
                "merke": list(post["merke"]), "nivaaer": {nid: len(parene) for nid, (_, parene) in self.mestring.items()},
                "perioder": {nid: list(p) for nid, p in self.mestring_perioder.items()},
                "siste": {nid: p[-1] for nid, p in self.mestring_perioder.items()}, "land": land,
                "kilde": self.kildetekst["mestring"], "forbehold": forbehold, "aarForbehold": dict(self.mestring_aar)}

    def meta_tilbud(self):
        o = self.o
        omr, fag, sfo = o["programomraader"], o["fag"], o["sfo"]
        return {
            "programomraader": {"navn": omr["navn"], "forklaring": omr["forklaring"], "periode": self.omr_periode,
                                "utdanningsprogram": [[kode, self._programnavn(kode), slag] for kode, slag in self.programmer],
                                "kilde": self.kildetekst["programomraader"], "forbehold": list(omr["forbehold"])},
            "fag": {"navn": fag["navn"], "forklaring": fag["forklaring"], "periode": self.fag_periode,
                    "grupper": {g["id"]: g["navn"] for g in fag["grupper"]},
                    "kilde": self.kildetekst["fag"], "forbehold": list(fag["forbehold"])},
            "sfo": {"navn": sfo["navn"], "forklaring": sfo["forklaring"], "periode": self.sfo_periode,
                    "pris": {felt: navn for felt, _, _, navn in sfo["pris"]},
                    "timer": {felt: navn for felt, _, _, navn in sfo["timer"]}, "barn": sfo["barn"][2],
                    "kilde": self.kildetekst["sfo"], "forbehold": list(sfo["forbehold"]),
                    "medianForbehold": sfo["medianForbehold"]},
        }

    def egne_tekster(self):
        """De hele setningene fra oppsett/tilbud.json som leserne ser."""
        o = self.o
        ut = [FORBEHOLD_FAA_DELTOK, FORBEHOLD_OMRAADE, o["sfo"]["medianForbehold"]]
        for del_ in ("mestring", "programomraader", "fag", "sfo"):
            ut += [o[del_]["forklaring"], *o[del_]["forbehold"]]
        return ut

    def tekster(self):
        """Tekstene fra oppsett/tilbud.json som kommer i filene."""
        ut = [FORBEHOLD_FAA_DELTOK, FORBEHOLD_OMRAADE]

        def let(x):
            if isinstance(x, dict):
                for k, v in x.items():
                    if k != "_om":
                        let(v)
            elif isinstance(x, list):
                for v in x:
                    let(v)
            elif isinstance(x, str):
                ut.append(x)
        let({k: ({f: x for f, x in v.items() if f != "utdanningsprogram"} if k == "programomraader" else v) for k, v in self.o.items()})
        return ut
