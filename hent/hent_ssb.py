#!/usr/bin/env python3
"""Henter gjennomføring i videregående opplæring fra Statistisk sentralbyrå (SSB).

Kilde: SSBs statistikkbank, tabell 14867 «Gjennomføring i videregående opplæring, etter fullføringsgrad,
todelt utdanningsprogram og kjønn (F)», gjennom det åpne, dokumenterte API-et PxWebApi v2:
  https://www.ssb.no/api/pxwebapi
Lisens: CC BY 4.0 (https://www.ssb.no/diverse/lisens). Kreditering: «Kilde: Statistisk sentralbyrå».
Tabellen er den SSB selv oppgir som kilde for hovedtallene på statistikksiden.

Hele tabellen er liten (17 388 celler, grensen per kall er 800 000) og hentes i ett kall.
Sidene fra ssb.no lagres fordi forklaringene, forbeholdene og kontrolltallene kommer derfra.

Lagres: raadata/ssb/<navn>.gz  og føres i raadata/ssb/manifest.jsonl

Bruk:  python3 -I hent/hent_ssb.py         henter det som mangler (seks små kall første gang)
       python3 -I hent/hent_ssb.py --ny    henter alt på nytt, f.eks. når SSB har publisert et nytt kull
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import felles  # noqa: E402

KILDE = "ssb"
TABELL = "14867"
API = "https://data.ssb.no/api/pxwebapi/v2"
SIDE = "https://www.ssb.no/utdanning/videregaende-utdanning/statistikk/gjennomforing-i-videregaende-opplaering"
DIMENSJONER = ("Region", "FullforingVGO", "UtdProgram", "Kjonn", "ContentsCode", "Tid")
KALL = [
    (f"{TABELL}_metadata.json", f"{API}/tables/{TABELL}/metadata?lang=no", "tabellens variabler, koder og fotnoter"),
    (f"{TABELL}_data.json", f"{API}/tables/{TABELL}/data?lang=no&outputFormat=json-stat2"
     + "".join(f"&valueCodes[{d}]=*" for d in DIMENSJONER), "hele tabellen (JSON-stat 2)"),
    ("api_config.json", f"{API}/config", "API-ets egne opplysninger, med lisens og kildetekst"),
    ("lisens.html", "https://www.ssb.no/diverse/lisens", "vilkårene: CC BY 4.0"),
    ("statistikkside.html", SIDE, "statistikksiden: hovedtall til kontroll, og «Om statistikken»"),
    ("artikkel_ny_tidsserie.html", f"{SIDE}/artikler/utvikling-i-gjennomforing-i-videregaende-opplaering",
     "SSBs artikkel om den nye tidsserien, med landstall for alle kullene til kontroll"),
]


def main(argv):
    if set(argv) - {"--ny"}:
        raise SystemExit(__doc__)
    hentet = {p["fil"] for p in felles.manifest(KILDE)}
    for navn, url, merknad in KALL:
        if "--ny" not in argv and f"{KILDE}/{navn}.gz" in hentet and felles.finnes(KILDE, navn):
            data, ny = felles.les(KILDE, navn), False
        else:
            _, data = felles.hent(url)
            ny = True
            felles.lagre(KILDE, navn, data, url, merknad=merknad)
        ekstra = ""
        if navn.startswith(TABELL):
            innhold = json.loads(data)
            ekstra = f", oppdatert av SSB {innhold['updated']}, siste kull {list(innhold['dimension']['Tid']['category']['index'])[-1]}"
        print(f"{navn}: {len(data)} byte{ekstra}{' (ny)' if ny else ' (fantes)'}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
