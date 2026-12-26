#!/usr/bin/env python3
"""Leser gjennomføring i videregående opplæring fra SSB (tabell 14867) til mellomformatet.

Inn:  raadata/ssb/14867_data.json.gz og manifest.jsonl (hent/hent_ssb.py)
      mellomlager/register/fylker.json og kommuner.json (leses bare, til koblingen av fylker)
Ut:   mellomlager_ssb/tall/ssb.jsonl.gz      linjene
      mellomlager_ssb/avvist/ssb.jsonl.gz    raden for skoler i utlandet
      mellomlager_ssb/katalog/ssb.json       hva tallene er, med forbehold, kilde og lisens
      mellomlager_ssb/visning/ssb.json       tekster til foreldre, navn på kull, og hvilke av SSBs
                                             fylker som hører til hvert av dagens fylker
      mellomlager_ssb/rapport/ssb.md         dekning, kontroller og tallene per fylke

Indikatorer (enhet I og F + SSBs fylkeskode, andel i prosent, n = elever som begynte):
  vfullfort          fullført med studie- eller yrkeskompetanse i løpet av fem/seks år
  vfullfort.normert  det samme, på normert tid
  vfullfort.senere   det samme, på mer enn normert tid
Varianter: alle, vg1.SFB (begynte på studieforberedende) og vg1.YRK (begynte på yrkesfag).
Periode: året kullet begynte. «2019» er SSBs «2019-2025». SSBs egen form er ikke gyldig i
mellomformatet, og sluttåret ville vært feil for studieforberedende, som følges i fem år.

SSB har andelen for hver fullføringsgrad i tabellen, men ikke summen av de to som er «fullført».
vfullfort regnes derfor ut av SSBs antall elever. Å legge sammen de avrundede andelene treffer
SSBs egne landstall i artikkelen om tidsserien sjeldnere (15 av 18 mot 17 av 18). De to andre
indikatorene er SSBs egne andeler.

Fylker: SSB fører alle kullene i tabellen på fylkene slik de var til og med 2019. Linjene beholder
SSBs koder (F01, F02 ...), og ingenting regnes om til dagens fylker. Koblingen står i visning/ssb.json.

Leseren stopper når tabellen har andre variabler, koder, enheter eller tegn enn den kjenner,
eller når en av kontrollene ikke holder.

Bruk:  python3 -I bygg/les_ssb.py [--ut <mappe>] [--raa <mappe>] [--register <mappe>]
"""
import argparse
import gzip
import itertools
import json
import re
import sys
from collections import Counter
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bygg import mellom  # noqa: E402

ROT = Path(__file__).resolve().parent.parent
NAVN = "ssb"
TABELL = "14867"
FIL = f"{TABELL}_data.json"
SIDE = "https://www.ssb.no/utdanning/videregaende-utdanning/statistikk/gjennomforing-i-videregaende-opplaering"
LISENS = {"navn": "CC BY 4.0", "lenke": "https://creativecommons.org/licenses/by/4.0/deed.no",
          "vilkaar": "https://www.ssb.no/diverse/lisens"}

DIMENSJONER = ["Region", "FullforingVGO", "UtdProgram", "Kjonn", "ContentsCode", "Tid"]
ALLE_NIVAA = "5"
NIVAA = {
    "5": "I alt",
    "1a": "Fullført med studie- eller yrkeskompetanse på normert tid",
    "2a": "Fullført med studie- eller yrkeskompetanse på mer enn normert tid",
    "4b": "Fullført planlagt grunnkompetanse innen fem/seks år",
    "003a": "Fortsatt i videregående opplæring etter fem/seks år, uten å ha fullført",
    "8b": "Gjennomført vg3/gått opp til fag-/svenneprøve, ikke bestått",
    "9": "Sluttet underveis",
}
PROGRAM = {"00": ("alle", "Alle utdanningsprogram"),
           "01": ("vg1.SFB", "Studieforberedende utdanningsprogram"),
           "02": ("vg1.YRK", "Yrkesfaglige utdanningsprogram")}
KJONN = {"0": "Begge kjønn", "2": "Kvinner", "1": "Menn"}
INNHOLD = {"Personer": ("personer", 0), "Prosent": ("prosent", 1)}
LANDET, SVALBARD, UTLANDET = "01-99", "21", "25"

# SSBs standardtegn. «.» = kategorien var ikke i bruk, «..» = oppgave mangler, «:» = vises ikke av
# hensyn til konfidensialitet. Bare «.» finnes i dagens fil.
TEGN = {".": "tom", "..": "tom", ":": "skjermet"}

INDIKATORER = {
    "vfullfort": (("1a", "2a"), "Fullført videregående med studie- eller yrkeskompetanse i løpet av fem/seks år"),
    "vfullfort.normert": (("1a",), "Fullført videregående med studie- eller yrkeskompetanse på normert tid"),
    "vfullfort.senere": (("2a",), "Fullført videregående med studie- eller yrkeskompetanse på mer enn normert tid, "
                                  "i løpet av fem/seks år"),
}

# Dagens fylke -> SSBs fylkeskoder. Kontrolleres mot registeret i lag_kobling().
SAMME = {"03": ["03"], "11": ["11"], "15": ["15"], "18": ["18"], "50": ["50", "16", "17"]}
SLAATT_SAMMEN = {"34": ["04", "05"], "42": ["09", "10"], "46": ["12", "14"]}
GJENOPPRETTET = {"31": ["01"], "32": ["02"], "33": ["06"], "39": ["07"], "40": ["08"], "55": ["19"], "56": ["20"]}


# Landstallet for dette kullet er 82,0 i SSBs artikkel og 82,1 regnet av tabellen (kontrollert i testen).
SSB_SKRIVER_82_0 = "2018"


class Stopp(Exception):
    """Kilden er ikke slik leseren forutsetter."""


def krev(sant, tekst):
    if not sant:
        raise Stopp(tekst)


def rund(tall, desimaler=1):
    """Halv opp, med desimalregning."""
    return Decimal(tall).quantize(Decimal(1).scaleb(-desimaler), rounding=ROUND_HALF_UP)


def tusen(n):
    return f"{n:,}".replace(",", " ")


def norsk(tall):
    return str(tall).replace(".", ",")


# ---------------------------------------------------------------- tabellen

class Tabell:
    """Tabell 14867 fra JSON-stat 2. celle() gir (status, verdi): tall, tom eller skjermet."""

    def __init__(self, d):
        krev(d.get("class") == "dataset" and str(d.get("label", "")).startswith(f"{TABELL}: Gjennomføring i videregående opplæring"),
             f"dette er ikke tabell {TABELL}: {d.get('label')!r}")
        krev(d["id"] == DIMENSJONER, f"uventede variabler i tabellen: {d['id']}")
        self.koder, self.navn = {}, {}
        for dim, storrelse in zip(d["id"], d["size"]):
            kategori = d["dimension"][dim]["category"]
            koder = sorted(kategori["index"], key=kategori["index"].get)
            krev(len(koder) == storrelse and [kategori["index"][k] for k in koder] == list(range(storrelse)),
                 f"kodene i {dim} stemmer ikke med størrelsen")
            self.koder[dim], self.navn[dim] = koder, kategori["label"]
        krev(self.navn["FullforingVGO"] == NIVAA, f"uventede fullføringsgrader: {self.navn['FullforingVGO']}")
        krev(self.navn["UtdProgram"] == {k: v[1] for k, v in PROGRAM.items()}, f"uventede program: {self.navn['UtdProgram']}")
        krev(self.navn["Kjonn"] == KJONN, f"uventede koder for kjønn: {self.navn['Kjonn']}")
        enheter = {k: (v["base"], v["decimals"]) for k, v in d["dimension"]["ContentsCode"]["category"]["unit"].items()}
        krev(enheter == INNHOLD, f"uventede måleenheter: {enheter}")
        krev(LANDET in self.koder["Region"] and self.navn["Region"][LANDET] == "I alt", "fant ikke landsraden")

        self.kull = {}
        for tid in self.koder["Tid"]:
            treff = re.fullmatch(r"(\d{4})-(\d{4})", tid)
            krev(treff and int(treff[2]) - int(treff[1]) == 6, f"kullet {tid!r} er ikke seks år langt")
            self.kull[treff[1]] = tid
        self.oppdatert = d["updated"][:10]

        nokler = list(itertools.product(*(self.koder[dim] for dim in DIMENSJONER)))
        krev(len(nokler) == len(d["value"]), f"ventet {len(nokler)} celler, fikk {len(d['value'])}")
        status = d.get("status") or {}
        self.celler, self.tegn = {}, Counter()
        for i, (k, verdi) in enumerate(zip(nokler, d["value"])):
            tegn = status.get(str(i))
            if tegn is None:
                krev(isinstance(verdi, (int, float)) and not isinstance(verdi, bool) and verdi >= 0,
                     f"cellen {k} har verdien {verdi!r} uten tegn som forklarer den")
                self.celler[k] = ("tall", verdi)
            else:
                krev(tegn in TEGN and verdi is None, f"cellen {k} har ukjent tegn {tegn!r} (verdi {verdi!r})")
                self.celler[k] = (TEGN[tegn], None)
                self.tegn[tegn] += 1

    def celle(self, region, nivaa, program, tid, kjonn="0", innhold="Personer"):
        return self.celler[region, nivaa, program, kjonn, innhold, tid]

    def fylkesnavn(self, kode):
        """SSBs navn uten samisk navn og gyldighet: «Troms - Romsa (-2019)» -> «Troms»."""
        return re.sub(r"\s*\([^)]*\)$", "", self.navn["Region"][kode]).split(" - ")[0]


def andel(tabell, region, nivaaer, program, tid, kjonn="0"):
    """(andel med én desimal, antall som begynte) for én eller flere fullføringsgrader samlet.

    Andelen er et tall, None når den ikke finnes, eller «skjermet».
    """
    status_n, n = tabell.celle(region, ALLE_NIVAA, program, tid, kjonn)
    deler = [tabell.celle(region, x, program, tid, kjonn) for x in nivaaer]
    statuser = {status_n} | {s for s, _ in deler}
    if "skjermet" in statuser:
        return "skjermet", None
    if statuser != {"tall"}:
        krev(statuser == {"tom"}, f"{region} {program} {tid}: noen av cellene er tomme, andre ikke")
        return None, None
    if n == 0:
        return None, 0
    if len(nivaaer) == 1:
        return tabell.celle(region, nivaaer[0], program, tid, kjonn, "Prosent")[1], n
    return float(rund(Decimal(100 * sum(v for _, v in deler)) / n)), n


def kontroller_tabell(t):
    """Kontroller mot tabellens egne tall. Gir listen til rapporten, og stopper når en ikke holder."""
    regioner = [r for r in t.koder["Region"] if r != LANDET]
    grader = [x for x in NIVAA if x != ALLE_NIVAA]
    summer = andeler = land = 0
    for r, p, k, tid in itertools.product(t.koder["Region"], PROGRAM, KJONN, t.koder["Tid"]):
        status, n = t.celle(r, ALLE_NIVAA, p, tid, k)
        if status != "tall":
            continue
        deler = {x: t.celle(r, x, p, tid, k) for x in grader}
        if all(s == "tall" for s, _ in deler.values()):
            krev(sum(v for _, v in deler.values()) == n, f"{r} {p} {k} {tid}: delene summerer ikke til {n}")
            summer += 1
        for x, (s, v) in deler.items():
            sp, prosent = t.celle(r, x, p, tid, k, "Prosent")
            if s == sp == "tall" and n:
                krev(abs(Decimal(100 * v) / n - Decimal(str(prosent))) <= Decimal("0.0501"),
                     f"{r} {x} {p} {k} {tid}: SSBs andel {prosent} stemmer ikke med {v} av {n}")
                andeler += 1
    for x, p, k, tid in itertools.product(NIVAA, PROGRAM, KJONN, t.koder["Tid"]):
        celler = [t.celle(r, x, p, tid, k) for r in regioner]
        if any(s == "skjermet" for s, _ in celler):
            continue
        landet = t.celle(LANDET, x, p, tid, k)
        krev(landet == ("tall", sum(v or 0 for _, v in celler)), f"{x} {p} {k} {tid}: fylkene summerer ikke til landet")
        land += 1
    return [
        ("De seks fullføringsgradene summerer til alle som begynte", "ok", f"{tusen(summer)} summer, 0 avvik"),
        ("SSBs andel er antallet delt på alle som begynte, avrundet", "ok", f"{tusen(andeler)} andeler, 0 avvik"),
        ("Fylkene, Svalbard og utlandet summerer til landet", "ok", f"{tusen(land)} summer av antall elever, 0 avvik"),
    ]


def lag_linjer(t):
    tall, avvist = [], []
    for r, (ind, (nivaaer, _)), p, (aar, tid) in itertools.product(
            t.koder["Region"], INDIKATORER.items(), PROGRAM, t.kull.items()):
        verdi, n = andel(t, r, nivaaer, p, tid)
        utland = r == UTLANDET
        linje = mellom.lag_linje(
            "I" if r == LANDET else r if utland else f"F{r}", ind, PROGRAM[p][0], aar, FIL,
            None if verdi == "skjermet" else verdi, n=n, kilde="ssb",
            grunn="utland_samlerad" if utland else None, navn=t.navn["Region"][r] if utland else None)
        if verdi == "skjermet":
            linje["st"] = "skjermet"
        (avvist if utland else tall).append(linje)
    return tall, avvist


# ---------------------------------------------------------------- dagens fylker

def _kommunenavn(gammelt, dagens):
    """Det norske navnet når registeret har navnet på to språk."""
    deler = gammelt.split(" - ")
    return dagens if dagens in deler else deler[0]


def _liste(ting):
    ting = list(ting)
    og = " samt " if any(" og " in x for x in ting) else " og "      # «Hordaland samt Sogn og Fjordane»
    return ting[0] if len(ting) == 1 else ", ".join(ting[:-1]) + og + ting[-1]


def flyttede_kommuner(fylker, kommuner):
    """Kommuner som byttet fylke mellom 2018 og i dag, når dagens fylke er det som svarer til det gamle.

    Gir [(kommunens navn, SSBs gamle fylkeskode, dagens fylke)].
    """
    dagens = {k["nr"]: k for k in kommuner["kommuner"]}
    svarer_til = {ssb: nr for gruppe in (SAMME, SLAATT_SAMMEN, GJENOPPRETTET) for nr, koder in gruppe.items() for ssb in koder}
    ut, telling = [], {}
    for nr, post in sorted(kommuner["gamle"].items()):
        if not "2018-12-31" <= post["gyldig_til"] <= "2019-12-31" or nr[:2] not in svarer_til:
            continue
        for ny in post["til"]:
            til = dagens[ny]["fylke"]
            telling.setdefault(nr[:2], Counter())[til] += 1
            if til != svarer_til[nr[:2]]:
                ut.append((_kommunenavn(post["navn"], dagens[ny]["navn"]), nr[:2], til))
    for gammelt, teller in telling.items():
        # Koblingen holder bare når de fleste av de gamle kommunene ligger i fylket den peker på.
        if gammelt in fylker["gamle"]:
            krev(teller.most_common(1)[0][0] == svarer_til[gammelt],
                 f"de fleste kommunene i gamle fylke {gammelt} ligger ikke i dagens {svarer_til[gammelt]}: {dict(teller)}")
    return ut


def lag_kobling(t, fylker, kommuner):
    """For hvert av dagens fylker: hvilke av SSBs fylker siden skal vise, for hvilke kull, og med hvilken tekst."""
    navn = {f["nr"]: f["navn"] for f in fylker["fylker"] if f["merke"] != "svalbard"}
    gamle = {nr: re.split(r" - ", p["navn"])[0] for nr, p in fylker["gamle"].items()}
    grupper = [("samme", SAMME), ("slaatt_sammen", SLAATT_SAMMEN), ("gjenopprettet", GJENOPPRETTET)]
    krev(set(navn) == {nr for _, g in grupper for nr in g}, f"koblingen dekker ikke dagens fylker: {sorted(navn)}")
    brukt = [ssb for _, g in grupper for koder in g.values() for ssb in koder]
    krev(sorted(brukt + [LANDET, SVALBARD, UTLANDET]) == sorted(t.koder["Region"]),
         "SSBs fylkeskoder er ikke de koblingen er laget for. Nye koder må kobles før tallene kan brukes: "
         f"{sorted(set(t.koder['Region']) ^ set(brukt + [LANDET, SVALBARD, UTLANDET]))}")
    flyttet = flyttede_kommuner(fylker, kommuner)
    ut = []
    for type_, gruppe in grupper:
        for nr, koder in gruppe.items():
            for ssb in koder:
                forventet = navn[nr] if ssb == nr else gamle[ssb]
                krev(t.fylkesnavn(ssb) == forventet, f"SSBs {ssb} heter {t.fylkesnavn(ssb)!r}, registeret har {forventet!r}")
                if type_ == "gjenopprettet":
                    krev(gamle[ssb] == navn[nr], f"{ssb} {gamle[ssb]} og {nr} {navn[nr]} har ikke samme navn")
            deler = [{"enhet": f"F{ssb}", "navn": t.fylkesnavn(ssb),
                      "kull": [aar for aar, tid in t.kull.items() if t.celle(ssb, ALLE_NIVAA, "00", tid)[0] == "tall"]}
                     for ssb in koder]
            ut_av = [k for k, fra, _ in flyttet if fra in koder]
            inn = [k for k, _, til in flyttet if til == nr]
            setninger = []
            if type_ == "slaatt_sammen":
                setninger.append(f"{navn[nr]} fantes ikke som fylke da elevene begynte på videregående. "
                                 f"SSB har tall for hvert av de gamle fylkene: {_liste(d['navn'] for d in deler)}.")
            elif type_ == "gjenopprettet":
                setninger.append(f"Tallet gjelder {navn[nr]} med grensene fylket hadde til og med 2019.")
            else:
                gamle_deler = [d for d in deler if d["enhet"] != f"F{nr}"]
                if gamle_deler:
                    setninger.append(f"SSB har tall for {navn[nr]} fra kullet som begynte i {min(deler[0]['kull'])}. For tidligere kull "
                                     f"har SSB tall for {_liste(d['navn'] for d in gamle_deler)} hver for seg.")
            # Skrevet uten å si hvilket år SSB regner grensene fra, for det står ikke i tabellen.
            bit = [f"{_liste(k for k, f, til in flyttet if f in koder and til == ny)} ligger nå i {navn[ny]}"
                   for ny in sorted({til for _, f, til in flyttet if f in koder})]
            if inn:
                bit.append(f"{_liste(inn)} har kommet til")
            if bit:
                setninger.append("Grensene er litt endret siden: " + "; ".join(bit) + ".")
            ut.append({"nr": nr, "navn": navn[nr], "type": type_, "ssb": deler,
                       "flyttet_ut": ut_av, "flyttet_inn": inn, "tekst": " ".join(setninger)})
    return sorted(ut, key=lambda x: x["nr"])


# ---------------------------------------------------------------- tekster

def dato(iso):
    return ".".join(reversed(iso.split("-")))


def lag_katalog(t, hentet):
    aar = list(t.kull)
    siste = aar[-1]
    felles = [
        "Tallet gjelder elever som begynte på videregående for første gang samme høst. De som begynte på "
        "studieforberedende, er fulgt i fem år. De som begynte på yrkesfag, er fulgt i seks år.",
        f"Året er høsten elevene begynte. {siste} er det siste kullet SSB har tall for. Tallet sier derfor ikke noe "
        "sikkert om dem som begynner nå.",
        "Elevene telles i fylket der skolen ligger, ikke der de bor. Tabellen har ikke tall for den enkelte skolen.",
        "Studieforberedende og yrkesfag er det elevene begynte på. En elev som begynte på yrkesfag og senere tok "
        "studiekompetanse, telles under yrkesfag. Elever i alternativ opplæring er med i studieforberedende.",
        "Ikke regnet som fullført her: elever som sluttet, som fortsatt var i videregående, som ikke besto siste år eller "
        "fagprøven, og som fullførte planlagt grunnkompetanse (et lavere nivå enn full studie- eller yrkeskompetanse).",
        "Tallene er ikke justert for hvem som går på skolene i fylket.",
        "SSB har endret tallene litt av hensyn til personvern. Det betyr mest der det er få elever.",
        "Alle kullene føres på fylkene slik de var til og med 2019. Flere av dagens fylker har derfor ikke egne tall.",
        "Utdanningsdirektoratet har egne tall for gjennomføring. De er litt annerledes, blant annet fordi elever ved "
        "skoler i utlandet ikke er med der.",
    ]
    regnet = {
        "vfullfort": "Andelen er regnet ut av nettstedet: SSBs antall elever som fullførte på normert tid og på mer enn "
                     "normert tid, lagt sammen og delt på alle som begynte.",
        "vfullfort.normert": "Normert tid er tiden opplæringen er lagt opp til å ta: vanligvis tre år på skole, eller to år på "
                             "skole og to år i bedrift. Noen fag har lengre læretid.",
        "vfullfort.senere": "Elevene brukte lengre tid enn opplæringen er lagt opp til, men fullførte innen fem eller seks år.",
    }
    aar_forbehold = {}
    if "2016" in aar:
        aar_forbehold["2016"] = ("Medier og kommunikasjon ble studieforberedende fra høsten 2016. Før det var det yrkesfag. "
                                 "Tallene for studieforberedende og yrkesfag kan derfor ikke uten videre sammenlignes med tidligere kull.")
    if "2018" in aar:
        aar_forbehold["2018"] = "Trøndelag er ett fylke fra og med dette kullet. Tidligere kull er delt på Sør-Trøndelag og Nord-Trøndelag."
    def forbehold_per_aar(ind):
        ut = dict(aar_forbehold)
        if ind == "vfullfort" and SSB_SKRIVER_82_0 in aar:
            ut[SSB_SKRIVER_82_0] += (" I en artikkel skriver SSB at 82,0 prosent i landet fullførte. Regnet av antallet elever i "
                                     "tabellen blir det 82,1.")
        return ut

    return [{
        "ind": ind, "navn": navn, "maaleenhet": "prosent", "desimaler": 1, "lavBedre": None if ind == "vfullfort.senere" else False,
        "varianter": [v for v, _ in PROGRAM.values()], "aar": aar, "utvalg": ["alle"],
        "kilde": {"rapport": f"Gjennomføring i videregående opplæring (Statistisk sentralbyrå, statistikkbanken, tabell {TABELL}). "
                             f"Lisens: CC BY 4.0. Hentet {dato(hentet)}. Sist oppdatert av SSB {dato(t.oppdatert)}.",
                  "filer": [FIL]},
        "n_betyr": "Antall elever som begynte på videregående for første gang den høsten",
        "forbehold": [regnet[ind]] + felles, "aar_forbehold": forbehold_per_aar(ind),
    } for ind, (_, navn) in INDIKATORER.items()]


def lag_visning(t, kobling, hentet):
    siste = list(t.kull)[-1]
    return {
        "_om": "Tekster og koblinger som ikke har plass i katalogen. Laget av bygg/les_ssb.py. Ikke rediger for hånd.",
        "kilde": {"id": "ssb", "navn": f"Gjennomføring i videregående opplæring, tabell {TABELL}", "utgiver": "Statistisk sentralbyrå",
                  "hentet": hentet, "oppdatert": t.oppdatert, "side": SIDE,
                  "tabell": f"https://www.ssb.no/statbank/table/{TABELL}", "lisens": LISENS},
        "kildelinje": f"Kilde: Statistisk sentralbyrå, tabell {TABELL}, hentet {dato(hentet)}. Lisens: CC BY 4.0. "
                      "Andelen som fullførte, har vi regnet ut av SSBs antall elever.",
        "variantnavn": {"alle": "Alle elever", "vg1.SFB": "Begynte på studieforberedende", "vg1.YRK": "Begynte på yrkesfag"},
        "siste": siste,
        "kull": {aar: {"navn": f"Begynte høsten {aar}", "ssb": tid, "fulgt_til": {"vg1.SFB": str(int(aar) + 5), "vg1.YRK": str(int(aar) + 6)}}
                 for aar, tid in t.kull.items()},
        "indikatorer": {
            "vfullfort": {"kort": "Fullførte videregående",
                          "forklaring": "Hvor mange av hundre elever som fullførte og besto videregående. De som begynte på studieforberedende, "
                                        "er fulgt i fem år. De som begynte på yrkesfag, er fulgt i seks år. Tallet gjelder alle skolene i "
                                        "fylket samlet, ikke den enkelte skolen."},
            "vfullfort.normert": {"kort": "Fullførte på vanlig tid",
                                  "forklaring": "Hvor mange av hundre elever som fullførte og besto på den tiden opplæringen er lagt opp til å ta."},
            "vfullfort.senere": {"kort": "Fullførte, men brukte lengre tid",
                                 "forklaring": "Hvor mange av hundre elever som fullførte og besto, men brukte lengre tid enn opplæringen er lagt opp til å ta."},
        },
        "fylker": kobling,
        "vis_ikke": {"F21": "Svalbard har svært få elever i hvert kull, så en andel sier lite."},
    }


# ---------------------------------------------------------------- kjøring

def les_json(sti):
    aapne = gzip.open if sti.suffix == ".gz" else open
    with aapne(sti, "rt", encoding="utf-8") as f:
        return json.load(f)


def main(argv=None):
    p = argparse.ArgumentParser(description="Leser SSBs tabell 14867 til mellomformatet.")
    p.add_argument("--ut", type=Path, default=ROT / "mellomlager_ssb")
    p.add_argument("--raa", type=Path, default=ROT / "raadata" / "ssb")
    p.add_argument("--register", type=Path, default=ROT / "mellomlager" / "register")
    a = p.parse_args(argv)

    manifest = [json.loads(l) for l in (a.raa / "manifest.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    hentet = [m["hentet"][:10] for m in manifest if m["fil"] == f"ssb/{FIL}.gz"][-1]
    t = Tabell(les_json(a.raa / f"{FIL}.gz"))
    kontroller = kontroller_tabell(t)
    kobling = lag_kobling(t, les_json(a.register / "fylker.json"), les_json(a.register / "kommuner.json"))
    kontroller.append(("Hver av SSBs fylkeskoder er koblet til ett av dagens fylker, med samme navn som i registeret", "ok",
                       f"{sum(len(k['ssb']) for k in kobling)} koder, {len(kobling)} fylker"))
    tall, avvist = lag_linjer(t)

    mellom.skriv_tall(NAVN, tall, rot=a.ut)
    mellom.skriv_avvist(NAVN, avvist, rot=a.ut)
    mellom.skriv_katalog(NAVN, lag_katalog(t, hentet), rot=a.ut)
    visning = a.ut / "visning" / f"{NAVN}.json"
    visning.parent.mkdir(parents=True, exist_ok=True)
    visning.write_text(json.dumps(lag_visning(t, kobling, hentet), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    siste = list(t.kull)[-1]
    v = {mellom.nokkel(x): x for x in tall}

    def tre(enhet):
        rader = [v[enhet, "vfullfort", variant, siste, "alle"] for variant, _ in PROGRAM.values()]
        return " / ".join(norsk(x["v"]) for x in rader) + f" ({tusen(rader[0]['n'])} elever)"

    merknader = [f"Tallene under er andelen som fullførte, for kullet som begynte i {siste}: alle / studieforberedende / yrkesfag.",
                 f"Landet: {tre('I')}"]
    for k in kobling:
        deler = [f"{d['navn']} ({d['enhet']}) {tre(d['enhet'])}" for d in k["ssb"] if siste in d["kull"]]
        merknader.append(f"{k['nr']} {k['navn']} [{k['type']}]: " + "; ".join(deler) + (f". {k['tekst']}" if k["tekst"] else ""))
    mellom.skriv_rapport(NAVN, mellom.lag_rapport(NAVN, tall, avvist, kontroller, merknader), rot=a.ut)

    avvik = mellom.kontroller_katalog(a.ut)
    print(f"{tusen(len(tall))} linjer, {len(avvist)} avviste, {len(INDIKATORER)} indikatorer, kull {', '.join(t.kull)}")
    print(f"Siste kull, landet: {tre('I')}")
    print(f"{len(kontroller)} kontroller ok, {len(avvik)} avvik i katalogen")
    for x in avvik:
        print("  " + x)
    return 1 if avvik else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Stopp as e:
        sys.exit(f"Stoppet: {e}")
