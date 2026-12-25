"""Tester for bygg/udircsv.py. Kjør: python3 -I kontroll/test_udircsv.py

Testene leser de konstruerte filene i kontroll/testdata/. Hver felle som er sett i de ekte
filene fra statistikkbanken, har minst én test her.
"""
import gzip
import importlib.util
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bygg import udircsv  # noqa: E402

TESTDATA = Path(__file__).resolve().parent / "testdata"


def last_generator():
    spec = importlib.util.spec_from_file_location("lag_testdata", TESTDATA / "lag_testdata.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


D = last_generator()


def les(navn):
    return udircsv.les_tabell(TESTDATA / f"{navn}.gz")


class Testfilene(unittest.TestCase):
    def test_filene_paa_disk_er_de_generatoren_lager(self):
        ventet = D.filer()
        paa_disk = {p.name[:-3] for p in TESTDATA.glob("*.gz")}
        self.assertEqual(paa_disk, set(ventet))
        for navn, data in ventet.items():
            self.assertEqual(gzip.decompress((TESTDATA / f"{navn}.gz").read_bytes()), data, navn)

    def test_formatet_er_utf16le_uten_bom_med_sep_linje(self):
        data = gzip.decompress((TESTDATA / "feller.gz").read_bytes())
        self.assertNotEqual(data[:2], b"\xff\xfe")
        self.assertTrue(data.decode("utf-16-le").startswith("sep=\t\n"))
        self.assertNotIn("\r", data.decode("utf-16-le"))
        self.assertNotIn('"', data.decode("utf-16-le"))


class Celler(unittest.TestCase):
    def tall(self, raa, ventet):
        celle = udircsv.tolk_celle(raa)
        self.assertEqual((celle.status, celle.verdi, celle.raa), ("tall", ventet, raa))
        self.assertIs(type(celle.verdi), type(ventet))

    def test_heltall_og_desimalkomma(self):
        self.tall("475", 475)
        self.tall("0", 0)
        self.tall("47,1", 47.1)
        self.tall("2,0", 2.0)
        self.tall("12,48", 12.48)

    def test_tusenskille_med_vanlig_mellomrom(self):
        self.tall("634 674", 634674)
        self.tall("1 234 567", 1234567)
        self.tall("2 178,53", 2178.53)

    def test_tusenskille_med_hardt_mellomrom(self):
        self.tall("634\u00a0674", 634674)
        self.tall("1\u202f540", 1540)
        self.tall("2\u00a0178,53", 2178.53)

    def test_negative_tall_med_mellomrom_etter_minus(self):
        self.tall("-  0,5", -0.5)
        self.tall("-  40,94", -40.94)
        self.tall("-  12", -12)
        self.tall("-0,5", -0.5)
        self.tall("\u2212\u00a00,5", -0.5)

    def test_minus_null_blir_null(self):
        celle = udircsv.tolk_celle("-  0,0")
        self.assertEqual(celle.verdi, 0.0)
        self.assertEqual(repr(celle.verdi), "0.0")

    def test_skjermet_og_tom(self):
        self.assertEqual(udircsv.tolk_celle("*"), udircsv.Celle("skjermet", None, "*"))
        self.assertEqual(udircsv.tolk_celle(""), udircsv.Celle("tom", None, ""))

    def test_bruddkolonne_er_tekst(self):
        tekst = "Eksamen var avlyst. Tallet bygger bare på standpunkt."
        self.assertEqual(udircsv.tolk_celle(tekst, brudd=True), udircsv.Celle("tekst", tekst, tekst))
        self.assertEqual(udircsv.tolk_celle("", brudd=True).status, "tom")
        # Et tall eller en stjerne i en bruddkolonne er også bare tekst.
        self.assertEqual(udircsv.tolk_celle("*", brudd=True).status, "tekst")
        self.assertEqual(udircsv.tolk_celle("12", brudd=True).verdi, "12")

    def test_ukjente_celler_stopper(self):
        for raa in ("47.1", "1,234,567", "12 34", "1 2345", "ca. 12", "-", "12 %", " 12", "12 ", " ",
                    "**", "1,", ",5", "1e3", "Ikke oppgitt", "12,5,1", "- *"):
            with self.assertRaises(udircsv.Cellefeil, msg=raa):
                udircsv.tolk_celle(raa)


class Kolonnenavn(unittest.TestCase):
    def test_aarstall_og_trinn_med_punktum_holder_seg_hele(self):
        self.assertEqual(udircsv.del_kolonnenavn(D.GSP), ("2025-26", "Alle eierformer", "Alle kjønn", "Grunnskolepoeng"))
        self.assertEqual(
            udircsv.del_kolonnenavn(D.E_1),
            ("Elever ved skolen", "2025-26", "Alle eierformer", "1.-4. årstrinn", "1. årstrinn", "Alle kjønn", "Antall"))
        self.assertEqual(
            udircsv.del_kolonnenavn("Elever ved skolen.2026-27.Alle eierformer.8.-10. årstrinn.10. årstrinn.Alle kjønn.Antall.Brudd"),
            ("Elever ved skolen", "2026-27", "Alle eierformer", "8.-10. årstrinn", "10. årstrinn", "Alle kjønn", "Antall", "Brudd"))

    def test_forkortelser_og_parenteser(self):
        self.assertEqual(
            udircsv.del_kolonnenavn(D.STUDIEPOENG),
            ("2025-26", "1.-7. årstrinn", "Norsk 1.-7. tr. - Oppfyller krav (minst 30 stp.)", "Alle eierformer", "Antall lærere"))
        self.assertEqual(
            udircsv.del_kolonnenavn(D.TETTHET),
            ("Lærertetthet (gruppestørrelse 1)", "2025-26", "Alle trinn", "Alle eierformer", "Verdi"))

    def test_toaarsperiode_og_mellomrom_foran_punktum(self):
        self.assertEqual(
            udircsv.del_kolonnenavn(D.FORVENTET),
            ("2024+2025", "Offentlig skole", "Forventede karakterpoeng", "Forventede karakterpoeng"))

    def test_kolonner_i_tabellen(self):
        t = les("feller")
        self.assertEqual([k.navn for k in t.kolonner], D.VERDIER)
        self.assertEqual([k.navn for k in t.bruddkolonner], [D.GSP_BRUDD])
        self.assertEqual(len(t.verdikolonner), 10)
        navn, deler = t.kolonne(D.E_1)
        self.assertEqual(navn, D.E_1)
        self.assertEqual(deler[3:5], ("1.-4. årstrinn", "1. årstrinn"))
        self.assertTrue(t.kolonne(D.GSP_BRUDD).brudd)
        self.assertEqual(t.kolonne(D.GSP_BRUDD).gjelder, D.GSP)
        self.assertEqual(t.brudd_for(D.GSP).navn, D.GSP_BRUDD)
        self.assertIsNone(t.brudd_for(D.E_ALT))
        self.assertEqual(t.nokkelkolonner, tuple(D.NOKLER))

    def test_finn_matcher_hele_navnet_mot_regulaert_uttrykk(self):
        t = les("feller")
        funn = t.finn(r"(?P<aar>\d{4}-\d{2})\.Alle eierformer\.Alle kjønn\.Grunnskolepoeng")
        self.assertEqual([(k.navn, m["aar"]) for k, m in funn], [(D.GSP, "2025-26"), (D.GSP_FJOR, "2024-25")])
        # Mønstrene i oppsettet har anker i begge ender. De virker uendret.
        funn = t.finn(r"^Elever ved skolen\.(?P<aar>\d{4}-\d{2})\.Alle eierformer\.(?:1\.-4\.|5\.-7\.|8\.-10\.) årstrinn\.(?P<trinn>\d{1,2})\. årstrinn\.Alle kjønn\.Antall$")
        self.assertEqual([(m["aar"], m["trinn"]) for _, m in funn], [("2025-26", "1")])
        funn = t.finn(re.compile(r"^(?P<aar>\d{4}\+\d{4})\.Offentlig skole\.Forventede karakterpoeng\s*\.Forventede karakterpoeng\s*$"))
        self.assertEqual([m["aar"] for _, m in funn], ["2024+2025"])
        # Bare hele navnet teller, og bruddkolonner er ikke med uten at det bes om.
        self.assertEqual(t.finn(r"Grunnskolepoeng"), [])
        self.assertEqual(t.finn(r".*Grunnskolepoeng.*", brudd=True)[0][0].navn, D.GSP_BRUDD)
        self.assertEqual(len(t.finn(r".*Grunnskolepoeng.*")), 2)

    def test_manglende_kolonne_gir_klar_feil_og_aldri_tom_celle(self):
        t = les("fag_grunnskole")
        self.assertTrue(t.har(D.STP_22))
        self.assertFalse(t.har(D.EKS_22))
        with self.assertRaises(udircsv.ManglerKolonne) as feil:
            t.kolonne(D.EKS_22)
        self.assertIn(D.EKS_22, str(feil.exception))
        rad = t.rad("900000001", Vurderingsfagkode="MAT0015")
        with self.assertRaises(udircsv.ManglerKolonne):
            rad[D.EKS_22]
        self.assertEqual(t.finn(r"2021-22\.Skriftlig eksamen\..*"), [])

    def test_manglende_trinnkolonne_i_videregaende(self):
        t = les("vgs")
        self.assertTrue(t.har(D.VGS_VG3))
        self.assertFalse(t.har(D.VGS_VG1))
        self.assertEqual([m["trinn"] for _, m in t.finn(r"2025-26\.(?P<trinn>Vg\d)\.Alle eierformer\.Alle kjønn\.Antall elever")], ["Vg3"])


class Enheter(unittest.TestCase):
    def test_nivaaer_med_kommunekolonne(self):
        e = udircsv.tolk_enhet
        self.assertEqual(e("1", "I"), ("I", "land", None))
        self.assertEqual(e("2", "42", fylkekode="42"), ("F42", "fylke", None))
        self.assertEqual(e("2", "30"), ("F30", "fylke", None))          # Viken beholdes
        self.assertEqual(e("3", "4203", kommunekode="4203"), ("K4203", "kommune", None))
        self.assertEqual(e("3", "0220"), ("K0220", "kommune", None))    # ledende null beholdes
        self.assertEqual(e("4", "974590824"), ("974590824", "skole", None))

    def test_nivaaer_uten_kommunekolonne(self):
        e = udircsv.tolk_enhet
        self.assertEqual(e("3", "974590824", har_kommunenivaa=False), ("974590824", "skole", None))
        self.assertEqual(e("2", "42", har_kommunenivaa=False), ("F42", "fylke", None))
        with self.assertRaises(udircsv.Formatfeil):
            e("4", "974590824", har_kommunenivaa=False)
        with self.assertRaises(udircsv.Formatfeil):
            e("3", "4203", har_kommunenivaa=False)

    def test_sentral_rad_og_fagrad_er_avvist_med_grunn(self):
        e = udircsv.tolk_enhet
        self.assertEqual(e("4", "964083266S", " Farsund kommune (SENTRALT)"), ("964083266S", "avvist", "sentralt"))
        self.assertEqual(e("4", "X900000005", "Enhet uten gyldig nummer"), ("X900000005", "avvist", "ukjent_kode"))
        self.assertEqual(e("0", "Alle"), ("Alle", "avvist", "fagrad"))

    def test_nivaa_som_ikke_passer_med_koden_stopper(self):
        e = udircsv.tolk_enhet
        for nivaa, kode, ekstra in (("1", "42", {}), ("2", "4203", {}), ("2", "I", {}), ("3", "42", {}),
                                    ("3", "974590824", {}), ("4", "4203", {}), ("4", "I", {}), ("4", "", {}),
                                    ("4", "97459082", {}), ("5", "974590824", {}), ("", "I", {}),
                                    ("2", "42", {"fylkekode": "34"}), ("3", "4203", {"kommunekode": "4204"})):
            with self.assertRaises(udircsv.Formatfeil, msg=(nivaa, kode)):
                e(nivaa, kode, **ekstra)

    def test_enheter_i_hovedfilen(self):
        t = les("feller")
        self.assertEqual(t.antall_rader, 13)
        self.assertEqual([(r.enhet, r.type) for r in t.rader], [
            ("I", "land"), ("F91", "fylke"), ("F90", "fylke"), ("K9101", "kommune"), ("K9102", "kommune"),
            ("900000001", "skole"), ("900000002", "skole"), ("900000003", "skole"), ("900000004", "skole")])
        self.assertTrue(all(r.grunn is None and r.gruppe == {} for r in t.rader))
        self.assertTrue(t.har_kommunenivaa)

    def test_sentral_rad_i_hovedfilen(self):
        t = les("feller")
        self.assertEqual(t.antall_avviste_rader, 1)
        self.assertEqual(len(t.avvist), 1)
        rad = t.avvist[0]
        self.assertEqual((rad.enhet, rad.type, rad.grunn, rad.navn), ("900000009S", "avvist", "sentralt", "Eksempelby kommune (SENTRALT)"))
        self.assertEqual(rad[D.E_ALT].verdi, 55)
        self.assertNotIn("900000009S", [r.enhet for r in t.rader])

    def test_ukjent_kode_paa_skolenivaa_avvises_med_egen_grunn(self):
        t = les("ukjent_kode")
        self.assertEqual([(r.enhet, r.grunn) for r in t.avvist], [("X900000005", "ukjent_kode")])
        self.assertEqual([r.enhet for r in t.rader], ["I"])

    def test_videregaende_har_skoler_paa_nivaa_tre(self):
        t = les("vgs")
        self.assertFalse(t.har_kommunenivaa)
        self.assertEqual([(r.enhet, r.type) for r in t.rader], [
            ("I", "land"), ("F91", "fylke"), ("F90", "fylke"), ("900000001", "skole"), ("900000002", "skole")])
        self.assertEqual(t.rad("900000001").linjer, (6, 7))
        self.assertEqual(t.rad("900000001")[D.VGS_ALLE].verdi, 1100)


class Hovedfilen(unittest.TestCase):
    def setUp(self):
        self.t = les("feller")

    def celle(self, enhet, kolonne):
        return self.t.rad(enhet)[kolonne]

    def test_tall_i_filen(self):
        self.assertEqual(self.celle("I", D.E_ALT), ("tall", 12400, "12 400"))
        self.assertEqual(self.celle("F91", D.E_ALT), ("tall", 12400, "12\u00a0400"))
        self.assertEqual(self.celle("F91", D.E_1), ("tall", 1540, "1\u202f540"))
        self.assertEqual(self.celle("900000001", D.GSP), ("tall", 47.1, "47,1"))
        self.assertEqual(self.celle("900000001", D.BIDRAG), ("tall", -0.5, "-  0,5"))
        self.assertEqual(self.celle("900000002", D.TETTHET), ("tall", -40.94, "-  40,94"))
        self.assertEqual(self.celle("900000003", D.TETTHET), ("tall", 2178.53, "2 178,53"))
        self.assertEqual(self.celle("900000002", D.STUDIEPOENG), ("tall", 0, "0"))
        self.assertEqual(self.celle("I", D.BIDRAG), ("tall", 0.0, "0,0"))

    def test_skjermet_tom_og_uttrykt_null_er_tre_ulike_ting(self):
        self.assertEqual(self.celle("900000002", D.GSP).status, "skjermet")
        self.assertEqual(self.celle("900000002", D.GSP_N).status, "skjermet")
        self.assertEqual(self.celle("900000004", D.GSP).status, "tom")
        self.assertEqual(self.celle("900000002", D.STUDIEPOENG).status, "tall")

    def test_skole_med_rad_uten_tall_finnes_med_tomme_celler(self):
        rad = self.t.rad("900000004")
        self.assertEqual(len(rad.celler()), len(D.VERDIER))
        self.assertEqual({c.status for _, c in rad.celler()}, {"tom"})

    def test_bruddtekst(self):
        celle = self.celle("900000001", D.GSP_BRUDD)
        self.assertEqual((celle.status, celle.verdi), ("tekst", "Eksamen var avlyst. Tallet bygger bare på standpunkt."))
        self.assertEqual(self.celle("900000002", D.GSP_BRUDD).status, "tom")
        self.assertTrue(self.celle("F91", D.GSP_BRUDD).verdi.startswith("Eksempelfylke er resultatet"))

    def test_dobbel_rad_med_lik_verdi_gir_verdien_en_gang(self):
        rad = self.t.rad("900000001")
        self.assertEqual(rad.linjer, (9, 10))
        self.assertEqual(rad[D.E_ALT].verdi, 1200)
        self.assertEqual(rad[D.GSP].verdi, 47.1)
        self.assertEqual(rad[D.BIDRAG].verdi, -0.5)
        self.assertEqual(rad.navn, "Eksempel skole")

    def test_dobbel_rad_som_utfyller(self):
        a = self.t.rad("900000001")
        self.assertEqual((a[D.GSP_FJOR].verdi, a[D.GSP_FJOR_N].verdi), (46.0, 210))   # bare på den gamle raden
        self.assertEqual(a[D.TETTHET].verdi, 16.25)                                    # bare på den nye
        c = self.t.rad("900000003")
        self.assertEqual((c[D.E_ALT].verdi, c[D.GSP_FJOR].verdi, c[D.GSP_FJOR_N].verdi), (10800, 40.5, 1000))
        k = self.t.rad("K9102")
        self.assertEqual(k.linjer, (7, 8))
        self.assertEqual((k[D.E_ALT].verdi, k[D.GSP].status, k[D.GSP_FJOR].status), (345, "skjermet", "skjermet"))

    def test_sum_av_sammenslaatte_skoler_pluss_sentral_rad_er_landstallet(self):
        skoler = sum(r[D.E_ALT].verdi for r in self.t.rader if r.type == "skole" and r[D.E_ALT].status == "tall")
        sentralt = sum(r[D.E_ALT].verdi for r in self.t.avvist if r.grunn == "sentralt")
        self.assertEqual((skoler, sentralt), (12345, 55))
        self.assertEqual(skoler + sentralt, self.t.rad("I")[D.E_ALT].verdi)

    def test_sum_av_raa_rader_er_for_hoy(self):
        # Fellen: uten sammenslåing telles skole A to ganger.
        tekst = gzip.decompress((TESTDATA / "feller.gz").read_bytes()).decode("utf-16-le")
        linjer = [l.split("\t") for l in tekst.split("\n")[1:] if l]
        hode, rader = linjer[0], linjer[1:]
        i_kode, i_alt = hode.index("Organisasjonsnummer"), hode.index(D.E_ALT)
        raa_sum = sum(int(r[i_alt].replace(" ", "")) for r in rader if re.fullmatch(r"\d{9}", r[i_kode]) and r[i_alt])
        self.assertEqual(raa_sum, 13545)
        self.assertNotEqual(raa_sum + 55, 12400)

    def test_statistikk(self):
        s = self.t.statistikk()
        self.assertEqual(s["rader"], 13)
        self.assertEqual(s["sammenslaatte_rader"], 9)
        self.assertEqual(s["enheter"], {"skole": 4, "kommune": 2, "fylke": 2, "land": 1})
        self.assertEqual((s["avviste_rader"], s["avviste_enheter"]), (1, {"sentralt": 1}))
        self.assertEqual(s["celler_raa"], {"tall": 53, "skjermet": 6, "tom": 82, "tekst": 2})
        self.assertEqual(sum(s["celler_raa"].values()), 13 * len(D.VERDIER))
        self.assertEqual(sum(s["celler"].values()), 9 * len(D.VERDIER))
        self.assertEqual(s["celler_lik_paa_flere_rader"], 5)
        self.assertEqual(s["konflikter"], 0)


class Konflikter(unittest.TestCase):
    def test_to_ulike_tall_stopper_med_enhet_kolonne_og_verdier(self):
        with self.assertRaises(udircsv.Konflikt) as feil:
            les("konflikt")
        k = feil.exception
        self.assertEqual((k.enhet, k.kolonne, k.verdier, k.linjer), ("900000001", D.E_ALT, ("1 200", "1 250"), (4, 5)))
        self.assertEqual(len(k.alle), 1)
        for bit in ("900000001", D.E_ALT, "1 200", "1 250", "linje 4", "linje 5"):
            self.assertIn(bit, str(k))

    def test_skjermet_mot_tall_er_ogsaa_konflikt(self):
        with self.assertRaises(udircsv.Konflikt) as feil:
            les("konflikt_skjermet")
        self.assertEqual((feil.exception.kolonne, feil.exception.verdier), (D.GSP, ("*", "47,1")))

    def test_samme_tall_skrevet_paa_to_maater_er_ikke_konflikt(self):
        t = udircsv.tolk_tabell(D.kod(D.liten({D.E_ALT: "1 200", D.GSP: "47,0"}, {D.E_ALT: "1\u00a0200", D.GSP: "47"})), "likt")
        self.assertEqual(t.rad("900000001")[D.E_ALT].verdi, 1200)

    def test_ulik_bruddtekst_er_konflikt(self):
        data = D.kod(D.liten({D.GSP_BRUDD: "Tekst en"}, {D.GSP_BRUDD: "Tekst to"}, verdikolonner=(D.E_ALT, D.GSP_BRUDD)))
        with self.assertRaises(udircsv.Konflikt):
            udircsv.tolk_tabell(data, "brudd")

    def test_konflikt_taaler_aa_sendes_mellom_prosesser(self):
        # En leser som bruker en prosesspulje, får feilen fra arbeidsprosessen gjennom pickle.
        # Før rettingen ga det TypeError og «BrokenProcessPool», og enhet og kolonne gikk tapt.
        import pickle
        with self.assertRaises(udircsv.Konflikt) as feil:
            les("konflikt")
        k = pickle.loads(pickle.dumps(feil.exception))
        self.assertIsInstance(k, udircsv.Konflikt)
        self.assertEqual(str(k), str(feil.exception))
        self.assertEqual((k.fil, k.enhet, k.kolonne, k.verdier, k.linjer, k.alle),
                         ("konflikt", "900000001", D.E_ALT, ("1 200", "1 250"), (4, 5), feil.exception.alle))

    def test_konflikt_fra_en_prosesspulje_nevner_enhet_og_kolonne(self):
        from concurrent.futures import ProcessPoolExecutor
        for navn, kolonne in (("konflikt", D.E_ALT), ("konflikt_skjermet", D.GSP)):
            with ProcessPoolExecutor(max_workers=1) as kjorer:
                with self.assertRaises(udircsv.Konflikt) as feil:
                    list(kjorer.map(udircsv.les_tabell, [TESTDATA / f"{navn}.gz"]))
            for bit in ("900000001", kolonne):
                self.assertIn(bit, str(feil.exception), navn)

    def test_de_andre_feilklassene_taaler_ogsaa_pickle(self):
        import pickle
        for klasse in (udircsv.Formatfeil, udircsv.Cellefeil, udircsv.ManglerKolonne):
            kopi = pickle.loads(pickle.dumps(klasse("fil: en tekst")))
            self.assertIsInstance(kopi, klasse)
            self.assertEqual(str(kopi), "fil: en tekst")


class Fag(unittest.TestCase):
    def test_samme_skole_i_to_fag_slaas_ikke_sammen(self):
        t = les("fag_grunnskole")
        self.assertEqual(t.gruppekolonner, ("Vurderingsfagkode",))
        skolerader = [r for r in t.rader if r.type == "skole"]
        self.assertEqual([(r.enhet, r.gruppe) for r in skolerader], [
            ("900000001", {"Vurderingsfagkode": "ENG0030"}), ("900000001", {"Vurderingsfagkode": "MAT0015"})])
        eng = t.rad("900000001", Vurderingsfagkode="ENG0030")
        mat = t.rad("900000001", Vurderingsfagkode="MAT0015")
        self.assertEqual((eng[D.STP_23].verdi, mat[D.STP_23].verdi), (4.5, 3.6))
        # Engelsk står på to rader som utfyller hverandre. Matematikk har én rad.
        self.assertEqual((eng.linjer, eng[D.STP_22].verdi, eng[D.STP_22_N].verdi), ((5, 6), 4.4, 58))
        self.assertEqual(mat.linjer, (9,))
        # Tom er noe annet enn skjermet: ikke trukket ut til eksamen mot skjermet resultat.
        self.assertEqual((eng[D.EKS_23].status, mat[D.EKS_23].status), ("tom", "skjermet"))
        self.assertEqual(t.statistikk()["enheter"]["skole"], 1)

    def test_fagraden_er_avvist_og_landsraden_er_med(self):
        t = les("fag_grunnskole")
        self.assertEqual([(r.enhet, r.grunn, r.gruppe["Vurderingsfagkode"]) for r in t.avvist],
                         [("Alle", "fagrad", "ENG0030"), ("Alle", "fagrad", "MAT0015")])
        land = t.rad("I", Vurderingsfagkode="MAT0015")
        self.assertEqual((land[D.STP_22].verdi, land[D.STP_22_N].verdi), (3.8, 58968))

    def test_karakterfil_for_videregaende_har_fagnivaa_i_gruppen(self):
        t = les("fag_vgs")
        self.assertEqual(t.gruppekolonner, ("FagNivaa", "Vurderingsfagkode"))
        self.assertEqual([(r.enhet, r.type) for r in t.rader], [("I", "land"), ("F91", "fylke"), ("900000001", "skole")])
        self.assertEqual(t.rader[2].gruppe, {"FagNivaa": "2", "Vurderingsfagkode": "MAT1021"})
        self.assertEqual(len(t.bruddkolonner), 1)


class Format(unittest.TestCase):
    def test_bom_og_crlf_taales(self):
        t = les("crlf_bom")
        self.assertEqual([r.enhet for r in t.rader], ["I", "900000001"])
        self.assertEqual(t.rad("900000001")[D.GSP], ("tall", 47.1, "47,1"))
        self.assertEqual(t.kolonner[-1].navn, D.GSP)

    def test_rad_med_feil_bredde_stopper(self):
        with self.assertRaises(udircsv.Formatfeil) as feil:
            les("feil_bredde")
        self.assertIn("linje 4", str(feil.exception))

    def test_metadatafil_er_ikke_en_tabell(self):
        with self.assertRaises(udircsv.Formatfeil):
            les("ikke_csv")
        with self.assertRaises(udircsv.Formatfeil) as feil:
            udircsv.tolk_tabell(b'{"zone":"Pub","type":"Open","env":"Prod","apiVersion":"20.30"}', "meta")
        self.assertIn("sep=", str(feil.exception))

    def test_fil_som_ikke_er_gzip_stopper(self):
        with self.assertRaises(udircsv.Formatfeil):
            udircsv.les_tabell(TESTDATA / "lag_testdata.py")

    def test_ukjent_nokkelkolonne_stopper(self):
        with self.assertRaises(udircsv.Formatfeil) as feil:
            les("ukjent_nokkelkolonne")
        self.assertIn("Skoletype", str(feil.exception))

    def test_nivaa_som_ikke_passer_med_koden_stopper_med_linjenummer(self):
        with self.assertRaises(udircsv.Formatfeil) as feil:
            les("nivaa_mot_kode")
        self.assertIn("linje 4", str(feil.exception))

    def test_ukjent_celle_stopper_med_linje_og_kolonne(self):
        with self.assertRaises(udircsv.Cellefeil) as feil:
            les("ukjent_celle")
        for bit in ("linje 4", D.GSP, "47.1"):
            self.assertIn(bit, str(feil.exception))

    def test_dobbelt_kolonnenavn_og_manglende_nokkel_stopper(self):
        dobbel = D.tabell(D.NOKLER, [D.E_ALT, D.E_ALT], [])
        with self.assertRaises(udircsv.Formatfeil):
            udircsv.tolk_tabell(D.kod(dobbel), "dobbel")
        uten_kode = D.tabell(["EnhetNivaa", "EnhetNavn"], [D.E_ALT], [])
        with self.assertRaises(udircsv.Formatfeil):
            udircsv.tolk_tabell(D.kod(uten_kode), "uten_kode")

    def test_kolonner_finnes_paa_navn_uansett_plass(self):
        # Samme innhold med kolonnene i omvendt rekkefølge gir samme celler.
        linjer = D.liten({D.E_ALT: "1 200", D.GSP: "47,1"})
        omvendt = [list(reversed(felt)) for felt in linjer]
        a = udircsv.tolk_tabell(D.kod(linjer), "a")
        b = udircsv.tolk_tabell(D.kod(omvendt), "b")
        for kolonne in (D.E_ALT, D.GSP):
            self.assertEqual(a.rad("900000001")[kolonne], b.rad("900000001")[kolonne])

    def test_manifestet_skiller_csv_fra_metadata(self):
        import json
        import tempfile
        with tempfile.TemporaryDirectory() as rot:
            mappe = Path(rot) / "raadata" / "kilde" / "del"
            mappe.mkdir(parents=True)
            poster = [
                {"fil": "kilde/del/meta.gz", "url": "https://eksempel.invalid/rest/v1/Admin/deploymentSummary"},
                {"fil": "kilde/del/tall.gz", "url": "https://eksempel.invalid/rest/v1/Statistikk/GSK/1/1/data.csv?radSti=**"},
            ]
            (mappe / "manifest.jsonl").write_text("".join(json.dumps(p) + "\n" for p in poster), encoding="utf-8")
            csv, andre = udircsv.csv_filer(mappe)
            self.assertEqual(([p.name for p in csv], [p.name for p in andre]), (["tall.gz"], ["meta.gz"]))
            self.assertEqual(csv[0], mappe / "tall.gz")


if __name__ == "__main__":
    unittest.main()
