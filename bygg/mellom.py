"""Skriver, leser og kontrollerer mellomformatet.

Mellomformatet er det ene formatet resten av byggeløpet leser. Hver linje er ett tall for én
enhet, indikator, variant, periode og utvalg:

    {"enhet":"974590824","ind":"gsp","variant":"10","aar":"2025-26","utvalg":"alle","v":47.1,
     "st":"tall","n":229,"nst":null,"lav":null,"hoy":null,"sd":null,"kilde":"sb",
     "fil":"gspoeng_202206-202606"}

Mapper under mellomlager/:
    tall/<navn>.jsonl.gz     linjene
    avvist/<navn>.jsonl.gz   linjer for rader som ikke er en gyldig enhet, med feltet grunn
    katalog/<navn>.json      én post per indikator: hva tallet er og hva det bygger på
    rapport/<navn>.md        dekning, avviste rader og kontroller

Skriveren validerer hver linje, nekter samme nøkkel to ganger og skriver sortert, slik at lik
inndata gir like byte. Hele beskrivelsen står i docs/mellomformat.md.

Kontroll av et ferdig mellomlager (nøkler på tvers av filer, og katalog mot linjer):
    python3 -I bygg/mellom.py
"""
from __future__ import annotations

import gzip
import heapq
import json
import math
import os
import re
import sys
from collections import Counter
from pathlib import Path

ROT = Path(__file__).resolve().parent.parent
MELLOMLAGER = ROT / "mellomlager"

FELT = ("enhet", "ind", "variant", "aar", "utvalg", "v", "st", "n", "nst", "lav", "hoy", "sd", "kilde", "fil")
NOKKELFELT = ("enhet", "ind", "variant", "aar", "utvalg")
STATUSER = ("tall", "skjermet", "tom", "ugyldig")
UTVALG = ("alle", "off", "priv")
KATALOGFELT = ("ind", "navn", "maaleenhet", "desimaler", "lavBedre", "varianter", "aar", "utvalg",
               "kilde", "n_betyr", "forbehold", "aar_forbehold")

_ORGNR = re.compile(r"\d{9}")
_ENHET = re.compile(r"\d{9}|K\d{4}|F\d{2}|I")
_IND = re.compile(r"[a-z0-9._]+")
_VARIANT = re.compile(r"[0-9A-Za-zÆØÅæøå._+\-]+")
_KILDE = re.compile(r"[a-z0-9_]+")
_FILNAVN = re.compile(r"[a-z0-9][a-z0-9_\-]*")
_SKOLEAAR = re.compile(r"(\d{4})-(\d{2})")
_TOAAR = re.compile(r"(\d{4})\+(\d{4})")
_KALENDERAAR = re.compile(r"\d{4}")


class MellomFeil(Exception):
    """En linje, en katalogpost eller en fil bryter reglene for mellomformatet."""


# ---------------------------------------------------------------- linjer

def er_orgnr(enhet):
    """Sann når enheten er et organisasjonsnummer (ni siffer), altså en skole."""
    return isinstance(enhet, str) and _ORGNR.fullmatch(enhet) is not None


def gyldig_aar(aar):
    """Sann for «2025-26» (skoleår), «2024+2025» (to kalenderår etter hverandre) og «2025»."""
    if not isinstance(aar, str):
        return False
    treff = _SKOLEAAR.fullmatch(aar)
    if treff:
        return (int(treff[1]) + 1) % 100 == int(treff[2])
    treff = _TOAAR.fullmatch(aar)
    if treff:
        return int(treff[1]) + 1 == int(treff[2])
    return _KALENDERAAR.fullmatch(aar) is not None


def nokkel(linje):
    """Linjens nøkkel: (enhet, ind, variant, aar, utvalg)."""
    return tuple(linje[f] for f in NOKKELFELT)


def _er_tall(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _er_tekst(x):
    return isinstance(x, str) and x != "" and x == x.strip() and not any(ord(c) < 32 for c in x)


def feil_i_linje(linje, avvist=False):
    """Alle regelbrudd i en linje, som en liste med tekster. Tom liste betyr gyldig linje.

    Med avvist=True gjelder reglene for mellomlager/avvist/: enhet er kildens egen kode,
    feltet grunn er påkrevd, og feltet navn er tillatt.
    """
    if not isinstance(linje, dict):
        return ["linjen er ikke et objekt"]
    feil = []
    tillatt = set(FELT) | {"raa"} | ({"grunn", "navn"} if avvist else set())
    mangler = [f for f in FELT if f not in linje]
    if mangler:
        feil.append(f"mangler felt: {', '.join(mangler)}")
    ukjente = sorted(f for f in linje if f not in tillatt)
    if ukjente:
        feil.append(f"ukjent felt: {', '.join(ukjente)}")
    if mangler:
        return feil

    enhet = linje["enhet"]
    if avvist:
        if not _er_tekst(enhet):
            feil.append(f"enhet må være kildens kode som tekst, fikk {enhet!r}")
        if not _er_tekst(linje.get("grunn")):
            feil.append("avvist linje mangler grunn")
        if "navn" in linje and not isinstance(linje["navn"], str):
            feil.append("navn må være tekst")
    elif not (isinstance(enhet, str) and _ENHET.fullmatch(enhet)):
        feil.append(f"enhet må være ni siffer, K + fire siffer, F + to siffer eller I, fikk {enhet!r}")
    if not (isinstance(linje["ind"], str) and _IND.fullmatch(linje["ind"])):
        feil.append(f"ind må ha små bokstaver a–z, tall, punktum og understrek, fikk {linje['ind']!r}")
    if not (isinstance(linje["variant"], str) and _VARIANT.fullmatch(linje["variant"])):
        feil.append(f"variant må være tekst uten mellomrom, fikk {linje['variant']!r}")
    if not gyldig_aar(linje["aar"]):
        feil.append(f"aar må være som «2025-26», «2024+2025» eller «2025», fikk {linje['aar']!r}")
    if linje["utvalg"] not in UTVALG:
        feil.append(f"utvalg må være alle, off eller priv, fikk {linje['utvalg']!r}")
    elif not avvist and er_orgnr(enhet) and linje["utvalg"] != "alle":
        feil.append(f"en skolelinje skal ha utvalg «alle», fikk {linje['utvalg']!r}")

    st, v = linje["st"], linje["v"]
    if st not in STATUSER:
        feil.append(f"st må være tall, skjermet, tom eller ugyldig, fikk {st!r}")
    elif st == "tall":
        if not _er_tall(v):
            feil.append(f"st er «tall», men v er ikke et tall: {v!r}")
    elif v is not None:
        feil.append(f"st er «{st}», men v er ikke null: {v!r}")
    if st == "ugyldig":
        if not (isinstance(linje.get("raa"), str) and linje["raa"] != ""):
            feil.append("st er «ugyldig», men råverdien mangler i feltet raa")
    elif "raa" in linje:
        feil.append("feltet raa er bare tillatt når st er «ugyldig»")

    n, nst = linje["n"], linje["nst"]
    if n is not None and not (isinstance(n, int) and not isinstance(n, bool) and n >= 0):
        feil.append(f"n må være et heltall fra 0 og opp eller null, fikk {n!r}")
    if nst not in (None, "skjermet"):
        feil.append(f"nst må være «skjermet» eller null, fikk {nst!r}")
    elif nst == "skjermet" and n is not None:
        feil.append("nst er «skjermet», men n har en verdi")
    for f in ("lav", "hoy", "sd"):
        if linje[f] is not None and not _er_tall(linje[f]):
            feil.append(f"{f} må være et tall eller null, fikk {linje[f]!r}")
    if _er_tall(linje["lav"]) and _er_tall(linje["hoy"]) and linje["lav"] > linje["hoy"]:
        feil.append(f"lav ({linje['lav']}) er større enn hoy ({linje['hoy']})")
    if _er_tall(linje["sd"]) and linje["sd"] < 0:
        feil.append(f"sd er negativ: {linje['sd']}")
    if not (isinstance(linje["kilde"], str) and _KILDE.fullmatch(linje["kilde"])):
        feil.append(f"kilde må være en kort nøkkel som «sb», fikk {linje['kilde']!r}")
    if not _er_tekst(linje["fil"]) or " " in linje["fil"]:
        feil.append(f"fil må være navnet på råfilen uten mellomrom, fikk {linje['fil']!r}")
    return feil


def valider_linje(linje, avvist=False):
    """Stopper med MellomFeil når linjen bryter en regel. Se feil_i_linje()."""
    feil = feil_i_linje(linje, avvist)
    if feil:
        raise MellomFeil(f"ugyldig linje {json.dumps(linje, ensure_ascii=False, default=str)}: " + "; ".join(feil))


def lag_linje(enhet, ind, variant, aar, fil, verdi, n=None, lav=None, hoy=None, sd=None,
              utvalg="alle", kilde="sb", grunn=None, navn=None):
    """Lager en gyldig linje fra tolkede celler.

    verdi, n, lav, hoy og sd er celler fra udircsv (alt med feltene status og verdi), rene tall
    eller None. Slik blir de til felt:
      verdi  tall -> v og st «tall»; skjermet -> st «skjermet»; tom eller None -> st «tom»
      n      heltall -> n; skjermet -> nst «skjermet»; tom eller None -> n null.
             Et antall som ikke er et heltall, stopper med MellomFeil.
      lav, hoy, sd  tall -> tallet; alt annet -> null
    Med grunn blir det en linje for mellomlager/avvist/: enhet er da kildens egen kode, og
    grunn (og navn, kildens navn på enheten) følger med. Linjen valideres før den gis tilbake.
    """
    v, st = None, "tom"
    status, tall = _status_og_verdi(verdi)
    if status == "tall":
        v, st = tall, "tall"
    elif status == "skjermet":
        st = "skjermet"
    elif status != "tom":
        raise MellomFeil(f"verdien for {enhet} {ind} {variant} {aar} har status {status!r}, ventet tall, skjermet eller tom")
    antall, nst = None, None
    status, tall = _status_og_verdi(n)
    if status == "tall":
        if isinstance(tall, float) and tall.is_integer():
            tall = int(tall)
        antall = tall
    elif status == "skjermet":
        nst = "skjermet"
    elif status != "tom":
        raise MellomFeil(f"antallet for {enhet} {ind} {variant} {aar} har status {status!r}, ventet tall, skjermet eller tom")
    linje = {
        "enhet": enhet, "ind": ind, "variant": variant, "aar": aar, "utvalg": utvalg,
        "v": v, "st": st, "n": antall, "nst": nst,
        "lav": _bare_tall(lav), "hoy": _bare_tall(hoy), "sd": _bare_tall(sd),
        "kilde": kilde, "fil": fil,
    }
    if grunn is not None:
        linje["grunn"] = grunn
        if navn is not None:
            linje["navn"] = navn
    elif navn is not None:
        raise MellomFeil("navn er bare tillatt på avviste linjer (sammen med grunn)")
    valider_linje(linje, avvist=grunn is not None)
    return linje


def gjor_ugyldig(linje, raa):
    """Kopi av linjen med st «ugyldig», v null og råverdien i feltet raa.

    Brukes når en verdi forkastes etter en dokumentert regel. Regelen skal stå i katalogens
    forbehold for indikatoren.
    """
    ny = dict(linje)
    ny["v"], ny["st"], ny["raa"] = None, "ugyldig", raa
    valider_linje(ny, avvist="grunn" in ny)
    return ny


def gjor_avvist(linje, grunn, navn=None):
    """Kopi av linjen for mellomlager/avvist/, med grunn (og kildens navn på enheten)."""
    ny = dict(linje)
    ny["grunn"] = grunn
    if navn is not None:
        ny["navn"] = navn
    valider_linje(ny, avvist=True)
    return ny


def _status_og_verdi(celle):
    if celle is None:
        return "tom", None
    if _er_tall(celle):
        return "tall", celle
    if hasattr(celle, "status") and hasattr(celle, "verdi"):
        return celle.status, celle.verdi
    raise MellomFeil(f"ventet en celle, et tall eller None, fikk {celle!r}")


def _bare_tall(celle):
    status, tall = _status_og_verdi(celle)
    return tall if status == "tall" else None


# ---------------------------------------------------------------- filer med linjer

def _mappe(rot, del_):
    return Path(MELLOMLAGER if rot is None else rot) / del_


def _filnavn(navn):
    if not (isinstance(navn, str) and _FILNAVN.fullmatch(navn)):
        raise MellomFeil(f"filnavnet {navn!r} må ha små bokstaver a–z, tall, bindestrek og understrek")
    return navn


def _ordnet(linje, avvist):
    rekkefolge = FELT + (("raa",) if "raa" in linje else ()) + (("grunn", "navn") if avvist else ())
    return {f: linje[f] for f in rekkefolge if f in linje}


def _skriv_atomisk(sti, skriv):
    sti.parent.mkdir(parents=True, exist_ok=True)
    midlertidig = sti.with_name(sti.name + ".tmp")
    try:
        with open(midlertidig, "wb") as f:
            skriv(f)
        os.replace(midlertidig, sti)
    finally:
        if midlertidig.exists():
            midlertidig.unlink()


def _skriv_linjer(sti, linjer, avvist):
    klare = {}
    for nr, linje in enumerate(linjer, start=1):
        feil = feil_i_linje(linje, avvist)
        if feil:
            raise MellomFeil(f"{sti.name}, linje nr. {nr} i inndata er ugyldig "
                             f"({json.dumps(linje, ensure_ascii=False, default=str)}): " + "; ".join(feil))
        k = nokkel(linje)
        if k in klare:
            raise MellomFeil(f"{sti.name}: samme nøkkel to ganger: {k}")
        klare[k] = json.dumps(_ordnet(linje, avvist), ensure_ascii=False, separators=(",", ":"),
                              allow_nan=False).encode("utf-8")

    def skriv(f):
        # Fast tidsstempel og intet filnavn i gzip-hodet: lik inndata gir like byte.
        with gzip.GzipFile(filename="", mode="wb", fileobj=f, mtime=0, compresslevel=9) as z:
            for k in sorted(klare):
                z.write(klare[k])
                z.write(b"\n")

    _skriv_atomisk(sti, skriv)
    return sti


def _les_linjer(sti, valider, avvist):
    sti = Path(sti)
    with gzip.open(sti, "rt", encoding="utf-8") as f:
        for nr, tekst in enumerate(f, start=1):
            try:
                linje = json.loads(tekst)
            except json.JSONDecodeError as feil:
                raise MellomFeil(f"{sti.name} linje {nr}: ikke gyldig JSON ({feil})") from None
            if valider:
                feil = feil_i_linje(linje, avvist)
                if feil:
                    raise MellomFeil(f"{sti.name} linje {nr}: " + "; ".join(feil))
            yield linje


def skriv_tall(navn, linjer, rot=None):
    """Skriver mellomlager/tall/<navn>.jsonl.gz og gir stien.

    Hver linje valideres. Samme nøkkel to ganger stopper skrivingen. Linjene sorteres på
    nøkkelen, så rekkefølgen i inndata spiller ingen rolle, og lik inndata gir like byte.
    Filen skrives ferdig ved siden av og byttes inn til slutt. linjer kan være en generator.
    """
    return _skriv_linjer(_mappe(rot, "tall") / f"{_filnavn(navn)}.jsonl.gz", linjer, avvist=False)


def les_tall(sti, valider=True):
    """Gir linjene i en fil fra mellomlager/tall/, én om gangen, i filens (sorterte) rekkefølge."""
    return _les_linjer(sti, valider, avvist=False)


def skriv_avvist(navn, linjer, rot=None):
    """Skriver mellomlager/avvist/<navn>.jsonl.gz. Som skriv_tall(), men linjene har grunn."""
    return _skriv_linjer(_mappe(rot, "avvist") / f"{_filnavn(navn)}.jsonl.gz", linjer, avvist=True)


def les_avvist(sti, valider=True):
    """Gir linjene i en fil fra mellomlager/avvist/."""
    return _les_linjer(sti, valider, avvist=True)


def tallfiler(rot=None):
    """Stiene til alle filene i mellomlager/tall/, sortert på navn."""
    return sorted(_mappe(rot, "tall").glob("*.jsonl.gz"))


def avvistfiler(rot=None):
    """Stiene til alle filene i mellomlager/avvist/, sortert på navn."""
    return sorted(_mappe(rot, "avvist").glob("*.jsonl.gz"))


def kontroller_unike_nokler(rot=None, stopp=True):
    """Kontrollerer at ingen nøkkel står i to ulike filer i mellomlager/tall/.

    Gir en liste med (nøkkel, [filnavn]) for hver nøkkel som står flere steder. Med stopp=True
    (standard) kommer MellomFeil i stedet når listen ikke er tom. En fil som ikke er sortert,
    er ikke skrevet av skriv_tall() og stopper kontrollen uansett.
    """
    def nokler(sti):
        forrige = None
        for linje in les_tall(sti, valider=False):
            k = nokkel(linje)
            if forrige is not None and k <= forrige:
                raise MellomFeil(f"{sti.name} er ikke sortert, eller har samme nøkkel to ganger: {forrige} står før {k}")
            forrige = k
            yield k, sti.name

    doble = []
    forrige, filer = None, []
    for k, fil in heapq.merge(*(nokler(sti) for sti in tallfiler(rot))):
        if k == forrige:
            filer.append(fil)
            continue
        if len(filer) > 1:
            doble.append((forrige, filer))
        forrige, filer = k, [fil]
    if len(filer) > 1:
        doble.append((forrige, filer))
    if doble and stopp:
        k, filer = doble[0]
        raise MellomFeil(f"{len(doble)} nøkler står i flere filer i mellomlager/tall/. Første: {k} i {', '.join(filer)}")
    return doble


# ---------------------------------------------------------------- katalog

def feil_i_katalogpost(post):
    """Alle regelbrudd i en katalogpost, som en liste med tekster."""
    if not isinstance(post, dict):
        return ["posten er ikke et objekt"]
    feil = []
    mangler = [f for f in KATALOGFELT if f not in post]
    if mangler:
        return [f"mangler felt: {', '.join(mangler)}"]
    ukjente = sorted(f for f in post if f not in KATALOGFELT)
    if ukjente:
        feil.append(f"ukjent felt: {', '.join(ukjente)}")
    if not (isinstance(post["ind"], str) and _IND.fullmatch(post["ind"])):
        feil.append(f"ind er ugyldig: {post['ind']!r}")
    for f in ("navn", "maaleenhet"):
        if not _er_tekst(post[f]):
            feil.append(f"{f} må være en tekst, fikk {post[f]!r}")
    d = post["desimaler"]
    if not (isinstance(d, int) and not isinstance(d, bool) and 0 <= d <= 6):
        feil.append(f"desimaler må være et heltall fra 0 til 6, fikk {d!r}")
    if not any(post["lavBedre"] is x for x in (True, False, None)):
        feil.append(f"lavBedre må være true, false eller null, fikk {post['lavBedre']!r}")
    for f, gyldig in (("varianter", lambda x: isinstance(x, str) and _VARIANT.fullmatch(x)),
                      ("aar", gyldig_aar), ("utvalg", lambda x: x in UTVALG)):
        liste = post[f]
        if not (isinstance(liste, list) and liste):
            feil.append(f"{f} må være en liste med minst én verdi")
        elif not all(gyldig(x) for x in liste):
            feil.append(f"{f} har en ugyldig verdi: {liste!r}")
        elif len(set(liste)) != len(liste):
            feil.append(f"{f} har samme verdi to ganger")
    kilde = post["kilde"]
    if not (isinstance(kilde, dict) and set(kilde) == {"rapport", "filer"}):
        feil.append("kilde må være et objekt med feltene rapport og filer")
    else:
        if not _er_tekst(kilde["rapport"]):
            feil.append("kilde.rapport må si hvilken rapport tallet kommer fra")
        if not (isinstance(kilde["filer"], list) and kilde["filer"] and all(_er_tekst(x) for x in kilde["filer"])):
            feil.append("kilde.filer må være en liste med minst ett filnavn")
    if post["n_betyr"] is not None and not _er_tekst(post["n_betyr"]):
        feil.append("n_betyr må være en tekst, eller null når indikatoren ikke har n")
    if not (isinstance(post["forbehold"], list) and all(_er_tekst(x) for x in post["forbehold"])):
        feil.append("forbehold må være en liste med tekster")
    af = post["aar_forbehold"]
    if not (isinstance(af, dict) and all(gyldig_aar(k) and _er_tekst(v) for k, v in af.items())):
        feil.append("aar_forbehold må være et objekt fra periode til tekst")
    elif isinstance(post["aar"], list) and any(k not in post["aar"] for k in af):
        feil.append("aar_forbehold har en periode som ikke står i aar")
    return feil


def skriv_katalog(navn, poster, rot=None):
    """Skriver mellomlager/katalog/<navn>.json: én post per indikator, sortert på ind.

    Hver post må ha feltene i KATALOGFELT og ikke flere. Katalogen sier hva tallet er, hvilken
    rapport og hvilke råfiler det kommer fra, hva n betyr, og hvilke forbehold som gjelder.
    Det er dette nettstedet viser som grunnlaget for tallet, så feltene kan ikke stå tomme.
    """
    sti = _mappe(rot, "katalog") / f"{_filnavn(navn)}.json"
    poster = list(poster)
    for post in poster:
        feil = feil_i_katalogpost(post)
        if feil:
            ind = post.get("ind") if isinstance(post, dict) else None
            raise MellomFeil(f"{sti.name}: ugyldig katalogpost for {ind!r}: " + "; ".join(feil))
    doble = [ind for ind, antall in Counter(p["ind"] for p in poster).items() if antall > 1]
    if doble:
        raise MellomFeil(f"{sti.name}: indikatoren står flere ganger i katalogen: {doble}")
    ordnet = [{f: post[f] for f in KATALOGFELT} for post in sorted(poster, key=lambda p: p["ind"])]
    tekst = json.dumps(ordnet, ensure_ascii=False, indent=1, allow_nan=False) + "\n"
    _skriv_atomisk(sti, lambda f: f.write(tekst.encode("utf-8")))
    return sti


def les_katalog(sti, valider=True):
    """Leser en katalogfil og gir listen med poster."""
    sti = Path(sti)
    with open(sti, encoding="utf-8") as f:
        poster = json.load(f)
    if not isinstance(poster, list):
        raise MellomFeil(f"{sti.name}: katalogen er ikke en liste")
    if valider:
        for post in poster:
            feil = feil_i_katalogpost(post)
            if feil:
                raise MellomFeil(f"{sti.name}: ugyldig katalogpost: " + "; ".join(feil))
    return poster


def katalog_for(navn, rot=None):
    """Navnet på katalogen som gjelder tall/<navn>.jsonl.gz, eller None når ingen gjør det.

    Det er katalog/<navn>.json når den finnes. Ellers er det katalogen med det lengste navnet
    som tallfilens navn begynner med, fulgt av understrek: tall/sb_gs_np.jsonl.gz hører til
    katalog/sb_gs.json. Slik kan en leser dele linjene på flere filer og ha én katalog.
    """
    mappe = _mappe(rot, "katalog")
    if (mappe / f"{navn}.json").exists():
        return navn
    passer = [sti.name[: -len(".json")] for sti in mappe.glob("*.json") if navn.startswith(sti.name[: -len(".json")] + "_")]
    return max(passer, key=len) if passer else None


def kontroller_katalog(rot=None):
    """Kontrollerer at hver linje i mellomlager/tall/ har grunnlaget sitt i katalogen.

    For hver fil tall/<navn>.jsonl.gz leses katalogen katalog_for(navn) peker på: katalog/<navn>.json,
    eller en katalog flere tallfiler deler (tall/sb_gs_np og tall/sb_gs_gsp mot katalog/sb_gs.json).
    Avvik som meldes: tallfil uten katalog, indikator uten katalogpost, variant, periode, utvalg
    eller råfil som ikke står i posten, katalogpost uten linjer, variant eller periode i posten
    som ingen linje har, og indikator som står i flere kataloger. Poster, varianter og perioder
    uten linjer regnes samlet over alle tallfilene som deler katalogen. Gir en liste med tekster.
    Tom liste betyr i orden.
    """
    avvik = []
    sett_ind = {}
    per_katalog = {}
    for sti in tallfiler(rot):
        navn = sti.name[: -len(".jsonl.gz")]
        katalognavn = katalog_for(navn, rot)
        if katalognavn is None:
            avvik.append(f"{sti.name}: mangler katalogen katalog/{navn}.json")
            continue
        per_katalog.setdefault(katalognavn, []).append(sti)
    for navn, stier in sorted(per_katalog.items()):
        try:
            poster = {p["ind"]: p for p in les_katalog(_mappe(rot, "katalog") / f"{navn}.json")}
        except MellomFeil as feil:
            avvik.append(str(feil))
            continue
        for ind in poster:
            if ind in sett_ind:
                avvik.append(f"indikatoren {ind} står i både katalog/{sett_ind[ind]}.json og katalog/{navn}.json")
            sett_ind.setdefault(ind, navn)
        brukt = {ind: {"variant": set(), "aar": set()} for ind in poster}
        for sti in stier:
            mangler = Counter()
            for linje in les_tall(sti, valider=False):
                post = poster.get(linje["ind"])
                if post is None:
                    mangler[f"{sti.name}: indikatoren {linje['ind']} har ingen katalogpost"] += 1
                    continue
                brukt[linje["ind"]]["variant"].add(linje["variant"])
                brukt[linje["ind"]]["aar"].add(linje["aar"])
                for felt, liste, hva in (("variant", post["varianter"], "varianten"), ("aar", post["aar"], "perioden"),
                                         ("utvalg", post["utvalg"], "utvalget"), ("fil", post["kilde"]["filer"], "råfilen")):
                    if linje[felt] not in liste:
                        mangler[f"{sti.name}: {linje['ind']} har linjer med {hva} {linje[felt]!r}, som ikke står i katalogen"] += 1
            avvik += [f"{tekst} ({antall} linjer)" for tekst, antall in sorted(mangler.items())]
        for ind, post in sorted(poster.items()):
            if not brukt[ind]["aar"]:
                avvik.append(f"katalog/{navn}.json: indikatoren {ind} har ingen linjer i tall/{', tall/'.join(s.name for s in stier)}")
                continue
            for felt, liste, hva in (("variant", post["varianter"], "varianten"), ("aar", post["aar"], "perioden")):
                for verdi in liste:
                    if verdi not in brukt[ind][felt]:
                        avvik.append(f"katalog/{navn}.json: {ind} oppgir {hva} {verdi!r}, men ingen linje har den")
    return avvik


# ---------------------------------------------------------------- rapport

def dekning(linjer):
    """Teller dekningen per (ind, variant, aar).

    Gir en ordbok fra (ind, variant, aar) til {"rad", "tall", "skjermet", "tom", "ugyldig",
    "andre"}. De fem første teller skoler (enhet med ni siffer): hvor mange som har linje, og
    hvordan linjene fordeler seg på st. «andre» teller linjene for landet, fylker og kommuner.
    """
    tabell = {}
    for linje in linjer:
        t = tabell.setdefault((linje["ind"], linje["variant"], linje["aar"]),
                              {"rad": 0, "tall": 0, "skjermet": 0, "tom": 0, "ugyldig": 0, "andre": 0})
        if er_orgnr(linje["enhet"]):
            t["rad"] += 1
            t[linje["st"]] += 1
        else:
            t["andre"] += 1
    return tabell


def _tusen(tall):
    return f"{tall:,}".replace(",", " ")


def lag_rapport(navn, linjer, avviste=(), kontroller=(), merknader=()):
    """Lager teksten til mellomlager/rapport/<navn>.md.

    linjer      linjene som er skrevet til tall/<navn>
    avviste     linjene som er skrevet til avvist/<navn>
    kontroller  liste med (kontroll, resultat, detaljer): hva som er kjørt, og hva det ga
    merknader   liste med tekster som skal stå til slutt
    Teksten har dekning per indikator, variant og periode, de avviste enhetene per grunn og
    kontrollene. Den har ingen dato, så lik inndata gir lik tekst.
    """
    ut = [f"# Mellomlager: {navn}", "", "Laget av byggeløpet. Ikke rediger for hånd.", ""]
    ut += ["## Dekning", "",
           "Tallene gjelder skoler (enhet med ni siffer). «Med rad» er skoler som har linje. "
           "«Andre linjer» er linjer for landet, fylker og kommuner.", "",
           "| Indikator | Variant | Periode | Med rad | Med tall | Skjermet | Tom | Ugyldig | Andre linjer |",
           "|---|---|---|---:|---:|---:|---:|---:|---:|"]
    antall_linjer = 0
    for (ind, variant, aar), t in sorted(dekning(linjer).items()):
        antall_linjer += t["rad"] + t["andre"]
        ut.append(f"| {ind} | {variant} | {aar} | " + " | ".join(
            _tusen(t[f]) for f in ("rad", "tall", "skjermet", "tom", "ugyldig", "andre")) + " |")
    ut += ["", f"Linjer i alt: {_tusen(antall_linjer)}.", ""]

    ut += ["## Avviste rader", ""]
    per_grunn = {}
    antall_avviste = 0
    for linje in avviste:
        antall_avviste += 1
        g = per_grunn.setdefault(linje["grunn"], {"linjer": 0, "enheter": {}})
        g["linjer"] += 1
        g["enheter"].setdefault(linje["enhet"], linje.get("navn", ""))
    if not per_grunn:
        ut += ["Ingen.", ""]
    else:
        ut += ["Rader i kilden som ikke er en gyldig enhet. De står i `avvist/` og vises ikke som skoler.", "",
               "| Grunn | Enheter | Linjer |", "|---|---:|---:|"]
        for grunn, g in sorted(per_grunn.items()):
            ut.append(f"| {grunn} | {_tusen(len(g['enheter']))} | {_tusen(g['linjer'])} |")
        ut.append("")
        for grunn, g in sorted(per_grunn.items()):
            enheter = sorted(g["enheter"].items())
            vist = ", ".join(f"{kode} ({n})" if n else kode for kode, n in enheter[:40])
            rest = f" og {len(enheter) - 40} til" if len(enheter) > 40 else ""
            ut += [f"**{grunn}:** {vist}{rest}.", ""]

    ut += ["## Kontroller", ""]
    if not kontroller:
        ut += ["Ingen kontroller er oppgitt.", ""]
    else:
        ut += ["| Kontroll | Resultat | Detaljer |", "|---|---|---|"]
        for kontroll, resultat, detaljer in kontroller:
            ut.append(f"| {kontroll} | {resultat} | {detaljer} |")
        ut.append("")
    if merknader:
        ut += ["## Merknader", ""] + [f"- {m}" for m in merknader] + [""]
    return "\n".join(ut)


def skriv_rapport(navn, tekst, rot=None):
    """Skriver mellomlager/rapport/<navn>.md og gir stien."""
    sti = _mappe(rot, "rapport") / f"{_filnavn(navn)}.md"
    if not tekst.endswith("\n"):
        tekst += "\n"
    _skriv_atomisk(sti, lambda f: f.write(tekst.encode("utf-8")))
    return sti


# ---------------------------------------------------------------- kontroll fra kommandolinjen

def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    rot = Path(argv[0]) if argv else MELLOMLAGER
    filer = tallfiler(rot)
    if not filer:
        print(f"Ingen filer i {rot / 'tall'}.")
        return 2
    avvik = []
    for sti in filer:
        try:
            antall = sum(1 for _ in les_tall(sti))
            print(f"{sti.name}: {_tusen(antall)} linjer, alle gyldige")
        except MellomFeil as feil:
            avvik.append(str(feil))
    for sti in avvistfiler(rot):
        try:
            antall = sum(1 for _ in les_avvist(sti))
            print(f"avvist/{sti.name}: {_tusen(antall)} linjer, alle gyldige")
        except MellomFeil as feil:
            avvik.append(str(feil))
    try:
        doble = kontroller_unike_nokler(rot, stopp=False)
        avvik += [f"nøkkelen {k} står i flere filer: {', '.join(f)}" for k, f in doble]
    except MellomFeil as feil:
        avvik.append(str(feil))
    avvik += kontroller_katalog(rot)
    for tekst in avvik:
        print(f"AVVIK {tekst}")
    print(f"{len(filer)} tallfiler kontrollert, {len(avvik)} avvik.")
    return 1 if avvik else 0


if __name__ == "__main__":
    sys.exit(main())
