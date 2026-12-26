"""Tester for bygg/les_sb_tillegg.py. Kjør: python3 -I kontroll/test_les_sb_tillegg.py

Den første delen bruker små, konstruerte tabeller i samme form som råfilene. Alt i dem er
oppdiktet: organisasjonsnumrene 900000001 og oppover, fylke 90 og kommune 9001 finnes ikke.
Den andre delen kontrollerer mellomlager_tillegg/ mot tall fra rapporten fra hentingen
(26.12.2026), som er talt uten denne leseren. Den hoppes over når mappen ikke finnes.
"""
import json
import re
import sys
import unittest
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bygg import les_sb_tillegg as les, mellom, udircsv  # noqa: E402

GS = ["EnhetNivaa", "Nasjonaltkode", "Fylkekode", "Kommunekode", "Organisasjonsnummer", "Nasjonalt", "Fylke", "Kommune", "EnhetNavn"]
VGS = [k for k in GS if k not in ("Kommunekode", "Kommune")]


def tabell(kolonner, rader, vgs=False, navn="oppdiktet"):
    """rader: [(kode, verdier)]. Koden sier nivået: I, F90, K9001, ellers skolenivå."""
    nokler, linjer = (VGS if vgs else GS), []
    for kode, verdier in rader:
        if kode == "I":
            felt = {"EnhetNivaa": "1", "Organisasjonsnummer": "I", "Fylkekode": "00", "Kommunekode": "0000"}
        elif kode[0] == "F":
            felt = {"EnhetNivaa": "2", "Organisasjonsnummer": kode[1:], "Fylkekode": kode[1:], "Kommunekode": "0000"}
        elif kode[0] == "K":
            felt = {"EnhetNivaa": "3", "Organisasjonsnummer": kode[1:], "Fylkekode": kode[1:3], "Kommunekode": kode[1:]}
        else:
            felt = {"EnhetNivaa": "3" if vgs else "4", "Organisasjonsnummer": kode, "Fylkekode": "90", "Kommunekode": "9001"}
        felt.update({"Nasjonaltkode": "I", "Nasjonalt": "Oppdiktet land", "Fylke": "Oppdiktet fylke", "Kommune": "Oppdiktet kommune",
                     "EnhetNavn": "Oppdiktet kommune (SENTRALT)" if kode.endswith("S") else "Oppdiktet skole"})
        linjer.append("\t".join([felt[n] for n in nokler] + list(verdier)))
    tekst = "sep=\t\n" + "\t".join(nokler + kolonner) + "\n" + "\n".join(linjer) + "\n"
    data = tekst.encode("utf-16-le")
    return udircsv.tolk_tabell(data, navn), data


def finn(ut, omraade, enhet, ind, variant=None, avvist=False):
    treff = [x for x in (ut.avvist if avvist else ut.tall)[omraade]
             if x["enhet"] == enhet and x["ind"] == ind and variant in (None, x["variant"])]
    assert len(treff) == 1, (enhet, ind, treff)
    return treff[0]


class Fag(unittest.TestCase):
    MONSTER = r"(?P<aar>\d{4}-\d{2})\.(?P<fag>.+)\.Antall"
    OVERSETT = {"Tysk": "spraak.tysk", "Spansk": "spraak.spansk"}

    def les(self, rader, elevtall):
        t, data = tabell(["2026-27.Tysk.Antall", "2026-27.Spansk.Antall"], rader)
        ut = les.Samler()
        les.les_fag("spraak", t, self.MONSTER, self.OVERSETT, elevtall, les.sted_per_rad(data), ut)
        return ut

    def test_tom_er_null_bare_naar_alle_elevene_er_gjort_rede_for(self):
        ut = self.les([("900000001", ("30", "")), ("900000002", ("30", "")), ("900000003", ("30", ""))],
                      {"900000001": 30, "900000002": 31})
        self.assertEqual((finn(ut, "spraak", "900000001", "spraak.spansk")["st"], finn(ut, "spraak", "900000001", "spraak.spansk")["v"]), ("tall", 0))
        self.assertEqual(finn(ut, "spraak", "900000002", "spraak.spansk")["st"], "tom")
        self.assertEqual(finn(ut, "spraak", "900000003", "spraak.spansk")["st"], "tom")   # skolens elevtall er ukjent

    def test_skjermet_er_verken_tall_eller_null(self):
        ut = self.les([("900000001", ("*", "")), ("900000002", ("30", "*"))], {"900000001": 0, "900000002": 30})
        for enhet, ind, st in (("900000001", "spraak.tysk", "skjermet"), ("900000001", "spraak.spansk", "tom"),
                               ("900000002", "spraak.spansk", "skjermet")):
            linje = finn(ut, "spraak", enhet, ind)
            self.assertEqual((linje["st"], linje["v"], linje["n"]), (st, None, None))

    def test_flere_elever_i_fagene_enn_paa_trinnene_stopper(self):
        with self.assertRaises(les.Stopp):
            self.les([("900000001", ("30", "5"))], {"900000001": 30})

    def test_ukjent_fag_stopper(self):
        t, data = tabell(["2026-27.Gresk.Antall"], [("900000001", ("3",))])
        with self.assertRaises(les.Stopp):
            les.les_fag("spraak", t, self.MONSTER, self.OVERSETT, {}, les.sted_per_rad(data), les.Samler())

    def test_elever_meldt_baade_sentralt_og_ved_skolen(self):
        ut = self.les([("I", ("1060", "10")), ("K9001", ("60", "10")), ("900000001", ("30", "5")), ("900000009S", ("30", "5"))],
                      {"900000001": 35, "K9001": 35})
        self.assertEqual((finn(ut, "spraak", "K9001", "spraak.tysk")["st"], finn(ut, "spraak", "K9001", "spraak.tysk")["raa"]), ("ugyldig", "60"))
        self.assertEqual(finn(ut, "spraak", "I", "spraak.spansk")["st"], "ugyldig")
        self.assertEqual(finn(ut, "spraak", "900000001", "spraak.tysk")["v"], 30)
        self.assertEqual(finn(ut, "spraak", "900000009S", "spraak.tysk", avvist=True)["grunn"], "sentralt")

    def test_sentral_rad_med_andre_elever_er_ikke_dobbelt(self):
        ut = self.les([("K9001", ("40", "5")), ("900000001", ("30", "5")), ("900000009S", ("10", ""))], {"900000001": 35, "K9001": 45})
        self.assertEqual(finn(ut, "spraak", "K9001", "spraak.tysk")["v"], 40)


class Sfo(unittest.TestCase):
    KOLONNER = [f"2026-27.{navn}.Alle eierformer.Snitt" for navn in les.SFO_BETALING]

    def les(self, rader, register):
        t, data = tabell(self.KOLONNER, rader)
        ut = les.Samler()
        return ut, les.les_sfo_betaling(t, les.sted_per_rad(data), register, ut)[0]

    def test_aapenbare_feil_forkastes_og_smitter_til_snittet(self):
        ut, feil = self.les([
            ("K9001", ("2000", "3000", "1500", "617", "10")),
            ("900000001", ("2000", "3000", "2000", "22", "12")), ("900000002", ("2000", "3000", "2000", "22", "12")),
            ("900000003", ("2000", "3000", "1960", "2 420", "12")), ("900000004", ("2000", "3000", "40", "4", "4")),
        ], {f"90000000{i}": "O" for i in range(1, 5)})
        self.assertEqual(set(feil.values()), {"timer over", "timer under", "pris under"})
        linje = finn(ut, "sfo", "900000003", "sfo.timer.heltid")
        self.assertEqual((linje["st"], linje["v"], linje["raa"]), ("ugyldig", None, "2 420"))
        self.assertEqual(finn(ut, "sfo", "900000004", "sfo.pris.deltid")["st"], "ugyldig")
        self.assertEqual(finn(ut, "sfo", "900000004", "sfo.timer.deltid")["st"], "ugyldig")
        self.assertEqual(finn(ut, "sfo", "K9001", "sfo.timer.heltid")["st"], "ugyldig")
        self.assertEqual(finn(ut, "sfo", "K9001", "sfo.pris.heltid", "4")["v"], 3000)

    def test_lav_pris_ved_privat_skole_og_i_liten_kommune_beholdes(self):
        steder = {"a": "1", "b": "1", "c": "1", "d": "2", "e": "2"}
        rader = {e: {("sfo.pris.heltid", "1-3"): v} for e, v in dict(a=66, b=2000, c=2000, d=100, e=2000).items()}
        self.assertEqual(les.finn_sfo_feil(rader, steder, {"b", "c", "d", "e"}), {})
        self.assertEqual(len(les.finn_sfo_feil(rader, steder, {"a", "b", "c", "d", "e"})), 1)

    def test_snitt_som_ikke_er_snittet_av_skolene_stopper(self):
        with self.assertRaises(les.Stopp):
            self.les([("K9001", ("2500", "", "", "", "")), ("900000001", ("2000", "", "", "", ""))], {"900000001": "O"})

    def test_sfo_uten_kobling_til_skole_avvises(self):
        ut, _ = self.les([("900000001", ("2000", "", "", "", "")), ("900000002", ("2000", "", "", "", ""))], {"900000001": "O"})
        self.assertEqual(finn(ut, "sfo", "900000002", "sfo.pris.heltid", "1-3", avvist=True)["grunn"], "sfo_uten_skole")
        self.assertFalse([x for x in ut.tall["sfo"] if x["enhet"] == "900000002"])

    def test_barn_uten_tall_for_heltid_er_tom_og_ikke_null(self):
        t, data = tabell([f"{navn}.2026-27.Alle eierformer.1.-4. årstrinn.Alle trinn.Antall barn" for navn in les.SFO_BARN],
                         [("900000001", ("20", ""))])
        ut = les.Samler()
        les.les_sfo_barn(t, les.sted_per_rad(data), {"900000001": "O"}, ut)
        linje = finn(ut, "sfo", "900000001", "sfo.barn.heltid")
        self.assertEqual((linje["st"], linje["v"], linje["n"]), ("tom", None, 20))


class Overganger(unittest.TestCase):
    def les(self, celler):
        """celler: {(kategori, overgang): (andel, elever, antall)} for én skole."""
        kolonner, verdier = [], []
        for (kategori, overgang), tre in celler.items():
            for maal, v in zip(("Andel overganger", "Antall elever", "Antall overganger"), tre):
                kolonner.append(f"2025.Yrkesfaglig.Alle utdanningsprogram.Alle programområder.Alle kjønn.{kategori}.{overgang}.{maal}")
                verdier.append(v)
        ut = les.Samler()
        les.les_overganger(tabell(kolonner, [("900000001", verdier)], vgs=True)[0], "yrkesfag", "vg2", ut)
        return ut

    ALLE = ("Progresjon", "Alle overganger")
    BEDRIFT = ("Progresjon", "Overgang til opplæring i bedrift")
    IKKE = ("Ikke progresjon", "Alle overganger")

    def test_andel_antall_og_nevner(self):
        ut = self.les({self.ALLE: ("90,0", "50", "45"), self.BEDRIFT: ("60,0", "50", "30")})
        linje = finn(ut, "overganger", "900000001", "vovergang.yrk.til_bedrift", "vg2")
        self.assertEqual((linje["v"], linje["n"], linje["aar"]), (60.0, 50, "2025"))
        self.assertEqual(finn(ut, "overganger", "900000001", "vovergang.yrk.til_bedrift.antall")["v"], 30)

    def test_tom_er_null_bare_naar_hovedgruppen_er_null(self):
        ut = self.les({self.ALLE: ("0,0", "5", "0"), self.BEDRIFT: ("", "", "")})
        self.assertEqual(finn(ut, "overganger", "900000001", "vovergang.yrk.til_bedrift")["v"], 0.0)
        with self.assertRaises(les.Stopp):
            self.les({self.ALLE: ("40,0", "5", "2"), self.BEDRIFT: ("", "", "")})

    def test_ett_skjermet_utfall_alene_stopper(self):
        rep, ute = ("Ikke progresjon", "Repetisjon"), ("Ikke progresjon", "Ute av videregående opplæring")
        celler = {self.ALLE: ("80,0", "50", "40"), self.IKKE: ("20,0", "50", "10"), rep: ("*", "50", "*")}
        ut = self.les({**celler, ute: ("*", "50", "*")})
        self.assertEqual(finn(ut, "overganger", "900000001", "vovergang.yrk.ute")["st"], "skjermet")
        with self.assertRaises(les.Stopp):
            self.les({**celler, ute: ("12,0", "50", "6")})


class Programomraader(unittest.TestCase):
    def les(self, program):
        kolonne = "2025-26.Vg2.Alle eierformer.Alle kjønn.Antall elever"
        t = {k: tabell([kolonne], rader, vgs=True)[0] for k, rader in {
            "f1": [("I", ("30",)), ("900000001", ("20",)), ("900000002", ("10",))], "f2": [("I", ("8",)), ("900000001", ("8",))]}.items()}
        poster = [{"navn": f, "programomraader": [{"kode": k, "trinn": 2}]} for f, k in (("f1", "XXAAA2"), ("f2", "XXBBB2"))]
        liste = {k: {"navn": k, "program": "xx", "trinn": "vg2", "elever": n} for k, n in (("XXAAA2", 30), ("XXBBB2", 8), ("XXCCC2", 1))}
        ut = les.Samler()
        ikke_hentet = les.les_programomraader(t, poster, liste, {("xx", "vg2", e): (v, "p") for e, v in program.items()}, ut)
        return ut, ikke_hentet

    def test_null_naar_omraadene_gaar_opp_i_programmet_ellers_tom(self):
        ut, ikke_hentet = self.les({"I": 39, "900000001": 28, "900000002": 11})
        self.assertEqual(ikke_hentet, ["XXCCC2"])
        self.assertEqual(finn(ut, "programomraader", "900000001", "velever.omr.xxbbb2")["v"], 8)
        self.assertEqual(finn(ut, "programomraader", "900000002", "velever.omr.xxbbb2")["st"], "tom")   # én elev går på det som mangler

    def test_sum_som_ikke_gaar_opp_i_landet_stopper(self):
        with self.assertRaises(les.Stopp):
            self.les({"I": 40, "900000001": 28, "900000002": 12})


class Mestringsnivaa(unittest.TestCase):
    def les(self, nivaaer):
        maal = ["Skalapoeng", "Usikkerhet", "Antall elever deltatt"] + [f"Mestringsnivå {i}" for i in (1, 2, 3)]
        t, _ = tabell([f"2026-27.Lesing.5. årstrinn.Alle eierformer.Alle kjønn.{m}" for m in maal], [("900000001", ("50", "2,0", "40", *nivaaer))])
        ut = les.Samler()
        les.les_np(t, ut)
        return ut

    def test_nivaaer(self):
        self.assertEqual(finn(self.les(("20,0", "50,0", "30,0")), "np", "900000001", "np.lesing.nivaa3", "5")["v"], 30.0)
        self.assertEqual(finn(self.les(("*", "80,0", "*")), "np", "900000001", "np.lesing.nivaa1")["st"], "skjermet")

    def test_ett_skjermet_nivaa_eller_feil_sum_stopper(self):
        for nivaaer in (("*", "80,0", "10,0"), ("20,0", "50,0", "10,0")):
            with self.assertRaises(les.Stopp):
                self.les(nivaaer)


class Delt(unittest.TestCase):
    def linje(self, ind, v, st="tall"):
        celle = v if st == "tall" else udircsv.Celle("skjermet", None, "*")
        return mellom.lag_linje("900000001", ind, "alle", "2025-26", "f", celle, n=100 if st == "tall" else None)

    def test_skjermet_del_som_kan_regnes_ut_blir_funnet(self):
        samlet = {("900000001", "vsluttet.antall", "alle", "2025-26"): dict(self.linje("vsluttet.antall", 9), n=200)}
        for sfb, yrk, ventet in ((("tall"), ("skjermet"), 1), (("skjermet"), ("skjermet"), 0), (("tall"), ("tall"), 0)):
            linjer = [self.linje("vsluttet.sfb.antall", 4, sfb), self.linje("vsluttet.yrk.antall", 5, yrk)]
            like, ulike, utledbar = les.kontroller_delte(linjer, samlet)
            self.assertEqual((ulike, sum(utledbar.values())), ([], ventet))


@unittest.skipUnless((les.UTMAPPE / "katalog" / "sb_tillegg.json").is_file(), "mellomlager_tillegg/ er ikke laget")
class Mellomlager(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dekning, cls.verdi, cls.ulike_null = defaultdict(Counter), {}, Counter()
        for sti in mellom.tallfiler(les.UTMAPPE):
            for x in mellom.les_tall(sti):
                if mellom.er_orgnr(x["enhet"]):
                    cls.dekning[(x["ind"], x["variant"], x["aar"])][x["st"]] += 1
                    cls.ulike_null[x["ind"]] += x["st"] == "tall" and x["v"] > 0
                if x["enhet"] in ("I", "974565285", "975286312"):
                    cls.verdi[(x["enhet"], x["ind"], x["variant"], x["aar"])] = x
        for sti in mellom.avvistfiler(les.UTMAPPE):   # hentingen talte også radene som ikke er skoler
            for x in mellom.les_avvist(sti):
                cls.ulike_null[x["ind"]] += x["st"] == "tall" and x["v"] > 0
        cls.katalog = {p["ind"]: p for p in mellom.les_katalog(les.UTMAPPE / "katalog" / "sb_tillegg.json")}

    def test_katalog_og_nokler(self):
        self.assertEqual(mellom.kontroller_katalog(les.UTMAPPE), [])
        self.assertEqual(mellom.kontroller_unike_nokler(les.UTMAPPE, stopp=False), [])

    def test_indikatorene_kolliderer_ikke_med_mellomlager(self):
        for sti in sorted((mellom.MELLOMLAGER / "katalog").glob("*.json")):
            self.assertFalse(set(self.katalog) & {p["ind"] for p in json.loads(sti.read_text(encoding="utf-8"))})

    def test_landstall(self):
        for ind, variant, aar, v in (
                ("vovergang.yrk.til_bedrift", "vg2", "2025", 47.2), ("vsluttet.sfb", "alle", "2025-26", 1.7),
                ("vsluttet.yrk", "alle", "2025-26", 5.3), ("sfo.barn", "1-4", "2026-27", 180883),
                ("sfo.barn.heltid", "1-4", "2026-27", 92827), ("velever.omr.stusp1", "vg1", "2025-26", 28417),
                ("velever.omr.stssa2", "vg2", "2025-26", 16284)):
            self.assertEqual(self.verdi[("I", ind, variant, aar)]["v"], v, ind)

    def test_dekning(self):
        for ind, variant, aar, tall, skjermet in (
                ("vsluttet.sfb", "alle", "2025-26", 249, 147), ("vsluttet.yrk", "alle", "2025-26", 189, 124),
                ("vfravaer.sfb.vitnemaal.dager_median", "alle", "2025-26", 307, 62),
                ("vfravaer.yrk.vitnemaal.dager_median", "alle", "2025-26", 241, 65),
                ("vovergang.yrk.til_bedrift", "vg2", "2025", 297 + 3, 0), ("vovergang.yrk.ute", "vg2", "2025", 134 + 5, 161),
                ("vovergang.sfb.ute", "vg1", "2025", 187 + 30, 131)):   # + tomme celler som er bevist å være 0
            d = self.dekning[(ind, variant, aar)]
            self.assertEqual((d["tall"], d["skjermet"]), (tall, skjermet), ind)
        for ind, skoler in (("spraak.spansk", 780), ("spraak.tysk", 821), ("spraak.fransk", 385), ("arbeidslivsfag", 1012)):
            self.assertEqual(self.ulike_null[ind], skoler, ind)

    def test_aapenbare_feil_i_kilden_vises_ikke(self):
        self.assertEqual(self.verdi[("974565285", "sfo.timer.heltid", "alle", "2026-27")]["st"], "ugyldig")
        self.assertEqual(self.verdi[("975286312", "sfo.pris.deltid", "4", "2026-27")]["st"], "ugyldig")

    def test_tekstene_er_for_foreldre(self):
        ord_ = re.compile(r"\b(csv|null|kolonne\w*|celle\w*|linje\w*|råfil\w*|avvist|variant\w*|indikator\w*|nevner\w*|"
                          r"færre enn|under \d|minst \d|organisasjonsnummer|register\w*)\b", re.I)
        for post in self.katalog.values():
            for tekst in [post["navn"], *post["forbehold"], *post["aar_forbehold"].values()]:
                self.assertIsNone(ord_.search(tekst), f"{post['ind']}: {tekst}")


if __name__ == "__main__":
    unittest.main()
