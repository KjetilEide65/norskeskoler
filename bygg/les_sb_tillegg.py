"""Leser tilleggsuttrekket fra Udirs statistikkbank (raadata/statistikkbank2/) til mellomformatet.

    python3 -I bygg/les_sb_tillegg.py
    python3 -I bygg/les_sb_tillegg.py --ut <mappe>          (prøvekjøring)

Leser oppsett/sb_tillegg.json og råfilene, og skriver:

    mellomlager_tillegg/tall/sb_tillegg_<område>.jsonl.gz
    mellomlager_tillegg/avvist/sb_tillegg_<område>.jsonl.gz
    mellomlager_tillegg/katalog/sb_tillegg.json
    mellomlager_tillegg/rapport/sb_tillegg.md

Leser også mellomlager/ (uten å endre det): elevtallene, som beviser at en tom celle er 0,
programmene som bare har ett programområde på et trinn, de samlede tallene de delte tallene
kontrolleres mot, og skoleregisteret.

INDIKATORENE (sfb = studieforberedende, yrk = yrkesfag)
  vsluttet.<sfb|yrk>[.antall]                 variant alle
  vfravaer.<sfb|yrk>.<type>.<mål>             variant alle, type og mål som i les_sb_videregaende
  vovergang.<sfb|yrk>.<utfall>[.antall]       variant vg1 og vg2, utfall som i les_sb_videregaende
  velever.omr.<kode>                          elever på programområdet, variant vg1, vg2 eller vg3
  sfo.pris.heltid                             kroner i måneden, variant 1-3 og 4
  sfo.pris.deltid                             kroner i måneden, variant 4
  sfo.timer.heltid, sfo.timer.deltid          timer i uken, variant alle
  sfo.barn, sfo.barn.heltid                   antall barn, variant 1-4
  valgfag.<fag>, spraak.<språk>, fordypning.<fag>, arbeidslivsfag     elever, variant 8-10
  np.<prøve>.nivaa<1-5>                       prosent av elevene på mestringsnivået, variant 5, 8, 9

NÅR EN TOM CELLE BLIR 0
  Fag og språk: når skolens tall for alle fagene summerer til elevtallet på 8.-10. trinn samme
  høst (GSI), har alle elevene et fag, og fagene uten tall har 0 elever. Ellers blir linjen tom:
  ingen elever er meldt, men noen av elevene mangler i oversikten.
  Programområder: når områdene i programmet på trinnet summerer til programmets elevtall.
  Overganger: som i les_sb_videregaende (hovedgruppen er 0, eller kolonnen mangler for landet).
  SFO: aldri. Tom er tom.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bygg import mellom, udircsv  # noqa: E402
from bygg.les_sb_videregaende import (BRUDD_FYLKE, FRAVAERMAAL, FRAVAERTYPER, UTFALL, Stopp, des, og,  # noqa: E402
                                      stopp, tusen)

ROT = Path(__file__).resolve().parent.parent
NAVN = "sb_tillegg"
OPPSETT = ROT / "oppsett" / "sb_tillegg.json"
RAAMAPPE = ROT / "raadata" / "statistikkbank2"
UTMAPPE = ROT / "mellomlager_tillegg"
OMRAADER = ("sluttet", "fravaer", "overganger", "programomraader", "sfo", "valgfag", "spraak", "np")
T, S, TOM = udircsv.TALL, udircsv.SKJERMET, udircsv.TOM

DELER = {"studieforberedende": ("sfb", "Studieforberedende", "studieforberedende"),
         "yrkesfag": ("yrk", "Yrkesfaglig", "yrkesfag")}

VALGFAG = {
    "Andre godkjente valgfag": ("andre", "andre godkjente valgfag"),
    "Demokrati i praksis": ("demokrati", "demokrati i praksis"),
    "Design og redesign": ("design_redesign", "design og redesign"),
    "Friluftsliv": ("friluftsliv", "friluftsliv"),
    "Fysisk aktivitet og helse": ("fysisk_aktivitet", "fysisk aktivitet og helse"),
    "Ideer og praktisk forskning": ("forskning", "ideer og praktisk forskning"),
    "Ikke valgt fag ennå - valgfag starter senere i skoleåret": ("ikke_valgt", None),
    "Innsats for andre": ("innsats", "innsats for andre"),
    "Internasjonalt samarbeid": ("internasjonalt", "internasjonalt samarbeid"),
    "Kulturarv": ("kulturarv", "kulturarv"),
    "Medier og kommunikasjon": ("medier", "medier og kommunikasjon"),
    "Praktisk håndverksfag": ("haandverk", "praktisk håndverksfag"),
    "Produksjon for scene": ("scene", "produksjon for scene"),
    "Programmering": ("programmering", "programmering"),
    "Reiseliv": ("reiseliv", "reiseliv"),
    "Teknologi og design": ("teknologi_design", "teknologi og design"),
    "Trafikk": ("trafikk", "trafikk"),
    "Utvikling av produkter og tjenester": ("produktutvikling", "utvikling av produkter og tjenester"),
}

# kildens navn -> (indikator, navn, det foreldre leser)
SPRAAK = {
    "Fremmedspråk - Spansk": ("spraak.spansk", "Elever med spansk", "spansk som fremmedspråk"),
    "Fremmedspråk - Tysk": ("spraak.tysk", "Elever med tysk", "tysk som fremmedspråk"),
    "Fremmedspråk - Fransk": ("spraak.fransk", "Elever med fransk", "fransk som fremmedspråk"),
    "Fremmedspråk - Italiensk": ("spraak.italiensk", "Elever med italiensk", "italiensk som fremmedspråk"),
    "Fremmedspråk - Russisk": ("spraak.russisk", "Elever med russisk", "russisk som fremmedspråk"),
    "Fremmedspråk - Andre språk": ("spraak.andre", "Elever med et annet fremmedspråk",
                                   "et annet fremmedspråk enn spansk, tysk, fransk, italiensk og russisk"),
    "Fordypning - Engelsk": ("fordypning.engelsk", "Elever med fordypning i engelsk", "fordypning i engelsk"),
    "Fordypning - Norsk": ("fordypning.norsk", "Elever med fordypning i norsk", "fordypning i norsk"),
    "Fordypning - Matematikk": ("fordypning.matematikk", "Elever med fordypning i matematikk", "fordypning i matematikk"),
    "Fordypning i arbeid": ("fordypning.arbeid", "Elever med «fordypning i arbeid»", "det kilden kaller «fordypning i arbeid»"),
    "Arbeidslivsfag": ("arbeidslivsfag", "Elever med arbeidslivsfag", "arbeidslivsfag"),
}

SFO_BETALING = {
    "Månedlig foreldrebetaling for en heltidsplass i SFO for 1.-3. trinn (kroner)": ("sfo.pris.heltid", "1-3"),
    "Månedlig foreldrebetaling for en heltidsplass i SFO for 4. trinn (kroner)": ("sfo.pris.heltid", "4"),
    "Månedlig foreldrebetaling for en deltidsplass i SFO for 4. trinn (kroner)": ("sfo.pris.deltid", "4"),
    "Heltidsplass (timer i uken)": ("sfo.timer.heltid", "alle"),
    "Deltidsplass (timer i uken)": ("sfo.timer.deltid", "alle"),
}
SFO_BARN = {"Barn i SFO": "sfo.barn",
            "Barn i SFO med heltidsplass (inkludert i antall barn i SFO)": "sfo.barn.heltid"}

# Reglene for åpenbare feil i SFO-tallene. Se finn_sfo_feil().
MAKS_TIMER = 40          # flere timer i uken enn dette er ikke SFO-tid alene
MIN_TIMER_HELTID = 6     # færre timer enn dette er ikke en heltidsplass for en uke
MIN_ANDEL_AV_KOMMUNEN = 0.2
MIN_ANDRE_SKOLER = 2
MAKS_UTSLAG = 0.02       # så mye kan forkastede tall flytte et snitt før også snittet forkastes

PROEVER = {"Engelsk": "engelsk", "Lesing": "lesing", "Regning": "regning"}
NIVAAER = {"5": 3, "8": 5, "9": 5}

# Navn der kildens eget er forkortet eller uklart for foreldre.
OMRAADENAVN = {
    "MDMUS1": "Musikk, første år", "STREA1": "Realfag, første år", "STSSA1": "Humanistiske fag, første år",
    "STREA4": "Realfag med fotball, fireårig løp",
    "STSSA4": "Språk, samfunnsfag og økonomi med fotball, fireårig løp",
    "PBPBY3": "Påbygging til generell studiekompetanse, Vg3",
    "PBPBY4": "Fag for studiekompetanse (påbygging)",
    "NANAB3": "Studieforberedende Vg3 innen naturbruk",
    "ELMEL3": "Maritim elektrikerfaget, Vg3 i skole",
}


# ---------------------------------------------------------------- filer

def last_filer(oppsett, mappe=RAAMAPPE):
    """Tabellene for hovedfilene, {navn: Tabell}, og kildens versjonsmerke. Kontrollert mot manifestet."""
    manifest = {}
    with open(Path(mappe) / "manifest.jsonl", encoding="utf-8") as f:
        for tekst in f:
            if tekst.strip():
                post = json.loads(tekst)
                manifest[post["navn"]] = post

    def raa(navn):
        if navn not in manifest:
            stopp(f"{navn}: filen er ikke ført i manifestet")
        data = gzip.decompress((Path(mappe) / f"{navn}.gz").read_bytes())
        if len(data) != manifest[navn]["byte"] or hashlib.sha256(data).hexdigest() != manifest[navn]["sha256"]:
            stopp(f"{navn}: filen er ikke den manifestet beskriver")
        return data

    versjoner = {json.loads(raa(f"meta/deploymentSummary_{n}"))["dataChanged"] for n in ("start", "slutt")}
    if len(versjoner) != 1:
        stopp(f"kilden byttet versjon under uttrekket: {sorted(versjoner)}")
    tabeller = {p["navn"]: udircsv.tolk_tabell(raa(p["navn"]), p["navn"]) for p in oppsett["filer"]
                if p["type"] == "csv" and p["fase"] == "hoved"}
    return tabeller, versjoner.pop(), raa("prove/programomraader_landet")


def les_omraadeliste(data):
    """Alle programområdene i landet: {kode: {"navn", "program", "trinn", "elever"}}. Filen har ingen enheter."""
    linjer = data.decode("utf-16-le").split("\n")
    hode = linjer[1].split("\t")
    trinnkolonner = [(i, re.search(r"\.(Vg[123])\.", h)[1].lower()) for i, h in enumerate(hode) if re.search(r"\.Vg[123]\.", h)]
    ut = {}
    for tekst in linjer[2:]:
        felt = tekst.split("\t")
        if len(felt) != len(hode) or felt[0] != "3":
            continue
        rad = dict(zip(hode, felt))
        har = [(t, felt[i]) for i, t in trinnkolonner if felt[i] != ""]
        if len(har) != 1:
            stopp(f"programområdet {rad['Programomraadekode']} har elever på {len(har)} trinn, ventet ett")
        kode = rad["Programomraadekode"]
        navn = re.sub(rf"^{kode} - |\s+vg[123]$", "", rad["ProgramomraadeNavn"].strip()).strip()
        ut[kode] = {"navn": OMRAADENAVN.get(kode, navn), "program": rad["Utdanningsprogramvariantkode"].lower(),
                    "trinn": har[0][0], "elever": udircsv.tolk_celle(har[0][1]).verdi}
    return ut


# ---------------------------------------------------------------- innsamling

class Samler:
    def __init__(self):
        self.tall = {o: [] for o in OMRAADER}
        self.avvist = {o: [] for o in OMRAADER}
        self.info = {}              # ind -> {"filer", "varianter", "aar", "rapport", ...}
        self.null = Counter()       # ind -> linjer der tom celle er bevist å være 0
        self.brukt = defaultdict(set)
        self.fylkesbrudd = Counter()

    def linje(self, omraade, rad, ind, variant, aar, fil, verdi, n=None, grunn=None, raa=None, **info):
        post = self.info.setdefault(ind, dict(filer=[], varianter=[], aar=[], omraade=omraade, **info))
        for felt, x in (("filer", fil), ("varianter", variant), ("aar", aar)):
            if x not in post[felt]:
                post[felt].append(x)
        grunn = grunn or rad.grunn
        linje = mellom.lag_linje(rad.enhet, ind, variant, aar, fil, verdi, n=n, grunn=grunn,
                                 navn=rad.navn if grunn else None)
        if raa is not None:
            linje = mellom.gjor_ugyldig(linje, raa)
        (self.avvist if grunn else self.tall)[omraade].append(linje)
        return linje


def alle_rader(tabell):
    return tabell.rader + tabell.avvist


def ferdig(tabell, brukt):
    """Hver verdikolonne skal være brukt eller uttrykkelig utelatt."""
    rest = [k.navn for k in tabell.verdikolonner if k.navn not in brukt]
    if rest:
        stopp(f"{tabell.navn}: {len(rest)} kolonner er ikke brukt. Første: «{rest[0]}»")


def les_brudd(tabell, ut):
    """Bruddtekstene skal bare gjelde delte og sammenslåtte fylker. Alt annet stopper."""
    for kolonne in tabell.bruddkolonner:
        for rad in alle_rader(tabell):
            celle = rad[kolonne]
            if celle.status == TOM:
                continue
            if rad.type != udircsv.FYLKE or not BRUDD_FYLKE.fullmatch(celle.verdi or ""):
                stopp(f"{tabell.navn}: {rad.enhet} har en bruddtekst leseren ikke kjenner: {celle.verdi!r}")
            ut.fylkesbrudd[(tabell.navn, kolonne.gjelder.split(".")[0])] += 1


def _maaltabell(tabell, monster):
    """{gruppe: {måltall: kolonnenavn}} for kolonnene som treffer. Mønsteret har gruppene i rekkefølge, måltallet sist."""
    ut = defaultdict(dict)
    for kolonne, treff in tabell.finn(monster):
        *gruppe, maal = treff.groups()
        ut[tuple(gruppe)][maal] = kolonne.navn
    return ut


def les_sluttet(tabell, del_, ut):
    kode = DELER[del_][0]
    brukt = set()
    for (aar,), k in _maaltabell(tabell, r"(\d{4}-\d{2})\.Alle eierformer\.Alle trinn\.Alle kjønn\.(.+)").items():
        for rad in alle_rader(tabell):
            for ind, maal in ((f"vsluttet.{kode}", "Andel sluttet"), (f"vsluttet.{kode}.antall", "Antall sluttet")):
                ut.linje("sluttet", rad, ind, "alle", aar, tabell.navn, rad[k[maal]], n=rad[k["Antall elever"]], del_=del_)
        brukt |= set(k.values())
    ferdig(tabell, brukt)
    les_brudd(tabell, ut)


def les_fravaer(tabell, del_, ut):
    kode, kildenavn, _ = DELER[del_]
    maalnavn = {"dager_median": "Median dager", "timer_median": "Median timer", "dager_snitt": "Snitt dager", "timer_snitt": "Snitt timer"}
    brukt = set()
    monster = rf"(\d{{4}}-\d{{2}})\.Alle eierformer\.Alle kjønn\.{kildenavn}\.Alle utdanningsprogram\.([^.]+)\.(.+)"
    for (aar, fravaertype), k in _maaltabell(tabell, monster).items():
        brukt |= set(k.values())
        for maal in FRAVAERMAAL:
            ind = f"vfravaer.{kode}.{FRAVAERTYPER[fravaertype][0]}.{maal}"
            for rad in alle_rader(tabell):
                ut.linje("fravaer", rad, ind, "alle", aar, tabell.navn, rad[k[maalnavn[maal]]], n=rad[k["Antall elever"]],
                         del_=del_, type=fravaertype, maal=maal)
    ferdig(tabell, brukt)
    les_brudd(tabell, ut)


def les_overganger(tabell, del_, variant, ut):
    """Samme regler for tomme celler som i les_sb_videregaende.les_overganger()."""
    kode, kildenavn, _ = DELER[del_]
    monster = (rf"(\d{{4}})\.{kildenavn}\.Alle utdanningsprogram\.Alle programområder\.Alle kjønn\."
               rf"([^.]+)\.([^.]+)\.(Andel overganger|Antall elever|Antall overganger)")
    grupper = _maaltabell(tabell, monster)
    ferdig(tabell, {navn for k in grupper.values() for navn in k.values()})
    for ukjent in {(k, o) for _, k, o in grupper} - set(UTFALL):
        stopp(f"{tabell.navn}: ukjent overgang {ukjent}")
    kjente = {(k, o) for _, k, o in grupper}
    for aar in sorted({a for a, _, _ in grupper}):
        nevner = grupper[(aar, "Progresjon", "Alle overganger")]["Antall elever"]
        for (kategori, overgang), (utfall, _, _) in UTFALL.items():
            if (kategori, overgang) not in kjente:
                continue                  # utfallet finnes ikke for dette trinnet i noe år
            k = grupper.get((aar, kategori, overgang))
            er_del = overgang != "Alle overganger"
            hoved = grupper.get((aar, kategori, "Alle overganger"))
            sosken = [grupper[(a, k2, o)]["Andel overganger"] for a, k2, o in grupper
                      if (a, k2) == (aar, kategori) and o not in (overgang, "Alle overganger")]
            ind = f"vovergang.{kode}.{utfall}"
            for rad in alle_rader(tabell):
                n = rad[nevner]
                if n.status == S:
                    stopp(f"{tabell.navn}: antall elever er skjermet for {rad.enhet} {aar}. Det kjenner ikke leseren")
                andel, antall = (rad[k["Andel overganger"]], rad[k["Antall overganger"]]) if k else (None, None)
                if k and andel.status == S and not any(rad[x].status == S for x in sosken):
                    stopp(f"{tabell.navn}: {rad.enhet} {aar} har bare «{overgang}» skjermet under {kategori}, og det kan regnes ut")
                er_null = False
                if n.status == T:
                    if k is None:
                        er_null = True
                    elif (andel.status, antall.status) == (TOM, TOM):
                        if er_del and rad[hoved["Antall overganger"]].verdi != 0:
                            stopp(f"{tabell.navn}: {rad.enhet} {aar} {overgang} er tom, men {kategori} er ikke 0")
                        er_null = True
                    elif andel.status != antall.status:
                        stopp(f"{tabell.navn}: {rad.enhet} {aar} {overgang}: bare én av andel og antall er skjermet")
                elif k and (andel.status, antall.status) != (TOM, TOM):
                    stopp(f"{tabell.navn}: {rad.enhet} {aar} har utfall, men ikke antall elever")
                if er_null:
                    andel, antall = 0.0, 0
                    ut.null[ind] += 1
                    ut.null[f"{ind}.antall"] += 1
                for navn, verdi in ((ind, andel), (f"{ind}.antall", antall)):
                    ut.linje("overganger", rad, navn, variant, aar, tabell.navn, verdi, n=n,
                             del_=del_, utfall=(kategori, overgang))


def les_programomraader(tabeller, poster, liste, program, ut):
    """Elever per programområde. program: {(program, trinn, enhet): (elever, fil)} fra elevtall per program.

    En skole får linje for hvert område i programmene den har elever i på trinnet. Kildens rader
    for andre programmer er bare en følge av at flere områder ble hentet i samme fil.
    """
    celler, brukt_fil = defaultdict(dict), {}         # kode -> {enhet: Celle}
    rader = {}
    aar = None
    for post in poster:
        tabell = tabeller[post["navn"]]
        brukt = set()
        for omr in post["programomraader"]:
            funn = tabell.finn(rf"(\d{{4}}-\d{{2}})\.Vg{omr['trinn']}\.Alle eierformer\.Alle kjønn\.Antall elever")
            if len(funn) != 1 or liste[omr["kode"]]["trinn"] != f"vg{omr['trinn']}":
                stopp(f"{post['navn']}: fant ikke én kolonne for {omr['kode']}")
            kolonne, treff = funn[0]
            aar = treff[1]
            brukt.add(kolonne.navn)
            brukt_fil[omr["kode"]] = post["navn"]
            for rad in alle_rader(tabell):
                if rad.grunn:
                    stopp(f"{post['navn']}: avvist rad {rad.enhet}. Det kjenner ikke leseren")
                rader.setdefault(rad.enhet, rad)
                if rad[kolonne].status == S:
                    stopp(f"{post['navn']}: skjermet elevtall for {rad.enhet}. Det kjenner ikke leseren")
                if rad[kolonne].status == T:
                    celler[omr["kode"]][rad.enhet] = rad[kolonne].verdi
        ferdig(tabell, brukt)
    grupper = defaultdict(list)                       # (program, trinn) -> koder
    for kode, omr in liste.items():
        grupper[(omr["program"], omr["trinn"])].append(kode)
    totaler = defaultdict(dict)
    for (prog, trinn, enhet), (v, fil) in program.items():
        totaler[(prog, trinn)][enhet] = (v, fil)
    ikke_hentet, rest_i_landet = [], Counter()
    for gruppe, koder in sorted(grupper.items()):
        hentet = [k for k in koder if k in celler]
        if len(koder) == 1 and not hentet and gruppe in totaler:   # alene: tallet er programmets tall på trinnet
            kode = koder[0]
            brukt_fil[kode] = next(iter(totaler[gruppe].values()))[1]
            celler[kode] = {e: v for e, (v, _) in totaler[gruppe].items() if v}
            hentet = [kode]
        ikke_hentet += [k for k in koder if k not in hentet]
        for kode in hentet:
            if celler[kode].get("I") != liste[kode]["elever"]:
                stopp(f"{kode}: landstallet {celler[kode].get('I')} er ikke {liste[kode]['elever']}")
        for enhet in sorted({e for k in hentet for e in celler[k]} - {e for e, (v, _) in totaler.get(gruppe, {}).items() if v}):
            stopp(f"{gruppe}: {enhet} har elever på et område, men ikke på programmet")
        for enhet, (total, _) in sorted(totaler.get(gruppe, {}).items()):
            if not total or not hentet:
                continue
            rest = total - sum(celler[k].get(enhet, 0) for k in hentet)
            if rest < 0 or (rest and len(hentet) == len(koder)):
                stopp(f"{gruppe}: områdene for {enhet} summerer ikke til programmets {total} elever")
            if mellom.er_orgnr(enhet):
                rest_i_landet[gruppe] += rest
            for kode in hentet:
                v = celler[kode].get(enhet)
                ind = f"velever.omr.{kode.lower()}"
                if v is None and rest == 0:
                    v = 0
                    ut.null[ind] += 1
                rad = rader.get(enhet) or _Enhet(enhet)
                ut.linje("programomraader", rad, ind, liste[kode]["trinn"], aar, brukt_fil[kode], v, kode=kode)
    for gruppe, rest in rest_i_landet.items():
        ventet = sum(liste[k]["elever"] for k in grupper[gruppe] if k in ikke_hentet)
        if rest != ventet:
            stopp(f"{gruppe}: {rest} elever står utenfor områdene, ventet {ventet}")
    return sorted(ikke_hentet)


class _Enhet:
    """En enhet uten egen rad i filene for programområder."""
    grunn, navn = None, ""

    def __init__(self, enhet):
        self.enhet = enhet


def finn_dobbelt(tabell, steder, elevtall=None):
    """Kommuner som har meldt de samme elevene to ganger: {område: {kolonne: antall telt for mye}}.

    En rad merket «(SENTRALT)» er tatt med i tallene for kommunen, fylket og landet. Når raden er
    lik summen av skolene i kommunen i alle kolonnene, er det de samme elevene, og de er telt to ganger.
    Det samme gjelder når kommunen til sammen får flere elever i fagene enn den har på trinnene (elevtall).
    """
    skoler = defaultdict(list)
    for rad in tabell.rader:
        if rad.type == udircsv.SKOLE:
            skoler[steder[rad.enhet][0]].append(rad)
    ut = defaultdict(Counter)
    for rad in tabell.avvist:
        kommune, fylke = steder[rad.enhet]
        sentralt = {k.navn: rad[k].verdi or 0 for k in tabell.verdikolonner}
        i_skolene = {k.navn: sum(x[k].verdi or 0 for x in skoler[kommune]) for k in tabell.verdikolonner}
        for_mange = elevtall is not None and (sum(sentralt.values()) + sum(i_skolene.values())
                                              > elevtall.get(f"K{kommune}", float("inf")))
        if sentralt == i_skolene or for_mange:
            for omr in (f"K{kommune}", f"F{fylke}", "I"):
                ut[omr].update(sentralt)
    return ut


def forkast_dobbelt(rad, kolonnenavn, dobbelt):
    """Råverdien når dobbelttellingen gjør tallet for området mer enn MAKS_UTSLAG for høyt, ellers None."""
    for_mye = dobbelt.get(rad.enhet, {}).get(kolonnenavn, 0) if not rad.grunn else 0
    celle = rad[kolonnenavn]
    if not for_mye or celle.status != T:
        return None
    return celle.raa if for_mye > MAKS_UTSLAG * (celle.verdi - for_mye) else None


def les_fag(omraade, tabell, monster, oversett, elevtall, steder, ut):
    """Elever per fag på 8.-10. trinn. elevtall: {enhet: elever på 8.-10. trinn} fra GSI samme høst.

    tall over 0: elever i faget. 0: bevist at ingen har det. tom: ingen er meldt, ikke bevist.
    """
    funn = tabell.finn(monster)
    ferdig(tabell, {k.navn for k, _ in funn})
    telling, dobbelt = Counter(), finn_dobbelt(tabell, steder, elevtall)
    for rad in alle_rader(tabell):
        celler = {treff["fag"]: rad[k] for k, treff in funn}
        summen = sum(c.verdi for c in celler.values() if c.status == T)
        elever = elevtall.get(rad.enhet) if rad.type == udircsv.SKOLE else None
        skjermet = any(c.status == S for c in celler.values())
        if elever is not None and summen > elever:
            stopp(f"{tabell.navn}: {rad.enhet} har {summen} elever i fagene, men {elever} på trinnene. Da kan elever "
                  f"være telt flere ganger, og beviset for 0 holder ikke")
        bevist = elever is not None and summen == elever and not skjermet
        if rad.type == udircsv.SKOLE:
            telling["bevist" if bevist else "ikke bevist"] += 1
        for k, treff in funn:
            if treff["fag"] not in oversett:
                stopp(f"{tabell.navn}: ukjent fag «{treff['fag']}»")
            ind = oversett[treff["fag"]]
            celle = celler[treff["fag"]]
            if celle.status == TOM and bevist:
                celle = 0
                ut.null[ind] += 1
            ut.linje(omraade, rad, ind, "8-10", treff["aar"], tabell.navn, celle, raa=forkast_dobbelt(rad, k.navn, dobbelt),
                     fag=treff["fag"])
    return telling, dobbelt


def finn_sfo_feil(rader, kommune_for, offentlig):
    """SFO-tall som åpenbart er feil: {(enhet, ind, variant): regel}.

    rader: {enhet: {(ind, variant): tall eller None}}. Reglene:
      timer over    mer enn MAKS_TIMER timer i uken
      timer under   en heltidsplass på færre enn MIN_TIMER_HELTID timer i uken. Da forkastes
                    også timene for deltidsplass på samme rad, for de er ført på samme måte
      pris under    en offentlig skole der prisen er under en femtedel av den midterste prisen
                    ved de andre offentlige skolene i kommunen (minst to andre)
    """
    feil = {}
    per_kommune = defaultdict(lambda: defaultdict(dict))
    for enhet, tall in rader.items():
        for (ind, variant), v in tall.items():
            if v is None:
                continue
            if ind.startswith("sfo.timer") and v > MAKS_TIMER:
                feil[(enhet, ind, variant)] = "timer over"
            if ind == "sfo.timer.heltid" and v < MIN_TIMER_HELTID:
                feil[(enhet, ind, variant)] = "timer under"
                if tall.get(("sfo.timer.deltid", "alle")) is not None:
                    feil[(enhet, "sfo.timer.deltid", "alle")] = "timer under"
            if ind.startswith("sfo.pris") and enhet in offentlig:
                per_kommune[kommune_for[enhet]][(ind, variant)][enhet] = v
    for priser in per_kommune.values():
        for (ind, variant), per_skole in priser.items():
            for enhet, v in per_skole.items():
                andre = [x for e, x in per_skole.items() if e != enhet]
                if len(andre) >= MIN_ANDRE_SKOLER and v < MIN_ANDEL_AV_KOMMUNEN * median(andre):
                    feil[(enhet, ind, variant)] = "pris under"
    return feil


def snitt_uten_feil(raderne, feil, kolonne):
    """(snitt med alt, snitt uten forkastede tall) for en liste (enhet, tall). None når ingen har tall."""
    alle = [(e, t[kolonne]) for e, t in raderne if t[kolonne] is not None]
    gode = [v for e, v in alle if (e, *kolonne) not in feil]
    return (sum(v for _, v in alle) / len(alle) if alle else None, sum(gode) / len(gode) if gode else None)


def les_sfo_betaling(tabell, steder, register, ut):
    """Pris og timer. steder: {kildens kode på skolenivå: (kommunenummer, fylkesnummer)}. register: {orgnr: eierform}."""
    kolonner = {}
    for k, treff in tabell.finn(r"(\d{4}-\d{2})\.(.+)\.Alle eierformer\.Snitt"):
        kolonner[SFO_BETALING[treff[2]]] = (k.navn, treff[1])
    ferdig(tabell, {navn for navn, _ in kolonner.values()})
    if len(kolonner) != len(SFO_BETALING):
        stopp(f"{tabell.navn}: filen mangler en av de fem kolonnene")
    skoler = {r.enhet: {nokkel: r[navn].verdi for nokkel, (navn, _) in kolonner.items()}
              for r in alle_rader(tabell) if r.type == udircsv.SKOLE or r.grunn}
    feil = finn_sfo_feil(skoler, {e: kommune for e, (kommune, _) in steder.items()}, {o for o, eierform in register.items() if eierform == "O"})
    aggregat = {}
    for rad in alle_rader(tabell):
        er_skole = rad.enhet in skoler
        grunn = sfo_grunn(rad, register)
        for (ind, variant), (navn, aar) in kolonner.items():
            celle, forkast = rad[navn], None
            if celle.status == S:
                stopp(f"{tabell.navn}: skjermet celle for {rad.enhet}. Det kjenner ikke leseren")
            if er_skole:
                forkast = (rad.enhet, ind, variant) in feil
            elif celle.status == T:
                med, uten = snitt_uten_feil([(e, t) for e, t in skoler.items() if _i_omraade(steder[e], rad.enhet)],
                                            feil, (ind, variant))
                if med is None or abs(med - celle.verdi) > 0.56:   # kilden runder i to trinn
                    stopp(f"{tabell.navn}: {rad.enhet} {ind} {variant} er {celle.verdi}, men skolene gir {med}")
                forkast = uten is None or abs(med - uten) > MAKS_UTSLAG * uten
                if forkast:
                    aggregat[(rad.enhet, ind, variant)] = celle.verdi
            ut.linje("sfo", rad, ind, variant, aar, tabell.navn, celle, grunn=grunn, raa=celle.raa if forkast else None)
    return feil, aggregat, skoler


def _i_omraade(sted, enhet):
    return enhet == "I" or enhet[1:] == sted[0 if enhet[0] == "K" else 1]


def sfo_grunn(rad, register):
    """«sfo_uten_skole» for en SFO med eget organisasjonsnummer som verken kilden eller registeret knytter til en skole."""
    return "sfo_uten_skole" if rad.type == udircsv.SKOLE and rad.enhet not in register else None


def les_sfo_barn(tabell, steder, register, ut):
    kolonner, dobbelt = {}, finn_dobbelt(tabell, steder)
    for k, treff in tabell.finn(r"(.+)\.(\d{4}-\d{2})\.Alle eierformer\.1\.-4\. årstrinn\.Alle trinn\.Antall barn"):
        kolonner[SFO_BARN[treff[1]]] = (k.navn, treff[2])
    ferdig(tabell, {navn for navn, _ in kolonner.values()})
    for rad in alle_rader(tabell):
        barn = rad[kolonner["sfo.barn"][0]]
        heltid = rad[kolonner["sfo.barn.heltid"][0]]
        if barn.status != T or (heltid.status == T and heltid.verdi > barn.verdi):
            stopp(f"{tabell.navn}: {rad.enhet} har {barn.raa!r} barn og {heltid.raa!r} med heltidsplass")
        grunn = sfo_grunn(rad, register)
        ut.linje("sfo", rad, "sfo.barn", "1-4", kolonner["sfo.barn"][1], tabell.navn, barn, grunn=grunn,
                 raa=forkast_dobbelt(rad, kolonner["sfo.barn"][0], dobbelt))
        ut.linje("sfo", rad, "sfo.barn.heltid", "1-4", kolonner["sfo.barn.heltid"][1], tabell.navn, heltid, n=barn, grunn=grunn,
                 raa=forkast_dobbelt(rad, kolonner["sfo.barn.heltid"][0], dobbelt))
    return dobbelt


def les_np(tabell, ut):
    """Prosent av elevene på hvert mestringsnivå, n = elever som deltok. Gir skalapoengene, til kontroll mot les_sb_grunnskole."""
    monster = r"(\d{4}-\d{2})\.([^.]+)\.(\d+)\. årstrinn\.Alle eierformer\.Alle kjønn\.(.+)"
    skala, brukt, telling = {}, set(), Counter()
    for (aar, proeve, trinn), k in _maaltabell(tabell, monster).items():
        brukt |= set(k.values())
        nivaaer = [k[f"Mestringsnivå {i}"] for i in range(1, NIVAAER[trinn] + 1)]
        if len(k) != len(nivaaer) + 3:
            stopp(f"{tabell.navn}: ukjente kolonner for {proeve} {trinn} {aar}")
        for rad in alle_rader(tabell):
            n = rad[k["Antall elever deltatt"]]
            skala[(rad.enhet, PROEVER[proeve], trinn, aar)] = (rad[k["Skalapoeng"]], n)
            celler = [rad[x] for x in nivaaer]
            antall_skjermet = sum(c.status == S for c in celler)
            if antall_skjermet == 1:
                stopp(f"{tabell.navn}: {rad.enhet} {proeve} {trinn} {aar} har ett skjermet nivå, og det kan regnes ut")
            if all(c.status == T for c in celler) and abs(sum(c.verdi for c in celler) - 100) > 0.35:
                stopp(f"{tabell.navn}: nivåene for {rad.enhet} {proeve} {trinn} {aar} summerer ikke til 100")
            if rad.type == udircsv.SKOLE:
                hva = "delvis" if 0 < antall_skjermet < len(celler) else {T: "full", S: "skjermet", TOM: "tom"}[celler[0].status]
                telling[(proeve, trinn, aar, hva)] += 1
            for nivaa, celle in enumerate(celler, start=1):
                ut.linje("np", rad, f"np.{PROEVER[proeve]}.nivaa{nivaa}", trinn, aar, tabell.navn, celle, n=n,
                         proeve=PROEVER[proeve], nivaa=nivaa)
    ferdig(tabell, brukt)
    return skala, telling


# ---------------------------------------------------------------- hjelpetall fra mellomlager/

def les_mellomlager(rot):
    """Det leseren trenger fra mellomlager/: elevtall, programmer, samlede tall, skalapoeng og register."""
    rot = Path(rot)
    if not (rot / "register" / "skoler.json").is_file():
        stopp(f"{rot} mangler registeret. Kjør de andre leserne først")
    elever = defaultdict(int)
    for linje in mellom.les_tall(rot / "tall" / "sb_gs_elever.jsonl.gz", valider=False):
        if linje["aar"] == "2026-27" and linje["variant"] in ("8", "9", "10") and linje["st"] == "tall":
            elever[linje["enhet"]] += linje["v"]
    program = {}
    for linje in mellom.les_tall(rot / "tall" / "sb_vgs_elever.jsonl.gz", valider=False):
        treff = re.fullmatch(r"velever\.prog\.(\w+)", linje["ind"])
        if treff and linje["aar"] == "2025-26" and linje["variant"] != "alle" and linje["st"] == "tall":
            program[(treff[1], linje["variant"], linje["enhet"])] = (linje["v"], linje["fil"])
    samlet = {}
    for navn in ("sluttet", "fravaer", "overganger"):
        for linje in mellom.les_tall(rot / "tall" / f"sb_vgs_{navn}.jsonl.gz", valider=False):
            samlet[(linje["enhet"], linje["ind"], linje["variant"], linje["aar"])] = linje
    skala = {}
    for linje in mellom.les_tall(rot / "tall" / "sb_gs_np.jsonl.gz", valider=False):
        treff = re.fullmatch(r"np\.(engelsk|lesing|regning)", linje["ind"])
        if treff and linje["utvalg"] == "alle":
            skala[(linje["enhet"], treff[1], linje["variant"], linje["aar"])] = linje
    with open(rot / "register" / "skoler.json", encoding="utf-8") as f:
        reg = json.load(f)
    register = {s["orgnr"]: s["eierform"] for liste in ("skoler", "utenfor") for s in reg[liste]}
    for s in reg["ikke_aktive"]:
        register.setdefault(s["orgnr"], None)
    return dict(elever), program, samlet, skala, register


def sted_per_rad(data):
    """{kildens kode på skolenivå: (kommunenummer, fylkesnummer)} fra råfilen for grunnskolen.

    Fylket leses for seg: kilden fører en skole i et annet fylke enn kommunen dens ligger i.
    """
    linjer = data.decode("utf-16-le").split("\n")
    hode = linjer[1].split("\t")
    nivaa, kommune, fylke, orgnr = (hode.index(x) for x in ("EnhetNivaa", "Kommunekode", "Fylkekode", "Organisasjonsnummer"))
    ut = {}
    for tekst in linjer[2:]:
        felt = tekst.split("\t")
        if len(felt) > orgnr and felt[nivaa] == "4":
            sted = (felt[kommune], felt[fylke])
            if ut.setdefault(felt[orgnr], sted) != sted:
                stopp(f"{felt[orgnr]} står på to steder i samme fil")
    return ut


# ---------------------------------------------------------------- kontroller

def samlet_navn(ind):
    """«vsluttet.yrk.antall» -> ("vsluttet.antall", "yrk"). None når indikatoren ikke er delt."""
    deler = ind.split(".")
    if len(deler) > 1 and deler[0] in ("vsluttet", "vfravaer", "vovergang") and deler[1] in ("sfb", "yrk"):
        return ".".join([deler[0]] + deler[2:]), deler[1]
    return None


def kontroller_delte(linjer, samlet):
    """Studieforberedende + yrkesfag mot det samlede tallet fra forrige uttrekk, for antall og nevner.

    Gir (like, ulike, kan_regnes_ut). kan_regnes_ut teller skolelinjer der det samlede tallet vises
    og nøyaktig ett av de to delte tallene er skjermet. Det skjermede kunne da regnes ut.
    """
    par = defaultdict(dict)
    for linje in linjer:
        funn = samlet_navn(linje["ind"])
        if funn:
            par[(linje["enhet"], funn[0], linje["variant"], linje["aar"])][funn[1]] = linje
    like, ulike, utledbar = 0, [], Counter()
    for nokkel, delt in par.items():
        hele = samlet.get(nokkel)
        if hele is None:
            ulike.append(nokkel)
            continue
        felter = ["n"] + (["v"] if nokkel[1].endswith(".antall") else [])
        for felt in felter:
            if hele["st"] != "tall" or any(d["st"] == "skjermet" for d in delt.values()):
                continue
            if sum(d[felt] or 0 for d in delt.values()) == hele[felt]:
                like += 1
            else:
                ulike.append(nokkel + (felt,))
        if mellom.er_orgnr(nokkel[0]) and hele["st"] == "tall":
            if [d["st"] for d in delt.values()].count("skjermet") == 1:
                utledbar[(nokkel[1], nokkel[2], nokkel[3])] += 1
    return like, ulike, utledbar


def kontroller_np(skala, tidligere):
    """Skalapoeng og antall deltatt i de nye filene mot forrige uttrekk."""
    ulike = []
    for nokkel, (celle, n) in skala.items():
        linje = tidligere.get(nokkel)
        if linje is None:
            if celle.status != TOM:
                ulike.append(nokkel)
        elif (celle.verdi, celle.status) != (linje["v"], linje["st"]) or n.verdi != linje["n"]:
            ulike.append(nokkel)
    return len(skala) - len(ulike), ulike


def kontroller_sum(linjer, avvist, inder):
    """Skolene og de avviste radene summerer til landstallet, for hver indikator, variant og periode."""
    summer, land = Counter(), {}
    for linje in list(linjer) + list(avvist):
        if linje["ind"] not in inder:
            continue
        nokkel = (linje["ind"], linje["variant"], linje["aar"])
        if linje["enhet"] == "I":
            land[nokkel] = linje["v"] if linje["st"] != "ugyldig" else udircsv.tolk_celle(linje["raa"]).verdi
        elif "grunn" in linje or mellom.er_orgnr(linje["enhet"]):
            summer[nokkel] += linje["v"] or 0
    return len(land), [k for k, v in land.items() if (v or 0) != summer[k]]


# ---------------------------------------------------------------- katalogen

RAPPORTER = {
    "sluttet": "Sluttet i løpet av året (Udir, Statistikkbanken, rapport VGO_slutta)",
    "fravaer": "Fravær i videregående skole (Udir, Statistikkbanken, rapport VGO_fravaer)",
    "overganger": "Overganger VGO – fylker og skoler (Udir, Statistikkbanken, rapport VGO_OvergangerV_FylkSkol)",
    "programomraader": "Elever – fylker og skoler (Udir, Statistikkbanken, rapport VGO_Elev_FylkSkol)",
    "sfo.barn": "Antall barn i SFO (Udir, Statistikkbanken, rapport GSK_GSI_SFO_BA)",
    "sfo": "Foreldrebetaling i SFO (Udir, Statistikkbanken, rapport GSK_GSI_SFO_FB)",
    "valgfag": "Valgfag (Udir, Statistikkbanken, rapport GSK_GSI_VF)",
    "spraak": "Fremmedspråk, fordypning og arbeidslivsfag (Udir, Statistikkbanken, rapport GSK_GSI_FREM_ARB)",
    "np": "Nasjonale prøver (Udir, Statistikkbanken, rapportene GSK_NP_Geo_Trinn5 for 5. trinn og GSK_NP_Geografisk "
          "for 8. og 9. trinn)",
}
SKJERMING = "Utdanningsdirektoratet skjermer noen av tallene av hensyn til personvern."
FAA = "Ved få elever kan én elev endre andelen mye. Se på antallet elever sammen med andelen."

UTFALLSTEKST = {   # nøkkel -> hva elevene gjorde, etter «som»
    "progresjon": "hadde gått videre til et høyere nivå, for eksempel fra Vg1 til Vg2 eller fra Vg2 til Vg3 eller lære",
    "ikke_progresjon": "ikke hadde gått videre til et høyere nivå",
    "ukjent": "er ført med ukjent utfall",
    "til_studieforberedende": "hadde gått videre på et studieforberedende utdanningsprogram",
    "til_paabygg": "hadde gått videre til påbygg",
    "til_bedrift": "var i opplæring i bedrift (lære)",
    "til_alternativ": "var på et alternativ til læreplass i bedrift",
    "til_yrkesfag": "hadde gått videre på et yrkesfaglig utdanningsprogram",
    "repetisjon": "gikk på samme trinn i samme utdanningsprogram",
    "omvalg": "hadde gjort omvalg",
    "ute": "ikke var i videregående opplæring",
}


def _tekst_for(ind, info, liste):
    """(navn, måleenhet, desimaler, lavBedre, n_betyr, forbehold, aar_forbehold) for en indikator."""
    omraade = info["omraade"]
    if omraade == "sluttet":
        gruppe = DELER[info["del_"]][2]
        antall = ind.endswith(".antall")
        hva = "Antall elever" if antall else "Andel av elevene"
        return (f"{hva} på {gruppe} som sluttet i løpet av skoleåret", "elever" if antall else "prosent", 0 if antall else 1,
                None if antall else True, f"Antall elever på {gruppe}",
                [f"Gjelder elevene på {gruppe}, alle trinn samlet.", SKJERMING] + ([] if antall else [FAA]), {})
    if omraade == "fravaer":
        gruppe, (enhet, maaltype) = DELER[info["del_"]][2], info["maal"].split("_")
        vitnemaal = info["type"] == "Vitnemålsfravær"
        navn = (f"{'Fravær som føres på vitnemålet' if vitnemaal else 'Totalt fravær'} på {gruppe}: {enhet}, "
                f"{'den midterste eleven' if maaltype == 'median' else 'gjennomsnitt per elev'}")
        forbehold = [f"Gjelder elevene på {gruppe}, alle trinn samlet.",
                     "Fravær i hele dager og i enkelttimer telles hver for seg."]
        aar = {}
        if vitnemaal:
            aar = {a: "Tallene er uvanlig lave i hele landet dette året, trolig på grunn av egne regler under koronapandemien. "
                      "De kan ikke sammenlignes med senere år."
                   for a in ("2020-21", "2021-22")}
        else:
            forbehold.append("Fravær som ikke føres på vitnemålet, er også med.")
            aar = {"2022-23": "Kilden har ingen tall for totalt fravær dette året.",
                   "2023-24": "Første år med totalt fravær. Tallene er usikre, og de bør ikke sammenlignes med senere år."}
        forbehold += ["Fraværet varierer mye fra år til år i hele landet. Sammenlign skoler i samme skoleår.", SKJERMING]
        return navn, enhet, 1, True, f"Antall elever på {gruppe} fraværet er regnet for", forbehold, aar
    if omraade == "overganger":
        gruppe = DELER[info["del_"]][2]
        utfall, _, lav = UTFALL[info["utfall"]]
        antall = ind.endswith(".antall")
        hva = "Antall elever" if antall else "Andel av elevene"
        forbehold = [f"Gjelder elevene som gikk på Vg1 eller Vg2 på {gruppe} ved skolen, og hvor de var 1. oktober året etter. "
                     f"Årstallet er året etter: 2025 gjelder elevene fra skoleåret 2024-25."]
        if utfall == "til_bedrift":
            forbehold.append("Elever som skal i lære, går vanligvis ut i bedrift etter Vg2. Se derfor på tallet for Vg2. "
                             "Andre velger påbygg eller et fag med Vg3 i skole. En lav andel betyr derfor ikke alltid at "
                             "elevene mangler læreplass."
                             if info["del_"] == "yrkesfag" else "Få elever på studieforberedende går rett ut i lære.")
        if utfall == "ute":
            forbehold.append("Elever som søkte læreplass og ikke hadde kontrakt 1. oktober, regnes også med her.")
        if utfall in ("repetisjon", "omvalg", "ute"):
            forbehold += [SKJERMING]
        if not antall:
            forbehold.append(FAA)
        return (f"{hva} på {gruppe} som året etter {UTFALLSTEKST[utfall].split(',')[0]}", "elever" if antall else "prosent",
                0 if antall else 1, None if antall else lav, f"Antall elever på trinnet på {gruppe}", forbehold, {})
    if omraade == "programomraader":
        omr = liste[info["kode"]]
        trinn = omr["trinn"].capitalize()
        return (f"Elever på programområdet {omr['navn']}" + ("" if trinn in omr["navn"] else f", {trinn}"), "elever", 0, None, None,
                [f"Antall elever på {trinn} per 1. oktober 2025.",
                 "Tallet viser hvor det går elever nå. Det viser ikke hva skolen tilbyr neste skoleår. Se fylkets "
                 "søkesider for det.",
                 "Noen svært små programområder er ikke med i oversikten, for eksempel reindrift, urmaker og båtbygger."], {})
    hvem = "barna" if omraade == "sfo" else "elevene"
    dobbelttekst = (f"Noen få kommuner har meldt de samme {hvem} to ganger. Der vises ikke tallet for kommunen. Tallet for landet "
                    f"og noen av fylkene er litt for høyt av samme grunn.")
    if ind == "sfo.barn":
        return ("Barn i SFO", "barn", 0, None, None,
                ["Antall barn på 1.–4. trinn med plass i skolens SFO per 1. oktober 2026.",
                 "Noen skoler har ikke egen SFO. Barna kan da ha plass et annet sted, som ikke er med her.", dobbelttekst], {})
    if ind == "sfo.barn.heltid":
        return ("Barn med heltidsplass i SFO", "barn", 0, None, "Antall barn i SFO",
                ["Antall barn på 1.–4. trinn med heltidsplass i skolens SFO per 1. oktober 2026. De er også med i tallet for "
                 "alle barn i SFO.",
                 "Mangler tallet, har skolen ikke meldt noen barn med heltidsplass.", dobbelttekst], {})
    if omraade == "sfo":
        plass = "heltidsplass" if ind.endswith("heltid") else "deltidsplass"
        felles = ["Tallet er meldt inn av skolen per 1. oktober 2026."]
        snitt = "Tallet for kommunen, fylket og landet er gjennomsnittet av skolene, også de private. Alle skoler teller likt."
        if ind.startswith("sfo.pris"):
            return (f"Pris for {plass} i SFO", "kroner i måneden", 0, None, None,
                    felles + ["Se prisen sammen med antall timer. Plassene er ikke like lange ved alle skoler."]
                    + (["Elever på 1.–3. trinn har rett til 12 timer gratis SFO i uken. Derfor er prisen ofte lavere enn på 4. trinn."]
                       if plass == "heltidsplass" else [])
                    + ["Familier med lav inntekt kan ha rett til lavere pris. Spør skolen eller kommunen.",
                       "Priser som er mye lavere enn ved de andre offentlige skolene i kommunen, og som åpenbart er feil, vises ikke.",
                       snitt], {})
        return (f"Timer i uken med {plass} i SFO", "timer i uken", 0, None, None,
                felles + ["Skolene kan ha regnet timene på ulike måter.",
                          "Timetall som åpenbart er feil, vises ikke. Det gjelder flere timer enn det er plass til utenom "
                          "skoletiden, og timer som ser ut til å gjelde én dag.", snitt], {})
    if omraade in ("valgfag", "spraak"):
        if omraade == "valgfag":
            fag = VALGFAG[info["fag"]][1]
            navn = f"Elever med valgfaget {fag}" if info["fag"] != "Andre godkjente valgfag" else "Elever med andre godkjente valgfag"
            forst = f"Antall elever på 8.–10. trinn som har {'valgfaget ' if 'Andre' not in info['fag'] else ''}{fag} per 1. oktober 2026."
            if fag is None:
                navn = "Elever som ikke hadde valgt valgfag ennå"
                forst = ("Antall elever på 8.–10. trinn som ikke hadde valgt valgfag per 1. oktober 2026, fordi faget starter "
                         "senere i skoleåret.")
        else:
            _, navn, tekst = SPRAAK[info["fag"]]
            forst = f"Antall elever på 8.–10. trinn som har {tekst} per 1. oktober 2026."
        forbehold = [forst, "Tallet viser hvilke fag elevene har nå. Skolen kan ha andre fag neste skoleår.",
                     "Mangler tallet, er det ikke meldt elever i faget, men kilden mangler opplysninger om noen av elevene ved skolen."]
        if omraade == "spraak":
            forbehold.append(dobbelttekst)
        if ind == "fordypning.arbeid":
            forbehold.append("Kilden forklarer ikke hva faget er.")
        return navn, "elever", 0, None, None, forbehold, {}
    nivaa, proeve = info["nivaa"], info["proeve"]
    return (f"Nasjonale prøver i {proeve}: andel av elevene på mestringsnivå {nivaa}", "prosent", 1, None,
            "Antall elever som deltok på prøven",
            (["Mestringsnivå 1 er det laveste."] if nivaa == 1 else
             ["Mestringsnivå 3 er det høyeste på 5. trinn og det midterste på 8. og 9. trinn."] if nivaa == 3 else
             ["Mestringsnivå 5 er det høyeste. Det brukes bare på 8. og 9. trinn."] if nivaa == 5 else
             ["Mestringsnivå 2 er det midterste på 5. trinn og det nest laveste på 8. og 9. trinn."] if nivaa == 2 else
             ["Mestringsnivå 4 er det nest høyeste. Det brukes bare på 8. og 9. trinn."])
            + ["5. trinn har tre nivåer. 8. og 9. trinn har fem. Fordelingen på 5. trinn kan derfor ikke sammenlignes med den på "
               "ungdomstrinnet.",
               "Prøvene tas om høsten og viser mest om det elevene har lært på trinnene før.",
               "Noen elever er fritatt eller deltar ikke. De er ikke med i fordelingen.",
               SKJERMING + " For noen skoler er bare noen av nivåene skjermet, og da er fordelingen ikke fullstendig.", FAA],
            {"2022-23": "Flere elever enn vanlig deltok ikke på prøvene dette året. Vær forsiktig med å sammenligne med andre år."})


def lag_katalog(ut, liste, versjon, dato):
    poster = []
    for ind, info in ut.info.items():
        navn, enhet, desimaler, lav, n_betyr, forbehold, aar_forbehold = _tekst_for(ind, info, liste)
        rapport = RAPPORTER["sfo.barn" if ind.startswith("sfo.barn") else info["omraade"]]
        poster.append({
            "ind": ind, "navn": navn, "maaleenhet": enhet, "desimaler": desimaler, "lavBedre": lav,
            "varianter": sorted(info["varianter"]), "aar": sorted(info["aar"]), "utvalg": ["alle"],
            "kilde": {"rapport": f"{rapport}. Hentet {dato}. Statistikkbankens versjonsmerke: {versjon}.", "filer": sorted(info["filer"])},
            "n_betyr": n_betyr, "forbehold": forbehold,
            "aar_forbehold": {a: t for a, t in aar_forbehold.items() if a in info["aar"]},
        })
    return poster


# ---------------------------------------------------------------- kjøring

def kjor(utmappe=UTMAPPE, mellomlager=mellom.MELLOMLAGER, raamappe=RAAMAPPE, si=print):
    if Path(utmappe).resolve() == Path(mellom.MELLOMLAGER).resolve():
        stopp("tillegget skal ikke skrives til mellomlager/")
    with open(OPPSETT, encoding="utf-8") as f:
        oppsett = json.load(f)
    tabeller, versjon, listedata = last_filer(oppsett, raamappe)
    liste = les_omraadeliste(listedata)
    elever, program, samlet, tidligere_np, register = les_mellomlager(mellomlager)
    ut, kontroller, merknader = Samler(), [], []

    for del_ in DELER:
        les_sluttet(tabeller[f"sluttet_{del_}"], del_, ut)
        les_fravaer(tabeller[f"fravaer_{del_}"], del_, ut)
        for trinn in ("vg1", "vg2"):
            les_overganger(tabeller[f"overganger_{trinn}_{del_}"], del_, trinn, ut)
    ikke_hentet = les_programomraader(tabeller, [p for p in oppsett["filer"] if p["fase"] == "hoved" and p["talltype"] == 2],
                                      liste, program, ut)
    steder = {navn: sted_per_rad(gzip.decompress((Path(raamappe) / f"{navn}.gz").read_bytes())) for navn in (
        "sfo_betaling_2026-27", "sfo_barn_2026-27", "valgfag_2026-27", "spraak_fordypning_arbeidslivsfag_2026-27")}
    feil, aggregat, skoler = les_sfo_betaling(tabeller["sfo_betaling_2026-27"], steder["sfo_betaling_2026-27"], register, ut)
    dobbelt = {"barn i SFO": les_sfo_barn(tabeller["sfo_barn_2026-27"], steder["sfo_barn_2026-27"], register, ut)}
    fagmonster = r"(?P<aar>\d{4}-\d{2})\.Alle eierformer\."
    trinnmonster = r"8\.-10\. årstrinn\.Alle trinn\.Alle kjønn\."
    bevis = {
        "valgfag": les_fag("valgfag", tabeller["valgfag_2026-27"],
                           fagmonster + trinnmonster + r"Antall elever med valgfag\.(?P<fag>.+)\.Antall",
                           {k: f"valgfag.{v[0]}" for k, v in VALGFAG.items()}, elever, steder["valgfag_2026-27"], ut),
        "språk, fordypning og arbeidslivsfag": les_fag(
            "spraak", tabeller["spraak_fordypning_arbeidslivsfag_2026-27"],
            fagmonster + r"(?P<fag>.+)\." + trinnmonster + "Antall", {k: v[0] for k, v in SPRAAK.items()}, elever,
            steder["spraak_fordypning_arbeidslivsfag_2026-27"], ut)}
    skala, nivaatelling = {}, Counter()
    for navn in ("np5_mestringsnivaa_2022-23_2026-27", "np8_9_mestringsnivaa_2022-23_2026-27"):
        s, t = les_np(tabeller[navn], ut)
        skala.update(s)
        nivaatelling.update(t)

    linjer = [x for o in OMRAADER for x in ut.tall[o]]
    avvist = [x for o in OMRAADER for x in ut.avvist[o]]

    like, ulike, utledbar = kontroller_delte(linjer, samlet)
    kontroller.append(("Studieforberedende + yrkesfag mot samlet tall fra 25.12.2026 (antall og antall elever)",
                       "ok" if not ulike else "AVVIK", f"{tusen(like)} like, {len(ulike)} ulike {ulike[:5] or ''}".strip()))
    kontroller.append(("Skjermede tall kan ikke regnes ut av det samlede tallet og den andre gruppen", "ok" if not utledbar else "AVVIK",
                       "når skolens samlede tall vises, er enten begge gruppene skjermet eller ingen av dem" if not utledbar
                       else f"{sum(utledbar.values())} tilfeller"))
    like, ulike = kontroller_np(skala, tidligere_np)
    kontroller.append(("Skalapoeng og antall deltatt mot forrige uttrekk", "ok" if not ulike else "AVVIK",
                       f"{tusen(like)} like, {len(ulike)} ulike {ulike[:5] or ''}".strip()))
    inder = {i for i in ut.info if i.startswith(("sfo.barn", "valgfag", "spraak", "fordypning", "arbeidslivsfag", "velever.omr"))}
    antall, ulike = kontroller_sum(linjer, avvist, inder)
    kontroller.append(("Skolene og de avviste radene summerer til landet (barn i SFO, fag, språk og programområder)",
                       "ok" if not ulike and antall == len(inder) else "AVVIK", f"{antall} landstall, {len(ulike)} avvik"))
    kontroller.append(("SFO: kildens snitt for kommuner, fylker og landet mot skolene", "ok",
                       "alle er gjennomsnittet av skolene (leseren stopper ellers)"))
    kontroller.append(("Kolonner i råfilene", "ok", f"alle er brukt i {len(tabeller)} filer; skalapoeng og usikkerhet er bare brukt til kontroll"))
    for kontroll, resultat, detaljer in kontroller:
        if resultat != "ok":
            stopp(f"{kontroll}: {detaljer}")

    navn = {r.enhet: r.navn for r in alle_rader(tabeller["sfo_betaling_2026-27"])}
    regler = {"timer over": f"mer enn {MAKS_TIMER} timer i uken",
              "timer under": f"heltidsplass på færre enn {MIN_TIMER_HELTID} timer i uken, trolig timer per dag",
              "pris under": "under en femtedel av den midterste prisen ved de andre offentlige skolene i kommunen"}
    for (enhet, ind, variant), regel in sorted(feil.items()):
        merknader.append(f"SFO, forkastet: {enhet} {navn[enhet]}, {ind} {variant}: {skoler[enhet][(ind, variant)]} ({regler[regel]}).")
    for (enhet, ind, variant), v in sorted(aggregat.items()):
        merknader.append(f"SFO, forkastet snitt: {enhet} {navn[enhet]}, {ind} {variant}: {v}. Skolene som er forkastet, flytter det mer "
                         f"enn {des(100 * MAKS_UTSLAG, 0)} prosent.")
    merknader.append("SFO med eget organisasjonsnummer uten vist kobling til en skole: "
                     + og(sorted({f"{x['enhet']} {x['navn']}" for x in ut.avvist["sfo"] if x["grunn"] == "sfo_uten_skole"})) + ".")
    dobbelt.update({hva: d for hva, (_, d) in bevis.items()})
    for hva, d in dobbelt.items():
        if d:
            merknader.append(f"{hva[0].upper() + hva[1:]}: elevene er telt to ganger i tallene for " + og(sorted(k for k in d if k[0] == "K"))
                             + f". Raden «(SENTRALT)» er lik summen av skolene, eller gir flere elever enn det går på trinnene. I landstallene utgjør det {tusen(sum(d['I'].values()))} "
                             f"(kolonnene lagt sammen). Tall for områder som blir mer enn {des(100 * MAKS_UTSLAG, 0)} prosent for høye, er forkastet.")
    for hva, (t, _) in bevis.items():
        merknader.append(f"{hva[0].upper() + hva[1:]}: ved {tusen(t['bevist'])} skoler summerer fagene til elevtallet på 8.–10. trinn, og fag uten "
                         f"tall er skrevet som 0. Ved {tusen(t['ikke bevist'])} er summen lavere, og fag uten tall er tomme.")
    merknader.append("Programområder som ikke er hentet: " + og(f"{k} {liste[k]['navn']}" for k in ikke_hentet)
                     + ". I programmer der skolen har elever på et av dem, er områder uten tall tomme, ikke 0.")
    for (proeve, trinn, aar, hva), antall in sorted(nivaatelling.items()):
        if aar == "2026-27":
            merknader.append(f"Mestringsnivå {proeve.lower()} {trinn}. trinn {aar}, {hva}: {tusen(antall)} skoler.")
    merknader.append(f"Tomme celler og manglende kolonner som er bevist å være 0: {tusen(sum(ut.null.values()))} linjer.")

    katalog = lag_katalog(ut, liste, versjon, ".".join(reversed(oppsett["uttrekket"]["dato"].split("-"))))
    for post in katalog:
        avvik = mellom.feil_i_katalogpost(post)
        if avvik:
            stopp(f"katalogposten for {post['ind']} er ugyldig: {'; '.join(avvik)}")
    for omraade in OMRAADER:
        mellom.skriv_tall(f"{NAVN}_{omraade}", ut.tall[omraade], rot=utmappe)
        sti = Path(utmappe) / "avvist" / f"{NAVN}_{omraade}.jsonl.gz"
        if ut.avvist[omraade]:
            mellom.skriv_avvist(f"{NAVN}_{omraade}", ut.avvist[omraade], rot=utmappe)
        elif sti.exists():
            sti.unlink()
        si(f"{NAVN}_{omraade}: {tusen(len(ut.tall[omraade]))} linjer, {tusen(len(ut.avvist[omraade]))} avvist")
    mellom.skriv_katalog(NAVN, katalog, rot=utmappe)
    mellom.skriv_rapport(NAVN, mellom.lag_rapport(NAVN, linjer, avvist, kontroller, merknader), rot=utmappe)
    avvik = mellom.kontroller_katalog(utmappe) + [str(x) for x in mellom.kontroller_unike_nokler(utmappe, stopp=False)]
    for tekst in avvik:
        print(f"AVVIK {tekst}", file=sys.stderr)
    si(f"{len(katalog)} indikatorer, {tusen(len(linjer))} linjer, {len(kontroller)} kontroller ok, {len(avvik)} avvik i katalogen")
    return 1 if avvik else 0


def main(argv=None):
    tolker = argparse.ArgumentParser(description="Leser tilleggsuttrekket fra statistikkbanken til mellomformatet.")
    tolker.add_argument("--ut", default=str(UTMAPPE), help="mappen det skrives til")
    tolker.add_argument("--mellomlager", default=str(mellom.MELLOMLAGER), help="mappen med elevtall og register (leses bare)")
    valg = tolker.parse_args(argv)
    try:
        return kjor(valg.ut, valg.mellomlager)
    except (Stopp, mellom.MellomFeil, udircsv.UdirCsvFeil) as feil:
        print(f"STOPPET: {feil}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
