#!/usr/bin/env python3
"""Henter kommuner og fylker fra Kartverket, og kommunehistorikk og KOSTRA-grupper fra Udirs NXR.

Kilder:
  Kartverket kommuneinfo  https://ws.geonorge.no/kommuneinfo/v1   (CC BY 4.0, krediteres «© Kartverket»)
    fylker, kommuner og fylker med sine kommuner: dagens inndeling med offisielle navn.
  Udir NXR fellestjeneste https://data-nxr-fellestjeneste.udir.no  (NLOD)
    kommunedata: alle kommuner gjennom tidene i ett svar, med fra- og til-dato, forløpere,
                 arvtakere, kommunens organisasjonsnummer og KOSTRA-gruppe
    fylkedata:   det samme for fylker
    kommunekostragruppe og fylkekostragruppe: kodelistene for KOSTRA-gruppene
    swagger:     API-beskrivelsen, der lisensen står

Lagres: raadata/kommuner/...  og føres i raadata/kommuner/manifest.jsonl

Bruk:  python3 -I hent/hent_kommuner.py
Åtte små kall. Det som alt står i manifestet, hentes ikke igjen.
"""
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import felles  # noqa: E402

KILDE = "kommuner"
KARTVERKET = "https://ws.geonorge.no/kommuneinfo/v1"
NXR = "https://data-nxr-fellestjeneste.udir.no"
KALL = [
    ("kartverket_fylker.json", f"{KARTVERKET}/fylker", "dagens fylker"),
    ("kartverket_kommuner.json", f"{KARTVERKET}/kommuner", "dagens kommuner"),
    ("kartverket_fylkerkommuner.json", f"{KARTVERKET}/fylkerkommuner", "dagens fylker med sine kommuner"),
    ("nxr_swagger.json", f"{NXR}/swagger/v1/swagger.json", "API-beskrivelse med lisens (NLOD)"),
    ("nxr_kommunedata.json", f"{NXR}/api/v1/kommunedata", "alle kommuner med historikk, forløpere og KOSTRA-gruppe"),
    ("nxr_fylkedata.json", f"{NXR}/api/v1/fylkedata", "alle fylker med historikk og forløpere"),
    ("nxr_kommunekostragruppe.json", f"{NXR}/api/v1/kommunekostragruppe", "kodeliste KOSTRA-grupper for kommuner"),
    ("nxr_fylkekostragruppe.json", f"{NXR}/api/v1/fylkekostragruppe", "kodeliste KOSTRA-grupper for fylker"),
]
FEILLOGG = felles.RAA / KILDE / "feilforsok.jsonl"


def naa():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def kall(url, forsok=5):
    """Ett nettkall gjennom felles.hent(). Hvert mislykket forsøk føres i feilforsok.jsonl."""
    for nr in range(1, forsok + 1):
        try:
            _, data = felles.hent(url, forsok=1)
            return data
        except felles.Hentefeil as e:
            FEILLOGG.parent.mkdir(parents=True, exist_ok=True)
            with open(FEILLOGG, "a", encoding="utf-8") as f:
                f.write(json.dumps({"tid": naa(), "url": url, "forsok": nr, "feil": str(e)[:400]},
                                   ensure_ascii=False) + "\n")
            print(f"  feil, forsøk {nr}: {str(e)[:200]}", flush=True)
            if str(e).startswith("HTTP 4") or nr == forsok:
                raise
            time.sleep(min(90, 10 * nr))


def main():
    hentet = {p["fil"] for p in felles.manifest(KILDE)}
    for navn, url, merknad in KALL:
        if f"{KILDE}/{navn}.gz" in hentet and felles.finnes(KILDE, navn):
            data, ny = felles.les(KILDE, navn), False
        else:
            data, ny = kall(url), True
            felles.lagre(KILDE, navn, data, url, merknad=merknad)
        try:
            innhold = json.loads(data.decode("utf-8-sig"))
            antall = len(innhold) if isinstance(innhold, list) else len(innhold.get("paths", innhold))
        except ValueError:
            antall = "?"
        print(f"{navn}: {len(data)} byte, {antall} poster{' (ny)' if ny else ' (fantes)'}", flush=True)
    print("Ferdig.", flush=True)


if __name__ == "__main__":
    main()
