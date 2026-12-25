"""Leser grunnskolefilene fra Udirs statistikkbank til mellomformatet.

    python3 -I bygg/les_sb_grunnskole.py

Inn:  oppsett/sb_grunnskole.json og raadata/statistikkbank/grunnskole/<fil>.gz
Ut:   mellomlager/tall/sb_gs_<område>.jsonl.gz     linjene, én fil per område
      mellomlager/avvist/sb_gs_<område>.jsonl.gz   «(SENTRALT)»-rader og fagrader
      mellomlager/katalog/sb_gs.json               grunnlaget for hver indikator
      mellomlager/rapport/sb_gs.md                 dekning, avviste rader, kontroller og funn

Oppsettet sier hvilke filer som finnes, hvilke år de har, og hvilket mønster hver kolonne
skal treffe. Tabellen REGLER under sier hva hvert tall i oppsettet blir til: indikator,
variant og hvilken rolle kolonnen har (verdi, antall, grense). Selve filene leses av
bygg/udircsv.py, og linjene lages og skrives av bygg/mellom.py.

Leseren stopper med en klar feil når
- en fil i oppsettet mangler, eller råmappen har en CSV-fil oppsettet ikke kjenner
- en kolonne ikke treffer nøyaktig ett mønster i oppsettet
- et tall har et annet antall kolonner i et år enn oppsettet sier (per_aar, eller
  tillatt_mangler for året)
- et tall i oppsettet ikke har noen regel her og ikke står som utelatt
- en verdikolonne eller en bruddkolonne ikke blir brukt
- en gruppeverdi i et kolonnenavn (fag, trinn, prøve) er ukjent
- to rader for samme enhet har ulike verdier i samme kolonne (meldingen sier enhet, kolonne,
  verdier og linjer)
- filen kaller et fag noe annet enn leseren venter (navnet står i katalogen)
- et antall (lærere, elever) har fått en retning i katalogen (lavBedre)
Ingen kolonne forsvinner stille.

Filene skrives først i en kladdemappe under mellomlager/ og flyttes på plass til slutt, og bare
når alle leserens kontroller er i orden. Etter en stopp eller et avvik ligger mellomlageret
urørt. Leseren går ut med
    0  alt er lest, kontrollert og skrevet
    1  en kontroll har avvik: avvikene er skrevet ut, og ingenting er skrevet
    2  lesingen stoppet: feilen er skrevet ut, og ingenting er skrevet

To av kontrollene bruker rådatakontrollens tellinger (DEKNING og UTEN_ELEVER). De gjelder én
utgave av råfilene og kjøres bare når råfilene har fingeravtrykket i TELLINGER_GJELDER. Ellers
står de som «ikke kjørt» i utskriften og rapporten. Det er ikke et avvik.

Fasiten kontroll/fasit/sb_gs.json skrives IKKE av leseren. Den er en egen fil med kontrolltall
skrevet av etter rådatakontrollen, og sammenlignes med mellomlageret etterpå:
    python3 -I kontroll/sjekk_fasit.py

Kjøringen er deterministisk: lik inndata gir like byte i alle filene som skrives.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import multiprocessing
import os
import re
import shutil
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bygg import mellom, udircsv  # noqa: E402

ROT = Path(__file__).resolve().parent.parent
OPPSETT = ROT / "oppsett" / "sb_grunnskole.json"
RAAMAPPE = ROT / "raadata" / "statistikkbank" / "grunnskole"
NAVN = "sb_gs"


class OppsettFeil(Exception):
    """Filen og oppsettet passer ikke sammen, eller leseren mangler en regel."""


class StoppIArbeidsprosess(Exception):
    """Lesingen av et område stoppet. Teksten er feilen slik arbeidsprosessen meldte den."""


# ---------------------------------------------------------------- regler

# Verdier i kolonnenavnene (gruppene i oppsettets mønstre) -> tekst i ind og variant.
OVERSETT = {
    "prove": {"Engelsk": "engelsk", "Lesing": "lesing", "Regning": "regning"},
    "trinn": {
        "Alle trinn": "alle", "1.-4.": "1-4", "5.-7.": "5-7", "1.-7.": "1-7", "8.-10.": "8-10",
        "1.-4. årstrinn": "1-4", "5.-7. årstrinn": "5-7", "8.-10. årstrinn": "8-10",
        **{str(t): str(t) for t in range(1, 11)},
    },
    "type": {"Standpunkt": "standpunkt", "Skriftlig eksamen": "eksamen"},
    "fag": {"Norsk": "norsk", "Matematikk": "matematikk", "Engelsk": "engelsk"},
    "maal": {
        "Oppfyller krav (minst 30 stp.)": "oppfyller", "Oppfyller krav (minst 60 stp.)": "oppfyller",
        "Oppfyller ikke krav (0-29 stp.)": "stp_0_29", "Oppfyller ikke krav (30-59 stp.)": "stp_30_59",
        "Lærere som underviser i faget (totalt)": "i_alt",
    },
}
# Eierformen står som en del av kolonnenavnet. Den gir utvalget på aggregerte rader.
EIERFORM = {"Alle eierformer": "alle", "Offentlig skole": "off", "Privat eiet": "priv"}
# Gruppen «maal» er navnet på selve målet, ikke en inndeling. Den er ikke med når
# kolonner pares (verdi mot antall).
IKKE_I_PAR = ("maal",)

# Hvert mål blir én linje per rad, kolonne og år.
#   ind, variant  maler som fylles med gruppene fra kolonnenavnet (og fra raden)
#   v             tallet i oppsettet som gir verdien
#   n, lav, hoy   tallene som gir antall og grenser
#   pm            usikkerhet: lav = v - pm, hoy = v + pm
#   gyldig        (minste, største): verdier utenfor blir st «ugyldig»
#   teller, nevner  i stedet for v: andel i prosent regnet av leseren, n = nevneren
#   tom_teller_er_null  tom teller regnes som 0 når nevneren er et tall
#   kat           nøkkel (mal) i KATALOG
_NP = [
    {"ind": "np.{prove}", "variant": "{trinn}", "v": "skalapoeng", "n": "antall_deltatt", "pm": "usikkerhet", "kat": "np"},
    {"ind": "np.{prove}.fritatt", "variant": "{trinn}", "v": "andel_fritatt_prosent", "kat": "np.fritatt"},
    {"ind": "np.{prove}.ikke_deltatt", "variant": "{trinn}", "v": "andel_ikke_deltatt_prosent", "kat": "np.ikke_deltatt"},
]


def _bidrag(variant, faktisk, forventet):
    return [
        {"ind": "bidrag", "variant": variant, "v": "skolebidrag", "n": "antall_elever",
         "lav": "nedre_grense", "hoy": "ovre_grense", "kat": "bidrag"},
        {"ind": "bidrag.faktisk", "variant": variant, "v": faktisk, "n": "antall_elever", "kat": "bidrag.faktisk"},
        {"ind": "bidrag.forventet", "variant": variant, "v": forventet, "n": "antall_elever", "kat": "bidrag.forventet"},
    ]


# Grensene for lærertetthet (minste, største). Verdier utenfor blir st «ugyldig». Grensene er
# leserens valg etter forslag fra rådatakontrollen («for eksempel 1 til 40»), ikke Udirs, og
# de deler en sammenhengende hale av høye verdier. Rapporten viser hvor mange verdier som ligger
# like under og like over. Endres grensene her, følger katalogteksten og rapporten med.
LT_GYLDIG = (1, 40)

# Rapporten i oppsettet -> område (navnet på mellomfilen) og målene.
#   radgruppe  (gruppekolonne, {verdi: fag}): rader som er delt på fag i filen
#   gruppenavn (navnekolonne, {verdi: navn}): kildens eget navn på hver gruppe. Leseren stopper
#              når filen har et annet navn enn det som står her, for navnet står i katalogen.
#   utelatt    {tall: grunn}: tall i oppsettet som med vilje ikke leses
REGLER = {
    "GSK_NP_Geo_Trinn5": {"omraade": "np", "maal": _NP},
    "GSK_NP_Geografisk": {"omraade": "np", "maal": _NP},
    "GSK_GSPoeng": {"omraade": "gsp", "maal": [
        {"ind": "gsp", "variant": "10", "v": "grunnskolepoeng", "n": "antall_elever", "kat": "gsp"},
    ]},
    "GSK_GSKarakterer": {
        "omraade": "kar",
        "radgruppe": ("Vurderingsfagkode", {"ENG0030": "engelsk", "MAT0015": "matematikk", "NOR0218": "norsk"}),
        "gruppenavn": ("Vurderingsfagnavn", {"ENG0030": "Engelsk 10. årstrinn", "MAT0015": "Matematikk 10. årstrinn",
                                             "NOR0218": "Norsk hovedmål 10. årstrinn, skriftlig"}),
        "maal": [{"ind": "kar.{fag}.{type}", "variant": "10", "v": "snittkarakter", "n": "antall_elever", "kat": "kar.{type}"}],
    },
    "GSK_Skolebidrag_B": {"omraade": "bidrag", "maal": _bidrag("{trinn}", "faktiske_skalapoeng", "forventede_skalapoeng")},
    "GSK_Skolebidrag_U": {"omraade": "bidrag", "maal": _bidrag("8-10", "faktiske_karakterpoeng", "forventede_karakterpoeng")},
    "GSK_GSI_Laerertetthet": {"omraade": "laerertetthet", "maal": [
        {"ind": "laerertetthet.g1", "variant": "{trinn}", "v": "gruppestorrelse_1", "gyldig": LT_GYLDIG, "kat": "laerertetthet.g1"},
        {"ind": "laerertetthet.g2", "variant": "{trinn}", "v": "gruppestorrelse_2", "gyldig": LT_GYLDIG, "kat": "laerertetthet.g2"},
    ]},
    "GSK_GSI_L_UtenGkjUtd": {"omraade": "laerere", "maal": [
        {"ind": "laerere.i_alt", "variant": "alle", "v": "laerere_i_alt", "kat": "laerere.i_alt"},
        {"ind": "laerere.uten_godkjent", "variant": "alle", "v": "laerere_uten_godkjent", "n": "laerere_i_alt",
         "kat": "laerere.uten_godkjent"},
        {"ind": "laerere.uten_godkjent.andel", "variant": "alle", "teller": "laerere_uten_godkjent",
         "nevner": "laerere_i_alt", "tom_teller_er_null": True, "kat": "laerere.uten_godkjent.andel"},
    ]},
    "GSK_GSI_L_GkjUtd_NME": {"omraade": "laerere", "maal": [
        {"ind": "laerere.studiepoeng.{fag}", "variant": "{trinn}", "v": "oppfyller_krav", "n": "underviser_i_faget",
         "kat": "stp"},
        {"ind": "laerere.studiepoeng.{fag}.andel", "variant": "{trinn}", "teller": "oppfyller_krav",
         "nevner": "underviser_i_faget", "tom_teller_er_null": True, "kat": "stp.andel"},
        {"ind": "laerere.studiepoeng.{fag}.{maal}", "variant": "{trinn}", "v": "oppfyller_ikke_krav",
         "n": "underviser_i_faget", "kat": "stp.{maal}"},
    ]},
    "GSK_GSI_ITO_EL": {"omraade": "ito", "maal": [
        {"ind": "ito", "variant": "alle", "v": "elever_med_ito", "n": "elever_ved_skolen", "kat": "ito"},
        {"ind": "ito.andel", "variant": "alle", "teller": "elever_med_ito", "nevner": "elever_ved_skolen", "kat": "ito.andel"},
    ]},
    "GSK_fravaer": {"omraade": "fravaer", "maal": [
        {"ind": "fravaer.dager", "variant": "10", "v": "median_dager", "n": "antall_elever", "kat": "fravaer.dager"},
        {"ind": "fravaer.timer", "variant": "10", "v": "median_timer", "n": "antall_elever", "kat": "fravaer.timer"},
        {"ind": "fravaer.dager.snitt", "variant": "10", "v": "snitt_dager", "n": "antall_elever", "kat": "fravaer.dager.snitt"},
        {"ind": "fravaer.timer.snitt", "variant": "10", "v": "snitt_timer", "n": "antall_elever", "kat": "fravaer.timer.snitt"},
    ]},
    "GSK_GSI_Elev_Skol": {"omraade": "elever", "maal": [
        {"ind": "elever", "variant": "alle", "v": "elever_i_alt", "kat": "elever"},
        {"ind": "elever", "variant": "{trinn}", "v": "elever_trinn", "kat": "elever"},
    ]},
}

# ---------------------------------------------------------------- katalogtekster

_SKJERMET_UTEN_N = "Tall som bygger på få elever, er skjermet i kilden («*»). Linjen har da st «skjermet»."
_SKJERMET = _SKJERMET_UTEN_N + " Er også antallet skjermet, er nst «skjermet»."
_SENTRALT = "Rader med «(SENTRALT)» i kilden er ikke skoler. De står i avvist/ og inngår i landstallet."
_GSI = "Tallene er fra Grunnskolens informasjonssystem (GSI) og gjelder 1. oktober i skoleåret."
# Antall følger størrelsen på skolen. De har ingen retning (lavBedre er null), og leseren
# stopper om en indikator med en av disse måleenhetene får en retning. Se lag_katalog().
ANTALLSENHETER = ("elever", "lærere")
_ANTALL_UTEN_RETNING = ("Antallet følger størrelsen på skolen og sier ikke noe om bedre eller dårligere. "
                        "Bruk andelen ({andel}) når skoler sammenlignes.")
# Tom som betyr 0. Grunnlaget er ulikt for de to rapportene, og teksten sier hva som er sett.
_TOM_ER_NULL_SUM = ("Kilden skriver aldri 0 i denne kolonnen. Tom verdi (st «tom») der n er et tall, betyr etter alt å dømme 0 "
                    "og skal vises som 0, ikke som manglende. Udir har ikke bekreftet det, men summen av skolene og "
                    "«(SENTRALT)» er lik landstallet alle år når tom regnes som 0.")
_TOM_ER_NULL_DELER = ("Kilden skriver aldri 0 i denne kolonnen. Tom verdi (st «tom») der n er et tall, betyr 0 og skal "
                      "vises som 0, ikke som manglende: lærerne som oppfyller kravet, og de som ikke gjør det, er til "
                      "sammen lik antallet som underviser i faget for hver enhet når tom regnes som 0.")
_ANDEL_TOM = "Tom teller er regnet som 0 når nevneren er et tall, fordi kilden aldri skriver 0 i kolonnen."
_BIDRAG_FELLES = [
    "Perioden er to år slått sammen. Filen sier ikke hvilke to år det er. Antall elever (n) tyder på dette: på "
    "ungdomstrinnet (variant 8-10) er det avgangskullene, og på barnetrinnet (variant 1-4 og 5-7) er det årene de "
    "nasjonale prøvene ble tatt. Eksempel: 2024+2025 er da på ungdomstrinnet kullene som gikk ut våren 2024 og våren "
    "2025, og på barnetrinnet prøvene høsten 2024 og høsten 2025. Tolkningen er sluttet fra elevtallene. Den er ikke "
    "bekreftet mot Udirs beskrivelse av indikatoren.",
    "Variant 1-4 og 5-7 er i skalapoeng og variant 8-10 i karakterpoeng, slik kilden kaller dem. "
    "Tall for ulike varianter kan ikke sammenlignes med hverandre.",
    "Aggregerte tall er delt på eierform: utvalg «off» er offentlige skoler og «priv» er private. "
    "Skolelinjer har utvalg «alle». Private har ingen kommunetall.",
    "Ingen tall er skjermet. Enheter uten tall har tomme felt (st «tom»).",
]
_BIDRAG_N = "Antall elever beregningen bygger på. Perioden dekker to år, og antallet gjelder begge til sammen."
_FRAVAER = ["Gjelder elevene på 10. trinn i skoleåret.", _SKJERMET]
_FRAVAER_2122 = {"2021-22": "Kan ikke sammenlignes med senere år. Reglene for fraværsføring var endret under pandemien."}
_FRAVAER_N = "Antall elever på 10. trinn som tallet bygger på"
_LT = [
    "Gruppestørrelse er et beregnet forholdstall for hvor mange elever det er per lærer i undervisningen. "
    "Lavt tall betyr høy lærertetthet.",
    f"Verdier under {LT_GYLDIG[0]} eller over {LT_GYLDIG[1]} er forkastet: st er «ugyldig», og råverdien står i raa. "
    "Råverdien 0,00 betyr at tallet mangler i kilden. Andre råverdier er tall kilden oppgir, men som er regnet som "
    "åpenbart feil. De skal vises som «tallet i kilden er åpenbart feil», ikke som manglende.",
    f"Grensene {LT_GYLDIG[0]} og {LT_GYLDIG[1]} er valgt i lesingen av dataene, ikke av Udir. Kilden har ingen skarp "
    f"grense mellom høye og gale verdier, så noen forkastede tall like over {LT_GYLDIG[1]} kan være riktige.",
    "Variant «alle» er alle trinn samlet. «1-4», «5-7» og «8-10» er trinngruppene.",
    _GSI, _SENTRALT,
]
_STP_KRAV = ("Kravet er minst 30 studiepoeng i faget på 1.–7. trinn (variant 1-7) og minst 60 på "
             "8.–10. trinn (variant 8-10).")
_STP_N = "Antall lærere som underviser i faget på trinnene"
_STP_UTEN_RETNING = _ANTALL_UTEN_RETNING.format(andel="laerere.studiepoeng.{fag}.andel")
_NP_UTEN_N = ("Linjen har ikke antall (n). Antall elever som deltok, står på linjen np.{prove} for samme enhet, trinn og "
              "år. Elevtallet på trinnet står i indikatoren elever.")
_KAR_FAG = "Gjennomsnitt av karakterene 1–6 for elevene på 10. trinn. Fagkode {fagkode}, som kilden kaller «{fagnavn_kilde}»."

# Malene fylles med gruppene fra kolonnenavnet. {fagnavn} og {fagnavn_standpunkt} er fagets navn
# i løpende tekst, {fagkode} er kildens kode og {fagnavn_kilde} kildens eget navn på faget.
# «tom_er_null» merker antall der tom verdi med n som tall betyr 0. Det brukes i rapporten og
# følger ikke med til katalogen.
KATALOG = {
    "np": {
        "navn": "Nasjonale prøver i {prove}: gjennomsnittlige skalapoeng", "maaleenhet": "skalapoeng",
        "desimaler": 0, "lavBedre": False, "n_betyr": "Antall elever som deltok på prøven",
        "forbehold": [
            "Variant er trinnet prøven ble tatt på. Prøvene tas om høsten i skoleåret.",
            "Skalapoengene er hele tall i kilden.",
            "lav og hoy er snittet minus og pluss usikkerheten kilden oppgir for enheten (95 prosent ifølge "
            "oppsettet for filen). Leseren har regnet grensene ut fra kolonnen «Usikkerhet».",
            "desimaler gjelder skalapoengene (v). lav og hoy har én desimal og skal vises med én desimal.",
            _SKJERMET],
    },
    "np.fritatt": {
        "navn": "Nasjonale prøver i {prove}: andel elever som var fritatt", "maaleenhet": "prosent",
        "desimaler": 1, "lavBedre": None, "n_betyr": None,
        "forbehold": ["Andel av elevene på trinnet, slik kilden oppgir den. Variant er trinnet.", _SKJERMET_UTEN_N,
                      _NP_UTEN_N],
    },
    "np.ikke_deltatt": {
        "navn": "Nasjonale prøver i {prove}: andel elever som ikke deltok", "maaleenhet": "prosent",
        "desimaler": 1, "lavBedre": None, "n_betyr": None,
        "forbehold": ["Andel av elevene på trinnet, slik kilden oppgir den. Variant er trinnet.", _SKJERMET_UTEN_N,
                      _NP_UTEN_N],
    },
    "gsp": {
        "navn": "Grunnskolepoeng", "maaleenhet": "poeng", "desimaler": 1, "lavBedre": False,
        "n_betyr": "Antall elever på 10. trinn som tallet bygger på",
        "forbehold": ["Gjelder elevene som gikk ut av 10. trinn i skoleåret.", _SKJERMET],
        "aar_forbehold": {"2021-22": "Bygger bare på standpunktkarakterer. Eksamen ble avlyst dette skoleåret."},
    },
    "kar.standpunkt": {
        "navn": "Standpunktkarakter i {fagnavn_standpunkt}, 10. trinn: gjennomsnitt", "maaleenhet": "karakter",
        "desimaler": 1, "lavBedre": False, "n_betyr": "Antall elever med standpunktkarakter i faget",
        "forbehold": [_KAR_FAG, _SKJERMET],
    },
    "kar.eksamen": {
        "navn": "Karakter til skriftlig eksamen i {fagnavn}, 10. trinn: gjennomsnitt", "maaleenhet": "karakter",
        "desimaler": 1, "lavBedre": False, "n_betyr": "Antall elever med karakter til skriftlig eksamen i faget",
        "forbehold": [
            _KAR_FAG,
            "Bare elevene som var oppe til skriftlig eksamen i faget, er med. Antallet er derfor mye lavere enn for standpunkt.",
            "Tom verdi (st «tom») betyr at kilden ikke har noen elever fra skolen med karakter til skriftlig eksamen i "
            "faget det året. Det er vanlig også for skoler som har standpunktkarakter i faget. Få elever gir «*», ikke tom.",
            _SKJERMET],
    },
    "bidrag": {
        "navn": "Skolebidrag", "maaleenhet": "poeng", "desimaler": 1, "lavBedre": False, "n_betyr": _BIDRAG_N,
        "forbehold": [
            "Skolebidraget er faktisk resultat minus forventet resultat, slik Udir har beregnet dem "
            "(se bidrag.faktisk og bidrag.forventet). Kilden oppgir tallet med én desimal.",
            "lav og hoy er nedre og øvre grense i usikkerhetsintervallet, slik kilden oppgir dem.",
        ] + _BIDRAG_FELLES,
    },
    "bidrag.faktisk": {
        "navn": "Skolebidrag: faktisk resultat", "maaleenhet": "poeng", "desimaler": 1, "lavBedre": False,
        "n_betyr": _BIDRAG_N,
        "forbehold": ["Elevenes faktiske resultat, slik kilden oppgir det i rapporten om skolebidrag."] + _BIDRAG_FELLES,
    },
    "bidrag.forventet": {
        "navn": "Skolebidrag: forventet resultat", "maaleenhet": "poeng", "desimaler": 1, "lavBedre": None,
        "n_betyr": _BIDRAG_N,
        "forbehold": ["Resultatet som var ventet for elevene, slik Udir har beregnet det."] + _BIDRAG_FELLES,
    },
    "laerertetthet.g1": {
        "navn": "Lærertetthet (gruppestørrelse 1)", "maaleenhet": "elever per lærer", "desimaler": 2,
        "lavBedre": None, "n_betyr": None, "forbehold": _LT,
    },
    "laerertetthet.g2": {
        "navn": "Lærertetthet i ordinær undervisning (gruppestørrelse 2)", "maaleenhet": "elever per lærer",
        "desimaler": 2, "lavBedre": None, "n_betyr": None, "forbehold": _LT,
    },
    "laerere.i_alt": {
        "navn": "Lærere ved skolen", "maaleenhet": "lærere", "desimaler": 0, "lavBedre": None, "n_betyr": None,
        "forbehold": ["Antall lærere på alle trinn, slik kilden oppgir det i rapporten om lærere uten godkjent utdanning.",
                      _GSI, _SENTRALT],
    },
    "laerere.uten_godkjent": {
        "navn": "Lærere uten godkjent utdanning", "maaleenhet": "lærere", "desimaler": 0, "lavBedre": None,
        "n_betyr": "Antall lærere ved skolen", "tom_er_null": True,
        "forbehold": [_ANTALL_UTEN_RETNING.format(andel="laerere.uten_godkjent.andel"), _TOM_ER_NULL_SUM, _GSI, _SENTRALT],
    },
    "laerere.uten_godkjent.andel": {
        "navn": "Andel lærere uten godkjent utdanning", "maaleenhet": "prosent", "desimaler": 1, "lavBedre": True,
        "n_betyr": "Antall lærere ved skolen",
        "forbehold": [
            "Regnet ut av leseren: 100 × lærere uten godkjent utdanning / lærere ved skolen, avrundet til én desimal. "
            "Kilden oppgir bare antallene.", _ANDEL_TOM, _GSI],
    },
    "stp": {
        "navn": "Lærere i {fag} som oppfyller kravet til studiepoeng", "maaleenhet": "lærere", "desimaler": 0,
        "lavBedre": None, "n_betyr": _STP_N, "tom_er_null": True,
        "forbehold": [_STP_KRAV, _STP_UTEN_RETNING, _TOM_ER_NULL_DELER, _GSI, _SENTRALT],
    },
    "stp.andel": {
        "navn": "Andel lærere i {fag} som oppfyller kravet til studiepoeng", "maaleenhet": "prosent", "desimaler": 1,
        "lavBedre": False, "n_betyr": _STP_N,
        "forbehold": [
            "Regnet ut av leseren: 100 × lærere som oppfyller kravet / lærere som underviser i faget, avrundet til én "
            "desimal. Kilden oppgir bare antallene.", _STP_KRAV, _ANDEL_TOM, _GSI],
    },
    "stp.stp_0_29": {
        "navn": "Lærere i {fag} med 0–29 studiepoeng i faget", "maaleenhet": "lærere", "desimaler": 0,
        "lavBedre": None, "n_betyr": _STP_N, "tom_er_null": True,
        "forbehold": ["Disse lærerne oppfyller ikke kravet.", _STP_KRAV, _STP_UTEN_RETNING, _TOM_ER_NULL_DELER, _GSI,
                      _SENTRALT],
    },
    "stp.stp_30_59": {
        "navn": "Lærere i {fag} med 30–59 studiepoeng i faget", "maaleenhet": "lærere", "desimaler": 0,
        "lavBedre": None, "n_betyr": _STP_N, "tom_er_null": True,
        "forbehold": ["Finnes bare for 8.–10. trinn, der kravet er 60 studiepoeng. Disse lærerne oppfyller ikke kravet.",
                      _STP_UTEN_RETNING, _TOM_ER_NULL_DELER, _GSI, _SENTRALT],
    },
    "ito": {
        "navn": "Elever med individuelt tilrettelagt opplæring (ITO)", "maaleenhet": "elever", "desimaler": 0,
        "lavBedre": None, "n_betyr": "Antall elever ved skolen",
        "forbehold": [
            "Ordningen het spesialundervisning før 2024-25.",
            "Antallet er skjermet («*») for skoler med få elever med ITO. Da er st «skjermet», mens n står.",
            "Alle trinn samlet.", _GSI, _SENTRALT],
    },
    "ito.andel": {
        "navn": "Andel elever med individuelt tilrettelagt opplæring (ITO)", "maaleenhet": "prosent", "desimaler": 1,
        "lavBedre": None, "n_betyr": "Antall elever ved skolen",
        "forbehold": [
            "Regnet ut av leseren: 100 × elever med ITO / elever ved skolen, avrundet til én desimal. "
            "Kilden oppgir bare antallene.",
            "Skjermet når antallet elever med ITO er skjermet i kilden.",
            "Ordningen het spesialundervisning før 2024-25.", _GSI],
    },
    "fravaer.dager": {
        "navn": "Fravær på 10. trinn: median antall dager", "maaleenhet": "dager", "desimaler": 1, "lavBedre": True,
        "n_betyr": _FRAVAER_N, "forbehold": ["Medianen er eleven i midten når elevene ordnes etter fravær."] + _FRAVAER,
        "aar_forbehold": _FRAVAER_2122,
    },
    "fravaer.timer": {
        "navn": "Fravær på 10. trinn: median antall timer", "maaleenhet": "timer", "desimaler": 1, "lavBedre": True,
        "n_betyr": _FRAVAER_N, "forbehold": ["Medianen er eleven i midten når elevene ordnes etter fravær."] + _FRAVAER,
        "aar_forbehold": _FRAVAER_2122,
    },
    "fravaer.dager.snitt": {
        "navn": "Fravær på 10. trinn: gjennomsnittlig antall dager", "maaleenhet": "dager", "desimaler": 1,
        "lavBedre": True, "n_betyr": _FRAVAER_N, "forbehold": _FRAVAER, "aar_forbehold": _FRAVAER_2122,
    },
    "fravaer.timer.snitt": {
        "navn": "Fravær på 10. trinn: gjennomsnittlig antall timer", "maaleenhet": "timer", "desimaler": 1,
        "lavBedre": True, "n_betyr": _FRAVAER_N, "forbehold": _FRAVAER, "aar_forbehold": _FRAVAER_2122,
    },
    "elever": {
        "navn": "Elever ved skolen", "maaleenhet": "elever", "desimaler": 0, "lavBedre": None, "n_betyr": None,
        "forbehold": [
            "v er antallet elever. Variant «alle» er alle trinn samlet, «1» til «10» er trinnene.",
            "Kilden skriver aldri 0. Tom verdi (st «tom») betyr at enheten ikke har elever på trinnet det året. "
            "Tom verdi for et trinn når «alle» er et tall samme år, skal vises som 0. "
            "Summen av trinnene er lik «alle» for hver enhet.",
            _GSI, _SENTRALT],
    },
}
FAGNAVN = {"norsk": "norsk hovedmål"}
# Fagkoden for norsk gjelder skriftlig. For eksamen står «skriftlig» allerede i navnet på indikatoren.
FAGNAVN_STANDPUNKT = {"norsk": "norsk hovedmål skriftlig"}


# ---------------------------------------------------------------- tellinger fra rådatakontrollen

# Tellingene under (DEKNING og UTEN_ELEVER) er rådatakontrollens, ikke leserens. De gjelder
# én bestemt utgave av råfilene og er merket med fingeravtrykket til den utgaven. Kontrollene
# som bruker dem, kjøres bare når råfilene har samme fingeravtrykk. Etter en ny henting skal
# tellingene og fingeravtrykket byttes sammen med rådataene. Til det er gjort, står kontrollene
# som «ikke kjørt» i rapporten, og resten av lesingen går som før.
#   fingeravtrykk  sha256 over «<filnavn><tab><sha256 av det utpakkede innholdet><linjeskift>» for
#                  hver råfil i oppsettet, sortert på filnavn. sha256 av innholdet er det samme
#                  tallet som manifestet fører for filen. Se fingeravtrykk().
TELLINGER_GJELDER = {
    "dataversjon": "dataChanged 2026-12-18_115300, hentet 2026-12-25",
    "fingeravtrykk": "032461538b3648668e34e5311dc0009d9c892e4da2b22211479a71daca7418bf",
}

# Kontrollørens telling av dekningen (dekning.json): «skoler med rad / med tall / skjermet» per
# periode. «Med rad» er skoler med innhold i minst én kolonne for tallet det året.
#   (indikator, variant, eierform på filen, måte, indikatorene som teller som innhold, tall)
#   måte «st»: med tall og skjermet telles på st. «n»: på antallet. «over_null»: verdier over 0.
def _np_familie(fag):
    return (f"np.{fag}", f"np.{fag}.fritatt", f"np.{fag}.ikke_deltatt")


def _kar_familie(fag):
    return (f"kar.{fag}.standpunkt", f"kar.{fag}.eksamen")


_BIDRAG_FAM = ("bidrag", "bidrag.faktisk", "bidrag.forventet")
_FRAVAER_FAM = ("fravaer.dager", "fravaer.timer", "fravaer.dager.snitt", "fravaer.timer.snitt")
DEKNING = [
    ("gsp", "10", "alle", "st", ("gsp",),
     "2021-22:1103/881/222 2022-23:1100/919/181 2023-24:1104/902/202 2024-25:1088/897/191 2025-26:1109/933/176"),
    ("np.engelsk", "5", "alle", "st", _np_familie("engelsk"),
     "2022-23:2130/1374/675 2023-24:2113/1425/669 2024-25:2091/1419/653 2025-26:2068/1415/631 2026-27:2062/1410/629"),
    ("np.lesing", "5", "alle", "st", _np_familie("lesing"),
     "2022-23:2132/1384/687 2023-24:2114/1420/674 2024-25:2092/1423/648 2025-26:2069/1414/631 2026-27:2062/1407/626"),
    ("np.regning", "5", "alle", "st", _np_familie("regning"),
     "2022-23:2132/1372/676 2023-24:2116/1421/677 2024-25:2093/1428/646 2025-26:2071/1422/626 2026-27:2064/1405/633"),
    ("np.engelsk", "8", "alle", "st", _np_familie("engelsk"),
     "2022-23:1168/750/350 2023-24:1171/794/356 2024-25:1158/814/320 2025-26:1153/814/317 2026-27:1144/800/324"),
    ("np.lesing", "8", "alle", "st", _np_familie("lesing"),
     "2022-23:1169/759/343 2023-24:1170/799/348 2024-25:1159/802/332 2025-26:1153/801/330 2026-27:1143/796/323"),
    ("np.regning", "8", "alle", "st", _np_familie("regning"),
     "2022-23:1168/758/342 2023-24:1170/795/354 2024-25:1160/805/329 2025-26:1153/804/323 2026-27:1145/806/315"),
    ("np.lesing", "9", "alle", "st", _np_familie("lesing"),
     "2022-23:1173/786/321 2023-24:1164/807/341 2024-25:1164/799/344 2025-26:1154/805/325 2026-27:1146/795/323"),
    ("np.regning", "9", "alle", "st", _np_familie("regning"),
     "2022-23:1174/778/325 2023-24:1162/816/331 2024-25:1164/797/347 2025-26:1156/800/332 2026-27:1148/798/322"),
    ("bidrag", "1-4", "off", "st", _BIDRAG_FAM,
     "2014+2015:1544/1544/0 2015+2016:1542/1542/0 2016+2017:1528/1528/0 2017+2018:1528/1528/0 2018+2019:1519/1519/0 "
     "2019+2020:1512/1512/0 2020+2021:1505/1505/0 2021+2022:1458/1458/0 2022+2023:1449/1449/0 2023+2024:1476/1476/0 "
     "2024+2025:1459/1459/0"),
    ("bidrag", "5-7", "off", "st", _BIDRAG_FAM,
     "2014+2015:1570/1570/0 2015+2016:1558/1558/0 2016+2017:1542/1542/0 2017+2018:1548/1548/0 2018+2019:1529/1529/0 "
     "2019+2020:1522/1522/0 2020+2021:1530/1530/0 2021+2022:1481/1481/0 2022+2023:1477/1477/0 2023+2024:1502/1502/0 "
     "2024+2025:1484/1484/0"),
    ("bidrag", "1-4", "priv", "st", _BIDRAG_FAM,
     "2014+2015:46/46/0 2015+2016:46/46/0 2016+2017:50/50/0 2017+2018:56/56/0 2018+2019:54/54/0 2019+2020:0/0/0 "
     "2020+2021:0/0/0 2021+2022:0/0/0 2022+2023:0/0/0 2023+2024:0/0/0 2024+2025:0/0/0"),
    ("bidrag", "5-7", "priv", "st", _BIDRAG_FAM,
     "2014+2015:53/53/0 2015+2016:48/48/0 2016+2017:48/48/0 2017+2018:49/49/0 2018+2019:60/60/0 2019+2020:0/0/0 "
     "2020+2021:0/0/0 2021+2022:0/0/0 2022+2023:0/0/0 2023+2024:0/0/0 2024+2025:0/0/0"),
    ("bidrag", "8-10", "off", "st", _BIDRAG_FAM,
     "2014+2015:827/827/0 2015+2016:821/821/0 2016+2017:813/813/0 2017+2018:815/815/0 2018+2019:801/801/0 "
     "2023+2024:774/774/0 2024+2025:759/759/0"),
    ("bidrag", "8-10", "priv", "st", _BIDRAG_FAM,
     "2014+2015:39/39/0 2015+2016:38/38/0 2016+2017:39/39/0 2017+2018:40/40/0 2018+2019:45/45/0 2023+2024:0/0/0 "
     "2024+2025:0/0/0"),
    ("elever", "alle", "alle", "st", ("elever",),
     "2021-22:2761/2761/0 2022-23:2741/2741/0 2023-24:2712/2712/0 2024-25:2692/2692/0 2025-26:2663/2663/0 2026-27:2639/2639/0"),
    ("laerertetthet.g1", "alle", "alle", "over_null", ("laerertetthet.g1",),
     "2021-22:2780/2761/0 2022-23:2759/2741/0 2023-24:2732/2712/0 2024-25:2712/2692/0 2025-26:2683/2663/0 2026-27:2657/2639/0"),
    ("laerertetthet.g2", "alle", "alle", "over_null", ("laerertetthet.g2",),
     "2021-22:2782/2715/0 2022-23:2761/2695/0 2023-24:2734/2662/0 2024-25:2712/2645/0 2025-26:2684/2616/0 2026-27:2650/2594/0"),
    ("fravaer.dager", "10", "alle", "st", _FRAVAER_FAM,
     "2021-22:1122/898/224 2022-23:1112/935/177 2023-24:1109/919/190 2024-25:1104/920/184 2025-26:1098/927/171"),
    ("kar.engelsk.standpunkt", "10", "alle", "st", _kar_familie("engelsk"),
     "2021-22:1074/877/197 2022-23:1072/901/169 2023-24:1065/899/165 2024-25:1055/894/160 2025-26:1048/902/146"),
    ("kar.engelsk.eksamen", "10", "alle", "st", _kar_familie("engelsk"),
     "2021-22:0/0/0 2022-23:1072/664/83 2023-24:1065/634/90 2024-25:1055/641/78 2025-26:1048/666/74"),
    ("kar.matematikk.standpunkt", "10", "alle", "st", _kar_familie("matematikk"),
     "2021-22:1076/871/205 2022-23:1074/901/173 2023-24:1067/891/175 2024-25:1054/898/156 2025-26:1052/895/156"),
    ("kar.matematikk.eksamen", "10", "alle", "st", _kar_familie("matematikk"),
     "2021-22:0/0/0 2022-23:1074/613/82 2023-24:1067/622/76 2024-25:1054/645/60 2025-26:1052/615/68"),
    ("kar.norsk.standpunkt", "10", "alle", "st", _kar_familie("norsk"),
     "2021-22:1069/869/200 2022-23:1067/905/162 2023-24:1057/894/163 2024-25:1047/887/160 2025-26:1046/888/157"),
    ("kar.norsk.eksamen", "10", "alle", "st", _kar_familie("norsk"),
     "2021-22:0/0/0 2022-23:1067/619/61 2023-24:1057/632/53 2024-25:1047/593/61 2025-26:1046/612/56"),
    ("laerere.i_alt", "alle", "alle", "st", ("laerere.i_alt",),
     "2021-22:2780/2780/0 2022-23:2759/2759/0 2023-24:2732/2732/0 2024-25:2712/2712/0 2025-26:2683/2683/0 2026-27:2658/2658/0"),
    ("laerere.uten_godkjent", "alle", "alle", "st", ("laerere.uten_godkjent",),
     "2021-22:2780/1505/0 2022-23:2759/1571/0 2023-24:2732/1588/0 2024-25:2712/1545/0 2025-26:2683/1378/0 2026-27:2658/1259/0"),
    ("laerere.studiepoeng.norsk", "1-7", "alle", "n", ("laerere.studiepoeng.norsk",),
     "2021-22:2238/2238/0 2022-23:2220/2220/0 2023-24:2195/2195/0 2024-25:2175/2175/0 2025-26:2146/2146/0 2026-27:2132/2132/0"),
    ("laerere.studiepoeng.matematikk", "1-7", "alle", "n", ("laerere.studiepoeng.matematikk",),
     "2021-22:2222/2222/0 2022-23:2196/2196/0 2023-24:2167/2167/0 2024-25:2168/2168/0 2025-26:2142/2142/0 2026-27:2120/2120/0"),
    ("laerere.studiepoeng.engelsk", "1-7", "alle", "n", ("laerere.studiepoeng.engelsk",),
     "2021-22:2159/2159/0 2022-23:2138/2138/0 2023-24:2139/2139/0 2024-25:2130/2130/0 2025-26:2101/2101/0 2026-27:2093/2093/0"),
    ("laerere.studiepoeng.norsk", "8-10", "alle", "n", ("laerere.studiepoeng.norsk",),
     "2021-22:1239/1239/0 2022-23:1225/1225/0 2023-24:1218/1218/0 2024-25:1212/1212/0 2025-26:1222/1222/0 2026-27:1216/1216/0"),
    ("laerere.studiepoeng.matematikk", "8-10", "alle", "n", ("laerere.studiepoeng.matematikk",),
     "2021-22:1225/1225/0 2022-23:1218/1218/0 2023-24:1218/1218/0 2024-25:1214/1214/0 2025-26:1220/1220/0 2026-27:1214/1214/0"),
    ("laerere.studiepoeng.engelsk", "8-10", "alle", "n", ("laerere.studiepoeng.engelsk",),
     "2021-22:1199/1199/0 2022-23:1187/1187/0 2023-24:1189/1189/0 2024-25:1201/1201/0 2025-26:1199/1199/0 2026-27:1198/1198/0"),
    ("ito", "alle", "alle", "st", ("ito",),
     "2021-22:2761/1987/774 2022-23:2741/1989/752 2023-24:2712/1968/744 2024-25:2692/1965/727 2025-26:2663/1903/760"),
]

# Kontrollørens telling av enheter med resultattall uten elever på trinnet i elevtallfilen
# samme år (uten_trinn_i_gsi.json): (indikator, variant) -> antall per år.
UTEN_ELEVER = {
    ("gsp", "10"): {"2021-22": 4, "2022-23": 4, "2023-24": 4, "2024-25": 3, "2025-26": 4},
    ("fravaer.dager", "10"): {"2021-22": 4, "2022-23": 4, "2023-24": 1, "2024-25": 3, "2025-26": 3},
    ("kar.matematikk.standpunkt", "10"): {"2021-22": 5, "2022-23": 4, "2023-24": 3, "2024-25": 2, "2025-26": 1},
    ("np.regning", "5"): {"2022-23": 0, "2023-24": 0, "2024-25": 0, "2025-26": 0, "2026-27": 2},
    ("np.regning", "8"): {"2022-23": 1, "2023-24": 1, "2024-25": 0, "2025-26": 1, "2026-27": 3},
    ("np.regning", "9"): {"2022-23": 0, "2023-24": 1, "2024-25": 0, "2025-26": 0, "2026-27": 2},
}


# ---------------------------------------------------------------- oppsett og kolonner

def les_oppsett():
    with open(OPPSETT, encoding="utf-8") as f:
        oppsett = json.load(f)
    for post in oppsett["filer"]:
        if post["rapport"] not in REGLER:
            raise OppsettFeil(f"{post['navn']}: leseren har ingen regel for rapporten {post['rapport']}")
    return oppsett


def omraader(oppsett):
    """Område -> filpostene i oppsettet, i oppsettets rekkefølge."""
    ut = {}
    for post in oppsett["filer"]:
        ut.setdefault(REGLER[post["rapport"]]["omraade"], []).append(post)
    return ut


def _oversett(gruppe, verdi, fil):
    try:
        return OVERSETT[gruppe][verdi]
    except KeyError:
        raise OppsettFeil(f"{fil}: ukjent verdi {verdi!r} for {gruppe} i et kolonnenavn. "
                          f"Legg den til i OVERSETT i leseren.") from None


def kolonner_i_fil(post, tabell):
    """Knytter hver verdikolonne til ett mønster i oppsettet.

    Gir {tall: [(Kolonne, grupper)]}, der grupper er gruppene i mønsteret oversatt til
    mellomformatets ord, pluss «aar» og «utvalg» (eierformen i kolonnenavnet). Stopper når en
    kolonne ikke treffer nøyaktig ett mønster, når antallet per år ikke er som oppsettet
    sier, og når et år i oppsettet mangler.
    """
    fil = tabell.navn
    aar_i_oppsettet = set(post["aar"].values())
    per_kolonne = {}
    funn = {}
    for monster in post["kolonner"]:
        tall = monster["tall"]
        if tall in funn:
            raise OppsettFeil(f"{fil}: tallet {tall} står to ganger i oppsettet")
        funn[tall] = []
        for kolonne, treff in tabell.finn(monster["monster"]):
            per_kolonne.setdefault(kolonne.navn, []).append(tall)
            grupper = {}
            for gruppe, verdi in treff.groupdict().items():
                grupper[gruppe] = verdi if gruppe == "aar" else _oversett(gruppe, verdi, fil)
            if grupper.get("aar") not in aar_i_oppsettet:
                raise OppsettFeil(f"{fil}: kolonnen «{kolonne.navn}» har perioden {grupper.get('aar')!r}, "
                                  f"som ikke står i oppsettet")
            eier = {EIERFORM[d] for d in kolonne.deler if d in EIERFORM}
            if len(eier) != 1:
                raise OppsettFeil(f"{fil}: kolonnen «{kolonne.navn}» har ikke nøyaktig én eierform i navnet")
            grupper["utvalg"] = eier.pop()
            funn[tall].append((kolonne, grupper))
    for kolonne in tabell.verdikolonner:
        treff = per_kolonne.get(kolonne.navn, [])
        if not treff:
            raise OppsettFeil(f"{fil}: kolonnen «{kolonne.navn}» treffer ikke noe mønster i oppsettet. "
                              f"Ingen kolonne skal forsvinne stille.")
        if len(treff) > 1:
            raise OppsettFeil(f"{fil}: kolonnen «{kolonne.navn}» treffer flere mønstre i oppsettet: {', '.join(treff)}")
    tillatt = {(t["tall"], t["aar"]): t["per_aar"] for t in post.get("tillatt_mangler", [])}
    for monster in post["kolonner"]:
        tall = monster["tall"]
        antall = Counter(g["aar"] for _, g in funn[tall])
        for aar in sorted(aar_i_oppsettet):
            ventet = tillatt.get((tall, aar), monster["per_aar"])
            if antall.get(aar, 0) != ventet:
                raise OppsettFeil(f"{fil}: tallet {tall} har {antall.get(aar, 0)} kolonner for {aar}, "
                                  f"oppsettet sier {ventet}")
    return funn


def _par(grupper):
    """Det to kolonner må ha felles for å høre sammen (verdi og antall for samme år og gruppe)."""
    return tuple(sorted((k, v) for k, v in grupper.items() if k not in IKKE_I_PAR))


def lag_planer(post, regel, tabell, funn):
    """Én plan per linje hver rad skal få: hvilke kolonner som gir verdi, antall og grenser.

    Stopper når et tall i oppsettet mangler regel, når en kolonne mangler makkeren sin, og når
    en verdikolonne ikke blir brukt.
    """
    fil = tabell.navn
    utelatt = regel.get("utelatt", {})
    roller = ("v", "n", "lav", "hoy", "pm", "teller", "nevner")
    nevnt = {m[r] for m in regel["maal"] for r in roller if m.get(r)}
    for tall in funn:
        if tall not in nevnt and tall not in utelatt:
            raise OppsettFeil(f"{fil}: oppsettet har tallet {tall}, men leseren har ingen regel for det "
                              f"og det står ikke som utelatt. Ingen kolonne skal forsvinne stille.")
    for tall in sorted(nevnt | set(utelatt)):
        if tall not in funn:
            raise OppsettFeil(f"{fil}: leseren venter tallet {tall}, men oppsettet for filen har det ikke")
    indeks = {tall: {} for tall in funn}
    for tall, kolonner in funn.items():
        for kolonne, grupper in kolonner:
            indeks[tall].setdefault(_par(grupper), []).append(kolonne)

    def makker(tall, grupper, hoved):
        if tall is None:
            return None
        treff = indeks[tall].get(_par(grupper), [])
        if len(treff) != 1:
            raise OppsettFeil(f"{fil}: kolonnen «{hoved.navn}» skal ha én kolonne for {tall} med samme år og "
                              f"gruppe, fant {len(treff)}")
        return treff[0]

    planer, brukt = [], set()
    for m in regel["maal"]:
        hovedtall = m.get("v") or m["teller"]
        for kolonne, grupper in funn[hovedtall]:
            plan = {"maal": m, "grupper": grupper, "aar": grupper["aar"], "utvalg": grupper["utvalg"], "hoved": kolonne}
            for rolle in ("n", "lav", "hoy", "pm", "nevner"):
                plan[rolle] = makker(m.get(rolle), grupper, kolonne)
            planer.append(plan)
            brukt.update(k.navn for k in [kolonne] + [plan[r] for r in ("n", "lav", "hoy", "pm", "nevner")] if k is not None)
    for tall in utelatt:
        brukt.update(k.navn for k, _ in funn[tall])
    ubrukt = [k.navn for k in tabell.verdikolonner if k.navn not in brukt]
    if ubrukt:
        raise OppsettFeil(f"{fil}: {len(ubrukt)} verdikolonner blir ikke brukt, f.eks. «{ubrukt[0]}». "
                          f"Ingen kolonne skal forsvinne stille.")
    return planer


# ---------------------------------------------------------------- linjer

_SKJERMET_CELLE = udircsv.Celle(udircsv.SKJERMET, None, "*")
_TIDEL = Decimal("0.1")


def regn_andel(teller, nevner, tom_teller_er_null):
    """Andel i prosent med én desimal fra to celler. Gir (verdi, hva som skjedde).

    Verdien er et tall, en skjermet celle eller None (tom). Avrundingen er vanlig (0,05 opp)
    og regnes med desimaltall.
    """
    if nevner.status == udircsv.SKJERMET:
        return _SKJERMET_CELLE, "skjermet nevner"
    if nevner.status != udircsv.TALL:
        return None, ("teller uten nevner" if teller.status != udircsv.TOM else "tom")
    if nevner.verdi == 0:
        return None, "nevner 0"
    if teller.status == udircsv.SKJERMET:
        return _SKJERMET_CELLE, "skjermet teller"
    if teller.status == udircsv.TALL:
        if teller.verdi > nevner.verdi:
            raise OppsettFeil(f"telleren ({teller.raa}) er større enn nevneren ({nevner.raa})")
        tall, hva = teller.verdi, "regnet"
    elif tom_teller_er_null:
        tall, hva = 0, "tom teller regnet som 0"
    else:
        return None, "tom teller"
    andel = (Decimal(100) * Decimal(str(tall)) / Decimal(str(nevner.verdi))).quantize(_TIDEL, rounding=ROUND_HALF_UP)
    return float(andel), hva


def _gruppenavn_i_filen(data, kodekolonne, navnekolonne, fil):
    """Kildens navn på gruppene i en fil: {kode: {navn}}, lest fra de to nøkkelkolonnene.

    udircsv gir bare koden videre. Navnet trengs fordi det står i katalogen som grunnlag.
    data er det utpakkede innholdet, som udircsv alt har godkjent formatet på.
    """
    linjer = data.decode("utf-16-le").split("\n")
    hode = linjer[1].split("\t")
    if kodekolonne not in hode or navnekolonne not in hode:
        raise OppsettFeil(f"{fil}: leseren venter kolonnene {kodekolonne} og {navnekolonne}, filen har ikke begge")
    i_kode, i_navn = hode.index(kodekolonne), hode.index(navnekolonne)
    navn = {}
    for linje in linjer[2:]:
        if linje:
            felt = linje.split("\t")
            navn.setdefault(felt[i_kode], set()).add(felt[i_navn].strip())
    return navn


def _radgrupper(regel, tabell, data):
    """Gir en funksjon rad -> ekstra grupper fra raden (faget i karakterfilen).

    Stopper når filen kaller en gruppe noe annet enn regelen sier (gruppenavn), for navnet
    står i katalogen som en del av grunnlaget for tallet.
    """
    radgruppe = regel.get("radgruppe")
    if radgruppe is None:
        if tabell.gruppekolonner:
            raise OppsettFeil(f"{tabell.navn}: filen deler radene på {', '.join(tabell.gruppekolonner)}, "
                              f"men leseren har ingen regel for det")
        return lambda rad: {}
    kolonne, verdier = radgruppe
    if tuple(tabell.gruppekolonner) != (kolonne,):
        raise OppsettFeil(f"{tabell.navn}: ventet gruppekolonnen {kolonne}, filen har {tabell.gruppekolonner!r}")
    navnekolonne, kildenavn = regel["gruppenavn"]
    i_filen = _gruppenavn_i_filen(data, kolonne, navnekolonne, tabell.navn)
    ferdig = {}
    for kode, fag in verdier.items():
        if kode not in kildenavn:
            raise OppsettFeil(f"{tabell.navn}: regelen mangler kildens navn (gruppenavn) for {kolonne} {kode}")
        if kode in i_filen and i_filen[kode] != {kildenavn[kode]}:
            raise OppsettFeil(f"{tabell.navn}: filen kaller {kolonne} {kode} {sorted(i_filen[kode])!r} i kolonnen "
                              f"{navnekolonne}, leseren venter {kildenavn[kode]!r}. Se over navnet i katalogen.")
        ferdig[kode] = {"fag": fag, "fagkode": kode, "fagnavn_kilde": kildenavn[kode]}

    def for_rad(rad):
        kode = rad.gruppe.get(kolonne)
        if kode not in ferdig:
            raise OppsettFeil(f"{tabell.navn}: ukjent {kolonne} {kode!r} på raden for {rad.enhet}")
        return ferdig[kode]

    return for_rad


def les_fil(post, samling):
    """Leser én råfil og gir linjene. Linjer for avviste rader legges i samling["avvist"]."""
    regel = REGLER[post["rapport"]]
    sti = RAAMAPPE / f"{post['navn']}.gz"
    if not sti.exists():
        raise OppsettFeil(f"{post['navn']}: filen står i oppsettet, men finnes ikke i {RAAMAPPE}")
    tabell = udircsv.les_tabell(sti)
    fil = tabell.navn
    with gzip.open(sti, "rb") as f:
        data = f.read()      # samme innhold en gang til: til fingeravtrykket og til kildens fagnavn
    funn = kolonner_i_fil(post, tabell)
    planer = lag_planer(post, regel, tabell, funn)
    radgrupper = _radgrupper(regel, tabell, data)
    rapport = f"{post['rapportnavn']} (Udir, Statistikkbanken, rapport {post['rapport']})"
    eierformer = sorted({p["utvalg"] for p in planer})
    if len(eierformer) != 1:
        raise OppsettFeil(f"{fil}: kolonnene har flere eierformer ({', '.join(eierformer)}). Leseren venter én per fil.")
    samling["eier"][fil] = eierformer[0]

    statistikk = tabell.statistikk()
    samling["filer"].append({
        "fil": fil, "rapport": post["rapport"], "rader": statistikk["rader"],
        "sammenslaatte": statistikk["sammenslaatte_rader"], "enheter": statistikk["enheter"],
        "avviste_enheter": statistikk["avviste_enheter"], "verdikolonner": len(tabell.verdikolonner),
        "bruddkolonner": len(tabell.bruddkolonner), "sha256": hashlib.sha256(data).hexdigest(),
        "utelatt": [(tall, len(funn[tall]), grunn) for tall, grunn in sorted(regel.get("utelatt", {}).items())],
    })
    del data
    for rad in tabell.rader:
        if rad.type == udircsv.SKOLE and rad.navn:
            samling["navn"].setdefault(rad.enhet, rad.navn)

    aggregat = (udircsv.KOMMUNE, udircsv.FYLKE, udircsv.LAND)
    navn_for = {}        # (plan nr., fagkode) -> (ind, variant, katalognøkkel, malverdier)
    plan_brudd = {}      # plan nr. -> bruddkolonner
    for nr, plan in enumerate(planer):
        kolonner = [plan[r] for r in ("hoved", "n", "lav", "hoy", "pm", "nevner") if plan[r] is not None]
        plan_brudd[nr] = [b for b in (tabell.brudd_for(k) for k in kolonner) if b is not None]

    katalog = samling["katalog"]
    andeler = samling["andeler"]
    for rad in tabell.rader + tabell.avvist:
        ekstra = radgrupper(rad)
        avvist = rad.grunn is not None
        for nr, plan in enumerate(planer):
            m = plan["maal"]
            n_kl = (nr, ekstra.get("fagkode"))
            if n_kl not in navn_for:
                verdier = dict(plan["grupper"], **ekstra)
                verdier["fagnavn"] = FAGNAVN.get(verdier.get("fag"), verdier.get("fag"))
                verdier["fagnavn_standpunkt"] = FAGNAVN_STANDPUNKT.get(verdier.get("fag"), verdier["fagnavn"])
                navn_for[n_kl] = (m["ind"].format(**verdier), m["variant"].format(**verdier), m["kat"].format(**verdier), verdier)
            ind, variant, kat, verdier = navn_for[n_kl]
            utvalg = plan["utvalg"] if rad.type in aggregat else "alle"
            hoved = rad[plan["hoved"]]
            lav = hoy = None
            if "teller" in m:
                if avvist:
                    continue    # andeler regnes ikke for rader som ikke er en enhet
                try:
                    verdi, hva = regn_andel(hoved, rad[plan["nevner"]], m.get("tom_teller_er_null", False))
                except OppsettFeil as feil:
                    raise OppsettFeil(f"{fil}, {rad.enhet}, {ind} {variant} {plan['aar']}: {feil}") from None
                andeler[(ind, hva)] += 1
                antall = rad[plan["nevner"]]
            else:
                verdi = hoved
                antall = rad[plan["n"]] if plan["n"] is not None else None
                if plan["lav"] is not None:
                    lav, hoy = rad[plan["lav"]], rad[plan["hoy"]]
                elif plan["pm"] is not None:
                    pm = rad[plan["pm"]]
                    if hoved.status == udircsv.TALL and pm.status == udircsv.TALL:
                        lav = float(Decimal(str(hoved.verdi)) - Decimal(str(pm.verdi)))
                        hoy = float(Decimal(str(hoved.verdi)) + Decimal(str(pm.verdi)))
            linje = mellom.lag_linje(rad.enhet, ind, variant, plan["aar"], fil, verdi, n=antall, lav=lav, hoy=hoy,
                                     utvalg=utvalg, grunn=rad.grunn, navn=rad.navn if avvist else None)
            if "gyldig" in m and hoved.status == udircsv.TALL and not (m["gyldig"][0] <= hoved.verdi <= m["gyldig"][1]):
                linje = mellom.gjor_ugyldig(linje, hoved.raa)
                samling["ugyldige"].append((ind, variant, plan["aar"], rad.enhet, rad.type, rad.navn, hoved.raa, hoved.verdi))
            if avvist:
                samling["avvist"].append(linje)
                continue
            post_k = katalog.get(ind)
            if post_k is None:
                post_k = katalog[ind] = {"kat": kat, "verdier": verdier, "rapporter": [], "filer": set(),
                                         "varianter": set(), "aar": set(), "utvalg": set(), "hovedtall": set(),
                                         "generelle_brudd": {}, "mangler": []}
            elif post_k["kat"] != kat:
                raise OppsettFeil(f"{fil}: indikatoren {ind} har to ulike katalognøkler: {post_k['kat']} og {kat}")
            if rapport not in post_k["rapporter"]:
                post_k["rapporter"].append(rapport)
            post_k["filer"].add(fil)
            post_k["hovedtall"].add(m.get("v") or m["teller"])
            post_k["varianter"].add(variant)
            post_k["aar"].add(plan["aar"])
            post_k["utvalg"].add(utvalg)
            yield linje

    # Bruddtekster. En tekst som står på landsraden, gjelder alle og går til katalogen.
    # Resten gjelder én enhet og listes i rapporten.
    behandlet = set()
    for nr, plan in enumerate(planer):
        for brudd in plan_brudd[nr]:
            generelle = {rad[brudd].verdi for rad in tabell.rader if rad.type == udircsv.LAND and rad[brudd].status == udircsv.TEKST}
            for rad in tabell.rader + tabell.avvist:
                celle = rad[brudd]
                if celle.status != udircsv.TEKST:
                    continue
                if celle.verdi in generelle:
                    if rad.type == udircsv.LAND:
                        ind = navn_for[(nr, radgrupper(rad).get("fagkode"))][0]
                        katalog[ind]["generelle_brudd"].setdefault(plan["aar"], [])
                        if celle.verdi not in katalog[ind]["generelle_brudd"][plan["aar"]]:
                            katalog[ind]["generelle_brudd"][plan["aar"]].append(celle.verdi)
                else:
                    samling["brudd"].add((fil, plan["aar"], rad.enhet, rad.navn, celle.verdi))
            behandlet.add(brudd.navn)
    ubehandlet = [b.navn for b in tabell.bruddkolonner if b.navn not in behandlet]
    if ubehandlet:
        raise OppsettFeil(f"{fil}: {len(ubehandlet)} bruddkolonner hører ikke til en kolonne som er brukt, "
                          f"f.eks. «{ubehandlet[0]}»")

    # Tall som oppsettet lar mangle et år: grunnen skal stå i katalogen.
    for t in post.get("tillatt_mangler", []):
        for ind, post_k in katalog.items():
            if fil in post_k["filer"] and t["tall"] in post_k["hovedtall"] and t["aar"] not in post_k["aar"]:
                tekst = f"{t['aar']} finnes ikke i kilden. {t['grunn']}"
                if tekst not in post_k["mangler"]:
                    post_k["mangler"].append(tekst)

    kontroll = KONTROLLER_PER_RAPPORT.get(post["rapport"])
    if kontroll is not None:
        samling["kontroller"].append(kontroll(tabell, funn))


def kontroll_studiepoeng(tabell, funn):
    """Delene (oppfyller og oppfyller ikke) skal være lik totalen når tom regnes som 0."""
    per_sett = {}
    for tall in ("oppfyller_krav", "oppfyller_ikke_krav", "underviser_i_faget"):
        for kolonne, grupper in funn[tall]:
            sett = per_sett.setdefault(_par(grupper), {"deler": [], "total": None})
            if tall == "underviser_i_faget":
                sett["total"] = kolonne
            else:
                sett["deler"].append(kolonne)
    sett_i_alt = avvik = med_total = 0
    for sett in per_sett.values():
        for rad in tabell.rader + tabell.avvist:
            sett_i_alt += 1
            total = rad[sett["total"]]
            deler = [rad[k] for k in sett["deler"]]
            if any(c.status == udircsv.SKJERMET for c in deler + [total]):
                avvik += 1
                continue
            sum_deler = sum(c.verdi for c in deler if c.status == udircsv.TALL)
            if total.status == udircsv.TALL:
                med_total += 1
            if sum_deler != (total.verdi if total.status == udircsv.TALL else 0):
                avvik += 1
    return ("Studiepoeng: oppfyller og oppfyller ikke er lik totalen", "ok" if avvik == 0 else "AVVIK",
            f"{_tusen(sett_i_alt)} sett av rad, år, trinn og fag, {_tusen(med_total)} med total; {avvik} avvik. Tom er regnet som 0.")


def kontroll_elevtall(tabell, funn):
    """Summen av trinnene skal være lik «alle trinn» for hver rad og hvert år."""
    i_alt = {g["aar"]: k for k, g in funn["elever_i_alt"]}
    trinn = {}
    for kolonne, grupper in funn["elever_trinn"]:
        trinn.setdefault(grupper["aar"], []).append(kolonne)
    sett = avvik = nuller = 0
    for aar, kolonne in sorted(i_alt.items()):
        for rad in tabell.rader + tabell.avvist:
            sett += 1
            celler = [rad[k] for k in trinn[aar]]
            total = rad[kolonne]
            nuller += sum(1 for c in celler + [total] if c.status == udircsv.TALL and c.verdi == 0)
            if sum(c.verdi for c in celler if c.status == udircsv.TALL) != (total.verdi if total.status == udircsv.TALL else 0):
                avvik += 1
    return ("Elevtall: summen av trinnene er lik alle trinn", "ok" if avvik == 0 else "AVVIK",
            f"{_tusen(sett)} sett av rad og år; {avvik} avvik. Celler med 0 i kilden: {nuller}.")


KONTROLLER_PER_RAPPORT = {
    "GSK_GSI_L_GkjUtd_NME": kontroll_studiepoeng,
    "GSK_GSI_Elev_Skol": kontroll_elevtall,
}


def les_omraade(omraade, rot):
    """Leser alle filene i ett område og skriver mellomfilen under rot (kladdemappen)."""
    poster = omraader(les_oppsett())[omraade]
    samling = {"avvist": [], "katalog": {}, "ugyldige": [], "brudd": set(), "filer": [], "navn": {},
               "eier": {}, "kontroller": [], "andeler": Counter()}
    antall = Counter()

    def alle():
        for post in poster:
            for linje in les_fil(post, samling):
                antall["tall"] += 1
                yield linje

    navn = f"{NAVN}_{omraade}"
    mellom.skriv_tall(navn, alle(), rot=rot)
    if samling["avvist"]:
        mellom.skriv_avvist(navn, samling["avvist"], rot=rot)
    return {
        "omraade": omraade, "linjer": antall["tall"], "avviste": len(samling["avvist"]),
        "katalog": {ind: dict(p, filer=sorted(p["filer"]), varianter=sorted(p["varianter"]), aar=sorted(p["aar"]),
                              utvalg=sorted(p["utvalg"]), hovedtall=sorted(p["hovedtall"]))
                    for ind, p in samling["katalog"].items()},
        "ugyldige": samling["ugyldige"], "brudd": sorted(samling["brudd"]), "filer": samling["filer"],
        "navn": samling["navn"], "eier": samling["eier"], "kontroller": samling["kontroller"],
        "andeler": dict(samling["andeler"]),
    }


# Feilene leseren stopper på. Alt annet er en feil i koden og gir vanlig feilutskrift.
STOPPFEIL = (OppsettFeil, udircsv.UdirCsvFeil, mellom.MellomFeil)


def les_omraade_i_prosess(oppdrag):
    """Kjører les_omraade() for (område, rot). Gir ("ok", resultat) eller ("stopp", område, tekst).

    En stopp sendes tilbake som ferdig tekst med klassenavnet foran, ikke som et unntak. Da
    kommer meldingen fram fra arbeidsprosessen også når unntaket ikke lar seg sende mellom
    prosesser. (udircsv.Konflikt gjorde ikke det før: kjøringen endte med «BrokenProcessPool»,
    og enhet, kolonne og verdier gikk tapt.)
    """
    omraade, rot = oppdrag
    try:
        return ("ok", les_omraade(omraade, rot))
    except STOPPFEIL as stopp:
        return ("stopp", omraade, f"{type(stopp).__name__}: {stopp}")


def fingeravtrykk(sha_per_fil):
    """Fingeravtrykket til råfilene, se TELLINGER_GJELDER. sha_per_fil er {filnavn: sha256 av innholdet}."""
    samlet = hashlib.sha256()
    for navn in sorted(sha_per_fil):
        samlet.update(f"{navn}\t{sha_per_fil[navn]}\n".encode("utf-8"))
    return samlet.hexdigest()


# ---------------------------------------------------------------- etter skrivingen

def _tusen(tall):
    return f"{tall:,}".replace(",", " ")


def _komma(tall):
    return str(tall).replace(".", ",")


def _variantnokkel(variant):
    """Sorterer «alle» først og så trinnene i tallrekkefølge."""
    tall = [int(t) for t in re.findall(r"\d+", variant)]
    return (0 if variant == "alle" else 1, tall, variant)


def _er_resultat(ind):
    """Indikatorene der varianten er trinnet resultatet gjelder."""
    return ind in ("gsp", "fravaer.dager") or ind.startswith("kar.") or (ind.startswith("np.") and ind.count(".") == 1)


# Intervallene rapporten teller lærertettheten i. Skillene er faste og følger ikke LT_GYLDIG:
# om en verdi er beholdt eller forkastet, leses av linjen, ikke av intervallet.
LT_INTERVALLER = ("under 0", "0,00", "over 0 til under 1", "1 til under 2", "2 til under 30", "30 til under 35",
                  "35 til 40", "over 40 til 45", "over 45 til 50", "over 50 til 60", "over 60 til 100", "over 100")


def _lt_intervall(v):
    if v < 0:
        return "under 0"
    if v == 0:
        return "0,00"
    for grense, navn in ((1, "over 0 til under 1"), (2, "1 til under 2"), (30, "2 til under 30"), (35, "30 til under 35")):
        if v < grense:
            return navn
    for grense, navn in ((40, "35 til 40"), (45, "over 40 til 45"), (50, "over 45 til 50"), (60, "over 50 til 60"),
                         (100, "over 60 til 100")):
        if v <= grense:
            return navn
    return "over 100"


def gjennomlop(stier, eier, funn, tom_er_null):
    """Gir alle linjene i mellomfilene og samler det kryssjekkene og rapporten trenger underveis.

    tom_er_null er indikatorene der tom verdi med n som tall betyr 0.
    """
    dekningsind = {ind for rad in DEKNING for ind in rad[4]}
    for sti in stier:
        for linje in mellom.les_tall(sti, valider=False):
            yield linje
            enhet, ind, variant, aar, st = linje["enhet"], linje["ind"], linje["variant"], linje["aar"], linje["st"]
            skole = mellom.er_orgnr(enhet)
            if enhet == "I":
                funn["land"][(ind, variant, aar, linje["utvalg"])] = linje
            if ind in tom_er_null and st == "tom" and linje["n"] is not None:
                funn["tom_null"][(ind, "skoler" if skole else "andre")] += 1
            if ind.startswith("laerertetthet.") and st in ("tall", "ugyldig"):
                v = linje["v"] if st == "tall" else udircsv.tolk_celle(linje["raa"]).verdi
                funn["lt"][(_lt_intervall(v), "beholdt" if st == "tall" else "forkastet", "skoler" if skole else "andre")] += 1
                if st == "tall":
                    funn["lt_ytterst"]["hoyeste_beholdt"] = max(v, funn["lt_ytterst"].get("hoyeste_beholdt", v))
                elif v > 0:
                    side = "laveste_forkastet_over" if v > LT_GYLDIG[1] else "hoyeste_forkastet_under"
                    velg = min if v > LT_GYLDIG[1] else max
                    funn["lt_ytterst"][side] = velg(v, funn["lt_ytterst"].get(side, v))
            if not skole:
                continue
            if ind == "elever":
                funn["elevrad"].add(enhet)
                if st == "tall":
                    funn["elever"][(enhet, variant, aar)] = linje["v"]
            elif ind == "ito":
                funn["ito_n"][(enhet, aar)] = linje["n"]
            if _er_resultat(ind) and st in ("tall", "skjermet"):
                funn["resultat"].append((ind, variant, aar, enhet, st, linje["v"], linje["n"]))
            if ind in dekningsind:
                k = (ind, variant, aar, eier[linje["fil"]])
                t = funn["dekning"].setdefault(k, Counter())
                t["linjer"] += 1
                t[st] += 1
                if linje["n"] is not None:
                    t["n"] += 1
                if linje["nst"] == "skjermet":
                    t["nst"] += 1
                if st != "tom" or linje["n"] is not None or linje["nst"] is not None:
                    funn["innhold"].setdefault(k, set()).add(enhet)


def sjekk_dekning(funn, ugyldige):
    """Sammenligner dekningen med rådatakontrollens telling. Gir (antall kontrollert, avvik)."""
    over_null = Counter()
    for ind, variant, aar, enhet, type_, _navn, _raa, verdi in ugyldige:
        if type_ == udircsv.SKOLE and verdi > 0:
            over_null[(ind, variant, aar)] += 1
    kontrollert, avvik = 0, []
    for ind, variant, eier, maate, familie, tekst in DEKNING:
        for del_ in tekst.split():
            aar, tall = del_.split(":")
            ventet = tuple(int(x) for x in tall.split("/"))
            t = funn["dekning"].get((ind, variant, aar, eier), Counter())
            innhold = set()
            for f in familie:
                innhold |= funn["innhold"].get((f, variant, aar, eier), set())
            if maate == "st":
                sett = (len(innhold) if t["linjer"] else 0, t["tall"], t["skjermet"])
            elif maate == "n":
                sett = (t["n"], t["n"], t["nst"])
            else:
                sett = (t["tall"] + t["ugyldig"], t["tall"] + over_null[(ind, variant, aar)], t["skjermet"])
            kontrollert += 1
            if sett != ventet:
                avvik.append(f"{ind} {variant} {aar} ({eier}): leseren har {'/'.join(map(str, sett))}, "
                             f"rådatakontrollen {'/'.join(map(str, ventet))}")
    return kontrollert, avvik


def uten_elever(funn):
    """Resultattall for enheter uten elever på trinnet i elevtallfilen samme år."""
    treff = []
    for ind, variant, aar, enhet, st, v, n in funn["resultat"]:
        if (enhet, variant, aar) not in funn["elever"]:
            treff.append((ind, variant, aar, enhet, st, v, n))
    return sorted(treff)


def np_frafall(land):
    """Tekst til katalogen om frafallet på nasjonale prøver 2022-23, regnet fra landslinjene."""
    tekster = {}
    for fag in OVERSETT["prove"].values():
        ind = f"np.{fag}.ikke_deltatt"
        per_trinn = {}
        for (i, variant, aar, utvalg), linje in land.items():
            if i == ind and utvalg == "alle" and linje["st"] == "tall":
                per_trinn.setdefault(variant, {})[aar] = linje["v"]
        if not per_trinn:
            continue
        deler, senere = [], []
        for variant in sorted(per_trinn, key=_variantnokkel):
            aarene = per_trinn[variant]
            if "2022-23" not in aarene:
                raise OppsettFeil(f"{ind} {variant}: landet har ikke tall for 2022-23, så forbeholdet om frafall kan ikke skrives")
            etter = [v for aar, v in aarene.items() if aar > "2022-23"]
            if not etter or aarene["2022-23"] <= max(etter):
                raise OppsettFeil(f"{ind} {variant}: frafallet i 2022-23 er ikke høyere enn senere år. Se over forbeholdet.")
            deler.append(f"{_komma(aarene['2022-23'])} prosent på {variant}. trinn")
            senere += etter
        tekster[fag] = (f"Høyt frafall. I hele landet deltok ikke {_ramse(deler)}. Årene etter var andelen "
                        f"{_komma(min(senere))}–{_komma(max(senere))} prosent. Se antallet (n) for enheten.")
    return tekster


def _ramse(deler):
    return deler[0] if len(deler) == 1 else ", ".join(deler[:-1]) + " og " + deler[-1]


def _norsk_dato(iso):
    """«2026-12-25» -> «25.12.2026». Annen tekst gis tilbake uendret."""
    treff = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", iso or "")
    return f"{treff[3]}.{treff[2]}.{treff[1]}" if treff else (iso or "ukjent dato")


def lag_katalog(samlet, funn, eier, hentet):
    """Katalogpostene: malene i KATALOG fylt ut, pluss det som følger av dataene.

    hentet er datoen råfilene ble hentet, slik oppsettet fører den.
    """
    frafall = np_frafall(funn["land"])
    aar_i_gsi = samlet["elever"]["aar"] if "elever" in samlet else []
    poster = []
    for ind in sorted(samlet):
        p = samlet[ind]
        mal = KATALOG.get(p["kat"])
        if mal is None:
            raise OppsettFeil(f"indikatoren {ind} har katalognøkkelen {p['kat']}, som ikke står i KATALOG")
        if mal["maaleenhet"] in ANTALLSENHETER and mal["lavBedre"] is not None:
            raise OppsettFeil(f"indikatoren {ind} er et antall ({mal['maaleenhet']}) og kan ikke ha en retning. Antall følger "
                              f"størrelsen på skolen. Sett lavBedre til None i KATALOG, og gi retningen til andelen.")
        aar = sorted(p["aar"])
        forbehold = [t.format(**p["verdier"]) for t in mal["forbehold"]] + p["mangler"]
        aar_forbehold = {}

        def legg_til(periode, tekst):
            if periode not in aar:
                raise OppsettFeil(f"{ind}: forbeholdet for {periode} gjelder en periode indikatoren ikke har")
            aar_forbehold[periode] = (aar_forbehold[periode] + " " + tekst) if periode in aar_forbehold else tekst

        for periode, tekst in mal.get("aar_forbehold", {}).items():
            legg_til(periode, tekst)
        if ind.startswith("np."):
            legg_til("2022-23", frafall[ind.split(".")[1]])
        for periode, tekster in sorted(p["generelle_brudd"].items()):
            for tekst in tekster:
                legg_til(periode, f"Brudd i tidsserien mot årene før. Udir skriver: «{tekst}»")
        # ITO kommer fra GSI, men kan ligge et år etter elevtallet.
        if p["kat"] in ("ito", "ito.andel"):
            senere = [a for a in aar_i_gsi if a > max(aar)]
            if senere:
                forbehold.append(f"Siste skoleår er {max(aar)}. Tall for {_ramse(senere)} var ikke publisert da dataene ble "
                                 f"hentet ({_norsk_dato(hentet)}), mens elevtallet (indikatoren elever) har {_ramse(senere)}.")
        # Varianter som mangler perioder andre varianter har.
        for variant in sorted(p["varianter"], key=_variantnokkel):
            har = {a for (i, v, a) in funn["perioder"] if i == ind and v == variant}
            mangler = [a for a in aar if a not in har]
            if mangler:
                forbehold.append(f"Variant {variant} mangler {_ramse(mangler)}. Kilden har ingen kolonner for dem.")
                for periode in mangler:
                    legg_til(periode, f"Variant {variant} finnes ikke for denne perioden.")
        # Perioder der ingen privat skole har tall.
        if "priv" in p["utvalg"]:
            med, uten = [], []
            for periode in aar:
                har_tall = any(funn["dekning"].get((ind, v, periode, "priv"), Counter())["tall"] for v in p["varianter"])
                (med if har_tall else uten).append(periode)
            if uten and med and min(uten) > max(med):
                forbehold.append(f"Private skoler har tall bare til og med {max(med)}. Etter det har kilden bare lands- og "
                                 f"fylkestall for private.")
            elif uten:
                forbehold.append(f"Private skoler har ingen tall for {_ramse(uten)}.")
            for periode in uten:
                legg_til(periode, "Ingen private skoler har tall for denne perioden.")
        poster.append({
            "ind": ind, "navn": mal["navn"].format(**p["verdier"]), "maaleenhet": mal["maaleenhet"],
            "desimaler": mal["desimaler"], "lavBedre": mal["lavBedre"],
            "varianter": sorted(p["varianter"], key=_variantnokkel), "aar": aar,
            "utvalg": [u for u in mellom.UTVALG if u in p["utvalg"]],
            "kilde": {"rapport": " og ".join(p["rapporter"]), "filer": sorted(p["filer"])},
            "n_betyr": mal["n_betyr"], "forbehold": forbehold, "aar_forbehold": dict(sorted(aar_forbehold.items())),
        })
    return poster


def _tabell(hode, rader):
    ut = ["| " + " | ".join(hode) + " |", "|" + "|".join("---" for _ in hode) + "|"]
    ut += ["| " + " | ".join(str(c) for c in rad) + " |" for rad in rader]
    return ut


def ekstra_avsnitt(resultater, funn, ugyldige, brudd, treff_uten_elever, navn, avtrykk):
    """Avsnittene i rapporten som kommer i tillegg til det lag_rapport() skriver."""
    ut = ["## Råfiler", "",
          "Rader er datarader i filen. Enheter er etter sammenslåing per organisasjonsnummer.", ""]
    rader = []
    for r in resultater:
        for f in r["filer"]:
            e = f["enheter"]
            avviste = ", ".join(f"{antall} {grunn}" for grunn, antall in sorted(f["avviste_enheter"].items())) or "0"
            rader.append((f["fil"], f["rapport"], f"{NAVN}_{r['omraade']}", _tusen(f["rader"]), _tusen(e["skole"]),
                          e["kommune"], e["fylke"], e["land"], avviste, f["verdikolonner"], f["bruddkolonner"]))
    ut += _tabell(("Fil", "Rapport", "Mellomfil", "Rader", "Skoler", "Kommuner", "Fylker", "Land", "Avviste enheter",
                   "Verdikolonner", "Bruddkolonner"), sorted(rader)) + [""]
    ut += [f"Fingeravtrykk for råfilene: `{avtrykk}`. Det er sha256 over filnavn og innhold for alle råfilene i "
           f"oppsettet. Rådatakontrollens tellinger i leseren gjelder `{TELLINGER_GJELDER['fingeravtrykk']}` "
           f"({TELLINGER_GJELDER['dataversjon']})"
           + (", altså disse filene." if avtrykk == TELLINGER_GJELDER["fingeravtrykk"]
              else ". Det er ikke disse filene, så kontrollene mot tellingene er ikke kjørt."), ""]
    utelatt = [(f["fil"], tall, antall, grunn) for r in resultater for f in r["filer"] for tall, antall, grunn in f["utelatt"]]
    if utelatt:
        ut += ["Tall i oppsettet som leseren med vilje ikke leser:", ""]
        ut += _tabell(("Fil", "Tall", "Kolonner", "Grunn"), sorted(utelatt)) + [""]
    else:
        ut += ["Ingen tall i oppsettet er utelatt. Alle verdikolonner er lest.", ""]

    ut += ["## Tom verdi som betyr 0", "",
           "I disse antallene skriver kilden aldri 0. En linje med st «tom» der n er et tall, betyr 0 og skal vises som 0, "
           "ikke som manglende. Linjene er beholdt som st «tom», fordi cellen er tom i kilden. Andelene "
           "(laerere.uten_godkjent.andel og laerere.studiepoeng.<fag>.andel) har 0,0 på de samme linjene. "
           "Linjer med st «tom» der også n er null, er uten data. Grunnlaget står i katalogen for hver indikator.", ""]
    ut += _tabell(("Indikator", "Skolelinjer med tom som betyr 0", "Andre linjer (kommune, fylke, land)"),
                  [(ind, _tusen(funn["tom_null"][(ind, "skoler")]), _tusen(funn["tom_null"][(ind, "andre")]))
                   for ind in sorted({i for i, _ in funn["tom_null"]})])
    ut += ["", f"I alt {_tusen(sum(v for (_, hvem), v in funn['tom_null'].items() if hvem == 'skoler'))} skolelinjer. "
               "For elevtall per trinn gjelder det samme når «alle» er et tall samme år.", ""]

    ut += ["## Forkastede verdier i lærertetthet", "",
           f"Verdier under {LT_GYLDIG[0]} eller over {LT_GYLDIG[1]} har st «ugyldig» og råverdien i raa. "
           "Råverdien 0,00 betyr at tallet mangler i kilden. Andre råverdier er tall kilden oppgir, men som er regnet som "
           "åpenbart feil: de skal vises som «tallet i kilden er åpenbart feil», ikke som manglende. "
           "Første tabell teller dem per indikator, variant og år "
           "(skoler / kommuner, fylker og landet / avviste rader). Andre tabell lister hver verdi som ikke er 0,00.", ""]
    ytterst = funn["lt_ytterst"]
    ut += [f"**Grensene er leserens valg.** {LT_GYLDIG[0]} og {LT_GYLDIG[1]} kommer fra et forslag i rådatakontrollen "
           "(«for eksempel 1 til 40»), ikke fra Udir, og er ikke bekreftet av den som eier nettstedet. Kilden har "
           "ingen skarp grense mellom høye og gale verdier. Høyeste beholdte verdi er "
           f"{_komma(ytterst.get('hoyeste_beholdt', '–'))}, laveste forkastede over grensen er "
           f"{_komma(ytterst.get('laveste_forkastet_over', '–'))}, og høyeste forkastede under grensen (utenom 0,00) er "
           f"{_komma(ytterst.get('hoyeste_forkastet_under', '–'))}. Tabellen teller linjene i tall/ per intervall "
           "(begge indikatorene, alle varianter og år):", ""]
    ut += _tabell(("Verdi", "Beholdt: skoler", "Beholdt: andre", "Forkastet: skoler", "Forkastet: andre"),
                  [(intervall,) + tuple(_tusen(funn["lt"][(intervall, hva, hvem)])
                                        for hva in ("beholdt", "forkastet") for hvem in ("skoler", "andre"))
                   for intervall in LT_INTERVALLER]) + [""]
    teller = {}
    for ind, variant, aar, enhet, type_, _navn, _raa, verdi in ugyldige:
        t = teller.setdefault((ind, variant, aar), Counter())
        hvem = "skoler" if type_ == udircsv.SKOLE else ("avviste" if type_ == udircsv.AVVIST else "andre")
        t[(hvem, "null" if verdi == 0 else "annet")] += 1
    ut += _tabell(("Indikator", "Variant", "År", "0,00: skoler", "0,00: andre", "0,00: avviste", "Annet: skoler",
                   "Annet: andre", "Annet: avviste"),
                  [(ind, variant, aar) + tuple(_tusen(t[(hvem, hva)]) for hva in ("null", "annet") for hvem in ("skoler", "andre", "avviste"))
                   for (ind, variant, aar), t in sorted(teller.items(), key=lambda x: (x[0][0], _variantnokkel(x[0][1]), x[0][2]))]) + [""]
    andre = sorted((x for x in ugyldige if x[7] != 0), key=lambda x: (x[4] != udircsv.SKOLE, x[3], x[0], _variantnokkel(x[1]), x[2]))
    ut += [f"Verdier som ikke er 0,00: {len(andre)}.", ""]
    ut += _tabell(("Enhet", "Navn i kilden", "Type", "Indikator", "Variant", "År", "Råverdi"),
                  [(enhet, navn_, type_, ind, variant, aar, f"`{raa}`") for ind, variant, aar, enhet, type_, navn_, raa, _v in andre]) + [""]

    ut += ["## Resultattall uten elever på trinnet", "",
           "Enheter som har et resultattall (st «tall») for et trinn, men ingen elever på trinnet i elevtallfilen "
           "samme skoleår. Linjene er beholdt i mellomformatet. Enheter uten rad i elevtallfilen er blant annet "
           "videregående skoler og voksenopplæring med elever som får grunnskolekarakterer.", ""]
    per_enhet = {}
    skjermet = 0
    for ind, variant, aar, enhet, st, _v, _n in treff_uten_elever:
        if st != "tall":
            skjermet += 1
            continue
        per_enhet.setdefault(enhet, {}).setdefault((ind, variant), []).append(aar)
    rader = []
    for enhet in sorted(per_enhet):
        hva = "; ".join(f"{ind} {variant}: {', '.join(aar)}" for (ind, variant), aar in sorted(per_enhet[enhet].items()))
        i_filen = "har rad, men ikke elever på trinnet" if enhet in funn["elevrad"] else "ingen rad"
        rader.append((enhet, navn.get(enhet, ""), i_filen, hva))
    ut += _tabell(("Enhet", "Navn i kilden", "I elevtallfilen", "Resultattall (indikator variant: år)"), rader)
    ut += ["", f"{len(per_enhet)} enheter. I tillegg er {skjermet} skjermede resultatlinjer uten elever på trinnet.", ""]

    ut += ["## Bruddtekster", "",
           "Tekst om brudd i tidsserien som står på landsraden, er lagt i katalogen under perioden kolonnen gjelder. "
           "Tekstene under gjelder én enhet. Mellomformatet har ikke noe felt for dem, så de står bare her.", ""]
    per_tekst = {}
    for fil, aar, enhet, _navn, tekst in brudd:
        per_tekst.setdefault(tekst, {"filer": set(), "aar": set(), "enheter": set()})
        per_tekst[tekst]["filer"].add(fil)
        per_tekst[tekst]["aar"].add(aar)
        per_tekst[tekst]["enheter"].add(enhet)
    ut += _tabell(("Tekst", "Periode", "Enheter som har teksten", "Filer"),
                  [(tekst.replace("|", "/"), ", ".join(sorted(d["aar"])), ", ".join(sorted(d["enheter"])),
                    ", ".join(sorted(d["filer"]))) for tekst, d in sorted(per_tekst.items())])
    ut += ["", f"{len(per_tekst)} ulike tekster.", ""]
    return ut


# ---------------------------------------------------------------- kjøring

IKKE_KJORT = "ikke kjørt"
# Grunnene leseren kjenner for rader som ikke er en enhet. En rad på skolenivå med en kode som
# ikke er ni siffer, og uten «(SENTRALT)» i navnet (ukjent_kode), finnes ikke i dagens filer.
# Kommer det en, er det et avvik som må ses på før noe skrives.
KJENTE_AVVISTE = (udircsv.SENTRALT, udircsv.FAGRAD)


def flytt_paa_plass(kladd):
    """Flytter filene fra kladdemappen inn i mellomlageret og fjerner mellomfiler som ikke lages lenger.

    Kalles bare når alle kontrollene er i orden. Gir (flyttet, fjernet) som lister med «mappe/filnavn».
    """
    flyttet, fjernet = [], []
    for mappe in ("tall", "avvist", "katalog", "rapport"):
        maal = mellom.MELLOMLAGER / mappe
        nye = sorted((kladd / mappe).glob("*")) if (kladd / mappe).is_dir() else []
        if nye:
            maal.mkdir(parents=True, exist_ok=True)
        for sti in nye:
            os.replace(sti, maal / sti.name)
            flyttet.append(f"{mappe}/{sti.name}")
        if mappe in ("tall", "avvist"):
            for sti in sorted(maal.glob(f"{NAVN}_*.jsonl.gz")):
                if f"{mappe}/{sti.name}" not in flyttet:
                    sti.unlink()
                    fjernet.append(f"{mappe}/{sti.name}")
    return flyttet, fjernet


def kjor(kladd, start):
    """Leser, kontrollerer og skriver. Alt skrives i kladd og flyttes på plass til slutt når kontrollene er i orden."""
    oppsett = les_oppsett()
    per_omraade = omraader(oppsett)
    csv, _andre = udircsv.csv_filer(RAAMAPPE)
    i_mappen = {p.name[:-3] if p.name.endswith(".gz") else p.name for p in csv}
    i_oppsettet = {post["navn"] for post in oppsett["filer"]}
    if i_mappen != i_oppsettet:
        raise OppsettFeil(f"Oppsettet og råmappen har ikke de samme CSV-filene. Bare i mappen: "
                          f"{sorted(i_mappen - i_oppsettet)}. Bare i oppsettet: {sorted(i_oppsettet - i_mappen)}.")

    oppdrag = [(omraade, str(kladd)) for omraade in sorted(per_omraade)]
    try:
        kontekst = multiprocessing.get_context("fork")
    except ValueError:
        kontekst = None
    if kontekst is not None and (os.cpu_count() or 1) > 1:
        with ProcessPoolExecutor(max_workers=min(4, os.cpu_count() or 1), mp_context=kontekst) as kjorer:
            svar = list(kjorer.map(les_omraade_i_prosess, oppdrag))
    else:
        svar = [les_omraade_i_prosess(o) for o in oppdrag]
    stoppet = [s for s in svar if s[0] == "stopp"]
    if stoppet:
        raise StoppIArbeidsprosess("\n".join(f"område {omraade}: {tekst}" for _, omraade, tekst in stoppet))
    resultater = [s[1] for s in svar]

    samlet, eier, navn, ugyldige, brudd, kontroller, andeler = {}, {}, {}, [], [], [], Counter()
    for r in resultater:
        for ind, p in r["katalog"].items():
            if ind in samlet:
                raise OppsettFeil(f"indikatoren {ind} lages i to områder: {samlet[ind]['omraade']} og {r['omraade']}")
            samlet[ind] = dict(p, omraade=r["omraade"])
        eier.update(r["eier"])
        for enhet, n in sorted(r["navn"].items()):
            navn.setdefault(enhet, n)
        ugyldige += r["ugyldige"]
        brudd += r["brudd"]
        kontroller += r["kontroller"]
        andeler.update(r["andeler"])
    for ind, p in samlet.items():
        if p["kat"] not in KATALOG:
            raise OppsettFeil(f"indikatoren {ind} har katalognøkkelen {p['kat']}, som ikke står i KATALOG")
    tom_er_null = {ind for ind, p in samlet.items() if KATALOG[p["kat"]].get("tom_er_null")}
    avtrykk = fingeravtrykk({f["fil"]: f["sha256"] for r in resultater for f in r["filer"]})
    tellinger_gjelder = avtrykk == TELLINGER_GJELDER["fingeravtrykk"]

    funn = {"land": {}, "elevrad": set(), "elever": {}, "ito_n": {}, "resultat": [], "dekning": {}, "innhold": {},
            "perioder": set(), "tom_null": Counter(), "lt": Counter(), "lt_ytterst": {}}
    tallstier = [kladd / "tall" / f"{NAVN}_{r['omraade']}.jsonl.gz" for r in resultater]
    avviste = [linje for r in resultater if r["avviste"]
               for linje in mellom.les_avvist(kladd / "avvist" / f"{NAVN}_{r['omraade']}.jsonl.gz", valider=False)]

    def med_perioder():
        for linje in gjennomlop(tallstier, eier, funn, tom_er_null):
            funn["perioder"].add((linje["ind"], linje["variant"], linje["aar"]))
            yield linje

    filer = sum(len(r["filer"]) for r in resultater)
    verdikolonner = sum(f["verdikolonner"] for r in resultater for f in r["filer"])
    bruddkolonner = sum(f["bruddkolonner"] for r in resultater for f in r["filer"])
    rader_inn = sum(f["rader"] for r in resultater for f in r["filer"])
    rader_ut = sum(f["sammenslaatte"] for r in resultater for f in r["filer"])
    # Linjene leses tilbake én gang. lag_rapport() teller dekningen mens gjennomløpet fyller funn.
    # Kontrollene bygger på funn og finnes derfor først etterpå. De settes inn i rapporten lenger ned.
    dekningsdel = mellom.lag_rapport(NAVN, med_perioder(), avviste)

    # Kryssjekker
    ito_avvik = sum(1 for (enhet, aar), n in funn["ito_n"].items() if n != funn["elever"].get((enhet, "alle", aar)))
    treff_uten_elever = uten_elever(funn)
    dekningsavvik, uten_avvik = [], []
    if tellinger_gjelder:
        kontrollert, dekningsavvik = sjekk_dekning(funn, ugyldige)
        for (ind, variant), per_aar in sorted(UTEN_ELEVER.items()):
            for aar, ventet in sorted(per_aar.items()):
                sett = sum(1 for t in treff_uten_elever if t[:3] == (ind, variant, aar) and t[4] == "tall")
                if sett != ventet:
                    uten_avvik.append(f"{ind} {variant} {aar}: {sett}, rådatakontrollen {ventet}")
        dekning_resultat = ("ok" if not dekningsavvik else "AVVIK",
                            f"{kontrollert} sett av indikator, variant, eierform og periode; {len(dekningsavvik)} avvik. "
                            f"Tellingen gjelder {TELLINGER_GJELDER['dataversjon']}.")
        uten_resultat = ("ok" if not uten_avvik else "AVVIK",
                         f"{sum(len(v) for v in UTEN_ELEVER.values())} sett av indikator, trinn og år; "
                         + (f"{len(uten_avvik)} avvik: " + "; ".join(uten_avvik) if uten_avvik else "0 avvik")
                         + f". Tellingen gjelder {TELLINGER_GJELDER['dataversjon']}.")
    else:
        hvorfor = (f"Tellingen gjelder råfiler med fingeravtrykk {TELLINGER_GJELDER['fingeravtrykk'][:12]}… "
                   f"({TELLINGER_GJELDER['dataversjon']}). Råfilene nå har {avtrykk[:12]}…. Bytt tellingen og "
                   f"fingeravtrykket i leseren sammen med rådataene.")
        dekning_resultat = uten_resultat = (IKKE_KJORT, hvorfor)
    andre_ugyldige = sum(1 for u in ugyldige if u[7] != 0)
    avvist_per_grunn = Counter()
    for linje in avviste:
        avvist_per_grunn[linje["grunn"]] += 1
    ukjente_grunner = sorted(g for g in avvist_per_grunn if g not in KJENTE_AVVISTE)
    kontroller = [
        ("Oppsett mot kolonner", "ok",
         f"{filer} filer, {_tusen(verdikolonner)} verdikolonner, alle truffet av nøyaktig ett mønster og brukt. "
         f"{bruddkolonner} bruddkolonner, alle behandlet."),
        ("Sammenslåing av doble rader", "ok", f"{_tusen(rader_inn)} rader ble {_tusen(rader_ut)}, 0 konflikter"),
        ("Avviste rader har bare kjente grunner", "ok" if not ukjente_grunner else "AVVIK",
         "; ".join(f"{grunn}: {_tusen(antall)} linjer" for grunn, antall in sorted(avvist_per_grunn.items())) or "ingen avviste rader"),
    ] + sorted(kontroller) + [
        ("ITO: «elever ved skolen» er lik elevtallfilen", "ok" if ito_avvik == 0 else "AVVIK",
         f"{_tusen(len(funn['ito_n']))} sett av skole og år; {ito_avvik} avvik"),
        ("Dekning mot rådatakontrollens telling (med rad / med tall / skjermet)",) + dekning_resultat,
        ("Resultattall uten elever på trinnet, mot rådatakontrollens telling",) + uten_resultat,
        ("Lærertetthet: forkastede verdier", "ok",
         f"{_tusen(len(ugyldige) - andre_ugyldige)} med 0,00 og {andre_ugyldige} negative, under {LT_GYLDIG[0]} eller "
         f"over {LT_GYLDIG[1]}. Grensene er leserens valg, se avsnittet om forkastede verdier."),
        ("Andeler regnet av leseren", "ok",
         "; ".join(f"{ind}: {hva} {_tusen(antall)}" for (ind, hva), antall in sorted(_sammendrag_andeler(andeler).items()))),
    ]
    merknader = [
        "Andelene (ito.andel, laerere.uten_godkjent.andel og laerere.studiepoeng.<fag>.andel) er regnet av leseren fra "
        "antallene i kilden. De skrives ikke for avviste rader.",
        "Tom verdi for lærere uten godkjent utdanning og for studiepoeng er beholdt som st «tom» i antallslinjene. "
        "Den betyr 0 når n er et tall, se avsnittet «Tom verdi som betyr 0». I andelene er tom teller regnet som 0 "
        "når nevneren er et tall.",
        "Antall (måleenhet lærere eller elever) har ingen retning i katalogen (lavBedre er null). Retningen står på andelene.",
        "Skolebidrag: skolelinjer har utvalg «alle». Lands-, fylkes- og kommunelinjer har «off» eller «priv» etter filen.",
        "Fasiten i kontroll/fasit/sb_gs.json er en egen fil, skrevet av etter rådatakontrollens målerapport og "
        "kontrollresultat. Leseren skriver den ikke. Kjør `python3 -I kontroll/sjekk_fasit.py` etter lesingen.",
        "Filene er skrevet fordi alle leserens kontroller var i orden. Ved avvik eller stopp skrives ingenting.",
    ]

    katalog = lag_katalog(samlet, funn, eier, oppsett.get("hentet", {}).get("dato"))
    mellom.skriv_katalog(NAVN, katalog, rot=kladd)

    # Rapporten: dekningen fra første kall, resten (avviste rader, kontroller og merknader) fra et
    # kall uten linjer, og til slutt leserens egne avsnitt.
    skille = "## Avviste rader"
    resten = mellom.lag_rapport(NAVN, [], avviste, kontroller, merknader)
    if dekningsdel.count(skille) != 1 or resten.count(skille) != 1:
        raise OppsettFeil(f"rapporten fra lag_rapport() har ikke overskriften «{skille}» nøyaktig én gang")
    ekstra = ekstra_avsnitt(resultater, funn, ugyldige, sorted(brudd), treff_uten_elever, navn, avtrykk)
    mellom.skriv_rapport(NAVN, dekningsdel.partition(skille)[0] + skille + resten.partition(skille)[2] + "\n" + "\n".join(ekstra),
                         rot=kladd)

    linjer = sum(r["linjer"] for r in resultater)
    for r in resultater:
        print(f"{NAVN}_{r['omraade']}: {_tusen(r['linjer'])} linjer, {_tusen(r['avviste'])} avviste, "
              f"{len(r['katalog'])} indikatorer, {len(r['filer'])} råfiler")
    print(f"I alt {_tusen(linjer)} linjer og {_tusen(len(avviste))} avviste linjer i {len(resultater)} mellomfiler. "
          f"{len(katalog)} indikatorer i katalogen.")
    print(f"Råfilenes fingeravtrykk: {avtrykk}")
    for kontroll, resultat, detaljer in kontroller:
        print(f"  {resultat:5} {kontroll}: {detaljer}")
    for tekst in dekningsavvik:
        print(f"  AVVIK dekning: {tekst}")
    feil = [k for k in kontroller if k[1] not in ("ok", IKKE_KJORT)]
    ikke_kjort = sum(1 for k in kontroller if k[1] == IKKE_KJORT)
    if feil:
        print(f"{len(feil)} kontroller har avvik. INGENTING ER SKREVET: mellomlageret ligger som før kjøringen. "
              f"({time.perf_counter() - start:.1f} s)")
        return 1
    flyttet, fjernet = flytt_paa_plass(kladd)
    for sti in fjernet:
        print(f"Fjernet {sti}, som ikke lages lenger.")
    print(f"Skrev {len(flyttet)} filer til {mellom.MELLOMLAGER}. Ferdig på {time.perf_counter() - start:.1f} s."
          + (f" {ikke_kjort} kontroller er ikke kjørt, se over." if ikke_kjort else ""))
    return 0


def main(argv=None):
    start = time.perf_counter()
    mellom.MELLOMLAGER.mkdir(parents=True, exist_ok=True)
    kladd = Path(tempfile.mkdtemp(prefix=f".{NAVN}_kladd_", dir=mellom.MELLOMLAGER))
    try:
        return kjor(kladd, start)
    finally:
        shutil.rmtree(kladd, ignore_errors=True)


def _sammendrag_andeler(andeler):
    """Slår fagene sammen, så kontrollinjen blir kort."""
    ut = Counter()
    for (ind, hva), antall in andeler.items():
        deler = ind.split(".")
        kort = "laerere.studiepoeng.<fag>.andel" if deler[:2] == ["laerere", "studiepoeng"] else ind
        ut[(kort, hva)] += antall
    return ut


if __name__ == "__main__":
    try:
        sys.exit(main())
    except STOPPFEIL + (StoppIArbeidsprosess,) as stopp:
        print(f"STOPP: {stopp}\nIngenting er skrevet: mellomlageret ligger som før kjøringen.", file=sys.stderr)
        sys.exit(2)
