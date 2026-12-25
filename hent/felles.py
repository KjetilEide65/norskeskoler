"""Felles hjelpere for henteskriptene: skånsom HTTP, urørt lagring og manifest.

Alle henteskript skal bruke hent() og lagre() herfra. Da gjelder de samme reglene overalt:
- ett kall om gangen per vert, med fast pause mellom kallene (også når flere skript kjører samtidig),
- nøytralt klientnavn og ingen personopplysninger i forespørslene,
- svaret lagres urørt (gzip) under raadata/, og hvert kall føres i raadata/<kilde>/manifest.jsonl.
"""
import fcntl
import gzip
import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROT = Path(__file__).resolve().parent.parent
RAA = ROT / "raadata"
KLIENT = "skoledata-henting/0.1"

# Sekunder mellom kall til samme vert. Statistikkbankens tjeneste bak nettsiden får lengst pause.
PAUSE = {
    "statistikkportalen.udir.no": 4.0,
    "api.statistikkbanken.udir.no": 1.0,
    "data-nsr.udir.no": 1.0,
}
STANDARDPAUSE = 1.5


class Hentefeil(Exception):
    pass


def _laas(vert):
    """Tar en fillås for verten og venter til pausen siden forrige kall er over."""
    mappe = RAA / ".laas"
    mappe.mkdir(parents=True, exist_ok=True)
    f = open(mappe / (vert.replace(":", "_") + ".tid"), "a+")
    fcntl.flock(f, fcntl.LOCK_EX)
    f.seek(0)
    tekst = f.read().strip()
    sist = float(tekst) if tekst else 0.0
    vent = PAUSE.get(vert, STANDARDPAUSE) - (time.time() - sist)
    if vent > 0:
        time.sleep(vent)
    return f


def _slipp(f):
    f.seek(0)
    f.truncate()
    f.write(str(time.time()))
    f.flush()
    fcntl.flock(f, fcntl.LOCK_UN)
    f.close()


def hent(url, kropp=None, innholdstype="text/plain", forsok=4, tidsgrense=180):
    """Henter én adresse. kropp=None gir GET, ellers POST med kroppen som tekst.

    Returnerer (statuskode, bytes). Prøver på nytt ved nettfeil og 5xx, med økende pause.
    4xx prøves ikke på nytt: da er forespørselen feil, og skriptet skal stoppe og rettes.
    """
    vert = urllib.parse.urlsplit(url).netloc
    data = kropp.encode("utf-8") if isinstance(kropp, str) else kropp
    siste = None
    for nr in range(forsok):
        laas = _laas(vert)
        try:
            hoder = {"User-Agent": KLIENT, "Accept": "*/*"}
            if data is not None:
                hoder["Content-Type"] = innholdstype
            foresporsel = urllib.request.Request(url, data=data, headers=hoder)
            with urllib.request.urlopen(foresporsel, timeout=tidsgrense) as svar:
                return svar.status, svar.read()
        except urllib.error.HTTPError as e:
            if 400 <= e.code < 500:
                raise Hentefeil(f"HTTP {e.code} fra {vert}: {e.read()[:300]!r}") from e
            siste = e
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
            siste = e
        finally:
            _slipp(laas)
        time.sleep(5 * (nr + 1))
    raise Hentefeil(f"Ga opp etter {forsok} forsøk mot {vert}: {siste}")


def lagre(kilde, navn, innhold, url, kropp=None, merknad=""):
    """Lagrer svaret urørt som raadata/<kilde>/<navn>.gz og fører kallet i manifestet."""
    mappe = RAA / kilde
    fil = mappe / (navn + ".gz")
    fil.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(fil, "wb", compresslevel=6) as f:
        f.write(innhold)
    post = {
        "fil": str(fil.relative_to(RAA)),
        "url": url,
        "metode": "GET" if kropp is None else "POST",
        "kropp": kropp,
        "hentet": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "byte": len(innhold),
        "sha256": hashlib.sha256(innhold).hexdigest(),
        "merknad": merknad,
    }
    with open(mappe / "manifest.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(post, ensure_ascii=False) + "\n")
    return fil


def les(kilde, navn):
    """Leser et lagret svar tilbake som bytes."""
    with gzip.open(RAA / kilde / (navn + ".gz"), "rb") as f:
        return f.read()


def finnes(kilde, navn):
    return (RAA / kilde / (navn + ".gz")).exists()


def manifest(kilde):
    sti = RAA / kilde / "manifest.jsonl"
    if not sti.exists():
        return []
    return [json.loads(l) for l in sti.read_text(encoding="utf-8").splitlines() if l.strip()]
