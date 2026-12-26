#!/usr/bin/env python3
"""Kontrollerer datafilene nettsidene leser, mot docs/datakontrakt.md. Kjøres før hver publisering.

    python3 -I kontroll/sjekk_data.py
    python3 -I kontroll/sjekk_data.py --data <mappe> --oppsett <mappe> --mellomlager <mappe>
                                      [--streng] [--alle] [--maks N]

Programmet er frittstående: det bruker bare Pythons standardbibliotek og importerer ingenting fra
bygg/. Det leser en datamappe (standard nettside/data) og oppsettet (standard oppsett/), og kontrollerer
nesten alt ut fra filene selv, slik en leser av nettstedet får dem. Det endrer ingenting.

Noen spørsmål kan ikke avgjøres av filene alene: hvor mange enheter i en kommune eller et fylke som er
skjermet, for enheter uten side står ikke i filene, og hva kilden har bak det som ikke vises. Finnes
mellomlageret (standard mellomlager/, og mappene i TILLEGG ved siden av), leser kontrollen det selv.
Finnes det ikke, blir et områdetall som står åpent mens nøyaktig én skole med side er skjermet, en merknad
i stedet for et brudd.

Avslutter med 0 når det ikke finner brudd, og med 1 når det finner brudd eller ikke kan lese filene.

Det som kontrolleres (regelen i hakeparentes står foran hvert brudd):
  [filer]      nøyaktig de filene kontrakten nevner: én per skole, kommune og fylke, og de faste
  [json]       UTF-8 uten byterekkefølgemerke, gyldig JSON, ingen doble nøkler, ingen NaN
  [form]       nøkler i fast rekkefølge, typer og lovlige verdier i hvert felt (punkt 2–8)
  [celle]      lovlige celleverdier og riktig avrunding
  [n-null]     n er null når cellen ikke er et tall (antall bak et skjermet tall, punkt 9)
  [mobbing-x]  mobbetall før 2023-24 er «x» for skoler, kommuner og fylker med bare én kommune. Ellers står
               «x» bare for tall for kommuner og fylker, og for andeler. Hvilke indikatorer som er
               mobbetall, finner kontrollen selv av id, navn og korttekst (eller «visFra» i oppsettet)
  [utledning]  et tall for en kommune eller et fylke er «x» når, og bare når, et skjermet skoletall ellers
               kunne regnes ut: nøyaktig én enhet i området (med eller uten side) er skjermet, eller
               områdets antall minus de åpne enhetene er 0 eller alle som er igjen. Medianer er unntatt når
               området har mer enn én skole med åpent tall. Det er også «x» når siden bare viser én skole med tallet
               og den er skjermet, og når snittet til en skjermet skole må ligge i et smalt område (0,6 på skalaene
               1–5 og 1–6, 6 grunnskolepoeng)
  [ytter]      en andel på 0 eller 100 prosent for et område står ikke åpent når minst én enhet i området er
               skjermet. Det samme gjelder et samlet tall når studieforberedende eller yrkesfag er skjermet
  [delt]       nøyaktig ett av tre er aldri lukket: det samlede tallet, studieforberedende og yrkesfag. Det
               samme gjelder utfallene som summerer til «ikke videre til et høyere nivå». Gjelder også skoler, og
               også når tallet er lukket fordi det gjelder færre enn 5 personer
  [sammen]     fritatt og ikke deltatt på nasjonale prøver: er en av andelene for trinnet skjermet, står ingen av dem åpent
  [svar]       et enkeltspørsmål i Elevundersøkelsen som er skjermet, er ikke nesten kjent av tallet det inngår i:
               området det må ligge i, er bredere enn 0,6 poeng. Gjelder også når skolens tall er lukket, men
               kommunens tall og de andre skolene gir det
  [gjennomforing] tallene fra Statistisk sentralbyrå står bare for fylker og landet, er lik mellomlager_ssb/, og
               har kilde og lisens
  [tekst]      tekstene ved tallene er dem som står i oppsett/tekster.json, høyst tre forbehold per tall, og ingen
               ord som bare er for den som bygger
  [nevner]     andeler i prosent er «x» når, og bare når, nevneren er kjent og under 5 personer. Mobbetall
               er unntatt. Oppgir ikke kilden nevneren, er den det største av elevtallet på trinnet samme
               skoleår og antallet som svarte eller deltok
  [svarprosent] svarprosenten står ikke åpent ved siden av skjermede tall fra samme undersøkelse når
               ingen av de andre tallene viser antall svar, og heller ikke for en kommune eller et fylke
               der nøyaktig én skole har den som «x», eller der den er 0 eller 100 og minst én har det
  [mestring]   mestringsnivå vises bare som hel fordeling: er ett nivå skjermet i kilden, står hele
               fordelingen som «s», uten antall. Kommunene har ingen fordelinger
  [tilbud]     programområder bare med elever, og uten antall. Ingen av disse tallene
               står i lister eller i kommune- og fylkestabellene
  [program]    fylkessiden har hver videregående skole med side i fylket én gang, med nøyaktig områdene i skolefilen,
               uten antall, og programmene er dem skolefilen har elever på
  [fag]        fag står bare med navn: ingen tall noe sted i feltet. «x» når færre enn 5 elever går på 8.–10. trinn
  [sfo]        åpenbare feil i SFO-tallene er «u», pris og timer står sammen, og antall barn bare fra 5
  [g-regel]    «g» står ikke for et trinn der skolen har et tall eller et skjermet tall samme periode, og
               elevtallet på et trinn er 0 bare der skolen har et slikt tall
  [nokkel]     bare tallnøkler fra oppsettet, i oppsettets rekkefølge og for enhetens grupper
  [periode]    seriene har periodene i meta.json, eldste først
  [henvisning] alle skoler det vises til (like, nærmeste, tabeller, lister, søk), har side
  [samsvar]    samme opplysning er lik i alle filene der den står
  [nivaa]      nivåord og «faa» bare der reglene tillater, og riktig der det kan regnes etter
  [fordeling]  [p10, p50, p90, antall] stiger, bygger på minst 10 skoler, og stemmer med skolefilene
  [bidrag]     skolebidrag: status, tall, historikk og tellinger
  [like]       skoler av samme type og størrelse
  [naer]       skoler i nærheten
  [egen]       «egen» er sann nøyaktig for skolene mønsteret i oppsett/eier.json treffer, og «eier.skoler» i meta.json og «egne» i
               listene er de samme skolene
  [meta]       meta.json mot oppsettet og mot de andre filene
  [versjon]    versjonen i meta.json er SHA-256 av alle filene (meta.json med tomt versjonsfelt), så
               ingen fil er endret etter bygget
  [side]       hver skole med side har elever i siste elevtall eller et tall i nyeste periode
  Punkt 9, det som aldri skal stå i filene:
  [9-alfa]     krøllalfa (og dermed e-postadresser)
  [9-telefon]  telefonnumre og sifferrekker som ligner fødselsnummer
  [9-person]   postadresser og personledd (postboks, c/o, v/, att, rektor, kontaktperson) og navn
               som ikke ser ut som en skole eller en organisasjon
  [9-mobbeantall] antallet bak et mobbetall er antall svar (likt Trivsel), ikke antall som oppgir mobbing
  [9-plass]    plassnummer eller rangering
  [9-oppdiktet] navn fra oppsett/oppdiktet.json
  [9-uten-side] organisasjonsnumre som ikke hører til en skole med side, og enheter i utelat.json

Merknader teller ikke som brudd. Med --streng blir tekster i meta.json som ikke er like oppsettet
(kort og forklaring), til brudd. Bruk --streng på det siste bygget før publisering.

Fra Python: sjekk(datamappe, oppsettmappe, streng=False, mellomlager=None) -> Resultat (brudd, merknader, tellinger).
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import os
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

ROT = Path(__file__).resolve().parent.parent

# ---------------------------------------------------------------- faste verdier fra kontrakten

CELLETEGN = ("s", "u", "g", "x")
NIVAAORD = ("over", "som", "under")
NIVAAREGLER = (None, "snitt", "intervall", "andel")
GRUPPER = ("b", "u", "vgs")
ALLE_GRUPPER = ("b", "u", "vgs", "gs")
B_TRINN = ("1", "2", "3", "4", "5", "6", "7")
U_TRINN = ("8", "9", "10")
GS_TRINN = B_TRINN + U_TRINN
VGS_TRINN = ("vg1", "vg2", "vg3")
TRINNGRUPPER = {"1-4": ("1", "2", "3", "4"), "5-7": ("5", "6", "7"), "8-10": ("8", "9", "10")}
GRUPPE_FOR_TRINNGRUPPE = {"1-4": "b", "5-7": "b", "8-10": "u"}
BIDRAG_TRINN = ("1-4", "5-7", "8-10")
STATUS_MED_TALL = ("over", "som", "under")
STATUS_UTEN_TALL = ("ikke_beregnet", "privat")
VISROLLER = ("hoved", "inntak", "flere")
# Mobbetall for skoler og kommuner vises fra denne perioden. Regelen gjelder hver indikator som har «mobb»
# i id, navn eller korttekst, eller som har «visFra» i oppsettet. Kontrollen bruker ikke byggets liste.
MOBBING_MONSTER, MOBBING_FRA = re.compile(r"mobb", re.IGNORECASE), "2023-24"
TRIVSEL_ETTER_PUNKTUM = "trivsel"   # mobbetallets antall sammenlignes med Trivsel fra samme undersøkelse
SVARPROSENT = "svarprosent"         # rollen i oppsettet for svarprosenten i en undersøkelse
ELEVER_GS, ELEVER_VGS, PROGRAM = "elever", "velever", "velever.prog."
PROGRAM_SAMLET = ("sfb", "yrk")
MINSTE_ANTALL = 20          # nivåord og fordeling krever minst så mange bak tallet
MINSTE_FORDELING = 10       # færre skoler med tall gir ingen fordeling
MINSTE_LIKE = 10
MINSTE_SVARPROSENT = 50     # svarte en mindre del av trinnet på undersøkelsen, står det ikke noe nivåord
MINSTE_NEVNER = 5           # andeler med færre personer i nevneren vises ikke
MINSTE_VIST = 5             # færre barn i SFO vises ikke, og færre elever på 8.–10. trinn gir ingen fagliste
IKKE_DELTOK = ("fritatt", "ikke_deltatt")       # rollene i oppsettet for andelene som bare vises sammen
# Snitt med faste ender: måleenhet -> (laveste, høyeste, hvor smalt området må være for at snittet er nesten kjent).
SKALAER = {"gjennomsnitt på skala 1–5": (1, 5, Decimal("0.6")), "karakter": (1, 6, Decimal("0.6")),
           "karakter (1–6)": (1, 6, Decimal("0.6")), "poeng": (10, 60, Decimal(6))}
MINSTE_PRIVATE = 5          # færre private skoler i fylket: samletallet for private vises ikke
TILLEGG = ("mellomlager_tillegg", "mellomlager_sporsmal")      # mellomlagre ved siden av hovedmappen
SSB = "mellomlager_ssb"     # gjennomføring fra Statistisk sentralbyrå, leses for seg
SMALEST = Decimal("0.6")    # et skjermet spørsmål som må ligge i et så smalt område, er nesten kjent
MAKS_FORBEHOLD = 3
DELROLLER = ("studieforberedende", "yrkesfag")
# Utfallene av en overgang som summerer til «ikke videre til et høyere nivå».
SUMGRUPPER = {"vovergang.ikke_progresjon": ("vovergang.repetisjon", "vovergang.omvalg", "vovergang.ute")}
# Grensene for åpenbare feil i SFO-tallene (docs/beslutninger.md punkt 7). Kontrollen har dem selv.
SFO_MAKS_TIMER, SFO_MIN_TIMER_HELTID = 40, 6
MAKS_NAER_KM = 50           # skoler lenger unna er ikke «i nærheten»
TELLER_ELEVER = re.compile(r"antall (?:elever|svar)\b", re.IGNORECASE)     # nBetyr der «få elever» passer
# Størrelsesbåndene i docs/beslutninger.md punkt 4: øvre grense (ikke med) for hvert bånd.
BAAND_GS = (100, 300, None)
BAAND_VGS = (170, 678, None)
MAAL_BYTE = 40_000_000      # målet for samlet størrelse; over målet er en merknad, ikke et brudd

FASTE_FILER = ("meta.json", "sok.json", "land.json", "liste/b.json", "liste/u.json", "liste/vgs.json")

SKOLE_NOKLER = ("orgnr", "navn", "registernavn", "kommune", "fylke", "eierform", "eier", "egen", "adr", "pos", "nett", "maalform",
                "grupper", "elever", "like", "bidrag", "bidragGrunn", "tall", "mestring", "tilbud", "naer")
KOMMUNE_NOKLER = ("nr", "navn", "andreNavn", "fylke", "tall", "bidrag", "bidragFordeling", "skoler")
FYLKE_NOKLER = ("nr", "navn", "andreNavn", "kommuner", "tall", "mestring", "gjennomforing", "utdanningsprogram", "bidrag", "bidragFordeling",
                "ford", "skoler")
LAND_NOKLER = ("tall", "utvalg", "mestring", "tilbud", "gjennomforing", "bidrag", "bidragFordeling", "ford")
LISTE_NOKLER = ("gruppe", "kolonner", "periode", "egne", "skoler")
SOK_NOKLER = ("skoler", "kommuner", "fylker", "registernavn")
META_NOKLER = ("proveversjon", "hentet", "versjon", "eier", "kilder", "antall", "deler", "merker", "variantnavn",
               "grupper", "celletekst", "fylker", "ind", "bidrag", "mestring", "tilbud", "gjennomforing", "fellesForbehold")
META_SSB_NOKLER = ("navn", "forklaring", "ind", "variantnavn", "perioder", "periodenavn", "siste", "land", "kilde", "lenke", "lisens",
                   "forbehold")
META_SSB_IND_NOKLER = ("navn", "kort", "forklaring", "enhet", "des", "lavBedre", "nBetyr", "forbehold", "aarForbehold")
META_MESTRING_NOKLER = ("navn", "forklaring", "nBetyr", "merke", "nivaaer", "perioder", "siste", "land", "kilde", "forbehold",
                        "aarForbehold")
META_IND_NOKLER = ("navn", "kort", "forklaring", "enhet", "des", "lavBedre", "del", "rang", "rolle", "til", "nivaa",
                   "liste", "merke", "vis", "kilde", "nBetyr", "forbehold", "aarForbehold", "perioder", "siste", "land")
BIDRAG_SKOLE_NOKLER = ("trinn", "status", "periode", "v", "lav", "hoy", "n", "faktisk", "forventet", "historikk",
                       "fordeling")
BIDRAG_OMRAADE_NOKLER = ("trinn", "utvalg", "status", "periode", "v", "lav", "hoy", "n", "historikk")
SKOLERAD_NOKLER = ("orgnr", "navn", "grupper", "eierform", "egen", "elever", "bidrag", "t")
SKOLERAD_VALGFRIE = ("eleverVgs",)  # tillegg: elevtallet i videregående for skoler som også har grunnskole

# Ord som hører hjemme i mellomlageret og koden, ikke i tekster for foreldre.
_UTVIKLERORD = re.compile(r"\bst «|EUIndeks|EUSpoersmaal|AntallBesvart|OppdatertDatoTid|\brapporte?n?e? [A-Z]+_|versjonsmerke|mellomlager|"
                          r"\bkolonnen\b|\bvariant(?:en)?\b|\bcellen?\b|\bnøkkel|\(n\)|\bJSON\b|\bAPI\b|\bnull\b", re.IGNORECASE)
_ORGNR = re.compile(r"\d{9}")
_KOMMUNENR = re.compile(r"\d{4}")
_FYLKENR = re.compile(r"\d{2}")
_POSTNR = re.compile(r"\d{4}")
_DATO = re.compile(r"\d{4}-\d{2}-\d{2}")
_PERIODE = re.compile(r"\d{4}(?:-\d{2}|\+\d{4})?")
_BIDRAGPERIODE = re.compile(r"\d{4}\+\d{4}")
_VERSJON = re.compile(r"[0-9a-f]{12}")
_NETT = re.compile(r"https?://[^\s\"<>]+")
_STYRETEGN = re.compile(r"[\x00-\x1f\x7f\ufeff]")

# Punkt 9. Mønstrene er med vilje brede: et treff skal leses av et menneske.
# Åtte siffer på rad, i par, som 3+2+3 eller 4+4, med mellomrom, punktum eller bindestrek mellom gruppene.
# To årstall etter hverandre («2021-2022») er ikke et telefonnummer.
_TELEFON = re.compile(r"(?<![\d.,])(?:\+47[ -]?)?(?:\d{8}|\d{2}([ .-])\d{2}\1\d{2}\1\d{2}|\d{3}([ .-])\d{2}\2\d{3}"
                      r"|(?!(?:19[89]\d|20[0-3]\d)[ -](?:19[89]\d|20[0-3]\d))\d{4}[ -]\d{4})(?!\d)")
_FODSELSNR = re.compile(r"(?<!\d)(?:\d{11}|\d{6}[ -]\d{5})(?!\d)")
_POSTLEDD = re.compile(r"(?i)(\bpostboks\b|\bpost ?box\b|\bp\.?b\.? ?\d|\bpb\b|\bboks \d|\bserviceboks\b|\bpostadresse\b)")
_PERSONLEDD = re.compile(r"(?i)(\bc/o\b|\bv/|\batt(?:n)?\b[.:]?|\bkontaktperson\b|\bkontakt:|\bdaglig leder\b|"
                         r"\bstyreleder\b|\binnehaver\b|\btlf\b|\btelefon\b(?!veien|vegen)|\be-?post\b)")
# En tittel foran et navn. «Rektorveien 10» og «Rektor Berntsens gate 9» er gatenavn og slipper gjennom.
_TITTEL = re.compile(r"(?i)\b(rektor|styrer|inspektør|avdelingsleder|skoleleder)\b"
                     r"(?!\s+\S+s\s+(?:gate|gata|vei|veg|veien|vegen|plass|allé|alle)\b)")
_ENHETSNUMMER = re.compile(r"(?<![\dA-Za-z])(?:\d{9}|U\d{8})(?![\dA-Za-z])")
_PLASSNOKKEL = re.compile(r"(?i)(plass|plassnummer|plassering|rangering|rangert|rank|ranking|posisjon)")
_PLASSTEKST = re.compile(r"(?i)(\bnr\.? ?\d+ av \d+|\bplass \d+ av\b|\brangert som\b|\b\d+\. ?plass\b)")
# Ord som viser at et navn er en skole eller en organisasjon. Et skolenavn eller eiernavn uten noe slikt
# ord stopper kontrollen, så noen må lese navnet. Er det i orden, legges ordet (eller navnet) til her.
_ORGORD = re.compile(
    r"(?i)(\bkommune\b|\bfylkeskommune\b|\bherad\b|\bsuohkan\b|\bgielda\b|\btjïelte\b|\blokalstyre\b|"
    r"\bas\b|\ba/s\b|\bsa\b|\bba\b|\bsti\b|\biks\b|\bkf\b|\bstiftelse|\bstifting|\bforening|\bassociation\b|"
    r"lag\b|skole|skule|skuvla|skuvle|skåvllå|school|gymnas|\bvgs\b|videregående|vidaregåande|akademi|college|lycee|"
    r"montessori|steiner|waldorf|"
    r"oppvekst|senter\b|sentret\b|\bgard\b|opplæring|læring|\btun\b|\bskoler\b|\bskular\b|utdanning|"
    r"\bstaten\b|departement|direktorat|\bkirke|\bmenighet|\bmisjon|samfunn|\bfond\b|\blegat\b)")
GODKJENTE_NAVN = frozenset()      # navn uten slike ord som er lest og funnet i orden (ingen i dag)


class Resultat:
    """Samler brudd, merknader og tellinger."""

    def __init__(self):
        self.brudd = defaultdict(list)      # regel -> [(fil, tekst)]
        self.merknader = []
        self.tellinger = Counter()          # hva som er kontrollert, og hvor mye

    def b(self, regel, fil, tekst):
        self.brudd[regel].append((fil, tekst))

    def m(self, tekst):
        self.merknader.append(tekst)

    def t(self, hva, antall=1):
        self.tellinger[hva] += antall

    @property
    def antall_brudd(self):
        return sum(len(v) for v in self.brudd.values())


class Nokkel:
    """Ett tall nettstedet viser: indikator og variant, med det kontrollen trenger om det."""
    __slots__ = ("ind", "variant", "id", "gruppe", "visgruppe", "visrolle", "nivaa", "rang", "liste", "des",
                 "perioder", "siste", "nr", "prosent")

    def __init__(self, ind, variant, visgruppe, visrolle, post, nr):
        self.ind, self.variant, self.id = ind, variant, f"{ind}|{variant}"
        self.visgruppe, self.visrolle = visgruppe, visrolle
        self.gruppe = gruppe_for(variant, visgruppe)
        self.nivaa, self.rang, self.liste = post.get("nivaa"), post.get("rang"), post.get("liste")
        self.des, self.perioder, self.siste, self.nr, self.prosent = None, [], None, nr, False


def gruppe_for(variant, visgruppe):
    """Sammenligningsgruppen et tall hører til (datakontrakten punkt 1)."""
    if variant in B_TRINN or variant in ("1-4", "5-7", "1-7"):
        return "b"
    if variant in U_TRINN or variant == "8-10":
        return "u"
    if variant.startswith("vg"):
        return "vgs"
    if variant == "alle" and visgruppe in ("vgs", "gs"):
        return visgruppe
    return None


def trinn_for(variant, gruppe):
    if variant in TRINNGRUPPER:
        return TRINNGRUPPER[variant]
    if variant == "1-7":
        return B_TRINN
    if variant == "alle":
        return VGS_TRINN if gruppe == "vgs" else GS_TRINN
    if variant.startswith("vg"):
        return (variant.split(".")[0],)
    return (variant,)


# ---------------------------------------------------------------- små hjelpere

def er_heltall(x):
    return type(x) is int


def er_tall(x):
    return type(x) in (int, float) and math.isfinite(x)


def des(x):
    """Tallet som desimaltall, slik det står i filen (4.1 er nøyaktig 4,1)."""
    return Decimal(repr(x)) if type(x) is float else Decimal(x)


_ETTER_Z = str.maketrans({"æ": "{", "ø": "|", "å": "}"})


def sorteringsnokkel(navn):
    """Norsk alfabetisk rekkefølge uten hensyn til store og små bokstaver: æ, ø og å sist.

    Navnet settes først sammen (NFC), så en «å» skrevet som a med løs ring sorteres som å."""
    ut = []
    for tegn in unicodedata.normalize("NFC", navn).casefold():
        if tegn in "æøå":
            ut.append(tegn)
        else:
            ut.append("".join(c for c in unicodedata.normalize("NFD", tegn) if not unicodedata.combining(c)))
    return "".join(ut).translate(_ETTER_Z)


def pent_sted(sted):
    """Poststedet med stor forbokstav i hvert ord og etter bindestrek. «i», «og», «på» og «ved» er små."""
    ut = []
    for nr, ordet in enumerate(sted.split()):
        smaa = ordet.lower()
        if nr > 0 and smaa in ("i", "og", "på", "ved"):
            ut.append(smaa)
        else:
            ut.append("-".join(d[:1].upper() + d[1:].lower() for d in ordet.split("-")))
    return " ".join(ut)


def avstand_km(a, b):
    b1, l1, b2, l2 = math.radians(a[0]), math.radians(a[1]), math.radians(b[0]), math.radians(b[1])
    h = math.sin((b2 - b1) / 2) ** 2 + math.cos(b1) * math.cos(b2) * math.sin((l2 - l1) / 2) ** 2
    return 2 * 6371.0 * math.asin(min(1.0, math.sqrt(h)))


def baand(elever, vgs):
    if elever is None:
        return None
    for nr, grense in enumerate(BAAND_VGS if vgs else BAAND_GS):
        if grense is None or elever < grense:
            return nr
    return None


def prosentiler(verdier):
    """[p10, p50, p90] med lineær interpolasjon, som desimaltall. verdier er desimaltall."""
    x = sorted(verdier)
    antall = len(x)
    ut = []
    for p in (10, 50, 90):
        hel, rest = divmod((antall - 1) * p, 100)
        ut.append(x[hel] if rest == 0 else x[hel] + (x[hel + 1] - x[hel]) * Decimal(rest) / 100)
    return ut


def tosidig_p(treff, n, andel):
    """p-verdien for en eksakt binomisk prøving: to ganger sannsynligheten for et utfall minst så langt ut på
    samme side som det observerte. Regnet med logaritmer, uavhengig av byggets heltallsregning."""
    if not 0 < andel < 1:
        return 1.0 if treff == n * andel else 0.0
    ln_p, ln_q, ln_n = math.log(andel), math.log1p(-andel), math.lgamma(n + 1)
    omraade = range(0, treff + 1) if treff <= n * andel else range(treff, n + 1)
    return min(1.0, 2 * math.fsum(math.exp(ln_n - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * ln_p + (n - i) * ln_q)
                                  for i in omraade))


def _ingen_doble(par):
    ut = {}
    for k, v in par:
        if k in ut:
            raise ValueError(f"nøkkelen {k!r} står to ganger i samme objekt")
        ut[k] = v
    return ut


def _ingen_konstant(navn):
    raise ValueError(f"{navn} er ikke lov i JSON")


def tekster_i(obj, ut, sti=""):
    """Alle tekster i et JSON-objekt: nøkler og verdier, med feltet de står i."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            ut.append((k, sti + "{nøkkel}"))
            tekster_i(v, ut, f"{sti}.{k}" if "|" not in k and not k.isdigit() else f"{sti}.*")
    elif isinstance(obj, list):
        for v in obj:
            tekster_i(v, ut, sti + "[]")
    elif isinstance(obj, str):
        ut.append((obj, sti))


# ---------------------------------------------------------------- kontrollen

class Kontroll:
    def __init__(self, datamappe, oppsettmappe, streng=False, mellomlager=None):
        self.data, self.oppsettmappe, self.streng = Path(datamappe), Path(oppsettmappe), streng
        self.mellomlager = Path(mellomlager) if mellomlager else None
        self.r = Resultat()
        self.fil = ""
        self.tekster = defaultdict(set)     # tekst -> {(fil, felt)}, høyst noen få steder per tekst
        self.navnefelt = {}                 # tekst -> (fil, felt) for skolenavn, eiernavn og gateadresser
        self.skolenavn = {}                 # skolenavn og eiernavn i skolefilene -> (fil, felt)
        self.vis_fra = {}                   # ind -> første periode som vises for skoler og kommuner (mobbetall)
        self.svar_ind = set()               # indikatorene som er svarprosent
        self.prosent_ind = set()            # alle indikatorene i prosent, også mobbetall
        self.median_ind = set()             # indikatorene som er medianer («maal» i oppsettet)
        self.deler = {}                     # nøkkel -> [nøkkelen for studieforberedende, nøkkelen for yrkesfag]
        self.aapne = defaultdict(list)      # (nøkkel, periode) -> [(enhet, andel, antall)] for åpne skoletall i mellomlageret
        self.sporsmaal = {}                 # nøkkel -> (antall spørsmål i tallet, [nøklene for enkeltspørsmålene vi viser])
        self.svar_raa = {}                  # (enhet, nøkkel, periode) -> (st, v, n) i mellomlageret, for tallene i self.sporsmaal
        self.svar_n = {}                    # (enhet, nøkkel uten nevner, periode) -> flest svar eller deltakere
        self.linjer = {}                    # (enhet, ind, variant) -> {periode: (st, v, n, raa)} for tallene i tilbud.json
        self.raa_svar = {}                  # (enhet, nøkkel, periode) -> områdets svarprosent i mellomlageret
        self.raa_v = {}                     # (enhet, nøkkel, periode) -> (andel, antall) for områder i mellomlageret
        self.sfo_sett = []                  # SFO-tallene i skolefilene
        self.skolerad = {}                  # orgnr -> (eierform, bidrag) til tellingen av private skoler
        self.andel_ind = set()              # indikatorene som er andeler i prosent og ikke mobbetall
        self.n_betyr = {}                   # ind -> nBetyr i meta.json
        self.skala = {}                     # ind -> posten i SKALAER, for snitt med faste ender
        self.sammen = {}                    # nøkkel -> de andre nøklene for fritatt og ikke deltatt på samme trinn
        self.skjermede_enh = defaultdict(list)      # (nøkkel, periode) -> [enheter] med skjermet snitt i mellomlageret
        self.elevtall = {}                  # (enhet, nøkkel, periode) -> elevtall i mellomlageret
        self.med_tall = Counter()           # (bokstav, nr, nøkkel, periode) -> skoler med side der tallet vises
        self.ind_med_x = set()              # indikatorene som har minst én celle «x»
        self.en_kommune = set()             # fylkene som består av én kommune
        self.svar_x = Counter()             # (bokstav, nr, nøkkel, periode) -> skoler med svarprosenten som «x»
        self.skjermede = None               # (bokstav, nr, nøkkel, periode) -> skjermede enheter i en periode som vises
        self.alle_skjermede = Counter()     # det samme, også for periodene der skolene ikke vises
        self.raa_n = {}                     # (enhet, nøkkel, periode) -> nevneren for andeler i mellomlageret
        self.en_synlig_skjermet = 0         # åpne områdetall der nøyaktig én skole med side er skjermet
        self.skoler = {}                    # orgnr -> sammendrag av skolefilen
        self.byte = 0

    # ------------------------------------------------------------ hjelpere

    def b(self, regel, tekst, fil=None):
        self.r.b(regel, self.fil if fil is None else fil, tekst)

    def nokler(self, hvor, obj, ventet, valgfrie=()):
        if not isinstance(obj, dict):
            self.b("form", f"{hvor}: skal være et objekt, er {type(obj).__name__}")
            return False
        faktiske = [k for k in obj if k not in valgfrie]
        if faktiske != list(ventet):
            ekstra = [k for k in faktiske if k not in ventet]
            mangler = [k for k in ventet if k not in obj]
            if ekstra or mangler:
                self.b("form", f"{hvor}: " + "; ".join(x for x in (
                    f"ukjente nøkler {ekstra}" if ekstra else "", f"mangler {mangler}" if mangler else "") if x))
            else:
                self.b("form", f"{hvor}: nøklene står ikke i kontraktens rekkefølge: {faktiske}")
            return not mangler
        return True

    def tekst(self, hvor, v, tom_ok=False, null_ok=False, navnefelt=False):
        if v is None and null_ok:
            return True
        if not isinstance(v, str) or (not v and not tom_ok) or v != v.strip() or _STYRETEGN.search(v):
            self.b("form", f"{hvor}: skal være en tekst uten styretegn og uten mellomrom i endene, er {v!r}")
            return False
        if navnefelt:
            self.navnefelt.setdefault(v, (self.fil, hvor))
        return True

    def liste(self, hvor, v, lengde=None):
        if type(v) is not list or (lengde is not None and len(v) != lengde):
            self.b("form", f"{hvor}: skal være en liste" + (f" med {lengde} ledd" if lengde is not None else ""))
            return False
        return True

    def verdi(self, hvor, v, d, regel="celle"):
        """Et tall avrundet til d desimaler. Heltall når d er 0."""
        if not er_tall(v):
            self.b(regel, f"{hvor}: skal være et tall, er {v!r}")
            return False
        if d == 0:
            if not er_heltall(v):
                self.b(regel, f"{hvor}: skal være et heltall, er {v!r}")
                return False
            return True
        skalert = v * 10 ** d
        if abs(skalert - round(skalert)) > 1e-6:
            self.b(regel, f"{hvor}: skal ha høyst {d} desimaler, er {v!r}")
            return False
        return True

    def antall(self, hvor, n, null_ok=True, regel="form"):
        if n is None and null_ok:
            return True
        if not er_heltall(n) or n < 0:
            self.b(regel, f"{hvor}: skal være et antall (heltall fra 0), er {n!r}")
            return False
        return True

    # ------------------------------------------------------------ innlesing

    def les_oppsett(self):
        def les(navn):
            sti = self.oppsettmappe / navn
            try:
                with open(sti, encoding="utf-8") as f:
                    return json.load(f)
            except (OSError, ValueError) as feil:
                self.b("filer", f"kan ikke lese oppsettet: {feil}", fil=str(sti))
                return None
        self.oppsett = les("indikatorer.json")
        self.eier = les("eier.json")
        self.tilbud = les("tilbud.json")
        self.tekstoppsett = les("tekster.json")
        oppdiktet = les("oppdiktet.json") or {}
        self.oppdiktet_skoler = {n.casefold(): n for n in oppdiktet.get("skoler", [])}
        self.oppdiktet_steder = {n.casefold(): n for n in oppdiktet.get("kommuner", []) + oppdiktet.get("fylker", [])}
        self.utelat = set((les("utelat.json") or {}).get("enheter", {}))
        self.ta_med = set((les("ta_med.json") or {}).get("enheter", {}))
        if self.oppsett is None or self.eier is None or self.tilbud is None or self.tekstoppsett is None:
            return False
        try:
            self.eiermonster = re.compile(self.eier["monster"], re.IGNORECASE)
        except (KeyError, re.error) as feil:
            self.b("egen", f"oppsett/eier.json har ikke et gyldig mønster: {feil}", fil="oppsett/eier.json")
            return False
        self.ind = {}
        self.nokkelliste = []
        self.nokkel = {}
        for post in self.oppsett.get("indikatorer", []):
            ind = post.get("ind")
            if ind in self.ind:
                self.b("meta", f"indikatoren {ind} står to ganger i oppsettet", fil="oppsett/indikatorer.json")
                continue
            self.ind[ind] = post
            fra = post.get("visFra")
            if fra is None and any(MOBBING_MONSTER.search(x or "") for x in (ind, post.get("kort"))):
                fra = MOBBING_FRA
            if fra is not None:
                self.vis_fra[ind] = fra
            if post.get("rolle") == SVARPROSENT:
                self.svar_ind.add(ind)
            if post.get("maal") == "median":
                self.median_ind.add(ind)
            for visgruppe, vis in post.get("vis", {}).items():
                for rolle in VISROLLER:
                    for variant in vis.get(rolle, []):
                        nk = Nokkel(ind, variant, visgruppe, rolle, post, len(self.nokkelliste))
                        if nk.gruppe is None or nk.id in self.nokkel:
                            self.b("meta", f"{nk.id} under gruppen {visgruppe}: ukjent variant eller dobbel nøkkel",
                                   fil="oppsett/indikatorer.json")
                            continue
                        self.nokkel[nk.id] = nk
                        self.nokkelliste.append(nk)
        for nk in self.nokkelliste:
            under = {post["rolle"]: f"{ind}|{nk.variant}" for ind, post in self.ind.items()
                     if post.get("til") == nk.ind and post.get("rolle") in DELROLLER}
            for par in ([under.get(x) for x in DELROLLER], [f"{nk.id}.SFB", f"{nk.id}.YRK"]):
                if all(x in self.nokkel for x in par):
                    self.deler[nk.id] = par
        ikke_deltok = [nk for nk in self.nokkelliste if self.ind[nk.ind].get("rolle") in IKKE_DELTOK]
        self.sammen = {nk.id: [x.id for x in ikke_deltok if x.variant == nk.variant and x.id != nk.id] for nk in ikke_deltok}
        for nk in self.nokkelliste:
            if self.ind[nk.ind].get("inngaarI"):
                til, antall = self.ind[nk.ind]["inngaarI"]
                self.sporsmaal.setdefault(f"{til}|{nk.variant}", (antall, []))[1].append(nk.id)
        self.sumgrupper = {}
        for ind, utfall in SUMGRUPPER.items():
            for nk in self.nokkelliste:
                par = [f"{i}|{nk.variant}" for i in utfall]
                if nk.ind == ind and all(x in self.nokkel for x in par):
                    self.sumgrupper[nk.id] = par
        try:
            m = self.tilbud["mestring"]
            self.mestringsnokler = {f"{i}|{v}": [f"{i}.nivaa{x}" for x in range(1, m["nivaaer"][v] + 1)] for i, v in m["nokler"]}
            self.faggrupper = {g["id"]: {navn: ind for ind, navn in g["fag"]} for g in self.tilbud["fag"]["grupper"]}
            self.sfo_felt = {del_: {felt: (ind, v) for felt, ind, v, _ in self.tilbud["sfo"][del_]} for del_ in ("pris", "timer")}
            self.sfo_barn = tuple(self.tilbud["sfo"]["barn"][:2])
            self.omr_foran = self.tilbud["programomraader"]["forstavelse"]
        except (KeyError, TypeError, ValueError) as feil:
            self.b("filer", f"oppsettet har ikke riktig form ({type(feil).__name__}: {feil})", fil="oppsett/tilbud.json")
            return False
        self.r.t("nøkler i oppsettet", len(self.nokkelliste))
        return True

    def les_mellomlager(self):
        """Teller skjermede linjer per område og leser nevnerne for andeler, rett fra mellomlageret.

        Dette er en egen telling, uten byggets kode: hver enhet registeret plasserer i en kommune, teller,
        også enhetene uten side."""
        if self.mellomlager is None or not (self.mellomlager / "tall").is_dir():
            return
        register = self.mellomlager / "register"
        try:
            with open(register / "skoler.json", encoding="utf-8") as f:
                reg = json.load(f)
            with open(register / "kommuner.json", encoding="utf-8") as f:
                kom = json.load(f)
        except (OSError, ValueError) as feil:
            self.b("filer", f"kan ikke lese registeret i mellomlageret: {feil}", fil=str(register))
            return
        fylke = {k["nr"]: k["fylke"] for k in kom["kommuner"]}
        dagens = {gammel: post["til"][0] for gammel, post in kom.get("gamle", {}).items()
                  if post.get("type") == "en-til-en" and len(post.get("til", [])) == 1}
        sted = {}
        for liste in ("skoler", "utenfor", "ikke_aktive"):
            for post in reg.get(liste, []):
                if post.get("kommune") in fylke:
                    sted.setdefault(post["orgnr"], post["kommune"])
        self.sted, self.fylke_av = sted, fylke
        # Nøklene der kilden ikke oppgir nevneren, og tallene som viser hvor mange som svarte eller deltok.
        svarkilde = defaultdict(list)
        for nk in self.nokkelliste:
            if nk.ind not in self.andel_ind or self.n_betyr.get(nk.ind) is not None:
                continue
            if nk.ind in self.svar_ind:
                for nk2 in self.nokkelliste:
                    if nk2.variant == nk.variant and nk2.ind not in self.svar_ind and nk2.ind.split(".")[0] == nk.ind.split(".")[0]:
                        svarkilde[nk2.id].append(nk.id)
            elif f"{self.ind[nk.ind].get('til')}|{nk.variant}" in self.nokkel:
                svarkilde[f"{self.ind[nk.ind]['til']}|{nk.variant}"].append(nk.id)
        ekstra = {(ind, nid.split("|")[1]) for nid, inder in self.mestringsnokler.items() for ind in inder}
        ekstra |= {(ind, self.tilbud["fag"]["variant"]) for fag in self.faggrupper.values() for ind in fag.values()}
        ekstra |= {par for felt in self.sfo_felt.values() for par in felt.values()} | {self.sfo_barn}
        ekstra_inder = {i for i, _ in ekstra}
        inder = self.prosent_ind | self.median_ind | ekstra_inder | {
            nid.split("|")[0] for nid in svarkilde}
        svarnokler = set(self.sporsmaal) | {x for _, spm in self.sporsmaal.values() for x in spm}
        inder |= {nid.split("|")[0] for nid in svarnokler} | set(self.skala) | {ELEVER_GS, ELEVER_VGS}
        monster = re.compile(b'"st": ?"skjermet"|"nst": ?"skjermet"|"ind": ?"(?:' + b"|".join(
            [re.escape(i.encode()) for i in sorted(inder)] + [re.escape(self.omr_foran.encode()) + rb"[a-z0-9]+"]) + b')"')
        self.skjermede = Counter()
        foran_deler = {d for par in self.deler.values() for d in par}
        self.del_s = set()                  # (enhet, nøkkel, periode) der en av de to delene er skjermet
        sammen_s = set()                    # (enhet, trinn, periode) der en andel for fritatt eller ikke deltatt er skjermet
        for mappe in [self.mellomlager] + [self.mellomlager.with_name(navn) for navn in TILLEGG]:
            for sti in sorted((mappe / "tall").glob("*.jsonl.gz")):
                with gzip.open(sti, "rb") as f:
                    for raa in f:
                        if not monster.search(raa):
                            continue
                        linje = json.loads(raa)
                        if linje["utvalg"] != "alle":
                            continue
                        ind, enhet, p, st = linje["ind"], linje["enhet"], linje["aar"], linje["st"]
                        if st == "tom" and linje["nst"] == "skjermet":
                            st = "skjermet"
                        if (ind, linje["variant"]) in ekstra or ind.startswith(self.omr_foran):
                            if enhet[0] != "K":
                                self.linjer.setdefault((enhet, ind, linje["variant"]), {})[p] = (st, linje["v"], linje["n"], linje.get("raa"))
                            continue
                        nid = f"{ind}|{linje['variant']}"
                        if ind in (ELEVER_GS, ELEVER_VGS) and st == "tall" and len(enhet) == 9:
                            self.elevtall[(enhet, nid, p)] = linje["v"]
                        if nid not in self.nokkel:
                            continue
                        gammel = enhet[0] == "K" and enhet[1:] in dagens
                        if gammel:
                            enhet = "K" + dagens[enhet[1:]]
                        if nid in svarnokler and st != "tom" and (not gammel or (enhet, nid, p) not in self.svar_raa):
                            self.svar_raa[(enhet, nid, p)] = (st, linje["v"], linje["n"])
                        if st == "skjermet":
                            if nid in foran_deler and not gammel:
                                self.del_s.add((enhet, nid, p))
                            knr = sted.get(enhet)
                            if nid in self.sammen:
                                sammen_s.add((enhet, linje["variant"], p))
                            if knr is not None:
                                if ind in self.skala:
                                    self.skjermede_enh[(nid, p)].append(enhet)
                                for omr in (("K", knr), ("F", fylke[knr])):
                                    self.alle_skjermede[(*omr, nid, p)] += 1
                                    if p >= self.vis_fra.get(ind, ""):
                                        self.skjermede[(*omr, nid, p)] += 1
                        elif st == "tall":
                            if len(enhet) == 9 and (ind in self.prosent_ind or ind in self.median_ind or ind in self.skala):
                                self.aapne[(nid, p)].append((enhet, linje["v"], linje["n"]))
                            if (ind in self.prosent_ind or ind in self.skala) and enhet[0] in "KF":
                                if not gammel or (enhet, nid, p) not in self.raa_v:
                                    self.raa_v[(enhet, nid, p)] = (linje["v"], linje["n"])
                                    if ind in self.svar_ind:
                                        self.raa_svar[(enhet, nid, p)] = linje["v"]
                            if linje["n"] is not None:
                                if ind in self.andel_ind and (not gammel or (enhet, nid, p) not in self.raa_n):
                                    self.raa_n[(enhet, nid, p)] = linje["n"]
                                for uten in svarkilde.get(nid, ()):
                                    n = self.svar_n.get((enhet, uten, p))
                                    if n is None or linje["n"] > n:
                                        self.svar_n[(enhet, uten, p)] = linje["n"]
        # Et samlet tall på 0 eller 100 prosent som ikke vises fordi det røper en skjermet del, er selv skjult for
        # leseren. Skolen teller derfor som skjermet for det samlede tallet også.
        for samlet, deler in self.deler.items():
            ind = samlet.split("|")[0]
            if ind not in self.prosent_ind:
                continue
            for p in self.nokkel[samlet].perioder:
                rest = []
                for enhet, v, n in self.aapne.get((samlet, p), ()):
                    if (v <= 0 or v >= 100) and any((enhet, d, p) in self.del_s for d in deler):
                        self.tell_som_skjermet(enhet, samlet, p)
                    else:
                        rest.append((enhet, v, n))
                self.aapne[(samlet, p)] = rest
        # Det samme gjelder andelene for fritatt og ikke deltatt når en av dem er skjermet for skolen.
        for nid in self.sammen:
            for p in self.nokkel[nid].perioder:
                rest = []
                for enhet, v, n in self.aapne.get((nid, p), ()):
                    if (enhet, self.nokkel[nid].variant, p) in sammen_s:
                        self.tell_som_skjermet(enhet, nid, p)
                    else:
                        rest.append((enhet, v, n))
                self.aapne[(nid, p)] = rest
        self.finn_svarskoler()
        # De åpne skolene i områdene som har minst én skjermet.
        self.aapne_i = defaultdict(list)
        for (nid, p), liste in self.aapne.items():
            for enhet, v, n in liste:
                knr = sted.get(enhet)
                if knr is not None:
                    for omr in (("K", knr), ("F", fylke[knr])):
                        if (*omr, nid, p) in self.skjermede:
                            self.aapne_i[(*omr, nid, p)].append((v, n))
        # Enhetene med skjermet snitt, per område.
        self.skjermede_i = defaultdict(list)
        for (nid, p), enheter in self.skjermede_enh.items():
            for enhet in enheter:
                for omr in (("K", sted[enhet]), ("F", fylke[sted[enhet]])):
                    self.skjermede_i[(*omr, nid, p)].append(enhet)
        self.r.t("skjermede celler for skoler talt i mellomlageret", sum(n for (b, *_), n in self.skjermede.items() if b == "K"))

    def tell_som_skjermet(self, enhet, nid, p):
        """Et tall leseren ikke får se fordi det ville røpet et annet, teller som skjermet i kommunen og fylket."""
        knr = self.sted.get(enhet)
        if knr is not None:
            for omr in (("K", knr), ("F", self.fylke_av[knr])):
                self.alle_skjermede[(*omr, nid, p)] += 1
                if p >= self.vis_fra.get(nid.split("|")[0], ""):
                    self.skjermede[(*omr, nid, p)] += 1

    def paa_trinnet(self, enhet, nk, p):
        """Elevtallet på trinnet tallet gjelder. None når det ikke er kjent, eller tallet gjelder flere trinn."""
        trinn = trinn_for(nk.variant, nk.gruppe)
        if len(trinn) != 1:
            return None
        ind = ELEVER_VGS if nk.gruppe == "vgs" else ELEVER_GS
        n = self.elevtall.get((enhet, f"{ind}|{trinn[0]}", p))
        return 0 if n is None and (enhet, f"{ind}|alle", p) in self.elevtall else n

    def snitt_kjent(self, nk, v, n, aapne, enheter, p):
        """Sann når områdets snitt v (av n) og de åpne skolene gjør snittet ved en av de skjermede enhetene nesten kjent."""
        if nk.ind not in self.skala or v is None or n is None or any(m is None for _, m in aapne):
            return False
        bunn, topp, grense = self.skala[nk.ind]
        halv = Decimal("0.05")
        igjen = n - sum(m for _, m in aapne)
        if igjen <= 0:
            return False
        minst = (des(v) - halv) * n - sum((des(a) + halv) * m for a, m in aapne)       # summen bak de skjermede
        mest = (des(v) + halv) * n - sum((des(a) - halv) * m for a, m in aapne)
        paa = {e: self.paa_trinnet(e, nk, p) for e in enheter}
        for e in enheter:
            andre = [paa[x] for x in enheter if x != e]
            tak = igjen - 1 if any(x is None for x in andre) else min(igjen - 1, sum(max(1, int(x)) for x in andre))
            egne = igjen - tak                        # så få svar har skolen minst
            fra, til = max(Decimal(bunn), (minst - topp * tak) / egne), min(Decimal(topp), (mest - bunn * tak) / egne)
            if til - fra <= grense:
                return True
        return False

    # ------------------------------------------------------------ enkeltspørsmål i Elevundersøkelsen

    @staticmethod
    def bredde(lavest, hoyest, antall, aapne):
        """Hvor bredt område et skjermet spørsmål kan ligge i, når snittet av antall spørsmål ligger fra lavest til hoyest og
        spørsmålene i aapne er kjent. De andre spørsmålene ligger mellom 1 og 5."""
        ukjente = antall - 1 - len(aapne)
        ned = lavest * antall - sum(des(x) + Decimal("0.05") for x in aapne) - 5 * ukjente
        opp = hoyest * antall - sum(des(x) - Decimal("0.05") for x in aapne) - ukjente
        return min(opp, Decimal(5)) - max(ned, Decimal(1))

    def svar_kjent(self, nid, v, celler):
        """Sann når tallet v gjør et skjermet spørsmål nesten kjent. celler er cellene for enkeltspørsmålene."""
        if "s" not in celler:
            return False
        return self.bredde(des(v) - Decimal("0.05"), des(v) + Decimal("0.05"), self.sporsmaal[nid][0],
                           [c for c in celler if er_tall(c)]) <= SMALEST

    def svar_i_kilden(self, enhet, nid, p):
        """Cellene for enkeltspørsmålene slik kilden har dem."""
        ut = []
        for x in self.sporsmaal[nid][1]:
            st, v, _ = self.svar_raa.get((enhet, x, p), ("tom", None, None))
            ut.append("s" if st == "skjermet" else v if st == "tall" else None)
        return ut

    def finn_svarskoler(self):
        """For hvert område og periode: skolene der tallet er lukket fordi et skjermet spørsmål ellers er nesten kjent, de
        åpne skolene, og om noen er skjermet i kilden."""
        self.svarskoler = defaultdict(lambda: [[], [], False])
        for (enhet, nid, p), (st, v, n) in self.svar_raa.items():
            knr = self.sted.get(enhet)
            if nid not in self.sporsmaal or knr is None:
                continue
            for omr in ("K" + knr, "F" + self.fylke_av[knr]):
                post = self.svarskoler[(omr, nid, p)]
                if st != "tall" or n is None:
                    post[2] = True
                elif self.svar_kjent(nid, v, self.svar_i_kilden(enhet, nid, p)):
                    post[0].append(enhet)
                else:
                    post[1].append((v, n))

    def svar_via_omraadet(self, omr, nid, p, v, n):
        """Sann når området og de åpne skolene gir tallet til den ene skolen som ikke viser sitt, godt nok til at det
        skjermede spørsmålet er nesten kjent."""
        lukket, aapne, skjermet = self.svarskoler.get((omr, nid, p), ((), (), True))
        if len(lukket) != 1 or skjermet or n is None:
            return False
        igjen = n - sum(m for _, m in aapne)
        if igjen <= 0:
            return False
        midt = (des(v) * n - sum(des(a) * m for a, m in aapne)) / igjen
        feil = Decimal("0.05") * (n + sum(m for _, m in aapne)) / igjen
        innenfor = [min(max(x, Decimal(1)), Decimal(5)) for x in (midt - feil, midt + feil)]
        return self.bredde(*innenfor, self.sporsmaal[nid][0],
                           [c for c in self.svar_i_kilden(lukket[0], nid, p) if er_tall(c)]) <= SMALEST

    def enkeltsporsmaal(self, hvor, serier, slag, enhet):
        """Regelen [svar] for en skole, en kommune eller et fylke. Det som står åpent, prøves mot cellene i filen."""
        for nid, (antall, spm) in self.sporsmaal.items():
            for p, (c, n) in serier.get(nid, {}).items():
                self.r.t("tall kontrollert mot skjermede enkeltspørsmål")
                if er_tall(c):
                    if self.svar_kjent(nid, c, [serier.get(x, {}).get(p, (None,))[0] for x in spm]):
                        self.b("svar", f"{hvor}.{nid} {p}: tallet er {c}, og et spørsmål i det er skjermet. Svaret på det er da nesten kjent")
                    elif slag != "S" and self.skjermede is not None and self.svar_via_omraadet(enhet, nid, p, c, n):
                        self.b("svar", f"{hvor}.{nid} {p}: tallet gir et skjermet spørsmål ved den ene skolen som ikke viser sitt")
                elif c == "x" and slag == "S" and self.skjermede is not None:
                    st, v, _ = self.svar_raa.get((enhet, nid, p), ("tom", None, None))
                    if st != "tall" or not self.svar_kjent(nid, v, self.svar_i_kilden(enhet, nid, p)):
                        self.b("svar", f"{hvor}.{nid} {p}: «x» uten grunn. Ingen skjermede spørsmål er nesten kjent av tallet")

    def svargrunn(self, enhet, nid, p):
        """Sann når et områdetall er «x» etter regelen [svar]."""
        if nid not in self.sporsmaal:
            return False
        st, v, n = self.svar_raa.get((enhet, nid, p), ("tom", None, None))
        return st == "tall" and (self.svar_kjent(nid, v, self.svar_i_kilden(enhet, nid, p)) or self.svar_via_omraadet(enhet, nid, p, v, n))

    def les_fil(self, rel):
        """Leser og tolker én fil. Gir objektet, eller None når filen ikke kan leses."""
        self.fil = rel
        try:
            with open(self.data / rel, "rb") as f:
                raa = f.read()
        except OSError as feil:
            self.b("filer", f"kan ikke lese filen: {feil}")
            return None
        self.byte += len(raa)
        if b"@" in raa or b"\\u0040" in raa.lower():
            self.b("9-alfa", "filen inneholder krøllalfa")
        if raa.startswith(b"\xef\xbb\xbf"):
            self.b("json", "filen begynner med byterekkefølgemerke")
        try:
            tekst = raa.decode("utf-8")
        except UnicodeDecodeError as feil:
            self.b("json", f"filen er ikke UTF-8: {feil}")
            return None
        try:
            obj = json.loads(tekst.lstrip("\ufeff"), object_pairs_hook=_ingen_doble, parse_constant=_ingen_konstant)
        except ValueError as feil:
            self.b("json", f"filen er ikke gyldig JSON: {feil}")
            return None
        self.r.t("filer lest")
        funnet = []
        tekster_i(obj, funnet)
        for t, felt in funnet:
            steder = self.tekster[t]
            if len(steder) < 3:
                steder.add((rel, felt))
        self.r.t("tekster og nøkler gjennomsøkt", len(funnet))
        return obj

    # ------------------------------------------------------------ celler og serier

    def rad(self, hvor, rad, nk, periode, slag):
        """En rad [periode, celle, n]. slag er «S» skole, «K» kommune, «F» fylke, «f» fylke med bare én kommune,
        «L» landets tall for offentlige eller private skoler, eller «I» landet.

        Gir (celle, n), eller None når raden ikke har riktig form."""
        if type(rad) is not list or len(rad) != 3:
            self.b("form", f"{hvor}: raden skal være [periode, celle, n], er {rad!r}")
            return None
        p, c, n = rad
        if p != periode:
            self.b("periode", f"{hvor}: perioden er {p!r}, skulle vært {periode!r}")
            return None
        self.r.t("celler")
        self.celle(f"{hvor} {p}", c, n, nk, p, slag)
        return c, n

    def regel_x(self, nk, periode, slag):
        """Sann når cellen skal være «x» etter regelen om eldre mobbetall for skoler, kommuner og fylker med én
        kommune (slaget «f»)."""
        fra = self.vis_fra.get(nk.ind)
        return fra is not None and periode < fra and slag in "SKf"

    def celle(self, hvor, c, n, nk, periode, slag):
        er_x = type(c) is str and c == "x"
        if er_x:
            self.ind_med_x.add(nk.ind)
        if self.regel_x(nk, periode, slag):
            if not er_x:
                self.b("mobbing-x", f"{hvor}: mobbetall for skoler, kommuner og fylker med én kommune før "
                       f"{self.vis_fra[nk.ind]} skal være «x», er {c!r}")
        elif er_x and not (slag in "KFf" or (slag == "S" and (nk.ind in self.andel_ind or nk.id in self.sporsmaal or (
                nk.ind in self.prosent_ind and nk.id in self.deler)))):
            self.b("mobbing-x", f"{hvor}: «x» står et sted regelen ikke tillater. Utenom eldre mobbetall brukes «x» bare "
                   "for tall for kommuner og fylker, for andeler i prosent, og for tall som ville røpet et skjermet tall for skolen selv")
        if c is None or (type(c) is str and c in CELLETEGN):
            if n is not None:
                self.b("n-null", f"{hvor}: cellen er {c!r}, men n er {n!r}. n skal være null når cellen ikke er et tall")
            if c == "g" and slag != "S":
                self.b("celle", f"{hvor}: «g» brukes bare for skoler")
            if slag == "I":
                self.b("celle", f"{hvor}: landstallet er {c!r}. Perioden står i meta.json, så landet skal ha tall")
            return
        if type(c) is str or type(c) is bool:
            self.b("celle", f"{hvor}: ukjent celleverdi {c!r}")
            return
        if self.verdi(hvor, c, nk.des):
            if c < 0:
                self.b("celle", f"{hvor}: negativt tall {c!r}")
            elif nk.prosent and c > 100:
                self.b("celle", f"{hvor}: prosenttall over 100: {c!r}")
        self.antall(f"{hvor} n", n, regel="celle")
        if nk.ind in self.andel_ind and slag not in "IL" and er_heltall(n) and n < MINSTE_NEVNER:
            self.b("nevner", f"{hvor}: andelen {c} er regnet av {n} personer og skal være «x»")

    def serie(self, hvor, serie, nk, slag):
        """Gir {periode: (celle, n)} for radene med riktig form."""
        if type(serie) is not list:
            self.b("form", f"{hvor}: serien skal være en liste")
            return {}
        if len(serie) != len(nk.perioder):
            funnet = [r[0] if type(r) is list and r else None for r in serie]
            self.b("periode", f"{hvor}: serien har periodene {funnet}, skulle hatt {nk.perioder}")
            return {}
        ut = {}
        for rad, periode in zip(serie, nk.perioder):
            cn = self.rad(hvor, rad, nk, periode, slag)
            if cn is not None:
                ut[periode] = cn
        return ut

    def fordeling(self, hvor, v, d):
        if v is None:
            return True
        if not self.liste(hvor, v, 4):
            return False
        ok = all([self.verdi(hvor, x, d, regel="fordeling") for x in v[:3]])
        if not er_heltall(v[3]) or v[3] < MINSTE_FORDELING:
            self.b("fordeling", f"{hvor}: en fordeling skal bygge på minst {MINSTE_FORDELING} skoler, antallet er {v[3]!r}")
            ok = False
        if ok and not v[0] <= v[1] <= v[2]:
            self.b("fordeling", f"{hvor}: prosentilene skal stige, er {v[:3]}")
            ok = False
        return ok

    def tallnokler(self, hvor, tall, gjelder=None):
        """Nøklene i et tall-objekt: fra oppsettet, i oppsettets rekkefølge og for riktige grupper."""
        if not isinstance(tall, dict):
            self.b("form", f"{hvor}: skal være et objekt")
            return []
        ut, forrige = [], -1
        for nid in tall:
            nk = self.nokkel.get(nid)
            if nk is None:
                self.b("nokkel", f"{hvor}: nøkkelen {nid!r} står ikke i oppsettet")
                continue
            if nk.nr < forrige:
                self.b("nokkel", f"{hvor}: nøkkelen {nid!r} står ikke i oppsettets rekkefølge")
            forrige = max(forrige, nk.nr)
            if gjelder is not None and not gjelder(nk):
                self.b("nokkel", f"{hvor}: nøkkelen {nid!r} gjelder ikke gruppene til enheten")
                continue
            ut.append(nk)
        return ut

    def telling(self, hvor, v, null_ok=False):
        if v is None and null_ok:
            return True
        if type(v) is not list or len(v) != 4 or not all(er_heltall(x) and x >= 0 for x in v):
            self.b("bidrag", f"{hvor}: skal være [over, som, under, uten tall] med antall, er {v!r}")
            return False
        return True

    # ------------------------------------------------------------ meta.json

    def sjekk_meta(self, d):
        self.fil = "meta.json"
        self.meta = d
        ok = self.nokler("filen", d, META_NOKLER)
        if not isinstance(d, dict) or not isinstance(d.get("ind"), dict):
            self.b("meta", "meta.json mangler «ind», så resten av filene kan ikke kontrolleres")
            return False
        if type(d.get("proveversjon")) is not bool:
            self.b("form", "proveversjon: skal være sann eller usann")
        if not (isinstance(d.get("versjon"), str) and _VERSJON.fullmatch(d["versjon"])):
            self.b("form", f"versjon: skal være 12 heksadesimale tegn, er {d.get('versjon')!r}")
        if self.nokler("eier", d.get("eier"), ("navn", "bunntekst", "skoletekst", "skoler")):
            self.eiers_skoler = d["eier"]["skoler"]
            for felt in ("navn", "bunntekst", "skoletekst"):
                self.tekst(f"eier.{felt}", d["eier"][felt])
                if d["eier"][felt] != self.eier.get(felt):
                    self.b("meta", f"eier.{felt} er ikke lik oppsett/eier.json: {d['eier'][felt]!r}")
        datoer = []
        if self.liste("kilder", d.get("kilder")) and d["kilder"]:
            for k in d["kilder"]:
                if self.nokler("kilder", k, ("id", "navn", "utgiver", "hentet", "versjon", "lisens")):
                    if self.nokler("kilder.lisens", k["lisens"], ("navn", "lenke")):
                        self.tekst("kilder.lisens.navn", k["lisens"]["navn"])
                        if not (isinstance(k["lisens"]["lenke"], str) and _NETT.fullmatch(k["lisens"]["lenke"])):
                            self.b("form", f"kilder.lisens.lenke: skal være en nettadresse, er {k['lisens']['lenke']!r}")
                    for felt in ("id", "navn", "utgiver"):
                        self.tekst(f"kilder.{felt}", k[felt])
                    self.tekst("kilder.versjon", k["versjon"], null_ok=True)
                    if isinstance(k["hentet"], str) and _DATO.fullmatch(k["hentet"]):
                        datoer.append(k["hentet"])
                    else:
                        self.b("form", f"kilder.hentet: skal være en dato, er {k['hentet']!r}")
        else:
            self.b("form", "kilder: skal ha minst én kilde")
        if not datoer or d.get("hentet") != max(datoer):
            self.b("meta", f"hentet: skal være den nyeste datoen en kilde ble hentet, er {d.get('hentet')!r}")
        if self.nokler("antall", d.get("antall"), ("skoler", "b", "u", "vgs", "kommuner", "fylker")):
            for felt, v in d["antall"].items():
                self.antall(f"antall.{felt}", v, null_ok=False)
        if self.liste("deler", d.get("deler")):
            for post in d["deler"]:
                if self.nokler("deler", post, ("id", "navn", "ingress")):
                    self.tekst("deler.id", post["id"])
                    self.tekst("deler.navn", post["navn"])
                    self.tekst("deler.ingress", post["ingress"], tom_ok=True)
            self.oppsett_lik("deler", d["deler"], self.oppsett.get("deler"))
        for felt in ("merker", "variantnavn", "celletekst"):
            if not isinstance(d.get(felt), dict) or not all(isinstance(v, str) and v for v in d[felt].values()):
                self.b("form", f"{felt}: skal være et objekt med tekster")
        self.oppsett_lik("merker", d.get("merker"), self.oppsett.get("merker"))
        self.oppsett_lik("variantnavn", d.get("variantnavn"), self.oppsett.get("variantnavn"))
        if isinstance(d.get("celletekst"), dict) and list(d["celletekst"]) != ["s", "u", "g", "x", "null"]:
            self.b("form", f"celletekst: skal ha tekst for s, u, g, x og null, har {list(d['celletekst'])}")
        if self.nokler("grupper", d.get("grupper"), ALLE_GRUPPER):
            for g, post in d["grupper"].items():
                if self.nokler(f"grupper.{g}", post, ("navn", "flertall")):
                    self.tekst(f"grupper.{g}.navn", post["navn"])
                    self.tekst(f"grupper.{g}.flertall", post["flertall"])
                    kilde = self.oppsett.get("grupper", {}).get(g, {})
                    self.oppsett_lik(f"grupper.{g}", post, {f: kilde.get(f) for f in ("navn", "flertall")})
        if self.liste("fylker", d.get("fylker")):
            for post in d["fylker"]:
                if self.nokler("fylker", post, ("nr", "navn", "skoler")):
                    self.tekst("fylker.navn", post["navn"])
                    self.antall("fylker.skoler", post["skoler"], null_ok=False)

        ind = d["ind"]
        if list(ind) != list(self.ind):
            ekstra = [i for i in ind if i not in self.ind]
            mangler = [i for i in self.ind if i not in ind]
            self.b("meta", "ind: skal ha nøyaktig indikatorene i oppsett/indikatorer.json, i samme rekkefølge"
                   + (f"; ikke i oppsettet: {ekstra}" if ekstra else "") + (f"; mangler: {mangler}" if mangler else ""))
        delnavn = [x.get("id") for x in d.get("deler") or [] if isinstance(x, dict)]
        for i, post in ind.items():
            hvor = f"ind.{i}"
            kilde = self.ind.get(i)
            if not self.nokler(hvor, post, META_IND_NOKLER) or kilde is None:
                ok = False
                continue
            for felt in ("navn", "kort", "forklaring", "enhet", "del", "rang", "kilde"):
                self.tekst(f"{hvor}.{felt}", post[felt])
            mobbetall = any(MOBBING_MONSTER.search(x) for x in (i, post["navn"], post["kort"]) if isinstance(x, str))
            if i not in self.vis_fra and mobbetall:
                self.vis_fra[i] = MOBBING_FRA
            if post["enhet"] == "prosent" and not mobbetall:
                self.andel_ind.add(i)
            if post["enhet"] == "prosent":
                self.prosent_ind.add(i)
            if re.search(r"(?i)median|midterste eleven", post["navn"] if isinstance(post["navn"], str) else "") and i not in self.median_ind:
                self.b("meta", f"{hvor}: heter {post['navn']!r}, men er ikke merket som median i oppsettet")
            self.n_betyr[i] = post["nBetyr"]
            if post["enhet"] in SKALAER:
                self.skala[i] = SKALAER[post["enhet"]]
            for felt in ("rolle", "til", "nBetyr"):
                self.tekst(f"{hvor}.{felt}", post[felt], null_ok=True)
            if type(post["des"]) is not int or not 0 <= post["des"] <= 3:
                self.b("form", f"{hvor}.des: skal være et antall desimaler fra 0 til 3, er {post['des']!r}")
                ok = False
                continue
            if post["lavBedre"] not in (True, False, None) or type(post["liste"]) is not bool:
                self.b("form", f"{hvor}: lavBedre skal være sann, usann eller null, og liste sann eller usann")
            if post["nivaa"] not in NIVAAREGLER:
                self.b("form", f"{hvor}.nivaa: ukjent nivåregel {post['nivaa']!r}")
            if post["del"] not in delnavn:
                self.b("form", f"{hvor}.del: delen {post['del']!r} finnes ikke i «deler»")
            if not (type(post["merke"]) is list and all(m in (d.get("merker") or {}) for m in post["merke"])):
                self.b("form", f"{hvor}.merke: merkene skal stå i «merker», er {post['merke']!r}")
            if not (type(post["forbehold"]) is list and all(isinstance(t, str) and t for t in post["forbehold"])):
                self.b("form", f"{hvor}.forbehold: skal være en liste med tekster")
            if not (isinstance(post["aarForbehold"], dict) and all(
                    isinstance(p, str) and _PERIODE.fullmatch(p) and type(t) is list and t
                    and all(isinstance(x, str) and x for x in t) for p, t in post["aarForbehold"].items())):
                self.b("form", f"{hvor}.aarForbehold: skal være periode og en liste med tekster")
            # Det som styrer hvilke tall som vises hvor, skal være likt oppsettet.
            for felt in ("del", "rang", "nivaa", "liste", "vis"):
                if post[felt] != kilde.get(felt):
                    self.b("meta", f"{hvor}.{felt} er ikke lik oppsettet: {post[felt]!r} mot {kilde.get(felt)!r}")
            for felt in ("rolle", "til"):
                if post[felt] != kilde.get(felt):
                    self.b("meta", f"{hvor}.{felt} er ikke lik oppsettet: {post[felt]!r} mot {kilde.get(felt)!r}")
            if post["merke"] != list(kilde.get("merke", [])):
                self.b("meta", f"{hvor}.merke er ikke lik oppsettet")
            for felt in ("kort", "forklaring"):
                if post[felt] != kilde.get(felt):
                    tekst = f"{hvor}.{felt} er ikke lik oppsettet (filene er bygget før teksten ble endret)"
                    if self.streng:
                        self.b("meta", tekst)
                    else:
                        self.tekstavvik.append(tekst)
            ventede = [nk for nk in self.nokkelliste if nk.ind == i]
            perioder = post["perioder"]
            if not isinstance(perioder, dict) or list(perioder) != [nk.variant for nk in ventede]:
                self.b("meta", f"{hvor}.perioder: skal ha variantene {[nk.variant for nk in ventede]} i oppsettets "
                       f"rekkefølge, har {list(perioder) if isinstance(perioder, dict) else perioder!r}")
                ok = False
                continue
            for nk in ventede:
                p = perioder[nk.variant]
                if type(p) is not list or not p or not all(isinstance(x, str) and _PERIODE.fullmatch(x) for x in p):
                    self.b("periode", f"{hvor}.perioder.{nk.variant}: skal være en liste med minst én periode, er {p!r}")
                    ok = False
                    continue
                if p != sorted(set(p)):
                    self.b("periode", f"{hvor}.perioder.{nk.variant}: periodene skal stå eldste først uten gjentak: {p}")
                    ok = False
                nk.perioder, nk.siste, nk.des = list(p), p[-1], post["des"]
                nk.prosent = post["enhet"] == "prosent"
            if not isinstance(post["land"], dict) or list(post["land"]) != [nk.variant for nk in ventede]:
                self.b("meta", f"{hvor}.land: skal ha landets tall for variantene {[nk.variant for nk in ventede]}")
            if post["siste"] != {nk.variant: nk.siste for nk in ventede}:
                self.b("periode", f"{hvor}.siste: skal være siste periode for hver variant, er {post['siste']!r}")
            if isinstance(d.get("variantnavn"), dict):
                uten = [nk.variant for nk in ventede if nk.variant not in d["variantnavn"]]
                if uten:
                    self.b("meta", f"variantnavn mangler navn på {uten}")
        if not self.vis_fra:
            self.b("mobbing-x", "ingen indikator er kjent som mobbetall (ingen har «mobb» i id, navn eller korttekst, og ingen "
                   "har «visFra» i oppsettet). Regelen om eldre mobbetall kan da ikke kontrolleres")
        uten_perioder = [nk.id for nk in self.nokkelliste if nk.des is None or not nk.perioder]
        if uten_perioder:
            self.b("meta", f"nøkler i oppsettet uten perioder i meta.json: {uten_perioder[:10]}")
            ok = False

        self.bidragperioder, self.bidragsiste = {}, {}
        if self.nokler("bidrag", d.get("bidrag"), ("perioder", "siste", "enhet", "kilde", "forbehold")):
            bd = d["bidrag"]
            if not isinstance(bd["perioder"], dict) or list(bd["perioder"]) != list(BIDRAG_TRINN):
                self.b("form", "bidrag.perioder: skal ha 1-4, 5-7 og 8-10")
                ok = False
            else:
                for trinn, p in bd["perioder"].items():
                    if type(p) is not list or not all(isinstance(x, str) and _BIDRAGPERIODE.fullmatch(x) for x in p) \
                            or p != sorted(set(p)):
                        self.b("periode", f"bidrag.perioder.{trinn}: skal være perioder som 2024+2025, eldste først: {p!r}")
                        p = []
                    self.bidragperioder[trinn] = p
                    self.bidragsiste[trinn] = p[-1] if p else None
                if bd["siste"] != self.bidragsiste:
                    self.b("periode", f"bidrag.siste: skal være siste periode for hver trinngruppe, er {bd['siste']!r}")
            if not isinstance(bd["enhet"], dict) or list(bd["enhet"]) != list(BIDRAG_TRINN):
                self.b("form", "bidrag.enhet: skal ha enhet for 1-4, 5-7 og 8-10")
            self.tekst("bidrag.kilde", bd["kilde"])
            if not (type(bd["forbehold"]) is list and all(isinstance(t, str) and t for t in bd["forbehold"])):
                self.b("form", "bidrag.forbehold: skal være en liste med tekster")
        else:
            ok = False
        for trinn in BIDRAG_TRINN:
            self.bidragperioder.setdefault(trinn, [])
            self.bidragsiste.setdefault(trinn, None)
        ok = self.sjekk_meta_tilbud(d) and ok
        ok = self.sjekk_meta_ssb(d.get("gjennomforing")) and ok
        self.sjekk_meta_tekster(d)
        # Nyeste periode for grunnskolen og for videregående: den nyeste noe tall har.
        self.nyeste = {vgs: max((nk.siste for nk in self.nokkelliste if (nk.gruppe == "vgs") == vgs and nk.siste), default=None)
                       for vgs in (False, True)}
        self.gs_siste = self.nokkel[f"{ELEVER_GS}|alle"].siste if f"{ELEVER_GS}|alle" in self.nokkel else None
        self.vgs_siste = self.nokkel[f"{ELEVER_VGS}|alle"].siste if f"{ELEVER_VGS}|alle" in self.nokkel else None
        self.r.t("indikatorer i meta.json", len(ind))
        return ok

    def sjekk_meta_tilbud(self, d):
        """meta.mestring og meta.tilbud: form, og tekstene mot oppsett/tilbud.json."""
        self.mperioder, self.tilbudsaar = {}, {}
        m = d.get("mestring")
        if not self.nokler("mestring", m, META_MESTRING_NOKLER):
            return False
        oppsett = self.tilbud["mestring"]
        self.oppsett_lik("mestring", {f: m[f] for f in ("navn", "forklaring", "merke")}, {f: oppsett[f] for f in ("navn", "forklaring", "merke")})
        if m["nivaaer"] != {nid: len(inder) for nid, inder in self.mestringsnokler.items()} or list(m["nivaaer"]) != list(self.mestringsnokler):
            self.b("mestring", f"mestring.nivaaer er ikke som i oppsettet: {m['nivaaer']!r}")
        for nid in self.mestringsnokler:
            p = m["perioder"].get(nid) if isinstance(m["perioder"], dict) else None
            if type(p) is not list or not p or p != sorted(set(p)) or m["siste"].get(nid) != p[-1]:
                self.b("periode", f"mestring.perioder.{nid}: skal være perioder, eldste først, og siste den nyeste")
                return False
            self.mperioder[nid] = p
        if not (type(m["forbehold"]) is list and all(isinstance(t, str) and t for t in m["forbehold"])):
            self.b("form", "mestring.forbehold: skal være en liste med tekster")
        t = d.get("tilbud")
        if not self.nokler("tilbud", t, ("programomraader", "fag", "sfo")):
            return False
        for navn, felt in (("programomraader", ("utdanningsprogram",)), ("fag", ("grupper",)), ("sfo", ("pris", "timer", "barn"))):
            bak = ("medianForbehold",) if navn == "sfo" else ()
            if not self.nokler(f"tilbud.{navn}", t[navn], ("navn", "forklaring", "periode") + felt + ("kilde", "forbehold") + bak):
                return False
            self.oppsett_lik(f"tilbud.{navn}", {f: t[navn][f] for f in ("navn", "forklaring", "forbehold")},
                             {f: self.tilbud[navn][f] for f in ("navn", "forklaring", "forbehold")})
            if not isinstance(t[navn]["periode"], str) or not _PERIODE.fullmatch(t[navn]["periode"]):
                self.b("periode", f"tilbud.{navn}.periode: skal være ett skoleår, er {t[navn]['periode']!r}")
            self.tilbudsaar[navn] = t[navn]["periode"]
        return True

    def sjekk_meta_tekster(self, d):
        """Tekstene i meta.json mot oppsett/tekster.json, og mot ord som bare er for den som bygger."""
        ferdige, vurdert = self.tekstoppsett["indikatorer"], set(self.tekstoppsett["vurdert"])
        egne = vurdert | {t.replace("{fra}", fra) for t in vurdert for fra in self.vis_fra.values()}
        poster = [(f"ind.{i}", i, post) for i, post in d["ind"].items()]
        poster += [(f"gjennomforing.ind.{i}", i, post) for i, post in d["gjennomforing"]["ind"].items()]
        for hvor, i, post in poster + [("bidrag", "bidrag", d["bidrag"])]:
            t = ferdige.get(i)
            if t is None:
                self.b("tekst", f"{hvor}: tallet har ingen vurderte tekster i oppsett/tekster.json")
                continue
            for felt in ("forklaring", "nBetyr", "kilde", "aarForbehold") + (("navn",) if "navn" in t else ()):
                if felt in post and post[felt] != t.get(felt):
                    self.b("tekst", f"{hvor}.{felt}: er {str(post[felt])[:120]!r}, i oppsett/tekster.json {str(t.get(felt))[:120]!r}")
            fra_kilden, resten = post["forbehold"][:len(t["forbehold"])], post["forbehold"][len(t["forbehold"]):]
            if fra_kilden != t["forbehold"] or any(x not in egne for x in resten):
                self.b("tekst", f"{hvor}.forbehold: er ikke de vurderte tekstene og byggets egne: {post['forbehold']}")
            if len(post["forbehold"]) > MAKS_FORBEHOLD:
                self.b("tekst", f"{hvor}.forbehold: {len(post['forbehold'])} forbehold, skal ha høyst {MAKS_FORBEHOLD}")
            self.r.t("tall med tekster kontrollert mot oppsett/tekster.json")
        if d["fellesForbehold"] != self.tekstoppsett["felles"]:
            self.b("tekst", "fellesForbehold er ikke lik «felles» i oppsett/tekster.json")
        for del_ in (d["mestring"], *d["tilbud"].values(), d["gjennomforing"]):
            for x in [del_["forklaring"], *del_["forbehold"]]:
                if x not in vurdert:
                    self.b("tekst", f"teksten er ikke vurdert i oppsett/tekster.json: {x!r}")
        funnet = []
        tekster_i({k: d[k] for k in ("ind", "bidrag", "mestring", "tilbud", "gjennomforing", "merker", "deler", "fellesForbehold")}, funnet)
        for t, felt in funnet:
            if " " in t and _UTVIKLERORD.search(t):
                self.b("tekst", f"{felt}: ord som bare er for den som bygger: {t[:160]!r}")

    def sjekk_meta_ssb(self, g):
        """meta.gjennomforing: form, kilde og lisens."""
        if not self.nokler("gjennomforing", g, META_SSB_NOKLER):
            return False
        self.ssb_nokler = [f"{i}|{v}" for i in g["ind"] for v in g["variantnavn"]]
        if list(g["ind"]) != self.tilbud["gjennomforing"]["indikatorer"]:
            self.b("gjennomforing", "gjennomforing.ind: skal ha indikatorene i oppsett/tilbud.json")
        for i, post in g["ind"].items():
            self.nokler(f"gjennomforing.ind.{i}", post, META_SSB_IND_NOKLER)
        if g["perioder"] != sorted(set(g["perioder"])) or g["siste"] != g["perioder"][-1] or list(g["periodenavn"]) != g["perioder"] \
                or any(p not in navn for p, navn in g["periodenavn"].items()):
            self.b("gjennomforing", "gjennomforing: kullene skal stå eldste først, siste være det nyeste, og hvert ha et navn med året")
        if not self.nokler("gjennomforing.lisens", g["lisens"], ("navn", "lenke")) or "Statistisk sentralbyrå" not in g["kilde"] \
                or g["lisens"]["navn"] not in g["kilde"] or not _NETT.fullmatch(g["lenke"]) or not _NETT.fullmatch(g["lisens"]["lenke"]):
            self.b("gjennomforing", "gjennomforing: kilden skal nevne Statistisk sentralbyrå og lisensen, og ha lenke til begge")
        kilde = [k for k in self.meta["kilder"] if k.get("id") == "ssb"]
        if len(kilde) != 1 or kilde[0]["lisens"] != g["lisens"]:
            self.b("gjennomforing", "kilder: Statistisk sentralbyrå skal stå én gang, med samme lisens som i gjennomforing")
        self.ssb = None
        if self.mellomlager is not None and (self.mellomlager.with_name(SSB) / "tall").is_dir():
            self.ssb = {}
            for sti in sorted((self.mellomlager.with_name(SSB) / "tall").glob("*.jsonl.gz")):
                with gzip.open(sti, "rt", encoding="utf-8") as f:
                    for raa in f:
                        x = json.loads(raa)
                        self.ssb.setdefault((x["enhet"], f"{x['ind']}|{x['variant']}"), {})[x["aar"]] = (x["st"], x["v"], x["n"])
            with open(self.mellomlager.with_name(SSB) / "visning" / "ssb.json", encoding="utf-8") as f:
                self.ssb_kobling = {post["nr"]: post for post in json.load(f)["fylker"]}
        return True

    def gjennomforing(self, d, nr, navn):
        """Tallene fra Statistisk sentralbyrå for et fylke, eller for landet når nr er None."""
        if d is None:
            if nr is None or (self.ssb is not None and nr in self.ssb_kobling):
                self.b("gjennomforing", "mangler tallene fra Statistisk sentralbyrå")
            return
        if not self.nokler("gjennomforing", d, ("tekster", "omraader")) or not self.liste("gjennomforing.omraader", d["omraader"]):
            return
        enheter = {}
        if self.ssb is not None:
            enheter = {"Hele landet": "I"} if nr is None else {x["navn"]: x["enhet"] for x in self.ssb_kobling[nr]["ssb"]} if nr in self.ssb_kobling else {}
            if [x.get("navn") for x in d["omraader"]] != list(enheter):
                self.b("gjennomforing", f"omraader er {[x.get('navn') for x in d['omraader']]}, skulle vært {list(enheter)}")
                return
        siste = self.meta["gjennomforing"]["siste"]
        # Et tall som gjelder andre grenser enn dagens fylke, skal si det.
        if nr is not None and enheter and list(enheter.values()) != ["F" + nr] and not any(
                "fylke" in t and ("2019" in t or "fantes ikke" in t or "tidligere år" in t) for t in d["tekster"][1:]):
            self.b("gjennomforing", f"tallene gjelder {list(enheter)}, men ingen tekst sier det")
        med_siste = 0
        for omr in d["omraader"]:
            if not self.nokler("gjennomforing.omraader", omr, ("navn", "tall")):
                continue
            hvor = f"gjennomforing.{omr['navn']}"
            if list(omr["tall"]) != self.ssb_nokler:
                self.b("gjennomforing", f"{hvor}: skal ha {self.ssb_nokler}, har {list(omr['tall'])}")
                continue
            for nid, post in omr["tall"].items():
                rader = post["s"]
                med_siste += rader[-1][0] == siste
                fasit = {p: x for p, x in (self.ssb or {}).get((enheter.get(omr["navn"]), nid), {}).items() if x[0] == "tall"}
                self.r.t("tall fra Statistisk sentralbyrå kontrollert", len(rader))
                for p, v, n in rader:
                    if p not in self.meta["gjennomforing"]["perioder"] or not er_tall(v) or not 0 <= v <= 100 or not er_heltall(n) or n < 1:
                        self.b("gjennomforing", f"{hvor}.{nid}: ugyldig rad {[p, v, n]}")
                    elif self.ssb is not None and (p not in fasit or fasit[p][1:] != (v, n)):
                        self.b("gjennomforing", f"{hvor}.{nid} {p}: er {v} av {n}, kilden har {fasit.get(p)}")
                if self.ssb is not None and [r[0] for r in rader] != sorted(fasit):
                    self.b("gjennomforing", f"{hvor}.{nid}: har kullene {[r[0] for r in rader]}, kilden har {sorted(fasit)}")
                if nr is None and self.meta["gjennomforing"]["land"].get(nid) != rader[-1][1:]:
                    self.b("samsvar", f"meta.json: gjennomforing.land.{nid} er ikke lik siste rad i land.json")
            tre = [omr["tall"].get(x, {}).get("s", [])[-1:] for x in self.ssb_nokler[:3]]
            if all(tre) and tre[0][0][2] != tre[1][0][2] + tre[2][0][2]:
                self.b("gjennomforing", f"{hvor}: studieforberedende og yrkesfag summerer ikke til alle elevene")
        if not med_siste:
            self.b("gjennomforing", f"ingen av områdene har tall for siste kull ({siste})")

    # ------------------------------------------------------------ mestringsnivå og tilbud

    def mestring(self, d, enhet, grupper=None, tall=None):
        """Fordelingene på mestringsnivå for en skole, et fylke eller landet."""
        if not isinstance(d, dict):
            self.b("form", "mestring: skal være et objekt")
            return
        if list(d) != [nid for nid in self.mestringsnokler if nid in d]:
            self.b("mestring", f"mestring: ukjente fordelinger eller feil rekkefølge: {list(d)}")
        for nid, post in d.items():
            hvor = f"mestring.{nid}"
            inder = self.mestringsnokler.get(nid)
            if inder is None or not self.nokler(hvor, post, ("s",)):
                continue
            variant = nid.split("|")[1]
            if grupper is not None and gruppe_for(variant, "gs") not in grupper:
                self.b("mestring", f"{hvor}: skolen har ikke gruppen fordelingen hører til")
            if type(post["s"]) is not list or [r[0] if type(r) is list and len(r) == 3 else None for r in post["s"]] != self.mperioder[nid]:
                self.b("periode", f"{hvor}: skal ha én rad [periode, fordeling, n] for hver av {self.mperioder[nid]}")
                continue
            for p, c, n in post["s"]:
                self.r.t("fordelinger på mestringsnivå kontrollert")
                kilde = [self.linjer.get((enhet, ind, variant), {}).get(p, ("tom", None, None, None)) for ind in inder]
                st = [k[0] for k in kilde]
                kjent = self.skjermede is not None
                if type(c) is list:
                    if len(c) != len(inder) or not all(type(x) is float and 0 <= x <= 100 for x in c) or not 98 < sum(c) < 102:
                        self.b("mestring", f"{hvor} {p}: {c!r} er ikke en hel fordeling på {len(inder)} nivåer. En delvis fordeling "
                               "røper de skjermede nivåene")
                    elif not er_heltall(n) or n < MINSTE_NEVNER:
                        self.b("mestring", f"{hvor} {p}: antallet bak fordelingen er {n!r}, og skal være minst {MINSTE_NEVNER}")
                    elif kjent and (st != ["tall"] * len(inder) or any(abs(des(a) - des(k[1])) > Decimal("0.05") for a, k in zip(c, kilde))
                                    or any(k[2] != n for k in kilde)):
                        self.b("mestring", f"{hvor} {p}: er {c} (n {n}), men kilden har {[k[1] if k[0] == 'tall' else k[0] for k in kilde]}")
                    continue
                if c is not None and c not in CELLETEGN:
                    self.b("mestring", f"{hvor} {p}: ukjent verdi {c!r}. Fordelingen skal være hel, eller ett av tegnene")
                if n is not None:
                    self.b("n-null", f"{hvor} {p}: fordelingen er {c!r}, men n er {n!r}")
                if enhet == "I":
                    self.b("mestring", f"{hvor} {p}: landet skal ha hele fordelingen")
                if kjent and ("skjermet" in st) != (c == "s") and c != "x":
                    self.b("mestring", f"{hvor} {p}: er {c!r}, men kilden har {st}")
                if c == "g" and (tall is None or (tall.get(nid) or {}).get(p, (None,))[0] != "g"):
                    self.b("mestring", f"{hvor} {p}: «g» uten at hovedtallet har det")

    def mestring_fylke(self, d, fnr):
        """Fylkets fordeling skal ikke la leseren regne ut et nivå som er skjermet for en skole. Regnet av mellomlageret."""
        if self.skjermede is None or not isinstance(d, dict):
            return
        skoler = [o for o, knr in self.sted.items() if self.fylke_av[knr] == fnr]
        for nid, post in d.items():
            inder, variant = self.mestringsnokler.get(nid, ()), nid.split("|")[1]
            for p, c, n in post.get("s", ()):
                if type(c) is not list:
                    continue
                alle = [[self.linjer.get((o, ind, variant), {}).get(p, ("tom", None, None, None)) for ind in inder] for o in skoler]
                if sum(any(k[0] == "skjermet" for k in l) for l in alle) == 1:
                    self.b("mestring", f"mestring.{nid} {p}: nøyaktig én skole i fylket har skjermet fordeling. Den kan regnes ut")
                for i, v in enumerate(c):
                    skjermet = sum(l[i][0] == "skjermet" for l in alle)
                    aapne = [(l[i][1], l[i][2]) for l in alle if l[i][0] == "tall"]
                    if skjermet and (skjermet == 1 or v <= 0 or v >= 100 or self.rest_kjent(v, n, aapne)):
                        self.b("mestring", f"mestring.{nid} {p}: nivå {i + 1} er skjermet for {skjermet} skoler, og kan regnes ut av "
                               "fylkets tall")

    def har_tall_i(self, x):
        """Sann når et felt har et tall noe sted (heltall eller desimaltall)."""
        if isinstance(x, dict):
            return any(self.har_tall_i(v) for v in x.values())
        if isinstance(x, list):
            return any(self.har_tall_i(v) for v in x)
        return type(x) in (int, float)

    def tilbud_skole(self, d, o, grupper, trinn):
        if not self.nokler("tilbud", d, ("programomraader", "fag", "sfo")):
            return
        self.r.t("skoler med tilbud kontrollert")
        kjent = self.skjermede is not None

        def kilde(ind, variant, periode):
            return self.linjer.get((o, ind, variant), {}).get(periode)
        omr = d["programomraader"]
        if omr is not None and self.nokler("tilbud.programomraader", omr, ("periode", "omraader")):
            if "vgs" not in grupper or omr["periode"] != self.tilbudsaar["programomraader"]:
                self.b("tilbud", "tilbud.programomraader: skolen har ikke videregående, eller feil periode")
            koder = set()
            for rad in omr["omraader"] if self.liste("tilbud.programomraader.omraader", omr["omraader"]) else ():
                if type(rad) is not list or len(rad) != 4 or not all(isinstance(x, str) and x for x in rad) or rad[2] not in VGS_TRINN:
                    self.b("form", f"tilbud.programomraader: raden skal være [kode, navn, trinn, program] uten antall, er {rad!r}")
                    continue
                kode, _, tr, program = rad
                if kode in koder or PROGRAM + program not in self.ind:
                    self.b("tilbud", f"tilbud.programomraader: {kode} står to ganger, eller hører til et ukjent program {program!r}")
                koder.add(kode)
                k = kilde(self.omr_foran + kode, tr, omr["periode"])
                if kjent and (k is None or k[0] != "tall" or k[1] <= 0):
                    self.b("tilbud", f"tilbud.programomraader: {kode} står i listen, men kilden har {k!r}. Bare områder med elever skal stå her")
        fag = d["fag"]
        if (fag is not None) != ("u" in grupper):
            self.b("fag", "tilbud.fag: skal finnes nøyaktig for skoler med ungdomstrinn")
        elif fag is not None and self.nokler("tilbud.fag", fag, ("periode",) + tuple(self.faggrupper)):
            if self.har_tall_i(fag):
                self.b("fag", "tilbud.fag: feltet har et tall. Fag skal stå uten antall, fordi kilden ikke skjermer dem")
            faa = bool(trinn) and sum(trinn.get(t) or 0 for t in U_TRINN) < MINSTE_VIST
            for gid, fagene in self.faggrupper.items():
                post = fag[gid]
                if post == "x" or (faa and post is not None):
                    if post != "x" or not faa:
                        self.b("fag", f"tilbud.fag.{gid}: er {post!r}. Fagene er «x» når, og bare når, svært få elever går på 8.–10. trinn")
                    continue
                linjer = {navn: kilde(ind, self.tilbud["fag"]["variant"], fag["periode"]) for navn, ind in fagene.items()}
                if post is None:
                    if kjent and any(k is not None for k in linjer.values()):
                        self.b("fag", f"tilbud.fag.{gid}: er null, men kilden har linjer for skolen")
                    continue
                if not self.nokler(f"tilbud.fag.{gid}", post, ("har", "ingen")):
                    continue
                for felt in ("har", "ingen"):
                    if type(post[felt]) is not list or post[felt] != [navn for navn in fagene if navn in post[felt]]:
                        self.b("fag", f"tilbud.fag.{gid}.{felt}: skal bare ha navn på fag fra oppsettet, i oppsettets rekkefølge: {post[felt]!r}")
                        continue
                    if kjent:
                        ventet = [navn for navn, k in linjer.items() if k is not None and k[0] == "tall" and (k[1] > 0) == (felt == "har")]
                        if post[felt] != ventet:
                            self.b("fag", f"tilbud.fag.{gid}.{felt}: er {post[felt]}, kilden gir {ventet}")
        sfo = d["sfo"]
        if sfo is None:
            if any(t in trinn for t in ("1", "2", "3", "4")):
                self.b("sfo", "tilbud.sfo: er null, men skolen har elever på 1.–4. trinn")
        elif self.nokler("tilbud.sfo", sfo, ("periode", "pris", "timer", "barn")):
            if sfo["periode"] != self.tilbudsaar["sfo"]:
                self.b("periode", f"tilbud.sfo.periode: er {sfo['periode']!r}")
            for del_ in ("pris", "timer"):
                if not self.nokler(f"tilbud.sfo.{del_}", sfo[del_], tuple(self.sfo_felt[del_])):
                    continue
                for felt, c in sfo[del_].items():
                    if not (c is None or c == "u" or (er_heltall(c) and c > 0)):
                        self.b("sfo", f"tilbud.sfo.{del_}.{felt}: skal være et helt tall over 0, «u» eller null, er {c!r}")
                    elif er_heltall(c) and del_ == "timer" and (c > SFO_MAKS_TIMER or (felt == "heltid" and c < SFO_MIN_TIMER_HELTID)):
                        self.b("sfo", f"tilbud.sfo.timer.{felt}: {c} timer i uken er åpenbart feil og skal være «u»")
                    if kjent:
                        k = kilde(*self.sfo_felt[del_][felt], sfo["periode"])
                        ventet = None if k is None or k[0] == "tom" else "u" if k[0] == "ugyldig" else k[1]
                        if c != ventet:
                            self.b("sfo", f"tilbud.sfo.{del_}.{felt}: er {c!r}, kilden gir {ventet!r}")
            c = sfo["barn"]
            if not (c is None or c == "x" or (er_heltall(c) and c >= MINSTE_VIST)):
                self.b("sfo", f"tilbud.sfo.barn: antallet står bare fra {MINSTE_VIST} barn, er {c!r}")
            if kjent:
                k = kilde(*self.sfo_barn, sfo["periode"])
                ventet = None if k is None or k[0] != "tall" else k[1] if k[1] >= MINSTE_VIST else "x"
                if c != ventet:
                    self.b("sfo", f"tilbud.sfo.barn: er {c!r}, skulle vært {ventet!r}")
            self.sfo_sett.append({felt: v for del_ in ("pris", "timer") if isinstance(sfo[del_], dict) for felt, v in
                                  ((f"{del_}.{f}", v) for f, v in sfo[del_].items()) if er_tall(v)})

    def tilbud_land(self, d):
        """Medianene for SFO skal være den midterste verdien av tallene i skolefilene."""
        if not self.nokler("tilbud", d, ("sfo",)) or not self.nokler("tilbud.sfo", d["sfo"], ("periode", "pris", "timer")):
            return
        if "heltid13" in d["sfo"]["pris"]:
            self.b("sfo", "tilbud.sfo.pris.heltid13: prisen for 1.–3. trinn brukes ikke til sammenligning")
        for del_ in ("pris", "timer"):
            for felt, v in d["sfo"][del_].items():
                verdier = sorted(x[f"{del_}.{felt}"] for x in self.sfo_sett if f"{del_}.{felt}" in x)
                if len(verdier) < MINSTE_FORDELING:
                    ventet = None
                else:
                    m = len(verdier) // 2
                    midt = Decimal(verdier[m]) if len(verdier) % 2 else Decimal(verdier[m - 1] + verdier[m]) / 2
                    ventet = [int(midt.quantize(Decimal(1), rounding=ROUND_HALF_UP)), len(verdier)]
                if v != ventet:
                    self.b("sfo", f"tilbud.sfo.{del_}.{felt}: er {v!r}, skolefilene gir {ventet!r}")

    def oppsett_lik(self, hvor, verdi, kilde):
        if verdi != kilde:
            tekst = f"{hvor} er ikke lik oppsettet (filene er bygget før teksten ble endret)"
            if self.streng:
                self.b("meta", tekst)
            else:
                self.tekstavvik.append(tekst)

    # ------------------------------------------------------------ sok.json

    def sjekk_sok(self, d):
        self.fil = "sok.json"
        self.sok_skoler, self.kommuner, self.fylker = {}, {}, {}
        if not self.nokler("filen", d, SOK_NOKLER):
            return False
        if self.liste("fylker", d["fylker"]):
            for rad in d["fylker"]:
                if type(rad) is not list or len(rad) != 2 or not all(isinstance(x, str) for x in rad) \
                        or not _FYLKENR.fullmatch(rad[0]) or rad[0] in self.fylker:
                    self.b("form", f"fylker: raden skal være [nr, navn] med hvert nummer én gang, er {rad!r}")
                    continue
                self.tekst("fylker navn", rad[1], navnefelt=True)
                self.fylker[rad[0]] = rad[1]
            if list(self.fylker) != sorted(self.fylker):
                self.b("form", "fylker: skal være sortert på nummer")
        if self.liste("kommuner", d["kommuner"]):
            for rad in d["kommuner"]:
                if type(rad) is not list or len(rad) != 3 or not all(isinstance(x, str) for x in rad) \
                        or not _KOMMUNENR.fullmatch(rad[0]) or rad[0] in self.kommuner:
                    self.b("form", f"kommuner: raden skal være [nr, navn, fylkenr] med hvert nummer én gang, er {rad!r}")
                    continue
                if rad[2] not in self.fylker:
                    self.b("henvisning", f"kommuner: {rad[0]} {rad[1]} ligger i fylke {rad[2]!r}, som ikke står i fylker")
                self.tekst("kommuner navn", rad[1], navnefelt=True)
                self.kommuner[rad[0]] = (rad[1], rad[2])
            rekke = [(sorteringsnokkel(n), nr) for nr, (n, _) in self.kommuner.items()]
            if rekke != sorted(rekke):
                self.b("form", "kommuner: skal være sortert på navn, så nummer")
        if self.liste("skoler", d["skoler"]):
            for rad in d["skoler"]:
                if type(rad) is not list or len(rad) != 5 or not all(isinstance(x, str) for x in rad) \
                        or not _ORGNR.fullmatch(rad[0]) or rad[0] in self.sok_skoler:
                    self.b("form", "skoler: raden skal være [orgnr, navn, kommunenr, grupper, eierform] med hvert "
                           f"nummer én gang, er {rad!r}")
                    continue
                o, navn, knr, grupper, eierform = rad
                if grupper not in ("b", "u", "bu", "v", "bv", "uv", "buv"):
                    self.b("form", f"skoler: {o}: gruppene skal være b, u, bu, v, bv, uv eller buv, er {grupper!r}")
                if eierform not in ("O", "P"):
                    self.b("form", f"skoler: {o}: eierformen skal være O eller P, er {eierform!r}")
                if knr not in self.kommuner:
                    self.b("henvisning", f"skoler: {o} {navn} ligger i kommune {knr!r}, som ikke står i kommuner")
                self.tekst("skoler navn", navn, navnefelt=True)
                self.sok_skoler[o] = (navn, knr, tuple("vgs" if g == "v" else g for g in grupper), eierform)
            rekke = [(sorteringsnokkel(v[0]), o) for o, v in self.sok_skoler.items()]
            if rekke != sorted(rekke):
                self.b("form", "skoler: skal være sortert på navn, så organisasjonsnummer")
        self.registernavn = d["registernavn"] if isinstance(d["registernavn"], dict) else {}
        ventet = {x["orgnr"]: x["registernavn"] for x in self.tekstoppsett["visningsnavn"] if x["orgnr"] in self.sok_skoler}
        if self.registernavn != ventet or list(self.registernavn) != sorted(self.registernavn):
            self.b("samsvar", "registernavn: skal ha registernavnet til skolene som vises med et annet navn, sortert på nummer")
        for x in self.tekstoppsett["visningsnavn"]:
            if x["orgnr"] in self.sok_skoler and self.sok_skoler[x["orgnr"]][0] != x["visningsnavn"]:
                self.b("samsvar", f"skoler: {x['orgnr']} heter {self.sok_skoler[x['orgnr']][0]!r}, skulle vært {x['visningsnavn']!r}")
        like = Counter((knr, navn.casefold()) for navn, knr, _, _ in self.sok_skoler.values())
        for o in self.registernavn:
            if o in self.sok_skoler and like[(self.sok_skoler[o][1], self.sok_skoler[o][0].casefold())] > 1:
                self.b("samsvar", f"skoler: {o} vises med samme navn som en annen skole i kommunen")
        self.navnerekke = list(self.sok_skoler)
        self.en_kommune = {f for f, antall in Counter(f for _, f in self.kommuner.values()).items() if antall == 1}
        antall_navn = Counter(n for n, _ in self.kommuner.values())
        self.kommunevisning = {nr: (f"{n} ({self.fylker.get(f, '?')})" if antall_navn[n] > 1 else n)
                               for nr, (n, f) in self.kommuner.items()}
        self.r.t("skoler i sok.json", len(self.sok_skoler))
        return bool(self.sok_skoler)

    # ------------------------------------------------------------ skolefilene

    def sjekk_skole(self, o, d):
        if not self.nokler("filen", d, SKOLE_NOKLER):
            return
        sok = self.sok_skoler.get(o)
        if d["orgnr"] != o:
            self.b("samsvar", f"orgnr er {d['orgnr']!r}, men filen heter {o}.json")
        if sok is None:
            self.b("henvisning", "skolen har fil, men står ikke i sok.json")
            sok = (d["navn"], None, None, d["eierform"])
        self.tekst("navn", d["navn"], navnefelt=True)
        if d["navn"] != sok[0]:
            self.b("samsvar", f"navn er {d['navn']!r}, i sok.json {sok[0]!r}")
        self.tekst("registernavn", d["registernavn"], null_ok=True, navnefelt=True)
        if d["registernavn"] != self.registernavn.get(o):
            self.b("samsvar", f"registernavn er {d['registernavn']!r}, i sok.json {self.registernavn.get(o)!r}")
        knr = None
        if self.nokler("kommune", d["kommune"], ("nr", "navn")) and self.nokler("fylke", d["fylke"], ("nr", "navn")):
            knr = d["kommune"]["nr"]
            k = self.kommuner.get(knr)
            if k is None or k[0] != d["kommune"]["navn"]:
                self.b("samsvar", f"kommune {d['kommune']!r} stemmer ikke med sok.json")
            elif k[1] != d["fylke"]["nr"] or self.fylker.get(k[1]) != d["fylke"]["navn"]:
                self.b("samsvar", f"fylke {d['fylke']!r} stemmer ikke med kommunens fylke i sok.json")
            if sok[1] is not None and knr != sok[1]:
                self.b("samsvar", f"kommunen er {knr!r}, i sok.json {sok[1]!r}")
        if d["eierform"] not in ("O", "P"):
            self.b("form", f"eierform: skal være O eller P, er {d['eierform']!r}")
        elif d["eierform"] != sok[3]:
            self.b("samsvar", f"eierform er {d['eierform']!r}, i sok.json {sok[3]!r}")
        self.tekst("eier", d["eier"], null_ok=True, navnefelt=True)
        for felt in ("navn", "eier"):
            if isinstance(d[felt], str):
                self.skolenavn.setdefault(d[felt], (self.fil, felt))
        if type(d["egen"]) is not bool:
            self.b("form", f"egen: skal være sann eller usann, er {d['egen']!r}")
        elif isinstance(d["navn"], str) and d["egen"] != bool(self.eiermonster.search(d["registernavn"] or d["navn"])):
            self.b("egen", f"egen er {d['egen']}, men mønsteret i oppsett/eier.json "
                   f"{'treffer' if not d['egen'] else 'treffer ikke'} navnet {d['navn']!r}")
        self.r.t("skoler kontrollert mot eierens mønster")
        if self.nokler("adr", d["adr"], ("gate", "postnr", "sted")):
            self.tekst("adr.gate", d["adr"]["gate"], null_ok=True, navnefelt=True)
            postnr, sted = d["adr"]["postnr"], d["adr"]["sted"]
            if postnr is not None and not (isinstance(postnr, str) and _POSTNR.fullmatch(postnr)):
                self.b("form", f"adr.postnr: skal være fire siffer eller null, er {postnr!r}")
            if self.tekst("adr.sted", sted, null_ok=True) and sted is not None and sted != pent_sted(sted):
                self.b("form", f"adr.sted: {sted!r} skal skrives {pent_sted(sted)!r}")
        pos = d["pos"]
        if pos is not None:
            if not (type(pos) is list and len(pos) == 2 and all(type(x) is float and math.isfinite(x) for x in pos)
                    and 57 <= pos[0] <= 81 and 4 <= pos[1] <= 33):
                self.b("form", f"pos: skal være [breddegrad, lengdegrad] i Norge eller null, er {pos!r}")
                pos = None
            elif any(abs(x * 1e5 - round(x * 1e5)) > 1e-4 for x in pos):
                self.b("form", f"pos: skal ha høyst fem desimaler, er {pos!r}")
        if d["nett"] is not None and not (isinstance(d["nett"], str) and _NETT.fullmatch(d["nett"])):
            self.b("form", f"nett: skal være en nettadresse eller null, er {d['nett']!r}")
        if d["maalform"] not in (None, "B", "N"):
            self.b("form", f"maalform: skal være B, N eller null, er {d['maalform']!r}")
        grupper = d["grupper"]
        if type(grupper) is not list or not grupper or grupper != [g for g in GRUPPER if g in grupper]:
            self.b("form", f"grupper: skal være minst én av b, u og vgs i den rekkefølgen, er {grupper!r}")
            return
        if sok[2] is not None and tuple(grupper) != sok[2]:
            self.b("samsvar", f"grupper er {grupper}, i sok.json {list(sok[2])}")
        gs = "b" in grupper or "u" in grupper
        vgs = "vgs" in grupper

        # Elevtall
        gs_elever = vgs_elever = None
        trinn = {}
        e = d["elever"]
        if self.elever("elever", e, vgs=not gs, tillegg=gs and vgs):
            if gs:
                gs_elever, trinn = e["alle"], dict(e["trinn"])
                if vgs:
                    vgs_elever = e["vgs"]["alle"]
                    trinn.update(e["vgs"]["trinn"])
            else:
                vgs_elever, trinn = e["alle"], dict(e["trinn"])
            # Gruppene følger av elevtallet per trinn når skolen har elever i siste elevtall. En gruppe teller ikke når
            # skolen har under 10 elever på trinnene og de er under 10 prosent av skolens elever.
            per_gruppe = {g: sum(trinn.get(t, 0) for t in tr) for g, tr in (("b", B_TRINN), ("u", U_TRINN), ("vgs", VGS_TRINN))}
            alle = sum(per_gruppe.values())
            # En skole med publisert skolebidrag i siste periode for gruppens trinn beholder gruppen.
            med_bidrag = {GRUPPE_FOR_TRINNGRUPPE.get(p.get("trinn")) for p in d["bidrag"] if isinstance(p, dict)
                          and p.get("status") in STATUS_MED_TALL} if type(d["bidrag"]) is list else set()
            for g, n in per_gruppe.items():
                teller = n > 0 and (n >= 10 or n * 10 >= alle or g in med_bidrag)
                if alle and teller != (g in grupper):
                    self.b("samsvar", f"grupper er {grupper}, men skolen har {n} av {alle} elever på trinnene til gruppen {g}")

        # Skoler av samme type og størrelse
        like = {}
        ventet_like = [g for g in ALLE_GRUPPER if g in grupper or (g == "gs" and gs)]
        if self.nokler("like", d["like"], ventet_like):
            for g, post in d["like"].items():
                hvor = f"like.{g}"
                if not self.nokler(hvor, post, ("regel", "utvidet", "antall", "skoler")):
                    continue
                self.tekst(f"{hvor}.regel", post["regel"])
                if isinstance(post["regel"], str) and ") (" in post["regel"]:
                    self.b("like", f"{hvor}.regel har to parenteser etter hverandre: {post['regel']!r}")
                if type(post["utvidet"]) is not int or post["utvidet"] not in (0, 1, 2):
                    self.b("form", f"{hvor}.utvidet: skal være 0, 1 eller 2, er {post['utvidet']!r}")
                    continue
                if not er_heltall(post["antall"]) or post["antall"] < 1:
                    self.b("form", f"{hvor}.antall: skal telle skolen selv, er {post['antall']!r}")
                    continue
                if post["antall"] < MINSTE_LIKE and post["utvidet"] != 2:
                    self.b("like", f"{hvor}: gruppen har {post['antall']} skoler uten at regelen er utvidet helt")
                rader = []
                if self.liste(f"{hvor}.skoler", post["skoler"]):
                    if len(post["skoler"]) > 8:
                        self.b("like", f"{hvor}.skoler: skal ha høyst åtte andre skoler, har {len(post['skoler'])}")
                    for rad in post["skoler"]:
                        if type(rad) is not list or len(rad) != 4 or not isinstance(rad[0], str) \
                                or not isinstance(rad[1], str) or not isinstance(rad[2], str) or not er_heltall(rad[3]):
                            self.b("form", f"{hvor}.skoler: raden skal være [orgnr, navn, kommunenavn, elevtall], er {rad!r}")
                            continue
                        rader.append(tuple(rad))
                like[g] = (post["utvidet"], post["antall"], rader)
                self.r.t("grupper av like skoler")

        # Skolebidrag
        bstatus = self.bidrag_skole(d, grupper, trinn)

        # Tallene
        def gjelder(nk):
            return nk.gruppe in grupper or (nk.gruppe == "gs" and gs)

        siste, har_nytt_tall, likeford = {}, False, {}
        serier = {}
        for nk in self.tallnokler("tall", d["tall"], gjelder):
            post = d["tall"][nk.id]
            hvor = f"tall.{nk.id}"
            ventet = ("s", "iv", "nv", "faa", "like") if nk.nivaa == "intervall" else ("s", "nv", "faa", "like")
            if not self.nokler(hvor, post, ventet):
                continue
            s = self.serie(hvor, post["s"], nk, "S")
            if not s:
                continue
            serier[nk.id] = s
            c, n = s.get(nk.siste, (None, None))
            siste[nk.id] = (c, n)
            if nk.gruppe in GRUPPER and nk.siste == self.nyeste[nk.gruppe == "vgs"] and (er_tall(c) or c == "x") \
                    and not nk.ind.startswith((ELEVER_GS, ELEVER_VGS)):
                har_nytt_tall = True
            har_tall = er_tall(c)
            iv = None
            if "iv" in post and post["iv"] is not None:
                iv = post["iv"]
                if not (type(iv) is list and len(iv) == 2 and all(er_tall(x) for x in iv) and iv[0] <= iv[1]
                        and all(abs(x * 10 - round(x * 10)) < 1e-6 for x in iv)):
                    self.b("form", f"{hvor}.iv: skal være [nedre, øvre] med én desimal eller null, er {iv!r}")
                    iv = None
                elif not har_tall:
                    self.b("n-null", f"{hvor}.iv: usikkerhetsintervallet er {iv}, men cellen i siste periode er {c!r}. "
                           "Intervallet skal være null når cellen ikke er et tall, ellers røper det tallet")
                elif not iv[0] <= c <= iv[1]:
                    self.b("nivaa", f"{hvor}.iv: tallet {c} ligger ikke i intervallet {iv}")
            self.nivaa(hvor, nk, post["nv"], post["faa"], c, n, iv, self.svarprosent_i_filen(d["tall"], nk))
            if self.fordeling(f"{hvor}.like", post["like"], nk.des) and post["like"] is not None:
                likeford[nk.id] = post["like"]
                g = nk.gruppe
                if g in like and post["like"][3] > like[g][1]:
                    self.b("fordeling", f"{hvor}.like bygger på {post['like'][3]} skoler, men gruppen har bare {like[g][1]}")
            self.r.t("tall i skolefilene")
        self.mobbeantall(serier, "S")
        self.svarprosent("tall", serier, "S", o)
        if knr in self.kommuner:
            for nid, s in serier.items():
                if self.nokkel[nid].ind in self.svar_ind:
                    for p, (c, _) in s.items():
                        if type(c) is str and c == "x":
                            self.svar_x[("K", knr, nid, p)] += 1
                            self.svar_x[("F", self.kommuner[knr][1], nid, p)] += 1
        if knr in self.kommuner:
            for nid, s in serier.items():
                for p, (c, _) in s.items():
                    if er_tall(c):
                        self.med_tall[("K", knr, nid, p)] += 1
                        self.med_tall[("F", self.kommuner[knr][1], nid, p)] += 1
        self.nevnere(serier, "S", o)
        self.samlet_og_deler("tall", serier, "S", o)
        self.enkeltsporsmaal("tall", serier, "S", o)
        self.mestring(d["mestring"], o, grupper, serier)
        self.tilbud_skole(d["tilbud"], o, grupper, trinn)
        self.g_regel(serier)
        self.elevsamsvar(d, serier, trinn, gs, vgs)
        if gs_elever is None and vgs_elever is None and not har_nytt_tall:
            self.b("side", "skolen har side uten elever i siste elevtall og uten noe tall i nyeste periode")

        # Skoler i nærheten
        naer = []
        if self.liste("naer", d["naer"]):
            if len(d["naer"]) > 6:
                self.b("naer", f"naer: skal ha høyst seks skoler, har {len(d['naer'])}")
            if pos is None and d["naer"]:
                self.b("naer", "naer: skal være tom når skolen mangler koordinat")
            forrige = -1.0
            for rad in d["naer"]:
                if type(rad) is not list or len(rad) != 3 or not isinstance(rad[0], str) or not isinstance(rad[1], str) \
                        or not er_tall(rad[2]):
                    self.b("form", f"naer: raden skal være [orgnr, navn, km], er {rad!r}")
                    continue
                if abs(rad[2] * 10 - round(rad[2] * 10)) > 1e-6 or rad[2] < 0:
                    self.b("naer", f"naer: avstanden skal ha én desimal og ikke være negativ, er {rad[2]!r}")
                if rad[2] < forrige:
                    self.b("naer", "naer: avstandene skal stige")
                if rad[2] > MAKS_NAER_KM:
                    self.b("naer", f"naer: {rad[0]} ligger {rad[2]} km unna, over grensen på {MAKS_NAER_KM} km")
                forrige = rad[2]
                naer.append(tuple(rad))

        self.skoler[o] = {
            "navn": d["navn"], "kommune": knr, "eierform": d["eierform"], "egen": d["egen"], "grupper": tuple(grupper),
            "gs": gs, "gs_elever": gs_elever, "vgs_elever": vgs_elever, "pos": pos, "bstatus": bstatus, "siste": siste,
            "omr": (d["tilbud"] or {}).get("programomraader"), "elevprogram": {(p["kode"], p["navn"]) for p in (d["elever"].get("vgs") or d["elever"])["program"]},
            "like": like, "naer": naer, "likeford": likeford, "bfordeling": self._bfordeling,
            "skjermet": {nid: perioder for nid, perioder in
                         ((nid, frozenset(p for p, (c, _) in rader.items() if type(c) is str and c == "s"))
                          for nid, rader in serier.items()) if perioder},
        }

    def elever(self, hvor, e, vgs, tillegg=False):
        if not self.nokler(hvor, e, ("periode", "alle", "trinn", "program", "serie"), valgfrie=("vgs",)):
            return False
        ok = True
        if ("vgs" in e) != tillegg:
            self.b("form", f"{hvor}: tillegget «vgs» skal finnes nøyaktig for skoler med både grunnskole og videregående")
            return False
        if tillegg:
            if list(e)[-1] != "vgs":
                self.b("form", f"{hvor}: tillegget «vgs» skal stå sist")
            ok = self.elever(f"{hvor}.vgs", e["vgs"], vgs=True)
        siste = self.vgs_siste if vgs else self.gs_siste
        if e["periode"] != siste:
            self.b("periode", f"{hvor}.periode: er {e['periode']!r}, siste elevtall er {siste!r}")
        if not self.antall(f"{hvor}.alle", e["alle"]):
            ok = False
        elif e["alle"] == 0:
            self.b("form", f"{hvor}.alle: skal være null når skolen ikke har elever, ikke 0")
        trinnene = VGS_TRINN if vgs else GS_TRINN
        tr = e["trinn"]
        if not isinstance(tr, dict) or [t for t in trinnene if t in tr] != list(tr):
            self.b("form", f"{hvor}.trinn: skal ha trinn blant {list(trinnene)} i rekkefølge, har {tr!r}")
            ok = False
        elif not all(er_heltall(n) and n > 0 for n in tr.values()):
            self.b("form", f"{hvor}.trinn: skal bare ha trinn med elever, har {tr!r}")
            ok = False
        elif ok and (sum(tr.values()) != (e["alle"] or 0)):
            self.b("samsvar", f"{hvor}.trinn: trinnene summerer til {sum(tr.values())}, men alle er {e['alle']!r}")
        if self.liste(f"{hvor}.program", e["program"]):
            if e["program"] and not vgs:
                self.b("form", f"{hvor}.program: skal være tom for grunnskolen")
            for p in e["program"]:
                if self.nokler(f"{hvor}.program", p, ("kode", "navn", "elever")):
                    self.tekst(f"{hvor}.program.navn", p["navn"])
                    if not isinstance(p["kode"], str) or PROGRAM + p["kode"] not in self.ind or p["kode"] in PROGRAM_SAMLET:
                        self.b("nokkel", f"{hvor}.program: koden {p['kode']!r} er ikke et utdanningsprogram i oppsettet")
                    if not er_heltall(p["elever"]) or p["elever"] <= 0:
                        self.b("form", f"{hvor}.program: skal bare ha program med elever, {p['kode']!r} har {p['elever']!r}")
        nk = self.nokkel.get(f"{ELEVER_VGS if vgs else ELEVER_GS}|alle")
        if nk is None:
            if e["serie"] != []:
                self.b("form", f"{hvor}.serie: skal være tom når elevtallet ikke står i oppsettet")
        else:
            s = self.serie(f"{hvor}.serie", e["serie"], nk, "K")      # «K»: ingen «g» i skolens samlede elevtall
            c = s.get(siste, (None, None))[0] if s else None
            if s and ok and (c if er_tall(c) and c > 0 else None) != e["alle"]:
                self.b("samsvar", f"{hvor}: alle er {e['alle']!r}, men serien har {c!r} for {siste}")
        return ok

    def elevsamsvar(self, d, serier, trinn, gs, vgs):
        """Elevtallet i «elever» skal være likt elevtallet under «tall» for samme periode."""
        for ind, trinnene, siste, har in ((ELEVER_GS, GS_TRINN, self.gs_siste, gs), (ELEVER_VGS, VGS_TRINN, self.vgs_siste, vgs)):
            if not har:
                continue
            for t in trinnene:
                s = serier.get(f"{ind}|{t}")
                if s and siste in s and er_tall(s[siste][0]) and s[siste][0] != trinn.get(t, 0):
                    self.b("samsvar", f"tall.{ind}|{t} har {s[siste][0]} for {siste}, men elever.trinn har {trinn.get(t, 0)}")
            self.r.t("elevtall sammenlignet mellom «elever» og «tall»")
        e = d["elever"].get("vgs") if gs and vgs else (d["elever"] if vgs else None)
        if isinstance(e, dict) and type(e.get("program")) is list:
            for p in e["program"]:
                if isinstance(p, dict):
                    s = serier.get(f"{PROGRAM}{p.get('kode')}|alle")
                    if s and self.vgs_siste in s and er_tall(s[self.vgs_siste][0]) and s[self.vgs_siste][0] != p.get("elever"):
                        self.b("samsvar", f"elever.program {p.get('kode')} har {p.get('elever')}, men tall har "
                               f"{s[self.vgs_siste][0]} for {self.vgs_siste}")

    def svarprosent_i_filen(self, tall, nk):
        """Cellen for svarprosenten på samme trinn i siste periode, for tall fra en undersøkelse. Ellers None."""
        for ind in self.svar_ind:
            if ind.split(".")[0] == nk.ind.split(".")[0] and ind != nk.ind:
                post = tall.get(f"{ind}|{nk.variant.split('.')[0]}")
                rader = post.get("s") if isinstance(post, dict) and type(post.get("s")) is list else ()
                return next((r[1] for r in rader if type(r) is list and len(r) == 3 and r[0] == nk.siste), None)
        return None

    def nivaa(self, hvor, nk, nv, faa, c, n, iv, svarte=None):
        """Nivåord og «faa» for siste periode (datakontrakten punkt 1, «Nivå mot landet»)."""
        self.r.t("nivåord kontrollert")
        har_tall = er_tall(c)
        skjult = type(c) is str and c == "x"
        if type(faa) is not bool:
            self.b("form", f"{hvor}.faa: skal være sann eller usann, er {faa!r}")
        elif faa != (har_tall and n is not None and n < MINSTE_ANTALL and not skjult
                     and TELLER_ELEVER.match(self.n_betyr.get(nk.ind) or "") is not None):
            self.b("nivaa", f"{hvor}.faa er {faa}, men cellen i siste periode er {c!r} med n {n!r} "
                   f"({self.n_betyr.get(nk.ind)!r}). faa skal være sann nøyaktig når n er kjent, teller elever eller svar og er under 20")
        if nv is not None and er_tall(svarte) and svarte < MINSTE_SVARPROSENT:
            self.b("nivaa", f"{hvor}.nv er {nv!r}, men bare {svarte} prosent svarte på undersøkelsen. Da skal det ikke stå noe nivåord")
        if nv is None and (svarte == "x" or (er_tall(svarte) and svarte < MINSTE_SVARPROSENT)):
            return
        if nv is None:
            # Uten nivåord: i orden når grunnlaget mangler. For andeler og intervaller er grunnlaget i filene.
            if nk.nivaa in ("andel", "intervall") and har_tall and n is not None and n >= MINSTE_ANTALL and not skjult \
                    and (nk.nivaa == "andel" or iv is not None) and self.landverdi(nk) is not None:
                self.b("nivaa", f"{hvor}.nv er null, men tallet {c} har n {n} og regelen «{nk.nivaa}» har alt den trenger")
            return
        if nv not in NIVAAORD:
            self.b("form", f"{hvor}.nv: ukjent nivåord {nv!r}")
            return
        if nk.nivaa is None:
            self.b("nivaa", f"{hvor}.nv er {nv!r}, men indikatoren har ingen nivåregel")
            return
        if not har_tall or n is None or n < MINSTE_ANTALL or skjult:
            self.b("nivaa", f"{hvor}.nv er {nv!r}, men cellen i siste periode er {c!r} med n {n!r}. Nivåord krever et "
                   "tall med minst 20 bak")
            return
        land = self.landverdi(nk)
        if land is None:
            self.b("nivaa", f"{hvor}.nv er {nv!r}, men landet har ikke tall for {nk.siste}")
            return
        # Bygget runder først og regner så, så nivåordet kan regnes nøyaktig etter av tallene i filene.
        d = des(c) - des(land)
        if nk.nivaa == "intervall":
            if iv is None:
                self.b("nivaa", f"{hvor}.nv er {nv!r} uten usikkerhetsintervall")
                return
            ventet = "over" if des(iv[0]) > des(land) else "under" if des(iv[1]) < des(land) else "som"
            if nv != ventet:
                self.b("nivaa", f"{hvor}.nv er {nv!r}, men intervallet {iv} mot landets {land} gir {ventet!r}")
        elif nk.nivaa == "snitt":
            # Standardavviket står ikke i filene. Det som kan kontrolleres: «over» og «under» krever en forskjell på minst 0,3.
            if (nv == "over" and d < Decimal("0.3")) or (nv == "under" and d > -Decimal("0.3")):
                self.b("nivaa", f"{hvor}.nv er {nv!r}, men tallet {c} mot landets {land} er ikke minst 0,3 {nv}")
        elif nk.nivaa == "andel":
            ventet = "som"
            if abs(d) >= 2:
                treff = min(n, int((des(c) * n / 100).quantize(Decimal(1), rounding=ROUND_HALF_UP)))
                noekkel = (treff, n, land)
                if noekkel not in self._pverdi:
                    self._pverdi[noekkel] = tosidig_p(treff, n, land / 100)
                pv = self._pverdi[noekkel]
                if abs(pv - 0.05) < 1e-9:
                    return                    # på selve grensen kan ikke flyttall avgjøre det
                if pv < 0.05:
                    ventet = "over" if d > 0 else "under"
            if nv != ventet:
                self.b("nivaa", f"{hvor}.nv er {nv!r}, men tallet {c} (n {n}) mot landets {land} gir {ventet!r}")

    def landverdi(self, nk):
        c = self.land_siste.get(nk.id)
        return c if er_tall(c) else None

    def mobbeantall(self, serier, slag):
        """Antallet bak et mobbetall skal være antall svar, det samme som bak Trivsel for samme trinn og periode.

        Kildens mobbetabell har en kolonne med antall elever som oppgir mobbing. Den skal aldri stå i filene.
        Skulle den ha kommet inn som n, ville n vært mye lavere enn antall svar bak Trivsel."""
        for nid, s in serier.items():
            ind, variant = nid.split("|", 1)
            if ind not in self.vis_fra:
                continue
            trivsel = serier.get(f"{ind.split('.')[0]}.{TRIVSEL_ETTER_PUNKTUM}|{variant}")
            for p, (c, n) in s.items():
                if not er_tall(c) or n is None:
                    continue
                self.r.t("mobbetall med antall kontrollert mot Trivsel")
                tr = trivsel.get(p) if trivsel else None
                if tr is not None and er_tall(tr[0]) and tr[1] is not None:
                    if n != tr[1]:
                        self.b("9-mobbeantall", f"tall.{nid} {p}: n er {n}, men antall svar bak Trivsel er {tr[1]}. "
                               "n bak et mobbetall skal være antall svar, aldri antall som oppgir mobbing")
                elif c > 0 and n * c / 100 > n + 0.5:
                    self.b("9-mobbeantall", f"tall.{nid} {p}: n {n} passer ikke med andelen {c}")

    def bidrag_skole(self, d, grupper, trinn):
        self._bfordeling = {}
        ut = {}
        if d["bidragGrunn"] != ("vgs" if grupper == ["vgs"] else None):
            self.b("bidrag", f"bidragGrunn: skal være «vgs» for rene videregående skoler og ellers null, er {d['bidragGrunn']!r}")
        if not self.liste("bidrag", d["bidrag"]):
            return ut
        if grupper == ["vgs"] and d["bidrag"]:
            self.b("bidrag", "bidrag: rene videregående skoler har ingen skolebidrag")
        trinnene = [p.get("trinn") if isinstance(p, dict) else None for p in d["bidrag"]]
        if trinnene != [t for t in BIDRAG_TRINN if t in trinnene]:
            self.b("bidrag", f"bidrag: trinngruppene skal stå i rekkefølgen 1-4, 5-7, 8-10 uten gjentak, er {trinnene}")
            return ut
        for post in d["bidrag"]:
            tg = post["trinn"]
            hvor = f"bidrag.{tg}"
            if not self.nokler(hvor, post, BIDRAG_SKOLE_NOKLER):
                continue
            self.r.t("poster for skolebidrag")
            if GRUPPE_FOR_TRINNGRUPPE[tg] not in grupper:
                self.b("bidrag", f"{hvor}: skolen har ikke gruppen trinngruppen hører til")
            siste = self.bidragsiste[tg]
            if post["periode"] != siste:
                self.b("periode", f"{hvor}.periode: er {post['periode']!r}, siste periode er {siste!r}")
            status = post["status"]
            if status in STATUS_MED_TALL:
                self.bidragstall(hvor, status, post["v"], post["lav"], post["hoy"], post["n"])
                for felt in ("faktisk", "forventet"):
                    if post[felt] is not None:
                        self.verdi(f"{hvor}.{felt}", post[felt], 1, regel="bidrag")
            elif status in STATUS_UTEN_TALL:
                if any(post[felt] is not None for felt in ("v", "lav", "hoy", "n", "faktisk", "forventet")):
                    self.b("n-null", f"{hvor}: status {status!r} skal ikke ha tall eller antall")
                if (status == "privat") != (d["eierform"] == "P"):
                    self.b("bidrag", f"{hvor}: status {status!r} passer ikke med eierformen {d['eierform']!r}")
                if not any(t in trinn for t in TRINNGRUPPER[tg]):
                    self.b("bidrag", f"{hvor}: skolen har verken elever på trinnene eller tall i siste periode, og skal "
                           "ikke ha posten")
            else:
                self.b("bidrag", f"{hvor}: ukjent status {status!r}")
                continue
            self.historikk(f"{hvor}.historikk", post["historikk"], tg)
            if self.nokler(f"{hvor}.fordeling", post["fordeling"], ("kommune", "fylke", "land", "like")):
                ford = post["fordeling"]
                greit = all([self.telling(f"{hvor}.fordeling.{x}", ford[x]) for x in ("kommune", "fylke", "land")])
                greit = self.telling(f"{hvor}.fordeling.like", ford["like"], null_ok=True) and greit
                if greit:
                    self._bfordeling[tg] = ford
            ut[tg] = status
        for tg in BIDRAG_TRINN:
            if tg not in ut and GRUPPE_FOR_TRINNGRUPPE[tg] in grupper and any(t in trinn for t in TRINNGRUPPER[tg]):
                self.b("bidrag", f"bidrag: skolen har elever på {tg}, men ingen post for trinngruppen")
        return ut

    def bidragstall(self, hvor, status, v, lav, hoy, n):
        ok = all([self.verdi(f"{hvor}.{navn}", x, 1, regel="bidrag") for navn, x in (("v", v), ("lav", lav), ("hoy", hoy))])
        self.antall(f"{hvor}.n", n, regel="bidrag")
        if ok:
            if not lav <= v <= hoy:
                self.b("bidrag", f"{hvor}: verdien {v} ligger ikke i intervallet {lav} til {hoy}")
            if (status == "over" and lav < 0) or (status == "under" and hoy > 0) or (status == "som" and not lav <= 0 <= hoy):
                self.b("bidrag", f"{hvor}: status {status!r} passer ikke med intervallet {lav} til {hoy}")

    def historikk(self, hvor, rader, tg):
        if not self.liste(hvor, rader):
            return
        siste, forrige = self.bidragsiste[tg], ""
        for rad in rader:
            if type(rad) is not list or len(rad) != 6:
                self.b("form", f"{hvor}: raden skal være [periode, status, verdi, nedre, øvre, antall], er {rad!r}")
                continue
            p, status = rad[0], rad[1]
            if not isinstance(p, str) or not _BIDRAGPERIODE.fullmatch(p) or p <= forrige or (siste and p >= siste):
                self.b("periode", f"{hvor}: perioden {p!r} skal være eldre enn {siste} og stå i stigende rekkefølge")
                continue
            forrige = p
            if p not in self.bidragperioder[tg]:
                self.b("periode", f"{hvor}: perioden {p!r} står ikke blant periodene i meta.json")
            if status not in STATUS_MED_TALL:
                self.b("bidrag", f"{hvor} {p}: status i historikken skal være over, som eller under, er {status!r}")
                continue
            self.bidragstall(f"{hvor} {p}", status, rad[2], rad[3], rad[4], rad[5])

    # ------------------------------------------------------------ kommune, fylke og land

    def nevner(self, nk, serier, enhet, periode):
        """Nevneren for en andel, så langt den er kjent: fra filen, fra mellomlageret, eller elevtallet på trinnet."""
        cn = serier.get(nk.id, {}).get(periode)
        if cn is not None and cn[1] is not None:
            return cn[1]
        raa = self.raa_n.get((enhet, nk.id, periode))
        if raa is not None:
            return raa
        if self.n_betyr.get(nk.ind) is not None:
            return None
        trinn = trinn_for(nk.variant, nk.gruppe)
        if len(trinn) != 1:
            return None
        kjente = []
        ind = ELEVER_VGS if nk.gruppe == "vgs" else ELEVER_GS
        c = serier.get(f"{ind}|{trinn[0]}", {}).get(periode, (None, None))[0]
        alle = serier.get(f"{ind}|alle", {}).get(periode, (None, None))[0]
        if er_tall(c):
            kjente.append(c)
        elif er_tall(alle):
            kjente.append(0)                      # enheten har elevtall for året, men ingen elever på trinnet
        svar = self.svar_n.get((enhet, nk.id, periode))
        if svar is None:                          # uten mellomlageret: antallene som står i filen
            andre = [rader.get(periode) for nid, rader in serier.items() if nid.split("|")[1] == nk.variant and (
                nid.split(".")[0] == nk.ind.split(".")[0] if nk.ind in self.svar_ind else nid.split("|")[0] == self.ind[nk.ind].get("til"))]
            svar = max((cn[1] for cn in andre if cn is not None and cn[1] is not None), default=None)
        if svar is not None:
            kjente.append(svar)
        return max(kjente) if kjente else None

    def nevnere(self, serier, slag, enhet):
        """Andeler i prosent er «x» når, og for skoler bare når, nevneren er under 5. Svarprosenten har flere
        regler og kontrolleres i svarprosent()."""
        for nid, rader in serier.items():
            nk = self.nokkel[nid]
            if nk.ind not in self.andel_ind or nk.ind in self.svar_ind:
                continue
            for p, (c, _) in rader.items():
                er_x = type(c) is str and c == "x"
                if not (er_x or er_tall(c)) or self.regel_x(nk, p, slag):
                    continue
                if er_x and self.del_roept(nk, serier, enhet, p):
                    continue                      # skjult fordi en av de to delene er skjermet
                if er_x and slag == "S" and self.hoerer_til_lukket(nid, serier, p) and not self.begge_faa_uten_grunn(nid, serier, enhet, p):
                    continue                      # skjult fordi en andel som hører sammen med den, er det
                self.r.t("andeler kontrollert mot nevneren")
                n = self.nevner(nk, serier, enhet, p)
                if er_tall(c) and n is not None and n < MINSTE_NEVNER:
                    self.b("nevner", f"tall.{nid} {p}: andelen {c} er regnet av {n} personer og skal være «x»")
                elif er_x and slag == "S" and (n is None or n >= MINSTE_NEVNER):
                    # Uten mellomlageret er nevneren bare kjent der elevtallet på trinnet er nevneren.
                    if n is not None or self.skjermede is not None:
                        self.b("nevner", f"tall.{nid} {p}: andelen er «x», men nevneren er {'ukjent' if n is None else n}")

    def begge_faa_uten_grunn(self, nid, serier, enhet, p):
        """Sann når studieforberedende og yrkesfag begge er «x» og ingen av dem gjelder for få. Krever mellomlageret."""
        for deler in self.deler.values():
            if nid in deler and self.skjermede is not None:
                n = [self.nevner(self.nokkel[x], serier, enhet, p) for x in deler]
                return all(x is not None and x >= MINSTE_NEVNER for x in n)
        return False

    @staticmethod
    def treff(v, n):
        """(færrest, flest) personer som gir andelen v når den er rundet til én desimal."""
        v = des(v)
        midt = int(v * n / 100)
        passer = [t for t in range(max(0, midt - n // 1000 - 2), min(n, midt + n // 1000 + 2) + 1)
                  if (Decimal(100 * t) / n).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP) == v]
        if not passer:
            passer = [min(range(max(0, midt - 1), min(n, midt + 1) + 1), key=lambda t: abs(Decimal(100 * t) / n - v))]
        return passer[0], passer[-1]

    def rest_kjent(self, v, n, aapne):
        """Sann når områdets antall minus de åpne enhetene er nøyaktig 0, eller nøyaktig alle som er igjen."""
        if not n or any(a is None or not m for a, m in aapne):
            return False
        rest = n - sum(m for _, m in aapne)
        if rest <= 0:
            return False
        lavest, hoyest = self.treff(v, n)
        grenser = [self.treff(a, m) for a, m in aapne]
        return hoyest == sum(g[0] for g in grenser) or lavest - sum(g[1] for g in grenser) == rest

    def del_roept(self, nk, serier, enhet, p):
        """Sann når tallet er samlet for studieforberedende og yrkesfag, en av dem er skjermet, og kilden har 0 eller
        100 prosent for det samlede. Uten mellomlageret holder det at en del er skjermet."""
        if nk.ind not in self.prosent_ind or nk.id not in self.deler:
            return False
        if not any(serier.get(d, {}).get(p, (None,))[0] == "s" for d in self.deler[nk.id]):
            return False
        if self.skjermede is None:
            return True
        if len(enhet) == 9:
            # Samlede tall som er skjult av denne grunnen, er tatt ut av de åpne da mellomlageret ble lest.
            return not any(e == enhet for e, _, _ in self.aapne.get((nk.id, p), ()))
        v = self.raa_v.get((enhet, nk.id, p))
        return v is not None and (v[0] <= 0 or v[0] >= 100)

    def hoerer_til_lukket(self, nid, serier, p):
        """Sann når en andel som hører sammen med denne, er lukket: fritatt og ikke deltatt på samme trinn, eller den andre av
        studieforberedende og yrkesfag når det samlede tallet står åpent."""
        def c(x):
            return serier.get(x, {}).get(p, (None,))[0]
        if any(c(x) == "s" for x in self.sammen.get(nid, ())):
            return True
        for samlet, deler in self.deler.items():
            if nid in deler and self.nokkel[samlet].ind not in self.median_ind:
                return er_tall(c(samlet)) and c(deler[1 - deler.index(nid)]) in ("s", "x")
        return False

    def samlet_og_deler(self, hvor, serier, slag, enhet):
        """Det samlede tallet mot studieforberedende og yrkesfag, og fritatt mot ikke deltatt: [ytter], [delt] og [sammen]."""
        for nid, andre in self.sammen.items():
            for p, (c, _) in serier.get(nid, {}).items():
                self.r.t("andeler for fritatt og ikke deltatt kontrollert mot hverandre")
                skjermet = [x for x in andre if serier.get(x, {}).get(p, (None,))[0] == "s"]
                if er_tall(c) and skjermet:
                    self.b("sammen", f"{hvor}.{nid} {p}: andelen er {c}, og {skjermet[0]} er skjermet. Antallet som deltok står åpent, så "
                           "den skjermede andelen kan regnes ut")

        def lukket(nid, p, c):
            return c == "s" or (c == "x" and (slag != "S" or self.nokkel[nid].ind in self.andel_ind))
        for samlet, deler in self.deler.items():
            nk = self.nokkel[samlet]
            if samlet not in serier:
                continue
            for p in nk.perioder:
                if self.regel_x(nk, p, slag):
                    continue
                self.r.t("samlede tall kontrollert mot studieforberedende og yrkesfag")
                c, sfb, yrk = (serier.get(x, {}).get(p, (None,))[0] for x in [samlet] + deler)
                if nk.ind in self.prosent_ind and er_tall(c) and (c <= 0 or c >= 100) and "s" in (sfb, yrk):
                    self.b("ytter", f"{hvor}.{samlet} {p}: er {c}, men studieforberedende eller yrkesfag er skjermet. Da har den "
                           "skjermede delen samme andel")
                if slag != "S" and nk.ind in self.median_ind:
                    continue
                l = [lukket(nid, p, x) for nid, x in zip([samlet] + deler, (c, sfb, yrk))]
                if (l == [True, False, False] and (er_tall(sfb) or er_tall(yrk))) or (sum(l[1:]) == 1 and not l[0] and er_tall(c)):
                    self.b("delt", f"{hvor}.{samlet} {p}: nøyaktig ett av tallene for alle, studieforberedende og yrkesfag er lukket "
                           f"({c!r}, {sfb!r}, {yrk!r}), og kan regnes ut av de to andre")
        for samlet, utfall in self.sumgrupper.items():
            for p in self.nokkel[samlet].perioder:
                celler = [serier.get(x, {}).get(p, (None,))[0] for x in [samlet] + utfall]
                if sum(1 for c in celler if c in ("s", "x")) == 1 and sum(1 for c in celler if er_tall(c)) == len(celler) - 1:
                    self.b("delt", f"{hvor}.{samlet} {p}: nøyaktig ett av tallene {[samlet] + utfall} er lukket ({celler}), og kan "
                           "regnes ut av de andre")

    def g_regel(self, serier):
        """«g» sier at skolen ikke hadde trinnet. Det skal ikke stå der skolen har et tall eller et skjermet tall
        for det samme trinnet samme periode. Elevtallet på trinnet er da 0, og bare da."""
        bevis = defaultdict(set)
        for nid, rader in serier.items():
            nk = self.nokkel[nid]
            if not nk.ind.startswith((ELEVER_GS, ELEVER_VGS)):
                for p, (c, _) in rader.items():
                    if er_tall(c) or c in ("s", "x"):
                        bevis[p].add((frozenset(trinn_for(nk.variant, nk.gruppe)), c == "x"))
        for nid, rader in serier.items():
            nk = self.nokkel[nid]
            trinn = frozenset(trinn_for(nk.variant, nk.gruppe))
            for p, (c, _) in rader.items():
                if type(c) is str and c == "g":
                    self.r.t("celler med «g» kontrollert")
                    if any(t <= trinn for t, bare_x in bevis[p] if not bare_x):
                        self.b("g-regel", f"tall.{nid} {p}: «g» sier at skolen ikke hadde trinnet, men skolen har tall eller "
                               "skjermet tall for trinnet samme periode")
                elif er_tall(c) and c == 0 and nk.ind in (ELEVER_GS, ELEVER_VGS) and len(trinn) == 1:
                    # Et tall som ikke vises («x»), kan være grunnen, men filen sier ikke om kilden har noe tall der.
                    if not any(t <= trinn for t, _ in bevis[p]):
                        self.b("g-regel", f"tall.{nid} {p}: elevtallet på trinnet er 0 uten at skolen har tall for trinnet. Da "
                               "skal cellen være «g»")

    def svarprosent(self, hvor, serier, slag, enhet):
        """Svarprosenten skal være «x» der den ville røpet antallet bak et skjermet tall.

        Den røper antallet når ingen av de andre tallene fra samme undersøkelse, variant og periode står
        åpent med antall, og minst ett av dem er skjermet. Sammen med elevtallet på trinnet gir
        svarprosenten da antall svar bak det skjermede tallet. For en kommune eller et fylke teller også
        et tall som er satt til «x» fordi det kunne regnes ut, og svarprosenten er «x» også når nøyaktig én
        skole i området har den som «x». Svarprosenten er en andel, så den er også «x» når trinnet hadde
        under 5 elever."""
        for nid, rader in serier.items():
            nk = self.nokkel.get(nid)
            if nk is None or nk.ind not in self.svar_ind:
                continue
            foran = nk.ind.split(".")[0]
            andre = [(nk2, serier[nk2.id]) for nk2 in self.nokkelliste
                     if nk2.id in serier and nk2.variant == nk.variant and nk2.ind not in self.svar_ind
                     and nk2.ind.split(".")[0] == foran]
            for p, (c, _) in rader.items():
                er_x = type(c) is str and c == "x"
                if not (er_tall(c) or er_x) or self.regel_x(nk, p, slag):
                    continue
                self.r.t("celler med svarprosent kontrollert")
                aapent = skjermet = False
                for nk2, rader2 in andre:
                    c2, n2 = rader2.get(p, (None, None))
                    if er_tall(c2) and n2 is not None:
                        aapent = True
                    elif type(c2) is str and (c2 == "s" or (c2 == "x" and slag in "KFf" and not self.regel_x(nk2, p, slag))):
                        skjermet = True
                roper = skjermet and not aapent
                uten = self.svar_x.get((enhet[0], enhet[1:], nid, p), 0) if slag in "KFf" else 0
                en_skole = uten == 1
                v = self.raa_svar.get((enhet, nid, p)) if er_x else c
                ytter = uten > 0 and (v is None or v <= 0 or v >= 100)       # uten mellomlageret kan «x» ha denne grunnen
                n = self.nevner(nk, serier, enhet, p) if nk.ind in self.andel_ind else None
                liten = n is not None and n < MINSTE_NEVNER
                if roper and not er_x:
                    self.b("svarprosent", f"{hvor}.{nid} {p}: svarprosenten står åpent ved siden av et skjermet tall, og "
                           "ingen av de andre tallene viser antall svar. Sammen med elevtallet røper den antallet bak "
                           "det skjermede tallet")
                elif en_skole and not er_x:
                    self.b("svarprosent", f"{hvor}.{nid} {p}: svarprosenten står åpent, men nøyaktig én skole i området har den "
                           "som «x». Antall svar på den skolen kan regnes ut")
                elif ytter and not er_x:
                    self.b("svarprosent", f"{hvor}.{nid} {p}: svarprosenten er {c}, så alle skolene i området har den, også de "
                           f"{uten} som har den som «x»")
                elif liten and not er_x:
                    self.b("nevner", f"{hvor}.{nid} {p}: svarprosenten er regnet av {n} elever og skal være «x»")
                elif er_x and not (roper or en_skole or liten or ytter):
                    self.b("svarprosent", f"{hvor}.{nid} {p}: svarprosenten er «x» uten at regelen gir grunn til det")

    def utledning(self, hvor, serier, skoler, slag, nr):
        """Et tall for et område skal være «x» når, og bare når, det lar leseren regne ut et skjermet tall.

        Enhetene uten side teller med, og de telles i mellomlageret. Reglene [utledning] og [ytter] øverst i filen
        sier når. Et tall kan også være «x» fordi de to andre av tre (samlet, studieforberedende og yrkesfag)
        ellers ga det tredje."""
        synlige = Counter()
        for o in skoler:
            for nid, perioder in self.skoler.get(o, {}).get("skjermet", {}).items():
                for p in perioder:
                    synlige[(nid, p)] += 1
        bokstav = slag.upper()
        for nid, rader in serier.items():
            nk = self.nokkel[nid]
            for p, (c, n_vist) in rader.items():
                if er_tall(c) and any(serier.get(x, {}).get(p, (None,))[0] in ("s", "x") for x in self.sammen.get(nid, ())):
                    self.b("sammen", f"{hvor}.{nid} {p}: andelen er {c}, men en annen andel for fritatt eller ikke deltatt på trinnet er lukket")
                self.r.t("celler for kommuner og fylker kontrollert mot utledning")
                er_x = type(c) is str and c == "x"
                if not (er_tall(c) or er_x) or self.regel_x(nk, p, slag) or nk.ind in self.svar_ind:
                    continue
                nokkel = (bokstav, nr, nid, p)
                antall = self.skjermede.get(nokkel, 0) if self.skjermede is not None else None
                alle = self.alle_skjermede.get(nokkel, 0) if self.skjermede is not None else synlige.get((nid, p), 0)
                aapne = self.aapne_i.get(nokkel, ()) if self.skjermede is not None else ()
                v, n_kilde = self.raa_v.get((bokstav + nr, nid, p), (None, None)) if er_x else (c, n_vist)
                prosent = nk.ind in self.prosent_ind
                en = antall == 1 and not (nk.ind in self.median_ind and len(aapne) > 1)
                ytter = prosent and alle > 0 and v is not None and (v <= 0 or v >= 100)
                rest = prosent and bool(antall) and v is not None and not ytter and self.rest_kjent(v, n_kilde, aapne)
                alene = synlige.get((nid, p)) == 1 and not self.med_tall[nokkel]
                smalt = bool(antall) and self.snitt_kjent(nk, v, n_kilde, aapne, self.skjermede_i.get(nokkel, ()), p)
                if er_tall(c):
                    if en:
                        self.b("utledning", f"{hvor}.{nid} {p}: tallet står åpent, men nøyaktig én skole i området har "
                               "skjermet tall. Det skjermede tallet kan regnes ut av områdets tall og de andre skolene")
                    elif ytter:
                        self.b("ytter", f"{hvor}.{nid} {p}: andelen er {c}, og {alle} enheter i området har skjermet tall. Da har de "
                               "samme andel")
                    elif rest:
                        self.b("utledning", f"{hvor}.{nid} {p}: områdets antall minus de åpne skolene viser hva de {antall} skjermede har")
                    elif alene:
                        self.b("utledning", f"{hvor}.{nid} {p}: tallet står åpent, men siden viser bare én skole med tallet, og den er skjermet. "
                               "Leseren tar områdets tall for skolens")
                    elif smalt:
                        self.b("utledning", f"{hvor}.{nid} {p}: snittet {c} av {n_vist} gjør snittet ved en skjermet skole nesten kjent")
                    elif synlige.get((nid, p)) == 1 and nk.ind not in self.median_ind:
                        self.en_synlig_skjermet += 1
                    continue
                self.r.t("celler for kommuner og fylker som er «x» (utenom eldre mobbetall)")
                n = self.nevner(nk, serier, bokstav + nr, p) if nk.ind in self.andel_ind else None
                if n is not None and n < MINSTE_NEVNER:
                    continue                  # «x» fordi andelen gjelder under 5 personer: skjuler ikke et skjermet tall
                if antall is None or en or ytter or rest or alene or smalt or self.del_roept(nk, serier, bokstav + nr, p) or self.svargrunn(bokstav + nr, nid, p):
                    continue
                andre = [serier.get(x, {}).get(p, (None,))[0] for x in self.sammen.get(nid, ())]
                andre += [serier.get(x, {}).get(p, (None,))[0] for samlet, deler in list(self.deler.items())
                         + list(self.sumgrupper.items()) if nid in [samlet] + deler
                         for x in [samlet] + deler if x != nid]
                if not any(x in ("s", "x") for x in andre if type(x) is str):
                    self.b("utledning", f"{hvor}.{nid} {p}: «x» uten grunn. {antall} enheter i området er skjermet, og ingen av dem "
                           "kan regnes ut av områdets tall")

    def omraadetall(self, hvor, tall, slag):
        """Gir {nøkkel: {periode: (celle, n)}}."""
        ut = {}
        for nk in self.tallnokler(hvor, tall):
            post = tall[nk.id]
            if self.nokler(f"{hvor}.{nk.id}", post, ("s",)):
                s = self.serie(f"{hvor}.{nk.id}", post["s"], nk, slag)
                if s:
                    ut[nk.id] = s
                self.r.t("tall i kommune-, fylkes- og landsfilene")
        return ut

    def bidrag_omraade(self, bidrag, utvalg):
        if not self.liste("bidrag", bidrag):
            return
        rekke = [(t, u) for t in BIDRAG_TRINN for u in utvalg]
        sett = []
        for post in bidrag:
            if not self.nokler("bidrag", post, BIDRAG_OMRAADE_NOKLER):
                return
            sett.append((post["trinn"], post["utvalg"]))
        if sett != [x for x in rekke if x in sett]:
            self.b("bidrag", f"bidrag: postene skal stå i rekkefølgen {rekke} uten gjentak, er {sett}")
            return
        for post in bidrag:
            hvor = f"bidrag.{post['trinn']}.{post['utvalg']}"
            siste = self.bidragsiste[post["trinn"]]
            if post["periode"] != siste:
                self.b("periode", f"{hvor}.periode: er {post['periode']!r}, siste periode er {siste!r}")
            if post["status"] in STATUS_MED_TALL:
                self.bidragstall(hvor, post["status"], post["v"], post["lav"], post["hoy"], post["n"])
            elif post["status"] == "ikke_beregnet":
                if any(post[felt] is not None for felt in ("v", "lav", "hoy", "n")):
                    self.b("n-null", f"{hvor}: status «ikke_beregnet» skal ikke ha tall eller antall")
            else:
                self.b("bidrag", f"{hvor}: status for et område skal være over, som, under eller ikke_beregnet, er "
                       f"{post['status']!r}")
            self.historikk(f"{hvor}.historikk", post["historikk"], post["trinn"])

    def utdanningsprogram(self, d, skoler):
        """Skolene etter utdanningsprogram på fylkessiden, mot skolefilene."""
        vgs = [o for o in skoler if o in self.skoler and "vgs" in self.skoler[o]["grupper"]]
        if not vgs:
            if d is not None:
                self.b("program", "utdanningsprogram: skal være null når fylket ikke har videregående skoler med side")
            return
        if not self.nokler("utdanningsprogram", d, ("periode", "skoler", "uten")):
            return
        if d["periode"] != self.tilbudsaar["programomraader"]:
            self.b("program", f"utdanningsprogram.periode er {d['periode']!r}")
        navn = {kode: n for kode, n, _ in self.meta["tilbud"]["programomraader"]["utdanningsprogram"]}
        funnet = []
        for rad in d["skoler"]:
            if type(rad) is not list or len(rad) != 2 or type(rad[1]) is not list or not rad[1] \
                    or not all(type(x) is list and len(x) == 3 and all(isinstance(y, str) and y for y in x) for x in rad[1]):
                self.b("program", f"utdanningsprogram.skoler: raden skal være [orgnr, [[program, trinn, navn]]] uten antall, er {str(rad)[:160]}")
                continue
            o, omr = rad
            funnet.append(o)
            s = self.skoler.get(o) or {}
            i_skolen = [[x[3], x[2], x[1]] for x in ((s.get("omr") or {}).get("omraader") or []) if type(x) is list and len(x) >= 4]
            if omr != i_skolen:
                self.b("program", f"utdanningsprogram: {o} har {str(omr)[:120]}, skolefilen har {str(i_skolen)[:120]}")
            if {(x[0], navn.get(x[0])) for x in omr} != s.get("elevprogram"):
                self.b("program", f"utdanningsprogram: programmene til {o} er ikke dem skolefilen har elever på")
            self.r.t("skoler etter utdanningsprogram kontrollert mot skolefilene")
        for o in d["uten"]:
            if o in self.skoler and ((self.skoler[o]["omr"] or {}).get("omraader") or self.skoler[o]["elevprogram"]):
                self.b("program", f"utdanningsprogram.uten: {o} har elever på et utdanningsprogram i skolefilen")
        if sorted(funnet + d["uten"]) != sorted(vgs) or [o for o in vgs if o in set(funnet)] != funnet or [o for o in vgs if o in set(d["uten"])] != d["uten"]:
            self.b("program", "utdanningsprogram: skal ha alle de videregående skolene i fylket én gang, i samme rekkefølge som «skoler»")

    def bidragfordeling(self, ford, skoler):
        """Tellingen av status blant skolene i området skal være lik det skolefilene gir."""
        if not self.nokler("bidragFordeling", ford, BIDRAG_TRINN):
            return
        for tg in BIDRAG_TRINN:
            if self.telling(f"bidragFordeling.{tg}", ford[tg]):
                ventet = self.tell_bidrag(skoler, tg)
                if ford[tg] != ventet:
                    self.b("bidrag", f"bidragFordeling.{tg} er {ford[tg]}, skolefilene gir {ventet}")
                self.r.t("tellinger av skolebidrag regnet etter")

    def tell_bidrag(self, skoler, tg):
        c = Counter(self.skoler[o]["bstatus"].get(tg) for o in skoler if o in self.skoler)
        return [c["over"], c["som"], c["under"], c["ikke_beregnet"] + c["privat"]]

    def t_nokler(self, grupper):
        """(må stå, kan stå) i tabellene: hovedvariantene for hovedtall og listetall for skolens grupper."""
        merke = tuple(grupper)
        if merke not in self._t_nokler:
            gs = "b" in grupper or "u" in grupper
            aktuelle = [nk for nk in self.nokkelliste if (nk.rang == "hoved" or nk.liste)
                        and (nk.gruppe in grupper or (nk.gruppe == "gs" and gs))]
            self._t_nokler[merke] = ([nk.id for nk in aktuelle if nk.visrolle == "hoved"], {nk.id for nk in aktuelle})
        return self._t_nokler[merke]

    def skoleliste(self, skoler, ventet, med_kommune):
        if not self.liste("skoler", skoler):
            return
        felt = SKOLERAD_NOKLER + (("kommune",) if med_kommune else ())
        funnet = []
        for rad in skoler:
            if not self.nokler("skoler", rad, felt, valgfrie=SKOLERAD_VALGFRIE):
                continue
            o = rad["orgnr"]
            s = self.skoler.get(o)
            if s is None:
                self.b("henvisning", f"skoler: {o!r} ({rad.get('navn')!r}) er ikke en skole med side")
                continue
            funnet.append(o)
            hvor = f"skoler.{o}"
            # «elever» er grunnskolens elevtall for skoler med grunnskole. En skole med både grunnskole og
            # videregående har i tillegg «eleverVgs», rett etter «elever», med elevtallet i videregående.
            kombinert = s["gs"] and "vgs" in s["grupper"]
            if ("eleverVgs" in rad) != kombinert:
                self.b("form", f"{hvor}: «eleverVgs» skal finnes nøyaktig for skoler med både grunnskole og videregående")
            elif kombinert:
                if rad["eleverVgs"] != s["vgs_elever"] or type(rad["eleverVgs"]) is not type(s["vgs_elever"]):
                    self.b("samsvar", f"{hvor}.eleverVgs er {rad['eleverVgs']!r}, skolefilen har {s['vgs_elever']!r}")
                if list(rad).index("eleverVgs") != list(rad).index("elever") + 1:
                    self.b("form", f"{hvor}: «eleverVgs» skal stå rett etter «elever»")
            for navn, verdi in (("navn", s["navn"]), ("eierform", s["eierform"]), ("egen", s["egen"]),
                                ("grupper", list(s["grupper"])), ("bidrag", s["bstatus"]),
                                ("elever", s["gs_elever"] if s["gs"] else s["vgs_elever"])):
                if rad[navn] != verdi or type(rad[navn]) is not type(verdi):
                    self.b("samsvar", f"{hvor}.{navn} er {rad[navn]!r}, skolefilen har {verdi!r}")
            if isinstance(rad["bidrag"], dict) and list(rad["bidrag"]) != [t for t in BIDRAG_TRINN if t in rad["bidrag"]]:
                self.b("form", f"{hvor}.bidrag: trinngruppene skal stå i rekkefølgen 1-4, 5-7, 8-10")
            if med_kommune and rad["kommune"] != s["kommune"]:
                self.b("samsvar", f"{hvor}.kommune er {rad['kommune']!r}, skolefilen har {s['kommune']!r}")
            maa, kan = self.t_nokler(s["grupper"])
            if not isinstance(rad["t"], dict):
                self.b("form", f"{hvor}.t: skal være et objekt")
                continue
            if [k for k in rad["t"] if k in maa] != maa:
                self.b("nokkel", f"{hvor}.t: skal ha alle hovedtall og listetall for skolens grupper, i oppsettets "
                       f"rekkefølge. Mangler {[k for k in maa if k not in rad['t']][:5]}")
            for nid, celle in rad["t"].items():
                nk = self.nokkel.get(nid)
                if nk is None or nid not in kan:
                    self.b("nokkel", f"{hvor}.t: nøkkelen {nid!r} står ikke i oppsettet som hovedtall eller listetall "
                           "for skolens grupper")
                    continue
                cn = self.rad(f"{hvor}.t.{nid}", celle, nk, nk.siste, "S")
                if cn is not None:
                    self.samme_celle(f"{hvor}.t.{nid}", cn, s, nk)
        if sorted(funnet) != sorted(ventet):
            mangler = sorted(set(ventet) - set(funnet))
            ekstra = sorted(set(funnet) - set(ventet))
            self.b("samsvar", "skoler: listen har ikke nøyaktig skolene med side i området"
                   + (f"; mangler {mangler[:5]}" if mangler else "") + (f"; hører ikke hjemme her: {ekstra[:5]}" if ekstra else "")
                   + ("; samme skole står flere ganger" if len(funnet) != len(set(funnet)) else ""))
        rekke = [(sorteringsnokkel(self.skoler[o]["navn"]), o) for o in funnet]
        if rekke != sorted(rekke):
            self.b("form", "skoler: skolene skal være sortert på navn")

    def samme_celle(self, hvor, cn, s, nk):
        """Cellen i en tabell eller liste skal være lik siste periode i skolefilen."""
        self.r.t("celler i tabeller og lister sammenlignet med skolefilen")
        i_fil = s["siste"].get(nk.id)
        if i_fil is not None:
            if tuple(cn) != tuple(i_fil) or type(cn[0]) is not type(i_fil[0]):
                self.b("samsvar", f"{hvor} er {list(cn)}, skolefilen har {list(i_fil)} for {nk.siste}")
        elif cn[0] not in (None, "g", "x") or cn[1] is not None:
            self.b("samsvar", f"{hvor} er {list(cn)}, men skolefilen har ikke tallet")

    def andre_navn(self, v):
        if not self.liste("andreNavn", v):
            return
        for post in v:
            if self.nokler("andreNavn", post, ("navn", "sprak")):
                self.tekst("andreNavn.navn", post["navn"], navnefelt=True)
                self.tekst("andreNavn.sprak", post["sprak"], null_ok=True)

    def sjekk_kommune(self, nr, d):
        if not self.nokler("filen", d, KOMMUNE_NOKLER):
            return
        k = self.kommuner.get(nr)
        if k is None or d["nr"] != nr or d["navn"] != k[0]:
            self.b("samsvar", f"nr {d['nr']!r} og navn {d['navn']!r} stemmer ikke med filnavnet og sok.json")
            return
        self.andre_navn(d["andreNavn"])
        if not self.nokler("fylke", d["fylke"], ("nr", "navn")) or d["fylke"]["nr"] != k[1] \
                or d["fylke"]["navn"] != self.fylker.get(k[1]):
            self.b("samsvar", f"fylke {d['fylke']!r} stemmer ikke med sok.json")
        serier = self.omraadetall("tall", d["tall"], "K")
        self.mobbeantall(serier, "K")
        self.bidrag_omraade(d["bidrag"], ("off",))
        ventet = self.i_kommune.get(nr, [])
        self.utledning("tall", serier, ventet, "K", nr)
        self.samlet_og_deler("tall", serier, "K", "K" + nr)
        self.enkeltsporsmaal("tall", serier, "K", "K" + nr)
        self.nevnere(serier, "K", "K" + nr)
        self.svarprosent("tall", serier, "K", "K" + nr)
        self.bidragfordeling(d["bidragFordeling"], ventet)
        self.skoleliste(d["skoler"], ventet, med_kommune=False)

    def ford(self, ford, skoler):
        """Fordelingene for et område: form, og regnet etter fra skolefilene."""
        if not self.nokler("ford", ford, ALLE_GRUPPER):
            return
        mengde = [o for o in skoler if o in self.skoler]
        for gruppe in ALLE_GRUPPER:
            ventet = [nk for nk in self.nokkelliste if nk.gruppe == gruppe]
            if not isinstance(ford[gruppe], dict) or list(ford[gruppe]) != [nk.id for nk in ventet]:
                self.b("nokkel", f"ford.{gruppe}: skal ha alle nøklene for gruppen, i oppsettets rekkefølge")
                continue
            medlemmer = [self.skoler[o] for o in mengde
                         if (self.skoler[o]["gs"] if gruppe == "gs" else gruppe in self.skoler[o]["grupper"])]
            for nk in ventet:
                v = ford[gruppe][nk.id]
                hvor = f"ford.{gruppe}.{nk.id}"
                if not self.fordeling(hvor, v, nk.des):
                    continue
                self.r.t("fordelinger regnet etter fra skolefilene")
                verdier = []
                if not self.regel_x(nk, nk.siste, "S"):
                    for s in medlemmer:
                        cn = s["siste"].get(nk.id)
                        if cn is not None and er_tall(cn[0]) and (cn[1] is None or cn[1] >= MINSTE_ANTALL):
                            verdier.append(des(cn[0]))
                if len(verdier) < MINSTE_FORDELING:
                    if v is not None:
                        self.b("fordeling", f"{hvor} er {v}, men bare {len(verdier)} skoler med side har tall med minst "
                               "20 bak. Fordelingen bygger på noe som ikke står i skolefilene")
                    continue
                if v is None:
                    self.b("fordeling", f"{hvor} er null, men {len(verdier)} skoler har tall")
                    continue
                if v[3] != len(verdier):
                    uten_null = sum(1 for x in verdier if x != 0)
                    self.b("fordeling", f"{hvor} bygger på {v[3]} skoler, skolefilene gir {len(verdier)}"
                           + (f". Forskjellen er de {len(verdier) - uten_null} skolene som står med tallet 0: fordelingen "
                              "teller dem ikke, men skolefilen viser 0 som et tall" if v[3] == uten_null else ""))
                    continue
                # Skolefilene har avrundede tall, så prosentilene kan avvike med én enhet i siste desimal.
                slakk = Decimal(1).scaleb(-nk.des)
                regnet = prosentiler(verdier)
                if any(abs(des(a) - b) > slakk for a, b in zip(v[:3], regnet)):
                    self.b("fordeling", f"{hvor} er {v[:3]}, skolefilene gir {[float(x) for x in regnet]}")

    def sjekk_fylke(self, nr, d):
        if not self.nokler("filen", d, FYLKE_NOKLER):
            return
        if nr not in self.fylker or d["nr"] != nr or d["navn"] != self.fylker[nr]:
            self.b("samsvar", f"nr {d['nr']!r} og navn {d['navn']!r} stemmer ikke med filnavnet og sok.json")
            return
        self.andre_navn(d["andreNavn"])
        if self.liste("kommuner", d["kommuner"]):
            ventet = sorted((sorteringsnokkel(n), knr) for knr, (n, f) in self.kommuner.items() if f == nr)
            funnet = []
            for post in d["kommuner"]:
                if self.nokler("kommuner", post, ("nr", "navn", "skoler")):
                    k = self.kommuner.get(post["nr"])
                    if k is None or k[0] != post["navn"] or k[1] != nr:
                        self.b("samsvar", f"kommuner: {post!r} stemmer ikke med sok.json")
                    elif post["skoler"] != len(self.i_kommune.get(post["nr"], [])) or not er_heltall(post["skoler"]):
                        self.b("samsvar", f"kommuner: {post['nr']} har {post['skoler']!r} skoler, men "
                               f"{len(self.i_kommune.get(post['nr'], []))} skoler med side ligger der")
                    else:
                        funnet.append((sorteringsnokkel(k[0]), post["nr"]))
            if funnet != ventet:
                self.b("samsvar", "kommuner: skal ha alle kommunene i fylket, sortert på navn")
        slag = "f" if nr in self.en_kommune else "F"
        serier = self.omraadetall("tall", d["tall"], slag)
        self.mobbeantall(serier, "F")
        self.bidrag_omraade(d["bidrag"], ("off", "priv"))
        ventet = self.i_fylke.get(nr, [])
        self.utledning("tall", serier, ventet, slag, nr)
        self.samlet_og_deler("tall", serier, slag, "F" + nr)
        self.enkeltsporsmaal("tall", serier, slag, "F" + nr)
        self.gjennomforing(d["gjennomforing"], nr, d["navn"])
        self.utdanningsprogram(d["utdanningsprogram"], ventet)
        self.mestring(d["mestring"], "F" + nr)
        self.mestring_fylke(d["mestring"], nr)
        # Samletallet for private skoler krever minst fem private skoler med trinnene og side i fylket.
        for post in d["bidrag"] if type(d["bidrag"]) is list else ():
            if isinstance(post, dict) and post.get("utvalg") == "priv":
                antall = sum(1 for o in ventet if o in self.skoler and self.skoler[o]["eierform"] == "P"
                             and post.get("trinn") in self.skoler[o]["bstatus"])
                if antall < MINSTE_PRIVATE:
                    self.b("bidrag", f"bidrag.{post.get('trinn')}.priv: samletallet for private skoler står i fylket, men bare {antall} "
                           "private skoler med trinnene har side der")
        self.nevnere(serier, slag, "F" + nr)
        self.svarprosent("tall", serier, slag, "F" + nr)
        self.bidragfordeling(d["bidragFordeling"], ventet)
        self.ford(d["ford"], ventet)
        self.skoleliste(d["skoler"], ventet, med_kommune=True)

    def sjekk_land_tall(self, d):
        """Første gjennomgang av land.json: tallene, som skolefilene trenger for nivåordene."""
        self.fil = "land.json"
        self.land_siste = {}
        if not self.nokler("filen", d, LAND_NOKLER):
            return
        self.gjennomforing(d["gjennomforing"], None, "landet")
        serier = self.omraadetall("tall", d["tall"], "I")
        if isinstance(d["tall"], dict) and list(d["tall"]) != [nk.id for nk in self.nokkelliste]:
            mangler = [nk.id for nk in self.nokkelliste if nk.id not in d["tall"]]
            self.b("nokkel", f"tall: landet skal ha alle nøklene i oppsettet. Mangler {mangler[:8]}")
        self.mobbeantall(serier, "I")
        for nid, s in serier.items():
            nk = self.nokkel[nid]
            if nk.siste in s:
                self.land_siste[nid] = s[nk.siste][0]
        if self.nokler("utvalg", d["utvalg"], ("off", "priv")):
            for utvalg in ("off", "priv"):
                self.omraadetall(f"utvalg.{utvalg}", d["utvalg"][utvalg], "L")
        self.bidrag_omraade(d["bidrag"], ("off", "priv"))
        # Landstallene i meta.json, som skolesiden bruker, skal være de samme.
        for nk in self.nokkelliste:
            v = self.meta["ind"][nk.ind]["land"].get(nk.variant) if isinstance(self.meta["ind"][nk.ind].get("land"), dict) else None
            if v != self.land_siste.get(nk.id) or not er_tall(v):
                self.b("samsvar", f"meta.json: ind.{nk.ind}.land.{nk.variant} er {v!r}, land.json har {self.land_siste.get(nk.id)!r}")
        self.mestring(d["mestring"], "I")
        if isinstance(d["mestring"], dict):
            if list(d["mestring"]) != list(self.mestringsnokler):
                self.b("mestring", "mestring: landet skal ha alle fordelingene")
            for nid, post in d["mestring"].items():
                if self.meta["mestring"]["land"].get(nid) != post["s"][-1]:
                    self.b("samsvar", f"meta.json: mestring.land.{nid} er ikke lik siste rad i land.json")

    def sjekk_land_resten(self, d):
        self.fil = "land.json"
        if not isinstance(d, dict) or "ford" not in d or "bidragFordeling" not in d:
            return
        if "tilbud" in d:
            self.tilbud_land(d["tilbud"])
        self.bidragfordeling(d["bidragFordeling"], list(self.skoler))
        self.ford(d["ford"], list(self.skoler))

    # ------------------------------------------------------------ lister

    def sjekk_liste(self, gruppe, d):
        if not self.nokler("filen", d, LISTE_NOKLER):
            return
        if d["gruppe"] != gruppe:
            self.b("samsvar", f"gruppe er {d['gruppe']!r}, men filen heter {gruppe}.json")
        egne = sorted(o for o, s in self.skoler.items() if gruppe in s["grupper"] and self.eiermonster.search(self.registernavn.get(o) or s["navn"]))
        if d["egne"] != egne:
            self.b("egen", f"egne: er {str(d['egne'])[:120]}, mønsteret i oppsett/eier.json gir {egne}")
        if any(str(k).split("|")[0] not in self.ind or k in self.mestringsnokler and k not in self.nokkel for k in d["kolonner"]):
            self.b("tilbud", "kolonner: SFO, fag, programområder og mestringsnivå skal ikke stå i listene")
        ventet = [nk for nk in self.nokkelliste if nk.liste and nk.visrolle == "hoved"
                  and (nk.gruppe == gruppe or (nk.gruppe == "gs" and gruppe != "vgs"))]
        if d["kolonner"] != [nk.id for nk in ventet]:
            self.b("nokkel", "kolonner: skal være alle nøkler med liste som er hovedvariant for gruppen, i oppsettets "
                   f"rekkefølge. Er {d['kolonner']!r}")
            return
        if d["periode"] != {nk.id: nk.siste for nk in ventet} or list(d["periode"]) != d["kolonner"]:
            self.b("periode", "periode: skal ha siste periode for hver kolonne, i kolonnenes rekkefølge")
        if not self.liste("skoler", d["skoler"]):
            return
        funnet = []
        for rad in d["skoler"]:
            if type(rad) is not list or len(rad) != 7:
                self.b("form", f"skoler: raden skal være [orgnr, navn, kommunenr, eierform, elevtall, celler, antall], er {str(rad)[:120]}")
                continue
            o = rad[0]
            s = self.skoler.get(o)
            if s is None:
                self.b("henvisning", f"skoler: {o!r} ({rad[1]!r}) er ikke en skole med side")
                continue
            funnet.append(o)
            hvor = f"skoler.{o}"
            if rad[1] != s["navn"] or rad[2] != s["kommune"] or rad[3] != s["eierform"]:
                self.b("samsvar", f"{hvor}: navn, kommune eller eierform ({rad[1:4]}) er ikke som i skolefilen")
            stor = s["vgs_elever"] if gruppe == "vgs" else s["gs_elever"]
            if rad[4] != stor:
                self.b("samsvar", f"{hvor}: elevtallet er {rad[4]!r}, skolefilen har {stor!r}")
            if type(rad[5]) is not list or type(rad[6]) is not list or len(rad[5]) != len(ventet) or len(rad[6]) != len(ventet):
                self.b("form", f"{hvor}: celler og antall skal ha ett ledd for hver kolonne")
                continue
            for nk, c, n in zip(ventet, rad[5], rad[6]):
                self.r.t("celler")
                self.celle(f"{hvor}.{nk.id}", c, n, nk, nk.siste, "S")
                self.samme_celle(f"{hvor}.{nk.id}", (c, n), s, nk)
        i_gruppen = [o for o in self.navnerekke if o in self.skoler and gruppe in self.skoler[o]["grupper"]]
        if funnet != i_gruppen:
            mangler = sorted(set(i_gruppen) - set(funnet))
            ekstra = sorted(set(funnet) - set(i_gruppen))
            self.b("samsvar", "skoler: skal ha alle skolene i gruppen, sortert på navn og så organisasjonsnummer"
                   + (f"; mangler {mangler[:5]}" if mangler else "") + (f"; hører ikke til gruppen: {ekstra[:5]}" if ekstra else ""))

    # ------------------------------------------------------------ på tvers av filene

    def sjekk_eiers_skoler(self):
        egne = sorted(o for o, s in self.skoler.items() if s["egen"] is True)
        if self.eiers_skoler != egne:
            self.b("egen", f"eier.skoler er {str(self.eiers_skoler)[:120]}, men skolefilene med «egen» gir {egne}", fil="meta.json")

    def sjekk_paa_tvers(self):
        """Det som krever alle skolefilene: henvisninger, like skoler, nærmeste og tellinger."""
        self.fil = "skole/"
        sk = self.skoler
        medlemmer = {g: [o for o, s in sk.items() if g in s["grupper"]] for g in GRUPPER}
        medlemmer["gs"] = [o for o, s in sk.items() if s["gs"]]

        def storrelse(o, g):
            return sk[o]["vgs_elever"] if g == "vgs" else sk[o]["gs_elever"]

        i_baand = {g: Counter(baand(storrelse(o, g), g == "vgs") for o in medlemmer[g]) for g in ALLE_GRUPPER}
        # Programprofilen for videregående: bare studieforberedende, bare yrkesfag eller begge.
        profil = {}
        for o in medlemmer["vgs"]:
            sfb = sk[o]["siste"].get(f"{PROGRAM}sfb|alle", (None, None))[0]
            yrk = sk[o]["siste"].get(f"{PROGRAM}yrk|alle", (None, None))[0]
            sfb, yrk = sfb if er_tall(sfb) else 0, yrk if er_tall(yrk) else 0
            # «begge» krever minst 10 prosent av elevene i den minste delen.
            profil[o] = None if sfb + yrk == 0 else "begge" if min(sfb, yrk) * 10 >= sfb + yrk else "sfb" if sfb > yrk else "yrk"
        i_profil = Counter((baand(storrelse(o, "vgs"), True), profil[o]) for o in medlemmer["vgs"])
        siste_program = self.nokkel.get(f"{PROGRAM}sfb|alle")
        profil_kan_regnes = siste_program is not None and siste_program.siste == self.vgs_siste

        for o, s in sk.items():
            fil = f"skole/{o}.json"
            # Skoler av samme type og størrelse
            for g, (utvidet, antall, rader) in s["like"].items():
                hvor = f"like.{g}"
                egen = storrelse(o, g)
                bd = baand(egen, g == "vgs")
                if egen is None:
                    if rader:
                        self.b("like", f"{hvor}: skolen har ikke elevtall, og listen skal være tom", fil)
                    if utvidet != 2:
                        self.b("like", f"{hvor}: skolen har ikke elevtall, så regelen skal være utvidet til hele gruppen", fil)
                ventet = None
                if utvidet == 2:
                    ventet = len(medlemmer[g])
                elif utvidet == 1:
                    ventet = i_baand[g][bd]
                elif g == "vgs" and profil_kan_regnes:
                    ventet = i_profil[(bd, profil[o])]
                if ventet is not None and antall != ventet:
                    self.b("like", f"{hvor}.antall er {antall}, men skolefilene gir {ventet} skoler for regelen (utvidet {utvidet})", fil)
                elif utvidet == 0 and not MINSTE_LIKE <= antall <= i_baand[g][bd]:
                    self.b("like", f"{hvor}.antall er {antall}, men størrelsesbåndet har {i_baand[g][bd]} skoler", fil)
                forrige = -1
                sett = set()
                for o2, navn, kommunenavn, elever in rader:
                    s2 = sk.get(o2)
                    self.r.t("henvisninger kontrollert")
                    if s2 is None:
                        self.b("henvisning", f"{hvor}.skoler: {o2!r} ({navn!r}) er ikke en skole med side", fil)
                        continue
                    if o2 == o or o2 in sett:
                        self.b("like", f"{hvor}.skoler: skolen selv eller samme skole to ganger ({o2})", fil)
                    sett.add(o2)
                    if navn != s2["navn"]:
                        self.b("samsvar", f"{hvor}.skoler: {o2} heter {navn!r} her og {s2['navn']!r} i skolefilen", fil)
                    if kommunenavn != self.kommunevisning.get(s2["kommune"]):
                        self.b("samsvar", f"{hvor}.skoler: {o2} står med kommunen {kommunenavn!r}, skulle vært "
                               f"{self.kommunevisning.get(s2['kommune'])!r}", fil)
                    if not (s2["gs"] if g == "gs" else g in s2["grupper"]):
                        self.b("like", f"{hvor}.skoler: {o2} hører ikke til gruppen {g}", fil)
                    elif elever != storrelse(o2, g):
                        self.b("samsvar", f"{hvor}.skoler: {o2} står med {elever} elever, skolefilen har {storrelse(o2, g)!r}", fil)
                    elif utvidet < 2 and baand(elever, g == "vgs") != bd:
                        self.b("like", f"{hvor}.skoler: {o2} med {elever} elever er ikke i samme størrelsesbånd som skolen", fil)
                    elif utvidet == 0 and g == "vgs" and profil_kan_regnes and profil[o2] != profil[o]:
                        self.b("like", f"{hvor}.skoler: {o2} har ikke samme programprofil som skolen", fil)
                    if egen is not None:
                        if abs(elever - egen) < forrige:
                            self.b("like", f"{hvor}.skoler: skolene skal stå med elevtallet nærmest skolens først", fil)
                        forrige = abs(elever - egen)
                if egen is not None and len(rader) < min(8, antall - 1) and utvidet != 2:
                    self.b("like", f"{hvor}.skoler: har {len(rader)} skoler, men gruppen har {antall}", fil)
            # Skoler i nærheten
            for o2, navn, km in s["naer"]:
                s2 = sk.get(o2)
                self.r.t("henvisninger kontrollert")
                if s2 is None:
                    self.b("henvisning", f"naer: {o2!r} ({navn!r}) er ikke en skole med side", fil)
                    continue
                if o2 == o:
                    self.b("naer", "naer: skolen står blant sine egne naboer", fil)
                if navn != s2["navn"]:
                    self.b("samsvar", f"naer: {o2} heter {navn!r} her og {s2['navn']!r} i skolefilen", fil)
                if not set(s["grupper"]) & set(s2["grupper"]):
                    self.b("naer", f"naer: {o2} deler ingen gruppe med skolen", fil)
                if s["pos"] is not None and s2["pos"] is not None:
                    if abs(avstand_km(s["pos"], s2["pos"]) - km) > 0.11:
                        self.b("naer", f"naer: {o2} står {km} km unna, koordinatene gir {avstand_km(s['pos'], s2['pos']):.1f} km", fil)
                elif s2["pos"] is None:
                    self.b("naer", f"naer: {o2} mangler koordinat og kan ikke ha avstand", fil)
            # Tellingene av skolebidrag på skolesiden
            for tg, ford in s["bfordeling"].items():
                k = s["kommune"]
                f = self.kommuner.get(k, (None, None))[1]
                for navn, skoler in (("kommune", self.i_kommune.get(k, [])), ("fylke", self.i_fylke.get(f, [])),
                                     ("land", list(sk))):
                    ventet = self.tell_bidrag(skoler, tg)
                    if ford[navn] != ventet:
                        self.b("bidrag", f"bidrag.{tg}.fordeling.{navn} er {ford[navn]}, skolefilene gir {ventet}", fil)
                    self.r.t("tellinger av skolebidrag regnet etter")
                g = GRUPPE_FOR_TRINNGRUPPE[tg]
                like = ford["like"]
                if like is None:
                    if g in s["like"]:
                        self.b("bidrag", f"bidrag.{tg}.fordeling.like er null, men skolen har gruppen {g}", fil)
                elif g in s["like"]:
                    plass = {"over": 0, "som": 1, "under": 2}.get(s["bstatus"].get(tg), 3)
                    if sum(like) > s["like"][g][1] or like[plass] < 1 or any(a > b for a, b in zip(like, ford["land"])):
                        self.b("bidrag", f"bidrag.{tg}.fordeling.like er {like}: skal telle skolen selv, og ikke flere "
                               f"enn gruppen ({s['like'][g][1]}) eller landet ({ford['land']})", fil)
                    elif s["like"][g][0] == 2 and like != ford["land"]:
                        self.b("bidrag", f"bidrag.{tg}.fordeling.like er {like}, men gruppen er hele landet ({ford['land']})", fil)
        self.naermeste(medlemmer)
        # Mønsteret for eierens skoler
        egne = sorted(o for o, s in sk.items() if s["egen"])
        self.r.t("skoler med «egen» sann", len(egne))
        if not egne:
            self.r.m("Ingen skoler har «egen» sann. Les mønsteret i oppsett/eier.json.")

    def naermeste(self, medlemmer):
        """Listen over skoler i nærheten skal være de nærmeste som deler en gruppe med skolen, høyst 50 km unna."""
        sk = self.skoler
        punkter = sorted((s["pos"][0], s["pos"][1], o) for o, s in sk.items() if s["pos"] is not None)
        km_per_grad = 6371.0 * math.pi / 180
        antall = len(punkter)
        for i, (bredde, lengde, o) in enumerate(punkter):
            s = sk[o]
            fil = f"skole/{o}.json"
            listet = {o2 for o2, _, _ in s["naer"]}
            grense = max((km for _, _, km in s["naer"]), default=None)
            fullt = len(s["naer"]) >= 6
            mine = set(s["grupper"])
            for retning in (1, -1):
                j = i + retning
                while 0 <= j < antall:
                    b2, l2, o2 = punkter[j]
                    if abs(b2 - bredde) * km_per_grad > (grense + 0.2 if fullt else MAKS_NAER_KM):
                        break
                    if o2 not in listet and mine & set(sk[o2]["grupper"]):
                        d = avstand_km((bredde, lengde), (b2, l2))
                        if not fullt:
                            if d < MAKS_NAER_KM - 0.1:
                                self.b("naer", f"naer: har {len(s['naer'])} skoler, men {o2} deler gruppe med skolen, ligger "
                                       f"{d:.1f} km unna og er ikke med", fil)
                                break
                            j += retning
                            continue
                        if d < grense - 0.11:
                            self.b("naer", f"naer: {o2} ({sk[o2]['navn']}) ligger {d:.1f} km unna og deler gruppe med "
                                   f"skolen, men er ikke med. Lengste avstand i listen er {grense} km", fil)
                            break
                    j += retning
            self.r.t("lister over skoler i nærheten regnet etter")

    # ------------------------------------------------------------ punkt 9 i alle tekster

    def sjekk_tekster(self):
        sider = set(self.skoler) | set(self.sok_skoler)
        oppdiktet_delstreng = [(navn, re.compile(r"(?<![\wæøåÆØÅ])" + re.escape(navn) + r"(?![\wæøåÆØÅ])", re.IGNORECASE))
                               for navn in self.oppdiktet_skoler.values()]
        delstreng_treff = []
        for t, steder in self.tekster.items():
            fil, felt = sorted(steder)[0]
            hvor = f"{felt or 'filen'}: {t[:160]!r}"
            er_nokkel = any(f.endswith("{nøkkel}") for _, f in steder)
            if "@" in t:
                self.b("9-alfa", hvor, fil)
            if _FODSELSNR.search(t):
                self.b("9-telefon", f"sifferrekke som ligner et fødselsnummer: {hvor}", fil)
            elif _TELEFON.search(t) and not _NETT.fullmatch(t):
                self.b("9-telefon", f"sifferrekke som ligner et telefonnummer: {hvor}", fil)
            for nr in _ENHETSNUMMER.findall(t):
                if nr not in sider:
                    self.b("9-uten-side", f"{nr} er ikke en skole med side: {hvor}", fil)
            if er_nokkel and _PLASSNOKKEL.fullmatch(t):
                self.b("9-plass", f"nøkkel for plass eller rangering: {hvor}", fil)
            if not er_nokkel and (_PLASSTEKST.search(t) or _PLASSNOKKEL.fullmatch(t)):
                self.b("9-plass", f"tekst med plassnummer eller rangering: {hvor}", fil)
            lav = t.casefold()
            if lav in self.oppdiktet_skoler:
                self.b("9-oppdiktet", f"oppdiktet skolenavn fra høringsutkastet: {hvor}", fil)
            elif len(t) < 200:
                for navn, monster in oppdiktet_delstreng:
                    if monster.search(t):
                        delstreng_treff.append(f"{fil}: {felt}: {t!r} inneholder «{navn}»")
        if delstreng_treff:
            self.r.m(f"{len(delstreng_treff)} tekster inneholder et oppdiktet skolenavn som del av et lengre navn. "
                     "Les dem: " + "; ".join(delstreng_treff[:5]))
        self.r.t("ulike tekster og nøkler søkt for punkt 9", len(self.tekster))
        # Navn på kommuner og fylker
        for nr, (navn, _) in self.kommuner.items():
            if navn.casefold() in self.oppdiktet_steder:
                self.b("9-oppdiktet", f"kommune {nr} heter {navn!r}, som er et oppdiktet navn", "sok.json")
        for nr, navn in self.fylker.items():
            if navn.casefold() in self.oppdiktet_steder:
                self.b("9-oppdiktet", f"fylke {nr} heter {navn!r}, som er et oppdiktet navn", "sok.json")
        # Navn, eier og gateadresse: postadresser, personledd og navn som ikke ser ut som en skole
        for t, (fil, felt) in self.navnefelt.items():
            hvor = f"{felt}: {t!r}"
            if _POSTLEDD.search(t):
                self.b("9-person", f"postadresse: {hvor}", fil)
            if _PERSONLEDD.search(t) or _TITTEL.search(t):
                self.b("9-person", f"personledd eller tittel: {hvor}", fil)
            if t.casefold() in self.oppdiktet_steder and felt in ("andreNavn.navn", "kommuner navn", "fylker navn"):
                self.b("9-oppdiktet", f"oppdiktet stedsnavn: {hvor}", fil)
        # Skolenavn og eiernavn i skolefilene, hvert navn én gang, uansett hvor teksten ellers står.
        for t, (fil, felt) in self.skolenavn.items():
            if not _ORGORD.search(t) and t not in GODKJENTE_NAVN:
                self.b("9-person", f"navnet ser ikke ut som en skole eller en organisasjon. Les det, og legg det til i "
                       f"GODKJENTE_NAVN i kontroll/sjekk_data.py hvis det er i orden: {felt}: {t!r}", fil)
        self.r.t("navn, eiernavn og gateadresser lest for personledd", len(self.navnefelt))
        self.r.t("skolenavn og eiernavn lest for organisasjonsord", len(self.skolenavn))
        for o in sorted(self.utelat & sider):
            self.b("9-uten-side", f"{o} står i oppsett/utelat.json, men har side", f"skole/{o}.json")
        for o in sorted(self.ta_med - sider):
            self.b("filer", f"{o} står i oppsett/ta_med.json, men har ikke side", "oppsett/ta_med.json")

    # ------------------------------------------------------------ hele kontrollen

    def kjor(self):
        r = self.r
        self.tekstavvik, self._t_nokler = [], {}
        self._pverdi = {}
        if not self.les_oppsett():
            return r
        if not self.data.is_dir():
            self.b("filer", "datamappen finnes ikke", fil=str(self.data))
            return r
        # Hvilke filer finnes?
        funnet = set()
        for mappe, undermapper, filer in os.walk(self.data):
            undermapper.sort()
            for f in filer:
                funnet.add(os.path.relpath(os.path.join(mappe, f), self.data).replace(os.sep, "/"))
        for rel in FASTE_FILER:
            if rel not in funnet:
                self.b("filer", "filen mangler", fil=rel)
        ukjente = sorted(f for f in funnet if f not in FASTE_FILER and not re.fullmatch(
            r"(skole/\d{9}|kommune/\d{4}|fylke/\d{2})\.json", f))
        for rel in ukjente:
            self.b("filer", "filen står ikke i datakontrakten", fil=rel)

        meta = self.les_fil("meta.json") if "meta.json" in funnet else None
        sok = self.les_fil("sok.json") if "sok.json" in funnet else None
        land = self.les_fil("land.json") if "land.json" in funnet else None
        if meta is None or sok is None or land is None:
            self.b("filer", "meta.json, sok.json og land.json må kunne leses for at resten skal kunne kontrolleres", fil="")
            return r
        meta_ok = self.sjekk_meta(meta)
        sok_ok = self.sjekk_sok(sok)
        if not meta_ok or not sok_ok:
            self.b("filer", "meta.json eller sok.json har feil som gjør at resten ikke kan kontrolleres", fil="")
            return r
        self.les_mellomlager()
        self.i_kommune, self.i_fylke = defaultdict(list), defaultdict(list)
        for o, (navn, knr, _, _) in self.sok_skoler.items():
            self.i_kommune[knr].append(o)
            if knr in self.kommuner:
                self.i_fylke[self.kommuner[knr][1]].append(o)

        # Én fil per skole, kommune og fylke
        for mappe, ventet in (("skole", self.sok_skoler), ("kommune", self.kommuner), ("fylke", self.fylker)):
            har = {f[len(mappe) + 1:-5] for f in funnet if f.startswith(mappe + "/") and f not in ukjente}
            for x in sorted(set(ventet) - har):
                self.b("filer", f"filen mangler: sok.json har {mappe} {x}", fil=f"{mappe}/{x}.json")
            for x in sorted(har - set(ventet)):
                self.b("filer", f"filen finnes, men sok.json har ikke {mappe} {x}", fil=f"{mappe}/{x}.json")

        self.sjekk_land_tall(land)
        for o in sorted(self.sok_skoler):
            rel = f"skole/{o}.json"
            if rel in funnet:
                d = self.les_fil(rel)
                if d is not None:
                    self.sjekk_skole(o, d)
        r.t("skolefiler kontrollert", len(self.skoler))
        self.sjekk_land_resten(land)
        for nr in sorted(self.kommuner):
            rel = f"kommune/{nr}.json"
            if rel in funnet:
                d = self.les_fil(rel)
                if d is not None:
                    self.sjekk_kommune(nr, d)
                    r.t("kommunefiler kontrollert")
        for nr in sorted(self.fylker):
            rel = f"fylke/{nr}.json"
            if rel in funnet:
                d = self.les_fil(rel)
                if d is not None:
                    self.sjekk_fylke(nr, d)
                    r.t("fylkesfiler kontrollert")
        for gruppe in GRUPPER:
            rel = f"liste/{gruppe}.json"
            if rel in funnet:
                d = self.les_fil(rel)
                if d is not None:
                    self.sjekk_liste(gruppe, d)
                    r.t("listefiler kontrollert")
        self.sjekk_eiers_skoler()
        self.sjekk_paa_tvers()
        self.sjekk_tekster()

        # meta.json mot de andre filene
        self.fil = "meta.json"
        for i in sorted(self.ind_med_x):
            if not any("vises ikke" in t for t in meta["ind"][i]["forbehold"]):
                self.b("meta", f"ind.{i}.forbehold: indikatoren har celler som er «x», men ingen forbehold som sier hvorfor de ikke vises")
        a = meta.get("antall") if isinstance(meta.get("antall"), dict) else {}
        ventet = {"skoler": len(self.skoler), "b": sum(1 for s in self.skoler.values() if "b" in s["grupper"]),
                  "u": sum(1 for s in self.skoler.values() if "u" in s["grupper"]),
                  "vgs": sum(1 for s in self.skoler.values() if "vgs" in s["grupper"])}
        for felt, v in ventet.items():
            if a.get(felt) != v:
                self.b("meta", f"antall.{felt} er {a.get(felt)!r}, filene har {v}")
        for felt, register in (("kommuner", self.kommuner), ("fylker", self.fylker)):
            if er_heltall(a.get(felt)) and not len(register) - 1 <= a[felt] <= len(register):
                self.b("meta", f"antall.{felt} er {a[felt]}, men sok.json har {len(register)} (Svalbard kan komme i tillegg)")
        if isinstance(meta.get("fylker"), list):
            ventet = [{"nr": nr, "navn": navn, "skoler": len(self.i_fylke.get(nr, []))} for nr, navn in sorted(self.fylker.items())]
            if meta["fylker"] != ventet:
                self.b("meta", "fylker: skal være alle fylkene i sok.json med antall skoler med side")
        # Versjonen er de første 12 tegnene av SHA-256 over alle filene i sortert rekkefølge. meta.json inngår
        # slik den er med tomt versjonsfelt, så en endring som bare treffer meta.json, også gir ny versjon.
        try:
            with open(self.data / "meta.json", "rb") as f:
                meta_byte = f.read()
        except OSError:
            meta_byte = b""

        def kompakt(obj):
            return (json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")
        try:
            lik = kompakt(meta) == meta_byte
        except ValueError:
            lik = False
        if not lik:
            self.b("versjon", "meta.json er ikke skrevet slik bygget skriver den (kompakt JSON med linjeskift til slutt), så "
                   "versjonen kan ikke regnes etter")
        uten_versjon = dict(meta)
        uten_versjon["versjon"] = ""
        sha = hashlib.sha256()
        for rel in sorted(funnet):
            if rel == "meta.json":
                sha.update(kompakt(uten_versjon) if lik else meta_byte)
                continue
            try:
                with open(self.data / rel, "rb") as f:
                    sha.update(f.read())
            except OSError:
                pass
        if meta.get("versjon") != sha.hexdigest()[:12]:
            self.b("versjon", f"versjon er {meta.get('versjon')!r}, men filene gir {sha.hexdigest()[:12]!r}. Filene er endret "
                   "etter bygget, eller de kommer fra ulike bygg")
        if self.tekstavvik:
            r.m(f"{len(self.tekstavvik)} tekster i meta.json er ikke like oppsettet, for eksempel: {self.tekstavvik[0]}. "
                "Bygg på nytt før publisering, og kjør kontrollen med --streng.")
        tillegg = sum(1 for s in self.skoler.values() if s["gs"] and "vgs" in s["grupper"])
        r.m(f"Tillegg til kontrakten som kontrollen godtar: «like.gs» i {sum(1 for s in self.skoler.values() if s['gs'])} "
            f"skolefiler, «elever.vgs» i {tillegg}, og «eleverVgs» i tabellradene for de samme {tillegg} skolene.")
        if self.en_synlig_skjermet:
            r.m(f"{self.en_synlig_skjermet} tall for kommuner og fylker står åpent mens nøyaktig én skole med side er skjermet. "
                + ("Mellomlageret viser at minst én enhet uten side også er skjermet, så ingen av dem kan regnes ut nøyaktig. "
                   "Kommunen har også åpne tall for andre skoler, så leseren ser at tallet ikke er skolens."
                   if self.skjermede is not None else
                   "Det er riktig bare når en enhet uten side også er skjermet. Det kan ikke kontrolleres uten mellomlageret."))
        if self.skjermede is None:
            r.m("Mellomlageret ble ikke lest, så reglene om skjermede tall i en kommune eller et fylke [utledning], og tallene i "
                "[mestring], [tilbud], [fag] og [sfo], er bare delvis kontrollert.")
        if self.byte > MAAL_BYTE:
            r.m(f"Filene er {self.byte / 1e6:.1f} MB, over målet på {MAAL_BYTE / 1e6:.0f} MB.")
        r.t("byte lest", self.byte)
        return r


def sjekk(datamappe=None, oppsettmappe=None, streng=False, mellomlager=None):
    """Kjører hele kontrollen og gir et Resultat."""
    k = Kontroll(datamappe or ROT / "nettside" / "data", oppsettmappe or ROT / "oppsett", streng=streng,
                 mellomlager=mellomlager or ROT / "mellomlager")
    return k.kjor()


REGELNAVN = {
    "filer": "Filene finnes, én per skole, kommune og fylke, og ingen andre",
    "json": "UTF-8 uten byterekkefølgemerke og gyldig JSON",
    "form": "Form, typer og nøkler i fast rekkefølge",
    "celle": "Lovlige celleverdier og avrunding",
    "n-null": "n er null når cellen ikke er et tall (antall bak skjermet tall)",
    "mobbing-x": "Mobbetall før 2023-24 er «x» for skoler, kommuner og fylker med én kommune, og «x» står ellers bare der regelen tillater",
    "utledning": "Skjermede tall kan ikke regnes ut eller leses av kommunens eller fylkets tall, og områdetall er ikke «x» uten grunn",
    "ytter": "Ingen andel på 0 eller 100 prosent står åpent over et skjermet tall",
    "delt": "Et lukket tall kan ikke regnes ut av delene eller helheten ved siden av",
    "sammen": "Fritatt og ikke deltatt står bare åpent når ingen av andelene for trinnet er skjermet",
    "mestring": "Mestringsnivå bare som hele fordelinger, og aldri for kommuner",
    "tilbud": "Programområder bare med elever, og uten antall",
    "program": "Skolene etter utdanningsprogram på fylkessiden er like skolefilene, uten antall",
    "fag": "Fag står uten antall, stemmer med kilden og vises ikke ved svært få elever",
    "sfo": "SFO: åpenbare feil vises som feil, og antall barn bare fra 5",
    "svar": "Et skjermet enkeltspørsmål er ikke nesten kjent av tallet det inngår i",
    "gjennomforing": "Gjennomføring bare for fylker og landet, lik kilden og med lisens",
    "tekst": "Tekstene ved tallene er vurdert i oppsett/tekster.json",
    "nevner": "Andeler regnet av færre enn 5 personer vises ikke",
    "g-regel": "«g» står ikke der skolen har tall eller skjermet tall for trinnet",
    "svarprosent": "Svarprosenten røper ikke antallet bak et skjermet tall",
    "nokkel": "Bare nøkler fra oppsettet, i riktig rekkefølge og for riktige grupper",
    "periode": "Perioder som i meta.json, eldste først",
    "henvisning": "Henvisninger peker på skoler med side",
    "samsvar": "Samme opplysning er lik i alle filer",
    "nivaa": "Nivåord og «faa» bare der reglene tillater",
    "fordeling": "Fordelinger stiger, har minst 10 skoler og stemmer med skolefilene",
    "bidrag": "Skolebidrag: status, tall og tellinger",
    "like": "Skoler av samme type og størrelse",
    "naer": "Skoler i nærheten",
    "egen": "«egen» og «egne» følger mønsteret i oppsett/eier.json",
    "meta": "meta.json mot oppsettet og de andre filene",
    "versjon": "Versjonen i meta.json er regnet av alle filene slik de ligger",
    "side": "Skoler med side har elever eller tall i nyeste periode",
    "9-alfa": "Punkt 9: ingen krøllalfa",
    "9-telefon": "Punkt 9: ingen telefonnumre eller fødselsnummerlignende sifferrekker",
    "9-person": "Punkt 9: ingen postadresser, personledd eller navn som ikke er en skole eller organisasjon",
    "9-mobbeantall": "Punkt 9: antallet bak mobbetall er antall svar",
    "9-plass": "Punkt 9: ingen plassnummer eller rangering",
    "9-oppdiktet": "Punkt 9: ingen navn fra oppsett/oppdiktet.json",
    "9-uten-side": "Punkt 9: ingen enheter uten side",
}


def skriv_oppsummering(r, datamappe, maks=8, ut=sys.stdout):
    def p(tekst=""):
        print(tekst, file=ut)

    p(f"Kontroll av datafilene i {datamappe} mot docs/datakontrakt.md")
    p()
    p("Kontrollert:")
    for hva, antall in r.tellinger.items():
        p(f"  {antall:>10,} ".replace(",", " ") + hva)
    p()
    p("Regler:")
    for regel, navn in REGELNAVN.items():
        antall = len(r.brudd.get(regel, ()))
        p(f"  {'BRUDD' if antall else 'ok   '} [{regel}] {navn}" + (f": {antall} brudd" if antall else ""))
    for regel in r.brudd:
        if regel not in REGELNAVN:
            p(f"  BRUDD [{regel}]: {len(r.brudd[regel])} brudd")
    if r.antall_brudd:
        p()
        p("Brudd:")
        for regel, liste in r.brudd.items():
            for fil, tekst in liste[:maks] if maks else liste:
                p(f"  [{regel}] {fil}: {tekst}")
            if maks and len(liste) > maks:
                p(f"  [{regel}] … og {len(liste) - maks} til (vis alle med --alle)")
    if r.merknader:
        p()
        p("Merknader (teller ikke som brudd):")
        for m in r.merknader:
            p(f"  - {m}")
    p()
    if r.antall_brudd:
        p(f"RESULTAT: {r.antall_brudd} brudd på {len(r.brudd)} regler. Filene skal ikke publiseres.")
    else:
        p("RESULTAT: ingen brudd.")


def main(argv=None):
    p = argparse.ArgumentParser(description="Kontrollerer datafilene mot docs/datakontrakt.md før publisering.")
    p.add_argument("--data", help="mappen med datafilene (standard: nettside/data i repoet)")
    p.add_argument("--oppsett", help="mappen med oppsettet (standard: oppsett/ i repoet)")
    p.add_argument("--mellomlager", help="mappen med tall/ og register/ (standard: mellomlager/ i repoet)")
    p.add_argument("--streng", action="store_true", help="tekster i meta.json som ikke er like oppsettet, er brudd")
    p.add_argument("--maks", type=int, default=8, help="hvor mange brudd som vises per regel (standard 8)")
    p.add_argument("--alle", action="store_true", help="vis alle brudd")
    a = p.parse_args(argv)
    datamappe = Path(a.data) if a.data else ROT / "nettside" / "data"
    r = sjekk(datamappe, a.oppsett, streng=a.streng, mellomlager=a.mellomlager)
    skriv_oppsummering(r, datamappe, maks=0 if a.alle else a.maks)
    return 1 if r.antall_brudd else 0


if __name__ == "__main__":
    sys.exit(main())
