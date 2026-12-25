"""Tester for bygg/les_eu.py. Kjør: python3 -I kontroll/test_les_eu.py

Testene lager små, konstruerte råfiler i samme form som sidene fra Udirs Eksport-API
(UTF-16LE uten byterekkefølgemerke, semikolon, LF, pakket med gzip, med manifest, sideData og
tabelliste) i en midlertidig mappe, og leser dem med den samme koden som leser de ekte filene.
Alle enheter, navn og tall er oppdiktet: organisasjonsnumrene 900000001 og oppover, fylke 90
og kommune 9001 finnes ikke. Testene skriver bare i midlertidige mapper.
"""
import contextlib
import gzip
import hashlib
import io
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bygg import les_eu, mellom, udircsv  # noqa: E402

FASIT = Path(__file__).resolve().parent / "fasit" / "eu.json"
AAR = "2026-27"
VGS = (152, 154, 243)
OPPDATERT = {"gs": "2026-12-16T12:00:20.8764263", "vgs": "2026-12-16T11:47:35.9910931"}

# Standardverdier for kolonnene. Hver tabell bruker dem den har. Navnekolonnene har alle ordet
# «Oppdiktet», som testene leter etter i det som skrives ut.
STANDARD = {
    "SpoersmaalNivaa": "1", "Spørsmål": les_eu.ALLE_SPORSMAAL, "Spoersmaalnavn": les_eu.ALLE_SPORSMAAL,
    "Nasjonalt": "Oppdiktet land", "Fylke": "Oppdiktet fylke", "Kommune": "Oppdiktet kommune",
    "EnhetNavn": "Oppdiktet skole", "Skole": "Oppdiktet skole",
    "ProgramomraadeNivaa": "0", "UtdanningstypeKode": "Alle", "UtdanningstypeNavn": "Oppdiktet utdanningstype",
    "Utdanningsprogramkode": "Alle", "UtdanningsprogramNavn": "Oppdiktet program",
    "TrinnNivaa": "1", "Trinnnavn": "Oppdiktet trinn",
    "EierformNivaa": "0", "Eierformkode": "-10", "EierformNavn": "Oppdiktet eierform",
    "KjoennNivaa": "0", "KjoennKode": "A", "Kjoenn": "Oppdiktet kjønn",
    "Score": "4,1", "Standardavvik": "0,9", "AntallBesvart": "25", "AndelMobbet": "8,0", "AndelDeltatt": "90,0",
}
# Kolonnene for svaralternativene er tomme på indikatorradene i kilden.
STANDARD.update({f"{navn}{i}": "" for navn in ("AndelSvaralternativ", "AntallBesvartSvaralternativ") for i in range(1, 6)})


def enhetskolonner(nr, hva, kode, utland):
    """Kolonnene som sier hvilken enhet raden gjelder, slik kilden fyller dem ut."""
    nasjonalt = "U" if utland else "I"
    if hva == "land":
        return {"EnhetNivaa": "1", "Nasjonaltkode": nasjonalt, "Organisasjonsnummer": nasjonalt,
                "Fylkekode": "00", "Kommunekode": "0000"}
    if hva == "fylke":
        kode = kode or ("25" if utland else "90")
        return {"EnhetNivaa": "2", "Nasjonaltkode": nasjonalt, "Organisasjonsnummer": kode,
                "Fylkekode": kode, "Kommunekode": "0000"}
    if hva == "kommune":
        kode = kode or ("2599" if utland else "9001")
        return {"EnhetNivaa": "3", "Nasjonaltkode": nasjonalt, "Organisasjonsnummer": kode,
                "Fylkekode": kode[:2], "Kommunekode": kode}
    kode = kode or ("U90000001" if utland else "900000001")
    return {"EnhetNivaa": "3" if nr in VGS else "4", "Nasjonaltkode": nasjonalt, "Organisasjonsnummer": kode,
            "Fylkekode": "25" if utland else "90", "Kommunekode": "2599" if utland else "9001"}


def rad(nr, hva="skole", kode=None, utland=False, ind=None, trinn=None, **felt):
    """Én rad til tabell nr som ordbok fra kolonnenavn til tekst.

    ind er de fire sifrene i kildens indikator-id (1379 er Trivsel). felt overstyrer kolonner.
    Sidekolonnene fylles ut når tabellen skrives.
    """
    hode = les_eu.HODER[nr]
    ukjent = set(felt) - set(hode)
    if ukjent:
        raise AssertionError(f"tabell {nr} har ikke kolonnene {sorted(ukjent)}")
    r = {k: v for k, v in STANDARD.items() if k in hode}
    r.update({k: v for k, v in enhetskolonner(nr, hva, kode, utland).items() if k in hode})
    r["TrinnKode"] = trinn or ("1" if nr in VGS else "7")
    if "Spoersmaalgruppekode" in hode:
        id_ = "EUIndeks_" + (ind or ("1398" if nr in (150, 154) else "1379"))
        r["Spoersmaalgruppekode"] = r["Spoersmaalkode"] = id_
        r["Spoersmaalgruppe" if "Spoersmaalgruppe" in hode else "Indikator"] = les_eu.INDIKATORER[id_][1]
    r.update(felt)
    return r


def sporsmaal(nr, kode, tekst, **felt):
    """En rad for et enkeltspørsmål (SpoersmaalNivaa 2) under indikatoren."""
    navn = "Spørsmål" if "Spørsmål" in les_eu.HODER[nr] else "Spoersmaalnavn"
    return rad(nr, **{"SpoersmaalNivaa": "2", "Spoersmaalkode": kode, navn: tekst, **felt})


class Raadata:
    """Bygger en liten råmappe: sider, sideData, tabelliste og manifest."""

    def __init__(self, mappe):
        self.mappe = Path(mappe)
        self.manifest = {}

    def fil(self, rel, data, i_manifest=True):
        sti = self.mappe / rel
        sti.parent.mkdir(parents=True, exist_ok=True)
        sti.write_bytes(gzip.compress(data, mtime=0))
        if i_manifest:
            self.manifest[rel] = {"fil": f"{self.mappe.name}/{rel}", "byte": len(data),
                                  "sha256": hashlib.sha256(data).hexdigest()}
        return sti

    @staticmethod
    def sidenavn(nr, aar, side):
        return f"{les_eu.TABELLER[nr].mappe}/{nr}_{aar[:4]}12_{side:03d}.csv.gz"

    def side(self, nr, aar, side, rader, totalt, hode=None):
        """Skriver én side. rader er ordbøker fra rad(). Gir teksten som ble skrevet."""
        hode = les_eu.HODER[nr] if hode is None else hode
        linjer = [";".join(hode)]
        for r in rader:
            r = dict({"Skoleaarnavn": aar, "Sidenummer": str(side), "RaderSide": str(len(rader)),
                      "RaderTotalt": str(totalt)}, **r)
            linjer.append(";".join(r[k] for k in les_eu.HODER[nr]))
        tekst = "\n".join(linjer) + "\n"
        self.fil(self.sidenavn(nr, aar, side), tekst.encode("utf-16-le"))
        return tekst

    def tabell(self, nr, aar, rader, per_side=1000):
        sider = [rader[i:i + per_side] for i in range(0, len(rader), per_side)] or [[]]
        for i, del_ in enumerate(sider, start=1):
            self.side(nr, aar, i, del_, len(rader))
        self.sidedata(nr, aar, len(rader), len(sider))

    def sidedata(self, nr, aar, antall, sider):
        data = json.dumps([{"Antall": antall, "CSVSider": sider, "CSVMaksRaderPrSide": 1000}]).encode()
        self.fil(f"{les_eu.TABELLER[nr].mappe}/sidedata_{nr}_{aar[:4]}12.json.gz", data)

    def tabelliste(self, navn="eksporter_start", oppdatert=None):
        oppdatert = oppdatert or OPPDATERT
        liste = [{"EksportID": nr, "OppdatertDatoTid": oppdatert[t.nivaa], "Beskrivelse": "Oppdiktet tabell"}
                 for nr, t in les_eu.TABELLER.items()]
        liste.append({"EksportID": 999, "OppdatertDatoTid": "2020-01-01T00:00:00", "Beskrivelse": "En annen tabell"})
        self.fil(f"{navn}.json.gz", json.dumps(liste).encode())

    def skriv_manifest(self):
        tekst = "".join(json.dumps(post) + "\n" for _, post in sorted(self.manifest.items()))
        (self.mappe / "manifest.jsonl").write_text(tekst, encoding="utf-8")


class MedRaadata(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.rot = Path(self._tmp.name)
        self.raamappe = self.rot / "raadata" / "eu"
        self.lager = self.rot / "mellomlager"
        self.feil = ""

    def bygg(self, tabeller, per_side=1000):
        """Skriver råmappen. tabeller går fra tabellnummer eller (tabellnummer, skoleår) til rader.

        Tabeller som ikke er nevnt, får en side uten rader for hvert skoleår som er i bruk.
        Råmappen tømmes først, så hver bygging står for seg selv.
        """
        if self.raamappe.exists():
            shutil.rmtree(self.raamappe)
        per = {(k if isinstance(k, tuple) else (k, AAR)): v for k, v in tabeller.items()}
        aarene = sorted({aar for _, aar in per}) or [AAR]
        raa = Raadata(self.raamappe)
        for nr in les_eu.REKKEFOLGE:
            for aar in aarene:
                raa.tabell(nr, aar, per.get((nr, aar), []), per_side)
        raa.tabelliste()
        raa.skriv_manifest()
        return raa

    def les(self, tellinger=None):
        """Kjører leseren. Gir returkoden. Det som ble skrevet til stderr, ligger i self.feil."""
        ut = io.StringIO()
        with contextlib.redirect_stderr(ut):
            kode = les_eu.kjor(self.raamappe, self.lager, tellinger=tellinger, stille=True)
        self.feil = ut.getvalue()
        return kode

    def les_ok(self):
        kode = self.les()
        self.assertEqual(kode, 0, self.feil)

    def stopper(self, del_av_melding):
        """Leseren skal stoppe med denne teksten i meldingen, og ikke ha skrevet noe."""
        self.assertEqual(self.les(), 1, "leseren stoppet ikke")
        self.assertIn(del_av_melding, self.feil)
        self.assertEqual([p for p in self.lager.rglob("*") if p.is_file()], [], "noe ble skrevet selv om lesingen stoppet")

    def linjer(self, navn, del_="tall"):
        """Linjene i mellomfilen som ordbok fra (enhet, ind, variant, aar, utvalg)."""
        sti = self.lager / del_ / f"{navn}.jsonl.gz"
        if not sti.exists():
            return {}
        leser = mellom.les_tall if del_ == "tall" else mellom.les_avvist
        return {mellom.nokkel(linje): linje for linje in leser(sti)}

    def alt_som_er_skrevet(self):
        """All tekst leseren har skrevet, pakket ut, som én streng."""
        deler = []
        for sti in sorted(p for p in self.lager.rglob("*") if p.is_file()):
            data = sti.read_bytes()
            deler.append((gzip.decompress(data) if sti.suffix == ".gz" else data).decode("utf-8"))
        self.assertTrue(deler)
        return "\n".join(deler)


def kjerne(linje):
    return linje["v"], linje["st"], linje["n"], linje["nst"], linje["sd"]


# ---------------------------------------------------------------- cellemønstre

class Celletolking(unittest.TestCase):
    """Hvert mønster av verdi, standardavvik og antall som finnes i kilden, og de som ikke skal finnes."""

    def test_tall_med_standardavvik_og_antall(self):
        self.assertEqual(les_eu.tolk_indikatorcelle("4,1", "0,9", "25"), (4.1, "tall", 25, None, 0.9))

    def test_tall_uten_standardavvik(self):
        self.assertEqual(les_eu.tolk_indikatorcelle("4,1", "", "25"), (4.1, "tall", 25, None, None))

    def test_helt_skjermet(self):
        self.assertEqual(les_eu.tolk_indikatorcelle("*", "*", "*"), (None, "skjermet", None, "skjermet", None))

    def test_skjermet_uten_standardavvik(self):
        self.assertEqual(les_eu.tolk_indikatorcelle("*", "", "*"), (None, "skjermet", None, "skjermet", None))

    def test_tom_verdi_med_skjermet_antall_er_skjermet(self):
        self.assertEqual(les_eu.tolk_indikatorcelle("", "", "*"), (None, "skjermet", None, "skjermet", None))

    def test_tom_med_antall_null_er_tom(self):
        self.assertEqual(les_eu.tolk_indikatorcelle("", "", "0"), (None, "tom", 0, None, None))

    def test_helt_tom_er_tom(self):
        self.assertEqual(les_eu.tolk_indikatorcelle("", "", ""), (None, "tom", None, None, None))

    def test_verdi_med_skjermet_antall_er_skjermet_og_verdien_skrives_ikke(self):
        self.assertEqual(les_eu.tolk_indikatorcelle("4,1", "0,9", "*"), (None, "skjermet", None, "skjermet", None))

    def test_skjermet_verdi_med_synlig_antall_er_skjermet_og_antallet_skrives_ikke(self):
        # Mønsteret finnes ikke i dagens filer. Antallet bak et skjermet tall skal aldri ut.
        for celler in (("*", "*", "17"), ("*", "", "17"), ("*", "*", "0"), ("*", "", "1 234")):
            with self.subTest(celler=celler):
                self.assertEqual(les_eu.tolk_indikatorcelle(*celler), (None, "skjermet", None, None, None))
        self.assertEqual(les_eu.tolk_indikatorcelle("*", "*", ""), (None, "skjermet", None, None, None))

    def test_tusenskille_og_desimalkomma(self):
        for antall in ("56 404", "56\u00a0404", "56\u202f404", "56404"):
            self.assertEqual(les_eu.tolk_indikatorcelle("4,1", "0,9", antall), (4.1, "tall", 56404, None, 0.9))
        self.assertEqual(les_eu.tolk_indikatorcelle("5,0", "0,0", "6"), (5.0, "tall", 6, None, 0.0))

    def test_ukjente_former_stopper(self):
        for celler in (("4.1", "0,9", "25"), ("abc", "", "25"), (" 4,1", "0,9", "25"), ("4,1", "x", "25"),
                       ("4,1", "0,9", "2,5"), ("4,1", "0,9", "-3"), ("4,1", "0,9", "mange"), ("4,1", "*", "25"),
                       ("5,1", "0,9", "25"), ("0,9", "0,9", "25"), ("4,1", "-0,1", "25"), ("*", "0,9", "*"),
                       ("", "0,9", "0"), ("", "*", "0"), ("*", "x", "*")):
            with self.subTest(celler=celler), self.assertRaises(udircsv.Cellefeil):
                les_eu.tolk_indikatorcelle(*celler)

    def test_andel(self):
        self.assertEqual(les_eu.tolk_andel("11,6"), (11.6, "tall"))
        self.assertEqual(les_eu.tolk_andel("0,0"), (0.0, "tall"))
        self.assertEqual(les_eu.tolk_andel("100,0"), (100.0, "tall"))
        self.assertEqual(les_eu.tolk_andel("*"), (None, "skjermet"))
        self.assertEqual(les_eu.tolk_andel(""), (None, "tom"))
        for raa in ("100,1", "-1,0", "ti", "11.6"):
            with self.subTest(raa=raa), self.assertRaises(udircsv.Cellefeil):
                les_eu.tolk_andel(raa)


class CellerGjennomHeleLeseren(MedRaadata):
    def test_hvert_cellemonster_blir_riktig_linje(self):
        monster = {
            "1379": ("4,1", "0,9", "25"),     # tall
            "1380": ("4,3", "", "25"),        # tall uten standardavvik
            "1381": ("*", "*", "*"),          # helt skjermet
            "1382": ("*", "", "*"),           # skjermet uten standardavvik
            "1383": ("", "", "*"),            # tom verdi, skjermet antall
            "1384": ("", "", "0"),            # tom med antall 0
            "1385": ("", "", ""),             # helt tom
        }
        self.bygg({148: [rad(148, ind=ind, Score=s, Standardavvik=sd, AntallBesvart=n) for ind, (s, sd, n) in monster.items()]})
        self.les_ok()
        linjer = self.linjer("eu_gs_indikator")
        self.assertEqual(len(linjer), 7)

        def linje(ind):
            return linjer[("900000001", ind, "7", AAR, "alle")]

        self.assertEqual(kjerne(linje("eu.trivsel")), (4.1, "tall", 25, None, 0.9))
        self.assertEqual(kjerne(linje("eu.stotte_laerer")), (4.3, "tall", 25, None, None))
        self.assertEqual(kjerne(linje("eu.stotte_hjemmefra")), (None, "skjermet", None, "skjermet", None))
        self.assertEqual(kjerne(linje("eu.vurdering_for_laering")), (None, "skjermet", None, "skjermet", None))
        self.assertEqual(kjerne(linje("eu.laeringskultur")), (None, "skjermet", None, "skjermet", None))
        self.assertEqual(kjerne(linje("eu.mestring")), (None, "tom", 0, None, None))
        self.assertEqual(kjerne(linje("eu.motivasjon")), (None, "tom", None, None, None))
        trivsel = linje("eu.trivsel")
        self.assertEqual((trivsel["kilde"], trivsel["fil"], trivsel["lav"], trivsel["hoy"]), ("eu", "148_202612_001.csv", None, None))
        self.assertEqual(self.linjer("eu_gs_indikator", "avvist"), {})

    def test_skjermet_verdi_med_synlig_antall_gir_linje_uten_antall(self):
        merke = "4321"      # antallet ved siden av den skjermede verdien, som ikke skal ut noe sted
        self.bygg({148: [rad(148, Score="*", Standardavvik="*", AntallBesvart=merke),
                         rad(148, ind="1384", AntallBesvart="25")],
                   150: [rad(150, AndelMobbet="8,0")]})
        self.les_ok()
        trivsel = self.linjer("eu_gs_indikator")[("900000001", "eu.trivsel", "7", AAR, "alle")]
        self.assertEqual(kjerne(trivsel), (None, "skjermet", None, None, None))
        # Det skjermede tallets antall brukes heller ikke som n for mobbing: mestring har 25 svar.
        self.assertEqual(self.linjer("eu_gs_mobbing")[("900000001", "eu.mobbing", "7", AAR, "alle")]["n"], 25)
        skrevet = self.alt_som_er_skrevet()
        self.assertNotIn(merke, skrevet)
        self.assertIn("1 indikatorrader har «*» i verdien og et tall i antallet", skrevet)

    def test_ukjent_celleform_stopper_og_ingenting_skrives(self):
        self.bygg({148: [rad(148), rad(148, kode="900000002", Score="4.1")]})
        self.stopper("148_202612_001.csv linje 3")

    def test_ukjent_form_i_mobbing_og_deltakelse_stopper(self):
        self.bygg({150: [rad(150, AndelMobbet="mye")]})
        self.stopper("150_202612_001.csv linje 2")
        self.bygg({151: [rad(151, AndelDeltatt="101,0"), rad(151, Eierformkode="3", AndelDeltatt="101,0")]})
        self.stopper("151_202612_001.csv linje 2")


# ---------------------------------------------------------------- mobbing

class AntallForMobbing(unittest.TestCase):
    """Regelen for n på mobbelinjene, prøvd direkte."""

    def svar(self, *rader):
        s = les_eu.Svar()
        for ind, st, n, nst in rader:
            s.legg_til(ind, st, n, nst, f"fil_{ind}")
        return s

    def test_antall_bak_trivsel_gaar_foran_selv_om_andre_er_storre(self):
        s = self.svar(("eu.mestring", "tall", 40, None), ("eu.trivsel", "tall", 25, None), ("eu.motivasjon", "tall", 31, None))
        self.assertEqual(les_eu.antall_for_mobbing(s), (25, None, "trivsel", "fil_eu.trivsel"))

    def test_uten_trivseltall_brukes_storste_antall_blant_de_andre(self):
        s = self.svar(("eu.trivsel", "skjermet", None, "skjermet"), ("eu.mestring", "tall", 31, None), ("eu.motivasjon", "tall", 29, None))
        self.assertEqual(les_eu.antall_for_mobbing(s), (31, None, "andre", "fil_eu.mestring"))

    def test_indikatorer_uten_tall_teller_ikke(self):
        # Tom med antall 0 og skjermet med synlig antall skal ikke gi n.
        s = self.svar(("eu.trivsel", "skjermet", None, "skjermet"), ("eu.mestring", "tom", 0, None), ("eu.motivasjon", "skjermet", 12, None))
        self.assertEqual(les_eu.antall_for_mobbing(s), (None, "skjermet", "ingen", None))

    def test_bare_tomme_indikatorer_gir_ingen_verdi(self):
        self.assertEqual(les_eu.antall_for_mobbing(self.svar(("eu.trivsel", "tom", 0, None))), (None, None, "ingen", None))

    def test_ingen_rad_i_indikatortabellen(self):
        self.assertEqual(les_eu.antall_for_mobbing(None), (None, None, "ingen_rad", None))

    def test_skjermet_eller_tomt_mobbetall_faar_aldri_antall(self):
        trivsel = self.svar(("eu.trivsel", "tall", 25, None), ("eu.mestring", "tall", 40, None))
        andre = self.svar(("eu.trivsel", "skjermet", None, "skjermet"), ("eu.mestring", "tall", 31, None))
        for st in ("skjermet", "tom"):
            with self.subTest(st=st):
                self.assertEqual(les_eu.antall_for_mobbing(trivsel, st), (None, None, "ikke_hentet", None))
                self.assertEqual(les_eu.antall_for_mobbing(andre, st), (None, None, "ikke_hentet", None))
                self.assertEqual(les_eu.antall_for_mobbing(None, st), (None, None, "ingen_rad", None))
        # Uten noe synlig antall i indikatortabellen sier nst fortsatt at antallene der er skjermet.
        ingen = self.svar(("eu.trivsel", "skjermet", None, "skjermet"))
        self.assertEqual(les_eu.antall_for_mobbing(ingen, "skjermet"), (None, "skjermet", "ingen", None))
        self.assertEqual(les_eu.antall_for_mobbing(trivsel, "tall"), (25, None, "trivsel", "fil_eu.trivsel"))


class Mobbing(MedRaadata):
    HEMMELIG = "77777"      # står bare i mobbetabellens antallskolonne

    def test_antall_kommer_fra_indikatortabellen_og_aldri_fra_mobbetabellen(self):
        ind = [
            rad(148, kode="900000001", ind="1379", AntallBesvart="25"),                    # trivsel med tall
            rad(148, kode="900000001", ind="1384", AntallBesvart="40"),
            rad(148, kode="900000002", ind="1379", Score="*", Standardavvik="*", AntallBesvart="*"),
            rad(148, kode="900000002", ind="1384", AntallBesvart="31"),                    # største blant de andre
            rad(148, kode="900000002", ind="1385", AntallBesvart="29"),
            rad(148, kode="900000002", ind="1386", Score="", Standardavvik="", AntallBesvart="0"),
            rad(148, kode="900000003", ind="1379", Score="*", Standardavvik="*", AntallBesvart="*"),
            rad(148, kode="900000003", ind="1384", Score="*", Standardavvik="", AntallBesvart="*"),
            rad(148, kode="900000005", ind="1379", Score="", Standardavvik="", AntallBesvart="0"),
            rad(148, "land", ind="1379", Score="4,1", Standardavvik="0,9", AntallBesvart="56 404"),
        ]
        mob = [rad(150, kode=kode, AndelMobbet=andel, AntallBesvart=self.HEMMELIG)
               for kode, andel in (("900000001", "8,0"), ("900000002", "12,5"), ("900000003", "*"),
                                   ("900000004", "0,0"), ("900000005", "*"))]
        mob.append(rad(150, "land", AndelMobbet="10,4", AntallBesvart=self.HEMMELIG))
        self.bygg({148: ind, 150: mob})
        self.les_ok()
        linjer = self.linjer("eu_gs_mobbing")

        def linje(enhet):
            return kjerne(linjer[(enhet, "eu.mobbing", "7", AAR, "alle")])

        self.assertEqual(linje("900000001"), (8.0, "tall", 25, None, None))            # antall bak trivsel, ikke 40
        self.assertEqual(linje("900000002"), (12.5, "tall", 31, None, None))           # største blant de andre, ikke 0
        self.assertEqual(linje("900000003"), (None, "skjermet", None, "skjermet", None))
        self.assertEqual(linje("900000004"), (0.0, "tall", None, None, None))          # ingen rad i indikatortabellen
        self.assertEqual(linje("900000005"), (None, "skjermet", None, None, None))     # trivsel tom med antall 0
        self.assertEqual(linje("I"), (10.4, "tall", 56404, None, None))
        self.assertNotIn(self.HEMMELIG, self.alt_som_er_skrevet())

    def test_skjermet_mobbetall_har_ikke_antall_svar(self):
        # Skolen har trivseltall med 7 svar. Mobbetallet er skjermet, og da skal linjen ikke ha n:
        # «skjermet» ved siden av et antall svar ville sagt noe om hvor få elever tallet gjelder.
        ind = [rad(148, AntallBesvart="7"),                                                   # trivsel med tall
               rad(148, kode="900000002", ind="1379", Score="*", Standardavvik="*", AntallBesvart="*"),
               rad(148, kode="900000002", ind="1384", AntallBesvart="31"),                    # bare en annen indikator
               rad(148, "kommune", AntallBesvart="38"), rad(148, "land", AntallBesvart="56 404"),
               rad(148, utland=True, AntallBesvart="9")]
        mob = [rad(150, AndelMobbet="*", AntallBesvart="*"), rad(150, kode="900000002", AndelMobbet="*", AntallBesvart=self.HEMMELIG),
               rad(150, "kommune", AndelMobbet="*", AntallBesvart=self.HEMMELIG), rad(150, "land", AndelMobbet="10,4"),
               rad(150, utland=True, AndelMobbet="*", AntallBesvart="*")]
        self.bygg({148: ind, 150: mob})
        self.les_ok()
        linjer = self.linjer("eu_gs_mobbing")
        for enhet in ("900000001", "900000002", "K9001"):
            with self.subTest(enhet=enhet):
                self.assertEqual(kjerne(linjer[(enhet, "eu.mobbing", "7", AAR, "alle")]), (None, "skjermet", None, None, None))
        self.assertEqual(kjerne(linjer[("I", "eu.mobbing", "7", AAR, "alle")]), (10.4, "tall", 56404, None, None))
        avvist = self.linjer("eu_gs_mobbing", "avvist")[("U90000001", "eu.mobbing", "7", AAR, "alle")]
        self.assertEqual(kjerne(avvist), (None, "skjermet", None, None, None))
        self.assertNotIn(self.HEMMELIG, self.alt_som_er_skrevet())
        rapport = (self.lager / "rapport" / "eu.md").read_text(encoding="utf-8")
        self.assertIn("| Ingen skjermet linje har antall | ok | 0 linjer med st skjermet har n", rapport)
        self.assertIn("For 4 av dem har indikatortabellen et antall, som ikke hentes.", rapport)

    def test_ingen_skjermet_linje_har_antall_i_noen_fil(self):
        # Alle mønstre samlet, på begge nivå, for skoler (også i utlandet), kommuner og fylker: ingen linje
        # med st skjermet har n. Landet er ikke med, for leseren stopper på en landsrad uten tall.
        def sett(nr_ind, nr_mob):
            ind, mob = [], []
            for hva, utland in (("skole", False), ("skole", True), ("kommune", False), ("fylke", False)):
                if hva == "kommune" and nr_ind in VGS:
                    continue
                ind += [rad(nr_ind, hva, utland=utland, AntallBesvart="25"),
                        rad(nr_ind, hva, utland=utland, ind="1384", Score="*", Standardavvik="*", AntallBesvart="17"),
                        rad(nr_ind, hva, utland=utland, ind="1385", Score="*", Standardavvik="*", AntallBesvart="*")]
                mob.append(rad(nr_mob, hva, utland=utland, AndelMobbet="*", AntallBesvart="3"))
            return ind, mob

        gs, gs_mob = sett(148, 150)
        vgs, vgs_mob = sett(152, 154)
        self.bygg({148: gs, 150: gs_mob, 152: vgs, 154: vgs_mob})
        self.les_ok()
        skjermet = 0
        for del_ in ("tall", "avvist"):
            for sti in sorted((self.lager / del_).glob("eu_*.jsonl.gz")):
                for linje in (mellom.les_tall(sti) if del_ == "tall" else mellom.les_avvist(sti)):
                    if linje["st"] == "skjermet":
                        skjermet += 1
                        self.assertIsNone(linje["n"], linje)
        self.assertEqual(skjermet, 3 * 4 + 3 * 3)       # to indikatorer og mobbing, for fire og tre enheter

    def test_mobbetall_uten_antall_svar_telles_i_rapporten(self):
        self.bygg({148: [rad(148, Score="*", Standardavvik="*", AntallBesvart="*")], 150: [rad(150, AndelMobbet="0,0")]})
        self.les_ok()
        linje = self.linjer("eu_gs_mobbing")[("900000001", "eu.mobbing", "7", AAR, "alle")]
        self.assertEqual(kjerne(linje), (0.0, "tall", None, "skjermet", None))
        rapport = (self.lager / "rapport" / "eu.md").read_text(encoding="utf-8")
        self.assertIn("| Mobbetall uten antall svar | ok | 1 linjer i tall/ har mobbetall, men ikke n", rapport)
        self.assertIn("grunnskole 2026-27: 1", rapport)

    def test_antall_hentes_for_samme_trinn_program_og_skoleaar(self):
        ind = {
            (152, "2025-26"): [rad(152, AntallBesvart="100")],
            (152, AAR): [
                rad(152, AntallBesvart="90"),
                rad(152, AntallBesvart="50", ProgramomraadeNivaa="1", UtdanningstypeKode="SFB"),
                rad(152, AntallBesvart="40", ProgramomraadeNivaa="1", UtdanningstypeKode="YRK"),
                rad(152, AntallBesvart="80", trinn="2"),
            ],
        }
        mob = {
            (154, "2025-26"): [rad(154, AntallBesvart=self.HEMMELIG)],
            (154, AAR): [
                rad(154, AntallBesvart=self.HEMMELIG),
                rad(154, AntallBesvart=self.HEMMELIG, ProgramomraadeNivaa="1", UtdanningstypeKode="SFB"),
                rad(154, AntallBesvart=self.HEMMELIG, ProgramomraadeNivaa="1", UtdanningstypeKode="YRK"),
                rad(154, AntallBesvart=self.HEMMELIG, trinn="2"),
                rad(154, AntallBesvart=self.HEMMELIG, trinn="3"),
            ],
        }
        self.bygg({**ind, **mob})
        self.les_ok()
        n = {(k[2], k[3]): linje["n"] for k, linje in self.linjer("eu_vgs_mobbing").items()}
        self.assertEqual(n, {("vg1", "2025-26"): 100, ("vg1", AAR): 90, ("vg1.SFB", AAR): 50, ("vg1.YRK", AAR): 40,
                             ("vg2", AAR): 80, ("vg3", AAR): None})
        self.assertNotIn(self.HEMMELIG, self.alt_som_er_skrevet())

    def test_grunnskolens_antall_brukes_ikke_for_videregaaende(self):
        # Samme organisasjonsnummer på begge nivå: mobbing i videregående skal ikke få grunnskolens antall.
        self.bygg({148: [rad(148, AntallBesvart="25")], 154: [rad(154)]})
        self.les_ok()
        self.assertIsNone(self.linjer("eu_vgs_mobbing")[("900000001", "eu.mobbing", "vg1", AAR, "alle")]["n"])

    def test_ulike_antall_i_mobbetabellen_paa_samme_nokkel_stopper_uten_aa_vise_antallet(self):
        self.bygg({150: [rad(150, AntallBesvart=self.HEMMELIG), rad(150, AntallBesvart="3")]})
        self.stopper("står tidligere med andre verdier")
        self.assertNotIn(self.HEMMELIG, self.feil)

    def test_katalogen_forklarer_antallet_og_bruddet_i_skjermingen(self):
        self.bygg({(148, "2022-23"): [rad(148)], (150, "2022-23"): [rad(150)], (148, AAR): [rad(148)], (150, AAR): [rad(150)]})
        self.les_ok()
        post = {p["ind"]: p for p in mellom.les_katalog(self.lager / "katalog" / "eu.json")}["eu.mobbing"]
        self.assertIs(post["lavBedre"], True)
        self.assertEqual(post["maaleenhet"], "prosent")
        self.assertIn("Trivsel", post["n_betyr"])
        self.assertTrue(any("antall elever som oppgir mobbing" in f for f in post["forbehold"]))
        self.assertIn("tilnærmet", post["n_betyr"])
        self.assertTrue(any("Et skjermet mobbetall har aldri n" in f for f in post["forbehold"]))
        self.assertTrue(any("tilnærmet nevner" in f for f in post["forbehold"]))
        self.assertTrue(any("Noen få mobbetall har ikke antall svar" in f for f in post["forbehold"]))
        self.assertEqual(list(post["aar_forbehold"]), ["2022-23"])
        brudd = post["aar_forbehold"]["2022-23"]
        self.assertIn("skjermet flere mobbetall til og med 2022-23", brudd)
        self.assertIn("kan derfor ikke sammenlignes før og etter 2023-24", brudd)
        # Teksten skal ikke oppgi grensen kilden skjermet etter. Sammen med at skolen ellers har tall,
        # ville grensen sagt hvor mange elever som ligger bak et skjermet tall.
        self.assertNotRegex(re.sub(r"\d{4}-\d{2}", "", brudd), r"\d")
        hele = json.dumps(post, ensure_ascii=False)
        self.assertNotRegex(hele, r"minst \d|færre enn \d|\d+ elever|\d+ eller (flere|færre)|ingen eller")
        self.assertIn("148_202612_001.csv", post["kilde"]["filer"])        # antallet kommer fra indikatortabellen
        self.assertIn("150_202612_001.csv", post["kilde"]["filer"])


# ---------------------------------------------------------------- enheter og utlandet

class Enheter(MedRaadata):
    def utlandssett(self, nr, **felt):
        """Rader for Norge og for utlandet på alle nivå i tabell nr."""
        rader = [rad(nr, "land", **felt), rad(nr, "land", utland=True, **felt),
                 rad(nr, "fylke", **felt), rad(nr, "fylke", utland=True, **felt),
                 rad(nr, "skole", **felt), rad(nr, "skole", utland=True, **felt)]
        if nr not in VGS:
            rader += [rad(nr, "kommune", **felt), rad(nr, "kommune", utland=True, **felt),
                      rad(nr, "kommune", kode="2100", **felt)]     # Svalbard står med Nasjonaltkode I
        if nr in (151, 243):        # deltakelsestabellen har også en rad for skolens egen eierform
            rader += [rad(nr, "skole", Eierformkode="3", **felt), rad(nr, "skole", utland=True, Eierformkode="4", **felt),
                      rad(nr, "land", Eierformkode="4", **felt), rad(nr, "land", utland=True, Eierformkode="4", **felt)]
        return rader

    def test_utlandsrader_skrives_til_avvist_og_landet_kommer_bare_fra_nasjonaltkode_i(self):
        ind = self.utlandssett(148)
        for r in ind:
            if r["Nasjonaltkode"] == "U":
                r["Score"] = "2,2"
        self.bygg({148: ind, 150: self.utlandssett(150), 151: self.utlandssett(151),
                   152: self.utlandssett(152), 154: self.utlandssett(154), 243: self.utlandssett(243)})
        self.les_ok()
        for navn, enheter in (("eu_gs_indikator", {"I", "F90", "K9001", "K2100", "900000001"}),
                              ("eu_gs_mobbing", {"I", "F90", "K9001", "K2100", "900000001"}),
                              ("eu_gs_deltakelse", {"I", "F90", "K9001", "K2100", "900000001"}),
                              ("eu_vgs_indikator", {"I", "F90", "900000001"}),
                              ("eu_vgs_mobbing", {"I", "F90", "900000001"}),
                              ("eu_vgs_deltakelse", {"I", "F90", "900000001"})):
            with self.subTest(fil=navn):
                self.assertEqual({k[0] for k in self.linjer(navn)}, enheter)
                avvist = self.linjer(navn, "avvist")
                grunner = {k[0]: linje["grunn"] for k, linje in avvist.items()}
                ventet = {"U": "utland_samlerad", "25": "utland_samlerad", "U90000001": "utland_skole"}
                if "_gs_" in navn:
                    ventet["2599"] = "utland_samlerad"
                self.assertEqual(grunner, ventet)
                self.assertTrue(all("navn" not in linje for linje in avvist.values()))
        land = self.linjer("eu_gs_indikator")[("I", "eu.trivsel", "7", AAR, "alle")]
        self.assertEqual(land["v"], 4.1)       # ikke 2,2 fra raden med Nasjonaltkode U
        self.assertEqual(self.linjer("eu_gs_indikator", "avvist")[("U", "eu.trivsel", "7", AAR, "alle")]["v"], 2.2)

    def test_navn_og_sted_skrives_ikke_ut(self):
        self.bygg({nr: self.utlandssett(nr) for nr in les_eu.REKKEFOLGE})
        self.les_ok()
        self.assertNotIn("Oppdiktet", self.alt_som_er_skrevet())

    def test_skolekode_i_norge_som_ikke_er_ni_siffer_avvises_som_ukjent_kode(self):
        self.bygg({148: [rad(148), rad(148, kode="90000000S")]})
        self.les_ok()
        self.assertEqual(list(self.linjer("eu_gs_indikator")), [("900000001", "eu.trivsel", "7", AAR, "alle")])
        self.assertEqual(self.linjer("eu_gs_indikator", "avvist")[("90000000S", "eu.trivsel", "7", AAR, "alle")]["grunn"], "ukjent_kode")

    def test_gamle_koder_beholdes_slik_kilden_har_dem(self):
        self.bygg({(148, "2021-22"): [rad(148, "fylke", kode="30"), rad(148, "kommune", kode="3005")],
                   (148, AAR): [rad(148, "fylke", kode="32"), rad(148, "kommune", kode="3205")]})
        self.les_ok()
        self.assertEqual({(k[0], k[3]) for k in self.linjer("eu_gs_indikator")},
                         {("F30", "2021-22"), ("K3005", "2021-22"), ("F32", AAR), ("K3205", AAR)})

    def test_tolk_enhet(self):
        gs, vgs = les_eu.TABELLER[148], les_eu.TABELLER[152]
        self.assertEqual(les_eu.tolk_enhet(gs, "1", "I", "I", "00", "0000"), ("I", None))
        self.assertEqual(les_eu.tolk_enhet(gs, "1", "U", "U", "00", "0000"), ("U", "utland_samlerad"))
        self.assertEqual(les_eu.tolk_enhet(gs, "2", "I", "03", "03", "0000"), ("F03", None))
        self.assertEqual(les_eu.tolk_enhet(gs, "2", "U", "25", "25", "0000"), ("25", "utland_samlerad"))
        self.assertEqual(les_eu.tolk_enhet(gs, "3", "I", "0301", "03", "0301"), ("K0301", None))
        self.assertEqual(les_eu.tolk_enhet(gs, "3", "U", "2599", "25", "2599"), ("2599", "utland_samlerad"))
        self.assertEqual(les_eu.tolk_enhet(gs, "4", "I", "900000001", "90", "9001"), ("900000001", None))
        self.assertEqual(les_eu.tolk_enhet(gs, "4", "U", "U90000001", "25", "2599"), ("U90000001", "utland_skole"))
        self.assertEqual(les_eu.tolk_enhet(gs, "4", "U", "900000001", "25", "2599"), ("900000001", "utland_skole"))
        self.assertEqual(les_eu.tolk_enhet(vgs, "3", "I", "900000001", "90"), ("900000001", None))
        self.assertEqual(les_eu.tolk_enhet(vgs, "3", "U", "U90000001", "25"), ("U90000001", "utland_skole"))
        for argumenter in ((gs, "1", "I", "U", "00", "0000"), (gs, "1", "X", "X", "00", "0000"), (gs, "2", "I", "3", "3", "0000"),
                           (gs, "2", "I", "03", "11", "0000"), (gs, "3", "I", "0301", "03", "0302"), (gs, "3", "I", "301", "03", "301"),
                           (gs, "5", "I", "900000001", "90", "9001"), (gs, "4", "I", "", "90", "9001"),
                           (gs, "4", "I", "900000001 ", "90", "9001"), (vgs, "4", "I", "900000001", "90")):
            with self.subTest(argumenter=argumenter[1:]), self.assertRaises(les_eu.Formatfeil):
                les_eu.tolk_enhet(*argumenter)

    def test_ukjent_nasjonaltkode_stopper(self):
        self.bygg({148: [rad(148, Nasjonaltkode="X")]})
        self.stopper("ukjent Nasjonaltkode")


# ---------------------------------------------------------------- trinn, program og indikatorer

class Varianter(MedRaadata):
    def test_trinn_i_grunnskolen(self):
        self.bygg({148: [rad(148, trinn=t) for t in ("5", "6", "7", "8", "9", "10")]})
        self.les_ok()
        self.assertEqual({k[2] for k in self.linjer("eu_gs_indikator")}, {"5", "6", "7", "8", "9", "10"})

    def test_trinn_og_program_i_videregaaende(self):
        rader = [rad(152, trinn=t) for t in "123"]
        rader += [rad(152, trinn=t, ProgramomraadeNivaa="1", UtdanningstypeKode=p) for t in "123" for p in ("SFB", "YRK")]
        self.bygg({152: rader, 243: [rad(243, trinn=t) for t in "123"] + [rad(243, trinn=t, Eierformkode="4") for t in "123"]})
        self.les_ok()
        self.assertEqual({k[2] for k in self.linjer("eu_vgs_indikator")},
                         {"vg1", "vg2", "vg3", "vg1.SFB", "vg1.YRK", "vg2.SFB", "vg2.YRK", "vg3.SFB", "vg3.YRK"})
        self.assertEqual({k[2] for k in self.linjer("eu_vgs_deltakelse")}, {"vg1", "vg2", "vg3"})

    def test_ukjent_trinn_og_program_stopper(self):
        for nr, felt, melding in ((148, {"trinn": "4"}, "ukjent TrinnKode"), (148, {"trinn": "Alle"}, "ukjent TrinnKode"),
                                  (152, {"trinn": "4"}, "ukjent TrinnKode"), (152, {"UtdanningstypeKode": "PB"}, "UtdanningstypeKode"),
                                  (152, {"Utdanningsprogramkode": "ST"}, "Utdanningsprogramkode"),
                                  (243, {"trinn": "7"}, "ukjent TrinnKode")):
            with self.subTest(nr=nr, felt=felt):
                self.bygg({nr: [rad(nr, **felt)]})
                self.stopper(melding)

    def test_alle_indikatorene_faar_kort_navn_og_katalogpost_med_kildens_id(self):
        gs = [rad(148, ind=str(i)) for i in range(1378, 1388)] + [rad(148, ind="1388", trinn="10")]
        vgs = [rad(152, ind=str(i)) for i in range(1378, 1388)] + [rad(152, ind="1389")]
        self.bygg({148: gs, 152: vgs})
        self.les_ok()
        inder = {k[1] for k in self.linjer("eu_gs_indikator")} | {k[1] for k in self.linjer("eu_vgs_indikator")}
        self.assertEqual(inder, {"eu.faglig_utfordring", "eu.trivsel", "eu.stotte_laerer", "eu.stotte_hjemmefra",
                                 "eu.vurdering_for_laering", "eu.laeringskultur", "eu.mestring", "eu.motivasjon",
                                 "eu.elevdemokrati", "eu.felles_regler", "eu.veiledning_ungdomsskolen", "eu.veiledning_vgs"})
        katalog = {p["ind"]: p for p in mellom.les_katalog(self.lager / "katalog" / "eu.json")}
        self.assertEqual(set(katalog), inder)
        self.assertEqual(katalog["eu.stotte_laerer"]["navn"], "Støtte fra lærer")
        self.assertIn("EUIndeks_1380", katalog["eu.stotte_laerer"]["kilde"]["rapport"])
        self.assertEqual(katalog["eu.trivsel"]["varianter"], ["7", "vg1"])
        self.assertEqual(katalog["eu.veiledning_ungdomsskolen"]["varianter"], ["10"])
        self.assertEqual(mellom.kontroller_katalog(self.lager), [])

    def test_ukjent_indikator_og_nytt_navn_stopper(self):
        self.bygg({148: [rad(148, Spoersmaalgruppekode="EUIndeks_9999", Spoersmaalkode="EUIndeks_9999")]})
        self.stopper("ukjent indikator")
        self.bygg({148: [rad(148, Indikator="Trivsel og glede")]})
        self.stopper("heter 'Trivsel og glede' i kilden")
        self.bygg({148: [rad(148, ind="1398")]})       # mobbing hører ikke hjemme i indikatortabellen
        self.stopper("ukjent indikator")
        self.bygg({150: [rad(150, ind="1379")]})       # og trivsel ikke i mobbetabellen
        self.stopper("ukjent indikator")

    def test_enkeltsporsmaal_skrives_ikke_men_teksten_staar_i_katalogen(self):
        self.bygg({148: [rad(148), sporsmaal(148, "Q1", "Liker du deg i oppdiktet klasse?", Score="4,4"),
                         sporsmaal(148, "Q2", "Har du noen å være sammen med?", Score="4,0")]})
        self.les_ok()
        linjer = self.linjer("eu_gs_indikator")
        self.assertEqual(len(linjer), 1)
        self.assertEqual(linjer[("900000001", "eu.trivsel", "7", AAR, "alle")]["v"], 4.1)
        post = mellom.les_katalog(self.lager / "katalog" / "eu.json")[0]
        self.assertTrue(any("«Har du noen å være sammen med?»" in f and "2 spørsmål" in f for f in post["forbehold"]))


# ---------------------------------------------------------------- like linjer

class LikeLinjer(MedRaadata):
    def test_tre_helt_like_linjer_slaas_sammen(self):
        lik = sporsmaal(152, "Q1", "Et oppdiktet spørsmål", Score="*", Standardavvik="*", AntallBesvart="*")
        self.bygg({152: [rad(152), lik, dict(lik), dict(lik), rad(152, kode="900000002"), rad(152, kode="900000002")]})
        self.les_ok()
        self.assertEqual(sorted(k[0] for k in self.linjer("eu_vgs_indikator")), ["900000001", "900000002"])
        rapport = (self.lager / "rapport" / "eu.md").read_text(encoding="utf-8")
        self.assertIn("tabell 152 2026-27: 2 (enkeltspørsmål)", rapport)
        self.assertIn("tabell 152 2026-27: 1 (indikatornivå)", rapport)
        self.assertIn("152: 6", rapport)       # radtallet teller alle linjene i kilden

    def test_like_linjer_paa_hver_sin_side_slaas_sammen(self):
        self.bygg({148: [rad(148), rad(148, kode="900000002"), rad(148)]}, per_side=2)
        self.les_ok()
        self.assertEqual(len(self.linjer("eu_gs_indikator")), 2)

    def test_samme_nokkel_med_to_ulike_verdier_stopper(self):
        for endring in ({"Score": "4,2"}, {"Standardavvik": "1,0"}, {"AntallBesvart": "26"}, {"AndelSvaralternativ1": "10,0"}):
            with self.subTest(endring=endring):
                self.bygg({148: [rad(148), rad(148, **endring)]})
                self.stopper("står tidligere med andre verdier")

    def test_ulike_verdier_paa_enkeltsporsmaal_stopper_ogsaa(self):
        self.bygg({148: [sporsmaal(148, "Q1", "Et spørsmål", Score="4,4"), sporsmaal(148, "Q1", "Et spørsmål", Score="4,5")]})
        self.stopper("står tidligere med andre verdier")

    def test_ulike_verdier_i_deltakelse_stopper(self):
        self.bygg({151: [rad(151), rad(151, Eierformkode="3"), rad(151, AndelDeltatt="80,0")]})
        self.stopper("står tidligere med andre verdier")

    def test_like_linjer_med_stjerne_eller_tom_verdi_slaas_sammen(self):
        # Korte tekster som «*» og «» er samme objekt i Python hver gang. Sammenligningen må gjelde innholdet.
        for andel, st in (("*", "skjermet"), ("", "tom")):
            with self.subTest(andel=andel):
                self.bygg({151: [rad(151, "kommune", AndelDeltatt=andel), rad(151, "kommune", AndelDeltatt=andel)],
                           150: [rad(150, AndelMobbet=andel, AntallBesvart=""), rad(150, AndelMobbet=andel, AntallBesvart="")]})
                self.les_ok()
                self.assertEqual([linje["st"] for linje in self.linjer("eu_gs_deltakelse").values()], [st])
                self.assertEqual([linje["st"] for linje in self.linjer("eu_gs_mobbing").values()], [st])

    def test_samme_skole_paa_ulike_trinn_er_ikke_like_linjer(self):
        self.bygg({148: [rad(148, trinn="7"), rad(148, trinn="10")]})
        self.les_ok()
        self.assertEqual(len(self.linjer("eu_gs_indikator")), 2)


# ---------------------------------------------------------------- deltakelse

class Deltakelse(MedRaadata):
    def test_andel_uten_antall_og_utvalg_etter_eierform(self):
        rader = [
            rad(151, AndelDeltatt="84,4"), rad(151, Eierformkode="3", AndelDeltatt="84,4"),        # skolen: alle og egen
            rad(151, kode="900000002", AndelDeltatt="100,0"), rad(151, kode="900000002", Eierformkode="4", AndelDeltatt="100,0"),
            rad(151, "kommune", AndelDeltatt="88,0"), rad(151, "kommune", Eierformkode="3", AndelDeltatt="87,0"),
            rad(151, "kommune", Eierformkode="4", AndelDeltatt="100,0"),
            rad(151, "land", AndelDeltatt="91,5"), rad(151, "land", Eierformkode="3", AndelDeltatt="91,6"),
            rad(151, "land", Eierformkode="4", AndelDeltatt="89,9"),
        ]
        self.bygg({151: rader})
        self.les_ok()
        linjer = self.linjer("eu_gs_deltakelse")
        self.assertEqual({(k[0], k[4]): linje["v"] for k, linje in linjer.items()},
                         {("900000001", "alle"): 84.4, ("900000002", "alle"): 100.0,
                          ("K9001", "alle"): 88.0, ("K9001", "off"): 87.0, ("K9001", "priv"): 100.0,
                          ("I", "alle"): 91.5, ("I", "off"): 91.6, ("I", "priv"): 89.9})
        for linje in linjer.values():
            self.assertEqual((linje["ind"], linje["st"], linje["n"], linje["nst"], linje["sd"]), ("eu.deltakelse", "tall", None, None, None))
        post = mellom.les_katalog(self.lager / "katalog" / "eu.json")[0]
        self.assertEqual((post["ind"], post["utvalg"], post["n_betyr"], post["maaleenhet"]), ("eu.deltakelse", ["alle", "off", "priv"], None, "prosent"))
        self.assertEqual(mellom.kontroller_katalog(self.lager), [])

    def test_skolens_egen_eierformrad_maa_vaere_lik_raden_for_alle(self):
        self.bygg({151: [rad(151, AndelDeltatt="84,4"), rad(151, Eierformkode="3", AndelDeltatt="85,0")]})
        self.stopper("ulik raden for alle eierformer")

    def test_skole_med_to_eierformer_eller_uten_samlet_rad_stopper(self):
        self.bygg({151: [rad(151), rad(151, Eierformkode="3"), rad(151, Eierformkode="4")]})
        self.stopper("to eierformer")
        self.bygg({151: [rad(151, Eierformkode="3")]})
        self.stopper("uten rad for alle eierformer")

    def test_ukjent_eierform_stopper(self):
        self.bygg({151: [rad(151, Eierformkode="5")]})
        self.stopper("ukjent Eierformkode")
        self.bygg({148: [rad(148, Eierformkode="3")]})      # indikatortabellen skal bare ha alle eierformer
        self.stopper("148_202612_001.csv linje 2")
        self.bygg({148: [rad(148, KjoennKode="G")]})        # og bare alle kjønn
        self.stopper("148_202612_001.csv linje 2")


# ---------------------------------------------------------------- filene

class Filene(MedRaadata):
    def grunnlag(self):
        return self.bygg({148: [rad(148), rad(148, kode="900000002"), rad(148, kode="900000003")]}, per_side=2)

    def test_flere_sider_leses_som_en_tabell(self):
        self.grunnlag()
        self.les_ok()
        filer = {k[0]: linje["fil"] for k, linje in self.linjer("eu_gs_indikator").items()}
        self.assertEqual(filer, {"900000001": "148_202612_001.csv", "900000002": "148_202612_001.csv", "900000003": "148_202612_002.csv"})

    def test_to_kjoringer_gir_like_byte(self):
        self.bygg({148: [rad(148), rad(148, "land")], 150: [rad(150)], 151: [rad(151), rad(151, Eierformkode="3")],
                   152: [rad(152)], 154: [rad(154)], 243: [rad(243), rad(243, Eierformkode="4")]})
        self.les_ok()
        forste = {p.relative_to(self.lager): p.read_bytes() for p in self.lager.rglob("*") if p.is_file()}
        self.assertEqual(len(forste), 8)       # seks tallfiler, katalogen og rapporten
        self.les_ok()
        andre = {p.relative_to(self.lager): p.read_bytes() for p in self.lager.rglob("*") if p.is_file()}
        self.assertEqual(forste, andre)

    def test_egne_filer_fra_en_eldre_kjoring_fjernes_og_andres_filer_roeres_ikke(self):
        self.grunnlag()
        for del_ in ("tall", "avvist"):
            (self.lager / del_).mkdir(parents=True)
            (self.lager / del_ / "eu_gammel.jsonl.gz").write_bytes(b"x")
            (self.lager / del_ / "sb_gs_gsp.jsonl.gz").write_bytes(b"x")
        self.les_ok()
        for del_ in ("tall", "avvist"):
            self.assertFalse((self.lager / del_ / "eu_gammel.jsonl.gz").exists())
            self.assertTrue((self.lager / del_ / "sb_gs_gsp.jsonl.gz").exists())

    def test_side_som_ikke_stemmer_med_manifestet_stopper(self):
        raa = self.grunnlag()
        sti = self.raamappe / raa.sidenavn(148, AAR, 2)
        innhold = gzip.decompress(sti.read_bytes())
        sti.write_bytes(gzip.compress(innhold.replace("4,1".encode("utf-16-le"), "4,9".encode("utf-16-le")), mtime=0))
        self.stopper("sha256 stemmer ikke med manifestet")
        sti.write_bytes(gzip.compress(innhold + "\n".encode("utf-16-le"), mtime=0))
        self.stopper("byte utpakket, manifestet sier")
        sti.write_bytes(b"ikke gzip")
        self.stopper("kan ikke pakkes ut")
        sti.unlink()
        self.stopper("står i manifestet, men finnes ikke")

    def test_side_utenfor_manifestet_og_hull_i_siderekken_stopper(self):
        raa = self.grunnlag()
        raa.fil(raa.sidenavn(148, AAR, 3), b"x", i_manifest=False)
        self.stopper("står ikke i manifestet")
        raa = self.grunnlag()
        del raa.manifest[raa.sidenavn(148, AAR, 1)]
        (self.raamappe / raa.sidenavn(148, AAR, 1)).unlink()
        raa.skriv_manifest()
        self.stopper("ikke nummerert fra 1 uten hull")

    def test_feil_i_formen_paa_en_side_stopper(self):
        hode = les_eu.HODER[148]

        def med_side(tekst=None, data=None):
            raa = self.bygg({})
            raa.fil(raa.sidenavn(148, AAR, 1), tekst.encode("utf-16-le") if data is None else data)
            raa.skriv_manifest()

        linje = ";".join(dict({"Skoleaarnavn": AAR, "Sidenummer": "1", "RaderSide": "1", "RaderTotalt": "1"}, **rad(148))[k] for k in hode)
        med_side(";".join(hode) + "\n" + linje + "\n")
        self.stopper("1 rader lest, API-et oppga 0")    # sideData sier 0 rader
        med_side(";".join(hode[:-1]) + "\n")
        self.stopper("hodelinjen er ikke den ventede")
        med_side(";".join(hode).replace("Score", "Snitt") + "\n")
        self.stopper("hodelinjen er ikke den ventede")
        med_side(";".join(hode) + "\n" + linje + ";ekstra\n")
        self.stopper("41 felt, ventet 40")
        med_side(";".join(hode) + "\r\n")
        self.stopper("vognretur")
        med_side(";".join(hode) + '\n"' + linje + '"\n')
        self.stopper("anførselstegn")
        med_side(";".join(hode))
        self.stopper("siste linje mangler linjeskift")
        med_side(data=b"\xff\xfe" + (";".join(hode) + "\n").encode("utf-16-le"))
        self.stopper("byterekkefølgemerke")
        med_side(data=(";".join(hode) + "\n").encode("utf-16-le") + b"\x0a")      # et halvt tegn til slutt
        self.stopper("er ikke UTF-16LE")

    def test_feil_skoleaar_sidenummer_og_radtall_stopper(self):
        self.bygg({148: [rad(148, Skoleaarnavn="2025-26")]})
        self.stopper("skoleår, sidenummer, eierform og kjønn")
        self.bygg({148: [rad(148, Sidenummer="2")]})
        self.stopper("skoleår, sidenummer, eierform og kjønn")
        self.bygg({151: [rad(151, Skoleaarnavn="2025-26")]})
        self.stopper("skoleår og sidenummer")
        self.bygg({148: [rad(148, RaderTotalt="2")]})
        self.stopper("RaderTotalt i filene er 2")
        self.bygg({148: [rad(148), rad(148, kode="900000002", RaderTotalt="3")]})
        self.stopper("RaderTotalt er '3'")

    def test_sidedata_som_ikke_stemmer_stopper(self):
        raa = self.grunnlag()
        raa.sidedata(148, AAR, 4, 2)
        raa.skriv_manifest()
        self.stopper("3 rader lest, API-et oppga 4")
        raa.sidedata(148, AAR, 3, 3)
        raa.skriv_manifest()
        self.stopper("2 sider i manifestet, API-et oppga 3")

    def test_manglende_tabell_eller_aar_stopper(self):
        raa = self.bygg({(148, "2025-26"): [rad(148)], (148, AAR): [rad(148)]})
        rel = raa.sidenavn(243, "2025-26", 1)
        del raa.manifest[rel]
        (self.raamappe / rel).unlink()
        raa.skriv_manifest()
        self.stopper("tabell 243 mangler sider for 2025-26")
        raa = self.bygg({})
        for rel in [r for r in raa.manifest if "/150_" in r]:
            del raa.manifest[rel]
            (self.raamappe / rel).unlink()
        raa.skriv_manifest()
        self.stopper("ingen sider for tabell 150")

    def test_tabellisten_maa_ha_samme_tidspunkt_i_alle_oyeblikksbilder(self):
        raa = self.grunnlag()
        raa.tabelliste("eksporter_slutt")
        raa.skriv_manifest()
        self.les_ok()
        post = mellom.les_katalog(self.lager / "katalog" / "eu.json")[0]
        self.assertTrue(any("2026-12-16T12:00:20 (grunnskole)" in f for f in post["forbehold"]))
        raa.tabelliste("eksporter_slutt", {"gs": "2026-12-17T08:00:00.1", "vgs": OPPDATERT["vgs"]})
        raa.skriv_manifest()
        self.assertEqual(self.les(), 1)
        self.assertIn("Kilden er oppdatert mens sidene ble hentet", self.feil)

    def test_kontrollorens_tellinger_stopper_naar_de_ikke_stemmer(self):
        self.grunnlag()
        self.assertEqual(self.les(tellinger=les_eu.KONTROLLORENS_TELLINGER), 1)
        self.assertIn("AVVIK Rader per tabell", self.feil)
        self.assertIn("Ingenting er skrevet", self.feil)
        self.assertEqual([p for p in self.lager.rglob("*") if p.is_file()], [])


# ---------------------------------------------------------------- katalogen, rapporten og fasiten

class KatalogOgRapport(MedRaadata):
    def test_katalogen_har_grunnlaget_for_indikatorene(self):
        self.bygg({148: [rad(148, AntallBesvart="6"), rad(148, kode="900000002", AntallBesvart="19")],
                   152: [rad(152, ind="1389")]})
        self.les_ok()
        katalog = {p["ind"]: p for p in mellom.les_katalog(self.lager / "katalog" / "eu.json")}
        trivsel = katalog["eu.trivsel"]
        self.assertEqual((trivsel["navn"], trivsel["maaleenhet"], trivsel["desimaler"], trivsel["lavBedre"]),
                         ("Trivsel", "gjennomsnitt på skala 1–5", 1, False))
        self.assertEqual((trivsel["varianter"], trivsel["aar"], trivsel["utvalg"]), (["7"], [AAR], ["alle"]))
        self.assertIn("AntallBesvart", trivsel["n_betyr"])
        self.assertEqual(trivsel["kilde"]["filer"], ["148_202612_001.csv"])
        self.assertIn("tabell 148 (grunnskole)", trivsel["kilde"]["rapport"])
        tekst = " ".join(trivsel["forbehold"])
        self.assertIn("regne ut et gjennomsnitt for alle indikatorene", tekst)
        self.assertIn("Skjerming og antall svar gjelder per indikator", tekst)
        self.assertIn("Tall som bygger på få svar, er usikre", tekst)
        self.assertIn("2026-12-16T12:00:20 (grunnskole)", tekst)
        self.assertEqual(trivsel["aar_forbehold"], {})
        veiledning = " ".join(katalog["eu.veiledning_vgs"]["forbehold"])
        self.assertIn("gjelder rådgivingen eleven fikk på ungdomsskolen", veiledning)
        self.assertIn("2026-12-16T11:47:35 (videregående)", veiledning)
        self.assertEqual(mellom.kontroller_katalog(self.lager), [])

    def test_katalogen_sier_ikke_hvor_grensene_for_skjerming_gaar(self):
        # docs/beslutninger.md punkt 5: vi forklarer ikke hvor grensene for skjerming går. Minste antall svar bak
        # et vist tall er i praksis grensen, og står derfor bare som kontroll i rapporten, ikke i katalogen.
        self.bygg({148: [rad(148, AntallBesvart="6"), rad(148, kode="900000002", Score="*", Standardavvik="*", AntallBesvart="*")],
                   150: [rad(150, AndelMobbet="8,0"), rad(150, kode="900000002", AndelMobbet="*", AntallBesvart="*")],
                   152: [rad(152, ind="1389", AntallBesvart="6")], 154: [rad(154, AndelMobbet="*")]})
        self.les_ok()
        katalog = mellom.les_katalog(self.lager / "katalog" / "eu.json")
        self.assertEqual({p["ind"] for p in katalog}, {"eu.trivsel", "eu.mobbing", "eu.veiledning_vgs"})
        for post in katalog:
            tekster = [post["n_betyr"], post["maaleenhet"]] + post["forbehold"] + list(post["aar_forbehold"].values())
            for tekst in tekster:
                with self.subTest(ind=post["ind"], tekst=tekst[:60]):
                    self.assertNotRegex(tekst, r"(?i)minste antall|minst \d|færre enn \d|under \d+ (svar|elever)|"
                                               r"\d+ eller (flere|færre)|ingen eller|\b[1-9]\d* (svar|elever)\b")
        rapport = (self.lager / "rapport" / "eu.md").read_text(encoding="utf-8")
        self.assertIn("| Minste antall svar bak et vist indikatortall | ok | Minste antall svar på en skole med tall er 6", rapport)

    def test_rapporten_viser_dekning_avviste_og_kontroller(self):
        self.bygg({148: [rad(148), rad(148, kode="900000002", Score="*", Standardavvik="*", AntallBesvart="*"),
                         rad(148, utland=True)]})
        self.les_ok()
        rapport = (self.lager / "rapport" / "eu.md").read_text(encoding="utf-8")
        self.assertIn("| eu.trivsel | 7 | 2026-27 | 2 | 1 | 1 | 0 | 0 | 0 |", rapport)
        self.assertIn("| utland_skole | 1 | 1 |", rapport)
        self.assertIn("Ikke sammenlignet med kontrollørens tall.", rapport)
        self.assertIn("| Ingen skjermet linje har antall | ok |", rapport)
        self.assertIn("| Skjermet verdi med synlig antall | ok | 0 indikatorrader", rapport)
        self.assertNotIn("AVVIK", rapport)

    def test_mellomlageret_bestaar_grunnmurens_kontroller(self):
        self.bygg({nr: [rad(nr), rad(nr, "land")] + ([rad(nr, Eierformkode="3")] if nr in (151, 243) else [])
                   for nr in les_eu.REKKEFOLGE})
        self.les_ok()
        self.assertEqual(mellom.kontroller_katalog(self.lager), [])
        mellom.kontroller_unike_nokler(self.lager)
        self.assertEqual(sorted(p.name for p in (self.lager / "tall").iterdir()),
                         ["eu_gs_deltakelse.jsonl.gz", "eu_gs_indikator.jsonl.gz", "eu_gs_mobbing.jsonl.gz",
                          "eu_vgs_deltakelse.jsonl.gz", "eu_vgs_indikator.jsonl.gz", "eu_vgs_mobbing.jsonl.gz"])
        self.assertEqual(mellom.katalog_for("eu_gs_mobbing", self.lager), "eu")


class Fasiten(unittest.TestCase):
    """Fasitfilen er skrevet av fra rådatakontrollørens målerapport. Testen vokter formen og nøkkeltallene."""

    def setUp(self):
        self.poster = json.loads(FASIT.read_text(encoding="utf-8"))
        self.per_nokkel = {(p["enhet"], p["ind"], p["variant"], p["aar"]): p for p in self.poster}

    def test_formen(self):
        self.assertEqual(len(self.per_nokkel), len(self.poster))
        for p in self.poster:
            self.assertNotIn("type", p)
            self.assertTrue(p["kilde_for_fasit"].startswith("Rådatakontrollørens målerapport"))
            self.assertTrue(p["ind"].startswith("eu."))
            self.assertEqual(set(p) - {"enhet", "ind", "variant", "aar", "v", "st", "n", "nst", "sd", "kilde_for_fasit"}, set())
            self.assertRegex(p["enhet"], r"^(I|\d{9})$")

    def test_nokkeltallene_fra_kontrollorens_liste(self):
        def post(enhet, ind, variant, aar=AAR):
            return self.per_nokkel[(enhet, ind, variant, aar)]

        self.assertEqual((post("I", "eu.trivsel", "7")["v"], post("I", "eu.trivsel", "7")["n"]), (4.1, 56404))
        self.assertEqual(post("I", "eu.stotte_laerer", "7")["v"], 4.3)
        self.assertEqual((post("I", "eu.mobbing", "7")["v"], post("I", "eu.mobbing", "7")["n"]), (10.4, 56404))
        self.assertEqual((post("I", "eu.deltakelse", "7")["v"], post("I", "eu.deltakelse", "7")["n"]), (91.5, None))
        self.assertEqual([post("I", i, "10")["v"] for i in ("eu.trivsel", "eu.stotte_laerer", "eu.mobbing", "eu.deltakelse")],
                         [4.1, 4.0, 9.0, 85.0])
        self.assertEqual(post("I", "eu.trivsel", "10")["n"], 55158)
        self.assertEqual((post("I", "eu.trivsel", "vg1")["v"], post("I", "eu.trivsel", "vg1")["n"]), (4.2, 62928))
        self.assertEqual((post("I", "eu.mobbing", "vg1")["v"], post("I", "eu.deltakelse", "vg1")["v"]), (5.1, 83.4))
        ris = post("974590824", "eu.trivsel", "10")
        self.assertEqual((ris["v"], ris["n"], ris["sd"]), (4.2, 189, 0.9))
        self.assertEqual(post("974590824", "eu.mobbing", "10")["v"], 11.6)
        self.assertEqual(post("974590824", "eu.deltakelse", "10")["v"], 84.4)

    def test_antall_for_mobbing_i_fasiten_er_avledet_og_merket_som_det(self):
        # Målerapporten oppgir ikke n for mobbing. n i fasiten følger regelen: antall svar bak Trivsel
        # når mobbetallet er et tall, og null når det er skjermet. Posten skal si at n er avledet.
        tall = skjermet = 0
        for (enhet, ind, variant, aar), p in self.per_nokkel.items():
            if ind != "eu.mobbing":
                self.assertNotIn("avledet", p["kilde_for_fasit"])
                continue
            trivsel = self.per_nokkel[(enhet, "eu.trivsel", variant, aar)]
            if p["st"] == "skjermet":
                skjermet += 1
                self.assertIsNone(p["v"])
                self.assertIn("n", p)
                self.assertIsNone(p["n"])
                self.assertIn("n er avledet", p["kilde_for_fasit"])
                self.assertIn("skjermet mobbetall har aldri n", p["kilde_for_fasit"])
            else:
                self.assertEqual(p["st"], "tall")
                if "n" in p:
                    tall += 1
                    self.assertEqual(p["n"], trivsel["n"])
                    self.assertIsNotNone(p["n"])
                    self.assertIn("n er avledet", p["kilde_for_fasit"])
                    self.assertIn("antall svar bak Trivsel", p["kilde_for_fasit"])
                else:
                    self.assertEqual(trivsel["st"], "skjermet")     # uten trivseltall sier fasiten ikke noe om n
        self.assertGreater(tall, 100)
        self.assertGreater(skjermet, 10)


if __name__ == "__main__":
    unittest.main()
