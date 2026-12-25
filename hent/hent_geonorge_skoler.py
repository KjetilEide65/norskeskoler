#!/usr/bin/env python3
"""Henter Geonorge-datasettene «Grunnskoler» og «Videregående skoler» og lagrer svarene urørt.

Kilde:  Utdanningsdirektoratet (fra Nasjonalt skoleregister), levert gjennom Geonorge/Kartverket.
        Landsfilene ligger på nedlasting.geonorge.no som GML i zip (EPSG:4258).
Lisens: metadataene oppgir CC BY 4.0 for «Grunnskoler» og NLOD 1.0 for «Videregående skoler»
        og for WFS-tjenesten. Begge krediteres.
Lagres: raadata/geonorge/...  og føres i raadata/geonorge/manifest.jsonl

For hvert datasett:
  1. metadata fra kartkatalogen (lisens, oppdatert dato, distribusjoner)
  2. Atom-strømmen for GML, som gir lenken til landsfilen i EPSG:4258 og når den sist ble laget
  3. landsfilen (zip med én GML-fil)

Reserve: --wfs henter de samme lagene fra WFS-tjenesten «Skoler WFS» (app:Grunnskole og
app:VideregåendeSkole, EPSG:4258) i stedet for landsfilene. Brukes bare hvis nedlastingen feiler.

Koordinater: srsName er urn:ogc:def:crs:EPSG::4258, og gml:pos står som «breddegrad lengdegrad»
(nord først, så øst). Det er kontrollert mot skoler med kjent plassering, se notatene fra hentingen.

NB om feltet app:webside: landsfilene lagres urørt, og i filene hentet 25.12.2026 står det en
e-postadresse i stedet for en nettadresse i app:webside for fire objekter i hvert lag (sju ulike
skoler). Feltet må derfor aldri føres videre uten kontroll: verdier med «@» skal forkastes.

Bruk:
  python3 -I hent/hent_geonorge_skoler.py                 landsfilene (hopper over det som er hentet)
  python3 -I hent/hent_geonorge_skoler.py --wfs           reserve: WFS
  python3 -I hent/hent_geonorge_skoler.py --aksekontroll  tre små kall til Kartverkets punktoppslag:
        første tall i gml:pos sendes som nord og andre som øst, og kommunen i svaret skal være
        den samme som står på skolen i filen
"""
import argparse
import io
import json
import re
import sys
import time
import urllib.parse
import zipfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import felles  # noqa: E402

KILDE = "geonorge"
DATASETT = {
    "grunnskoler": {
        "uuid": "db4b872f-264d-434c-9574-57232f1e90d2",
        "atom": "https://nedlasting.geonorge.no/geonorge/ATOM-feeds/Grunnskoler_AtomFeedGML.xml",
        "wfs_type": "app:Grunnskole",
    },
    "videregaende": {
        "uuid": "c8acfd4f-c285-45a6-9a9b-3ab8d7d3af19",
        "atom": "https://nedlasting.geonorge.no/geonorge/ATOM-feeds/Videregaendeskoler_AtomFeedGML.xml",
        "wfs_type": "app:VideregåendeSkole",
    },
}
KATALOG = "https://kartkatalog.geonorge.no/api/getdata/"
WFS = "https://wfs.geonorge.no/skwms1/wfs.grunnskoler_vgs"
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


def hentet():
    return {p["fil"] for p in felles.manifest(KILDE)}


def hent_lagre(navn, url, merknad):
    if f"{KILDE}/{navn}.gz" in hentet() and felles.finnes(KILDE, navn):
        return felles.les(KILDE, navn), False
    data = kall(url)
    felles.lagre(KILDE, navn, data, url, merknad=merknad)
    return data, True


def landsfil_i_atom(atom_xml):
    """Finner lenken til landsfilen i EPSG:4258 og tidspunktet den ble laget."""
    tekst = atom_xml.decode("utf-8", "replace")
    for post in re.findall(r"<entry>.*?</entry>", tekst, flags=re.S):
        lenke = re.search(r'<link rel="alternate" href="([^"]+_0000_Norge_4258_[^"]+\.zip)"', post)
        if lenke:
            oppdatert = re.search(r"<updated>([^<]+)</updated>", post)
            return lenke.group(1), (oppdatert.group(1) if oppdatert else None)
    return None, None


def se_i_zip(data):
    """Leser bare innholdslisten og tar ut datauttaksdato og antall objekter; endrer ingenting."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        filer = [(i.filename, i.file_size) for i in z.infolist()]
        gml = next((n for n, _ in filer if n.lower().endswith(".gml")), None)
        if not gml:
            return filer, None, None
        innhold = z.read(gml)
    dato = re.search(rb"<app:datauttaksdato>([^<]+)<", innhold)
    antall = len(re.findall(rb"<app:organisasjonsnummer>", innhold))
    return filer, (dato.group(1).decode() if dato else None), antall


def landsfiler():
    for navn, d in DATASETT.items():
        hent_lagre(f"metadata_{navn}.json", KATALOG + d["uuid"],
                   "metadata for datasettet (lisens, oppdatert, distribusjoner)")
        atom, _ = hent_lagre(f"atom_{navn}_gml.xml", d["atom"], "Atom-strøm for GML; gir lenken til landsfilen")
        lenke, oppdatert = landsfil_i_atom(atom)
        if not lenke:
            raise SystemExit(f"Fant ikke landsfil i EPSG:4258 i Atom-strømmen for {navn}. Prøv --wfs.")
        data, ny = hent_lagre(f"{navn}_landsfil_4258_gml.zip", lenke,
                              f"landsfil GML EPSG:4258; laget {oppdatert} ifølge Atom-strømmen")
        filer, uttak, antall = se_i_zip(data)
        print(f"{navn}: {len(data)} byte{' (ny)' if ny else ' (fantes)'}, laget {oppdatert}, "
              f"datauttaksdato {uttak}, innhold {filer}, {antall} organisasjonsnummer-felt", flush=True)


def wfs():
    for navn, d in DATASETT.items():
        sporring = urllib.parse.urlencode({"service": "WFS", "version": "2.0.0", "request": "GetFeature",
                                           "typeNames": d["wfs_type"], "srsName": "urn:ogc:def:crs:EPSG::4258"})
        data, ny = hent_lagre(f"{navn}_wfs_4258.gml", f"{WFS}?{sporring}", "reserve: hele laget fra WFS, EPSG:4258")
        print(f"{navn} (WFS): {len(data)} byte{' (ny)' if ny else ' (fantes)'}, "
              f"{len(re.findall(rb'<wfs:member>', data))} objekter", flush=True)


# Skoler med kjent plassering: Utsira (øy vest i Rogaland), Breivikbotn (Hasvik i Finnmark), Oslo sentrum.
AKSEPROVER = [("grunnskoler", "975274926"), ("grunnskoler", "974601974"), ("videregaende", "874590932")]
PUNKT = "https://ws.geonorge.no/kommuneinfo/v1/punkt"


def aksekontroll():
    """Kontrollerer at gml:pos er «breddegrad lengdegrad» ved å slå opp punktet hos Kartverket."""
    alt_ok = True
    for navn, orgnr in AKSEPROVER:
        with zipfile.ZipFile(io.BytesIO(felles.les(KILDE, f"{navn}_landsfil_4258_gml.zip"))) as z:
            innhold = z.read(next(n for n in z.namelist() if n.lower().endswith(".gml"))).decode("utf-8")
        blokk = next(b for b in re.split(r"<gml:featureMember>|<wfs:member>", innhold)
                     if f"<app:organisasjonsnummer>{orgnr}</app:organisasjonsnummer>" in b.split("<app:eier>")[0])
        forste, andre = re.search(r"<gml:pos>([^<]+)</gml:pos>", blokk).group(1).split()
        skolenavn = re.search(r"<app:skolenavn>([^<]+)<", blokk).group(1)
        kommune = re.search(r"<app:kommunenummer>([^<]+)<", blokk).group(1)
        url = f"{PUNKT}?nord={forste}&ost={andre}&koordsys=4258"
        data, _ = hent_lagre(f"aksekontroll_punkt_{orgnr}.json", url,
                             f"aksekontroll: {skolenavn}, første tall som nord og andre som øst")
        svar = json.loads(data.decode("utf-8-sig"))
        ok = svar.get("kommunenummer") == kommune
        alt_ok = alt_ok and ok
        print(f"{skolenavn} ({orgnr}): gml:pos «{forste} {andre}», kommune i filen {kommune}; Kartverket svarer "
              f"{svar.get('kommunenummer')} {svar.get('kommunenavn')} – {'stemmer' if ok else 'STEMMER IKKE'}", flush=True)
    print("Akserekkefølgen er breddegrad, lengdegrad." if alt_ok else "AVVIK i aksekontrollen.", flush=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--wfs", action="store_true", help="reserve: hent fra WFS i stedet for landsfilene")
    p.add_argument("--aksekontroll", action="store_true", help="kontroller akserekkefølgen mot Kartverkets punktoppslag")
    a = p.parse_args()
    if a.aksekontroll:
        aksekontroll()
    elif a.wfs:
        wfs()
    else:
        landsfiler()
    print("Ferdig.", flush=True)


if __name__ == "__main__":
    main()
