"""Tester for bygg/mellom.py og kontroll/sjekk_fasit.py. Kjør: python3 -I kontroll/test_mellom.py

Testene skriver bare i midlertidige mapper. Den siste delen bygger et lite mellomlager fra
den konstruerte filen kontroll/testdata/feller.gz og kontrollerer det mot en fasit.
"""
import contextlib
import gzip
import io
import json
import random
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from bygg import mellom, udircsv  # noqa: E402
import sjekk_fasit  # noqa: E402

TESTDATA = Path(__file__).resolve().parent / "testdata"

EKSEMPEL = {"enhet": "974590824", "ind": "gsp", "variant": "10", "aar": "2025-26", "utvalg": "alle",
            "v": 47.1, "st": "tall", "n": 229, "nst": None, "lav": None, "hoy": None, "sd": None,
            "kilde": "sb", "fil": "gspoeng_202206-202606"}


def linje(**endringer):
    ny = dict(EKSEMPEL)
    ny.update(endringer)
    return ny


def uten(felt):
    ny = dict(EKSEMPEL)
    del ny[felt]
    return ny


class MedMappe(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.rot = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)


class Linjer(unittest.TestCase):
    def gyldig(self, l, **kw):
        self.assertEqual(mellom.feil_i_linje(l, **kw), [])
        mellom.valider_linje(l, **kw)

    def ugyldig(self, l, del_av_melding=None, **kw):
        feil = mellom.feil_i_linje(l, **kw)
        self.assertTrue(feil, l)
        if del_av_melding:
            self.assertIn(del_av_melding, " ".join(feil))
        with self.assertRaises(mellom.MellomFeil):
            mellom.valider_linje(l, **kw)

    def test_eksempelet_fra_formatbeskrivelsen_er_gyldig(self):
        self.gyldig(EKSEMPEL)
        self.assertEqual(mellom.nokkel(EKSEMPEL), ("974590824", "gsp", "10", "2025-26", "alle"))

    def test_enhetsformer(self):
        for enhet in ("974590824", "K4203", "K0220", "F42", "F30", "I"):
            self.gyldig(linje(enhet=enhet))
        for enhet in ("964083266S", "4203", "42", "k4203", "F4", "F420", "K420", "", "Alle", "i", " I", 974590824, None,
                      "9745908240", "97459082"):
            self.ugyldig(linje(enhet=enhet), "enhet")

    def test_st_mot_v(self):
        self.gyldig(linje(v=0, st="tall"))
        self.gyldig(linje(v=-0.5, st="tall"))
        self.gyldig(linje(v=None, st="skjermet", n=None, nst="skjermet"))
        self.gyldig(linje(v=None, st="tom", n=None))
        self.ugyldig(linje(v=None, st="tall"), "v er ikke et tall")
        self.ugyldig(linje(v="47,1", st="tall"), "v er ikke et tall")
        self.ugyldig(linje(v=True, st="tall"), "v er ikke et tall")
        self.ugyldig(linje(v=float("nan"), st="tall"), "v er ikke et tall")
        self.ugyldig(linje(v=float("inf"), st="tall"), "v er ikke et tall")
        self.ugyldig(linje(v=47.1, st="skjermet"), "v er ikke null")
        self.ugyldig(linje(v=47.1, st="tom"), "v er ikke null")
        self.ugyldig(linje(st="ukjent"), "st må være")
        self.ugyldig(linje(st=None), "st må være")

    def test_ugyldig_krever_raaverdien(self):
        self.gyldig(linje(v=None, st="ugyldig", raa="2 178,53"))
        self.ugyldig(linje(v=None, st="ugyldig"), "raa")
        self.ugyldig(linje(v=2178.53, st="ugyldig", raa="2 178,53"), "v er ikke null")
        self.ugyldig(linje(raa="47,1"), "raa er bare tillatt")
        ny = mellom.gjor_ugyldig(EKSEMPEL, "47,1")
        self.assertEqual((ny["v"], ny["st"], ny["raa"], ny["n"]), (None, "ugyldig", "47,1", 229))
        self.assertEqual(EKSEMPEL["st"], "tall")     # originalen er urørt

    def test_n_er_heltall_eller_null(self):
        self.gyldig(linje(n=0))
        self.gyldig(linje(n=None))
        for n in (229.0, 229.5, "229", True, -1, [229]):
            self.ugyldig(linje(n=n), "n må være")
        self.gyldig(linje(n=None, nst="skjermet"))
        self.ugyldig(linje(n=229, nst="skjermet"), "n har en verdi")
        self.ugyldig(linje(nst="tom"), "nst")

    def test_gyldige_felt(self):
        self.ugyldig(linje(navn="Ris skole"), "ukjent felt: navn")
        self.ugyldig(linje(kommune="0301"), "ukjent felt")
        for felt in mellom.FELT:
            self.ugyldig(uten(felt), f"mangler felt: {felt}")
        self.ugyldig("ikke et objekt")
        self.ugyldig(["enhet"])

    def test_ind_variant_og_utvalg(self):
        for ind in ("gsp", "np.lesing", "elever_trinn", "kar.eng0030.standpunkt"):
            self.gyldig(linje(ind=ind))
        for ind in ("GSP", "np lesing", "np-lesing", "", "grunnskolepoeng æ", None):
            self.ugyldig(linje(ind=ind), "ind")
        for variant in ("5", "8", "9", "10", "1-4", "5-7", "8-10", "vg1", "vg2", "vg3", "alle", "vg1.SFB"):
            self.gyldig(linje(variant=variant))
        for variant in ("", "1.-4. årstrinn", "vg 1", 10, None):
            self.ugyldig(linje(variant=variant), "variant")
        self.ugyldig(linje(utvalg="offentlig"), "utvalg")
        self.ugyldig(linje(utvalg=None), "utvalg")

    def test_perioder(self):
        for aar in ("2025-26", "1999-00", "2009-10", "2024+2025", "2025"):
            self.gyldig(linje(aar=aar))
        for aar in ("2025-27", "2025-2026", "25-26", "2024+2026", "2025+2024", "202506", "", 2025, None, "2025-26 "):
            self.ugyldig(linje(aar=aar), "aar")
        self.assertTrue(mellom.gyldig_aar("2025-26"))
        self.assertFalse(mellom.gyldig_aar("2025-25"))

    def test_skolelinjer_har_alltid_utvalg_alle(self):
        self.ugyldig(linje(utvalg="off"), "skolelinje")
        self.ugyldig(linje(utvalg="priv"), "skolelinje")
        for enhet in ("I", "F42", "K4203"):
            self.gyldig(linje(enhet=enhet, utvalg="off"))
            self.gyldig(linje(enhet=enhet, utvalg="priv"))

    def test_grenser_og_standardavvik(self):
        self.gyldig(linje(v=0.5, lav=-0.3, hoy=1.3, sd=9.8))
        self.gyldig(linje(lav=47.1, hoy=47.1))
        self.ugyldig(linje(lav=1.3, hoy=-0.3), "lav")
        self.ugyldig(linje(sd=-1), "sd")
        self.ugyldig(linje(lav="0,3"), "lav")
        self.ugyldig(linje(hoy=float("nan")), "hoy")

    def test_kilde_og_fil(self):
        self.ugyldig(linje(kilde="Statistikkbanken"), "kilde")
        self.ugyldig(linje(kilde=""), "kilde")
        self.ugyldig(linje(fil=""), "fil")
        self.ugyldig(linje(fil="en fil"), "fil")
        self.ugyldig(linje(fil=None), "fil")

    def test_avviste_linjer(self):
        avvist = linje(enhet="964083266S", grunn="sentralt", navn="Farsund kommune (SENTRALT)")
        self.gyldig(avvist, avvist=True)
        self.gyldig(linje(enhet="Alle", grunn="fagrad", utvalg="off"), avvist=True)
        self.ugyldig(avvist)                                    # ikke gyldig i tall/
        self.ugyldig(linje(enhet="964083266S"), "grunn", avvist=True)
        self.ugyldig(linje(enhet="964083266S", grunn=""), "grunn", avvist=True)
        self.ugyldig(linje(enhet="", grunn="sentralt"), "enhet", avvist=True)
        self.ugyldig(linje(enhet="964083266S", grunn="sentralt", navn=5), "navn", avvist=True)
        ny = mellom.gjor_avvist(linje(enhet="964083266S"), "sentralt", navn="Farsund kommune (SENTRALT)")
        self.assertEqual(ny, avvist)


class LinjerFraCeller(unittest.TestCase):
    def setUp(self):
        self.d = udircsv_test_generator()
        self.t = udircsv.les_tabell(TESTDATA / "feller.gz")

    def lag(self, enhet, verdi, n=None, **kw):
        rad = self.t.rad(enhet)
        return mellom.lag_linje(rad.enhet, "gsp", "10", "2025-26", self.t.navn, rad[verdi],
                                n=rad[n] if n else None, **kw)

    def test_tall_med_antall(self):
        d = self.d
        self.assertEqual(self.lag("900000001", d.GSP, d.GSP_N), {
            "enhet": "900000001", "ind": "gsp", "variant": "10", "aar": "2025-26", "utvalg": "alle",
            "v": 47.1, "st": "tall", "n": 229, "nst": None, "lav": None, "hoy": None, "sd": None,
            "kilde": "sb", "fil": "feller"})

    def test_skjermet_verdi_og_skjermet_antall(self):
        l = self.lag("900000002", self.d.GSP, self.d.GSP_N)
        self.assertEqual((l["v"], l["st"], l["n"], l["nst"]), (None, "skjermet", None, "skjermet"))

    def test_tom_celle_gir_linje_med_st_tom(self):
        l = self.lag("900000004", self.d.GSP, self.d.GSP_N)
        self.assertEqual((l["v"], l["st"], l["n"], l["nst"]), (None, "tom", None, None))

    def test_grenser_fra_celler_og_rene_tall(self):
        rad = self.t.rad("900000001")
        l = mellom.lag_linje("900000001", "skolebidrag", "8-10", "2024+2025", self.t.navn, rad[self.d.BIDRAG],
                             n=229, lav=-0.9, hoy=rad[self.d.TETTHET], sd=rad[self.d.GSP_FJOR])
        self.assertEqual((l["v"], l["n"], l["lav"], l["hoy"], l["sd"]), (-0.5, 229, -0.9, 16.25, 46.0))
        # Tom eller skjermet grense blir null.
        l = mellom.lag_linje("900000002", "gsp", "10", "2025-26", self.t.navn, 40.0,
                             lav=self.t.rad("900000002")[self.d.GSP], hoy=self.t.rad("900000004")[self.d.GSP])
        self.assertEqual((l["lav"], l["hoy"]), (None, None))

    def test_antall_som_ikke_er_heltall_stopper(self):
        with self.assertRaises(mellom.MellomFeil):
            self.lag("900000001", self.d.GSP, self.d.GSP)           # 47,1 som antall
        with self.assertRaises(mellom.MellomFeil):
            self.lag("900000002", self.d.GSP, self.d.TETTHET)       # negativt antall
        self.assertEqual(mellom.lag_linje("I", "gsp", "10", "2025-26", "f", 42.4, n=1320.0)["n"], 1320)

    def test_tekstcelle_som_verdi_stopper(self):
        with self.assertRaises(mellom.MellomFeil):
            self.lag("900000001", self.d.GSP_BRUDD)
        with self.assertRaises(mellom.MellomFeil):
            mellom.lag_linje("I", "gsp", "10", "2025-26", "f", "42,4")

    def test_linjen_valideres(self):
        with self.assertRaises(mellom.MellomFeil):
            mellom.lag_linje("900000009S", "gsp", "10", "2025-26", "f", 42.4)
        with self.assertRaises(mellom.MellomFeil):
            mellom.lag_linje("900000001", "gsp", "10", "2025-26", "f", 42.4, utvalg="off")

    def test_avvist_rad_faar_grunn_og_navn(self):
        rad = self.t.avvist[0]
        l = mellom.lag_linje(rad.enhet, "elever", "alle", "2025-26", self.t.navn, rad[self.d.E_ALT],
                             grunn=rad.grunn, navn=rad.navn)
        self.assertEqual((l["enhet"], l["v"], l["st"], l["grunn"], l["navn"]),
                         ("900000009S", 55, "tall", "sentralt", "Eksempelby kommune (SENTRALT)"))
        self.assertEqual(mellom.feil_i_linje(l, avvist=True), [])
        self.assertTrue(mellom.feil_i_linje(l))                 # ikke gyldig i tall/
        with self.assertRaises(mellom.MellomFeil):
            mellom.lag_linje("900000001", "gsp", "10", "2025-26", "f", 42.4, navn="Eksempel skole")


def udircsv_test_generator():
    import importlib.util
    spec = importlib.util.spec_from_file_location("lag_testdata", TESTDATA / "lag_testdata.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def noen_linjer():
    return [
        linje(enhet="974590824", aar="2025-26"),
        linje(enhet="974590824", aar="2024-25", v=46.0, n=210),
        linje(enhet="974590824", ind="elever", variant="alle", v=639, n=None),
        linje(enhet="975013286", v=None, st="skjermet", n=None, nst="skjermet"),
        linje(enhet="I", v=42.4, n=62633),
        linje(enhet="F30", aar="2022-23", v=None, st="tom", n=None),
        linje(enhet="K0301", v=44.0, n=6000, utvalg="off"),
        linje(enhet="K0301", v=45.5, n=900, utvalg="priv"),
        linje(enhet="975013287", ind="tetthet", variant="1-4", v=None, st="ugyldig", n=None, raa="2 178,53"),
    ]


class SkriveOgLese(MedMappe):
    def test_skriver_til_tallmappen_og_leser_tilbake(self):
        sti = mellom.skriv_tall("proeve", noen_linjer(), rot=self.rot)
        self.assertEqual(sti, self.rot / "tall" / "proeve.jsonl.gz")
        lest = list(mellom.les_tall(sti))
        self.assertEqual(len(lest), 9)
        self.assertEqual(sorted(map(mellom.nokkel, lest)), sorted(map(mellom.nokkel, noen_linjer())))
        self.assertIn(EKSEMPEL, lest)
        self.assertEqual(mellom.tallfiler(self.rot), [sti])

    def test_linjene_er_sortert_paa_nokkel_og_har_fast_feltrekkefolge(self):
        sti = mellom.skriv_tall("proeve", noen_linjer(), rot=self.rot)
        nokler = [mellom.nokkel(l) for l in mellom.les_tall(sti)]
        self.assertEqual(nokler, sorted(nokler))
        tekst = gzip.decompress(sti.read_bytes()).decode("utf-8")
        self.assertTrue(tekst.endswith("\n"))
        forste = json.loads(tekst.split("\n")[0])
        self.assertEqual(tuple(forste), mellom.FELT)
        self.assertIn('{"enhet":"974590824","ind":"gsp","variant":"10","aar":"2025-26","utvalg":"alle","v":47.1,'
                      '"st":"tall","n":229,"nst":null,"lav":null,"hoy":null,"sd":null,"kilde":"sb",'
                      '"fil":"gspoeng_202206-202606"}\n', tekst)
        ugyldig = [json.loads(l) for l in tekst.split("\n") if '"ugyldig"' in l][0]
        self.assertEqual(tuple(ugyldig), mellom.FELT + ("raa",))

    def test_lik_inndata_gir_like_byte_uansett_rekkefolge(self):
        a = mellom.skriv_tall("a", noen_linjer(), rot=self.rot).read_bytes()
        stokket = noen_linjer()
        random.Random(7).shuffle(stokket)
        stokket = [dict(reversed(list(l.items()))) for l in stokket]       # også feltene i annen rekkefølge
        b = mellom.skriv_tall("b", (l for l in stokket), rot=self.rot).read_bytes()
        self.assertEqual(a, b)
        self.assertEqual(mellom.skriv_tall("a", noen_linjer(), rot=self.rot).read_bytes(), a)
        # Ingenting i gzip-hodet avhenger av tid eller filnavn.
        self.assertEqual(a[4:8], b"\x00\x00\x00\x00")
        self.assertEqual(a[3] & 0x08, 0)

    def test_samme_nokkel_to_ganger_i_samme_fil_nektes(self):
        mellom.skriv_tall("proeve", noen_linjer(), rot=self.rot)
        foer = (self.rot / "tall" / "proeve.jsonl.gz").read_bytes()
        doble = noen_linjer() + [linje(v=48.0)]            # samme nøkkel, annen verdi
        with self.assertRaises(mellom.MellomFeil) as feil:
            mellom.skriv_tall("proeve", doble, rot=self.rot)
        self.assertIn("samme nøkkel to ganger", str(feil.exception))
        with self.assertRaises(mellom.MellomFeil):
            mellom.skriv_tall("proeve", noen_linjer() + [dict(EKSEMPEL)], rot=self.rot)   # helt lik linje
        # Filen som lå der, er urørt, og ingen halvskrevet fil ligger igjen.
        self.assertEqual((self.rot / "tall" / "proeve.jsonl.gz").read_bytes(), foer)
        self.assertEqual([p.name for p in (self.rot / "tall").iterdir()], ["proeve.jsonl.gz"])

    def test_ugyldig_linje_stopper_skrivingen(self):
        with self.assertRaises(mellom.MellomFeil) as feil:
            mellom.skriv_tall("proeve", noen_linjer() + [linje(enhet="964083266S")], rot=self.rot)
        self.assertIn("linje nr. 10", str(feil.exception))
        self.assertFalse((self.rot / "tall" / "proeve.jsonl.gz").exists())

    def test_filnavn(self):
        for navn in ("../ute", "Stor", "med mellomrom", "", "a/b", ".skjult"):
            with self.assertRaises(mellom.MellomFeil, msg=navn):
                mellom.skriv_tall(navn, noen_linjer(), rot=self.rot)
        mellom.skriv_tall("sb_grunnskole-1", noen_linjer(), rot=self.rot)

    def test_leseren_validerer(self):
        sti = self.rot / "tall" / "tuklet.jsonl.gz"
        sti.parent.mkdir(parents=True)
        with gzip.open(sti, "wt", encoding="utf-8") as f:
            f.write(json.dumps(EKSEMPEL) + "\n" + json.dumps(linje(aar="2024-25", n=229.5)) + "\n")
        with self.assertRaises(mellom.MellomFeil) as feil:
            list(mellom.les_tall(sti))
        self.assertIn("linje 2", str(feil.exception))
        self.assertEqual(len(list(mellom.les_tall(sti, valider=False))), 2)
        with gzip.open(sti, "wt", encoding="utf-8") as f:
            f.write("ikke json\n")
        with self.assertRaises(mellom.MellomFeil):
            list(mellom.les_tall(sti))

    def test_avviste_rader_har_egen_mappe_og_grunn(self):
        avviste = [mellom.gjor_avvist(linje(enhet="964083266S", ind="elever", variant="alle", v=55, n=None),
                                      "sentralt", navn="Farsund kommune (SENTRALT)"),
                   mellom.gjor_avvist(linje(enhet="Alle", v=4.3, n=59424), "fagrad")]
        sti = mellom.skriv_avvist("proeve", avviste, rot=self.rot)
        self.assertEqual(sti, self.rot / "avvist" / "proeve.jsonl.gz")
        lest = list(mellom.les_avvist(sti))
        self.assertEqual([(l["enhet"], l["grunn"]) for l in lest], [("964083266S", "sentralt"), ("Alle", "fagrad")])
        self.assertEqual(tuple(lest[0]), mellom.FELT + ("grunn", "navn"))
        self.assertEqual(mellom.avvistfiler(self.rot), [sti])
        with self.assertRaises(mellom.MellomFeil):
            mellom.skriv_avvist("uten_grunn", [linje(enhet="964083266S")], rot=self.rot)
        with self.assertRaises(mellom.MellomFeil):
            mellom.skriv_tall("feil_mappe", avviste, rot=self.rot)
        with self.assertRaises(mellom.MellomFeil):
            mellom.skriv_avvist("dobbel", avviste + avviste[:1], rot=self.rot)


class NoklerPaaTvers(MedMappe):
    def test_ingen_overlapp(self):
        mellom.skriv_tall("a", noen_linjer()[:5], rot=self.rot)
        mellom.skriv_tall("b", noen_linjer()[5:], rot=self.rot)
        self.assertEqual(mellom.kontroller_unike_nokler(self.rot), [])

    def test_samme_nokkel_i_to_filer_stopper(self):
        mellom.skriv_tall("a", noen_linjer(), rot=self.rot)
        mellom.skriv_tall("b", [linje(v=48.0), linje(enhet="999999999")], rot=self.rot)
        mellom.skriv_tall("c", [linje(enhet="I", v=1.0)], rot=self.rot)
        with self.assertRaises(mellom.MellomFeil) as feil:
            mellom.kontroller_unike_nokler(self.rot)
        self.assertIn("2 nøkler", str(feil.exception))
        doble = mellom.kontroller_unike_nokler(self.rot, stopp=False)
        self.assertEqual(doble, [
            (("974590824", "gsp", "10", "2025-26", "alle"), ["a.jsonl.gz", "b.jsonl.gz"]),
            (("I", "gsp", "10", "2025-26", "alle"), ["a.jsonl.gz", "c.jsonl.gz"])])

    def test_fil_som_ikke_er_sortert_stopper(self):
        mappe = self.rot / "tall"
        mappe.mkdir(parents=True)
        with gzip.open(mappe / "usortert.jsonl.gz", "wt", encoding="utf-8") as f:
            f.write(json.dumps(linje(enhet="I")) + "\n" + json.dumps(EKSEMPEL) + "\n")
        with self.assertRaises(mellom.MellomFeil) as feil:
            mellom.kontroller_unike_nokler(self.rot, stopp=False)
        self.assertIn("ikke sortert", str(feil.exception))

    def test_tomt_mellomlager(self):
        self.assertEqual(mellom.kontroller_unike_nokler(self.rot), [])


def katalogpost(**endringer):
    post = {
        "ind": "gsp", "navn": "Grunnskolepoeng", "maaleenhet": "poeng", "desimaler": 1, "lavBedre": False,
        "varianter": ["10"], "aar": ["2024-25", "2025-26"], "utvalg": ["alle"],
        "kilde": {"rapport": "Grunnskolepoeng (Udir, Statistikkbanken)", "filer": ["feller"]},
        "n_betyr": "Antall elever tallet bygger på",
        "forbehold": ["Skoler med få elever er skjermet."],
        "aar_forbehold": {"2025-26": "Eksamen var avlyst. Tallet bygger bare på standpunkt."},
    }
    post.update(endringer)
    return post


class Katalog(MedMappe):
    def test_skriver_sortert_og_leser_tilbake(self):
        elever = katalogpost(ind="elever", navn="Elever", maaleenhet="elever", desimaler=0, lavBedre=None,
                             varianter=["alle", "1"], aar=["2025-26"], n_betyr=None, forbehold=[], aar_forbehold={})
        sti = mellom.skriv_katalog("proeve", [katalogpost(), elever], rot=self.rot)
        self.assertEqual(sti, self.rot / "katalog" / "proeve.json")
        lest = mellom.les_katalog(sti)
        self.assertEqual([p["ind"] for p in lest], ["elever", "gsp"])
        self.assertEqual(lest[1], katalogpost())
        self.assertEqual(tuple(lest[0]), mellom.KATALOGFELT)
        foer = sti.read_bytes()
        mellom.skriv_katalog("proeve", [elever, katalogpost()], rot=self.rot)
        self.assertEqual(sti.read_bytes(), foer)
        self.assertIn("Grunnskolepoeng (Udir, Statistikkbanken)", foer.decode("utf-8"))

    def test_grunnlaget_for_tallet_kan_ikke_staa_tomt(self):
        for endring in (
            {"kilde": {"rapport": "", "filer": ["feller"]}},
            {"kilde": {"rapport": "Grunnskolepoeng", "filer": []}},
            {"kilde": {"rapport": "Grunnskolepoeng"}},
            {"kilde": "Udir"},
            {"navn": ""},
            {"maaleenhet": None},
            {"n_betyr": ""},
            {"forbehold": "Skjermet"},
            {"forbehold": [""]},
        ):
            self.assertTrue(mellom.feil_i_katalogpost(katalogpost(**endring)), endring)
            with self.assertRaises(mellom.MellomFeil, msg=endring):
                mellom.skriv_katalog("proeve", [katalogpost(**endring)], rot=self.rot)
        self.assertFalse((self.rot / "katalog" / "proeve.json").exists())

    def test_andre_regler_for_poster(self):
        self.assertEqual(mellom.feil_i_katalogpost(katalogpost()), [])
        for endring in (
            {"ind": "GSP"}, {"desimaler": 1.5}, {"desimaler": -1}, {"lavBedre": "nei"}, {"lavBedre": 0},
            {"varianter": []}, {"varianter": ["10", "10"]}, {"aar": ["2025"], "aar_forbehold": {"2025-26": "x"}},
            {"aar": ["2025-27"]}, {"utvalg": ["alle", "kommunal"]}, {"aar_forbehold": {"2025-26": ""}},
            {"ekstra": 1},
        ):
            self.assertTrue(mellom.feil_i_katalogpost(katalogpost(**endring)), endring)
        mangler = katalogpost()
        del mangler["n_betyr"]
        self.assertIn("n_betyr", mellom.feil_i_katalogpost(mangler)[0])
        for lav_bedre in (True, False, None):
            self.assertEqual(mellom.feil_i_katalogpost(katalogpost(lavBedre=lav_bedre)), [])
        with self.assertRaises(mellom.MellomFeil):
            mellom.skriv_katalog("proeve", [katalogpost(), katalogpost()], rot=self.rot)

    def test_katalogen_kontrolleres_mot_linjene(self):
        linjer = [linje(fil="feller"), linje(aar="2024-25", fil="feller"), linje(enhet="I", fil="feller")]
        mellom.skriv_tall("proeve", linjer, rot=self.rot)
        self.assertEqual(mellom.kontroller_katalog(self.rot), ["proeve.jsonl.gz: mangler katalogen katalog/proeve.json"])
        mellom.skriv_katalog("proeve", [katalogpost()], rot=self.rot)
        self.assertEqual(mellom.kontroller_katalog(self.rot), [])

    def test_linjer_uten_grunnlag_i_katalogen_meldes(self):
        linjer = [linje(fil="feller"), linje(aar="2024-25", fil="feller"),
                  linje(aar="2023-24", fil="feller"),                          # periode som ikke står i katalogen
                  linje(variant="9", fil="feller"),                            # variant som ikke står der
                  linje(enhet="I", utvalg="off", fil="feller"),                # utvalg som ikke står der
                  linje(enhet="F42", fil="annen_fil"),                         # råfil som ikke står der
                  linje(ind="fravaer", fil="feller")]                          # indikator uten post
        mellom.skriv_tall("proeve", linjer, rot=self.rot)
        mellom.skriv_katalog("proeve", [katalogpost(), katalogpost(ind="tetthet", aar_forbehold={})], rot=self.rot)
        avvik = "\n".join(mellom.kontroller_katalog(self.rot))
        for bit in ("perioden '2023-24'", "varianten '9'", "utvalget 'off'", "råfilen 'annen_fil'",
                    "indikatoren fravaer har ingen katalogpost", "indikatoren tetthet har ingen linjer"):
            self.assertIn(bit, avvik)
        self.assertEqual(len(mellom.kontroller_katalog(self.rot)), 6)

    def test_periode_i_katalogen_uten_linjer_meldes(self):
        mellom.skriv_tall("proeve", [linje(fil="feller")], rot=self.rot)
        mellom.skriv_katalog("proeve", [katalogpost()], rot=self.rot)
        self.assertEqual(mellom.kontroller_katalog(self.rot),
                         ["katalog/proeve.json: gsp oppgir perioden '2024-25', men ingen linje har den"])

    def test_indikator_i_to_kataloger_meldes(self):
        for navn in ("a", "b"):
            mellom.skriv_tall(navn, [linje(fil="feller", enhet="I" if navn == "a" else "F42"),
                                     linje(fil="feller", aar="2024-25", enhet="I" if navn == "a" else "F42")], rot=self.rot)
            mellom.skriv_katalog(navn, [katalogpost()], rot=self.rot)
        avvik = mellom.kontroller_katalog(self.rot)
        self.assertEqual(len(avvik), 1)
        self.assertIn("gsp står i både", avvik[0])

    def test_flere_tallfiler_kan_dele_en_katalog(self):
        # En leser kan dele linjene på flere filer (sb_gs_gsp, sb_gs_elever) og ha én katalog (sb_gs).
        elever = katalogpost(ind="elever", varianter=["alle"], aar=["2025-26"], aar_forbehold={})
        mellom.skriv_tall("sb_gs_gsp", [linje(fil="feller")], rot=self.rot)
        mellom.skriv_tall("sb_gs_elever", [linje(ind="elever", variant="alle", fil="feller")], rot=self.rot)
        self.assertIsNone(mellom.katalog_for("sb_gs_gsp", self.rot))
        self.assertEqual(mellom.kontroller_katalog(self.rot),
                         ["sb_gs_elever.jsonl.gz: mangler katalogen katalog/sb_gs_elever.json",
                          "sb_gs_gsp.jsonl.gz: mangler katalogen katalog/sb_gs_gsp.json"])
        mellom.skriv_katalog("sb_gs", [katalogpost(aar=["2025-26"]), elever], rot=self.rot)
        self.assertEqual(mellom.katalog_for("sb_gs_gsp", self.rot), "sb_gs")
        self.assertEqual(mellom.kontroller_katalog(self.rot), [])
        # Perioder og poster uten linjer regnes samlet over filene som deler katalogen.
        mellom.skriv_tall("sb_gs_gsp2", [linje(aar="2024-25", fil="feller")], rot=self.rot)
        mellom.skriv_katalog("sb_gs", [katalogpost(), elever, katalogpost(ind="tetthet", aar_forbehold={})], rot=self.rot)
        self.assertEqual(mellom.kontroller_katalog(self.rot),
                         ["katalog/sb_gs.json: indikatoren tetthet har ingen linjer i tall/sb_gs_elever.jsonl.gz, "
                          "tall/sb_gs_gsp.jsonl.gz, tall/sb_gs_gsp2.jsonl.gz"])
        # En linje uten grunnlag meldes med navnet på tallfilen den står i.
        mellom.skriv_katalog("sb_gs", [katalogpost(aar=["2025-26"]), elever], rot=self.rot)
        self.assertEqual(mellom.kontroller_katalog(self.rot),
                         ["sb_gs_gsp2.jsonl.gz: gsp har linjer med perioden '2024-25', som ikke står i katalogen (1 linjer)"])

    def test_katalogen_med_fullt_navn_gaar_foran_og_lengste_forstavelse_vinner(self):
        mellom.skriv_katalog("sb", [katalogpost(ind="a")], rot=self.rot)
        mellom.skriv_katalog("sb_gs", [katalogpost(ind="b")], rot=self.rot)
        mellom.skriv_katalog("sb_gs_gsp", [katalogpost(ind="c")], rot=self.rot)
        self.assertEqual(mellom.katalog_for("sb_gs_gsp", self.rot), "sb_gs_gsp")
        self.assertEqual(mellom.katalog_for("sb_gs_np", self.rot), "sb_gs")
        self.assertEqual(mellom.katalog_for("sb_vgs_elever", self.rot), "sb")
        self.assertEqual(mellom.katalog_for("sb", self.rot), "sb")
        # Forstavelsen må følges av understrek: «sb_gsx» hører ikke til «sb_gs», og «sbx» ikke til «sb».
        self.assertEqual(mellom.katalog_for("sb_gsx", self.rot), "sb")
        self.assertIsNone(mellom.katalog_for("sbx", self.rot))
        self.assertIsNone(mellom.katalog_for("gs", self.rot))


class Rapport(MedMappe):
    def test_dekning_teller_skoler_per_status(self):
        d = mellom.dekning(noen_linjer())
        self.assertEqual(d[("gsp", "10", "2025-26")],
                         {"rad": 2, "tall": 1, "skjermet": 1, "tom": 0, "ugyldig": 0, "andre": 3})
        self.assertEqual(d[("gsp", "10", "2022-23")],
                         {"rad": 0, "tall": 0, "skjermet": 0, "tom": 0, "ugyldig": 0, "andre": 1})
        self.assertEqual(d[("tetthet", "1-4", "2025-26")]["ugyldig"], 1)
        self.assertEqual(len(d), 5)

    def test_rapporten_har_dekning_avviste_og_kontroller(self):
        avviste = [mellom.gjor_avvist(linje(enhet="964083266S", ind="elever", variant="alle", v=55, n=None),
                                      "sentralt", navn="Farsund kommune (SENTRALT)"),
                   mellom.gjor_avvist(linje(enhet="964083266S", ind="elever", variant="1", v=None, st="tom", n=None),
                                      "sentralt", navn="Farsund kommune (SENTRALT)"),
                   mellom.gjor_avvist(linje(enhet="Alle"), "fagrad")]
        tekst = mellom.lag_rapport("proeve", noen_linjer(), avviste,
                                   kontroller=[("Sammenslåing per enhet", "ok", "0 konflikter i 1 fil")],
                                   merknader=["Dette er en test."])
        self.assertIn("# Mellomlager: proeve", tekst)
        self.assertIn("| gsp | 10 | 2025-26 | 2 | 1 | 1 | 0 | 0 | 3 |", tekst)
        self.assertIn("| tetthet | 1-4 | 2025-26 | 1 | 0 | 0 | 0 | 1 | 0 |", tekst)
        self.assertIn("Linjer i alt: 9.", tekst)
        self.assertIn("| sentralt | 1 | 2 |", tekst)
        self.assertIn("| fagrad | 1 | 1 |", tekst)
        self.assertIn("964083266S (Farsund kommune (SENTRALT))", tekst)
        self.assertIn("| Sammenslåing per enhet | ok | 0 konflikter i 1 fil |", tekst)
        self.assertIn("- Dette er en test.", tekst)
        self.assertEqual(tekst, mellom.lag_rapport("proeve", list(reversed(noen_linjer())), avviste,
                                                   kontroller=[("Sammenslåing per enhet", "ok", "0 konflikter i 1 fil")],
                                                   merknader=["Dette er en test."]))
        sti = mellom.skriv_rapport("proeve", tekst, rot=self.rot)
        self.assertEqual(sti, self.rot / "rapport" / "proeve.md")
        self.assertEqual(sti.read_text(encoding="utf-8"), tekst if tekst.endswith("\n") else tekst + "\n")

    def test_rapport_uten_avviste_og_kontroller(self):
        tekst = mellom.lag_rapport("proeve", noen_linjer())
        self.assertIn("## Avviste rader\n\nIngen.", tekst)
        self.assertIn("Ingen kontroller er oppgitt.", tekst)


# ---------------------------------------------------------------- hele veien: råfil -> mellomlager -> fasit

def bygg_mini(rot):
    """Leser kontroll/testdata/feller.gz og skriver et lite mellomlager, slik en leser gjør det."""
    d = udircsv_test_generator()
    t = udircsv.les_tabell(TESTDATA / "feller.gz")
    oppskrift = [   # (ind, variant, aar, verdikolonne, antallkolonne)
        ("elever", "alle", "2025-26", d.E_ALT, None),
        ("elever", "1", "2025-26", d.E_1, None),
        ("gsp", "10", "2025-26", d.GSP, d.GSP_N),
        ("gsp", "10", "2024-25", d.GSP_FJOR, d.GSP_FJOR_N),
    ]

    def linjer(rader):
        for rad in rader:
            for ind, variant, aar, kolonne, antall in oppskrift:
                yield mellom.lag_linje(rad.enhet, ind, variant, aar, t.navn, rad[kolonne],
                                       n=rad[antall] if antall else None,
                                       grunn=rad.grunn, navn=rad.navn if rad.grunn else None)

    tall = list(linjer(t.rader))
    avvist = list(linjer(t.avvist))
    mellom.skriv_tall("mini", tall, rot=rot)
    mellom.skriv_avvist("mini", avvist, rot=rot)
    mellom.skriv_katalog("mini", [
        katalogpost(),
        katalogpost(ind="elever", navn="Elever", maaleenhet="elever", desimaler=0, lavBedre=None,
                    varianter=["alle", "1"], aar=["2025-26"], n_betyr=None, forbehold=[], aar_forbehold={}),
    ], rot=rot)
    return tall, avvist


FASIT_SOM_STEMMER = [
    {"enhet": "I", "ind": "elever", "variant": "alle", "aar": "2025-26", "v": 12400, "kilde_for_fasit": "Konstruert testfil"},
    {"enhet": "900000001", "ind": "gsp", "variant": "10", "aar": "2025-26", "utvalg": "alle", "v": 47.1, "n": 229,
     "kilde_for_fasit": "Konstruert testfil"},
    {"enhet": "900000001", "ind": "gsp", "variant": "10", "aar": "2024-25", "v": 46.0, "n": 210, "kilde_for_fasit": "Konstruert testfil"},
    {"enhet": "900000002", "ind": "gsp", "variant": "10", "aar": "2025-26", "v": None, "n": None, "st": "skjermet",
     "nst": "skjermet", "kilde_for_fasit": "Konstruert testfil"},
    {"enhet": "900000004", "ind": "gsp", "variant": "10", "aar": "2025-26", "st": "tom", "kilde_for_fasit": "Konstruert testfil"},
    {"enhet": "F90", "ind": "gsp", "variant": "10", "aar": "2024-25", "v": 41.9, "n": 1250, "kilde_for_fasit": "Konstruert testfil"},
    {"enhet": "K9102", "ind": "elever", "variant": "alle", "aar": "2025-26", "v": 345, "kilde_for_fasit": "Konstruert testfil"},
    {"type": "sum_skoler_lik_land", "ind": "elever", "variant": "*", "aar": "*", "felt": "v",
     "kilde_for_fasit": "Sum av skolene pluss sentral rad er landstallet"},
    {"type": "sum_skoler_lik_land", "ind": "gsp", "variant": "10", "aar": "2025-26", "felt": "n", "skjermet": "nedre_grense",
     "kilde_for_fasit": "Skjermede skoler gjør at summen er en nedre grense"},
]


class Fasit(MedMappe):
    def setUp(self):
        super().setUp()
        self.lager = self.rot / "mellomlager"
        self.fasitmappe = self.rot / "fasit"
        self.fasitmappe.mkdir()
        self.tall, self.avvist = bygg_mini(self.lager)

    def fasit(self, poster, navn="mini.json"):
        (self.fasitmappe / navn).write_text(json.dumps(poster, ensure_ascii=False), encoding="utf-8")

    def sjekk(self):
        return sjekk_fasit.sjekk(self.fasitmappe, self.lager)

    def kjor(self, *ekstra):
        ut = io.StringIO()
        with contextlib.redirect_stdout(ut):
            kode = sjekk_fasit.main(["--fasit", str(self.fasitmappe), "--mellomlager", str(self.lager), *ekstra])
        return kode, ut.getvalue()

    def test_mellomlageret_fra_testfilen(self):
        self.assertEqual(len(self.tall), 9 * 4)        # 9 enheter, 4 tall per enhet, også tomme og skjermede
        self.assertEqual(len(self.avvist), 4)
        self.assertEqual(mellom.kontroller_unike_nokler(self.lager), [])
        self.assertEqual(mellom.kontroller_katalog(self.lager), [])
        d = mellom.dekning(self.tall)
        self.assertEqual(d[("gsp", "10", "2025-26")], {"rad": 4, "tall": 2, "skjermet": 1, "tom": 1, "ugyldig": 0, "andre": 5})
        self.assertEqual(d[("elever", "alle", "2025-26")], {"rad": 4, "tall": 3, "skjermet": 0, "tom": 1, "ugyldig": 0, "andre": 5})

    def test_fasit_som_stemmer(self):
        self.fasit(FASIT_SOM_STEMMER)
        avvik, telling = self.sjekk()
        self.assertEqual(avvik, [])
        self.assertEqual((telling["kontrolltall"], telling["regler"], telling["summer"]), (7, 2, 3))
        self.assertEqual((telling["linjer"], telling["avviste_linjer"]), (36, 4))
        kode, ut = self.kjor("--vis")
        self.assertEqual(kode, 0)
        self.assertIn("0 avvik", ut)
        self.assertIn("3 skoler gir 12 345, avviste (sentralt) gir 55, i alt 12 400; landet har 12 400", ut)
        self.assertIn("2 skoler gir 1 309", ut)

    def test_feil_verdi_meldes_og_gir_feilkode(self):
        self.fasit([dict(FASIT_SOM_STEMMER[1], v=47.2), dict(FASIT_SOM_STEMMER[2], n=211), FASIT_SOM_STEMMER[0]])
        avvik, _ = self.sjekk()
        self.assertEqual(len(avvik), 2)
        self.assertIn("v er 47.1, fasiten sier 47.2", avvik[0])
        self.assertIn("mini.json nr. 1", avvik[0])
        self.assertIn("Konstruert testfil", avvik[0])
        self.assertIn("n er 210, fasiten sier 211", avvik[1])
        kode, ut = self.kjor()
        self.assertEqual(kode, 1)
        self.assertIn("2 avvik", ut)
        self.assertEqual(ut.count("AVVIK"), 2)

    def test_tall_mot_skjermet_og_null_mot_tall(self):
        self.fasit([dict(FASIT_SOM_STEMMER[3], v=40.0),                     # fasiten har tall, linjen er skjermet
                    dict(FASIT_SOM_STEMMER[1], v=None),                     # fasiten sier null, linjen har tall
                    dict(FASIT_SOM_STEMMER[4], st="skjermet")])             # tom er ikke skjermet
        avvik, _ = self.sjekk()
        self.assertEqual(len(avvik), 3)
        self.assertIn("v er None, fasiten sier 40.0", avvik[0])
        self.assertIn("v er 47.1, fasiten sier None", avvik[1])
        self.assertIn("st er 'tom', fasiten sier 'skjermet'", avvik[2])

    def test_linje_som_mangler_meldes(self):
        self.fasit([{"enhet": "900000007", "ind": "gsp", "variant": "10", "aar": "2025-26", "v": 40.0, "kilde_for_fasit": "x"},
                    {"enhet": "900000001", "ind": "gsp", "variant": "10", "aar": "2025-26", "utvalg": "off", "v": 47.1,
                     "kilde_for_fasit": "x"}])
        avvik, _ = self.sjekk()
        self.assertEqual(len(avvik), 2)
        self.assertTrue(all("finnes ikke i mellomlageret" in a for a in avvik))

    def test_sum_uten_sentral_rad_stemmer_ikke(self):
        regel = FASIT_SOM_STEMMER[7]
        self.fasit([dict(regel, avvist_grunner=[])])
        avvik, telling = self.sjekk()
        self.assertEqual(telling["summer"], 2)
        self.assertEqual(len(avvik), 1)                 # elever i alt. 1. trinn stemmer uten den sentrale raden.
        self.assertIn("elever alle 2025-26", avvik[0])
        self.assertIn("i alt 12 345; landet har 12 400; forskjell -55", avvik[0])
        (self.lager / "avvist" / "mini.jsonl.gz").unlink()
        self.fasit([regel])
        self.assertEqual(len(self.sjekk()[0]), 1)

    def test_skjermede_skoler_i_summen(self):
        regel = dict(FASIT_SOM_STEMMER[8])
        del regel["skjermet"]
        self.fasit([regel])
        avvik, _ = self.sjekk()
        self.assertEqual(len(avvik), 1)
        self.assertIn("1 skoler er skjermet", avvik[0])
        # Som nedre grense: summen kan ikke være over landstallet.
        self.tall = [dict(l, n=1300) if (l["enhet"], l["ind"], l["aar"]) == ("I", "gsp", "2025-26") else l for l in self.tall]
        mellom.skriv_tall("mini", self.tall, rot=self.lager)
        self.fasit([FASIT_SOM_STEMMER[8]])
        avvik, _ = self.sjekk()
        self.assertEqual(len(avvik), 1)
        self.assertIn("større enn landstallet", avvik[0])

    def test_sum_av_desimaltall_er_noyaktig(self):
        linjer = [linje(enhet="900000011", ind="aarsverk", variant="alle", v=0.1, n=None),
                  linje(enhet="900000012", ind="aarsverk", variant="alle", v=0.2, n=None),
                  linje(enhet="I", ind="aarsverk", variant="alle", v=0.3, n=None)]
        mellom.skriv_tall("desimaler", linjer, rot=self.lager)
        self.fasit([{"type": "sum_skoler_lik_land", "ind": "aarsverk", "variant": "alle", "aar": "2025-26", "felt": "v"}])
        self.assertEqual(self.sjekk()[0], [])
        self.assertNotEqual(0.1 + 0.2, 0.3)             # derfor summeres det ikke med flyttall

    def test_regel_uten_landslinje_og_uten_skoler(self):
        self.fasit([{"type": "sum_skoler_lik_land", "ind": "elever", "variant": "alle", "aar": "2030-31", "felt": "v"},
                    {"type": "sum_skoler_lik_land", "ind": "finnes_ikke", "variant": "*", "aar": "*", "felt": "v"},
                    {"type": "sum_skoler_lik_land", "ind": "elever", "variant": ["alle", "1"], "aar": ["2025-26"], "felt": "n"}])
        avvik, _ = self.sjekk()
        self.assertEqual(len(avvik), 4)
        self.assertIn("ingen linje for elever med aar '2030-31'", avvik[0])
        self.assertIn("ingen linje for finnes_ikke", avvik[1])
        self.assertTrue(all("landslinjen har ikke noe tall i n" in a for a in avvik[2:]))

    def test_feil_i_fasiten_er_avvik(self):
        self.fasit([{"type": "ukjent_regel", "ind": "elever"},
                    {"enhet": "I", "ind": "elever", "variant": "alle", "aar": "2025-26", "v": 12400},      # uten kilde
                    {"enhet": "I", "ind": "elever", "variant": "alle", "aar": "2025-26", "kilde_for_fasit": "x"},  # uten verdi
                    {"enhet": "I", "ind": "elever", "variant": "alle", "aar": "2025-26", "verdi": 1, "kilde_for_fasit": "x"},
                    {"type": "sum_skoler_lik_land", "ind": "elever", "variant": "*", "aar": "*"},           # uten felt
                    "tekst"])
        avvik, telling = self.sjekk()
        self.assertEqual(len(avvik), 6)
        self.assertTrue(all(a.startswith("FASIT mini.json nr.") for a in avvik))
        self.assertEqual((telling["kontrolltall"], telling["regler"]), (0, 0))
        self.assertEqual(self.kjor()[0], 1)
        (self.fasitmappe / "odelagt.json").write_text("{", encoding="utf-8")
        self.assertEqual(len(self.sjekk()[0]), 7)

    def test_ingenting_aa_kontrollere_gir_egen_feilkode(self):
        self.assertEqual(self.kjor()[0], 2)                         # ingen fasitfiler
        self.fasit([])
        self.assertEqual(self.kjor()[0], 2)                         # tom fasit
        self.fasit(FASIT_SOM_STEMMER)
        for sti in (self.lager / "tall").iterdir():
            sti.unlink()
        self.assertEqual(self.kjor()[0], 2)                         # tomt mellomlager

    def test_samme_nokkel_i_to_filer_og_ugyldig_linje_er_avvik(self):
        self.fasit(FASIT_SOM_STEMMER)
        mellom.skriv_tall("dobbel", [l for l in self.tall if l["enhet"] == "K9101" and l["ind"] == "gsp"], rot=self.lager)
        avvik, _ = self.sjekk()
        self.assertEqual(len(avvik), 2)
        self.assertTrue(all(a.startswith("MELLOMLAGER nøkkelen ('K9101', 'gsp', '10',") for a in avvik))
        (self.lager / "tall" / "dobbel.jsonl.gz").unlink()
        with gzip.open(self.lager / "tall" / "tuklet.jsonl.gz", "wt", encoding="utf-8") as f:
            f.write(json.dumps(linje(n=229.5)) + "\n")
        avvik, _ = self.sjekk()
        self.assertEqual(len(avvik), 1)
        self.assertIn("tuklet.jsonl.gz linje 1", avvik[0])

    def test_kontrollen_av_mellomlageret_fra_kommandolinjen(self):
        ut = io.StringIO()
        with contextlib.redirect_stdout(ut):
            kode = mellom.main([str(self.lager)])
        self.assertEqual(kode, 0)
        self.assertIn("mini.jsonl.gz: 36 linjer, alle gyldige", ut.getvalue())
        self.assertIn("0 avvik", ut.getvalue())
        (self.lager / "katalog" / "mini.json").unlink()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(mellom.main([str(self.lager)]), 1)
            self.assertEqual(mellom.main([str(self.rot / "finnes_ikke")]), 2)


if __name__ == "__main__":
    unittest.main()
