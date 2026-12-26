"""Tester for bygg/les_eu_sporsmal.py. Kjør: python3 -I kontroll/test_les_eu_sporsmal.py

Råfilene lages av hjelperne i kontroll/test_les_eu.py. Alle enheter, navn og tall er oppdiktet.
Bare spørsmålskodene og ordlydene er kildens egne. Testene skriver bare i midlertidige mapper.
"""
import contextlib
import io
import sys
import unittest
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bygg import les_eu, les_eu_sporsmal as leser, mellom  # noqa: E402
from kontroll import test_les_eu as felles  # noqa: E402

AAR = felles.AAR
RO, BRYR, HJELP, FORSLAG = "EUSpoersmaal_Q6849", "EUSpoersmaal_Q6843", "EUSpoersmaal_Q6846", "EUSpoersmaal_Q6873"
SKOLE = "900000001"


def rad(nr, kode, hva="skole", **felt):
    """En rad for ett av de fire spørsmålene. alternativer er fem antall (tekster)."""
    s = leser.SPORSMAAL[kode]
    tekstkolonne = "Spørsmål" if "Spørsmål" in les_eu.HODER[nr] else "Spoersmaalnavn"
    alternativer = felt.pop("alternativer", None)
    if alternativer:
        felt.update({f"AntallBesvartSvaralternativ{i}": a for i, a in enumerate(alternativer, 1)})
    return felles.rad(nr, hva, ind=s.indikator[-4:], **{"SpoersmaalNivaa": "2", "Spoersmaalkode": kode, tekstkolonne: s.tekst, **felt})


def indikator(nr, kode, hva="skole", **felt):
    """Raden for indikatoren spørsmålet inngår i."""
    return felles.rad(nr, hva, ind=leser.SPORSMAAL[kode].indikator[-4:], **felt)


def grunnlag(nr):
    """Landsraden for alle fire spørsmålene. Leseren krever den i hver tabell og hvert år."""
    return [rad(nr, kode, "land") for kode in leser.SPORSMAAL]


class MedSporsmaal(felles.MedRaadata):
    def bygg_med(self, gs=(), vgs=(), aar=AAR):
        self.bygg({(148, aar): grunnlag(148) + list(gs), (152, aar): grunnlag(152) + list(vgs)})

    def les(self, tellinger=None):
        ut = io.StringIO()
        with contextlib.redirect_stderr(ut):
            kode = leser.kjor(self.raamappe, self.lager, tellinger=tellinger, stille=True)
        self.feil = ut.getvalue()
        return kode

    def skole(self, ind, variant="7", navn="eusp_gs"):
        return felles.kjerne(self.linjer(navn)[(SKOLE, ind, variant, AAR, "alle")])


class Sporsmaalene(unittest.TestCase):
    def test_koder_ordlyd_og_indikator(self):
        self.assertEqual({k: (s.ind, s.indikator, s.tekst) for k, s in leser.SPORSMAAL.items()}, {
            RO: ("eu.arbeidsro", "EUIndeks_1383", "Det er god arbeidsro i timene"),
            BRYR: ("eu.laerer_bryr_seg", "EUIndeks_1380", "Opplever du at lærerne dine bryr seg om deg?"),
            HJELP: ("eu.laerer_hjelp", "EUIndeks_1380",
                    "Når jeg har problemer med å forstå arbeidsoppgaver på skolen, får jeg god hjelp av lærerne"),
            FORSLAG: ("eu.elevforslag", "EUIndeks_1386", "Hører skolen på elevenes forslag?")})

    def test_navnene_kolliderer_ikke_med_indikatorene_eller_filene_til_les_eu(self):
        self.assertFalse({s.ind for s in leser.SPORSMAAL.values()} & {ind for ind, _ in les_eu.INDIKATORER.values()})
        # les_eu.skriv() fjerner filer som heter eu_*.jsonl.gz og som den ikke selv skriver.
        self.assertFalse(leser.NAVN.startswith("eu_"))

    def test_fem_alternativer_med_det_mest_positive_sist(self):
        for s in leser.SPORSMAAL.values():
            self.assertEqual(len(set(s.alternativer)), 5)
        self.assertEqual([s.alternativer[-1] for s in leser.SPORSMAAL.values()],
                         ["Helt enig", "Alle", "Alle", "Svært ofte eller alltid"])

    def test_standardmappen_er_egen(self):
        self.assertEqual(leser.UTMAPPE.name, "mellomlager_sporsmal")
        self.assertNotEqual(leser.UTMAPPE, mellom.MELLOMLAGER)


class Linjene(MedSporsmaal):
    def test_verdi_antall_og_standardavvik(self):
        self.bygg_med([rad(148, RO, Score="3,4", Standardavvik="1,1", AntallBesvart="1 025"), indikator(148, RO)],
                      [rad(152, FORSLAG, UtdanningstypeKode="SFB", Score="3,9")])
        self.les_ok()
        self.assertEqual(self.skole("eu.arbeidsro"), (3.4, "tall", 1025, None, 1.1))
        self.assertEqual(self.skole("eu.elevforslag", "vg1.SFB", "eusp_vgs")[0], 3.9)
        linje = self.linjer("eusp_gs")[(SKOLE, "eu.arbeidsro", "7", AAR, "alle")]
        self.assertEqual((linje["kilde"], linje["fil"]), ("eu", "148_202612_001.csv"))
        self.assertEqual({k[1] for k in self.linjer("eusp_gs")}, {s.ind for s in leser.SPORSMAAL.values()})

    def test_indikatorer_og_andre_sporsmaal_skrives_ikke(self):
        annet = {nr: felles.sporsmaal(nr, "EUSpoersmaal_Q6850", "Et annet spørsmål", Spoersmaalgruppekode="EUIndeks_1383",
                                      Indikator="Læringskultur", Score="1,7") for nr in (148, 152)}
        self.bygg_med([annet[148], indikator(148, RO, Score="1,8")], [annet[152]])
        self.les_ok()
        self.assertEqual({k[0] for k in self.linjer("eusp_gs")}, {"I"})
        self.assertNotIn(":1.7", self.alt_som_er_skrevet())
        self.assertNotIn(":1.8", self.alt_som_er_skrevet())

    def test_ulikt_sett_av_sporsmaal_bak_indikatoren_stopper(self):
        annet = felles.sporsmaal(148, "EUSpoersmaal_Q6850", "Et annet spørsmål", Spoersmaalgruppekode="EUIndeks_1383",
                                 Indikator="Læringskultur")
        self.bygg_med([annet])
        self.stopper("AVVIK De samme spørsmålene bak indikatorene")

    def test_skjermede_linjer_har_aldri_antall(self):
        self.bygg_med([rad(148, RO, Score="*", Standardavvik="*", AntallBesvart="4321"),
                       rad(148, BRYR, Score="*", Standardavvik="", AntallBesvart="*"),
                       rad(148, HJELP, Score="4,1", AntallBesvart="*"),
                       rad(148, FORSLAG, Score="", Standardavvik="", AntallBesvart="0")])
        self.les_ok()
        self.assertEqual(self.skole("eu.arbeidsro"), (None, "skjermet", None, None, None))
        self.assertEqual(self.skole("eu.laerer_bryr_seg"), (None, "skjermet", None, "skjermet", None))
        self.assertEqual(self.skole("eu.laerer_hjelp"), (None, "skjermet", None, "skjermet", None))
        self.assertEqual(self.skole("eu.elevforslag"), (None, "tom", 0, None, None))
        self.assertNotIn("4321", self.alt_som_er_skrevet())

    def test_svaralternativene_skrives_aldri_ut(self):
        self.bygg_med([rad(148, RO, Score="*", Standardavvik="*", AntallBesvart="*", alternativer=("*", "*", "*", " 7654", " 9876"))])
        self.les_ok()
        tekst = self.alt_som_er_skrevet()
        for merke in ("7654", "9876", "7 654", "9 876"):
            self.assertNotIn(merke, tekst)
        self.assertIn("på 1 skjermede rader", tekst)

    def test_utlandet_avvises(self):
        self.bygg_med([rad(148, RO, utland=True), rad(148, RO, "land", utland=True)])
        self.les_ok()
        self.assertEqual({(x["enhet"], x["grunn"]) for x in self.linjer("eusp_gs", "avvist").values()},
                         {("U90000001", "utland_skole"), ("U", "utland_samlerad")})
        self.assertNotIn("Oppdiktet", self.alt_som_er_skrevet())

    def test_like_linjer_slaas_sammen_og_ulike_stopper(self):
        self.bygg_med([rad(148, RO), rad(148, RO)])
        self.les_ok()
        self.bygg_med([rad(148, RO), rad(148, RO, Score="4,2")])
        self.assertEqual(self.les(), 1)
        self.assertIn("andre verdier", self.feil)

    def test_to_kjoringer_gir_like_byte(self):
        self.bygg_med([rad(148, RO), rad(148, BRYR, utland=True)])
        self.les_ok()
        forste = {p.name: p.read_bytes() for p in self.lager.rglob("*") if p.is_file()}
        self.les_ok()
        self.assertEqual(forste, {p.name: p.read_bytes() for p in self.lager.rglob("*") if p.is_file()})

    def test_mellomformatets_egne_kontroller(self):
        self.bygg_med([rad(148, RO)])
        self.les_ok()
        self.assertEqual(mellom.kontroller_katalog(self.lager), [])
        self.assertEqual(mellom.kontroller_unike_nokler(self.lager), [])


class Stopper(MedSporsmaal):
    def test_ny_ordlyd(self):
        self.bygg_med([rad(148, RO, **{"Spørsmål": "Det er arbeidsro i timene"})])
        self.stopper("Q6849")

    def test_ny_kode_for_samme_ordlyd(self):
        self.bygg_med([rad(148, RO, Spoersmaalkode="EUSpoersmaal_Q9999")])
        self.stopper("ventet EUSpoersmaal_Q6849")

    def test_annen_indikator(self):
        self.bygg_med([rad(148, RO, Spoersmaalgruppekode="EUIndeks_1384", Indikator="Mestring")])
        self.stopper("EUIndeks_1384")

    def test_sporsmaal_som_mangler_i_en_tabell(self):
        self.bygg({148: grunnlag(148), 152: grunnlag(152)[1:]})
        self.stopper("har ingen rader for")

    def test_sporsmaal_som_mangler_ett_aar(self):
        self.bygg({(148, "2025-26"): grunnlag(148)[:-1], (152, "2025-26"): grunnlag(152),
                   (148, AAR): grunnlag(148), (152, AAR): grunnlag(152)})
        self.stopper("tabell 148, 2025-26 har ingen rader for: «Hører skolen på elevenes forslag?»")

    def test_annen_skala_eller_annen_sum(self):
        riktig = dict(Score="4,0", AntallBesvart="25", alternativer=("0", "0", " 5", " 15", " 5"))
        self.bygg_med([rad(148, RO, **riktig)])
        self.les_ok()
        for felt in (dict(riktig, Score="2,0"), dict(riktig, AntallBesvart="26")):
            with self.subTest(felt=felt):
                for p in self.lager.rglob("*"):
                    if p.is_file():
                        p.unlink()
                self.bygg_med([rad(148, RO, **felt)])
                self.stopper("AVVIK Skalaen er 1 til 5 i alle år")

    def test_ugyldig_celle(self):
        self.bygg_med([rad(148, RO, Score="4.1")])
        self.stopper("148_202612_001.csv linje 6")

    def test_kontrollorens_tellinger_brukes(self):
        self.bygg_med()
        self.assertEqual(self.les(tellinger=leser.TELLINGER), 1)
        self.assertIn("AVVIK Rader per tabell", self.feil)
        self.assertIn("AVVIK Svarfordelingen mot NTNUs rapport", self.feil)


class Utledning(MedSporsmaal):
    def test_mulig_omraade(self):
        D = Decimal
        self.assertEqual(leser.mulig_omraade(5.0, 3), (D("4.85"), D("5")))
        self.assertEqual(leser.mulig_omraade(5.0, 5), (D("4.75"), D("5")))
        self.assertEqual(leser.mulig_omraade(4.0, 3), (D("1.85"), D("5")))
        self.assertEqual(leser.mulig_omraade(3.0, 5), (D("1"), D("5")))
        # Når alle de andre spørsmålene også er åpne, står bare avrundingen igjen.
        self.assertEqual(leser.mulig_omraade(4.0, 3, (4.0, 3.5)), (D("4.25"), D("4.75")))
        with self.assertRaises(ValueError):
            leser.mulig_omraade(4.0, 3, (4.0, 4.0, 4.0))

    def test_det_virkelige_svaret_ligger_alltid_i_omraadet(self):
        for sp in ((5, 5, 5), (1, 1, 1), (4.2, 3.3, 1.8), (2.6, 4.9, 4.9), (1.1, 5, 4.7)):
            ind = float(Decimal(str(sum(sp) / 3)).quantize(Decimal("0.1"), rounding="ROUND_HALF_UP"))
            for aapne in ((), sp[1:2], sp[1:]):
                lav, hoy = leser.mulig_omraade(ind, 3, aapne)
                self.assertTrue(lav <= Decimal(str(sp[0])) <= hoy, (sp, aapne, lav, hoy))

    def test_tellingen_i_rapporten(self):
        # Kildens tre spørsmål i Læringskultur, så området regnes med tre.
        andre = [felles.sporsmaal(148, f"EUSpoersmaal_Q{k}", f"Spørsmål {k}", Spoersmaalgruppekode="EUIndeks_1383",
                                  Indikator="Læringskultur") for k in (6850, 6851)]
        skjult = dict(Score="*", Standardavvik="*", AntallBesvart="*")
        self.bygg_med(andre + [rad(148, RO, **skjult), indikator(148, RO, Score="5,0"),
                               rad(148, RO, trinn="8", **skjult), indikator(148, RO, trinn="8", Score="3,9"),
                               rad(148, RO, trinn="9"), indikator(148, RO, trinn="9", **skjult),
                               rad(148, RO, trinn="10"), indikator(148, RO, trinn="10")])
        lest = leser.les_alt(self.raamappe)
        t = leser.utledning(lest)[("eu.arbeidsro", "skole")]
        self.assertEqual({k: v for k, v in t.items() if v}, {
            "bare_sporsmaal_skjermet": 2, "bare_indikator_skjermet": 1, "begge_aapne": 1,
            "naer_av_indikator": 1, "naer_av_nettstedet": 1})

    def test_program_som_kan_regnes_ut_telles(self):
        self.bygg_med(vgs=[rad(152, RO), rad(152, RO, UtdanningstypeKode="SFB"),
                           rad(152, RO, UtdanningstypeKode="YRK", Score="*", Standardavvik="*", AntallBesvart="*")])
        self.assertEqual(leser.program_utledning(leser.les_alt(self.raamappe)), {"eu.arbeidsro": 1})


class Katalogen(MedSporsmaal):
    def test_postene(self):
        self.bygg_med([rad(148, RO)])
        self.les_ok()
        poster = {p["ind"]: p for p in mellom.les_katalog(self.lager / "katalog" / "eusp.json")}
        self.assertEqual(set(poster), {s.ind for s in leser.SPORSMAAL.values()})
        for kode, s in leser.SPORSMAAL.items():
            p = poster[s.ind]
            alt = " ".join(p["forbehold"])
            self.assertEqual((p["navn"], p["lavBedre"], p["desimaler"]), (s.tekst, False, 1))
            self.assertIn(kode, p["kilde"]["rapport"])
            self.assertIn("Høy verdi er best.", alt)
            self.assertIn(f"1 «{s.alternativer[0]}»", alt)
            self.assertIn(f"5 «{s.alternativer[4]}»", alt)
            # Bygget kjenner igjen antall elever på denne begynnelsen (data_regler.teller_elever_eller_svar).
            self.assertTrue(p["n_betyr"].startswith("Antall elever"))

    def test_katalogen_sier_ikke_hvor_grensene_for_skjerming_gaar(self):
        self.bygg_med()
        self.les_ok()
        tekst = (self.lager / "katalog" / "eusp.json").read_text(encoding="utf-8")
        for ord_ in ("færre enn", "minst fem", "grensen", "minste antall"):
            self.assertNotIn(ord_, tekst)


if __name__ == "__main__":
    unittest.main()
