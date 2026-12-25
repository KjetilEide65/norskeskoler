"""Leser Udirs statistikkbank for videregående opplæring til mellomformatet.

    python3 -I bygg/les_sb_videregaende.py
    python3 -I bygg/les_sb_videregaende.py --mellomlager <mappe> --fasit <mappe>   (prøvekjøring)

Leser oppsett/sb_videregaende.json og alle CSV-filene i raadata/statistikkbank/videregaende/
og skriver:

    mellomlager/tall/sb_vgs_<område>.jsonl.gz    elever, karakterer, sluttet, fravaer, overganger
    mellomlager/avvist/sb_vgs_<område>.jsonl.gz  bare når en fil har rader som ikke er en gyldig enhet
    mellomlager/katalog/sb_vgs.json              grunnlaget for hver indikator
    mellomlager/rapport/sb_vgs.md                dekning, kontroller, kolonnebruk og enheter som ikke er skoler
    kontroll/fasit/sb_vgs.json                   kontrolltall og regler mellomlageret skal treffe

Leseren er drevet av oppsettet. For hver fil sier oppsettet hvilke kolonner som skal finnes
(delene i kolonnenavnet og verdiene de kan ha), hvilke som kan mangle, og hva det betyr når
de mangler. Leseren eier bare oversettelsen fra kildens ord til indikator og variant
(tabellene under), tekstene til katalogen og kontrollene.

Leseren stopper med en klar feil, og skriver ingenting, når
  - en fil i manifestet mangler i oppsettet, eller omvendt, eller byte og sha256 ikke stemmer
  - filen har en verdikolonne som ikke står i oppsettet
  - en kolonne oppsettet venter, mangler uten at oppsettet sier «kan_mangle»
  - en verdikolonne ikke er brukt og ikke er uttrykkelig utelatt
  - en bruddtekst, en celle eller et mønster i filen ikke er noe leseren kjenner
  - en av kontrollene nederst gir avvik

To steder skriver leseren 0 der kilden ikke har noe tall, fordi 0 da er bevist:
  - elevtall: et trinn uten elever (tom celle, eller kolonne kilden har utelatt) når enheten
    har tall for alle trinn og trinnene med tall summerer til det tallet
  - overganger: et utfall ingen har (tom celle, eller kolonnegruppe kilden har utelatt) når
    enheten har nevner det året, og hovedgruppen for et delutfall er 0
Kilden skriver aldri 0 for et trinn selv. Uten regelen ville «ingen elever på trinnet» stått på
to måter (0 og tom), og en tom celle kunne blitt lest som «ikke publisert». Alle andre tomme
celler skrives som tomme. Hvor mange linjer det gjelder, står i rapporten.

Indikatorer (alle med utvalg «alle»):
  velever                    elever 1. oktober. Variant alle, vg1, vg2, vg3
  velever.prog.<kode>        det samme per utdanningsprogram (sfb, yrk, st, id, ...)
  vkar.<fagkode>.<type>      snittkarakter, n = antall elever. Type standpunkt, eksamen_skriftlig, eksamen_muntlig
  vsluttet, vsluttet.antall  andel og antall som sluttet i løpet av skoleåret, n = antall elever
  vfravaer.<type>.<mål>      type vitnemaal eller totalt; mål dager_median, timer_median, dager_snitt, timer_snitt
  vovergang.<utfall>         andel med utfallet året etter, n = elever på trinnet. Variant vg1, vg2
  vovergang.<utfall>.antall  antall elever med utfallet

Tallene i fasiten kommer fra kontrollørens målerapport og fra landsradene henteskriptet
førte i oppsettet, ikke fra denne leseren. De står som konstanter nederst i filen.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import itertools
import json
import re
import sys
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bygg import mellom, udircsv  # noqa: E402

ROT = Path(__file__).resolve().parent.parent
NAVN = "sb_vgs"
OPPSETT = ROT / "oppsett" / "sb_videregaende.json"
RAAMAPPE = ROT / "raadata" / "statistikkbank" / "videregaende"
FASITMAPPE = ROT / "kontroll" / "fasit"
OMRAADER = ("elever", "karakterer", "sluttet", "fravaer", "overganger")
SISTE_SKOLEAAR = "2025-26"

# ---------------------------------------------------------------- kildens ord -> indikator og variant

TRINN = {"Alle trinn": "alle", "Vg1": "vg1", "Vg2": "vg2", "Vg3": "vg3"}

KARAKTERTYPER = {
    "Standpunkt": ("standpunkt", "Standpunktkarakter", "standpunkt"),
    "Skriftlig eksamen": ("eksamen_skriftlig", "Karakter til skriftlig eksamen", "skriftlig eksamen"),
    "Muntlig eksamen": ("eksamen_muntlig", "Karakter til muntlig eksamen", "muntlig eksamen"),
}

# Karaktertyper som er helt tomme i en fagfil (alle rader, alle år, også landet). Kolonnene
# utelates uttrykkelig. Leseren stopper hvis en av dem får innhold, og hvis en type som ikke
# står her, er helt tom.
TOMME_KARAKTERTYPER = {
    "NOR1267": ("Muntlig eksamen",),
    "ENG1007": ("Muntlig eksamen",),
    "MAT1019": ("Muntlig eksamen",),
    "MAT1021": ("Muntlig eksamen",),
    "MAT1023": ("Muntlig eksamen",),
    "NAT1007": ("Skriftlig eksamen",),
    "HIS1010": ("Skriftlig eksamen",),
    "ENG1008": ("Skriftlig eksamen", "Standpunkt"),
    "MAT1020": ("Skriftlig eksamen", "Standpunkt"),
    "MAT1022": ("Skriftlig eksamen", "Standpunkt"),
    "MAT1024": ("Skriftlig eksamen", "Standpunkt"),
}

# Fagkode -> (navn til katalogen, trinn). Trinnet for norsk, engelsk, naturfag og historie står
# i oppsettets fagnavn og kontrolleres mot det. For matematikk står det ikke i filene eller i
# oppsettet: 1P og 1T er Vg1-fag og 2P er Vg2-fag på studieforberedende etter læreplanen.
FAG = {
    "NOR1267": ("norsk hovedmål, skriftlig", "Vg3"),
    "ENG1007": ("engelsk", "Vg1"),
    "MAT1019": ("matematikk 1P", "Vg1"),
    "MAT1021": ("matematikk 1T", "Vg1"),
    "MAT1023": ("matematikk 2P", "Vg2"),
    "NAT1007": ("naturfag", "Vg1"),
    "HIS1010": ("historie", "Vg3"),
    "ENG1008": ("engelsk, egen kode for muntlig eksamen", "Vg1"),
    "MAT1020": ("matematikk 1P, egen kode for muntlig-praktisk eksamen", "Vg1"),
    "MAT1022": ("matematikk 1T, egen kode for muntlig-praktisk eksamen", "Vg1"),
    "MAT1024": ("matematikk 2P, egen kode for muntlig-praktisk eksamen", "Vg2"),
}

FRAVAERTYPER = {"Vitnemålsfravær": ("vitnemaal", "Fravær som føres på vitnemålet"),
                "Totalt fravær": ("totalt", "Totalt fravær")}
FRAVAERMAAL = {
    "dager_median": ("dager, median per elev", "dager"),
    "timer_median": ("timer, median per elev", "timer"),
    "dager_snitt": ("dager, gjennomsnitt per elev", "dager"),
    "timer_snitt": ("timer, gjennomsnitt per elev", "timer"),
}

# (overgangskategori, overgang) -> (nøkkel, navn til katalogen, lavBedre for andelen)
UTFALL = {
    ("Progresjon", "Alle overganger"): ("progresjon", "progresjon", False),
    ("Ikke progresjon", "Alle overganger"): ("ikke_progresjon", "ikke progresjon", True),
    ("Ukjent", "Alle overganger"): ("ukjent", "ukjent utfall", None),
    ("Progresjon", "Overgang til studieforberedende utdanningsprogram"):
        ("til_studieforberedende", "overgang til studieforberedende utdanningsprogram", None),
    ("Progresjon", "Overgang til påbygg"): ("til_paabygg", "overgang til påbygg", None),
    ("Progresjon", "Overgang til opplæring i bedrift"): ("til_bedrift", "overgang til opplæring i bedrift", None),
    ("Progresjon", "Overgang til alternativ til læreplass"):
        ("til_alternativ", "overgang til alternativ til læreplass", None),
    ("Progresjon", "Overgang til yrkesfaglig utdanningsprogram"):
        ("til_yrkesfag", "overgang til yrkesfaglig utdanningsprogram", None),
    ("Ikke progresjon", "Repetisjon"): ("repetisjon", "repetisjon", None),
    ("Ikke progresjon", "Omvalg"): ("omvalg", "omvalg", None),
    ("Ikke progresjon", "Ute av videregående opplæring"): ("ute", "ute av videregående opplæring", True),
}

PROGRAMTYPER = {"SFB": "studieforberedende utdanningsprogram", "YRK": "yrkesfaglige utdanningsprogram"}

BRUDD_FYLKE = re.compile(r".+ er resultatet av en (oppdeling|sammenslåing) og har derfor ikke tall for tidligere årganger\.?")

# Kjennetegn i kildens navn på enheter som ikke er vanlige skoler. «grunnskole» teller bare
# når samme navn ikke også har «videregående».
KJENNETEGN = (
    ("eksamenskontor", re.compile(r"eksamen", re.I)),
    ("privatistenhet", re.compile(r"privatist", re.I)),
    ("nettskole", re.compile(r"nettskole", re.I)),
    ("voksenopplæring", re.compile(r"voksenoppl", re.I)),
    ("karrieresenter", re.compile(r"karriere", re.I)),
    ("fagskole", re.compile(r"fagskole", re.I)),
    ("skole ved sosial og medisinsk institusjon", re.compile(r"smi-skole", re.I)),
    ("kompetansesenter", re.compile(r"kompetansebygg", re.I)),
    ("grunnskole", re.compile(r"grunnskole", re.I)),
)

IKKE_SKOLER = ("Tallene omfatter alle enheter kilden fører på skolenivå, også voksenopplæring, nettskoler, "
               "eksamenskontor og privatistenheter. Hvilke enheter som vises som skoler, avgjøres mot skoleregisteret.")


class Stopp(Exception):
    """Lesingen kan ikke fortsette. Teksten sier hvorfor."""


def stopp(tekst):
    raise Stopp(tekst)


def tusen(x):
    """Heltall med mellomrom som tusenskille."""
    return f"{x:,}".replace(",", " ")


def des(x, d=1):
    """Tall med desimalkomma."""
    return f"{x:.{d}f}".replace(".", ",")


def norsk_dato(iso):
    """«2026-12-25T19:03:37Z» -> «25.12.2026»."""
    treff = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})T.*", iso)
    if not treff:
        stopp(f"oppsettet har et tidspunkt leseren ikke kan lese: {iso!r}")
    return f"{treff[3]}.{treff[2]}.{treff[1]}"


def og(liste):
    """«a», «a og b», «a, b og c»."""
    liste = list(liste)
    if len(liste) <= 1:
        return "".join(liste)
    return ", ".join(liste[:-1]) + " og " + liste[-1]


# ---------------------------------------------------------------- oppsett og filer

class Ventet(NamedTuple):
    """En kolonne oppsettet sier filen skal ha."""
    navn: str
    aar: str
    verdier: dict
    kan_mangle: bool
    merknad: str


class Fil:
    """En lest råfil med oppsettsposten sin og regnskapet over hvilke kolonner som er brukt."""

    def __init__(self, post, tabell, ventet):
        self.post = post
        self.navn = post["navn"]
        self.tabell = tabell
        self.ventet = ventet
        self.per_navn = {v.navn: v for v in ventet}
        self.rader = tabell.rader + tabell.avvist
        self.brukt = {}       # kolonnenavn -> [(ind, variant, aar, felt)]
        self.utelatt = {}     # kolonnenavn -> grunn
        self.satt_til_null = []   # kolonner som mangler i filen og betyr 0 etter oppsettet
        self.hentet = post["lagret"]["hentet"]

    def har(self, navn):
        return self.tabell.har(navn)

    def bruk(self, navn, ind, variant, aar, felt):
        self.brukt.setdefault(navn, []).append((ind, variant, aar, felt))

    def kolonnenavn(self, ventet, **bytt):
        """Navnet på kolonnen med samme deler som ventet, bortsett fra delene som byttes."""
        verdier = dict(ventet.verdier, **bytt)
        return ".".join([ventet.aar] + [verdier[d] for d in self.post["kolonner"]["deler"][1:]])

    def krev_deler(self, *deler):
        if tuple(self.post["kolonner"]["deler"]) != deler:
            stopp(f"{self.navn}: oppsettet har delene {self.post['kolonner']['deler']}, leseren for rapporten "
                  f"{self.post['rapport']} kjenner bare {list(deler)}")

    def krev_verdier(self, ventet, **krav):
        for del_, verdi in krav.items():
            if ventet.verdier[del_] != verdi:
                stopp(f"{self.navn}: kolonnen «{ventet.navn}» har {del_} «{ventet.verdier[del_]}». Leseren kjenner "
                      f"bare «{verdi}» og har ingen indikator for noe annet")

    def krev_merknad(self, ventet, *biter):
        for bit in biter:
            if bit not in ventet.merknad:
                stopp(f"{self.navn}: kolonnen «{ventet.navn}» kan mangle, men oppsettets merknad sier ikke «{bit}». "
                      f"Leseren vet da ikke hva en manglende kolonne eller tom celle betyr")


def ventede_kolonner(post):
    """Kolonnene oppsettet sier filen skal ha: alle år ganger alle verdier i hver variant."""
    navn, kol = post["navn"], post["kolonner"]
    deler = kol["deler"]
    if not deler or deler[0] != "aar":
        stopp(f"{navn}: første del i kolonnenavnet skal være «aar» i oppsettet, fikk {deler!r}")
    ut, sett = [], set()
    for variant in kol["varianter"]:
        ukjente = sorted(set(variant) - set(deler[1:]) - {"kan_mangle", "merknad", "bare_aar"})
        mangler = [d for d in deler[1:] if d not in variant]
        if ukjente or mangler:
            stopp(f"{navn}: en variant i oppsettet har ukjente felt {ukjente} eller mangler delene {mangler}")
        aarliste = variant.get("bare_aar", post["aar"])
        if any(a not in post["aar"] for a in aarliste):
            stopp(f"{navn}: «bare_aar» i oppsettet har et år som ikke står i postens år")
        for aar in aarliste:
            for verdier in itertools.product(*(variant[d] for d in deler[1:])):
                kolonnenavn = ".".join((aar,) + verdier)
                if kolonnenavn in sett:
                    stopp(f"{navn}: oppsettet gir kolonnen «{kolonnenavn}» to ganger")
                sett.add(kolonnenavn)
                ut.append(Ventet(kolonnenavn, aar, dict(zip(deler[1:], verdier)),
                                 bool(variant.get("kan_mangle")), variant.get("merknad", "")))
    return ut


def les_raafil(post):
    """Leser filen posten peker på, og kontrollerer byte og sha256 mot oppsettet. Gir de utpakkede bytene."""
    lagret = post["lagret"]
    sti = ROT / lagret["fil"]
    if not sti.is_file():
        stopp(f"{post['navn']}: filen {lagret['fil']} står i oppsettet, men finnes ikke")
    try:
        data = gzip.decompress(sti.read_bytes())
    except (OSError, EOFError) as feil:
        stopp(f"{post['navn']}: {lagret['fil']} er ikke gyldig gzip ({feil})")
    sha = hashlib.sha256(data).hexdigest()
    if len(data) != lagret["byte"] or sha != lagret["sha256"]:
        stopp(f"{post['navn']}: {lagret['fil']} er ikke filen oppsettet beskriver "
              f"({len(data)} byte og sha256 {sha[:12]}…, oppsettet sier {lagret['byte']} byte og {lagret['sha256'][:12]}…)")
    return data


def last_filer(oppsett):
    """Leser alle CSV-filene. Gir (filer, kildeversjon, ikke_hentet), og stopper når oppsett, manifest og disk er uenige."""
    csv, andre = udircsv.csv_filer(RAAMAPPE)
    i_manifest = {sti.resolve() for sti in csv}
    filer, ikke_hentet, i_oppsett = [], [], set()
    versjoner = set()
    for post in oppsett["filer"]:
        if post["type"] != "csv":
            if post["type"] != "json" or not post.get("lagret"):
                stopp(f"{post['navn']}: leseren kjenner ikke posttypen {post['type']!r}")
            innhold = json.loads(les_raafil(post))
            versjoner.add(innhold.get("dataChanged"))
            continue
        if not post.get("lagret"):
            if not post.get("valgfri"):
                stopp(f"{post['navn']}: posten har ingen lagret fil og er ikke merket «valgfri» i oppsettet")
            ikke_hentet.append(post)
            continue
        sti = (ROT / post["lagret"]["fil"]).resolve()
        if sti not in i_manifest:
            stopp(f"{post['navn']}: {post['lagret']['fil']} står i oppsettet, men er ikke ført som CSV i manifestet")
        i_oppsett.add(sti)
        data = les_raafil(post)
        tabell = udircsv.tolk_tabell(data, post["navn"])
        ventet = ventede_kolonner(post)
        i_fil = {k.navn for k in tabell.verdikolonner}
        ukjente = sorted(i_fil - {v.navn for v in ventet})
        if ukjente:
            stopp(f"{post['navn']}: filen har {len(ukjente)} verdikolonner som ikke står i oppsettet. "
                  f"Første: «{ukjente[0]}»")
        mangler = [v.navn for v in ventet if v.navn not in i_fil and not v.kan_mangle]
        if mangler:
            stopp(f"{post['navn']}: filen mangler {len(mangler)} kolonner som oppsettet venter og ikke sier kan mangle. "
                  f"Første: «{mangler[0]}»")
        for brudd in tabell.bruddkolonner:
            if brudd.gjelder not in i_fil:
                stopp(f"{post['navn']}: bruddkolonnen «{brudd.navn}» hører ikke til noen verdikolonne i filen")
        if len({rad.enhet for rad in tabell.rader + tabell.avvist}) != len(tabell.rader) + len(tabell.avvist):
            stopp(f"{post['navn']}: samme enhet står på flere rader etter sammenslåing. Leseren venter én rad per enhet")
        fil = Fil(post, tabell, ventet)
        # Linjeskiftet i filen (UTF-16LE): «\r\n» gir CRLF, ellers LF. Rapporten sier fra hvis oppsettet sier noe annet.
        fil.linjeskift = "CRLF" if "\r\n".encode("utf-16-le") in data else "LF"
        filer.append(fil)
    uten_post = sorted(str(sti.name) for sti in i_manifest - i_oppsett)
    if uten_post:
        stopp(f"manifestet har CSV-filer som ikke står i oppsettet: {', '.join(uten_post)}")
    if len(versjoner) != 1 or None in versjoner:
        stopp(f"statistikkbankens versjonsmerke er ikke det samme før og etter uttrekket: {sorted(map(str, versjoner))}")
    return filer, versjoner.pop(), ikke_hentet


# ---------------------------------------------------------------- samleren

class Samler:
    """Tar imot linjene fra leserne og husker det katalogen og rapporten trenger."""

    def __init__(self):
        self.tall = {omraade: [] for omraade in OMRAADER}
        self.avvist = {omraade: [] for omraade in OMRAADER}
        self.ind = {}                               # ind -> opplysninger til katalogen
        self.landsbrudd = defaultdict(dict)         # ind -> {aar: tekst}
        self.fylkesbrudd = defaultdict(set)         # ind -> {aar}
        self.bruddtekster = Counter()               # (fil, aar, radtype, tekst) -> antall celler
        self.manglende_null = defaultdict(list)     # ind -> [(variant, aar)] der kolonnen mangler og betyr 0
        # (ind, variant) -> tilfeller der tom celle eller manglende kolonne er skrevet som 0. I
        # elevtall er ett tilfelle én linje. I overganger er det to: andelen og antallet.
        self.tom_til_null = Counter()
        self.null_fra_kolonne = Counter()
        self.elevtall_tom_til_null = Counter()      # radtype -> elevtallslinjer der tom celle er skrevet som 0
        self.linjer_uten_kolonne = Counter()        # «null» eller «tom» -> linjer for kolonner kilden har utelatt

    def indikator(self, ind, omraade, fil, **opplysninger):
        post = self.ind.setdefault(ind, dict(omraade=omraade, filer=[], hentet=[], varianter=[], aar=[],
                                             rapport=fil.post["rapport"], rapporttittel=fil.post["rapporttittel"],
                                             **opplysninger))
        if post["omraade"] != omraade or post["rapport"] != fil.post["rapport"]:
            stopp(f"indikatoren {ind} kommer fra to ulike rapporter eller områder")
        if fil.navn not in post["filer"]:
            post["filer"].append(fil.navn)
            post["hentet"].append(fil.hentet)
        return post

    def linje(self, rad, ind, variant, aar, fil, verdi, n=None):
        post = self.ind[ind]
        if variant not in post["varianter"]:
            post["varianter"].append(variant)
        if aar not in post["aar"]:
            post["aar"].append(aar)
        linje = mellom.lag_linje(rad.enhet, ind, variant, aar, fil.navn, verdi, n=n, grunn=rad.grunn,
                                 navn=rad.navn if rad.grunn else None)
        (self.avvist if rad.grunn else self.tall)[post["omraade"]].append(linje)
        return linje


# ---------------------------------------------------------------- leserne, én per rapport

def les_elevtall(fil, ut):
    """Elever 1. oktober: velever, og velever.prog.<kode> når posten gjelder ett utdanningsprogram.

    Et trinn uten elever skrives som 0. Kilden skriver aldri 0 selv: den lar cellen stå tom, og
    den utelater hele trinnkolonnen når ingen i landet går på trinnet (oppsettet: «Manglende
    kolonne betyr 0 elever»). Begge deler skrives som 0 for en enhet som har tall for alle
    trinn, og bare når trinnene med tall summerer til det tallet. Da kan ikke trinnet uten tall
    ha elever. En enhet uten tall for alle trinn har ingen elever i tellingen det året, og får
    tomme linjer.
    """
    fil.krev_deler("aar", "trinn", "eierform", "kjonn", "maaltall")
    program = fil.post.get("program")
    if program is None:
        if "Alle utdanningsprogram" not in fil.post.get("ikke_i_kolonnenavn", {}).get("utdanningsprogram", ""):
            stopp(f"{fil.navn}: posten har ikke «program», og oppsettet sier ikke at filen gjelder alle utdanningsprogram")
        ind = "velever"
        ut.indikator(ind, "elever", fil, gruppe="elever")
    else:
        ind = f"velever.prog.{program['kode'].lower()}"
        ut.indikator(ind, "elever", fil, gruppe="program", program=program)
    per_aar = defaultdict(dict)   # aar -> {variant: Ventet}
    for ventet in fil.ventet:
        fil.krev_verdier(ventet, eierform="Alle eierformer", kjonn="Alle kjønn", maaltall="Antall elever")
        variant = TRINN.get(ventet.verdier["trinn"])
        if variant is None:
            stopp(f"{fil.navn}: ukjent trinn «{ventet.verdier['trinn']}» i oppsettet")
        per_aar[ventet.aar][variant] = ventet
    T, S, TOM = udircsv.TALL, udircsv.SKJERMET, udircsv.TOM
    for aar, sett in per_aar.items():
        if set(sett) != set(TRINN.values()):
            stopp(f"{fil.navn}: oppsettet har ikke alle trinn, Vg1, Vg2 og Vg3 for {aar}, men {sorted(sett)}")
        alle = sett["alle"].navn
        if not fil.har(alle):
            stopp(f"{fil.navn}: «{alle}» mangler. Uten tallet for alle trinn kan ikke trinnene leses")
        fil.bruk(alle, ind, "alle", aar, "v")
        trinn = {variant: sett[variant] for variant in TRINN.values() if variant != "alle"}
        for variant, ventet in trinn.items():
            if fil.har(ventet.navn):
                fil.bruk(ventet.navn, ind, variant, aar, "v")
            else:   # kolonnen mangler: oppsettet må si at det betyr 0 elever på trinnet
                fil.krev_merknad(ventet, "Manglende kolonne betyr 0 elever")
                fil.satt_til_null.append(ventet.navn)
                ut.manglende_null[ind].append((variant, aar))
        for rad in fil.rader:
            hvem = f"{fil.navn}: {rad.enhet} {aar}"
            total = rad[alle]
            celler = {variant: rad[ventet.navn] if fil.har(ventet.navn) else None for variant, ventet in trinn.items()}
            med_celle = [celle for celle in celler.values() if celle is not None]
            if total.status == S or any(celle.status == S for celle in med_celle):
                stopp(f"{hvem}: elevtallet er skjermet. Det kjenner ikke leseren, og et trinn kan da ikke settes til 0")
            ut.linje(rad, ind, "alle", aar, fil, total)
            if total.status == TOM:
                if any(celle.status != TOM for celle in med_celle):
                    stopp(f"{hvem}: et trinn har tall, men alle trinn er tom")
                for variant, celle in celler.items():
                    ut.linje(rad, ind, variant, aar, fil, None)
                    ut.linjer_uten_kolonne["tom"] += celle is None
                continue
            med_tall = [celle.verdi for celle in med_celle if celle.status == T]
            if any(not isinstance(verdi, int) or verdi < 0 for verdi in med_tall + [total.verdi]):
                stopp(f"{hvem}: et elevtall er ikke et heltall fra 0 og opp")
            if sum(med_tall) != total.verdi:
                stopp(f"{hvem}: trinnene med tall summerer til {sum(med_tall)}, alle trinn er {total.verdi}. "
                      f"Da kan ikke et trinn uten tall settes til 0")
            for variant, celle in celler.items():
                if celle is None:           # kolonnen mangler i kilden
                    ut.linje(rad, ind, variant, aar, fil, 0)
                    ut.null_fra_kolonne[(ind, variant)] += 1
                    ut.linjer_uten_kolonne["null"] += 1
                elif celle.status == TOM:   # tom celle: bevist 0 av summen over
                    ut.linje(rad, ind, variant, aar, fil, 0)
                    ut.tom_til_null[(ind, variant)] += 1
                    ut.elevtall_tom_til_null[rad.type] += 1
                else:
                    ut.linje(rad, ind, variant, aar, fil, celle)


def les_karakterer(fil, ut):
    """Snittkarakter per fagkode og karaktertype: vkar.<fagkode>.<type>, n = antall elever."""
    fil.krev_deler("aar", "karaktertype", "eierform", "kjonn", "maaltall")
    fag = fil.post.get("fag") or stopp(f"{fil.navn}: karakterposten mangler «fag» i oppsettet")
    kode = fag["kode"]
    if kode not in FAG or kode not in TOMME_KARAKTERTYPER:
        stopp(f"{fil.navn}: leseren har ikke navn, trinn og karaktertyper for fagkoden {kode}")
    trinn_i_navn = re.search(r"\bVg[123]\b", fag["navn"])
    if trinn_i_navn and trinn_i_navn[0] != FAG[kode][1]:
        stopp(f"{fil.navn}: oppsettet sier {trinn_i_navn[0]} for {kode}, leseren sier {FAG[kode][1]}")
    for rad in fil.rader:
        if rad.gruppe.get("Vurderingsfagkode") != kode:
            stopp(f"{fil.navn}: raden for {rad.enhet} gjelder fagkoden {rad.gruppe.get('Vurderingsfagkode')!r}, ikke {kode}")
    grupper = defaultdict(dict)   # (aar, karaktertype) -> {maaltall: Ventet}
    for ventet in fil.ventet:
        fil.krev_verdier(ventet, eierform="Alle eierformer", kjonn="Alle kjønn")
        grupper[(ventet.aar, ventet.verdier["karaktertype"])][ventet.verdier["maaltall"]] = ventet
    har_innhold = Counter()
    for (aar, karaktertype), par in grupper.items():
        if karaktertype not in KARAKTERTYPER or set(par) != {"Snittkarakter", "Antall elever"}:
            stopp(f"{fil.navn}: ukjent karaktertype eller måltall i oppsettet: {karaktertype!r}, {sorted(par)}")
        snitt, antall = par["Snittkarakter"].navn, par["Antall elever"].navn
        fylt = sum(1 for rad in fil.rader for navn in (snitt, antall) if rad[navn].status != udircsv.TOM)
        if karaktertype in TOMME_KARAKTERTYPER[kode]:
            if fylt:
                stopp(f"{fil.navn}: {karaktertype} er ført som helt tom for {kode} i leseren, men {aar} har "
                      f"{fylt} celler med innhold. Ta typen ut av TOMME_KARAKTERTYPER")
            for navn in (snitt, antall):
                fil.utelatt[navn] = f"helt tom: kilden har ingen tall for {karaktertype.lower()} på fagkoden {kode}"
            continue
        har_innhold[karaktertype] += fylt
        ind = f"vkar.{kode.lower()}.{KARAKTERTYPER[karaktertype][0]}"
        ut.indikator(ind, "karakterer", fil, gruppe="karakter", fag=fag, karaktertype=karaktertype,
                     hoerer_til=fil.post.get("hoerer_til"))
        fil.bruk(snitt, ind, "alle", aar, "v")
        fil.bruk(antall, ind, "alle", aar, "n")
        for rad in fil.rader:
            ut.linje(rad, ind, "alle", aar, fil, rad[snitt], n=rad[antall])
    for karaktertype in KARAKTERTYPER:
        if karaktertype not in TOMME_KARAKTERTYPER[kode] and not har_innhold[karaktertype]:
            stopp(f"{fil.navn}: {karaktertype} er helt tom for {kode}. Før typen i TOMME_KARAKTERTYPER, "
                  f"så utelates kolonnene uttrykkelig")


def les_sluttet(fil, ut):
    """Sluttet i løpet av skoleåret: vsluttet (andel) og vsluttet.antall, begge med n = antall elever."""
    fil.krev_deler("aar", "eierform", "trinn", "kjonn", "maaltall")
    grupper = defaultdict(dict)
    for ventet in fil.ventet:
        fil.krev_verdier(ventet, eierform="Alle eierformer", trinn="Alle trinn", kjonn="Alle kjønn")
        grupper[ventet.aar][ventet.verdier["maaltall"]] = ventet
    for ind in ("vsluttet", "vsluttet.antall"):
        ut.indikator(ind, "sluttet", fil, gruppe="sluttet")
    for aar, sett in grupper.items():
        if set(sett) != {"Andel sluttet", "Antall elever", "Antall sluttet"}:
            stopp(f"{fil.navn}: ukjente måltall i oppsettet for {aar}: {sorted(sett)}")
        andel, elever, sluttet = (sett[m].navn for m in ("Andel sluttet", "Antall elever", "Antall sluttet"))
        fil.bruk(andel, "vsluttet", "alle", aar, "v")
        fil.bruk(elever, "vsluttet", "alle", aar, "n")
        fil.bruk(sluttet, "vsluttet.antall", "alle", aar, "v")
        fil.bruk(elever, "vsluttet.antall", "alle", aar, "n")
        for rad in fil.rader:
            ut.linje(rad, "vsluttet", "alle", aar, fil, rad[andel], n=rad[elever])
            ut.linje(rad, "vsluttet.antall", "alle", aar, fil, rad[sluttet], n=rad[elever])


def les_fravaer(fil, ut):
    """Fravær: vfravaer.<type>.<mål>, n = antall elever for samme fraværstype og år."""
    fil.krev_deler("aar", "eierform", "kjonn", "utdanningstype", "utdanningsprogram", "fravaertype", "maaltall")
    if "Alle trinn" not in fil.post.get("ikke_i_kolonnenavn", {}).get("trinn", ""):
        stopp(f"{fil.navn}: oppsettet sier ikke at fraværet gjelder alle trinn")
    felt_for = {maaltall: opplysning["felt"] for maaltall, opplysning in fil.post["kolonner"]["maaltall"].items()}
    grupper = defaultdict(dict)
    for ventet in fil.ventet:
        fil.krev_verdier(ventet, eierform="Alle eierformer", kjonn="Alle kjønn",
                         utdanningstype="Alle utdanningsprogram", utdanningsprogram="Alle utdanningsprogram")
        grupper[(ventet.aar, ventet.verdier["fravaertype"])][felt_for.get(ventet.verdier["maaltall"])] = ventet
    for (aar, fravaertype), sett in grupper.items():
        if fravaertype not in FRAVAERTYPER or set(sett) != set(FRAVAERMAAL) | {"elever"}:
            stopp(f"{fil.navn}: ukjent fraværstype eller måltall i oppsettet: {fravaertype!r}, {sorted(map(str, sett))}")
        elever = sett["elever"].navn
        for maal in FRAVAERMAAL:
            ind = f"vfravaer.{FRAVAERTYPER[fravaertype][0]}.{maal}"
            post = ut.indikator(ind, "fravaer", fil, gruppe="fravaer", fravaertype=fravaertype, maal=maal,
                                alle_aar=list(fil.post["aar"]))
            del post  # opplysningene brukes av katalogen
            fil.bruk(sett[maal].navn, ind, "alle", aar, "v")
            fil.bruk(elever, ind, "alle", aar, "n")
            for rad in fil.rader:
                ut.linje(rad, ind, "alle", aar, fil, rad[sett[maal].navn], n=rad[elever])


def les_overganger(fil, ut):
    """Overganger året etter: vovergang.<utfall> (andel) og vovergang.<utfall>.antall, n = elever på trinnet.

    Oppsettet sier at en manglende kolonnegruppe betyr 0 overganger, og at en tom celle i en
    kolonne som finnes, også betyr 0. Det gjelder enheter som har elever i statistikken det
    året (nevneren for «Progresjon, alle overganger» er et tall). En enhet uten nevner det
    året har ingen tall, og får tomme linjer.
    """
    fil.krev_deler("aar", "utdanningstype", "utdanningsprogram", "programomraade", "kjonn",
                   "overgangkategori", "overgang", "maaltall")
    treff = re.match(r"(Vg[12]) \(TrinnID \d+\)", fil.post.get("ikke_i_kolonnenavn", {}).get("trinn", ""))
    if not treff:
        stopp(f"{fil.navn}: oppsettet sier ikke hvilket trinn overgangene gjelder (ikke_i_kolonnenavn.trinn)")
    variant = treff[1].lower()
    maal = ("Andel overganger", "Antall elever", "Antall overganger")
    grupper = defaultdict(dict)   # (aar, kategori, overgang) -> {maaltall: Ventet}
    for ventet in fil.ventet:
        fil.krev_verdier(ventet, utdanningstype="Alle utdanningsprogram", utdanningsprogram="Alle utdanningsprogram",
                         programomraade="Alle programområder", kjonn="Alle kjønn")
        nokkel = (ventet.aar, ventet.verdier["overgangkategori"], ventet.verdier["overgang"])
        grupper[nokkel][ventet.verdier["maaltall"]] = ventet
    T, S, TOM = udircsv.TALL, udircsv.SKJERMET, udircsv.TOM
    for (aar, kategori, overgang), sett in grupper.items():
        if (kategori, overgang) not in UTFALL or set(sett) != set(maal):
            stopp(f"{fil.navn}: ukjent overgang eller måltall i oppsettet: {kategori!r}, {overgang!r}, {sorted(sett)}")
        andel, elever, antall = (sett[m] for m in maal)
        finnes = [fil.har(v.navn) for v in (andel, elever, antall)]
        if any(finnes) != all(finnes):
            stopp(f"{fil.navn}: bare noen av de tre kolonnene for {aar} {kategori} / {overgang} finnes i filen")
        finnes = finnes[0]
        kan_mangle = andel.kan_mangle
        if kan_mangle:
            fil.krev_merknad(andel, "Manglende kolonne betyr altså 0 overganger",
                             "Tom celle i en kolonne som finnes betyr også 0")
        ind = f"vovergang.{UTFALL[(kategori, overgang)][0]}"
        for navn in (ind, f"{ind}.antall"):
            ut.indikator(navn, "overganger", fil, gruppe="overgang", utfall=(kategori, overgang),
                         er_antall=navn.endswith(".antall"))
        nevner = fil.kolonnenavn(andel, overgangkategori="Progresjon", overgang="Alle overganger", maaltall="Antall elever")
        er_del = overgang != "Alle overganger"
        hovedgruppe = fil.kolonnenavn(andel, overgang="Alle overganger", maaltall="Antall overganger")
        if not fil.har(nevner) or (er_del and not fil.har(hovedgruppe)):
            stopp(f"{fil.navn}: {aar} mangler nevneren eller hovedgruppen «{kategori}, alle overganger»")
        if finnes:
            fil.bruk(andel.navn, ind, variant, aar, "v")
            fil.bruk(elever.navn, ind, variant, aar, "n")
            fil.bruk(antall.navn, f"{ind}.antall", variant, aar, "v")
            fil.bruk(elever.navn, f"{ind}.antall", variant, aar, "n")
        else:
            fil.satt_til_null += [andel.navn, elever.navn, antall.navn]
            for navn in (ind, f"{ind}.antall"):
                ut.manglende_null[navn].append((variant, aar))
        for rad in fil.rader:
            n = rad[nevner]
            if n.status == S:
                stopp(f"{fil.navn}: nevneren for {rad.enhet} {aar} er skjermet. Det kjenner ikke leseren")
            hvem = f"{fil.navn}: {rad.enhet} {aar} {kategori} / {overgang}"
            if not finnes:
                if n.status == T:
                    ut.linje(rad, ind, variant, aar, fil, 0.0, n=n.verdi)
                    ut.linje(rad, f"{ind}.antall", variant, aar, fil, 0, n=n.verdi)
                    ut.null_fra_kolonne[(ind, variant)] += 1
                    ut.linjer_uten_kolonne["null"] += 2
                else:
                    ut.linje(rad, ind, variant, aar, fil, None)
                    ut.linje(rad, f"{ind}.antall", variant, aar, fil, None)
                    ut.linjer_uten_kolonne["tom"] += 2
                continue
            a, e, t = rad[andel.navn], rad[elever.navn], rad[antall.navn]
            statuser = (a.status, e.status, t.status)
            if n.status == TOM:
                if statuser != (TOM, TOM, TOM):
                    stopp(f"{hvem}: enheten har ingen nevner dette året, men cellene er ikke tomme: {statuser}")
            elif statuser == (T, T, T) or (statuser == (S, T, S) and er_del):
                if e.verdi != n.verdi:
                    stopp(f"{hvem}: antall elever er {e.verdi}, men nevneren for progresjon er {n.verdi}")
            elif statuser == (TOM, TOM, TOM) and kan_mangle:
                # Tom celle der enheten har elever: 0 etter oppsettet. Kontroll: hovedgruppen er 0.
                if er_del and not (rad[hovedgruppe].status == T and rad[hovedgruppe].verdi == 0):
                    stopp(f"{hvem}: cellen er tom, men hovedgruppen «{kategori}» har {rad[hovedgruppe].raa!r} "
                          f"overganger. Da kan ikke tom bety 0")
                ut.linje(rad, ind, variant, aar, fil, 0.0, n=n.verdi)
                ut.linje(rad, f"{ind}.antall", variant, aar, fil, 0, n=n.verdi)
                ut.tom_til_null[(ind, variant)] += 1
                continue
            else:
                stopp(f"{hvem}: ukjent mønster i cellene (andel, antall elever, antall overganger): {statuser}")
            ut.linje(rad, ind, variant, aar, fil, a, n=e)
            ut.linje(rad, f"{ind}.antall", variant, aar, fil, t, n=e)


LESERE = {
    "VGO_Elev_FylkSkol": les_elevtall,
    "VGO_VGOkarakterer": les_karakterer,
    "VGO_slutta": les_sluttet,
    "VGO_fravaer": les_fravaer,
    "VGO_OvergangerV_FylkSkol": les_overganger,
}


def kontroller_kolonnebruk(fil):
    """Ingen kolonne skal forsvinne stille: hver verdikolonne er brukt eller uttrykkelig utelatt."""
    ubrukte = [k.navn for k in fil.tabell.verdikolonner if k.navn not in fil.brukt and k.navn not in fil.utelatt]
    if ubrukte:
        stopp(f"{fil.navn}: {len(ubrukte)} verdikolonner er verken brukt eller uttrykkelig utelatt. Første: «{ubrukte[0]}»")
    begge = sorted(set(fil.brukt) & set(fil.utelatt))
    if begge:
        stopp(f"{fil.navn}: kolonnen «{begge[0]}» er både brukt og utelatt")


def les_brudd(fil, ut):
    """Bruddtekstene i filen. Tekst på landsraden blir forbehold for året. Tekst om delte og
    sammenslåtte fylker telles. Alt annet stopper lesingen."""
    land = fil.tabell.rad("I")
    for brudd in fil.tabell.bruddkolonner:
        aar = fil.per_navn[brudd.gjelder].aar
        mottakere = sorted({ind for ind, _, _, _ in fil.brukt.get(brudd.gjelder, [])})
        landstekst = None
        if land is not None and land[brudd].status == udircsv.TEKST:
            landstekst = land[brudd].verdi
        for rad in fil.rader:
            celle = rad[brudd]
            if celle.status == udircsv.TOM:
                continue
            if celle.status != udircsv.TEKST:
                stopp(f"{fil.navn}: bruddkolonnen «{brudd.navn}» har en celle som ikke er tekst for {rad.enhet}")
            ut.bruddtekster[(fil.navn, aar, rad.type, celle.verdi if rad.type != udircsv.FYLKE or celle.verdi == landstekst
                             else "Fylket er resultatet av en oppdeling eller sammenslåing og har derfor ikke tall for tidligere årganger")] += 1
            if not mottakere:
                stopp(f"{fil.navn}: bruddtekst for {rad.enhet} i «{brudd.navn}», men kolonnen den gjelder, er utelatt")
            if celle.verdi == landstekst:
                continue
            if rad.type == udircsv.FYLKE and BRUDD_FYLKE.fullmatch(celle.verdi):
                for ind in mottakere:
                    ut.fylkesbrudd[ind].add(aar)
                continue
            stopp(f"{fil.navn}: {rad.enhet} har en bruddtekst leseren ikke kjenner i «{brudd.navn}»: {celle.verdi!r}")
        if landstekst is not None:
            for ind in mottakere:
                forrige = ut.landsbrudd[ind].setdefault(aar, landstekst)
                if forrige != landstekst:
                    stopp(f"{fil.navn}: landsraden har to ulike bruddtekster for {ind} {aar}")


# ---------------------------------------------------------------- oppslag i linjene

class Oppslag:
    """Linjene i tall/, slått opp på (enhet, ind, variant, aar) og på (ind, variant, aar)."""

    def __init__(self, linjer):
        self.linje = {}
        self.per = defaultdict(list)
        for linje in linjer:
            self.linje[(linje["enhet"], linje["ind"], linje["variant"], linje["aar"])] = linje
            self.per[(linje["ind"], linje["variant"], linje["aar"])].append(linje)
        self.dekning = mellom.dekning(linjer)

    def hent(self, enhet, ind, variant, aar):
        return self.linje.get((enhet, ind, variant, aar))

    def v(self, enhet, ind, variant, aar):
        linje = self.hent(enhet, ind, variant, aar)
        return linje["v"] if linje is not None and linje["st"] == "tall" else None

    def n(self, enhet, ind, variant, aar):
        linje = self.hent(enhet, ind, variant, aar)
        return linje["n"] if linje is not None else None

    def skoler(self, ind, variant, aar):
        return [linje for linje in self.per.get((ind, variant, aar), ()) if mellom.er_orgnr(linje["enhet"])]

    def antall(self, ind, variant, aar, st):
        return self.dekning.get((ind, variant, aar), {}).get(st, 0)


# ---------------------------------------------------------------- enheter som ikke er vanlige skoler

def navn_per_enhet(filer):
    """orgnr -> {navn i kilden: [områder]} og orgnr -> områder med rad."""
    navn, omraader = defaultdict(set), defaultdict(set)
    for fil in filer:
        omraade = OMRAADE_FOR_RAPPORT[fil.post["rapport"]]
        for rad in fil.tabell.rader:
            if rad.type == udircsv.SKOLE:
                navn[rad.enhet].add(rad.navn)
                omraader[rad.enhet].add(omraade)
    return navn, omraader


OMRAADE_FOR_RAPPORT = {
    "VGO_Elev_FylkSkol": "elever", "VGO_VGOkarakterer": "karakterer", "VGO_slutta": "sluttet",
    "VGO_fravaer": "fravaer", "VGO_OvergangerV_FylkSkol": "overganger",
}


def kjennetegn(navneliste):
    """Kjennetegnene på at enheten ikke er en vanlig skole, ut fra navnene kilden bruker."""
    funn = []
    for merke, uttrykk in KJENNETEGN:
        if merke == "grunnskole":
            if any("grunnskole" in n.lower() and "videreg" not in n.lower() for n in navneliste):
                funn.append(merke)
        elif any(uttrykk.search(n) for n in navneliste):
            funn.append(merke)
    return funn


# ---------------------------------------------------------------- kontrollene

def kjor_kontroller(filer, ut, o, oppsett, navn, ikke_hentet):
    """Kontrollene leseren kjører på det den har lest. Gir (kontroller, fakta).

    kontroller er (kontroll, resultat, detaljer) til rapporten, der resultat er «ok» eller
    «AVVIK». fakta er tall katalogen og rapporten bruker i tekstene sine.
    """
    kontroller, fakta = [], {}

    def før(kontroll, avvik, detaljer):
        """avvik er en liste med tekster. Tom liste er ok."""
        if avvik:
            kontroller.append((kontroll, "AVVIK", f"{len(avvik)} avvik. Første: {avvik[0]}"))
        else:
            kontroller.append((kontroll, "ok", detaljer))

    # -- filer og kolonner
    st = [fil.tabell.statistikk() for fil in filer]
    før("Oppsett mot manifest og disk", [],
        f"{len(filer)} CSV-filer lest. Byte og sha256 er like oppsettet for alle. "
        f"{len(ikke_hentet)} poster er merket valgfri og er ikke hentet ({og(p['navn'] for p in ikke_hentet) or 'ingen'})")
    brukte = sum(len(fil.brukt) for fil in filer)
    utelatte = sum(len(fil.utelatt) for fil in filer)
    nullet = sum(len(fil.satt_til_null) for fil in filer)
    før("Kolonner mot oppsettet", [],
        f"{sum(len(fil.tabell.verdikolonner) for fil in filer)} verdikolonner i filene: {brukte} brukt, {utelatte} "
        f"uttrykkelig utelatt (helt tomme karaktertyper), 0 ubrukte. {nullet} kolonner mangler i filene og er satt "
        f"til 0 etter oppsettet. {sum(len(fil.tabell.bruddkolonner) for fil in filer)} bruddkolonner lest")
    før("Sammenslåing av doble rader", [],
        f"{tusen(sum(s['rader'] for s in st))} rader ble {tusen(sum(s['sammenslaatte_rader'] for s in st))} enheter. "
        f"0 konflikter. {sum(s['avviste_rader'] for s in st)} avviste rader")

    # -- elevtall
    aarene = ut.ind["velever"]["aar"]
    avvik = []
    elevind = sorted(ind for ind, p in ut.ind.items() if p["gruppe"] in ("elever", "program"))
    fakta["trinn_enhetsaar"] = 0
    for ind in elevind:
        for aar in ut.ind[ind]["aar"]:
            for linje in o.per[(ind, "alle", aar)]:
                deler = [o.hent(linje["enhet"], ind, t, aar) for t in ("vg1", "vg2", "vg3")]
                if linje["st"] == "tall":
                    fakta["trinn_enhetsaar"] += 1
                    if any(d["st"] != "tall" for d in deler):
                        avvik.append(f"{linje['enhet']} {ind} {aar}: alle trinn har tall, men et trinn har ikke det")
                    elif sum(d["v"] for d in deler) != linje["v"]:
                        avvik.append(f"{linje['enhet']} {ind} {aar}: trinnene summerer ikke til alle trinn")
                elif any(d["st"] != "tom" for d in deler) or linje["st"] != "tom":
                    avvik.append(f"{linje['enhet']} {ind} {aar}: alle trinn er ikke et tall, men linjene er ikke tomme")
    elev_tom = dict(ut.elevtall_tom_til_null)
    elev_mangler = sum(antall for (ind, _), antall in ut.null_fra_kolonne.items() if ind.startswith("velever"))
    fakta.update(elev_tom_til_null=elev_tom, elev_null_fra_kolonne=elev_mangler,
                 elev_tom_til_null_per_ind={ind: sum(a for (i, _), a in ut.tom_til_null.items() if i == ind) for ind in elevind})
    sett_null = (elev_tom.get(udircsv.SKOLE, 0), sum(a for t, a in elev_tom.items() if t != udircsv.SKOLE), elev_mangler)
    if sett_null != KJENT_TRINN_UTEN_TALL:
        avvik.append(f"trinn uten tall skrevet som 0: {sett_null} (tom celle skoler, tom celle andre, manglende kolonne), "
                     f"kontrolløren fant {KJENT_TRINN_UTEN_TALL}")
    for aar in aarene:
        if aar in FASIT_ELEVTALL and o.antall("velever", "alle", aar, "tall") != FASIT_ELEVTALL[aar][4]:
            avvik.append(f"{aar}: {o.antall('velever', 'alle', aar, 'tall')} skoler med elever, kontrolløren fant {FASIT_ELEVTALL[aar][4]}")
        sum_skoler = sum(l["v"] for l in o.skoler("velever", "alle", aar) if l["st"] == "tall")
        sum_fylker = sum(l["v"] for l in o.per[("velever", "alle", aar)] if l["enhet"].startswith("F") and l["st"] == "tall")
        if not sum_skoler == sum_fylker == o.v("I", "velever", "alle", aar):
            avvik.append(f"{aar}: skolene gir {sum_skoler}, fylkene {sum_fylker}, landet {o.v('I', 'velever', 'alle', aar)}")
    fakta["elev_enhetsaar"] = sum(1 for aar in aarene for l in o.per[("velever", "alle", aar)] if l["st"] == "tall")
    fakta["elev_skjermet"] = sum(o.antall("velever", t, aar, "skjermet") for aar in aarene for t in TRINN.values())
    før("Elevtall: trinn mot alle trinn, og skoler og fylker mot landet", avvik,
        f"Vg1 + Vg2 + Vg3 er lik alle trinn i alle {tusen(fakta['elev_enhetsaar'])} enhetsår med tall, og i alle "
        f"{tusen(fakta['trinn_enhetsaar'])} når utdanningsprogrammene regnes med. Ingen trinnlinje er tom når alle trinn "
        f"har tall: et trinn uten elever er skrevet som 0 i {tusen(sum(elev_tom.values()))} linjer der cellen er tom "
        f"({tusen(sett_null[0])} for skoler, {tusen(sett_null[1])} for fylker og landet) og i {tusen(elev_mangler)} linjer "
        f"der kilden har utelatt kolonnen. Det er de samme antallene kontrolløren fant. Summen av "
        f"skolene og summen av fylkene er lik landstallet alle {len(aarene)} år. Skoler med elever per år: "
        f"{', '.join(str(o.antall('velever', 'alle', aar, 'tall')) for aar in aarene)}")

    # -- utdanningsprogram
    programmer = {p["program"]["kode"]: (ind, p["program"]) for ind, p in ut.ind.items() if p.get("gruppe") == "program"}
    avvik, fakta["programavvik"] = [], {}
    enheter = sorted({l["enhet"] for l in o.per[("velever", "alle", SISTE_SKOLEAAR)]}
                     | {l["enhet"] for ind, _ in programmer.values() for l in o.per[(ind, "alle", SISTE_SKOLEAAR)]})

    def elever(ind, enhet, variant):
        return o.v(enhet, ind, variant, SISTE_SKOLEAAR) or 0

    typer = [k for k, (_, p) in programmer.items() if p["nivaa"] == "utdanningstype"]
    for enhet in enheter:
        for variant in TRINN.values():
            samlet = elever("velever", enhet, variant)
            if sum(elever(programmer[k][0], enhet, variant) for k in typer) != samlet:
                avvik.append(f"{enhet} {variant}: {' + '.join(typer)} er ikke lik alle program ({samlet})")
    for type_ in typer:
        under = [k for k, (_, p) in programmer.items() if p["nivaa"] == "utdanningsprogram" and p["type"] == type_]
        funn = {}
        for enhet in enheter:
            for variant in TRINN.values():
                differanse = elever(programmer[type_][0], enhet, variant) - sum(elever(programmer[k][0], enhet, variant) for k in under)
                if differanse:
                    funn[(enhet, variant)] = differanse
        skolefunn = {k: d for k, d in funn.items() if mellom.er_orgnr(k[0])}
        if skolefunn != KJENTE_PROGRAMAVVIK.get(type_, {}):
            avvik.append(f"{type_}: programmene summerer ikke til typen slik kontrolløren fant: {sorted(skolefunn.items())[:4]}")
        fakta["programavvik"][type_] = dict(under=under, funn=funn,
                                             sum_land=sum(elever(programmer[k][0], "I", "alle") for k in under),
                                             type_land=elever(programmer[type_][0], "I", "alle"))
    for kode, (ind, _) in programmer.items():
        if kode in FASIT_PROGRAM and o.antall(ind, "alle", SISTE_SKOLEAAR, "tall") != FASIT_PROGRAM[kode][4]:
            avvik.append(f"{kode}: {o.antall(ind, 'alle', SISTE_SKOLEAAR, 'tall')} skoler med elever, kontrolløren fant {FASIT_PROGRAM[kode][4]}")
    før("Utdanningsprogram: typer mot alle program, og program mot type", avvik,
        f"{' + '.join(typer)} er lik elevtallet for alle program for alle {len(enheter)} enheter og trinn i {SISTE_SKOLEAAR}. "
        + " ".join(f"Programmene i {t} summerer til typen ({tusen(f['sum_land'])} mot {tusen(f['type_land'])} i landet)"
                   + (f", bortsett fra det kjente avviket på {sum(d for k, d in f['funn'].items() if k[0] == 'I' and k[1] == 'alle')} "
                      f"elev ved enheten {og(sorted({k[0] for k in f['funn'] if mellom.er_orgnr(k[0])}))}." if f["funn"] else ".")
                   for t, f in fakta["programavvik"].items())
        + f" Antall skoler med elever per program er likt kontrollørens tall for alle {len(programmer)} program")

    # -- sluttet
    avvik, celler = [], 0
    for aar in ut.ind["vsluttet"]["aar"]:
        for linje in o.per[("vsluttet", "alle", aar)]:
            antall = o.hent(linje["enhet"], "vsluttet.antall", "alle", aar)
            mønster = (linje["st"], antall["st"], "skjermet" if linje["nst"] else ("tall" if linje["n"] is not None else "tom"))
            if len(set(mønster)) != 1:
                avvik.append(f"{linje['enhet']} {aar}: andel, antall og elever har ulik status {mønster}")
            elif linje["st"] == "tall":
                celler += 1
                if linje["n"] == 0 or abs(100 * antall["v"] / linje["n"] - linje["v"]) > 0.05 + 1e-9:
                    avvik.append(f"{linje['enhet']} {aar}: andelen {linje['v']} er ikke 100 × {antall['v']} / {linje['n']}")
        if aar in FASIT_SLUTTET:
            sett = (o.antall("vsluttet", "alle", aar, "tall"), o.antall("vsluttet", "alle", aar, "skjermet"))
            if sett != FASIT_SLUTTET[aar][3:]:
                avvik.append(f"{aar}: {sett} skoler med tall og skjermet, kontrolløren fant {FASIT_SLUTTET[aar][3:]}")
    fakta["sluttet_celler"] = celler
    før("Sluttet: andel mot antall, skjerming og dekning", avvik,
        f"Andelen er 100 × sluttet / elever (innenfor avrunding) i alle {tusen(celler)} celler med tall. Andel, antall "
        f"sluttet og antall elever er alltid skjermet eller tomme samtidig. Skoler med tall og skjermet per år er likt "
        f"kontrollørens tall alle {len(FASIT_SLUTTET)} år")

    # -- fravær
    avvik = []
    lavere = defaultdict(set)   # aar -> enheter der totalt fravær er lavere enn vitnemålsfraværet
    for maal in FRAVAERMAAL:
        for aar in ut.ind[f"vfravaer.totalt.{maal}"]["aar"]:
            for total in o.per[(f"vfravaer.totalt.{maal}", "alle", aar)]:
                vitnemaal = o.hent(total["enhet"], f"vfravaer.vitnemaal.{maal}", "alle", aar)
                if total["st"] == "tall":
                    if vitnemaal["st"] != "tall" or vitnemaal["n"] != total["n"]:
                        avvik.append(f"{total['enhet']} {aar}: totalt fravær har tall, men vitnemålsfraværet mangler eller har annet antall elever")
                    elif total["v"] < vitnemaal["v"]:
                        lavere[aar].add(total["enhet"])
    for (aar, type_), fasit in FASIT_FRAVAER.items():
        for maal in FRAVAERMAAL:
            ind = f"vfravaer.{type_}.{maal}"
            sett = (o.antall(ind, "alle", aar, "tall"), o.antall(ind, "alle", aar, "skjermet"))
            if sett != fasit[5:]:
                avvik.append(f"{ind} {aar}: {sett} skoler med tall og skjermet, kontrolløren fant {fasit[5:]}")
    fakta["totalt_lavere"] = {aar: sorted(e) for aar, e in lavere.items()}
    skoler_lavere = {aar: [e for e in enheter_ if mellom.er_orgnr(e)] for aar, enheter_ in fakta["totalt_lavere"].items()}
    if {aar: len(e) for aar, e in skoler_lavere.items() if e} != KJENT_TOTALT_LAVERE:
        avvik.append(f"skoler der totalt fravær er lavere enn vitnemålsfraværet: {({a: len(e) for a, e in skoler_lavere.items()})}, "
                     f"kontrolløren fant {KJENT_TOTALT_LAVERE}")
    før("Fravær: dekning, antall elever og totalt mot vitnemål", avvik,
        f"Skoler med tall og skjermet er likt kontrollørens tall for alle {len(FASIT_FRAVAER)} år og fraværstyper. "
        f"Totalt fravær og vitnemålsfravær har samme antall elever der begge har tall. Totalt fravær er lavere enn "
        f"vitnemålsfraværet ved {og(f'{len(e)} skoler i {aar}' for aar, e in sorted(skoler_lavere.items()) if e)} "
        f"(kjent forhold, merket i katalogen) og ved ingen i årene etter")

    # -- karakterer
    avvik, minste_n, snitt_celler = [], None, 0
    karakterind = sorted(ind for ind, p in ut.ind.items() if p.get("gruppe") == "karakter")
    for ind in karakterind:
        post = ut.ind[ind]
        type_ = KARAKTERTYPER[post["karaktertype"]][0]
        dekning = FASIT_KARAKTER_DEKNING.get((post["fag"]["kode"], type_))
        for aar in post["aar"]:
            for linje in o.per[(ind, "alle", aar)]:
                n_status = "skjermet" if linje["nst"] else ("tall" if linje["n"] is not None else "tom")
                if linje["st"] != n_status:
                    avvik.append(f"{linje['enhet']} {ind} {aar}: snitt er {linje['st']}, antall elever er {n_status}")
                elif linje["st"] == "tall":
                    snitt_celler += 1
                    if not 1 <= linje["v"] <= 6:
                        avvik.append(f"{linje['enhet']} {ind} {aar}: snittet {linje['v']} er utenfor 1–6")
                    if mellom.er_orgnr(linje["enhet"]):
                        minste_n = linje["n"] if minste_n is None else min(minste_n, linje["n"])
            if dekning is None:
                avvik.append(f"{ind}: kontrolløren har ingen dekningstall for koden")
                break
            sett = (o.antall(ind, "alle", aar, "tall"), o.antall(ind, "alle", aar, "skjermet"))
            if sett != dekning.get(aar, (0, 0)):
                avvik.append(f"{ind} {aar}: {sett} skoler med tall og skjermet, kontrolløren fant {dekning.get(aar, (0, 0))}")
    med_elever = {l["enhet"] for l in o.skoler("velever", "alle", SISTE_SKOLEAAR) if l["st"] == "tall"}
    siste_linjer = [l for ind in karakterind for l in o.skoler(ind, "alle", SISTE_SKOLEAAR)]
    med_rad = {l["enhet"] for l in siste_linjer}
    med_tall = {l["enhet"] for l in siste_linjer if l["st"] == "tall"}
    med_innhold = {l["enhet"] for l in siste_linjer if l["st"] != "tom"}
    fakta.update(karakter_minste_n=minste_n, skoler_med_elever=len(med_elever),
                 uten_karaktertall=len(med_elever - med_tall), uten_karakterinnhold=len(med_elever - med_innhold),
                 uten_karakterrad=len(med_elever - med_rad))
    if (fakta["uten_karaktertall"], fakta["uten_karakterinnhold"]) != KJENT_UTEN_KARAKTER:
        avvik.append(f"{fakta['uten_karaktertall']} skoler med elever har ikke noe karaktertall i {SISTE_SKOLEAAR} og "
                     f"{fakta['uten_karakterinnhold']} har verken tall eller skjermet tall; kontrolløren fant {KJENT_UTEN_KARAKTER}")
    før("Karakterer: fagkode, snitt innenfor 1–6, skjerming og dekning", avvik,
        f"Alle rader har fagkoden oppsettet sier. Alle {tusen(snitt_celler)} snitt ligger mellom 1 og 6, og snitt og "
        f"antall elever har alltid samme status. Laveste antall elever bak et vist snitt for en skole er {minste_n}. "
        f"Skoler med tall og skjermet er likt kontrollørens tall for alle {len(karakterind)} indikatorer og år. "
        f"{fakta['uten_karaktertall']} av {len(med_elever)} skoler med elever i {SISTE_SKOLEAAR} har ikke noe "
        f"karaktertall for {SISTE_SKOLEAAR} i noen av kodene, som hos kontrolløren. {fakta['uten_karakterinnhold']} av "
        f"dem har verken tall eller skjermet tall, og {fakta['uten_karakterrad']} har ingen rad i noen karakterfil")

    # -- overganger
    avvik, enhetsaar, andeler = [], 0, 0
    hoved = {u: UTFALL[u][0] for u in UTFALL if u[1] == "Alle overganger"}
    for variant in ut.ind["vovergang.progresjon"]["varianter"]:
        for aar in ut.ind["vovergang.progresjon"]["aar"]:
            for linje in o.per[("vovergang.progresjon", variant, aar)]:
                enhet = linje["enhet"]
                if linje["st"] != "tall":
                    continue
                enhetsaar += 1
                nevner = linje["n"]
                sum_andel = sum(o.v(enhet, f"vovergang.{nokkel}", variant, aar) for nokkel in hoved.values())
                sum_antall = sum(o.v(enhet, f"vovergang.{nokkel}.antall", variant, aar) for nokkel in hoved.values())
                if abs(sum_andel - 100) > 0.1 + 1e-9:
                    avvik.append(f"{enhet} {variant} {aar}: progresjon + ikke progresjon + ukjent er {sum_andel:.1f} prosent")
                if sum_antall != nevner:
                    avvik.append(f"{enhet} {variant} {aar}: hovedgruppene summerer til {sum_antall}, nevneren er {nevner}")
                for (kategori, _), hovednokkel in hoved.items():
                    deler = [o.hent(enhet, f"vovergang.{UTFALL[u][0]}.antall", variant, aar)
                             for u in UTFALL if u[0] == kategori and u[1] != "Alle overganger"]
                    if deler and all(d["st"] == "tall" for d in deler):
                        if sum(d["v"] for d in deler) != o.v(enhet, f"vovergang.{hovednokkel}.antall", variant, aar):
                            avvik.append(f"{enhet} {variant} {aar}: delutfallene summerer ikke til «{kategori}»")
                for utfall in UTFALL.values():
                    andel = o.hent(enhet, f"vovergang.{utfall[0]}", variant, aar)
                    antall = o.hent(enhet, f"vovergang.{utfall[0]}.antall", variant, aar)
                    if andel["n"] != nevner or antall["n"] != nevner:
                        avvik.append(f"{enhet} {variant} {aar} {utfall[0]}: nevneren er ikke den samme som for progresjon")
                    if andel["st"] == "tall" and antall["st"] == "tall":
                        andeler += 1
                        if abs(100 * antall["v"] / nevner - andel["v"]) > 0.05 + 1e-9:
                            avvik.append(f"{enhet} {variant} {aar} {utfall[0]}: andelen {andel['v']} er ikke 100 × {antall['v']} / {nevner}")
                    elif andel["st"] != antall["st"]:
                        avvik.append(f"{enhet} {variant} {aar} {utfall[0]}: andel og antall har ulik status")
            fasit = FASIT_OVERGANG.get((aar, variant))
            sett = (o.antall("vovergang.progresjon", variant, aar, "tall"), o.antall("vovergang.progresjon", variant, aar, "skjermet"))
            if fasit is None or sett != fasit[4:]:
                avvik.append(f"progresjon {variant} {aar}: {sett} skoler med tall og skjermet, kontrolløren fant {fasit[4:] if fasit else None}")
            sum_n = sum(l["n"] for l in o.skoler("vovergang.progresjon", variant, aar) if l["n"] is not None)
            if sum_n != o.n("I", "vovergang.progresjon", variant, aar):
                avvik.append(f"progresjon {variant} {aar}: skolenes nevnere summerer til {sum_n}, landet har {o.n('I', 'vovergang.progresjon', variant, aar)}")
    overgang_mangler = sum(antall for (ind, _), antall in ut.null_fra_kolonne.items() if ind.startswith("vovergang"))
    overgang_tom = sum(antall for (ind, _), antall in ut.tom_til_null.items() if ind.startswith("vovergang"))
    fakta.update(overgang_null_fra_kolonne=2 * overgang_mangler, overgang_tom_til_null=2 * overgang_tom)
    if 2 * overgang_tom != KJENT_OVERGANG_TOM_TIL_NULL:
        avvik.append(f"{2 * overgang_tom} overgangslinjer er skrevet som 0 fordi cellen er tom, kontrolløren fant "
                     f"{KJENT_OVERGANG_TOM_TIL_NULL}")
    før("Overganger: nevner, andeler, delsummer og dekning", avvik,
        f"I alle {tusen(enhetsaar)} enhetsår med tall er nevneren den samme for alle utfall, progresjon + ikke progresjon "
        f"+ ukjent er 100 prosent (innenfor 0,1) og summerer til nevneren i antall, og delutfallene summerer til "
        f"hovedgruppen der ingen er skjermet. Andelen er 100 × antall / elever i alle {tusen(andeler)} celler med tall. "
        f"Summen av skolenes nevnere er lik landets. Skoler med tall per år og trinn er likt kontrollørens tall. "
        f"{tusen(overgang_mangler)} andeler er satt til 0 fordi kolonnen mangler, og {tusen(overgang_tom)} fordi cellen er "
        f"tom og hovedgruppen er 0 (med antallene: {tusen(2 * overgang_mangler)} og {tusen(2 * overgang_tom)} linjer, det "
        f"siste som hos kontrolløren)")

    # -- små nevnere bak andeler, og hva som kan sies om skjermingen
    avvik = []
    andelsind = sorted(ind for ind, p in ut.ind.items()
                       if p["gruppe"] == "sluttet" and not ind.endswith(".antall") or p["gruppe"] == "overgang" and not p["er_antall"])
    fakta["smaa_n"] = {}
    for ind in andelsind:
        viste = [l["n"] for (i, _, _), linjer in o.per.items() if i == ind
                 for l in linjer if mellom.er_orgnr(l["enhet"]) and l["st"] == "tall"]
        if not viste or any(n is None or n < 1 for n in viste):
            avvik.append(f"{ind}: en vist andel for en skole mangler nevner, eller nevneren er 0")
            continue
        fakta["smaa_n"][ind] = dict(vist=len(viste), under10=sum(1 for n in viste if n < 10),
                                    n1_5=sum(1 for n in viste if n <= 5), n6_9=sum(1 for n in viste if 6 <= n <= 9),
                                    min_n=min(viste))
        kjent = KJENT_SMAA_NEVNERE.get(ind)
        if kjent and (fakta["smaa_n"][ind]["under10"], fakta["smaa_n"][ind]["min_n"]) != kjent:
            avvik.append(f"{ind}: {fakta['smaa_n'][ind]} viste andeler med nevner under 10 og laveste nevner, kontrolløren fant {kjent}")
    # Sluttet 0,0 prosent: hvor mange skiller seg fra landet når standardfeilen regnes av landets andel?
    fakta["sluttet_null"] = {}
    for aar in sorted(ut.ind["vsluttet"]["aar"])[-2:]:
        land, land_antall = o.hent("I", "vsluttet", "alle", aar), o.hent("I", "vsluttet.antall", "alle", aar)
        p = Fraction(land_antall["v"], land["n"])
        nuller = sorted(l["n"] for l in o.skoler("vsluttet", "alle", aar) if l["st"] == "tall" and l["v"] == 0)
        # Forskjellen fra landet er p når skolens andel er 0. Kravene i docs/beslutninger.md punkt 5: større enn
        # 1,96 standardfeil og minst 2 prosentpoeng. Standardfeil av landets andel: kvadratrot av p(1 − p)/n.
        skiller = [n for n in nuller if p * p * n > Fraction(196, 100) ** 2 * p * (1 - p) and 100 * p >= 2]
        fakta["sluttet_null"][aar] = dict(land=land["v"], nuller=nuller, skiller=skiller)
        if aar in KJENT_SLUTTET_NULL and (len(nuller), len(skiller)) != KJENT_SLUTTET_NULL[aar]:
            avvik.append(f"sluttet {aar}: {len(nuller)} skoler med 0,0 prosent og {len(skiller)} som skiller seg fra landet, "
                         f"kontrolløren fant {KJENT_SLUTTET_NULL[aar]}")
    # Skjerming: gjelder den bare små skoler? Elevtallet 1. oktober samme skoleår ved skjermede skoler.
    fakta["skjerming"] = {}
    for ind in sorted(i for i, p in ut.ind.items() if p["gruppe"] in ("sluttet", "fravaer")):
        elevtall = [(aar, o.v(l["enhet"], "velever", "alle", aar)) for (i, _, aar), linjer in o.per.items() if i == ind
                    for l in linjer if mellom.er_orgnr(l["enhet"]) and l["st"] == "skjermet"]
        elevtall = [(aar, v) for aar, v in elevtall if v is not None]
        if not elevtall:
            avvik.append(f"{ind}: ingen skjermede skoletall har elevtall samme år. Katalogteksten om skjerming har da ingenting å bygge på")
            continue
        fakta["skjerming"][ind] = dict(skjermet=len(elevtall), over100=sum(1 for _, v in elevtall if v > 100),
                                       fra=min(aar for aar, _ in elevtall), til=max(aar for aar, _ in elevtall))
        if ind in KJENT_SKJERMING and (fakta["skjerming"][ind]["skjermet"], fakta["skjerming"][ind]["over100"]) != KJENT_SKJERMING[ind]:
            avvik.append(f"{ind}: {fakta['skjerming'][ind]} skjermede skoletall med kjent elevtall og over 100 elever, "
                         f"kontrolløren fant {KJENT_SKJERMING[ind]}")
    for type_ in sorted({p["fravaertype"] for p in ut.ind.values() if p["gruppe"] == "fravaer"}):
        maal = [f"vfravaer.{FRAVAERTYPER[type_][0]}.{m}" for m in FRAVAERMAAL]
        for aar in ut.ind[maal[0]]["aar"]:
            for linje in o.per[(maal[0], "alle", aar)]:
                if len({o.hent(linje["enhet"], ind, "alle", aar)["st"] for ind in maal}) != 1:
                    avvik.append(f"{linje['enhet']} {aar}: de fire målene for {type_.lower()} har ulik status")
    deler = [f"vovergang.{UTFALL[u][0]}" for u in UTFALL if u[0] == "Ikke progresjon" and u[1] != "Alle overganger"]
    d = dict(skjermet=0, skjermet_over10=0, vist=0, vist_1_4=0)
    for (ind, variant, aar), linjer in o.per.items():
        if ind != deler[0]:
            continue
        for linje in linjer:
            if not mellom.er_orgnr(linje["enhet"]):
                continue
            if len({o.hent(linje["enhet"], i, variant, aar)["st"] for i in deler}) != 1:
                avvik.append(f"{linje['enhet']} {variant} {aar}: delutfallene under «ikke progresjon» har ulik status")
            hoved = o.v(linje["enhet"], "vovergang.ikke_progresjon.antall", variant, aar)
            if linje["st"] == "skjermet":
                d["skjermet"] += 1
                d["skjermet_over10"] += hoved is not None and hoved > 10
            elif linje["st"] == "tall":
                d["vist"] += 1
                d["vist_1_4"] += hoved is not None and 1 <= hoved <= 4
    fakta["skjerming_delutfall"] = d
    # Lesingen «året gjelder elevene som gikk på trinnet skoleåret før»: hvor ofte er nevneren lik skolens
    # elevtall 1. oktober på samme trinn det skoleåret? Regnes for årene der uttrekket har elevtallet.
    like = []
    for variant in ("vg1", "vg2"):
        for aar in sorted(ut.ind["vovergang.progresjon"]["aar"]):
            elevaar = f"{int(aar) - 1}-{aar[2:]}"
            if elevaar not in ut.ind["velever"]["aar"]:
                continue
            med_nevner = [l for l in o.skoler("vovergang.progresjon", variant, aar) if l["n"] is not None]
            like.append((sum(1 for l in med_nevner if o.v(l["enhet"], "velever", variant, elevaar) == l["n"]), len(med_nevner)))
    if not like or any(lik * 10 < 8 * av for lik, av in like):
        avvik.append(f"overganger: nevneren er lik elevtallet på samme trinn skoleåret før ved {like} (like, skoler) per trinn "
                     f"og år. Under 8 av 10 et år: lesingen av året i overgangstallene holder ikke")
    else:
        fakta["nevner_mot_elevtall"] = dict(lik_min=min(l for l, _ in like), lik_maks=max(l for l, _ in like),
                                            av_min=min(a for _, a in like), av_maks=max(a for _, a in like), antall=len(like))
    if (d["skjermet_over10"], d["vist_1_4"]) != KJENT_SKJERMING_DELUTFALL:
        avvik.append(f"delutfall under «ikke progresjon»: {d}, kontrolløren fant {KJENT_SKJERMING_DELUTFALL}")
    før("Små nevnere bak andeler, og hva filene viser om skjermingen", avvik, "" if avvik else
        f"Kilden viser andeler for nevnere helt ned til {min(f['min_n'] for f in fakta['smaa_n'].values())}: "
        f"{fakta['smaa_n']['vovergang.progresjon']['under10']} viste skoleandeler for progresjon og "
        f"{fakta['smaa_n']['vsluttet']['under10']} for sluttet har færre enn 10 elever i nevneren. "
        + " ".join(f"I {aar} har {len(f['nuller'])} skoler 0,0 prosent sluttet; {len(f['skiller'])} av dem skiller seg fra "
                   f"landet når standardfeilen regnes av landets andel." for aar, f in sorted(fakta["sluttet_null"].items()))
        + f" Skjermingen gjelder ikke bare små skoler: {fakta['skjerming']['vsluttet']['over100']} av "
        f"{fakta['skjerming']['vsluttet']['skjermet']} skjermede skoletall for sluttet med kjent elevtall har over 100 "
        f"elever. De fire fraværsmålene er alltid skjermet sammen, og de tre delutfallene under «ikke progresjon» "
        f"likeså: {d['skjermet_over10']} av {tusen(d['skjermet'])} skjermede har over 10 elever i hovedgruppen, mens "
        f"{d['vist_1_4']} av {tusen(d['vist'])} viste har 1–4. Tallene er de samme som kontrolløren fant")

    # -- enheter som ikke er vanlige skoler
    merket = {enhet: kjennetegn(navneliste) for enhet, navneliste in navn.items()}
    merket = {enhet: funn for enhet, funn in merket.items() if funn}
    med_elever_merket = {enhet: o.v(enhet, "velever", "alle", SISTE_SKOLEAAR) for enhet in merket
                         if o.v(enhet, "velever", "alle", SISTE_SKOLEAAR) is not None}
    fakta.update(merket=merket, merket_med_elever=med_elever_merket, enheter_i_alt=len(navn))
    avvik = []
    if med_elever_merket != IKKE_VANLIGE_MED_ELEVER:
        avvik.append(f"merket med elever i {SISTE_SKOLEAAR}: {sorted(med_elever_merket.items())}, kontrolløren fant "
                     f"{sorted(IKKE_VANLIGE_MED_ELEVER.items())}")
    if len(merket) != KJENT_ANTALL_MERKET_PAA_NAVN:
        avvik.append(f"{len(merket)} enheter er merket på navn, kontrolløren merket {KJENT_ANTALL_MERKET_PAA_NAVN} på navn")
    ukjente = sorted(set(IKKE_VANLIGE_BARE_I_SKOLEREGISTERET) - set(navn))
    if ukjente:
        avvik.append(f"enheter kontrolløren merket ut fra skoleregisteret, finnes ikke i filene: {ukjente}")
    før("Enheter som ikke er vanlige skoler", avvik,
        f"{len(merket)} av {len(navn)} organisasjonsnumre er merket på navn, som hos kontrolløren. "
        f"{len(med_elever_merket)} av dem har elever i {SISTE_SKOLEAAR}, til sammen {sum(med_elever_merket.values())} "
        f"elever, og er de samme som kontrolløren fant. De er med i mellomlageret (se egen liste)")

    # -- kjente enkeltforhold
    avvik = []
    for (ind, aar), (grense_n, _) in KJENTE_AARSFORHOLD.items():
        n = o.n("I", ind, "alle", aar)
        senere = [o.n("I", ind, "alle", a) for a in ut.ind[ind]["aar"] if a > aar]
        if n is None or not senere or not all(s is not None and n < grense_n < s for s in senere):
            avvik.append(f"{ind} {aar}: det kjente forholdet stemmer ikke lenger med filen (n er {n}, senere år {senere})")
    før("Kjente forhold som merkes i katalogen finnes fortsatt i filene", avvik,
        f"{len(KJENTE_AARSFORHOLD)} forhold: norsk skriftlig eksamen 2022-23 har langt færre elever enn årene etter")
    return kontroller, fakta


# ---------------------------------------------------------------- katalogen

def lag_katalog(ut, o, fakta, kildeversjon, oppsett, ikke_hentet):
    """Én katalogpost per indikator: hva tallet er, hvor det kommer fra, og hvilke forbehold som gjelder."""
    poster = []

    def kilde(p):
        return {"rapport": f"{p['rapporttittel']} (Udir, Statistikkbanken, rapport {p['rapport']}). "
                           f"Hentet {norsk_dato(max(p['hentet']))}. Statistikkbankens versjonsmerke: {kildeversjon}.",
                "filer": list(p["filer"])}

    def fylkestekst(ind):
        aar = sorted(ut.fylkesbrudd.get(ind, ()))
        if not aar:
            return []
        return [f"Fylkestall følger kildens fylkeskoder. Fylker som er delt eller slått sammen, har ikke tall for "
                f"årene før endringen på den nye koden. Kilden melder slike brudd for {og(aar)}."]

    def landsbrudd(ind):
        return {aar: f"Kilden melder brudd i tidsserien dette året: «{tekst}»" for aar, tekst in ut.landsbrudd.get(ind, {}).items()}

    def post(ind, p, navn, maaleenhet, desimaler, lav_bedre, n_betyr, forbehold, aar_forbehold=None):
        merknader = landsbrudd(ind)
        for aar, tekst in (aar_forbehold or {}).items():
            merknader[aar] = f"{tekst} {merknader[aar]}" if aar in merknader else tekst
        poster.append({
            "ind": ind, "navn": navn, "maaleenhet": maaleenhet, "desimaler": desimaler, "lavBedre": lav_bedre,
            "varianter": list(p["varianter"]), "aar": sorted(p["aar"]), "utvalg": ["alle"], "kilde": kilde(p),
            "n_betyr": n_betyr, "forbehold": [f.strip() for f in forbehold if f.strip()] + fylkestekst(ind),
            "aar_forbehold": {aar: merknader[aar] for aar in sorted(merknader)},
        })

    siste = SISTE_SKOLEAAR

    def skjermet_antall(ind, variant, aar):
        d = o.dekning[(ind, variant, aar)]
        return f"I {aar} er {d['skjermet']} av {d['tall'] + d['skjermet']} skoler med tall eller skjerming skjermet."

    def skjermet_tekst(ind, variant, aar, hva):
        """Skjerming der filene ikke viser regelen. Vi sier bare det uttrekket viser."""
        f = fakta["skjerming"][ind]
        return (f"Kilden skjermer {hva} for noen skoler. Regelen for skjerming står ikke i filene, og skjermingen gjelder "
                f"ikke bare små skoler: av {tusen(f['skjermet'])} skjermede skoletall fra {f['fra']} til {f['til']} der "
                f"uttrekket også har elevtallet, er {tusen(f['over100'])} fra skoler med over 100 elever per 1. oktober "
                f"samme år. " + skjermet_antall(ind, variant, aar))

    def smaa_nevnere(ind):
        """Forbehold for andeler: kilden viser dem også når nevneren er svært liten."""
        f = fakta["smaa_n"][ind]
        if not f["under10"]:
            return ""
        return (f"Kilden viser andelen også når den bygger på svært få elever. I uttrekket har {tusen(f['under10'])} av "
                f"{tusen(f['vist'])} viste andeler for skoler færre enn 10 elever i nevneren, og den laveste nevneren er "
                f"{f['min_n']}. En andel som bygger på få elever, endrer seg mye med én elev. Se på antallet elever "
                f"sammen med andelen.")

    for ind, p in ut.ind.items():
        gruppe = p["gruppe"]

        if gruppe == "elever":
            post(ind, p, "Elever i videregående skole", "elever", 0, None, None, [
                "Elever per 1. oktober i skoleåret, alle utdanningsprogram samlet. Variantene er alle trinn samlet "
                "(alle) og Vg1, Vg2 og Vg3 hver for seg.",
                f"Et trinn uten elever står som 0. Kilden skriver ikke 0, den lar cellen stå tom. Her er cellen skrevet "
                f"som 0 når enheten har elever det året ({tusen(fakta['elev_tom_til_null_per_ind'][ind])} linjer). Det er "
                f"kontrollert for hver av dem at trinnene med tall summerer til alle trinn, så trinnet kan ikke ha elever. "
                f"Tom verdi betyr at enheten ikke har elever i tellingen det året.",
                f"Kontrollert i uttrekket: Vg1 + Vg2 + Vg3 er lik alle trinn i alle {tusen(fakta['elev_enhetsaar'])} "
                f"enhetsår med tall, og summen av skolene er lik landstallet hvert år.",
                "Elevtallene er ikke skjermet i kilden." if not fakta["elev_skjermet"] else "",
                IKKE_SKOLER,
            ])

        elif gruppe == "program":
            program = p["program"]
            er_type = program["nivaa"] == "utdanningstype"
            if er_type and program["kode"] not in PROGRAMTYPER:
                stopp(f"{ind}: leseren har ikke navn på utdanningstypen {program['kode']}")
            hva = PROGRAMTYPER[program["kode"]] if er_type else f"utdanningsprogrammet {program['navn']}"
            aar = p["aar"][0]
            forbehold = [
                f"Elever per 1. oktober {aar[:4]} på {hva}, i alt (alle) og på Vg1, Vg2 og Vg3. Bare skoleåret "
                f"{og(sorted(p['aar']))} er hentet for utdanningsprogram.",
                "En skole uten elever på programmet har ingen rad i kilden og ingen linje her.",
            ]
            tomme = fakta["elev_tom_til_null_per_ind"][ind]
            forbehold.append(
                "Et trinn uten elever på programmet står som 0. Kilden skriver ikke 0, den lar cellen stå tom. "
                + (f"Her er cellen skrevet som 0 ({tusen(tomme)} linjer). Det er kontrollert for hver av dem at trinnene med "
                   f"tall summerer til tallet for alle trinn, så trinnet kan ikke ha elever."
                   if tomme else "I uttrekket har ingen enhet en tom celle for et trinn på dette programmet."))
            mangler = [v for v, _ in ut.manglende_null.get(ind, [])]
            if mangler:
                forbehold.append(f"Kilden har ingen kolonne for {og(m.capitalize() for m in mangler)} fordi ingen i landet "
                                 f"går på programmet på {'trinnet' if len(mangler) == 1 else 'trinnene'}. Verdien er satt til 0.")
            if er_type:
                f = fakta["programavvik"][program["kode"]]
                utgaatte = [q["program"]["kode"] for q in ikke_hentet if q.get("program", {}).get("type") == program["kode"]]
                if f["funn"]:
                    skoler = sorted({k[0] for k in f["funn"] if mellom.er_orgnr(k[0])})
                    forbehold.append(
                        f"Summen av de {len(f['under'])} hentede programmene er {tusen(f['sum_land'])} elever i landet, mot "
                        f"{tusen(f['type_land'])} her. Forskjellen gjelder enheten med organisasjonsnummer {og(skoler)}, som "
                        f"ikke er en vanlig skole.")
                else:
                    forbehold.append(f"Summen av de {len(f['under'])} hentede programmene er lik dette tallet for alle "
                                     f"enheter og trinn.")
                if utgaatte:
                    forbehold.append(f"Utgåtte utdanningsprogram ({og(utgaatte)}) er ikke hentet.")
            else:
                forbehold.append(f"Programmet hører til {PROGRAMTYPER[program['type']]}.")
            forbehold.append(IKKE_SKOLER)
            post(ind, p, f"Elever på {hva}", "elever", 0, None, None, forbehold)

        elif gruppe == "karakter":
            kode = p["fag"]["kode"]
            fagnavn, trinn = FAG[kode]
            nokkel, typenavn, typeord = KARAKTERTYPER[p["karaktertype"]]
            er_eksamen = nokkel != "standpunkt"
            standpunkt = f"vkar.{kode.lower()}.standpunkt"
            if standpunkt not in ut.ind:
                forelder = p["hoerer_til"] or stopp(f"{ind}: koden har ikke standpunkt og ingen «hoerer_til» i oppsettet")
                standpunkt = next(i for i, q in ut.ind.items() if q.get("gruppe") == "karakter" and forelder in q["filer"]
                                  and q["karaktertype"] == "Standpunkt")
            forelderkode = ut.ind[standpunkt]["fag"]["kode"]
            forbehold = [
                f"Gjennomsnittlig {typenavn.lower()} for elevene ved skolen i {fagnavn} ({kode}), {trinn} på "
                f"studieforberedende utdanningsprogram. Alle utdanningsprogram og eierformer samlet.",
                "Faget er et fellesfag på studieforberedende utdanningsprogram. Skoler uten elever i faget har ingen rad "
                f"i kilden. {fakta['uten_karaktertall']} av {fakta['skoler_med_elever']} skoler med elever i {siste} har "
                f"ikke noe karaktertall for {siste} i noen av de hentede fagkodene. Karakterene sier ikke noe om "
                f"yrkesfaglige utdanningsprogram.",
                # Setningen om skolebidrag følger eierens tekst i docs/beslutninger.md, punkt 6. Den står ikke i råfilene.
                "Karakterene er ikke justert for hvem som går på skolen. Utdanningsdirektoratet har ikke publisert "
                "skolebidrag for videregående skoler siden 2019–20, så det finnes ikke noe justert mål å vise ved siden av.",
                f"Kilden skjermer snitt og antall elever når få elever har karakter. Laveste antall elever bak et vist "
                f"snitt for en skole i uttrekket er {fakta['karakter_minste_n']}. "
                + skjermet_antall(ind, "alle", siste),
            ]
            if not er_eksamen:
                forbehold.append("Standpunktkarakterer settes av skolen selv.")
            if not re.search(r"\bVg[123]\b", p["fag"]["navn"]):
                forbehold.append(f"Kilden sier ikke hvilket trinn og utdanningsprogram fagkoden {kode} hører til. {trinn} "
                                 f"studieforberedende er satt etter læreplanen og er ikke kontrollert mot "
                                 f"Utdanningsdirektoratets dokumentasjon.")
            if kode != forelderkode:
                forbehold.append(f"Kilden fører denne eksamensformen på en egen fagkode ({kode}). Standpunkt og annen "
                                 f"eksamen i faget står på {forelderkode}.")
            else:
                # Karaktertyper som er helt tomme på koden gir ingen indikator. Si det, så det ikke leses som «ikke publisert».
                barn = [q for q in ut.ind.values() if q.get("gruppe") == "karakter" and q.get("hoerer_til") in p["filer"]]
                for tom_type in TOMME_KARAKTERTYPER[kode]:
                    ordet = KARAKTERTYPER[tom_type][2]
                    andre = sorted({q["fag"]["kode"] for q in barn if q["karaktertype"] == tom_type})
                    forbehold.append(
                        f"Kilden har ingen tall for {ordet} på fagkoden {kode}: kolonnene er helt tomme for alle enheter og "
                        f"år i uttrekket. " + (f"{ordet.capitalize()} i faget står på fagkoden {og(andre)}." if andre
                                               else f"Det finnes derfor ingen indikator for {ordet} i faget."))
            if er_eksamen:
                n_eks, n_stp = o.n("I", ind, "alle", siste), o.n("I", standpunkt, "alle", siste)
                if n_eks is None or n_stp is None:
                    stopp(f"{ind}: landet har ikke antall elever for eksamen eller standpunkt i {siste}")
                if n_eks >= 0.9 * n_stp:
                    forbehold.append(f"Nesten alle elevene med standpunkt har også eksamenskarakter: {tusen(n_eks)} av "
                                     f"{tusen(n_stp)} i landet i {siste}.")
                else:
                    forbehold.append(
                        f"Bare en del av elevene har eksamenskarakter i faget: {tusen(n_eks)} elever i landet i {siste}, mot "
                        f"{tusen(n_stp)} med standpunkt. Tallet for en skole bygger derfor på få elever, er oftere skjermet "
                        f"og varierer mer fra år til år enn standpunkt.")
            aar_forbehold = {}
            siste_n = o.n("I", ind, "alle", siste)
            for aar in sorted(p["aar"]):
                land = o.hent("I", ind, "alle", aar)
                aktiv = o.v("I", standpunkt, "alle", aar) is not None
                if not aktiv:
                    start = "Bare skjermede tall" if land["st"] == "skjermet" else "Ingen tall"
                    if land["st"] == "tall":
                        start = f"Bare {tusen(land['n'])} elever i landet har karakter"
                    aar_forbehold[aar] = (f"{start} dette året. Fagkoden {forelderkode} har ikke standpunkttall for landet "
                                          f"dette året. Eldre år ligger trolig på fagkoder fra forrige læreplan. De er "
                                          f"ikke hentet, og hvilke år de dekker, er ikke testet.")
                elif er_eksamen and aar in PANDEMIAAR and (land["st"] != "tall" or land["n"] < 0.1 * siste_n):
                    start = {"tom": "Ingen eksamenstall", "skjermet": "Bare skjermede eksamenstall"}.get(
                        land["st"], f"Bare {tusen(land['n'] or 0)} elever i landet har eksamenskarakter")
                    aar_forbehold[aar] = f"{start} i kilden dette året. {PANDEMITEKST}"
                elif land["st"] != "tall":
                    aar_forbehold[aar] = ("Ingen tall for landet dette året." if land["st"] == "tom"
                                          else "Landstallet er skjermet dette året.")
            for (kjent_ind, aar), (_, tekst) in KJENTE_AARSFORHOLD.items():
                if kjent_ind == ind:
                    senere = [a for a in sorted(p["aar"]) if a > aar]
                    aar_forbehold[aar] = tekst.format(
                        n=tusen(o.n("I", ind, "alle", aar)), v=des(o.v("I", ind, "alle", aar)),
                        n_senere=og(tusen(o.n("I", ind, "alle", a)) for a in senere),
                        v_senere=og(des(o.v("I", ind, "alle", a)) for a in senere),
                        skjermet=o.antall(ind, "alle", aar, "skjermet"),
                        skoler=o.antall(ind, "alle", aar, "skjermet") + o.antall(ind, "alle", aar, "tall"))
            post(ind, p, f"{typenavn} i {fagnavn} ({kode}), {trinn} studieforberedende", "karakter (1–6)", 1, False,
                 f"Antall elever med karakter til {typeord} som snittet bygger på" if er_eksamen
                 else "Antall elever med standpunktkarakter som snittet bygger på",
                 forbehold, aar_forbehold)

        elif gruppe == "sluttet":
            er_antall = ind.endswith(".antall")
            land_n = o.n("I", "vsluttet", "alle", siste)
            forbehold = [
                ("Antall elever" if er_antall else "Andel av elevene") + " som sluttet i løpet av skoleåret, alle trinn, "
                "utdanningsprogram og eierformer samlet.",
                f"Andelen er 100 × antall sluttet / antall elever. Kontrollert i uttrekket for alle "
                f"{tusen(fakta['sluttet_celler'])} celler med tall.",
                f"Antall elever i denne statistikken er ikke det samme som elevtallet per 1. oktober "
                f"(landet {siste}: {tusen(land_n)} mot {tusen(o.v('I', 'velever', 'alle', siste))}).",
                skjermet_tekst("vsluttet", "alle", siste, "andel, antall sluttet og antall elever samlet"),
                "" if er_antall else smaa_nevnere(ind),
                "Hele serien er hentet i ett uttrekk, fordi Udir reviderer eldre år.",
                IKKE_SKOLER,
            ]
            if er_antall:
                post(ind, p, "Antall elever som sluttet i løpet av skoleåret", "elever", 0, None,
                     "Antall elever ved skolen i statistikken over sluttet (nevneren for andelen)", forbehold)
            else:
                post(ind, p, "Andel elever som sluttet i løpet av skoleåret", "prosent", 1, True,
                     "Antall elever andelen er regnet av (nevneren)", forbehold)

        elif gruppe == "fravaer":
            type_, typenavn = FRAVAERTYPER[p["fravaertype"]]
            maalnavn, enhet = FRAVAERMAAL[p["maal"]]
            dager = "vfravaer.vitnemaal.dager_median"
            serie = [(aar, o.v("I", dager, "alle", aar)) for aar in sorted(ut.ind[dager]["aar"])]
            forbehold = [
                f"{typenavn}: {maalnavn}. Fravær i skoleåret for elevene ved skolen, alle trinn, utdanningsprogram og "
                f"eierformer samlet. Kilden fører dager og timer hver for seg.",
                "Kilden har to fraværsmål, «Vitnemålsfravær» og «Totalt fravær», og forklarer dem ikke i filene. Vi leser "
                "vitnemålsfravær som fraværet som føres på vitnemålet, og totalt fravær som alt registrert fravær. Lesingen "
                "er ikke kontrollert mot Utdanningsdirektoratets definisjon. I uttrekket har de to målene samme antall "
                "elever der begge har tall.",
                f"Fraværsserien har store sprang som ikke er forklart i kilden. Landets median for vitnemålsfravær i dager "
                f"er {' – '.join(des(v) for _, v in serie)} for {serie[0][0]} til {serie[-1][0]}. Sammenlign skoler "
                f"innenfor samme år, og vær varsom med sammenligning over tid.",
                skjermet_tekst(ind, "alle", siste, "alle fraværstallene samlet"),
                IKKE_SKOLER,
            ]
            aar_forbehold = {}
            over_null = [v for _, v in serie if v]
            for aar, v in serie:
                if v == 0 and type_ == "vitnemaal" and over_null:
                    aar_forbehold[aar] = (
                        f"Landets median for vitnemålsfravær er 0,0 dager dette året, mot {des(min(over_null))}–"
                        f"{des(max(over_null))} dager i årene etter. Kilden sier ikke hvorfor. Unntak fra fraværsreglene "
                        f"under koronapandemien er trolig forklaringen. Tallet kan ikke sammenlignes med senere år.")
            if type_ == "totalt":
                uten = [a for a in p["alle_aar"] if a not in p["aar"]]
                tomme = [a for a in sorted(p["aar"]) if o.hent("I", ind, "alle", a)["st"] == "tom"]
                med_tall = [a for a in sorted(p["aar"]) if a not in tomme]
                upaalitelige = [a for a in med_tall if [e for e in fakta["totalt_lavere"].get(a, []) if mellom.er_orgnr(e)]]
                forbehold.insert(2, f"Totalt fravær finnes ikke i kilden for {og(uten)}, er tomt for {og(tomme)} og har "
                                    f"tall fra {med_tall[0]}. Tallene er pålitelige fra "
                                    f"{next(a for a in med_tall if a > max(upaalitelige))}.")
                for aar in tomme:
                    aar_forbehold[aar] = ("Kolonnene finnes i kilden, men er tomme for alle enheter, også landet. "
                                          "Totalt fravær har tall fra året etter.")
                for aar in upaalitelige:
                    skoler = [e for e in fakta["totalt_lavere"][aar] if mellom.er_orgnr(e)]
                    aar_forbehold[aar] = (
                        f"Første år med totalt fravær, og tallene er ikke pålitelige: ved {len(skoler)} skoler er totalt "
                        f"fravær lavere enn vitnemålsfraværet i minst ett mål, noe som ikke kan stemme. I årene etter "
                        f"gjelder det ingen skoler. Bruk totalt fravær fra året etter.")
            post(ind, p, f"{typenavn}: {maalnavn}", enhet, 1, True,
                 "Antall elever fraværstallet er regnet for", forbehold, aar_forbehold)

        elif gruppe == "overgang":
            nokkel, utfallsnavn, lav_bedre = UTFALL[p["utfall"]]
            kategori, overgang = p["utfall"]
            er_antall = p["er_antall"]
            siste_aar = max(p["aar"])
            nevner = o.n("I", "vovergang.progresjon", "vg1", siste_aar)
            elevaar = f"{int(siste_aar) - 1}-{siste_aar[2:]}"
            forbehold = [
                ("Antall elever" if er_antall else "Andel av elevene") + f" med utfallet «{utfallsnavn}» året etter "
                f"(kildens kolonner «{kategori}» og «{overgang}»). Kilden forklarer ikke utfallene nærmere i filene. "
                "Variantene vg1 og vg2 sier hvilket trinn elevene gikk på ved skolen. Alle utdanningsprogram samlet.",
                f"Perioden er kalenderåret overgangen måles. Slik leser vi kilden: {siste_aar} gjelder elevene som gikk på "
                f"trinnet skoleåret {elevaar}, og hvor de var høsten {siste_aar}. Landets nevner for Vg1 i {siste_aar} er "
                f"{tusen(nevner)}, mot {tusen(o.v('I', 'velever', 'vg1', elevaar))} elever på Vg1 per 1. oktober {elevaar[:4]}.",
                "Nevneren (antall elever på trinnet) er den samme for alle utfall for samme enhet og år. Progresjon, "
                "ikke progresjon og ukjent summerer til 100 prosent.",
            ]
            if overgang != "Alle overganger":
                forbehold.append(f"Utfallet er en del av hovedgruppen «{kategori.lower()}».")
            if kategori == "Ikke progresjon" and overgang != "Alle overganger":
                d1, d2 = (o.dekning[(ind, t, siste_aar)] for t in ("vg1", "vg2"))
                f = fakta["skjerming_delutfall"]
                forbehold.append(
                    f"Kilden skjermer de tre delutfallene under «ikke progresjon» samlet for noen skoler. Regelen for "
                    f"skjerming står ikke i filene: {tusen(f['skjermet_over10'])} av {tusen(f['skjermet'])} skjermede "
                    f"skoletall har over 10 elever i hovedgruppen, mens {tusen(f['vist_1_4'])} av {tusen(f['vist'])} viste "
                    f"har 1–4. Nevneren er ikke skjermet. I {siste_aar} er {d1['skjermet']} av {d1['tall'] + d1['skjermet']} "
                    f"skoler skjermet for Vg1 og {d2['skjermet']} av {d2['tall'] + d2['skjermet']} for Vg2.")
            if not er_antall:
                forbehold.append(smaa_nevnere(ind))
            mangler = defaultdict(list)
            for variant, aar in ut.manglende_null.get(ind, []):
                mangler[variant].append(aar)
            tom_null = sum(ut.tom_til_null[(ind.removesuffix(".antall"), t)] for t in p["varianter"])
            if mangler or tom_null:
                biter = []
                for variant, aarliste in sorted(mangler.items()):
                    alle = sorted(aarliste) == sorted(p["aar"])
                    biter.append(f"{variant.capitalize()}: kolonnen mangler i kilden {'alle år' if alle else 'for ' + og(sorted(aarliste))}.")
                if overgang != "Alle overganger":
                    forbehold.append(
                        "Kilden utelater kolonnen når ingen i landet har utfallet det året, og lar cellen stå tom når ingen "
                        "ved enheten har det. Begge deler er skrevet som 0 her for enheter som har elever i statistikken "
                        "det året (kontrollert: hovedgruppen er da 0, og delene summerer til hovedgruppen). Enheter uten "
                        "elever det året har tom verdi. " + " ".join(biter))
                else:
                    forbehold.append(
                        "Kilden utelater kolonnen når ingen i landet har utfallet det året. Verdien er da skrevet som 0 her "
                        "for enheter som har elever i statistikken det året (kontrollert: progresjon og ikke progresjon "
                        "summerer da til nevneren). Enheter uten elever det året har tom verdi. " + " ".join(biter))
            forbehold.append(IKKE_SKOLER)
            if er_antall:
                post(ind, p, f"Året etter Vg1 og Vg2: {utfallsnavn}, antall elever", "elever", 0, None,
                     "Antall elever på trinnet (nevneren for andelen)", forbehold)
            else:
                post(ind, p, f"Året etter Vg1 og Vg2: {utfallsnavn}, andel av elevene", "prosent", 1, lav_bedre,
                     "Antall elever på trinnet som andelen er regnet av (nevneren)", forbehold)
        else:
            stopp(f"{ind}: leseren har ingen katalogtekst for gruppen {gruppe!r}")
    return poster


# ---------------------------------------------------------------- fasiten

def lag_fasit(filer, ut, o):
    """Kontrolltall og regler til kontroll/fasit/. Tallene kommer fra kontrollørens målerapport
    (konstantene nederst) og fra landsradene henteskriptet førte i oppsettet."""
    poster = []
    rapport = "Kontrollørens målerapport for statistikkbanken videregående (maalerapport.md), "
    K5, K7, K8, K9 = (rapport + t for t in ("kapittel 5 (funn)", "kapittel 7 (landstall)",
                                           "kapittel 8 (navngitte skoler)", "kapittel 9 (enheter som ikke er vanlige skoler)"))

    def tall(kilde, enhet, ind, variant, aar, **felt):
        poster.append({"enhet": enhet, "ind": ind, "variant": variant, "aar": aar, **felt, "kilde_for_fasit": kilde})

    skjermet = {"st": "skjermet", "v": None, "n": None, "nst": "skjermet"}
    tom = {"st": "tom", "v": None, "n": None, "nst": None}

    # Landstall
    for aar, (alle, vg1, vg2, vg3, _) in FASIT_ELEVTALL.items():
        for variant, v in zip(("alle", "vg1", "vg2", "vg3"), (alle, vg1, vg2, vg3)):
            tall(K7, "I", "velever", variant, aar, v=v)
    for kode, (alle, vg1, vg2, vg3, _) in FASIT_PROGRAM.items():
        for variant, v in zip(("alle", "vg1", "vg2", "vg3"), (alle, vg1, vg2, vg3)):
            tall(K7, "I", f"velever.prog.{kode.lower()}", variant, SISTE_SKOLEAAR, v=v)
    for aar, (andel, elever, sluttet, _, _) in FASIT_SLUTTET.items():
        tall(K7, "I", "vsluttet", "alle", aar, v=andel, n=elever)
        tall(K7, "I", "vsluttet.antall", "alle", aar, v=sluttet, n=elever)
    for (aar, type_), (dm, tm, ds, ts, elever, _, _) in FASIT_FRAVAER.items():
        for maal, v in (("dager_median", dm), ("timer_median", tm), ("dager_snitt", ds), ("timer_snitt", ts)):
            tall(K7, "I", f"vfravaer.{type_}.{maal}", "alle", aar, v=v, n=elever)
    for aar in FASIT_FRAVAER_TOTALT_TOM:
        for maal in FRAVAERMAAL:
            tall(K7, "I", f"vfravaer.totalt.{maal}", "alle", aar, **tom)
    for (kode, type_), serie in FASIT_KARAKTER_LAND.items():
        for aar, verdi in serie.items():
            felt = tom if verdi is None else skjermet if verdi == "*" else {"v": verdi[0], "n": verdi[1]}
            tall(K7, "I", f"vkar.{kode.lower()}.{type_}", "alle", aar, **felt)
    for (aar, variant), (andel, elever, overganger, ikke, _, _) in FASIT_OVERGANG.items():
        tall(K7, "I", "vovergang.progresjon", variant, aar, v=andel, n=elever)
        tall(K7, "I", "vovergang.progresjon.antall", variant, aar, v=overganger, n=elever)
        tall(K7, "I", "vovergang.ikke_progresjon", variant, aar, v=ikke, n=elever)

    # Navngitte skoler, siste år
    siste_overgang = max(aar for aar, _ in FASIT_OVERGANG)
    for orgnr, (elever, program, sluttet, fravaer, engelsk, norsk, vg1, vg2) in FASIT_SKOLER.items():
        for variant, v in zip(("alle", "vg1", "vg2", "vg3"), elever):
            tall(K8, orgnr, "velever", variant, SISTE_SKOLEAAR, v=v)
        for kode, v in program.items():
            tall(K8, orgnr, f"velever.prog.{kode.lower()}", "alle", SISTE_SKOLEAAR, v=v)
        if sluttet == "*":
            tall(K8, orgnr, "vsluttet", "alle", SISTE_SKOLEAAR, **skjermet)
            tall(K8, orgnr, "vsluttet.antall", "alle", SISTE_SKOLEAAR, **skjermet)
        else:
            tall(K8, orgnr, "vsluttet", "alle", SISTE_SKOLEAAR, v=sluttet[0], n=sluttet[2])
            tall(K8, orgnr, "vsluttet.antall", "alle", SISTE_SKOLEAAR, v=sluttet[1], n=sluttet[2])
        for maal, plass in (("dager_median", 0), ("timer_median", 1)):
            if fravaer == "*":
                tall(K8, orgnr, f"vfravaer.vitnemaal.{maal}", "alle", SISTE_SKOLEAAR, **skjermet)
            else:
                tall(K8, orgnr, f"vfravaer.vitnemaal.{maal}", "alle", SISTE_SKOLEAAR, v=fravaer[plass], n=fravaer[2])
        if engelsk is not None:
            tall(K8, orgnr, "vkar.eng1007.standpunkt", "alle", SISTE_SKOLEAAR, v=engelsk[0], n=engelsk[1])
        if norsk is not None:
            for ind, v in zip(("vkar.nor1267.eksamen_skriftlig", "vkar.nor1267.standpunkt"), norsk):
                if v == "*":
                    tall(K8, orgnr, ind, "alle", SISTE_SKOLEAAR, **skjermet)
                else:
                    tall(K8, orgnr, ind, "alle", SISTE_SKOLEAAR, v=v)
        for variant, (andel, overganger, nevner) in (("vg1", vg1), ("vg2", vg2)):
            tall(K8, orgnr, "vovergang.progresjon", variant, siste_overgang, v=andel, n=nevner)
            tall(K8, orgnr, "vovergang.progresjon.antall", variant, siste_overgang, v=overganger, n=nevner)
    for orgnr, aar, andel, sluttet, elever in FASIT_SLUTTET_ELDRE:
        tall(K8, orgnr, "vsluttet", "alle", aar, v=andel, n=elever)
        tall(K8, orgnr, "vsluttet.antall", "alle", aar, v=sluttet, n=elever)

    # Skolen som ligger på to organisasjonsnumre, og enhetene som ikke er vanlige skoler
    for orgnr, serie in FASIT_ELEVTALL_TO_NUMRE.items():
        for aar, v in zip(FASIT_ELEVTALL, serie):
            tall(K5, orgnr, "velever", "alle", aar, **(tom if v is None else {"v": v}))
    for orgnr, v in IKKE_VANLIGE_MED_ELEVER.items():
        tall(K9, orgnr, "velever", "alle", SISTE_SKOLEAAR, v=v)

    # Landsradene henteskriptet førte i oppsettet
    for fil in filer:
        kilde = (f"Oppsettet oppsett/sb_videregaende.json, kontroll.landsrad for filen {fil.navn} "
                 f"(ført av henteskriptet fra kildens svar)")
        for kolonne, raa in fil.post.get("kontroll", {}).get("landsrad", {}).items():
            celle = udircsv.tolk_celle(raa)
            if kolonne in fil.utelatt:
                if celle.status != udircsv.TOM:
                    stopp(f"{fil.navn}: oppsettets landsrad har {raa!r} i «{kolonne}», som leseren utelater som helt tom")
                continue
            if kolonne not in fil.brukt:
                stopp(f"{fil.navn}: oppsettets landsrad nevner «{kolonne}», som leseren ikke bruker")
            for ind, variant, aar, felt in fil.brukt[kolonne]:
                if celle.status == udircsv.TALL:
                    tall(kilde, "I", ind, variant, aar, **{felt: celle.verdi})
                elif celle.status == udircsv.TOM:
                    tall(kilde, "I", ind, variant, aar, **({"st": "tom", "v": None} if felt == "v" else {"n": None, "nst": None}))
                else:
                    tall(kilde, "I", ind, variant, aar, **({"st": "skjermet", "v": None} if felt == "v" else {"n": None, "nst": "skjermet"}))

    # Regler: summen av skolene er lik landstallet
    kontrollor = rapport + "kapittel 7: elevtallet for landet er summen av skolene etter sammenslåing, også per utdanningsprogram"
    for ind in sorted(i for i, p in ut.ind.items() if p["gruppe"] in ("elever", "program")):
        poster.append({"type": "sum_skoler_lik_land", "ind": ind, "variant": "*", "aar": "*", "felt": "v",
                       "kilde_for_fasit": kontrollor})
    egen = ("Regel funnet ved lesingen 25.12.2026 og ikke bekreftet av kontrolløren: summen av skolene er lik "
            "landstallet alle år. Vokter mot at doble rader telles to ganger")
    poster.append({"type": "sum_skoler_lik_land", "ind": "vovergang.progresjon.antall", "variant": "*", "aar": "*",
                   "felt": "v", "kilde_for_fasit": egen})
    poster.append({"type": "sum_skoler_lik_land", "ind": "vovergang.progresjon", "variant": "*", "aar": "*",
                   "felt": "n", "kilde_for_fasit": egen})
    return poster


def sjekk_fasit_selv(poster, o):
    """Sammenligner kontrolltallene med linjene før noe skrives. Gir (antall kontrolltall, avvik)."""
    avvik, antall = [], 0
    for post in poster:
        if "type" in post:
            continue
        antall += 1
        hva = f"{post['enhet']} {post['ind']} {post['variant']} {post['aar']}"
        linje = o.hent(post["enhet"], post["ind"], post["variant"], post["aar"])
        if linje is None:
            avvik.append(f"{hva}: finnes ikke blant linjene")
            continue
        for felt in ("v", "n", "st", "nst"):
            if felt in post and not (post[felt] == linje[felt] and type(post[felt]) is type(linje[felt])
                                     or isinstance(post[felt], (int, float)) and isinstance(linje[felt], (int, float))
                                     and not isinstance(linje[felt], bool) and abs(post[felt] - linje[felt]) <= 1e-9):
                avvik.append(f"{hva}: {felt} er {linje[felt]!r}, fasiten sier {post[felt]!r} ({post['kilde_for_fasit']})")
    for orgnr, (_, program, _, _, engelsk, norsk, _, _) in FASIT_SKOLER.items():
        har = {ind.rsplit(".", 1)[1].upper() for ind in o_indikatorer(o, orgnr, "velever.prog.")}
        if har != set(program):
            avvik.append(f"{orgnr}: har rad i programmene {sorted(har)}, kontrolløren fant {sorted(program)}")
        for ind, verdi in (("vkar.eng1007.standpunkt", engelsk), ("vkar.nor1267.standpunkt", norsk)):
            linje = o.hent(orgnr, ind, "alle", SISTE_SKOLEAAR)
            if verdi is None and linje is not None and linje["st"] != "tom":
                avvik.append(f"{orgnr}: {ind} er {linje['st']} i {SISTE_SKOLEAAR}, kontrolløren fant verken tall eller skjerming")
    return antall, avvik


def o_indikatorer(o, enhet, prefiks):
    return {ind for (e, ind, variant, aar) in o.linje if e == enhet and ind.startswith(prefiks) and variant == "alle"}


# ---------------------------------------------------------------- rapporten

def lag_rapport(filer, ut, o, kontroller, fakta, navn, omraader, katalog, fasit, fasit_antall, ikke_hentet, oppsett):
    alle_linjer = [linje for omraade in OMRAADER for linje in ut.tall[omraade]]
    alle_avviste = [linje for omraade in OMRAADER for linje in ut.avvist[omraade]]
    regler = sum(1 for p in fasit if "type" in p)
    linjeskift = Counter(fil.linjeskift for fil in filer)
    oppsatt_linjeskift = oppsett.get("filformat", {}).get("linjeskift")
    trinn_null = sum(1 for linje in ut.tall["elever"] if mellom.er_orgnr(linje["enhet"]) and linje["variant"] != "alle"
                     and linje["st"] == "tall" and linje["v"] == 0)
    merknader = [
        f"Linjene er delt på {len(OMRAADER)} filer: "
        + ", ".join(f"`tall/{NAVN}_{omr}.jsonl.gz` ({tusen(len(ut.tall[omr]))} linjer)" for omr in OMRAADER)
        + f". Katalogen `katalog/{NAVN}.json` har {len(katalog)} indikatorer og gjelder alle filene.",
        f"Fasiten `kontroll/fasit/{NAVN}.json` har {tusen(fasit_antall)} kontrolltall og {regler} regler. Kontrolltallene "
        f"kommer fra kontrollørens målerapport og fra landsradene henteskriptet førte i oppsettet. Alle traff da "
        f"leseren ble kjørt. Kjør `python3 -I kontroll/sjekk_fasit.py` for å kontrollere mellomlageret på nytt.",
        f"I dekningstabellen teller «med tall» også linjer der verdien er 0. I elevtallene er {tusen(trinn_null)} "
        f"skolelinjer for trinn 0 (trinn uten elever). «Tom» for et trinn er da skoler uten elever i tellingen det året.",
        "" if set(linjeskift) == {oppsatt_linjeskift} else
        f"Oppsettet sier at råfilene har linjeskift {oppsatt_linjeskift}. "
        + (f"Alle {len(filer)} filene har {linjeskift.most_common(1)[0][0]}" if len(linjeskift) == 1
           else "Filene har " + og(f"{navn_} i {antall}" for navn_, antall in sorted(linjeskift.items())))
        + ". Leseren i `bygg/udircsv.py` tåler begge deler, men oppsettet bør rettes.",
        "Oppsettet sier om tjenesten filene er hentet fra: " + oppsett["tjenesten"] if oppsett.get("tjenesten") else "",
    ]
    tekst = mellom.lag_rapport(NAVN, alle_linjer, alle_avviste, kontroller=kontroller, merknader=[m for m in merknader if m])
    ut_ = [tekst.rstrip("\n"), ""]

    # Enheter som ikke er vanlige skoler
    ut_ += ["## Enheter som ikke er vanlige skoler", "",
            f"{len(fakta['merket'])} av {fakta['enheter_i_alt']} organisasjonsnumre i filene er merket ut fra navnet kilden "
            f"bruker (eksamenskontor, privatistenhet, nettskole, voksenopplæring, karrieresenter, fagskole, skole ved "
            f"institusjon, grunnskole). {len(fakta['merket_med_elever'])} av dem har elever i {SISTE_SKOLEAAR}, til sammen "
            f"{sum(fakta['merket_med_elever'].values())} elever. Alle linjene deres står i mellomlageret. Hva som vises som "
            f"skole, avgjøres senere mot skoleregisteret.", "",
            f"| Org.nr. | Navn i kilden | Kjennetegn | Elever {SISTE_SKOLEAAR} | Har rad i |", "|---|---|---|---:|---|"]

    def rad(enhet, merke):
        elever = fakta["merket_med_elever"].get(enhet, o.v(enhet, "velever", "alle", SISTE_SKOLEAAR))
        return (f"| {enhet} | {' / '.join(sorted(navn[enhet]))} | {merke} | {'' if elever is None else tusen(elever)} | "
                f"{', '.join(omr for omr in OMRAADER if omr in omraader[enhet])} |")

    for enhet in sorted(fakta["merket"], key=lambda e: (e not in fakta["merket_med_elever"], e)):
        ut_.append(rad(enhet, ", ".join(fakta["merket"][enhet])))
    ut_ += ["", f"Kontrolløren merket i tillegg {len(IKKE_VANLIGE_BARE_I_SKOLEREGISTERET)} enheter ut fra skoleregisterets "
                "flagg «ikke videregående skole». De kan ikke kjennes igjen på navn her:", "",
            f"| Org.nr. | Navn i kilden | Kjennetegn | Elever {SISTE_SKOLEAAR} | Har rad i |", "|---|---|---|---:|---|"]
    for enhet in sorted(IKKE_VANLIGE_BARE_I_SKOLEREGISTERET):
        ut_.append(rad(enhet, "skoleregisteret (kontrolløren)"))
    kombinerte = sorted(e for e, liste in navn.items() if e not in fakta["merket"]
                        and any("grunnskole" in n.lower() and "videreg" in n.lower() for n in liste))
    ut_ += ["", "Kombinerte skoler med både grunnskole og videregående i navnet er ikke merket: "
            + "; ".join(f"{e} ({' / '.join(sorted(navn[e]))})" for e in kombinerte)
            + ". Kontrollørens målerapport, kapittel 9, nevner flere grensetilfeller (kombinerte skoler og spesialskoler).", ""]

    # Kolonner
    ut_ += ["## Kolonner per fil", "",
            "Hver verdikolonne i filene er brukt eller uttrykkelig utelatt. «Satt til 0» er kolonner som mangler i filen "
            "og betyr 0 etter oppsettet. Kolonner oppsettet ikke venter for et år (totalt fravær 2020-21 og 2021-22), "
            "gir ingen linjer.", "",
            "| Fil | Rader | Enheter | Verdikolonner | Brukt | Utelatt | Satt til 0 | Bruddkolonner |",
            "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for fil in filer:
        s = fil.tabell.statistikk()
        ut_.append(f"| {fil.navn} | {tusen(s['rader'])} | {tusen(s['sammenslaatte_rader'])} | {len(fil.tabell.verdikolonner)} | "
                   f"{len(fil.brukt)} | {len(fil.utelatt)} | {len(fil.satt_til_null)} | {len(fil.tabell.bruddkolonner)} |")
    ut_ += ["", "Utelatte kolonner:", ""]
    for fil in filer:
        grunner = Counter(fil.utelatt.values())
        for grunn, antall in sorted(grunner.items()):
            ut_.append(f"- {fil.navn}: {antall} kolonner, {grunn}")
    ut_ += ["", "Kolonner som mangler i filen og er satt til 0:", ""]
    for fil in filer:
        if fil.satt_til_null:
            grupper = Counter(".".join(k.split(".")[1:]) for k in fil.satt_til_null)
            for gruppe, antall in sorted(grupper.items()):
                aar = sorted(k.split(".")[0] for k in fil.satt_til_null if ".".join(k.split(".")[1:]) == gruppe)
                ut_.append(f"- {fil.navn}: «{gruppe}» for {og(aar)}")
    if ikke_hentet:
        ut_ += ["", "Poster i oppsettet som er merket valgfri og ikke er hentet: "
                + og(f"{p['navn']} ({p['program']['navn']})" if p.get("program") else p["navn"] for p in ikke_hentet) + "."]
    ut_.append("")

    # Der linjen ikke er lik råcellen
    tom_elev = fakta["elev_tom_til_null"]
    ut_ += ["## Der linjen ikke er lik råcellen", "",
            "Mellomformatet sier at en tom celle gir `st` «tom», og at hver celle får en linje. Leseren avviker fra det "
            "på punktene under. Alle står også i katalogen for indikatorene de gjelder.", "",
            "| Hva | Omfang | Hvorfor 0 eller ingen linje er riktig |", "|---|---|---|",
            f"| Elevtall: tom celle for et trinn er skrevet som 0 | {tusen(sum(tom_elev.values()))} linjer "
            f"({tusen(tom_elev.get(udircsv.SKOLE, 0))} for skoler, "
            f"{tusen(sum(a for t, a in tom_elev.items() if t != udircsv.SKOLE))} for fylker og landet) | Enheten har tall "
            f"for alle trinn, og trinnene med tall summerer til det tallet. Kontrollert for hver linje. Kilden skriver "
            f"aldri 0 for et trinn. |",
            f"| Elevtall: trinnkolonne kilden har utelatt, er skrevet som 0 | {tusen(fakta['elev_null_fra_kolonne'])} linjer "
            f"| Oppsettet: «Manglende kolonne betyr 0 elever». Samme sumkontroll for hver linje. |",
            f"| Overganger: tom celle for et utfall er skrevet som 0, med nevneren fra hovedkolonnen | "
            f"{tusen(fakta['overgang_tom_til_null'])} linjer ({tusen(fakta['overgang_tom_til_null'] // 2)} andeler og like "
            f"mange antall) | Oppsettet: «Tom celle i en kolonne som finnes betyr også 0». Enheten har nevner det året, og "
            f"hovedgruppen for delutfallet er 0 i alle tilfellene. |",
            f"| Overganger: kolonnegruppe kilden har utelatt, er skrevet som 0 | {tusen(fakta['overgang_null_fra_kolonne'])} "
            f"linjer | Oppsettet: «Manglende kolonne betyr altså 0 overganger». Progresjon, ikke progresjon og ukjent "
            f"summerer til nevneren. |",
            f"| Kolonne kilden har utelatt, for en enhet uten elever i statistikken det året | "
            f"{tusen(ut.linjer_uten_kolonne['tom'])} linjer, alle tomme | Enheten har rad, men ingen nevner. Da finnes det "
            f"ikke noe tall å sette. |",
            f"| Helt tomme kolonner gir ingen linjer og ingen indikator | {sum(len(fil.utelatt) for fil in filer)} kolonner | "
            f"Karaktertyper som ikke finnes på fagkoden. Se «Utelatte kolonner» over. Katalogen sier det for fagkoden. |",
            "",
            f"Til sammen hører {tusen(sum(ut.linjer_uten_kolonne.values()))} linjer til kolonner kilden har utelatt "
            f"({tusen(ut.linjer_uten_kolonne['null'])} skrevet som 0 og {tusen(ut.linjer_uten_kolonne['tom'])} tomme).", "",
            "For bygget betyr det: i elevtallene er 0 «ingen elever på trinnet», og tom er «enheten har ikke elever i "
            "tellingen det året». Ingen trinnlinje er tom når linjen for alle trinn har tall. Regelen gjelder denne "
            "leseren. Katalogen til hver av de andre leserne sier hvordan den skriver et trinn uten elever.", ""]

    # Små nevnere bak andeler
    ut_ += ["## Små nevnere bak andeler", "",
            "Kilden skjermer ikke andelen for sluttet og for overganger når nevneren er liten. Antallet står på hver linje "
            "(`n`). Tabellen teller viste andeler for skoler, alle år og trinn.", "",
            "| Indikator | Viste andeler | Nevner 1–5 | Nevner 6–9 | Laveste nevner |", "|---|---:|---:|---:|---:|"]
    for ind, f in sorted(fakta["smaa_n"].items()):
        ut_.append(f"| {ind} | {tusen(f['vist'])} | {f['n1_5']} | {f['n6_9']} | {f['min_n']} |")
    ut_ += ["", "Nivåregelen for andeler i `docs/beslutninger.md` punkt 5 sier «binomisk standardfeil av andel og antall». "
            "Regnes standardfeilen av skolens egen andel, er den 0 når andelen er 0. Da får alle skoler med 0,0 prosent "
            "sluttet «lavere enn landet», også de med én elev. Regnes den av landets andel (kvadratrot av p × (1 − p) / n, "
            "der p er landets andel regnet av antall sluttet og antall elever), gjelder det langt færre:", "",
            "| Skoleår | Landet, prosent | Skoler med 0,0 prosent | Nevnerne deres | Skiller seg fra landet med landets andel |",
            "|---|---:|---:|---|---|"]
    for aar, f in sorted(fakta["sluttet_null"].items(), reverse=True):
        ut_.append(f"| {aar} | {des(f['land'])} | {len(f['nuller'])} | {', '.join(str(n) for n in f['nuller'])} | "
                   f"{len(f['skiller'])} (nevner {', '.join(str(n) for n in f['skiller'])}) |")
    ut_ += ["", "Leseren endrer ingen tall av den grunn. Regelen må presiseres før bygget skrives, og bygget trenger et "
            "minste antall elever for nivåord, sorterte lister og fordelingsstrek. Det er en beslutning for bygget.", ""]

    # Skjerming
    ut_ += ["## Hva filene viser om skjerming", "",
            "Filene sier ikke når kilden skjermer. Katalogen forklarer derfor ikke skjermingen for sluttet, fravær og "
            "delutfallene under «ikke progresjon», den gjengir bare tellingene under. For karakterer er laveste antall "
            f"elever bak et vist snitt {fakta['karakter_minste_n']}.", "",
            "| Indikator | Skjermede skoletall med kjent elevtall 1. oktober | Av dem med over 100 elever | Skoleår |",
            "|---|---:|---:|---|"]
    for ind, f in sorted(fakta["skjerming"].items()):
        ut_.append(f"| {ind} | {tusen(f['skjermet'])} | {tusen(f['over100'])} | {f['fra']} til {f['til']} |")
    f = fakta["skjerming_delutfall"]
    ut_ += ["", f"Delutfallene under «ikke progresjon» (repetisjon, omvalg, ute av videregående opplæring) er alltid skjermet "
            f"sammen: {tusen(f['skjermet'])} skjermede skoletall, {tusen(f['skjermet_over10'])} av dem med over 10 elever i "
            f"hovedgruppen. {tusen(f['vist'])} er vist, {tusen(f['vist_1_4'])} av dem med 1–4 elever i hovedgruppen.", ""]

    # Tekster som ikke er belagt i råfilene
    ut_ += ["## Tekster i katalogen som ikke er belagt i råfilene", "",
            "Disse påstandene står i katalogens forbehold, men kan ikke kontrolleres mot filene. De må sjekkes mot "
            "Utdanningsdirektoratets dokumentasjon før de vises på nettstedet, eller strykes (`docs/beslutninger.md` "
            "punkt 9). Leseren har ikke nett og har ikke sjekket noen av dem.", "",
            "| Påstand | Hva vi bygger på nå | Indikatorer | Tekster |", "|---|---|---:|---:|"]
    for kjennetegn_, paastand, grunnlag in UBELAGTE_PAASTANDER:
        tekster = [(post["ind"], tekst) for post in katalog
                   for tekst in list(post["forbehold"]) + list(post["aar_forbehold"].values()) if kjennetegn_ in tekst]
        if not tekster:
            stopp(f"rapporten: ingen katalogtekst inneholder «{kjennetegn_}». Rett UBELAGTE_PAASTANDER, så listen over "
                  f"ubelagte påstander følger katalogen")
        ut_.append(f"| {paastand} | {grunnlag.format(**fakta['nevner_mot_elevtall'])} | "
                   f"{len({ind for ind, _ in tekster})} | {len(tekster)} |")
    ut_.append("")

    # Bruddtekster
    ut_ += ["## Bruddtekster i kilden", "",
            "Tekst på landsraden står som forbehold for året i katalogen. Tekst om delte og sammenslåtte fylker står "
            "bare på fylkesradene.", "", "| Fil | År | Radtype | Celler | Tekst |", "|---|---|---|---:|---|"]
    for (filnavn, aar, radtype, tekst), antall in sorted(ut.bruddtekster.items()):
        ut_.append(f"| {filnavn} | {aar} | {radtype} | {tusen(antall)} | {tekst} |")
    ut_.append("")

    # Kjente forhold
    ut_ += ["## Kjente forhold i tallene", ""]
    for aar, enheter in sorted(fakta["totalt_lavere"].items()):
        skoler = [e for e in enheter if mellom.er_orgnr(e)]
        andre = [e for e in enheter if not mellom.er_orgnr(e)]
        ut_.append(f"- Totalt fravær {aar} er lavere enn vitnemålsfraværet i minst ett mål ved {len(skoler)} skoler: "
                   f"{', '.join(skoler)}" + (f". Det samme gjelder {og(andre)}" if andre else "")
                   + ". Verdiene er beholdt som tall og merket i katalogen for året.")
    for (ind, aar), _ in KJENTE_AARSFORHOLD.items():
        ut_.append(f"- {ind} {aar}: landet har {tusen(o.n('I', ind, 'alle', aar))} elever og snitt "
                   f"{des(o.v('I', ind, 'alle', aar))}. Tallet henger ikke sammen med årene etter. Verdiene er beholdt og "
                   f"merket i katalogen for året.")
    for type_, f in fakta["programavvik"].items():
        per_enhet = defaultdict(list)
        for (enhet, variant), differanse in sorted(f["funn"].items()):
            if mellom.er_orgnr(enhet):
                per_enhet[enhet].append(f"{differanse} på {variant}")
        for enhet, biter in sorted(per_enhet.items()):
            ut_.append(f"- Utdanningsprogram: enheten {enhet} har flere elever på {type_} enn summen av programmene i "
                       f"{type_} ({og(biter)}).")
    biter = []
    for orgnr in sorted(FASIT_ELEVTALL_TO_NUMRE):
        faktisk = [o.v(orgnr, "velever", "alle", aar) for aar in FASIT_ELEVTALL]
        biter.append(f"{orgnr} har elevtall {', '.join('tom' if v is None else tusen(v) for v in faktisk)} og rad i "
                     f"{', '.join(omr for omr in OMRAADER if omr in omraader[orgnr])}")
    ut_.append(f"- En skole ligger på to organisasjonsnumre, {og(sorted(FASIT_ELEVTALL_TO_NUMRE))}. For "
               f"{min(FASIT_ELEVTALL)} til {max(FASIT_ELEVTALL)}: {'; '.join(biter)}. Linjene er ikke slått sammen.")
    ut_ += ["- Karakterer: " + f"{fakta['uten_karaktertall']} av {fakta['skoler_med_elever']} skoler med elever i "
            f"{SISTE_SKOLEAAR} har ikke noe karaktertall for {SISTE_SKOLEAAR} i noen av de hentede fagkodene. "
            f"{fakta['uten_karakterinnhold']} av dem har verken tall eller skjermet tall, og {fakta['uten_karakterrad']} "
            f"har ingen rad i noen karakterfil.", ""]
    return "\n".join(ut_)


# ---------------------------------------------------------------- kjøringen

def kjor(mellomlager, fasitmappe, stille=False):
    def si(tekst):
        if not stille:
            print(tekst)

    with open(OPPSETT, encoding="utf-8") as f:
        oppsett = json.load(f)
    filer, kildeversjon, ikke_hentet = last_filer(oppsett)
    ut = Samler()
    for fil in filer:
        leser = LESERE.get(fil.post["rapport"])
        if leser is None:
            stopp(f"{fil.navn}: leseren kjenner ikke rapporten {fil.post['rapport']!r}")
        leser(fil, ut)
        kontroller_kolonnebruk(fil)
        les_brudd(fil, ut)

    alle_linjer = [linje for omraade in OMRAADER for linje in ut.tall[omraade]]
    o = Oppslag(alle_linjer)
    if len(o.linje) != len(alle_linjer):
        stopp("samme enhet, indikator, variant og år står på flere linjer")
    navn, omraader = navn_per_enhet(filer)
    kontroller, fakta = kjor_kontroller(filer, ut, o, oppsett, navn, ikke_hentet)
    feilet = [k for k in kontroller if k[1] != "ok"]
    if feilet:
        for kontroll, resultat, detaljer in feilet:
            print(f"{resultat} {kontroll}: {detaljer}", file=sys.stderr)
        stopp(f"{len(feilet)} av {len(kontroller)} kontroller ga avvik. Ingenting er skrevet")

    katalog = lag_katalog(ut, o, fakta, kildeversjon, oppsett, ikke_hentet)
    for post in katalog:
        feil = mellom.feil_i_katalogpost(post)
        if feil:
            stopp(f"katalogposten for {post.get('ind')} er ugyldig: {'; '.join(feil)}")
    fasit = lag_fasit(filer, ut, o)
    fasit_antall, fasit_avvik = sjekk_fasit_selv(fasit, o)
    if fasit_avvik:
        for tekst in fasit_avvik:
            print(f"AVVIK fasit: {tekst}", file=sys.stderr)
        stopp(f"{len(fasit_avvik)} av {fasit_antall} kontrolltall treffer ikke. Ingenting er skrevet")
    kontroller.append(("Kontrolltallene i fasiten mot linjene", "ok",
                       f"{tusen(fasit_antall)} av {tusen(fasit_antall)} kontrolltall treffer. Navngitte skoler har rad i "
                       f"akkurat de programmene kontrolløren fant, og ingen karakter der kontrolløren ikke fant noen"))
    rapport = lag_rapport(filer, ut, o, kontroller, fakta, navn, omraader, katalog, fasit, fasit_antall, ikke_hentet, oppsett)

    # Skriving. Alt over er kontrollert før første fil byttes inn.
    skrevet = {"tall": set(), "avvist": set()}
    for omraade in OMRAADER:
        sti = mellom.skriv_tall(f"{NAVN}_{omraade}", ut.tall[omraade], rot=mellomlager)
        skrevet["tall"].add(sti.name)
        si(f"{sti.name}: {tusen(len(ut.tall[omraade]))} linjer")
        if ut.avvist[omraade]:
            sti = mellom.skriv_avvist(f"{NAVN}_{omraade}", ut.avvist[omraade], rot=mellomlager)
            skrevet["avvist"].add(sti.name)
            si(f"avvist/{sti.name}: {tusen(len(ut.avvist[omraade]))} linjer")
    for del_ in ("tall", "avvist"):   # egne filer fra en eldre kjøring som ikke lenger skrives
        for gammel in sorted((Path(mellomlager) / del_).glob(f"{NAVN}_*.jsonl.gz")):
            if gammel.name not in skrevet[del_]:
                gammel.unlink()
                si(f"fjernet {del_}/{gammel.name} (skrives ikke lenger)")
    mellom.skriv_katalog(NAVN, katalog, rot=mellomlager)
    mellom.skriv_rapport(NAVN, rapport, rot=mellomlager)
    fasitsti = Path(fasitmappe) / f"{NAVN}.json"
    fasitsti.parent.mkdir(parents=True, exist_ok=True)
    midlertidig = fasitsti.with_name(fasitsti.name + ".tmp")
    midlertidig.write_text("[\n" + ",\n".join(json.dumps(p, ensure_ascii=False) for p in fasit) + "\n]\n", encoding="utf-8")
    midlertidig.replace(fasitsti)

    egne = [tekst for tekst in mellom.kontroller_katalog(mellomlager) if NAVN in tekst]
    for tekst in egne:
        print(f"AVVIK katalog: {tekst}", file=sys.stderr)
    si(f"katalog/{NAVN}.json: {len(katalog)} indikatorer. rapport/{NAVN}.md: {len(kontroller)} kontroller, alle ok. "
       f"fasit/{NAVN}.json: {tusen(fasit_antall)} kontrolltall og {sum(1 for p in fasit if 'type' in p)} regler.")
    si(f"{tusen(len(alle_linjer))} linjer i alt fra {len(filer)} filer.")
    return 1 if egne else 0


def main(argv=None):
    tolker = argparse.ArgumentParser(description="Leser statistikkbanken for videregående til mellomformatet.")
    tolker.add_argument("--mellomlager", default=str(mellom.MELLOMLAGER), help="mappen det skrives til (prøvekjøring)")
    tolker.add_argument("--fasit", default=str(FASITMAPPE), help="mappen fasiten skrives til (prøvekjøring)")
    tolker.add_argument("--stille", action="store_true", help="skriv bare feil")
    valg = tolker.parse_args(argv)
    try:
        return kjor(Path(valg.mellomlager), Path(valg.fasit), stille=valg.stille)
    except (Stopp, udircsv.UdirCsvFeil, mellom.MellomFeil) as feil:
        print(f"STOPP: {feil}", file=sys.stderr)
        return 1


# ---------------------------------------------------------------- fasit og kjente forhold
#
# Tallene under kommer fra kontrollørens målerapport for statistikkbanken videregående
# (maalerapport.md, laget med kontrollørens egen leser 25.12.2026), ikke fra denne leseren.
# De brukes til fasiten og til kontrollene over.

PANDEMIAAR = ("2020-21", "2021-22")
# Forklaringen står ikke i filene. Den er allment kjent, men må belegges med kilde før den vises på nettsiden.
PANDEMITEKST = ("Kilden sier ikke hvorfor. Eksamen ble i hovedsak avlyst våren 2021 og våren 2022 under "
                "koronapandemien, og det er trolig forklaringen.")

# Påstander i katalogtekstene som ikke kan kontrolleres mot råfilene: (kjennetegn, påstand, hva
# vi bygger på nå). Kjennetegnet er en tekstbit som står i katalogen. Rapporten teller hvor mange
# indikatorer og tekster hver påstand står i, og leseren stopper hvis et kjennetegn ikke finnes i
# katalogen. Slik følger listen tekstene. Stryk linjen her når påstanden er belagt eller strøket.
# «Hva vi bygger på» kan ha plassholdere for tallene i fakta["nevner_mot_elevtall"].
UBELAGTE_PAASTANDER = (
    ("Eksamen ble i hovedsak avlyst våren 2021 og våren 2022",
     "Eksamen ble i hovedsak avlyst våren 2021 og våren 2022 under koronapandemien, og det forklarer at eksamenstall mangler",
     "Allment kjent. Kilden sier ikke hvorfor tallene mangler"),
    ("Unntak fra fraværsreglene under koronapandemien er trolig forklaringen",
     "Unntak fra fraværsreglene under koronapandemien forklarer at medianen for vitnemålsfravær er 0,0 dager i to år",
     "Antakelse. Kilden sier ikke hvorfor"),
    ("Lesingen er ikke kontrollert mot Utdanningsdirektoratets definisjon",
     "Vitnemålsfravær er fraværet som føres på vitnemålet, og totalt fravær er alt registrert fravær",
     "Navnene på de to målene i kilden"),
    ("Tallene er pålitelige fra",
     "Totalt fravær er pålitelig fra året etter det første året med tall",
     "Totalt fravær er ikke lavere enn vitnemålsfraværet ved noen skole de årene. Forutsetter lesingen av de to målene"),
    ("Kilden forklarer ikke utfallene nærmere i filene",
     "Hva utfallene for overgang dekker (progresjon, ikke progresjon, ukjent og delutfallene)",
     "Navnene på utfallene i kilden"),
    ("Slik leser vi kilden:",
     "Året i overgangstallene gjelder elevene som gikk på trinnet skoleåret før",
     "Landets nevner ligger tett på elevtallet 1. oktober skoleåret før. I uttrekket er nevneren lik skolens elevtall "
     "på samme trinn skoleåret før ved {lik_min}–{lik_maks} av {av_min}–{av_maks} skoler, alt etter år og trinn "
     "({antall} kombinasjoner)"),
    ("studieforberedende er satt etter læreplanen",
     "Matematikk 1P og 1T hører til Vg1 og 2P til Vg2 på studieforberedende utdanningsprogram",
     "Læreplanen. Trinnet står ikke i kilden eller i oppsettet for disse fagkodene"),
    ("Faget er et fellesfag på studieforberedende utdanningsprogram",
     "Fagene er fellesfag på studieforberedende utdanningsprogram, og karakterene sier ikke noe om yrkesfag",
     "Fagnavnene i oppsettet (fra kildens filterverdier) og læreplanen"),
    ("Eldre år ligger trolig på fagkoder fra forrige læreplan",
     "År uten tall på fagkoden ligger på fagkoder fra forrige læreplan",
     "Oppsettet: fag-id-er funnet på navn i kildens filterverdier. Ikke hentet og ikke testet"),
    ("har ikke publisert skolebidrag for videregående skoler siden 2019–20",
     "Utdanningsdirektoratet har ikke publisert skolebidrag for videregående skoler siden 2019–20",
     "docs/beslutninger.md punkt 6 og oppsettet («avsluttet av Udir»)"),
    ("Standpunktkarakterer settes av skolen selv",
     "Standpunktkarakterer settes av skolen selv",
     "docs/beslutninger.md punkt 5. Allment kjent"),
    ("når få elever har karakter",
     "Kilden skjermer karakterer når få elever har karakter",
     "Laveste antall elever bak et vist snitt i uttrekket. Grensen står ikke i filene"),
    ("varierer mer fra år til år enn standpunkt",
     "Eksamenssnittet for en skole varierer mer fra år til år enn standpunkt",
     "Følger av at færre elever har eksamen enn standpunkt. Ikke regnet ut"),
    ("fordi Udir reviderer eldre år",
     "Udir reviderer eldre år i serien for sluttet",
     "Oppsettet"),
    ("Elever per 1. oktober",
     "Elevtallet gjelder 1. oktober i skoleåret",
     "Oppsettet (kallets TidID og beskrivelsen av rapporten). Datoen står ikke i kolonnenavnene"),
)

# (indikator, år) -> (grense for antall elever i landet, tekst til katalogen). Forholdet
# kontrolleres mot filen: landet har færre elever enn grensen dette året og flere alle år etter.
KJENTE_AARSFORHOLD = {
    ("vkar.nor1267.eksamen_skriftlig", "2022-23"): (
        16000,
        "Tallet henger ikke sammen med årene etter: bare {n} elever i landet har eksamenskarakter og snittet er {v}, mot "
        "{n_senere} elever og snitt {v_senere} årene etter. {skjermet} av {skoler} skoler er skjermet. Årsaken er ikke "
        "funnet i kilden. Bruk ikke dette året i sammenligning over tid."),
}
KJENT_TOTALT_LAVERE = {"2023-24": 13}     # skoler der totalt fravær er lavere enn vitnemålsfraværet
KJENT_UTEN_KARAKTER = (72, 61)            # skoler med elever siste år uten karaktertall det året, og uten tall eller skjerming
KJENT_ANTALL_MERKET_PAA_NAVN = 38         # enheter kontrolløren merket på navn (48 i alt, 10 bare fra skoleregisteret)
# Tallene under er fra kontrollen av mellomlageret 25.12.2026 (kontrollørens funn), ikke fra målerapporten.
# Elevtall, trinn uten tall når alle trinn har tall: (tom celle for skoler, tom celle for fylker og landet,
# kolonne kilden har utelatt). Alle skrives som 0.
KJENT_TRINN_UTEN_TALL = (1441, 20, 1145)
KJENT_OVERGANG_TOM_TIL_NULL = 1632        # overgangslinjer der tom celle er skrevet som 0 (816 andeler og 816 antall)
KJENT_SMAA_NEVNERE = {"vovergang.progresjon": (85, 1), "vsluttet": (66, 1)}   # viste skoleandeler med n under 10, og laveste n
KJENT_SLUTTET_NULL = {"2025-26": (25, 6), "2024-25": (27, 5)}   # skoler med 0,0 prosent sluttet, og hvor mange av dem
#                                                                 som skiller seg fra landet når standardfeilen regnes av landets andel
KJENT_SKJERMING = {   # skjermede skoletall med kjent elevtall 1. oktober samme år, og hvor mange av dem over 100 elever
    "vsluttet": (622, 400), "vfravaer.vitnemaal.dager_median": (171, 45)}
KJENT_SKJERMING_DELUTFALL = (329, 360)    # skjermede med over 10 i hovedgruppen, og viste med 1–4 i hovedgruppen
KJENTE_PROGRAMAVVIK = {"YRK": {("929854632", "alle"): 1, ("929854632", "vg2"): 1}}   # type minus sum av program

IKKE_VANLIGE_MED_ELEVER = {   # orgnr -> elever 2025-26 (kapittel 9)
    "919141379": 1, "913256840": 1, "933171574": 2, "988045500": 1, "984611412": 262,
    "933682439": 36, "930724785": 2, "927015919": 28, "929854632": 3,
}
IKKE_VANLIGE_BARE_I_SKOLEREGISTERET = (   # merket av kontrolløren fra skoleregisterets flagg, ikke på navn
    "922133409", "980203883", "978664148", "974117045", "811770132",
    "988519421", "988590479", "991468641", "911770105", "971771038",
)
FASIT_ELEVTALL_TO_NUMRE = {   # kapittel 5: skolen som ligger på to organisasjonsnumre, alle trinn per skoleår
    "974576503": (940, 1020, None, None, 1194, 1213),
    "974576538": (577, 465, 1420, 1360, None, None),
}
FASIT_SLUTTET_ELDRE = (("874590932", "2011-12", 0.5, 3, 586),)   # orgnr, skoleår, andel, sluttet, elever
FASIT_FRAVAER_TOTALT_TOM = ("2022-23",)

FASIT_ELEVTALL = {  # skoleår: (alle trinn, Vg1, Vg2, Vg3, skoler med elever)
    "2020-21": (188214, 74085, 65088, 49041, 415),
    "2021-22": (186185, 72856, 64339, 48990, 420),
    "2022-23": (185416, 74278, 62843, 48295, 419),
    "2023-24": (186074, 74753, 63816, 47505, 419),
    "2024-25": (189349, 77491, 63795, 48063, 418),
    "2025-26": (193809, 79746, 66153, 47910, 418),
}
FASIT_PROGRAM = {  # program: (alle trinn, Vg1, Vg2, Vg3, skoler med elever). 0 der kolonnen mangler i kilden
    "SFB": (117823, 38004, 34143, 45676, 395),
    "YRK": (75986, 41742, 32010, 2234, 309),
    "ST": (79846, 28460, 25497, 25889, 328),
    "ID": (13122, 4515, 4354, 4253, 116),
    "MD": (5941, 2237, 1866, 1838, 58),
    "KD": (3564, 1330, 1096, 1138, 44),
    "ME": (4161, 1462, 1330, 1369, 59),
    "PB": (10726, 0, 0, 10726, 249),
    "SN": (463, 0, 0, 463, 26),
    "HS": (18953, 10276, 8015, 662, 212),
    "TP": (14825, 8265, 6491, 69, 177),
    "EL": (10896, 5230, 4711, 955, 148),
    "BA": (9762, 5423, 4339, 0, 151),
    "SR": (6408, 3802, 2606, 0, 125),
    "RM": (3474, 2166, 1308, 0, 93),
    "NA": (4839, 2683, 1809, 347, 71),
    "IM": (3378, 1926, 1452, 0, 69),
    "FD": (2713, 1537, 975, 201, 51),
    "DT": (737, 434, 303, 0, 24),
}
FASIT_SLUTTET = {  # skoleår: (andel, elever, sluttet, skoler med tall, skoler skjermet)
    "2011-12": (3.8, 192222, 7392, 349, 86),
    "2012-13": (3.9, 195213, 7706, 353, 81),
    "2013-14": (3.8, 194288, 7349, 338, 97),
    "2014-15": (3.7, 194435, 7282, 329, 98),
    "2015-16": (3.7, 194893, 7170, 322, 100),
    "2016-17": (3.5, 195141, 6806, 331, 89),
    "2017-18": (3.5, 194196, 6713, 323, 95),
    "2018-19": (3.1, 191141, 6019, 311, 108),
    "2019-20": (2.8, 190038, 5256, 312, 106),
    "2020-21": (2.8, 190293, 5343, 311, 109),
    "2021-22": (3.2, 188191, 5978, 322, 106),
    "2022-23": (3.1, 187076, 5832, 317, 111),
    "2023-24": (3.1, 187914, 5881, 311, 113),
    "2024-25": (3.1, 191655, 6000, 314, 118),
    "2025-26": (3.2, 195567, 6207, 321, 104),
}
FASIT_FRAVAER = {  # (skoleår, type): (median dager, median timer, snitt dager, snitt timer, elever, skoler med tall, skoler skjermet)
    ("2020-21", "vitnemaal"): (0.0, 8.0, 2.1, 14.3, 165803, 379, 25),
    ("2021-22", "vitnemaal"): (0.0, 9.0, 2.0, 15.8, 162808, 378, 26),
    ("2022-23", "vitnemaal"): (4.0, 16.0, 7.2, 24.6, 162777, 378, 26),
    ("2023-24", "vitnemaal"): (4.0, 19.0, 7.8, 27.7, 163931, 373, 29),
    ("2023-24", "totalt"): (5.0, 21.0, 8.9, 30.1, 163931, 373, 29),
    ("2024-25", "vitnemaal"): (5.0, 20.0, 8.8, 29.1, 166618, 366, 33),
    ("2024-25", "totalt"): (6.0, 22.0, 9.8, 31.9, 166618, 366, 33),
    ("2025-26", "vitnemaal"): (3.0, 22.0, 5.9, 30.2, 170117, 362, 43),
    ("2025-26", "totalt"): (4.0, 24.0, 6.9, 32.5, 170117, 362, 43),
}
FASIT_KARAKTER_LAND = {  # (fagkode, type): {skoleår: (snitt, elever)}. "*" = skjermet, None = tom
    ("NOR1267", "standpunkt"): {"2020-21": None, "2021-22": None, "2022-23": (4.1, 32777), "2023-24": (4.1, 32419), "2024-25": (4.1, 32500), "2025-26": (4.1, 32119)},
    ("NOR1267", "eksamen_skriftlig"): {"2020-21": None, "2021-22": None, "2022-23": (4.2, 8989), "2023-24": (3.6, 32005), "2024-25": (3.7, 32205), "2025-26": (3.6, 31940)},
    ("ENG1007", "standpunkt"): {"2020-21": (4.5, 34988), "2021-22": (4.5, 34450), "2022-23": (4.5, 34469), "2023-24": (4.5, 34552), "2024-25": (4.5, 35107), "2025-26": (4.5, 35258)},
    ("ENG1007", "eksamen_skriftlig"): {"2020-21": "*", "2021-22": None, "2022-23": (4.2, 3677), "2023-24": (4.2, 3302), "2024-25": (4.2, 3173), "2025-26": (4.4, 2809)},
    ("MAT1019", "standpunkt"): {"2020-21": (3.7, 19643), "2021-22": (3.6, 19630), "2022-23": (3.5, 19850), "2023-24": (3.5, 20301), "2024-25": (3.5, 20572), "2025-26": (3.5, 20590)},
    ("MAT1019", "eksamen_skriftlig"): {"2020-21": "*", "2021-22": "*", "2022-23": (2.7, 1076), "2023-24": (2.7, 1032), "2024-25": (2.6, 1216), "2025-26": (2.6, 1134)},
    ("MAT1021", "standpunkt"): {"2020-21": (4.0, 15677), "2021-22": (4.0, 15136), "2022-23": (3.9, 14987), "2023-24": (3.9, 14602), "2024-25": (3.9, 14817), "2025-26": (3.9, 14810)},
    ("MAT1021", "eksamen_skriftlig"): {"2020-21": None, "2021-22": None, "2022-23": (3.2, 1232), "2023-24": (3.1, 1204), "2024-25": (3.3, 1155), "2025-26": (3.5, 1323)},
    ("MAT1023", "standpunkt"): {"2020-21": None, "2021-22": (3.7, 19012), "2022-23": (3.6, 19904), "2023-24": (3.6, 20802), "2024-25": (3.6, 21120), "2025-26": (3.6, 21815)},
    ("MAT1023", "eksamen_skriftlig"): {"2020-21": None, "2021-22": None, "2022-23": (2.8, 6025), "2023-24": (2.7, 6038), "2024-25": (3.0, 5028), "2025-26": (3.0, 5600)},
    ("NAT1007", "standpunkt"): {"2020-21": (4.4, 35416), "2021-22": (4.3, 34879), "2022-23": (4.3, 34955), "2023-24": (4.3, 34968), "2024-25": (4.3, 35431), "2025-26": (4.3, 35585)},
    ("NAT1007", "eksamen_muntlig"): {"2020-21": None, "2021-22": (2.8, 6), "2022-23": (4.3, 588), "2023-24": (4.2, 584), "2024-25": (4.3, 580), "2025-26": (4.3, 681)},
    ("HIS1010", "standpunkt"): {"2020-21": None, "2021-22": "*", "2022-23": (4.5, 32127), "2023-24": (4.6, 31692), "2024-25": (4.6, 31663), "2025-26": (4.6, 31716)},
    ("HIS1010", "eksamen_muntlig"): {"2020-21": None, "2021-22": None, "2022-23": (4.5, 5886), "2023-24": (4.5, 5736), "2024-25": (4.6, 6084), "2025-26": (4.6, 5800)},
    ("ENG1008", "eksamen_muntlig"): {"2020-21": None, "2021-22": "*", "2022-23": (4.6, 494), "2023-24": (4.7, 437), "2024-25": (4.9, 431), "2025-26": (4.9, 492)},
    ("MAT1020", "eksamen_muntlig"): {"2020-21": None, "2021-22": (2.2, 20), "2022-23": (3.5, 87), "2023-24": (3.7, 143), "2024-25": (3.7, 148), "2025-26": (3.7, 228)},
    ("MAT1022", "eksamen_muntlig"): {"2020-21": None, "2021-22": "*", "2022-23": (4.1, 111), "2023-24": (4.3, 125), "2024-25": (4.2, 160), "2025-26": (4.5, 185)},
    ("MAT1024", "eksamen_muntlig"): {"2020-21": None, "2021-22": (3.9, 12), "2022-23": (3.7, 482), "2023-24": (3.8, 673), "2024-25": (3.7, 791), "2025-26": (3.8, 744)},
}
FASIT_KARAKTER_DEKNING = {  # (fagkode, type): {skoleår: (skoler med tall, skoler skjermet)}. År som ikke står: ingen
    ("NOR1267", "standpunkt"): {"2022-23": (321, 15), "2023-24": (314, 23), "2024-25": (320, 12), "2025-26": (316, 17)},
    ("NOR1267", "eksamen_skriftlig"): {"2022-23": (254, 72), "2023-24": (315, 21), "2024-25": (320, 12), "2025-26": (312, 22)},
    ("ENG1007", "standpunkt"): {"2020-21": (317, 22), "2021-22": (319, 21), "2022-23": (325, 16), "2023-24": (316, 24), "2024-25": (328, 11), "2025-26": (308, 24)},
    ("ENG1007", "eksamen_skriftlig"): {"2020-21": (0, 1), "2022-23": (192, 43), "2023-24": (168, 54), "2024-25": (171, 52), "2025-26": (163, 50)},
    ("MAT1019", "standpunkt"): {"2020-21": (312, 23), "2021-22": (314, 24), "2022-23": (312, 23), "2023-24": (309, 29), "2024-25": (310, 28), "2025-26": (304, 27)},
    ("MAT1019", "eksamen_skriftlig"): {"2020-21": (0, 1), "2021-22": (0, 8), "2022-23": (75, 55), "2023-24": (71, 59), "2024-25": (77, 61), "2025-26": (81, 57)},
    ("MAT1021", "standpunkt"): {"2020-21": (294, 39), "2021-22": (297, 40), "2022-23": (298, 41), "2023-24": (299, 40), "2024-25": (299, 38), "2025-26": (299, 29)},
    ("MAT1021", "eksamen_skriftlig"): {"2022-23": (92, 48), "2023-24": (83, 61), "2024-25": (73, 65), "2025-26": (95, 48)},
    ("MAT1023", "standpunkt"): {"2021-22": (308, 24), "2022-23": (304, 34), "2023-24": (309, 27), "2024-25": (312, 21), "2025-26": (301, 28)},
    ("MAT1023", "eksamen_skriftlig"): {"2022-23": (236, 58), "2023-24": (236, 44), "2024-25": (208, 63), "2025-26": (232, 55)},
    ("NAT1007", "standpunkt"): {"2020-21": (318, 22), "2021-22": (322, 25), "2022-23": (324, 19), "2023-24": (318, 25), "2024-25": (329, 12), "2025-26": (320, 14)},
    ("NAT1007", "eksamen_muntlig"): {"2021-22": (0, 6), "2022-23": (44, 53), "2023-24": (48, 51), "2024-25": (38, 56), "2025-26": (41, 60)},
    ("HIS1010", "standpunkt"): {"2021-22": (0, 1), "2022-23": (310, 16), "2023-24": (308, 22), "2024-25": (310, 16), "2025-26": (310, 12)},
    ("HIS1010", "eksamen_muntlig"): {"2022-23": (270, 30), "2023-24": (260, 39), "2024-25": (264, 35), "2025-26": (256, 38)},
    ("ENG1008", "eksamen_muntlig"): {"2021-22": (0, 1), "2022-23": (41, 29), "2023-24": (37, 25), "2024-25": (34, 26), "2025-26": (41, 24)},
    ("MAT1020", "eksamen_muntlig"): {"2021-22": (0, 8), "2022-23": (8, 9), "2023-24": (10, 18), "2024-25": (11, 14), "2025-26": (18, 25)},
    ("MAT1022", "eksamen_muntlig"): {"2021-22": (0, 2), "2022-23": (12, 7), "2023-24": (9, 14), "2024-25": (7, 23), "2025-26": (11, 23)},
    ("MAT1024", "eksamen_muntlig"): {"2021-22": (1, 0), "2022-23": (34, 35), "2023-24": (50, 39), "2024-25": (58, 46), "2025-26": (67, 39)},
}
FASIT_OVERGANG = {  # (år, trinn): (andel progresjon, elever, overganger, andel ikke progresjon, skoler med tall, skoler skjermet)
    ("2020", "vg1"): (88.8, 73893, 65605, 11.2, 403, 0),
    ("2021", "vg1"): (88.4, 74040, 65426, 11.6, 402, 0),
    ("2022", "vg1"): (87.9, 72832, 64031, 12.1, 409, 0),
    ("2023", "vg1"): (88.3, 74231, 65551, 11.7, 409, 0),
    ("2024", "vg1"): (87.7, 74711, 65545, 12.3, 410, 0),
    ("2025", "vg1"): (87.6, 77472, 67866, 12.4, 407, 0),
    ("2020", "vg2"): (86.5, 63443, 54870, 13.5, 397, 0),
    ("2021", "vg2"): (87.4, 65077, 56886, 12.6, 394, 0),
    ("2022", "vg2"): (87.6, 64303, 56356, 12.4, 396, 0),
    ("2023", "vg2"): (88.0, 62776, 55239, 12.0, 399, 0),
    ("2024", "vg2"): (88.5, 63773, 56429, 11.5, 396, 0),
    ("2025", "vg2"): (88.6, 63763, 56482, 11.4, 397, 0),
}
FASIT_SKOLER = {
    # orgnr: (elever alle/Vg1/Vg2/Vg3, {program: elever}, sluttet (andel, sluttet, elever),
    #         vitnemålsfravær (median dager, median timer, elever), ENG1007 standpunkt (snitt, elever),
    #         NOR1267 (snitt skriftlig eksamen, snitt standpunkt), overgang Vg1 og Vg2 2025 (andel, overganger, elever)).
    # Alt gjelder 2025-26 (overganger 2025). "*" = skjermet. None = verken tall eller skjerming det året
    # (skolen har ingen rad, eller cellen er tom).
    # Oslo katedralskole
    "874590932": ((611, 209, 193, 209), {"SFB": 611, "ST": 611}, (0.5, 3, 611), (4.0, 21.0, 567), (5.1, 200), (3.8, 4.5), (94.7, 195, 206), (97.4, 191, 196)),
    # Kongsbakken videregående skole
    "974546744": ((642, 209, 219, 214), {"SFB": 642, "ST": 494, "MD": 148}, (1.2, 8, 645), (3.0, 24.0, 605), (4.9, 200), (4.0, 4.5), (91.5, 205, 224), (97.1, 199, 205)),
    # Akademiet Vgs Bergen
    "986900055": ((168, 67, 41, 60), {"SFB": 168, "ST": 143, "PB": 25}, (1.8, 3, 168), (4.0, 25.0, 160), (4.8, 64), (3.7, 4.0), (87.2, 41, 47), (97.1, 33, 34)),
    # Kristen videregående skole Trøndelag
    "974149699": ((569, 191, 191, 187), {"SFB": 478, "YRK": 91, "ST": 384, "ID": 45, "PB": 49, "HS": 91}, (0.5, 3, 578), (3.0, 25.0, 557), (5.1, 143), (3.6, 4.7), (98.5, 193, 196), (93.9, 170, 181)),
    # Nord-Salten videregående skole
    "974621282": ((84, 41, 25, 18), {"SFB": 70, "YRK": 14, "ST": 36, "ID": 34, "HS": 3, "EL": 10, "SR": 1}, "*", "*", (4.0, 25), ("*", "*"), (75.7, 28, 37), (71.4, 15, 21)),
    # Nordkapp videregående skole
    "974622734": ((192, 94, 67, 31), {"SFB": 34, "YRK": 158, "ST": 34, "HS": 7, "TP": 35, "EL": 43, "RM": 9, "NA": 64}, (5.2, 11, 212), (3.0, 18.0, 178), (4.6, 13), (3.7, 3.9), (77.5, 79, 102), (74.4, 58, 78)),
    # Akademiet Kristiansand
    "982759846": ((170, 67, 60, 43), {"SFB": 170, "ST": 170}, "*", "*", (4.5, 64), ("*", 3.5), (96.8, 60, 62), (95.3, 41, 43)),
    # Oslo By steinerskole
    "981089065": ((448, 142, 155, 151), {"SFB": 448, "ST": 151, "MD": 100, "KD": 101, "ME": 96}, "*", (4.0, 51.0, 417), None, None, (94.2, 146, 155), (97.3, 146, 150)),
    # Godalen videregående skole
    "974624648": ((835, 455, 340, 40), {"SFB": 27, "YRK": 808, "PB": 27, "HS": 1, "TP": 270, "EL": 162, "BA": 153, "SR": 106, "FD": 75, "DT": 41}, (6.3, 58, 916), (2.0, 15.0, 678), None, ("*", 4.2), (73.4, 303, 413), (78.1, 267, 342)),
    # Meløy videregående skole
    "974621193": ((227, 97, 109, 21), {"SFB": 43, "YRK": 184, "ST": 43, "HS": 20, "TP": 60, "EL": 20, "NA": 84}, (6.6, 15, 229), (4.0, 13.0, 182), None, (3.2, 3.5), (81.6, 93, 114), (88.0, 95, 108)),
    # Stavanger katedralskole
    "974624400": ((551, 186, 179, 186), {"SFB": 551, "ST": 377, "MD": 174}, "*", (1.0, 25.0, 526), (4.6, 175), (4.0, 4.4), (93.9, 169, 180), (96.2, 177, 184)),
}


if __name__ == "__main__":
    sys.exit(main())
