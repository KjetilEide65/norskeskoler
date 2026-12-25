#!/usr/bin/env python3
"""Leser Elevundersøkelsen fra Udirs Eksport-API til mellomformatet, på indikatornivå.

    python3 -I bygg/les_eu.py

Inn:  raadata/eu/manifest.jsonl                      hvilke sider som er hentet, med størrelse og sha256
      raadata/eu/eksporter_*.json.gz                 tabellisten med kildens OppdatertDatoTid
      raadata/eu/<grunnskole|vgs>/<tabell>_<TidID>_<side>.csv.gz
      raadata/eu/<grunnskole|vgs>/sidedata_<tabell>_<TidID>.json.gz   radtall og sidetall fra API-et
Ut:   mellomlager/tall/eu_<gs|vgs>_<indikator|mobbing|deltakelse>.jsonl.gz
      mellomlager/avvist/eu_<...>.jsonl.gz           skoler og samlerader for utlandet
      mellomlager/katalog/eu.json                    grunnlaget for hver indikator
      mellomlager/rapport/eu.md                      dekning, avviste rader og kontroller
Fasiten i kontroll/fasit/eu.json skrives ikke herfra. Den er laget av kontrollørens målerapport.

FORMATET PÅ RÅFILENE (et annet enn statistikkbankfilene, så bygg/udircsv.py leser dem ikke)
UTF-16LE uten byterekkefølgemerke, semikolon mellom feltene, linjeskift LF, én hodelinje per
side, ingen anførselstegn, desimalkomma, mellomrom som tusenskille, «*» for skjermet og tomt
felt for manglende. De tre siste kolonnene (Sidenummer, RaderSide, RaderTotalt) gjelder siden.

TABELLENE
  148 og 152  indikatorer, grunnskole og videregående. SpoersmaalNivaa 1 er indikatoren,
              2 er enkeltspørsmålene. Bare indikatorene skrives ut. v = Score (snitt på skala
              1–5), sd = Standardavvik, n = AntallBesvart.
  150 og 154  mobbing. v = AndelMobbet i prosent for «Mobbing på skolen» samlet.
  151 og 243  deltakelse. v = AndelDeltatt i prosent. Tabellen har ingen antall.

HVA LINJENE BLIR
  ind      eu.<kort navn>, se INDIKATORER. Navn og id fra kilden står i katalogen.
  variant  trinnet: 5–10 i grunnskolen, vg1–vg3 i videregående. For videregående også
           vg1.SFB (studieforberedende) og vg1.YRK (yrkesfag). vg1 alene er alle program.
  enhet    organisasjonsnummer, K + kommunenummer, F + fylkesnummer eller I, med kodene kilden
           bruker det året. Gamle koder beholdes. I kommer bare fra rader med Nasjonaltkode I.
  utvalg   alle. Deltakelsestabellen deler i tillegg kommuner, fylker og landet på eierform:
           off (Eierformkode 3) og priv (4). Skolens egen eierformrad er lik raden for alle
           eierformer og skrives ikke.
  avvist   Rader med Nasjonaltkode U: skolene i utlandet (U-nummer, grunn utland_skole) og
           samleradene deres på lands-, fylkes- og kommunenivå (kode U, 25 og 2599, grunn
           utland_samlerad). En kode på skolenivå som ikke er ni siffer, og som ikke hører til
           utlandet, får grunn ukjent_kode. Navn og sted skrives aldri ut.

CELLENE
  «*» i verdi eller antall gir st skjermet, også når verdien er tom og bare antallet er «*».
  Tom verdi ellers gir st tom, også når antallet er 0. Et tall gir st tall, og standardavviket
  kan mangle. Alt annet stopper lesingen, også en verdi utenfor skalaen 1–5 eller en andel
  utenfor 0–100.
  En skjermet linje har aldri n, heller ikke om kilden skulle vise et antall ved siden av en
  skjermet verdi: antallet bak et skjermet tall vises aldri (docs/beslutninger.md punkt 5).

MOBBING OG ANTALL SVAR
  Kolonnen AntallBesvart i mobbetabellene er antall elever som oppgir mobbing, ikke antall
  svar. Den leses ikke inn i noe som skrives ut, verken linjer, rapport eller feilmeldinger.
  n for mobbing hentes fra indikatortabellen for samme enhet, trinn, program og skoleår:
  antall svar bak Trivsel når Trivsel har tall, ellers det største antallet blant de andre
  indikatorene som har tall, ellers null. n hentes bare når mobbetallet er et tall. Er
  mobbetallet skjermet eller tomt, er n null: et antall svar ved siden av «skjermet» ville
  sagt noe om hvor få elever det skjermede tallet gjelder (docs/beslutninger.md punkt 5).
  n er en tilnærmet nevner. Kilden oppgir ikke hvor mange som svarte på mobbespørsmålene.

LIKE LINJER
  Samme nøkkel kan stå på to linjer. Er verdiene like, slås linjene sammen og telles. Er de
  ulike, stopper lesingen. Kontrollen gjelder alle rader, også enkeltspørsmålene.

LESEREN STOPPER, OG SKRIVER INGENTING, NÅR
  - en side i manifestet mangler, har feil størrelse eller feil sha256, eller mappen har en
    CSV-side manifestet ikke kjenner
  - hodelinjen, antall felt, skoleår, sidenummer eller radtall ikke er som ventet
  - en rad har en ukjent indikator, et ukjent trinn, program, nivå eller eierform
  - en celle har en form som ikke er tall, «*» eller tom
  - samme nøkkel har to ulike verdier
  - en skole i deltakelsestabellen ikke har nøyaktig én rad for egen eierform, lik raden for alle
  - en kontroll mot kontrollørens tellinger (KONTROLLORENS_TELLINGER nederst) ikke stemmer
Alle linjer kontrolleres mot mellomformatet før den første filen skrives.
Kjøringen er deterministisk: lik inndata gir like byte i alle filene.

    python3 -I bygg/les_eu.py --uten-tellinger     når rådataene er hentet på nytt og ikke målt ennå
    python3 -I bygg/les_eu.py --raadata <mappe> --mellomlager <mappe>      prøvekjøring
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
import sys
import time
import zlib
from collections import Counter
from operator import itemgetter
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bygg import mellom, udircsv  # noqa: E402

ROT = Path(__file__).resolve().parent.parent
RAAMAPPE = ROT / "raadata" / "eu"
NAVN = "eu"            # katalog/eu.json, rapport/eu.md og fasit/eu.json
KILDE = "eu"           # feltet kilde i linjene

UTLAND_SKOLE = "utland_skole"
UTLAND_SAMLERAD = "utland_samlerad"
UKJENT_KODE = udircsv.UKJENT_KODE
ALLE_SPORSMAAL = "Alle spørsmål"
TRIVSEL = "eu.trivsel"
MOBBING = "eu.mobbing"
DELTAKELSE = "eu.deltakelse"


class EuFeil(Exception):
    """Rådataene er ikke slik leseren krever. Lesingen stopper, og ingenting skrives."""


class Formatfeil(EuFeil):
    """En fil, en side eller en rad har en form leseren ikke kjenner."""


class Konflikt(EuFeil):
    """Samme nøkkel står på to linjer med ulike verdier."""


# ---------------------------------------------------------------- tabeller og kolonner

class Tabell(NamedTuple):
    nr: int
    mappe: str        # undermappen i raadata/eu
    nivaa: str        # gs eller vgs
    gruppe: str       # indikator, mobbing eller deltakelse
    skolenivaa: str   # EnhetNivaa for skoler: 4 i grunnskolen, 3 i videregående

    @property
    def navn(self):
        return f"{NAVN}_{self.nivaa}_{self.gruppe}"

    @property
    def vgs(self):
        return self.nivaa == "vgs"


TABELLER = {
    148: Tabell(148, "grunnskole", "gs", "indikator", "4"),
    150: Tabell(150, "grunnskole", "gs", "mobbing", "4"),
    151: Tabell(151, "grunnskole", "gs", "deltakelse", "4"),
    152: Tabell(152, "vgs", "vgs", "indikator", "3"),
    154: Tabell(154, "vgs", "vgs", "mobbing", "3"),
    243: Tabell(243, "vgs", "vgs", "deltakelse", "3"),
}
# Indikatortabellen leses før mobbetabellen på samme nivå, fordi mobbing henter antall svar derfra.
REKKEFOLGE = (148, 150, 151, 152, 154, 243)
NIVAANAVN = {"gs": "grunnskole", "vgs": "videregående"}

_ENHET_GS = ("EnhetNivaa", "Nasjonaltkode", "Nasjonalt", "Fylkekode", "Fylke", "Kommunekode", "Kommune",
             "Organisasjonsnummer")
_ENHET_VGS = ("EnhetNivaa", "Nasjonaltkode", "Nasjonalt", "Fylkekode", "Fylke", "Organisasjonsnummer", "EnhetNavn")
_PROGRAM = ("ProgramomraadeNivaa", "UtdanningstypeKode", "UtdanningstypeNavn", "Utdanningsprogramkode",
            "UtdanningsprogramNavn")
_TRINN = ("TrinnNivaa", "TrinnKode", "Trinnnavn")
_EIER = ("EierformNivaa", "Eierformkode", "EierformNavn")
_KJONN = ("KjoennNivaa", "KjoennKode", "Kjoenn")
_SVAR = tuple(f"AndelSvaralternativ{i}" for i in range(1, 6)) + tuple(f"AntallBesvartSvaralternativ{i}" for i in range(1, 6))
_SIDE = ("Sidenummer", "RaderSide", "RaderTotalt")

# Hodelinjen i hver tabell, nøyaktig som i kilden. En side med en annen hodelinje stopper lesingen.
HODER = {
    148: ("SpoersmaalNivaa", "Spoersmaalgruppekode", "Indikator", "Spoersmaalkode", "Spørsmål", "Skoleaarnavn")
         + _ENHET_GS + ("EnhetNavn",) + _TRINN + _EIER + _KJONN + ("Score", "Standardavvik", "AntallBesvart") + _SVAR + _SIDE,
    150: ("SpoersmaalNivaa", "Spoersmaalgruppekode", "Spoersmaalgruppe", "Spoersmaalkode", "Spoersmaalnavn", "Skoleaarnavn")
         + _ENHET_GS + ("Skole",) + _TRINN + _EIER + _KJONN + ("AndelMobbet", "AntallBesvart") + _SIDE,
    151: _ENHET_GS + ("EnhetNavn", "Skoleaarnavn") + _TRINN + _EIER + ("AndelDeltatt",) + _SIDE,
    152: ("SpoersmaalNivaa", "Spoersmaalgruppekode", "Indikator", "Spoersmaalkode", "Spoersmaalnavn", "Skoleaarnavn")
         + _ENHET_VGS + _PROGRAM + _TRINN + _KJONN + _EIER + ("Score", "Standardavvik", "AntallBesvart") + _SVAR + _SIDE,
    154: ("SpoersmaalNivaa", "Spoersmaalgruppekode", "Indikator", "Spoersmaalkode", "Spoersmaalnavn", "Skoleaarnavn")
         + _ENHET_VGS + _PROGRAM + _TRINN + _EIER + _KJONN + ("AndelMobbet", "AntallBesvart") + _SIDE,
    243: _ENHET_VGS + ("Skoleaarnavn",) + _TRINN + _EIER + ("AndelDeltatt",) + _SIDE,
}

# Kildens indikator-id -> (ind i mellomformatet, navnet kilden bruker). Navnet kontrolleres mot
# hver rad, så en indikator som bytter navn i kilden, stopper lesingen.
INDIKATORER = {
    "EUIndeks_1378": ("eu.faglig_utfordring", "Faglig utfordring"),
    "EUIndeks_1379": (TRIVSEL, "Trivsel"),
    "EUIndeks_1380": ("eu.stotte_laerer", "Støtte fra lærer"),
    "EUIndeks_1381": ("eu.stotte_hjemmefra", "Støtte hjemmefra"),
    "EUIndeks_1382": ("eu.vurdering_for_laering", "Vurdering for læring"),
    "EUIndeks_1383": ("eu.laeringskultur", "Læringskultur"),
    "EUIndeks_1384": ("eu.mestring", "Mestring"),
    "EUIndeks_1385": ("eu.motivasjon", "Motivasjon"),
    "EUIndeks_1386": ("eu.elevdemokrati", "Elevdemokrati og medvirkning"),
    "EUIndeks_1387": ("eu.felles_regler", "Felles regler"),
    "EUIndeks_1388": ("eu.veiledning_ungdomsskolen", "Utdanning og yrkesveiledning (ungdomsskolen)"),
    "EUIndeks_1389": ("eu.veiledning_vgs", "Utdanning og yrkesveiledning (videregående)"),
    "EUIndeks_1398": (MOBBING, "Mobbing på skolen"),
}
MOBBEKODE = "EUIndeks_1398"
PROGRAMMER = {"Alle": "", "SFB": ".SFB", "YRK": ".YRK"}
EIERFORMER = {"-10": "alle", "3": "off", "4": "priv"}
VARIANTER = ("5", "6", "7", "8", "9", "10") + tuple(f"vg{t}{p}" for t in "123" for p in PROGRAMMER.values())

_ORGNR = re.compile(r"\d{9}")
_FYLKE = re.compile(r"\d{2}")
_KOMMUNE = re.compile(r"\d{4}")
_SIDENAVN = re.compile(r"(\d+)_(\d{4})(\d{2})_(\d{3})\.csv\.gz")


# ---------------------------------------------------------------- tolking av enkeltfelt

def tolk_enhet(tabell, nivaa, nasjonalt, kode, fylke, kommune=None):
    """Gir (enhet, grunn) for raden. grunn er None for en gyldig enhet i Norge.

    Rader med Nasjonaltkode U hører til de norske skolene i utlandet og blir avvist: skolene
    med grunn utland_skole og samleradene med grunn utland_samlerad. enhet er da kildens kode.
    """
    if nasjonalt not in ("I", "U"):
        raise Formatfeil(f"ukjent Nasjonaltkode {nasjonalt!r} (kode {kode!r})")
    if kode == "" or kode != kode.strip():
        raise Formatfeil(f"Organisasjonsnummer er tomt eller har mellomrom i endene: {kode!r}")
    utland = nasjonalt == "U"
    if nivaa == tabell.skolenivaa:
        if utland:
            return kode, UTLAND_SKOLE
        return (kode, None) if _ORGNR.fullmatch(kode) else (kode, UKJENT_KODE)
    if nivaa == "1":
        if kode != nasjonalt:
            raise Formatfeil(f"raden på landsnivå har koden {kode!r}, men Nasjonaltkode er {nasjonalt!r}")
        return ("U", UTLAND_SAMLERAD) if utland else ("I", None)
    if nivaa == "2":
        if not _FYLKE.fullmatch(kode) or kode != fylke:
            raise Formatfeil(f"fylkesraden har koden {kode!r} og Fylkekode {fylke!r}, ventet to like siffer")
        return (kode, UTLAND_SAMLERAD) if utland else ("F" + kode, None)
    if nivaa == "3":
        if not _KOMMUNE.fullmatch(kode) or kode != kommune:
            raise Formatfeil(f"kommuneraden har koden {kode!r} og Kommunekode {kommune!r}, ventet fire like siffer")
        return (kode, UTLAND_SAMLERAD) if utland else ("K" + kode, None)
    raise Formatfeil(f"ukjent EnhetNivaa {nivaa!r} (kode {kode!r})")


def tolk_variant(tabell, trinn, program=None):
    """Trinnet som variant: 5–10 i grunnskolen, vg1–vg3 (med .SFB eller .YRK) i videregående."""
    if not tabell.vgs:
        if trinn not in ("5", "6", "7", "8", "9", "10"):
            raise Formatfeil(f"ukjent TrinnKode {trinn!r} i grunnskolen")
        return trinn
    if trinn not in ("1", "2", "3"):
        raise Formatfeil(f"ukjent TrinnKode {trinn!r} i videregående")
    if program is None:
        return "vg" + trinn
    if program not in PROGRAMMER:
        raise Formatfeil(f"ukjent UtdanningstypeKode {program!r}")
    return "vg" + trinn + PROGRAMMER[program]


def tolk_indikatorcelle(score, standardavvik, antall):
    """Gir (v, st, n, nst, sd) for én rad i indikatortabellen.

    «*» i verdi eller antall gir st skjermet, også når verdien er tom og bare antallet er «*».
    Tom verdi ellers gir st tom, også når antallet er 0. Et tall gir st tall, og
    standardavviket kan mangle. Antallet følger med slik kilden har det, unntatt på en
    skjermet linje: der er n alltid null, også når kilden viser et antall ved siden av en
    skjermet verdi. En celle som ikke er tall, «*» eller tom, en verdi utenfor skalaen 1–5 og
    et standardavvik uten verdi gir Cellefeil, som stopper lesingen.
    """
    s, d, a = udircsv.tolk_celle(score), udircsv.tolk_celle(standardavvik), udircsv.tolk_celle(antall)
    n = None
    if a.status == udircsv.TALL:
        if not isinstance(a.verdi, int) or a.verdi < 0:
            raise udircsv.Cellefeil(f"antallet {antall!r} er ikke et heltall fra 0 og opp")
        n = a.verdi
    if s.status != udircsv.TALL and d.status == udircsv.TALL:
        raise udircsv.Cellefeil("raden har standardavvik, men ingen verdi")
    if s.status == udircsv.SKJERMET or a.status == udircsv.SKJERMET:
        # Antallet bak et skjermet tall skrives aldri, heller ikke når kilden viser det.
        return None, "skjermet", None, ("skjermet" if a.status == udircsv.SKJERMET else None), None
    if s.status == udircsv.TOM:
        if d.status != udircsv.TOM:
            raise udircsv.Cellefeil("verdien er tom, men standardavviket er skjermet")
        return None, "tom", n, None, None
    if d.status == udircsv.SKJERMET:
        raise udircsv.Cellefeil("standardavviket er skjermet mens verdien vises")
    if not 1 <= s.verdi <= 5:
        raise udircsv.Cellefeil(f"verdien {score!r} ligger utenfor skalaen 1–5")
    if d.verdi is not None and d.verdi < 0:
        raise udircsv.Cellefeil(f"standardavviket {standardavvik!r} er negativt")
    return s.verdi, "tall", n, None, d.verdi


def tolk_andel(raa):
    """Gir (v, st) for en andel i prosent: tall, skjermet («*») eller tom."""
    celle = udircsv.tolk_celle(raa)
    if celle.status == udircsv.TALL:
        if not 0 <= celle.verdi <= 100:
            raise udircsv.Cellefeil(f"andelen {raa!r} ligger utenfor 0–100 prosent")
        return celle.verdi, "tall"
    return None, celle.status


def _monster(raa):
    """Hvilken form en celle har, til tellingen av cellemønstre: tall, 0, * eller tom."""
    return "tom" if raa == "" else "*" if raa == "*" else "0" if raa == "0" else "tall"


class Svar:
    """Antall svar i indikatortabellen for én enhet, ett trinn, ett program og ett skoleår."""
    __slots__ = ("trivsel", "trivsel_fil", "andre", "andre_fil", "skjermet")

    def __init__(self):
        self.trivsel = None       # antall svar bak Trivsel, når Trivsel har tall
        self.trivsel_fil = None
        self.andre = None         # største antall svar blant de andre indikatorene med tall
        self.andre_fil = None
        self.skjermet = False     # minst ett antall er «*»

    def legg_til(self, ind, st, n, nst, fil):
        if nst == "skjermet":
            self.skjermet = True
        if st != "tall" or n is None:
            return
        if ind == TRIVSEL:
            self.trivsel, self.trivsel_fil = n, fil
        elif self.andre is None or n > self.andre:
            self.andre, self.andre_fil = n, fil


def antall_for_mobbing(svar, st="tall"):
    """Gir (n, nst, hvor, fil) for en mobbelinje ut fra indikatortabellens antall svar.

    svar er Svar for samme enhet, trinn, program og skoleår, eller None når indikatortabellen
    ikke har noen rad. st er mobbelinjens egen tilstand. hvor sier hvor antallet kom fra:
    trivsel, andre, ingen, ingen_rad eller ikke_hentet.

    n hentes bare når mobbetallet er et tall. Er mobbetallet skjermet eller tomt, er n null
    selv om indikatortabellen har et antall (hvor er da ikke_hentet): antallet bak et skjermet
    tall skal aldri vises, og et antall svar ved siden av «skjermet» ville sagt noe om hvor få
    elever tallet gjelder. nst er skjermet når ingen indikator har et antall og minst ett av
    antallene er «*» i kilden. Mobbetabellens egen antallskolonne brukes aldri.
    """
    if svar is None:
        return None, None, "ingen_rad", None
    if svar.trivsel is None and svar.andre is None:
        return None, ("skjermet" if svar.skjermet else None), "ingen", None
    if st != "tall":
        return None, None, "ikke_hentet", None
    if svar.trivsel is not None:
        return svar.trivsel, None, "trivsel", svar.trivsel_fil
    return svar.andre, None, "andre", svar.andre_fil


# ---------------------------------------------------------------- råfilene

class Side(NamedTuple):
    sti: Path
    fil: str          # filnavnet uten .gz, slik det står i linjenes felt fil
    tabell: Tabell
    tid: str          # TidID, f.eks. 202612
    aar: str          # skoleåret, f.eks. 2026-27
    nr: int
    byte: int         # størrelsen utpakket, etter manifestet
    sha256: str       # sjekksummen av det utpakkede innholdet, etter manifestet


class Poster(NamedTuple):
    """Én linje før den skrives. grunn er None for linjer til tall/ og satt for avvist/."""
    enhet: str
    grunn: object
    ind: str
    variant: str
    aar: str
    utvalg: str
    v: object
    st: str
    n: object
    nst: object
    sd: object
    fil: str
    tomverdi: bool    # verdicellen i kilden var tom (brukes bare i kontrollene, skrives ikke)


def _json_gz(sti):
    try:
        with gzip.open(sti, "rt", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, EOFError, zlib.error, ValueError) as feil:
        raise Formatfeil(f"{sti.name}: kan ikke leses som gzip-pakket JSON ({feil})") from None


def les_manifest(raamappe):
    """Leser manifest.jsonl. Gir {sti under råmappen: post}."""
    raamappe = Path(raamappe)
    sti = raamappe / "manifest.jsonl"
    if not sti.exists():
        raise Formatfeil(f"finner ikke manifestet {sti}")
    poster = {}
    with open(sti, encoding="utf-8") as f:
        for nr, tekst in enumerate(f, start=1):
            if not tekst.strip():
                continue
            try:
                post = json.loads(tekst)
                deler = post["fil"].split("/")
                post["byte"], post["sha256"]
            except (ValueError, KeyError, TypeError, AttributeError) as feil:
                raise Formatfeil(f"manifest.jsonl linje {nr}: kan ikke leses ({feil})") from None
            if deler[0] != raamappe.name or len(deler) < 2:
                raise Formatfeil(f"manifest.jsonl linje {nr}: filen {post['fil']!r} ligger ikke under {raamappe.name}/")
            rel = "/".join(deler[1:])
            if rel in poster:
                raise Formatfeil(f"manifest.jsonl: filen {rel} står to ganger")
            poster[rel] = post
    return poster


def finn_sider(raamappe, manifest):
    """Gir {(tabellnummer, skoleår): [Side, ...]} etter manifestet, kontrollert mot mappen.

    Stopper når en side i manifestet mangler på disk, når mappen har en CSV-side manifestet
    ikke kjenner, når en tabell er ukjent eller ligger i feil mappe, og når sidene for en
    tabell og et år ikke er nummerert 1, 2, 3 og så videre uten hull.
    """
    raamappe = Path(raamappe)
    sider = {}
    for rel, post in manifest.items():
        if not rel.endswith(".csv.gz"):
            continue
        mappe, _, filnavn = rel.rpartition("/")
        treff = _SIDENAVN.fullmatch(filnavn)
        if treff is None:
            raise Formatfeil(f"manifestet har CSV-filen {rel}, som ikke heter <tabell>_<TidID>_<side>.csv.gz")
        tabell = TABELLER.get(int(treff[1]))
        if tabell is None:
            raise Formatfeil(f"manifestet har en side for tabell {treff[1]}, som leseren ikke kjenner ({rel})")
        if mappe != tabell.mappe:
            raise Formatfeil(f"{rel}: tabell {tabell.nr} skal ligge i {tabell.mappe}/")
        if treff[3] != "12":
            raise Formatfeil(f"{rel}: TidID {treff[2]}{treff[3]} er ikke et skoleår (ventet måned 12)")
        aar = f"{treff[2]}-{(int(treff[2]) + 1) % 100:02d}"
        sti = raamappe / rel
        if not sti.exists():
            raise Formatfeil(f"siden {rel} står i manifestet, men finnes ikke")
        sider.setdefault((tabell.nr, aar), []).append(
            Side(sti, filnavn[:-3], tabell, treff[2] + treff[3], aar, int(treff[4]), post["byte"], post["sha256"]))
    for mappe in sorted({t.mappe for t in TABELLER.values()}):
        for sti in sorted((raamappe / mappe).glob("*.csv.gz")):
            if f"{mappe}/{sti.name}" not in manifest:
                raise Formatfeil(f"{mappe}/{sti.name} ligger i råmappen, men står ikke i manifestet")
    for (nr, aar), liste in sider.items():
        liste.sort(key=lambda s: s.nr)
        if [s.nr for s in liste] != list(range(1, len(liste) + 1)):
            raise Formatfeil(f"tabell {nr}, {aar}: sidene er ikke nummerert fra 1 uten hull: {[s.nr for s in liste]}")
    return sider


def les_sidedata(raamappe, manifest, tabell, tid):
    """Radtallet og sidetallet API-et selv oppga for tabellen og året: (Antall, CSVSider)."""
    rel = f"{tabell.mappe}/sidedata_{tabell.nr}_{tid}.json.gz"
    if rel not in manifest:
        raise Formatfeil(f"manifestet mangler {rel} (API-ets radtall for tabell {tabell.nr})")
    data = _json_gz(Path(raamappe) / rel)
    try:
        return int(data[0]["Antall"]), int(data[0]["CSVSider"])
    except (KeyError, IndexError, TypeError, ValueError):
        raise Formatfeil(f"{rel}: finner ikke Antall og CSVSider") from None


def les_kildeversjon(raamappe, manifest):
    """Kildens OppdatertDatoTid per tabell, fra tabellisten(e) som ble lagret under hentingen.

    Alle øyeblikksbildene må oppgi samme tidspunkt. Ellers er kilden oppdatert mens sidene
    ble hentet, og da kan ikke sidene brukes sammen.
    """
    versjon = {}
    filer = sorted(rel for rel in manifest if re.fullmatch(r"eksporter_[^/]*\.json\.gz", rel))
    if not filer:
        raise Formatfeil("manifestet har ingen tabelliste (eksporter_*.json.gz) med OppdatertDatoTid")
    for rel in filer:
        for post in _json_gz(Path(raamappe) / rel):
            nr, oppdatert = post.get("EksportID"), post.get("OppdatertDatoTid")
            if nr not in TABELLER:
                continue
            if not isinstance(oppdatert, str) or not re.match(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", oppdatert):
                raise Formatfeil(f"{rel}: tabell {nr} har ikke en lesbar OppdatertDatoTid")
            if versjon.setdefault(nr, oppdatert) != oppdatert:
                raise Formatfeil(f"tabell {nr} har to ulike OppdatertDatoTid i tabellistene ({versjon[nr]} og "
                                 f"{oppdatert}). Kilden er oppdatert mens sidene ble hentet")
    return {nr: tekst[:19] for nr, tekst in versjon.items()}


def les_side(side):
    """Pakker ut og kontrollerer én side. Gir linjene uten hodelinjen."""
    try:
        data = gzip.decompress(side.sti.read_bytes())
    except (OSError, EOFError, zlib.error) as feil:
        raise Formatfeil(f"{side.fil}: kan ikke pakkes ut ({feil})") from None
    if len(data) != side.byte:
        raise Formatfeil(f"{side.fil}: {len(data)} byte utpakket, manifestet sier {side.byte}")
    if hashlib.sha256(data).hexdigest() != side.sha256:
        raise Formatfeil(f"{side.fil}: sha256 stemmer ikke med manifestet")
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        raise Formatfeil(f"{side.fil}: begynner med byterekkefølgemerke, ventet UTF-16LE uten")
    try:
        tekst = data.decode("utf-16-le")
    except UnicodeDecodeError as feil:
        raise Formatfeil(f"{side.fil}: er ikke UTF-16LE ({feil})") from None
    for tegn, hva in (("\r", "vognretur (ventet linjeskift LF alene)"), ('"', "anførselstegn")):
        if tegn in tekst:
            raise Formatfeil(f"{side.fil}: inneholder {hva}")
    linjer = tekst.split("\n")
    if linjer.pop() != "":
        raise Formatfeil(f"{side.fil}: siste linje mangler linjeskift")
    if not linjer or tuple(linjer[0].split(";")) != HODER[side.tabell.nr]:
        raise Formatfeil(f"{side.fil}: hodelinjen er ikke den ventede for tabell {side.tabell.nr}")
    del linjer[0]
    return linjer


# ---------------------------------------------------------------- lesing av tabellene

class Lest:
    """Alt leseren har hentet ut av rådataene, før noe er skrevet."""

    def __init__(self):
        self.poster = {t.navn: [] for t in TABELLER.values()}   # mellomfil -> [Poster]
        self.kildeversjon = {}          # tabellnummer -> OppdatertDatoTid (til sekundet)
        self.sider = Counter()          # tabellnummer -> antall sider
        self.rader = Counter()          # (tabellnummer, skoleår) -> datarader i kilden
        self.like = Counter()           # (tabellnummer, skoleår, radtype) -> like linjer som er slått sammen
        self.monster = Counter()        # (nivå, enhetstype, verdi, standardavvik, antall) -> indikatorrader
        self.sporsmaal = {}             # indikator-id -> {spørsmålskode: spørsmålstekst}
        self.kildekode = {}             # ind -> kildens indikator-id
        self.navn = {}                  # ind -> navnet kilden bruker
        self.tabeller_for = {}          # ind -> tabellnumrene indikatoren har linjer fra
        self.filer_for = {}             # ind -> råfilene linjene (og antall svar for mobbing) kommer fra
        self.mobbing_n = Counter()      # (nivå, enhetstype, st, hvor antallet kom fra) -> mobbelinjer
        self.egen_eierform = Counter()  # (nivå, utfall) -> skolerader med egen eierform i deltakelsestabellen
        self.verdi_tross_skjermet_antall = 0   # indikatorrader med tall i verdien og «*» i antallet
        self.skjermet_med_synlig_antall = 0    # indikatorrader med «*» i verdien og et tall i antallet

    def tall(self, navn):
        return (p for p in self.poster[navn] if p.grunn is None)

    def avvist(self, navn):
        return (p for p in self.poster[navn] if p.grunn is not None)


def _enhetstype(enhet, grunn):
    if grunn is not None:
        return grunn
    return {"I": "land", "F": "fylke", "K": "kommune"}.get(enhet[0], "skole")


def _hent(hode, *navn):
    """itemgetter for kolonnene med disse navnene. Gir alltid en tuple."""
    indekser = [hode.index(n) for n in navn]
    if len(indekser) == 1:
        i = indekser[0]
        return lambda f: (f[i],)
    return itemgetter(*indekser)


def _les_sider(sider, bredde, hent_nokkel, hent_verdi, ventet_for, lest, radtype):
    """Felles løkke: gir (side, linjenummer, felt) for hver rad som ikke er lik en tidligere rad.

    Kontrollerer antall felt, skoleår, sidenummer og like linjer. To rader med samme nøkkel
    og like verdier slås sammen (den siste hoppes over og telles). Ulike verdier stopper.
    """
    sett = {}
    totalt = None
    antall = 0
    for side in sider:
        ventet = ventet_for(side)
        i_total = bredde - 1
        for nr, tekst in enumerate(les_side(side), start=2):
            f = tekst.split(";")
            if len(f) != bredde:
                raise Formatfeil(f"{side.fil} linje {nr}: {len(f)} felt, ventet {bredde}")
            antall += 1
            if totalt is None:
                totalt = f[i_total]
            if f[i_total] != totalt:
                raise Formatfeil(f"{side.fil} linje {nr}: RaderTotalt er {f[i_total]!r}, tidligere rader sier {totalt!r}")
            nokkel = "\x1f".join(hent_nokkel(f))
            verdi = "\x1f".join(hent_verdi(f))
            forrige = sett.get(nokkel)
            if forrige is None:
                sett[nokkel] = verdi
            else:
                if forrige != verdi:
                    # Verdiene skrives ikke ut: i mobbetabellen er den ene et antall elever.
                    raise Konflikt(f"{side.fil} linje {nr}: nøkkelen {nokkel.split(chr(31))} (tabell {side.tabell.nr}, "
                                   f"{side.aar}) står tidligere med andre verdier. Lesingen stopper")
                lest.like[(side.tabell.nr, side.aar, radtype(f))] += 1
                continue
            yield side, nr, f, ventet
    if sider:
        side = sider[0]
        lest.rader[(side.tabell.nr, side.aar)] = antall
        if totalt is not None and totalt != str(antall):
            raise Formatfeil(f"tabell {side.tabell.nr}, {side.aar}: {antall} rader lest, men RaderTotalt i filene er {totalt}")


def _les_sporretabell(tabell, sider, lest, svar):
    """Leser indikatortabellen (148, 152) eller mobbetabellen (150, 154) for ett skoleår."""
    hode = HODER[tabell.nr]
    ix = hode.index
    mobbing = tabell.gruppe == "mobbing"
    nokkelkol = ["SpoersmaalNivaa", "Spoersmaalgruppekode", "Spoersmaalkode", "EnhetNivaa", "Nasjonaltkode",
                 "Organisasjonsnummer", "TrinnKode"]
    if tabell.vgs:
        nokkelkol += ["UtdanningstypeKode", "Utdanningsprogramkode"]
    nokkelkol += ["Eierformkode", "KjoennKode"]
    verdikol = ["AndelMobbet", "AntallBesvart"] if mobbing else ["Score", "Standardavvik", "AntallBesvart"] + list(_SVAR)
    hent_nokkel, hent_verdi = _hent(hode, *nokkelkol), _hent(hode, *verdikol)
    hent_fast = _hent(hode, "Skoleaarnavn", "Sidenummer", "Eierformkode", "KjoennKode")
    i_gruppe, i_spkode = ix("Spoersmaalgruppekode"), ix("Spoersmaalkode")
    i_navn = ix("Spoersmaalgruppe") if "Spoersmaalgruppe" in hode else ix("Indikator")
    i_tekst = ix("Spørsmål") if "Spørsmål" in hode else ix("Spoersmaalnavn")
    i_nivaa, i_nasj, i_org, i_fylke = ix("EnhetNivaa"), ix("Nasjonaltkode"), ix("Organisasjonsnummer"), ix("Fylkekode")
    i_kommune = ix("Kommunekode") if "Kommunekode" in hode else None
    i_trinn = ix("TrinnKode")
    i_type, i_prog = (ix("UtdanningstypeKode"), ix("Utdanningsprogramkode")) if tabell.vgs else (None, None)
    i_andel = ix("AndelMobbet") if mobbing else None
    i_score, i_sd, i_n = (None, None, None) if mobbing else (ix("Score"), ix("Standardavvik"), ix("AntallBesvart"))
    enheter, varianter = {}, {}
    ut = lest.poster[tabell.navn]
    filer_mobbing = lest.filer_for.setdefault(MOBBING, set())

    def ventet_for(side):
        return (side.aar, str(side.nr), "-10", "A")

    def radtype(f):
        return "indikatornivå" if f[0] == "1" else "enkeltspørsmål"

    for side, nr, f, ventet in _les_sider(sider, len(hode), hent_nokkel, hent_verdi, ventet_for, lest, radtype):
        if hent_fast(f) != ventet:
            raise Formatfeil(f"{side.fil} linje {nr}: skoleår, sidenummer, eierform og kjønn er {hent_fast(f)}, ventet {ventet}")
        kode = f[i_gruppe]
        if kode not in INDIKATORER or (kode == MOBBEKODE) != mobbing:
            raise Formatfeil(f"{side.fil} linje {nr}: ukjent indikator {kode!r} i tabell {tabell.nr}")
        ind, navn = INDIKATORER[kode]
        if tabell.vgs and (f[i_type] not in PROGRAMMER or f[i_prog] != "Alle"):
            raise Formatfeil(f"{side.fil} linje {nr}: UtdanningstypeKode {f[i_type]!r} og Utdanningsprogramkode "
                             f"{f[i_prog]!r} er ikke som ventet (Alle, SFB eller YRK, og Alle)")
        if f[0] == "2":
            lest.sporsmaal.setdefault(kode, {}).setdefault(f[i_spkode], f[i_tekst])
            continue
        try:
            if f[0] != "1":
                raise Formatfeil(f"ukjent SpoersmaalNivaa {f[0]!r}")
            if f[i_spkode] != kode or f[i_tekst] != ALLE_SPORSMAAL:
                raise Formatfeil(f"raden for {kode} er ikke indikatoren samlet (spørsmål {f[i_spkode]!r})")
            if f[i_navn] != navn:
                raise Formatfeil(f"{kode} heter {f[i_navn]!r} i kilden, ventet {navn!r}")
            ek = (f[i_nivaa], f[i_nasj], f[i_org], f[i_fylke], f[i_kommune] if i_kommune is not None else None)
            par = enheter.get(ek)
            if par is None:
                par = enheter[ek] = tolk_enhet(tabell, *ek)
            enhet, grunn = par
            vk = (f[i_trinn], f[i_type]) if tabell.vgs else (f[i_trinn],)
            variant = varianter.get(vk)
            if variant is None:
                variant = varianter[vk] = tolk_variant(tabell, *vk)
            type_ = _enhetstype(enhet, grunn)
            if mobbing:
                v, st = tolk_andel(f[i_andel])
                n, nst, hvor, n_fil = antall_for_mobbing(svar.get((grunn, enhet, variant, side.aar)), st)
                sd = None
                lest.mobbing_n[(tabell.nivaa, type_, variant, side.aar, st, hvor)] += 1
                if n_fil is not None:
                    filer_mobbing.add(n_fil)
            else:
                v, st, n, nst, sd = tolk_indikatorcelle(f[i_score], f[i_sd], f[i_n])
                lest.monster[(tabell.nivaa, type_, _monster(f[i_score]), _monster(f[i_sd]), _monster(f[i_n]))] += 1
                if st == "skjermet" and f[i_score] not in ("", "*"):
                    lest.verdi_tross_skjermet_antall += 1
                if st == "skjermet" and f[i_n] not in ("", "*"):
                    lest.skjermet_med_synlig_antall += 1
                s = svar.get((grunn, enhet, variant, side.aar))
                if s is None:
                    s = svar[(grunn, enhet, variant, side.aar)] = Svar()
                s.legg_til(ind, st, n, nst, side.fil)
        except (Formatfeil, udircsv.Cellefeil) as feil:
            if str(feil).startswith(side.fil):
                raise
            raise Formatfeil(f"{side.fil} linje {nr}: {feil}") from None
        ut.append(Poster(enhet, grunn, ind, variant, side.aar, "alle", v, st, n, nst, sd, side.fil,
                         f[i_andel if mobbing else i_score] == ""))
        if ind not in lest.navn:
            lest.navn[ind], lest.kildekode[ind] = navn, kode
        lest.tabeller_for.setdefault(ind, set()).add(tabell.nr)
        lest.filer_for.setdefault(ind, set()).add(side.fil)


def _les_deltakelse(tabell, sider, lest):
    """Leser deltakelsestabellen (151, 243) for ett skoleår."""
    hode = HODER[tabell.nr]
    ix = hode.index
    hent_nokkel = _hent(hode, "EnhetNivaa", "Nasjonaltkode", "Organisasjonsnummer", "TrinnKode", "Eierformkode")
    hent_verdi = _hent(hode, "AndelDeltatt")
    hent_fast = _hent(hode, "Skoleaarnavn", "Sidenummer")
    i_nivaa, i_nasj, i_org, i_fylke = ix("EnhetNivaa"), ix("Nasjonaltkode"), ix("Organisasjonsnummer"), ix("Fylkekode")
    i_kommune = ix("Kommunekode") if "Kommunekode" in hode else None
    i_trinn, i_eier, i_andel = ix("TrinnKode"), ix("Eierformkode"), ix("AndelDeltatt")
    enheter = {}
    ut = lest.poster[tabell.navn]
    alle, egen = {}, {}     # skolerader: (grunn, enhet, variant) -> (v, st), og -> [(utvalg, v, st)]

    def ventet_for(side):
        return (side.aar, str(side.nr))

    for side, nr, f, ventet in _les_sider(sider, len(hode), hent_nokkel, hent_verdi, ventet_for, lest, lambda f: "rad"):
        if hent_fast(f) != ventet:
            raise Formatfeil(f"{side.fil} linje {nr}: skoleår og sidenummer er {hent_fast(f)}, ventet {ventet}")
        try:
            ek = (f[i_nivaa], f[i_nasj], f[i_org], f[i_fylke], f[i_kommune] if i_kommune is not None else None)
            par = enheter.get(ek)
            if par is None:
                par = enheter[ek] = tolk_enhet(tabell, *ek)
            enhet, grunn = par
            variant = tolk_variant(tabell, f[i_trinn])
            utvalg = EIERFORMER.get(f[i_eier])
            if utvalg is None:
                raise Formatfeil(f"ukjent Eierformkode {f[i_eier]!r}")
            v, st = tolk_andel(f[i_andel])
        except (Formatfeil, udircsv.Cellefeil) as feil:
            raise Formatfeil(f"{side.fil} linje {nr}: {feil}") from None
        if f[i_nivaa] == tabell.skolenivaa:
            # Skolen har én rad for alle eierformer og én for sin egen. Bare den første skrives.
            if utvalg != "alle":
                egen.setdefault((grunn, enhet, variant), []).append((utvalg, v, st))
                continue
            alle[(grunn, enhet, variant)] = (v, st)
        ut.append(Poster(enhet, grunn, DELTAKELSE, variant, side.aar, utvalg, v, st, None, None, None, side.fil,
                         f[i_andel] == ""))
        lest.tabeller_for.setdefault(DELTAKELSE, set()).add(tabell.nr)
        lest.filer_for.setdefault(DELTAKELSE, set()).add(side.fil)
    for nokkel, rader in egen.items():
        if len(rader) > 1:
            utfall = "to eierformer"
        elif nokkel not in alle:
            utfall = "uten rad for alle eierformer"
        elif alle[nokkel] != rader[0][1:]:
            utfall = "ulik raden for alle eierformer"
        else:
            utfall = "lik raden for alle eierformer"
        lest.egen_eierform[(tabell.nivaa, utfall)] += 1
    for nokkel in alle:
        if nokkel not in egen:
            lest.egen_eierform[(tabell.nivaa, "uten egen eierformrad")] += 1


def les_alt(raamappe=RAAMAPPE, si=None):
    """Leser alle sidene i råmappen. Gir Lest. Skriver ingenting."""
    raamappe = Path(raamappe)
    si = si or (lambda tekst: None)
    manifest = les_manifest(raamappe)
    sider = finn_sider(raamappe, manifest)
    lest = Lest()
    lest.kildeversjon = les_kildeversjon(raamappe, manifest)
    aarene = sorted({aar for _, aar in sider})
    for nr in REKKEFOLGE:
        if not any(t == nr for t, _ in sider):
            raise Formatfeil(f"manifestet har ingen sider for tabell {nr}")
        if nr not in lest.kildeversjon:
            raise Formatfeil(f"tabellisten har ikke tabell {nr}, så kildens OppdatertDatoTid er ukjent")
    svar = {}
    for nr in REKKEFOLGE:
        tabell = TABELLER[nr]
        start = time.monotonic()
        if tabell.gruppe == "indikator":
            svar = {}       # (grunn, enhet, variant, skoleår) -> Svar, for mobbetabellen på samme nivå
        for aar in aarene:
            aarssider = sider.get((nr, aar))
            if not aarssider:
                raise Formatfeil(f"tabell {nr} mangler sider for {aar}, som andre tabeller har")
            antall, sidetall = les_sidedata(raamappe, manifest, tabell, aarssider[0].tid)
            if len(aarssider) != sidetall:
                raise Formatfeil(f"tabell {nr}, {aar}: {len(aarssider)} sider i manifestet, API-et oppga {sidetall}")
            if tabell.gruppe == "deltakelse":
                _les_deltakelse(tabell, aarssider, lest)
            else:
                _les_sporretabell(tabell, aarssider, lest, svar)
            if lest.rader[(nr, aar)] != antall:
                raise Formatfeil(f"tabell {nr}, {aar}: {lest.rader[(nr, aar)]} rader lest, API-et oppga {antall}")
            lest.sider[nr] += len(aarssider)
        si(f"tabell {nr} ({NIVAANAVN[tabell.nivaa]}, {tabell.gruppe}): {lest.sider[nr]} sider, "
           f"{_tusen(sum(a for (t, _), a in lest.rader.items() if t == nr))} rader, "
           f"{_tusen(len(lest.poster[tabell.navn]))} linjer, {time.monotonic() - start:.0f} s")
    return lest


# ---------------------------------------------------------------- tellinger og kontroller

def _tusen(tall):
    return f"{tall:,}".replace(",", " ")


def _komma(tall):
    return str(tall).replace(".", ",")


def _rekke(tall):
    return ", ".join(_tusen(t) for t in tall)


def maal(lest):
    """Teller opp det kontrollene og rapporten trenger. Gir en ordbok med målinger.

    dekning og utland teller etter verdicellen i kilden, slik rådatakontrolløren gjør:
    [rad, tall, «*», tom]. En rad med tom verdi og skjermet antall er «tom» der, mens linjen
    i mellomformatet har st skjermet.
    """
    m = {"aar": sorted({aar for _, aar in lest.rader})}
    siste = m["aar"][-1] if m["aar"] else None
    dekning, utland = {}, {}          # (ind, variant, aar) -> [rad, tall, stjerne, tom], og -> [rad, tall]
    skoler = {}                       # (nivå, gruppe, norge|utland, rad|tall, aar) -> mengde skoler
    unike = {"gs": (set(), set()), "vgs": (set(), set())}     # nivå -> (skoler i Norge, skoler i utlandet)
    land = Counter()                  # nivå -> landsrader i indikatortabellen, (nivå, "uten tall") -> de uten tall
    omraade = {}                      # (nivå, gruppe) -> [laveste, høyeste] verdi, linjer for alle eierformer
    sd_omraade = [None, None]
    minste_n = {}                     # nivå -> minste antall svar bak et vist indikatortall på en skole
    fylker = {}                       # fylkeskode -> skoleårene den har linjer i
    trivsel_siste = {}                # variant -> [(v, n)] for skoler med trivseltall siste år, med utlandet
    skoletrinn = {}                   # (nivå, norge|utland, enhet, variant, aar) -> {hva: har tall}
    mobbing_skole = Counter()         # (nivå, st) -> mobbelinjer på skolenivå, med utlandet
    tom_med_skjermet_antall = Counter()   # nivå -> indikatorlinjer med tom verdi og «*» i antallet
    for tabell in TABELLER.values():
        gruppe, nivaa = tabell.gruppe, tabell.nivaa
        for p in lest.poster[tabell.navn]:
            if p.st == "tall" and p.utvalg == "alle":
                o = omraade.setdefault((nivaa, gruppe), [p.v, p.v])
                o[0], o[1] = min(o[0], p.v), max(o[1], p.v)
                if p.sd is not None:
                    sd_omraade[0] = p.sd if sd_omraade[0] is None else min(sd_omraade[0], p.sd)
                    sd_omraade[1] = p.sd if sd_omraade[1] is None else max(sd_omraade[1], p.sd)
            if gruppe == "indikator" and p.tomverdi and p.st == "skjermet":
                tom_med_skjermet_antall[nivaa] += 1
            if p.grunn is None and p.enhet[0] == "F":
                fylker.setdefault(p.enhet[1:], set()).add(p.aar)
            if gruppe == "indikator" and p.enhet == "I" and p.grunn is None:
                land[nivaa] += 1
                if p.st != "tall" or p.n is None:
                    land[(nivaa, "uten tall")] += 1
            i_norge = p.grunn is None and len(p.enhet) == 9 and p.enhet.isdigit()
            if not (i_norge or p.grunn == UTLAND_SKOLE):
                continue
            k = (p.ind, p.variant, p.aar)
            if i_norge:
                d = dekning.setdefault(k, [0, 0, 0, 0])
                d[0] += 1
                d[1 if p.st == "tall" else 3 if p.tomverdi else 2] += 1
            else:
                u = utland.setdefault(k, [0, 0])
                u[0] += 1
                u[1] += p.st == "tall"
            hvor = "norge" if i_norge else "utland"
            unike[nivaa][0 if i_norge else 1].add(p.enhet)
            skoler.setdefault((nivaa, gruppe, hvor, "rad", p.aar), set()).add(p.enhet)
            if p.st == "tall":
                skoler.setdefault((nivaa, gruppe, hvor, "tall", p.aar), set()).add(p.enhet)
                if gruppe == "indikator" and p.n is not None:
                    minste_n[nivaa] = p.n if nivaa not in minste_n else min(minste_n[nivaa], p.n)
            if gruppe == "mobbing":
                mobbing_skole[(nivaa, p.st)] += 1
            har = skoletrinn.setdefault((nivaa, hvor, p.enhet, p.variant, p.aar), {})
            hva = p.ind if p.ind in (TRIVSEL, MOBBING, DELTAKELSE) else "annen"
            har[hva] = har.get(hva, False) or p.st == "tall"
            if p.ind == TRIVSEL and p.aar == siste and p.st == "tall":
                trivsel_siste.setdefault(p.variant, []).append((p.v, p.n))
    m.update(dekning=dekning, utland=utland, skoler=skoler, unike=unike, land=land, omraade=omraade,
             sd_omraade=sd_omraade, minste_n=minste_n, fylker=fylker, trivsel_siste=trivsel_siste,
             skoletrinn=skoletrinn, mobbing_skole=mobbing_skole, tom_med_skjermet_antall=tom_med_skjermet_antall)
    return m


def _per_aar(m, nivaa, gruppe, hvor, hva):
    return [len(m["skoler"].get((nivaa, gruppe, hvor, hva, aar), ())) for aar in m["aar"]]


def _alle_aar(m, nivaa, gruppe, hva):
    """Unike skoler over alle år, skolene i utlandet medregnet."""
    ut = set()
    for (niv, gr, _hvor, h, _aar), mengde in m["skoler"].items():
        if (niv, gr, h) == (nivaa, gruppe, hva):
            ut |= mengde
    return ut


def kontroller(lest, m, tellinger=None):
    """Gir listen med (kontroll, resultat, detaljer) til rapporten. resultat er «ok» eller «AVVIK».

    Uten tellinger kjøres bare kontrollene leseren kan gjøre på egen hånd, og detaljene sier at
    tallene ikke er sammenlignet. Med tellinger (KONTROLLORENS_TELLINGER) sammenlignes målingene
    med tallene rådatakontrolløren målte med sin egen leser.
    """
    ut = []
    t = tellinger

    def legg(navn, ok, detaljer):
        ut.append((navn, "ok" if ok else "AVVIK", detaljer))

    def mot(navn, maalt, nokkel, detaljer):
        """Sammenligner en måling med kontrollørens tall for nokkel, når det finnes."""
        if t is None:
            legg(navn, True, detaljer + " Ikke sammenlignet med kontrollørens tall.")
        elif maalt == t[nokkel]:
            legg(navn, True, detaljer + " Likt kontrollørens tall.")
        else:
            legg(navn, False, detaljer + f" Målt: {maalt}. Kontrolløren målte: {t[nokkel]}.")

    aarene = m["aar"]
    siste = aarene[-1]
    spenn = f"{aarene[0]} til {aarene[-1]}"

    # ---- filene
    rader = {nr: sum(a for (tab, _), a in lest.rader.items() if tab == nr) for nr in REKKEFOLGE}
    legg("Sidene mot manifestet", True,
         f"{sum(lest.sider.values())} sider er pakket ut. Størrelse og sha256 er like manifestet for alle. "
         "Ingen CSV-side i mappene mangler i manifestet. Avvik ville stoppet lesingen.")
    legg("Formen på sidene", True,
         "Alle sidene er UTF-16LE uten byterekkefølgemerke, har linjeskift LF, ingen anførselstegn og den ventede "
         "hodelinjen. Alle rader har riktig antall felt, og skoleår og sidenummer stemmer med filnavnet. "
         "Avvik ville stoppet lesingen.")
    mot("Rader per tabell", rader, "rader",
        "; ".join(f"{nr}: {_tusen(rader[nr])}" for nr in REKKEFOLGE) + f". I alt {_tusen(sum(rader.values()))}. "
        "Radtallet er likt API-ets sideData og kolonnen RaderTotalt for hver tabell og hvert år.")
    per_aar = {nr: [lest.rader[(nr, aar)] for aar in aarene] for nr in REKKEFOLGE}
    mot("Rader per tabell og skoleår", (aarene, per_aar), "rader_per_aar",
        f"{spenn}. " + "; ".join(f"{nr}: {_rekke(per_aar[nr])}" for nr in REKKEFOLGE) + ".")
    like = dict(sorted(lest.like.items()))
    like_tekst = "; ".join(f"tabell {nr} {aar}: {antall} ({hva})" for (nr, aar, hva), antall in like.items()) or "ingen"
    mot("Like linjer", like, "like_linjer",
        f"Linjer som er helt like en tidligere linje og er slått sammen: {like_tekst}. Ingen nøkkel har to ulike "
        "verdier (det ville stoppet lesingen). Kontrollen gjelder alle rader, også enkeltspørsmålene.")
    legg("Filterverdier", True,
         "Alle rader i indikator- og mobbetabellene har Eierformkode -10 og KjoennKode A. I videregående er "
         "UtdanningstypeKode Alle, SFB eller YRK og Utdanningsprogramkode alltid Alle. Deltakelsestabellene har "
         "Eierformkode -10, 3 og 4. Avvik ville stoppet lesingen.")
    versjoner = {nivaa: sorted({lest.kildeversjon[tab.nr] for tab in TABELLER.values() if tab.nivaa == nivaa})
                 for nivaa in ("gs", "vgs")}
    if any(len(v) != 1 for v in versjoner.values()):
        legg("Kildens OppdatertDatoTid", False, f"Tabellene på samme nivå har ulike tidspunkt: {versjoner}.")
    else:
        mot("Kildens OppdatertDatoTid", {n: v[0] for n, v in versjoner.items()}, "kildeversjon",
            f"Grunnskole (148, 150, 151): {versjoner['gs'][0]}. Videregående (152, 154, 243): {versjoner['vgs'][0]}. "
            "Lik i alle tabellistene som ble lagret under hentingen. Kontrollørens tellinger gjelder denne versjonen.")

    # ---- landsrader og cellemønstre
    uten = sum(v for k, v in m["land"].items() if isinstance(k, tuple))
    mot("Landsrader i indikatortabellene", {n: m["land"][n] for n in ("gs", "vgs")}, "landsrader",
        f"Grunnskole {m['land']['gs']}, videregående {m['land']['vgs']}, bare fra rader med Nasjonaltkode I.")
    legg("Landsrader uten tall", uten == 0, f"{uten} landsrader i indikatortabellene mangler tall eller antall svar.")
    monster = {"gs": Counter(), "vgs": Counter()}
    andre = Counter()
    for (nivaa, type_, score, sd, antall), n in lest.monster.items():
        (monster[nivaa] if type_ in ("skole", UTLAND_SKOLE) else andre)[f"{score}/{sd}/{antall}"] += n

    def monstertekst(teller):
        return "; ".join(f"{k}: {_tusen(v)}" for k, v in sorted(teller.items(), key=lambda x: (-x[1], x[0])))

    mot("Cellemønstre i indikatortabellene, skoler", {n: dict(c) for n, c in monster.items()}, "monster",
        "Verdi/standardavvik/antall på skolenivå, skolene i utlandet medregnet. "
        + " ".join(f"{NIVAANAVN[n].capitalize()}: {monstertekst(c)}." for n, c in monster.items())
        + " */*/* og */tom/* er skjermet. tom/tom/* (tom verdi, skjermet antall) er også ført som skjermet. "
          "tom/tom/0 er ført som tom.")
    legg("Cellemønstre i indikatortabellene, landet, fylker og kommuner", True,
         f"{monstertekst(andre)}. Samleradene for utlandet er medregnet.")
    legg("Verdi med skjermet antall", lest.verdi_tross_skjermet_antall == 0,
         f"{lest.verdi_tross_skjermet_antall} indikatorrader har tall i verdien og «*» i antallet. En slik rad føres som "
         "skjermet, og verdien skrives ikke.")
    legg("Skjermet verdi med synlig antall", True,
         f"{lest.skjermet_med_synlig_antall} indikatorrader har «*» i verdien og et tall i antallet. En slik rad føres som "
         "skjermet, og antallet skrives ikke.")
    med_n = Counter(tabell.gruppe for tabell in TABELLER.values() for p in lest.poster[tabell.navn]
                    if p.st == "skjermet" and p.n is not None)
    legg("Ingen skjermet linje har antall", not med_n,
         f"{sum(med_n.values())} linjer med st skjermet har n" + (f" ({dict(sorted(med_n.items()))})" if med_n else "")
         + ". Kontrollen gjelder alle linjer, også mobbing og de avviste. Antallet bak et skjermet tall skrives aldri "
           "(docs/beslutninger.md punkt 5).")

    # ---- dekning
    if t is not None:
        feil, antall = [], 0
        for (ind, variant), tekst in sorted(t["dekning"].items()):
            for del_ in tekst.split():
                aar, tall_ = del_.split(":")
                ventet = [None if x == "-" else int(x) for x in tall_.split("/")]
                maalt = m["dekning"].get((ind, variant, aar), [0, 0, 0, 0]) + m["utland"].get((ind, variant, aar), [0, 0])
                for navn, a, b in zip(("rad", "tall", "skjermet", "tom", "rad i utlandet", "tall i utlandet"), maalt, ventet):
                    if b is None:
                        continue
                    antall += 1
                    if a != b:
                        feil.append(f"{ind} {variant} {aar} {navn}: {a}, kontrolløren målte {b}")
        legg("Dekning mot kontrollørens tabeller", not feil,
             f"{antall} tall for {len(t['dekning'])} kombinasjoner av indikator og trinn er sammenlignet: skoler i Norge "
             "med rad, med tall, med «*» i verdien og med tom verdi, og rader og tall for skolene i utlandet. "
             + (f"{len(feil)} er ulike: " + "; ".join(feil[:8]) + "." if feil else "Alle er like.")
             + " Kontrolløren teller etter verdicellen. En rad med tom verdi og skjermet antall er derfor «tom» i "
               "kontrollørens tabeller og skjermet i dekningstabellen over.")
    i_norge = {v: m["dekning"].get((TRIVSEL, v, siste), [0, 0])[1] for v in VARIANTER if "." not in v}
    med_utland = {v: i_norge[v] + m["utland"].get((TRIVSEL, v, siste), [0, 0])[1] for v in i_norge}
    mot(f"Skoler med trivseltall {siste}", (siste, i_norge, med_utland), "skoler_med_trivseltall",
        "Skoler i Norge: " + ", ".join(f"{v}: {_tusen(i_norge[v])}" for v in i_norge)
        + ". Med skolene i utlandet: " + ", ".join(f"{v}: {_tusen(med_utland[v])}" for v in med_utland) + ".")
    per_nivaa = {}
    for nivaa in ("gs", "vgs"):
        per_nivaa[nivaa] = {
            "med_rad": _per_aar(m, nivaa, "indikator", "norge", "rad"),
            "med_indikatortall": _per_aar(m, nivaa, "indikator", "norge", "tall"),
            "med_mobbetall": _per_aar(m, nivaa, "mobbing", "norge", "tall"),
            "med_deltakelsestall": _per_aar(m, nivaa, "deltakelse", "norge", "tall"),
            "utland_med_rad": _per_aar(m, nivaa, "indikator", "utland", "rad"),
            "utland_med_indikatortall": _per_aar(m, nivaa, "indikator", "utland", "tall"),
        }
    mot("Skoler per skoleår", (aarene, per_nivaa), "skoler_per_aar",
        f"{spenn}. " + " ".join(
            f"{NIVAANAVN[n].capitalize()}, skoler i Norge med rad i indikatortabellen: {_rekke(x['med_rad'])}; med minst "
            f"ett indikatortall: {_rekke(x['med_indikatortall'])}; med mobbetall: {_rekke(x['med_mobbetall'])}; med "
            f"deltakelsestall: {_rekke(x['med_deltakelsestall'])}; skoler i utlandet med rad: {_rekke(x['utland_med_rad'])}, "
            f"med indikatortall: {_rekke(x['utland_med_indikatortall'])}." for n, x in per_nivaa.items()))
    gs, vgs = m["unike"]["gs"], m["unike"]["vgs"]
    unike = {"gs": (len(gs[0]), len(gs[1])), "vgs": (len(vgs[0]), len(vgs[1])),
             "begge": len((gs[0] | gs[1]) & (vgs[0] | vgs[1])), "i_alt": len(gs[0] | gs[1] | vgs[0] | vgs[1]),
             "med_indikatortall": (len(_alle_aar(m, "gs", "indikator", "tall")), len(_alle_aar(m, "vgs", "indikator", "tall")))}
    mot("Unike skoler over alle år", unike, "unike_skoler",
        f"Grunnskole {_tusen(unike['gs'][0])} i Norge og {unike['gs'][1]} i utlandet. Videregående {_tusen(unike['vgs'][0])} "
        f"og {unike['vgs'][1]}. {unike['begge']} finnes på begge nivå, {_tusen(unike['i_alt'])} i alt. Med minst ett "
        f"indikatortall, skolene i utlandet medregnet: {_tusen(unike['med_indikatortall'][0])} og "
        f"{_tusen(unike['med_indikatortall'][1])}.")

    # ---- mobbing
    fra, uten_tall, uten_trivsel, per_aar = {}, {}, {}, {}
    for nivaa in ("gs", "vgs"):
        hvor_fra, ikke_tall = Counter(), Counter()     # linjer med mobbetall, og linjer uten (skjermet eller tom)
        mangler = ingen = 0
        aarstall = Counter()
        for (niv, type_, variant, aar, st, hvor), n in lest.mobbing_n.items():
            if niv != nivaa:
                continue
            (hvor_fra if st == "tall" else ikke_tall)[hvor] += n
            if type_ in ("skole", UTLAND_SKOLE) and st == "tall":
                if hvor != "trivsel":
                    mangler += n
                    ingen += n if hvor in ("ingen", "ingen_rad") else 0
                if "." not in variant:
                    aarstall[aar] += n
        fra[nivaa], uten_tall[nivaa] = hvor_fra, ikke_tall
        uten_trivsel[nivaa] = (mangler, ingen)
        per_aar[nivaa] = [aarstall[aar] for aar in aarene]
    mot("Antall svar for mobbing", uten_trivsel, "mobbetall_uten_trivseltall",
        " ".join(
            f"{NIVAANAVN[n].capitalize()}: av {_tusen(sum(fra[n].values()) + sum(uten_tall[n].values()))} mobbelinjer (alle "
            f"enheter, også de avviste) har {_tusen(sum(fra[n].values()))} tall. Av dem har {_tusen(fra[n]['trivsel'])} antall "
            f"svar fra Trivsel, {_tusen(fra[n]['andre'])} fra en annen indikator, {_tusen(fra[n]['ingen'])} ikke noe antall og "
            f"{_tusen(fra[n]['ingen_rad'])} ingen rad i indikatortabellen. De {_tusen(sum(uten_tall[n].values()))} linjene uten "
            f"tall (skjermet eller tom) har ikke n. For {_tusen(uten_tall[n]['ikke_hentet'])} av dem har indikatortabellen et "
            f"antall, som ikke hentes. På skolenivå har {uten_trivsel[n][0]} mobbetall ikke trivseltall for samme skole, trinn "
            f"og program, og {uten_trivsel[n][1]} av dem har ikke antall fra noen indikator." for n in ("gs", "vgs"))
        + " Mobbetabellenes egen antallskolonne er ikke brukt.")
    uten_n = Counter()      # (nivå, skoleår) -> linjer i tall/ med mobbetall, men uten n
    for tabell in TABELLER.values():
        if tabell.gruppe == "mobbing":
            uten_n.update((tabell.nivaa, p.aar) for p in lest.tall(tabell.navn) if p.st == "tall" and p.n is None)
    legg("Mobbetall uten antall svar", True,
         f"{sum(uten_n.values())} linjer i tall/ har mobbetall, men ikke n, fordi ingen indikator har et synlig antall for "
         "samme enhet, trinn, program og skoleår"
         + (": " + "; ".join(f"{NIVAANAVN[niv]} {aar}: {antall}" for (niv, aar), antall in sorted(uten_n.items())) if uten_n else "")
         + ". For dem kan usikkerheten ikke regnes, og de kan ikke sies å ligge over eller under landet.")
    mot("Skole-trinn med mobbetall per skoleår", (aarene, per_aar), "skoletrinn_med_mobbetall",
        f"{spenn}, alle program samlet, skolene i utlandet medregnet. Grunnskole: {_rekke(per_aar['gs'])}. Videregående: "
        f"{_rekke(per_aar['vgs'])}. Spranget fra 2022-23 til 2023-24 kommer av at kilden endret skjermingen (se katalogen).")
    paa_skole = {n: (m["mobbing_skole"][(n, "tall")], m["mobbing_skole"][(n, "skjermet")]) for n in ("gs", "vgs")}
    andre_st = sum(v for (n, st), v in m["mobbing_skole"].items() if st not in ("tall", "skjermet"))
    mot("Mobbelinjer på skolenivå", paa_skole, "mobbelinjer_skole",
        f"Med tall og skjermet, alle år, skolene i utlandet og programradene medregnet. Grunnskole: "
        f"{_tusen(paa_skole['gs'][0])} og {_tusen(paa_skole['gs'][1])}. Videregående: {_tusen(paa_skole['vgs'][0])} og "
        f"{_tusen(paa_skole['vgs'][1])}. {andre_st} mobbelinjer er tomme.")

    # ---- deltakelse
    egen = lest.egen_eierform
    feil_egen = sum(n for (niv, utfall), n in egen.items() if utfall != "lik raden for alle eierformer")
    legg("Deltakelse: skolens egen eierformrad", feil_egen == 0,
         "; ".join(f"{NIVAANAVN[niv]}: {_tusen(n)} {utfall}" for (niv, utfall), n in sorted(egen.items()))
         + ". Raden for skolens egen eierform skrives ikke, fordi den er lik raden for alle eierformer. Hver skole har "
           "nøyaktig én slik rad per trinn.")
    ikke_tall = sum(d[0] - d[1] for k, d in m["dekning"].items() if k[0] == DELTAKELSE)
    over = [o[1] for (niv, gruppe), o in m["omraade"].items() if gruppe == "deltakelse" and o[1] > 100]
    legg("Deltakelse: skjerming og verdiområde", ikke_tall == 0 and not over,
         f"{ikke_tall} skolelinjer for deltakelse er uten tall, og {len(over)} nivå har verdier over 100.")

    # ---- verdiområder, små tall og gamle koder
    omr = m["omraade"]
    ind_omr = [omr[(n, "indikator")] for n in ("gs", "vgs") if (n, "indikator") in omr]
    omraader = {"indikator": (min(o[0] for o in ind_omr), max(o[1] for o in ind_omr)) if ind_omr else None,
                "standardavvik": tuple(m["sd_omraade"])}
    for nivaa in ("gs", "vgs"):
        for gruppe in ("mobbing", "deltakelse"):
            omraader[f"{nivaa}_{gruppe}"] = tuple(omr[(nivaa, gruppe)]) if (nivaa, gruppe) in omr else None
    mot("Verdiområder", omraader, "verdiomraader",
        "Laveste og høyeste verdi på linjer for alle eierformer, alle enheter: "
        + "; ".join(f"{NIVAANAVN.get(k.partition('_')[0], '')} {k.rpartition('_')[2]}".strip() + ": "
                    + ("ingen" if v is None or v[0] is None else f"{_komma(v[0])}–{_komma(v[1])}")
                    for k, v in omraader.items()) + ".")
    minste = min(m["minste_n"].values()) if m["minste_n"] else None
    mot("Minste antall svar bak et vist indikatortall", minste, "minste_antall_svar",
        f"Minste antall svar på en skole med tall er {minste} (grunnskole {m['minste_n'].get('gs')}, videregående "
        f"{m['minste_n'].get('vgs')}).")
    gamle = {kode: sorted(m["fylker"].get(kode, ())) for kode in ("30", "38", "54")}
    mot("Gamle fylkeskoder", gamle, "gamle_fylkeskoder",
        "; ".join(f"F{kode}: {', '.join(aar) or 'ingen linjer'}" for kode, aar in gamle.items())
        + f". Fylkeskoder i alt: {len(m['fylker'])}. Kodene er beholdt slik kilden har dem.")

    # ---- siste år
    trinn = {}
    for nivaa in ("gs", "vgs"):
        med = uten_t = uten_m = 0
        for (niv, hvor, enhet, variant, aar), har in m["skoletrinn"].items():
            if niv == nivaa and hvor == "norge" and aar == siste and "." not in variant and har.get(DELTAKELSE):
                med += 1
                uten_t += not har.get(TRIVSEL, False)
                uten_m += not har.get(MOBBING, False)
        trinn[nivaa] = (med, uten_t, uten_m)
    mot(f"Skole-trinn med deltakelsestall {siste}", (siste, trinn), "skoletrinn_siste",
        " ".join(f"{NIVAANAVN[n].capitalize()}: {_tusen(x[0])} skole-trinn i Norge, derav {_tusen(x[1])} uten trivseltall og "
                 f"{_tusen(x[2])} uten mobbetall." for n, x in trinn.items()))
    smaa = {}
    for v in ("7", "10", "vg1"):
        x = m["trivsel_siste"].get(v)
        if x:
            verdier = Counter(verdi for verdi, _ in x)
            smaa[v] = (len(x), sum(1 for _, n in x if n is not None and n < 10), sum(1 for _, n in x if n is not None and n < 20),
                       len(verdier), min(verdier), max(verdier), max(verdier.values()))
    mot(f"Små tall og få ulike verdier, Trivsel {siste}", (siste, smaa), "trivsel_siste",
        "Skoler med tall (skolene i utlandet medregnet), under 10 svar, under 20 svar, antall ulike verdier, laveste, "
        "høyeste, flest skoler på samme verdi. "
        + "; ".join(f"{v}: {', '.join(_komma(y) for y in x)}" for v, x in smaa.items()) + ".")
    profil = dict.fromkeys(("begge", "bare_sfb", "bare_yrk", "bare_samlet", "ingen"), 0)
    for (niv, hvor, enhet, variant, aar), har in m["skoletrinn"].items():
        if niv == "vgs" and aar == siste and variant == "vg1" and "annen" in har:
            sfb = m["skoletrinn"].get((niv, hvor, enhet, "vg1.SFB", aar), {}).get(TRIVSEL, False)
            yrk = m["skoletrinn"].get((niv, hvor, enhet, "vg1.YRK", aar), {}).get(TRIVSEL, False)
            profil["begge" if sfb and yrk else "bare_sfb" if sfb else "bare_yrk" if yrk
                   else "bare_samlet" if har.get(TRIVSEL) else "ingen"] += 1
    mot(f"Vg1 {siste} etter program", (siste, profil), "vg1_program",
        f"Skoler med Vg1-rad i indikatortabellen (skolene i utlandet medregnet): {profil['begge']} har trivseltall for både "
        f"studieforberedende og yrkesfag, {profil['bare_sfb']} bare studieforberedende, {profil['bare_yrk']} bare yrkesfag, "
        f"{profil['bare_samlet']} bare samlet tall og {profil['ingen']} ingen.")
    if t is not None:
        for aar, liste in sorted(t["uten_rad"].items()):
            med_rad = sorted(org for org in liste
                             if any(org in s for (niv, gruppe, hvor, hva, a), s in m["skoler"].items() if a == aar))
            legg(f"Skoler som ikke skal ha rad {aar}", not med_rad,
                 f"Kontrolløren fant ingen rad for {' og '.join(liste)} i {aar}. "
                 + (f"Her har {', '.join(med_rad)} linje." if med_rad else "Ingen av dem har linje her heller."))
    return ut


# ---------------------------------------------------------------- katalogen

def _sorter_varianter(varianter):
    return sorted(varianter, key=lambda v: (VARIANTER.index(v) if v in VARIANTER else len(VARIANTER), v))


def _liste(deler):
    deler = list(deler)
    return deler[0] if len(deler) == 1 else ", ".join(deler[:-1]) + " og " + deler[-1]


def _tabelltekst(numre):
    return _liste(f"{nr} ({NIVAANAVN[TABELLER[nr].nivaa]})" for nr in sorted(numre))


def _versjonstekst(lest, numre):
    deler = []
    for nivaa in ("gs", "vgs"):
        v = sorted({lest.kildeversjon[nr] for nr in numre if TABELLER[nr].nivaa == nivaa})
        if v:
            deler.append(f"{_liste(v)} ({NIVAANAVN[nivaa]})")
    return f"Kildens tall ble sist oppdatert {_liste(deler)} (OppdatertDatoTid i Udirs Eksport-API)."


UDIR_OM_GJENNOMSNITT = (
    "Utdanningsdirektoratet skriver i «Om statistikken» for Elevundersøkelsen: «Merk at det ikke er mulig å "
    "sammenlikne resultatene på tvers av indikatorer ved for eksempel å regne ut et gjennomsnitt for alle indikatorene.»")
PER_INDIKATOR = ("Skjerming og antall svar gjelder per indikator. En skole kan ha tall for én indikator og være skjermet "
                 "for en annen på samme trinn, og antall svar er ofte ulikt fra indikator til indikator.")
FAA_SVAR = "Tall som bygger på få svar, er usikre."
SKJERMET_OG_TOM = ("«*» i kilden er ført som skjermet, også når bare antall svar er skjermet. En tom verdi er ført som "
                   "tom, også når kilden oppgir 0 svar. En enhet uten rad i kilden har ingen linje. En skjermet linje har "
                   "aldri antall svar.")
VEILEDNING_VGS = ("Spørsmålet stilles på Vg1 og gjelder rådgivingen eleven fikk på ungdomsskolen, ikke den videregående "
                  "skolen tallet står på.")
# Grensen kilden skjermet etter, står med vilje ikke i teksten. Sammen med at skolen ellers har
# tall, ville den sagt hvor mange elever som ligger bak et skjermet mobbetall, og skjermede
# tall skal aldri kunne regnes tilbake (docs/beslutninger.md punkt 5).
MOBBING_BRUDD = (
    "Kilden skjermet flere mobbetall til og med 2022-23 enn den gjør fra 2023-24. Hvilke skoler og kommuner som har "
    "tall, kan derfor ikke sammenlignes før og etter 2023-24. Et skjermet tall sier ikke noe om skolen. Landstallet "
    "finnes for alle år.")
MOBBING_BRUDD_AAR = ("2021-22", "2022-23")
MOBBING_N_REGEL = (
    "Antall svar (n) er hentet fra indikatortabellen for samme enhet, trinn, utdanningsprogram og skoleår: antall svar "
    "bak Trivsel når Trivsel har tall, ellers det største antallet svar blant de andre indikatorene som har tall, "
    "ellers ingen verdi. n hentes bare når mobbetallet er et tall. Et skjermet mobbetall har aldri n.")
MOBBING_N_TILNAERMET = (
    "Antall svar er en tilnærmet nevner. Kilden oppgir ikke hvor mange som svarte på spørsmålene om mobbing, og antall "
    "svar bak Trivsel kan være litt lavere enn det antallet. Usikkerhet regnet av n blir derfor heller for stor enn for "
    "liten.")
MOBBING_UTEN_N = (
    "Noen få mobbetall har ikke antall svar, fordi ingen indikator har et synlig antall for samme enhet, trinn og "
    "skoleår. For dem kan usikkerheten ikke regnes.")
MOBBING_ANTALLSKOLONNE = (
    "Kolonnen AntallBesvart i kildens mobbetabell er antall elever som oppgir mobbing, ikke antall svar. Den er ikke "
    "tatt med, verken som n eller på annen måte.")


def lag_katalog(lest, m):
    """Katalogpostene: én per indikator, med grunnlaget for tallet."""
    brukt = {}      # ind -> {"varianter", "aar", "utvalg"}
    for poster in lest.poster.values():
        for p in poster:
            if p.grunn is not None:
                continue
            b = brukt.setdefault(p.ind, {"varianter": set(), "aar": set(), "utvalg": set()})
            b["varianter"].add(p.variant)
            b["aar"].add(p.aar)
            b["utvalg"].add(p.utvalg)
    katalog = []
    for ind, b in sorted(brukt.items()):
        numre = lest.tabeller_for[ind]
        felles = {
            "ind": ind, "desimaler": 1,
            "varianter": _sorter_varianter(b["varianter"]), "aar": sorted(b["aar"]),
            "utvalg": [u for u in ("alle", "off", "priv") if u in b["utvalg"]],
        }
        filer = sorted(lest.filer_for[ind])
        if ind == DELTAKELSE:
            katalog.append(dict(
                felles, navn="Deltakelse i Elevundersøkelsen", maaleenhet="prosent", lavBedre=None,
                kilde={"rapport": "Elevundersøkelsen, deltakelse (kolonnen AndelDeltatt). Utdanningsdirektoratet, "
                                  f"Eksport-API, tabell {_tabelltekst(numre)}.", "filer": filer},
                n_betyr=None,
                forbehold=[
                    "Andelen av elevene på trinnet som deltok i undersøkelsen, i prosent (kildens AndelDeltatt). "
                    "Tallet sier hvor stor del av elevene som har svart, ikke noe om kvaliteten på skolen.",
                    "Kilden oppgir verken antall inviterte eller antall svar i denne tabellen, og ingen tall er skjermet.",
                    "For videregående finnes deltakelse bare for alle utdanningsprogram samlet.",
                    "For kommuner, fylker og landet finnes også tall for offentlige skoler (utvalg off) og private skoler "
                    "(utvalg priv). Skoler har bare utvalget alle.",
                    _versjonstekst(lest, numre),
                ],
                aar_forbehold={}))
            continue
        if ind == MOBBING:
            sporsmaal = lest.sporsmaal.get(MOBBEKODE, {})
            forbehold = [
                "Andelen elever som oppgir mobbing på skolen, i prosent (kildens AndelMobbet for «Mobbing på skolen», "
                "alle spørsmål samlet). Lav verdi er best.",
            ]
            if sporsmaal:
                forbehold.append(f"Kilden har {len(sporsmaal)} enkeltspørsmål under «Mobbing på skolen»: "
                                 + "; ".join(f"«{tekst}»" for _, tekst in sorted(sporsmaal.items())) + ".")
            forbehold += [MOBBING_N_REGEL, MOBBING_N_TILNAERMET, MOBBING_UTEN_N, MOBBING_ANTALLSKOLONNE,
                          "Skjerming gjelder per tall. En skole kan ha indikatortall og likevel ha skjermet mobbetall.",
                          SKJERMET_OG_TOM, _versjonstekst(lest, numre)]
            katalog.append(dict(
                felles, navn=lest.navn[ind], maaleenhet="prosent", lavBedre=True,
                kilde={"rapport": f"Elevundersøkelsen, «{lest.navn[ind]}» ({lest.kildekode[ind]}). Utdanningsdirektoratet, "
                                  f"Eksport-API, tabell {_tabelltekst(numre)}. Antall svar er hentet fra "
                                  "indikatortabellene 148 (grunnskole) og 152 (videregående).", "filer": filer},
                n_betyr="Antall elever som har svart, hentet fra indikatortabellen: antall svar bak Trivsel, ellers det "
                        "største antallet svar blant de andre indikatorene. Antallet er tilnærmet og kan være litt lavere "
                        "enn antallet som svarte på spørsmålene om mobbing. Det er ikke antallet som oppgir mobbing.",
                forbehold=forbehold,
                aar_forbehold={aar: MOBBING_BRUDD for aar in MOBBING_BRUDD_AAR if aar in b["aar"]}))
            continue
        kode = lest.kildekode[ind]
        sporsmaal = lest.sporsmaal.get(kode, {})
        forbehold = ["Gjennomsnittet av elevenes svar på en skala fra 1 til 5. Høy verdi er best."]
        if sporsmaal:
            forbehold.append(
                (f"Bygger på {len(sporsmaal)} spørsmål i kilden: " if len(sporsmaal) > 1 else "Bygger på ett spørsmål i kilden: ")
                + "; ".join(f"«{tekst}»" for _, tekst in sorted(sporsmaal.items())) + ".")
        if kode == "EUIndeks_1389":
            forbehold.append(VEILEDNING_VGS)
        # Minste antall svar bak et vist tall står med vilje ikke i katalogen: det er i praksis grensen
        # kilden skjermer etter, og vi forklarer ikke hvor grensene for skjerming går
        # (docs/beslutninger.md punkt 5). Tallet kontrolleres i rapporten mot rådatakontrollørens telling.
        forbehold += [UDIR_OM_GJENNOMSNITT, PER_INDIKATOR, FAA_SVAR, SKJERMET_OG_TOM, _versjonstekst(lest, numre)]
        katalog.append(dict(
            felles, navn=lest.navn[ind], maaleenhet="gjennomsnitt på skala 1–5", lavBedre=False,
            kilde={"rapport": f"Elevundersøkelsen, indikatoren «{lest.navn[ind]}» ({kode}). Utdanningsdirektoratet, "
                              f"Eksport-API, tabell {_tabelltekst(numre)}.", "filer": filer},
            n_betyr="Antall elever som har svart på spørsmålene bak denne indikatoren (kildens AntallBesvart).",
            forbehold=forbehold, aar_forbehold={}))
    return katalog


# ---------------------------------------------------------------- skriving

def _linje(p):
    linje = {"enhet": p.enhet, "ind": p.ind, "variant": p.variant, "aar": p.aar, "utvalg": p.utvalg,
             "v": p.v, "st": p.st, "n": p.n, "nst": p.nst, "lav": None, "hoy": None, "sd": p.sd,
             "kilde": KILDE, "fil": p.fil}
    if p.grunn is not None:
        linje["grunn"] = p.grunn
    return linje


def merknader(lest, m):
    like = sum(lest.like.values())
    return [
        "Enkeltspørsmålene (SpoersmaalNivaa 2) er lest og kontrollert for like linjer, men skrives ikke ut. "
        "Spørsmålstekstene står i katalogen under indikatoren de hører til.",
        f"{like} linjer i kilden var helt like en tidligere linje og er slått sammen." if like else
        "Ingen linjer i kilden var like en tidligere linje.",
        "Kolonnen AntallBesvart i mobbetabellene (150 og 154) er antall elever som oppgir mobbing. Den er ikke skrevet "
        "noe sted. Antall svar for mobbing er hentet fra indikatortabellene, og bare for mobbetall som er tall. "
        "Skjermede mobbetall har ikke n.",
        "Skolene i utlandet (U-nummer) og samleradene deres (Nasjonaltkode U: kode U på landsnivå, fylke 25 og kommune "
        "2599) står i avvist/ med grunn utland_skole og utland_samlerad. Landstallet I kommer bare fra rader med "
        "Nasjonaltkode I.",
        "Kommune- og fylkeslinjer har kodene kilden bruker det skoleåret. De gamle fylkene 30, 38 og 54 og de gamle "
        "kommunenumrene i 2021-22 og 2022-23 er beholdt. Ombygging til dagens koder er ikke gjort her.",
        "Deltakelsestabellen har rader for alle eierformer, offentlige og private. For kommuner, fylker og landet er "
        "de skrevet som utvalg alle, off og priv. For skoler er bare raden for alle eierformer skrevet.",
        "Navn og sted er ikke tatt med. De hentes fra skoleregisteret.",
        "Sitatet fra Utdanningsdirektoratet om gjennomsnitt på tvers av indikatorer er hentet fra teksten i det "
        "tidligere verktøyet (elevundersokelsen/README.md). Det står ikke i rådataene og er ikke kontrollert mot Udir i "
        "dette byggeløpet.",
    ]


def skriv(lest, m, kontrolliste, mellomlager=None, si=None):
    """Skriver tallfilene, de avviste linjene, katalogen og rapporten. Gir stiene.

    Alle linjer og katalogposter kontrolleres før noe skrives, så en feil ikke etterlater et
    halvskrevet mellomlager.
    """
    si = si or (lambda tekst: None)
    rot = Path(mellom.MELLOMLAGER if mellomlager is None else mellomlager)
    katalog = lag_katalog(lest, m)
    feil = [f"katalogposten {post.get('ind')}: {tekst}" for post in katalog for tekst in mellom.feil_i_katalogpost(post)]
    for navn, poster in lest.poster.items():
        sett = set()
        for p in poster:
            linje = _linje(p)
            nokkel = (p.grunn is not None,) + tuple(mellom.nokkel(linje))
            if nokkel in sett:
                feil.append(f"{navn}: nøkkelen {nokkel[1:]} står to ganger")
            sett.add(nokkel)
            feil += [f"{navn}: {nokkel[1:]}: {tekst}" for tekst in mellom.feil_i_linje(linje, avvist=p.grunn is not None)]
            if len(feil) > 20:
                break
    if feil:
        raise EuFeil("linjene følger ikke mellomformatet, og ingenting er skrevet: " + "; ".join(feil[:20]))
    stier = []
    skrevet = {"tall": set(), "avvist": set()}
    for nr in REKKEFOLGE:
        navn = TABELLER[nr].navn
        sti = mellom.skriv_tall(navn, (_linje(p) for p in lest.tall(navn)), rot=rot)
        skrevet["tall"].add(sti.name)
        stier.append(sti)
        if any(True for _ in lest.avvist(navn)):
            sti = mellom.skriv_avvist(navn, (_linje(p) for p in lest.avvist(navn)), rot=rot)
            skrevet["avvist"].add(sti.name)
            stier.append(sti)
    for del_ in ("tall", "avvist"):     # egne filer fra en eldre kjøring som ikke lenger skrives
        for gammel in sorted((rot / del_).glob(f"{NAVN}_*.jsonl.gz")):
            if gammel.name not in skrevet[del_]:
                gammel.unlink()
                si(f"fjernet {del_}/{gammel.name}, som ikke lenger skrives")
    stier.append(mellom.skriv_katalog(NAVN, katalog, rot=rot))

    def linjer(del_):
        for nr in REKKEFOLGE:
            sti = rot / del_ / f"{TABELLER[nr].navn}.jsonl.gz"
            if sti.exists():
                yield from (mellom.les_tall(sti) if del_ == "tall" else mellom.les_avvist(sti))

    rapport = mellom.lag_rapport(NAVN, linjer("tall"), linjer("avvist"), kontrolliste, merknader(lest, m))
    stier.append(mellom.skriv_rapport(NAVN, rapport, rot=rot))
    return stier


def kjor(raamappe=RAAMAPPE, mellomlager=None, tellinger=None, stille=False):
    """Leser, kontrollerer og skriver. Gir 0 når alt er i orden, 1 når lesingen stoppet."""
    start = time.monotonic()

    def si(tekst):
        if not stille:
            print(tekst, flush=True)

    try:
        lest = les_alt(raamappe, si)
        m = maal(lest)
        kontrolliste = kontroller(lest, m, tellinger)
        avvik = [k for k in kontrolliste if k[1] != "ok"]
        if avvik:
            for navn, _, detaljer in avvik:
                print(f"AVVIK {navn}: {detaljer}", file=sys.stderr)
            raise EuFeil(f"{len(avvik)} av {len(kontrolliste)} kontroller stemmer ikke. Ingenting er skrevet")
        stier = skriv(lest, m, kontrolliste, mellomlager, si)
    except (EuFeil, udircsv.UdirCsvFeil, mellom.MellomFeil) as feil:
        print(f"STOPP: {feil}", file=sys.stderr)
        return 1
    for nr in REKKEFOLGE:
        navn = TABELLER[nr].navn
        si(f"{navn}: {_tusen(sum(1 for _ in lest.tall(navn)))} linjer, {_tusen(sum(1 for _ in lest.avvist(navn)))} avviste")
    si(f"katalog/{NAVN}.json: {len(lag_katalog(lest, m))} indikatorer. rapport/{NAVN}.md: {len(kontrolliste)} kontroller, "
       f"alle ok{'' if tellinger else ' (uten kontrollørens tellinger)'}.")
    si(f"{len(stier)} filer skrevet på {time.monotonic() - start:.0f} s.")
    return 0


def main(argv=None):
    tolker = argparse.ArgumentParser(description="Leser Elevundersøkelsen til mellomformatet.")
    tolker.add_argument("--raadata", default=str(RAAMAPPE), help="mappen med manifest.jsonl og sidene (prøvekjøring)")
    tolker.add_argument("--mellomlager", default=str(mellom.MELLOMLAGER), help="mappen det skrives til (prøvekjøring)")
    tolker.add_argument("--uten-tellinger", action="store_true",
                        help="hopp over sammenligningen med kontrollørens tellinger (når rådataene er hentet på nytt "
                             "og ikke er målt ennå). Rapporten sier da at tallene ikke er sammenlignet")
    tolker.add_argument("--stille", action="store_true", help="skriv bare feil")
    valg = tolker.parse_args(argv)
    return kjor(Path(valg.raadata), Path(valg.mellomlager),
                tellinger=None if valg.uten_tellinger else KONTROLLORENS_TELLINGER, stille=valg.stille)


# ---------------------------------------------------------------- kontrollørens tellinger
#
# Tallene under er målt av rådatakontrolløren med kontrollørens egen leser, ikke av denne
# leseren (målerapport 25.12.2026 for register og Elevundersøkelsen; avsnittet står ved hvert
# tall). De gjelder kildeversjonen i «kildeversjon». Hentes rådataene på nytt, må tallene
# måles på nytt, og til da kan leseren kjøres med --uten-tellinger.
# Kontrolltallene for enkeltlinjer (landet og navngitte skoler) står i kontroll/fasit/eu.json
# og kontrolleres av kontroll/sjekk_fasit.py.

_AAR = ["2021-22", "2022-23", "2023-24", "2024-25", "2025-26", "2026-27"]

KONTROLLORENS_TELLINGER = {
    # avsnitt 4 og 11.4 punkt 1 og 2
    "rader": {148: 2613406, 150: 234684, 151: 120550, 152: 800409, 154: 71572, 243: 14410},
    "rader_per_aar": (_AAR, {
        148: [451472, 459496, 444318, 426509, 414850, 416761],
        150: [40553, 41273, 39896, 38298, 37250, 37414],
        151: [20801, 21189, 20496, 19681, 19151, 19232],
        152: [134895, 135792, 134663, 132563, 130172, 132324],
        154: [12064, 12144, 12040, 11852, 11640, 11832],
        243: [2416, 2442, 2420, 2386, 2352, 2394],
    }),
    # avsnitt 4: tre helt like linjer i tabell 152 for 2021-22, alle enkeltspørsmål
    "like_linjer": {(152, "2021-22", "enkeltspørsmål"): 3},
    # avsnitt 4 og 11.4 punkt 3
    "kildeversjon": {"gs": "2026-12-16T12:00:20", "vgs": "2026-12-16T11:47:35"},
    # avsnitt 5
    "landsrader": {"gs": 372, "vgs": 558},
    # avsnitt 5 og 11.4 punkt 44: verdi/standardavvik/antall på skolenivå, med skolene i utlandet
    "monster": {
        "gs": {"tall/tall/tall": 399008, "*/*/*": 81678, "*/tom/*": 758, "tom/tom/*": 173, "tom/tom/0": 384},
        "vgs": {"tall/tall/tall": 162579, "*/*/*": 13971, "*/tom/*": 22, "tom/tom/*": 1, "tom/tom/0": 4},
    },
    # 11.4 punkt 13
    "skoler_med_trivseltall": (
        "2026-27",
        {"5": 1074, "6": 1209, "7": 1643, "8": 701, "9": 719, "10": 910, "vg1": 386, "vg2": 358, "vg3": 346},
        {"5": 1077, "6": 1212, "7": 1649, "8": 704, "9": 723, "10": 914, "vg1": 389, "vg2": 361, "vg3": 349}),
    # avsnitt 10.1
    "skoler_per_aar": (_AAR, {
        "gs": {"med_rad": [2583, 2590, 2583, 2517, 2454, 2484],
               "med_indikatortall": [2392, 2408, 2389, 2342, 2281, 2305],
               "med_mobbetall": [960, 1096, 1754, 1841, 1800, 1809],
               "med_deltakelsestall": [2583, 2590, 2583, 2518, 2454, 2485],
               "utland_med_rad": [9, 9, 8, 7, 7, 8],
               "utland_med_indikatortall": [6, 6, 6, 6, 7, 7]},
        "vgs": {"med_rad": [404, 410, 407, 401, 392, 402],
                "med_indikatortall": [399, 397, 400, 393, 391, 400],
                "med_mobbetall": [182, 221, 350, 379, 380, 383],
                "med_deltakelsestall": [404, 410, 407, 401, 392, 402],
                "utland_med_rad": [3, 3, 3, 3, 2, 3],
                "utland_med_indikatortall": [3, 3, 3, 3, 2, 3]},
    }),
    # 11.4 punkt 4
    "unike_skoler": {"gs": (2730, 9), "vgs": (442, 3), "begge": 28, "i_alt": 3156, "med_indikatortall": (2619, 439)},
    # avsnitt 5: mobbetall uten trivseltall på samme skole og trinn, og de av dem som ikke har antall fra noen indikator
    "mobbetall_uten_trivseltall": {"gs": (304, 25), "vgs": (189, 10)},
    # 11.4 punkt 43
    "skoletrinn_med_mobbetall": (_AAR, {"gs": [1436, 1866, 4102, 4195, 4116, 4065], "vgs": [310, 401, 807, 926, 953, 966]}),
    # avsnitt 5, «Mønster på skolenivå»: med tall, og skjermet (helt skjermet + skjermet andel med synlig antall)
    "mobbelinjer_skole": {"gs": (19780, 26040 + 1178), "vgs": (9875, 7001 + 154)},
    # avsnitt 5 og 11.4 punkt 18
    "verdiomraader": {"indikator": (1.5, 5.0), "standardavvik": (0.0, 1.9), "gs_mobbing": (0.0, 70.0),
                      "gs_deltakelse": (1.4, 100.0), "vgs_mobbing": (0.0, 42.9), "vgs_deltakelse": (5.0, 100.0)},
    # 11.4 punkt 20
    "minste_antall_svar": 6,
    # avsnitt 5 og 11.4 punkt 41
    "gamle_fylkeskoder": {"30": ["2021-22", "2022-23"], "38": ["2021-22", "2022-23"], "54": ["2021-22", "2022-23"]},
    # 11.4 punkt 19: skole-trinn i Norge med deltakelsestall, uten trivseltall, uten mobbetall
    "skoletrinn_siste": ("2026-27", {"gs": (7438, 1182, 3383), "vgs": (1111, 21, 148)}),
    # avsnitt 10.6 og 11.4 punkt 20 og 21: skoler med tall (med utlandet), under 10 svar, under 20 svar,
    # ulike verdier, laveste, høyeste, flest skoler på samme verdi
    "trivsel_siste": ("2026-27", {"7": (1649, 147, 507, 21, 2.6, 4.7, 276), "10": (914, 67, 229, 19, 2.9, 4.7, 170),
                                  "vg1": (389, 1, 10, 14, 3.5, 4.9, 103)}),
    # avsnitt 10.5 og 11.4 punkt 45
    "vg1_program": ("2026-27", {"begge": 210, "bare_sfb": 103, "bare_yrk": 60, "bare_samlet": 18, "ingen": 11}),
    # 11.4 punkt 27
    "uten_rad": {"2026-27": ["974601982", "994665995"]},
    # avsnitt 10.2–10.5: skoler i Norge per indikator, trinn og skoleår, som
    # år:rad/tall/«*» i verdien/tom verdi/rad i utlandet/tall i utlandet. «-» er ikke oppgitt.
    "dekning": {
        ('eu.deltakelse', '10'): "2021-22:1111/1111/0/0/8/8 2022-23:1113/1113/0/0/8/8 2023-24:1130/1130/0/0/8/8 2024-25:1110/1110/0/0/7/7 2025-26:1072/1072/0/0/6/6 2026-27:1096/1096/0/0/7/7",
        ('eu.deltakelse', '5'): "2026-27:1286/1286/0/-/-/-",
        ('eu.deltakelse', '6'): "2026-27:1420/1420/0/-/-/-",
        ('eu.deltakelse', '7'): "2021-22:2045/2045/0/0/8/8 2022-23:2058/2058/0/0/9/9 2023-24:2060/2060/0/0/7/7 2024-25:1994/1994/0/0/7/7 2025-26:1937/1937/0/0/7/7 2026-27:1974/1974/0/0/8/8",
        ('eu.deltakelse', '8'): "2026-27:829/829/0/-/-/-",
        ('eu.deltakelse', '9'): "2026-27:833/833/0/-/-/-",
        ('eu.deltakelse', 'vg1'): "2021-22:403/403/0/0/3/3 2022-23:408/408/0/0/3/3 2023-24:406/406/0/0/3/3 2024-25:400/400/0/0/3/3 2025-26:391/391/0/0/2/2 2026-27:399/399/0/0/3/3",
        ('eu.deltakelse', 'vg2'): "2026-27:364/364/0/-/-/-",
        ('eu.deltakelse', 'vg3'): "2026-27:348/348/0/-/-/-",
        ('eu.elevdemokrati', '10'): "2026-27:1095/911/182/2/-/-",
        ('eu.elevdemokrati', '7'): "2026-27:1973/1656/316/1/-/-",
        ('eu.elevdemokrati', 'vg1'): "2026-27:399/392/7/0/-/-",
        ('eu.faglig_utfordring', '10'): "2026-27:1095/878/217/0/-/-",
        ('eu.faglig_utfordring', '7'): "2026-27:1973/1632/341/0/-/-",
        ('eu.faglig_utfordring', 'vg1'): "2026-27:399/386/13/0/-/-",
        ('eu.felles_regler', '10'): "2026-27:1095/916/178/1/-/-",
        ('eu.felles_regler', '7'): "2026-27:1973/1664/309/0/-/-",
        ('eu.felles_regler', 'vg1'): "2026-27:399/392/7/0/-/-",
        ('eu.laeringskultur', '10'): "2026-27:1095/919/176/0/-/-",
        ('eu.laeringskultur', '7'): "2026-27:1973/1663/310/0/-/-",
        ('eu.laeringskultur', 'vg1'): "2026-27:399/390/9/0/-/-",
        ('eu.mestring', '10'): "2021-22:1111/869/236/6/8/3 2022-23:1113/883/222/8/8/5 2023-24:1130/909/212/9/8/5 2024-25:1110/918/184/8/7/5 2025-26:1072/876/185/11/6/4 2026-27:1095/885/197/13/7/5",
        ('eu.mestring', '5'): "2026-27:1286/1085/196/-/-/-",
        ('eu.mestring', '6'): "2026-27:1419/1210/206/-/-/-",
        ('eu.mestring', '7'): "2021-22:2045/1651/383/11/8/3 2022-23:2058/1607/432/19/9/6 2023-24:2060/1638/411/11/7/5 2024-25:1993/1637/343/13/7/4 2025-26:1937/1579/339/19/7/4 2026-27:1973/1608/352/13/8/5",
        ('eu.mestring', '8'): "2026-27:829/690/137/-/-/-",
        ('eu.mestring', '9'): "2026-27:833/704/124/-/-/-",
        ('eu.mestring', 'vg1'): "2021-22:403/365/38/0/3/3 2022-23:408/377/31/0/3/3 2023-24:406/389/17/0/3/3 2024-25:400/382/18/0/3/3 2025-26:391/385/6/0/2/2 2026-27:399/392/7/0/3/3",
        ('eu.mestring', 'vg1.SFB'): "2026-27:334/319/15/-/-/-",
        ('eu.mestring', 'vg1.YRK'): "2026-27:295/281/14/-/-/-",
        ('eu.mestring', 'vg2'): "2026-27:364/354/10/-/-/-",
        ('eu.mestring', 'vg3'): "2026-27:348/342/6/-/-/-",
        ('eu.mobbing', '10'): "2021-22:1111/190/921/0/8/0 2022-23:1112/244/868/0/8/0 2023-24:1130/551/579/0/8/3 2024-25:1110/622/488/0/7/1 2025-26:1072/617/455/0/6/3 2026-27:1095/611/484/0/7/4",
        ('eu.mobbing', '5'): "2026-27:1285/710/575/-/-/-",
        ('eu.mobbing', '6'): "2026-27:1419/764/655/-/-/-",
        ('eu.mobbing', '7'): "2021-22:2045/279/1766/0/8/0 2022-23:2058/373/1685/0/9/1 2023-24:2060/1014/1046/0/7/1 2024-25:1993/1043/950/0/7/3 2025-26:1937/1000/937/0/7/0 2026-27:1973/974/999/0/8/0",
        ('eu.mobbing', '8'): "2026-27:829/490/339/-/-/-",
        ('eu.mobbing', '9'): "2026-27:833/506/327/-/-/-",
        ('eu.mobbing', 'vg1'): "2021-22:403/143/260/0/3/0 2022-23:408/183/225/0/3/0 2023-24:406/288/118/0/3/0 2024-25:400/346/54/0/3/1 2025-26:391/349/42/0/2/0 2026-27:399/342/57/0/3/1",
        ('eu.mobbing', 'vg1.SFB'): "2026-27:334/274/60/-/-/-",
        ('eu.mobbing', 'vg1.YRK'): "2026-27:295/242/53/-/-/-",
        ('eu.mobbing', 'vg2'): "2026-27:364/321/43/-/-/-",
        ('eu.mobbing', 'vg3'): "2026-27:348/300/48/-/-/-",
        ('eu.motivasjon', '10'): "2021-22:1111/888/223/0/8/4 2022-23:1113/917/196/0/8/5 2023-24:1130/929/201/0/8/5 2024-25:1110/957/153/0/7/5 2025-26:1072/915/157/0/6/6 2026-27:1095/923/172/0/7/5",
        ('eu.motivasjon', '5'): "2026-27:1286/1101/185/-/-/-",
        ('eu.motivasjon', '6'): "2026-27:1420/1230/189/-/-/-",
        ('eu.motivasjon', '7'): "2021-22:2045/1699/346/0/8/4 2022-23:2058/1665/393/0/9/6 2023-24:2060/1694/366/0/7/5 2024-25:1993/1683/308/2/7/4 2025-26:1937/1638/299/0/7/4 2026-27:1973/1671/301/1/8/6",
        ('eu.motivasjon', '8'): "2026-27:829/715/114/-/-/-",
        ('eu.motivasjon', '9'): "2026-27:833/725/108/-/-/-",
        ('eu.motivasjon', 'vg1'): "2021-22:403/373/30/0/3/3 2022-23:408/374/34/0/3/3 2023-24:406/390/16/0/3/3 2024-25:400/384/16/0/3/3 2025-26:391/385/6/0/2/2 2026-27:399/392/7/0/3/3",
        ('eu.motivasjon', 'vg1.SFB'): "2026-27:334/320/14/-/-/-",
        ('eu.motivasjon', 'vg1.YRK'): "2026-27:295/284/11/-/-/-",
        ('eu.motivasjon', 'vg2'): "2026-27:364/360/4/-/-/-",
        ('eu.motivasjon', 'vg3'): "2026-27:348/348/0/-/-/-",
        ('eu.stotte_hjemmefra', '10'): "2026-27:1095/909/182/4/-/-",
        ('eu.stotte_hjemmefra', '7'): "2026-27:1973/1646/324/3/-/-",
        ('eu.stotte_hjemmefra', 'vg1'): "2026-27:399/392/7/0/-/-",
        ('eu.stotte_laerer', '10'): "2021-22:1111/883/228/0/8/4 2022-23:1113/910/201/2/8/5 2023-24:1130/926/204/0/8/5 2024-25:1110/938/172/0/7/5 2025-26:1072/909/161/2/6/6 2026-27:1095/919/176/0/7/5",
        ('eu.stotte_laerer', '5'): "2026-27:1286/1096/188/-/-/-",
        ('eu.stotte_laerer', '6'): "2026-27:1419/1223/195/-/-/-",
        ('eu.stotte_laerer', '7'): "2021-22:2045/1684/359/2/8/4 2022-23:2058/1657/400/1/9/6 2023-24:2060/1687/373/0/7/5 2024-25:1993/1684/309/0/7/4 2025-26:1937/1634/303/0/7/4 2026-27:1973/1663/309/1/8/6",
        ('eu.stotte_laerer', '8'): "2026-27:829/713/116/-/-/-",
        ('eu.stotte_laerer', '9'): "2026-27:833/721/112/-/-/-",
        ('eu.stotte_laerer', 'vg1'): "2021-22:403/372/31/0/3/3 2022-23:408/376/32/0/3/3 2023-24:406/390/16/0/3/3 2024-25:400/384/16/0/3/3 2025-26:391/387/4/0/2/2 2026-27:399/392/7/0/3/3",
        ('eu.stotte_laerer', 'vg1.SFB'): "2026-27:334/320/14/-/-/-",
        ('eu.stotte_laerer', 'vg1.YRK'): "2026-27:295/284/11/-/-/-",
        ('eu.stotte_laerer', 'vg2'): "2026-27:364/360/4/-/-/-",
        ('eu.stotte_laerer', 'vg3'): "2026-27:348/348/0/-/-/-",
        ('eu.trivsel', '10'): "2021-22:1111/869/242/0/8/4 2022-23:1113/909/204/0/8/5 2023-24:1130/920/210/0/8/5 2024-25:1110/921/189/0/7/5 2025-26:1072/900/172/0/6/6 2026-27:1095/910/185/0/7/4",
        ('eu.trivsel', '5'): "2026-27:1286/1074/212/-/-/-",
        ('eu.trivsel', '6'): "2026-27:1420/1209/211/-/-/-",
        ('eu.trivsel', '7'): "2021-22:2045/1665/380/0/8/4 2022-23:2058/1627/431/0/9/6 2023-24:2060/1669/391/0/7/5 2024-25:1993/1651/342/0/7/4 2025-26:1937/1596/341/0/7/4 2026-27:1973/1643/330/0/8/6",
        ('eu.trivsel', '8'): "2026-27:829/701/128/-/-/-",
        ('eu.trivsel', '9'): "2026-27:833/719/114/-/-/-",
        ('eu.trivsel', 'vg1'): "2021-22:403/366/37/0/3/3 2022-23:408/374/34/0/3/3 2023-24:406/386/20/0/3/3 2024-25:400/384/16/0/3/3 2025-26:391/385/6/0/2/2 2026-27:399/386/13/0/3/3",
        ('eu.trivsel', 'vg1.SFB'): "2026-27:334/310/24/-/-/-",
        ('eu.trivsel', 'vg1.YRK'): "2026-27:295/270/25/-/-/-",
        ('eu.trivsel', 'vg2'): "2026-27:364/358/6/-/-/-",
        ('eu.trivsel', 'vg3'): "2026-27:348/346/2/-/-/-",
        ('eu.veiledning_ungdomsskolen', '10'): "2026-27:1094/901/193/0/-/-",
        ('eu.veiledning_vgs', 'vg1'): "2026-27:399/392/7/0/-/-",
        ('eu.vurdering_for_laering', '10'): "2026-27:1095/900/193/2/-/-",
        ('eu.vurdering_for_laering', '7'): "2026-27:1973/1632/337/4/-/-",
        ('eu.vurdering_for_laering', 'vg1'): "2026-27:399/390/9/0/-/-",
    },
}


if __name__ == "__main__":
    sys.exit(main())
