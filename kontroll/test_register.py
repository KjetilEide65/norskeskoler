#!/usr/bin/env python3
"""Prøver for registeret i mellomlager/register/ og for bygg/les_register.py.

    python3 -I kontroll/test_register.py

Tre deler:
  TestFunksjoner  regner på oppdiktede data og trenger ingen filer
  TestFilene      leser de fire filene leseren skrev, og kontrollerer form, personvern og
                  kontrolltall. Filene må finnes: kjør «python3 -I bygg/les_register.py» først.
  TestLeseren     kjører leseren to ganger mot rådataene og krever like byte, og at filene på
                  disk er de samme. Hoppes over når raadata/ ikke finnes.

Kontrolltallene (FASIT) er fra rådatakontrollørens målerapport for register og Elevundersøkelsen
(funn 33, 34, 36 og 41). Tallene gjelder rådataene slik de ble hentet 25.12.2026. Hentes NSR på
nytt, skal tallene her gås gjennom på nytt, ikke bare rettes til det leseren gir.

Listene TRINN_UTENFOR_KATEGORIENE, EU_ANNET_NIVAA, EU_ANNET_STED og GJENNOMLEST_UTEN_SIFFER kommer
fra den uavhengige kontrollen av registeret (funn 2, 5, 6 og 7 der). De gjelder de samme rådataene.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import re
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

ROT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROT))
from bygg import les_register as lr  # noqa: E402

MELLOM = lr.mellom.MELLOMLAGER
FILER = {
    "skoler": MELLOM / "register" / "skoler.json",
    "kommuner": MELLOM / "register" / "kommuner.json",
    "fylker": MELLOM / "register" / "fylker.json",
    "rapport": MELLOM / "rapport" / "register.md",
}
KJOR_FORST = "Kjør «python3 -I bygg/les_register.py» fra repo-roten først."
ALFA = chr(64)

FASIT = {
    "skoler": 3249,                 # aktive med kategori 1 eller 2
    "grunnskoler": 2726, "grunnskoler_offentlige": 2432, "grunnskoler_private": 294,
    "videregaende": 569, "videregaende_offentlige": 424, "videregaende_private": 145,
    "begge": 46,
    "utenfor": 67,                  # 3 316 aktive i kategori 1, 2 eller 32, minus de 3 249
    "grunnskoler_uten_koordinat_i_nsr": 100,   # står med 0,0
    "videregaende_uten_koordinat_i_nsr": 32,
    "grunnskoler_med_elevtall": 2620,
    "videregaende_med_elevtall": 45,
    "kommuner": 357, "fylker": 15, "kostragrupper": 17,
    "eu_gamle_kommunekoder": {"2021-22": 113, "2022-23": 114},
    "eu_en_til_en": {"2021-22": 112, "2022-23": 113},
    "ikke_aktive": 1486,            # ikke aktive i NSR med kategori 1, 2 eller 32
    "ikke_aktive_grunnskole": 1048, "ikke_aktive_videregaende": 199,
    "nett_i_raadata": 2655,         # av de 3 316 enkeltoppslagene har så mange noe i feltet Internettadresse (målerapporten)
    "nett_forkastet": 19,           # forkastet av leseren, alle blant skolene: 12 brukerområder, 4 med mellomrom, 3 toppdomene
    # Skoler med rad i Elevundersøkelsens deltakelsestabeller, per skoleår (kontrollens funn 3).
    "eu_skoler": {
        "grunnskole": {"2021-22": 2592, "2022-23": 2599, "2023-24": 2591, "2024-25": 2525, "2025-26": 2461, "2026-27": 2493},
        "videregaende": {"2021-22": 407, "2022-23": 413, "2023-24": 410, "2024-25": 404, "2025-26": 394, "2026-27": 405}},
    "eu_ikke_aktive": {
        "grunnskole": {"2021-22": 114, "2022-23": 94, "2023-24": 62, "2024-25": 49, "2025-26": 16, "2026-27": 0},
        "videregaende": {"2021-22": 7, "2022-23": 5, "2023-24": 4, "2024-25": 2, "2025-26": 0, "2026-27": 0}},
}

# Enheter der NSR fører trinn som ikke passer med kategoriene. orgnr: (fra, til) slik registeret skal ha dem.
# De 17 første har ikke kategori 1, men grunnskoletrinn. De 5 siste har ikke kategori 2, men videregående trinn.
TRINN_UTENFOR_KATEGORIENE = {
    "913711793": (11, 12), "916694490": (11, 13), "973465139": (11, 13), "973616870": (11, 13), "973670646": (11, 13),
    "974139790": (11, 13), "974560704": (11, 13), "974587572": (11, 13), "974587610": (11, 13), "974587629": (11, 13),
    "974587645": (11, 13), "974590670": (11, 13), "974590816": (11, 13), "974597284": (11, 13), "974797100": (11, 13),
    "996772810": (11, 13), "999546560": (11, 13),
    "913946065": (8, 10), "916688296": (8, 10), "933096327": (None, None), "974117045": (1, 10), "980203883": (1, 10),
}
# Skoler med rad i Elevundersøkelsens grunnskoletabell uten å være grunnskole i registeret.
EU_ANNET_NIVAA = ["916694490", "973465139", "973616870", "974139790", "974587610", "974587629", "974587645"]
# Skoler som står i en annen kommune eller et annet fylke i Elevundersøkelsen enn i NSR i dag.
EU_ANNET_STED = ["825322922", "929440706", "974795655", "996639924", "996700402"]

# Gateadresser med et ledd uten siffer, altså uten husnummer. Det er her et personnavn uten «c/o»
# foran ville stått. Hvert ledd under er lest av et menneske eller en kontrollør og funnet å være et
# steds- eller gatenavn. Verdien er de tolv første tegnene i sha256 av leddene med «|» mellom, så
# listen ikke gjengir adresser, og så en endret adresse må leses på nytt. Kommer det en ny enhet
# eller en ny verdi: les adressen i skoler.json, og før den opp her bare hvis den ikke har et personnavn.
GJENNOMLEST_UTEN_SIFFER = {
    "875280082": "252042f9113b", "875281712": "7a013a3b7da0", "875282832": "bc7484eefad1", "912374076": "c012d678bc9b",
    "972286745": "94fe55e4651c", "973626221": "9e38433af10b", "974557150": "48bd5bd51313", "974566397": "2c7609c93f38",
    "974570033": "17b3573ba2bb", "974588382": "408be3b026fc", "975269191": "de0b4c0c2671", "975276031": "bc6cd0633e9b",
    "975276171": "270ce2ca112d", "975276570": "44b4019d7067", "975279693": "6261baa4d54b", "975279928": "d323e97cba10",
    "975280012": "c3edd75fd205", "975280195": "0b580407d7b5", "975280268": "2b8d9d07282b", "975283267": "4260f5f59d76",
    "975289842": "3e6d93becc2d", "984777604": "5bfe62d9f7d8", "U90099004": "ea9241b20ed7", "U90099008": "c56a111bf98c",
    "U90099009": "e7121fdade3f", "U90099012": "714c9f221dae", "U90099013": "454c6ba32425", "U90099015": "68bf35d63232",
    "973482130": "39b48fe4c5ed",    # står under utenfor
}

ORGNR = re.compile(r"\d{9}")
UNR = re.compile(r"U\d{8}")
DATO = re.compile(r"\d{4}-\d{2}-\d{2}")
TELEFON = re.compile(r"(?<!\d)(?:\d{8}|\d{2} \d{2} \d{2} \d{2}|\d{3} \d{2} \d{3})(?!\d)")
CO = re.compile(r"(?i)(?<![0-9a-zæøå])(?:c/o|v/)")
IKKE_AKTIV_FELT = ["orgnr", "navn", "grunnskole", "videregaende", "spesialskole", "kommune", "fylke"]

SKOLEFELT = ["orgnr", "navn", "grunnskole", "videregaende", "kategorier", "spesialskole", "utland", "svalbard",
             "eierform", "eier", "kommune", "fylke", "adr", "pos", "nett", "maalform", "trinn", "elevtall_nsr",
             "ansatte_nsr", "godkjenning", "foreldre", "barn", "flagg"]


def oppdiktet_oppslag(**endringer):
    """Et enkeltoppslag med samme felt som NSR gir, og oppdiktet innhold."""
    oppslag = {
        "Organisasjonsnummer": "900000001",
        "Navn": "  Eksempelvik skole ",
        "Fylke": {"Fylkesnummer": "03", "Navn": "Oslo"},
        "Kommune": {"Kommunenummer": "0301", "Navn": "Oslo", "Kostragruppe": {"Id": 13, "Navn": "KOSTRA-gruppe 13"}},
        "Beliggenhetsadresse": {"Adresse": "Eksempelveien 1", "Postnummer": "0101", "Poststed": "OSLO", "Land": "Norge"},
        "Postadresse": {"Adresse": "Postboks 1", "Postnummer": "0102", "Poststed": "OSLO", "Land": "Norge"},
        "Koordinat": {"Lengdegrad": 10.7, "Breddegrad": 59.9},
        "Internettadresse": "www.eksempelvik.no",
        "Maalform": {"Id": "B", "Navn": "Bokmål"},
        "Naeringskoder": [{"Prioritet": 1, "Kode": "85.201", "Navn": "Ordinær grunnskoleundervisning"}],
        "ErAktiv": True, "ErSkole": True, "ErSkoleeier": False, "ErGrunnskole": True, "ErPrivatskole": False,
        "ErOffentligSkole": True, "ErVideregaaendeSkole": False, "ErSpesialskole": False, "ErGrunnopplaering": True,
        "PrivatskoleGodkjenning": None,
        "Elevtall": 250, "AntallAnsatte": 30,
        "SkoletrinnGSFra": 1, "SkoletrinnGSTil": 7, "SkoletrinnVGSFra": None, "SkoletrinnVGSTil": None,
        "Skolekategorier": [{"Id": "32", "Navn": "Grunnopplæring"}, {"Id": "1", "Navn": "Grunnskole"},
                            {"Id": "3", "Navn": "Offentlig skole"}, {"Id": "5", "Navn": "Kommunal"}],
        "ForeldreRelasjoner": [
            {"Enhet": {"Organisasjonsnummer": "900000002", "Navn": "Eksempelvik kommune"},
             "Relasjonstype": {"Id": 1, "Navn": "Eierstruktur"}},
            {"Enhet": {"Organisasjonsnummer": "900000003", "Navn": "Statsforvalteren i Eksempel"},
             "Relasjonstype": {"Id": 2, "Navn": "Tilsynsstruktur"}}],
        "BarnRelasjoner": [],
    }
    oppslag.update(endringer)
    return oppslag


def flaggkoder(skole):
    return {f["kode"]: f["kilde"] for f in skole["flagg"]}


class TestFunksjoner(unittest.TestCase):

    def test_rens_tekst(self):
        self.assertEqual(lr.rens_tekst("  Ris skole "), "Ris skole")
        self.assertEqual(lr.rens_tekst("Gáivuona skuvla - Kåfjord skole"), "Gáivuona skuvla - Kåfjord skole")
        for tomt in ("", "   ", None, 12):
            self.assertIsNone(lr.rens_tekst(tomt))

    def test_adresse_vanlig(self):
        adr, fjernet = lr.lag_adresse({"Adresse": " Storgata 1 ", "Postnummer": "0101", "Poststed": "OSLO", "Land": "Norge"})
        self.assertEqual(adr, {"gate": "Storgata 1", "postnr": "0101", "sted": "OSLO", "land": "Norge"})
        self.assertFalse(fjernet)

    def test_adresse_mangler(self):
        self.assertEqual(lr.lag_adresse(None), (None, False))
        self.assertEqual(lr.lag_adresse({"Adresse": "", "Postnummer": None, "Poststed": " ", "Land": None}), (None, False))
        # Bare land er ikke en adresse.
        self.assertEqual(lr.lag_adresse({"Adresse": None, "Postnummer": None, "Poststed": None, "Land": "Norge"})[0], None)
        # Mangler gaten, beholdes postnummer og sted.
        adr, _ = lr.lag_adresse({"Adresse": None, "Postnummer": "5547", "Poststed": "UTSIRA", "Land": "Norge"})
        self.assertEqual(adr, {"gate": None, "postnr": "5547", "sted": "UTSIRA", "land": "Norge"})

    def test_adresse_co_og_v_fjernes(self):
        tilfeller = [
            ("c/o Kari Eksempel, Storgata 1", "Storgata 1"),
            ("Storgata 1, v/ Ola Eksempel", "Storgata 1"),
            ("v/Ola Eksempel c/o Kari Eksempel", None),
            ("C/O Eksempel AS; Storgata 1", "Storgata 1"),
            ("Storgata 1 c/o Kari Eksempel", "Storgata 1"),
            ("Storgata 1\nv/ rektor Ola Eksempel\n2. etasje", "Storgata 1, 2. etasje"),
        ]
        for inn, ventet in tilfeller:
            adr, fjernet = lr.lag_adresse({"Adresse": inn, "Postnummer": "0101", "Poststed": "OSLO", "Land": "Norge"})
            self.assertTrue(fjernet, inn)
            self.assertEqual(adr["gate"], ventet, inn)
            self.assertNotIn("Eksempel", json.dumps(adr, ensure_ascii=False), inn)

    def test_adresse_andre_personledd_fjernes(self):
        # Kontrollens funn 6: «Att: <navn>, <gate>» og «ved rektor <navn>, <gate>» gikk urørt gjennom.
        tilfeller = [
            ("Att: Kari Eksempel, Storgata 1", "Storgata 1"),
            ("att. Kari Eksempel, Storgata 1", "Storgata 1"),
            ("Storgata 1, ATT Kari Eksempel", "Storgata 1"),
            ("ATTN: Kari Eksempel; Storgata 1", "Storgata 1"),
            ("ved rektor Kari Eksempel, Storgata 1", "Storgata 1"),
            ("Storgata 1 ved Kari Eksempel", "Storgata 1"),
            ("Storgata 1, ved Kari Eksempel", "Storgata 1"),
            ("Kontaktperson: Kari Eksempel, Storgata 1", "Storgata 1"),
            ("Kontaktperson Kari Eksempel", None),
            ("Kontakt: Kari Eksempel, Storgata 1", "Storgata 1"),
            ("Rektor Kari Eksempel, Storgata 1", "Storgata 1"),
            ("Storgata 1, styrer Kari Eksempel", "Storgata 1"),
            ("Storgata 1 - inspektør Ola Eksempel", "Storgata 1"),
            ("Storgata 1 (avdelingsleder Ola Eksempel)", "Storgata 1"),
            ("Daglig leder Ola Eksempel, Storgata 1", "Storgata 1"),
            ("Storgata 1\r\nAtt: Kari Eksempel", "Storgata 1"),
            # Heller for mye enn for lite: uten skilletegn kan ikke et navn skilles fra en gate.
            ("Ved Elva 3 v/ Kari Eksempel", None),
            ("ved Kari Eksempel Storgata 1", None),
            ("Storgata 1 ved Kari Eksempel 2. etasje", "Storgata 1"),
            ("Rektor Ola Eksempels vei 3", None),
            ("Rektor Kari Eksempel Hansens gate 3", None),
            ("Rektor Kari Eksempel Storgata 1", None),
        ]
        for inn, ventet in tilfeller:
            adr, fjernet = lr.lag_adresse({"Adresse": inn, "Postnummer": "0101", "Poststed": "OSLO", "Land": "Norge"})
            self.assertTrue(fjernet, inn)
            self.assertEqual(adr["gate"], ventet, inn)
            self.assertNotIn("Eksempel", json.dumps(adr, ensure_ascii=False), inn)
            self.assertNotIn("\n", json.dumps(adr, ensure_ascii=False), inn)
        # Det som er renset én gang, endres ikke av en gang til.
        for inn, ventet in tilfeller:
            self.assertEqual(lr.rens_gate(ventet), (ventet, False), inn)

    def test_adresse_beholder_vanlige_skrastreker(self):
        for gate in ("Rv/Fv 40", "Storgata 1 A/B", "Skolevegen 2, 3. etg"):
            adr, fjernet = lr.lag_adresse({"Adresse": gate, "Postnummer": "0101", "Poststed": "OSLO"})
            self.assertFalse(fjernet, gate)
            self.assertEqual(adr["gate"], gate)

    def test_adresse_beholder_gatenavn_som_ligner(self):
        # Ordene regnes bare som hele ord, «ved» ikke foran et husnummer, og en tittel ikke når den
        # innleder et gatenavn. Ellers ville vanlige gateadresser blitt borte.
        for gate in ("Ved Elva 3", "Ved Elva 3 B", "Ved Kirken 12b", "Vedbakken 3", "Vedaveien 12", "Attføringsveien 2",
                     "Mailandveien 24", "Kontaktveien 1", "Lederveien 4", "Styrerbakken 2", "Rektorhaugen 5",
                     "Rektor Eksempels gate 9", "Rektor Eksempel-Hansens veg 3", "Inspektør Eksempels plass 1",
                     "Atterhaugen 7", "Skolelederveien 3 B", "Storgata 1, Eksempelvik"):
            adr, fjernet = lr.lag_adresse({"Adresse": gate, "Postnummer": "0101", "Poststed": "OSLO"})
            self.assertFalse(fjernet, gate)
            self.assertEqual(adr["gate"], gate)

    def test_ledd_uten_siffer(self):
        self.assertEqual(lr.ledd_uten_siffer(None), [])
        self.assertEqual(lr.ledd_uten_siffer("Storgata 1"), [])
        self.assertEqual(lr.ledd_uten_siffer("Eksempelvik"), ["Eksempelvik"])
        self.assertEqual(lr.ledd_uten_siffer("Storgata 1, Eksempelvik; Kari Eksempel"), ["Eksempelvik", "Kari Eksempel"])

    def test_alle_adressemarkorer_virker(self):
        # Ordene rapporten og dokumentasjonen lister opp, er de regelen faktisk bruker.
        for gruppe, ordene in lr.ADRESSEMARKORER.items():
            for ordet in ordene:
                ordet = ordet.split(" og ")[0]          # «leder og sammensetninger ...» prøves som «leder»
                gate, fjernet = lr.rens_gate(f"Storgata 1, {ordet} Kari Eksempel")
                self.assertEqual((gate, fjernet), ("Storgata 1", True), f"{gruppe}: {ordet}")

    def test_postadressen_brukes_aldri(self):
        skole = lr.lag_skole(oppdiktet_oppslag(Beliggenhetsadresse=None))
        self.assertIsNone(skole["adr"])
        self.assertNotIn("Postboks", json.dumps(skole, ensure_ascii=False))

    def test_pos(self):
        self.assertEqual(lr.lag_pos({"Breddegrad": 59.94617, "Lengdegrad": 10.70866}), ([59.94617, 10.70866], None))
        self.assertEqual(lr.lag_pos({"Breddegrad": 78.21, "Lengdegrad": 15.61}), ([78.21, 15.61], None))
        self.assertEqual(lr.lag_pos({"Breddegrad": 0, "Lengdegrad": 0}), (None, "0,0"))
        self.assertEqual(lr.lag_pos({"Breddegrad": 0.0, "Lengdegrad": 0.0}), (None, "0,0"))
        self.assertEqual(lr.lag_pos({"Breddegrad": 38.6, "Lengdegrad": -0.05}), (None, "utenfor"))
        self.assertEqual(lr.lag_pos({"Breddegrad": 10.7, "Lengdegrad": 59.9}), (None, "utenfor"))   # byttet om
        self.assertEqual(lr.lag_pos({"Breddegrad": 0, "Lengdegrad": 10.7}), (None, "utenfor"))
        self.assertEqual(lr.lag_pos({"Breddegrad": None, "Lengdegrad": None}), (None, "mangler"))
        self.assertEqual(lr.lag_pos(None), (None, "mangler"))

    def test_nett_godtas(self):
        tilfeller = [
            ("www.skole.no", "https://www.skole.no"),
            (" ris.osloskolen.no/ ", "https://ris.osloskolen.no/"),
            ("http://www.skole.no/om", "http://www.skole.no/om"),
            ("HTTPS://www.skole.no", "https://www.skole.no"),
            ("www.kommune.no/skole/vår-skole?id=3", "https://www.kommune.no/skole/vår-skole?id=3"),
            ("www.blåbærskolen.no", "https://www.blåbærskolen.no"),
            ("www.skole.org.uk", "https://www.skole.org.uk"),
            # «home» inne i et ledd er ikke et brukerområde.
            ("www.homeskolen.no", "https://www.homeskolen.no"),
            ("www.skole-home.no/home/", "https://www.skole-home.no/home/"),
        ]
        for inn, ventet in tilfeller:
            self.assertEqual(lr.lag_nett(inn), (ventet, None), inn)
        self.assertEqual(lr.lag_nett("//www.skole.no/"), ("https://www.skole.no/", "rettet"))

    def test_nett_forkastes(self):
        tilfeller = [
            (None, "tom"), ("", "tom"), ("   ", "tom"),
            ("post" + ALFA + "skole.no", "krollalfa"),
            ("www.skole.no/kontakt?til=rektor" + ALFA + "skole.no", "krollalfa"),
            ("https://bruker:hemmelig" + ALFA + "skole.no/", "krollalfa"),
            ("www.skole.no/?e=rektor%40skole.no", "krollalfa"),
            ("www.skole.no eller www.annen.no", "mellomrom"),
            ("home.online.no/~olanor/", "brukeromraade"),
            ("www.nettleverandor.no/~olanor", "brukeromraade"),
            ("home.c2i.net/skolen", "brukeromraade"),
            # Kontrollens funn 11: «home» som eget ledd skal behandles likt hvor det enn står i vertsnavnet.
            ("www.home.no/skolen", "brukeromraade"),
            ("www.home.nettleverandor.no/skolen/", "brukeromraade"),
            ("HOME.nettleverandor.no", "brukeromraade"),
            ("skolen", "ikke_domene"),
            ("www.skole.no:8080/", "ikke_domene"),
            ("www..no", "ikke_domene"),
            ("ftp://www.skole.no", "ikke_domene"),
            ("mailto:rektor", "ikke_domene"),
            ("192.168.1.10/skole", "toppdomene"),
            ("www.eksempel.skole", "toppdomene"),
        ]
        for inn, grunn in tilfeller:
            self.assertEqual(lr.lag_nett(inn), (None, grunn), inn)

    def test_nett_gir_aldri_krollalfa(self):
        for inn in ("a" + ALFA + "b.no", "www.b.no/" + ALFA, ALFA, "http://x.no/" + ALFA + "y", "www.b.no#" + ALFA):
            self.assertIsNone(lr.lag_nett(inn)[0], inn)

    def test_trinn(self):
        self.assertIsNone(lr.lag_trinn({"SkoletrinnGSFra": None, "SkoletrinnGSTil": None}))
        self.assertEqual(lr.lag_trinn({"SkoletrinnGSFra": 8, "SkoletrinnGSTil": 10}),
                         {"fra": 8, "til": 10, "gs": [8, 10], "vgs": None})
        self.assertEqual(lr.lag_trinn({"SkoletrinnVGSFra": 11, "SkoletrinnVGSTil": 13}),
                         {"fra": 11, "til": 13, "gs": None, "vgs": [11, 13]})
        self.assertEqual(lr.lag_trinn({"SkoletrinnGSFra": 1, "SkoletrinnGSTil": 10, "SkoletrinnVGSFra": 11, "SkoletrinnVGSTil": 13}),
                         {"fra": 1, "til": 13, "gs": [1, 10], "vgs": [11, 13]})
        with self.assertRaises(lr.LeseFeil):
            lr.lag_trinn({"Organisasjonsnummer": "900000001", "SkoletrinnGSFra": 1, "SkoletrinnGSTil": None})

    def test_trinn_regnes_bare_av_par_som_passer_med_kategoriene(self):
        begge = {"SkoletrinnGSFra": 1, "SkoletrinnGSTil": 10, "SkoletrinnVGSFra": 11, "SkoletrinnVGSTil": 13}
        # En ren videregående skole som NSR også fører med grunnskoletrinn: parene står urørt, fra og til følger vgs.
        self.assertEqual(lr.lag_trinn(begge, grunnskole=False, videregaende=True),
                         {"fra": 11, "til": 13, "gs": [1, 10], "vgs": [11, 13]})
        self.assertEqual(lr.lag_trinn(begge, grunnskole=True, videregaende=False),
                         {"fra": 1, "til": 10, "gs": [1, 10], "vgs": [11, 13]})
        self.assertEqual(lr.lag_trinn(begge, grunnskole=True, videregaende=True),
                         {"fra": 1, "til": 13, "gs": [1, 10], "vgs": [11, 13]})
        # Ingen av parene passer: trinnene står der, men fra og til er null.
        self.assertEqual(lr.lag_trinn({"SkoletrinnVGSFra": 11, "SkoletrinnVGSTil": 13}, grunnskole=True, videregaende=False),
                         {"fra": None, "til": None, "gs": None, "vgs": [11, 13]})
        self.assertEqual(lr.lag_trinn({"SkoletrinnGSFra": 8, "SkoletrinnGSTil": 10}, grunnskole=False, videregaende=True),
                         {"fra": None, "til": None, "gs": [8, 10], "vgs": None})
        self.assertIsNone(lr.lag_trinn({}, grunnskole=False, videregaende=True))

    def test_skole_bruker_kategoriene_paa_trinnene(self):
        trinn = {"SkoletrinnGSFra": 1, "SkoletrinnGSTil": 10, "SkoletrinnVGSFra": 11, "SkoletrinnVGSTil": 13}
        vgs = lr.lag_skole(oppdiktet_oppslag(
            **trinn, ErGrunnskole=False, ErVideregaaendeSkole=True,
            Skolekategorier=[{"Id": "2", "Navn": "Videregående skole"}, {"Id": "3", "Navn": "Offentlig skole"},
                             {"Id": "6", "Navn": "Fylkeskommunal"}, {"Id": "32", "Navn": "Grunnopplæring"}]))
        self.assertEqual(vgs["trinn"], {"fra": 11, "til": 13, "gs": [1, 10], "vgs": [11, 13]})
        gs = lr.lag_skole(oppdiktet_oppslag(**trinn))
        self.assertEqual(gs["trinn"], {"fra": 1, "til": 10, "gs": [1, 10], "vgs": [11, 13]})
        # Verken kategori 1 eller 2 (enhetene under «utenfor»): ingen kategori å stride mot, så begge parene regnes.
        utenfor = lr.lag_skole(oppdiktet_oppslag(
            **trinn, ErGrunnskole=False,
            Skolekategorier=[{"Id": "3", "Navn": "Offentlig skole"}, {"Id": "5", "Navn": "Kommunal"},
                             {"Id": "12", "Navn": "Spesialskole"}, {"Id": "32", "Navn": "Grunnopplæring"}]))
        self.assertEqual(utenfor["trinn"], {"fra": 1, "til": 13, "gs": [1, 10], "vgs": [11, 13]})

    def test_skole_vanlig(self):
        logg = lr.Logg()
        skole = lr.lag_skole(oppdiktet_oppslag(), logg)
        self.assertEqual(list(skole), SKOLEFELT)
        self.assertEqual(skole["orgnr"], "900000001")
        self.assertEqual(skole["navn"], "Eksempelvik skole")
        self.assertTrue(skole["grunnskole"])
        self.assertFalse(skole["videregaende"])
        self.assertEqual([k["kode"] for k in skole["kategorier"]], ["1", "3", "5", "32"])
        self.assertEqual(skole["eierform"], "O")
        self.assertEqual(skole["eier"], {"orgnr": "900000002", "navn": "Eksempelvik kommune"})
        self.assertEqual((skole["kommune"], skole["fylke"]), ("0301", "03"))
        self.assertEqual(skole["pos"], [59.9, 10.7])
        self.assertEqual(skole["nett"], "https://www.eksempelvik.no")
        self.assertEqual(skole["maalform"], "B")
        self.assertEqual(skole["trinn"], {"fra": 1, "til": 7, "gs": [1, 7], "vgs": None})
        self.assertEqual((skole["elevtall_nsr"], skole["ansatte_nsr"]), (250, 30))
        self.assertIsNone(skole["godkjenning"])
        self.assertEqual(skole["foreldre"], [{"orgnr": "900000002", "type": {"kode": "1", "navn": "Eierstruktur"}},
                                             {"orgnr": "900000003", "type": {"kode": "2", "navn": "Tilsynsstruktur"}}])
        self.assertEqual(skole["barn"], [])
        self.assertEqual(skole["flagg"], [])
        self.assertFalse(skole["utland"] or skole["svalbard"] or skole["spesialskole"])
        self.assertEqual(sum(logg.antall.values()), 0)
        # Navn på foreldre skrives ikke ut, bare eierens.
        self.assertNotIn("Statsforvalteren", json.dumps(skole, ensure_ascii=False))

    def test_skole_logger_det_som_forkastes(self):
        logg = lr.Logg()
        skole = lr.lag_skole(oppdiktet_oppslag(
            Koordinat={"Lengdegrad": 0, "Breddegrad": 0}, Internettadresse="rektor" + ALFA + "eksempelvik.no",
            Beliggenhetsadresse={"Adresse": "c/o Kari Eksempel", "Postnummer": "0101", "Poststed": "OSLO", "Land": "Norge"}), logg)
        self.assertIsNone(skole["pos"])
        self.assertIsNone(skole["nett"])
        self.assertIsNone(skole["adr"]["gate"])
        self.assertEqual(logg.hvem("pos: 0,0"), ["900000001"])
        self.assertEqual(logg.hvem("nett: krollalfa"), ["900000001"])
        self.assertEqual(logg.hvem("adr: personledd"), ["900000001"])
        self.assertEqual(logg.hvem("adr: ledd uten siffer"), [])
        self.assertEqual(lr.finn_krollalfa(skole), [])
        # Et ledd uten husnummer logges, så rapporten kan liste enhetene som må leses.
        logg = lr.Logg()
        lr.lag_skole(oppdiktet_oppslag(Beliggenhetsadresse={"Adresse": "Eksempelvik", "Postnummer": "0101",
                                                            "Poststed": "OSLO", "Land": "Norge"}), logg)
        self.assertEqual(logg.hvem("adr: ledd uten siffer"), ["900000001"])
        self.assertEqual(logg.hvem("adr: personledd"), [])
        # Et tillegg til navnet i Karakteristikk telles, men tas ikke med.
        logg = lr.Logg()
        skole = lr.lag_skole(oppdiktet_oppslag(Karakteristikk="Avdeling Eksempel"), logg)
        self.assertEqual(logg.hvem("navn: karakteristikk"), ["900000001"])
        self.assertNotIn("Avdeling Eksempel", json.dumps(skole, ensure_ascii=False))

    def test_skole_uten_eier_og_med_feil(self):
        skole = lr.lag_skole(oppdiktet_oppslag(ForeldreRelasjoner=[]))
        self.assertIsNone(skole["eier"])
        with self.assertRaises(lr.LeseFeil):
            lr.lag_skole(oppdiktet_oppslag(ErOffentligSkole=True, ErPrivatskole=True))
        with self.assertRaises(lr.LeseFeil):
            lr.lag_skole(oppdiktet_oppslag(Navn="  "))
        to_eiere = oppdiktet_oppslag()["ForeldreRelasjoner"] * 2
        with self.assertRaises(lr.LeseFeil):
            lr.lag_skole(oppdiktet_oppslag(ForeldreRelasjoner=to_eiere))

    def test_flagg_fra_nsr(self):
        kat = oppdiktet_oppslag()["Skolekategorier"]
        tilfeller = {
            "voksenopplaering": dict(Naeringskoder=[{"Prioritet": 2, "Kode": "85.201"}, {"Prioritet": 1, "Kode": "85.593"}]),
            "eksamenskontor": dict(Naeringskoder=[{"Prioritet": 1, "Kode": "85.699"}]),
            "spesialskole": dict(ErSpesialskole=True, Skolekategorier=kat + [{"Id": "12", "Navn": "Spesialskole"}]),
            "utland": dict(Skolekategorier=kat + [{"Id": "14", "Navn": "Norsk skole i utlandet"}]),
            "internasjonal_skole": dict(ErOffentligSkole=False, ErPrivatskole=True, PrivatskoleGodkjenning={
                "Godkjenningslov": "opplæringsloven § 22-1", "GodkjentStatus": "Drift"}),
            "godkjenning_lagt_ned": dict(PrivatskoleGodkjenning={"Godkjenningslov": "privatskoleloven", "GodkjentStatus": "LagtNed"}),
            "ingen_elever": dict(Elevtall=None),
            "privatskole_kap6a": dict(ErOffentligSkole=False, ErPrivatskole=True, PrivatskoleGodkjenning={
                "Godkjenningslov": "Kap. 6A - privatskoleloven", "GodkjentStatus": "Drift"}),
            "fylkeskommunal_grunnskole": dict(Skolekategorier=kat + [{"Id": "6", "Navn": "Fylkeskommunal"}]),
        }
        for kode, endringer in tilfeller.items():
            skole = lr.lag_skole(oppdiktet_oppslag(**endringer))
            self.assertEqual(flaggkoder(skole), {kode: "nsr"}, kode)
            self.assertTrue(skole["flagg"][0]["grunn"], kode)
        self.assertEqual(flaggkoder(lr.lag_skole(oppdiktet_oppslag(Elevtall=0))), {"ingen_elever": "nsr"})
        # Næringskoden teller bare når den er hovednæring.
        andre = lr.lag_skole(oppdiktet_oppslag(Naeringskoder=[{"Prioritet": 1, "Kode": "85.201"}, {"Prioritet": 2, "Kode": "85.593"}]))
        self.assertEqual(andre["flagg"], [])

    def test_flagg_utland_fra_kommune(self):
        skole = lr.lag_skole(oppdiktet_oppslag(
            Organisasjonsnummer="U90000001", Fylke={"Fylkesnummer": "25", "Navn": "Utlandet"},
            Kommune={"Kommunenummer": "2599", "Navn": "Utlandet", "Kostragruppe": None}))
        self.assertTrue(skole["utland"])
        self.assertEqual(flaggkoder(skole), {"utland": "nsr"})
        svalbard = lr.lag_skole(oppdiktet_oppslag(Fylke={"Fylkesnummer": "21", "Navn": "Svalbard"},
                                                  Kommune={"Kommunenummer": "2100", "Navn": "Svalbard", "Kostragruppe": None}))
        self.assertTrue(svalbard["svalbard"])
        self.assertFalse(svalbard["utland"])
        self.assertEqual(svalbard["flagg"], [])

    def test_flagg_voksenkategori_gir_ikke_flagg_alene(self):
        kat = oppdiktet_oppslag()["Skolekategorier"] + [{"Id": "10", "Navn": "Voksenopplæringssenter"}]
        med_trinn = lr.lag_skole(oppdiktet_oppslag(Skolekategorier=kat))
        self.assertEqual(med_trinn["flagg"], [])
        uten_trinn = lr.lag_skole(oppdiktet_oppslag(Skolekategorier=kat, SkoletrinnGSFra=None, SkoletrinnGSTil=None))
        self.assertEqual(flaggkoder(uten_trinn), {"voksenopplaering": "nsr"})

    def test_ingen_elever_gjelder_bare_rene_grunnskoler(self):
        vgs = [{"Id": "2", "Navn": "Videregående skole"}, {"Id": "3", "Navn": "Offentlig skole"}, {"Id": "32", "Navn": "Grunnopplæring"}]
        ren_vgs = lr.lag_skole(oppdiktet_oppslag(Skolekategorier=vgs, Elevtall=None, SkoletrinnGSFra=None, SkoletrinnGSTil=None,
                                                  SkoletrinnVGSFra=11, SkoletrinnVGSTil=13))
        self.assertTrue(ren_vgs["videregaende"])
        self.assertFalse(ren_vgs["grunnskole"])
        self.assertEqual(ren_vgs["flagg"], [])
        begge = lr.lag_skole(oppdiktet_oppslag(Skolekategorier=vgs + [{"Id": "1", "Navn": "Grunnskole"}], Elevtall=None))
        self.assertEqual(begge["flagg"], [])

    def test_flagg_fra_navn(self):
        tilfeller = {
            "Eksempelvik voksenopplæring": "voksenopplaering",
            "Eksempelvik vaksenopplæring": "voksenopplaering",
            "Eksempelvik Vo Sentrum": "voksenopplaering",
            "Karriere Eksempelvik": "voksenopplaering",
            "Nettskolen i Eksempelvik": "nettskole",
            "Nettskulen i Eksempelvik": "nettskole",
            "Eksempelvik eksamenskontor": "eksamenskontor",
            "Privatisteksamen": "eksamenskontor",
            "Eksempelvik videregående skole avd Eksempelvik fengsel": "fengselsundervisning",
            "Sykehusskolen i Eksempelvik": "sykehusskole",
            "Skolen ved Eksempelvik hospital": "sykehusskole",
            "Eksempelvik spesialskole": "spesialskole",
            "Eksempelvik International School": "internasjonal_skole",
            "Eksempelvik internasjonale skole": "internasjonal_skole",
        }
        for navn, kode in tilfeller.items():
            self.assertEqual(flaggkoder(lr.lag_skole(oppdiktet_oppslag(Navn=navn))), {kode: "navn"}, navn)
        for navn in ("Volda skule", "Vollen skole", "Eksempelvik skole", "Nettlandet skole", "Voss gymnas"):
            self.assertEqual(lr.lag_skole(oppdiktet_oppslag(Navn=navn))["flagg"], [], navn)

    def test_flagg_nsr_og_navn_sammen(self):
        skole = lr.lag_skole(oppdiktet_oppslag(Navn="Eksempelvik voksenopplæring",
                                               Naeringskoder=[{"Prioritet": 1, "Kode": "85.593"}]))
        self.assertEqual(flaggkoder(skole), {"voksenopplaering": "nsr+navn"})

    def test_alle_flaggkoder_er_forklart(self):
        self.assertLessEqual(set(lr.NAVNEMONSTER), set(lr.FLAGG))
        for oppdrag in ("voksenopplaering", "nettskole", "eksamenskontor", "fengselsundervisning", "sykehusskole",
                        "spesialskole", "utland", "internasjonal_skole", "godkjenning_lagt_ned", "ingen_elever"):
            self.assertIn(oppdrag, lr.FLAGG)

    # --- gamle numre

    @staticmethod
    def _post(ident, nr, navn, fra, til, forloepere=(), arvtakere=()):
        return {"Id": ident, "Nr": nr, "Navn": navn, "FraDatoTid": fra + "T00:00:00+01:00",
                "TilDatoTid": ("9999-12-31T23:59:59.9999999+00:00" if til is None else til + "T00:00:00+01:00"),
                "Forloepere": list(forloepere), "Arvtakere": list(arvtakere)}

    def _gamle(self, poster, fra_dato=None):
        return lr.lag_gamle(poster, "Id", "Nr", "Navn", "Forloepere", "Arvtakere", fra_dato=fra_dato)

    def test_gamle_en_til_en_sammenslaatt_og_delt(self):
        p = self._post
        poster = [
            # 0101 bytter nummer to ganger: en-til-en hele veien.
            p("a1", "0101", "Avik", "1900-01-01", "2020-01-01", (), ("a2",)),
            p("a2", "3001", "Avik", "2020-01-01", "2024-01-01", ("a1",), ("a3",)),
            p("a3", "3101", "Avik", "2024-01-01", None, ("a2",), ()),
            # 0102 og 0103 slås sammen til 3002, som siden bytter nummer.
            p("b1", "0102", "Bvik", "1900-01-01", "2020-01-01", (), ("b3",)),
            p("b2", "0103", "Cvik", "1900-01-01", "2020-01-01", (), ("b3",)),
            p("b3", "3002", "Bvik", "2020-01-01", "2024-01-01", ("b1", "b2"), ("b4",)),
            p("b4", "3102", "Bvik", "2024-01-01", None, ("b3",), ()),
            # 1507 deles i to.
            p("c1", "1507", "Dvik", "2020-01-01", "2024-01-01", (), ("c2", "c3")),
            p("c2", "1508", "Dvik", "2024-01-01", None, ("c1",), ()),
            p("c3", "1580", "Evik", "2024-01-01", None, ("c1",), ()),
            # 1900 bytter bare navn og er ikke utgått.
            p("d1", "1900", "Fvik", "1900-01-01", "2021-01-01", (), ("d2",)),
            p("d2", "1900", "Fvik - Fvika", "2021-01-01", None, ("d1",), ()),
        ]
        gamle = self._gamle(poster)
        self.assertEqual(sorted(gamle), ["0101", "0102", "0103", "1507", "3001", "3002"])
        self.assertEqual(gamle["0101"], {"navn": "Avik", "gyldig_til": "2019-12-31", "neste": ["3001"], "til": ["3101"],
                                         "type": "en-til-en"})
        self.assertEqual(gamle["3001"]["til"], ["3101"])
        self.assertEqual(gamle["3001"]["gyldig_til"], "2023-12-31")
        self.assertEqual(gamle["0102"]["type"], "sammenslaatt")
        self.assertEqual(gamle["0103"]["til"], ["3102"])
        self.assertEqual(gamle["3002"]["type"], "en-til-en")
        self.assertEqual(gamle["1507"], {"navn": "Dvik", "gyldig_til": "2023-12-31", "neste": ["1508", "1580"],
                                         "til": ["1508", "1580"], "type": "delt"})

    def test_gamle_fra_dato_og_gjenbrukt_nummer(self):
        p = self._post
        poster = [
            # 0402 er brukt i to perioder med et hull mellom. Den siste perioden gjelder.
            p("a1", "0402", "Gammelvik", "1900-01-01", "1964-01-01", (), ("x1",)),
            p("a2", "0402", "Nyvik", "1965-01-01", "2020-01-01", (), ("x1",)),
            p("x1", "3401", "Nyvik", "2020-01-01", None, ("a1", "a2"), ()),
            p("b1", "1601", "Trondvik", "1900-01-01", "2018-01-01", (), ("b2",)),
            p("b2", "5001", "Trondvik", "2018-01-01", None, ("b1",), ()),
            p("c1", "1567", "Rvik", "1900-01-01", "2019-01-01", (), ("c2",)),
            p("c2", "5061", "Rvik", "2019-01-01", None, ("c1",), ()),
        ]
        alle = self._gamle(poster)
        self.assertEqual(alle["0402"]["navn"], "Nyvik")
        self.assertEqual(alle["0402"]["gyldig_til"], "2019-12-31")
        self.assertIn("1601", alle)
        siden_2019 = self._gamle(poster, fra_dato="2019-01-01")
        self.assertEqual(sorted(siden_2019), ["0402", "1567"])
        self.assertEqual(siden_2019["1567"]["gyldig_til"], "2018-12-31")

    def test_gamle_stopper_uten_arvtaker(self):
        p = self._post
        with self.assertRaises(lr.LeseFeil):
            self._gamle([p("a1", "0101", "Avik", "1900-01-01", "2020-01-01", (), ())])
        with self.assertRaises(lr.LeseFeil):
            self._gamle([p("a1", "0101", "Avik", "1900-01-01", "2020-01-01", (), ("finnes-ikke",))])

    # --- utskrift

    def test_finn_krollalfa(self):
        self.assertEqual(lr.finn_krollalfa({"a": ["x", {"b": "y"}], "c": None, "d": 1.5}), [])
        data = {"skoler": [{"orgnr": "900000001", "nett": "ok"}, {"orgnr": "900000002", "adr": {"gate": "x" + ALFA + "y"}}]}
        self.assertEqual(lr.finn_krollalfa(data), ["/skoler[900000002]/adr/gate"])
        self.assertEqual(len(lr.finn_krollalfa({"k" + ALFA: "v"})), 1)

    def test_stopper_ved_krollalfa_uten_aa_gjengi_verdien(self):
        hemmelig = "kari.eksempel" + ALFA + "eksempelvik.no"
        with self.assertRaises(lr.PersonvernFeil) as feil:
            lr.sjekk_uten_krollalfa({"skoler": [{"orgnr": "900000001", "nett": hemmelig}]}, "skoler.json")
        melding = str(feil.exception)
        self.assertNotIn(ALFA, melding)
        self.assertNotIn("kari", melding)
        self.assertIn("900000001", melding)
        lr.sjekk_uten_krollalfa({"skoler": [{"orgnr": "900000001", "nett": None}]}, "skoler.json")

    def test_json_tekst(self):
        topp = {"kilde": {"navn": "Æ", "lest": [1, 2]}, "skoler": [{"orgnr": "1", "pos": [59.5, 10.25]}, {"orgnr": "2", "pos": None}],
                "gamle": {"0101": {"til": ["3101"]}}, "tom": [], "ingen": {}}
        tekst = lr.json_tekst(topp)
        self.assertEqual(json.loads(tekst), topp)
        self.assertEqual(tekst, lr.json_tekst(json.loads(tekst)))
        self.assertTrue(tekst.endswith("}\n"))
        self.assertIn('  {"orgnr": "1", "pos": [59.5, 10.25]},\n', tekst)   # én post per linje
        self.assertIn("Æ", tekst)
        with self.assertRaises(ValueError):
            lr.json_tekst({"x": [float("nan")]})

    def test_raa_kontrollerer_mot_manifestet(self):
        with tempfile.TemporaryDirectory() as mappe:
            rot = Path(mappe)
            (rot / "prove").mkdir()
            innhold = json.dumps({"a": 1}).encode("utf-8")

            def skriv(navn, data):
                with gzip.open(rot / "prove" / f"{navn}.gz", "wb") as f:
                    f.write(data)

            skriv("god.json", innhold)
            skriv("endret.json", b'{"a": 2}')
            manifest = [
                {"fil": "prove/god.json.gz", "hentet": "2026-01-02T03:04:05Z", "byte": len(innhold),
                 "sha256": hashlib.sha256(innhold).hexdigest()},
                {"fil": "prove/endret.json.gz", "hentet": "2026-01-02T03:04:06Z", "byte": len(innhold),
                 "sha256": hashlib.sha256(innhold).hexdigest()},
                {"fil": "prove/borte.json.gz", "hentet": "2026-01-02T03:04:07Z", "byte": 1, "sha256": "0" * 64},
            ]
            (rot / "prove" / "manifest.jsonl").write_text("".join(json.dumps(p) + "\n" for p in manifest), encoding="utf-8")
            raa = lr.Raa("prove", rot)
            self.assertEqual(raa.json("god.json"), {"a": 1})
            self.assertEqual(raa.hentet(), {"fra": "2026-01-02T03:04:05Z", "til": "2026-01-02T03:04:05Z"})
            for navn in ("endret.json", "borte.json", "ukjent.json"):
                with self.assertRaises(lr.LeseFeil):
                    raa.json(navn)
            with self.assertRaises(lr.LeseFeil):
                lr.Raa("finnes-ikke", rot)


class TestFilene(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        mangler = [str(sti) for sti in FILER.values() if not sti.exists()]
        if mangler:
            raise AssertionError(f"Filene mangler: {', '.join(mangler)}. {KJOR_FORST}")
        cls.tekst = {navn: sti.read_text(encoding="utf-8") for navn, sti in FILER.items()}
        cls.skolefil = json.loads(cls.tekst["skoler"])
        cls.kommunefil = json.loads(cls.tekst["kommuner"])
        cls.fylkefil = json.loads(cls.tekst["fylker"])
        cls.skoler = cls.skolefil["skoler"]
        # Enhetene utenfor har samme form og skal gjennom de samme personvernprøvene.
        cls.alle = cls.skoler + cls.skolefil["utenfor"]
        cls.ikke_aktive = cls.skolefil["ikke_aktive"]
        cls.etter_nr = {s["orgnr"]: s for s in cls.skoler}
        cls.kommuner = {k["nr"]: k for k in cls.kommunefil["kommuner"]}
        cls.fylker = {f["nr"]: f for f in cls.fylkefil["fylker"]}

    # --- form

    def test_toppnivaa(self):
        self.assertEqual(list(self.skolefil), ["kilde", "kodelister", "forbehold", "skoler", "utenfor", "ikke_aktive"])
        self.assertEqual(list(self.kommunefil), ["kilde", "kommuner", "gamle"])
        self.assertEqual(list(self.fylkefil), ["kilde", "fylker", "gamle"])
        for navn in ("skoler", "kommuner", "fylker"):
            self.assertTrue(self.tekst[navn].endswith("}\n"), navn)

    def test_kilden_sier_hva_som_er_lest_og_naar(self):
        kilde = self.skolefil["kilde"]
        tid = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
        self.assertRegex(kilde["hentet"]["fra"], tid)
        self.assertRegex(kilde["hentet"]["til"], tid)
        self.assertLessEqual(kilde["hentet"]["fra"], kilde["hentet"]["til"])
        self.assertEqual(kilde["manifest"], "raadata/nsr/manifest.jsonl")
        self.assertEqual(kilde["lest"]["enkeltoppslag"], len(self.skoler) + len(self.skolefil["utenfor"]))
        self.assertEqual(kilde["lest"]["enhetsliste"]["enheter"], 18455)
        self.assertEqual(kilde["lest"]["enhetsliste"]["aktive"], 8712)
        for fil in (self.kommunefil, self.fylkefil):
            self.assertRegex(fil["kilde"]["hentet"]["fra"], tid)
            self.assertEqual(fil["kilde"]["manifest"], "raadata/kommuner/manifest.jsonl")
            self.assertFalse([f for f in fil["kilde"]["lest"] if "geonorge" in f.lower() or f.startswith("prove/")])

    def test_kodelister(self):
        kl = self.skolefil["kodelister"]
        self.assertEqual(sorted(kl), ["flagg", "kategori", "maalform", "relasjonstype"])
        self.assertEqual(kl["kategori"]["1"], "Grunnskole")
        self.assertEqual(kl["kategori"]["2"], "Videregående skole")
        self.assertEqual(kl["maalform"], {"B": "Bokmål", "N": "Nynorsk"})
        self.assertEqual(kl["relasjonstype"]["1"], "Eierstruktur")
        self.assertEqual(kl["flagg"], lr.FLAGG)

    def test_skolenes_form(self):
        kl = self.skolefil["kodelister"]
        for s in self.skoler:
            nr = s.get("orgnr")
            self.assertEqual(list(s), SKOLEFELT, nr)
            self.assertIsInstance(s["navn"], str, nr)
            self.assertTrue(s["navn"] and s["navn"] == s["navn"].strip(), nr)
            for felt in ("grunnskole", "videregaende", "spesialskole", "utland", "svalbard"):
                self.assertIsInstance(s[felt], bool, f"{nr} {felt}")
            self.assertTrue(s["grunnskole"] or s["videregaende"], nr)
            self.assertIn(s["eierform"], ("O", "P"), nr)
            self.assertRegex(s["kommune"], r"^\d{4}$", nr)
            self.assertRegex(s["fylke"], r"^\d{2}$", nr)
            self.assertEqual(s["kommune"][:2], s["fylke"], nr)
            self.assertIn(s["maalform"], ("B", "N", None), nr)
            for felt in ("elevtall_nsr", "ansatte_nsr"):
                self.assertTrue(s[felt] is None or (type(s[felt]) is int and s[felt] >= 0), f"{nr} {felt}")
            # kategorier
            koder = [k["kode"] for k in s["kategorier"]]
            self.assertEqual(koder, sorted(set(koder), key=int), nr)
            for k in s["kategorier"]:
                self.assertEqual(list(k), ["kode", "navn"], nr)
                self.assertEqual(kl["kategori"][k["kode"]], k["navn"], nr)
            self.assertEqual(s["grunnskole"], "1" in koder, nr)
            self.assertEqual(s["videregaende"], "2" in koder, nr)
            self.assertEqual(s["spesialskole"], "12" in koder, nr)
            self.assertEqual(s["eierform"], "O" if "3" in koder else "P", nr)
            self.assertNotEqual("3" in koder, "4" in koder, nr)
            # eier, foreldre og barn
            for r in s["foreldre"] + s["barn"]:
                self.assertEqual(list(r), ["orgnr", "type"], nr)
                self.assertRegex(r["orgnr"], r"^\d{9}$", nr)
                self.assertEqual(kl["relasjonstype"][r["type"]["kode"]], r["type"]["navn"], nr)
                self.assertNotEqual(r["orgnr"], nr)
            if s["eier"] is not None:
                self.assertEqual(list(s["eier"]), ["orgnr", "navn"], nr)
                self.assertTrue(s["eier"]["navn"], nr)
                self.assertEqual([r["orgnr"] for r in s["foreldre"] if r["type"]["kode"] == "1"], [s["eier"]["orgnr"]], nr)
            else:
                self.assertFalse([r for r in s["foreldre"] if r["type"]["kode"] == "1"], nr)
            # godkjenning
            if s["godkjenning"] is not None:
                self.assertEqual(list(s["godkjenning"]), ["status", "lov"], nr)
                self.assertIn(s["godkjenning"]["status"], ("Drift", "LagtNed"), nr)
            if s["eierform"] == "P":
                self.assertIsNotNone(s["godkjenning"], nr)

    def test_adresse(self):
        for s in self.alle:
            adr = s["adr"]
            if adr is None:
                continue
            self.assertEqual(list(adr), ["gate", "postnr", "sted", "land"], s["orgnr"])
            self.assertTrue(adr["gate"] or adr["postnr"] or adr["sted"], s["orgnr"])
            for felt, verdi in adr.items():
                self.assertTrue(verdi is None or (isinstance(verdi, str) and verdi == verdi.strip() and verdi), f"{s['orgnr']} {felt}")
            if adr["gate"]:
                self.assertIsNone(CO.search(adr["gate"]), f"{s['orgnr']}: c/o eller v/ i gateadressen")
                self.assertIsNone(re.search(r"[\r\n]", adr["gate"]), s["orgnr"])
                # Ingen av ordene som innleder et personnavn, står igjen: leserens regel finner ikke noe å fjerne.
                self.assertEqual(lr.rens_gate(adr["gate"]), (adr["gate"], False), f"{s['orgnr']}: personledd i gateadressen")
            if adr["land"] == "Norge" and adr["postnr"]:
                self.assertRegex(adr["postnr"], r"^\d{4}$", s["orgnr"])
        self.assertEqual(sum(1 for s in self.skoler if s["adr"] is None), 1)

    def test_nettadresse(self):
        for s in self.alle:
            nett = s["nett"]
            if nett is None:
                continue
            self.assertRegex(nett, r"^https?://[^\s/]+\.[^\s/.]+", s["orgnr"])
            self.assertIsNone(re.search(r"\s", nett), s["orgnr"])
            self.assertNotIn(ALFA, nett, s["orgnr"])
            self.assertNotIn("%40", nett, s["orgnr"])
            self.assertNotIn("~", nett, s["orgnr"])
            vert = re.sub(r"^https?://", "", nett).split("/")[0].split("?")[0].lower()
            self.assertNotIn("home", vert.split(".")[:-1], f"{s['orgnr']}: brukerområde hos en nettleverandør")
        # De åtte enhetene der henteren fjernet en e-postadresse fra feltet, skal stå uten nettadresse.
        for nr in ("874571202", "875279882", "876973642", "973465139", "974596709", "974624435", "974624451", "999173926"):
            self.assertIsNone(self.etter_nr[nr]["nett"], nr)
        # Brukerområder hos en nettleverandør. De to siste har «home» som annet ledd i vertsnavnet og
        # slapp gjennom før (kontrollens funn 11).
        for nr in ("974563223", "974595443", "975268586", "975272893", "975272958", "975277267", "975277429", "975285405",
                   "975287297", "975288161", "975287033", "979352816"):
            self.assertIsNone(self.etter_nr[nr]["nett"], nr)
        # Målerapporten: 2 655 av de 3 316 enhetene har noe i feltet. 19 er forkastet, resten står med adresse.
        self.assertEqual(sum(1 for s in self.alle if s["nett"]), FASIT["nett_i_raadata"] - FASIT["nett_forkastet"])
        self.assertEqual(sum(1 for s in self.skolefil["utenfor"] if s["nett"]), 29)

    def test_trinn(self):
        for s in self.alle:
            t = s["trinn"]
            if t is None:
                continue
            self.assertEqual(list(t), ["fra", "til", "gs", "vgs"], s["orgnr"])
            self.assertTrue(t["gs"] or t["vgs"], s["orgnr"])
            for par, lav, hoy in ((t["gs"], 1, 10), (t["vgs"], 11, 13)):
                if par is not None:
                    self.assertTrue(lav <= par[0] <= par[1] <= hoy, s["orgnr"])
            # fra og til regnes bare av parene som passer med kategoriene. Enhetene utenfor har
            # verken kategori 1 eller 2, og der regnes begge.
            ingen = not s["grunnskole"] and not s["videregaende"]
            passer = [x for par, med in ((t["gs"], s["grunnskole"] or ingen), (t["vgs"], s["videregaende"] or ingen))
                      if par and med for x in par]
            self.assertEqual((t["fra"], t["til"]), (min(passer), max(passer)) if passer else (None, None), s["orgnr"])
            if s["videregaende"] and not s["grunnskole"] and t["fra"] is not None:
                self.assertGreaterEqual(t["fra"], 11, f"{s['orgnr']}: ren videregående skole med grunnskoletrinn i fra")
            if s["grunnskole"] and not s["videregaende"] and t["til"] is not None:
                self.assertLessEqual(t["til"], 10, f"{s['orgnr']}: ren grunnskole med videregående trinn i til")

    def test_trinn_som_ikke_passer_med_kategoriene(self):
        # Kontrollens funn 2: 17 enheter uten kategori 1 har grunnskoletrinn i NSR, 5 uten kategori 2 har
        # videregående trinn. Parene står urørt, men fra og til skal ikke gjøre en videregående skole til 1–13.
        uten_1 = sorted(s["orgnr"] for s in self.skoler if not s["grunnskole"] and s["trinn"] and s["trinn"]["gs"])
        uten_2 = sorted(s["orgnr"] for s in self.skoler if not s["videregaende"] and s["trinn"] and s["trinn"]["vgs"])
        self.assertEqual((len(uten_1), len(uten_2)), (17, 5))
        self.assertEqual(sorted(uten_1 + uten_2), sorted(TRINN_UTENFOR_KATEGORIENE))
        for nr, (fra, til) in TRINN_UTENFOR_KATEGORIENE.items():
            t = self.etter_nr[nr]["trinn"]
            self.assertEqual((t["fra"], t["til"]), (fra, til), nr)
        self.assertEqual([s["orgnr"] for s in self.skoler if s["trinn"] and s["trinn"]["fra"] is None], ["933096327"])
        # Den eneste med begge kategorier og et hull mellom parene: fra–til dekker 10. trinn, som NSR ikke fører.
        hull = [s["orgnr"] for s in self.skoler if s["grunnskole"] and s["videregaende"] and s["trinn"]
                and s["trinn"]["gs"] and s["trinn"]["vgs"] and s["trinn"]["gs"][1] + 1 < s["trinn"]["vgs"][0]]
        self.assertEqual(hull, ["930591548"])
        self.assertIn("(930591548)", self.tekst["rapport"])
        for nr in TRINN_UTENFOR_KATEGORIENE:
            self.assertIn(nr, self.tekst["rapport"], f"{nr} er ikke nevnt i rapporten")

    def test_elevtall_er_ikke_skolens_storrelse_for_videregaende(self):
        # Kontrollens funn 1. Tallene viser hvorfor forbeholdet står der.
        rene = [s for s in self.skoler if s["videregaende"] and not s["grunnskole"]]
        med_tall = [s for s in rene if s["elevtall_nsr"] is not None]
        self.assertEqual((len(rene), len(rene) - len(med_tall), len(med_tall)), (523, 509, 14))
        self.assertEqual(sum(1 for s in med_tall if s["elevtall_nsr"] == 0), 2)
        self.assertEqual(sum(1 for s in med_tall if s["trinn"] and s["trinn"]["gs"]), 10)
        self.assertIn("ikke skolens størrelse", self.skolefil["forbehold"]["elevtall_nsr"])
        self.assertIn("Av de 523 som bare er videregående, har 14 et tall (2 av dem 0), og 10 av disse", self.tekst["rapport"])

    def test_forbehold(self):
        forbehold = self.skolefil["forbehold"]
        self.assertEqual(forbehold, lr.FORBEHOLD)
        for felt in ("orgnr", "navn", "kommune", "adr", "nett", "trinn", "elevtall_nsr", "flagg", "utenfor", "ikke_aktive"):
            self.assertIn(felt, forbehold)
        felt_i_filen = set(SKOLEFELT) | set(self.skolefil)
        self.assertLessEqual(set(forbehold), felt_i_filen, "forbehold om et felt som ikke finnes")
        for felt, tekst in forbehold.items():
            self.assertIn(f"- `{felt}`: {tekst}", self.tekst["rapport"], f"forbeholdet om {felt} står ikke i rapporten")
        self.assertIn("nedre grense", forbehold["flagg"])

    def test_flagg(self):
        for s in self.skoler:
            koder = [f["kode"] for f in s["flagg"]]
            self.assertEqual(koder, [k for k in lr.FLAGG if k in koder], f"{s['orgnr']}: ukjent, dobbelt eller uordnet flagg")
            for f in s["flagg"]:
                self.assertEqual(list(f), ["kode", "kilde", "grunn"], s["orgnr"])
                self.assertIn(f["kilde"], ("nsr", "navn", "nsr+navn"), s["orgnr"])
                self.assertTrue(f["grunn"], s["orgnr"])
            self.assertEqual("utland" in koder, s["utland"], s["orgnr"])
            if s["spesialskole"]:
                self.assertIn("spesialskole", koder, s["orgnr"])
            if s["godkjenning"] and s["godkjenning"]["status"] == "LagtNed":
                self.assertIn("godkjenning_lagt_ned", koder, s["orgnr"])
            if "ingen_elever" in koder:
                self.assertTrue(s["grunnskole"] and not s["videregaende"] and not s["elevtall_nsr"], s["orgnr"])
            # Flagg som NSR ikke har felt for, kan bare komme fra navnet.
            for f in s["flagg"]:
                if f["kode"] in ("nettskole", "fengselsundervisning", "sykehusskole"):
                    self.assertEqual(f["kilde"], "navn", s["orgnr"])
                if f["kode"] in ("utland", "godkjenning_lagt_ned", "ingen_elever", "privatskole_kap6a", "fylkeskommunal_grunnskole"):
                    self.assertEqual(f["kilde"], "nsr", s["orgnr"])
        brukt = Counter(f["kode"] for s in self.skoler for f in s["flagg"])
        self.assertEqual(set(brukt), set(lr.FLAGG), "hvert flagg skal være i bruk på minst én skole")
        self.assertEqual(brukt["godkjenning_lagt_ned"], 1)
        self.assertEqual(brukt["utland"], 12)

    def test_utenfor(self):
        utenfor = self.skolefil["utenfor"]
        self.assertEqual(len(utenfor), FASIT["utenfor"])
        self.assertEqual([u["orgnr"] for u in utenfor], sorted(u["orgnr"] for u in utenfor))
        for u in utenfor:
            self.assertEqual(list(u), SKOLEFELT, u.get("orgnr"))
            self.assertRegex(u["orgnr"], r"^\d{9}$")
            koder = {k["kode"] for k in u["kategorier"]}
            self.assertIn("32", koder, u["orgnr"])
            self.assertFalse(koder & {"1", "2"}, u["orgnr"])
            self.assertFalse(u["grunnskole"] or u["videregaende"], u["orgnr"])
            self.assertFalse(u["utland"] or u["svalbard"], u["orgnr"])
            self.assertIn(u["eierform"], ("O", "P"), u["orgnr"])
            self.assertNotIn(u["orgnr"], self.etter_nr)
            self.assertIn(u["kommune"], self.kommuner, u["orgnr"])
            self.assertEqual(self.kommuner[u["kommune"]]["fylke"], u["fylke"], u["orgnr"])
            self.assertIsNone(self.kommuner[u["kommune"]]["merke"], u["orgnr"])
            self.assertEqual([f["kode"] for f in u["flagg"]], [k for k in lr.FLAGG if k in {f["kode"] for f in u["flagg"]}])
        # Alle 67 er spesialskoler i NSR, og 8 av dem står med koordinat 0,0 (135 av 3 316 i målerapporten).
        self.assertEqual(sum(u["spesialskole"] for u in utenfor), FASIT["utenfor"])
        self.assertEqual(sum(1 for u in utenfor if u["pos"] is None), 8)
        self.assertEqual(self.skolefil["kilde"]["lest"]["enkeltoppslag"], 3316)

    def test_ikke_aktive(self):
        # Kontrollens funn 3: tall kan stå på en skole som ikke lenger er aktiv. Listen gir navn, nivå og sted.
        ia = self.ikke_aktive
        self.assertEqual(len(ia), FASIT["ikke_aktive"])
        numre = [u["orgnr"] for u in ia]
        self.assertEqual(numre, sorted(set(numre)), "ikke sortert, eller samme nummer to ganger")
        i_bruk = set(self.etter_nr) | {u["orgnr"] for u in self.skolefil["utenfor"]}
        self.assertFalse(set(numre) & i_bruk, "en enhet står både som aktiv og ikke aktiv")
        gamle = self.kommunefil["gamle"]
        for u in ia:
            self.assertEqual(list(u), IKKE_AKTIV_FELT, u.get("orgnr"))
            self.assertTrue(ORGNR.fullmatch(u["orgnr"]), u["orgnr"])
            self.assertTrue(u["navn"] is None or (u["navn"] and u["navn"] == u["navn"].strip()), u["orgnr"])
            for felt in ("grunnskole", "videregaende", "spesialskole"):
                self.assertIsInstance(u[felt], bool, u["orgnr"])
            self.assertTrue(u["kommune"] is None or re.fullmatch(r"\d{4}", u["kommune"]), u["orgnr"])
            self.assertTrue(u["fylke"] is None or re.fullmatch(r"\d{2}", u["fylke"]), u["orgnr"])
        self.assertEqual(sum(u["grunnskole"] for u in ia), FASIT["ikke_aktive_grunnskole"])
        self.assertEqual(sum(u["videregaende"] for u in ia), FASIT["ikke_aktive_videregaende"])
        self.assertEqual(sum(1 for u in ia if u["navn"] is None), 0)
        # Kommunen er den enhetslisten har, og kan være et nummer som har gått ut.
        dagens = sum(1 for u in ia if u["kommune"] in self.kommuner)
        utgaatt = sum(1 for u in ia if u["kommune"] in gamle)
        self.assertEqual((dagens, utgaatt, len(ia) - dagens - utgaatt), (448, 889, 149))
        self.assertIn("1 486 enheter er ikke lenger aktive i NSR", self.tekst["rapport"])

    def test_ikke_aktive_er_de_enhetslisten_har(self):
        try:
            raa = lr.Raa("nsr")
        except lr.LeseFeil:
            self.skipTest("raadata/nsr finnes ikke")
        liste, side = {}, 1
        while True:
            svar = raa.json(f"enheter_side{side:02d}.json")
            liste.update({p["Organisasjonsnummer"]: p for p in svar["EnhetListe"]})
            if side >= svar["AntallSider"]:
                break
            side += 1
        kat = {o: {k["Id"] for k in p["Skolekategorier"] or []} for o, p in liste.items()}
        ventet = sorted(o for o, p in liste.items() if not p["ErAktiv"] and kat[o] & {"1", "2", "32"})
        self.assertEqual([u["orgnr"] for u in self.ikke_aktive], ventet)
        for u in self.ikke_aktive:
            post = liste[u["orgnr"]]
            self.assertEqual(u["navn"], post["Navn"].strip(), u["orgnr"])
            self.assertEqual((u["grunnskole"], u["videregaende"], u["spesialskole"]),
                             ("1" in kat[u["orgnr"]], "2" in kat[u["orgnr"]], "12" in kat[u["orgnr"]]), u["orgnr"])
            self.assertEqual((u["kommune"], u["fylke"]), (post["Kommunenummer"], post["Fylkesnummer"]), u["orgnr"])
        # Enheter som ikke er aktive og bare har kategori 4 (Privat eiet), er med vilje ikke med.
        bare_4 = {o for o, p in liste.items() if not p["ErAktiv"] and "4" in kat[o] and not kat[o] & {"1", "2", "32"}}
        self.assertEqual(len(bare_4), 3057)
        self.assertFalse(bare_4 & {u["orgnr"] for u in self.ikke_aktive})
        alle_i_filen = {s["orgnr"] for s in self.alle} | {u["orgnr"] for u in self.ikke_aktive}
        self.assertFalse(bare_4 & alle_i_filen)

    # --- personvern

    def test_ingen_krollalfa(self):
        for navn, tekst in self.tekst.items():
            self.assertNotIn(ALFA, tekst, f"krøllalfa i {FILER[navn]}")
            self.assertNotIn("%40", tekst, f"kodet krøllalfa i {FILER[navn]}")
        for navn, innhold in (("skoler", self.skolefil), ("kommuner", self.kommunefil), ("fylker", self.fylkefil)):
            self.assertEqual(lr.finn_krollalfa(innhold), [], navn)

    def test_ingen_telefonnumre_eller_co(self):
        for s in self.alle:
            adr = s["adr"] or {}
            for felt, verdi in (("navn", s["navn"]), ("gate", adr.get("gate")), ("sted", adr.get("sted")),
                                ("eier", (s["eier"] or {}).get("navn"))):
                if verdi:
                    self.assertIsNone(TELEFON.search(verdi), f"{s['orgnr']}: noe som ligner et telefonnummer i {felt}")
                    self.assertIsNone(CO.search(verdi), f"{s['orgnr']}: c/o eller v/ i {felt}")
        for u in self.ikke_aktive:
            if u["navn"]:
                self.assertIsNone(TELEFON.search(u["navn"]), f"{u['orgnr']}: noe som ligner et telefonnummer i navnet")
                self.assertIsNone(CO.search(u["navn"]), f"{u['orgnr']}: c/o eller v/ i navnet")

    def test_ledd_uten_siffer_er_gjennomlest(self):
        # Kontrollens funn 6. Regelen om personledd kjenner bare ordene i ADRESSEMARKORER. Et navn uten et
        # slikt ord foran ville stått som et ledd uten husnummer, så hvert slikt ledd må være lest.
        # Meldingene oppgir bare organisasjonsnummer, aldri adressen.
        funnet = {}
        for s in self.alle:
            ledd = lr.ledd_uten_siffer((s["adr"] or {}).get("gate"))
            if ledd:
                funnet[s["orgnr"]] = hashlib.sha256("|".join(ledd).encode("utf-8")).hexdigest()[:12]
        nye = sorted(set(funnet) - set(GJENNOMLEST_UTEN_SIFFER))
        self.assertEqual(nye, [], "gateadresse med et ledd uten siffer som ikke er lest. Les adressen i skoler.json")
        endret = sorted(nr for nr in funnet if funnet[nr] != GJENNOMLEST_UTEN_SIFFER[nr])
        self.assertEqual(endret, [], "gateadresse uten siffer er endret siden den ble lest. Les den på nytt")
        borte = sorted(set(GJENNOMLEST_UTEN_SIFFER) - set(funnet))
        self.assertEqual(borte, [], "står i listen over gjennomleste adresser, men har ikke lenger et ledd uten siffer")
        # Rapporten lister de samme enhetene blant skolene.
        linje = next(l for l in self.tekst["rapport"].split("\n") if l.startswith("Gateadresser med et ledd uten siffer"))
        i_rapporten = re.findall(r"\b(?:\d{9}|U\d{8})\b", linje)
        self.assertEqual(i_rapporten, sorted(nr for nr in funnet if nr in self.etter_nr))

    def test_adresser_med_personnavn_er_tatt_bort(self):
        # Besøksadressen til disse to var i sin helhet et ledd med «c/o» eller «v/».
        for nr in ("930575712", "974595443"):
            self.assertIsNotNone(self.etter_nr[nr]["adr"], nr)
            self.assertIsNone(self.etter_nr[nr]["adr"]["gate"], nr)
        # Én gateadresse i dataene begynner med en tittel og er et gatenavn. Den skal stå.
        self.assertRegex(self.etter_nr["977506123"]["adr"]["gate"], r"^Rektor \S+ gate \d+$")

    def test_ingen_postadresse_eller_ukjente_felt(self):
        tillatt = set(SKOLEFELT)
        for s in self.alle:
            self.assertFalse(set(s) - tillatt, s["orgnr"])
        for u in self.ikke_aktive:
            self.assertFalse(set(u) - set(IKKE_AKTIV_FELT), u["orgnr"])
        self.assertNotIn("Postboks", self.tekst["skoler"])
        self.assertNotIn("postadresse", self.tekst["skoler"].lower())

    # --- koordinat og sted

    def test_pos_er_aldri_null_komma_null(self):
        for s in self.alle:
            pos = s["pos"]
            if pos is None:
                continue
            self.assertEqual(len(pos), 2, s["orgnr"])
            bredde, lengde = pos
            self.assertIsInstance(bredde, float, s["orgnr"])
            self.assertIsInstance(lengde, float, s["orgnr"])
            self.assertFalse(bredde == 0 and lengde == 0, s["orgnr"])
            self.assertTrue(57 <= bredde <= 81 and 4 <= lengde <= 33, f"{s['orgnr']}: koordinat utenfor Norge med Svalbard")
            if s["svalbard"]:
                self.assertGreater(bredde, 74, s["orgnr"])
            else:
                self.assertLess(bredde, 72, s["orgnr"])
        self.assertNotIn('"pos": [0', self.tekst["skoler"])
        self.assertEqual(sum(1 for s in self.alle if s["pos"] is None), 143)

    def test_kommune_og_fylke_finnes(self):
        for s in self.skoler:
            if s["utland"]:
                self.assertEqual((s["kommune"], s["fylke"]), ("2599", "25"), s["orgnr"])
                self.assertFalse(s["svalbard"], s["orgnr"])
                continue
            self.assertIn(s["kommune"], self.kommuner, f"{s['orgnr']}: kommunen finnes ikke i kommuner.json")
            self.assertIn(s["fylke"], self.fylker, f"{s['orgnr']}: fylket finnes ikke i fylker.json")
            self.assertEqual(self.kommuner[s["kommune"]]["fylke"], s["fylke"], s["orgnr"])
            self.assertEqual(self.kommuner[s["kommune"]]["merke"], "svalbard" if s["svalbard"] else None, s["orgnr"])
            self.assertEqual(self.fylker[s["fylke"]]["merke"], "svalbard" if s["svalbard"] else None, s["orgnr"])
        self.assertNotIn("2599", self.kommuner)
        self.assertNotIn("25", self.fylker)

    def test_organisasjonsnumre(self):
        numre = [s["orgnr"] for s in self.skoler]
        self.assertEqual(len(numre), len(set(numre)), "samme organisasjonsnummer står to ganger")
        self.assertEqual(numre, sorted(numre), "skolene er ikke sortert på organisasjonsnummer")
        u_numre = []
        for s in self.skoler:
            if ORGNR.fullmatch(s["orgnr"]):
                continue
            # NSR gir norske skoler i utlandet uten norsk organisasjonsnummer «U» + åtte siffer.
            self.assertTrue(UNR.fullmatch(s["orgnr"]) and s["utland"], f"{s['orgnr']}: ikke ni siffer")
            u_numre.append(s["orgnr"])
        self.assertEqual(len(u_numre), 8)
        for s in self.skoler:
            if s["eier"]:
                self.assertRegex(s["eier"]["orgnr"], r"^\d{9}$", s["orgnr"])

    # --- kontrolltall

    def test_kontrolltall_skoler(self):
        s = self.skoler
        tall = {
            "skoler": len(s),
            "grunnskoler": sum(x["grunnskole"] for x in s),
            "grunnskoler_offentlige": sum(x["grunnskole"] and x["eierform"] == "O" for x in s),
            "grunnskoler_private": sum(x["grunnskole"] and x["eierform"] == "P" for x in s),
            "videregaende": sum(x["videregaende"] for x in s),
            "videregaende_offentlige": sum(x["videregaende"] and x["eierform"] == "O" for x in s),
            "videregaende_private": sum(x["videregaende"] and x["eierform"] == "P" for x in s),
            "begge": sum(x["grunnskole"] and x["videregaende"] for x in s),
            "grunnskoler_med_elevtall": sum(x["grunnskole"] and x["elevtall_nsr"] is not None for x in s),
            "videregaende_med_elevtall": sum(x["videregaende"] and x["elevtall_nsr"] is not None for x in s),
            # Koordinat 0,0 i NSR. De åtte skolene med U-nummer har en koordinat i utlandet. Den er
            # også satt til null, men teller ikke som 0,0.
            "grunnskoler_uten_koordinat_i_nsr": sum(x["grunnskole"] and x["pos"] is None and not UNR.fullmatch(x["orgnr"]) for x in s),
            "videregaende_uten_koordinat_i_nsr": sum(x["videregaende"] and x["pos"] is None and not UNR.fullmatch(x["orgnr"]) for x in s),
        }
        self.assertEqual(tall, {k: FASIT[k] for k in tall})
        self.assertEqual(sum(1 for x in s if x["pos"] is None), 135)
        self.assertEqual(sum(1 for x in s if x["pos"] is None and UNR.fullmatch(x["orgnr"])), 8)
        self.assertIn("| – står som 0,0 i NSR | 127 |", self.tekst["rapport"])
        self.assertIn("| – utenfor Norge med Svalbard | 8 |", self.tekst["rapport"])

    def test_navngitte_skoler(self):
        ris = self.etter_nr["974590824"]
        self.assertEqual(ris["navn"], "Ris skole")
        self.assertEqual((ris["kommune"], ris["fylke"], ris["eierform"]), ("0301", "03", "O"))
        self.assertEqual(self.kommuner["0301"]["navn"], "Oslo")
        self.assertTrue(ris["grunnskole"] and not ris["videregaende"])
        self.assertEqual(ris["trinn"], {"fra": 8, "til": 10, "gs": [8, 10], "vgs": None})
        self.assertEqual(ris["eier"]["navn"], "Oslo kommune")
        self.assertEqual(ris["adr"]["sted"], "OSLO")
        self.assertTrue(59.8 < ris["pos"][0] < 60.1 and 10.5 < ris["pos"][1] < 11.0)
        self.assertRegex(ris["nett"], r"^https://")
        self.assertEqual(ris["flagg"], [])

        utsira = self.etter_nr["975274926"]
        self.assertEqual(utsira["navn"], "Utsira skole")
        self.assertEqual((utsira["kommune"], utsira["fylke"]), ("1151", "11"))
        self.assertEqual(self.kommuner["1151"]["navn"], "Utsira")
        self.assertEqual(utsira["trinn"]["gs"], [1, 10])
        self.assertTrue(59.2 < utsira["pos"][0] < 59.4 and 4.8 < utsira["pos"][1] < 5.0)

        longyearbyen = [x for x in self.skoler if x["navn"].startswith("Longyearbyen skole")]
        self.assertEqual(sorted(x["orgnr"] for x in longyearbyen), ["929440706", "974795655"])
        for x in longyearbyen:
            self.assertTrue(x["svalbard"] and not x["utland"], x["orgnr"])
            self.assertEqual((x["kommune"], x["fylke"]), ("2100", "21"), x["orgnr"])
            self.assertGreater(x["pos"][0], 78, x["orgnr"])
        self.assertEqual([x["orgnr"] for x in self.skoler if x["svalbard"]], ["929440706", "974795655"])
        grunnskolen = self.etter_nr["974795655"]
        self.assertTrue(grunnskolen["grunnskole"] and grunnskolen["videregaende"])
        self.assertEqual(grunnskolen["trinn"], {"fra": 1, "til": 13, "gs": [1, 10], "vgs": [11, 13]})

    def test_navn_er_som_i_kilden(self):
        # Flerspråklige navn og nynorsk skal stå som NSR skriver dem.
        navn = {s["navn"] for s in self.skoler}
        self.assertTrue(any("skuvla" in n.lower() for n in navn), "fant ingen samiske skolenavn")
        self.assertTrue(any("vidaregåande skule" in n for n in navn))
        for s in self.skoler:
            self.assertNotIn("  ", s["navn"], s["orgnr"])

    # --- kommuner og fylker

    def test_kommuner(self):
        liste = self.kommunefil["kommuner"]
        self.assertEqual([k["nr"] for k in liste], sorted(k["nr"] for k in liste))
        self.assertEqual(len(liste), len(self.kommuner), "samme kommunenummer står to ganger")
        vanlige = [k for k in liste if k["merke"] is None]
        self.assertEqual(len(vanlige), FASIT["kommuner"])
        self.assertEqual([(k["nr"], k["merke"], k["fylke"]) for k in liste if k["merke"] is not None], [("2100", "svalbard", "21")])
        for k in liste:
            self.assertEqual(list(k), ["nr", "navn", "andreNavn", "fylke", "kostragruppe", "merke"], k.get("nr"))
            self.assertRegex(k["nr"], r"^\d{4}$")
            self.assertTrue(k["navn"] and k["navn"] == k["navn"].strip(), k["nr"])
            self.assertEqual(k["nr"][:2], k["fylke"], k["nr"])
            self.assertIn(k["fylke"], self.fylker, k["nr"])
            for a in k["andreNavn"]:
                self.assertEqual(list(a), ["navn", "sprak"], k["nr"])
                self.assertIn(a["sprak"], ("nordsamisk", "sørsamisk", "lulesamisk", "kvensk"), k["nr"])
                self.assertTrue(a["navn"] and a["navn"] != k["navn"], k["nr"])
        for k in vanlige:
            self.assertEqual(list(k["kostragruppe"]), ["kode", "navn"], k["nr"])
            self.assertIs(type(k["kostragruppe"]["kode"]), int, k["nr"])
            self.assertEqual(k["kostragruppe"]["navn"], f"KOSTRA-gruppe {k['kostragruppe']['kode']}", k["nr"])
        self.assertEqual(len({k["kostragruppe"]["kode"] for k in vanlige}), FASIT["kostragrupper"])
        self.assertEqual(self.kommuner["0301"]["kostragruppe"]["kode"], 13)
        # Hvert fylke har minst én kommune, og Oslo har én.
        per_fylke = Counter(k["fylke"] for k in vanlige)
        self.assertEqual(set(per_fylke), {f for f, post in self.fylker.items() if post["merke"] is None})
        self.assertEqual(per_fylke["03"], 1)
        # Samiske og kvenske navn er med.
        self.assertIn({"navn": "Guovdageaidnu", "sprak": "nordsamisk"}, self.kommuner["5612"]["andreNavn"])
        self.assertEqual(self.kommuner["5612"]["navn"], "Kautokeino")
        self.assertGreaterEqual(sum(1 for k in vanlige if k["andreNavn"]), 20)

    def test_gamle_kommuner(self):
        gamle = self.kommunefil["gamle"]
        dagens = {nr for nr, k in self.kommuner.items() if k["merke"] is None}
        self.assertEqual(list(gamle), sorted(gamle))
        for nr, g in gamle.items():
            self.assertRegex(nr, r"^\d{4}$")
            self.assertNotIn(nr, self.kommuner, f"{nr} er både gammelt og gjeldende")
            self.assertEqual(list(g), ["navn", "gyldig_til", "neste", "til", "type"], nr)
            self.assertTrue(g["navn"], nr)
            self.assertRegex(g["gyldig_til"], r"^\d{4}-12-31$", nr)
            self.assertGreaterEqual(g["gyldig_til"], "2018-12-31", nr)
            self.assertTrue(g["til"] and g["til"] == sorted(set(g["til"])), nr)
            self.assertTrue(g["neste"] and g["neste"] == sorted(set(g["neste"])), nr)
            self.assertLessEqual(set(g["til"]), dagens, f"{nr} ender i et nummer som ikke er en kommune i dag")
            for neste in g["neste"]:
                self.assertTrue(neste in dagens or neste in gamle, f"{nr}: neste {neste} er ukjent")
            self.assertIn(g["type"], ("en-til-en", "delt", "sammenslaatt"), nr)
            self.assertEqual(g["type"] == "delt", len(g["til"]) > 1, nr)
        self.assertEqual(gamle["1507"]["til"], ["1508", "1580"])
        self.assertEqual(gamle["1507"]["type"], "delt")
        self.assertEqual(gamle["1507"]["gyldig_til"], "2023-12-31")
        # Halden: 0101 til 2019, 3001 til 2023, 3101 i dag.
        self.assertEqual(gamle["0101"], {"navn": "Halden", "gyldig_til": "2019-12-31", "neste": ["3001"], "til": ["3101"],
                                         "type": "en-til-en"})
        self.assertEqual(gamle["3001"]["til"], ["3101"])
        self.assertEqual(self.kommuner["3101"]["navn"], "Halden")
        # Moss og Rygge ble slått sammen i 2020.
        self.assertEqual((gamle["0104"]["type"], gamle["0136"]["type"]), ("sammenslaatt", "sammenslaatt"))
        self.assertEqual(gamle["0104"]["til"], gamle["0136"]["til"])
        # Alle kommunene i de tre storfylkene som ble delt i 2024, fikk nytt nummer.
        i_2024 = [nr for nr, g in gamle.items() if g["gyldig_til"] == "2023-12-31"]
        self.assertEqual(len(i_2024), 114)
        self.assertEqual({nr[:2] for nr in i_2024}, {"15", "30", "38", "54"})

    def test_fylker(self):
        liste = self.fylkefil["fylker"]
        self.assertEqual([f["nr"] for f in liste], sorted(f["nr"] for f in liste))
        vanlige = [f for f in liste if f["merke"] is None]
        self.assertEqual(len(vanlige), FASIT["fylker"])
        self.assertEqual([f["nr"] for f in vanlige],
                         ["03", "11", "15", "18", "31", "32", "33", "34", "39", "40", "42", "46", "50", "55", "56"])
        self.assertEqual([(f["nr"], f["merke"]) for f in liste if f["merke"] is not None], [("21", "svalbard")])
        for f in liste:
            self.assertEqual(list(f), ["nr", "navn", "andreNavn", "merke"], f.get("nr"))
            self.assertTrue(f["navn"] and " - " not in f["navn"], f["nr"])
            for a in f["andreNavn"]:
                self.assertEqual(list(a), ["navn", "sprak"], f["nr"])
                self.assertTrue(a["navn"], f["nr"])
        self.assertEqual(self.fylker["03"]["navn"], "Oslo")
        self.assertEqual(self.fylker["55"]["navn"], "Troms")
        self.assertEqual([a["navn"] for a in self.fylker["55"]["andreNavn"]], ["Romsa", "Tromssa"])

    def test_gamle_fylker(self):
        gamle = self.fylkefil["gamle"]
        dagens = {nr for nr, f in self.fylker.items() if f["merke"] is None}
        for nr, g in gamle.items():
            self.assertRegex(nr, r"^\d{2}$")
            self.assertNotIn(nr, self.fylker)
            self.assertEqual(list(g), ["navn", "gyldig_til", "neste", "til", "type"], nr)
            self.assertRegex(g["gyldig_til"], DATO, nr)
            self.assertTrue(g["til"] and set(g["til"]) <= dagens, nr)
            self.assertIn(g["type"], ("en-til-en", "delt", "sammenslaatt"), nr)
            self.assertEqual(g["type"] == "delt", len(g["til"]) > 1, nr)
        self.assertEqual(gamle["30"], {"navn": "Viken", "gyldig_til": "2023-12-31", "neste": ["31", "32", "33"],
                                       "til": ["31", "32", "33"], "type": "delt"})
        self.assertEqual((gamle["38"]["til"], gamle["38"]["type"]), (["39", "40"], "delt"))
        self.assertEqual((gamle["54"]["til"], gamle["54"]["type"]), (["55", "56"], "delt"))
        self.assertEqual(gamle["38"]["navn"], "Vestfold og Telemark")
        self.assertEqual((gamle["04"]["til"], gamle["04"]["type"]), (["34"], "sammenslaatt"))
        self.assertEqual((gamle["16"]["til"], gamle["17"]["til"]), (["50"], ["50"]))
        for nr in ("01", "02", "04", "05", "06", "07", "08", "09", "10", "12", "14", "16", "17", "19", "20", "30", "38", "54"):
            self.assertIn(nr, gamle)
        # Alle gamle kommunenumre har et fylke som finnes, i dag eller blant de gamle.
        for nr in self.kommunefil["gamle"]:
            self.assertTrue(nr[:2] in dagens or nr[:2] in gamle, nr)

    def test_gamle_kommunekoder_i_elevundersokelsen(self):
        koder = lr.les_eu_kommunekoder()
        if koder is None:
            self.skipTest("råfilene for Elevundersøkelsens deltakelsestabell finnes ikke")
        gamle = self.kommunefil["gamle"]
        # 0000 står på radene for landet og fylkene og er ikke en kommunekode. 2599 står på de norske skolene i utlandet.
        rapport = self.tekst["rapport"]
        for aar, sett in koder.items():
            self.assertNotIn("0000", sett, aar)
            # Kontrollens funn 13: tabellen i rapporten telte samlekoden med.
            self.assertRegex(rapport, rf"(?m)^\| {aar} \| {len(sett)} \| \d+ \| \d+ \| \d+ \| ")
        self.assertEqual({aar: len(sett) for aar, sett in koder.items()},
                         {"2021-22": 354, "2022-23": 356, "2023-24": 357, "2024-25": 357, "2025-26": 351, "2026-27": 356})
        self.assertIn("Av de delte kommunenumrene forekommer bare 1507 i Elevundersøkelsen.", rapport)
        for aar in ("2021-22", "2022-23"):
            ukjente = sorted(k for k in koder[aar] if k not in self.kommuner and k not in gamle and k not in ("0000", "2599"))
            self.assertEqual(ukjente, [], f"{aar}: kommunekoder uten oppslag")
            utgaatte = sorted(k for k in koder[aar] if k in gamle)
            self.assertEqual(len(utgaatte), FASIT["eu_gamle_kommunekoder"][aar], aar)
            typer = Counter(gamle[k]["type"] for k in utgaatte)
            self.assertEqual(typer["en-til-en"], FASIT["eu_en_til_en"][aar], aar)
            self.assertEqual([k for k in utgaatte if gamle[k]["type"] != "en-til-en"], ["1507"], aar)
        self.assertEqual(gamle["1507"]["til"], ["1508", "1580"])

    def test_skolene_i_elevundersokelsen_mot_registeret(self):
        # Kontrollens funn 3, 4, 5 og 7. Leseren teller, rapporten sier det, og tallene er kontrollørens.
        eu = lr.les_eu_deltakelse()
        if eu is None:
            self.skipTest("råfilene for Elevundersøkelsens deltakelsestabeller finnes ikke")
        self.assertEqual(sorted(eu), ["grunnskole", "videregaende"])
        i_skoler = set(self.etter_nr)
        utenfor = {u["orgnr"] for u in self.skolefil["utenfor"]}
        ikke_aktive = {u["orgnr"] for u in self.ikke_aktive}
        gamle_k, gamle_f = self.kommunefil["gamle"], self.fylkefil["gamle"]

        def i_dag(koder, gamle):
            return {ny for k in koder for ny in (gamle[k]["til"] if k in gamle else [k])}

        annet_nivaa, annet_sted, u_numre, uten_post = {}, set(), {}, set()
        for nivaa, per_aar in eu.items():
            self.assertEqual({aar: len(post["skoler"]) for aar, post in per_aar.items()}, FASIT["eu_skoler"][nivaa], nivaa)
            for aar, post in per_aar.items():
                med_rad = set(post["skoler"])
                rest = med_rad - i_skoler - utenfor
                # Alt som ikke er i skoler eller utenfor, og som har kategori 1, 2 eller 32, står i ikke_aktive.
                self.assertEqual(len(rest & ikke_aktive) + len(rest - ikke_aktive), len(rest))
                uten_post |= rest - ikke_aktive
                for nr in med_rad & i_skoler:
                    s = self.etter_nr[nr]
                    if not s[nivaa]:
                        annet_nivaa.setdefault(nivaa, set()).add(nr)
                    sted = post["skoler"][nr]
                    if sted["kommune"] and s["kommune"] not in i_dag(sted["kommune"], gamle_k):
                        annet_sted.add(nr)
                    if s["fylke"] not in i_dag(sted["fylke"], gamle_f):
                        annet_sted.add(nr)
                u_numre.setdefault(nivaa, set()).update(nr for nr in med_rad if not ORGNR.fullmatch(nr))
        self.assertEqual(sorted(annet_nivaa.get("grunnskole", ())), EU_ANNET_NIVAA)
        self.assertEqual(sorted(annet_nivaa.get("videregaende", ())), [])
        self.assertEqual(sorted(annet_sted), EU_ANNET_STED)
        self.assertEqual((len(u_numre["grunnskole"]), len(u_numre["videregaende"])), (9, 3))
        self.assertEqual(sorted((u_numre["grunnskole"] | u_numre["videregaende"]) - i_skoler), ["U90099020"])
        rapport = self.tekst["rapport"]
        self.assertIn("grunnskole: 7 (" + ", ".join(EU_ANNET_NIVAA) + "); videregående: 0", rapport)
        self.assertIn("5 skoler står i en annen kommune eller et annet fylke i Elevundersøkelsen enn i NSR i dag", rapport)
        for nr in EU_ANNET_STED:
            self.assertIn(nr + " (", rapport)
        self.assertIn("9 U-numre rad i tabellen for grunnskole og 3 U-numre rad i tabellen for videregående", rapport)
        for nivaa, navn in (("grunnskole", "grunnskole"), ("videregaende", "videregående")):
            self.assertIn(f"{navn} " + ", ".join(f"{antall} i {aar}" for aar, antall in FASIT["eu_ikke_aktive"][nivaa].items()), rapport)
        # 129 enheter i Elevundersøkelsen er ikke aktive i NSR i dag. 120 står i ikke_aktive, og de 9 andre
        # (uten kategori 1, 2 eller 32) er de samme som rapporten lister.
        ikke_i_nsr_i_dag = {nr for per_aar in eu.values() for post in per_aar.values() for nr in post["skoler"]} - i_skoler - utenfor
        self.assertEqual(len(ikke_i_nsr_i_dag & ikke_aktive), 120)
        self.assertIn("Over alle år er det 129 enheter. 120 av dem står i `ikke_aktive`", rapport)

    # --- rapporten

    def test_rapporten(self):
        rapport = self.tekst["rapport"]
        for overskrift in ("# Mellomlager: register", "## Antall skoler", "## Flagg", "## Det som mangler",
                           "## Skoler som er både grunnskole og videregående", "## Enheter i relasjoner",
                           "## Kommuner og fylker", "## Enheter utenfor registeret", "## Forbehold ved feltene",
                           "## Kontroller", "## Det som ikke stemte"):
            self.assertIn(overskrift, rapport)
        # Kontrollens funn 13: radene for gateadresse og postnummer teller bare skoler som har en adresse.
        uten_gate = sum(1 for s in self.skoler if s["adr"] is not None and s["adr"]["gate"] is None)
        uten_postnr = sum(1 for s in self.skoler if s["adr"] is not None and s["adr"]["postnr"] is None)
        self.assertRegex(rapport, rf"\| Gateadresse \(adr\.gate er null\) \| {uten_gate} \|")
        self.assertRegex(rapport, rf"\| Postnummer \| {uten_postnr} \|")
        self.assertIn("Skoler helt uten adresse står i raden over (971833793).", rapport)
        # Funn 9, 10 og 12: det leseren ikke retter, skal stå i rapporten.
        self.assertIn("60 navn deles av 132 skoler i alt.", rapport)
        self.assertIn("3 skoler deler navn med en annen skole i samme kommune (874573892, 974573997, 974574047)", rapport)
        self.assertIn("Karakteristikk som ikke er tatt med (U90099004, U90099008, U90099015)", rapport)
        self.assertIn("Flaggene er en nedre grense", rapport)
        self.assertIn("27 av kommunenavnene er satt sammen av flere språk", rapport)
        self.assertIn("996639924 står i kommune 2599 (utlandet) uten kategori 14", rapport)
        self.assertIn("| Grunnskole (kategori 1) | 2 726 | 2 432 | 294 |", rapport)
        self.assertIn("| Videregående (kategori 2) | 569 | 424 | 145 |", rapport)
        self.assertNotIn("| AVVIK |", rapport, "en kontroll i rapporten har avvik")
        self.assertIsNone(TELEFON.search(re.sub(r"\b[0-9U]\d{8}\b", "", rapport)), "noe som ligner et telefonnummer i rapporten")
        self.assertIsNone(CO.search(rapport.replace("«c/o»", "").replace("«v/»", "")))
        # Tallene i rapporten er de samme som i filen.
        for kode in lr.FLAGG:
            antall = sum(1 for s in self.skoler if any(f["kode"] == kode for f in s["flagg"]))
            self.assertRegex(rapport, rf"\| {kode} \| [^|]+ \| {antall} \|")


class TestLeseren(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if not (lr.RAA / "nsr" / "manifest.jsonl").exists() or not (lr.RAA / "kommuner" / "manifest.jsonl").exists():
            raise unittest.SkipTest("raadata/ finnes ikke, så leseren kan ikke kjøres")
        cls.forste, cls.oppsummering = lr.lag_filer()
        cls.andre, _ = lr.lag_filer()

    def test_to_kjoringer_gir_like_byte(self):
        self.assertEqual(sorted(self.forste), ["rapport/register.md", "register/fylker.json", "register/kommuner.json",
                                               "register/skoler.json"])
        for sti in self.forste:
            self.assertEqual(hashlib.sha256(self.forste[sti].encode("utf-8")).hexdigest(),
                             hashlib.sha256(self.andre[sti].encode("utf-8")).hexdigest(), sti)

    def test_filene_paa_disk_er_de_leseren_gir(self):
        for sti, tekst in self.forste.items():
            paa_disk = MELLOM / sti
            self.assertTrue(paa_disk.exists(), f"{paa_disk} mangler. {KJOR_FORST}")
            self.assertEqual(paa_disk.read_bytes(), tekst.encode("utf-8"), f"{paa_disk} er ikke den leseren gir nå. {KJOR_FORST}")

    def test_ingen_kontroll_har_avvik(self):
        self.assertEqual(self.oppsummering["kontroller_med_avvik"], [])
        self.assertEqual(self.oppsummering["skoler"], FASIT["skoler"])

    def test_ingen_dato_for_kjoringen(self):
        # Alle tidspunkt i filene kommer fra manifestet eller fra NSR, ikke fra klokken.
        manifesttider = set()
        for kilde in ("nsr", "kommuner"):
            for linje in (lr.RAA / kilde / "manifest.jsonl").read_text(encoding="utf-8").splitlines():
                if linje.strip():
                    manifesttider.add(json.loads(linje)["hentet"])
        for sti, tekst in self.forste.items():
            for tid in re.findall(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", tekst):
                self.assertIn(tid, manifesttider, sti)

    def test_kommandolinjen_skriver_de_samme_filene(self):
        with tempfile.TemporaryDirectory() as mappe:
            import contextlib
            import io
            ut = io.StringIO()
            with contextlib.redirect_stdout(ut):
                kode = lr.main(["--ut", mappe])
            self.assertEqual(kode, 0, ut.getvalue())
            for sti, tekst in self.forste.items():
                self.assertEqual((Path(mappe) / sti).read_bytes(), tekst.encode("utf-8"), sti)
            self.assertEqual(sorted(p.name for p in Path(mappe).rglob("*") if p.is_file()),
                             ["fylker.json", "kommuner.json", "register.md", "skoler.json"])

    def test_stopper_uten_aa_skrive_naar_krollalfa_slipper_gjennom(self):
        # Later som om en e-postadresse slapp gjennom i ett felt. Da skal ingenting skrives.
        import contextlib
        import io
        ekte = {"lag_nett": lr.lag_nett, "lag_adresse": lr.lag_adresse}
        forsok = {
            "lag_nett": lambda raa: ("https://www.eksempelvik.no/?til=kari" + ALFA + "eksempelvik.no", None),
            "lag_adresse": lambda beliggenhet: ({"gate": "kari" + ALFA + "eksempelvik.no", "postnr": None, "sted": None,
                                                 "land": None}, False),
        }
        for navn, falsk in forsok.items():
            with tempfile.TemporaryDirectory() as ut:
                feil = io.StringIO()
                setattr(lr, navn, falsk)
                try:
                    with contextlib.redirect_stderr(feil), contextlib.redirect_stdout(io.StringIO()):
                        kode = lr.main(["--ut", ut])
                finally:
                    setattr(lr, navn, ekte[navn])
                self.assertEqual(kode, 1, navn)
                self.assertIn("STOPPET", feil.getvalue(), navn)
                self.assertIn("krøllalfa", feil.getvalue(), navn)
                self.assertNotIn(ALFA, feil.getvalue(), navn)
                self.assertNotIn("kari", feil.getvalue(), navn)
                self.assertEqual(list(Path(ut).rglob("*")), [], navn)

    def test_stopper_naar_krollalfa_staar_i_listen_over_ikke_aktive(self):
        # Navnene under ikke_aktive kommer fra enhetslisten og går ikke gjennom lag_skole. Stoppet må gjelde dem også.
        import contextlib
        import io
        ekte = lr.les_nsr

        def falsk(rot=None):
            nsr = ekte(rot)
            nsr["ikke_aktive"][0]["navn"] = "Eksempel skole kari" + ALFA + "eksempelvik.no"
            return nsr

        with tempfile.TemporaryDirectory() as ut:
            feil = io.StringIO()
            lr.les_nsr = falsk
            try:
                with contextlib.redirect_stderr(feil), contextlib.redirect_stdout(io.StringIO()):
                    kode = lr.main(["--ut", ut])
            finally:
                lr.les_nsr = ekte
            self.assertEqual(kode, 1)
            self.assertIn("STOPPET", feil.getvalue())
            self.assertIn("krøllalfa", feil.getvalue())
            self.assertIn("ikke_aktive", feil.getvalue())
            self.assertNotIn(ALFA, feil.getvalue())
            self.assertNotIn("kari", feil.getvalue())
            self.assertEqual(list(Path(ut).rglob("*")), [])

    def test_stopper_uten_aa_skrive_naar_raadata_mangler(self):
        with tempfile.TemporaryDirectory() as tom, tempfile.TemporaryDirectory() as ut:
            import contextlib
            import io
            feil = io.StringIO()
            with contextlib.redirect_stderr(feil), contextlib.redirect_stdout(io.StringIO()):
                kode = lr.main(["--ut", ut, "--raa", tom])
            self.assertEqual(kode, 1)
            self.assertIn("STOPPET", feil.getvalue())
            self.assertEqual(list(Path(ut).rglob("*")), [])


if __name__ == "__main__":
    unittest.main(verbosity=1)
