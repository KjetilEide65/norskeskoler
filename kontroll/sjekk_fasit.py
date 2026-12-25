"""Kontrollerer mellomlageret mot fasiten og melder hvert avvik.

Leser kontroll/fasit/*.json, mellomlager/tall/*.jsonl.gz og mellomlager/avvist/*.jsonl.gz.
Går ut med 0 når alt stemmer, 1 ved avvik og 2 når det ikke er noe å kontrollere.

    python3 -I kontroll/sjekk_fasit.py
    python3 -I kontroll/sjekk_fasit.py --fasit <mappe> --mellomlager <mappe> --vis

En fasitfil er en JSON-liste. Hver post er enten et kontrolltall eller en regel.

Kontrolltall: én linje i mellomlageret skal ha akkurat disse verdiene.
    {"enhet": "I", "ind": "gsp", "variant": "10", "aar": "2025-26", "utvalg": "alle",
     "v": 42.4, "n": 62633, "kilde_for_fasit": "Kontrollørens målerapport, avsnitt 13"}
  Feltene v, n, st, nst, lav, hoy og sd sammenlignes når de står i posten. null betyr at
  linjen skal ha null. Et felt som ikke står i posten, kontrolleres ikke. Minst ett av dem må
  stå der. utvalg er «alle» når det ikke står. kilde_for_fasit er påkrevd og sier hvor
  fasittallet kommer fra. Det skal være en annen kilde enn leseren som skrev linjen.

Regel «sum_skoler_lik_land»: summen av skolenes tall, pluss de avviste radene som inngår i
landstallet, skal være lik landstallet.
    {"type": "sum_skoler_lik_land", "ind": "elever", "variant": "alle", "aar": "*", "felt": "v",
     "kilde_for_fasit": "Kontrollørens målerapport, avsnitt 6"}
  felt            «v» eller «n»: hvilket felt som summeres
  variant, aar    en verdi, en liste, eller «*» for alle som landet har linje for
  utvalg          utvalget på landslinjen, «alle» når det ikke står. Skolelinjer har alltid «alle».
  avvist_grunner  hvilke grunner i avvist/ som regnes med, ["sentralt"] når det ikke står
  skjermet        «feil» (standard): en skjermet skole er et avvik, for da kan ikke summen
                  kontrolleres. «nedre_grense»: summen skal da være mindre enn eller lik landstallet.
  toleranse       tillatt forskjell, 0 når det ikke står
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bygg import mellom  # noqa: E402

ROT = Path(__file__).resolve().parent.parent
FASITMAPPE = ROT / "kontroll" / "fasit"
SAMMENLIGNES = ("v", "n", "st", "nst", "lav", "hoy", "sd")
VERDIFELT = {"enhet", "ind", "variant", "aar", "utvalg", "toleranse", "kilde_for_fasit"} | set(SAMMENLIGNES)
REGELFELT = {"type", "ind", "variant", "aar", "utvalg", "felt", "avvist_grunner", "skjermet",
             "toleranse", "kilde_for_fasit"}


def _tall(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _tusen(x):
    """Tall med mellomrom som tusenskille og desimalkomma, slik kilden skriver dem."""
    return f"{x:,}".replace(",", " ").replace(".", ",")


def les_fasit(mappe):
    """Leser alle fasitfilene. Gir (kontrolltall, regler, feil).

    kontrolltall og regler er lister med (sted, post), der sted er «fil.json nr. N».
    feil er tekster om poster som ikke kan brukes. De regnes som avvik.
    """
    verdier, regler, feil = [], [], []
    for sti in sorted(Path(mappe).glob("*.json")):
        try:
            with open(sti, encoding="utf-8") as f:
                poster = json.load(f)
        except (OSError, json.JSONDecodeError) as stopp:
            feil.append(f"{sti.name}: kan ikke leses ({stopp})")
            continue
        if not isinstance(poster, list):
            feil.append(f"{sti.name}: fasiten skal være en liste")
            continue
        for nr, post in enumerate(poster, start=1):
            sted = f"{sti.name} nr. {nr}"
            if not isinstance(post, dict):
                feil.append(f"{sted}: posten er ikke et objekt")
            elif "type" in post:
                mangler = _feil_i_regel(post)
                if mangler:
                    feil.append(f"{sted}: {mangler}")
                else:
                    regler.append((sted, post))
            else:
                mangler = _feil_i_verdi(post)
                if mangler:
                    feil.append(f"{sted}: {mangler}")
                else:
                    verdier.append((sted, post))
    return verdier, regler, feil


def _feil_i_verdi(post):
    ukjente = sorted(set(post) - VERDIFELT)
    if ukjente:
        return f"ukjent felt i kontrolltallet: {', '.join(ukjente)}"
    for felt in ("enhet", "ind", "variant", "aar"):
        if not isinstance(post.get(felt), str):
            return f"kontrolltallet mangler {felt}"
    if not any(felt in post for felt in SAMMENLIGNES):
        return "kontrolltallet har ingen verdi å sammenligne (v, n, st, nst, lav, hoy eller sd)"
    if not (isinstance(post.get("kilde_for_fasit"), str) and post["kilde_for_fasit"].strip()):
        return "kontrolltallet mangler kilde_for_fasit"
    return None


def _feil_i_regel(post):
    if post["type"] != "sum_skoler_lik_land":
        return f"ukjent regeltype {post['type']!r}"
    ukjente = sorted(set(post) - REGELFELT)
    if ukjente:
        return f"ukjent felt i regelen: {', '.join(ukjente)}"
    if not isinstance(post.get("ind"), str):
        return "regelen mangler ind"
    for felt in ("variant", "aar"):
        verdi = post.get(felt)
        if not (isinstance(verdi, str) or (isinstance(verdi, list) and verdi and all(isinstance(x, str) for x in verdi))):
            return f"regelen mangler {felt} (en verdi, en liste eller «*»)"
    if post.get("felt") not in ("v", "n"):
        return "regelen må ha felt «v» eller «n»"
    if post.get("skjermet", "feil") not in ("feil", "nedre_grense"):
        return "skjermet må være «feil» eller «nedre_grense»"
    if post.get("utvalg", "alle") not in mellom.UTVALG:
        return f"ukjent utvalg {post.get('utvalg')!r}"
    grunner = post.get("avvist_grunner", ["sentralt"])
    if not (isinstance(grunner, list) and all(isinstance(g, str) for g in grunner)):
        return "avvist_grunner må være en liste med tekster"
    if not _tall(post.get("toleranse", 0)):
        return "toleranse må være et tall"
    return None


def _ny_sum():
    return {"sum": Decimal(0), "ledd": 0, "skjermet": 0, "ugyldig": 0}


def _legg_til(samling, felt, linje):
    """Legger linjens v eller n til summen, og teller skjermede og ugyldige."""
    if felt == "v":
        if linje["st"] == "tall":
            samling["sum"] += Decimal(str(linje["v"]))
            samling["ledd"] += 1
        elif linje["st"] == "skjermet":
            samling["skjermet"] += 1
        elif linje["st"] == "ugyldig":
            samling["ugyldig"] += 1
    elif linje["n"] is not None:
        samling["sum"] += Decimal(linje["n"])
        samling["ledd"] += 1
    elif linje["nst"] == "skjermet":
        samling["skjermet"] += 1


def sjekk(fasitmappe=FASITMAPPE, mellomlager=None, vis=None):
    """Kjører hele kontrollen. Gir (avvik, telling).

    avvik er en liste med tekster, én per avvik. telling har antall kontrolltall, regler,
    kontrollerte summer og leste linjer. vis er en funksjon som får én tekst per kontroll
    som stemmer (til utskrift), eller None.
    """
    verdier, regler, avvik = les_fasit(fasitmappe)
    avvik = [f"FASIT {tekst}" for tekst in avvik]
    telling = {"kontrolltall": len(verdier), "regler": len(regler), "summer": 0, "linjer": 0, "avviste_linjer": 0}

    onsket = {}
    for sted, post in verdier:
        k = (post["enhet"], post["ind"], post["variant"], post["aar"], post.get("utvalg", "alle"))
        onsket.setdefault(k, []).append((sted, post))
    regel_ind = {post["ind"] for _, post in regler}
    funnet = {}       # nøkkel -> [(fil, linje)]
    skoler = {}       # (felt, ind, variant, aar) -> sum over skolelinjer
    land = {}         # (ind, variant, aar, utvalg) -> landslinjen
    avviste = {}      # (felt, ind, variant, aar, grunn) -> sum over avviste linjer

    for sti in mellom.tallfiler(mellomlager):
        try:
            for linje in mellom.les_tall(sti):
                telling["linjer"] += 1
                k = mellom.nokkel(linje)
                if k in onsket:
                    funnet.setdefault(k, []).append((sti.name, linje))
                if linje["ind"] in regel_ind:
                    if linje["enhet"] == "I":
                        land.setdefault(k[1:], linje)
                    elif mellom.er_orgnr(linje["enhet"]):
                        for felt in ("v", "n"):
                            _legg_til(skoler.setdefault((felt,) + k[1:4], _ny_sum()), felt, linje)
        except mellom.MellomFeil as stopp:
            avvik.append(f"MELLOMLAGER {stopp}")
    for sti in mellom.avvistfiler(mellomlager):
        try:
            for linje in mellom.les_avvist(sti):
                telling["avviste_linjer"] += 1
                if linje["ind"] in regel_ind:
                    for felt in ("v", "n"):
                        n = (felt, linje["ind"], linje["variant"], linje["aar"], linje["grunn"])
                        _legg_til(avviste.setdefault(n, _ny_sum()), felt, linje)
        except mellom.MellomFeil as stopp:
            avvik.append(f"MELLOMLAGER {stopp}")
    try:
        for k, filer in mellom.kontroller_unike_nokler(mellomlager, stopp=False):
            avvik.append(f"MELLOMLAGER nøkkelen {k} står i flere filer: {', '.join(filer)}")
    except mellom.MellomFeil as stopp:
        avvik.append(f"MELLOMLAGER {stopp}")

    for k, poster in onsket.items():
        linjer = funnet.get(k, [])
        for sted, post in poster:
            hva = f"{k[0]} {k[1]} {k[2]} {k[3]} {k[4]}"
            if not linjer:
                avvik.append(f"AVVIK {sted}: {hva} finnes ikke i mellomlageret")
                continue
            fil, linje = linjer[0]
            ulike = []
            for felt in SAMMENLIGNES:
                if felt not in post:
                    continue
                ventet, faktisk = post[felt], linje[felt]
                if _tall(ventet) and _tall(faktisk):
                    likt = math.isclose(ventet, faktisk, rel_tol=0, abs_tol=post.get("toleranse", 1e-9))
                else:
                    likt = ventet == faktisk and type(ventet) is type(faktisk)
                if not likt:
                    ulike.append(f"{felt} er {faktisk!r}, fasiten sier {ventet!r}")
            if ulike:
                avvik.append(f"AVVIK {sted}: {hva} i {fil}: " + "; ".join(ulike)
                             + f" (fasit fra: {post['kilde_for_fasit']})")
            elif vis:
                vis(f"ok    {sted}: {hva}")

    for sted, regel in regler:
        ind, felt, utvalg = regel["ind"], regel["felt"], regel.get("utvalg", "alle")
        grunner = regel.get("avvist_grunner", ["sentralt"])
        toleranse = Decimal(str(regel.get("toleranse", 0)))
        par = sorted((k[1], k[2]) for k in land if k[0] == ind and k[3] == utvalg)
        for navn in ("variant", "aar"):
            onske = regel[navn]
            if onske != "*":
                tillatt = [onske] if isinstance(onske, str) else onske
                plass = 0 if navn == "variant" else 1
                par = [p for p in par if p[plass] in tillatt]
                for verdi in tillatt:
                    if not any(p[plass] == verdi for p in par):
                        avvik.append(f"AVVIK {sted}: landet har ingen linje for {ind} med {navn} {verdi!r} og utvalg {utvalg}")
        if not par and regel["variant"] == "*" and regel["aar"] == "*":
            avvik.append(f"AVVIK {sted}: landet har ingen linje for {ind} med utvalg {utvalg}")
        for variant, aar in par:
            telling["summer"] += 1
            hva = f"{ind} {variant} {aar}, sum av {felt}"
            landslinje = land[(ind, variant, aar, utvalg)]
            landstall = landslinje["v"] if felt == "v" else landslinje["n"]
            if landstall is None:
                avvik.append(f"AVVIK {sted}: {hva}: landslinjen har ikke noe tall i {felt}")
                continue
            landstall = Decimal(str(landstall))
            s = skoler.get((felt, ind, variant, aar), _ny_sum())
            sum_avvist = sum((avviste.get((felt, ind, variant, aar, g), _ny_sum())["sum"] for g in grunner), Decimal(0))
            total = s["sum"] + sum_avvist
            regnestykke = (f"{_tusen(s['ledd'])} skoler gir {_tusen(s['sum'])}, avviste ({', '.join(grunner) or 'ingen'}) "
                           f"gir {_tusen(sum_avvist)}, i alt {_tusen(total)}; landet har {_tusen(landstall)}")
            if s["ledd"] == 0:
                avvik.append(f"AVVIK {sted}: {hva}: ingen skolelinjer med tall")
            elif s["skjermet"] and regel.get("skjermet", "feil") == "feil":
                avvik.append(f"AVVIK {sted}: {hva}: {s['skjermet']} skoler er skjermet, så summen kan ikke "
                             f"kontrolleres ({regnestykke})")
            elif s["skjermet"]:
                if total > landstall + toleranse:
                    avvik.append(f"AVVIK {sted}: {hva}: summen er større enn landstallet enda "
                                 f"{s['skjermet']} skoler er skjermet ({regnestykke})")
                elif vis:
                    vis(f"ok    {sted}: {hva}: {regnestykke}; {s['skjermet']} skjermet")
            elif abs(total - landstall) > toleranse:
                ekstra = f"; {s['ugyldig']} skolelinjer er ugyldige" if s["ugyldig"] else ""
                avvik.append(f"AVVIK {sted}: {hva}: {regnestykke}; forskjell {_tusen(total - landstall)}{ekstra}")
            elif vis:
                vis(f"ok    {sted}: {hva}: {regnestykke}")
    return avvik, telling


def main(argv=None):
    tolker = argparse.ArgumentParser(description="Kontrollerer mellomlageret mot fasiten.")
    tolker.add_argument("--fasit", default=str(FASITMAPPE), help="mappe med fasitfiler (*.json)")
    tolker.add_argument("--mellomlager", default=str(mellom.MELLOMLAGER), help="mappe med tall/ og avvist/")
    tolker.add_argument("--vis", action="store_true", help="skriv også kontrollene som stemmer")
    valg = tolker.parse_args(argv)

    if not sorted(Path(valg.fasit).glob("*.json")):
        print(f"Ingen fasitfiler i {valg.fasit}. Ingenting er kontrollert.")
        return 2
    if not mellom.tallfiler(valg.mellomlager):
        print(f"Ingen filer i {Path(valg.mellomlager) / 'tall'}. Ingenting er kontrollert.")
        return 2
    avvik, telling = sjekk(valg.fasit, valg.mellomlager, vis=print if valg.vis else None)
    for tekst in avvik:
        print(tekst)
    print(f"{_tusen(telling['kontrolltall'])} kontrolltall og {telling['regler']} regler "
          f"({_tusen(telling['summer'])} summer) kontrollert mot {_tusen(telling['linjer'])} linjer "
          f"og {_tusen(telling['avviste_linjer'])} avviste linjer: {len(avvik)} avvik.")
    if telling["kontrolltall"] + telling["summer"] == 0 and not avvik:
        print("Fasiten har ingen kontrolltall og ingen summer som kunne kontrolleres.")
        return 2
    return 1 if avvik else 0


if __name__ == "__main__":
    sys.exit(main())
