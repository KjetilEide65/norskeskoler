#!/usr/bin/env python3
"""Bygger datafilene nettsidene leser, fra mellomlageret og oppsettet.

    python3 -I bygg/bygg_data.py
    python3 -I bygg/bygg_data.py --mellomlager <mappe> --oppsett <mappe> --raadata <mappe> --ut <mappe>

Leser:
    mellomlager/tall/*.jsonl.gz      linjene (docs/mellomformat.md)
    mellomlager/katalog/*.json       hva hvert tall er, og hva det bygger på
    mellomlager/register/*.json      skoler, kommuner og fylker (formen står øverst i bygg/les_register.py)
    oppsett/indikatorer.json         hvilke tall som vises hvor
    oppsett/eier.json, oppdiktet.json, utelat.json, ta_med.json
    raadata/*/manifest.jsonl         bare for datoen kildene ble hentet

Skriver, nøyaktig etter docs/datakontrakt.md:
    nettside/data/meta.json, sok.json, land.json, fylke/<nr>.json, kommune/<nr>.json,
    skole/<orgnr>.json og liste/{b,u,vgs}.json
    mellomlager/rapport/bygg.md      byggrapporten (publiseres ikke)

Avslutter med 0 når filene er skrevet, og med 1 når bygget stoppet uten å skrive noe
(STOPPET: ... på stderr). Alt skrives først til en kladdemappe ved siden av utmappen og kontrolleres
der. Utmappen byttes inn til slutt, så et stoppet bygg lar de gamle filene ligge urørt.
Lik inndata gir like byte. Ingen nettkall, og bare Pythons standardbibliotek.

Reglene for hva som vises og hvorfor, står i docs/beslutninger.md. Regnereglene ligger i
bygg/data_regler.py, og kontrollen av filene mot kontrakten i bygg/data_kontroll.py.
"""
from __future__ import annotations

import argparse
import hashlib
import heapq
import json
import math
import os
import re
import shutil
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bygg import data_kontroll, data_rapport, mellom  # noqa: E402
from bygg import data_regler as regler  # noqa: E402

ROT = Path(__file__).resolve().parent.parent

ELEVER_GS, ELEVER_VGS = "elever", "velever"
PROGRAM = "velever.prog."
PROGRAM_SAMLET = ("sfb", "yrk")           # samleposter, ikke egne utdanningsprogram
PROGRAM_NAVN_FORAN = "Elever på utdanningsprogrammet "
MOBBING, MOBBING_FRA = "eu.mobbing", "2023-24"
BIDRAG, BIDRAG_FAKTISK, BIDRAG_FORVENTET = "bidrag", "bidrag.faktisk", "bidrag.forventet"
BIDRAG_IND = (BIDRAG, BIDRAG_FAKTISK, BIDRAG_FORVENTET)
BIDRAG_TRINN = ("1-4", "5-7", "8-10")
BIDRAG_ENHET = {"1-4": "skalapoeng", "5-7": "skalapoeng", "8-10": "karakterpoeng"}
BIDRAG_DES = 1
VISROLLER = ("hoved", "inntak", "flere")
# Flagg i registeret som alene holder en enhet utenfor (docs/beslutninger.md punkt 3).
UTE_FLAGG = ("voksenopplaering", "nettskole", "eksamenskontor", "fengselsundervisning", "sykehusskole",
             "spesialskole", "utland", "fylkeskommunal_grunnskole", "godkjenning_lagt_ned")
CELLETEKST = {
    "s": "Skjermet av Utdanningsdirektoratet av hensyn til personvern",
    "u": "Tallet i kilden er åpenbart feil",
    "g": "Skolen har ikke trinnet",
    "x": "Vises ikke",
    "null": "Ikke publisert",
}
# (id, navn, utgiver, mapper under raadata/ med manifest.jsonl)
KILDER = (
    ("nsr", "Nasjonalt skoleregister", "Utdanningsdirektoratet", ("nsr",)),
    ("eu", "Elevundersøkelsen", "Utdanningsdirektoratet", ("eu",)),
    ("sb", "Udirs statistikkbank", "Utdanningsdirektoratet",
     ("statistikkbank/grunnskole", "statistikkbank/videregaende")),
    ("kommuner", "Kommuneinndelingen", "Kartverket, med historikk og KOSTRA-grupper fra Utdanningsdirektoratets NXR",
     ("kommuner",)),
)
_ORGNR = re.compile(r"\d{9}")
_NI_SIFFER = re.compile(r"(?<!\d)\d{9}(?!\d)")
_TIDSSTEMPEL = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")
_VERSJONSMERKE = re.compile(r"versjonsmerke: ([0-9A-Za-z_:\-]+)")


class Byggstopp(Exception):
    """Bygget kan ikke fullføres. Ingenting skrives."""


class Nokkel:
    """Ett tall nettstedet viser: en indikator og en variant, med det bygget trenger om den."""
    __slots__ = ("ind", "variant", "id", "par", "gruppe", "visgruppe", "visrolle", "des", "nivaa", "trinn",
                 "perioder", "siste", "nulltom")

    def __init__(self, ind, variant, visgruppe, visrolle, des, nivaa):
        self.ind, self.variant = ind, variant
        self.id = f"{ind}|{variant}"
        self.par = (ind, variant)
        self.visgruppe, self.visrolle = visgruppe, visrolle
        self.gruppe = regler.gruppe_for(variant, visgruppe)
        self.des, self.nivaa = des, nivaa
        self.trinn = regler.trinn_for(variant, self.gruppe)
        self.perioder, self.siste = [], None
        # Grunnskolens elevtall per trinn: kilden skriver aldri 0 (docs/mellomformat.md, tillegget).
        self.nulltom = ind == ELEVER_GS and variant != "alle"


def les_json(sti):
    try:
        with open(sti, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        raise Byggstopp(f"mangler filen {sti}") from None
    except (json.JSONDecodeError, UnicodeDecodeError) as feil:
        raise Byggstopp(f"{sti} er ikke gyldig JSON: {feil}") from None


def til_json(obj):
    """Kompakt JSON med nøklene i den rekkefølgen bygget la dem inn, og linjeskift til slutt."""
    return (json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")


class Bygg:
    def __init__(self, mellomlager, oppsett, raadata, logg=None):
        self.ml, self.oppsettmappe, self.raadata = Path(mellomlager), Path(oppsett), Path(raadata)
        self._logg = logg
        self._start = time.monotonic()
        self.kontroller = []          # (kontroll, resultat, detaljer) til rapporten
        self.stat = {}                # tellinger til rapporten

    def logg(self, tekst):
        if self._logg:
            self._logg(f"[{time.monotonic() - self._start:6.1f} s] {tekst}")

    # ------------------------------------------------------------ oppsett, katalog og register

    def les_oppsett(self):
        self.oppsett = les_json(self.oppsettmappe / "indikatorer.json")
        self.eier = les_json(self.oppsettmappe / "eier.json")
        self.oppdiktet = les_json(self.oppsettmappe / "oppdiktet.json")
        self.utelat = les_json(self.oppsettmappe / "utelat.json").get("enheter", {})
        self.ta_med = les_json(self.oppsettmappe / "ta_med.json").get("enheter", {})
        begge = sorted(set(self.utelat) & set(self.ta_med))
        if begge:
            raise Byggstopp(f"samme enhet står i både utelat.json og ta_med.json: {', '.join(begge)}")
        try:
            self.eiermonster = re.compile(self.eier["monster"], re.IGNORECASE)
        except (KeyError, re.error) as feil:
            raise Byggstopp(f"oppsett/eier.json har ikke et gyldig mønster: {feil}") from None

        self.katalog = {}
        self.katalogtekster = []
        katalogfiler = sorted((self.ml / "katalog").glob("*.json"))
        if not katalogfiler:
            raise Byggstopp(f"ingen kataloger i {self.ml / 'katalog'}")
        for sti in katalogfiler:
            try:
                poster = mellom.les_katalog(sti)
            except mellom.MellomFeil as feil:
                raise Byggstopp(str(feil)) from None
            for post in poster:
                if post["ind"] in self.katalog:
                    raise Byggstopp(f"indikatoren {post['ind']} står i flere kataloger")
                self.katalog[post["ind"]] = post
                self.katalogtekster.append(post["kilde"]["rapport"])
                self.katalogtekster.extend(post["forbehold"])

        self.ind = {}                 # ind -> posten i oppsettet, i oppsettets rekkefølge
        self.nokler = []              # alle nøkler, i oppsettets rekkefølge
        self.nokkel = {}              # (ind, variant) -> Nokkel
        deler = {d["id"] for d in self.oppsett["deler"]}
        for post in self.oppsett["indikatorer"]:
            ind = post["ind"]
            if ind in self.ind:
                raise Byggstopp(f"indikatoren {ind} står to ganger i oppsettet")
            kat = self.katalog.get(ind)
            if kat is None:
                raise Byggstopp(f"indikatoren {ind} står i oppsettet, men ikke i noen katalog i mellomlageret")
            if post["del"] not in deler:
                raise Byggstopp(f"indikatoren {ind} har en del som ikke finnes: {post['del']!r}")
            if post["nivaa"] not in (None, "snitt", "intervall", "andel"):
                raise Byggstopp(f"indikatoren {ind} har ukjent nivåregel: {post['nivaa']!r}")
            self.ind[ind] = post
            for visgruppe, vis in post["vis"].items():
                if visgruppe not in regler.ALLE_GRUPPER:
                    raise Byggstopp(f"indikatoren {ind} har ukjent gruppe i vis: {visgruppe!r}")
                ukjente = sorted(set(vis) - set(VISROLLER))
                if ukjente:
                    raise Byggstopp(f"indikatoren {ind} har ukjent felt i vis.{visgruppe}: {', '.join(ukjente)}")
                for rolle in VISROLLER:
                    for variant in vis.get(rolle, []):
                        if (ind, variant) in self.nokkel:
                            raise Byggstopp(f"varianten {variant} står flere ganger under {ind} i oppsettet")
                        if variant not in kat["varianter"]:
                            raise Byggstopp(f"{ind}|{variant} står i oppsettet, men varianten finnes ikke i katalogen")
                        try:
                            nk = Nokkel(ind, variant, visgruppe, rolle, kat["desimaler"], post["nivaa"])
                        except regler.Regelfeil as feil:
                            raise Byggstopp(f"{ind}: {feil}") from None
                        if not (nk.gruppe == visgruppe or (visgruppe == "gs" and nk.gruppe in ("b", "u"))):
                            raise Byggstopp(f"{nk.id} står under gruppen {visgruppe} i oppsettet, men varianten "
                                            f"hører til gruppen {nk.gruppe}")
                        self.nokkel[nk.par] = nk
                        self.nokler.append(nk)
        for ind in BIDRAG_IND:
            if ind not in self.katalog:
                raise Byggstopp(f"katalogen mangler indikatoren {ind} for skolebidrag")
        # Elevtallene avgjør grupper og størrelse, og leses også om de ikke skulle stå i oppsettet.
        self.lesepar = set(self.nokkel)
        self.lesepar.add((ELEVER_GS, "alle"))
        self.lesepar.add((ELEVER_VGS, "alle"))
        self.lesepar.update((ELEVER_GS, t) for t in regler.B_TRINN + regler.U_TRINN)
        self.lesepar.update((ELEVER_VGS, t) for t in regler.VGS_TRINN)
        self.lesepar.update((PROGRAM + p, "alle") for p in PROGRAM_SAMLET)

    def les_register(self):
        reg = les_json(self.ml / "register" / "skoler.json")
        kom = les_json(self.ml / "register" / "kommuner.json")
        fyl = les_json(self.ml / "register" / "fylker.json")
        self.registerkilde = reg.get("kilde", {})
        self.reg_skoler = reg["skoler"]
        self.reg_utenfor = {s["orgnr"]: s for s in reg.get("utenfor", [])}
        self.reg_ikke_aktive = {s["orgnr"]: s for s in reg.get("ikke_aktive", [])}
        self.kommuner = {k["nr"]: k for k in kom["kommuner"]}
        self.fylker = {f["nr"]: f for f in fyl["fylker"]}
        for k in self.kommuner.values():
            if k["fylke"] not in self.fylker:
                raise Byggstopp(f"kommune {k['nr']} ligger i fylke {k['fylke']}, som ikke står i fylker.json")
        # Gamle numre som kan flyttes til dagens: bare «en-til-en». Nyeste forgjenger først.
        self.forgjengere = {"K": self._forgjengere(kom.get("gamle", {}), self.kommuner),
                            "F": self._forgjengere(fyl.get("gamle", {}), self.fylker)}
        self.gamle = {"K": kom.get("gamle", {}), "F": fyl.get("gamle", {})}
        antall_navn = Counter(k["navn"] for k in self.kommuner.values())
        # Der to kommuner heter det samme, står fylket ved navnet (docs/beslutninger.md punkt 3).
        self.kommunevisning = {
            nr: (f"{k['navn']} ({self.fylker[k['fylke']]['navn']})" if antall_navn[k["navn"]] > 1 else k["navn"])
            for nr, k in self.kommuner.items()}

    @staticmethod
    def _forgjengere(gamle, dagens):
        ut = {}
        for nr, post in gamle.items():
            if post.get("type") == "en-til-en" and len(post.get("til", [])) == 1 and post["til"][0] in dagens:
                ut.setdefault(post["til"][0], []).append((post.get("gyldig_til") or "", nr))
        return {til: [nr for _, nr in sorted(liste, reverse=True)] for til, liste in ut.items()}

    # ------------------------------------------------------------ linjene

    def les_tall(self):
        self.tall = {}                                  # (ind, variant) -> enhet -> periode -> pakket linje
        self.utv = {"off": {}, "priv": {}}              # det samme for utvalgene kilden deler på eierform
        self.bidrag = {"alle": {}, "off": {}, "priv": {}}
        lesepar, pakk = self.lesepar, regler.pakk_linje
        filer = mellom.tallfiler(self.ml)
        if not filer:
            raise Byggstopp(f"ingen tallfiler i {self.ml / 'tall'}")
        lest = brukt = 0
        for sti in filer:
            try:
                for linje in mellom.les_tall(sti, valider=False):
                    lest += 1
                    ind = linje["ind"]
                    par = (ind, linje["variant"])
                    utvalg = linje["utvalg"]
                    if ind in BIDRAG_IND:
                        maal = self.bidrag[utvalg]
                    elif par in lesepar:
                        maal = self.tall if utvalg == "alle" else self.utv[utvalg]
                    else:
                        continue
                    perioder = maal.setdefault(par, {}).setdefault(linje["enhet"], {})
                    aar = linje["aar"]
                    if aar in perioder:
                        raise Byggstopp(f"{sti.name}: nøkkelen ({linje['enhet']}, {ind}, {linje['variant']}, {aar}, "
                                        f"{utvalg}) står flere ganger i mellomlageret")
                    perioder[aar] = pakk(linje)
                    brukt += 1
            except (KeyError, TypeError, ValueError, regler.Regelfeil, mellom.MellomFeil, OSError, EOFError) as feil:
                raise Byggstopp(f"{sti.name}: kan ikke lese linjene ({type(feil).__name__}: {feil})") from None
        self.stat["linjer_lest"], self.stat["linjer_brukt"] = lest, brukt
        self.logg(f"leste {lest} linjer, {brukt} brukes")

    def finn_perioder(self):
        """Periodene der landet har tall. «siste» er den nyeste."""
        uten = []
        for nk in self.nokler:
            land = self.tall.get(nk.par, {}).get("I", {})
            nk.perioder = sorted(p for p, t in land.items() if t[0] == "t")
            nk.siste = nk.perioder[-1] if nk.perioder else None
            if not nk.perioder:
                uten.append(nk.id)
        self.kontroller.append(("Alle tall i oppsettet har landstall", "ok" if not uten else "avvik",
                                f"{len(self.nokler)} nøkler" if not uten else "uten landstall: " + ", ".join(uten)))
        if uten:
            raise Byggstopp("tall i oppsettet uten landstall i mellomlageret: " + ", ".join(uten))
        # Skolebidrag: landet har bare «off» og «priv». Periodene er de der landet har tall for «off».
        self.bidragperioder, self.bidragsiste = {}, {}
        for trinn in BIDRAG_TRINN:
            land = self.bidrag["off"].get((BIDRAG, trinn), {}).get("I", {})
            self.bidragperioder[trinn] = sorted(p for p, t in land.items() if t[0] == "t")
            self.bidragsiste[trinn] = self.bidragperioder[trinn][-1] if self.bidragperioder[trinn] else None
        self.gs_siste = self._siste_elevtall(ELEVER_GS)
        self.vgs_siste = self._siste_elevtall(ELEVER_VGS)

    def _siste_elevtall(self, ind):
        land = self.tall.get((ind, "alle"), {}).get("I", {})
        perioder = sorted(p for p, t in land.items() if t[0] == "t")
        return perioder[-1] if perioder else None

    # ------------------------------------------------------------ elevtall

    def elevtall(self, orgnr, periode, nivaa):
        """Elevtallet for en skole i en periode: {"alle": n, trinn: n, ...}, eller None når det ikke finnes.

        nivaa er «gs» eller «vgs». Et trinn uten elever er 0 når skolen har elevtall for alle trinn.
        """
        nokkel = (orgnr, periode, nivaa)
        if nokkel in self._elevtall:
            return self._elevtall[nokkel]
        ind, trinnene = (ELEVER_VGS, regler.VGS_TRINN) if nivaa == "vgs" else (ELEVER_GS, regler.B_TRINN + regler.U_TRINN)
        t = self.tall.get((ind, "alle"), {}).get(orgnr, {}).get(periode)
        if t is None or t[0] != "t":
            ut = None
        else:
            ut = {"alle": t[1]}
            for trinn in trinnene:
                tt = self.tall.get((ind, trinn), {}).get(orgnr, {}).get(periode)
                ut[trinn] = tt[1] if tt is not None and tt[0] == "t" else 0
        self._elevtall[nokkel] = ut
        return ut

    # ------------------------------------------------------------ hvem får side

    def avgjor_sider(self):
        self._elevtall = {}
        # Publiserte tall i de to siste periodene, per enhet: hvilke grupper tallene hører til.
        tallgrupper, antall_tall = {}, Counter()
        for nk in self.nokler:
            siste_to = nk.perioder[-2:]
            for enhet, linjer in self.tall.get(nk.par, {}).items():
                if len(enhet) != 9:
                    continue
                for p in siste_to:
                    t = linjer.get(p)
                    if t is not None and t[0] == "t":
                        tallgrupper.setdefault(enhet, set()).add(nk.gruppe)
                        antall_tall[enhet] += 1
        self.tallgrupper, self.antall_tall = tallgrupper, antall_tall

        self.sider = {}               # orgnr -> posten i registeret, for skolene med side
        self.grupper = {}             # orgnr -> liste med grupper i rekkefølgen b, u, vgs
        self.gs_elever, self.vgs_elever = {}, {}    # størrelsen i siste elevtall, None når den mangler
        self.uten_side = []           # (orgnr, navn, grunn, elever gs, elever vgs, antall tall)
        self.bare_tall = []           # sider uten elever i siste elevtall
        self.ta_med_brukt = []
        for s in self.reg_skoler:
            orgnr = s["orgnr"]
            flagg = [f["kode"] for f in s.get("flagg", [])]
            gs = self.elevtall(orgnr, self.gs_siste, "gs")
            vgs = self.elevtall(orgnr, self.vgs_siste, "vgs")
            fra_elevtall = []
            if gs and sum(gs[t] for t in regler.B_TRINN) > 0:
                fra_elevtall.append("b")
            if gs and sum(gs[t] for t in regler.U_TRINN) > 0:
                fra_elevtall.append("u")
            if vgs and vgs["alle"] > 0:
                fra_elevtall.append("vgs")
            fra_tall = [g for g in regler.GRUPPER if g in tallgrupper.get(orgnr, ())]
            grupper = fra_elevtall or fra_tall

            grunn = None
            if orgnr in self.utelat:
                grunn = f"Står i oppsett/utelat.json: {self.utelat[orgnr]}"
            elif not _ORGNR.fullmatch(orgnr):
                grunn = "Organisasjonsnummer med U foran (norsk skole i utlandet uten norsk organisasjonsnummer)"
            elif orgnr in self.ta_med:
                if not grupper:
                    grunn = ("Står i oppsett/ta_med.json, men har verken elever i siste elevtall eller tall som "
                             "kan plassere den i en gruppe")
            elif s.get("utland"):
                grunn = "Norsk skole i utlandet"
            elif not s.get("svalbard") and s["kommune"] not in self.kommuner:
                grunn = "Kommunen står ikke i kommuneregisteret"
            elif set(flagg) & set(UTE_FLAGG):
                grunn = "Flagg i registeret: " + ", ".join(f for f in UTE_FLAGG if f in flagg)
            elif not grupper:
                if antall_tall.get(orgnr):
                    grunn = ("Ingen elever i siste elevtall, og de publiserte tallene hører ikke til barnetrinn, "
                             "ungdomstrinn eller videregående")
                else:
                    grunn = "Ingen elever i siste elevtall og ingen publiserte tall i de to siste periodene"
            gs_alle = gs["alle"] if gs and gs["alle"] > 0 else None
            vgs_alle = vgs["alle"] if vgs and vgs["alle"] > 0 else None
            if grunn is None and s["kommune"] not in self.kommuner:
                grunn = "Kommunen står ikke i kommuneregisteret"
            if grunn is not None:
                self.uten_side.append((orgnr, s["navn"], grunn, gs_alle, vgs_alle, antall_tall.get(orgnr, 0)))
                continue
            self.sider[orgnr] = s
            self.grupper[orgnr] = grupper
            if orgnr in self.ta_med:
                self.ta_med_brukt.append(orgnr)
            self.gs_elever[orgnr] = gs_alle if ("b" in grupper or "u" in grupper) else None
            self.vgs_elever[orgnr] = vgs_alle if "vgs" in grupper else None
            if not fra_elevtall:
                self.bare_tall.append(orgnr)
        # ta_med.json overstyrer flaggene. En enhet der som likevel ikke kan få side, er en feil i oppsettet.
        grunner = {x[0]: x[2] for x in self.uten_side}
        uten = [f"{o} ({grunner.get(o, 'står ikke blant de aktive skolene i registeret')})"
                for o in sorted(self.ta_med) if o not in self.sider]
        self.kontroller.append(("Enhetene i oppsett/ta_med.json fikk side", "avvik" if uten else "ok",
                                "; ".join(uten) if uten else f"{len(self.ta_med_brukt)} enheter"))
        if uten:
            raise Byggstopp("enheter i oppsett/ta_med.json som ikke kan få side: " + "; ".join(uten))
        if not self.sider:
            raise Byggstopp("ingen skoler får side")
        self.medlemmer = {g: [o for o in self.sider if g in self.grupper[o]] for g in regler.GRUPPER}
        self.medlemmer["gs"] = [o for o in self.sider if self.har_gs(o)]
        self.egne = sorted(o for o, s in self.sider.items() if self.eiermonster.search(s["navn"]))
        self.egne_sett = frozenset(self.egne)
        self.alle_sider = list(self.sider)
        # Elevtallet per trinn skal summere til skolens elevtall, ellers kan gruppene være feil.
        avvik = []
        for o in self.sider:
            for nivaa, periode, trinnene in (("gs", self.gs_siste, regler.B_TRINN + regler.U_TRINN),
                                             ("vgs", self.vgs_siste, regler.VGS_TRINN)):
                et = self.elevtall(o, periode, nivaa)
                if et and sum(et[t] for t in trinnene) != et["alle"]:
                    avvik.append(f"{o} ({nivaa})")
        self.kontroller.append(("Elevtallet per trinn summerer til skolens elevtall i siste elevtall",
                                "avvik" if avvik else "ok", ", ".join(avvik) if avvik else f"{len(self.sider)} skoler"))
        if avvik:
            raise Byggstopp("elevtallet per trinn summerer ikke til skolens elevtall: " + ", ".join(avvik[:20]))
        self.logg(f"{len(self.sider)} skoler får side, {len(self.uten_side)} aktive enheter får ikke")

    def har_gs(self, orgnr):
        g = self.grupper[orgnr]
        return "b" in g or "u" in g

    def i_gruppe(self, orgnr, gruppe):
        return self.har_gs(orgnr) if gruppe == "gs" else gruppe in self.grupper[orgnr]

    def storrelse(self, orgnr, gruppe):
        return self.vgs_elever[orgnr] if gruppe == "vgs" else self.gs_elever[orgnr]

    # ------------------------------------------------------------ celler og serier

    def rad(self, nk, enhet, linjer, periode, skole, alle_linjer=None):
        """(celle, n) for én enhet og periode. linjer er enhetens linjer for nøkkelen (kan være tom).

        alle_linjer er enhetens linjer for grunnskolens elevtall, variant «alle». Uten dem slås de opp
        på enheten. En kommune med linjer flyttet fra et gammelt nummer må gi dem selv.
        """
        if nk.ind == MOBBING and periode < MOBBING_FRA and enhet[0] not in "FI":
            return "x", None
        t = linjer.get(periode)
        c, n = regler.celle(t, nk.des)
        if c is not None:
            return c, n
        if t is None:
            if skole:
                # Ingen linje: «g» når elevtallet samme periode viser at skolen ikke hadde trinnet.
                et = self.elevtall(enhet, periode, "vgs" if nk.gruppe == "vgs" else "gs")
                if et is not None and sum(et[trinn] for trinn in nk.trinn) == 0:
                    return "g", None
            return None, None
        if nk.nulltom and t[0] == "o":
            if alle_linjer is None:
                alle_linjer = self.tall.get((ELEVER_GS, "alle"), {}).get(enhet, {})
            alle = alle_linjer.get(periode)
            if alle is not None and alle[0] == "t":
                return 0, None
        return None, None

    def serie(self, nk, enhet, linjer, skole=False, alle_linjer=None):
        ut = []
        for p in nk.perioder:
            c, n = self.rad(nk, enhet, linjer, p, skole, alle_linjer)
            ut.append([p, c, n])
        return ut

    def omraadelinjer(self, kilde, par, bokstav, nr, tell=True):
        """Linjene for en kommune eller et fylke: kildens egne linjer under dagens nummer.

        Linjer under et gammelt nummer flyttes hit bare når registeret sier «en-til-en», og bare for
        perioder der dagens nummer ikke har linje. tell=False holder oppslaget utenfor tellingene til
        rapporten.
        """
        enheter = kilde.get(par)
        if not enheter:
            return {}
        egne = enheter.get(bokstav + nr)
        forgjengere = self.forgjengere[bokstav].get(nr)
        if not forgjengere:
            return egne or {}
        ut = dict(egne) if egne else {}
        for gammel in forgjengere:
            for p, t in enheter.get(bokstav + gammel, {}).items():
                if p not in ut:
                    ut[p] = t
                    if tell:
                        self.stat["flyttet"][bokstav] += 1
                elif tell and egne and p in egne and t[0] == "t" and egne[p][0] != "t":
                    self.stat["ikke_flyttet_tall"][bokstav] += 1
                    self.stat["ikke_flyttet_enheter"].add(bokstav + nr)
        return ut

    # ------------------------------------------------------------ skoler av samme type og størrelse

    def lag_likesett(self):
        self.sett = {}                # sett-id -> liste med orgnr
        self.like = {o: {} for o in self.sider}     # orgnr -> gruppe -> (sett-id, utvidet, regel)
        self.stat["utvidet"] = {g: Counter() for g in regler.ALLE_GRUPPER}
        for gruppe in regler.ALLE_GRUPPER:
            medlemmer = self.medlemmer[gruppe]
            trinn0, trinn1 = {}, {}
            egenskap = {}
            for o in medlemmer:
                bd = regler.baand(self.storrelse(o, gruppe), gruppe)
                if gruppe == "vgs":
                    typ = regler.programprofil(self._program(o, "sfb"), self._program(o, "yrk"))
                else:
                    kostra = self.kommuner[self.sider[o]["kommune"]].get("kostragruppe")
                    typ = kostra["kode"] if kostra else None
                egenskap[o] = (bd, typ)
                if bd is not None:
                    trinn1.setdefault(bd[0], []).append(o)
                    if typ is not None:
                        trinn0.setdefault((bd[0], typ), []).append(o)
            self.sett[(gruppe,)] = medlemmer
            for o in medlemmer:
                bd, typ = egenskap[o]
                s = self.sider[o]
                felles = dict(kommune=self.kommunevisning[s["kommune"]], periode=self.vgs_siste if gruppe == "vgs" else self.gs_siste)
                if gruppe == "vgs":
                    felles["profil"] = typ
                else:
                    felles["kostrakode"] = typ
                if bd is None:
                    sid, utvidet = (gruppe,), 2
                    regel = regler.regeltekst(gruppe, 2, None, **felles)
                elif typ is not None and len(trinn0[(bd[0], typ)]) >= regler.MINSTE_LIKE:
                    sid, utvidet = (gruppe, bd[0], typ), 0
                    self.sett[sid] = trinn0[(bd[0], typ)]
                    regel = regler.regeltekst(gruppe, 0, bd[1], **felles)
                elif len(trinn1[bd[0]]) >= regler.MINSTE_LIKE:
                    sid, utvidet = (gruppe, bd[0]), 1
                    self.sett[sid] = trinn1[bd[0]]
                    regel = regler.regeltekst(gruppe, 1, bd[1], **felles)
                else:
                    sid, utvidet = (gruppe,), 2
                    regel = regler.regeltekst(gruppe, 2, bd[1], **felles)
                self.like[o][gruppe] = (sid, utvidet, regel)
                self.stat["utvidet"][gruppe][utvidet] += 1
            uten_storrelse = sum(1 for o in medlemmer if egenskap[o][0] is None)
            uten_type = sum(1 for o in medlemmer if egenskap[o][0] is not None and egenskap[o][1] is None)
            if uten_storrelse:
                self.stat["utvidet_merknader"].append(
                    f"{regler.GRUPPENAVN[gruppe]}: {uten_storrelse} skoler har ikke elevtall i siste elevtall for nivået "
                    "og sammenlignes med hele gruppen (utgave 2).")
            if uten_type:
                self.stat["utvidet_merknader"].append(
                    f"{regler.GRUPPENAVN[gruppe]}: {uten_type} skoler har ingen "
                    + ("programprofil" if gruppe == "vgs" else "KOSTRA-gruppe (Svalbard)")
                    + " og starter på størrelsesbåndet alene (utgave 1).")

    def _program(self, orgnr, kode):
        t = self.tall.get((PROGRAM + kode, "alle"), {}).get(orgnr, {}).get(self.vgs_siste)
        return t[1] if t is not None and t[0] == "t" else 0

    # ------------------------------------------------------------ fordelinger

    def lag_sisteverdier(self):
        """For hver nøkkel: verdien i siste periode for skolene som teller i fordelingen."""
        self.sisteverdi = {}
        for nk in self.nokler:
            ut = {}
            enheter = self.tall.get(nk.par, {})
            for o in self.medlemmer[nk.gruppe]:
                linjer = enheter.get(o)
                if not linjer:
                    continue
                t = linjer.get(nk.siste)
                if nk.ind == MOBBING and nk.siste < MOBBING_FRA:
                    continue
                if regler.teller_i_fordeling(t):
                    ut[o] = regler.desimal(t[1])
            self.sisteverdi[nk.par] = ut
        self._fordeling = {}

    def fordeling(self, sett_id, medlemmer, nk):
        """Fordelingen for en nøkkel blant skolene i et sett. sett_id brukes bare til å huske svaret."""
        nokkel = (sett_id, nk.par)
        if nokkel not in self._fordeling:
            verdier = self.sisteverdi[nk.par]
            if len(verdier) < len(medlemmer):
                utvalgte = [v for o, v in verdier.items() if o in self._settmengde(sett_id, medlemmer)]
            else:
                utvalgte = [verdier[o] for o in medlemmer if o in verdier]
            self._fordeling[nokkel] = regler.fordeling(utvalgte, nk.des)
        return self._fordeling[nokkel]

    def _settmengde(self, sett_id, medlemmer):
        if sett_id not in self._mengder:
            self._mengder[sett_id] = frozenset(medlemmer)
        return self._mengder[sett_id]

    # ------------------------------------------------------------ skolebidrag

    def har_trinngruppe(self, orgnr, trinn):
        """Skolen har trinngruppen når den har elever på minst ett av trinnene i siste elevtall, eller
        tall i siste periode. Trinngruppen må høre til en av skolens grupper."""
        siste = self.bidragsiste[trinn]
        t = self.bidrag["alle"].get((BIDRAG, trinn), {}).get(orgnr, {}).get(siste)
        har_tall = t is not None and t[0] == "t"
        if regler.GRUPPE_FOR_TRINNGRUPPE[trinn] not in self.grupper[orgnr]:
            if har_tall:
                self.stat["bidrag_utenfor_gruppe"].append(f"{orgnr} ({trinn})")
            return False
        gs = self.elevtall(orgnr, self.gs_siste, "gs")
        return har_tall or bool(gs and sum(gs[t] for t in regler.TRINNGRUPPER[trinn]) > 0)

    def lag_bidrag(self):
        """Status for skolebidraget per skole og trinngruppe, og tellingene per område."""
        self.bstatus = {}             # orgnr -> {trinn: status}
        self.stat["bidragstatus"] = {t: Counter() for t in BIDRAG_TRINN}
        self.stat["privat_med_tall"] = []
        for o, s in self.sider.items():
            ut = {}
            for trinn in BIDRAG_TRINN:
                if not self.har_trinngruppe(o, trinn):
                    continue
                t = self.bidrag["alle"].get((BIDRAG, trinn), {}).get(o, {}).get(self.bidragsiste[trinn])
                if t is not None and t[0] == "t":
                    ut[trinn] = self._status(t, f"{o} {trinn}")
                    if s["eierform"] == "P":
                        self.stat["privat_med_tall"].append(f"{o} ({trinn})")
                elif s["eierform"] == "P":
                    ut[trinn] = "privat"
                else:
                    ut[trinn] = "ikke_beregnet"
                self.stat["bidragstatus"][trinn][ut[trinn]] += 1
            self.bstatus[o] = ut
        self._btelling = {}

    @staticmethod
    def _status(t, hvor):
        try:
            return regler.bidragsstatus(t[3], t[4])
        except regler.Regelfeil as feil:
            raise Byggstopp(f"skolebidrag for {hvor}: {feil}") from None

    def bidragtelling(self, sett_id, medlemmer, trinn):
        """[over, som, under, uten tall] blant skolene i settet som har trinngruppen."""
        nokkel = (sett_id, trinn)
        if nokkel not in self._btelling:
            c = Counter(self.bstatus[o].get(trinn) for o in medlemmer)
            self._btelling[nokkel] = [c["over"], c["som"], c["under"], c["ikke_beregnet"] + c["privat"]]
        return self._btelling[nokkel]

    def bidragpost_omraade(self, bokstav, nr, utvalg, trinn):
        """Posten for et område og et utvalg, eller None når kilden ikke har noe tall for det."""
        kilde = self.bidrag[utvalg]
        par = (BIDRAG, trinn)
        if bokstav == "I":
            linjer = kilde.get(par, {}).get("I", {})
        else:
            linjer = self.omraadelinjer(kilde, par, bokstav, nr)
        if not any(t[0] == "t" for t in linjer.values()):
            return None
        siste = self.bidragsiste[trinn]
        t = linjer.get(siste)
        hvor = f"{bokstav}{nr or ''} {utvalg} {trinn}"
        post = {"trinn": trinn, "utvalg": utvalg}
        if t is not None and t[0] == "t":
            post.update(status=self._status(t, hvor), periode=siste, v=regler.avrund(t[1], BIDRAG_DES),
                        lav=regler.avrund(t[3], BIDRAG_DES), hoy=regler.avrund(t[4], BIDRAG_DES), n=t[2])
        else:
            post.update(status="ikke_beregnet", periode=siste, v=None, lav=None, hoy=None, n=None)
        post["historikk"] = self._historikk(linjer, siste, hvor)
        return post

    def _historikk(self, linjer, siste, hvor):
        ut = []
        for p in sorted(linjer):
            t = linjer[p]
            if t[0] == "t" and (siste is None or p < siste):
                ut.append([p, self._status(t, f"{hvor} {p}"), regler.avrund(t[1], BIDRAG_DES),
                           regler.avrund(t[3], BIDRAG_DES), regler.avrund(t[4], BIDRAG_DES), t[2]])
        return ut

    def bidragfordeling_omraade(self, sett_id, medlemmer):
        return {trinn: self.bidragtelling(sett_id, medlemmer, trinn) for trinn in BIDRAG_TRINN}

    # ------------------------------------------------------------ skoler i nærheten

    def lag_naer(self):
        """Inntil seks nærmeste skoler med side som deler minst én gruppe. Luftlinje, én desimal."""
        punkter = sorted((s["pos"][0], s["pos"][1], o) for o, s in self.sider.items() if s.get("pos"))
        grupper = {o: frozenset(g) for o, g in self.grupper.items()}
        km_per_grad = regler.JORDRADIUS_KM * math.pi / 180
        self.naer = {o: [] for o in self.sider}
        antall = len(punkter)
        for i, (bredde, lengde, o) in enumerate(punkter):
            mine = grupper[o]
            # Haug med de seks beste så langt, dårligst øverst: lengst unna, og ved lik avstand høyest nummer.
            beste = []
            opp, ned = i + 1, i - 1
            while opp < antall or ned >= 0:
                d_opp = (punkter[opp][0] - bredde) * km_per_grad if opp < antall else math.inf
                d_ned = (bredde - punkter[ned][0]) * km_per_grad if ned >= 0 else math.inf
                if d_opp <= d_ned:
                    j, nedre_grense = opp, d_opp
                    opp += 1
                else:
                    j, nedre_grense = ned, d_ned
                    ned -= 1
                # Avstanden er aldri kortere enn forskjellen i breddegrad, så her kan letingen stoppe.
                if len(beste) == 6 and nedre_grense > -beste[0][0]:
                    break
                b2, l2, o2 = punkter[j]
                if not (mine & grupper[o2]):
                    continue
                d = regler.avstand_km((bredde, lengde), (b2, l2))
                kandidat = (-d, -int(o2), o2)
                if len(beste) < 6:
                    heapq.heappush(beste, kandidat)
                elif kandidat > beste[0]:
                    heapq.heapreplace(beste, kandidat)
            valgt = sorted((-minus_d, o2) for minus_d, _, o2 in beste)
            self.naer[o] = [[o2, self.sider[o2]["navn"], regler.avrund(d, 1)] for d, o2 in valgt]

    # ------------------------------------------------------------ filene

    def lag_filer(self):
        """Gir (relativ sti, objekt) for alle filene unntatt meta.json, én om gangen."""
        self.stat.update(flyttet=Counter(), ikke_flyttet_tall=Counter(), ikke_flyttet_enheter=set(),
                         celler=Counter(), nivaaord={}, faa=0, tom_uten_trinn=0, utvidet_merknader=[],
                         bidrag_utenfor_gruppe=[], privat_med_historikk=0, forbehold_utelatt=[])
        self._mengder = {}
        self.navnerekke = sorted(self.sider, key=lambda o: (regler.sorteringsnokkel(self.sider[o]["navn"]), o))
        self.i_kommune, self.i_fylke = {}, {}     # skolene med side i hvert område, sortert på navn
        for o in self.navnerekke:
            s = self.sider[o]
            self.i_kommune.setdefault(s["kommune"], []).append(o)
            self.i_fylke.setdefault(self.kommuner[s["kommune"]]["fylke"], []).append(o)
        self.lag_likesett()
        self.lag_sisteverdier()
        self.lag_bidrag()
        self.lag_naer()
        self.logg("grupper, fordelingsgrunnlag, skolebidrag og avstander er regnet")
        self._t_nokler = {}
        self.skolerad = {}            # orgnr -> posten skolen har i kommune- og fylkesfilen (uten «kommune»)
        for o in sorted(self.sider):
            yield f"skole/{o}.json", self.skolefil(o)
        self.logg("skolefilene er satt sammen")
        for nr in sorted(self.kommuner):
            yield f"kommune/{nr}.json", self.kommunefil(nr)
        for nr in sorted(self.fylker):
            yield f"fylke/{nr}.json", self.fylkefil(nr)
        yield "land.json", self.landfil()
        for gruppe in regler.GRUPPER:
            yield f"liste/{gruppe}.json", self.listefil(gruppe)
        yield "sok.json", self.sokfil()
        self.logg("kommune-, fylkes-, lands-, liste- og søkefilene er satt sammen")

    def _kommunepost(self, nr):
        return {"nr": nr, "navn": self.kommuner[nr]["navn"]}

    def _fylkepost(self, nr):
        return {"nr": nr, "navn": self.fylker[nr]["navn"]}

    def skolefil(self, o):
        s = self.sider[o]
        grupper = self.grupper[o]
        kommune = self.kommuner[s["kommune"]]
        adr = s.get("adr") or {}
        ut = {
            "orgnr": o,
            "navn": s["navn"],
            "kommune": self._kommunepost(kommune["nr"]),
            "fylke": self._fylkepost(kommune["fylke"]),
            "eierform": s["eierform"],
            "eier": (s.get("eier") or {}).get("navn"),
            "egen": o in self.egne_sett,
            "adr": {"gate": adr.get("gate"), "postnr": adr.get("postnr"), "sted": regler.pent_sted(adr.get("sted"))},
            "pos": [regler.avrund(s["pos"][0], 5), regler.avrund(s["pos"][1], 5)] if s.get("pos") else None,
            "nett": s.get("nett"),
            "maalform": s.get("maalform"),
            "grupper": list(grupper),
        }
        ut["elever"] = self.elevpost(o)
        ut["like"] = {}
        for gruppe in regler.ALLE_GRUPPER:
            if gruppe not in self.like[o]:
                continue
            sid, utvidet, regel = self.like[o][gruppe]
            ut["like"][gruppe] = {"regel": regel, "utvidet": utvidet, "antall": len(self.sett[sid]),
                                  "skoler": self.naermest_i_storrelse(o, gruppe, sid)}
        ut["bidrag"] = self.bidragposter_skole(o)
        ut["bidragGrunn"] = "vgs" if grupper == ["vgs"] else None
        tall = {}
        for nk in self.nokler:
            if not self.i_gruppe(o, nk.gruppe):
                continue
            linjer = self.tall.get(nk.par, {}).get(o)
            if not linjer:
                continue
            serie = self.serie(nk, o, linjer, skole=True)
            siste = linjer.get(nk.siste)
            land = self.tall[nk.par]["I"].get(nk.siste)
            skjult = nk.ind == MOBBING and nk.siste < MOBBING_FRA
            post = {"s": serie}
            if nk.nivaa == "intervall":
                post["iv"] = ([regler.avrund(siste[3], 1), regler.avrund(siste[4], 1)]
                              if siste is not None and siste[0] == "t" and siste[3] is not None
                              and siste[4] is not None and not skjult else None)
            nv = None if skjult else regler.nivaa(nk.nivaa, siste, land)
            post["nv"] = nv
            post["faa"] = False if skjult else regler.faa(siste)
            sid = self.like[o][nk.gruppe][0]
            post["like"] = self.fordeling(sid, self.sett[sid], nk)
            tall[nk.id] = post
            # Tellinger til rapporten
            celler = self.stat["celler"]
            for p, c, _ in serie:
                celler["tall" if regler.er_tall(c) else ("null" if c is None else c)] += 1
                if c is None and linjer.get(p) is not None and linjer[p][0] == "o":
                    et = self.elevtall(o, p, "vgs" if nk.gruppe == "vgs" else "gs")
                    if et is not None and sum(et[t] for t in nk.trinn) == 0:
                        self.stat["tom_uten_trinn"] += 1
            if nk.nivaa:
                self.stat["nivaaord"].setdefault(nk.nivaa, Counter())[nv or "ikke satt"] += 1
            if post["faa"]:
                self.stat["faa"] += 1
        ut["tall"] = tall
        ut["naer"] = self.naer[o]
        # Posten skolen har i tabellene på kommune- og fylkessiden.
        elever = self.gs_elever[o] if self.har_gs(o) else self.vgs_elever[o]
        self.skolerad[o] = {"orgnr": o, "navn": s["navn"], "grupper": list(grupper), "eierform": s["eierform"],
                            "egen": ut["egen"], "elever": elever, "bidrag": dict(self.bstatus[o]),
                            "t": {nk.id: self.siste_rad(nk, o) for nk in self.t_nokler(grupper)}}
        return ut

    def siste_rad(self, nk, o):
        linjer = self.tall.get(nk.par, {}).get(o) or {}
        c, n = self.rad(nk, o, linjer, nk.siste, True)
        return [nk.siste, c, n]

    def t_nokler(self, grupper):
        """Nøklene i tabellene: hovedvariantene for hovedtall og tall som kan velges i listene."""
        merke = tuple(grupper)
        if merke not in self._t_nokler:
            gs = "b" in grupper or "u" in grupper
            self._t_nokler[merke] = [
                nk for nk in self.nokler
                if nk.visrolle == "hoved" and (self.ind[nk.ind]["rang"] == "hoved" or self.ind[nk.ind]["liste"])
                and (nk.gruppe in grupper or (nk.gruppe == "gs" and gs))]
        return self._t_nokler[merke]

    def elevpost(self, o):
        """Elevtallet på skolesiden. For en skole med både grunnskole og videregående gjelder posten
        grunnskolen, og den videregående delen ligger i tillegget «vgs» med samme form."""
        deler = []
        if self.har_gs(o):
            deler.append(self._elevdel(o, "gs"))
        if "vgs" in self.grupper[o]:
            deler.append(self._elevdel(o, "vgs"))
        ut = deler[0]
        if len(deler) == 2:
            ut["vgs"] = deler[1]
        return ut

    def _elevdel(self, o, nivaa):
        vgs = nivaa == "vgs"
        ind, periode = (ELEVER_VGS, self.vgs_siste) if vgs else (ELEVER_GS, self.gs_siste)
        et = self.elevtall(o, periode, nivaa)
        trinnene = regler.VGS_TRINN if vgs else regler.B_TRINN + regler.U_TRINN
        program = []
        if vgs and et:
            for post in self.oppsett["indikatorer"]:
                pind = post["ind"]
                if not pind.startswith(PROGRAM) or pind[len(PROGRAM):] in PROGRAM_SAMLET:
                    continue
                t = self.tall.get((pind, "alle"), {}).get(o, {}).get(periode)
                if t is not None and t[0] == "t" and t[1] > 0:
                    navn = self.katalog[pind]["navn"]
                    if navn.startswith(PROGRAM_NAVN_FORAN):
                        navn = navn[len(PROGRAM_NAVN_FORAN):]
                    program.append({"kode": pind[len(PROGRAM):], "navn": navn, "elever": regler.avrund(t[1], 0)})
        nk = self.nokkel.get((ind, "alle"))
        serie = self.serie(nk, o, self.tall.get(nk.par, {}).get(o) or {}, skole=False) if nk else []
        return {
            "periode": periode,
            "alle": regler.avrund(et["alle"], 0) if et and et["alle"] > 0 else None,
            "trinn": {t: regler.avrund(et[t], 0) for t in trinnene if et[t] > 0} if et else {},
            "program": program,
            "serie": serie,
        }

    def naermest_i_storrelse(self, o, gruppe, sid):
        """Inntil åtte andre skoler i settet med elevtall nærmest skolens."""
        egen = self.storrelse(o, gruppe)
        if egen is None:
            return []
        kandidater = []
        for o2 in self.sett[sid]:
            st = self.storrelse(o2, gruppe)
            if o2 != o and st is not None:
                kandidater.append((abs(st - egen), o2, st))
        return [[o2, self.sider[o2]["navn"], self.kommunevisning[self.sider[o2]["kommune"]], regler.avrund(st, 0)]
                for _, o2, st in heapq.nsmallest(8, kandidater)]

    def bidragposter_skole(self, o):
        s = self.sider[o]
        kommune = self.kommuner[s["kommune"]]
        ut = []
        for trinn in BIDRAG_TRINN:
            status = self.bstatus[o].get(trinn)
            if status is None:
                continue
            siste = self.bidragsiste[trinn]
            linjer = self.bidrag["alle"].get((BIDRAG, trinn), {}).get(o, {})
            post = {"trinn": trinn, "status": status, "periode": siste,
                    "v": None, "lav": None, "hoy": None, "n": None, "faktisk": None, "forventet": None}
            t = linjer.get(siste)
            if status in ("over", "som", "under"):
                post.update(v=regler.avrund(t[1], BIDRAG_DES), lav=regler.avrund(t[3], BIDRAG_DES),
                            hoy=regler.avrund(t[4], BIDRAG_DES), n=t[2],
                            faktisk=self._bidragverdi(BIDRAG_FAKTISK, trinn, o, siste),
                            forventet=self._bidragverdi(BIDRAG_FORVENTET, trinn, o, siste))
            post["historikk"] = self._historikk(linjer, siste, f"{o} {trinn}")
            if status == "privat" and post["historikk"]:
                self.stat["privat_med_historikk"] += 1
            gruppe = regler.GRUPPE_FOR_TRINNGRUPPE[trinn]
            if gruppe in self.like[o]:
                sid = self.like[o][gruppe][0]
                like = self.bidragtelling(("like",) + sid, self.sett[sid], trinn)
            else:
                like = None
            post["fordeling"] = {
                "kommune": self.bidragtelling(("K", kommune["nr"]), self.i_kommune[kommune["nr"]], trinn),
                "fylke": self.bidragtelling(("F", kommune["fylke"]), self.i_fylke[kommune["fylke"]], trinn),
                "land": self.bidragtelling(("I",), self.alle_sider, trinn),
                "like": like,
            }
            ut.append(post)
        return ut

    def _bidragverdi(self, ind, trinn, enhet, periode):
        t = self.bidrag["alle"].get((ind, trinn), {}).get(enhet, {}).get(periode)
        return regler.avrund(t[1], BIDRAG_DES) if t is not None and t[0] == "t" else None

    def omraadetall(self, bokstav, nr):
        tall = {}
        # Elevtallet for hele området avgjør om en tom linje for et trinn betyr 0. Det hentes på samme
        # måte som de andre linjene, så et tall flyttet fra et gammelt nummer blir med.
        alle_linjer = None
        if bokstav != "I" and any(nk.nulltom for nk in self.nokler):
            alle_linjer = self.omraadelinjer(self.tall, (ELEVER_GS, "alle"), bokstav, nr, tell=False)
        for nk in self.nokler:
            if bokstav == "I":
                linjer = self.tall.get(nk.par, {}).get("I", {})
            else:
                linjer = self.omraadelinjer(self.tall, nk.par, bokstav, nr)
            if linjer:
                tall[nk.id] = {"s": self.serie(nk, bokstav + (nr or ""), linjer,
                                               alle_linjer=alle_linjer if nk.nulltom else None)}
        return tall

    def kommunefil(self, nr):
        k = self.kommuner[nr]
        skoler = self.i_kommune.get(nr, [])
        bidrag = [p for p in (self.bidragpost_omraade("K", nr, "off", trinn) for trinn in BIDRAG_TRINN) if p]
        return {
            "nr": nr,
            "navn": k["navn"],
            "andreNavn": list(k.get("andreNavn") or []),
            "fylke": self._fylkepost(k["fylke"]),
            "tall": self.omraadetall("K", nr),
            "bidrag": bidrag,
            "bidragFordeling": self.bidragfordeling_omraade(("K", nr), skoler),
            "skoler": [self.skolerad[o] for o in skoler],
        }

    def fordelinger_omraade(self, sett_id, skoler):
        ford = {}
        mengde = frozenset(skoler)
        for gruppe in regler.ALLE_GRUPPER:
            medlemmer = [o for o in self.medlemmer[gruppe] if o in mengde]
            ford[gruppe] = {nk.id: self.fordeling(sett_id + (gruppe,), medlemmer, nk)
                            for nk in self.nokler if nk.gruppe == gruppe}
        return ford

    def fylkefil(self, nr):
        f = self.fylker[nr]
        skoler = self.i_fylke.get(nr, [])
        kommuner = sorted((k for k in self.kommuner.values() if k["fylke"] == nr),
                          key=lambda k: (regler.sorteringsnokkel(k["navn"]), k["nr"]))
        bidrag = [p for p in (self.bidragpost_omraade("F", nr, utvalg, trinn)
                              for trinn in BIDRAG_TRINN for utvalg in ("off", "priv")) if p]
        return {
            "nr": nr,
            "navn": f["navn"],
            "andreNavn": list(f.get("andreNavn") or []),
            "kommuner": [{"nr": k["nr"], "navn": k["navn"], "skoler": len(self.i_kommune.get(k["nr"], []))}
                         for k in kommuner],
            "tall": self.omraadetall("F", nr),
            "bidrag": bidrag,
            "bidragFordeling": self.bidragfordeling_omraade(("F", nr), skoler),
            "ford": self.fordelinger_omraade(("F", nr), skoler),
            "skoler": [dict(self.skolerad[o], kommune=self.sider[o]["kommune"]) for o in skoler],
        }

    def landfil(self):
        utvalg = {}
        for u in ("off", "priv"):
            utvalg[u] = {}
            for nk in self.nokler:
                linjer = self.utv[u].get(nk.par, {}).get("I")
                if linjer:
                    utvalg[u][nk.id] = {"s": self.serie(nk, "I", linjer)}
        bidrag = [p for p in (self.bidragpost_omraade("I", None, u, trinn)
                              for trinn in BIDRAG_TRINN for u in ("off", "priv")) if p]
        return {
            "tall": self.omraadetall("I", None),
            "utvalg": utvalg,
            "bidrag": bidrag,
            "bidragFordeling": self.bidragfordeling_omraade(("I",), self.alle_sider),
            "ford": self.fordelinger_omraade(("I",), self.alle_sider),
        }

    def listekolonner(self, gruppe):
        """Nøklene med liste som er hovedvariant for gruppen, i oppsettets rekkefølge. Tall for hele
        grunnskolen (variant «alle») står i både b og u."""
        return [nk for nk in self.nokler if self.ind[nk.ind]["liste"] and nk.visrolle == "hoved"
                and (nk.gruppe == gruppe or (nk.gruppe == "gs" and gruppe != "vgs"))]

    def listefil(self, gruppe):
        kolonner = self.listekolonner(gruppe)
        skoler = []
        for o in self.navnerekke:
            if gruppe not in self.grupper[o]:
                continue
            s = self.sider[o]
            rader = [self.siste_rad(nk, o) for nk in kolonner]
            st = self.storrelse(o, gruppe)
            skoler.append([o, s["navn"], s["kommune"], s["eierform"], regler.avrund(st, 0) if st is not None else None,
                           [r[1] for r in rader], [r[2] for r in rader]])
        return {"gruppe": gruppe, "kolonner": [nk.id for nk in kolonner],
                "periode": {nk.id: nk.siste for nk in kolonner}, "skoler": skoler}

    def sokfil(self):
        kommuner = sorted(self.kommuner.values(), key=lambda k: (regler.sorteringsnokkel(k["navn"]), k["nr"]))
        return {
            "skoler": [[o, self.sider[o]["navn"], self.sider[o]["kommune"], regler.gruppetegn(self.grupper[o]),
                        self.sider[o]["eierform"]] for o in self.navnerekke],
            "kommuner": [[k["nr"], k["navn"], k["fylke"]] for k in kommuner],
            "fylker": [[nr, self.fylker[nr]["navn"]] for nr in sorted(self.fylker)],
        }

    # ------------------------------------------------------------ meta.json

    def kilder(self):
        versjon = {"nsr": self.registerkilde.get("nyeste_endring_i_nsr"), "eu": None, "sb": None, "kommuner": None}
        stempler = sorted({m for t in self.katalogtekster if "OppdatertDatoTid" in t for m in _TIDSSTEMPEL.findall(t)})
        if stempler:
            versjon["eu"] = stempler[-1]
        merker = sorted({m for t in self.katalogtekster for m in _VERSJONSMERKE.findall(t)})
        if merker:
            versjon["sb"] = ", ".join(merker)
        ut = []
        for kid, navn, utgiver, mapper in KILDER:
            datoer = []
            for mappe in mapper:
                sti = self.raadata / mappe / "manifest.jsonl"
                try:
                    with open(sti, encoding="utf-8") as f:
                        for linje in f:
                            if linje.strip():
                                hentet = json.loads(linje).get("hentet")
                                if isinstance(hentet, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}.*", hentet):
                                    datoer.append(hentet[:10])
                except FileNotFoundError:
                    raise Byggstopp(f"mangler manifestet {sti}, som sier når kilden «{navn}» ble hentet") from None
                except json.JSONDecodeError as feil:
                    raise Byggstopp(f"{sti} er ikke gyldig JSON-linjer: {feil}") from None
            if not datoer:
                raise Byggstopp(f"manifestene for kilden «{navn}» har ingen dato for henting")
            ut.append({"id": kid, "navn": navn, "utgiver": utgiver, "hentet": max(datoer), "versjon": versjon[kid]})
        return ut

    def metatekster_uten_katalog(self):
        """Tekstene i meta.json som kommer fra oppsettet og bygget, ikke fra katalogene."""
        ut = [self.eier["navn"], self.eier["bunntekst"], self.eier["skoletekst"]]
        ut += [tekst for post in self.oppsett["deler"] for tekst in post.values()]
        ut += list(self.oppsett["merker"].values()) + list(self.oppsett["variantnavn"].values())
        ut += [post[felt] for post in self.oppsett["grupper"].values() for felt in ("navn", "flertall")]
        ut += [post[felt] for post in self.oppsett["indikatorer"] for felt in ("kort", "forklaring")]
        ut += list(CELLETEKST.values()) + [felt for kilde in KILDER for felt in kilde[1:3]]
        return [tekst for tekst in ut if isinstance(tekst, str)]

    def _uten_enheter_uten_side(self, ind, tekster):
        """Forbeholdene uten dem som nevner organisasjonsnummeret til en enhet uten side.

        Katalogens forbehold er skrevet for mellomlageret og kan peke på enkeltenheter. En enhet uten
        side skal ikke stå i filene (datakontrakten punkt 9), så et slikt forbehold tas ikke med.
        Det står i byggrapporten.
        """
        ut = []
        for tekst in tekster:
            if any(nr not in self.sider for nr in _NI_SIFFER.findall(tekst)):
                if (ind, tekst) not in self.stat["forbehold_utelatt"]:
                    self.stat["forbehold_utelatt"].append((ind, tekst))
            else:
                ut.append(tekst)
        return ut

    def metafil(self, versjon):
        kilder = self.kildeliste
        ind = {}
        for i, post in self.ind.items():
            kat = self.katalog[i]
            varianter = [nk for nk in self.nokler if nk.ind == i]
            ind[i] = {
                "navn": kat["navn"],
                "kort": post["kort"],
                "forklaring": post["forklaring"],
                "enhet": kat["maaleenhet"],
                "des": kat["desimaler"],
                "lavBedre": kat["lavBedre"],
                "del": post["del"],
                "rang": post["rang"],
                "rolle": post.get("rolle"),
                "til": post.get("til"),
                "nivaa": post["nivaa"],
                "liste": post["liste"],
                "merke": list(post.get("merke", [])),
                "vis": post["vis"],
                "kilde": kat["kilde"]["rapport"],
                "nBetyr": kat["n_betyr"],
                "forbehold": self._uten_enheter_uten_side(i, kat["forbehold"]),
                "aarForbehold": {p: t for p, t in ((p, self._uten_enheter_uten_side(i, t if isinstance(t, list) else [t]))
                                                   for p, t in sorted(kat["aar_forbehold"].items())) if t},
                "perioder": {nk.variant: list(nk.perioder) for nk in varianter},
                "siste": {nk.variant: nk.siste for nk in varianter},
            }
        bkat = self.katalog[BIDRAG]
        ordinaere_kommuner = sum(1 for k in self.kommuner.values() if not k.get("merke"))
        ordinaere_fylker = sum(1 for f in self.fylker.values() if not f.get("merke"))
        return {
            "proveversjon": True,
            "hentet": max(k["hentet"] for k in kilder),
            "versjon": versjon,
            "eier": {"navn": self.eier["navn"], "bunntekst": self.eier["bunntekst"], "skoletekst": self.eier["skoletekst"]},
            "kilder": kilder,
            "antall": {"skoler": len(self.sider), "b": len(self.medlemmer["b"]), "u": len(self.medlemmer["u"]),
                       "vgs": len(self.medlemmer["vgs"]), "kommuner": ordinaere_kommuner, "fylker": ordinaere_fylker},
            "deler": self.oppsett["deler"],
            "merker": self.oppsett["merker"],
            "variantnavn": self.oppsett["variantnavn"],
            "grupper": {g: {"navn": self.oppsett["grupper"][g]["navn"], "flertall": self.oppsett["grupper"][g]["flertall"]}
                        for g in regler.ALLE_GRUPPER},
            "celletekst": dict(CELLETEKST),
            "fylker": [{"nr": nr, "navn": self.fylker[nr]["navn"], "skoler": len(self.i_fylke.get(nr, []))}
                       for nr in sorted(self.fylker)],
            "ind": ind,
            "bidrag": {
                "perioder": {t: list(self.bidragperioder[t]) for t in BIDRAG_TRINN},
                "siste": dict(self.bidragsiste),
                "enhet": dict(BIDRAG_ENHET),
                "kilde": bkat["kilde"]["rapport"],
                "forbehold": self._uten_enheter_uten_side(BIDRAG, bkat["forbehold"]),
            },
        }

    # ------------------------------------------------------------ hele bygget

    def kjor(self):
        """Leser alt, setter sammen filene og kontrollerer dem. Gir {relativ sti: byte}."""
        self.les_oppsett()
        self.les_register()
        self.logg("oppsett, kataloger og register er lest")
        self.les_tall()
        self.finn_perioder()
        self.avgjor_sider()
        self.kildeliste = self.kilder()
        form = data_kontroll.Formkontroll(self)
        byte = {}
        # Hver fil kontrolleres mot formen i kontrakten og gjøres så om til byte.
        for sti, obj in self.lag_filer():
            form.fil(sti, obj)
            byte[sti] = til_json(obj)
        sha = hashlib.sha256()
        for sti in sorted(byte):
            sha.update(byte[sti])
        self.versjon = sha.hexdigest()[:12]
        meta = self.metafil(self.versjon)
        form.fil("meta.json", meta)
        byte["meta.json"] = til_json(meta)
        self.kontroller.append(("Alle filene følger formen i datakontrakten", "avvik" if form.feil else "ok",
                                f"{len(form.feil)} avvik" if form.feil else f"{len(byte)} filer"))
        if form.feil:
            raise Byggstopp("filer som ikke følger datakontrakten: " + "; ".join(form.feil[:20])
                            + (f" … og {len(form.feil) - 20} til" if len(form.feil) > 20 else ""))
        self.logg("formen er kontrollert mot datakontrakten")
        stopp = []
        for kontroll, grunnlag, avvik in data_kontroll.kontroller_innhold(byte, self, form):
            tekst = "; ".join(avvik[:10]) + (f" … og {len(avvik) - 10} til" if len(avvik) > 10 else "")
            self.kontroller.append((kontroll, "avvik" if avvik else "ok", tekst if avvik else grunnlag))
            if avvik:
                stopp.append(f"{kontroll}: {tekst}")
        self.kontroller.append(("Antall bak skjermede tall følger ikke med", "ok",
                                "antallet leses aldri inn for skjermede linjer, og formkontrollen krever n lik null "
                                "for alle celler som ikke er tall"))
        if stopp:
            raise Byggstopp("innhold som aldri skal stå i filene: " + " | ".join(stopp))
        self.logg("innholdet er kontrollert")
        self.stat["filer"] = len(byte)
        self.stat["byte"] = sum(len(b) for b in byte.values())
        storst = max(sorted(byte), key=lambda s: len(byte[s]))
        self.stat["storste_fil"] = (storst, len(byte[storst]))
        self.stat["byte_per_mappe"], self.stat["filer_per_mappe"] = Counter(), Counter()
        for sti, b in byte.items():
            mappe = sti.split("/")[0] + "/" if "/" in sti else sti
            self.stat["byte_per_mappe"][mappe] += len(b)
            self.stat["filer_per_mappe"][mappe] += 1
        return byte


def skriv_filer(byte, ut):
    """Skriver filene til en kladdemappe ved siden av utmappen, leser dem tilbake og bytter mappen inn."""
    ut = Path(ut)
    kladd = ut.with_name(ut.name + ".kladd")
    gammel = ut.with_name(ut.name + ".gammel")
    for mappe in (kladd, gammel):
        if mappe.exists():
            shutil.rmtree(mappe)
    try:
        for sti in sorted(byte):
            maal = kladd / sti
            maal.parent.mkdir(parents=True, exist_ok=True)
            with open(maal, "wb") as f:
                f.write(byte[sti])
        for sti in sorted(byte):
            with open(kladd / sti, "rb") as f:
                if f.read() != byte[sti]:
                    raise Byggstopp(f"{sti} ble ikke skrevet riktig til kladdemappen")
        if ut.exists():
            os.replace(ut, gammel)
        try:
            os.replace(kladd, ut)
        except OSError:
            if gammel.exists():
                os.replace(gammel, ut)
            raise
    except OSError as feil:
        if kladd.exists():
            shutil.rmtree(kladd, ignore_errors=True)
        raise Byggstopp(f"kunne ikke skrive til {ut}: {feil}") from None
    except Byggstopp:
        shutil.rmtree(kladd, ignore_errors=True)
        raise
    if gammel.exists():
        shutil.rmtree(gammel)


def bygg(mellomlager=None, oppsett=None, ut=None, raadata=None, rapport=None, logg=None, feil_ut=None):
    """Kjører hele bygget. Gir 0 når filene er skrevet, 1 når bygget stoppet uten å skrive noe.

    Uten argumenter leses repoets mellomlager/, oppsett/ og raadata/, og filene skrives til nettside/data/.
    """
    feil_ut = feil_ut or sys.stderr
    mellomlager = Path(mellomlager) if mellomlager else ROT / "mellomlager"
    oppsett = Path(oppsett) if oppsett else ROT / "oppsett"
    ut = Path(ut) if ut else ROT / "nettside" / "data"
    raadata = Path(raadata) if raadata else ROT / "raadata"
    rapport = Path(rapport) if rapport else mellomlager / "rapport" / "bygg.md"
    b = Bygg(mellomlager, oppsett, raadata, logg=logg)
    try:
        byte = b.kjor()
        tekst = data_rapport.lag_rapport(b)
        if "@" in tekst:
            raise Byggstopp("byggrapporten inneholder krøllalfa")
        skriv_filer(byte, ut)
    except Byggstopp as feil:
        print(f"STOPPET: {feil}", file=feil_ut)
        return 1
    rapport.parent.mkdir(parents=True, exist_ok=True)
    midlertidig = rapport.with_name(rapport.name + ".tmp")
    with open(midlertidig, "w", encoding="utf-8") as f:
        f.write(tekst)
    os.replace(midlertidig, rapport)
    b.logg(f"skrev {b.stat['filer']} filer ({b.stat['byte'] / 1e6:.1f} MB) til {ut}, versjon {b.versjon}")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description="Bygger datafilene nettsidene leser (docs/datakontrakt.md).")
    p.add_argument("--mellomlager", help="mappen med tall/, katalog/ og register/ (standard: mellomlager/ i repoet)")
    p.add_argument("--oppsett", help="mappen med indikatorer.json, eier.json, oppdiktet.json, utelat.json og ta_med.json")
    p.add_argument("--raadata", help="mappen med manifestene som sier når kildene ble hentet")
    p.add_argument("--ut", help="mappen datafilene skrives til (standard: nettside/data/ i repoet)")
    p.add_argument("--rapport", help="byggrapporten (standard: rapport/bygg.md i mellomlageret)")
    p.add_argument("--stille", action="store_true", help="skriv ikke framdrift")
    a = p.parse_args(argv)
    return bygg(a.mellomlager, a.oppsett, a.ut, a.raadata, a.rapport,
                logg=None if a.stille else lambda t: print(t, file=sys.stderr))


if __name__ == "__main__":
    sys.exit(main())
