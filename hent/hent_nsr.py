#!/usr/bin/env python3
"""Henter Nasjonalt skoleregister (NSR) fra Udirs åpne API v4 og lagrer svarene urørt.

Kilde:  https://data-nsr.udir.no/v4  (NLOD, se https://data-nsr.udir.no/swagger/v4/swagger.json)
Lagres: raadata/nsr/...  og føres i raadata/nsr/manifest.jsonl

Tre trinn:
  1. Kodelister (skolekategorier, målformer, organisasjonsformer, utgåttyper, relasjonstyper,
     næringskoder) og API-beskrivelsen (swagger, der lisensen står).
  2. Alle enheter, sidevis med antallperside=2000, og listene per skolekategori
     (1 grunnskole, 2 videregående, 12 spesialskole, 14 norsk skole i utlandet, 32 grunnopplæring).
     Listene gir en kort post per enhet: orgnr, navn, fylke, kommune, flagg og kategorier.
  3. Enkeltoppslag /v4/enhet/{orgnr} for alle aktive enheter med kategori 1, 2 eller 32.
     Bare enkeltoppslaget gir adresse, koordinat, målform, nettadresse, trinn, elevtall og eier.

Bare åpne endepunkter brukes. /v4/innlogget/... (kontaktopplysninger) brukes ikke.
Det åpne svaret har ikke felt for e-post eller telefon. Skulle et svar likevel inneholde slike
felt, eller en e-postadresse i et annet felt (det forekommer i Internettadresse), lagres ikke
svaret urørt. Da lagres en renset kopi under raadata/nsr/enhet_renset/, der de aktuelle verdiene
er satt til null, og manifestet sier at kopien er renset. Organisasjonsnummer og feltnavn (ikke
verdien) føres i raadata/nsr/ikke_lagret.jsonl.

Bruk:
  python3 -I hent/hent_nsr.py                 alt som mangler
  python3 -I hent/hent_nsr.py --bare-lister   trinn 1 og 2
  python3 -I hent/hent_nsr.py --maks 20       høyst 20 nye enkeltoppslag (til prøving)

Skriptet kan avbrytes og startes på nytt; det som står i manifestet, hentes ikke igjen.
"""
import argparse
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import felles  # noqa: E402

KILDE = "nsr"
BASE = "https://data-nsr.udir.no"
KODELISTER = ["skolekategorier", "maalformer", "organisasjonsformer", "utgaattyper", "relasjonstyper", "naeringskoder"]
KATEGORILISTER = ["1", "2", "12", "14", "32"]
OPPSLAG_KATEGORIER = {"1", "2", "32"}
PER_SIDE = 2000
# Feltnavn som ville tydet på kontakt- eller personopplysninger. Ingen av dem finnes i det åpne svaret.
SPERRET_FELT = re.compile(r"epost|e-post|email|telefon|mobil|kontaktperson|leder|rektor|foedsel|fodsel", re.I)
EPOST = re.compile(r"[^\s@/]+@[^\s@/]+\.[a-z]{2,}", re.I)

FEILLOGG = felles.RAA / KILDE / "feilforsok.jsonl"
IKKE_LAGRET = felles.RAA / KILDE / "ikke_lagret.jsonl"


def naa():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def foer(sti, post):
    sti.parent.mkdir(parents=True, exist_ok=True)
    with open(sti, "a", encoding="utf-8") as f:
        f.write(json.dumps(post, ensure_ascii=False) + "\n")


class IkkeFunnet(Exception):
    pass


def kall(url, forsok=6):
    """Ett nettkall gjennom felles.hent(). Hvert mislykket forsøk føres i feilforsok.jsonl."""
    for nr in range(1, forsok + 1):
        try:
            _, data = felles.hent(url, forsok=1)
            return data
        except felles.Hentefeil as e:
            foer(FEILLOGG, {"tid": naa(), "url": url, "forsok": nr, "feil": str(e)[:400]})
            print(f"  feil, forsøk {nr}: {str(e)[:200]}", flush=True)
            if str(e).startswith("HTTP 404"):
                raise IkkeFunnet(url) from e
            if str(e).startswith("HTTP 4") or nr == forsok:
                raise
            time.sleep(min(90, 10 * nr))


class Lager:
    def __init__(self):
        self.filer = {p["fil"] for p in felles.manifest(KILDE)}

    def har(self, navn):
        return (f"{KILDE}/{navn}.gz" in self.filer) and felles.finnes(KILDE, navn)

    def lagre(self, navn, data, url, merknad=""):
        felles.lagre(KILDE, navn, data, url, merknad=merknad)
        self.filer.add(f"{KILDE}/{navn}.gz")

    def json(self, navn, url, merknad=""):
        if not self.har(navn):
            self.lagre(navn, kall(url), url, merknad)
        return json.loads(felles.les(KILDE, navn).decode("utf-8-sig"))


def personvernsjekk(obj, sti=""):
    """Returnerer liste over feltstier som ser ut som kontakt- eller personopplysninger."""
    funn = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            ny = f"{sti}/{k}"
            if SPERRET_FELT.search(k):
                funn.append(ny + " (feltnavn)")
            funn += personvernsjekk(v, ny)
    elif isinstance(obj, list):
        for v in obj:
            funn += personvernsjekk(v, sti + "[]")
    elif isinstance(obj, str) and EPOST.search(obj):
        funn.append(sti + " (e-postadresse i verdien)")
    return funn


def rens(obj):
    """Kopi der sperrede felt og tekstverdier med e-postadresse er satt til None."""
    if isinstance(obj, dict):
        return {k: (None if SPERRET_FELT.search(k) else rens(v)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [rens(v) for v in obj]
    if isinstance(obj, str) and EPOST.search(obj):
        return None
    return obj


def hent_lister(lager):
    lager.json("swagger_v4.json", f"{BASE}/swagger/v4/swagger.json", "API-beskrivelse med lisens (NLOD)")
    for navn in KODELISTER:
        lager.json(f"kodeliste_{navn}.json", f"{BASE}/v4/{navn}", f"kodeliste {navn}")

    enheter, side, sider, totalt = [], 1, None, None
    while sider is None or side <= sider:
        d = lager.json(f"enheter_side{side:02d}.json", f"{BASE}/v4/enheter?sidenummer={side}&antallperside={PER_SIDE}",
                       f"alle enheter, side {side}, {PER_SIDE} per side")
        sider, totalt = d["AntallSider"], d["TotaltAntallEnheter"]
        enheter += d["EnhetListe"]
        print(f"enheter side {side} av {sider}: {len(d['EnhetListe'])} enheter", flush=True)
        side += 1
    orgnr = {e["Organisasjonsnummer"] for e in enheter}
    print(f"alle enheter: {len(enheter)} poster, {len(orgnr)} unike orgnr, registeret oppgir {totalt}", flush=True)
    if len(enheter) != totalt:
        print("ADVARSEL: antall poster er ulikt TotaltAntallEnheter (registeret kan ha endret seg under hentingen).",
              flush=True)

    for kat in KATEGORILISTER:
        d = lager.json(f"skolekategori_{kat}.json", f"{BASE}/v4/enheter/skolekategori/{kat}",
                       f"alle enheter med skolekategori {kat}, også nedlagte")
        liste = d["EnhetListe"] if isinstance(d, dict) else d
        print(f"skolekategori {kat}: {len(liste)} enheter, {sum(1 for e in liste if e.get('ErAktiv'))} aktive", flush=True)
    return enheter


def velg_oppslag(enheter):
    valgt = set()
    for e in enheter:
        kat = {str(k["Id"]) for k in e.get("Skolekategorier") or []}
        if e.get("ErAktiv") and kat & OPPSLAG_KATEGORIER:
            valgt.add(e["Organisasjonsnummer"])
    return sorted(valgt)


def hent_enheter(lager, orgnr_liste, maks=None):
    nye = hoppet = mangler = sperret = 0
    for nr, orgnr in enumerate(orgnr_liste, 1):
        navn = f"enhet/{orgnr}.json"
        if lager.har(navn) or lager.har(f"enhet_renset/{orgnr}.json"):
            hoppet += 1
            continue
        if maks is not None and nye + mangler + sperret >= maks:
            break
        url = f"{BASE}/v4/enhet/{orgnr}"
        try:
            data = kall(url)
        except IkkeFunnet:
            mangler += 1
            foer(IKKE_LAGRET, {"tid": naa(), "orgnr": orgnr, "grunn": "HTTP 404 ved enkeltoppslag"})
            continue
        try:
            innhold = json.loads(data.decode("utf-8-sig"))
        except ValueError:
            foer(IKKE_LAGRET, {"tid": naa(), "orgnr": orgnr, "grunn": "svaret er ikke JSON"})
            mangler += 1
            continue
        funn = personvernsjekk(innhold)
        if funn:
            # Svaret lagres ikke urørt. En renset kopi lagres, tydelig merket.
            sperret += 1
            foer(IKKE_LAGRET, {"tid": naa(), "orgnr": orgnr, "grunn": "mulig kontakt-/personopplysning; renset kopi lagret",
                               "felt": funn})
            renset = json.dumps(rens(innhold), ensure_ascii=False).encode("utf-8")
            lager.lagre(f"enhet_renset/{orgnr}.json", renset, url,
                        merknad="RENSET KOPI, ikke urørt svar: satt til null: " + "; ".join(funn))
            print(f"  {orgnr}: lagret renset kopi ({'; '.join(funn)})", flush=True)
            continue
        lager.lagre(navn, data, url, merknad="enkeltoppslag")
        nye += 1
        if nye % 100 == 0:
            print(f"  {nr} av {len(orgnr_liste)} behandlet, {nye} nye i denne kjøringen", flush=True)
    print(f"enkeltoppslag: {nye} nye, {hoppet} fantes fra før, {mangler} ikke funnet (404) eller uleselig, "
          f"{sperret} lagret som renset kopi av personvernhensyn", flush=True)
    return nye + hoppet + mangler + sperret == len(orgnr_liste)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--bare-lister", action="store_true")
    p.add_argument("--maks", type=int, default=None)
    a = p.parse_args()
    lager = Lager()
    enheter = hent_lister(lager)
    valgt = velg_oppslag(enheter)
    print(f"aktive enheter med kategori 1, 2 eller 32: {len(valgt)} enkeltoppslag", flush=True)
    if a.bare_lister:
        return
    alle = hent_enheter(lager, valgt, a.maks)
    print("Ferdig." if alle else "Ikke ferdig: flere enkeltoppslag gjenstår.", flush=True)


if __name__ == "__main__":
    main()
