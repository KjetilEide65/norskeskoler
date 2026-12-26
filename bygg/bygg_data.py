#!/usr/bin/env python3
"""Bygger datafilene nettsidene leser, fra mellomlageret og oppsettet.

    python3 -I bygg/bygg_data.py
    python3 -I bygg/bygg_data.py --mellomlager <mappe> --oppsett <mappe> --raadata <mappe> --ut <mappe>

Leser:
    mellomlager/tall/*.jsonl.gz      linjene (docs/mellomformat.md)
    mellomlager/katalog/*.json       hva hvert tall er, og hva det bygger på
    mellomlager/register/*.json      skoler, kommuner og fylker (formen står øverst i bygg/les_register.py)
    mellomlager_tillegg/             tall/ og katalog/ fra Udirs andre uttrekk, i samme form (mapper ved siden av
    mellomlager_sporsmal/            mellomlageret, se TILLEGG), de fire enkeltspørsmålene i Elevundersøkelsen, og
    mellomlager_ssb/                 gjennomføring fra SSB, med visning/ssb.json (bygg/data_gjennomforing.py)
    oppsett/indikatorer.json         hvilke tall som vises hvor
    oppsett/tilbud.json              programområder, fag, SFO, mestringsnivå og gjennomføring (bygg/data_tilbud.py)
    oppsett/tekster.json             tekstene leserne ser, og visningsnavn på skoler (bygg/data_tekster.py)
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
import traceback
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bygg import data_gjennomforing, data_kontroll, data_rapport, data_tekster, data_tilbud, mellom  # noqa: E402
from bygg import data_regler as regler  # noqa: E402

ROT = Path(__file__).resolve().parent.parent

# Mellomlagre ved siden av hovedmappen, med samme form. Navnene på indikatorene kolliderer ikke. Et nytt
# uttrekk legges til her, og i kontroll/sjekk_data.py.
TILLEGG = ("mellomlager_tillegg", "mellomlager_sporsmal", "mellomlager_ssb")
SSB = "mellomlager_ssb"
ELEVER_GS, ELEVER_VGS = "elever", "velever"
PROGRAM, PROGRAM_SAMLET, PROGRAM_NAVN_FORAN = data_tilbud.PROGRAM, data_tilbud.PROGRAM_SAMLET, data_tilbud.PROGRAM_NAVN_FORAN
# Mobbetall for skoler og kommuner vises fra denne perioden (docs/beslutninger.md punkt 5). Regelen er ikke
# knyttet til ett fast navn: den gjelder hver indikator i oppsettet som har «mobb» i id, navn eller
# korttekst, og en indikator kan sette sin egen grense med feltet «visFra» i oppsettet. Bygget stopper når
# ingen indikator i oppsettet er kjent som mobbetall, så regelen ikke kan falle bort ved et navnebytte.
MOBBING_MONSTER, MOBBING_FRA = re.compile(r"mobb", re.IGNORECASE), "2023-24"
SVARPROSENT = "svarprosent"               # rollen i oppsettet for svarprosenten i en undersøkelse
# Dekningen i siste periode mot perioden før: bygget stopper når færre enn halvparten så mange skoler har
# tall, og perioden før hadde minst 20. Da har landstallet trolig kommet før skoletallene.
DEKNING_MINST, DEKNING_ANDEL = 20, 0.5
# Forbeholdene som forklarer cellen «x» i meta.json. Hvert er en regel som gjelder nøyaktig der cellene er «x»,
# og tas bare med for indikatorer som har slike celler. Tekstene skal stå ordrett i «vurdert» i oppsett/tekster.json.
FORBEHOLD_UTLEDBAR = "Tall for kommuner og fylker vises ikke når de kunne røpet et skjermet tall for en skole."
FORBEHOLD_DEL = ("Tallet for hele trinnet vises ikke når det ville gjort det mulig å regne ut et skjermet tall for "
                 "studieforberedende eller yrkesfag.")
FORBEHOLD_UTLEDBAR_OG_DEL = ("Tall for kommuner, fylker og hele trinnet vises ikke når de kunne røpet et skjermet "
                             "tall.")       # i stedet for de to over når begge gjelder
FORBEHOLD_SPORSMAAL = ("Tallet vises ikke når det ville gjort det mulig å regne seg fram til et tall Utdanningsdirektoratet har skjermet "
                       "for et av spørsmålene det bygger på.")
FORBEHOLD_SVARPROSENT = ("Svarprosenten vises ikke når et annet tall fra undersøkelsen er skjermet eller vises ikke for samme "
                         "trinn og år, og ingen av tallene vises med antall svar. For en kommune eller et fylke vises den heller "
                         "ikke når den ville vist svarprosenten ved en skole som ikke viser sin.")
FORBEHOLD_FAA_PERSONER = "Andelen vises ikke når den er regnet av færre enn 5 personer."
FORBEHOLD_FAA_PAA_TRINNET = "Andelen vises ikke når den gjelder færre enn 5 elever på trinnet."
# Studieforberedende og yrkesfag: den ene delen gjelder for få, og den andre og det samlede tallet ville gitt den.
FORBEHOLD_ANDRE_DELEN = ("Kan ikke andelen for den ene av studieforberedende og yrkesfag vises, vises heller ikke den andre. "
                         "Ellers kunne den regnes ut.")
# Fritatt og ikke deltatt på nasjonale prøver, i stedet for teksten om færre enn 5 elever.
FORBEHOLD_IKKE_DELTOK = ("Andelen vises ikke når den kunne røpet en skjermet andel for samme trinn. Den vises heller ikke når den "
                         "gjelder færre enn 5 elever på trinnet.")
FORBEHOLD_MOBBING = ("Mobbetall for skoler og kommuner vises ikke for skoleårene før {fra}, fordi Utdanningsdirektoratet skjermet dem "
                     "på en annen måte. Det samme gjelder fylker med bare én kommune.")
FORBEHOLD_VIS_FRA = "Tall for skoler og kommuner vises ikke for årene før {fra}. Det samme gjelder fylker med bare én kommune."
EGNE_FORBEHOLD = [FORBEHOLD_UTLEDBAR, FORBEHOLD_DEL, FORBEHOLD_UTLEDBAR_OG_DEL, FORBEHOLD_SPORSMAAL, FORBEHOLD_SVARPROSENT,
                  FORBEHOLD_FAA_PERSONER, FORBEHOLD_FAA_PAA_TRINNET, FORBEHOLD_ANDRE_DELEN, FORBEHOLD_IKKE_DELTOK, FORBEHOLD_MOBBING,
                  FORBEHOLD_VIS_FRA]
PROSENT = "prosent"                       # katalogens måleenhet for andeler
MEDIAN = "median"                         # feltet «maal» i oppsettet for medianer
_MEDIANNAVN = re.compile(r"median|midterste eleven", re.IGNORECASE)      # slik katalogen navngir dem
# Delene et samlet tall består av: «til» og «rolle» i oppsettet, eller variantene vg1.SFB og vg1.YRK av vg1.
DELROLLER = ("studieforberedende", "yrkesfag")
DELVARIANTER = (".SFB", ".YRK")
# Rollene for andelen fritatt og andelen som ikke deltok på en prøve. De vises bare sammen.
IKKE_DELTOK = ("fritatt", "ikke_deltatt")
BIDRAG, BIDRAG_FAKTISK, BIDRAG_FORVENTET = "bidrag", "bidrag.faktisk", "bidrag.forventet"
BIDRAG_IND = (BIDRAG, BIDRAG_FAKTISK, BIDRAG_FORVENTET)
BIDRAG_TRINN = ("1-4", "5-7", "8-10")
BIDRAG_ENHET = {"1-4": "skalapoeng", "5-7": "skalapoeng", "8-10": "karakterpoeng"}
BIDRAG_DES = 1
VISROLLER = ("hoved", "inntak", "flere")
# Flagg i registeret som alene holder en enhet utenfor (docs/beslutninger.md punkt 3). Enkeltskoler som
# flagget treffer feil, tas med gjennom oppsett/ta_med.json.
UTE_FLAGG = ("voksenopplaering", "nettskole", "eksamenskontor", "fengselsundervisning", "sykehusskole",
             "spesialskole", "utland", "fylkeskommunal_grunnskole", "godkjenning_lagt_ned")
CELLETEKST = {
    "s": "Skjermet av Utdanningsdirektoratet av hensyn til personvern",
    "u": "Tallet i kilden er åpenbart feil",
    "g": "Skolen har ikke trinnet",
    "x": "Vises ikke",
    "null": "Ikke publisert",
}
# (id, navn, utgiver, mapper under raadata/ med manifest.jsonl). SSB kommer i tillegg, fra visning/ssb.json.
KILDER = (
    ("nsr", "Nasjonalt skoleregister", "Utdanningsdirektoratet", ("nsr",)),
    ("eu", "Elevundersøkelsen", "Utdanningsdirektoratet", ("eu",)),
    ("sb", "Udirs statistikkbank", "Utdanningsdirektoratet",
     ("statistikkbank/grunnskole", "statistikkbank/videregaende")),
    ("sb_tillegg", "Udirs statistikkbank: tall delt på yrkesfag og studieforberedende, programområder, fag, SFO og mestringsnivå",
     "Utdanningsdirektoratet", ("statistikkbank2",)),
    ("kommuner", "Kommuneinndelingen", "Kartverket, med historikk og KOSTRA-grupper fra Utdanningsdirektoratets NXR",
     ("kommuner",)),
)
# Lisensene kildene selv oppgir (docs/tekstkontroll.md): (navn, lenke).
NLOD = ("Norsk lisens for offentlige data (NLOD)", "https://data.norge.no/nlod/no/2.0")
LISENS = {"nsr": NLOD, "eu": NLOD, "sb": NLOD, "sb_tillegg": NLOD,
          "kommuner": ("CC BY 4.0, © Kartverket. Opplysningene fra Utdanningsdirektoratet: NLOD",
                       "https://creativecommons.org/licenses/by/4.0/deed.no")}
_ORGNR = re.compile(r"\d{9}")
_NI_SIFFER = re.compile(r"(?<!\d)\d{9}(?!\d)")
_TIDSSTEMPEL = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")
_VERSJONSMERKE = re.compile(r"versjonsmerke: ([0-9A-Za-z_:\-]+)")
_SKOLEAAR = re.compile(r"\d{4}-\d{2}")
_INGEN = (None,)


class Byggstopp(Exception):
    """Bygget kan ikke fullføres. Ingenting skrives."""


class Nokkel:
    """Ett tall nettstedet viser: en indikator og en variant, med det bygget trenger om den."""
    __slots__ = ("ind", "variant", "id", "par", "gruppe", "visgruppe", "visrolle", "des", "nivaa", "trinn",
                 "perioder", "siste", "elevtrinn", "vis_fra", "svarprosent", "andel", "nevnerpar", "teller_elever",
                 "prosent", "median", "svarpar", "deler", "utfall", "sporsmaal", "antall_sporsmaal", "samlet", "andre_del", "svarprosentpar",
                 "sammen", "skala")

    def __init__(self, ind, variant, visgruppe, visrolle, des, nivaa, vis_fra=None, svarprosent=False, andel=False,
                 n_betyr=None, prosent=False, median=False):
        self.ind, self.variant = ind, variant
        self.id = f"{ind}|{variant}"
        self.par = (ind, variant)
        self.visgruppe, self.visrolle = visgruppe, visrolle
        self.gruppe = regler.gruppe_for(variant, visgruppe)
        self.des, self.nivaa = des, nivaa
        self.trinn = regler.trinn_for(variant, self.gruppe)
        self.perioder, self.siste = [], None
        # Elevtallet på ett trinn. Et trinn uten elever er «g» for skoler. I grunnskolen skriver kilden aldri 0
        # (docs/mellomformat.md, tillegget), i videregående står det 0.
        self.elevtrinn = (ind in (ELEVER_GS, ELEVER_VGS) or ind.startswith(PROGRAM)) and len(self.trinn) == 1
        # Skoler og kommuner viser «x» før denne perioden (mobbetall). None: ingen slik grense.
        self.vis_fra = vis_fra
        self.svarprosent = svarprosent
        # En andel i prosent som ikke er et mobbetall, vises ikke når nevneren er under 5 personer. Oppgir kilden
        # ikke nevneren (svarprosent, fritatt og ikke deltatt), brukes det største av elevtallet på trinnet samme
        # skoleår og antallet som svarte eller deltok (svarpar, som settes når alle nøklene er kjent).
        self.andel = andel
        self.svarpar = []
        self.prosent, self.median = prosent, median       # alle andeler i prosent, også mobbetall
        self.deler = []               # nøklene for studieforberedende og yrkesfag når tallet er samlet for begge
        self.utfall = []              # nøklene som summerer til tallet (regler.SUMGRUPPER)
        self.sporsmaal, self.antall_sporsmaal = [], None      # enkeltspørsmålene vi viser, av dem tallet bygger på
        self.samlet, self.andre_del = None, None   # det samlede tallet og den andre delen, for studieforberedende og yrkesfag
        self.svarprosentpar = None    # svarprosenten i undersøkelsen for samme trinn
        self.sammen = []              # de andre andelene for fritatt og ikke deltatt på samme trinn, i alle prøvene
        self.skala = None             # posten i regler.SNITTSKALAER når tallet er et snitt på en skala med faste ender
        self.nevnerpar = None
        if andel and n_betyr is None and len(self.trinn) == 1:
            self.nevnerpar = (ELEVER_VGS if self.gruppe == "vgs" else ELEVER_GS, self.trinn[0])
        self.teller_elever = regler.teller_elever_eller_svar(n_betyr)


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
        self.mellomlagre = [self.ml] + [self.ml.with_name(navn) for navn in TILLEGG if self.ml.with_name(navn).is_dir()]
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
        self.tilbudsoppsett = les_json(self.oppsettmappe / "tilbud.json")
        self.tekster = data_tekster.Tekster(les_json(self.oppsettmappe / "tekster.json"))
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
        katalogfiler = [sti for rot in self.mellomlagre for sti in sorted((rot / "katalog").glob("*.json"))]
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

        self.mobbetall = set()        # indikatorene som er mobbetall
        self.vis_fra = {}             # ind -> første periode som vises for skoler og kommuner (mobbetall)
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
            if post.get("maal") not in (None, MEDIAN) or (post.get("maal") == MEDIAN) != bool(_MEDIANNAVN.search(kat["navn"])):
                raise Byggstopp(f"indikatoren {ind} heter «{kat['navn']}» i katalogen, men har «maal» {post.get('maal')!r} i "
                                "oppsettet. Medianer, og bare de, skal ha «median»")
            vis_fra = post.get("visFra")
            mobbetall = any(MOBBING_MONSTER.search(tekst or "") for tekst in (ind, kat["navn"], post.get("kort")))
            if mobbetall:
                self.mobbetall.add(ind)
                if vis_fra is None:
                    vis_fra = MOBBING_FRA
            if vis_fra is not None:
                if not isinstance(vis_fra, str) or not _SKOLEAAR.fullmatch(vis_fra):
                    raise Byggstopp(f"indikatoren {ind} har «visFra» som ikke er et skoleår: {vis_fra!r}")
                self.vis_fra[ind] = vis_fra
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
                            nk = Nokkel(ind, variant, visgruppe, rolle, kat["desimaler"], post["nivaa"],
                                        vis_fra=vis_fra, svarprosent=post.get("rolle") == SVARPROSENT,
                                        andel=kat["maaleenhet"] == PROSENT and not mobbetall, n_betyr=kat["n_betyr"],
                                        prosent=kat["maaleenhet"] == PROSENT, median=post.get("maal") == MEDIAN)
                        except regler.Regelfeil as feil:
                            raise Byggstopp(f"{ind}: {feil}") from None
                        if not (nk.gruppe == visgruppe or (visgruppe == "gs" and nk.gruppe in ("b", "u"))):
                            raise Byggstopp(f"{nk.id} står under gruppen {visgruppe} i oppsettet, men varianten "
                                            f"hører til gruppen {nk.gruppe}")
                        nk.skala = regler.SNITTSKALAER.get(kat["maaleenhet"])
                        self.nokkel[nk.par] = nk
                        self.nokler.append(nk)
        for ind in BIDRAG_IND:
            if ind not in self.katalog:
                raise Byggstopp(f"katalogen mangler indikatoren {ind} for skolebidrag")
        self.kontroller.append(("Regelen om mobbetall før " + MOBBING_FRA + " er knyttet til en indikator i oppsettet",
                                "ok" if self.vis_fra else "avvik",
                                ", ".join(f"{i} fra {p}" for i, p in self.vis_fra.items()) or "ingen indikator"))
        if not self.vis_fra:
            raise Byggstopp("ingen indikator i oppsettet er kjent som mobbetall (ingen har «mobb» i id, navn eller "
                            "korttekst, og ingen har «visFra»). Regelen om at mobbetall for skoler og kommuner bare vises fra "
                            f"{MOBBING_FRA}, kan da ikke holdes. Har indikatoren fått nytt navn, må den få «visFra» i oppsettet")
        # Svarprosenten i en undersøkelse, og de andre tallene fra samme undersøkelse (samme ledd foran første
        # punktum) med samme variant. Svarprosenten skjules der den ville røpet antallet bak et skjermet tall.
        self.svarnokler = [nk for nk in self.nokler if nk.svarprosent]
        self.svar_andre = {nk.par: [nk2 for nk2 in self.nokler if nk2.variant == nk.variant and not nk2.svarprosent
                                    and nk2.ind.split(".")[0] == nk.ind.split(".")[0]] for nk in self.svarnokler}
        for svar in self.svarnokler:
            for nk in self.nokler:
                if nk.ind.split(".")[0] == svar.ind.split(".")[0] and nk.variant.split(".")[0] == svar.variant and nk is not svar:
                    nk.svarprosentpar = svar.par
        self._koble_nokler()
        # Elevtallene avgjør grupper og størrelse, og leses også om de ikke skulle stå i oppsettet.
        self.lesepar = set(self.nokkel)
        self.lesepar.add((ELEVER_GS, "alle"))
        self.lesepar.add((ELEVER_VGS, "alle"))
        self.lesepar.update((ELEVER_GS, t) for t in regler.B_TRINN + regler.U_TRINN)
        self.lesepar.update((ELEVER_VGS, t) for t in regler.VGS_TRINN)
        self.lesepar.update((PROGRAM + p, "alle") for p in PROGRAM_SAMLET)
        # Programmene i oppsettets rekkefølge, og programområder, fag, SFO og mestringsnivå.
        self.programrekke = [ind[len(PROGRAM):] for ind in self.ind if ind.startswith(PROGRAM)]
        self.tilbud = data_tilbud.Tilbud(self, self.tilbudsoppsett)
        self.gjennomforing = data_gjennomforing.Gjennomforing(
            self, self.tilbudsoppsett.get("gjennomforing"), les_json(self.ml.with_name(SSB) / "visning" / "ssb.json"))
        self.ekstrapar = self.tilbud.lesepar() | self.gjennomforing.lesepar()
        dobbelt = sorted(f"{i}|{v}" for i, v in self.ekstrapar & self.lesepar)
        if dobbelt:
            raise Byggstopp(f"tall som står i både indikatorer.json og tilbud.json: {', '.join(dobbelt)}")

    def _koble_nokler(self):
        """Kobler nøklene som henger sammen: antallet som svarte bak en andel uten nevner, og de to delene bak et
        samlet tall for videregående."""
        for nk in self.nokler:
            if nk.nevnerpar is not None:
                til = self.ind[nk.ind].get("til")
                nk.svarpar = [nk2.par for nk2 in self.svar_andre[nk.par]] if nk.svarprosent else \
                    [(til, nk.variant)] if (til, nk.variant) in self.nokkel else []
        roller = {}
        for ind, post in self.ind.items():
            if post.get("rolle") in DELROLLER:
                roller.setdefault(post.get("til"), {})[post["rolle"]] = ind
        for samlet, deler in roller.items():
            if samlet not in self.ind or sorted(deler) != sorted(DELROLLER):
                raise Byggstopp(f"tallene delt på studieforberedende og yrkesfag under {samlet!r} i oppsettet er ikke ett for hver")
        for nk in self.nokler:
            if nk.ind in roller:
                par = [(roller[nk.ind][rolle], nk.variant) for rolle in DELROLLER]
            else:
                par = [(nk.ind, nk.variant + d) for d in DELVARIANTER]
            nk.deler = [self.nokkel[x] for x in par if x in self.nokkel]
            if len(nk.deler) not in (0, 2):
                raise Byggstopp(f"{nk.id} har bare den ene av de to delene i oppsettet")
            if nk.deler and not nk.median:
                for del_, andre in zip(nk.deler, reversed(nk.deler)):
                    del_.samlet, del_.andre_del = nk, andre
            utfall = [(ind, nk.variant) for ind in regler.SUMGRUPPER.get(nk.ind, ())]
            nk.utfall = [self.nokkel[x] for x in utfall] if utfall and all(x in self.nokkel for x in utfall) else []
        ikke_deltok = [nk for nk in self.nokler if self.ind[nk.ind].get("rolle") in IKKE_DELTOK]
        for nk in ikke_deltok:
            nk.sammen = [nk2 for nk2 in ikke_deltok if nk2 is not nk and nk2.variant == nk.variant]
        # Enkeltspørsmålene som inngår i et annet tall: «inngaarI» i oppsettet er [tallet, hvor mange spørsmål det har].
        for ind, post in self.ind.items():
            if post.get("inngaarI") is None:
                continue
            til, antall = post["inngaarI"]
            for nk in [nk for nk in self.nokler if nk.ind == ind]:
                hoved = self.nokkel.get((til, nk.variant))
                if hoved is None or type(antall) is not int or hoved.antall_sporsmaal not in (None, antall) or antall < 2:
                    raise Byggstopp(f"{nk.id}: «inngaarI» i oppsettet er {post['inngaarI']!r}, og passer ikke med de andre tallene")
                hoved.sporsmaal.append(nk)
                hoved.antall_sporsmaal = antall

    def les_register(self):
        reg = les_json(self.ml / "register" / "skoler.json")
        kom = les_json(self.ml / "register" / "kommuner.json")
        fyl = les_json(self.ml / "register" / "fylker.json")
        for navn, fil, felt in (("skoler", reg, ()), ("kommuner", kom, ()), ("fylker", fyl, ())):
            if not isinstance(fil, dict) or not isinstance(fil.get(navn), list):
                raise Byggstopp(f"register/{navn}.json mangler listen «{navn}»")
        self.registerkilde = reg.get("kilde", {})
        self.reg_skoler = reg["skoler"]
        for s in self.reg_skoler:
            self._krev(s, ("orgnr", "navn", "kommune", "eierform"), "en skole i register/skoler.json")
        for liste in ("utenfor", "ikke_aktive"):
            for s in reg.get(liste, []):
                self._krev(s, ("orgnr",), f"en enhet under «{liste}» i register/skoler.json")
        self._sett_visningsnavn()
        for k in kom["kommuner"]:
            self._krev(k, ("nr", "navn", "fylke"), "en kommune i register/kommuner.json")
        for f in fyl["fylker"]:
            self._krev(f, ("nr", "navn"), "et fylke i register/fylker.json")
        self.reg_utenfor = {s["orgnr"]: s for s in reg.get("utenfor", [])}
        self.reg_ikke_aktive = {s["orgnr"]: s for s in reg.get("ikke_aktive", [])}
        self.kommuner = {k["nr"]: k for k in kom["kommuner"]}
        self.fylker = {f["nr"]: f for f in fyl["fylker"]}
        for k in self.kommuner.values():
            if k["fylke"] not in self.fylker:
                raise Byggstopp(f"kommune {k['nr']} ligger i fylke {k['fylke']}, som ikke står i fylker.json")
            if not k.get("kostragruppe") and k.get("merke") != "svalbard":
                raise Byggstopp(f"kommune {k['nr']} {k['navn']} har ingen KOSTRA-gruppe. Bare Svalbard skal mangle den, så "
                                "kommuneregisteret er trolig ufullstendig")
        # Et fylke med bare én kommune (Oslo) er samme område som kommunen og følger kommunens regel for eldre mobbetall.
        per_fylke = Counter(k["fylke"] for k in self.kommuner.values())
        self.fylker_med_en_kommune = frozenset(nr for nr, antall in per_fylke.items() if antall == 1)
        # Kommunen hver enhet i registeret ligger i, også enhetene uten side. Brukes når bygget teller
        # skjermede tall i et område.
        self.enhet_kommune = {}
        for liste in (self.reg_skoler, self.reg_utenfor.values(), self.reg_ikke_aktive.values()):
            for s in liste:
                if s.get("kommune") in self.kommuner:
                    self.enhet_kommune.setdefault(s["orgnr"], s["kommune"])
        self.kostra_antall = Counter(k["kostragruppe"]["kode"] for k in self.kommuner.values() if k.get("kostragruppe"))
        # Gamle numre som kan flyttes til dagens: bare «en-til-en». Nyeste forgjenger først.
        self.forgjengere = {"K": self._forgjengere(kom.get("gamle", {}), self.kommuner),
                            "F": self._forgjengere(fyl.get("gamle", {}), self.fylker)}
        self.gamle = {"K": kom.get("gamle", {}), "F": fyl.get("gamle", {})}
        antall_navn = Counter(k["navn"] for k in self.kommuner.values())
        # Der to kommuner heter det samme, står fylket ved navnet (docs/beslutninger.md punkt 3).
        self.kommunevisning = {
            nr: (f"{k['navn']} ({self.fylker[k['fylke']]['navn']})" if antall_navn[k["navn"]] > 1 else k["navn"])
            for nr, k in self.kommuner.items()}
        # I en setning står fylket uten parentes: «Herøy i Møre og Romsdal».
        self.fylke_ved_navn = {nr: (self.fylker[k["fylke"]]["navn"] if antall_navn[k["navn"]] > 1 else None)
                               for nr, k in self.kommuner.items()}

    @staticmethod
    def _krev(post, felt, hva):
        """Stopper med en melding som sier hva som mangler, i stedet for en feilsporing lenger ute."""
        if not isinstance(post, dict):
            raise Byggstopp(f"{hva} er ikke et objekt: {str(post)[:80]!r}")
        mangler = [f for f in felt if f not in post]
        if mangler:
            raise Byggstopp(f"{hva} mangler feltet {', '.join(mangler)}: {post.get('orgnr') or post.get('nr') or str(post)[:80]!r}")
        for f in ("orgnr", "nr", "navn"):
            if f in felt and (not isinstance(post[f], str) or not post[f]):
                raise Byggstopp(f"{hva} har ikke tekst i feltet {f}: {post[f]!r}")

    def _sett_visningsnavn(self):
        """Navnene i «visningsnavn» i oppsett/tekster.json i stedet for avkortede og doble navn i registeret. Registernavnet
        følger med i «registernavn», og eierens mønster holdes alltid mot det."""
        skoler = {s["orgnr"]: s for s in self.reg_skoler}
        for post in self.tekster.visningsnavn:
            s = skoler.get(post["orgnr"])
            if s is None or s["navn"] != post["registernavn"]:
                raise Byggstopp(f"visningsnavnet «{post['visningsnavn']}» i oppsett/tekster.json er laget for {post['orgnr']} "
                                f"«{post['registernavn']}», men registeret har " + (f"«{s['navn']}»" if s else "ikke skolen"))
            s["registernavn"], s["navn"] = s["navn"], post["visningsnavn"]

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
        self.ekstra = {}                                # det samme for tallene i tilbud.json, uten kommunene
        lesepar, ekstrapar, pakk = self.lesepar, self.ekstrapar, regler.pakk_linje
        filer = [sti for rot in self.mellomlagre for sti in mellom.tallfiler(rot)]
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
                    elif par in ekstrapar and utvalg == "alle" and linje["enhet"][0] != "K":
                        maal = self.ekstra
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
        uten = [trinn for trinn in BIDRAG_TRINN if not self.bidragperioder[trinn]]
        self.kontroller.append(("Landet har skolebidrag for offentlige skoler i hver trinngruppe", "avvik" if uten else "ok",
                                "mangler for " + ", ".join(uten) if uten else
                                ", ".join(f"{tr}: {len(self.bidragperioder[tr])} perioder" for tr in BIDRAG_TRINN)))
        if uten:
            raise Byggstopp("landet mangler skolebidrag for offentlige skoler i trinngruppen " + ", ".join(uten)
                            + ". Da ville alle skoler fått «ikke beregnet». En fil mangler trolig i mellomlageret, eller "
                            "indikatoren har fått nytt navn")
        self.tilbud.forbered()
        self.gjennomforing.forbered()
        self.gs_siste = self._siste_elevtall(ELEVER_GS)
        self.vgs_siste = self._siste_elevtall(ELEVER_VGS)

    def kontroller_omraadekoder(self):
        """Linjer under kommune- og fylkeskoder registeret ikke kjenner, verken som dagens eller som gamle.

        De kan ikke plasseres og vises ikke. Bygget teller dem til rapporten og stopper når en slik kode
        har tall i siste periode, for da mangler trolig en kommune i registeret.
        """
        kjente = {"K": set(self.kommuner) | set(self.gamle["K"]), "F": set(self.fylker) | set(self.gamle["F"])}
        koder, linjer, tall, nye = set(), 0, 0, []
        kilder = [(self.tall, False), (self.utv["off"], False), (self.utv["priv"], False)]
        kilder += [(self.bidrag[u], True) for u in ("alle", "off", "priv")]
        for kilde, bidrag in kilder:
            for par, enheter in kilde.items():
                if bidrag:
                    siste = self.bidragsiste.get(par[1])
                else:
                    siste = self.nokkel[par].siste if par in self.nokkel else None
                for enhet, perioder in enheter.items():
                    if enhet[0] not in "KF" or enhet[1:] in kjente[enhet[0]]:
                        continue
                    koder.add(enhet)
                    linjer += len(perioder)
                    tall += sum(1 for t in perioder.values() if t[0] == "t")
                    if siste is not None and perioder.get(siste, _INGEN)[0] == "t":
                        nye.append(f"{enhet} ({par[0]}|{par[1]} {siste})")
        self.stat["ukjente_omraader"] = (sorted(koder), linjer, tall)
        self.kontroller.append(("Ingen kommune- eller fylkeskode utenfor registeret har tall i siste periode",
                                "avvik" if nye else "ok", "; ".join(sorted(nye)[:10]) if nye else
                                f"{len(koder)} ukjente koder med {linjer} linjer, ingen i siste periode"))
        if nye:
            raise Byggstopp("tall i siste periode under en områdekode registeret ikke kjenner: " + "; ".join(sorted(nye)[:10]))

    def kontroller_dekning(self):
        """Dekningen i siste periode mot perioden før, for hver nøkkel: hvor mange skoler med side som har tall.

        «Siste» er den nyeste perioden der landet har tall. Kommer landstallet for et nytt år før
        skoletallene, ville hver skole vist «ikke publisert» uten at noen fikk vite det. Bygget stopper
        derfor når dekningen faller til under halvparten. Det samme gjelder skolebidraget.
        """
        dekning, lave = [], []
        for nk in self.nokler:
            if len(nk.perioder) < 2:
                continue
            siste, forrige = nk.perioder[-1], nk.perioder[-2]
            enheter = self.tall.get(nk.par, {})
            a = b = 0
            for o in self.medlemmer[nk.gruppe]:
                linjer = enheter.get(o)
                if linjer:
                    a += linjer.get(siste, _INGEN)[0] == "t"
                    b += linjer.get(forrige, _INGEN)[0] == "t"
            dekning.append((nk.id, siste, a, forrige, b))
        for trinn in BIDRAG_TRINN:
            perioder = self.bidragperioder[trinn]
            if len(perioder) < 2:
                continue
            enheter = self.bidrag["alle"].get((BIDRAG, trinn), {})
            a = sum(1 for o in self.sider if enheter.get(o, {}).get(perioder[-1], _INGEN)[0] == "t")
            b = sum(1 for o in self.sider if enheter.get(o, {}).get(perioder[-2], _INGEN)[0] == "t")
            dekning.append((f"skolebidrag {trinn}", perioder[-1], a, perioder[-2], b))
        for navn, siste, a, forrige, b in dekning:
            if b >= DEKNING_MINST and a < b * DEKNING_ANDEL:
                lave.append(f"{navn}: {a} skoler med tall i {siste} mot {b} i {forrige}")
        self.stat["dekning"] = dekning
        self.kontroller.append(("Siste periode har tall for minst halvparten så mange skoler som perioden før",
                                "avvik" if lave else "ok", "; ".join(lave[:10]) if lave else f"{len(dekning)} tall kontrollert"))
        if lave:
            raise Byggstopp("siste periode har langt færre skoler med tall enn perioden før, så landstallet har trolig "
                            "kommet før skoletallene: " + "; ".join(lave[:10]))

    def _siste_elevtall(self, ind):
        land = self.tall.get((ind, "alle"), {}).get("I", {})
        perioder = sorted(p for p, t in land.items() if t[0] == "t")
        return perioder[-1] if perioder else None

    # ------------------------------------------------------------ elevtall

    def elevtall(self, orgnr, periode, nivaa):
        """Elevtallet for en skole i en periode: {"alle": n, trinn: n, ...}, eller None når det ikke finnes.

        nivaa er «gs» eller «vgs». Et trinn uten elever er 0 når skolen har elevtall for alle trinn og
        linjen for trinnet mangler eller er tom. Er elevtallet eller et trinn skjermet eller ugyldig, vet
        vi ikke hvilke trinn skolen har: svaret er None, og enheten huskes i self.uklare_elevtall.
        """
        nokkel = (orgnr, periode, nivaa)
        if nokkel in self._elevtall:
            return self._elevtall[nokkel]
        ind, trinnene = (ELEVER_VGS, regler.VGS_TRINN) if nivaa == "vgs" else (ELEVER_GS, regler.B_TRINN + regler.U_TRINN)
        t = self.tall.get((ind, "alle"), {}).get(orgnr, {}).get(periode)
        if t is None or t[0] != "t":
            ut = None
            if t is not None and t[0] in "su":
                self.uklare_elevtall.add(nokkel)
        else:
            ut = {"alle": t[1]}
            for trinn in trinnene:
                tt = self.tall.get((ind, trinn), {}).get(orgnr, {}).get(periode)
                if tt is not None and tt[0] in "su":
                    self.uklare_elevtall.add(nokkel)
                    ut = None
                    break
                ut[trinn] = tt[1] if tt is not None and tt[0] == "t" else 0
        self._elevtall[nokkel] = ut
        return ut

    # ------------------------------------------------------------ hvem får side

    def avgjor_sider(self):
        self._elevtall = {}
        self.uklare_elevtall = set()  # (orgnr, periode, nivå) der elevtallet er skjermet eller ugyldig
        # Publiserte tall i de to siste periodene, per enhet: hvilke grupper tallene hører til.
        tallgrupper, antall_tall = {}, Counter()
        # Nyeste periode for grunnskolen og for videregående: den nyeste noe tall i oppsettet har.
        self.nyeste = {nivaa: max((nk.siste for nk in self.nokler if (nk.gruppe == "vgs") == (nivaa == "vgs")), default=None)
                       for nivaa in ("gs", "vgs")}
        har_nytt = set()              # enhetene med et publisert tall for en av gruppene i nyeste periode
        for nk in self.nokler:
            siste_to = nk.perioder[-2:]
            nyeste = self.nyeste["vgs" if nk.gruppe == "vgs" else "gs"]
            teller_som_nytt = nk.siste == nyeste and nk.gruppe != "gs" and not nk.elevtrinn and nk.ind != ELEVER_VGS \
                and not nk.ind.startswith(PROGRAM)
            for enhet, linjer in self.tall.get(nk.par, {}).items():
                if len(enhet) != 9:
                    continue
                for p in siste_to:
                    t = linjer.get(p)
                    if t is not None and t[0] == "t":
                        tallgrupper.setdefault(enhet, set()).add(nk.gruppe)
                        antall_tall[enhet] += 1
                        if teller_som_nytt and p == nyeste:
                            har_nytt.add(enhet)
        self.tallgrupper, self.antall_tall = tallgrupper, antall_tall

        self.sider = {}               # orgnr -> posten i registeret, for skolene med side
        self.grupper = {}             # orgnr -> liste med grupper i rekkefølgen b, u, vgs
        self.gs_elever, self.vgs_elever = {}, {}    # størrelsen i siste elevtall, None når den mangler
        self.uten_side = []           # (orgnr, navn, grunn, elever gs, elever vgs, antall tall)
        self.bare_tall = []           # sider uten elever i siste elevtall
        self.faa_i_gruppen = []       # (orgnr, gruppe, elever på gruppens trinn, elever i alt) der gruppen ikke teller
        self.ta_med_brukt = []
        for s in self.reg_skoler:
            orgnr = s["orgnr"]
            flagg = [f["kode"] for f in s.get("flagg", [])]
            gs = self.elevtall(orgnr, self.gs_siste, "gs")
            vgs = self.elevtall(orgnr, self.vgs_siste, "vgs")
            per_gruppe = {"b": sum(gs[t] for t in regler.B_TRINN) if gs else 0,
                          "u": sum(gs[t] for t in regler.U_TRINN) if gs else 0, "vgs": vgs["alle"] if vgs else 0}
            fra_elevtall = regler.grupper_av_elevtall(per_gruppe, self.grupper_med_bidrag(orgnr))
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
            elif not fra_elevtall and orgnr not in har_nytt:
                nyeste = " og ".join(sorted({p for p in self.nyeste.values() if p}))
                if grupper:
                    grunn = f"Ingen elever i siste elevtall og ingen publiserte tall i nyeste periode ({nyeste}), bare eldre tall"
                elif antall_tall.get(orgnr):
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
            for g, n in per_gruppe.items():
                if n > 0 and g not in grupper:
                    self.faa_i_gruppen.append((orgnr, g, n, sum(per_gruppe.values())))
        # Et skjermet eller ugyldig elevtall i siste elevtall kan ikke leses som «ingen elever»: da ville
        # skolen fått feil trinn og grupper. Kilden skjermer ikke elevtall i dag, så bygget stopper.
        uklare = sorted(f"{o} ({nivaa}, {p})" for o, p, nivaa in self.uklare_elevtall
                        if p == (self.vgs_siste if nivaa == "vgs" else self.gs_siste))
        self.kontroller.append(("Ingen skole har skjermet eller ugyldig elevtall i siste elevtall",
                                "avvik" if uklare else "ok", ", ".join(uklare[:20]) if uklare else f"{len(self.reg_skoler)} enheter"))
        if uklare:
            raise Byggstopp("elevtallet i siste elevtall er skjermet eller ugyldig, så trinn og grupper kan ikke avgjøres: "
                            + ", ".join(uklare[:20]))
        # Enheter utenfor registerets liste over aktive skoler som likevel har elever eller tall
        # (datakontrakten punkt 10: skoler som har tall, men ingen side).
        aktive = {s["orgnr"] for s in self.reg_skoler}
        kandidater = {e for e in antall_tall if e not in aktive}
        for ind, siste in ((ELEVER_GS, self.gs_siste), (ELEVER_VGS, self.vgs_siste)):
            for e, linjer in self.tall.get((ind, "alle"), {}).items():
                if len(e) == 9 and e not in aktive:
                    t = linjer.get(siste)
                    if t is not None and t[0] == "t" and t[1] > 0:
                        kandidater.add(e)
        self.utenfor_med_noe = []     # (orgnr, navn, hvor, elever gs, elever vgs, antall tall, grupper tallene hører til)
        for e in sorted(kandidater):
            if e in self.reg_utenfor:
                post, hvor = self.reg_utenfor[e], "aktiv, men utenfor skolelisten (bare «grunnopplæring»)"
            elif e in self.reg_ikke_aktive:
                post, hvor = self.reg_ikke_aktive[e], "ikke aktiv i registeret"
            else:
                post, hvor = {}, "står ikke i registeret"
            gs = self.elevtall(e, self.gs_siste, "gs")
            vgs = self.elevtall(e, self.vgs_siste, "vgs")
            self.utenfor_med_noe.append((e, post.get("navn") or "", hvor, gs["alle"] if gs and gs["alle"] > 0 else None,
                                         vgs["alle"] if vgs and vgs["alle"] > 0 else None, antall_tall.get(e, 0),
                                         "+".join(g for g in regler.GRUPPER if g in tallgrupper.get(e, ()))))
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
        self.egne = sorted(o for o, s in self.sider.items() if self.eiermonster.search(regler.registernavn(s)))
        self.egne_sett = frozenset(self.egne)
        # Et visningsnavn skal ikke gjøre at to skoler i samme kommune heter det samme.
        like = Counter((s["kommune"], s["navn"].casefold()) for s in self.sider.values())
        doble = sorted(o for o, s in self.sider.items() if s.get("registernavn") and like[(s["kommune"], s["navn"].casefold())] > 1)
        if doble:
            raise Byggstopp("visningsnavnet i oppsett/tekster.json er likt navnet på en annen skole i kommunen: " + ", ".join(doble))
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

    def grupper_med_bidrag(self, orgnr):
        """Gruppene der skolen har et publisert skolebidrag i siste periode for en av gruppens trinngrupper."""
        ut = set()
        for trinn in BIDRAG_TRINN:
            t = self.bidrag["alle"].get((BIDRAG, trinn), {}).get(orgnr, {}).get(self.bidragsiste[trinn])
            if t is not None and t[0] == "t":
                ut.add(regler.GRUPPE_FOR_TRINNGRUPPE[trinn])
        return ut

    def har_gs(self, orgnr):
        g = self.grupper[orgnr]
        return "b" in g or "u" in g

    def i_gruppe(self, orgnr, gruppe):
        return self.har_gs(orgnr) if gruppe == "gs" else gruppe in self.grupper[orgnr]

    def storrelse(self, orgnr, gruppe):
        return self.vgs_elever[orgnr] if gruppe == "vgs" else self.gs_elever[orgnr]

    # ------------------------------------------------------------ celler og serier

    def eldre_vises_ikke(self, nk, enhet, periode):
        """Sann når cellen skal være «x» fordi perioden ligger før indikatorens første viste periode (mobbetall).

        Gjelder skoler, kommuner og fylker som består av én kommune. Andre fylker og landet vises for alle år.
        """
        if nk.vis_fra is None or periode >= nk.vis_fra or enhet[0] == "I":
            return False
        return enhet[0] != "F" or enhet[1:] in self.fylker_med_en_kommune

    def linjer_for(self, par, enhet):
        """Linjene for en skole, en kommune eller et fylke. For kommuner og fylker følger linjer under et gammelt
        nummer med, som for de andre tallene."""
        if enhet[0] not in "KF":
            return self.tall.get(par, {}).get(enhet, {})
        nokkel = (par, enhet)
        if nokkel not in self._omraadehusk:
            self._omraadehusk[nokkel] = self.omraadelinjer(self.tall, par, enhet[0], enhet[1:], tell=False)
        return self._omraadehusk[nokkel]

    def elever_paa_trinnet(self, par, enhet, periode):
        """Elevtallet på ett trinn for en skole, en kommune eller et fylke, eller None når det ikke er kjent.

        Kilden skriver ikke 0 i grunnskolen. Har enheten elevtall for året, er en tom eller manglende linje 0."""
        t = self.linjer_for(par, enhet).get(periode)
        if t is not None and t[0] == "t":
            return t[1]
        if t is None or t[0] == "o":
            alle = self.linjer_for((par[0], "alle"), enhet).get(periode)
            if alle is not None and alle[0] == "t":
                return 0
        return None

    def nevner(self, nk, enhet, periode, n):
        """Nevneren for en andel. n er antallet kilden oppgir. Mangler det, er nevneren det største av elevtallet på
        trinnet samme skoleår og antallet som svarte på undersøkelsen eller deltok på prøven. None når begge er
        ukjente. Antallet bak et skjermet tall er aldri lest inn, og brukes derfor ikke."""
        if n is not None or nk.nevnerpar is None:
            return n
        kjente = [self.elever_paa_trinnet(nk.nevnerpar, enhet, periode)]
        for par in nk.svarpar:
            t = self.linjer_for(par, enhet).get(periode)
            if t is not None and t[0] == "t":
                kjente.append(t[2])
        return max((x for x in kjente if x is not None), default=None)

    def for_liten_nevner(self, nk, enhet, periode, n):
        """Sann når en andel er regnet av færre enn 5 personer. Er nevneren ukjent, vises tallet."""
        if not nk.andel or enhet[0] == "I":
            return False
        n = self.nevner(nk, enhet, periode, n)
        return n is not None and n < regler.MINSTE_NEVNER

    def roper_en_del(self, nk, enhet, periode, v):
        """Sann når et samlet tall på 0 eller 100 prosent ville vist det skjermede tallet for studieforberedende
        eller yrkesfag: da har begge delene den samme andelen."""
        if not nk.prosent or not nk.deler or enhet[0] == "I" or not regler.er_ytterandel(v):
            return False
        return any(self.linjer_for(del_.par, enhet).get(periode, _INGEN)[0] == "s" for del_ in nk.deler)

    def roper_den_andre_delen(self, nk, enhet, periode):
        """Sann når tallet er studieforberedende eller yrkesfag, det samlede tallet står åpent, og den andre delen ikke
        vises fordi den gjelder for få personer. De to åpne ville gitt den."""
        if nk.andre_del is None or enhet[0] == "I":
            return False
        samlet, andre = (self.linjer_for(x.par, enhet).get(periode, _INGEN) for x in (nk.samlet, nk.andre_del))
        return samlet[0] == "t" and andre[0] == "t" and self.for_liten_nevner(nk.andre_del, enhet, periode, andre[2])

    def roper_ikke_deltok(self, nk, enhet, periode):
        """Sann når tallet er andelen fritatt eller ikke deltatt, og en av de andre andelene for samme trinn og år er
        skjermet. Antallet som deltok står åpent, så én åpen andel gir antall elever i alt, og dermed den skjermede.
        Antall elever i alt er det samme i alle prøvene, så regelen gjelder på tvers av dem."""
        return enhet[0] != "I" and any(self.linjer_for(nk2.par, enhet).get(periode, _INGEN)[0] == "s" for nk2 in nk.sammen)

    def lukket_for_leseren(self, nk, enhet, periode, t):
        """Sann når enhetens tall er skjermet, eller ikke vises fordi det ville røpet et annet skjermet tall."""
        return t[0] == "s" or (t[0] == "t" and (self.roper_en_del(nk, enhet, periode, regler.avrund(t[1], nk.des))
                                                or self.roper_ikke_deltok(nk, enhet, periode)))

    def roper_et_sporsmaal(self, nk, enhet, periode, v):
        """Sann når et åpent tall ligger så nær enden av skalaen at et av enkeltspørsmålene i det er nesten kjent, selv
        om Utdanningsdirektoratet har skjermet det."""
        if not nk.sporsmaal or enhet[0] == "I":
            return False
        skjermet, aapne = self._svarene(nk, enhet, periode)
        return skjermet and regler.roper_et_svar(v, nk.antall_sporsmaal, aapne)

    def _svarene(self, nk, enhet, periode):
        """(minst ett enkeltspørsmål i tallet er skjermet, de åpne enkeltspørsmålene) for en enhet."""
        linjer = [self.linjer_for(spm.par, enhet).get(periode, _INGEN) for spm in nk.sporsmaal]
        return any(t[0] == "s" for t in linjer), [regler.avrund(t[1], nk.des) for t in linjer if t[0] == "t"]

    def lag_trinnbevis(self):
        """For hver skole med side og periode: trinnene et tall eller et skjermet tall i kilden gjelder.

        Har skolen et slikt tall for et trinn, hadde den trinnet, selv om elevtallet samme periode er 0
        (elevtallet og undersøkelsene telles på ulike tidspunkt). Elevtall teller ikke som bevis.
        """
        self.trinnbevis = {}
        for nk in self.nokler:
            if nk.ind in (ELEVER_GS, ELEVER_VGS) or nk.ind.startswith(PROGRAM):
                continue
            for enhet, linjer in self.tall.get(nk.par, {}).items():
                if enhet in self.sider and self.i_gruppe(enhet, nk.gruppe):
                    for p, t in linjer.items():
                        if t[0] in "ts":
                            self.trinnbevis.setdefault((enhet, p), set()).add(nk.trinn)

    def har_bevis_for_trinnet(self, nk, enhet, periode):
        return any(set(trinn) <= set(nk.trinn) for trinn in self.trinnbevis.get((enhet, periode), ()))

    def rad(self, nk, enhet, linjer, periode, skole):
        """(celle, n) for én enhet og periode. linjer er enhetens linjer for nøkkelen (kan være tom). For en
        kommune eller et fylke er enhet «K» eller «F» og dagens nummer, uansett hvor linjene er hentet fra."""
        if self.eldre_vises_ikke(nk, enhet, periode):
            return "x", None
        t = linjer.get(periode)
        c, n = regler.celle(t, nk.des)
        ingen_elever = skole and nk.elevtrinn and c == 0       # kilden skriver 0 for et trinn i videregående
        if c is not None and not ingen_elever:
            if regler.er_tall(c) and self.for_liten_nevner(nk, enhet, periode, n):
                self.nevner_skjult.add(nk.par)
                return "x", None
            if regler.er_tall(c) and self.roper_den_andre_delen(nk, enhet, periode):
                self.andre_del_skjult.add((nk.ind, enhet, nk.variant, periode))
                return "x", None
            if regler.er_tall(c) and self.roper_ikke_deltok(nk, enhet, periode):
                self.ikke_deltok_skjult.add((nk.ind, enhet, nk.variant, periode))
                return "x", None
            if regler.er_tall(c) and self.roper_en_del(nk, enhet, periode, c):
                self.del_skjult.add((nk.ind, enhet, nk.variant, periode))
                return "x", None
            if regler.er_tall(c) and self.roper_et_sporsmaal(nk, enhet, periode, c):
                self.sporsmaal_skjult.add((nk.ind, enhet, nk.variant, periode))
                return "x", None
            return c, n
        # Herfra har kilden ikke noe tall: linjen mangler, er tom, eller er ugyldig med råverdi 0.
        if skole:
            # «g» når elevtallet samme periode viser at skolen ikke hadde elever på trinnet. Det gjelder
            # også skolens egne elevtall per trinn. Uten elevtall for perioden står cellen som «ikke publisert».
            # Har skolen likevel et tall eller et skjermet tall for trinnet samme periode, settes ikke «g».
            et = self.elevtall(enhet, periode, "vgs" if nk.gruppe == "vgs" else "gs")
            if et is not None:
                if sum(et[trinn] for trinn in nk.trinn) == 0:
                    if not self.har_bevis_for_trinnet(nk, enhet, periode):
                        return "g", None
                    return (0 if nk.elevtrinn else None), None
                if t is not None and t[0] == "u":
                    # Råverdi 0 for en skole som hadde elever på trinnene: tallet i kilden er åpenbart feil.
                    return "u", None
            return (0 if ingen_elever else None), None
        if nk.elevtrinn and nk.ind == ELEVER_GS and t is not None and t[0] == "o":
            if self.elever_paa_trinnet((ELEVER_GS, "alle"), enhet, periode) is not None:
                return 0, None
        return None, None

    def serie(self, nk, enhet, linjer, skole=False):
        ut = []
        for p in nk.perioder:
            c, n = self.rad(nk, enhet, linjer, p, skole)
            ut.append([p, c, n])
        return ut

    def omraadelinjer(self, kilde, par, bokstav, nr, tell=True):
        """Linjene for en kommune eller et fylke: kildens egne linjer under dagens nummer.

        Linjer under et gammelt nummer flyttes hit bare når registeret sier «en-til-en». En tom linje
        regnes som ingen linje: har dagens nummer ingen linje eller en tom linje for perioden, brukes
        linjen fra det gamle nummeret. Har dagens nummer et tall, et skjermet tall eller et ugyldig tall,
        vinner det. Med flere gamle numre i kjede går det nyeste foran, etter samme regel, så en tom
        linje under et nyere nummer ikke skjuler et tall under et eldre. tell=False holder oppslaget
        utenfor tellingene til rapporten.
        """
        enheter = kilde.get(par)
        if not enheter:
            return {}
        egne = enheter.get(bokstav + nr)
        forgjengere = self.forgjengere[bokstav].get(nr)
        if not forgjengere:
            return egne or {}
        ut = dict(egne) if egne else {}
        flyttet = set()
        for gammel in forgjengere:
            for p, t in enheter.get(bokstav + gammel, {}).items():
                naa = ut.get(p)
                if naa is None or (naa[0] == "o" and t[0] != "o"):
                    ut[p] = t
                    flyttet.add(p)
                elif tell and t[0] == "t" and naa[0] != "t":
                    self.stat["ikke_flyttet_tall"][bokstav] += 1
                    self.stat["ikke_flyttet_enheter"].add(bokstav + nr)
        if tell and flyttet:
            self.stat["flyttet"][bokstav] += len(flyttet)
            self.stat["flyttet_over_tom"][bokstav] += sum(1 for p in flyttet if egne and p in egne)
        return ut

    # ------------------------------------------------------------ tall som ville røpet et skjermet tall

    def lag_skjermingsoversikt(self):
        """For hver nøkkel, hvert område og hver periode med et skjermet tall: hvor mange enheter som har det,
        hvor mange som har åpent tall, tallene og antallene bak dem, og hva leseren ser av skolene med side.

        Alle enheter registeret plasserer i området, telles, også de uten side: tallet deres ligger i
        områdets tall. En skjermet enhet registeret ikke kan plassere, telles ikke, og da skjules heller for
        mye enn for lite. Et tall som ikke vises for en skole fordi det røper et annet skjermet tall
        (lukket_for_leseren), teller som skjermet.
        """
        # par -> {(bokstav, nr): {periode: [skjermede, skjermede som vises, åpne, (tall, antall) for de åpne,
        #   skoler med side som står som skjermet, skoler med side der tallet vises, de skjermede enhetene]}}
        self.skjermet_i = {}
        for nk in self.nokler:
            enheter = [(enhet, linjer, self.enhet_kommune[enhet]) for enhet, linjer in self.tall.get(nk.par, {}).items()
                       if len(enhet) == 9 and enhet in self.enhet_kommune]
            ut = {}
            for enhet, linjer, knr in enheter:
                for p, t in linjer.items():
                    if self.lukket_for_leseren(nk, enhet, p, t):
                        vises = nk.vis_fra is None or p >= nk.vis_fra
                        for omraade in (("K", knr), ("F", self.kommuner[knr]["fylke"])):
                            teller = ut.setdefault(omraade, {}).setdefault(p, [0, 0, 0, [], 0, 0, []])
                            teller[0] += 1
                            # Mobbetall fra årene skolene ikke viser, kan ikke trekkes fra noe.
                            teller[1] += vises
                            teller[4] += vises and t[0] == "s" and self.vises_paa_side(nk, enhet)
                            teller[6].append(enhet)
            if ut:
                for enhet, linjer, knr in enheter:
                    for omraade in (("K", knr), ("F", self.kommuner[knr]["fylke"])):
                        for p, teller in ut.get(omraade, {}).items():
                            t = linjer.get(p)
                            if t is not None and t[0] == "t" and not self.lukket_for_leseren(nk, enhet, p, t):
                                teller[2] += 1
                                teller[3].append((t[1], t[2]))
                                teller[5] += self.vises_paa_side(nk, enhet) and regler.er_tall(self.rad(nk, enhet, linjer, p, True)[0])
            self.skjermet_i[nk.par] = ut
        # Skolene der tallet ikke vises fordi et skjermet enkeltspørsmål da er nesten kjent, per område. Det gjelder
        # bare enheter som selv har tallet åpent i kilden, så de er ikke med i tellingen over.
        self.svarskoler = {}          # (par, bokstav, nr, periode) -> [enheter]
        for nk in self.nokler:
            if nk.sporsmaal:
                for enhet, linjer in self.tall.get(nk.par, {}).items():
                    if len(enhet) == 9 and enhet in self.enhet_kommune:
                        knr = self.enhet_kommune[enhet]
                        for p, t in linjer.items():
                            if t[0] == "t" and self.roper_et_sporsmaal(nk, enhet, p, regler.avrund(t[1], nk.des)):
                                for omr in (("K", knr), ("F", self.kommuner[knr]["fylke"])):
                                    self.svarskoler.setdefault((nk.par, *omr, p), []).append(enhet)

    def vises_paa_side(self, nk, enhet):
        """Sann når enheten har side, og tallet hører til en av gruppene dens."""
        return enhet in self.sider and self.i_gruppe(enhet, nk.gruppe)

    def flest_bak(self, nk, enhet, periode):
        """Hvor mange som høyst kan stå bak enhetens tall: elevtallet på trinnet. None når det ikke er kjent."""
        if len(nk.trinn) != 1:
            return None
        return self.elever_paa_trinnet((ELEVER_VGS if nk.gruppe == "vgs" else ELEVER_GS, nk.trinn[0]), enhet, periode)

    def roper_en_svarskole(self, nk, bokstav, nr, periode, linje):
        """Sann når områdets tall og de åpne skolene gir den ene skolen som ikke viser sitt, så nøyaktig at det
        skjermede enkeltspørsmålet er nesten kjent likevel. Er flere skoler lukket, kan ingen av dem regnes ut."""
        lukket = self.svarskoler.get((nk.par, bokstav, nr, periode), ())
        if len(lukket) != 1 or linje[2] is None:
            return False
        aapne = []
        for enhet, linjer in self.tall[nk.par].items():
            knr = self.enhet_kommune.get(enhet)
            if knr is None or enhet == lukket[0] or nr != (knr if bokstav == "K" else self.kommuner[knr]["fylke"]):
                continue
            t = linjer.get(periode, _INGEN)
            if t[0] == "s" or (t[0] == "t" and t[2] is None):
                return False
            if t[0] == "t":
                aapne.append((t[1], t[2]))
        return regler.omraadet_roper_et_svar(linje[1], linje[2], aapne, nk.antall_sporsmaal, self._svarene(nk, lukket[0], periode)[1])

    def roper_en_skole(self, nk, periode, teller, linje):
        """Hvorfor områdets tall ville latt leseren regne ut et skjermet skoletall, eller None (beslutningene
        punkt 5). teller er posten fra lag_skjermingsoversikt, linje er områdets egen linje.

          «en»     nøyaktig én enhet er skjermet: områdets tall minus de åpne er tallet dens. En median kan
                   ikke regnes tilbake på den måten når området har mer enn én skole med åpent tall.
          «ytter»  områdets andel er 0 eller 100: da har alle enhetene det, også de skjermede.
          «rest»   områdets antall minus de åpne enhetene er 0, eller alle som er igjen.
          «alene»  siden viser bare én skole med tallet, og den er skjermet: leseren ville tatt områdets tall for skolens.
          «smalt»  snittet til en skjermet skole må ligge innenfor et smalt område (regler.omraadet_roper_et_snitt).
        """
        skjermede, synlige, aapne, andeler, skjermet_med_side, aapen_med_side, enheter = teller
        if synlige == 1 and not (nk.median and aapne > 1):
            return "en"
        if nk.prosent and skjermede and regler.er_ytterandel(regler.avrund(linje[1], nk.des)):
            return "ytter"
        if nk.prosent and synlige and regler.rest_er_ytterandel(linje[1], linje[2], andeler):
            return "rest"
        if nk.svarprosent:
            return None
        if skjermet_med_side == 1 and aapen_med_side == 0:
            return "alene"
        if nk.skala and synlige and regler.omraadet_roper_et_snitt(regler.avrund(linje[1], nk.des), linje[2], andeler,
                                                                   [self.flest_bak(nk, e, periode) for e in enheter], nk.skala):
            return "smalt"
        return None

    def skjul_utledbare(self, nk, bokstav, nr, serie, skjulte):
        """Setter «x» i områdets serie der tallet ville latt leseren regne ut et skjermet skoletall."""
        tellere = self.skjermet_i[nk.par].get((bokstav, nr), {})
        if not tellere and not nk.sporsmaal:
            return
        linjer = self.linjer_for(nk.par, bokstav + nr)
        for rad in serie:
            if regler.er_tall(rad[1]):
                grunn = self.roper_en_skole(nk, rad[0], tellere[rad[0]], linjer[rad[0]]) if rad[0] in tellere else None
                if grunn is None and nk.sporsmaal and self.roper_en_svarskole(nk, bokstav, nr, rad[0], linjer[rad[0]]):
                    grunn = "svar"
                if grunn:
                    self._skjul(nk, bokstav, rad, skjulte, grunn)

    def _skjul(self, nk, bokstav, rad, skjulte, grunn):
        rad[1], rad[2] = "x", None
        skjulte.add((nk.id, rad[0]))
        self.stat["skjult_utledbar"][bokstav][nk.ind] += 1
        self.stat["skjult_grunn"][bokstav][grunn] += 1
        if rad[0] == nk.siste:
            self.stat["skjult_utledbar_siste"][bokstav] += 1

    def skjul_del(self, bokstav, tall, skjulte):
        """Lukker ett tall til når nøyaktig ett av tre er lukket: det samlede, studieforberedende og yrkesfag.

        To åpne av de tre gir det tredje. Er en del lukket, lukkes det samlede tallet. Er det samlede lukket,
        lukkes den minste delen. Medianer kan ikke regnes ut slik. Det samme gjelder utfallene som summerer
        til «ikke videre til et høyere nivå»: er nøyaktig ett lukket, lukkes det minste av de andre.
        """
        for nk in self.nokler:
            if len(nk.deler) != 2 or nk.median or nk.id not in tall:
                continue
            tre = [(nk2, {r[0]: r for r in tall[nk2.id]["s"]} if nk2.id in tall else {}) for nk2 in [nk] + nk.deler]
            for p in tre[0][1]:
                rader = [(nk2, r[p]) for nk2, r in tre if p in r]
                lukket = [nk2 for nk2, r in rader if r[1] == "s" or (nk2.id, p) in skjulte]
                aapne = [(nk2, r) for nk2, r in rader if regler.er_tall(r[1])]
                if len(lukket) == 1 and aapne:
                    if lukket[0] is nk:
                        nk2, rad = min(aapne, key=lambda x: (x[1][2] is None, x[1][2] or 0, x[0].id))
                    else:
                        nk2, rad = next(((k, r) for k, r in aapne if k is nk), (None, None))
                        if nk2 is None:
                            continue          # det samlede tallet er ikke publisert: ingenting å regne ut av
                    self._skjul(nk2, bokstav, rad, skjulte, "del")
        for nk in self.nokler:
            if not nk.utfall or nk.id not in tall:
                continue
            alle = [(nk2, {r[0]: r for r in tall[nk2.id]["s"]} if nk2.id in tall else {}) for nk2 in [nk] + nk.utfall]
            for p in alle[0][1]:
                rader = [(nk2, r[p]) for nk2, r in alle if p in r]
                aapne = [(nk2, r) for nk2, r in rader if regler.er_tall(r[1]) and nk2 is not nk]
                if sum(1 for nk2, r in rader if r[1] == "s" or (nk2.id, p) in skjulte) == 1 and len(aapne) >= 2:
                    nk2, rad = min(aapne, key=lambda x: (x[1][1], x[0].id))
                    self._skjul(nk2, bokstav, rad, skjulte, "del")

    def skjul_ikke_deltok(self, bokstav, tall, skjulte):
        """Lukker alle andelene for fritatt og ikke deltatt på et trinn når en av dem er lukket for området."""
        for nk in self.nokler:
            if not nk.sammen or nk.id not in tall:
                continue
            for rad in tall[nk.id]["s"]:
                if regler.er_tall(rad[1]) and any((nk2.id, rad[0]) in skjulte for nk2 in nk.sammen):
                    self._skjul(nk, bokstav, rad, skjulte, "sammen")

    @staticmethod
    def _svar_roper(andre):
        """Sann når svarprosenten ville røpet antallet bak et skjermet tall.

        andre er (celle, n, skjult) for de andre tallene fra samme undersøkelse, variant og periode.
        Står minst ett av dem åpent med antall, er antall svar kjent fra før, og svarprosenten røper
        ingenting. Står ingen slik, og minst ett er skjermet (eller skjult fordi det kunne regnes ut),
        gir svarprosenten ganger elevtallet antallet bak det skjermede tallet.
        """
        if any(regler.er_tall(c) and n is not None for c, n, _ in andre):
            return False
        return any(c == "s" or skjult for c, _, skjult in andre)

    def svar_skjult_skole(self, nk, o, periode):
        andre = []
        for nk2 in self.svar_andre[nk.par]:
            linjer = self.tall.get(nk2.par, {}).get(o)
            if linjer and periode in nk2.perioder:
                c, n = self.rad(nk2, o, linjer, periode, True)
                andre.append((c, n, False))
        return self._svar_roper(andre)

    def lag_svaroversikt(self):
        """Hvor mange skoler med side i hvert område som ikke viser svarprosenten, per nøkkel og periode."""
        self.svar_skjult_i = {}       # (par, bokstav, nr) -> {periode: antall skoler}
        for nk in self.svarnokler:
            enheter = self.tall.get(nk.par, {})
            for o in self.medlemmer[nk.gruppe]:
                linjer = enheter.get(o)
                if not linjer:
                    continue
                knr = self.sider[o]["kommune"]
                for p in nk.perioder:
                    c, _ = self.rad(nk, o, linjer, p, True)
                    if c == "x" or (regler.er_tall(c) and self.svar_skjult_skole(nk, o, p)):
                        for omraade in ((nk.par, "K", knr), (nk.par, "F", self.kommuner[knr]["fylke"])):
                            self.svar_skjult_i.setdefault(omraade, Counter())[p] += 1

    def skjul_svarprosent_omraade(self, bokstav, nr, tall, skjulte):
        """Områdets svarprosent er «x» når den ville røpet antallet bak områdets egne skjermede tall, og når
        nøyaktig én skole i området har skjult svarprosent. Da ga områdets svarprosent, elevtallene og de
        andre skolenes svarprosent antall svar på den ene skolen. Er områdets svarprosent 0 eller 100, har
        alle skolene det, også de som ikke viser den: da er den «x» når minst én skole ikke viser sin."""
        for nk in self.svarnokler:
            post = tall.get(nk.id)
            if not post:
                continue
            andre = [(nk2.id, {r[0]: r for r in tall[nk2.id]["s"]}) for nk2 in self.svar_andre[nk.par] if nk2.id in tall]
            for rad in post["s"]:
                if not regler.er_tall(rad[1]):
                    continue
                celler = [(r[1], r[2], (nid, rad[0]) in skjulte) for nid, rader in andre
                          for r in (rader.get(rad[0]),) if r is not None]
                skjult_i = self.svar_skjult_i.get((nk.par, bokstav, nr), {}).get(rad[0], 0)
                en_skole = skjult_i == 1 or (skjult_i > 1 and regler.er_ytterandel(rad[1]))
                if self._svar_roper(celler) or en_skole:
                    rad[1], rad[2] = "x", None
                    self.stat["svar_skjult"][bokstav] += 1
                    self.stat["svar_skjult_en_skole"][bokstav] += en_skole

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
                felles = dict(kommune=self.kommuner[s["kommune"]]["navn"], fylke=self.fylke_ved_navn[s["kommune"]],
                              periode=self.vgs_siste if gruppe == "vgs" else self.gs_siste)
                if gruppe == "vgs":
                    felles["profil"] = typ
                else:
                    felles["kostrakode"] = typ
                    felles["alene"] = typ is not None and self.kostra_antall[typ] == 1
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
        if t is not None and t[0] in "su":
            raise Byggstopp(f"elevtallet for {PROGRAM}{kode} er skjermet eller ugyldig for {orgnr} i {self.vgs_siste}, så "
                            "programprofilen kan ikke avgjøres")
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
                # Bare tall som vises på skolesiden, teller. Et tall som er «x» eller «g» der, er ikke med.
                c, n = self.rad(nk, o, linjer, nk.siste, True)
                if not regler.er_tall(c) or (n is not None and n < regler.MINSTE_ANTALL):
                    continue
                if nk.svarprosent and self.svar_skjult_skole(nk, o, nk.siste):
                    continue
                t = linjer.get(nk.siste)
                ut[o] = regler.desimal(t[1] if t is not None and t[0] == "t" else c)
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
        """Inntil seks nærmeste skoler med side som deler minst én gruppe, høyst 50 km unna. Luftlinje, én desimal."""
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
                if nedre_grense > regler.MAKS_NAER_KM or (len(beste) == 6 and nedre_grense > -beste[0][0]):
                    break
                b2, l2, o2 = punkter[j]
                if not (mine & grupper[o2]):
                    continue
                d = regler.avstand_km((bredde, lengde), (b2, l2))
                if d > regler.MAKS_NAER_KM:
                    continue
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
        self.stat.update(flyttet=Counter(), flyttet_over_tom=Counter(), ikke_flyttet_tall=Counter(),
                         ikke_flyttet_enheter=set(), celler=Counter(), nivaaord={}, faa=0, g_fra_tom=0, g_fra_null=0,
                         u_fra_null=0, utvidet_merknader=[], bidrag_utenfor_gruppe=[], privat_med_historikk=0,
                         skjult_utledbar={"K": Counter(), "F": Counter()},
                         skjult_grunn={"K": Counter(), "F": Counter()}, bidrag_priv_utelatt=[],
                         skjult_utledbar_siste=Counter(), svar_skjult=Counter(),
                         svar_skjult_en_skole=Counter(), andre_del_skjult=0, ikke_deltok_skjult=0, nevner_skjult={x: Counter() for x in "SKF"}, g_ikke_satt=0)
        self._omraadehusk = {}        # (par, område) -> linjene for området
        self.del_skjult = set()       # (ind, enhet, variant, periode) der et samlet tall er «x» fordi det røper en del
        self.sporsmaal_skjult = set() # det samme der tallet røper svarene på et skjermet enkeltspørsmål
        self.nevner_skjult = set()    # (ind, variant) med celler som er «x» fordi nevneren er under 5
        self.andre_del_skjult = set() # som del_skjult, for en del som er «x» fordi den andre gjelder for få
        self.ikke_deltok_skjult = set()     # det samme for fritatt og ikke deltatt når en av dem er skjermet
        self._mengder = {}
        self._siste = {}              # orgnr -> {nøkkel: raden for siste periode i skolefilen}
        self.lag_skjermingsoversikt()
        self.navnerekke = sorted(self.sider, key=lambda o: (regler.sorteringsnokkel(self.sider[o]["navn"]), o))
        self.i_kommune, self.i_fylke = {}, {}     # skolene med side i hvert område, sortert på navn
        for o in self.navnerekke:
            s = self.sider[o]
            self.i_kommune.setdefault(s["kommune"], []).append(o)
            self.i_fylke.setdefault(self.kommuner[s["kommune"]]["fylke"], []).append(o)
        self.lag_trinnbevis()
        self.lag_svaroversikt()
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
            "registernavn": s.get("registernavn"),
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
            if nk.svarprosent:
                for rad in serie:
                    if regler.er_tall(rad[1]) and self.svar_skjult_skole(nk, o, rad[0]):
                        rad[1], rad[2] = "x", None
                        self.stat["svar_skjult"]["S"] += 1
            siste = linjer.get(nk.siste)
            land = self.tall[nk.par]["I"].get(nk.siste)
            skjult = serie[-1][1] == "x"      # siste periode vises ikke: da følger verken intervall, nivå eller «få» med
            post = {"s": serie}
            if nk.nivaa == "intervall":
                post["iv"] = ([regler.avrund(siste[3], 1), regler.avrund(siste[4], 1)]
                              if siste is not None and siste[0] == "t" and siste[3] is not None
                              and siste[4] is not None and not skjult else None)
            faa_svarte = self.faa_svarte(nk, o, nk.siste)
            nv = None if skjult or faa_svarte else regler.nivaa(nk.nivaa, siste, land, nk.des)
            post["nv"] = nv
            post["faa"] = not skjult and nk.teller_elever and regler.faa(siste)
            sid = self.like[o][nk.gruppe][0]
            post["like"] = self.fordeling(sid, self.sett[sid], nk)
            tall[nk.id] = post
            # Tellinger til rapporten
            celler = self.stat["celler"]
            for p, c, _ in serie:
                self.stat["andre_del_skjult"] += (nk.ind, o, nk.variant, p) in self.andre_del_skjult
                self.stat["ikke_deltok_skjult"] += (nk.ind, o, nk.variant, p) in self.ikke_deltok_skjult
                if c == "x" and nk.andel and p in linjer and self.for_liten_nevner(nk, o, p, linjer[p][2] if linjer[p][0] == "t" else None):
                    self.stat["nevner_skjult"]["S"][nk.ind] += 1
                if c == 0 and nk.elevtrinn and nk.ind in (ELEVER_GS, ELEVER_VGS):
                    self.stat["g_ikke_satt"] += 1
                celler["tall" if regler.er_tall(c) else ("null" if c is None else c)] += 1
                if c in ("g", "u") and linjer.get(p) is not None:
                    if linjer[p][0] == "o":
                        self.stat["g_fra_tom"] += 1
                    elif linjer[p][0] == "u" and regler.raaverdi_er_null(linjer[p][1]):
                        self.stat["g_fra_null" if c == "g" else "u_fra_null"] += 1
            if nk.nivaa:
                self.stat["nivaaord"].setdefault(nk.nivaa, Counter())[nv or "ikke satt"] += 1
            if post["faa"]:
                self.stat["faa"] += 1
        ut["tall"] = tall
        ut["mestring"] = self.tilbud.mestring_skole(o, tall)
        ut["tilbud"] = self.tilbud.tilbud_skole(o)
        ut["naer"] = self.naer[o]
        self._siste[o] = {nid: post["s"][-1] for nid, post in tall.items()}
        # Posten skolen har i tabellene på kommune- og fylkessiden. «elever» er grunnskolens elevtall for
        # skoler med grunnskole og ellers elevtallet i videregående. En skole med begge deler har i tillegg
        # «eleverVgs», så tabellen for videregående ikke må vise grunnskolens elevtall.
        elever = self.gs_elever[o] if self.har_gs(o) else self.vgs_elever[o]
        rad = {"orgnr": o, "navn": s["navn"], "grupper": list(grupper), "eierform": s["eierform"],
               "egen": ut["egen"], "elever": elever}
        if self.har_gs(o) and "vgs" in grupper:
            rad["eleverVgs"] = self.vgs_elever[o]
        rad["bidrag"] = dict(self.bstatus[o])
        rad["t"] = {nk.id: self.siste_rad(nk, o) for nk in self.t_nokler(grupper)}
        self.skolerad[o] = rad
        return ut

    def faa_svarte(self, nk, enhet, periode):
        """Sann når under halvparten av elevene på trinnet svarte på undersøkelsen. De som svarte, kan da skille seg fra
        resten på en måte usikkerheten vi regner med, ikke dekker, så tallet får ikke nivåord."""
        t = self.linjer_for(nk.svarprosentpar, enhet).get(periode, _INGEN) if nk.svarprosentpar else _INGEN
        return t[0] == "t" and regler.avrund(t[1], self.nokkel[nk.svarprosentpar].des) < regler.MINSTE_SVARPROSENT

    def siste_rad(self, nk, o):
        """Raden for siste periode, lik den som står i skolefilen når skolen har tallet der."""
        ferdig = self._siste.get(o)
        if ferdig is not None and nk.id in ferdig:
            return list(ferdig[nk.id])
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
        skjulte = set()               # (nøkkel, periode) som er satt til «x» fordi et skjermet tall kunne regnes ut
        enhet = bokstav + (nr or "")
        for nk in self.nokler:
            if bokstav == "I":
                linjer = self.tall.get(nk.par, {}).get("I", {})
            else:
                linjer = self.omraadelinjer(self.tall, nk.par, bokstav, nr)
            if linjer:
                serie = self.serie(nk, enhet, linjer)
                if bokstav != "I":
                    if nk.andel:
                        self.stat["nevner_skjult"][bokstav][nk.ind] += sum(
                            1 for rad in serie if rad[1] == "x" and not any(
                                (nk.ind, enhet, nk.variant, rad[0]) in sett
                                for sett in (self.del_skjult, self.andre_del_skjult, self.ikke_deltok_skjult)))
                    # Skjult fordi tallet ville røpet et skjermet tall for området selv: teller som lukket i reglene under.
                    for sett in (self.del_skjult, self.sporsmaal_skjult, self.ikke_deltok_skjult):
                        skjulte.update((nk.id, rad[0]) for rad in serie if (nk.ind, enhet, nk.variant, rad[0]) in sett)
                    self.skjul_utledbare(nk, bokstav, nr, serie, skjulte)
                tall[nk.id] = {"s": serie}
        if bokstav != "I":
            self.skjul_del(bokstav, tall, skjulte)
            self.skjul_ikke_deltok(bokstav, tall, skjulte)
            self.skjul_svarprosent_omraade(bokstav, nr, tall, skjulte)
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

    def nok_private(self, nr, trinn):
        """Samletallet for private skoler i et fylke tas bare med når minst fem private skoler med trinnene har side
        der. Ellers ville det nesten vært tallet for én skole, og Udir publiserer ikke det."""
        antall = sum(1 for o in self.i_fylke.get(nr, []) if self.sider[o]["eierform"] == "P" and trinn in self.bstatus[o])
        if antall >= regler.MINSTE_PRIVATE:
            return True
        if any(t[0] == "t" for t in self.omraadelinjer(self.bidrag["priv"], (BIDRAG, trinn), "F", nr, tell=False).values()):
            self.stat["bidrag_priv_utelatt"].append((nr, trinn, antall))
        return False

    def fylkefil(self, nr):
        f = self.fylker[nr]
        skoler = self.i_fylke.get(nr, [])
        kommuner = sorted((k for k in self.kommuner.values() if k["fylke"] == nr),
                          key=lambda k: (regler.sorteringsnokkel(k["navn"]), k["nr"]))
        bidrag = [p for p in (self.bidragpost_omraade("F", nr, utvalg, trinn)
                              for trinn in BIDRAG_TRINN for utvalg in ("off", "priv") if utvalg == "off" or self.nok_private(nr, trinn)) if p]
        return {
            "nr": nr,
            "navn": f["navn"],
            "andreNavn": list(f.get("andreNavn") or []),
            "kommuner": [{"nr": k["nr"], "navn": k["navn"], "skoler": len(self.i_kommune.get(k["nr"], []))}
                         for k in kommuner],
            "tall": self.omraadetall("F", nr),
            "mestring": self.tilbud.mestring_omraade("F", nr),
            "gjennomforing": self.gjennomforing.fylke(nr),
            "utdanningsprogram": self.tilbud.utdanningsprogram_fylke(skoler),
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
            "mestring": self.tilbud.mestring_omraade("I", None),
            "tilbud": self.tilbud.tilbud_land(),
            "gjennomforing": self.gjennomforing.land(),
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
                "periode": {nk.id: nk.siste for nk in kolonner},
                "egne": [o for o in self.egne if gruppe in self.grupper[o]], "skoler": skoler}

    def sokfil(self):
        kommuner = sorted(self.kommuner.values(), key=lambda k: (regler.sorteringsnokkel(k["navn"]), k["nr"]))
        return {
            "skoler": [[o, self.sider[o]["navn"], self.sider[o]["kommune"], regler.gruppetegn(self.grupper[o]),
                        self.sider[o]["eierform"]] for o in self.navnerekke],
            "kommuner": [[k["nr"], k["navn"], k["fylke"]] for k in kommuner],
            "fylker": [[nr, self.fylker[nr]["navn"]] for nr in sorted(self.fylker)],
            "registernavn": {o: self.sider[o]["registernavn"] for o in sorted(self.sider) if self.sider[o].get("registernavn")},
        }

    # ------------------------------------------------------------ meta.json

    def kilder(self):
        versjon = {"nsr": self.registerkilde.get("nyeste_endring_i_nsr"), "eu": None, "sb": None, "sb_tillegg": None,
                   "kommuner": None}
        stempler = sorted({m for t in self.katalogtekster if "OppdatertDatoTid" in t for m in _TIDSSTEMPEL.findall(t)})
        if stempler:
            versjon["eu"] = stempler[-1]
        merker = sorted({m for t in self.katalogtekster for m in _VERSJONSMERKE.findall(t)})
        if merker:
            versjon["sb"] = versjon["sb_tillegg"] = ", ".join(merker)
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
            ut.append({"id": kid, "navn": navn, "utgiver": utgiver, "hentet": max(datoer), "versjon": versjon[kid],
                       "lisens": dict(zip(("navn", "lenke"), LISENS[kid]))})
        g = self.gjennomforing
        ut.append({"id": g.kilde["id"], "navn": g.kilde["navn"], "utgiver": g.kilde["utgiver"], "hentet": g.kilde["hentet"],
                   "versjon": g.kilde["oppdatert"], "lisens": {"navn": g.lisens["navn"], "lenke": g.lisens["lenke"]}})
        return ut

    def metatekster_uten_katalog(self):
        """Tekstene i meta.json som kommer fra oppsettet og bygget, ikke fra katalogene."""
        ut = [self.eier["navn"], self.eier["bunntekst"], self.eier["skoletekst"]]
        ut += [tekst for post in self.oppsett["deler"] for tekst in post.values()]
        ut += list(self.oppsett["merker"].values()) + list(self.oppsett["variantnavn"].values())
        ut += [post[felt] for post in self.oppsett["grupper"].values() for felt in ("navn", "flertall")]
        ut += [post[felt] for post in self.oppsett["indikatorer"] for felt in ("kort", "forklaring")]
        ut += list(CELLETEKST.values()) + [felt for kilde in KILDER for felt in kilde[1:3]]
        for post in self.oppsett["indikatorer"]:
            ut += post.get("forbehold", []) + [tekst for t in post.get("aarForbehold", {}).values() for tekst in t]
        ut += EGNE_FORBEHOLD + self.tilbud.tekster() + self.gjennomforing.egne_tekster() + list(self.tekster.felles.values())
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

    def _egne_forbehold(self, ind):
        """Forbehold bygget selv legger til: hvorfor noen celler står som «x» for denne indikatoren."""
        ut = []
        if ind in self.vis_fra and any(nk.perioder[0] < self.vis_fra[ind] for nk in self.nokler if nk.ind == ind):
            ut.append((FORBEHOLD_MOBBING if ind in self.mobbetall else FORBEHOLD_VIS_FRA).format(fra=self.vis_fra[ind]))
        skjulte_nevnere = [nk for nk in self.nokler if nk.ind == ind and nk.par in self.nevner_skjult]
        ikke_deltok = any(i == ind for i, _, _, _ in self.ikke_deltok_skjult)
        if any(nk.nevnerpar is None for nk in skjulte_nevnere):
            ut.append(FORBEHOLD_FAA_PERSONER)
        if any(nk.nevnerpar is not None for nk in skjulte_nevnere) and not ikke_deltok:
            ut.append(FORBEHOLD_FAA_PAA_TRINNET)
        if ikke_deltok:
            ut.append(FORBEHOLD_IKKE_DELTOK)
        if any(i == ind for i, _, _, _ in self.andre_del_skjult):
            ut.append(FORBEHOLD_ANDRE_DELEN)
        if any(i == ind for i, _, _, _ in self.sporsmaal_skjult):
            ut.append(FORBEHOLD_SPORSMAAL)
        utledbar = self.stat["skjult_utledbar"]["K"][ind] or self.stat["skjult_utledbar"]["F"][ind]
        en_del = any(i == ind for i, _, _, _ in self.del_skjult)
        if utledbar or en_del:
            ut.append(FORBEHOLD_UTLEDBAR_OG_DEL if utledbar and en_del else FORBEHOLD_UTLEDBAR if utledbar else FORBEHOLD_DEL)
        if self.ind[ind].get("rolle") == SVARPROSENT and sum(self.stat["svar_skjult"].values()):
            ut.append(FORBEHOLD_SVARPROSENT)
        return ut

    def les_tekster(self):
        """Finner de ferdige tekstene for hvert tall, og stopper når en tekst ikke er vurdert (oppsett/tekster.json)."""
        self.stat["forbehold_utelatt"] = []
        t = self.tekster
        self.ferdigtekst = {}
        for i, post in self.ind.items():
            kat = self.katalog[i]
            # Oppsettets egne forbehold står i stedet for katalogens der de finnes.
            aar = post.get("aarForbehold", kat["aar_forbehold"])
            aar = {p: self._uten_enheter_uten_side(i, x if isinstance(x, list) else [x]) for p, x in aar.items()}
            self.ferdigtekst[i] = t.for_indikator(i, {
                "navn": kat["navn"], "forklaring": post["forklaring"], "nBetyr": kat["n_betyr"], "kilde": kat["kilde"]["rapport"],
                "forbehold": self._uten_enheter_uten_side(i, post.get("forbehold", kat["forbehold"])), "aarForbehold": aar})
        for i in self.gjennomforing.inder:
            self.ferdigtekst[i] = t.for_indikator(i, self.gjennomforing.kildetekster(i))
        bkat = self.katalog[BIDRAG]
        self.ferdigtekst[BIDRAG] = t.for_indikator(BIDRAG, {
            "navn": None, "forklaring": None, "nBetyr": None, "kilde": bkat["kilde"]["rapport"],
            "forbehold": self._uten_enheter_uten_side(BIDRAG, bkat["forbehold"]), "aarForbehold": {}})
        self.tilbud.les_tekster(t)
        t.krev_vurdert("merker, ingresser og celler", [*self.oppsett["merker"].values(), *(d["ingress"] for d in self.oppsett["deler"]),
                                                       *CELLETEKST.values()])
        t.krev_vurdert("oppsett/tilbud.json", self.tilbud.egne_tekster() + self.gjennomforing.egne_tekster())
        t.krev_vurdert("byggets egne forbehold", EGNE_FORBEHOLD)
        t.stopp_ved_feil()
        ubrukte = t.ubrukte()
        self.kontroller.append(("Alle tekster ved tallene er vurdert i oppsett/tekster.json", "ok",
                                f"{len(self.ferdigtekst)} tall, {len(t.brukt)} tekster. Rader som ingen tekst i kildene treffer lenger: "
                                + ("; ".join(ubrukte[:10]) + (f" … og {len(ubrukte) - 10} til" if len(ubrukte) > 10 else "") or "ingen")))

    def metafil(self, versjon):
        kilder = self.kildeliste
        ind = {}
        for i, post in self.ind.items():
            kat = self.katalog[i]
            varianter = [nk for nk in self.nokler if nk.ind == i]
            t = self.ferdigtekst[i]
            ind[i] = {
                "navn": t["navn"],
                "kort": post["kort"],
                "forklaring": t["forklaring"],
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
                "kilde": t["kilde"],
                "nBetyr": t["nBetyr"],
                "forbehold": self.tekster.sett_sammen(i, t["forbehold"], self._egne_forbehold(i)),
                "aarForbehold": t["aarForbehold"],
                "perioder": {nk.variant: list(nk.perioder) for nk in varianter},
                "siste": {nk.variant: nk.siste for nk in varianter},
                "land": {nk.variant: regler.avrund(self.tall[nk.par]["I"][nk.siste][1], nk.des) for nk in varianter},
            }
        ordinaere_kommuner = sum(1 for k in self.kommuner.values() if not k.get("merke"))
        ordinaere_fylker = sum(1 for f in self.fylker.values() if not f.get("merke"))
        return {
            "proveversjon": True,
            "hentet": max(k["hentet"] for k in kilder),
            "versjon": versjon,
            "eier": {"navn": self.eier["navn"], "bunntekst": self.eier["bunntekst"], "skoletekst": self.eier["skoletekst"],
                     "skoler": sorted(self.egne)},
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
                "kilde": self.ferdigtekst[BIDRAG]["kilde"],
                "forbehold": self.ferdigtekst[BIDRAG]["forbehold"],
            },
            "mestring": self.tilbud.meta_mestring(),
            "tilbud": self.tilbud.meta_tilbud(),
            "gjennomforing": self.gjennomforing.meta(self.ferdigtekst),
            "fellesForbehold": dict(self.tekster.felles),
        }

    # ------------------------------------------------------------ hele bygget

    def forbered(self):
        """Leser alt og avgjør hvem som får side. Etterpå kan filene settes sammen med lag_filer()."""
        self.les_oppsett()
        self.les_register()
        self.logg("oppsett, kataloger og register er lest")
        self.les_tall()
        self.finn_perioder()
        self.kontroller_omraadekoder()
        self.avgjor_sider()
        self.kontroller_dekning()
        self.les_tekster()
        self.kildeliste = self.kilder()

    def kjor(self):
        """Leser alt, setter sammen filene og kontrollerer dem. Gir {relativ sti: byte}."""
        self.forbered()
        form = data_kontroll.Formkontroll(self)
        byte = {}
        # Hver fil kontrolleres mot formen i kontrakten og gjøres så om til byte.
        for sti, obj in self.lag_filer():
            form.fil(sti, obj)
            byte[sti] = til_json(obj)
        # Versjonen regnes over alle filene i sortert rekkefølge, også meta.json. Der inngår filen slik
        # den er med tomt versjonsfelt, så en endring som bare treffer meta.json, også gir ny versjon.
        meta_uten_versjon = til_json(self.metafil(""))
        sha = hashlib.sha256()
        for sti in sorted(list(byte) + ["meta.json"]):
            sha.update(meta_uten_versjon if sti == "meta.json" else byte[sti])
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
        # Radene under er telt i formkontrollen. Et avvik der har alt stoppet bygget lenger opp.
        t = form.teller
        self.kontroller.append(("Antall bak skjermede tall følger ikke med: n er null i alle celler som ikke er tall",
                                "ok", f"{t['ikke_tall']} celler som ikke er tall, av {t['celler']} celler"))
        self.kontroller.append(("Ingen andel er regnet av færre enn 5 personer", "ok",
                                f"{sum(self.stat['nevner_skjult']['S'].values())} celler for skoler og "
                                f"{sum(self.stat['nevner_skjult']['K'].values())} for kommuner vises ikke («x»)"))
        self.kontroller.append(("Ingen skjermede skoletall kan regnes ut nøyaktig av kommunens eller fylkets tall og de andre skolene",
                                "ok", f"{t['omraadeceller']} celler i kommune- og fylkesfilene kontrollert mot skolefilene. "
                                f"{sum(self.stat['skjult_utledbar']['K'].values())} celler for kommuner og "
                                f"{sum(self.stat['skjult_utledbar']['F'].values())} for fylker vises ikke («x»)"))
        self.kontroller.append(("Fritatt og ikke deltatt på nasjonale prøver står bare når ingen av andelene for trinnet er skjermet, og "
                                "studieforberedende og yrkesfag bare når ingen av dem gjelder for få", "ok",
                                f"{self.stat['ikke_deltok_skjult']} og {self.stat['andre_del_skjult']} celler for skoler vises ikke («x») "
                                "av disse grunnene"))
        self.kontroller.append(("Ingen skjermede enkeltspørsmål er nesten kjent av tallet de inngår i", "ok",
                                f"{t['sporsmaalsceller']} celler kontrollert. {len(self.sporsmaal_skjult)} vises ikke («x»): "
                                + ", ".join(f"{n} for {navn}" for navn, n in sorted(Counter(
                                    {"K": "kommuner", "F": "fylker"}.get(x[1][0], "skoler") for x in self.sporsmaal_skjult).items()))))
        self.kontroller.append(("Aldri nøyaktig ett lukket av tre: samlet, studieforberedende og yrkesfag", "ok",
                                f"{t['tredelte']} perioder kontrollert"))
        self.kontroller.append(("Mestringsnivå vises bare som hel fordeling, og aldri for kommuner", "ok",
                                f"{t['fordelinger']} fordelinger kontrollert. {self.tilbud.stat['skjermet']} for skoler er skjermet, "
                                f"{self.tilbud.stat['delvis']} av dem bare delvis i kilden"))
        self.kontroller.append(("Svarprosenten vises ikke der den ville røpet antallet bak et skjermet tall, eller når trinnet "
                                "hadde under 5 elever", "ok",
                                f"{t['svarceller']} celler med svarprosent kontrollert. {self.stat['svar_skjult']['S']} celler "
                                f"for skoler, {self.stat['svar_skjult']['K']} for kommuner og "
                                f"{self.stat['svar_skjult']['F']} for fylker vises ikke («x»)"))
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
    except regler.Regelfeil as feil:
        print(f"STOPPET: {feil}. Ingenting er skrevet.", file=feil_ut)
        return 1
    except (LookupError, TypeError, ValueError, AttributeError, ArithmeticError) as feil:
        # En feil i inndata eller oppsett som ingen kontroll fanget. Ingenting er skrevet. Meldingen sier
        # hvor det stoppet, så feilen kan finnes uten feilsporing.
        sted = traceback.extract_tb(feil.__traceback__)[-1]
        print(f"STOPPET: uventet feil i inndata eller oppsett ({type(feil).__name__}: {feil}) i "
              f"{Path(sted.filename).name} linje {sted.lineno} ({sted.name}). Ingenting er skrevet.", file=feil_ut)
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
