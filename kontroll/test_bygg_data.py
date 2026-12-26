#!/usr/bin/env python3
"""Prøver for bygg/bygg_data.py og reglene i bygg/data_regler.py.

    python3 -I kontroll/test_bygg_data.py

Tre deler:
  TestRegler  regner på enkeltverdier og trenger ingen filer.
  TestFilene  leser filene bygget skrev til nettside/data/ fra repoets eget mellomlager, kontrollerer
              kontrolltallene, og bygger én gang til i en midlertidig mappe og krever like byte.
              Hoppes over når nettside/data/ eller mellomlageret ikke finnes. Skriver ikke i repoet.
  De andre    bygger et lite, konstruert mellomlager i en midlertidig mappe, kjører hele bygget
              mot det og leser filene som kom ut.

Kontrolltallene i TestFilene gjelder uttrekket 25.12.2026 (skolebidrag 2024+2025 fra Udirs
statistikkbank). Hentes kildene på nytt, skal tallene gås gjennom på nytt, ikke bare rettes til det
bygget gir.

Den lille verdenen (klassen Verden) har to fylker og Svalbard, fire kommuner, ti store
ungdomsskoler i Oslo (U01–U10) og noen få andre skoler som hver prøver én regel. Alle tall er
oppdiktet og valgt slik at de ligger rett over eller rett under grensene i reglene.
"""
from __future__ import annotations

import hashlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROT))
from bygg import bygg_data, mellom  # noqa: E402
from bygg import data_regler as regler  # noqa: E402

GS_PERIODER = ["2020-21", "2021-22", "2022-23", "2023-24", "2024-25", "2025-26", "2026-27"]
VGS_PERIODER = GS_PERIODER[:-1]
BIDRAGPERIODER = ["2022+2023", "2023+2024", "2024+2025"]
GS_SISTE, VGS_SISTE = "2026-27", "2025-26"

# ind -> (desimaler, nivåregel, liste, vis, perioder, landstall)
INDIKATORER = {
    "eu.trivsel": (1, "snitt", True, {"b": {"hoved": ["7"]}, "u": {"hoved": ["10"]}, "vgs": {"hoved": ["vg1"]}},
                   GS_PERIODER, 4.0),
    "eu.mobbing": (1, "andel", False, {"b": {"hoved": ["7"]}, "u": {"hoved": ["10"]}}, GS_PERIODER, 5.0),
    "np.lesing": (0, "intervall", True, {"b": {"hoved": ["5"]}, "u": {"hoved": ["8"], "flere": ["9"]}},
                  GS_PERIODER, 50),
    "gsp": (1, None, True, {"u": {"hoved": ["10"]}}, VGS_PERIODER, 42.0),
    "laerertetthet": (2, None, True, {"gs": {"hoved": ["alle"], "flere": ["8-10"]}}, GS_PERIODER, 16.25),
    "elever": (0, None, False, {"gs": {"hoved": ["alle"], "flere": [str(t) for t in range(1, 11)]}},
               GS_PERIODER, 1000),
    "velever": (0, None, False, {"vgs": {"hoved": ["alle"], "flere": ["vg1", "vg2", "vg3"]}}, VGS_PERIODER, 1000),
    "velever.prog.sfb": (0, None, False, {"vgs": {"flere": ["alle"]}}, VGS_PERIODER, 600),
    "velever.prog.yrk": (0, None, False, {"vgs": {"flere": ["alle"]}}, VGS_PERIODER, 400),
    "velever.prog.st": (0, None, False, {"vgs": {"flere": ["alle"]}}, VGS_PERIODER, 500),
}
BARE_I_KATALOGEN = ("bidrag", "bidrag.faktisk", "bidrag.forventet", "eu.mobbing.antall")


class Verden:
    """Et lite mellomlager med oppsett og manifest i en mappe. Endres fritt før skriv()."""

    def __init__(self, rot):
        self.rot = Path(rot)
        self.linjer = {}
        self.skoler, self.utenfor, self.ikke_aktive = [], [], []
        self.fylker = [{"nr": "03", "navn": "Oslo", "andreNavn": [], "merke": None},
                       {"nr": "21", "navn": "Svalbard", "andreNavn": [], "merke": "svalbard"},
                       {"nr": "50", "navn": "Trøndelag", "andreNavn": [{"navn": "Trööndelage", "sprak": "sma"}], "merke": None}]
        self.kommuner = [
            {"nr": "0301", "navn": "Oslo", "andreNavn": [], "fylke": "03", "kostragruppe": {"kode": 13, "navn": "KOSTRA-gruppe 13"}, "merke": None},
            {"nr": "2100", "navn": "Svalbard", "andreNavn": [], "fylke": "21", "kostragruppe": None, "merke": "svalbard"},
            {"nr": "5001", "navn": "Trondheim", "andreNavn": [], "fylke": "50", "kostragruppe": {"kode": 12, "navn": "KOSTRA-gruppe 12"}, "merke": None},
            {"nr": "5006", "navn": "Steinkjer", "andreNavn": [], "fylke": "50", "kostragruppe": {"kode": 9, "navn": "KOSTRA-gruppe 9"}, "merke": None},
        ]
        self.gamle_kommuner = {
            "1702": {"navn": "Steinkjer", "gyldig_til": "2017-12-31", "neste": ["5004"], "til": ["5006"], "type": "en-til-en"},
            "1601": {"navn": "Trondheim", "gyldig_til": "2017-12-31", "neste": ["5001"], "til": ["5001"], "type": "sammenslaatt"},
        }
        self.eier = {"navn": "Akademiet", "bunntekst": "Nettstedet drives av Akademiet.", "skoletekst": "Skolen eies av Akademiet.",
                     "monster": "^(akademiet|norges realfags(gymnas|ungdomsskole))"}
        self.oppdiktet = {"skoler": ["Bjørkenes skole", "Havnes skole"], "kommuner": ["Tindvik"], "fylker": ["Midtmark"]}
        self.utelat, self.ta_med = {}, {}
        self.indikatorer = {k: v for k, v in INDIKATORER.items()}
        self.forbehold = {}           # ind -> ekstra forbehold i katalogen
        self.kildetekst = {}          # ind -> katalogens kildetekst
        self.manifest = {"nsr": "2026-12-24T10:00:00Z", "eu": "2026-12-25T19:00:00Z", "kommuner": "2026-12-23T08:00:00Z",
                         "statistikkbank/grunnskole": "2026-12-22T08:00:00Z",
                         "statistikkbank/videregaende": "2026-12-21T08:00:00Z"}
        self.land_satt = set()

    # ------------------------------------------------------------ linjer

    def linje(self, enhet, ind, variant, aar, v=None, st=None, n=None, lav=None, hoy=None, sd=None, utvalg="alle",
              raa=None, nst=None):
        st = st or ("tom" if v is None else "tall")
        l = {"enhet": enhet, "ind": ind, "variant": variant, "aar": aar, "utvalg": utvalg, "v": v, "st": st,
             "n": n, "nst": nst, "lav": lav, "hoy": hoy, "sd": sd, "kilde": "test", "fil": "konstruert"}
        if st == "ugyldig":
            l["raa"] = raa
        self.linjer[(enhet, ind, variant, aar, utvalg)] = l

    def fjern(self, enhet, ind, variant, aar, utvalg="alle"):
        del self.linjer[(enhet, ind, variant, aar, utvalg)]

    def elevtall(self, orgnr, trinn, perioder=GS_PERIODER):
        """Grunnskolens elevtall slik kilden skriver det: tall for trinn med elever, tom linje ellers."""
        for p in perioder:
            self.linje(orgnr, "elever", "alle", p, sum(trinn.values()))
            for t in range(1, 11):
                self.linje(orgnr, "elever", str(t), p, trinn.get(str(t)) or None)

    def velevtall(self, orgnr, trinn, sfb=0, yrk=0, perioder=VGS_PERIODER):
        for p in perioder:
            self.linje(orgnr, "velever", "alle", p, sum(trinn.values()))
            for t in ("vg1", "vg2", "vg3"):
                self.linje(orgnr, "velever", t, p, trinn.get(t, 0))
            self.linje(orgnr, "velever.prog.sfb", "alle", p, sfb)
            self.linje(orgnr, "velever.prog.yrk", "alle", p, yrk)
            self.linje(orgnr, "velever.prog.st", "alle", p, sfb)

    def skole(self, orgnr, navn, kommune="0301", eierform="O", flagg=(), liste=None, **felt):
        post = {"orgnr": orgnr, "navn": navn, "grunnskole": True, "videregaende": False, "kategorier": [],
                "spesialskole": "spesialskole" in flagg, "utland": False, "svalbard": kommune == "2100",
                "eierform": eierform, "eier": {"orgnr": "999999999", "navn": "Oslo kommune" if eierform == "O" else navn + " AS"},
                "kommune": kommune, "fylke": kommune[:2],
                "adr": {"gate": "Skoleveien 1", "postnr": "0373", "sted": "MO I RANA", "land": "Norge"},
                "pos": [59.9 + len(self.skoler) * 0.01, 10.7], "nett": "https://skole.example/", "maalform": "B",
                "trinn": {"fra": 1, "til": 10, "gs": [1, 10], "vgs": None}, "elevtall_nsr": None, "ansatte_nsr": None,
                "godkjenning": None, "foreldre": [], "barn": [],
                "flagg": [{"kode": f, "kilde": "test", "grunn": "konstruert"} for f in flagg]}
        post.update(felt)
        (self.skoler if liste is None else liste).append(post)
        return post

    # ------------------------------------------------------------ skriving

    def _katalogpost(self, ind, des, perioder):
        return {"ind": ind, "navn": f"Fullt navn på {ind}" if not ind.startswith("velever.prog.") else
                f"Elever på utdanningsprogrammet {ind.rsplit('.', 1)[1].upper()}",
                "maaleenhet": "enhet", "desimaler": des, "lavBedre": None,
                "varianter": ["alle"] + [str(t) for t in range(1, 11)] + ["vg1", "vg2", "vg3", "1-4", "5-7", "8-10"],
                "aar": list(perioder), "utvalg": ["alle", "off", "priv"],
                "kilde": {"rapport": f"Rapporten bak {ind}, filen data_20222023", "filer": ["konstruert"]},
                "n_betyr": "Antall elever", "forbehold": ["Konstruert forbehold."],
                "aar_forbehold": {perioder[0]: "Forbehold for første periode."}}

    def skriv(self):
        # Landstall for alle tall i oppsettet, der de ikke er satt.
        for ind, (des, nivaa, liste, vis, perioder, land) in self.indikatorer.items():
            for gruppe in vis.values():
                for varianter in gruppe.values():
                    for variant in varianter:
                        for p in perioder:
                            if ("I", ind, variant, p, "alle") not in self.linjer:
                                self.linje("I", ind, variant, p, land, n=50000, sd=0.8 if nivaa == "snitt" else None)
        mellom.skriv_tall("konstruert", self.linjer.values(), rot=self.rot / "mellomlager")
        poster = [self._katalogpost(ind, v[0], v[4]) for ind, v in self.indikatorer.items()]
        for post in poster:
            post["forbehold"] += self.forbehold.get(post["ind"], [])
            post["kilde"]["rapport"] = self.kildetekst.get(post["ind"], post["kilde"]["rapport"])
        poster += [self._katalogpost(ind, 1, BIDRAGPERIODER) for ind in BARE_I_KATALOGEN[:3]]
        poster.append(self._katalogpost(BARE_I_KATALOGEN[3], 0, GS_PERIODER))
        mellom.skriv_katalog("konstruert", poster, rot=self.rot / "mellomlager")
        register = self.rot / "mellomlager" / "register"
        register.mkdir(parents=True, exist_ok=True)
        self._json(register / "skoler.json", {"kilde": {"nyeste_endring_i_nsr": "2026-12-24T00:00:00+00:00"}, "kodelister": {},
                                              "forbehold": [], "skoler": self.skoler, "utenfor": self.utenfor,
                                              "ikke_aktive": self.ikke_aktive})
        self._json(register / "kommuner.json", {"kilde": {}, "kommuner": self.kommuner, "gamle": self.gamle_kommuner})
        self._json(register / "fylker.json", {"kilde": {}, "fylker": self.fylker, "gamle": {}})
        oppsett = self.rot / "oppsett"
        oppsett.mkdir(exist_ok=True)
        varianter = ["alle"] + [str(t) for t in range(1, 11)] + ["vg1", "vg2", "vg3", "8-10"]
        self._json(oppsett / "indikatorer.json", {
            "_om": "Konstruert oppsett.",
            "deler": [{"id": "miljo", "navn": "Miljø", "ingress": ""}, {"id": "om", "navn": "Om skolen", "ingress": "Tall om skolen."}],
            "merker": {"ujustert": "Ikke justert for elevgrunnlag"},
            "variantnavn": {v: f"Variant {v}" for v in varianter},
            "grupper": {"b": {"navn": "Barnetrinn", "flertall": "skoler med barnetrinn", "trinn": []},
                        "u": {"navn": "Ungdomstrinn", "flertall": "skoler med ungdomstrinn", "trinn": []},
                        "vgs": {"navn": "Videregående", "flertall": "videregående skoler", "trinn": []},
                        "gs": {"navn": "Grunnskole", "flertall": "grunnskoler", "trinn": []}},
            "ikke_vist": {"indikatorer": list(BARE_I_KATALOGEN)},
            "indikatorer": [{"ind": ind, "kort": ind, "forklaring": f"Forklaring til {ind}.", "del": "miljo",
                             "rang": "hoved" if ind.startswith("eu.") else "flere", "nivaa": nivaa, "liste": liste, "vis": vis}
                            for ind, (des, nivaa, liste, vis, perioder, land) in self.indikatorer.items()]})
        self._json(oppsett / "eier.json", self.eier)
        self._json(oppsett / "oppdiktet.json", self.oppdiktet)
        self._json(oppsett / "utelat.json", {"_om": "", "enheter": self.utelat})
        self._json(oppsett / "ta_med.json", {"_om": "", "enheter": self.ta_med})
        for mappe, hentet in self.manifest.items():
            sti = self.rot / "raadata" / mappe
            sti.mkdir(parents=True, exist_ok=True)
            with open(sti / "manifest.jsonl", "w", encoding="utf-8") as f:
                f.write(json.dumps({"fil": "a.json", "hentet": "2026-12-20T00:00:00Z"}) + "\n")
                f.write(json.dumps({"fil": "b.json", "hentet": hentet}) + "\n")

    @staticmethod
    def _json(sti, obj):
        with open(sti, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False)

    def bygg(self, ut="ut"):
        """Kjører bygget. Gir (avslutningskode, utmappe, det som ble skrevet til stderr)."""
        feil = io.StringIO()
        utmappe = self.rot / ut
        kode = bygg_data.bygg(mellomlager=self.rot / "mellomlager", oppsett=self.rot / "oppsett", ut=utmappe,
                              raadata=self.rot / "raadata", rapport=self.rot / f"{ut}.md", feil_ut=feil)
        return kode, utmappe, feil.getvalue()


def U(nr):
    """Organisasjonsnummeret til ungdomsskole nr i Oslo."""
    return f"9000000{nr:02d}"


T01, S01, P01, B01, V01, K01 = "910000001", "910000002", "910000003", "910000004", "910000005", "910000006"
SVALBARD, BARE_TALL, GAMLE_TALL, UTELATT, TATT_MED, MERKET = ("920000001", "920000002", "920000003", "920000004",
                                                             "920000005", "920000006")
UTLAND, UKJENT_KOMMUNE, TOM_SKOLE, BARE_GS_TALL, UTENFOR, IKKE_AKTIV = ("930000001", "930000002", "930000003",
                                                                       "930000004", "930000005", "930000006")
FLAGG = {f: f"94000000{nr}" for nr, f in enumerate(bygg_data.UTE_FLAGG, 1)}
STOR = {"8": 120, "9": 110, "10": 100}


def grunnverden(rot):
    """Verdenen de fleste prøvene bruker. Hver skole er forklart der den lages."""
    v = Verden(rot)
    # Ti store ungdomsskoler i Oslo: gruppen «samme type og størrelse» har nøyaktig ti skoler.
    for nr in range(1, 11):
        o = U(nr)
        v.skole(o, f"Ungdomsskole {nr:02d}")
        v.elevtall(o, STOR)
        for p in VGS_PERIODER:
            v.linje(o, "gsp", "10", p, 39.0 + nr, n=100)          # 40,0 til 49,0
        for p in GS_PERIODER:
            v.linje(o, "eu.trivsel", "10", p, 4.0, n=100, sd=0.5)
            v.linje(o, "eu.mobbing", "10", p, 5.0, n=100)
            v.linje(o, "np.lesing", "8", p, 50, n=100, lav=48.0, hoy=52.0)
            v.linje(o, "laerertetthet", "alle", p, 16.0)
    siste = GS_SISTE
    # Nivå, snitt (landet 4,0): forskjellen må være større enn 1,96 standardfeil og minst 0,2.
    v.linje(U(1), "eu.trivsel", "10", siste, 4.2, n=25, sd=0.51)    # 1,96 · 0,102 = 0,19992: over
    v.linje(U(2), "eu.trivsel", "10", siste, 4.1, n=400, sd=0.1)    # forskjell 0,1 er under 0,2: som
    v.linje(U(3), "eu.trivsel", "10", siste, 4.2, n=25, sd=0.52)    # 1,96 · 0,104 = 0,20384: som
    v.linje(U(4), "eu.trivsel", "10", siste, 3.8, n=25, sd=0.51)    # under
    v.linje(U(5), "eu.trivsel", "10", siste, 4.6, n=19, sd=0.1)     # n under 20: ikke nivå, «få»
    v.linje(U(6), "eu.trivsel", "10", siste, 4.6, n=25)             # uten standardavvik: ikke nivå
    v.linje(U(7), "eu.trivsel", "10", siste, 4.25, n=None, sd=0.1)  # uten antall: ikke nivå. 4,25 rundes til 4,3
    v.linje(U(8), "eu.trivsel", "10", siste, st="skjermet", nst="skjermet")
    # Nivå, andel (landet 5,0): større enn 1,96 standardfeil og minst 2,0 prosentpoeng.
    v.linje(U(1), "eu.mobbing", "10", siste, 7.0, n=10000)          # over
    v.linje(U(2), "eu.mobbing", "10", siste, 6.9, n=10000)          # forskjell 1,9: som
    v.linje(U(3), "eu.mobbing", "10", siste, 0.0, n=20)             # andel 0 med få elever: som
    v.linje(U(4), "eu.mobbing", "10", siste, 0.0, n=400)            # andel 0 med mange elever: under
    v.linje(U(5), "eu.mobbing", "10", siste, 0.0, n=19)             # n under 20: ikke nivå, «få»
    v.linje(U(6), "eu.mobbing", "10", siste, 3.0, n=10000)          # forskjell nøyaktig 2,0: under
    # Nivå, intervall (landet 50): nedre grense over landet, eller øvre grense under.
    v.linje(U(1), "np.lesing", "8", siste, 53, n=100, lav=50.1, hoy=55.9)   # over
    v.linje(U(2), "np.lesing", "8", siste, 53, n=100, lav=50.0, hoy=56.0)   # nedre grense lik landet: som
    v.linje(U(3), "np.lesing", "8", siste, 47, n=100, lav=44.0, hoy=49.9)   # under
    v.linje(U(4), "np.lesing", "8", siste, 47, n=100, lav=44.0, hoy=50.0)   # øvre grense lik landet: som
    v.linje(U(5), "np.lesing", "8", siste, 58, n=19, lav=55.0, hoy=61.0)    # n under 20: ikke nivå. Ni skoler igjen
    v.linje(U(6), "np.lesing", "8", siste, 49.5, n=100)                     # uten intervall. 49,5 rundes til 50
    # Cellene: U01 har alle tilstandene i serien for grunnskolepoeng.
    v.linje(U(1), "gsp", "10", "2020-21", st="skjermet", nst="skjermet")
    v.linje(U(1), "gsp", "10", "2021-22")                                   # tom
    v.linje(U(1), "gsp", "10", "2022-23", st="ugyldig", raa="0,00")         # råverdi 0: mangler
    v.linje(U(1), "gsp", "10", "2023-24", st="ugyldig", raa="99,9")         # åpenbart feil
    v.fjern(U(1), "gsp", "10", "2024-25")                                   # ingen linje, men skolen hadde 10. trinn
    # U02 hadde ikke 10. trinn i 2024-25 og har ingen linje for grunnskolepoeng det året.
    v.fjern(U(2), "gsp", "10", "2024-25")
    v.linje(U(2), "elever", "alle", "2024-25", 230)
    v.linje(U(2), "elever", "10", "2024-25")
    # Lærertetthet har to desimaler: avrunding «halv opp», og ugyldige verdier.
    v.linje(U(1), "laerertetthet", "alle", siste, 16.125)
    v.linje(U(2), "laerertetthet", "alle", siste, st="ugyldig", raa="0,00")
    v.linje(U(3), "laerertetthet", "alle", siste, st="ugyldig", raa="154,00")
    # En linje for et trinn skolen ikke har gruppen til, skal ikke vises.
    v.linje(U(1), "np.lesing", "5", siste, 50, n=100, lav=48.0, hoy=52.0)
    v.linje(U(1), "eu.mobbing", "10", "2022-23", 9.9, n=100)
    v.fjern(U(2), "eu.mobbing", "10", "2022-23")
    # Skolebidrag for 8.–10. trinn: status på begge sider av null.
    for o, lav, hoy in ((U(1), 0.7, 2.3), (U(2), 0.0, 1.0), (U(3), -1.0, 0.0), (U(4), -2.0, -0.1), (U(5), 0.1, 1.9)):
        v.linje(o, "bidrag", "8-10", "2024+2025", (lav + hoy) / 2, n=300, lav=lav, hoy=hoy)
    v.linje(U(1), "bidrag.faktisk", "8-10", "2024+2025", 44.7)
    v.linje(U(1), "bidrag.forventet", "8-10", "2024+2025", 43.3)
    v.linje(U(1), "bidrag", "8-10", "2023+2024", -0.25, n=290, lav=-1.05, hoy=0.55)
    v.linje(U(1), "bidrag", "8-10", "2022+2023", st="skjermet", nst="skjermet")
    for utvalg, verdi in (("off", 0.0), ("priv", 0.2)):
        for p in BIDRAGPERIODER:
            v.linje("I", "bidrag", "8-10", p, verdi, n=5527, lav=verdi - 0.3, hoy=verdi + 0.4, utvalg=utvalg)
    v.linje("K0301", "bidrag", "8-10", "2024+2025", 1.0, n=11334, lav=0.7, hoy=1.3, utvalg="off")
    v.linje("K0301", "bidrag", "8-10", "2023+2024", -0.5, n=11000, lav=-0.8, hoy=-0.2, utvalg="off")
    v.linje("F03", "bidrag", "8-10", "2024+2025", 0.3, n=900, lav=-0.2, hoy=0.8, utvalg="priv")

    # Andre skoler med side.
    v.skole(T01, "Trondheim ungdomsskole", kommune="5001")          # alene i sin KOSTRA-gruppe: utvides én gang
    v.elevtall(T01, STOR)
    v.skole(S01, "Liten ungdomsskole")                              # alene i sitt størrelsesbånd: utvides to ganger
    v.elevtall(S01, {"8": 20, "9": 20, "10": 20})
    v.skole(P01, "Akademiet Ungdomsskole Trondheim", kommune="5001", eierform="P", pos=None)   # privat, eierens mønster
    v.elevtall(P01, STOR)
    v.linje(P01, "bidrag", "8-10", "2023+2024", 0.9, n=80, lav=0.2, hoy=1.6)
    v.skole(B01, "Barneskolen", trinn={"fra": 1, "til": 10, "gs": [1, 10], "vgs": None})   # registeret sier 1–10
    v.elevtall(B01, {"1": 20, "2": 20, "3": 20, "4": 20})                                  # elevtallet sier 1–4
    v.linje(B01, "eu.mobbing", "7", "2025-26", st="skjermet", nst="skjermet")
    for o in (T01, S01, P01, B01):
        v.linje(o, "laerertetthet", "alle", siste, 17.0)                   # tall uten antall
    v.skole(V01, "Videregående skole", grunnskole=False, videregaende=True)
    v.velevtall(V01, {"vg1": 100, "vg2": 90, "vg3": 80}, sfb=270)
    v.skole(K01, "Kombinert skole", videregaende=True)              # både ungdomstrinn og videregående
    v.elevtall(K01, {"8": 30, "9": 30, "10": 30})
    v.velevtall(K01, {"vg1": 40, "vg2": 30, "vg3": 30}, sfb=60, yrk=40)
    v.skole(SVALBARD, "Longyearbyen skole", kommune="2100")
    v.elevtall(SVALBARD, STOR)
    v.skole(BARE_TALL, "Skole uten elever, med ferske tall")        # ingen elever, men tall i nest siste periode
    v.linje(BARE_TALL, "gsp", "10", "2024-25", 41.0, n=30)
    v.skole(MERKET, "Internasjonal skole", kommune="5001", flagg=("internasjonal_skole", "ingen_elever", "privatskole_kap6a"))
    v.elevtall(MERKET, STOR)
    v.skole(TATT_MED, "Spesialskolen som er tatt med", kommune="5001", flagg=("spesialskole",))
    v.elevtall(TATT_MED, STOR)
    v.ta_med[TATT_MED] = "Eieren vil ha den med"

    # Enheter som ikke skal ha side.
    v.skole(GAMLE_TALL, "Skole uten elever, med gamle tall")
    v.linje(GAMLE_TALL, "gsp", "10", "2023-24", 41.0, n=30)
    v.skole(UTELATT, "Skolen som er utelatt")
    v.elevtall(UTELATT, STOR)
    v.utelat[UTELATT] = "Eieren vil ikke ha den med"
    v.skole(UTLAND, "Norsk skole i utlandet", utland=True)
    v.elevtall(UTLAND, STOR)
    v.skole(UKJENT_KOMMUNE, "Skole i ukjent kommune", kommune="9999")
    v.elevtall(UKJENT_KOMMUNE, STOR)
    v.skole(TOM_SKOLE, "Skole uten elever og uten tall")
    v.skole(BARE_GS_TALL, "Skole med bare tall for hele grunnskolen")
    v.linje(BARE_GS_TALL, "laerertetthet", "alle", siste, 15.0)
    v.skole("U90099004", "Skole med U-nummer")
    for flagg, o in FLAGG.items():
        v.skole(o, f"Enhet med flagget {flagg}", flagg=(flagg,))
        v.elevtall(o, STOR)
    v.skole(UTENFOR, "Enhet utenfor", liste=v.utenfor)
    v.elevtall(UTENFOR, STOR)
    v.skole(IKKE_AKTIV, "Nedlagt skole", liste=v.ikke_aktive)
    v.elevtall(IKKE_AKTIV, STOR)

    # Kommune-, fylkes- og landstall for trivsel, og et gammelt kommunenummer.
    for p in GS_PERIODER:
        v.linje("K0301", "eu.trivsel", "10", p, 4.1, n=5000, sd=0.7)
        v.linje("F03", "eu.trivsel", "10", p, 4.1, n=5000, sd=0.7)
        v.linje("K0301", "eu.mobbing", "10", p, 6.0, n=5000)
        v.linje("F03", "eu.mobbing", "10", p, 6.0, n=5000)
        v.linje("I", "eu.trivsel", "10", p, 4.1, n=40000, sd=0.7, utvalg="off")
    for p in GS_PERIODER[2:]:
        v.linje("K5006", "eu.trivsel", "10", p, 4.4, n=200, sd=0.7)
        v.linje("K5001", "eu.trivsel", "10", p, 4.3, n=900, sd=0.7)
    v.linje("K1702", "eu.trivsel", "10", "2021-22", 3.9, n=190, sd=0.7)     # dagens nummer har ingen linje: flyttes
    v.linje("K1702", "eu.trivsel", "10", "2022-23", 3.7, n=190, sd=0.7)     # dagens nummer har linje: flyttes ikke
    v.linje("K1601", "eu.trivsel", "10", "2021-22", 3.3, n=800, sd=0.7)     # sammenslått: flyttes aldri
    # Elevtall for en kommune: en tom linje for et trinn er 0 når kommunen har elevtall samme år.
    v.linje("K1702", "elever", "alle", "2021-22", 500)
    v.linje("K1702", "elever", "10", "2021-22")                             # flyttes sammen med elevtallet: 0
    v.linje("K5006", "elever", "alle", "2022-23", 510)
    v.linje("K5006", "elever", "10", "2022-23")                             # under dagens nummer: 0
    v.linje("K5006", "elever", "10", "2023-24")                             # uten elevtall for kommunen: ikke publisert
    # Katalogens forbehold kan nevne enkeltenheter. Bare skoler med side får stå.
    v.forbehold["gsp"] = [f"Forskjellen gjelder enheten med organisasjonsnummer {UTLAND}, som ikke er en vanlig skole.",
                          f"Tallet for {U(1)} er rettet i kilden."]
    return v


def les(utmappe, sti):
    with open(Path(utmappe) / sti, encoding="utf-8") as f:
        return json.load(f)


def alle_filer(utmappe):
    return {str(p.relative_to(utmappe)).replace("\\", "/"): p.read_bytes()
            for p in sorted(Path(utmappe).rglob("*")) if p.is_file()}


def rader(serie):
    return {p: (c, n) for p, c, n in serie}


class TestRegler(unittest.TestCase):
    def test_avrunding_er_halv_opp_og_ikke_til_partall(self):
        self.assertEqual(regler.avrund(2.125, 2), 2.13)
        self.assertEqual(regler.avrund(0.125, 2), 0.13)
        self.assertEqual(regler.avrund(4.25, 1), 4.3)
        self.assertEqual(regler.avrund(4.35, 1), 4.4)        # flyttallet 4.35 ligger under 4,35
        self.assertEqual(regler.avrund(2.5, 0), 3)
        self.assertEqual(regler.avrund(0.5, 0), 1)
        self.assertEqual(regler.avrund(-0.25, 1), -0.3)
        self.assertEqual(regler.avrund(47.1, 1), 47.1)

    def test_avrunding_gir_heltall_uten_desimaler_og_aldri_minus_null(self):
        self.assertIs(type(regler.avrund(49.5, 0)), int)
        self.assertIs(type(regler.avrund(7, 1)), float)
        self.assertEqual(repr(regler.avrund(-0.04, 1)), "0.0")

    def test_celle_for_hver_tilstand(self):
        self.assertEqual(regler.celle(("t", 47.14, 229, None, None, None), 1), (47.1, 229))
        self.assertEqual(regler.celle(("t", 47.14, None, None, None, None), 1), (47.1, None))
        self.assertEqual(regler.celle(regler.SKJERMET, 1), ("s", None))
        self.assertEqual(regler.celle(regler.TOM, 1), (None, None))
        self.assertEqual(regler.celle(("u", "154,00"), 2), ("u", None))
        self.assertEqual(regler.celle(("u", "0,00"), 2), (None, None))
        self.assertEqual(regler.celle(("u", "0"), 2), (None, None))
        self.assertEqual(regler.celle(None, 1), (None, None))

    def test_antallet_bak_et_skjermet_tall_tas_aldri_med(self):
        linje = {"st": "skjermet", "v": None, "n": 4, "nst": None, "lav": None, "hoy": None, "sd": None}
        self.assertEqual(regler.pakk_linje(linje), ("s",))
        self.assertEqual(regler.celle(regler.pakk_linje(linje), 1), ("s", None))
        # En tom verdi er «ikke publisert», også når antallet ved siden av er skjermet.
        linje = {"st": "tom", "v": None, "n": None, "nst": "skjermet", "lav": None, "hoy": None, "sd": None}
        self.assertEqual(regler.celle(regler.pakk_linje(linje), 1), (None, None))
        # Et tall med skjermet antall vises som tall uten antall.
        linje = {"st": "tall", "v": 3.1, "n": None, "nst": "skjermet", "lav": None, "hoy": None, "sd": None}
        self.assertEqual(regler.celle(regler.pakk_linje(linje), 1), (3.1, None))

    def test_nivaa_snitt_paa_begge_sider_av_grensene(self):
        self.assertEqual(regler.nivaa_snitt(4.2, 0.51, 25, 4.0), "over")
        self.assertEqual(regler.nivaa_snitt(4.2, 0.52, 25, 4.0), "som")      # ikke større enn 1,96 standardfeil
        self.assertEqual(regler.nivaa_snitt(4.1, 0.01, 400, 4.0), "som")     # under 0,2
        self.assertEqual(regler.nivaa_snitt(4.1, 0.01, 400, 3.9), "over")    # nøyaktig 0,2, også i flyttall
        self.assertEqual(regler.nivaa_snitt(3.8, 0.51, 25, 4.0), "under")
        self.assertEqual(regler.nivaa_snitt(3.8, 0.52, 25, 4.0), "som")
        self.assertIsNone(regler.nivaa_snitt(4.6, 0.1, 19, 4.0))
        self.assertEqual(regler.nivaa_snitt(4.6, 0.1, 20, 4.0), "over")
        self.assertIsNone(regler.nivaa_snitt(4.6, None, 25, 4.0))
        self.assertIsNone(regler.nivaa_snitt(4.6, 0.1, None, 4.0))
        self.assertIsNone(regler.nivaa_snitt(4.6, 0.1, 25, None))

    def test_nivaa_intervall_paa_begge_sider_av_grensene(self):
        self.assertEqual(regler.nivaa_intervall(50.1, 55.9, 100, 50), "over")
        self.assertEqual(regler.nivaa_intervall(50.0, 56.0, 100, 50), "som")
        self.assertEqual(regler.nivaa_intervall(44.0, 49.9, 100, 50), "under")
        self.assertEqual(regler.nivaa_intervall(44.0, 50.0, 100, 50), "som")
        self.assertIsNone(regler.nivaa_intervall(55.0, 61.0, 19, 50))
        self.assertIsNone(regler.nivaa_intervall(None, 61.0, 100, 50))

    def test_nivaa_andel_paa_begge_sider_av_grensene(self):
        self.assertEqual(regler.nivaa_andel(7.0, 10000, 5.0), "over")
        self.assertEqual(regler.nivaa_andel(6.9, 10000, 5.0), "som")         # under 2,0 prosentpoeng
        self.assertEqual(regler.nivaa_andel(3.0, 10000, 5.0), "under")       # nøyaktig 2,0
        self.assertEqual(regler.nivaa_andel(3.1, 10000, 5.0), "som")
        self.assertEqual(regler.nivaa_andel(0.0, 20, 5.0), "som")            # andel 0 med få elever
        self.assertEqual(regler.nivaa_andel(0.0, 400, 5.0), "under")
        self.assertIsNone(regler.nivaa_andel(0.0, 19, 5.0))
        # 1,96 · rot(5 · 95 / n) er 4,27 for n = 100 og 4,31 for n = 98: forskjellen 4,3 ligger imellom.
        self.assertEqual(regler.nivaa_andel(9.3, 100, 5.0), "over")
        self.assertEqual(regler.nivaa_andel(9.3, 98, 5.0), "som")

    def test_faa_krever_kjent_antall_under_20(self):
        self.assertTrue(regler.faa(("t", 4.0, 19, None, None, None)))
        self.assertFalse(regler.faa(("t", 4.0, 20, None, None, None)))
        self.assertFalse(regler.faa(("t", 4.0, None, None, None, None)))
        self.assertFalse(regler.faa(regler.SKJERMET))

    def test_fordeling_krever_ti_skoler(self):
        verdier = [regler.desimal(40.0 + i) for i in range(10)]
        self.assertIsNone(regler.fordeling(verdier[:9], 1))
        self.assertEqual(regler.fordeling(verdier, 1), [40.9, 44.5, 48.1, 10])
        self.assertEqual(regler.fordeling([regler.desimal(x) for x in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11)], 0), [2, 6, 10, 11])

    def test_bidragsstatus_paa_begge_sider_av_null(self):
        self.assertEqual(regler.bidragsstatus(0.1, 1.9), "over")
        self.assertEqual(regler.bidragsstatus(0.0, 1.0), "som")
        self.assertEqual(regler.bidragsstatus(-1.0, 0.0), "som")
        self.assertEqual(regler.bidragsstatus(-2.0, -0.1), "under")
        with self.assertRaises(regler.Regelfeil):
            regler.bidragsstatus(None, 1.0)

    def test_gruppe_foelger_av_varianten(self):
        for variant, gruppe in (("5", "b"), ("1-4", "b"), ("5-7", "b"), ("1-7", "b"), ("10", "u"), ("8-10", "u"),
                                ("vg1", "vgs"), ("vg2.YRK", "vgs")):
            self.assertEqual(regler.gruppe_for(variant, "gs"), gruppe, variant)
        self.assertEqual(regler.gruppe_for("alle", "vgs"), "vgs")
        self.assertEqual(regler.gruppe_for("alle", "gs"), "gs")
        with self.assertRaises(regler.Regelfeil):
            regler.gruppe_for("alle", "b")
        self.assertEqual(regler.gruppetegn(["b", "u", "vgs"]), "buv")
        self.assertEqual(regler.gruppetegn(["vgs"]), "v")

    def test_stoerrelsesbaand_og_programprofil(self):
        self.assertEqual([regler.baand(n, "u")[0] for n in (99, 100, 299, 300)], [0, 1, 1, 2])
        self.assertEqual([regler.baand(n, "vgs")[0] for n in (169, 170, 677, 678)], [0, 1, 1, 2])
        self.assertIsNone(regler.baand(None, "b"))
        self.assertEqual(regler.programprofil(10, 0), "sfb")
        self.assertEqual(regler.programprofil(0, 10), "yrk")
        self.assertEqual(regler.programprofil(10, 10), "begge")
        self.assertIsNone(regler.programprofil(0, 0))

    def test_regelteksten_sier_hva_som_gjelder(self):
        self.assertEqual(regler.regeltekst("u", 0, "300 elever eller flere", kommune="Oslo", kostrakode=13),
                         "Skoler med ungdomstrinn og 300 elever eller flere, i kommuner Statistisk sentralbyrå regner "
                         "som sammenlignbare med Oslo (KOSTRA-gruppe 13)")
        self.assertEqual(regler.regeltekst("vgs", 0, "170–677 elever", profil="begge"),
                         "Videregående skoler med 170–677 elever og både studieforberedende og yrkesfag")
        utvidet = regler.regeltekst("b", 1, "under 100 elever", kommune="Oslo", kostrakode=13)
        self.assertIn("i hele landet", utvidet)
        self.assertTrue(regler.regeltekst("b", 2, "under 100 elever").startswith("Alle skoler med barnetrinn"))

    def test_poststed_faar_stor_forbokstav(self):
        self.assertEqual(regler.pent_sted("MO I RANA"), "Mo i Rana")
        self.assertEqual(regler.pent_sted("NORD-ODAL"), "Nord-Odal")
        self.assertEqual(regler.pent_sted("VANG PÅ HEDMARKEN"), "Vang på Hedmarken")
        self.assertEqual(regler.pent_sted("I ÅL OG VED ØRSTA"), "I Ål og ved Ørsta")
        self.assertIsNone(regler.pent_sted(None))

    def test_sortering_er_norsk(self):
        navn = ["Åsen skole", "ørje skole", "Ærfugl skole", "Zulu skole", "aker skole", "Étoile skole"]
        self.assertEqual(sorted(navn, key=regler.sorteringsnokkel),
                         ["aker skole", "Étoile skole", "Zulu skole", "Ærfugl skole", "ørje skole", "Åsen skole"])

    def test_avstand_og_telefon(self):
        self.assertAlmostEqual(regler.avstand_km([59.0, 10.0], [60.0, 10.0]), 111.19, places=1)
        self.assertTrue(regler.ser_ut_som_telefon("Ring 22 33 44 55"))
        self.assertTrue(regler.ser_ut_som_telefon("tlf 22334455"))
        self.assertTrue(regler.ser_ut_som_telefon("Ring 22 33 44 55."))
        self.assertTrue(regler.ser_ut_som_telefon("Telefon 913 45 678, eller kom innom"))
        self.assertFalse(regler.ser_ut_som_telefon("2024+2025"))
        self.assertFalse(regler.ser_ut_som_telefon("974590824"))
        self.assertFalse(regler.ser_ut_som_telefon("Skoleveien 24A, 0373 Oslo"))
        self.assertTrue(regler.har_person_eller_postledd("c/o Kari Nordmann"))
        self.assertTrue(regler.har_person_eller_postledd("Postboks 12"))
        self.assertFalse(regler.har_person_eller_postledd("Skoleveien 24A"))


class MedBygg(unittest.TestCase):
    """Bygger grunnverdenen én gang for alle prøvene i klassen."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.verden = grunnverden(cls._tmp.name)
        cls.verden.skriv()
        cls.kode, cls.ut, cls.feil = cls.verden.bygg()
        if cls.kode != 0:
            raise AssertionError(f"bygget av grunnverdenen stoppet: {cls.feil}")
        cls.meta = les(cls.ut, "meta.json")

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def skole(self, orgnr):
        return les(self.ut, f"skole/{orgnr}.json")


class TestSider(MedBygg):
    def test_skolene_som_faar_side(self):
        ventet = {U(nr) for nr in range(1, 11)} | {T01, S01, P01, B01, V01, K01, SVALBARD, BARE_TALL, MERKET, TATT_MED}
        self.assertEqual({p.stem for p in (self.ut / "skole").glob("*.json")}, ventet)
        self.assertEqual(self.meta["antall"], {"skoler": 20, "b": 1, "u": 18, "vgs": 2, "kommuner": 3, "fylker": 2})

    def test_enhetene_uten_side_staar_i_rapporten_med_grunn(self):
        rapport = (self.verden.rot / "ut.md").read_text(encoding="utf-8")
        for orgnr, grunn in ((UTLAND, "Norsk skole i utlandet"), (UKJENT_KOMMUNE, "Kommunen står ikke i kommuneregisteret"),
                             (TOM_SKOLE, "Ingen elever i siste elevtall og ingen publiserte tall"),
                             (GAMLE_TALL, "Ingen elever i siste elevtall og ingen publiserte tall"),
                             (BARE_GS_TALL, "hører ikke til barnetrinn"), (UTELATT, "utelat.json"),
                             ("U90099004", "U foran")):
            linjer = [l for l in rapport.splitlines() if l.startswith(f"| {orgnr} ")]
            self.assertTrue(linjer and all(grunn in l for l in linjer), (orgnr, grunn, linjer))
        for flagg, orgnr in FLAGG.items():
            self.assertIn(f"Flagg i registeret: {flagg}", rapport)
            self.assertFalse((self.ut / "skole" / f"{orgnr}.json").exists(), flagg)
        self.assertNotIn(UTENFOR, rapport)
        self.assertNotIn(IKKE_AKTIV, rapport)

    def test_enheter_uten_side_staar_ikke_i_noen_fil(self):
        forbudte = [UTLAND, UKJENT_KOMMUNE, TOM_SKOLE, GAMLE_TALL, BARE_GS_TALL, UTELATT, UTENFOR, IKKE_AKTIV,
                    "U90099004"] + list(FLAGG.values())
        for sti, data in alle_filer(self.ut).items():
            tekst = data.decode("utf-8")
            for orgnr in forbudte:
                self.assertNotIn(orgnr, tekst, sti)

    def test_gruppene_foelger_elevtallet_og_ikke_registeret(self):
        self.assertEqual(self.skole(B01)["grupper"], ["b"])
        self.assertEqual(self.skole(B01)["elever"]["trinn"], {"1": 20, "2": 20, "3": 20, "4": 20})
        self.assertEqual(self.skole(U(1))["grupper"], ["u"])
        self.assertEqual(self.skole(K01)["grupper"], ["u", "vgs"])
        self.assertEqual(self.skole(V01)["grupper"], ["vgs"])

    def test_skole_uten_elever_faar_gruppene_tallene_hoerer_til(self):
        d = self.skole(BARE_TALL)
        self.assertEqual(d["grupper"], ["u"])
        self.assertIsNone(d["elever"]["alle"])
        self.assertEqual(d["elever"]["trinn"], {})
        self.assertEqual(d["like"]["u"]["utvidet"], 2)
        self.assertEqual(rader(d["tall"]["gsp|10"]["s"])["2024-25"], (41.0, 30))

    def test_ta_med_overstyrer_flagg_og_merkeflagg_stenger_ikke_ute(self):
        self.assertEqual(self.skole(TATT_MED)["grupper"], ["u"])
        self.assertEqual(self.skole(MERKET)["grupper"], ["u"])

    def test_svalbard_teller_og_bruker_registerets_poster(self):
        d = self.skole(SVALBARD)
        self.assertEqual(d["kommune"], {"nr": "2100", "navn": "Svalbard"})
        self.assertEqual(d["fylke"], {"nr": "21", "navn": "Svalbard"})
        self.assertEqual(d["like"]["u"]["utvidet"], 1)                     # ingen KOSTRA-gruppe
        self.assertIn("ikke har noen KOSTRA-gruppe", d["like"]["u"]["regel"])
        self.assertEqual([s["orgnr"] for s in les(self.ut, "kommune/2100.json")["skoler"]], [SVALBARD])

    def test_skolen_faar_bare_tall_som_hoerer_til_gruppene_dens(self):
        d = self.skole(U(1))
        self.assertNotIn("np.lesing|5", d["tall"])
        self.assertIn("np.lesing|8", d["tall"])
        self.assertIn("laerertetthet|alle", d["tall"])                     # hele grunnskolen gjelder både b og u
        self.assertNotIn("np.lesing|9", d["tall"])                         # ingen linje i mellomlageret
        self.assertIn("eu.mobbing|7", self.skole(B01)["tall"])             # bare skjermet, men posten finnes

    def test_eierens_skoler(self):
        self.assertTrue(self.skole(P01)["egen"])
        self.assertFalse(self.skole(U(1))["egen"])
        rapport = (self.verden.rot / "ut.md").read_text(encoding="utf-8")
        self.assertIn("traff 1 skoler med side", rapport)
        self.assertIn(f"| {P01} | Akademiet Ungdomsskole Trondheim |", rapport)

    def test_kombinert_skole_har_elevtall_for_begge_nivaaer(self):
        e = self.skole(K01)["elever"]
        self.assertEqual((e["periode"], e["alle"], e["trinn"]), (GS_SISTE, 90, {"8": 30, "9": 30, "10": 30}))
        self.assertEqual((e["vgs"]["periode"], e["vgs"]["alle"], e["vgs"]["trinn"]),
                         (VGS_SISTE, 100, {"vg1": 40, "vg2": 30, "vg3": 30}))
        self.assertEqual(e["vgs"]["program"], [{"kode": "st", "navn": "ST", "elever": 60}])
        v = self.skole(V01)
        self.assertEqual((v["elever"]["periode"], v["elever"]["alle"]), (VGS_SISTE, 270))
        self.assertEqual((v["bidrag"], v["bidragGrunn"]), ([], "vgs"))
        self.assertIsNone(self.skole(K01)["bidragGrunn"])


class TestCeller(MedBygg):
    def test_hver_tilstand_i_en_serie(self):
        r = rader(self.skole(U(1))["tall"]["gsp|10"]["s"])
        self.assertEqual(list(r), VGS_PERIODER)                            # én rad per periode med landstall
        self.assertEqual(r["2020-21"], ("s", None))                        # skjermet
        self.assertEqual(r["2021-22"], (None, None))                       # tom linje
        self.assertEqual(r["2022-23"], (None, None))                       # ugyldig med råverdi 0
        self.assertEqual(r["2023-24"], ("u", None))                        # ugyldig ellers
        self.assertEqual(r["2024-25"], (None, None))                       # ingen linje, skolen hadde trinnet
        self.assertEqual(r["2025-26"], (40.0, 100))                        # tall

    def test_g_naar_linjen_mangler_og_elevtallet_viser_at_trinnet_ikke_fantes(self):
        r = rader(self.skole(U(2))["tall"]["gsp|10"]["s"])
        self.assertEqual(r["2024-25"], ("g", None))
        self.assertEqual(r["2025-26"], (41.0, 100))

    def test_tom_linje_for_elever_paa_et_trinn_er_null_elever(self):
        d = self.skole(U(2))
        self.assertEqual(rader(d["tall"]["elever|10"]["s"])["2024-25"], (0, None))
        self.assertEqual(rader(d["tall"]["elever|10"]["s"])["2025-26"], (100, None))
        self.assertEqual(rader(d["tall"]["elever|alle"]["s"])["2024-25"], (230, None))

    def test_n_er_alltid_null_naar_cellen_ikke_er_et_tall(self):
        funnet = set()

        def let(x):
            if isinstance(x, list):
                if len(x) == 3 and isinstance(x[0], str) and x[0][:2] == "20" and not isinstance(x[1], list):
                    funnet.add(x[1] if isinstance(x[1], str) or x[1] is None else "tall")
                    if not regler.er_tall(x[1]):
                        self.assertIsNone(x[2], x)
                for y in x:
                    let(y)
            elif isinstance(x, dict):
                for y in x.values():
                    let(y)

        for sti, data in alle_filer(self.ut).items():
            if sti == "meta.json":
                continue
            if sti.startswith("liste/"):
                for rad in json.loads(data)["skoler"]:
                    for c, n in zip(rad[5], rad[6]):
                        if not regler.er_tall(c):
                            self.assertIsNone(n, (sti, rad))
            else:
                let(json.loads(data))
        self.assertEqual(funnet, {"tall", "s", "u", "g", "x", None})

    def test_mobbing_foer_2023_24_vises_ikke_for_skoler_og_kommuner(self):
        for orgnr in (U(1), U(2)):                                         # med og uten linje i 2022-23
            r = rader(self.skole(orgnr)["tall"]["eu.mobbing|10"]["s"])
            self.assertEqual([r[p] for p in GS_PERIODER[:3]], [("x", None)] * 3, orgnr)
            self.assertEqual(r["2023-24"], (5.0, 100))
        k = rader(les(self.ut, "kommune/0301.json")["tall"]["eu.mobbing|10"]["s"])
        self.assertEqual((k["2022-23"], k["2023-24"]), (("x", None), (6.0, 5000)))
        f = rader(les(self.ut, "fylke/03.json")["tall"]["eu.mobbing|10"]["s"])
        self.assertEqual(f["2022-23"], (6.0, 5000))
        land = rader(les(self.ut, "land.json")["tall"]["eu.mobbing|10"]["s"])
        self.assertEqual(land["2020-21"], (5.0, 50000))

    def test_avrunding_halv_opp_i_filene(self):
        self.assertEqual(self.skole(U(1))["tall"]["laerertetthet|alle"]["s"][-1], [GS_SISTE, 16.13, None])
        self.assertEqual(self.skole(U(7))["tall"]["eu.trivsel|10"]["s"][-1], [GS_SISTE, 4.3, None])
        self.assertEqual(self.skole(U(6))["tall"]["np.lesing|8"]["s"][-1], [GS_SISTE, 50, 100])
        self.assertEqual(les(self.ut, "land.json")["tall"]["laerertetthet|alle"]["s"][-1][1], 16.25)
        historikk = self.skole(U(1))["bidrag"][0]["historikk"]
        self.assertEqual(historikk, [["2023+2024", "som", -0.3, -1.1, 0.6, 290]])   # −0,25 → −0,3 og 0,55 → 0,6

    def test_ugyldig_verdi_i_siste_periode(self):
        self.assertEqual(self.skole(U(2))["tall"]["laerertetthet|alle"]["s"][-1], [GS_SISTE, None, None])
        self.assertEqual(self.skole(U(3))["tall"]["laerertetthet|alle"]["s"][-1], [GS_SISTE, "u", None])


class TestNivaaOgFordeling(MedBygg):
    def nv(self, nr, nokkel):
        post = self.skole(U(nr))["tall"][nokkel]
        return post["nv"], post["faa"]

    def test_snitt(self):
        self.assertEqual([self.nv(nr, "eu.trivsel|10") for nr in range(1, 11)],
                         [("over", False), ("som", False), ("som", False), ("under", False), (None, True),
                          (None, False), (None, False), (None, False), ("som", False), ("som", False)])

    def test_andel(self):
        self.assertEqual([self.nv(nr, "eu.mobbing|10") for nr in range(1, 8)],
                         [("over", False), ("som", False), ("som", False), ("under", False), (None, True),
                          ("under", False), ("som", False)])

    def test_intervall(self):
        self.assertEqual([self.nv(nr, "np.lesing|8") for nr in range(1, 8)],
                         [("over", False), ("som", False), ("under", False), ("som", False), (None, True),
                          (None, False), ("som", False)])
        self.assertEqual(self.skole(U(1))["tall"]["np.lesing|8"]["iv"], [50.1, 55.9])
        self.assertIsNone(self.skole(U(6))["tall"]["np.lesing|8"]["iv"])
        self.assertNotIn("iv", self.skole(U(1))["tall"]["eu.trivsel|10"])

    def test_tall_uten_nivaaregel_har_ikke_nivaa(self):
        self.assertEqual(self.nv(1, "gsp|10"), (None, False))

    def test_fordeling_med_ti_og_ni_skoler(self):
        tall = self.skole(U(1))["tall"]
        self.assertEqual(tall["gsp|10"]["like"], [40.9, 44.5, 48.1, 10])    # ti skoler med tall
        self.assertIsNone(tall["np.lesing|8"]["like"])                      # ni: U05 har n under 20
        self.assertIsNone(tall["eu.trivsel|10"]["like"])                    # åtte: U05 har n 19, U08 er skjermet

    def test_tall_uten_antall_er_med_i_fordelingen(self):
        ford = les(self.ut, "land.json")["ford"]
        self.assertEqual(ford["gs"]["laerertetthet|alle"], [16.0, 16.0, 17.0, 12])   # 14 med linje, to ugyldige
        self.assertEqual(ford["u"]["gsp|10"][3], 10)
        self.assertIsNone(ford["b"]["eu.trivsel|7"])
        self.assertEqual(list(ford), ["b", "u", "vgs", "gs"])
        self.assertEqual(les(self.ut, "fylke/03.json")["ford"]["u"]["gsp|10"], [40.9, 44.5, 48.1, 10])
        self.assertIsNone(les(self.ut, "fylke/50.json")["ford"]["u"]["gsp|10"])


class TestLikeSkoler(MedBygg):
    def test_ingen_utviding_naar_ti_skoler_passer(self):
        like = self.skole(U(1))["like"]["u"]
        self.assertEqual((like["utvidet"], like["antall"]), (0, 10))
        self.assertEqual(like["regel"], "Skoler med ungdomstrinn og 300 elever eller flere, i kommuner Statistisk "
                                        "sentralbyrå regner som sammenlignbare med Oslo (KOSTRA-gruppe 13)")
        self.assertEqual(len(like["skoler"]), 8)
        self.assertEqual(like["skoler"][0], [U(2), "Ungdomsskole 02", "Oslo", 330])
        self.assertNotIn(U(1), [rad[0] for rad in like["skoler"]])

    def test_utvides_en_gang_naar_kommunetypen_har_for_faa(self):
        like = self.skole(T01)["like"]["u"]
        self.assertEqual((like["utvidet"], like["antall"]), (1, 15))
        self.assertEqual(like["regel"], "Skoler med ungdomstrinn og 300 elever eller flere, i hele landet, fordi færre "
                                        "enn 10 slike skoler ligger i kommuner Statistisk sentralbyrå regner som "
                                        "sammenlignbare med Trondheim (KOSTRA-gruppe 12)")

    def test_utvides_to_ganger_naar_stoerrelsesbaandet_har_for_faa(self):
        like = self.skole(S01)["like"]["u"]
        self.assertEqual((like["utvidet"], like["antall"]), (2, 18))
        self.assertEqual(like["regel"], "Alle skoler med ungdomstrinn, fordi færre enn 10 skoler med ungdomstrinn har "
                                        "under 100 elever")

    def test_videregaaende_og_hele_grunnskolen(self):
        v = self.skole(V01)["like"]
        self.assertEqual(list(v), ["vgs"])
        self.assertEqual((v["vgs"]["utvidet"], v["vgs"]["antall"]), (2, 2))
        self.assertEqual(list(self.skole(U(1))["like"]), ["u", "gs"])
        self.assertEqual(list(self.skole(K01)["like"]), ["u", "vgs", "gs"])
        self.assertTrue(self.skole(U(1))["like"]["gs"]["regel"].startswith("Grunnskoler med 300 elever eller flere"))

    def test_skoler_i_naerheten_deler_gruppe_og_er_sortert_paa_avstand(self):
        naer = self.skole(U(1))["naer"]
        self.assertEqual(len(naer), 6)
        self.assertEqual(naer[0], [U(2), "Ungdomsskole 02", 1.1])
        self.assertEqual([rad[2] for rad in naer], sorted(rad[2] for rad in naer))
        self.assertEqual(self.skole(P01)["naer"], [])                       # uten koordinat
        self.assertNotIn(P01, [rad[0] for o in (U(1), T01, K01) for rad in self.skole(o)["naer"]])
        self.assertEqual([rad[0] for rad in self.skole(V01)["naer"]], [K01])
        self.assertEqual(self.skole(B01)["naer"], [])                       # ingen andre skoler med barnetrinn


class TestSkolebidrag(MedBygg):
    def post(self, orgnr):
        poster = self.skole(orgnr)["bidrag"]
        self.assertEqual([p["trinn"] for p in poster], ["8-10"])
        return poster[0]

    def test_status_paa_begge_sider_av_null(self):
        self.assertEqual([self.post(U(nr))["status"] for nr in range(1, 6)], ["over", "som", "som", "under", "over"])

    def test_tallene_foelger_med_naar_skolen_har_status(self):
        p = self.post(U(1))
        self.assertEqual([p[f] for f in ("periode", "v", "lav", "hoy", "n", "faktisk", "forventet")],
                         ["2024+2025", 1.5, 0.7, 2.3, 300, 44.7, 43.3])

    def test_ikke_beregnet_for_offentlig_skole_uten_tall(self):
        p = self.post(U(6))
        self.assertEqual(p["status"], "ikke_beregnet")
        self.assertEqual([p[f] for f in ("v", "lav", "hoy", "n", "faktisk", "forventet")], [None] * 6)
        self.assertEqual(p["historikk"], [])

    def test_privat_skole_faar_status_privat_og_historikk(self):
        p = self.post(P01)
        self.assertEqual(p["status"], "privat")
        self.assertEqual([p[f] for f in ("v", "lav", "hoy", "n", "faktisk", "forventet")], [None] * 6)
        self.assertEqual(p["historikk"], [["2023+2024", "over", 0.9, 0.2, 1.6, 80]])

    def test_fordelingen_teller_skolene_med_trinngruppen(self):
        ford = self.post(U(1))["fordeling"]
        self.assertEqual(ford["kommune"], [2, 2, 1, 7])         # tolv skoler i Oslo har elever på 8.–10. trinn
        self.assertEqual(ford["fylke"], [2, 2, 1, 7])
        self.assertEqual(ford["land"], [2, 2, 1, 12])           # fire i Trondheim og én på Svalbard i tillegg
        self.assertEqual(ford["like"], [2, 2, 1, 5])            # de ti store ungdomsskolene i Oslo
        self.assertEqual(les(self.ut, "land.json")["bidragFordeling"],
                         {"1-4": [0, 0, 0, 1], "5-7": [0, 0, 0, 0], "8-10": [2, 2, 1, 12]})
        self.assertEqual(self.skole(B01)["bidrag"][0]["status"], "ikke_beregnet")
        self.assertEqual([p["trinn"] for p in self.skole(B01)["bidrag"]], ["1-4"])

    def test_omraadene_har_egne_tall_for_utvalgene(self):
        land = les(self.ut, "land.json")["bidrag"]
        self.assertEqual([(p["trinn"], p["utvalg"], p["status"], p["v"], p["lav"], p["hoy"], p["n"]) for p in land],
                         [("8-10", "off", "som", 0.0, -0.3, 0.4, 5527), ("8-10", "priv", "som", 0.2, -0.1, 0.6, 5527)])
        self.assertEqual(len(land[0]["historikk"]), 2)
        kommune = les(self.ut, "kommune/0301.json")["bidrag"]
        self.assertEqual([(p["utvalg"], p["status"], p["v"]) for p in kommune], [("off", "over", 1.0)])
        self.assertEqual(kommune[0]["historikk"], [["2023+2024", "under", -0.5, -0.8, -0.2, 11000]])
        fylke = les(self.ut, "fylke/03.json")["bidrag"]
        self.assertEqual([(p["utvalg"], p["status"]) for p in fylke], [("priv", "som")])
        self.assertEqual(self.meta["bidrag"]["perioder"], {"1-4": [], "5-7": [], "8-10": BIDRAGPERIODER})
        self.assertEqual(les(self.ut, "kommune/5001.json")["skoler"][0]["bidrag"], {"8-10": "privat"})
        self.assertEqual(les(self.ut, "kommune/5001.json")["bidragFordeling"]["8-10"], [0, 0, 0, 4])


class TestOmraader(MedBygg):
    def test_gammelt_kommunenummer_flyttes_bare_en_til_en_og_bare_der_dagens_mangler_linje(self):
        r = rader(les(self.ut, "kommune/5006.json")["tall"]["eu.trivsel|10"]["s"])
        self.assertEqual(r["2021-22"], (3.9, 190))             # flyttet fra 1702
        self.assertEqual(r["2022-23"], (4.4, 200))             # dagens egen linje står
        self.assertEqual(r["2020-21"], (None, None))
        r = rader(les(self.ut, "kommune/5001.json")["tall"]["eu.trivsel|10"]["s"])
        self.assertEqual(r["2021-22"], (None, None))           # 1601 er sammenslått og flyttes ikke
        self.assertEqual(r["2022-23"], (4.3, 900))
        self.assertFalse((self.ut / "kommune" / "1702.json").exists())

    def test_tom_elevlinje_for_kommune_er_null_elever_ogsaa_naar_linjen_er_flyttet(self):
        tall = les(self.ut, "kommune/5006.json")["tall"]
        r = rader(tall["elever|10"]["s"])
        self.assertEqual(r["2021-22"], (0, None))              # tom linje og elevtall, begge flyttet fra 1702
        self.assertEqual(r["2022-23"], (0, None))              # tom linje og elevtall under dagens nummer
        self.assertEqual(r["2023-24"], (None, None))           # tom linje, men kommunen har ikke elevtall det året
        self.assertEqual(r["2024-25"], (None, None))           # ingen linje
        self.assertEqual(rader(tall["elever|alle"]["s"])["2021-22"], (500, None))

    def test_kommune_og_fylke_har_skolene_sine(self):
        k = les(self.ut, "kommune/0301.json")
        self.assertEqual(len(k["skoler"]), 15)
        navn = [s["navn"] for s in k["skoler"]]
        self.assertEqual(navn, sorted(navn, key=regler.sorteringsnokkel))
        ris = next(s for s in k["skoler"] if s["orgnr"] == U(1))
        self.assertEqual(ris["t"]["eu.trivsel|10"], [GS_SISTE, 4.2, 25])
        self.assertEqual(list(ris["t"]), ["eu.trivsel|10", "eu.mobbing|10", "np.lesing|8", "gsp|10", "laerertetthet|alle"])
        self.assertEqual(ris["elever"], 330)
        f = les(self.ut, "fylke/50.json")
        self.assertEqual(f["kommuner"], [{"nr": "5006", "navn": "Steinkjer", "skoler": 0},
                                         {"nr": "5001", "navn": "Trondheim", "skoler": 4}])
        self.assertEqual([(s["orgnr"], s["kommune"]) for s in f["skoler"]],
                         [(P01, "5001"), (MERKET, "5001"), (TATT_MED, "5001"), (T01, "5001")])
        self.assertEqual(f["andreNavn"], [{"navn": "Trööndelage", "sprak": "sma"}])

    def test_landet_har_utvalgene_kilden_deler_paa(self):
        land = les(self.ut, "land.json")
        self.assertEqual(list(land["utvalg"]["off"]), ["eu.trivsel|10"])
        self.assertEqual(land["utvalg"]["priv"], {})
        self.assertEqual(land["utvalg"]["off"]["eu.trivsel|10"]["s"][0], ["2020-21", 4.1, 40000])

    def test_listene(self):
        u = les(self.ut, "liste/u.json")
        self.assertEqual(u["kolonner"], ["eu.trivsel|10", "np.lesing|8", "gsp|10", "laerertetthet|alle"])
        self.assertEqual(u["periode"]["gsp|10"], VGS_SISTE)
        self.assertEqual(len(u["skoler"]), 18)
        rad = next(r for r in u["skoler"] if r[0] == U(1))
        self.assertEqual(rad, [U(1), "Ungdomsskole 01", "0301", "O", 330, [4.2, 53, 40.0, 16.13], [25, 100, 100, None]])
        b = les(self.ut, "liste/b.json")
        self.assertEqual(b["kolonner"], ["eu.trivsel|7", "np.lesing|5", "laerertetthet|alle"])
        self.assertEqual([r[0] for r in b["skoler"]], [B01])
        self.assertEqual(les(self.ut, "liste/vgs.json")["kolonner"], ["eu.trivsel|vg1"])

    def test_soek(self):
        sok = les(self.ut, "sok.json")
        self.assertEqual(len(sok["skoler"]), 20)
        self.assertIn([K01, "Kombinert skole", "0301", "uv", "O"], sok["skoler"])
        self.assertEqual(sok["kommuner"], [["0301", "Oslo", "03"], ["5006", "Steinkjer", "50"], ["2100", "Svalbard", "21"],
                                           ["5001", "Trondheim", "50"]])
        self.assertEqual(sok["fylker"], [["03", "Oslo"], ["21", "Svalbard"], ["50", "Trøndelag"]])

    def test_poststed_og_adresse(self):
        self.assertEqual(self.skole(U(1))["adr"], {"gate": "Skoleveien 1", "postnr": "0373", "sted": "Mo i Rana"})


class TestMeta(MedBygg):
    def test_versjonen_er_sha256_over_de_andre_filene_i_sortert_rekkefoelge(self):
        sha = hashlib.sha256()
        for sti, data in sorted(alle_filer(self.ut).items()):
            if sti != "meta.json":
                sha.update(data)
        self.assertEqual(self.meta["versjon"], sha.hexdigest()[:12])

    def test_kildene_har_dato_fra_manifestene_og_nyeste_dato_staar_oeverst(self):
        self.assertEqual([(k["id"], k["hentet"]) for k in self.meta["kilder"]],
                         [("nsr", "2026-12-24"), ("eu", "2026-12-25"), ("sb", "2026-12-22"), ("kommuner", "2026-12-23")])
        self.assertEqual(self.meta["hentet"], "2026-12-25")
        self.assertEqual(self.meta["kilder"][0]["versjon"], "2026-12-24T00:00:00+00:00")

    def test_perioder_og_siste_gjelder_landstallet(self):
        v = grunnverden(self._tmp.name + "-perioder")
        v.linje("I", "gsp", "10", "2021-22")                               # landet mangler tall én periode
        v.skriv()
        kode, ut, feil = v.bygg()
        self.assertEqual(kode, 0, feil)
        meta = les(ut, "meta.json")
        self.assertEqual(meta["ind"]["gsp"]["perioder"]["10"], [p for p in VGS_PERIODER if p != "2021-22"])
        self.assertEqual(meta["ind"]["gsp"]["siste"], {"10": VGS_SISTE})
        self.assertEqual([r[0] for r in les(ut, f"skole/{U(3)}.json")["tall"]["gsp|10"]["s"]],
                         [p for p in VGS_PERIODER if p != "2021-22"])

    def test_forbehold_som_nevner_en_enhet_uten_side_tas_ikke_med(self):
        self.assertEqual(self.meta["ind"]["gsp"]["forbehold"], ["Konstruert forbehold.", f"Tallet for {U(1)} er rettet i kilden."])
        rapport = (self.verden.rot / "ut.md").read_text(encoding="utf-8")
        self.assertIn(f"- `gsp`: Forskjellen gjelder enheten med organisasjonsnummer {UTLAND}", rapport)

    def test_meta_har_noeyaktig_indikatorene_i_oppsettet(self):
        self.assertEqual(list(self.meta["ind"]), list(INDIKATORER))
        self.assertNotIn("bidrag", self.meta["ind"])
        trivsel = self.meta["ind"]["eu.trivsel"]
        self.assertEqual((trivsel["des"], trivsel["nivaa"], trivsel["liste"]), (1, "snitt", True))
        self.assertEqual(trivsel["aarForbehold"], {"2020-21": ["Forbehold for første periode."]})
        self.assertEqual(self.meta["celletekst"]["s"], "Skjermet av Utdanningsdirektoratet av hensyn til personvern")
        self.assertEqual(self.meta["fylker"], [{"nr": "03", "navn": "Oslo", "skoler": 15},
                                               {"nr": "21", "navn": "Svalbard", "skoler": 1},
                                               {"nr": "50", "navn": "Trøndelag", "skoler": 4}])


class TestStoppOgLikeByte(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.verden = grunnverden(self._tmp.name)

    def stopper(self, del_av_melding):
        """Bygget skal stoppe med kode 1, si hvorfor, og la filene fra forrige bygg stå urørt."""
        gamle = self.verden.rot / "ut"
        (gamle / "skole").mkdir(parents=True)
        (gamle / "skole" / "gammel.json").write_text("{}", encoding="utf-8")
        self.verden.skriv()
        kode, ut, feil = self.verden.bygg()
        self.assertEqual(kode, 1, feil)
        self.assertIn("STOPPET", feil)
        self.assertIn(del_av_melding, feil)
        self.assertEqual(sorted(alle_filer(ut)), ["skole/gammel.json"])
        self.assertFalse((self.verden.rot / "ut.md").exists())
        self.assertEqual([p.name for p in self.verden.rot.iterdir() if "kladd" in p.name], [])

    def test_stopper_paa_kroellalfa(self):
        self.verden.skoler[0]["nett"] = "https://skole.example/@rektor"
        self.stopper("krøllalfa")

    def test_stopper_paa_kroellalfa_i_et_navn(self):
        self.verden.skoler[0]["eier"]["navn"] = "rektor@skole.example"
        self.stopper("krøllalfa")

    def test_stopper_paa_navn_fra_oppdiktet(self):
        self.verden.skoler[0]["navn"] = "Bjørkenes skole"
        self.stopper("oppdiktet.json")

    def test_stopper_paa_oppdiktet_kommunenavn(self):
        self.verden.kommuner[2]["navn"] = "Tindvik"
        self.stopper("oppdiktet.json")

    def test_stopper_naar_en_tekst_nevner_en_enhet_uten_side(self):
        self.verden.kildetekst["gsp"] = f"Rapporten bak gsp. Enheten {TOM_SKOLE} er holdt utenfor."
        self.stopper("enheter uten side")

    def test_stopper_paa_telefonnummer_og_postboks(self):
        self.verden.skoler[0]["adr"]["gate"] = "Skoleveien 1, tlf 22 33 44 55"
        self.stopper("telefonnumre")
        self.setUp()
        self.verden.skoler[0]["adr"]["gate"] = "Postboks 12"
        self.stopper("postadresser")

    def test_stopper_naar_samme_noekkel_staar_i_to_filer(self):
        self.verden.skriv()
        mellom.skriv_tall("dobbel", [self.verden.linjer[(U(1), "gsp", "10", "2025-26", "alle")]],
                          rot=self.verden.rot / "mellomlager")
        kode, ut, feil = self.verden.bygg()
        self.assertEqual(kode, 1)
        self.assertIn("flere ganger", feil)
        self.assertFalse(ut.exists())

    def test_stopper_naar_oppsettet_har_et_tall_katalogen_ikke_kjenner(self):
        self.verden.skriv()
        sti = self.verden.rot / "oppsett" / "indikatorer.json"
        oppsett = json.loads(sti.read_text(encoding="utf-8"))
        oppsett["indikatorer"][0]["ind"] = "finnes.ikke"
        sti.write_text(json.dumps(oppsett), encoding="utf-8")
        kode, ut, feil = self.verden.bygg()
        self.assertEqual(kode, 1)
        self.assertIn("finnes.ikke", feil)

    def test_stopper_naar_et_manifest_mangler(self):
        self.verden.skriv()
        (self.verden.rot / "raadata" / "eu" / "manifest.jsonl").unlink()
        kode, ut, feil = self.verden.bygg()
        self.assertEqual(kode, 1)
        self.assertIn("manifest", feil)
        self.assertFalse(ut.exists())

    def test_stopper_naar_et_tall_i_oppsettet_mangler_landstall(self):
        for p in VGS_PERIODER:
            self.verden.linje("I", "gsp", "10", p)                         # bare tomme linjer for landet
        self.stopper("uten landstall")

    def test_stopper_naar_en_enhet_i_ta_med_ikke_kan_faa_side(self):
        self.verden.ta_med[TOM_SKOLE] = "Har verken elever eller tall"
        self.stopper("ta_med.json")
        self.setUp()
        self.verden.ta_med["999999999"] = "Finnes ikke i registeret"
        self.stopper("ta_med.json")

    def test_stopper_naar_formen_brytes(self):
        # Et tall for hele grunnskolen med en variant kontrakten ikke kjenner gruppen til.
        self.verden.indikatorer["gsp"] = (1, None, True, {"b": {"hoved": ["10"]}}, VGS_PERIODER, 42.0)
        self.stopper("hører til gruppen u")

    def test_to_bygg_gir_like_byte(self):
        self.verden.skriv()
        kode1, ut1, feil1 = self.verden.bygg("ut1")
        kode2, ut2, feil2 = self.verden.bygg("ut2")
        self.assertEqual((kode1, kode2), (0, 0), feil1 + feil2)
        filer1, filer2 = alle_filer(ut1), alle_filer(ut2)
        self.assertEqual(sorted(filer1), sorted(filer2))
        self.assertGreater(len(filer1), 30)
        for sti in filer1:
            self.assertEqual(filer1[sti], filer2[sti], sti)
        self.assertEqual((self.verden.rot / "ut1.md").read_bytes(), (self.verden.rot / "ut2.md").read_bytes())

    def test_nytt_bygg_bytter_ut_hele_mappen(self):
        self.verden.skriv()
        gammel = self.verden.rot / "ut" / "skole" / "gammel.json"
        gammel.parent.mkdir(parents=True)
        gammel.write_text("{}", encoding="utf-8")
        kode, ut, feil = self.verden.bygg()
        self.assertEqual(kode, 0, feil)
        self.assertFalse(gammel.exists())
        self.assertTrue((ut / "meta.json").exists())
        for sti, data in alle_filer(ut).items():
            self.assertFalse(data.startswith(b"\xef\xbb\xbf"), sti)
            self.assertNotIn(b"@", data, sti)
            self.assertNotIn(b": ", data.split(b'"', 1)[0], sti)

    def test_kommandolinjen_tar_mappene_som_argumenter(self):
        self.verden.skriv()
        rot = self.verden.rot
        kommando = [sys.executable, "-I", str(ROT / "bygg" / "bygg_data.py"), "--mellomlager", str(rot / "mellomlager"),
                    "--oppsett", str(rot / "oppsett"), "--raadata", str(rot / "raadata"), "--ut", str(rot / "ut"),
                    "--rapport", str(rot / "rapport.md"), "--stille"]
        svar = subprocess.run(kommando, capture_output=True, text=True)
        self.assertEqual(svar.returncode, 0, svar.stderr)
        self.assertTrue((rot / "ut" / "land.json").exists())
        self.assertTrue((rot / "rapport.md").exists())
        self.verden.skoler[0]["navn"] = "Havnes skole"
        self.verden.skriv()
        svar = subprocess.run(kommando, capture_output=True, text=True)
        self.assertEqual(svar.returncode, 1)
        self.assertIn("STOPPET", svar.stderr)
        self.assertEqual(les(rot / "ut", f"skole/{U(1)}.json")["navn"], "Ungdomsskole 01")


DATA = ROT / "nettside" / "data"
RAPPORT = ROT / "mellomlager" / "rapport" / "bygg.md"


@unittest.skipUnless((DATA / "meta.json").exists(), "nettside/data/ finnes ikke: kjør «python3 -I bygg/bygg_data.py» først")
class TestFilene(unittest.TestCase):
    """Filene bygget skrev fra repoets eget mellomlager."""

    def test_kontrolltall_ris_skole(self):
        poster = [p for p in les(DATA, "skole/974590824.json")["bidrag"] if p["trinn"] == "8-10"]
        self.assertEqual(len(poster), 1)
        self.assertEqual({f: poster[0][f] for f in ("status", "periode", "v", "lav", "hoy", "n", "faktisk", "forventet")},
                         {"status": "over", "periode": "2024+2025", "v": 1.5, "lav": 0.7, "hoy": 2.3, "n": 467,
                          "faktisk": 44.7, "forventet": 43.3})

    def test_kontrolltall_landet_private_skoler(self):
        poster = {(p["trinn"], p["utvalg"]): p for p in les(DATA, "land.json")["bidrag"]}
        p = poster[("8-10", "priv")]
        self.assertEqual((p["status"], p["periode"], p["v"], p["lav"], p["hoy"], p["n"]),
                         ("som", "2024+2025", 0.2, -0.1, 0.6, 5527))
        p = poster[("1-4", "priv")]
        self.assertEqual((p["status"], p["periode"], p["v"], p["lav"], p["hoy"]), ("under", "2024+2025", -1.1, -1.4, -0.8))

    def test_filene_henger_sammen(self):
        filer = alle_filer(DATA)
        meta, sok = json.loads(filer["meta.json"]), json.loads(filer["sok.json"])
        sha = hashlib.sha256()
        for sti in sorted(filer):
            self.assertNotIn(b"@", filer[sti], sti)
            if sti != "meta.json":
                sha.update(filer[sti])
        self.assertEqual(meta["versjon"], sha.hexdigest()[:12])
        skoler = sorted(rad[0] for rad in sok["skoler"])
        self.assertEqual(sorted(Path(s).stem for s in filer if s.startswith("skole/")), skoler)
        self.assertEqual(meta["antall"]["skoler"], len(skoler))
        self.assertEqual(sorted(Path(s).stem for s in filer if s.startswith("kommune/")), sorted(rad[0] for rad in sok["kommuner"]))
        self.assertEqual(sorted(Path(s).stem for s in filer if s.startswith("fylke/")), sorted(rad[0] for rad in sok["fylker"]))
        for gruppe in regler.GRUPPER:
            self.assertEqual(len(json.loads(filer[f"liste/{gruppe}.json"])["skoler"]), meta["antall"][gruppe])
        self.assertEqual(sum(f["skoler"] for f in meta["fylker"]), len(skoler))

    @unittest.skipUnless((ROT / "mellomlager" / "tall").is_dir() and (ROT / "raadata" / "nsr" / "manifest.jsonl").exists(),
                         "mellomlageret eller manifestene finnes ikke")
    def test_ett_bygg_til_gir_filene_paa_disk(self):
        """Bygger fra repoets mellomlager til en midlertidig mappe. Avvik betyr at nettside/data/ ikke er
        bygget av dagens mellomlager, oppsett og kode: kjør bygget på nytt."""
        with tempfile.TemporaryDirectory() as tmp:
            feil = io.StringIO()
            kode = bygg_data.bygg(ut=Path(tmp) / "data", rapport=Path(tmp) / "bygg.md", feil_ut=feil)
            self.assertEqual(kode, 0, feil.getvalue())
            ny, gammel = alle_filer(Path(tmp) / "data"), alle_filer(DATA)
            self.assertEqual(sorted(ny), sorted(gammel))
            ulike = [sti for sti in ny if ny[sti] != gammel[sti]]
            self.assertEqual(ulike, [])
            self.assertEqual((Path(tmp) / "bygg.md").read_bytes(), RAPPORT.read_bytes())


if __name__ == "__main__":
    unittest.main()
