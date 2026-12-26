"""Tester for bygg/les_ssb.py. Kjør: python3 -I kontroll/test_les_ssb.py

Den første delen bruker en liten, konstruert tabell i samme form som SSBs JSON-stat. Tallene er oppdiktet.
Den andre delen kontrollerer mellomlager_ssb/ mot tall SSB selv har publisert andre steder enn i
tabelluttrekket: tabell 1 og 3 på statistikksiden og de to tabellene i artikkelen «Utvikling i gjennomføring
i videregående opplæring» (begge korrigert av SSB 20.07.2026, lest 26.12.2026). Den hoppes over når mappen ikke finnes.
"""
import copy
import itertools
import json
import sys
import unittest
from decimal import Decimal
from pathlib import Path

ROT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROT))
from bygg import les_ssb as les, mellom  # noqa: E402

REGIONER = {"01-99": "I alt", "04": "Hedmark (-2019)", "19": "Troms - Romsa (-2019)"}


def json_stat(antall, tid=("2018-2024", "2019-2025"), tegn=None):
    """antall: (region, fullføringsgrad, program, tid) -> antall for begge kjønn. Alt annet er 0."""
    kategorier = [REGIONER, les.NIVAA, {k: v[1] for k, v in les.PROGRAM.items()}, les.KJONN,
                  {"Personer": "Elever", "Prosent": "Andel elever (prosent)"}, {t: t for t in tid}]
    dim = {n: {"category": {"index": {k: i for i, k in enumerate(kat)}, "label": dict(kat)}}
           for n, kat in zip(les.DIMENSJONER, kategorier)}
    dim["ContentsCode"]["category"]["unit"] = {k: {"base": b, "decimals": d} for k, (b, d) in les.INNHOLD.items()}
    verdier, status = [], {}
    for i, (r, x, p, k, c, t) in enumerate(itertools.product(*kategorier)):
        if tegn and (r, t) in tegn:
            verdier.append(None)
            status[str(i)] = tegn[r, t]
            continue
        n = antall.get((r, x, p, t), 0) if k == "0" else 0
        if c == "Prosent":
            alle = antall.get((r, "5", p, t), 0) if k == "0" else 0
            n = float(les.rund(Decimal(100 * n) / alle)) if alle else 0
        verdier.append(n)
    return {"class": "dataset", "label": "14867: Gjennomføring i videregående opplæring, oppdiktet", "updated": "2026-01-02T06:00:00Z",
            "id": list(les.DIMENSJONER), "size": [len(k) for k in kategorier], "dimension": dim, "value": verdier, "status": status}


def fordel(region, tid, deler, program="00"):
    """deler: antall for 1a, 2a, 4b, 003a, 8b, 9."""
    return {(region, "5", program, tid): sum(deler),
            **{(region, x, program, tid): n for x, n in zip(list(les.NIVAA)[1:], deler)}}


class Tabellen(unittest.TestCase):
    T = "2019-2025"

    def tabell(self, **kw):
        d = {}
        for r, deler in (("04", (333, 333, 334, 0, 0, 0)), ("19", (1, 2, 0, 0, 0, 0)), ("01-99", (334, 335, 334, 0, 0, 0))):
            d.update(fordel(r, self.T, deler))
        return json_stat(d, **kw)

    def test_andelen_regnes_av_antall_og_ikke_av_avrundede_andeler(self):
        d = fordel("04", self.T, (1005, 1005, 6990, 0, 0, 0))      # 11,1667 + 11,1667 = 22,3333; avrundet hver for seg 11,2 + 11,2 = 22,4
        d.update(fordel("01-99", self.T, (1005, 1005, 6990, 0, 0, 0)))
        t = les.Tabell(json_stat(d))
        self.assertEqual(les.andel(t, "04", ("1a", "2a"), "00", self.T), (22.3, 9000))
        self.assertEqual(les.andel(t, "04", ("1a",), "00", self.T), (11.2, 9000))
        self.assertEqual(len(les.kontroller_tabell(t)), 3)

    def test_halv_opp(self):
        self.assertEqual([str(les.rund(x)) for x in ("82.05", "82.15", "82.0499")], ["82.1", "82.2", "82.0"])

    def test_ingen_elever_gir_tom_og_ikke_null_prosent(self):
        self.assertEqual(les.andel(les.Tabell(self.tabell()), "04", ("1a", "2a"), "01", self.T), (None, 0))

    def test_ssbs_tegn(self):
        for tegn, ventet in ((".", None), ("..", None), (":", "skjermet")):
            t = les.Tabell(self.tabell(tegn={("19", "2018-2024"): tegn}))
            self.assertEqual(les.andel(t, "19", ("1a", "2a"), "00", "2018-2024"), (ventet, None))
        linje = [x for x in les.lag_linjer(t)[0] if x["enhet"] == "F19" and x["aar"] == "2018"][0]
        self.assertEqual((linje["st"], linje["v"], linje["n"]), ("skjermet", None, None))
        mellom.valider_linje(linje)
        with self.assertRaises(les.Stopp):
            les.Tabell(self.tabell(tegn={("19", "2018-2024"): "?"}))

    def test_perioden_er_aaret_kullet_begynte(self):
        t = les.Tabell(self.tabell())
        self.assertEqual(t.kull, {"2018": "2018-2024", "2019": "2019-2025"})
        self.assertEqual({x["aar"] for x in les.lag_linjer(t)[0]}, {"2018", "2019"})

    def test_endringer_i_kilden_stopper(self):
        def endre(f):
            d = copy.deepcopy(self.tabell())
            f(d)
            return d
        for f in (lambda d: d.update(label="14868: Noe annet"),
                  lambda d: d["dimension"]["FullforingVGO"]["category"]["label"].update({"2a": "Fullført noe annet"}),
                  lambda d: d["dimension"]["UtdProgram"]["category"]["label"].update({"01": "Yrkesfag"}),
                  lambda d: d["dimension"]["ContentsCode"]["category"]["unit"]["Prosent"].update(decimals=0),
                  lambda d: d["value"].pop(),
                  lambda d: d["value"].__setitem__(0, None)):
            with self.assertRaises(les.Stopp):
                les.Tabell(endre(f))

    def test_summer_som_ikke_stemmer_stopper(self):
        d = {}
        for r, deler in (("04", (3, 0, 0, 0, 0, 0)), ("01-99", (4, 0, 0, 0, 0, 0))):
            d.update(fordel(r, self.T, deler))
        with self.assertRaisesRegex(les.Stopp, "summerer ikke til landet"):
            les.kontroller_tabell(les.Tabell(json_stat(d)))
        d = {**fordel("04", self.T, (3, 0, 0, 0, 0, 0)), **fordel("01-99", self.T, (3, 0, 0, 0, 0, 0))}
        d["04", "5", "00", self.T] = 5
        with self.assertRaisesRegex(les.Stopp, "delene summerer ikke"):
            les.kontroller_tabell(les.Tabell(json_stat(d)))

    def test_fylkesnavn_uten_samisk_og_gyldighet(self):
        self.assertEqual(les.Tabell(self.tabell()).fylkesnavn("19"), "Troms")

    def test_navn_med_og_i_listen(self):
        self.assertEqual(les._liste(["Hordaland", "Sogn og Fjordane"]), "Hordaland samt Sogn og Fjordane")
        self.assertEqual(les._liste(["A", "B", "C"]), "A, B og C")


# ---------------------------------------------------------------- mot tall SSB har publisert

AAR = ["2014", "2015", "2016", "2017", "2018", "2019"]

# Statistikksiden, tabell 1, 2019-2025: program -> kjønn -> (elever, andel fullført).
TABELL_1 = {"00": {"0": (65293, 81.8), "1": (33682, 78.3), "2": (31611, 85.6)},
            "01": {"0": (35625, 90.8), "1": (15910, 88.9), "2": (19715, 92.3)},
            "02": {"0": (29668, 71.1), "1": (17772, 68.8), "2": (11896, 74.5)}}

# Artikkelen, tabell 1 og 2, «Ny tidsserie».
ARTIKKEL = {("vfullfort", "alle"): [79.6, 80.4, 81.1, 82.4, 82.0, 81.8],
            ("vfullfort.normert", "alle"): [65.8, 67.4, 68.1, 72.1, 71.8, 72.0],
            ("vfullfort.senere", "alle"): [13.8, 13.0, 13.0, 10.3, 10.2, 9.8],
            ("vfullfort", "vg1.SFB"): [89.1, 89.4, 89.5, 91.0, 91.2, 90.8],
            ("vfullfort", "vg1.YRK"): [68.5, 70.1, 69.8, 71.2, 71.1, 71.1]}

# Statistikksiden, tabell 3, 2019-2025: fylke -> (elever, på normert tid, på mer enn normert tid).
TABELL_3 = {"F01": (3615, 71.3, 9.4), "F02": (8022, 76.4, 7.9), "F03": (7000, 78.5, 6.8), "F04": (2324, 72.6, 8.9),
            "F05": (2337, 70.1, 10.7), "F06": (3384, 69.6, 10.1), "F07": (3096, 69.9, 10.0), "F08": (2263, 67.4, 12.4),
            "F09": (1556, 69.0, 10.5), "F10": (2561, 72.9, 9.7), "F11": (6302, 73.6, 9.9), "F12": (6332, 70.9, 10.2),
            "F14": (1572, 73.1, 11.1), "F15": (3444, 73.0, 10.3), "F50": (5632, 69.1, 12.0), "F18": (2967, 65.2, 12.0),
            "F19": (1958, 69.7, 9.9), "F20": (898, 60.1, 12.4)}


@unittest.skipUnless((ROT / "mellomlager_ssb/tall/ssb.jsonl.gz").exists(), "mellomlager_ssb/ er ikke bygget")
class MotSSB(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.linjer = {(x["enhet"], x["ind"], x["variant"], x["aar"]): x for x in mellom.les_tall(ROT / "mellomlager_ssb/tall/ssb.jsonl.gz")}
        cls.katalog = {p["ind"]: p for p in mellom.les_katalog(ROT / "mellomlager_ssb/katalog/ssb.json")}
        cls.visning = json.loads((ROT / "mellomlager_ssb/visning/ssb.json").read_text(encoding="utf-8"))

    def test_hovedtallene_paa_statistikksiden(self):
        for program, kjonn in TABELL_1.items():
            x = self.linjer["I", "vfullfort", les.PROGRAM[program][0], "2019"]
            self.assertEqual((x["n"], x["v"]), kjonn["0"])

    @unittest.skipUnless((ROT / "raadata/ssb/14867_data.json.gz").exists(), "råfilen finnes ikke")
    def test_hovedtallene_per_kjonn(self):
        t = les.Tabell(les.les_json(ROT / "raadata/ssb/14867_data.json.gz"))
        for program, kjonn in TABELL_1.items():
            for k, (n, v) in kjonn.items():
                self.assertEqual(les.andel(t, "01-99", ("1a", "2a"), program, "2019-2025", k), (v, n), (program, k))

    def test_tidsserien_i_artikkelen(self):
        avvik = [(ind, variant, aar, self.linjer["I", ind, variant, aar]["v"], ventet)
                 for (ind, variant), serie in ARTIKKEL.items() for aar, ventet in zip(AAR, serie)
                 if self.linjer["I", ind, variant, aar]["v"] != ventet]
        # Ett kjent avvik. Av antallet elever i tabellen: 53 375 av 65 035 = 82,07. Står som forbehold i katalogen.
        self.assertEqual(avvik, [("vfullfort", "alle", "2018", 82.1, 82.0)])
        self.assertIn("82,0", self.katalog["vfullfort"]["aar_forbehold"]["2018"])
        self.assertNotIn("82,0", self.katalog["vfullfort.normert"]["aar_forbehold"]["2018"])

    def test_avrundede_andeler_lagt_sammen_treffer_daarligere(self):
        def treff(verdi):
            return sum(verdi(variant, aar) == v for (ind, variant), serie in ARTIKKEL.items() if ind == "vfullfort"
                       for aar, v in zip(AAR, serie))
        self.assertEqual(treff(lambda va, a: self.linjer["I", "vfullfort", va, a]["v"]), 17)
        self.assertEqual(treff(lambda va, a: round(self.linjer["I", "vfullfort.normert", va, a]["v"]
                                                   + self.linjer["I", "vfullfort.senere", va, a]["v"], 1)), 15)

    def test_fylkene_i_tabell_3(self):
        for f, (n, normert, senere) in TABELL_3.items():
            a, b, c = (self.linjer[f, ind, "alle", "2019"] for ind in ("vfullfort", "vfullfort.normert", "vfullfort.senere"))
            self.assertEqual((a["n"], b["v"], c["v"]), (n, normert, senere), f)
            self.assertLessEqual(abs(a["v"] - normert - senere), 0.1001, f)
        med_tall = {k[0] for k, x in self.linjer.items() if k[3] == "2019" and x["st"] == "tall"}
        self.assertEqual(med_tall, set(TABELL_3) | {"I"})

    def test_gamle_koder_beholdes_og_nye_faar_ikke_tall(self):
        enheter = {k[0] for k in self.linjer}
        self.assertTrue({"F01", "F02", "F06", "F19"} <= enheter)
        self.assertFalse({"F30", "F31", "F32", "F33", "F34", "F38", "F39", "F40", "F42", "F46", "F54", "F55", "F56"} & enheter)
        for f, aar, st in (("F50", "2017", "tom"), ("F50", "2018", "tall"), ("F16", "2017", "tall"), ("F16", "2018", "tom")):
            self.assertEqual(self.linjer[f, "vfullfort", "alle", aar]["st"], st, (f, aar))

    def test_koblingen_til_dagens_fylker(self):
        kobling = {k["nr"]: k for k in self.visning["fylker"]}
        self.assertEqual(len(kobling), 15)
        siste = self.visning["siste"]
        for k in kobling.values():
            deler = [d["enhet"] for d in k["ssb"] if siste in d["kull"]]
            self.assertEqual(len(deler), 2 if k["type"] == "slaatt_sammen" else 1, k["navn"])
            for d in k["ssb"]:
                for aar in d["kull"]:
                    self.assertEqual(self.linjer[d["enhet"], "vfullfort", "alle", aar]["st"], "tall")
        self.assertEqual([d["navn"] for d in kobling["34"]["ssb"]], ["Hedmark", "Oppland"])
        self.assertEqual(kobling["33"]["ssb"][0]["enhet"], "F06")
        self.assertEqual((kobling["33"]["flyttet_ut"], kobling["33"]["flyttet_inn"]), (["Røyken", "Hurum"], ["Svelvik"]))
        self.assertEqual(kobling["11"]["tekst"], "")
        self.assertEqual({d for k in kobling.values() for x in k["ssb"] for d in [x["enhet"]]} | {"I", "F21"}, {k[0] for k in self.linjer})

    def test_utlandet_er_ikke_et_fylke(self):
        self.assertNotIn("F25", {k[0] for k in self.linjer})
        avvist = list(mellom.les_avvist(ROT / "mellomlager_ssb/avvist/ssb.jsonl.gz"))
        self.assertEqual({(x["enhet"], x["grunn"]) for x in avvist}, {("25", "utland_samlerad")})

    def test_kilde_og_lisens(self):
        for post in self.katalog.values():
            self.assertIn("Statistisk sentralbyrå", post["kilde"]["rapport"])
            self.assertIn("CC BY 4.0", post["kilde"]["rapport"])
        self.assertEqual(mellom.kontroller_katalog(ROT / "mellomlager_ssb"), [])
        self.assertIn("CC BY 4.0", self.visning["kildelinje"])
        for sti in (ROT / "mellomlager_ssb").rglob("*.json"):      # kontaktpersonene i SSBs metadata skal ikke følge med
            tekst = sti.read_text(encoding="utf-8")
            for x in ("@", "Kool", "Corneil"):
                self.assertNotIn(x, tekst, sti.name)


if __name__ == "__main__":
    unittest.main()
