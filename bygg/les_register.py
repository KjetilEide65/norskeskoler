#!/usr/bin/env python3
"""Leser Nasjonalt skoleregister (NSR) og kommuneinndelingen til mellomlager/register/.

    python3 -I bygg/les_register.py              skriver til mellomlager/
    python3 -I bygg/les_register.py --ut <mappe> skriver til en annen mappe

Avslutter med 0 når alt er skrevet og alle kontroller er i orden, 1 når leseren stoppet uten å
skrive noe (STOPPET: ... på stderr), og 2 når filene er skrevet, men en kontroll har avvik
(se «Kontroller» i rapporten).

Ingen nettkall. Leser bare lagrede svar, og kontrollerer hver fil mot manifestet (sha256 og
bytetall) før den brukes:
    raadata/nsr/       enhetslisten (enheter_side*.json), kategorilistene (skolekategori_*.json),
                       kodelistene (kodeliste_*.json) og enkeltoppslagene (enhet/ og enhet_renset/)
    raadata/kommuner/  Kartverkets kommuner og fylker, og Udirs NXR med historikk og KOSTRA-grupper
    raadata/eu/grunnskole/151_*.csv og raadata/eu/vgs/243_*.csv
                       Elevundersøkelsens to deltakelsestabeller, bare for å kontrollere de gamle
                       kommunekodene og sammenligne skolene der med registeret (nivå, sted og hvem
                       som mangler). Ingenting herfra skrives til registeret, og kontrollen hoppes
                       over når filene mangler.
Geonorge-filene brukes ikke.

Skriver:
    mellomlager/register/skoler.json
    mellomlager/register/kommuner.json
    mellomlager/register/fylker.json
    mellomlager/rapport/register.md
Lik inndata gir like byte. Ingen fil har dato for kjøringen, bare når rådataene ble hentet.

NSR er eneste kilde for hvilke skoler som finnes, og for navn, sted og eier.

FORMEN PÅ FILENE

skoler.json
    {"kilde": {...}, "kodelister": {...}, "forbehold": {...}, "skoler": [...], "utenfor": [...],
     "ikke_aktive": [...]}
  kilde       hva som er lest, og når det ble hentet ifølge manifestet
  kodelister  {"kategori": {kode: navn}, "maalform": {kode: navn}, "relasjonstype": {kode: navn},
               "flagg": {kode: forklaring}}
  forbehold   {felt: tekst} med det en som bruker feltet, må vite. Teksten står i FORBEHOLD og
              gjentas i rapporten.
  skoler      alle enheter som er aktive i NSR og har skolekategori 1 (Grunnskole) eller
              2 (Videregående skole), sortert på orgnr. Én post per skole:
    orgnr          tekst: ni siffer, eller «U» + åtte siffer for norske skoler i utlandet uten
                   norsk organisasjonsnummer. Mellomformatets enhet godtar bare ni siffer, så tall
                   for U-numrene kan ikke stå i tall/.
    navn           tekst, uten mellomrom i endene, ellers slik NSR skriver det. Ikke entydig:
                   samme navn finnes på flere skoler, også i samme kommune. NSRs felt
                   Karakteristikk (et tillegg til navnet) er ikke med.
    grunnskole     true/false (kategori 1)
    videregaende   true/false (kategori 2)
    kategorier     [{"kode": "1", "navn": "Grunnskole"}, ...] alle kategoriene enheten har
    spesialskole   true/false (NSRs ErSpesialskole, lik kategori 12)
    utland         true/false (kategori 14, eller kommune 2599 / fylke 25)
    svalbard       true/false (kommune 2100 / fylke 21)
    eierform       "O" offentlig eller "P" privat
    eier           {"orgnr": tekst, "navn": tekst} fra relasjonen «Eierstruktur», eller null
    kommune        tekst, fire siffer, slik NSR har den i dag
    fylke          tekst, to siffer
    adr            {"gate": tekst|null, "postnr": tekst|null, "sted": tekst|null, "land": tekst|null}
                   fra besøksadressen, eller null når alt mangler. Postadressen brukes aldri.
                   Gateadressen deles i ledd på komma, semikolon og linjeskift, og hvert ledd
                   kuttes fra og med et ord som innleder et personnavn: «c/o», «v/», «att»,
                   «attn», «kontakt», «kontaktperson», «ved», og titlene «rektor», «styrer»,
                   «inspektør» og ord som slutter på «leder» (ADRESSEMARKORER). «ved» regnes ikke
                   når leddet bare er «ved», ett ord og et husnummer («Ved Elva 3»), og en tittel
                   regnes ikke når den står rett foran ett navn i genitiv og et gateord («Rektor
                   Eksempels gate 9»). Ellers kuttes leddet, også om det da blir borte en adresse.
                   Et personnavn uten noe slikt ord foran fanges ikke av regelen. Derfor har
                   kontroll/test_register.py en gjennomlest liste over ledd uten siffer.
    pos            [breddegrad, lengdegrad] eller null. 0,0 og punkter utenfor 57–81° nord og
                   4–33° øst er null.
    nett           tekst som begynner med http:// eller https://, eller null. NSRs adresse med
                   https:// foran når den mangler. Forkastet: krøllalfa, mellomrom, «~» i adressen
                   eller «home» som eget ledd i vertsnavnet (brukerområde hos en nettleverandør),
                   og vertsnavn som ikke er et domenenavn. Sti og spørrestreng beholdes.
                   Adressen er ikke prøvd mot nettet.
    maalform       "B" eller "N", eller null
    trinn          {"fra": tall|null, "til": tall|null, "gs": [fra, til]|null, "vgs": [fra, til]|null}
                   eller null når NSR ikke oppgir noe trinn. gs og vgs er de to trinnparene NSR
                   oppgir (1–10 og 11–13), urørt. NSR fører grunnskoletrinn på noen videregående
                   skoler og omvendt, så fra og til er laveste og høyeste trinn bare i parene som
                   passer med kategoriene: gs når grunnskole er sann, vgs når videregaende er sann.
                   De er null når ingen av parene passer. For enhetene under utenfor, som har
                   verken kategori 1 eller 2, regnes begge parene.
    elevtall_nsr   heltall eller null, slik NSR oppgir det. Tallet ser ut til å gjelde elever i
                   grunnskoleopplæring (antatt), og er ikke skolens størrelse for en enhet som ikke
                   er grunnskole. Nesten alle videregående skoler har null.
    ansatte_nsr    heltall eller null
    godkjenning    {"status": "Drift"|"LagtNed", "lov": tekst} eller null
    foreldre       [{"orgnr": tekst, "type": {"kode": "1", "navn": "Eierstruktur"}}, ...]
    barn           samme form som foreldre (tom for alle i dagens data)
    flagg          [{"kode": tekst, "kilde": "nsr"|"navn"|"nsr+navn", "grunn": tekst}, ...]
                   merker for enheter som trolig ikke er vanlige skoler. «nsr» betyr at et felt i
                   NSR ligger bak, «navn» at bare et navnemønster gjør det. Kodene står i FLAGG.
                   Flaggene er en nedre grense: en enhet uten flagg kan være noe annet enn en
                   vanlig skole.
  utenfor     aktive enheter i kategori 32 (Grunnopplæring) som verken har kategori 1 eller 2
              (spesialskoler). De er ikke skoler i dette registeret, men står her med de samme
              feltene som skolene, så tall på dem kan forklares, og så de kan tas med senere uten
              å lese NSR på nytt. grunnskole og videregaende er false for alle.
  ikke_aktive enheter som ikke lenger er aktive i NSR, og som har kategori 1, 2 eller 32, sortert
              på orgnr. Bare det enhetslisten har:
    orgnr, navn    som over. navn er null hvis det inneholder «c/o» eller «v/» (ingen i dag)
    grunnskole, videregaende, spesialskole   true/false (kategori 1, 2 og 12)
    kommune, fylke tekst slik enhetslisten har dem, eller null. Kommunen kan være et nummer som
                   har gått ut, også før 2019, og står da ikke alltid i kommuner.json.
              Listen er til for å forklare tall som står på en nedlagt skole. Enheter som ikke er
              aktive og bare har kategori 4 (Privat eiet), er med vilje ikke med.

kommuner.json
    {"kilde": {...}, "kommuner": [...], "gamle": {...}}
  kommuner    dagens kommuner sortert på nummer, pluss Svalbard når skoler ligger der:
    nr           tekst, fire siffer
    navn         norsk navn (Kartverkets kommunenavnNorsk)
    andreNavn    [{"navn": tekst, "sprak": "nordsamisk"|"sørsamisk"|"lulesamisk"|"kvensk"}, ...]
    fylke        tekst, to siffer
    kostragruppe {"kode": heltall, "navn": tekst} eller null
    merke        null for vanlige kommuner, "svalbard" for 2100
  gamle       {"<gammelt nr>": {"navn", "gyldig_til", "neste", "til", "type"}} for hvert
              kommunenummer som har gått ut fra og med 2019 (siste gyldige dag 2018-12-31 eller
              senere). Særkoder som ikke er kommuner (områder på Svalbard og lignende) er ikke med.
    navn         navnet NXR har på den siste perioden nummeret gjaldt. Noen er satt sammen av
                 flere språk med « - » mellom, og noen har fylket i parentes. Til forklaring, ikke
                 til oppslag.
    gyldig_til   siste dag nummeret gjaldt (ÅÅÅÅ-MM-DD)
    neste        numrene som overtok direkte
    til          dagens numre nummeret ender i, når NXRs arvtakere følges helt fram
    type         "en-til-en" (ett nummer, og ingen andre kommuner kom til på veien),
                 "sammenslaatt" (ett nummer, sammen med andre kommuner) eller "delt" (flere numre)

fylker.json
    {"kilde": {...}, "fylker": [...], "gamle": {...}}
  fylker      [{"nr", "navn", "andreNavn": [{"navn": tekst, "sprak": null}, ...], "merke"}]
              dagens fylker, pluss Svalbard (merke "svalbard") når skoler ligger der. NXR oppgir
              ikke hvilket språk de andre navnene er på, så sprak er null.
  gamle       som for kommuner, for alle utgåtte fylkesnumre NXR har, uansett år
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import re
import sys
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bygg import mellom  # noqa: E402

ROT = Path(__file__).resolve().parent.parent
RAA = ROT / "raadata"
NAVN = "register"

KATEGORILISTER = ("1", "2", "12", "14", "32")
KODELISTER = ("skolekategorier", "maalformer", "organisasjonsformer", "utgaattyper", "relasjonstyper",
              "naeringskoder")
KAT_GRUNNSKOLE, KAT_VIDEREGAENDE = "1", "2"
KAT_FYLKESKOMMUNAL, KAT_VOKSENSENTER, KAT_SPESIAL, KAT_UTLAND, KAT_VOKSEN_GS, KAT_GRUNNOPPL = \
    "6", "10", "12", "14", "25", "32"
VENTEDE_KATEGORINAVN = {"1": "Grunnskole", "2": "Videregående skole", "6": "Fylkeskommunal",
                        "10": "Voksenopplæringssenter", "12": "Spesialskole", "14": "Norsk skole i utlandet",
                        "25": "Voksenopplæring på grunnskolens område", "32": "Grunnopplæring"}
REL_EIER = "1"
KOMMUNE_SVALBARD, FYLKE_SVALBARD = "2100", "21"
KOMMUNE_UTLAND, FYLKE_UTLAND = "2599", "25"
NAERING_VOKSEN = "85.593"
NAERING_STOTTE = "85.699"
# Elevundersøkelsens deltakelsestabeller: (nivå i registeret, mappe under raadata/eu/, tabell,
# EnhetNivaa på skoleradene). Grunnskolen har 1 land, 2 fylke, 3 kommune, 4 skole. Videregående
# har ikke kommunenivå, så skolene står på 3.
EU_TABELLER = (("grunnskole", "grunnskole", "151", "4"), ("videregaende", "vgs", "243", "3"))
EU_SAMLEKODE = "0000"
NIVAANAVN = {"grunnskole": "grunnskole", "videregaende": "videregående"}

# Norge med Svalbard, omtrent. Punkter utenfor regnes som manglende koordinat.
BREDDE = (57.0, 81.0)
LENGDE = (4.0, 33.0)
# Slingringsmonn i grader når et punkt sammenlignes med kommunens avgrensningsboks.
BOKSMARGIN = 0.02

FLAGG = {
    "voksenopplaering": "Voksenopplæring",
    "nettskole": "Nettskole",
    "eksamenskontor": "Eksamenskontor eller privatistkontor",
    "fengselsundervisning": "Undervisning i fengsel",
    "sykehusskole": "Sykehusskole",
    "spesialskole": "Spesialskole",
    "utland": "Norsk skole i utlandet",
    "internasjonal_skole": "Internasjonal skole",
    "godkjenning_lagt_ned": "Privatskolegodkjenningen står som «LagtNed» i NSR",
    "ingen_elever": "Grunnskole der NSR har elevtall 0 eller ikke oppgir elevtall",
    "privatskole_kap6a": "Godkjent etter privatskoleloven kapittel 6A (tillegg til listen i oppdraget)",
    "fylkeskommunal_grunnskole": "Grunnskole drevet av fylkeskommunen (tillegg til listen i oppdraget)",
}
# Navnemønstrene er bare et tillegg til NSRs egne felt. De leses uten hensyn til store og små bokstaver.
NAVNEMONSTER = {
    "voksenopplaering": ("voksenoppl", "vaksenoppl", r"\bvo\b", r"\bkarriere\b"),
    "nettskole": ("nettsk[ou]le",),
    "eksamenskontor": ("eksamenskontor", "privatist"),
    "fengselsundervisning": ("fengsel", "fengsl"),
    "sykehusskole": ("sykehus", "sjukehus", "hospital"),
    "spesialskole": ("spesial",),
    "internasjonal_skole": ("international", "internasjonal"),
}
_NAVNEMONSTER = {kode: [(m, re.compile(m, re.IGNORECASE)) for m in monstre]
                 for kode, monstre in NAVNEMONSTER.items()}

# Det en som bruker filene, må vite om feltene. Teksten står i skoler.json («forbehold») og i
# rapporten, så den følger dataene. Tallene bak står i rapporten.
FORBEHOLD = {
    "orgnr": "Norske skoler i utlandet uten norsk organisasjonsnummer har «U» + åtte siffer. Mellomformatets enhet "
             "godtar bare ni siffer, så tall for disse skolene kan ikke stå i tall/.",
    "navn": "Navnet er NSRs, urørt bortsett fra mellomrom i endene. Samme navn finnes på flere skoler, også i samme "
            "kommune. Vis kommunen sammen med navnet, og skill like navn med organisasjonsnummer eller adresse.",
    "kommune": "Kommune og fylke er der NSR har skolen i dag. Andre kilder kan føre skolen på kommunen eller fylket "
               "den lå i det året tallet gjelder. Noen kommuner har samme navn, så vis fylket der navnet ikke er entydig.",
    "adr": "Besøksadressen slik NSR har den. Ledd som innleder et personnavn («c/o», «v/», «att», «ved rektor» og "
           "lignende), er fjernet. Ingen annen adresse enn besøksadressen er lest.",
    "pos": "NSRs koordinat. 0,0 og punkter utenfor Norge med Svalbard er null. Koordinaten er ikke rettet.",
    "nett": "Adressen er NSRs og er ikke prøvd mot nettet. NSR skriver den uten http:// eller https://, så https:// "
            "er lagt foran. Mange peker på en underside hos kommunen. Vis lenken som «nettadresse ifølge NSR».",
    "trinn": "gs og vgs er NSRs to trinnpar, urørt. NSR fører grunnskoletrinn på noen videregående skoler og omvendt. "
             "fra og til regnes bare av parene som passer med kategoriene, og er null når ingen av dem gjør det. Bruk gs "
             "bare når grunnskole er sann, og vgs bare når videregaende er sann. fra–til kan dekke et trinn skolen ikke "
             "har når det er et hull mellom parene. Hvilke trinn skolen har elever på, står i elevtallene fra "
             "statistikkbanken, ikke her.",
    "elevtall_nsr": "NSRs elevtall ser ut til å gjelde elever i grunnskoleopplæring (antatt, ikke bekreftet av kilden). "
                    "De aller fleste videregående skoler har null. For en enhet som ikke er grunnskole, er tallet ikke "
                    "skolens størrelse og skal ikke vises som det. Der det vises, heter det «elever i grunnskolen "
                    "ifølge NSR». Elevtall for videregående hentes fra statistikkbanken. Null betyr at NSR ikke oppgir "
                    "noe tall, 0 at NSR oppgir 0.",
    "flagg": "Flaggene er en nedre grense. En enhet uten flagg kan likevel være noe annet enn en vanlig skole. Hold "
             "skoler uten tall utenfor sammenligninger på grunnlag av tallene selv, ikke bare flaggene.",
    "utenfor": "Aktive enheter i kategori 32 uten kategori 1 eller 2. De er ikke skoler i dette registeret.",
    "ikke_aktive": "Enheter som ikke lenger er aktive i NSR, og som har kategori 1, 2 eller 32. Bare navn, nivå og sted "
                   "fra enhetslisten. Kommunen kan være et nummer som har gått ut, også før 2019. Listen er til for å "
                   "forklare tall som står på en enhet uten post i skoler. Enhetene er ikke skoler i dette registeret.",
}

SPRAK = {"Northern Sami": "nordsamisk", "Southern Sami": "sørsamisk", "Lule Sami": "lulesamisk",
         "Kven Finnish": "kvensk"}
# Toppdomener som godtas i en nettadresse. Andre forkastes og telles i rapporten.
TOPPDOMENER = frozenset("no com net org info eu uk es be se dk de fr fi ke".split())

_ORGNR = re.compile(r"\d{9}")
_UNR = re.compile(r"U\d{8}")
_LEDDSKILLE = re.compile(r"[,;\r\n]+")
_SKJEMA = re.compile(r"https?://", re.IGNORECASE)
_VERTSLEDD = re.compile(r"[^\W_](?:[^\W_]|-)*", re.UNICODE)

# Ord som innleder et personnavn i en besøksadresse. Leddet kuttes der ordet står.
#   sterk   står aldri i et gatenavn: «c/o», «v/», «att», «attn», «kontakt», «kontaktperson»
#   ved     «ved rektor ...» og «ved Kari Eksempel». «Ved Elva 3» er en adresse og beholdes.
#   tittel  «rektor Kari Eksempel». «Rektor Eksempels gate 9» er en adresse og beholdes.
# Alle leses som hele ord, uten hensyn til store og små bokstaver.
ADRESSEMARKORER = {
    "sterk": ("c/o", "v/", "att", "attn", "kontakt", "kontaktperson"),
    "ved": ("ved",),
    "tittel": ("rektor", "styrer", "inspektør", "leder og sammensetninger som slutter på «leder»"),
}
_MARKOR = re.compile(
    r"(?<!\w)(?:"
    r"(?P<sterk>c/o|v/|attn?(?!\w)[.:]?|kontakt(?:person)?(?!\w):?)"
    r"|(?P<ved>ved(?!\w))"
    r"|(?P<tittel>(?:rektor|styrer|inspektør|(?:daglig\s+)?[^\W\d_]*leder)(?!\w))"
    r")", re.IGNORECASE)
# Etter en tittel: ett til tre navn der det siste står i genitiv, fulgt av et gateord.
_GATE_ETTER_TITTEL = re.compile(
    r"\w+\s+[^\W\d_][\w\-]*s\s+"
    r"(?:gate|gata|gt|vei|veg|veien|vegen|vn|v|plass|plassen|pl|allé|alle|sti|stien|tun|tunet|bakke|bakken|kai|kaia|brygge)"
    r"(?!\w)", re.IGNORECASE)
# «ved», ett ord og et husnummer, og ikke noe mer: et stedsnavn som «Ved Elva 3».
_VED_STED = re.compile(r"\s+[^\W\d_][\w\-]*\s+\d+\s?[^\W\d_]?", re.UNICODE)
# I et navn (ikke en adresse) regnes bare «c/o» og «v/». «ved» er vanlig i skolenavn.
_NAVNEMARKOR = re.compile(r"(?<!\w)(?:c/o|v/)", re.IGNORECASE)


class LeseFeil(Exception):
    """Rådataene har en form eller et innhold leseren ikke kan gå god for."""


class PersonvernFeil(LeseFeil):
    """Noe som skulle skrives ut, inneholder krøllalfa."""


# ---------------------------------------------------------------- rådata og manifest

class Logg:
    """Teller det som forkastes eller rettes, og husker hvilke enheter det gjaldt."""

    def __init__(self):
        self.antall = Counter()
        self.enheter = {}

    def tell(self, hva, orgnr=None):
        self.antall[hva] += 1
        if orgnr is not None:
            self.enheter.setdefault(hva, []).append(orgnr)

    def hvem(self, hva):
        return sorted(self.enheter.get(hva, []))


class Raa:
    """Leser lagrede svar fra én kilde og kontrollerer dem mot manifestet."""

    def __init__(self, kilde, rot=None):
        self.kilde = kilde
        self.mappe = Path(RAA if rot is None else rot) / kilde
        sti = self.mappe / "manifest.jsonl"
        if not sti.exists():
            raise LeseFeil(f"manifestet mangler: {sti}")
        self.manifest = {}
        for linje in sti.read_text(encoding="utf-8").splitlines():
            if linje.strip():
                post = json.loads(linje)
                self.manifest[post["fil"]] = post
        self.lest = {}

    def har(self, navn):
        return f"{self.kilde}/{navn}.gz" in self.manifest and (self.mappe / f"{navn}.gz").exists()

    def navn_under(self, mappe):
        """Navnene (uten .gz) manifestet fører i en undermappe, sortert."""
        forstavelse = f"{self.kilde}/{mappe}/"
        return sorted(f[len(self.kilde) + 1:-3] for f in self.manifest if f.startswith(forstavelse))

    def byte(self, navn):
        nokkel = f"{self.kilde}/{navn}.gz"
        post = self.manifest.get(nokkel)
        if post is None:
            raise LeseFeil(f"{nokkel} står ikke i manifestet")
        sti = self.mappe / f"{navn}.gz"
        if not sti.exists():
            raise LeseFeil(f"{nokkel} står i manifestet, men filen mangler")
        with gzip.open(sti, "rb") as f:
            data = f.read()
        if len(data) != post["byte"] or hashlib.sha256(data).hexdigest() != post["sha256"]:
            raise LeseFeil(f"{nokkel} stemmer ikke med manifestet (sha256 eller bytetall)")
        self.lest[navn] = post
        return data

    def json(self, navn):
        return json.loads(self.byte(navn).decode("utf-8-sig"))

    def hentet(self):
        """Første og siste hentetidspunkt blant filene som er lest."""
        tider = sorted(p["hentet"] for p in self.lest.values())
        return {"fra": tider[0], "til": tider[-1]} if tider else None


# ---------------------------------------------------------------- felt for felt

def rens_tekst(verdi):
    """Tekst uten mellomrom i endene, eller None når den er tom eller mangler."""
    if not isinstance(verdi, str):
        return None
    verdi = verdi.strip()
    return verdi or None


def kutt_ledd(ledd):
    """Ett ledd av en gateadresse fram til første ord som innleder et personnavn.

    Gir (tekst, kuttet). Ordene står i ADRESSEMARKORER. To unntak, begge med vilje trange:
    «ved» regnes ikke når leddet bare er «ved», ett ord og et husnummer («Ved Elva 3»), og en
    tittel regnes ikke når den står rett foran ett navn i genitiv og et gateord («Rektor
    Eksempels gate 9»). Står det flere ord mellom, kan det like gjerne være et personnavn foran
    en gateadresse, og da kuttes leddet. Heller en adresse for lite enn et navn for mye:
    hvert kutt logges, så rapporten viser hvilke enheter det gjelder.
    """
    for treff in _MARKOR.finditer(ledd):
        if treff.lastgroup == "tittel" and _GATE_ETTER_TITTEL.match(ledd, treff.start()):
            continue
        if treff.lastgroup == "ved" and treff.start() == 0 and _VED_STED.fullmatch(ledd, treff.end()):
            continue
        return ledd[:treff.start()].rstrip(" \t-–:(/"), True
    return ledd, False


def rens_gate(gate):
    """Gateadressen uten ledd som innleder et personnavn. Gir (gate eller None, fjernet).

    Adressen deles i ledd på komma, semikolon og linjeskift, og hvert ledd kuttes med
    kutt_ledd(). En adresse der ingenting kuttes, og som ikke har linjeskift, gis uendret.
    """
    if gate is None:
        return None, False
    deler = [kutt_ledd(d.strip()) for d in _LEDDSKILLE.split(gate)]
    fjernet = any(kuttet for _, kuttet in deler)
    if not fjernet and not re.search(r"[\r\n]", gate):
        return gate, False
    return ", ".join(tekst for tekst, _ in deler if tekst) or None, fjernet


def ledd_uten_siffer(gate):
    """Leddene i en gateadresse som ikke har noe siffer, altså ikke noe husnummer.

    De er oftest stedsnavn, men det er også her et personnavn uten «c/o» foran ville havnet.
    kontroll/test_register.py krever at hvert slikt ledd står på en gjennomlest liste.
    """
    if not gate:
        return []
    return [d.strip() for d in _LEDDSKILLE.split(gate) if d.strip() and not re.search(r"\d", d)]


def lag_adresse(beliggenhet):
    """Besøksadressen som {gate, postnr, sted, land}, eller None når alt mangler.

    Ledd (skilt med komma, semikolon eller linjeskift) som begynner med et ord som innleder et
    personnavn («c/o», «v/», «att», «ved rektor» og flere, se ADRESSEMARKORER), fjernes. Står
    ordet inne i et ledd, kuttes leddet der. Gir (adresse, fjernet), der fjernet er sann når
    noe ble tatt bort.
    """
    if not isinstance(beliggenhet, dict):
        return None, False
    gate, fjernet = rens_gate(rens_tekst(beliggenhet.get("Adresse")))
    adresse = {"gate": gate, "postnr": rens_tekst(beliggenhet.get("Postnummer")),
               "sted": rens_tekst(beliggenhet.get("Poststed")), "land": rens_tekst(beliggenhet.get("Land"))}
    if adresse["gate"] is None and adresse["postnr"] is None and adresse["sted"] is None:
        return None, fjernet
    return adresse, fjernet


def lag_pos(koordinat):
    """[breddegrad, lengdegrad] eller None. Gir (pos, grunn), der grunn er None når punktet er godtatt.

    grunn er «mangler», «0,0» eller «utenfor».
    """
    if not isinstance(koordinat, dict):
        return None, "mangler"
    bredde, lengde = koordinat.get("Breddegrad"), koordinat.get("Lengdegrad")
    if not all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in (bredde, lengde)):
        return None, "mangler"
    if bredde == 0 and lengde == 0:
        return None, "0,0"
    if not (BREDDE[0] <= bredde <= BREDDE[1] and LENGDE[0] <= lengde <= LENGDE[1]):
        return None, "utenfor"
    return [bredde, lengde], None


def lag_nett(raa):
    """Nettadressen med http:// eller https:// først, eller None. Gir (adresse, grunn).

    grunn er None for en adresse som er godtatt uendret (bortsett fra https:// foran),
    «rettet» når skråstreker foran er fjernet, og ellers hvorfor feltet er forkastet:
    «tom», «krollalfa», «mellomrom», «brukeromraade», «ikke_domene» eller «toppdomene».
    """
    tekst = rens_tekst(raa)
    if tekst is None:
        return None, "tom"
    if "@" in tekst or "%40" in tekst:
        return None, "krollalfa"
    if re.search(r"\s", tekst):
        return None, "mellomrom"
    grunn = None
    treff = _SKJEMA.match(tekst)
    if treff:
        skjema, rest = treff.group(0).lower(), tekst[treff.end():]
    else:
        skjema, rest = "https://", tekst.lstrip("/")
        if rest != tekst:
            grunn = "rettet"
    vert = re.split(r"[/?#]", rest, maxsplit=1)[0]
    ledd = vert.split(".")
    if "~" in rest or "home" in [l.lower() for l in ledd[:-1]]:
        # Brukerområder hos nettleverandører («home.online.no/~bruker», «www.home.no/bruker»).
        # Brukernavnet kan være et personnavn. Regelen gjelder «home» som eget ledd hvor som helst
        # i vertsnavnet, også når adressen ikke har noe brukernavn.
        return None, "brukeromraade"
    if len(ledd) < 2 or not all(_VERTSLEDD.fullmatch(l) for l in ledd):
        return None, "ikke_domene"
    if ledd[-1].lower() not in TOPPDOMENER:
        return None, "toppdomene"
    return skjema + rest, grunn


def lag_trinn(oppslag, grunnskole=True, videregaende=True):
    """Trinnene slik NSR oppgir dem, eller None når NSR ikke oppgir noen.

    gs og vgs er NSRs to trinnpar, urørt. fra og til er laveste og høyeste trinn i parene som
    passer med enhetens kategorier: grunnskoleparet teller bare når grunnskole er sann, og det
    videregående paret bare når videregaende er sann. En videregående skole som NSR også fører
    med grunnskoletrinn, får dermed fra–til 11–13, ikke 1–13. Passer ingen av parene, er fra og
    til None, og parene står fortsatt i gs og vgs.
    """
    par = {}
    for nokkel, fra, til in (("gs", "SkoletrinnGSFra", "SkoletrinnGSTil"), ("vgs", "SkoletrinnVGSFra", "SkoletrinnVGSTil")):
        a, b = oppslag.get(fra), oppslag.get(til)
        if (a is None) != (b is None):
            raise LeseFeil(f"{oppslag.get('Organisasjonsnummer')}: {fra} og {til} er ikke oppgitt sammen")
        par[nokkel] = None if a is None else [a, b]
    if not par["gs"] and not par["vgs"]:
        return None
    teller = [x for med, p in ((grunnskole, par["gs"]), (videregaende, par["vgs"])) if med and p for x in p]
    return {"fra": min(teller) if teller else None, "til": max(teller) if teller else None,
            "gs": par["gs"], "vgs": par["vgs"]}


def _kategorier(post):
    return [str(k["Id"]) for k in post.get("Skolekategorier") or []]


def _naeringskoder(oppslag):
    """Næringskodene i prioritert rekkefølge."""
    return [n["Kode"] for n in sorted(oppslag.get("Naeringskoder") or [], key=lambda n: n["Prioritet"])]


def _relasjoner(liste):
    ut = []
    for r in liste or []:
        ut.append({"orgnr": r["Enhet"]["Organisasjonsnummer"],
                   "type": {"kode": str(r["Relasjonstype"]["Id"]), "navn": r["Relasjonstype"]["Navn"]}})
    return sorted(ut, key=lambda r: (r["type"]["kode"], r["orgnr"]))


def lag_flagg(skole, oppslag):
    """Merkene for enheter som trolig ikke er vanlige skoler. NSRs felt først, navnemønstre som tillegg."""
    kat = {k["kode"] for k in skole["kategorier"]}
    naering = _naeringskoder(oppslag)
    godkjenning = skole["godkjenning"] or {}
    nsr = {kode: [] for kode in FLAGG}
    navn = {kode: [] for kode in FLAGG}

    if naering[:1] == [NAERING_VOKSEN]:
        nsr["voksenopplaering"].append(f"hovednæringskode {NAERING_VOKSEN} (voksenopplæringssentre mv.)")
    if kat & {KAT_VOKSENSENTER, KAT_VOKSEN_GS} and skole["grunnskole"] and not skole["videregaende"] \
            and not (skole["trinn"] and skole["trinn"]["gs"]):
        nsr["voksenopplaering"].append("kategori " + " og ".join(sorted(kat & {KAT_VOKSENSENTER, KAT_VOKSEN_GS}, key=int))
                                       + " på en grunnskole uten trinn")
    if naering[:1] == [NAERING_STOTTE]:
        nsr["eksamenskontor"].append(f"hovednæringskode {NAERING_STOTTE} (står ikke i NSRs kodeliste)")
    if skole["spesialskole"]:
        nsr["spesialskole"].append(f"kategori {KAT_SPESIAL} Spesialskole")
    if KAT_UTLAND in kat:
        nsr["utland"].append(f"kategori {KAT_UTLAND} Norsk skole i utlandet")
    if skole["kommune"] == KOMMUNE_UTLAND or skole["fylke"] == FYLKE_UTLAND:
        nsr["utland"].append(f"kommune {skole['kommune']} i fylke {skole['fylke']} (utlandet)")
    lov = godkjenning.get("lov") or ""
    if "opplæringsloven" in lov.lower():
        nsr["internasjonal_skole"].append(f"privatskolegodkjenning etter {lov}")
    if godkjenning.get("status") == "LagtNed":
        nsr["godkjenning_lagt_ned"].append("privatskolegodkjenningen har status LagtNed")
    if skole["grunnskole"] and not skole["videregaende"]:
        if skole["elevtall_nsr"] is None:
            nsr["ingen_elever"].append("NSR oppgir ikke elevtall")
        elif skole["elevtall_nsr"] == 0:
            nsr["ingen_elever"].append("NSR oppgir elevtall 0")
    if "6a" in lov.lower():
        nsr["privatskole_kap6a"].append(f"privatskolegodkjenning etter {lov}")
    if skole["grunnskole"] and KAT_FYLKESKOMMUNAL in kat:
        nsr["fylkeskommunal_grunnskole"].append(f"kategori {KAT_GRUNNSKOLE} Grunnskole og {KAT_FYLKESKOMMUNAL} Fylkeskommunal")

    for kode, monstre in _NAVNEMONSTER.items():
        for tekst, monster in monstre:
            if monster.search(skole["navn"]):
                navn[kode].append("navnet treffer mønsteret «" + tekst.replace(r"\b", "") + "»")

    flagg = []
    for kode in FLAGG:
        if nsr[kode] or navn[kode]:
            kilde = "nsr+navn" if nsr[kode] and navn[kode] else "nsr" if nsr[kode] else "navn"
            flagg.append({"kode": kode, "kilde": kilde, "grunn": "; ".join(nsr[kode] + navn[kode])})
    return flagg


def lag_skole(oppslag, logg=None):
    """Én skolepost fra et enkeltoppslag i NSR. logg (Logg) får med hva som ble forkastet."""
    logg = Logg() if logg is None else logg
    orgnr = oppslag["Organisasjonsnummer"]
    kategorier = [{"kode": str(k["Id"]), "navn": k["Navn"]} for k in oppslag.get("Skolekategorier") or []]
    kategorier.sort(key=lambda k: int(k["kode"]))
    koder = {k["kode"] for k in kategorier}
    if oppslag["ErOffentligSkole"] == oppslag["ErPrivatskole"]:
        raise LeseFeil(f"{orgnr}: enheten er ikke entydig offentlig eller privat")
    kommune = oppslag["Kommune"]["Kommunenummer"]
    fylke = oppslag["Fylke"]["Fylkesnummer"]
    if not re.fullmatch(r"\d{4}", kommune or "") or not re.fullmatch(r"\d{2}", fylke or ""):
        raise LeseFeil(f"{orgnr}: kommune eller fylke har feil form")

    eiere = [r for r in oppslag.get("ForeldreRelasjoner") or [] if str(r["Relasjonstype"]["Id"]) == REL_EIER]
    if len(eiere) > 1:
        raise LeseFeil(f"{orgnr}: flere eiere i NSR")
    eier = None
    if eiere:
        eier = {"orgnr": eiere[0]["Enhet"]["Organisasjonsnummer"], "navn": rens_tekst(eiere[0]["Enhet"]["Navn"])}

    adresse, fjernet = lag_adresse(oppslag.get("Beliggenhetsadresse"))
    if fjernet:
        logg.tell("adr: personledd", orgnr)
    if adresse and ledd_uten_siffer(adresse["gate"]):
        logg.tell("adr: ledd uten siffer", orgnr)
    pos, pos_grunn = lag_pos(oppslag.get("Koordinat"))
    if pos_grunn:
        logg.tell(f"pos: {pos_grunn}", orgnr)
    nett, nett_grunn = lag_nett(oppslag.get("Internettadresse"))
    if nett_grunn:
        logg.tell(f"nett: {nett_grunn}", orgnr)

    maalform = (oppslag.get("Maalform") or {}).get("Id") or None
    godkjenning = None
    if oppslag.get("PrivatskoleGodkjenning"):
        g = oppslag["PrivatskoleGodkjenning"]
        godkjenning = {"status": g["GodkjentStatus"], "lov": rens_tekst(g["Godkjenningslov"])}

    er_gs, er_vgs = KAT_GRUNNSKOLE in koder, KAT_VIDEREGAENDE in koder
    # Enhetene utenfor (verken kategori 1 eller 2) har ingen kategori trinnene kan stride mot.
    trinn = lag_trinn(oppslag, er_gs or not er_vgs, er_vgs or not er_gs)

    if rens_tekst(oppslag.get("Karakteristikk")):
        logg.tell("navn: karakteristikk", orgnr)

    skole = {
        "orgnr": orgnr,
        "navn": rens_tekst(oppslag["Navn"]),
        "grunnskole": er_gs,
        "videregaende": er_vgs,
        "kategorier": kategorier,
        "spesialskole": bool(oppslag["ErSpesialskole"]),
        "utland": KAT_UTLAND in koder or kommune == KOMMUNE_UTLAND or fylke == FYLKE_UTLAND,
        "svalbard": kommune == KOMMUNE_SVALBARD or fylke == FYLKE_SVALBARD,
        "eierform": "O" if oppslag["ErOffentligSkole"] else "P",
        "eier": eier,
        "kommune": kommune,
        "fylke": fylke,
        "adr": adresse,
        "pos": pos,
        "nett": nett,
        "maalform": maalform,
        "trinn": trinn,
        "elevtall_nsr": oppslag.get("Elevtall"),
        "ansatte_nsr": oppslag.get("AntallAnsatte"),
        "godkjenning": godkjenning,
        "foreldre": _relasjoner(oppslag.get("ForeldreRelasjoner")),
        "barn": _relasjoner(oppslag.get("BarnRelasjoner")),
    }
    if skole["navn"] is None:
        raise LeseFeil(f"{orgnr}: enheten har ikke navn")
    skole["flagg"] = lag_flagg(skole, oppslag)
    return skole


# ---------------------------------------------------------------- NSR

def _sammenlign_listepost(a, b):
    """Feltene der to korte poster for samme enhet er ulike. Tom streng og null regnes som likt."""
    ulike = []
    for felt in sorted(set(a) | set(b)):
        x, y = a.get(felt), b.get(felt)
        if (x or None) != (y or None):
            ulike.append(felt)
    return ulike


def les_nsr(rot=None):
    """Leser NSR og gir en ordbok med skolene, enhetene utenfor, kodelistene, tellinger og kontroller."""
    raa = Raa("nsr", rot)
    kontroller, avvik = [], []

    kodelister = {}
    for navn in KODELISTER:
        svar = raa.json(f"kodeliste_{navn}.json")
        (liste,) = svar.values()
        kodelister[navn] = liste
    kategorinavn = {str(k["Id"]): k["Navn"] for k in kodelister["skolekategorier"]}
    for kode, ventet in VENTEDE_KATEGORINAVN.items():
        if kategorinavn.get(kode) != ventet:
            raise LeseFeil(f"skolekategori {kode} heter {kategorinavn.get(kode)!r} i kodelisten, ventet {ventet!r}")
    naeringsnavn = {n["Kode"]: n["Navn"] for n in kodelister["naeringskoder"]}
    if "voksenopplæringssentre" not in naeringsnavn.get(NAERING_VOKSEN, ""):
        raise LeseFeil(f"næringskode {NAERING_VOKSEN} er ikke voksenopplæring i kodelisten")
    maalformer = {m["Id"]: m["Navn"] for m in kodelister["maalformer"] if m["Id"]}
    relasjonstyper = {str(r["Id"]): r["Navn"] for r in kodelister["relasjonstyper"]}

    # Enhetslisten
    liste, sider, totalt = [], None, None
    side = 1
    while sider is None or side <= sider:
        svar = raa.json(f"enheter_side{side:02d}.json")
        if svar["Sidenummer"] != side:
            raise LeseFeil(f"enheter_side{side:02d} har sidenummer {svar['Sidenummer']}")
        sider, totalt = svar["AntallSider"], svar["TotaltAntallEnheter"]
        liste += svar["EnhetListe"]
        side += 1
    enheter = {}
    for post in liste:
        orgnr = post["Organisasjonsnummer"]
        if orgnr in enheter:
            raise LeseFeil(f"{orgnr} står to ganger i enhetslisten")
        if not (_ORGNR.fullmatch(orgnr) or _UNR.fullmatch(orgnr)):
            raise LeseFeil("et organisasjonsnummer i enhetslisten har ukjent form")
        enheter[orgnr] = post
    if len(liste) != totalt:
        raise LeseFeil(f"enhetslisten har {len(liste)} poster, registeret oppgir {totalt}")
    aktive = {o: p for o, p in enheter.items() if p["ErAktiv"]}
    kontroller.append(("Enhetslisten er hel", "ok",
                       f"{sider} sider, {_tusen(len(liste))} enheter, likt registerets eget tall; "
                       f"{_tusen(len(aktive))} aktive; "
                       f"{_tusen(sum(1 for o in enheter if _UNR.fullmatch(o)))} med U-nummer"))

    # Flaggene i listen mot kategoriene
    flaggpar = (("ErGrunnskole", "1"), ("ErVideregaaendeSkole", "2"), ("ErSpesialskole", "12"),
                ("ErGrunnopplaering", "32"), ("ErOffentligSkole", "3"), ("ErPrivatskole", "4"))
    ulike = sum(1 for p in aktive.values() for flagg, kode in flaggpar if bool(p[flagg]) != (kode in _kategorier(p)))
    kontroller.append(("NSRs flagg stemmer med kategoriene (aktive enheter)", "ok" if not ulike else "AVVIK",
                       f"{ulike} avvik i {len(flaggpar)} flagg"))
    if ulike:
        avvik.append(f"{ulike} aktive enheter har flagg som ikke stemmer med kategoriene.")

    # Kategorilistene mot enhetslisten
    kat_tekst, kat_ulike = [], 0
    for kode in KATEGORILISTER:
        svar = raa.json(f"skolekategori_{kode}.json")
        poster = svar["EnhetListe"] if isinstance(svar, dict) else svar
        i_kategorilisten = {p["Organisasjonsnummer"]: p for p in poster}
        i_enhetslisten = {o for o, p in enheter.items() if kode in _kategorier(p)}
        if set(i_kategorilisten) != i_enhetslisten or len(poster) != len(i_kategorilisten):
            raise LeseFeil(f"kategorilisten {kode} og enhetslisten har ikke samme enheter")
        for o, p in i_kategorilisten.items():
            if _sammenlign_listepost(p, enheter[o]):
                kat_ulike += 1
        kat_tekst.append(f"{kode}: {_tusen(len(poster))} ({_tusen(sum(1 for o in i_enhetslisten if o in aktive))} aktive)")
    kontroller.append(("Kategorilistene har samme enheter som enhetslisten", "ok" if not kat_ulike else "AVVIK",
                       "; ".join(kat_tekst) + f"; {kat_ulike} poster med ulikt innhold"))
    if kat_ulike:
        avvik.append(f"{kat_ulike} poster i kategorilistene er ulike enhetslisten.")

    # Utvalget
    valgt = sorted(o for o, p in aktive.items() if {KAT_GRUNNSKOLE, KAT_VIDEREGAENDE} & set(_kategorier(p)))
    er_valgt = set(valgt)
    utenfor_nr = sorted(o for o, p in aktive.items() if KAT_GRUNNOPPL in _kategorier(p) and o not in er_valgt)
    er_utenfor = set(utenfor_nr)

    # Enkeltoppslagene
    uroerte = {n.split("/")[1][:-5]: n for n in raa.navn_under("enhet")}
    rensede = {n.split("/")[1][:-5]: n for n in raa.navn_under("enhet_renset")}
    begge = set(uroerte) & set(rensede)
    if begge:
        raise LeseFeil(f"{len(begge)} enheter har både urørt og renset oppslag")
    oppslagsfiler = {**uroerte, **rensede}
    mangler = [o for o in valgt + utenfor_nr if o not in oppslagsfiler]
    if mangler:
        raise LeseFeil(f"{len(mangler)} enheter i utvalget mangler enkeltoppslag, første er {mangler[0]}")
    uventede = sorted(set(oppslagsfiler) - er_valgt - er_utenfor)

    logg, logg_utenfor = Logg(), Logg()
    skoler, utenfor, liste_ulik = [], [], []
    for orgnr in valgt + utenfor_nr:
        oppslag = raa.json(oppslagsfiler[orgnr])
        if oppslag.get("Organisasjonsnummer") != orgnr:
            raise LeseFeil(f"oppslaget for {orgnr} gjelder en annen enhet")
        kort = enheter[orgnr]
        sammen = {"Navn": oppslag["Navn"], "Fylkesnummer": oppslag["Fylke"]["Fylkesnummer"],
                  "Kommunenummer": oppslag["Kommune"]["Kommunenummer"]}
        for felt in ("ErAktiv", "ErSkole", "ErSkoleeier", "ErGrunnskole", "ErVideregaaendeSkole", "ErPrivatskole",
                     "ErOffentligSkole", "ErSpesialskole", "ErGrunnopplaering", "Skolekategorier"):
            sammen[felt] = oppslag[felt]
        if any(sammen[f] != kort[f] for f in sammen):
            liste_ulik.append(orgnr)
        er_skole = bool({KAT_GRUNNSKOLE, KAT_VIDEREGAENDE} & set(_kategorier(oppslag)))
        if not oppslag["ErAktiv"] or er_skole != (orgnr in er_valgt):
            raise LeseFeil(f"{orgnr}: oppslaget og enhetslisten er uenige om enheten er aktiv grunnskole eller videregående skole")
        skole = lag_skole(oppslag, logg if er_skole else logg_utenfor)
        for k in skole["kategorier"]:
            if kategorinavn.get(k["kode"]) != k["navn"]:
                raise LeseFeil(f"{orgnr}: kategori {k['kode']} har et annet navn enn i kodelisten")
        if skole["maalform"] is not None and skole["maalform"] not in maalformer:
            raise LeseFeil(f"{orgnr}: ukjent målform")
        for r in skole["foreldre"] + skole["barn"]:
            if relasjonstyper.get(r["type"]["kode"]) != r["type"]["navn"]:
                raise LeseFeil(f"{orgnr}: relasjonstype {r['type']['kode']} har et annet navn enn i kodelisten")
            if not (_ORGNR.fullmatch(r["orgnr"] or "") or _UNR.fullmatch(r["orgnr"] or "")):
                raise LeseFeil(f"{orgnr}: en relasjon har et organisasjonsnummer med ukjent form")
        if not _ORGNR.fullmatch(orgnr) and not skole["utland"]:
            raise LeseFeil(f"{orgnr}: U-nummer på en enhet som ikke er i utlandet")
        if not er_skole:
            utenfor.append(skole)
            continue
        for kode in _naeringskoder(oppslag):
            if kode not in naeringsnavn:
                logg.tell(f"næringskode utenfor kodelisten: {kode}", orgnr)
        kostra = oppslag["Kommune"].get("Kostragruppe")
        skole_kostra = kostra["Id"] if kostra else None
        skoler.append((skole, skole_kostra, oppslag["Fylke"]["Navn"], oppslag.get("DatoEndret")))

    kontroller.append(("Enkeltoppslag finnes for alle i utvalget", "ok",
                       f"{_tusen(len(valgt))} skoler og {len(utenfor_nr)} enheter utenfor; "
                       f"{_tusen(len(uroerte))} urørte og {len(rensede)} rensede filer; {len(uventede)} filer som ikke ble brukt"))
    kontroller.append(("Enkeltoppslag stemmer med enhetslisten", "ok" if not liste_ulik else "AVVIK",
                       f"{len(liste_ulik)} enheter med ulikt navn, sted, flagg eller kategorier"))
    if liste_ulik:
        avvik.append(f"{len(liste_ulik)} enkeltoppslag er ulike enhetslisten i navn, sted, flagg eller kategorier: "
                     + ", ".join(liste_ulik[:40]) + ". Enkeltoppslaget er brukt.")
    if uventede:
        avvik.append(f"{len(uventede)} enkeltoppslag gjelder enheter utenfor utvalget og er ikke brukt.")

    # Enheter som ikke lenger er aktive, men som har kategori 1, 2 eller 32 i NSR. Bare
    # enhetslisten har dem, så de får navn, nivå og sted, ikke adresse. Enheter som bare har
    # kategori 4 (Privat eiet), tas med vilje ikke med: der står også virksomheter som ikke er
    # skoler i grunnopplæringen, og noen av dem har et personnavn som navn.
    ikke_aktive = []
    for orgnr in sorted(enheter):
        post = enheter[orgnr]
        kat = set(_kategorier(post))
        if post["ErAktiv"] or not kat & {KAT_GRUNNSKOLE, KAT_VIDEREGAENDE, KAT_GRUNNOPPL}:
            continue
        navn = rens_tekst(post.get("Navn"))
        if navn and _NAVNEMARKOR.search(navn):
            navn = None
            logg.tell("ikke_aktive: navn fjernet", orgnr)
        kommune, fylke = post.get("Kommunenummer"), post.get("Fylkesnummer")
        ikke_aktive.append({
            "orgnr": orgnr, "navn": navn,
            "grunnskole": KAT_GRUNNSKOLE in kat, "videregaende": KAT_VIDEREGAENDE in kat,
            "spesialskole": KAT_SPESIAL in kat,
            "kommune": kommune if re.fullmatch(r"\d{4}", kommune or "") else None,
            "fylke": fylke if re.fullmatch(r"\d{2}", fylke or "") else None})

    return {
        "raa": raa, "skoler": [s[0] for s in skoler], "utenfor": utenfor, "ikke_aktive": ikke_aktive, "logg": logg,
        "kategorier_i_listen": {o: sorted(_kategorier(p), key=int) for o, p in enheter.items()},
        "er_aktiv": {o: bool(p["ErAktiv"]) for o, p in enheter.items()},
        "kostra_nsr": {s[0]["orgnr"]: s[1] for s in skoler},
        "fylkenavn_nsr": {s[0]["fylke"]: s[2] for s in skoler},
        "nyeste_endring": max((s[3] for s in skoler if s[3]), default=None),
        "kodelister": {"kategori": {k: kategorinavn[k] for k in sorted(kategorinavn, key=int)},
                       "maalform": maalformer, "relasjonstype": relasjonstyper, "flagg": dict(FLAGG)},
        "antall": {"enheter": len(liste), "aktive": len(aktive), "sider": sider,
                   "rensede": [o for o in valgt + utenfor_nr if o in rensede]},
        "kontroller": kontroller, "avvik": avvik,
    }


# ---------------------------------------------------------------- kommuner og fylker

def lag_gamle(poster, id_felt, nr_felt, navn_felt, forloeper_felt, arvtaker_felt, fra_dato=None):
    """Utgåtte numre med etterfølgere, fra NXRs historikk.

    Et nummer er utgått når ingen gjeldende post har det. Den siste perioden nummeret gjaldt,
    gir navn og gyldig_til. Arvtakerne følges fram til gjeldende poster. fra_dato (ÅÅÅÅ-MM-DD)
    tar bare med numre som gikk ut den dagen eller senere.
    """
    etter_id = {p[id_felt]: p for p in poster}

    def gjelder(p):
        return p["TilDatoTid"].startswith("9999")

    gjeldende = {p[nr_felt] for p in poster if gjelder(p)}
    siste = {}
    for p in poster:
        nr = p[nr_felt]
        if nr not in gjeldende and (nr not in siste or p["TilDatoTid"] > siste[nr]["TilDatoTid"]):
            siste[nr] = p
    gamle = {}
    for nr in sorted(siste):
        p = siste[nr]
        slutt = p["TilDatoTid"][:10]
        if fra_dato and slutt < fra_dato:
            continue
        ukjente = [a for a in p[arvtaker_felt] or [] if a not in etter_id]
        if ukjente:
            raise LeseFeil(f"NXR: arvtakeren {ukjente[0]} til nummeret {nr} finnes ikke")
        neste = sorted({etter_id[a][nr_felt] for a in p[arvtaker_felt] or []})
        til, sammenslaatt, sett, ko = set(), False, set(), list(p[arvtaker_felt] or [])
        while ko:
            ident = ko.pop()
            if ident in sett:
                continue
            sett.add(ident)
            if ident not in etter_id:
                raise LeseFeil(f"NXR: arvtakeren {ident} finnes ikke (fulgt fra nummeret {nr})")
            q = etter_id[ident]
            if len(q[forloeper_felt] or []) > 1:
                sammenslaatt = True
            if gjelder(q):
                til.add(q[nr_felt])
            else:
                ko += q[arvtaker_felt] or []
        if not til:
            raise LeseFeil(f"NXR: nummeret {nr} har ingen gjeldende arvtaker")
        gamle[nr] = {
            "navn": rens_tekst(p[navn_felt]),
            "gyldig_til": (date.fromisoformat(slutt) - timedelta(days=1)).isoformat(),
            "neste": neste,
            "til": sorted(til),
            "type": "delt" if len(til) > 1 else "sammenslaatt" if sammenslaatt else "en-til-en",
        }
    return gamle


def _boks(geometri):
    """(minste lengde, minste bredde, største lengde, største bredde) for en avgrensningsboks."""
    punkter = [p for ring in geometri["coordinates"] for p in ring]
    return (min(p[0] for p in punkter), min(p[1] for p in punkter),
            max(p[0] for p in punkter), max(p[1] for p in punkter))


def les_kommuner(rot=None, med_svalbard=True):
    """Leser Kartverket og NXR. Gir dagens kommuner og fylker, de gamle numrene og kontroller."""
    raa = Raa("kommuner", rot)
    kontroller, avvik = [], []
    kv_fylker = raa.json("kartverket_fylker.json")
    kv_kommuner = raa.json("kartverket_kommuner.json")
    kv_tre = raa.json("kartverket_fylkerkommuner.json")
    nxr_kommuner = raa.json("nxr_kommunedata.json")
    nxr_fylker = raa.json("nxr_fylkedata.json")
    nxr_kostra = raa.json("nxr_kommunekostragruppe.json")

    fylkenavn = {f["fylkesnummer"]: f["fylkesnavn"] for f in kv_fylker}
    if len(fylkenavn) != len(kv_fylker):
        raise LeseFeil("Kartverket: samme fylkesnummer står to ganger")
    i_tre, bokser = {}, {}
    for f in kv_tre:
        if fylkenavn.get(f["fylkesnummer"]) != f["fylkesnavn"]:
            raise LeseFeil(f"Kartverket: fylke {f['fylkesnummer']} er ulikt i de to filene")
        for k in f["kommuner"]:
            if k["kommunenummer"] in i_tre:
                raise LeseFeil(f"Kartverket: kommune {k['kommunenummer']} står i to fylker")
            if k["kommunenummer"][:2] != f["fylkesnummer"]:
                raise LeseFeil(f"Kartverket: kommune {k['kommunenummer']} står i fylke {f['fylkesnummer']}")
            i_tre[k["kommunenummer"]] = k
            bokser[k["kommunenummer"]] = _boks(k["avgrensningsboks"])
    flat = {k["kommunenummer"]: k for k in kv_kommuner}
    if len(flat) != len(kv_kommuner) or set(flat) != set(i_tre) or {f["fylkesnummer"] for f in kv_tre} != set(fylkenavn):
        raise LeseFeil("Kartverket: de tre filene har ikke samme kommuner og fylker")
    kontroller.append(("Kartverkets tre filer har samme inndeling", "ok",
                       f"{len(flat)} kommuner og {len(fylkenavn)} fylker"))

    gjeldende = {p["KommuneNummer"]: p for p in nxr_kommuner if p["TilDatoTid"].startswith("9999")}
    if len(gjeldende) != sum(1 for p in nxr_kommuner if p["TilDatoTid"].startswith("9999")):
        raise LeseFeil("NXR: samme kommunenummer har to gjeldende poster")
    mangler = sorted(set(flat) - set(gjeldende))
    if mangler:
        raise LeseFeil(f"NXR mangler gjeldende post for {len(mangler)} av Kartverkets kommuner, første er {mangler[0]}")
    saerkoder = sorted(set(gjeldende) - set(flat))
    kostragrupper = {k["KommuneKostraGruppeId"]: k for k in nxr_kostra}
    kontroller.append(("NXR har gjeldende post for alle Kartverkets kommuner", "ok",
                       f"{_tusen(len(nxr_kommuner))} poster i NXR, {len(gjeldende)} gjeldende = {len(flat)} kommuner "
                       f"+ {len(saerkoder)} særkoder (Svalbard, Jan Mayen, sokkelen, utlandet og lignende)"))

    kommuner, uten_kostra, navn_ulike = [], [], 0
    for nr in sorted(flat):
        k, p = i_tre[nr], gjeldende[nr]
        if flat[nr]["kommunenavnNorsk"] != k["kommunenavnNorsk"]:
            raise LeseFeil(f"Kartverket: kommune {nr} har to ulike navn")
        navn = rens_tekst(k["kommunenavnNorsk"])
        andre = []
        for g in sorted((g for g in k.get("gyldigeNavn") or [] if g.get("navn")), key=lambda g: g["prioritet"]):
            if g["sprak"] == "Norwegian":
                if g["navn"] != navn:
                    raise LeseFeil(f"Kartverket: kommune {nr} har to norske navn")
                continue
            if g["sprak"] not in SPRAK:
                raise LeseFeil(f"Kartverket: kommune {nr} har navn på et språk leseren ikke kjenner")
            andre.append({"navn": rens_tekst(g["navn"]), "sprak": SPRAK[g["sprak"]]})
        # NXR skriver alle navnene i ett felt, med bindestrek mellom, eller med fylket i parentes.
        nxr_navn = {d.strip() for d in re.sub(r"\s*\(.*\)$", "", p["KommuneNavn"]).split(" - ")}
        if navn not in nxr_navn:
            navn_ulike += 1
        gruppe = None
        if p.get("KommuneKostraGruppeId"):
            g = kostragrupper.get(p["KommuneKostraGruppeId"])
            if g is None:
                raise LeseFeil(f"NXR: kommune {nr} har en KOSTRA-gruppe som ikke står i kodelisten")
            gruppe = {"kode": g["KommuneKostraGruppeNummer"], "navn": g["KommuneKostraGruppeBeskrivelse"]}
        else:
            uten_kostra.append(nr)
        if p["FylkeNummer"] != nr[:2]:
            raise LeseFeil(f"NXR: kommune {nr} står i fylke {p['FylkeNummer']}")
        kommuner.append({"nr": nr, "navn": navn, "andreNavn": andre, "fylke": nr[:2], "kostragruppe": gruppe,
                         "merke": None})
    kontroller.append(("Alle kommuner har KOSTRA-gruppe i NXR", "ok" if not uten_kostra else "AVVIK",
                       f"{len(kommuner) - len(uten_kostra)} av {len(kommuner)}; {len(kostragrupper)} grupper i kodelisten"))
    if uten_kostra:
        avvik.append(f"{len(uten_kostra)} kommuner mangler KOSTRA-gruppe i NXR: " + ", ".join(uten_kostra) + ".")
    kontroller.append(("Kartverkets norske kommunenavn finnes i NXRs navn", "ok" if not navn_ulike else "AVVIK",
                       f"{navn_ulike} kommuner med ulikt navn"))
    if navn_ulike:
        avvik.append(f"{navn_ulike} kommuner har et norsk navn hos Kartverket som ikke står i NXRs navn.")

    fylker = []
    nxr_gjeldende_fylker = {p["FylkeNummer"]: p for p in nxr_fylker if p["TilDatoTid"].startswith("9999")}
    saerfylker = sorted(set(nxr_gjeldende_fylker) - set(fylkenavn))
    for nr in sorted(fylkenavn):
        p = nxr_gjeldende_fylker.get(nr)
        if p is None:
            raise LeseFeil(f"NXR mangler gjeldende post for fylke {nr}")
        deler = [d.strip() for d in p["FylkeNavn"].split(" - ")]
        if fylkenavn[nr] not in deler:
            raise LeseFeil(f"fylke {nr} har ulikt navn hos Kartverket og i NXR")
        andre = [{"navn": d, "sprak": None} for d in deler if d != fylkenavn[nr]]
        fylker.append({"nr": nr, "navn": fylkenavn[nr], "andreNavn": andre, "merke": None})

    if med_svalbard:
        p = gjeldende.get(KOMMUNE_SVALBARD)
        f = nxr_gjeldende_fylker.get(FYLKE_SVALBARD)
        if p is None or f is None or p["FylkeNummer"] != FYLKE_SVALBARD:
            raise LeseFeil("NXR mangler Svalbard som kommune 2100 i fylke 21")
        kommuner.append({"nr": KOMMUNE_SVALBARD, "navn": rens_tekst(p["KommuneNavn"]), "andreNavn": [],
                         "fylke": FYLKE_SVALBARD, "kostragruppe": None, "merke": "svalbard"})
        fylker.append({"nr": FYLKE_SVALBARD, "navn": rens_tekst(f["FylkeNavn"]), "andreNavn": [], "merke": "svalbard"})
        kommuner.sort(key=lambda k: k["nr"])
        fylker.sort(key=lambda f: f["nr"])

    gamle_kommuner = lag_gamle(nxr_kommuner, "KommuneDataId", "KommuneNummer", "KommuneNavn",
                               "ForloeperKommuneDataIdListe", "ArvtakerKommuneDataIdListe", fra_dato="2019-01-01")
    gamle_fylker = lag_gamle(nxr_fylker, "FylkeDataId", "FylkeNummer", "FylkeNavn",
                             "ForloeperFylkeDataIdListe", "ArvtakerFylkeDataIdListe")
    # NXR fører også særkoder (områder på Svalbard, sokkelen og lignende). De er ikke kommuner og
    # holdes utenfor. Et gammelt kommunenummer skal derimot alltid ende i dagens kommuner.
    gamle_saerkoder = sorted(nr for nr, g in gamle_kommuner.items() if any(t not in flat for t in g["til"]))
    alle_fylkesnumre = {p["FylkeNummer"] for p in nxr_fylker} - set(saerfylker)
    for nr in gamle_saerkoder:
        if nr[:2] in alle_fylkesnumre:
            raise LeseFeil(f"NXR: det gamle kommunenummeret {nr} ender i et nummer som ikke er en kommune i dag")
        del gamle_kommuner[nr]
    alle_gamle = lag_gamle(nxr_kommuner, "KommuneDataId", "KommuneNummer", "KommuneNavn",
                           "ForloeperKommuneDataIdListe", "ArvtakerKommuneDataIdListe")
    foer_2019 = sum(1 for nr in alle_gamle if nr not in gamle_kommuner and nr not in gamle_saerkoder)
    for nr, g in gamle_fylker.items():
        ukjente = [t for t in g["til"] if t not in fylkenavn]
        if ukjente:
            raise LeseFeil(f"NXR: det gamle fylkesnummeret {nr} ender i {ukjente[0]}, som ikke er et fylke i dag")

    return {"raa": raa, "kommuner": kommuner, "fylker": fylker, "gamle_kommuner": gamle_kommuner,
            "gamle_fylker": gamle_fylker, "bokser": bokser, "saerkoder": saerkoder,
            "gamle_saerkoder": gamle_saerkoder, "foer_2019": foer_2019,
            "nxr_fylkenavn": {nr: p["FylkeNavn"] for nr, p in nxr_gjeldende_fylker.items()},
            "antall": {"nxr_kommuneposter": len(nxr_kommuner), "nxr_gjeldende": len(gjeldende),
                       "nxr_fylkeposter": len(nxr_fylker), "kostragrupper": len(kostragrupper)},
            "kontroller": kontroller, "avvik": avvik}


def les_eu_deltakelse(rot=None):
    """Kommunekoder og skoler i Elevundersøkelsens to deltakelsestabeller (151 og 243).

    Gir {nivå: {skoleår: {"kommunekoder": sett, "skoler": {orgnr: {"kommune": sett, "fylke": sett}},
    "fylke_svalbard": sett med fylkeskoder brukt på kommune 2100}}}, der nivå er «grunnskole»
    eller «videregaende». Et nivå uten filer er ikke med, og None gis når ingen filer finnes.
    Tabellen for videregående har ikke kommunekode. Samlekoden 0000 (landet og fylkene) er ikke
    med blant kommunekodene. Brukes bare til kontroll: ingenting herfra skrives til registeret,
    og navnene i filene leses ikke.
    """
    try:
        raa = Raa("eu", rot)
    except LeseFeil:
        return None
    ut = {}
    for nivaa, mappe, tabell, skolenivaa in EU_TABELLER:
        filer = [n for n in raa.navn_under(mappe) if re.fullmatch(rf"{mappe}/{tabell}_\d{{6}}_\d{{3}}\.csv", n) and raa.har(n)]
        for fil in filer:
            linjer = raa.byte(fil).decode("utf-16-le").split("\n")
            hode = linjer[0].split(";")
            i_nivaa, i_fylke, i_orgnr, i_aar = (hode.index(n) for n in ("EnhetNivaa", "Fylkekode", "Organisasjonsnummer",
                                                                      "Skoleaarnavn"))
            i_kommune = hode.index("Kommunekode") if "Kommunekode" in hode else None
            for linje in linjer[1:]:
                if not linje:
                    continue
                felt = linje.split(";")
                post = ut.setdefault(nivaa, {}).setdefault(felt[i_aar], {"kommunekoder": set(), "skoler": {},
                                                                         "fylke_svalbard": set()})
                kommune = felt[i_kommune] if i_kommune is not None else None
                if kommune and kommune != EU_SAMLEKODE:
                    post["kommunekoder"].add(kommune)
                if kommune == KOMMUNE_SVALBARD:
                    post["fylke_svalbard"].add(felt[i_fylke])
                if felt[i_nivaa] == skolenivaa:
                    skole = post["skoler"].setdefault(felt[i_orgnr], {"kommune": set(), "fylke": set()})
                    if kommune:
                        skole["kommune"].add(kommune)
                    skole["fylke"].add(felt[i_fylke])
    return ut or None


def les_eu_kommunekoder(rot=None):
    """Kommunekodene Elevundersøkelsen bruker i grunnskolen, som {skoleår: sett med koder}.

    Samlekoden 0000 er ikke med. None når filene mangler.
    """
    eu = les_eu_deltakelse(rot)
    if eu is None or "grunnskole" not in eu:
        return None
    return {aar: post["kommunekoder"] for aar, post in eu["grunnskole"].items()}


# ---------------------------------------------------------------- utskrift

def finn_krollalfa(verdi, sti=""):
    """Stiene til alle tekster (og nøkler) som inneholder krøllalfa. Verdien selv gjengis ikke."""
    funn = []
    if isinstance(verdi, dict):
        for k, v in verdi.items():
            if isinstance(k, str) and "@" in k:
                funn.append(f"{sti}/<nøkkel>")
            funn += finn_krollalfa(v, f"{sti}/{k}" if not (isinstance(k, str) and "@" in k) else f"{sti}/<nøkkel>")
    elif isinstance(verdi, (list, tuple)):
        for i, v in enumerate(verdi):
            merke = v.get("orgnr", i) if isinstance(v, dict) and "@" not in str(v.get("orgnr", "")) else i
            funn += finn_krollalfa(v, f"{sti}[{merke}]")
    elif isinstance(verdi, str) and "@" in verdi:
        funn.append(sti or "/")
    return funn


def sjekk_uten_krollalfa(verdi, hva):
    """Stopper med PersonvernFeil hvis krøllalfa finnes i noe som skal skrives ut."""
    funn = finn_krollalfa(verdi)
    if funn:
        raise PersonvernFeil(f"{hva}: krøllalfa i {len(funn)} felt som skulle skrives ut, første er {funn[0]}. "
                             "Ingenting er skrevet.")


def _kompakt(verdi):
    return json.dumps(verdi, ensure_ascii=False, separators=(", ", ": "), allow_nan=False)


def json_tekst(topp):
    """JSON med én post per linje i lister og oppslag på øverste nivå. Lik inndata gir lik tekst."""
    linjer = ["{"]
    for nr, (nokkel, verdi) in enumerate(topp.items()):
        komma = "," if nr < len(topp) - 1 else ""
        hode = f" {json.dumps(nokkel, ensure_ascii=False)}: "
        if isinstance(verdi, list) and verdi:
            linjer.append(hode + "[")
            linjer += [f"  {_kompakt(v)}{',' if i < len(verdi) - 1 else ''}" for i, v in enumerate(verdi)]
            linjer.append(" ]" + komma)
        elif isinstance(verdi, dict) and verdi:
            linjer.append(hode + "{")
            poster = list(verdi.items())
            linjer += [f"  {json.dumps(k, ensure_ascii=False)}: {_kompakt(v)}{',' if i < len(poster) - 1 else ''}"
                       for i, (k, v) in enumerate(poster)]
            linjer.append(" }" + komma)
        else:
            linjer.append(hode + _kompakt(verdi) + komma)
    linjer.append("}")
    return "\n".join(linjer) + "\n"


def _skriv_atomisk(sti, tekst):
    sti.parent.mkdir(parents=True, exist_ok=True)
    midlertidig = sti.with_name(sti.name + ".tmp")
    try:
        with open(midlertidig, "wb") as f:
            f.write(tekst.encode("utf-8"))
        os.replace(midlertidig, sti)
    finally:
        if midlertidig.exists():
            midlertidig.unlink()


def _tusen(tall):
    return f"{tall:,}".replace(",", " ")


# ---------------------------------------------------------------- rapport

def _tabell(hode, rader, hoyre=()):
    ut = ["| " + " | ".join(hode) + " |",
          "|" + "|".join("---:" if i in hoyre else "---" for i in range(len(hode))) + "|"]
    ut += ["| " + " | ".join(_tusen(c) if isinstance(c, int) and not isinstance(c, bool) else str(c) for c in rad) + " |"
           for rad in rader]
    return ut + [""]


def lag_rapport(nsr, kom, skoler, kontroller, avvik, eu):
    """Teksten til mellomlager/rapport/register.md. Ingen dato for kjøringen, ingen personopplysninger."""
    logg = nsr["logg"]
    t = logg.antall
    n = len(skoler)
    gs = [s for s in skoler if s["grunnskole"]]
    vgs = [s for s in skoler if s["videregaende"]]
    begge = [s for s in skoler if s["grunnskole"] and s["videregaende"]]
    hentet = nsr["raa"].hentet()
    ut = ["# Mellomlager: register", "", "Laget av bygg/les_register.py. Ikke rediger for hånd.", "",
          f"Kilde for skolene er Nasjonalt skoleregister (NSR), hentet {hentet['fra']} til {hentet['til']} (UTC) "
          f"ifølge manifestet. Kommuner og fylker er Kartverkets inndeling, med historikk og KOSTRA-grupper fra "
          f"Udirs NXR, hentet {kom['raa'].hentet()['fra']} til {kom['raa'].hentet()['til']}. "
          "Geonorge-filene er ikke brukt.", "",
          "Med i `skoler` i `skoler.json` er alle enheter som er aktive i NSR og har skolekategori 1 (Grunnskole) eller "
          "2 (Videregående skole). Ingen er utelatt på grunn av et flagg. Filen har i tillegg `utenfor` "
          f"({len(nsr['utenfor'])} aktive enheter i kategori 32 uten 1 eller 2) og `ikke_aktive` "
          f"({_tusen(len(nsr['ikke_aktive']))} enheter som ikke lenger er aktive). Ingen av dem er skoler i registeret.", ""]

    ut += ["## Antall skoler", ""]
    ut += _tabell(["", "I alt", "Offentlig", "Privat"], [
        ["Skoler i registeret", n, sum(s["eierform"] == "O" for s in skoler), sum(s["eierform"] == "P" for s in skoler)],
        ["Grunnskole (kategori 1)", len(gs), sum(s["eierform"] == "O" for s in gs), sum(s["eierform"] == "P" for s in gs)],
        ["Videregående (kategori 2)", len(vgs), sum(s["eierform"] == "O" for s in vgs), sum(s["eierform"] == "P" for s in vgs)],
        ["Begge deler", len(begge), sum(s["eierform"] == "O" for s in begge), sum(s["eierform"] == "P" for s in begge)],
        ["Bare grunnskole", len(gs) - len(begge), sum(s["eierform"] == "O" for s in gs if not s["videregaende"]),
         sum(s["eierform"] == "P" for s in gs if not s["videregaende"])],
        ["Bare videregående", len(vgs) - len(begge), sum(s["eierform"] == "O" for s in vgs if not s["grunnskole"]),
         sum(s["eierform"] == "P" for s in vgs if not s["grunnskole"])],
    ], hoyre=(1, 2, 3))
    fylkenavn = {f["nr"]: f["navn"] for f in kom["fylker"]}
    fylkenavn.setdefault(FYLKE_UTLAND, "Utlandet (ikke et fylke)")
    rader = []
    for nr in sorted({s["fylke"] for s in skoler}):
        i = [s for s in skoler if s["fylke"] == nr]
        rader.append([nr, fylkenavn.get(nr, "?"), len(i), sum(s["grunnskole"] for s in i), sum(s["videregaende"] for s in i),
                      sum(s["eierform"] == "O" for s in i), sum(s["eierform"] == "P" for s in i),
                      len({s["kommune"] for s in i})])
    ut += ["Etter fylke, slik NSR har skolene i dag. En skole som er begge deler, telles i begge nivåkolonnene.", ""]
    ut += _tabell(["Nr", "Fylke", "Skoler", "Grunnskole", "Videregående", "Offentlig", "Privat", "Kommuner med skole"],
                  rader, hoyre=(2, 3, 4, 5, 6, 7))
    uten_skole = sorted(k["nr"] for k in kom["kommuner"] if k["nr"] not in {s["kommune"] for s in skoler})
    ut += [f"Kommuner uten noen skole i registeret: {len(uten_skole)}"
           + (f" ({', '.join(uten_skole)})." if uten_skole else "."), ""]

    ut += ["## Flagg", "",
           "Flaggene merker enheter som trolig ikke er vanlige skoler. De avgjør ikke hvem som får side. "
           "«NSR» betyr at et felt i NSR ligger bak, «bare navn» at bare et navnemønster gjør det. "
           "Flaggene er en nedre grense: en enhet uten flagg kan likevel være noe annet enn en vanlig skole.", ""]
    rader = []
    for kode, forklaring in FLAGG.items():
        med = [f for s in skoler for f in s["flagg"] if f["kode"] == kode]
        rader.append([kode, forklaring, len(med), sum(f["kilde"] == "nsr" for f in med),
                      sum(f["kilde"] == "nsr+navn" for f in med), sum(f["kilde"] == "navn" for f in med)])
    ut += _tabell(["Kode", "Betyr", "Skoler", "Bare NSR-felt", "NSR-felt og navn", "Bare navn"], rader, hoyre=(2, 3, 4, 5))
    med_flagg = [s for s in skoler if s["flagg"]]
    ut += [f"Skoler med minst ett flagg: {_tusen(len(med_flagg))} av {_tusen(n)} "
           f"({sum(s['grunnskole'] for s in med_flagg)} grunnskoler, {sum(s['videregaende'] for s in med_flagg)} videregående). "
           f"Uten flagg: {_tusen(n - len(med_flagg))}.", "",
           "Regler bak flaggene:", "",
           f"- `voksenopplaering`: hovednæringskode {NAERING_VOKSEN} i NSR, eller kategori 10 eller 25 på en enhet som "
           "bare er grunnskole og ikke har grunnskoletrinn. Kategori 10 og 25 alene gir ikke flagg: "
           f"{sum(1 for s in skoler if {'10', '25'} & {k['kode'] for k in s['kategorier']} and not any(f['kode'] == 'voksenopplaering' for f in s['flagg']))} "
           "skoler har en av dem uten å få flagget, og de aller fleste er vanlige videregående skoler.",
           f"- `eksamenskontor`: hovednæringskode {NAERING_STOTTE} i NSR. Koden står ikke i NSRs kodeliste for næringskoder.",
           "- `spesialskole`: NSRs ErSpesialskole (lik kategori 12). `utland`: kategori 14, eller kommune 2599 / fylke 25.",
           "- `internasjonal_skole`: privatskolegodkjenning etter opplæringsloven i NSR.",
           "- `ingen_elever`: bare for enheter som er grunnskole og ikke videregående. NSRs elevtall ser ut til å "
           "gjelde grunnskoleopplæring (antatt, ikke bevist), og de fleste videregående skoler har ikke elevtall der. "
           "Flagget sier at NSR ikke har elevtall, ikke at skolen er tom.",
           "- `privatskole_kap6a` og `fylkeskommunal_grunnskole` er lagt til utover listen i oppdraget. Begge bygger "
           "bare på NSRs felt.",
           "- Navnemønstre (uten hensyn til store og små bokstaver): "
           + "; ".join(f"`{kode}`: " + ", ".join("«" + m.replace(chr(92) + "b", "") + "»" for m in monstre)
                       for kode, monstre in NAVNEMONSTER.items()) + ".",
           "- `nettskole`, `fengselsundervisning` og `sykehusskole` har ikke noe eget felt i NSR og bygger bare på navn.",
           "- Flaggene fanger ikke alt. En enhet kan være et særskilt tilbud uten at NSRs felt eller navnet viser det, og "
           "`ingen_elever` settes ikke på videregående skoler. Skoler uten tall i statistikken må holdes utenfor "
           "sammenligninger på grunnlag av tallene selv, ikke bare flaggene.",
           ""]

    ut += ["## Det som mangler", ""]
    def mangler(test, utvalg=skoler):
        return sum(1 for s in utvalg if test(s))
    rader = [
        ["Koordinat (pos er null)", mangler(lambda s: s["pos"] is None), mangler(lambda s: s["pos"] is None, gs),
         mangler(lambda s: s["pos"] is None, vgs)],
        ["– står som 0,0 i NSR", t["pos: 0,0"], "", ""],
        ["– utenfor Norge med Svalbard", t["pos: utenfor"], "", ""],
        ["– ikke oppgitt", t["pos: mangler"], "", ""],
        ["Adresse (adr er null)", mangler(lambda s: s["adr"] is None), mangler(lambda s: s["adr"] is None, gs),
         mangler(lambda s: s["adr"] is None, vgs)],
        ["Gateadresse (adr.gate er null)", mangler(lambda s: s["adr"] is not None and s["adr"]["gate"] is None),
         mangler(lambda s: s["adr"] is not None and s["adr"]["gate"] is None, gs),
         mangler(lambda s: s["adr"] is not None and s["adr"]["gate"] is None, vgs)],
        ["Postnummer", mangler(lambda s: s["adr"] is not None and s["adr"]["postnr"] is None),
         mangler(lambda s: s["adr"] is not None and s["adr"]["postnr"] is None, gs),
         mangler(lambda s: s["adr"] is not None and s["adr"]["postnr"] is None, vgs)],
        ["Nettadresse (nett er null)", mangler(lambda s: s["nett"] is None), mangler(lambda s: s["nett"] is None, gs),
         mangler(lambda s: s["nett"] is None, vgs)],
        ["Trinn (trinn er null)", mangler(lambda s: s["trinn"] is None), mangler(lambda s: s["trinn"] is None, gs),
         mangler(lambda s: s["trinn"] is None, vgs)],
        ["Trinn som passer med kategoriene (trinn.fra er null)", mangler(lambda s: not s["trinn"] or s["trinn"]["fra"] is None),
         mangler(lambda s: not s["trinn"] or s["trinn"]["fra"] is None, gs),
         mangler(lambda s: not s["trinn"] or s["trinn"]["fra"] is None, vgs)],
        ["Grunnskoletrinn (trinn.gs)", "", mangler(lambda s: not (s["trinn"] and s["trinn"]["gs"]), gs), ""],
        ["Videregående trinn (trinn.vgs)", "", "", mangler(lambda s: not (s["trinn"] and s["trinn"]["vgs"]), vgs)],
        ["Elevtall (elevtall_nsr er null)", mangler(lambda s: s["elevtall_nsr"] is None),
         mangler(lambda s: s["elevtall_nsr"] is None, gs), mangler(lambda s: s["elevtall_nsr"] is None, vgs)],
        ["Elevtall er 0", mangler(lambda s: s["elevtall_nsr"] == 0), mangler(lambda s: s["elevtall_nsr"] == 0, gs),
         mangler(lambda s: s["elevtall_nsr"] == 0, vgs)],
        ["Antall ansatte (ansatte_nsr er null)", mangler(lambda s: s["ansatte_nsr"] is None),
         mangler(lambda s: s["ansatte_nsr"] is None, gs), mangler(lambda s: s["ansatte_nsr"] is None, vgs)],
        ["Eier", mangler(lambda s: s["eier"] is None), mangler(lambda s: s["eier"] is None, gs),
         mangler(lambda s: s["eier"] is None, vgs)],
        ["Målform", mangler(lambda s: s["maalform"] is None), mangler(lambda s: s["maalform"] is None, gs),
         mangler(lambda s: s["maalform"] is None, vgs)],
    ]
    ut += _tabell(["Opplysning", f"Alle {_tusen(n)}", f"Grunnskoler ({_tusen(len(gs))})", f"Videregående ({len(vgs)})"],
                  rader, hoyre=(1, 2, 3))
    uten_adresse = sorted(s["orgnr"] for s in skoler if s["adr"] is None)
    ut += ["En skole som er begge deler, telles i begge nivåkolonnene. Radene «Gateadresse» og «Postnummer» teller bare "
           f"skoler som har en adresse. Skoler helt uten adresse står i raden over ({', '.join(uten_adresse) or 'ingen'}). "
           "Radene «Grunnskoletrinn» og «Videregående trinn» teller skoler på nivået som mangler NSRs trinnpar for nivået.", ""]
    nett_tekst = {"tom": "feltet er tomt eller null i NSR", "krollalfa": "feltet inneholder krøllalfa",
                  "mellomrom": "mellomrom inne i adressen", "brukeromraade": "brukerområde hos en nettleverandør "
                  "(«~» i adressen, eller «home» som eget ledd i vertsnavnet)", "ikke_domene": "ikke et domenenavn",
                  "toppdomene": "ukjent toppdomene"}
    ut += ["Nettadresser. NSR skriver dem uten http:// eller https://, så https:// er lagt foran alle som er "
           f"godtatt ({_tusen(n - mangler(lambda s: s['nett'] is None))}). Forkastet eller tomt:", ""]
    for grunn, tekst in nett_tekst.items():
        nr = [] if grunn == "tom" else logg.hvem(f"nett: {grunn}")
        ut.append(f"- {tekst}: {t[f'nett: {grunn}']}" + (f" ({', '.join(nr)})" if nr else ""))
    rensede = [o for o in nsr["antall"]["rensede"] if any(s["orgnr"] == o for s in skoler)]
    ut += [f"- skråstreker foran adressen er fjernet og adressen beholdt: {t['nett: rettet']}"
           + (f" ({', '.join(logg.hvem('nett: rettet'))})" if t["nett: rettet"] else ""),
           f"- Av de tomme er {len(rensede)} satt til null av henteren fordi feltet inneholdt en e-postadresse "
           f"(rensede kopier): {', '.join(rensede)}.", ""]
    godtatt = [s["nett"] for s in skoler if s["nett"]]
    ut += [f"Av de godtatte har {_tusen(sum(1 for a in godtatt if re.sub(r'^https?://[^/?#]+', '', a) not in ('', '/')))} en sti "
           f"etter vertsnavnet (mer enn «/»), og {sum(1 for a in godtatt if '?' in a)} en spørrestreng. De er beholdt som NSR har dem: "
           "uten stien ville lenken gått til kommunens forside i stedet for til skolen. Ingen adresse er prøvd mot nettet.", ""]
    co = logg.hvem("adr: personledd")
    uten_gate = {s["orgnr"] for s in skoler if s["adr"] is not None and s["adr"]["gate"] is None}
    ut += ["Besøksadresser der et ledd som innleder et personnavn, er fjernet: "
           f"{len(co)}" + (f" ({', '.join(co)})" if co else "")
           + f". {sum(1 for o in co if o in uten_gate)} av dem har ingen gateadresse igjen. Ordene som regnes: "
           + "; ".join(", ".join(f"«{o}»" if " " not in o else o for o in ordene) for ordene in ADRESSEMARKORER.values())
           + ". «ved» regnes ikke når leddet bare er «ved», ett ord og et husnummer («Ved Elva 3»), og en tittel regnes "
           "ikke når den står rett foran ett navn i genitiv og et gateord («Rektor Eksempels gate 9»). Ellers kuttes "
           "leddet, også om en adresse da blir borte. Postadressen er ikke lest.", ""]
    siffer = logg.hvem("adr: ledd uten siffer")
    ut += [f"Gateadresser med et ledd uten siffer (ikke noe husnummer): {len(siffer)}"
           + (f" ({', '.join(siffer)})" if siffer else "")
           + ". Det er her et personnavn uten «c/o» foran ville havnet. kontroll/test_register.py har listen over leddene "
           "som er lest og funnet å være stedsnavn, og stopper på et ledd som ikke står der.", ""]
    utenfor_boks = nsr.get("utenfor_boks") or []
    ut += [f"Koordinater som ligger utenfor avgrensningsboksen Kartverket oppgir for skolens kommune "
           f"(med {BOKSMARGIN} grader slingringsmonn): {len(utenfor_boks)}"
           + (f" ({', '.join(utenfor_boks[:60])}{' og flere' if len(utenfor_boks) > 60 else ''})." if utenfor_boks else ".")
           + " De er ikke endret.", ""]

    ut += ["## Skoler som er både grunnskole og videregående", "",
           f"{len(begge)} enheter har både kategori 1 og 2.", ""]
    ut += _tabell(["Orgnr", "Navn", "Eierform", "Trinn", "Elevtall i NSR", "Flagg"],
                  [[s["orgnr"], s["navn"], s["eierform"],
                    "–" if not s["trinn"] else f"{s['trinn']['fra']}–{s['trinn']['til']}",
                    "–" if s["elevtall_nsr"] is None else s["elevtall_nsr"],
                    ", ".join(f["kode"] for f in s["flagg"]) or "–"] for s in begge], hoyre=(4,))
    feil_gs = sum(1 for s in skoler if not s["grunnskole"] and s["trinn"] and s["trinn"]["gs"])
    feil_vgs = sum(1 for s in skoler if not s["videregaende"] and s["trinn"] and s["trinn"]["vgs"])
    hull = sum(1 for s in skoler if s["trinn"] and s["trinn"]["gs"] and s["trinn"]["vgs"] and s["trinn"]["gs"][1] + 1 < s["trinn"]["vgs"][0])
    uten_1 = sorted(s["orgnr"] for s in skoler if not s["grunnskole"] and s["trinn"] and s["trinn"]["gs"])
    uten_2 = sorted(s["orgnr"] for s in skoler if not s["videregaende"] and s["trinn"] and s["trinn"]["vgs"])
    hull_begge = sorted(s["orgnr"] for s in begge if s["trinn"] and s["trinn"]["gs"] and s["trinn"]["vgs"]
                        and s["trinn"]["gs"][1] + 1 < s["trinn"]["vgs"][0])
    uten_fra = sorted(s["orgnr"] for s in skoler if s["trinn"] and s["trinn"]["fra"] is None)
    ut += [f"Trinn som ikke passer med kategoriene: {feil_gs} enheter uten kategori 1 har grunnskoletrinn i NSR, og "
           f"{feil_vgs} uten kategori 2 har videregående trinn. {hull} enheter har et hull mellom grunnskoletrinnene "
           "og de videregående trinnene. `trinn.gs` og `trinn.vgs` viser de to parene hver for seg, urørt.", "",
           f"- Uten kategori 1, med grunnskoletrinn: {', '.join(uten_1) or 'ingen'}.",
           f"- Uten kategori 2, med videregående trinn: {', '.join(uten_2) or 'ingen'}.",
           "- `trinn.fra` og `trinn.til` regnes bare av parene som passer med kategoriene. En videregående skole som NSR "
           "også fører med grunnskoletrinn, står derfor med 11–13 og ikke 1–13. "
           f"Enheter med trinn i NSR, men uten noe par som passer (`fra` og `til` er null): {len(uten_fra)}"
           + (f" ({', '.join(uten_fra)})" if uten_fra else "") + ".",
           f"- Enheter med begge kategorier og et hull mellom parene: {len(hull_begge)}"
           + (f" ({', '.join(hull_begge)})" if hull_begge else "")
           + ". Der dekker fra–til et trinn skolen ikke har ifølge NSR.",
           f"- {sum(1 for s in skoler if not s['grunnskole'] and s['trinn'] and s['trinn']['gs'] and s['elevtall_nsr'])} av enhetene "
           "uten kategori 1 med grunnskoletrinn har elevtall over 0 i NSR. De har altså trolig noen grunnskoleelever "
           "(antatt), og flere av dem har rad i Elevundersøkelsens grunnskoletabell (se «Det som ikke stemte»).", ""]

    ut += ["## Enheter i relasjoner", ""]
    rader = []
    for kode, navn in nsr["kodelister"]["relasjonstype"].items():
        med = [s for s in skoler if any(r["type"]["kode"] == kode for r in s["foreldre"])]
        rader.append([kode, navn, len(med), len({r["orgnr"] for s in skoler for r in s["foreldre"] if r["type"]["kode"] == kode})])
    ut += _tabell(["Kode", "Relasjonstype", "Skoler med en slik forelder", "Ulike foreldre"], rader, hoyre=(2, 3))
    alle_nr = {s["orgnr"] for s in skoler}
    forelder_er_skole = sum(1 for s in skoler if any(r["orgnr"] in alle_nr for r in s["foreldre"]))
    eiere = Counter(s["eier"]["orgnr"] for s in skoler if s["eier"])
    avd = sum(1 for s in skoler if re.search(r"(?i)\bavd\b|\bavdeling\b", s["navn"]))
    ut += [f"- Skoler med barn i NSRs relasjoner: {sum(1 for s in skoler if s['barn'])}. "
           f"Skoler der en forelder selv er en skole i registeret: {forelder_er_skole}.",
           f"- Ulike eiere: {len(eiere)}. Eiere med én skole: {sum(1 for v in eiere.values() if v == 1)}, "
           f"med 2–9: {sum(1 for v in eiere.values() if 2 <= v <= 9)}, med 10 eller flere: {sum(1 for v in eiere.values() if v >= 10)}. "
           f"Største eier har {max(eiere.values())} skoler.",
           f"- {avd} skoler har «avd» eller «avdeling» i navnet. NSRs relasjoner knytter dem ikke til en hovedskole: "
           "foreldrene er eier, tilsyn (statsforvalter) og administrativ tilknytning, ikke andre skoler. Tall som "
           "ligger på en eier, kan kobles gjennom `eier.orgnr` og `foreldre`.", ""]

    ut += ["## Kommuner og fylker", ""]
    vanlige = [k for k in kom["kommuner"] if k["merke"] is None]
    typer = Counter(g["type"] for g in kom["gamle_kommuner"].values())
    slutt = Counter(g["gyldig_til"] for g in kom["gamle_kommuner"].values())
    ut += [f"- Dagens kommuner: {len(vanlige)}, alle med fylke"
           f"{'' if any(k['kostragruppe'] is None for k in vanlige) else ' og KOSTRA-gruppe'}. "
           f"{sum(1 for k in vanlige if k['andreNavn'])} har navn på flere språk. "
           f"Merkede poster i tillegg: {', '.join(k['nr'] + ' ' + k['navn'] for k in kom['kommuner'] if k['merke']) or 'ingen'}.",
           f"- Like norske navn: " + (", ".join(f"{navn} ({', '.join(nr)})" for navn, nr in sorted(
               (navn, [k["nr"] for k in vanlige if k["navn"] == navn]) for navn, antall in Counter(k["navn"] for k in vanlige).items() if antall > 1)) or "ingen") + ".",
           f"- Dagens fylker: {sum(1 for f in kom['fylker'] if f['merke'] is None)}. "
           f"Merkede poster i tillegg: {', '.join(f['nr'] + ' ' + f['navn'] for f in kom['fylker'] if f['merke']) or 'ingen'}.",
           f"- Utgåtte kommunenumre fra og med 2019: {len(kom['gamle_kommuner'])} "
           f"({', '.join(f'{typer[t]} {t}' for t in ('en-til-en', 'sammenslaatt', 'delt'))}). "
           f"Siste gyldige dag: {', '.join(f'{d}: {a}' for d, a in sorted(slutt.items()))}.",
           "- Delte kommunenumre: " + "; ".join(f"{nr} {g['navn']} → {', '.join(g['til'])}" for nr, g in kom["gamle_kommuner"].items() if g["type"] == "delt") + ".",
           f"- Utgåtte fylkesnumre: {len(kom['gamle_fylker'])}: "
           + "; ".join(f"{nr} {g['navn']} ({g['gyldig_til'][:4]}) → {', '.join(g['til'])} ({g['type']})" for nr, g in kom["gamle_fylker"].items()) + ".",
           "- `til` følger NXRs arvtakere helt fram til i dag, og `neste` er numrene som overtok direkte. Et fylke "
           "eller en kommune som først ble slått sammen og siden delt, peker derfor på alt det sammenslåtte ble delt i: "
           "01 Østfold peker på 31, 32 og 33, og 1534 Haram peker på 1508 og 1580. NXR sier ikke hvilken del som "
           "gikk hvor, så «delt» er det forsiktige valget."
           + ("" if eu is None else " Av de delte kommunenumrene forekommer bare "
              + (", ".join(sorted({k for r in eu.values() for k in r["delt"]})) or "ingen")
              + " i Elevundersøkelsen."),
           f"- `gamle[...].navn` er navnet NXR har på den siste perioden. {sum(1 for g in kom['gamle_kommuner'].values() if ' - ' in g['navn'])} "
           f"av kommunenavnene er satt sammen av flere språk med « - » mellom, og {sum(1 for g in kom['gamle_kommuner'].values() if '(' in g['navn'])} "
           "har fylket i parentes. Bruk dem til forklaringer, ikke til oppslag. Dagens kommuner har norsk navn i `navn` "
           "og de andre i `andreNavn`. For fylkene oppgir ikke NXR språket, så `andreNavn.sprak` er null.",
           f"- Ikke med i `gamle`: {kom['foer_2019']} kommunenumre som gikk ut før 2019, og {len(kom['gamle_saerkoder'])} "
           f"utgåtte særkoder som ikke er kommuner ({', '.join(kom['gamle_saerkoder']) or 'ingen'}).", ""]
    if eu is None:
        ut += ["Kontrollen mot kommunekodene i Elevundersøkelsen er ikke kjørt, fordi råfilene mangler.", ""]
    else:
        rader = []
        for aar in sorted(eu):
            r = eu[aar]
            rader.append([aar, r["koder"], r["gamle"], r["en-til-en"], r["sammenslaatt"],
                          "; ".join(f"{nr} → {', '.join(til)}" for nr, til in r["delt"].items()) or "–",
                          ", ".join(r["ukjente"]) or "–"])
        ut += ["Gamle kommunekoder i Elevundersøkelsen (deltakelsestabellen for grunnskolen), slått opp i `gamle`:", ""]
        ut += _tabell(["Skoleår", "Kommunekoder", "Gamle koder", "Én-til-én", "Sammenslått", "Delt", "Uten oppslag"],
                      rader, hoyre=(1, 2, 3, 4))
        ut += [f"«Kommunekoder» teller kodene på radene i tabellen uten samlekoden {EU_SAMLEKODE}, som står på radene "
               f"for landet og fylkene. {KOMMUNE_SVALBARD} (Svalbard) og {KOMMUNE_UTLAND} (utlandet) er med der de forekommer.", ""]

    ut += ["## Enheter utenfor registeret", "",
           f"{len(nsr['utenfor'])} aktive enheter har kategori 32 (Grunnopplæring) uten å ha kategori 1 eller 2. "
           f"{sum(1 for u in nsr['utenfor'] if u['spesialskole'])} av dem har kategori 12 "
           f"(Spesialskole). {sum(1 for u in nsr['utenfor'] if u['eierform'] == 'O')} er offentlige og "
           f"{sum(1 for u in nsr['utenfor'] if u['eierform'] == 'P')} private. "
           f"{sum(1 for u in nsr['utenfor'] if u['elevtall_nsr'])} har elevtall over 0 i NSR, og "
           f"{sum(1 for u in nsr['utenfor'] if u['trinn'])} har trinn. De står under `utenfor` i `skoler.json` "
           "med de samme feltene som skolene, og er ikke med i tallene over.", ""]
    ia = nsr["ikke_aktive"]
    dagens = {k["nr"] for k in kom["kommuner"]}
    ut += [f"{_tusen(len(ia))} enheter er ikke lenger aktive i NSR og har kategori 1, 2 eller 32. De står under `ikke_aktive` "
           "med organisasjonsnummer, navn, nivå, kommune og fylke fra enhetslisten, så tall som står på en nedlagt skole, kan "
           f"forklares. {_tusen(sum(1 for u in ia if u['grunnskole']))} har kategori 1, {sum(1 for u in ia if u['videregaende'])} "
           f"kategori 2, og {sum(1 for u in ia if not u['grunnskole'] and not u['videregaende'])} bare kategori 32. "
           f"Kommunenummeret er et av dagens for {_tusen(sum(1 for u in ia if u['kommune'] in dagens))}, står i `gamle` for "
           f"{_tusen(sum(1 for u in ia if u['kommune'] in kom['gamle_kommuner']))}, og er eldre enn det eller ukjent for "
           f"{_tusen(sum(1 for u in ia if u['kommune'] not in dagens and u['kommune'] not in kom['gamle_kommuner']))}. "
           f"{sum(1 for u in ia if u['navn'] is None)} mangler navn. Enheter som ikke er aktive og bare har kategori 4 "
           "(Privat eiet), er med vilje ikke med: der står også virksomheter som ikke er skoler i grunnopplæringen.", ""]
    for nivaa, per_aar in (nsr.get("eu_skoler") or {}).items():
        ut += [f"Skolene i Elevundersøkelsens deltakelsestabell for {NIVAANAVN[nivaa]}, slått opp i NSR. «Annet nivå» er skoler "
               f"i `skoler` som ikke er {NIVAANAVN[nivaa]} i registeret.", ""]
        ut += _tabell(["Skoleår", "Skoler med rad", "I `skoler`", "I `utenfor`", "Ikke aktive i NSR i dag",
                       "– av dem i `ikke_aktive`", "Aktive i NSR, men ikke kategori 1, 2 eller 32", "Ikke i NSR",
                       "Annet nivå", "U-nummer", "Organisasjonsnumre i `utenfor`"],
                      [[aar, r["skoler"], r["i_registeret"], len(r["utenfor"]), len(r["ikke_aktive"]),
                        len(r["ikke_aktive"]) - len(r["ikke_aktive_uten_post"]), len(r["aktive_andre"]),
                        len(r["ikke_i_nsr"]), len(r["annet_nivaa"]), len(r["u_nummer"]), ", ".join(r["utenfor"]) or "–"]
                       for aar, r in per_aar.items()], hoyre=(1, 2, 3, 4, 5, 6, 7, 8, 9))
        andre = sorted({o for r in per_aar.values() for o in r["aktive_andre"] + r["ikke_i_nsr"]})
        if andre:
            ut += [f"Aktive i NSR uten kategori 1, 2 eller 32, eller ikke i NSR ({NIVAANAVN[nivaa]}): {', '.join(andre)}.", ""]

    ut += ["## Forbehold ved feltene", "",
           "Det samme står under `forbehold` i `skoler.json`.", ""]
    ut += [f"- `{felt}`: {tekst}" for felt, tekst in FORBEHOLD.items()] + [""]

    ut += ["## Kontroller", ""]
    ut += _tabell(["Kontroll", "Resultat", "Detaljer"], kontroller)

    ut += ["## Det som ikke stemte, og det som er verdt å vite", ""]
    ut += [f"- {a}" for a in avvik] + [""]
    return "\n".join(ut)


# ---------------------------------------------------------------- hele løpet

def lag_filer(rot=None):
    """Leser alt og gir {relativ sti: tekst} for de fire filene, uten å skrive noe.

    Stopper med LeseFeil når rådataene ikke holder, og med PersonvernFeil når noe som skulle
    skrives ut, inneholder krøllalfa.
    """
    nsr = les_nsr(rot)
    skoler = nsr["skoler"]
    kom = les_kommuner(rot, med_svalbard=any(s["svalbard"] for s in skoler))
    kontroller = nsr["kontroller"] + kom["kontroller"]
    avvik = []
    logg = nsr["logg"]

    # Tall fra kontrollørens målerapport, så et brudd i rådataene synes med en gang.
    gs = sum(s["grunnskole"] for s in skoler)
    vgs = sum(s["videregaende"] for s in skoler)
    begge = sum(s["grunnskole"] and s["videregaende"] for s in skoler)
    kontroller.append(("Aktive grunnskoler og videregående skoler", "ok",
                       f"{_tusen(gs)} grunnskoler ({_tusen(sum(s['grunnskole'] and s['eierform'] == 'O' for s in skoler))} offentlige, "
                       f"{sum(s['grunnskole'] and s['eierform'] == 'P' for s in skoler)} private), {vgs} videregående "
                       f"({sum(s['videregaende'] and s['eierform'] == 'O' for s in skoler)} og "
                       f"{sum(s['videregaende'] and s['eierform'] == 'P' for s in skoler)}), {begge} er begge deler, "
                       f"{_tusen(len(skoler))} skoler i alt"))

    # Sted: kommune og fylke skal finnes, eller skolen skal være merket.
    kommuner = {k["nr"]: k for k in kom["kommuner"]}
    fylker = {f["nr"] for f in kom["fylker"]}
    for s in skoler + nsr["utenfor"]:
        if s["utland"]:
            continue
        if s["kommune"] not in kommuner or s["fylke"] not in fylker or kommuner[s["kommune"]]["fylke"] != s["fylke"]:
            raise LeseFeil(f"{s['orgnr']}: kommune {s['kommune']} eller fylke {s['fylke']} finnes ikke i dagens inndeling")
    kontroller.append(("Skolenes kommune og fylke finnes i dagens inndeling", "ok",
                       f"{_tusen(sum(1 for s in skoler if not s['utland'] and not s['svalbard']))} i de {len(kom['kommuner']) - sum(1 for k in kom['kommuner'] if k['merke'])} "
                       f"kommunene, {sum(s['svalbard'] for s in skoler)} på Svalbard, {sum(s['utland'] for s in skoler)} i utlandet"))

    # KOSTRA-gruppen i NSR mot NXR.
    ulik_kostra = [s["orgnr"] for s in skoler if not s["utland"] and not s["svalbard"]
                   and nsr["kostra_nsr"][s["orgnr"]] != (kommuner[s["kommune"]]["kostragruppe"] or {}).get("kode")]
    uten_kostra = sum(1 for s in skoler if nsr["kostra_nsr"][s["orgnr"]] is None)
    kontroller.append(("KOSTRA-gruppen i NSR er lik NXR", "ok" if not ulik_kostra else "AVVIK",
                       f"{len(ulik_kostra)} skoler med ulik gruppe; {uten_kostra} skoler uten gruppe i NSR "
                       "(Svalbard og utlandet)"))
    if ulik_kostra:
        avvik.append(f"{len(ulik_kostra)} skoler har en annen KOSTRA-gruppe i NSR enn kommunen har i NXR. "
                     "kommuner.json bruker NXR.")
    ulike_fylkenavn = sorted(nr for nr, navn in nsr["fylkenavn_nsr"].items()
                             if nr in kom["nxr_fylkenavn"] and kom["nxr_fylkenavn"][nr] != navn)
    kontroller.append(("Fylkesnavnene i NSR er like NXR", "ok" if not ulike_fylkenavn else "AVVIK",
                       f"{len(ulike_fylkenavn)} ulike"))
    if ulike_fylkenavn:
        avvik.append(f"Fylkesnavnet i NSR er ulikt NXR for {', '.join(ulike_fylkenavn)}. fylker.json bruker Kartverket.")

    # Koordinat mot kommunens avgrensningsboks. Bare en opplysning, ingenting endres.
    utenfor_boks = []
    for s in skoler:
        boks = kom["bokser"].get(s["kommune"])
        if s["pos"] and boks:
            bredde, lengde = s["pos"]
            if not (boks[0] - BOKSMARGIN <= lengde <= boks[2] + BOKSMARGIN and boks[1] - BOKSMARGIN <= bredde <= boks[3] + BOKSMARGIN):
                utenfor_boks.append(s["orgnr"])
    nsr["utenfor_boks"] = utenfor_boks
    kontroller.append(("Koordinatene ligger i skolens kommune", "ok" if not utenfor_boks else "AVVIK",
                       f"{len(utenfor_boks)} av {_tusen(sum(1 for s in skoler if s['pos']))} ligger utenfor kommunens avgrensningsboks"))
    if utenfor_boks:
        avvik.append(f"{len(utenfor_boks)} skoler har en koordinat utenfor avgrensningsboksen til kommunen NSR oppgir. "
                     "Koordinaten er beholdt. Se avsnittet «Det som mangler».")

    # Elevundersøkelsens deltakelsestabeller: gamle kommunekoder, og skolene der mot registeret.
    deltakelse = les_eu_deltakelse(rot)
    eu = None
    nsr["eu_skoler"] = None
    if deltakelse is not None:
        i_registeret = {s["orgnr"]: s for s in skoler}
        er_utenfor = {u["orgnr"] for u in nsr["utenfor"]}
        er_ikke_aktiv = {u["orgnr"] for u in nsr["ikke_aktive"]}

        def i_dag(koder, gamle):
            """Dagens numre for et sett koder. Gamle koder er byttet med numrene de endte i."""
            return {ny for k in koder for ny in (gamle[k]["til"] if k in gamle else [k])}

        nsr["eu_skoler"] = {}
        for nivaa, per_aar in deltakelse.items():
            for aar, post in sorted(per_aar.items()):
                med_rad = post["skoler"]
                rest = set(med_rad) - set(i_registeret) - er_utenfor
                ikke_aktive = sorted(o for o in rest if nsr["er_aktiv"].get(o) is False)
                nsr["eu_skoler"].setdefault(nivaa, {})[aar] = {
                    "skoler": len(med_rad),
                    "i_registeret": sum(1 for o in med_rad if o in i_registeret),
                    "utenfor": sorted(o for o in med_rad if o in er_utenfor),
                    "ikke_aktive": ikke_aktive,
                    "ikke_aktive_uten_post": sorted(o for o in ikke_aktive if o not in er_ikke_aktiv),
                    "aktive_andre": sorted(o for o in rest if nsr["er_aktiv"].get(o) is True),
                    "ikke_i_nsr": sorted(o for o in rest if o not in nsr["er_aktiv"]),
                    "annet_nivaa": sorted(o for o in med_rad if o in i_registeret and not i_registeret[o][nivaa]),
                    "u_nummer": sorted(o for o in med_rad if not _ORGNR.fullmatch(o)),
                    "annen_kommune": sorted(o for o, sted in med_rad.items() if o in i_registeret and sted["kommune"]
                                            and i_registeret[o]["kommune"] not in i_dag(sted["kommune"], kom["gamle_kommuner"])),
                    "annet_fylke": sorted(o for o, sted in med_rad.items() if o in i_registeret
                                          and i_registeret[o]["fylke"] not in i_dag(sted["fylke"], kom["gamle_fylker"])),
                    "fylke_svalbard": sorted(post["fylke_svalbard"])}
        ukjente_enheter = sorted({o for per_aar in nsr["eu_skoler"].values() for r in per_aar.values() for o in r["ikke_i_nsr"]})
        kontroller.append(("Alle skoler i Elevundersøkelsen finnes i NSRs enhetsliste", "ok" if not ukjente_enheter else "AVVIK",
                           "; ".join(f"{NIVAANAVN[nivaa]}: {_tusen(len({o for post in per_aar.values() for o in post['skoler']}))} "
                                     f"enheter over {len(per_aar)} skoleår" for nivaa, per_aar in deltakelse.items())
                           + f"; {len(ukjente_enheter)} finnes ikke i enhetslisten"))
        if ukjente_enheter:
            avvik.append(f"{len(ukjente_enheter)} enheter i Elevundersøkelsen finnes ikke i NSRs enhetsliste: "
                         + ", ".join(ukjente_enheter[:40]) + ".")
    if deltakelse is not None and "grunnskole" in deltakelse:
        eu = {}
        for aar, post in sorted(deltakelse["grunnskole"].items()):
            koder = post["kommunekoder"]
            gamle = sorted(k for k in koder if k not in kommuner and k in kom["gamle_kommuner"])
            ukjente = sorted(k for k in koder if k not in kommuner and k not in kom["gamle_kommuner"]
                             and k not in kom["saerkoder"])
            typer = Counter(kom["gamle_kommuner"][k]["type"] for k in gamle)
            eu[aar] = {"koder": len(koder), "gamle": len(gamle), "en-til-en": typer["en-til-en"],
                       "sammenslaatt": typer["sammenslaatt"], "ukjente": ukjente,
                       "delt": {k: kom["gamle_kommuner"][k]["til"] for k in gamle if kom["gamle_kommuner"][k]["type"] == "delt"}}
        ventet = {"2021-22": (113, 112), "2022-23": (114, 113)}
        stemmer = all(aar in eu and (eu[aar]["gamle"], eu[aar]["en-til-en"]) == tall and not eu[aar]["ukjente"]
                      and eu[aar]["delt"] == {"1507": ["1508", "1580"]} for aar, tall in ventet.items())
        senere = sorted(aar for aar, r in eu.items() if aar not in ventet and (r["gamle"] or r["ukjente"]))
        stemmer = stemmer and not senere
        kontroller.append(("Gamle kommunekoder i Elevundersøkelsen 2021-22 og 2022-23", "ok" if stemmer else "AVVIK",
                           "; ".join(f"{aar}: {eu[aar]['gamle']} gamle koder, {eu[aar]['en-til-en']} én-til-én, "
                                     f"{len(eu[aar]['delt'])} delt" for aar in ventet if aar in eu)
                           + f"; {len(senere)} senere år med gamle eller ukjente koder"
                           + ". Målerapporten: 113 og 114 gamle, 112 og 113 én-til-én, 1507 delt i 1508 og 1580, ingen senere"))
        if not stemmer:
            avvik.append("De gamle kommunekodene i Elevundersøkelsen stemmer ikke med målerapportens tall. Se tabellen.")
    else:
        kontroller.append(("Gamle kommunekoder i Elevundersøkelsen 2021-22 og 2022-23", "ikke kjørt",
                           "råfilene for deltakelsestabellen mangler"))

    # Det som ikke stemte, og det som er verdt å vite.
    avvik = nsr["avvik"] + kom["avvik"] + avvik
    eu_skoler = nsr["eu_skoler"] or {}

    def over_aar(felt, nivaa=None):
        """Enhetene som står i en av listene i kryssjekken mot Elevundersøkelsen, over alle skoleår."""
        return sorted({o for n, per_aar in eu_skoler.items() if nivaa in (None, n) for r in per_aar.values() for o in r[felt]})

    def aar_for(felt, orgnr):
        """Skoleårene en enhet står i en av listene, på tvers av nivå."""
        return sorted({aar for per_aar in eu_skoler.values() for aar, r in per_aar.items() if orgnr in r[felt]})

    unr = sorted(s["orgnr"] for s in skoler if not _ORGNR.fullmatch(s["orgnr"]))
    if unr:
        tekst = (f"{len(unr)} skoler har ikke organisasjonsnummer med ni siffer, men «U» + åtte siffer: "
                 f"{', '.join(unr)}. Alle er norske skoler i utlandet. Mellomformatets `enhet` godtar bare ni siffer "
                 "(`mellom.er_orgnr()`), så tall for dem kan ikke stå i `tall/`. Leseren som møter dem, må legge dem i "
                 "`avvist/` med en egen grunn.")
        if eu_skoler:
            tekst += (" I Elevundersøkelsen har "
                      + " og ".join(f"{len(over_aar('u_nummer', nivaa))} U-numre rad i tabellen for {NIVAANAVN[nivaa]}" for nivaa in eu_skoler)
                      + f". U-numre med rad som ikke står i `skoler`: {', '.join(o for o in over_aar('u_nummer') if o not in unr) or 'ingen'}.")
        avvik.append(tekst)
    forstavelse = "næringskode utenfor kodelisten: "
    ukjent_naering = {k[len(forstavelse):]: a for k, a in logg.antall.items() if k.startswith(forstavelse)}
    if ukjent_naering:
        avvik.append("Næringskoder som brukes på skolene, men ikke står i NSRs kodeliste (kode: antall skoler): "
                     + ", ".join(f"{k}: {a}" for k, a in sorted(ukjent_naering.items())) + ".")
    rensede = [o for o in nsr["antall"]["rensede"] if o in {s["orgnr"] for s in skoler}]
    if rensede:
        avvik.append(f"{len(rensede)} enkeltoppslag er rensede kopier, ikke urørte svar: nettadressen er satt til null av "
                     f"henteren fordi feltet inneholdt en e-postadresse ({', '.join(rensede)}). Disse skolene har `nett` null.")
    co = logg.hvem("adr: personledd")
    if co:
        avvik.append(f"{len(co)} besøksadresser inneholdt et ord som innleder et personnavn ({', '.join(co)}). Leddet er "
                     "fjernet. Se «Det som mangler».")
    uten_eier = sorted(s["orgnr"] for s in skoler if s["eier"] is None)
    if uten_eier:
        avvik.append(f"{len(uten_eier)} skoler har ingen eier i NSR: {', '.join(uten_eier)}.")
    lagt_ned = sorted(s["orgnr"] for s in skoler if any(f["kode"] == "godkjenning_lagt_ned" for f in s["flagg"]))
    if lagt_ned:
        avvik.append(f"Aktive enheter med privatskolegodkjenning i status «LagtNed»: {len(lagt_ned)} ({', '.join(lagt_ned)}).")
    off_godkj = sorted(s["orgnr"] for s in skoler if s["godkjenning"] and s["eierform"] == "O")
    if off_godkj:
        avvik.append(f"Offentlige enheter med en privatskolegodkjenning i NSR: {len(off_godkj)} ({', '.join(off_godkj)}).")
    for s in skoler:
        if s["utland"] and not any(k["kode"] == KAT_UTLAND for k in s["kategorier"]):
            land = (s["adr"] or {}).get("land")
            avvik.append(f"{s['orgnr']} står i kommune {KOMMUNE_UTLAND} (utlandet) uten kategori {KAT_UTLAND}, og er merket `utland` "
                         f"av den grunn. Besøksadressen har land {land or 'ikke oppgitt'}, "
                         f"koordinaten er {'satt' if s['pos'] else 'null'}, og NSRs elevtall er "
                         f"{'ikke oppgitt' if s['elevtall_nsr'] is None else s['elevtall_nsr']}. Den ser ut til å være en "
                         "administrativ enhet og ikke et undervisningssted (antatt). Flagget `utland` holder den utenfor "
                         "skolesidene, og uten koordinat kommer den ikke på noe kart.")
    like_navn = Counter((s["navn"].lower(), s["kommune"]) for s in skoler)
    like = sorted(o for s in skoler for o in [s["orgnr"]] if like_navn[(s["navn"].lower(), s["kommune"])] > 1)
    navn_i_alt = Counter(s["navn"].lower() for s in skoler)
    delte_navn = {navn: antall for navn, antall in navn_i_alt.items() if antall > 1}
    dobbelt_ord = sorted(s["orgnr"] for s in skoler if re.search(r"(?i)(?<!\w)(\w{3,}) \1(?!\w)", s["navn"]))
    avvik.append(f"Navn gjengis som NSR har dem. {len(delte_navn)} navn deles av {sum(delte_navn.values())} skoler i alt. "
                 f"{len(like)} skoler deler navn med en annen skole i samme kommune"
                 + (f" ({', '.join(like)})" if like else "")
                 + f". {len(dobbelt_ord)} navn har samme ord to ganger etter hverandre"
                 + (f" ({', '.join(dobbelt_ord)})" if dobbelt_ord else "")
                 + f". {len(logg.hvem('navn: karakteristikk'))} enheter har et tillegg til navnet i NSRs felt Karakteristikk som ikke er tatt med"
                 + (f" ({', '.join(logg.hvem('navn: karakteristikk'))})" if logg.hvem("navn: karakteristikk") else "")
                 + ". Vis kommunen sammen med navnet, og skill like navn i samme kommune med organisasjonsnummer.")
    svalbard = f"Svalbard: {sum(s['svalbard'] for s in skoler)} skoler står i kommune {KOMMUNE_SVALBARD} og fylke " \
               f"{FYLKE_SVALBARD} i NSR. Kommunen og fylket har egne, merkede poster i kommuner.json og fylker.json."
    if eu_skoler:
        fylker_brukt = sorted({f for per_aar in eu_skoler.values() for r in per_aar.values() for f in r["fylke_svalbard"]})
        if fylker_brukt:
            svalbard += f" Elevundersøkelsen fører kommune {KOMMUNE_SVALBARD} under fylke {' og '.join(fylker_brukt)}, ikke {FYLKE_SVALBARD}."
    avvik.append(svalbard)
    if eu_skoler:
        annet_sted = sorted(set(over_aar("annen_kommune")) | set(over_aar("annet_fylke")))
        if annet_sted:
            avvik.append(
                f"{len(annet_sted)} skoler står i en annen kommune eller et annet fylke i Elevundersøkelsen enn i NSR i dag, "
                "også etter at gamle numre er flyttet: "
                + "; ".join(f"{o} ({'kommune ' + ', '.join(aar_for('annen_kommune', o)) if aar_for('annen_kommune', o) else ''}"
                            f"{' og ' if aar_for('annen_kommune', o) and aar_for('annet_fylke', o) else ''}"
                            f"{'fylke ' + ', '.join(aar_for('annet_fylke', o)) if aar_for('annet_fylke', o) else ''})"
                            for o in annet_sted)
                + ". Registeret plasserer skolen der NSR har den i dag. Summer av skoler per kommune vil derfor ikke stemme "
                "helt med kildens kommunetall for disse årene.")
        annet_nivaa = {nivaa: over_aar("annet_nivaa", nivaa) for nivaa in eu_skoler}
        if any(annet_nivaa.values()):
            avvik.append("Skoler i `skoler` med rad i Elevundersøkelsen på et nivå registeret ikke har dem på: "
                         + "; ".join(f"{NIVAANAVN[nivaa]}: {len(nr)}" + (f" ({', '.join(nr)})" if nr else "")
                                     for nivaa, nr in annet_nivaa.items())
                         + ". Nivået på tall-linjen, ikke feltene `grunnskole` og `videregaende` alene, må styre hvilke tall "
                         "som hører til skolen.")
    rene_vgs = [s for s in skoler if s["videregaende"] and not s["grunnskole"]]
    med_tall = [s for s in rene_vgs if s["elevtall_nsr"] is not None]
    avvik.append(f"NSR har elevtall for {sum(1 for s in skoler if s['videregaende'] and s['elevtall_nsr'] is not None)} av "
                 f"{vgs} videregående skoler. Av de {len(rene_vgs)} som bare er videregående, har {len(med_tall)} et tall "
                 f"({sum(1 for s in med_tall if s['elevtall_nsr'] == 0)} av dem 0), og {sum(1 for s in med_tall if s['trinn'] and s['trinn']['gs'])} "
                 "av disse står med grunnskoletrinn i NSR. `elevtall_nsr` er derfor ikke skolens størrelse for en enhet som "
                 "ikke er grunnskole, og elevtall for videregående må komme fra statistikkbanken. Se «Forbehold ved feltene».")
    avvik.append("Poststed står med store bokstaver i NSR og er ikke endret. Skolenavn er ikke endret utover "
                 "mellomrom i endene.")
    utenfor_tekst = f"{len(nsr['utenfor'])} aktive enheter i kategori 32 uten kategori 1 eller 2 er holdt utenfor " \
                    "`skoler` og står under `utenfor`."
    if eu_skoler:
        utenfor_tekst += " Med rad i Elevundersøkelsen i minst ett år: " + "; ".join(
            f"{NIVAANAVN[nivaa]} {len(over_aar('utenfor', nivaa))}" + (f" ({', '.join(over_aar('utenfor', nivaa))})" if over_aar("utenfor", nivaa) else "")
            for nivaa in eu_skoler) + ". Tall for dem får ingen skole å høre til før det er avgjort om de skal med."
    avvik.append(utenfor_tekst)
    if eu_skoler:
        uten_post = over_aar("ikke_aktive_uten_post")
        avvik.append("`skoler` har bare enheter som er aktive i NSR i dag. Elevundersøkelsen har i tillegg skoler som ikke "
                     "lenger er aktive: "
                     + "; ".join(f"{NIVAANAVN[nivaa]} " + ", ".join(f"{len(r['ikke_aktive'])} i {aar}" for aar, r in per_aar.items())
                                 for nivaa, per_aar in eu_skoler.items())
                     + f". Over alle år er det {len(over_aar('ikke_aktive'))} enheter. {len(over_aar('ikke_aktive')) - len(uten_post)} av dem "
                     f"står i `ikke_aktive` med navn, nivå og sted. {len(uten_post)} gjør det ikke, fordi de ikke har kategori 1, 2 "
                     f"eller 32 i NSR i dag" + (f" ({', '.join(uten_post)})" if uten_post else "")
                     + ". Tall for en enhet uten post i `skoler` gir ingen skoleside.")
    avvik.append("Flaggene `privatskole_kap6a` og `fylkeskommunal_grunnskole` er lagt til utover listen i oppdraget.")

    hentet_nsr = nsr["raa"].hentet()
    skolefil = {
        "kilde": {
            "navn": "Nasjonalt skoleregister (NSR), Utdanningsdirektoratet",
            "adresse": "https://data-nsr.udir.no/v4",
            "manifest": "raadata/nsr/manifest.jsonl",
            "hentet": hentet_nsr,
            "nyeste_endring_i_nsr": nsr["nyeste_endring"],
            "utvalg": "aktive enheter med skolekategori 1 (Grunnskole) eller 2 (Videregående skole)",
            "utenfor": "aktive enheter med skolekategori 32 (Grunnopplæring) uten kategori 1 eller 2",
            "ikke_aktive": "enheter som ikke er aktive, med skolekategori 1, 2 eller 32 (bare fra enhetslisten)",
            "lest": {
                "enhetsliste": {"sider": nsr["antall"]["sider"], "enheter": nsr["antall"]["enheter"],
                                "aktive": nsr["antall"]["aktive"]},
                "kategorilister": list(KATEGORILISTER),
                "kodelister": list(KODELISTER),
                "enkeltoppslag": len(skoler) + len(nsr["utenfor"]),
                "enkeltoppslag_renset_av_henteren": len(nsr["antall"]["rensede"]),
            },
            "laget_av": "bygg/les_register.py",
        },
        "kodelister": nsr["kodelister"],
        "forbehold": dict(FORBEHOLD),
        "skoler": skoler,
        "utenfor": nsr["utenfor"],
        "ikke_aktive": nsr["ikke_aktive"],
    }
    kilde_kommuner = {
        "navn": "Kartverket (kommuneinfo) og Utdanningsdirektoratets NXR (historikk og KOSTRA-grupper)",
        "adresser": ["https://ws.geonorge.no/kommuneinfo/v1", "https://data-nxr-fellestjeneste.udir.no/api/v1"],
        "manifest": "raadata/kommuner/manifest.jsonl",
        "hentet": kom["raa"].hentet(),
        "lest": sorted(kom["raa"].lest),
        "laget_av": "bygg/les_register.py",
    }
    kommunefil = {"kilde": kilde_kommuner, "kommuner": kom["kommuner"], "gamle": kom["gamle_kommuner"]}
    fylkefil = {"kilde": kilde_kommuner, "fylker": kom["fylker"], "gamle": kom["gamle_fylker"]}

    rapport = lag_rapport(nsr, kom, skoler, kontroller, avvik, eu)
    filer = {
        f"{NAVN}/skoler.json": json_tekst(skolefil),
        f"{NAVN}/kommuner.json": json_tekst(kommunefil),
        f"{NAVN}/fylker.json": json_tekst(fylkefil),
        f"rapport/{NAVN}.md": rapport if rapport.endswith("\n") else rapport + "\n",
    }
    for navn, innhold in (("skoler.json", skolefil), ("kommuner.json", kommunefil), ("fylker.json", fylkefil)):
        sjekk_uten_krollalfa(innhold, navn)
    for sti, tekst in filer.items():
        if "@" in tekst:
            raise PersonvernFeil(f"{sti}: krøllalfa i teksten som skulle skrives ut. Ingenting er skrevet.")
    oppsummering = {
        "skoler": len(skoler), "grunnskoler": gs, "videregaende": vgs, "begge": begge,
        "utenfor": len(nsr["utenfor"]), "ikke_aktive": len(nsr["ikke_aktive"]),
        "kommuner": sum(1 for k in kom["kommuner"] if k["merke"] is None),
        "fylker": sum(1 for f in kom["fylker"] if f["merke"] is None),
        "gamle_kommuner": len(kom["gamle_kommuner"]), "gamle_fylker": len(kom["gamle_fylker"]),
        "med_flagg": sum(1 for s in skoler if s["flagg"]),
        "kontroller_med_avvik": [k[0] for k in kontroller if k[1] == "AVVIK"],
    }
    return filer, oppsummering


def main(argv=None):
    p = argparse.ArgumentParser(description="Leser NSR og kommuneinndelingen til mellomlager/register/.")
    p.add_argument("--ut", type=Path, default=mellom.MELLOMLAGER, help="mappen det skrives til (standard: mellomlager/)")
    p.add_argument("--raa", type=Path, default=None, help="mappen rådataene leses fra (standard: raadata/)")
    a = p.parse_args(argv)
    try:
        filer, o = lag_filer(a.raa)
    except LeseFeil as feil:
        print(f"STOPPET: {feil}", file=sys.stderr)
        return 1
    for sti, tekst in filer.items():
        _skriv_atomisk(a.ut / sti, tekst)
        print(f"skrev {a.ut / sti} ({_tusen(len(tekst.encode('utf-8')))} byte)")
    print(f"{_tusen(o['skoler'])} skoler: {_tusen(o['grunnskoler'])} grunnskoler, {o['videregaende']} videregående, "
          f"{o['begge']} begge deler. {o['med_flagg']} har minst ett flagg. {o['utenfor']} enheter utenfor, "
          f"{_tusen(o['ikke_aktive'])} ikke aktive.")
    print(f"{o['kommuner']} kommuner og {o['fylker']} fylker. {o['gamle_kommuner']} gamle kommunenumre, "
          f"{o['gamle_fylker']} gamle fylkesnumre.")
    if o["kontroller_med_avvik"]:
        print("Kontroller med avvik: " + "; ".join(o["kontroller_med_avvik"]))
        return 2
    print("Alle kontroller i orden.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
