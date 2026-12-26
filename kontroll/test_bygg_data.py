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
import importlib.util
import io
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROT))
from bygg import bygg_data, data_kontroll, mellom  # noqa: E402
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
    "eu.deltakelse": (1, None, False, {"u": {"flere": ["10"]}}, GS_PERIODER, 85.0),
    "np.lesing.fritatt": (1, None, False, {"u": {"flere": ["8"]}}, GS_PERIODER, 3.0),
    "laerere.andel": (1, None, False, {"gs": {"flere": ["alle"]}}, GS_PERIODER, 5.0),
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
ROLLER = {"eu.deltakelse": "svarprosent"}                 # feltet «rolle» i oppsettet
# Katalogens måleenhet og antallets betydning, der de betyr noe for en regel.
MAALEENHET = {"laerertetthet": "elever per lærer", "eu.deltakelse": "prosent", "np.lesing.fritatt": "prosent",
              "laerere.andel": "prosent", "eu.mobbing": "prosent"}
N_BETYR = {"eu.deltakelse": None, "np.lesing.fritatt": None, "laerertetthet": None, "elever": None, "velever": None,
           "laerere.andel": "Antall lærere ved skolen"}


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
            {"nr": "5006", "navn": "Steinkjer", "andreNavn": [], "fylke": "50", "kostragruppe": {"kode": 12, "navn": "KOSTRA-gruppe 12"}, "merke": None},
        ]
        # Steinkjer har byttet nummer to ganger: 1702 til 5004 til 5006. Begge er flyttet én-til-én.
        self.gamle_kommuner = {
            "1702": {"navn": "Steinkjer", "gyldig_til": "2017-12-31", "neste": ["5004"], "til": ["5006"], "type": "en-til-en"},
            "5004": {"navn": "Steinkjer", "gyldig_til": "2019-12-31", "neste": ["5006"], "til": ["5006"], "type": "en-til-en"},
            "1601": {"navn": "Trondheim", "gyldig_til": "2017-12-31", "neste": ["5001"], "til": ["5001"], "type": "sammenslaatt"},
        }
        self.eier = {"navn": "Akademiet", "bunntekst": "Nettstedet drives av Akademiet.", "skoletekst": "Skolen eies av Akademiet.",
                     "monster": "^(akademiet|norges realfags(gymnas|ungdomsskole))"}
        self.oppdiktet = {"skoler": ["Bjørkenes skole", "Havnes skole"], "kommuner": ["Tindvik"], "fylker": ["Midtmark"]}
        self.utelat, self.ta_med = {}, {}
        self.indikatorer = {k: v for k, v in INDIKATORER.items()}
        self.roller = dict(ROLLER)    # ind -> «rolle» i oppsettet
        self.vis_fra = {}             # ind -> «visFra» i oppsettet
        self.kort = {}                # ind -> korttekst i oppsettet (ellers id-en)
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
                "maaleenhet": MAALEENHET.get(ind, "enhet"), "desimaler": des, "lavBedre": None,
                "varianter": ["alle"] + [str(t) for t in range(1, 11)] + ["vg1", "vg2", "vg3", "1-4", "5-7", "8-10"],
                "aar": list(perioder), "utvalg": ["alle", "off", "priv"],
                "kilde": {"rapport": f"Rapporten bak {ind}, filen data_20222023", "filer": ["konstruert"]},
                "n_betyr": N_BETYR.get(ind, "Antall elever"), "forbehold": ["Konstruert forbehold."],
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
            "indikatorer": [self._oppsettpost(ind, nivaa, liste, vis)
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

    def _oppsettpost(self, ind, nivaa, liste, vis):
        post = {"ind": ind, "kort": self.kort.get(ind, ind), "forklaring": f"Forklaring til {ind}.", "del": "miljo",
                "rang": "hoved" if ind.startswith("eu.") else "flere", "nivaa": nivaa, "liste": liste, "vis": vis}
        if ind in self.roller:
            post["rolle"] = self.roller[ind]
        if ind in self.vis_fra:
            post["visFra"] = self.vis_fra[ind]
        return post

    def bytt_navn(self, gammel, ny):
        """Gir en indikator ny id overalt: i oppsettet, i katalogen og i linjene."""
        self.indikatorer = {(ny if ind == gammel else ind): post for ind, post in self.indikatorer.items()}
        linjer = {}
        for (enhet, ind, variant, aar, utvalg), linje in self.linjer.items():
            if ind == gammel:
                ind = linje["ind"] = ny
            linjer[(enhet, ind, variant, aar, utvalg)] = linje
        self.linjer = linjer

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
NEDLAGT_I_FJOR = "930000007"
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
            v.linje(o, "eu.deltakelse", "10", p, 85.0)
            v.linje(o, "np.lesing", "8", p, 50, n=100, lav=48.0, hoy=52.0)
            v.linje(o, "laerertetthet", "alle", p, 16.0)
    siste = GS_SISTE
    # Nivå, snitt (landet 4,0): forskjellen må være større enn 1,96 standardfeil og minst 0,3.
    v.linje(U(1), "eu.trivsel", "10", siste, 4.3, n=25, sd=0.765)   # 1,96 · 0,1530 = 0,29988: over
    v.linje(U(2), "eu.trivsel", "10", siste, 4.2, n=400, sd=0.1)    # forskjell 0,2 er under 0,3: som
    v.linje(U(3), "eu.trivsel", "10", siste, 4.3, n=25, sd=0.766)   # 1,96 · 0,1532 = 0,30027: som
    v.linje(U(4), "eu.trivsel", "10", siste, 3.7, n=25, sd=0.765)   # under
    v.linje(U(5), "eu.trivsel", "10", siste, 4.6, n=19, sd=0.1)     # n under 20: ikke nivå, «få»
    v.linje(U(6), "eu.trivsel", "10", siste, 4.6, n=25)             # uten standardavvik: ikke nivå
    v.linje(U(7), "eu.trivsel", "10", siste, 4.25, n=None, sd=0.1)  # uten antall: ikke nivå. 4,25 rundes til 4,3
    v.linje(U(8), "eu.trivsel", "10", siste, st="skjermet", nst="skjermet")
    # Nivå, andel (landet 5,0): eksakt binomisk prøving på 5 prosent nivå og minst 2,0 prosentpoeng.
    v.linje(U(1), "eu.mobbing", "10", siste, 7.0, n=10000)          # over
    v.linje(U(2), "eu.mobbing", "10", siste, 6.9, n=10000)          # forskjell 1,9: som
    v.linje(U(3), "eu.mobbing", "10", siste, 0.0, n=20)             # andel 0 med få elever: som
    v.linje(U(4), "eu.mobbing", "10", siste, 0.0, n=400)            # andel 0 med mange elever: under
    v.linje(U(5), "eu.mobbing", "10", siste, 0.0, n=19)             # n under 20: ikke nivå, «få»
    v.linje(U(6), "eu.mobbing", "10", siste, 3.0, n=10000)          # forskjell nøyaktig 2,0: under
    v.linje(U(8), "eu.mobbing", "10", siste, st="skjermet", nst="skjermet")
    v.linje(U(9), "eu.mobbing", "10", siste, 6.96, n=10000)         # vises som 7,0: over, regnet av det som vises
    # Svarprosenten: U08 har bare skjermede tall fra undersøkelsen i siste periode, U09 i den første.
    v.linje(U(8), "eu.deltakelse", "10", siste, 80.0)
    v.linje(U(9), "eu.trivsel", "10", "2020-21", st="skjermet", nst="skjermet")
    # I 2023-24 er U09 og U10 skjermet for trivsel, så kommunens tall står åpent. U09 har også skjermet mobbetall og
    # viser derfor ikke svarprosenten. U10 har åpent mobbetall med antall svar og viser den.
    for nr in (9, 10):
        v.linje(U(nr), "eu.trivsel", "10", "2023-24", st="skjermet", nst="skjermet")
    v.linje(U(9), "eu.mobbing", "10", "2023-24", st="skjermet", nst="skjermet")
    # Nivå, intervall (landet 50): nedre grense over landet, eller øvre grense under.
    v.linje(U(1), "np.lesing", "8", siste, 53, n=100, lav=50.1, hoy=55.9)   # over
    v.linje(U(2), "np.lesing", "8", siste, 53, n=100, lav=50.0, hoy=56.0)   # nedre grense lik landet: som
    v.linje(U(3), "np.lesing", "8", siste, 47, n=100, lav=44.0, hoy=49.9)   # under
    v.linje(U(4), "np.lesing", "8", siste, 47, n=100, lav=44.0, hoy=50.0)   # øvre grense lik landet: som
    v.linje(U(5), "np.lesing", "8", siste, 58, n=19, lav=55.0, hoy=61.0)    # n under 20: ikke nivå. Ni skoler igjen
    v.linje(U(6), "np.lesing", "8", siste, 49.5, n=100)                     # uten intervall. 49,5 rundes til 50
    v.linje(U(7), "np.lesing", "8", siste, 53, n=100, lav=50.04, hoy=56.0)  # nedre grense vises som 50,0: som
    v.linje(U(10), "np.lesing", "8", "2024-25", st="tom", nst="skjermet")   # tom verdi med skjermet antall: skjermet
    # Cellene: U01 har alle tilstandene i serien for grunnskolepoeng.
    v.linje(U(1), "gsp", "10", "2020-21", st="skjermet", nst="skjermet")
    v.linje(U(1), "gsp", "10", "2021-22")                                   # tom
    v.linje(U(1), "gsp", "10", "2022-23", st="ugyldig", raa="0,00")         # råverdi 0: mangler
    v.linje(U(1), "gsp", "10", "2023-24", st="ugyldig", raa="99,9")         # åpenbart feil
    v.fjern(U(1), "gsp", "10", "2024-25")                                   # ingen linje, men skolen hadde 10. trinn
    # U02 og U03 hadde ikke 10. trinn i 2024-25, og U04 hadde ingen elever i 2021-22. Da finnes det heller ingen
    # tall fra Elevundersøkelsen, prøver eller karakterer for dem de årene.
    for nr, p in ((2, "2024-25"), (3, "2024-25"), (4, "2021-22")):
        for ind in ("eu.trivsel", "eu.mobbing", "eu.deltakelse"):
            v.fjern(U(nr), ind, "10", p)
    v.fjern(U(4), "np.lesing", "8", "2021-22")
    v.fjern(U(4), "gsp", "10", "2021-22")
    # U02 har ingen linje for grunnskolepoeng det året.
    v.fjern(U(2), "gsp", "10", "2024-25")
    v.linje(U(2), "elever", "alle", "2024-25", 230)
    v.linje(U(2), "elever", "10", "2024-25")
    # U03 hadde heller ikke 10. trinn i 2024-25, men kilden har en tom linje for grunnskolepoeng det året.
    v.linje(U(3), "gsp", "10", "2024-25")
    v.linje(U(3), "elever", "alle", "2024-25", 230)
    v.linje(U(3), "elever", "10", "2024-25")
    # U04 hadde ingen elever i 2021-22, og kilden skriver lærertetthet 0,00 det året.
    v.linje(U(4), "elever", "alle", "2021-22", 0)
    for trinn in ("8", "9", "10"):
        v.linje(U(4), "elever", trinn, "2021-22")
    v.linje(U(4), "laerertetthet", "alle", "2021-22", st="ugyldig", raa="0,00")
    # U07 har elevtall uten elever på 10. trinn i 2024-25, men tall fra Elevundersøkelsen for 10. trinn samme år:
    # elevene er talt på ulike tidspunkt. Da kan ingen celle si at skolen ikke hadde trinnet.
    v.linje(U(7), "elever", "alle", "2024-25", 230)
    v.linje(U(7), "elever", "10", "2024-25")
    v.linje(U(7), "gsp", "10", "2024-25")
    # Andeler med få personer i nevneren. U05 hadde 4 elever på 8. trinn i 2021-22, U06 hadde 4 på 10. trinn.
    for nr, trinn, ind, verdi in ((5, "8", "np.lesing.fritatt", 25.0), (6, "10", "eu.deltakelse", 75.0)):
        v.linje(U(nr), "elever", "alle", "2021-22", 334 - STOR[trinn])
        v.linje(U(nr), "elever", trinn, "2021-22", 4)
        v.linje(U(nr), ind, trinn, "2021-22", verdi)
    v.linje(U(5), "np.lesing.fritatt", "8", "2022-23", 2.5)                  # 120 elever på 8. trinn
    v.linje(BARE_TALL, "np.lesing.fritatt", "8", "2022-23", 50.0)            # ingen elevtall: nevneren er ukjent
    for nr, n in ((1, 4), (2, 5), (3, 19)):
        v.linje(U(nr), "laerere.andel", "alle", siste, 20.0, n=n)            # antallet er lærere
    v.linje("K0301", "laerere.andel", "alle", "2021-22", 25.0, n=4)
    v.linje("K0301", "laerere.andel", "alle", siste, 6.0, n=400)
    # To skjermede skoler samme år: kommunens tall kan ikke gi noen av dem.
    for nr in (9, 10):
        v.linje(U(nr), "gsp", "10", "2023-24", st="skjermet", nst="skjermet")
    # Lærertetthet har to desimaler: avrunding «halv opp», og ugyldige verdier.
    v.linje(U(1), "laerertetthet", "alle", siste, 16.125)
    v.linje(U(2), "laerertetthet", "alle", siste, st="ugyldig", raa="0,00")
    v.linje(U(3), "laerertetthet", "alle", siste, st="ugyldig", raa="154,00")
    # En linje for et trinn skolen ikke har gruppen til, skal ikke vises.
    v.linje(U(1), "np.lesing", "5", siste, 50, n=100, lav=48.0, hoy=52.0)
    v.linje(U(1), "eu.mobbing", "10", "2022-23", 9.9, n=100)
    v.fjern(U(2), "eu.mobbing", "10", "2022-23")
    # Skolebidrag for 8.–10. trinn: status på begge sider av null.
    # U07 har nedre grense 0,04, som vises som 0,0: status settes på det som vises.
    for o, lav, hoy in ((U(1), 0.7, 2.3), (U(2), 0.0, 1.0), (U(3), -1.0, 0.0), (U(4), -2.0, -0.1), (U(5), 0.1, 1.9),
                        (U(7), 0.04, 1.0)):
        v.linje(o, "bidrag", "8-10", "2024+2025", (lav + hoy) / 2, n=300, lav=lav, hoy=hoy)
    v.linje(U(1), "bidrag.faktisk", "8-10", "2024+2025", 44.7)
    v.linje(U(1), "bidrag.forventet", "8-10", "2024+2025", 43.3)
    v.linje(U(1), "bidrag", "8-10", "2023+2024", -0.25, n=290, lav=-1.05, hoy=0.55)
    v.linje(U(1), "bidrag", "8-10", "2022+2023", st="skjermet", nst="skjermet")
    for utvalg, verdi in (("off", 0.0), ("priv", 0.2)):
        for p in BIDRAGPERIODER:
            v.linje("I", "bidrag", "8-10", p, verdi, n=5527, lav=verdi - 0.3, hoy=verdi + 0.4, utvalg=utvalg)
    for trinn in ("1-4", "5-7"):
        for p in BIDRAGPERIODER:
            v.linje("I", "bidrag", trinn, p, 0.0, n=9000, lav=-0.2, hoy=0.2, utvalg="off")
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
    # Kilden skriver 0 for et trinn uten elever i videregående. V01 har to slike år: i 2021-22 finnes ingen andre tall
    # for Vg1, i 2022-23 er trivsel på Vg1 skjermet.
    for p in ("2021-22", "2022-23"):
        v.linje(V01, "velever", "alle", p, 170)
        v.linje(V01, "velever", "vg1", p, 0)
    v.linje(V01, "eu.trivsel", "vg1", "2022-23", st="skjermet", nst="skjermet")
    v.skole(K01, "Kombinert skole", videregaende=True)              # både ungdomstrinn og videregående
    v.elevtall(K01, {"8": 30, "9": 30, "10": 30})
    v.velevtall(K01, {"vg1": 40, "vg2": 30, "vg3": 30}, sfb=60, yrk=40)
    v.skole(SVALBARD, "Longyearbyen skole", kommune="2100")
    v.elevtall(SVALBARD, STOR)
    v.skole(BARE_TALL, "Skole uten elever, med ferske tall")        # ingen elever, men tall i nyeste periode
    v.linje(BARE_TALL, "np.lesing", "9", siste, 50, n=30, lav=47.0, hoy=53.0)
    v.linje(BARE_TALL, "gsp", "10", "2024-25", 41.0, n=30)
    v.linje(BARE_TALL, "gsp", "10", "2023-24")                      # tom linje, og skolen har ikke elevtall det året
    v.linje(BARE_TALL, "laerertetthet", "alle", "2022-23", st="ugyldig", raa="0,00")       # det samme med råverdi 0
    v.skole(MERKET, "Internasjonal skole", kommune="5001", flagg=("internasjonal_skole", "ingen_elever", "privatskole_kap6a"))
    v.elevtall(MERKET, STOR)
    v.skole(TATT_MED, "Spesialskolen som er tatt med", kommune="5001", flagg=("spesialskole",))
    v.elevtall(TATT_MED, STOR)
    v.ta_med[TATT_MED] = "Eieren vil ha den med"

    # Enheter som ikke skal ha side.
    v.skole(GAMLE_TALL, "Skole uten elever, med gamle tall")
    v.linje(GAMLE_TALL, "gsp", "10", "2023-24", 41.0, n=30)
    v.skole(NEDLAGT_I_FJOR, "Skole med tall bare til og med i fjor")        # siste tall i 2025-26, ingen elever i 2026-27
    v.linje(NEDLAGT_I_FJOR, "gsp", "10", "2025-26", 41.0, n=30)
    v.linje(NEDLAGT_I_FJOR, "eu.trivsel", "10", "2025-26", 4.1, n=30, sd=0.5)
    v.skole(UTELATT, "Skolen som er utelatt")
    v.elevtall(UTELATT, STOR)
    v.utelat[UTELATT] = "Eieren vil ikke ha den med"
    v.linje(UTELATT, "eu.trivsel", "10", "2024-25", st="skjermet", nst="skjermet")     # skjermet enhet uten side
    v.linje(UTELATT, "eu.mobbing", "10", "2023-24", st="skjermet", nst="skjermet")
    # I 2022-23 er både en skole med side og enheten uten side skjermet: ingen av dem kan regnes ut.
    v.linje(UTELATT, "eu.trivsel", "10", "2022-23", st="skjermet", nst="skjermet")
    v.linje(U(9), "eu.trivsel", "10", "2022-23", st="skjermet", nst="skjermet")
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
        v.linje("K0301", "eu.deltakelse", "10", p, 84.0)
        v.linje("F03", "eu.deltakelse", "10", p, 84.0)
    for p in ("2020-21", "2023-24", "2025-26"):                             # én, to og ingen skjermede skoler
        v.linje("K0301", "gsp", "10", p, 43.0, n=1000)
    for p in GS_PERIODER[2:]:
        v.linje("K5006", "eu.trivsel", "10", p, 4.4, n=200, sd=0.7)
        v.linje("K5001", "eu.trivsel", "10", p, 4.3, n=900, sd=0.7)
        v.linje("F50", "eu.trivsel", "10", p, 4.35, n=1100, sd=0.7)
        v.linje("F50", "eu.mobbing", "10", p, 7.0, n=1100)
    # Kilden skjermer Steinkjer i 2024-25, og både Steinkjer og Trondheim i 2025-26.
    v.linje("K5006", "eu.trivsel", "10", "2024-25", st="skjermet", nst="skjermet")
    v.linje("K5006", "eu.trivsel", "10", "2025-26", st="skjermet", nst="skjermet")
    v.linje("K5001", "eu.trivsel", "10", "2025-26", st="skjermet", nst="skjermet")
    v.linje("K1702", "eu.trivsel", "10", "2021-22", 3.9, n=190, sd=0.7)     # dagens nummer har ingen linje: flyttes
    v.linje("K1702", "eu.trivsel", "10", "2022-23", 3.7, n=190, sd=0.7)     # dagens nummer har linje: flyttes ikke
    v.linje("K1601", "eu.trivsel", "10", "2021-22", 3.3, n=800, sd=0.7)     # sammenslått: flyttes aldri
    # En tom linje under dagens nummer regnes som ingen linje. Et tall eller et skjermet tall der vinner.
    for p, dagens, gammelt in (("2023-24", None, 48), ("2024-25", "s", 47), ("2025-26", None, "s"), ("2026-27", 51, 46)):
        for enhet, verdi in (("K5006", dagens), ("K1702", gammelt)):
            if verdi == "s":
                v.linje(enhet, "np.lesing", "8", p, st="skjermet", nst="skjermet")
            else:
                v.linje(enhet, "np.lesing", "8", p, verdi, n=None if verdi is None else 190)
    v.linje("K5004", "np.lesing", "8", "2022-23")                           # tom linje under det nyeste gamle nummeret
    v.linje("K1702", "np.lesing", "8", "2022-23", 45, n=180)                # tallet under det eldste skal fram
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


def versjon_av(filer):
    """Versjonen slik kontrakten definerer den, regnet av {sti: byte}: de første 12 tegnene av SHA-256 over
    alle filene i sortert rekkefølge, der meta.json inngår slik den er med tomt versjonsfelt."""
    meta = json.loads(filer["meta.json"])
    meta["versjon"] = ""
    sha = hashlib.sha256()
    for sti in sorted(filer):
        if sti == "meta.json":
            sha.update((json.dumps(meta, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"))
        else:
            sha.update(filer[sti])
    return sha.hexdigest()[:12]


def last_sjekk_data():
    """Den frittstående kontrollen kontroll/sjekk_data.py, lastet fra filen."""
    navn = "sjekk_data_for_prover"
    if navn not in sys.modules:
        spec = importlib.util.spec_from_file_location(navn, ROT / "kontroll" / "sjekk_data.py")
        modul = importlib.util.module_from_spec(spec)
        sys.modules[navn] = modul
        spec.loader.exec_module(modul)
    return sys.modules[navn]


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
        # En tom verdi med skjermet antall er et skjermet tall (docs/mellomformat.md, tillegget).
        linje = {"st": "tom", "v": None, "n": None, "nst": "skjermet", "lav": None, "hoy": None, "sd": None}
        self.assertEqual(regler.pakk_linje(linje), regler.SKJERMET)
        self.assertEqual(regler.celle(regler.pakk_linje(linje), 1), ("s", None))
        linje = {"st": "tom", "v": None, "n": None, "nst": "tom", "lav": None, "hoy": None, "sd": None}
        self.assertEqual(regler.celle(regler.pakk_linje(linje), 1), (None, None))
        # Et tall med skjermet antall vises som tall uten antall.
        linje = {"st": "tall", "v": 3.1, "n": None, "nst": "skjermet", "lav": None, "hoy": None, "sd": None}
        self.assertEqual(regler.celle(regler.pakk_linje(linje), 1), (3.1, None))

    def test_nivaa_snitt_paa_begge_sider_av_grensene(self):
        self.assertEqual(regler.nivaa_snitt(4.3, 0.765, 25, 4.0), "over")
        self.assertEqual(regler.nivaa_snitt(4.3, 0.766, 25, 4.0), "som")     # ikke større enn 1,96 standardfeil
        self.assertEqual(regler.nivaa_snitt(4.2, 0.01, 400, 4.0), "som")     # 0,2 er under minsteforskjellen 0,3
        self.assertEqual(regler.nivaa_snitt(4.4, 0.01, 400, 4.1), "over")    # nøyaktig 0,3, også i flyttall
        self.assertEqual(regler.nivaa_snitt(3.7, 0.765, 25, 4.0), "under")
        self.assertEqual(regler.nivaa_snitt(3.7, 0.766, 25, 4.0), "som")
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

    def test_andeler_proeves_med_eksakt_binomisk_fordeling(self):
        # Tabellverdier for n = 20 og 10 prosent: P(X ≤ 4) = 0,9568 og P(X ≤ 5) = 0,9887. To ganger halen er 0,0864
        # for 5 av 20 og 0,0226 for 6 av 20. Normaltilnærmingen ga «over» allerede for 5 av 20 (15 > 13,1).
        self.assertEqual(regler.nivaa_andel(25.0, 20, 10.0), "som")
        self.assertEqual(regler.nivaa_andel(30.0, 20, 10.0), "over")
        # 0 av n mot 10 prosent: to ganger 0,9^n er 0,0500 for n = 35 og 0,0450 for n = 36 (0,9^35 = 0,02503).
        self.assertEqual(regler.nivaa_andel(0.0, 35, 10.0), "som")
        self.assertEqual(regler.nivaa_andel(0.0, 36, 10.0), "under")
        # Hanstad skole, mobbing på 6. trinn 2026-27: 6 av 24 mot 11,6 prosent har p = 0,104.
        self.assertEqual(regler.nivaa_andel(25.0, 24, 11.6), "som")
        # Halene er regnet med heltall og kan kontrolleres mot definisjonen.
        for k, n, a in ((0, 5, 100), (2, 5, 100), (3, 7, 900), (7, 7, 900), (4, 8, 500)):
            teller, hel = regler.binomisk_hale(k, n, a, 1000)
            fra, til = (0, k) if k * 1000 <= n * a else (k, n)
            self.assertEqual(teller, sum(math.comb(n, i) * a ** i * (1000 - a) ** (n - i) for i in range(fra, til + 1)))
            self.assertEqual(hel, 1000 ** n)
        self.assertEqual(regler.nivaa_andel(3.0, 100, 0.0), "over")          # landet har 0: ethvert treff skiller seg ut
        self.assertEqual(regler.nivaa_andel(97.0, 100, 100.0), "under")

    def test_faa_krever_kjent_antall_under_20(self):
        self.assertTrue(regler.faa(("t", 4.0, 19, None, None, None)))
        self.assertFalse(regler.faa(("t", 4.0, 20, None, None, None)))
        self.assertFalse(regler.faa(("t", 4.0, None, None, None, None)))
        self.assertFalse(regler.faa(regler.SKJERMET))
        # Merket gjelder bare når antallet er elever eller svar.
        for tekst in ("Antall elever", "Antall elever som har svart", "Antall svar"):
            self.assertTrue(regler.teller_elever_eller_svar(tekst), tekst)
        for tekst in (None, "", "Antall lærere ved skolen", "Antall lærere som underviser i faget på trinnene"):
            self.assertFalse(regler.teller_elever_eller_svar(tekst), tekst)

    def test_gruppen_teller_ikke_naar_skolen_har_faa_elever_der_og_de_er_en_liten_del(self):
        def g(b, u, vgs=0):
            return regler.grupper_av_elevtall({"b": b, "u": u, "vgs": vgs})
        self.assertEqual(g(436, 4), ["b"])                     # Huseby: 4 av 440
        self.assertEqual(g(133, 5), ["b"])                     # Borge: 5 av 138
        self.assertEqual(g(430, 10), ["b", "u"])               # 10 elever er nok uansett andel
        self.assertEqual(g(81, 9), ["b", "u"])                 # 9 av 90 er 10 prosent
        self.assertEqual(g(82, 9), ["b"])                      # 9 av 91 er under 10 prosent
        self.assertEqual(g(10, 4), ["b", "u"])                 # en liten fådelt skole blir stående i begge
        self.assertEqual(g(3, 0), ["b"])
        self.assertEqual(g(100, 100, 5), ["b", "u"])           # det samme gjelder videregående
        self.assertEqual(g(0, 0), [])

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

    def test_bidragsstatus_settes_paa_grensene_slik_de_vises(self):
        self.assertEqual(regler.bidragsstatus(0.04, 1.0), "som")             # vises som 0,0 til 1,0
        self.assertEqual(regler.bidragsstatus(0.05, 1.0), "over")            # vises som 0,1 til 1,0
        self.assertEqual(regler.bidragsstatus(-1.0, -0.04), "som")
        self.assertEqual(regler.bidragsstatus(-1.0, -0.05), "under")

    def test_nivaa_regnes_av_tallene_slik_de_vises(self):
        land = ("t", 5.0, 50000, None, None, None)
        # 6,96 vises som 7,0. Forskjellen til landet er da 2,0, som er nok. Uavrundet er den 1,96.
        self.assertEqual(regler.nivaa("andel", ("t", 6.96, 10000, None, None, None), land, 1), "over")
        self.assertEqual(regler.nivaa("andel", ("t", 6.94, 10000, None, None, None), land, 1), "som")
        # Nedre grense 50,04 vises som 50,0 og ligger ikke over landets 50.
        land = ("t", 50, 50000, None, None, None)
        self.assertEqual(regler.nivaa("intervall", ("t", 53, 100, 50.04, 56.0, None), land, 0), "som")
        self.assertEqual(regler.nivaa("intervall", ("t", 53, 100, 50.05, 56.0, None), land, 0), "over")
        # 4,34 mot 4,04 vises som 4,3 mot 4,0: forskjellen er 0,3.
        self.assertEqual(regler.nivaa("snitt", ("t", 4.34, 400, None, None, 0.1), ("t", 4.04, 50000, None, None, 0.8), 1), "over")
        self.assertEqual(regler.nivaa("snitt", ("t", 4.34, 400, None, None, 0.1), ("t", 4.05, 50000, None, None, 0.8), 1), "som")

    def test_en_linje_med_tall_maa_ha_et_tall(self):
        for v in (None, "4,2", True, float("nan")):
            with self.assertRaises(regler.Regelfeil, msg=repr(v)):
                regler.pakk_linje({"st": "tall", "v": v, "n": 10, "nst": None, "lav": None, "hoy": None, "sd": None})
        with self.assertRaises(regler.Regelfeil):
            regler.pakk_linje({"st": "tall", "v": 4.2, "n": "10", "nst": None, "lav": None, "hoy": None, "sd": None})
        with self.assertRaises(regler.Regelfeil):
            regler.pakk_linje({"st": "ukjent", "v": 4.2, "n": 10, "nst": None, "lav": None, "hoy": None, "sd": None})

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
        self.assertEqual(regler.programprofil(1, 120), "yrk")                # 1 av 121 gjør ikke profilen til «begge»
        self.assertEqual(regler.programprofil(90, 10), "begge")              # nøyaktig 10 prosent
        self.assertEqual(regler.programprofil(91, 9), "sfb")

    def test_regelteksten_sier_hva_som_gjelder(self):
        self.assertEqual(regler.regeltekst("u", 0, "300 elever eller flere", kommune="Bergen", kostrakode=12),
                         "Skoler med ungdomstrinn og 300 elever eller flere, i kommuner Statistisk sentralbyrå regner "
                         "som sammenlignbare med Bergen (KOSTRA-gruppe 12)")
        self.assertEqual(regler.regeltekst("vgs", 0, "170–677 elever", profil="begge"),
                         "Videregående skoler med 170–677 elever og minst 10 prosent av elevene på studieforberedende og "
                         "minst 10 prosent på yrkesfag")
        self.assertEqual(regler.regeltekst("vgs", 0, "170–677 elever", profil="yrk"),
                         "Videregående skoler med 170–677 elever og mer enn 90 prosent av elevene på yrkesfag")
        utvidet = regler.regeltekst("b", 1, "under 100 elever", kommune="Oslo", kostrakode=13)
        self.assertIn("i hele landet", utvidet)
        self.assertTrue(regler.regeltekst("b", 2, "under 100 elever").startswith("Alle skoler med barnetrinn"))

    def test_regelteksten_har_aldri_to_parenteser_etter_hverandre(self):
        # To kommuner heter Herøy. Fylket står da i setningen, ikke i en egen parentes.
        tekst = regler.regeltekst("u", 0, "300 elever eller flere", kommune="Herøy", fylke="Møre og Romsdal", kostrakode=1)
        self.assertEqual(tekst, "Skoler med ungdomstrinn og 300 elever eller flere, i kommuner Statistisk sentralbyrå "
                                "regner som sammenlignbare med Herøy i Møre og Romsdal (KOSTRA-gruppe 1)")
        for utvidet in (0, 1):
            for fylke in (None, "Nordland"):
                for kode in (1, None):
                    self.assertNotIn(") (", regler.regeltekst("b", utvidet, "under 100 elever", kommune="Herøy", fylke=fylke,
                                                              kostrakode=kode))
        self.assertIn("fordi Herøy i Nordland ikke har noen KOSTRA-gruppe",
                      regler.regeltekst("b", 1, "under 100 elever", kommune="Herøy", fylke="Nordland"))

    def test_regelteksten_sier_det_naar_kommunen_er_alene_i_kostragruppen(self):
        self.assertEqual(regler.regeltekst("u", 0, "300 elever eller flere", kommune="Oslo", kostrakode=13, alene=True),
                         "Skoler med ungdomstrinn og 300 elever eller flere, i Oslo, som er eneste kommune i KOSTRA-gruppe 13 "
                         "hos Statistisk sentralbyrå")
        self.assertNotIn("sammenlignbare", regler.regeltekst("u", 1, "300 elever eller flere", kommune="Oslo",
                                                             kostrakode=13, alene=True))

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

    def test_sortering_taaler_bokstaver_satt_sammen_av_to_tegn(self):
        # «Å» skrevet som A med løs ring (NFD) skal sorteres som å, ikke som a.
        navn = ["A\u030asen skole", "Zulu skole", "aker skole", "O\u0308rn skole"]
        self.assertEqual(sorted(navn, key=regler.sorteringsnokkel),
                         ["aker skole", "O\u0308rn skole", "Zulu skole", "A\u030asen skole"])
        self.assertEqual(regler.sorteringsnokkel("A\u030asen"), regler.sorteringsnokkel("Åsen"))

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

    def test_telefonnummer_i_flere_skrivemaater(self):
        for tekst in ("2233 4455", "22.33.44.55", "22-33-44-55", "913-45-678", "+47 2233 4455", "+47-22334455"):
            self.assertTrue(regler.ser_ut_som_telefon(tekst), tekst)
        # En nettadresse med åtte siffer, et datointervall og to årstall er ikke telefonnumre.
        for tekst in ("https://skole.example/22334455", "2021-2022", "2019 2020", "24.12.2026", "2026-12-24", "12 345 678 kroner"):
            self.assertFalse(regler.ser_ut_som_telefon(tekst), tekst)
        self.assertTrue(regler.ser_ut_som_telefon("Se https://skole.example/ eller ring 22 33 44 55"))

    def test_personledd_titler_og_navn_uten_organisasjonsord(self):
        for tekst in ("Boks 12", "Kontaktperson Kari", "Rektor Hansen", "att. Kari", "Tlf sentralbord"):
            self.assertTrue(regler.har_person_eller_postledd(tekst), tekst)
        for tekst in ("Rektorveien 10", "Rektor Berntsens gate 9", "Telefonveien 3", "Attføringsveien 2"):
            self.assertFalse(regler.har_person_eller_postledd(tekst), tekst)
        for navn in ("Kari Nordmann", "Ola Hansen"):
            self.assertTrue(regler.mangler_organisasjonsord(navn), navn)
        for navn in ("Ris skole", "Oslo kommune", "Akademiet Realfagsgymnas Sandvika AS", "Slottsfjellet videregående",
                     "Åarjel-Saemiej Skuvle", "Stiftelsen Soon sjøskole", "Bjørnholt vgs"):
            self.assertFalse(regler.mangler_organisasjonsord(navn), navn)
        self.assertTrue(regler.oppdiktet_i_tekst("Nye Havnes skole og barnehage", "Havnes skole"))
        self.assertFalse(regler.oppdiktet_i_tekst("Kirkehavnes skolekorps", "Havnes skole"))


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
        for orgnr, grunn in ((NEDLAGT_I_FJOR, "ingen publiserte tall i nyeste periode (2026-27), bare eldre tall"),
                             (UTLAND, "Norsk skole i utlandet"), (UKJENT_KOMMUNE, "Kommunen står ikke i kommuneregisteret"),
                             (TOM_SKOLE, "Ingen elever i siste elevtall og ingen publiserte tall"),
                             (GAMLE_TALL, "Ingen elever i siste elevtall og ingen publiserte tall"),
                             (BARE_GS_TALL, "hører ikke til barnetrinn"), (UTELATT, "utelat.json"),
                             ("U90099004", "U foran")):
            linjer = [l for l in rapport.splitlines() if l.startswith(f"| {orgnr} ")]
            self.assertTrue(linjer and all(grunn in l for l in linjer), (orgnr, grunn, linjer))
        for flagg, orgnr in FLAGG.items():
            self.assertIn(f"Flagg i registeret: {flagg}", rapport)
            self.assertFalse((self.ut / "skole" / f"{orgnr}.json").exists(), flagg)

    def test_enheter_utenfor_skolelisten_med_elever_staar_i_rapporten(self):
        # Kontrakten punkt 10: «skoler som har tall, men ingen side». En vanlig skole registeret flytter ut av
        # skolelisten, skal synes i rapporten.
        rapport = (self.verden.rot / "ut.md").read_text(encoding="utf-8")
        self.assertIn("## Enheter utenfor registerets skoleliste med elever eller tall", rapport)
        self.assertIn(f"| {UTENFOR} | Enhet utenfor | aktiv, men utenfor skolelisten (bare «grunnopplæring») | 330 |", rapport)
        self.assertIn(f"| {IKKE_AKTIV} | Nedlagt skole | ikke aktiv i registeret | 330 |", rapport)
        self.assertIn("Skolebidrag regnes ikke som publisert tall", rapport)

    def test_enheter_uten_side_staar_ikke_i_noen_fil(self):
        forbudte = [NEDLAGT_I_FJOR, UTLAND, UKJENT_KOMMUNE, TOM_SKOLE, GAMLE_TALL, BARE_GS_TALL, UTELATT, UTENFOR, IKKE_AKTIV,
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
        self.assertEqual(rader(d["tall"]["np.lesing|9"]["s"])[GS_SISTE], (50, 30))   # tallet i nyeste periode gir siden

    def test_skole_uten_elever_og_uten_tall_i_nyeste_periode_faar_ikke_side(self):
        # Skolen har tall i 2025-26, som er siste periode for grunnskolepoeng, men ingen elever og ingen tall i 2026-27.
        self.assertFalse((self.ut / "skole" / f"{NEDLAGT_I_FJOR}.json").exists())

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
        self.assertEqual(r["2022-23"], ("u", None))                        # ugyldig med råverdi 0, skolen hadde trinnet
        self.assertEqual(r["2023-24"], ("u", None))                        # ugyldig ellers
        self.assertEqual(r["2024-25"], (None, None))                       # ingen linje, skolen hadde trinnet
        self.assertEqual(r["2025-26"], (40.0, 100))                        # tall

    def test_g_naar_linjen_mangler_og_elevtallet_viser_at_trinnet_ikke_fantes(self):
        r = rader(self.skole(U(2))["tall"]["gsp|10"]["s"])
        self.assertEqual(r["2024-25"], ("g", None))
        self.assertEqual(r["2025-26"], (41.0, 100))

    def test_g_ogsaa_naar_linjen_er_tom_og_elevtallet_viser_at_trinnet_ikke_fantes(self):
        r = rader(self.skole(U(3))["tall"]["gsp|10"]["s"])
        self.assertEqual(r["2024-25"], ("g", None))                        # tom linje, ingen elever på 10. trinn
        self.assertEqual(r["2025-26"], (42.0, 100))
        # Uten elevtall for perioden vet vi ikke om skolen hadde trinnet: cellen står som ikke publisert.
        r = rader(self.skole(BARE_TALL)["tall"]["gsp|10"]["s"])
        self.assertEqual(r["2023-24"], (None, None))
        self.assertEqual(r["2022-23"], (None, None))                       # ingen linje og ikke elevtall

    def test_skolens_elevtall_paa_et_trinn_den_ikke_har_er_g(self):
        d = self.skole(U(2))
        self.assertEqual(rader(d["tall"]["elever|10"]["s"])["2024-25"], ("g", None))
        self.assertEqual(rader(d["tall"]["elever|10"]["s"])["2025-26"], (100, None))
        self.assertEqual(rader(d["tall"]["elever|alle"]["s"])["2024-25"], (230, None))
        # Tallet 0 står bare der skolen har tall eller skjermet tall for trinnet samme år: U07 og V01 (Elevundersøkelsen)
        # og B01 (skjermet mobbetall på 7. trinn).
        nuller = [(sti, nid, p) for sti, data in alle_filer(self.ut).items() if sti.startswith("skole/")
                  for nid, post in json.loads(data)["tall"].items() if nid.startswith(("elever|", "velever|")) and not nid.endswith("alle")
                  for p, c, _ in post["s"] if regler.er_tall(c) and c == 0]
        self.assertEqual(nuller, [(f"skole/{U(7)}.json", "elever|10", "2024-25"), (f"skole/{B01}.json", "elever|7", "2025-26"),
                                  (f"skole/{V01}.json", "velever|vg1", "2022-23")])

    def test_g_settes_ikke_naar_skolen_har_tall_for_trinnet_samme_periode(self):
        d = self.skole(U(7))["tall"]
        self.assertEqual(rader(d["eu.trivsel|10"]["s"])["2024-25"], (4.0, 100))
        self.assertEqual(rader(d["elever|10"]["s"])["2024-25"], (0, None))         # kildens 0, ikke «skolen har ikke trinnet»
        self.assertEqual(rader(d["gsp|10"]["s"])["2024-25"], (None, None))         # tom linje: ikke publisert

    def test_samme_g_regel_for_videregaaende(self):
        r = rader(self.skole(V01)["tall"]["velever|vg1"]["s"])
        self.assertEqual(r["2021-22"], ("g", None))                                # 0 elever i kilden, ingen andre tall for Vg1
        self.assertEqual(r["2022-23"], (0, None))                                  # trivsel på Vg1 er skjermet det året
        self.assertEqual(r["2023-24"], (100, None))

    def test_tom_verdi_med_skjermet_antall_vises_som_skjermet(self):
        r = rader(self.skole(U(10))["tall"]["np.lesing|8"]["s"])
        self.assertEqual(r["2024-25"], ("s", None))

    def test_laerertetthet_null_i_kilden(self):
        # Skolen hadde elever: tallet i kilden er åpenbart feil. Skolen hadde ingen elever: «g».
        # Uten elevtall for perioden: ikke publisert.
        self.assertEqual(rader(self.skole(U(2))["tall"]["laerertetthet|alle"]["s"])[GS_SISTE], ("u", None))
        self.assertEqual(rader(self.skole(U(4))["tall"]["laerertetthet|alle"]["s"])["2021-22"], ("g", None))
        self.assertEqual(rader(self.skole(BARE_TALL)["tall"]["laerertetthet|alle"]["s"])["2022-23"], (None, None))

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

    def test_andeler_med_under_5_i_nevneren_vises_ikke(self):
        # Antallet i kilden er nevneren: 4 lærere gir «x», 5 gir tallet.
        self.assertEqual(self.skole(U(1))["tall"]["laerere.andel|alle"]["s"][-1], [GS_SISTE, "x", None])
        self.assertEqual(self.skole(U(2))["tall"]["laerere.andel|alle"]["s"][-1], [GS_SISTE, 20.0, 5])
        k = rader(les(self.ut, "kommune/0301.json")["tall"]["laerere.andel|alle"]["s"])
        self.assertEqual((k["2021-22"], k[GS_SISTE]), (("x", None), (6.0, 400)))
        # Kilden oppgir ikke nevneren: elevtallet på trinnet samme skoleår brukes.
        r = rader(self.skole(U(5))["tall"]["np.lesing.fritatt|8"]["s"])
        self.assertEqual((r["2021-22"], r["2022-23"]), (("x", None), (2.5, None)))
        r = rader(self.skole(U(6))["tall"]["eu.deltakelse|10"]["s"])
        self.assertEqual((r["2021-22"], r["2022-23"]), (("x", None), (85.0, None)))
        # Er nevneren ukjent, vises tallet.
        self.assertEqual(rader(self.skole(BARE_TALL)["tall"]["np.lesing.fritatt|8"]["s"])["2022-23"], (50.0, None))

    def test_faa_gjelder_elever_og_svar_og_ikke_laerere(self):
        self.assertEqual(self.skole(U(3))["tall"]["laerere.andel|alle"]["s"][-1], [GS_SISTE, 20.0, 19])
        self.assertFalse(self.skole(U(3))["tall"]["laerere.andel|alle"]["faa"])
        self.assertTrue(self.skole(U(5))["tall"]["eu.trivsel|10"]["faa"])

    def test_mobbing_foer_2023_24_vises_ikke_for_skoler_og_kommuner(self):
        for orgnr in (U(1), U(2)):                                         # med og uten linje i 2022-23
            r = rader(self.skole(orgnr)["tall"]["eu.mobbing|10"]["s"])
            self.assertEqual([r[p] for p in GS_PERIODER[:3]], [("x", None)] * 3, orgnr)
            self.assertEqual(r["2023-24"], (5.0, 100))
        k = rader(les(self.ut, "kommune/0301.json")["tall"]["eu.mobbing|10"]["s"])
        self.assertEqual((k["2022-23"], k["2023-24"]), (("x", None), (6.0, 5000)))
        f = rader(les(self.ut, "fylke/03.json")["tall"]["eu.mobbing|10"]["s"])
        self.assertEqual((f["2022-23"], f["2023-24"]), (("x", None), (6.0, 5000)))    # Oslo fylke er bare Oslo kommune
        f = rader(les(self.ut, "fylke/50.json")["tall"]["eu.mobbing|10"]["s"])
        self.assertEqual(f["2022-23"], (7.0, 1100))                        # et fylke med flere kommuner vises for alle år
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
        self.assertEqual(self.skole(U(2))["tall"]["laerertetthet|alle"]["s"][-1], [GS_SISTE, "u", None])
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
        self.assertEqual([self.nv(nr, "eu.mobbing|10") for nr in range(1, 10)],
                         [("over", False), ("som", False), ("som", False), ("under", False), (None, True),
                          ("under", False), ("som", False), (None, False), ("over", False)])
        # U09 har 6,96 i kilden. Filen viser 7,0, og nivået er regnet av det som vises.
        self.assertEqual(self.skole(U(9))["tall"]["eu.mobbing|10"]["s"][-1], [GS_SISTE, 7.0, 10000])

    def test_intervall(self):
        self.assertEqual([self.nv(nr, "np.lesing|8") for nr in range(1, 8)],
                         [("over", False), ("som", False), ("under", False), ("som", False), (None, True),
                          (None, False), ("som", False)])
        self.assertEqual(self.skole(U(1))["tall"]["np.lesing|8"]["iv"], [50.1, 55.9])
        self.assertEqual(self.skole(U(7))["tall"]["np.lesing|8"]["iv"], [50.0, 56.0])   # 50,04 i kilden: «som», ikke «over»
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
        # Oslo er alene i KOSTRA-gruppe 13. Setningen sier det, og later ikke som det er en sammenligning med andre kommuner.
        self.assertEqual(like["regel"], "Skoler med ungdomstrinn og 300 elever eller flere, i Oslo, som er eneste kommune "
                                        "i KOSTRA-gruppe 13 hos Statistisk sentralbyrå")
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

    def test_skoler_lenger_unna_enn_50_km_er_ikke_i_naerheten(self):
        with tempfile.TemporaryDirectory() as tmp:
            v = grunnverden(tmp)
            for skole in v.skoler:
                skole["pos"] = {U(1): [60.0, 10.7], U(2): [60.44, 10.7], U(3): [60.46, 10.7]}.get(skole["orgnr"])
            v.skriv()
            kode, ut, feil = v.bygg()
            self.assertEqual(kode, 0, feil)
            # 0,44 breddegrader er 48,9 km, og 0,46 er 51,1 km.
            self.assertEqual(les(ut, f"skole/{U(1)}.json")["naer"], [[U(2), "Ungdomsskole 02", 48.9]])
            self.assertEqual(les(ut, f"skole/{U(3)}.json")["naer"], [[U(2), "Ungdomsskole 02", 2.2]])
            r = last_sjekk_data().sjekk(ut, v.rot / "oppsett", mellomlager=v.rot / "mellomlager")
            self.assertNotIn("naer", r.brudd)

    def test_noen_faa_elever_paa_ungdomstrinnet_gir_ikke_gruppen(self):
        with tempfile.TemporaryDirectory() as tmp:
            v = grunnverden(tmp)
            v.elevtall(B01, {"1": 40, "2": 40, "8": 4})            # 4 av 84: ikke ungdomsskole
            v.linje(B01, "np.lesing", "8", GS_SISTE, 50, n=4)
            v.elevtall(S01, {"5": 8, "8": 4})                      # 4 av 12: en liten fådelt skole
            v.skriv()
            kode, ut, feil = v.bygg()
            self.assertEqual(kode, 0, feil)
            d = les(ut, f"skole/{B01}.json")
            self.assertEqual((d["grupper"], d["elever"]["trinn"]), (["b"], {"1": 40, "2": 40, "8": 4}))
            self.assertNotIn("np.lesing|8", d["tall"])
            self.assertEqual([p["trinn"] for p in d["bidrag"]], ["1-4"])
            self.assertNotIn(B01, [rad[0] for rad in les(ut, "liste/u.json")["skoler"]])
            self.assertEqual(les(ut, f"skole/{S01}.json")["grupper"], ["b", "u"])
            self.assertIn(f"| {B01} | Barneskolen | Ungdomstrinn (u) | 4 | 84 |", (v.rot / "ut.md").read_text(encoding="utf-8"))
            r = last_sjekk_data().sjekk(ut, v.rot / "oppsett", mellomlager=v.rot / "mellomlager")
            self.assertNotIn("samsvar", r.brudd)


class TestSkolebidrag(MedBygg):
    def post(self, orgnr):
        poster = self.skole(orgnr)["bidrag"]
        self.assertEqual([p["trinn"] for p in poster], ["8-10"])
        return poster[0]

    def test_status_paa_begge_sider_av_null(self):
        self.assertEqual([self.post(U(nr))["status"] for nr in range(1, 6)], ["over", "som", "som", "under", "over"])

    def test_status_foelger_grensene_slik_de_vises(self):
        p = self.post(U(7))                                    # 0,04 til 1,0 i kilden
        self.assertEqual((p["status"], p["lav"], p["hoy"]), ("som", 0.0, 1.0))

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
        self.assertEqual(ford["kommune"], [2, 3, 1, 6])         # tolv skoler i Oslo har elever på 8.–10. trinn
        self.assertEqual(ford["fylke"], [2, 3, 1, 6])
        self.assertEqual(ford["land"], [2, 3, 1, 11])           # fire i Trondheim og én på Svalbard i tillegg
        self.assertEqual(ford["like"], [2, 3, 1, 4])            # de ti store ungdomsskolene i Oslo
        self.assertEqual(les(self.ut, "land.json")["bidragFordeling"],
                         {"1-4": [0, 0, 0, 1], "5-7": [0, 0, 0, 0], "8-10": [2, 3, 1, 11]})
        self.assertEqual(self.skole(B01)["bidrag"][0]["status"], "ikke_beregnet")
        self.assertEqual([p["trinn"] for p in self.skole(B01)["bidrag"]], ["1-4"])

    def test_omraadene_har_egne_tall_for_utvalgene(self):
        land = les(self.ut, "land.json")["bidrag"]
        self.assertEqual([(p["trinn"], p["utvalg"], p["status"], p["v"], p["lav"], p["hoy"], p["n"]) for p in land],
                         [("1-4", "off", "som", 0.0, -0.2, 0.2, 9000), ("5-7", "off", "som", 0.0, -0.2, 0.2, 9000),
                          ("8-10", "off", "som", 0.0, -0.3, 0.4, 5527), ("8-10", "priv", "som", 0.2, -0.1, 0.6, 5527)])
        self.assertEqual(len(land[0]["historikk"]), 2)
        kommune = les(self.ut, "kommune/0301.json")["bidrag"]
        self.assertEqual([(p["utvalg"], p["status"], p["v"]) for p in kommune], [("off", "over", 1.0)])
        self.assertEqual(kommune[0]["historikk"], [["2023+2024", "under", -0.5, -0.8, -0.2, 11000]])
        fylke = les(self.ut, "fylke/03.json")["bidrag"]
        self.assertEqual([(p["utvalg"], p["status"]) for p in fylke], [("priv", "som")])
        self.assertEqual(self.meta["bidrag"]["perioder"], {t: BIDRAGPERIODER for t in ("1-4", "5-7", "8-10")})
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
        self.assertEqual(ris["t"]["eu.trivsel|10"], [GS_SISTE, 4.3, 25])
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
        self.assertEqual(rad, [U(1), "Ungdomsskole 01", "0301", "O", 330, [4.3, 53, 40.0, 16.13], [25, 100, 100, None]])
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

    def test_tom_linje_under_dagens_nummer_regnes_som_ingen_linje(self):
        r = rader(les(self.ut, "kommune/5006.json")["tall"]["np.lesing|8"]["s"])
        self.assertEqual(r["2023-24"], (48, 190))              # dagens nummer har tom linje: tallet under 1702 brukes
        self.assertEqual(r["2024-25"], ("s", None))            # dagens nummer har skjermet tall: det vinner over tallet
        self.assertEqual(r["2025-26"], ("s", None))            # dagens er tom, det gamle er skjermet: skjermet
        self.assertEqual(r["2026-27"], (51, 190))              # dagens nummer har tall: det vinner
        rapport = (self.verden.rot / "ut.md").read_text(encoding="utf-8")
        self.assertIn("Av dem flyttet over en tom linje under dagens nummer: 2 for kommuner", rapport)

    def test_tom_linje_under_et_nyere_gammelt_nummer_skjuler_ikke_tallet_under_et_eldre(self):
        r = rader(les(self.ut, "kommune/5006.json")["tall"]["np.lesing|8"]["s"])
        self.assertEqual(r["2022-23"], (45, 180))              # 5004 har tom linje, 1702 har tallet

    def test_skole_med_grunnskole_og_videregaaende_har_begge_elevtall_i_tabellen(self):
        skoler = {s["orgnr"]: s for s in les(self.ut, "kommune/0301.json")["skoler"]}
        rad = skoler[K01]
        self.assertEqual((rad["elever"], rad["eleverVgs"]), (90, 100))
        self.assertEqual(list(rad), ["orgnr", "navn", "grupper", "eierform", "egen", "elever", "eleverVgs", "bidrag", "t"])
        self.assertNotIn("eleverVgs", skoler[U(1)])            # bare grunnskole
        self.assertNotIn("eleverVgs", skoler[V01])             # bare videregående: «elever» er elevtallet der
        self.assertEqual(skoler[V01]["elever"], 270)
        fylke = {s["orgnr"]: s for s in les(self.ut, "fylke/03.json")["skoler"]}
        self.assertEqual(fylke[K01]["eleverVgs"], 100)


class TestSkjerming(MedBygg):
    """Tall som ikke vises fordi de ville latt leseren regne ut et skjermet tall (beslutningene punkt 5)."""

    def kommune(self, nr, nokkel):
        return rader(les(self.ut, f"kommune/{nr}.json")["tall"][nokkel]["s"])

    def fylke(self, nr, nokkel):
        return rader(les(self.ut, f"fylke/{nr}.json")["tall"][nokkel]["s"])

    def test_kommunetallet_vises_ikke_naar_noeyaktig_en_skole_er_skjermet(self):
        k = self.kommune("0301", "eu.trivsel|10")
        self.assertEqual(rader(self.skole(U(8))["tall"]["eu.trivsel|10"]["s"])[GS_SISTE], ("s", None))
        self.assertEqual(k[GS_SISTE], ("x", None))             # U08 er den eneste skjermede: tallet kunne regnes ut
        self.assertEqual(k["2020-21"], ("x", None))            # U09
        self.assertEqual(k["2025-26"], (4.1, 5000))            # ingen skjermet
        self.assertEqual(k["2021-22"], (4.1, 5000))
        f = self.fylke("03", "eu.trivsel|10")
        self.assertEqual((f[GS_SISTE], f["2025-26"]), (("x", None), (4.1, 5000)))

    def test_to_skjermede_skoler_stenger_ikke_kommunetallet(self):
        k = self.kommune("0301", "gsp|10")
        self.assertEqual(k["2020-21"], ("x", None))            # bare U01 er skjermet
        self.assertEqual(k["2023-24"], (43.0, 1000))           # U09 og U10 er skjermet: ingen av dem kan regnes ut
        self.assertEqual(k["2025-26"], (43.0, 1000))

    def test_kommunetallet_vises_naar_en_skole_og_en_enhet_uten_side_er_skjermet(self):
        # I 2022-23 er U09 den eneste skolen med side som er skjermet, men enheten uten side er det også.
        self.assertEqual(rader(self.skole(U(9))["tall"]["eu.trivsel|10"]["s"])["2022-23"], ("s", None))
        self.assertEqual(self.kommune("0301", "eu.trivsel|10")["2022-23"], (4.1, 5000))
        self.assertEqual(self.fylke("03", "eu.trivsel|10")["2022-23"], (4.1, 5000))

    def test_en_skjermet_enhet_uten_side_teller_ogsaa(self):
        # Enheten i utelat.json har ingen side, men tallet dens ligger i kommunens tall og er skjermet.
        self.assertFalse((self.ut / "skole" / f"{UTELATT}.json").exists())
        self.assertEqual(self.kommune("0301", "eu.trivsel|10")["2024-25"], ("x", None))
        self.assertEqual(self.fylke("03", "eu.trivsel|10")["2024-25"], ("x", None))

    def test_fylkestallet_vises_ikke_naar_noeyaktig_en_kommune_er_lukket(self):
        self.assertEqual(self.kommune("5006", "eu.trivsel|10")["2024-25"], ("s", None))
        self.assertEqual(self.kommune("5001", "eu.trivsel|10")["2024-25"], (4.3, 900))
        f = self.fylke("50", "eu.trivsel|10")
        self.assertEqual(f["2024-25"], ("x", None))            # fylket minus Trondheim ville gitt Steinkjer
        self.assertEqual(f["2025-26"], (4.4, 1100))            # begge kommunene er skjermet: ingen kan regnes ut
        self.assertEqual(f["2023-24"], (4.4, 1100))

    def test_landstallet_vises_alltid(self):
        land = rader(les(self.ut, "land.json")["tall"]["eu.trivsel|10"]["s"])
        self.assertTrue(all(regler.er_tall(c) for c, _ in land.values()))

    def test_svarprosenten_vises_ikke_ved_siden_av_bare_skjermede_tall(self):
        r = rader(self.skole(U(8))["tall"]["eu.deltakelse|10"]["s"])
        self.assertEqual(r[GS_SISTE], ("x", None))             # trivsel og mobbing er skjermet i siste periode
        self.assertEqual(r["2025-26"], (85.0, None))           # trivsel står åpent med antall svar
        r = rader(self.skole(U(9))["tall"]["eu.deltakelse|10"]["s"])
        self.assertEqual(r["2020-21"], ("x", None))            # trivsel er skjermet, mobbetallet vises ikke det året
        self.assertEqual(r["2021-22"], (85.0, None))
        self.assertEqual(rader(self.skole(U(1))["tall"]["eu.deltakelse|10"]["s"])[GS_SISTE], (85.0, None))

    def test_svarprosenten_for_kommunen_foelger_samme_regel(self):
        k = self.kommune("0301", "eu.deltakelse|10")
        self.assertEqual(k[GS_SISTE], ("x", None))             # trivsel og mobbing for kommunen er begge skjult
        self.assertEqual(k["2025-26"], (84.0, None))
        self.assertEqual(k["2024-25"], (84.0, None))           # trivsel er skjult, men mobbetallet viser antall svar
        self.assertEqual(k["2020-21"], ("x", None))            # trivsel er skjult, og mobbetallet vises ikke det året
        f = self.fylke("03", "eu.deltakelse|10")
        self.assertEqual((f[GS_SISTE], f["2020-21"]), (("x", None), ("x", None)))
        self.assertEqual(f["2025-26"], (84.0, None))

    def test_svarprosenten_for_omraadet_skjules_naar_noeyaktig_en_skole_har_skjult_svarprosent(self):
        # 2023-24: kommunen viser både trivsel og mobbing med antall, men bare U09 har skjult svarprosent.
        k = self.kommune("0301", "eu.trivsel|10")
        self.assertEqual(k["2023-24"], (4.1, 5000))
        self.assertEqual(rader(self.skole(U(9))["tall"]["eu.deltakelse|10"]["s"])["2023-24"], ("x", None))
        self.assertEqual(rader(self.skole(U(10))["tall"]["eu.deltakelse|10"]["s"])["2023-24"], (85.0, None))
        self.assertEqual(self.kommune("0301", "eu.deltakelse|10")["2023-24"], ("x", None))
        self.assertEqual(self.fylke("03", "eu.deltakelse|10")["2023-24"], ("x", None))
        # 2021-22: U06 har skjult svarprosent fordi trinnet hadde 4 elever. Den regnes likt.
        self.assertEqual(self.kommune("0301", "eu.deltakelse|10")["2021-22"], ("x", None))

    def test_to_skoler_med_skjult_svarprosent_stenger_ikke_omraadets(self):
        with tempfile.TemporaryDirectory() as tmp:
            v = grunnverden(tmp)
            v.linje(U(10), "eu.mobbing", "10", "2023-24", st="skjermet", nst="skjermet")
            v.skriv()
            kode, ut, feil = v.bygg()
            self.assertEqual(kode, 0, feil)
            self.assertEqual(rader(les(ut, "kommune/0301.json")["tall"]["eu.deltakelse|10"]["s"])["2023-24"], (84.0, None))

    def test_forbeholdet_staar_ved_indikatorene_det_gjelder(self):
        ind = self.meta["ind"]
        self.assertIn(bygg_data.FORBEHOLD_UTLEDBAR, ind["eu.trivsel"]["forbehold"])
        self.assertIn(bygg_data.FORBEHOLD_VIA_KOMMUNE, ind["eu.trivsel"]["forbehold"])
        self.assertNotIn(bygg_data.FORBEHOLD_VIA_KOMMUNE, ind["gsp"]["forbehold"])
        self.assertIn(bygg_data.FORBEHOLD_FAA_PERSONER, ind["laerere.andel"]["forbehold"])
        self.assertNotIn(bygg_data.FORBEHOLD_FAA_PAA_TRINNET, ind["laerere.andel"]["forbehold"])
        self.assertIn(bygg_data.FORBEHOLD_FAA_PAA_TRINNET, ind["np.lesing.fritatt"]["forbehold"])
        self.assertNotIn(bygg_data.FORBEHOLD_FAA_PERSONER, ind["eu.mobbing"]["forbehold"])
        self.assertIn(bygg_data.FORBEHOLD_MOBBING.format(fra="2023-24"), ind["eu.mobbing"]["forbehold"])
        self.assertIn(bygg_data.FORBEHOLD_UTLEDBAR, ind["gsp"]["forbehold"])
        self.assertNotIn(bygg_data.FORBEHOLD_UTLEDBAR, ind["laerertetthet"]["forbehold"])
        self.assertIn(bygg_data.FORBEHOLD_SVARPROSENT, ind["eu.deltakelse"]["forbehold"])
        self.assertNotIn(bygg_data.FORBEHOLD_SVARPROSENT, ind["eu.trivsel"]["forbehold"])

    def test_hver_celle_som_er_x_har_et_forbehold_som_forklarer_den(self):
        egne = {bygg_data.FORBEHOLD_UTLEDBAR, bygg_data.FORBEHOLD_VIA_KOMMUNE, bygg_data.FORBEHOLD_SVARPROSENT,
                bygg_data.FORBEHOLD_FAA_PERSONER, bygg_data.FORBEHOLD_FAA_PAA_TRINNET,
                bygg_data.FORBEHOLD_MOBBING.format(fra="2023-24")}
        med_x = {nid.split("|")[0] for sti, data in alle_filer(self.ut).items() if sti.split("/")[0] in ("skole", "kommune", "fylke")
                 for nid, post in json.loads(data)["tall"].items() if any(r[1] == "x" for r in post["s"])}
        med_forbehold = {ind for ind, post in self.meta["ind"].items() if egne & set(post["forbehold"])}
        self.assertEqual(med_x, med_forbehold)
        self.assertEqual(med_x, {"eu.trivsel", "eu.mobbing", "eu.deltakelse", "np.lesing.fritatt", "gsp", "laerere.andel"})

    def test_rapporten_teller_cellene_som_ikke_vises(self):
        rapport = (self.verden.rot / "ut.md").read_text(encoding="utf-8")
        self.assertIn("## Tall som ikke vises fordi de ville røpet et skjermet tall", rapport)
        self.assertIn("| eu.trivsel | 3 | 3 |", rapport)       # 2020-21, 2024-25 og 2026-27, for kommunen og fylket
        # Trøndelag 2024-25 for trivsel.
        self.assertIn("nøyaktig én kommune i fylket har en celle som er skjermet, eller skjult av denne grunnen, for nøkkelen og "
                      "perioden: 1 celler (eu.trivsel 1)", rapport)
        self.assertIn("| laerere.andel | 1 | 1 | 0 |", rapport)
        self.assertIn("## Dekning i siste periode", rapport)
        self.assertIn("| eu.trivsel/10 | 2026-27 | 9 | 2025-26 | 10 |", rapport)


class TestMeta(MedBygg):
    def test_versjonen_er_sha256_over_alle_filene_i_sortert_rekkefoelge(self):
        self.assertEqual(self.meta["versjon"], versjon_av(alle_filer(self.ut)))

    def test_versjonen_endres_naar_bare_meta_endres(self):
        # Samme tall, men ny tekst fra eieren. Bare meta.json blir en annen, og versjonen må følge med, siden
        # sidene bruker den i adressene.
        with tempfile.TemporaryDirectory() as tmp:
            v = grunnverden(tmp)
            v.eier["bunntekst"] = "Ny tekst nederst på sidene."
            v.skriv()
            kode, ut, feil = v.bygg()
            self.assertEqual(kode, 0, feil)
            ny, gammel = alle_filer(ut), alle_filer(self.ut)
            self.assertEqual([sti for sti in ny if ny[sti] != gammel[sti]], ["meta.json"])
            self.assertNotEqual(json.loads(ny["meta.json"])["versjon"], self.meta["versjon"])

    def test_kildene_har_dato_fra_manifestene_og_nyeste_dato_staar_oeverst(self):
        self.assertEqual([(k["id"], k["hentet"]) for k in self.meta["kilder"]],
                         [("nsr", "2026-12-24"), ("eu", "2026-12-25"), ("sb", "2026-12-22"), ("kommuner", "2026-12-23")])
        self.assertEqual(self.meta["hentet"], "2026-12-25")
        self.assertEqual(self.meta["kilder"][0]["versjon"], "2026-12-24T00:00:00+00:00")

    def test_perioder_og_siste_gjelder_landstallet(self):
        with tempfile.TemporaryDirectory() as tmp:
            v = grunnverden(tmp)
            v.linje("I", "gsp", "10", "2021-22")                           # landet mangler tall én periode
            v.skriv()
            kode, ut, feil = v.bygg()
            self.assertEqual(kode, 0, feil)
            meta = les(ut, "meta.json")
            self.assertEqual(meta["ind"]["gsp"]["perioder"]["10"], [p for p in VGS_PERIODER if p != "2021-22"])
            self.assertEqual(meta["ind"]["gsp"]["siste"], {"10": VGS_SISTE})
            self.assertEqual([r[0] for r in les(ut, f"skole/{U(3)}.json")["tall"]["gsp|10"]["s"]],
                             [p for p in VGS_PERIODER if p != "2021-22"])

    def test_forbehold_som_nevner_en_enhet_uten_side_tas_ikke_med(self):
        self.assertEqual(self.meta["ind"]["gsp"]["forbehold"], ["Konstruert forbehold.", f"Tallet for {U(1)} er rettet i kilden.",
                                                                bygg_data.FORBEHOLD_UTLEDBAR])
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

    def test_stopper_naar_oppsettet_setter_en_variant_under_feil_gruppe(self):
        # 10. trinn hører til ungdomstrinnet og kan ikke stå under barnetrinnet i oppsettet.
        self.verden.indikatorer["gsp"] = (1, None, True, {"b": {"hoved": ["10"]}}, VGS_PERIODER, 42.0)
        self.stopper("hører til gruppen u")

    def test_stopper_naar_landet_mangler_skolebidrag_for_en_trinngruppe(self):
        for p in BIDRAGPERIODER:
            self.verden.fjern("I", "bidrag", "1-4", p, utvalg="off")
        self.stopper("landet mangler skolebidrag for offentlige skoler i trinngruppen 1-4")

    def test_stopper_naar_siste_periode_har_langt_faerre_skoler_med_tall(self):
        # Landstallet for det nye året er kommet, men skoletallene mangler for åtte av ti skoler.
        for nr in range(3, 11):
            self.verden.fjern(U(nr), "eu.trivsel", "10", GS_SISTE)
        gammel = bygg_data.DEKNING_MINST
        bygg_data.DEKNING_MINST = 5                            # den lille verdenen har ti skoler, ikke tjue
        try:
            self.stopper("eu.trivsel|10: 2 skoler med tall i 2026-27 mot 10 i 2025-26")
        finally:
            bygg_data.DEKNING_MINST = gammel

    def test_stopper_ikke_paa_dekningen_i_grunnverdenen(self):
        gammel = bygg_data.DEKNING_MINST
        bygg_data.DEKNING_MINST = 5
        try:
            self.verden.skriv()
            kode, ut, feil = self.verden.bygg()
            self.assertEqual(kode, 0, feil)
        finally:
            bygg_data.DEKNING_MINST = gammel

    def test_stopper_naar_elevtallet_er_skjermet(self):
        # Et skjermet elevtall kan ikke leses som «ingen elever på trinnet».
        self.verden.linje(U(1), "elever", "9", GS_SISTE, st="skjermet", nst="skjermet")
        self.stopper("elevtallet i siste elevtall er skjermet eller ugyldig")

    def test_stopper_naar_elevtallet_for_et_program_er_skjermet(self):
        self.verden.linje(V01, "velever.prog.sfb", "alle", VGS_SISTE, st="skjermet", nst="skjermet")
        self.stopper("programprofilen kan ikke avgjøres")

    def test_stopper_paa_tall_i_siste_periode_under_en_ukjent_kommunekode(self):
        self.verden.linje("K9998", "eu.trivsel", "10", GS_SISTE, 4.0, n=100, sd=0.5)
        self.stopper("områdekode registeret ikke kjenner: K9998 (eu.trivsel|10 2026-27)")

    def test_eldre_linjer_under_en_ukjent_kommunekode_telles_i_rapporten(self):
        self.verden.linje("K9998", "eu.trivsel", "10", "2021-22", 4.0, n=100, sd=0.5)
        self.verden.linje("K9998", "eu.trivsel", "10", "2022-23")
        self.verden.skriv()
        kode, ut, feil = self.verden.bygg()
        self.assertEqual(kode, 0, feil)
        rapport = (self.verden.rot / "ut.md").read_text(encoding="utf-8")
        self.assertIn("2 linjer under 1 koder, hvorav 1 tall", rapport)
        self.assertIn("Kodene: K9998.", rapport)

    def test_stopper_naar_ingen_indikator_er_kjent_som_mobbetall(self):
        # Indikatoren har fått nytt navn, og ingenting sier lenger at den er et mobbetall.
        self.verden.bytt_navn("eu.mobbing", "eu.krenkelser")
        self.stopper("ingen indikator i oppsettet er kjent som mobbetall")

    def test_mobberegelen_foelger_indikatoren_naar_den_bytter_navn(self):
        # Ny id, men korttekst som sier at det er mobbing: eldre tall vises fortsatt ikke.
        self.verden.bytt_navn("eu.mobbing", "eu.krenkelser")
        self.verden.kort["eu.krenkelser"] = "Mobbing på skolen"
        self.verden.skriv()
        kode, ut, feil = self.verden.bygg()
        self.assertEqual(kode, 0, feil)
        r = rader(les(ut, f"skole/{U(1)}.json")["tall"]["eu.krenkelser|10"]["s"])
        self.assertEqual([r[p] for p in GS_PERIODER[:4]], [("x", None)] * 3 + [(5.0, 100)])
        k = rader(les(ut, "kommune/0301.json")["tall"]["eu.krenkelser|10"]["s"])
        self.assertEqual((k["2022-23"], k["2023-24"]), (("x", None), (6.0, 5000)))
        r = last_sjekk_data().sjekk(ut, self.verden.rot / "oppsett", mellomlager=self.verden.rot / "mellomlager")
        self.assertNotIn("mobbing-x", r.brudd)

    def test_vis_fra_i_oppsettet_styrer_hvilke_perioder_som_vises(self):
        self.verden.vis_fra["eu.trivsel"] = "2022-23"
        self.verden.skriv()
        kode, ut, feil = self.verden.bygg()
        self.assertEqual(kode, 0, feil)
        r = rader(les(ut, f"skole/{U(2)}.json")["tall"]["eu.trivsel|10"]["s"])
        self.assertEqual([r[p] for p in GS_PERIODER[:3]], [("x", None), ("x", None), (4.0, 100)])
        # Oslo fylke består av én kommune og følger kommunen. Trøndelag vises for alle år kilden har tall.
        self.assertEqual(rader(les(ut, "fylke/03.json")["tall"]["eu.trivsel|10"]["s"])["2021-22"], ("x", None))
        self.assertEqual(rader(les(ut, "land.json")["tall"]["eu.trivsel|10"]["s"])["2021-22"], (4.0, 50000))
        self.assertIn(bygg_data.FORBEHOLD_VIS_FRA.format(fra="2022-23"), les(ut, "meta.json")["ind"]["eu.trivsel"]["forbehold"])

    def test_stopper_naar_vis_fra_ikke_er_et_skoleaar(self):
        self.verden.vis_fra["eu.trivsel"] = "høst 2022"
        self.stopper("«visFra» som ikke er et skoleår")

    def test_stopper_med_melding_naar_registeret_mangler_et_felt(self):
        del self.verden.skoler[0]["eierform"]
        self.stopper("en skole i register/skoler.json mangler feltet eierform: '900000001'")

    def test_stopper_med_melding_og_ikke_feilsporing_paa_uventede_feil(self):
        self.verden.kommuner[0]["kostragruppe"] = "13"         # skal være et objekt med kode og navn
        self.stopper("uventet feil i inndata eller oppsett (TypeError")

    def test_stopper_naar_en_kommune_mangler_kostragruppe_uten_aa_vaere_svalbard(self):
        self.verden.kommuner[2]["kostragruppe"] = None
        self.stopper("kommune 5001 Trondheim har ingen KOSTRA-gruppe")

    def test_stopper_paa_navn_som_ikke_ser_ut_som_en_skole(self):
        self.verden.skoler[0]["navn"] = "Kari Nordmann"
        self.stopper("en skole eller en organisasjon")
        self.setUp()
        self.verden.skoler[0]["eier"]["navn"] = "Ola Hansen"
        self.stopper("en skole eller en organisasjon")

    def test_stopper_paa_telefonnummer_skrevet_fire_og_fire(self):
        self.verden.skoler[0]["adr"]["gate"] = "Skoleveien 1, 2233 4455"
        self.stopper("telefonnumre")
        self.setUp()
        self.verden.skoler[0]["adr"]["gate"] = "Skoleveien 1, 22.33.44.55"
        self.stopper("telefonnumre")

    def test_en_nettadresse_med_aatte_siffer_er_ikke_et_telefonnummer(self):
        self.verden.skoler[0]["nett"] = "https://skole.example/side/22334455"
        self.verden.skriv()
        kode, ut, feil = self.verden.bygg()
        self.assertEqual(kode, 0, feil)

    def test_stopper_paa_oppdiktet_navn_inne_i_et_lengre_navn(self):
        self.verden.skoler[0]["navn"] = "Nye Havnes skole og barnehage"
        self.stopper("oppdiktet.json")

    def test_stopper_paa_tittel_foran_et_navn(self):
        self.verden.skoler[0]["adr"]["gate"] = "Rektor Hansen, Skoleveien 1"
        self.stopper("postadresser eller personledd")

    def test_skolene_i_tabellene_staar_i_norsk_alfabetisk_rekkefoelge(self):
        # Rekkefølgen er skrevet ut for hånd: æ, ø og å kommer sist, og store og små bokstaver sorteres likt.
        nye = {U(1): "Åsen skole", U(2): "Ørje skole", U(3): "Ærfugl skole", U(4): "aker skole", U(5): "A\u030arnes skole"}
        for skole in self.verden.skoler:
            skole["navn"] = nye.get(skole["orgnr"], skole["navn"])
        self.verden.skriv()
        kode, ut, feil = self.verden.bygg()
        self.assertEqual(kode, 0, feil)
        ventet = ["aker skole", "Barneskolen", "Kombinert skole", "Liten ungdomsskole", "Skole uten elever, med ferske tall",
                  "Ungdomsskole 06", "Ungdomsskole 07", "Ungdomsskole 08", "Ungdomsskole 09", "Ungdomsskole 10",
                  "Videregående skole", "Ærfugl skole", "Ørje skole", "A\u030arnes skole", "Åsen skole"]
        self.assertEqual([s["navn"] for s in les(ut, "kommune/0301.json")["skoler"]], ventet)
        self.assertEqual([s["navn"] for s in les(ut, "fylke/03.json")["skoler"]], ventet)
        i_listen = [rad[1] for rad in les(ut, "liste/u.json")["skoler"]]
        self.assertEqual([n for n in ventet if n in i_listen], [n for n in i_listen if n in ventet])

    def test_to_kommuner_med_samme_navn_gir_ikke_to_parenteser(self):
        self.verden.kommuner[3]["navn"] = "Trondheim"          # 5006 heter nå det samme som 5001
        self.verden.skriv()
        kode, ut, feil = self.verden.bygg()
        self.assertEqual(kode, 0, feil)
        like = les(ut, f"skole/{T01}.json")["like"]["u"]
        self.assertEqual(like["regel"], "Skoler med ungdomstrinn og 300 elever eller flere, i hele landet, fordi færre "
                                        "enn 10 slike skoler ligger i kommuner Statistisk sentralbyrå regner som "
                                        "sammenlignbare med Trondheim i Trøndelag (KOSTRA-gruppe 12)")
        for sti, data in alle_filer(ut).items():
            if sti.startswith("skole/"):
                for post in json.loads(data)["like"].values():
                    self.assertNotIn(") (", post["regel"], sti)
        # Der kommunen står alene som navn (i lister og i rapporten), har den fortsatt fylket i parentes.
        rapport = (self.verden.rot / "ut.md").read_text(encoding="utf-8")
        self.assertIn(f"| {P01} | Akademiet Ungdomsskole Trondheim | Trondheim (Trøndelag) |", rapport)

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
            # Kompakt JSON med nøklene i byggets rekkefølge og linjeskift til slutt: filen er lik seg selv skrevet på nytt.
            self.assertEqual(data, bygg_data.til_json(json.loads(data)), sti)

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


class TestFormkontroll(unittest.TestCase):
    """Formkontrollen får filer med én feil hver og skal si fra. Uten feil skal den tie."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        verden = grunnverden(cls._tmp.name)
        verden.skriv()
        cls.b = bygg_data.Bygg(verden.rot / "mellomlager", verden.rot / "oppsett", verden.rot / "raadata")
        cls.b.forbered()
        # Filene som tekst, i den rekkefølgen bygget lager dem, så hver prøve får sin egen kopi.
        cls.filer = {sti: json.dumps(obj, ensure_ascii=False) for sti, obj in cls.b.lag_filer()}

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def feil(self, sti=None, endre=None):
        form = data_kontroll.Formkontroll(self.b)
        for s, tekst in self.filer.items():
            obj = json.loads(tekst)
            if s == sti:
                endre(obj)
            form.fil(s, obj)
        return form.feil

    def krever(self, sti, endre, del_av_melding):
        feil = self.feil(sti, endre)
        self.assertTrue(any(f.startswith(sti + ":") and del_av_melding in f for f in feil),
                        (del_av_melding, feil[:5]))

    @staticmethod
    def sett(nokkel, periode, celle, n=None):
        def endre(d):
            for rad in d["tall"][nokkel]["s"]:
                if rad[0] == periode:
                    rad[1], rad[2] = celle, n
        return endre

    def test_filene_fra_bygget_har_ingen_feil(self):
        self.assertEqual(self.feil(), [])

    def test_kommunetall_som_roeper_en_skjermet_skole(self):
        self.krever("kommune/0301.json", self.sett("eu.trivsel|10", GS_SISTE, 4.1, 5000), "nøyaktig én skole i området")

    def test_fylkestall_som_roeper_en_skjermet_skole_eller_en_lukket_kommune(self):
        self.krever("fylke/03.json", self.sett("eu.trivsel|10", GS_SISTE, 4.1, 5000), "nøyaktig én skole i området")
        self.krever("fylke/50.json", self.sett("eu.trivsel|10", "2024-25", 4.4, 1100), "nøyaktig én kommune i fylket")

    def test_svarprosent_ved_siden_av_bare_skjermede_tall(self):
        self.krever(f"skole/{U(8)}.json", self.sett("eu.deltakelse|10", GS_SISTE, 80.0), "svarprosenten står åpent")
        self.krever("kommune/0301.json", self.sett("eu.deltakelse|10", GS_SISTE, 84.0), "svarprosenten står åpent")
        self.krever(f"skole/{U(1)}.json", self.sett("eu.deltakelse|10", GS_SISTE, "x"), "uten at regelen gir grunn")

    def test_x_der_regelen_ikke_tillater_det(self):
        self.krever(f"skole/{U(1)}.json", self.sett("gsp|10", "2025-26", "x"), "«x» står et sted regelen ikke tillater")
        self.krever("land.json", self.sett("eu.trivsel|10", GS_SISTE, "x"), "«x» står et sted regelen ikke tillater")

    def test_x_for_et_omraade_uten_grunn(self):
        # I 2022-23 er to enheter i Oslo skjermet, og i 2025-26 ingen: kildens tall skal stå.
        self.krever("kommune/0301.json", self.sett("eu.trivsel|10", "2022-23", "x"), "«x» uten grunn: 2 enheter")
        self.krever("fylke/50.json", self.sett("eu.trivsel|10", "2025-26", "x"), "«x» uten grunn: 0 enheter")

    def test_svarprosent_naar_noeyaktig_en_skole_har_skjult_sin(self):
        self.krever("kommune/0301.json", self.sett("eu.deltakelse|10", "2023-24", 84.0), "nøyaktig én skole i området har den som «x»")
        self.krever("fylke/03.json", self.sett("eu.deltakelse|10", "2023-24", 84.0), "nøyaktig én skole i området har den som «x»")
        self.krever("kommune/0301.json", self.sett("eu.deltakelse|10", "2025-26", "x"), "uten at regelen gir grunn")

    def test_andel_med_under_5_i_nevneren(self):
        self.krever(f"skole/{U(1)}.json", self.sett("laerere.andel|alle", GS_SISTE, 25.0, 4), "regnet av 4 personer")
        self.krever(f"skole/{U(2)}.json", self.sett("laerere.andel|alle", GS_SISTE, "x"), "nevneren er 5")
        self.krever(f"skole/{U(5)}.json", self.sett("np.lesing.fritatt|8", "2021-22", 25.0), "nevneren er 4")
        self.krever(f"skole/{U(6)}.json", self.sett("eu.deltakelse|10", "2021-22", 75.0), "regnet av 4 elever")
        self.krever("kommune/0301.json", self.sett("laerere.andel|alle", "2021-22", 25.0, 4), "regnet av 4 personer")

    def test_g_for_et_trinn_skolen_har_tall_for(self):
        self.krever(f"skole/{U(7)}.json", self.sett("elever|10", "2024-25", "g"), "skolen har tall eller skjermet tall")
        self.krever(f"skole/{V01}.json", self.sett("velever|vg1", "2022-23", "g"), "skolen har tall eller skjermet tall")
        self.krever(f"skole/{V01}.json", self.sett("velever|vg1", "2021-22", 0), "skulle vært «g»")

    def test_faa_paa_laerertall_og_naboer_over_50_km(self):
        def faa(d):
            d["tall"]["laerere.andel|alle"]["faa"] = True
        self.krever(f"skole/{U(3)}.json", faa, "teller elever eller svar")

        def langt(d):
            d["naer"][-1][2] = 50.1
        self.krever(f"skole/{U(3)}.json", langt, "over grensen på 50 km")

    def test_mobbetall_foer_2023_24_som_staar_aapent(self):
        self.krever("fylke/03.json", self.sett("eu.mobbing|10", "2021-22", 6.0, 5000), "skal være «x»")
        self.krever(f"skole/{U(1)}.json", self.sett("eu.mobbing|10", "2021-22", 5.0, 100), "skal være «x»")
        self.krever("kommune/0301.json", self.sett("eu.mobbing|10", "2021-22", 6.0, 5000), "skal være «x»")

    def test_antall_bak_en_celle_som_ikke_er_et_tall(self):
        self.krever(f"skole/{U(8)}.json", self.sett("eu.trivsel|10", GS_SISTE, "s", 4), "n skal være null")

    def test_laerertetthet_utenfor_1_til_40(self):
        self.krever(f"skole/{U(5)}.json", self.sett("laerertetthet|alle", GS_SISTE, 54.0), "utenfor 1–40")
        self.krever(f"skole/{U(5)}.json", self.sett("laerertetthet|alle", GS_SISTE, 0.5), "utenfor 1–40")

    def test_nivaaord_som_ikke_foelger_av_tallene_i_filen(self):
        def andel(d):
            d["tall"]["eu.mobbing|10"]["nv"] = "over"          # 6,9 mot landets 5,0 er under 2,0 prosentpoeng
        self.krever(f"skole/{U(2)}.json", andel, "gir 'som'")

        def intervall(d):
            d["tall"]["np.lesing|8"]["nv"] = "over"            # nedre grense 50,0 ligger ikke over landets 50
        self.krever(f"skole/{U(7)}.json", intervall, "gir 'som'")

        def snitt(d):
            d["tall"]["eu.trivsel|10"]["nv"] = "over"          # 4,2 mot landets 4,0 er under 0,3
        self.krever(f"skole/{U(2)}.json", snitt, "ikke minst 0,3")

    def test_status_for_skolebidrag_som_ikke_passer_med_grensene(self):
        def over_med_null(d):
            d["bidrag"][0]["status"] = "over"                  # U07 vises med 0,0 til 1,0
        self.krever(f"skole/{U(7)}.json", over_med_null, "passer ikke med intervallet")

        def under_med_null(d):
            d["bidrag"][0]["status"] = "under"                 # U03 vises med −1,0 til 0,0
        self.krever(f"skole/{U(3)}.json", under_med_null, "passer ikke med intervallet")

    def test_skolen_mangler_en_post_den_skal_ha(self):
        def uten_bidrag(d):
            d["bidrag"] = []
        self.krever(f"skole/{U(6)}.json", uten_bidrag, "én post for hver trinngruppe skolen har")

        def uten_tall(d):
            del d["tall"]["gsp|10"]
        self.krever(f"skole/{U(6)}.json", uten_tall, "en post for hvert tall skolen har linjer for")

    def test_egen_som_ikke_foelger_eierens_moenster(self):
        def snu(d):
            d["egen"] = not d["egen"]
        self.krever(f"skole/{U(1)}.json", snu, "mønsteret i oppsett/eier.json")
        self.krever(f"skole/{P01}.json", snu, "mønsteret i oppsett/eier.json")

    def test_like_skoler_fra_en_annen_gruppe(self):
        def barneskole_blant_ungdomsskoler(d):
            d["like"]["u"]["skoler"][0] = [B01, "Barneskolen", "Oslo", 80]
        self.krever(f"skole/{U(1)}.json", barneskole_blant_ungdomsskoler, "hører ikke til gruppen u")

    def test_regeltekst_med_to_parenteser(self):
        def to_parenteser(d):
            d["like"]["u"]["regel"] = "Skoler i kommuner som ligner Herøy (Møre og Romsdal) (KOSTRA-gruppe 1)"
        self.krever(f"skole/{U(1)}.json", to_parenteser, "to parenteser etter hverandre")

    def rad_i_tabell(self, orgnr, endre):
        def ut(d):
            endre(next(s for s in d["skoler"] if s["orgnr"] == orgnr))
        return ut

    def test_raden_i_kommunetabellen_er_ikke_lik_skolefilen(self):
        self.krever("kommune/0301.json", self.rad_i_tabell(U(1), lambda r: r.update(egen=True)), "skolefilen har False")
        self.krever("kommune/0301.json", self.rad_i_tabell(U(1), lambda r: r.update(elever=331)), "skolefilen har 330")
        self.krever("kommune/0301.json", self.rad_i_tabell(U(1), lambda r: r["t"].update({"gsp|10": [VGS_SISTE, 41.0, 100]})),
                    "skolefilen har")
        self.krever("fylke/03.json", self.rad_i_tabell(U(1), lambda r: r["t"].update({"eu.trivsel|10": [GS_SISTE, 4.2, 25]})),
                    "skolefilen har")

    def test_elevtallet_i_videregaaende_for_en_kombinert_skole(self):
        self.krever("kommune/0301.json", self.rad_i_tabell(K01, lambda r: r.update(eleverVgs=90)), "eleverVgs er 90")
        self.krever("kommune/0301.json", self.rad_i_tabell(K01, lambda r: r.pop("eleverVgs")), "«eleverVgs» skal finnes")
        self.krever("kommune/0301.json", self.rad_i_tabell(U(1), lambda r: r.update(eleverVgs=100)), "«eleverVgs» skal finnes")

    def test_listen_er_ikke_lik_skolefilen(self):
        def annet_tall(d):
            rad = next(r for r in d["skoler"] if r[0] == U(1))
            rad[5][0] = 4.9
        self.krever("liste/u.json", annet_tall, "skolefilen har")

        def annet_elevtall(d):
            next(r for r in d["skoler"] if r[0] == U(1))[4] = 12
        self.krever("liste/u.json", annet_elevtall, "elevtallet er 12")


class TestSjekkData(unittest.TestCase):
    """Den frittstående kontrollen kontroll/sjekk_data.py mot filene fra grunnverdenen, hele og med én feil."""

    # Regler som slår til på grunnverdenen fordi den er konstruert: mobbetallene har egne antall, og
    # katalogens kildetekster har et filnavn med åtte siffer.
    KONSTRUERT = {"9-mobbeantall", "9-telefon"}

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.verden = grunnverden(cls._tmp.name)
        cls.verden.skriv()
        cls.kode, cls.ut, cls.stderr = cls.verden.bygg()
        cls.sjekk = staticmethod(last_sjekk_data().sjekk)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def brudd_etter(self, sti, endre):
        """Reglene som brytes når én fil endres. Filene kopieres, så bygget står urørt."""
        with tempfile.TemporaryDirectory() as tmp:
            for rel, data in alle_filer(self.ut).items():
                maal = Path(tmp) / rel
                maal.parent.mkdir(parents=True, exist_ok=True)
                if rel == sti:
                    obj = json.loads(data)
                    endre(obj)
                    data = bygg_data.til_json(obj)
                maal.write_bytes(data)
            return self.sjekk(tmp, self.verden.rot / "oppsett", mellomlager=self.verden.rot / "mellomlager").brudd

    def test_bygget_av_grunnverdenen_har_ingen_brudd(self):
        self.assertEqual(self.kode, 0, self.stderr)
        r = self.sjekk(self.ut, self.verden.rot / "oppsett", mellomlager=self.verden.rot / "mellomlager")
        self.assertEqual(set(r.brudd) - self.KONSTRUERT, set(), dict(r.brudd))
        self.assertGreater(r.tellinger["celler for kommuner og fylker kontrollert mot utledning"], 50)
        self.assertGreater(r.tellinger["celler med svarprosent kontrollert"], 50)

    def test_x_for_et_omraade_uten_grunn(self):
        brudd = self.brudd_etter("kommune/0301.json", TestFormkontroll.sett("eu.trivsel|10", "2022-23", "x"))
        self.assertIn("«x» uten grunn. 2 enheter", brudd["utledning"][0][1])

    def test_uten_mellomlageret_er_utledningen_en_merknad(self):
        with tempfile.TemporaryDirectory() as tomt:
            r = self.sjekk(self.ut, self.verden.rot / "oppsett", mellomlager=tomt)
        self.assertEqual(set(r.brudd) - self.KONSTRUERT, set())
        self.assertTrue(any("bare delvis" in m for m in r.merknader))
        self.assertTrue(any("mens nøyaktig én skole med side er skjermet" in m for m in r.merknader))

    def test_svarprosent_naar_noeyaktig_en_skole_har_skjult_sin(self):
        for sti in ("kommune/0301.json", "fylke/03.json"):
            brudd = self.brudd_etter(sti, TestFormkontroll.sett("eu.deltakelse|10", "2023-24", 84.0))
            self.assertIn("nøyaktig én skole i området", brudd["svarprosent"][0][1])

    def test_andel_med_under_5_i_nevneren(self):
        for sti, nokkel, periode, celle, n in (
                (f"skole/{U(1)}.json", "laerere.andel|alle", GS_SISTE, 25.0, 4), (f"skole/{U(2)}.json", "laerere.andel|alle", GS_SISTE, "x", None),
                (f"skole/{U(5)}.json", "np.lesing.fritatt|8", "2021-22", 25.0, None),
                (f"skole/{U(6)}.json", "eu.deltakelse|10", "2021-22", 75.0, None),
                ("kommune/0301.json", "laerere.andel|alle", "2021-22", 25.0, 4)):
            self.assertIn("nevner", self.brudd_etter(sti, TestFormkontroll.sett(nokkel, periode, celle, n)), (sti, nokkel))

    def test_mobbetall_for_et_fylke_med_en_kommune(self):
        brudd = self.brudd_etter("fylke/03.json", TestFormkontroll.sett("eu.mobbing|10", "2021-22", 6.0, 5000))
        self.assertIn("skal være «x»", brudd["mobbing-x"][0][1])
        brudd = self.brudd_etter("fylke/50.json", TestFormkontroll.sett("eu.mobbing|10", "2022-23", "x"))
        self.assertIn("utledning", brudd)                      # et fylke med flere kommuner skal vise tallet

    def test_g_for_et_trinn_skolen_har_tall_for(self):
        for orgnr, nokkel, periode, celle in ((U(7), "elever|10", "2024-25", "g"), (U(7), "gsp|10", "2024-25", "g"),
                                              (V01, "velever|vg1", "2022-23", "g"), (V01, "velever|vg1", "2021-22", 0)):
            self.assertIn("g-regel", self.brudd_etter(f"skole/{orgnr}.json", TestFormkontroll.sett(nokkel, periode, celle)), nokkel)

    def test_x_uten_forbehold_som_forklarer(self):
        def uten(d):
            d["ind"]["laerere.andel"]["forbehold"] = ["Konstruert forbehold."]
        self.assertTrue(any("sier hvorfor de ikke vises" in t for _, t in self.brudd_etter("meta.json", uten)["meta"]))

    def test_faa_grupper_og_naboer(self):
        def faa(d):
            d["tall"]["laerere.andel|alle"]["faa"] = True
        self.assertIn("nivaa", self.brudd_etter(f"skole/{U(3)}.json", faa))

        def langt(d):
            d["naer"][-1][2] = 50.1
        self.assertTrue(any("over grensen" in t for _, t in self.brudd_etter(f"skole/{U(3)}.json", langt)["naer"]))

        def noen_faa(d):
            d["elever"]["trinn"], d["elever"]["alle"] = {"1": 100, "8": 5}, 105
        self.assertTrue(any("5 av 105 elever" in t for _, t in self.brudd_etter(f"skole/{U(3)}.json", noen_faa)["samsvar"]))

    def test_kommunetall_som_roeper_en_skjermet_skole(self):
        brudd = self.brudd_etter("kommune/0301.json", TestFormkontroll.sett("eu.trivsel|10", GS_SISTE, 4.1, 5000))
        self.assertIn("nøyaktig én skole i området", brudd["utledning"][0][1])

    def test_fylkestall_som_roeper_en_lukket_kommune(self):
        brudd = self.brudd_etter("fylke/50.json", TestFormkontroll.sett("eu.trivsel|10", "2024-25", 4.4, 1100))
        self.assertIn("nøyaktig én kommune i fylket", brudd["utledning"][0][1])

    def test_svarprosent_ved_siden_av_bare_skjermede_tall(self):
        brudd = self.brudd_etter(f"skole/{U(8)}.json", TestFormkontroll.sett("eu.deltakelse|10", GS_SISTE, 80.0))
        self.assertIn("svarprosent", brudd)

    def test_x_der_regelen_ikke_tillater_det(self):
        brudd = self.brudd_etter(f"skole/{U(1)}.json", TestFormkontroll.sett("gsp|10", "2025-26", "x"))
        self.assertIn("«x» står et sted regelen ikke tillater", brudd["mobbing-x"][0][1])
        brudd = self.brudd_etter(f"skole/{U(1)}.json", TestFormkontroll.sett("eu.mobbing|10", "2021-22", 5.0, 100))
        self.assertIn("skal være «x»", brudd["mobbing-x"][0][1])

    def test_versjonen_dekker_ogsaa_meta(self):
        def ny_tekst(d):
            d["celletekst"]["s"] = "Skjermet"
        brudd = self.brudd_etter("meta.json", ny_tekst)
        self.assertIn("versjon", brudd)

    def test_elevtallet_i_videregaaende_for_en_kombinert_skole(self):
        def feil_tall(d):
            next(s for s in d["skoler"] if s["orgnr"] == K01)["eleverVgs"] = 90
        self.assertTrue(any("eleverVgs er 90" in tekst for _, tekst in self.brudd_etter("kommune/0301.json", feil_tall)["samsvar"]))

        def uten(d):
            del next(s for s in d["skoler"] if s["orgnr"] == K01)["eleverVgs"]
        self.assertTrue(any("eleverVgs" in tekst for _, tekst in self.brudd_etter("kommune/0301.json", uten)["form"]))

    def test_nivaaord_regnes_noeyaktig_etter(self):
        def andel(d):
            d["tall"]["eu.mobbing|10"]["nv"] = "som"           # 7,0 mot landets 5,0 med 10 000 svar er «over»
        brudd = self.brudd_etter(f"skole/{U(9)}.json", andel)
        self.assertTrue(any("gir 'over'" in tekst for _, tekst in brudd["nivaa"]))

    def test_regeltekst_med_to_parenteser(self):
        def to_parenteser(d):
            d["like"]["u"]["regel"] = "Skoler i kommuner som ligner Herøy (Møre og Romsdal) (KOSTRA-gruppe 1)"
        self.assertIn("like", self.brudd_etter(f"skole/{U(1)}.json", to_parenteser))

    def test_navn_uten_organisasjonsord_finnes_uansett_hvor_teksten_ellers_staar(self):
        def personnavn(d):
            d["eier"] = "Ola Hansen"
        brudd = self.brudd_etter(f"skole/{U(1)}.json", personnavn)
        self.assertTrue(any("Ola Hansen" in tekst for _, tekst in brudd["9-person"]))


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

    # Kontrolltallene under er lest for hånd i mellomlageret (linjene for enheten og for landet) og regnet
    # for hånd etter reglene i docs/beslutninger.md. De bruker ikke byggets egne funksjoner.

    @staticmethod
    def celle(fil, nokkel, periode):
        return next(tuple(r[1:]) for r in les(DATA, fil)["tall"][nokkel]["s"] if r[0] == periode)

    def test_kontrolltall_skole_med_noen_faa_elever_paa_ungdomstrinnet(self):
        # 4 av 440 elever går på 8.–10. trinn, så skolen regnes bare som barneskole.
        # Huseby barneskole - Ac Møller tegnspråksenter: nasjonale prøver i lesing på 5. trinn 2026-27 er 45
        # (67 elever), med usikkerhet 42,8–47,2. Landet har 49. Øvre grense ligger under landstallet.
        d = les(DATA, "skole/921181183.json")
        self.assertEqual((d["grupper"], d["elever"]["alle"], d["kommune"]["nr"], d["egen"]), (["b"], 440, "5001", False))
        self.assertEqual(sum(n for t, n in d["elever"]["trinn"].items() if t in ("8", "9", "10")), 4)
        self.assertEqual(les(DATA, "skole/974565293.json")["grupper"], ["b"])        # Borge skole: 5 av 138
        self.assertEqual(les(DATA, "skole/919233532.json")["grupper"], ["b", "u"])   # Akademiet realfagsskole Oslo
        post = d["tall"]["np.lesing|5"]
        self.assertEqual((post["s"][-1], post["iv"], post["nv"], post["faa"]), (["2026-27", 45, 67], [42.8, 47.2], "under", False))
        self.assertEqual(self.celle("land.json", "np.lesing|5", "2026-27"), (49, 56527))

    def test_kontrolltall_ungdomsskole(self):
        # Ris skole, 10. trinn 2026-27. Trivsel 4,2 mot landets 4,1: forskjellen er under 0,3. Mobbing 11,6
        # prosent av 189 svar mot landets 9,0: 22 elever der 17,0 var ventet, med standardavvik 3,9. Det er langt
        # innenfor usikkerheten.
        d = les(DATA, "skole/974590824.json")
        self.assertEqual((d["tall"]["eu.trivsel|10"]["s"][-1], d["tall"]["eu.trivsel|10"]["nv"]), (["2026-27", 4.2, 189], "som"))
        self.assertEqual((d["tall"]["eu.mobbing|10"]["s"][-1], d["tall"]["eu.mobbing|10"]["nv"]), (["2026-27", 11.6, 189], "som"))
        self.assertEqual(self.celle("land.json", "eu.mobbing|10", "2026-27"), (9.0, 55158))

    def test_kontrolltall_privat_videregaaende_skole_som_eieren_eier(self):
        # Akademiet Oslo AS: 550 elever i 2025-26. Vg1 2026-27: trivsel 4,3 (159 svar) mot landets 4,2,
        # mobbetallet er skjermet. Andelen som sluttet i 2025-26, er skjermet.
        d = les(DATA, "skole/887664102.json")
        self.assertEqual((d["grupper"], d["eierform"], d["egen"], d["elever"]["alle"]), (["vgs"], "P", True, 550))
        self.assertEqual((d["tall"]["eu.trivsel|vg1"]["s"][-1], d["tall"]["eu.trivsel|vg1"]["nv"]), (["2026-27", 4.3, 159], "som"))
        self.assertEqual(d["tall"]["eu.mobbing|vg1"]["s"][-2:], [["2025-26", 4.8, 168], ["2026-27", "s", None]])
        self.assertIsNone(d["tall"]["eu.mobbing|vg1"]["nv"])
        self.assertEqual(d["tall"]["vsluttet|alle"]["s"][-1], ["2025-26", "s", None])

    def test_kontrolltall_ett_nivaaord_per_regel(self):
        def siste(orgnr, nokkel):
            post = les(DATA, f"skole/{orgnr}.json")["tall"][nokkel]
            return post["s"][-1], post["nv"]
        # Snitt, «over»: 4,4 (78 svar, standardavvik 0,8) mot 4,1. 0,3² · 78 = 7,0 > (1,96 · 0,8)² = 2,5.
        self.assertEqual(siste("816691842", "eu.trivsel|10"), (["2026-27", 4.4, 78], "over"))
        # Snitt, «under»: 3,8 (134 svar, standardavvik 0,9) mot 4,2. 0,4² · 134 = 21,4 > (1,96 · 0,9)² = 3,1.
        self.assertEqual(siste("912001008", "eu.trivsel|vg1"), (["2026-27", 3.8, 134], "under"))
        # Snitt, «som»: 4,0 (197 svar, standardavvik 0,8) mot 4,2. Forskjellen 0,2 er under minsteforskjellen 0,3.
        self.assertEqual(siste("874587842", "eu.trivsel|vg1"), (["2026-27", 4.0, 197], "som"))
        # Andel, «over»: 21,8 prosent av 146 er 32 elever mot 13,1 ventet, mer enn fem standardavvik (3,5) unna.
        self.assertEqual(siste("916789165", "eu.mobbing|10"), (["2026-27", 21.8, 146], "over"))
        # Andel, «som»: 14,2 prosent av 141 er 20 elever mot 12,7 ventet. Sannsynligheten for 20 eller flere er 2,8
        # prosent, og to ganger det er 5,6 prosent. Normaltilnærmingen ga «over».
        self.assertEqual(siste("874065102", "eu.mobbing|10"), (["2026-27", 14.2, 141], "som"))
        # Andel, «under»: 0 av 63 mot 10,4 prosent. To ganger 0,896^63 er 0,2 prosent.
        self.assertEqual(siste("827890502", "eu.mobbing|7"), (["2026-27", 0.0, 63], "under"))
        self.assertEqual(self.celle("land.json", "eu.mobbing|7", "2026-27"), (10.4, 56404))

    def test_kommunetall_som_ville_roepet_en_skjermet_skole_vises_ikke(self):
        # Årdal, mobbing 7. trinn 2026-27: kilden har 6,9 prosent av 58 for kommunen, Tangen skule er den
        # eneste skjermede skolen. Inderøy, trivsel 10. trinn 2022-23: kilden har 3,8 (74 svar) for kommunen,
        # og Inderøy ungdomsskole er skjermet.
        self.assertEqual(self.celle("skole/975276252.json", "eu.mobbing|7", "2026-27"), ("s", None))
        self.assertEqual(self.celle("kommune/4643.json", "eu.mobbing|7", "2026-27"), ("x", None))
        self.assertEqual(self.celle("skole/975269264.json", "eu.trivsel|10", "2022-23"), ("s", None))
        self.assertEqual(self.celle("kommune/5053.json", "eu.trivsel|10", "2022-23"), ("x", None))
        self.assertEqual(self.celle("kommune/5053.json", "eu.trivsel|10", "2026-27"), (3.9, 70))

    def test_omraadetall_vises_naar_flere_enheter_er_skjermet(self):
        # Bergen, grunnskolepoeng 2025-26: Ny Krohnborg skole og et kompetansesenter uten side er skjermet. Oslo, trivsel
        # på 7. trinn 2026-27: flere enheter er skjermet. Da kan ingen av dem regnes ut, og kildens tall står.
        self.assertEqual(self.celle("kommune/4601.json", "gsp|10", "2025-26"), (43.4, 2963))
        for fil in ("kommune/0301.json", "fylke/03.json"):
            self.assertEqual(self.celle(fil, "eu.trivsel|7", "2026-27"), (4.2, 6362), fil)

    def test_eldre_mobbetall_for_oslo_fylke_foelger_kommunen(self):
        for fil in ("kommune/0301.json", "fylke/03.json"):
            self.assertEqual(self.celle(fil, "eu.mobbing|7", "2022-23"), ("x", None), fil)
            self.assertEqual(self.celle(fil, "eu.mobbing|7", "2026-27"), (10.7, 6362), fil)

    def test_svarprosenten_for_en_kommune_med_en_skole_som_ikke_viser_sin(self):
        # Sande, 7. trinn 2026-27: kilden har 100,0 prosent for kommunen. Bare Kvamsøy viser ikke svarprosenten.
        skjult = [s["orgnr"] for s in les(DATA, "kommune/1514.json")["skoler"]
                  if self.celle(f"skole/{s['orgnr']}.json", "eu.deltakelse|7", "2026-27")[0] == "x"]
        self.assertEqual(skjult, ["975277372"])
        self.assertEqual(self.celle("kommune/1514.json", "eu.deltakelse|7", "2026-27"), ("x", None))

    def test_andeler_med_under_5_i_nevneren_vises_ikke(self):
        # Kilden har andelen fritatt 0,0 på 5. trinn for Discovery International School, som hadde 2 elever på trinnet i
        # 2022-23.
        self.assertEqual(self.celle("skole/822126782.json", "elever|5", "2022-23"), (2, None))
        self.assertEqual(self.celle("skole/822126782.json", "np.lesing.fritatt|5", "2022-23"), ("x", None))
        for sti in ("skole", "kommune", "fylke"):
            for fil in (DATA / sti).glob("*.json"):
                for nid, post in json.loads(fil.read_bytes())["tall"].items():
                    if nid.startswith(("laerere.", "vsluttet", "vovergang.")):
                        for p, c, n in post["s"]:
                            self.assertFalse(regler.er_tall(c) and n is not None and n < 5, (fil.name, nid, p))

    def test_g_staar_ikke_der_skolen_har_svar_for_trinnet(self):
        # Lycée Français i Oslo har 0 elever på 10. trinn i elevtallet for 2023-24 og 42 svar på Trivsel samme år.
        self.assertEqual(self.celle("skole/976939190.json", "eu.trivsel|10", "2023-24"), (3.9, 42))
        self.assertEqual(self.celle("skole/976939190.json", "elever|10", "2023-24"), (0, None))
        self.assertEqual(self.celle("skole/976939190.json", "elever|10", "2022-23"), ("g", None))

    def test_skoler_uten_elever_og_uten_tall_i_nyeste_periode_har_ikke_side(self):
        # Ti grunnskoler som er lagt ned eller slått sammen etter 2025-26, fire videregående uten elever og tall etter
        # 2024-25, Senja avd Gibostad og den gamle enheten for Kristiansand Internasjonale skole.
        for orgnr in ("974594269", "974594323", "974594366", "933669491", "974558610", "974558661", "974616815", "974616831",
                      "981089618", "995761556", "974557967", "974572117", "974597373", "974576538", "874546712", "991156224"):
            self.assertFalse((DATA / "skole" / f"{orgnr}.json").exists(), orgnr)
        # Skolene som finnes, men mangler i siste elevtall, har side: de har tall for 2026-27.
        for orgnr in ("974558009", "974581949", "975286886", "975289273", "934836413"):
            d = les(DATA, f"skole/{orgnr}.json")
            self.assertIsNone(d["elever"]["alle"], orgnr)
        # Kristiansand International School har én side, under organisasjonsnummeret elevtallet bruker.
        self.assertEqual(les(DATA, "skole/924563494.json")["elever"]["alle"], 210)

    def test_svarprosenten_vises_ikke_ved_siden_av_bare_skjermede_tall(self):
        # Hjuksebø montessoriskole, 7. trinn: trivsel og mobbing er skjermet i 2021-22 og 2026-27.
        # Kilden har svarprosenten 100,0 og 85,7 de to årene.
        for periode in ("2021-22", "2026-27"):
            self.assertEqual(self.celle("skole/811801402.json", "eu.trivsel|7", periode), ("s", None))
            self.assertEqual(self.celle("skole/811801402.json", "eu.deltakelse|7", periode), ("x", None))

    def test_begge_elevtall_for_skole_med_grunnskole_og_videregaaende(self):
        # Fyrstikkalleen skole: 262 elever i grunnskolen 2026-27 og 767 i videregående 2025-26.
        for fil in ("kommune/0301.json", "fylke/03.json"):
            rad = next(s for s in les(DATA, fil)["skoler"] if s["orgnr"] == "995821664")
            self.assertEqual((rad["elever"], rad["eleverVgs"]), (262, 767), fil)

    def test_tall_under_gammelt_kommunenummer_bak_en_tom_linje(self):
        # Sørreisa: fravær i dager på 10. trinn 2021-22 står som tom linje under 5526 og som 16,0 (33 elever)
        # under det gamle nummeret 5419.
        self.assertEqual(self.celle("kommune/5526.json", "fravaer.dager.snitt|10", "2021-22"), (16.0, 33))

    def test_celler_for_trinn_skolen_ikke_har(self):
        # Oslo kommune Språksenteret hadde 5.–7. trinn (15 elever) og ingen på 1.–4. trinn i 2021-22.
        fil = "skole/813993422.json"
        self.assertEqual(self.celle(fil, "laerertetthet.g1|1-4", "2021-22"), ("g", None))   # tom linje
        self.assertEqual(self.celle(fil, "laerertetthet.g2|1-4", "2021-22"), ("g", None))   # 0,00 i kilden
        self.assertEqual(self.celle(fil, "laerertetthet.g2|5-7", "2021-22"), ("u", None))   # 0,00 med elever
        self.assertEqual(self.celle(fil, "laerertetthet.g1|5-7", "2021-22"), (5.34, None))
        self.assertEqual(self.celle(fil, "elever|1", "2026-27"), ("g", None))
        self.assertEqual(self.celle(fil, "elever|5", "2026-27"), (4, None))

    def test_tom_verdi_med_skjermet_antall_er_skjermet(self):
        self.assertEqual(self.celle("skole/973863843.json", "np.regning|8", "2024-25"), ("s", None))

    def test_regelteksten_for_like_skoler(self):
        self.assertEqual(les(DATA, "skole/894907592.json")["like"]["b"]["regel"],
                         "Skoler med barnetrinn og 100–299 elever, i kommuner Statistisk sentralbyrå regner som "
                         "sammenlignbare med Herøy i Møre og Romsdal (KOSTRA-gruppe 1)")
        self.assertEqual(les(DATA, "skole/974590824.json")["like"]["u"]["regel"],
                         "Skoler med ungdomstrinn og 300 elever eller flere, i Oslo, som er eneste kommune i "
                         "KOSTRA-gruppe 13 hos Statistisk sentralbyrå")

    def test_enhetene_i_ta_med_har_side_og_enhetene_i_utelat_har_ikke(self):
        ta_med = les(ROT / "oppsett", "ta_med.json")["enheter"]
        utelat = les(ROT / "oppsett", "utelat.json")["enheter"]
        for orgnr in ("921181183", "979200293", "875271342", "974565293", "975278042"):
            self.assertIn(orgnr, ta_med)
        for orgnr in ("930724785", "914169445", "888466762", "934337913", "922863679", "975300978", "912457192", "986536817"):
            self.assertIn(orgnr, utelat)
        i_sok = {rad[0] for rad in les(DATA, "sok.json")["skoler"]}
        for orgnr in ta_med:
            self.assertTrue((DATA / "skole" / f"{orgnr}.json").exists(), orgnr)
            self.assertIn(orgnr, i_sok)
        for orgnr in utelat:
            self.assertFalse((DATA / "skole" / f"{orgnr}.json").exists(), orgnr)
            self.assertNotIn(orgnr, i_sok)
        # Elevtallene i siste elevtall, lest i mellomlageret: alle fem har over 100 elever.
        self.assertEqual([les(DATA, f"skole/{o}.json")["elever"]["alle"]
                          for o in ("921181183", "979200293", "875271342", "974565293", "975278042")], [440, 296, 165, 138, 114])

    def test_den_frittstaaende_kontrollen_finner_ingen_brudd(self):
        r = last_sjekk_data().sjekk(DATA, ROT / "oppsett", streng=True)
        self.assertEqual(dict(r.brudd), {})

    def test_filene_henger_sammen(self):
        filer = alle_filer(DATA)
        meta, sok = json.loads(filer["meta.json"]), json.loads(filer["sok.json"])
        for sti in sorted(filer):
            self.assertNotIn(b"@", filer[sti], sti)
        self.assertEqual(meta["versjon"], versjon_av(filer))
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
