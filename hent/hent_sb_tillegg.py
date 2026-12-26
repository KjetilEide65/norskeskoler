#!/usr/bin/env python3
"""Henter tilleggstallene fra Udirs statistikkbank: ett samlet uttrekk av fem talltyper eieren har sagt ja til.

Hva som hentes står i oppsett/sb_tillegg.json: én post per lagret fil, i den rekkefølgen postene står.
Skriptet bygger på hent/felles.py (pause per vert, nøytralt klientnavn) og leser filene med de samme
funksjonene som hent/hent_sb_videregaende.py.

Regler skriptet holder:
- Ett kall om gangen, med minst 6 sekunders pause mellom kallene. Aldri parallelt.
- Hvert forsøk føres i raadata/statistikkbank2/kall.jsonl og telles mot budsjettet i oppsettet.
- HTTP 4xx (også 403 og 429), innloggingsside, CAPTCHA eller annet som ikke er en datafil: skriptet
  stopper, og lager filen STOPP i samme mappe. Så lenge den ligger der, gjøres ingen nye kall.
- Tidsavbrudd eller nettfeil: ett nytt forsøk etter ett minutt, deretter stopp.
- Det som alt er lagret, hentes ikke på nytt.
- Hver fil kontrolleres med en gang. Avvik stopper hentingen, siden tjenesten svarer 200 med blandede
  tall når et filter brukes feil.

Bruk (fra repo-roten):
  python3 -I hent/hent_sb_tillegg.py --plan                       viser planen; ingen nettkall
  python3 -I hent/hent_sb_tillegg.py --kontroller                 kontrollerer lagrede filer; ingen nettkall
  python3 -I hent/hent_sb_tillegg.py --hent --fase meta|prove|hoved [--maks N] [--bare navn,navn]
"""
import argparse
import gzip
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import felles  # noqa: E402
from hent_sb_videregaende import Avvik, les_csv, rens, tall  # noqa: E402

OPPSETT = felles.ROT / "oppsett" / "sb_tillegg.json"
VERT = "statistikkportalen.udir.no"
felles.PAUSE[VERT] = 6.0  # sekunder; lengre enn i forrige uttrekk

# Fylkesnumrene som gjelder fra 2024. Alle skal være med i hver landsfil.
FYLKER = {"03", "11", "15", "18", "31", "32", "33", "34", "39", "40", "42", "46", "50", "55", "56"}


def naa():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def mappe(oppsett):
    return felles.RAA / oppsett["kilde"]


def foer(oppsett, fil, post):
    """Legger én linje til i kall.jsonl eller manifest.jsonl."""
    m = mappe(oppsett)
    m.mkdir(parents=True, exist_ok=True)
    with open(m / fil, "a", encoding="utf-8") as f:
        f.write(json.dumps(post, ensure_ascii=False) + "\n")


def antall_sendt(oppsett):
    sti = mappe(oppsett) / "kall.jsonl"
    if not sti.exists():
        return 0
    return sum(1 for l in sti.read_text(encoding="utf-8").splitlines() if l.strip() and json.loads(l)["fase"] == "sendt")


def adresse(oppsett, post):
    url = oppsett["base"] + post["endepunkt"]
    if post["type"] == "csv":
        url += f"?radSti={post['radSti']}&rapportNavn={post['rapportNavn']}&filter={post['filter']}"
    return url


def stopp(oppsett, grunn):
    (mappe(oppsett) / "STOPP").write_text(f"{naa()} {grunn}\n", encoding="utf-8")
    sys.exit(f"STOPP: {grunn}")


def hent_post(oppsett, post):
    """Ett kall, med ett nytt forsøk etter ett minutt ved tidsavbrudd eller nettfeil. Lagrer svaret urørt."""
    url = adresse(oppsett, post)
    for forsok in (1, 2):
        nr = antall_sendt(oppsett) + 1
        if nr > oppsett["budsjett_kall"]:
            sys.exit(f"STOPP: budsjettet på {oppsett['budsjett_kall']} kall er brukt opp før {post['navn']}")
        foer(oppsett, "kall.jsonl", {"fase": "sendt", "nr": nr, "navn": post["navn"], "forsok": forsok, "url": url, "tid": naa()})
        t0 = time.time()
        try:
            status, raa = felles.hent(url, forsok=1)
            foer(oppsett, "kall.jsonl", {"fase": "svar", "nr": nr, "navn": post["navn"], "status": status, "byte": len(raa), "sek": round(time.time() - t0, 1), "tid": naa()})
            break
        except felles.Hentefeil as e:
            foer(oppsett, "kall.jsonl", {"fase": "feil", "nr": nr, "navn": post["navn"], "feil": str(e)[:400], "sek": round(time.time() - t0, 1), "tid": naa()})
            if str(e).startswith("HTTP 4") or forsok == 2:
                stopp(oppsett, f"{post['navn']}: {e}")
            print(f"kall {nr} {post['navn']}: {e}; ett nytt forsøk om ett minutt", flush=True)
            time.sleep(60)
    try:
        if post["type"] == "json":
            json.loads(raa)
        else:
            (les_uten_enhet if post.get("uten_enhet") else les_csv)(raa)
        lesbar = True
    except (Avvik, ValueError) as e:
        lesbar, feil = False, e
    navn = post["navn"] if lesbar else "avvist/" + post["navn"].replace("/", "_")
    fil = mappe(oppsett) / (navn + ".gz")
    fil.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(fil, "wb", compresslevel=6) as f:
        f.write(raa)
    foer(oppsett, "manifest.jsonl", {
        "fil": str(fil.relative_to(felles.RAA)), "navn": post["navn"], "talltype": post["talltype"], "fase": post["fase"],
        "rapport": post.get("rapport"), "endepunkt": post["endepunkt"],
        "parametre": {k: post[k] for k in ("radSti", "filter") if k in post},
        "url": url, "metode": "GET", "hentet": naa(), "byte": len(raa), "sha256": hashlib.sha256(raa).hexdigest(),
        "kall_nr": nr, "lesbar": lesbar})
    if not lesbar:
        stopp(oppsett, f"{post['navn']}: svaret er ikke en lesbar datafil ({feil}); start: {raa[:80]!r}")
    print(f"kall {nr} {post['navn']}: 200, {len(raa)} byte", flush=True)


# ---------------------------------------------------------------------------------------------
# Kontroll

def les_uten_enhet(raa):
    """Leser en fil der radene ikke er skoler (programområder for hele landet). Returnerer (hode, rader)."""
    linjer = raa.decode("utf-16-le").replace("\r\n", "\n").split("\n")
    if linjer[0] != "sep=\t":
        raise Avvik(f"første linje er ikke «sep=»: {linjer[0][:60]!r}")
    hode = linjer[1].split("\t")
    rader = [l.split("\t") for l in linjer[2:] if l.strip()]
    if any(len(r) != len(hode) for r in rader):
        raise Avvik("rader har annet feltantall enn hodet")
    return hode, rader


def kontroller(oppsett, post, raa):
    """Kontrollerer ett svar. Returnerer (oppsummering, liste med avvik)."""
    if post.get("uten_enhet"):
        hode, rader = les_uten_enhet(raa)
        return {"byte": len(raa), "rader": len(rader), "hode": hode}, []
    if post["type"] == "json":
        d = json.loads(raa)
        return {"byte": len(raa), "noder": {k: len(v) for k, v in d.items()} if all(isinstance(v, list) for v in d.values()) else d}, []
    avvik = []
    if not raa.endswith("\n".encode("utf-16-le")):
        avvik.append("filen slutter ikke med linjeskift; kan være avkuttet")
    hode, rader = les_csv(raa)
    ie, io = hode.index("EnhetNivaa"), hode.index("Organisasjonsnummer")
    skolenivaa = post.get("skolenivaa", "4")
    data = [(j, h) for j, h in enumerate(hode) if "." in h and not h.endswith(".Brudd")]
    per_nivaa = {}
    for r in rader:
        per_nivaa[r[ie]] = per_nivaa.get(r[ie], 0) + 1
    land = [r for r in rader if r[io].strip() == "I" and r[ie] == "1"]
    fylker = {r[io].strip() for r in rader if r[ie] == "2"}
    skoler = [r for r in rader if r[ie] == skolenivaa]
    fylke_med_skoler = {r[hode.index("Fylkekode")].strip() for r in skoler}
    if len(set(hode)) != len(hode):
        avvik.append("samme kolonnenavn står flere ganger")
    kol = {}
    for j, h in data:
        t = s = tom = 0
        for r in skoler:
            v = rens(r[j])
            if v == "":
                tom += 1
            elif v == "*":
                s += 1
            else:
                try:
                    tall(v)
                    t += 1
                except ValueError:
                    avvik.append(f"ukjent tallformat {v!r} i {h}")
        kol[h] = {"tall": t, "skjermet": s, "tom": tom, "land": rens(land[0][j]) if land else None}
    opps = {"byte": len(raa), "rader": len(rader), "rader_per_nivaa": per_nivaa,
            "unike_skoler": len({r[io].strip() for r in skoler}), "fylker": sorted(fylker), "kolonner": kol}
    if post["fase"] == "hoved":
        if len(land) != 1:
            avvik.append(f"ventet én landsrad, fant {len(land)}")
        if post.get("alle_fylker", True):
            for hva, sett in (("fylkesrader", fylker), ("skolerader", fylke_med_skoler)):
                if FYLKER - sett:
                    avvik.append(f"{hva} mangler for fylkene {sorted(FYLKER - sett)}")
        if len(skoler) < post.get("minst_skoler", 1):
            avvik.append(f"bare {len(skoler)} skolerader; ventet minst {post['minst_skoler']}")
    mangler = [m for m in post.get("ventede_kolonner", []) if not any(m in h for _, h in data)]
    if mangler:
        avvik.append(f"ventede kolonner mangler: {mangler}")
    for h, fasit in post.get("landsrad", {}).items():
        har = kol.get(h, {}).get("land")
        if har is None or (tall(har) or 0) != fasit:
            avvik.append(f"landsrad {h}: fikk {har!r}, ventet {fasit}")
    if post.get("sum_skoler_lik_land") and land:
        for j, h in data:
            # Sum av ett tall per skole. Gjelder bare ettårsfiler, der en skole står på én rad.
            s = sum(tall(r[j]) or 0 for r in skoler)
            kol[h]["sum_skoler"] = s
            if not kol[h]["skjermet"] and s != (tall(land[0][j]) or 0):
                avvik.append(f"{h}: summen av skolene er {s:g}, landsraden {kol[h]['land']!r}")
    return opps, avvik


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--kontroller", action="store_true")
    ap.add_argument("--hent", action="store_true")
    ap.add_argument("--fase", choices=["meta", "prove", "hoved"])
    ap.add_argument("--maks", type=int, default=None)
    ap.add_argument("--bare", default="")
    a = ap.parse_args()
    if a.hent and not a.fase:
        ap.error("--hent krever --fase")
    oppsett = json.loads(OPPSETT.read_text(encoding="utf-8"))
    bare = {n for n in a.bare.split(",") if n}
    poster = [p for p in oppsett["filer"] if (not a.fase or p["fase"] == a.fase) and (not bare or p["navn"] in bare)]
    ksti = mappe(oppsett) / "kontroll.json"
    k = json.loads(ksti.read_text(encoding="utf-8")) if ksti.exists() else {}
    if not a.hent and not a.kontroller:
        print(f"Budsjett {oppsett['budsjett_kall']}, sendt {antall_sendt(oppsett)}")
        for p in poster:
            print(f"  {p['fase']:6s} {p['navn']:42s} {'lagret' if felles.finnes(oppsett['kilde'], p['navn']) else 'mangler':8s} {k.get(p['navn'], {}).get('status', '-'):6s} {p['hva'][:80]}")
        return
    if a.hent and (mappe(oppsett) / "STOPP").exists():
        sys.exit("STOPP-filen ligger i mappen: " + (mappe(oppsett) / "STOPP").read_text(encoding="utf-8"))
    nye = 0
    for p in poster:
        if not felles.finnes(oppsett["kilde"], p["navn"]):
            if not a.hent:
                continue
            if a.maks is not None and nye >= a.maks:
                break
            hent_post(oppsett, p)
            nye += 1
        try:
            opps, avvik = kontroller(oppsett, p, felles.les(oppsett["kilde"], p["navn"]))
        except Avvik as e:
            opps, avvik = {}, [str(e)]
        kjent = set(p.get("kjente_avvik", []))
        nye_avvik = [x for x in avvik if x not in kjent]
        k[p["navn"]] = dict(opps, status="avvik" if nye_avvik else "ok", avvik=avvik, kontrollert=naa())
        ksti.write_text(json.dumps(k, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"  kontroll {p['navn']}: {k[p['navn']]['status']}; rader {opps.get('rader')}, skoler {opps.get('unike_skoler')}, fylker {len(opps.get('fylker', []))}", flush=True)
        for x in avvik:
            print("    AVVIK:", x, flush=True)
        if nye_avvik and a.hent:
            sys.exit("Stopper: avvik må ses på før noe mer hentes.")
    print(f"ferdig: {nye} nye kall, {antall_sendt(oppsett)} av {oppsett['budsjett_kall']} brukt", flush=True)


if __name__ == "__main__":
    main()
