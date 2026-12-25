#!/usr/bin/env python3
"""Henter videregående-rapportene fra Udirs statistikkbank, hele landet på skolenivå.

Hva som hentes står i oppsett/sb_videregaende.json: én post per fil, med endepunkt, radSti,
filterstreng, år og hvilke kolonnenavn som ventes. Skriptet gjør ett kall per post, i den
rekkefølgen postene står (prioritert), lagrer svaret urørt og kontrollerer det før neste kall.

Regler skriptet holder:
- Alle nettkall går gjennom felles.hent() (felles pause per vert), og alle svar lagres med felles.lagre().
- Hvert forsøk, også mislykkede, føres i raadata/statistikkbank/videregaende/kall.jsonl og telles
  mot budsjettet i oppsettet. Skriptet stopper før budsjettet brytes.
- Det som alt er lagret, hentes ikke på nytt. Kontrollene kjøres likevel på nytt mot den lagrede filen.
- Svar som ikke er en lesbar fil (feil tegnsett, mangler «sep=»-linje eller Organisasjonsnummer),
  lagres under avvist/ og skriptet stopper.
- Svar som er lesbare, men der innholdet ikke stemmer (feil år, uventede kolonner, landstall ulikt
  fasit, andeler som ikke summerer til 100), blir liggende, merkes «avvik» i kontroll.json, og skriptet
  stopper. Tjenesten svarer 200 med blandede tall når et filter brukes feil, så dette må ses på av et
  menneske før noe hentes videre.

Bruk (fra repo-roten):
  python3 -I hent/hent_sb_videregaende.py --plan              viser planen og hva som er gjort; ingen nettkall
  python3 -I hent/hent_sb_videregaende.py --kontroller        kontrollerer lagrede filer; ingen nettkall
  python3 -I hent/hent_sb_videregaende.py --hent [--maks N] [--bare navn,navn] [--fasit fil.json]
  python3 -I hent/hent_sb_videregaende.py --forkast navn      flytter en lagret fil til avvist/ (før ny henting)

--fasit peker på en JSON-fil som sier hvilke lokale enkeltårsfiler hvert svar skal sammenlignes med,
skole for skole. Uten den kjøres bare kontrollene som står i oppsettet.
"""
import argparse
import itertools
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import felles  # noqa: E402

OPPSETT = felles.ROT / "oppsett" / "sb_videregaende.json"
VERT = "statistikkportalen.udir.no"


class Avvik(Exception):
    pass


# ---------------------------------------------------------------------------------------------
# Lesing av filene

def rens(v):
    """Verdi slik den sammenlignes: uten omliggende blanke, med vanlig mellomrom som tusenskille."""
    return v.replace("\xa0", " ").replace("\u202f", " ").strip()


def tall(v):
    """Tekst til tall. None for tom og skjermet. Kaster ValueError for ukjent format."""
    v = rens(v)
    if v in ("", "*"):
        return None
    neg = v.startswith("-")
    t = v.lstrip("-").replace(" ", "").replace(",", ".")
    x = float(t)
    return -x if neg else x


def les_csv(raa):
    """Tolker et CSV-svar fra statistikkbanken. Returnerer (hode, rader). Kaster Avvik hvis formen er feil."""
    if raa[:2] in (b"\xff\xfe", b"\xfe\xff"):
        raise Avvik("filen har BOM; ventet UTF-16LE uten BOM")
    if len(raa) % 2:
        raise Avvik("oddetall byte; ikke UTF-16")
    try:
        tekst = raa.decode("utf-16-le")
    except UnicodeDecodeError as e:
        raise Avvik(f"ikke UTF-16LE: {e}") from e
    linjer = tekst.replace("\r\n", "\n").split("\n")
    if not linjer or not linjer[0].startswith("sep="):
        raise Avvik(f"første linje er ikke «sep=»: {linjer[0][:60]!r}")
    if linjer[0] != "sep=\t":
        raise Avvik(f"uventet skilletegn i første linje: {linjer[0]!r}")
    hode = linjer[1].split("\t")
    for k in ("Organisasjonsnummer", "EnhetNivaa"):
        if k not in hode:
            raise Avvik(f"kolonnen {k} mangler; hodet er {hode[:12]}")
    rader = [l.split("\t") for l in linjer[2:] if l.strip()]
    feil = [i for i, r in enumerate(rader) if len(r) != len(hode)]
    if feil:
        raise Avvik(f"{len(feil)} rader har annet feltantall enn hodet ({len(hode)}); første er rad {feil[0]}")
    return hode, rader


def ventede_kolonner(post, kan_mangle=False):
    """Kolonnenavnene oppsettet venter. Med kan_mangle=True: de som kilden har lov til å utelate."""
    k = post["kolonner"]
    ut = []
    for aar in post["aar"]:
        for var in k["varianter"]:
            if aar not in var.get("bare_aar", post["aar"]):
                continue  # kilden leverer ikke denne kolonnegruppen for alle år
            if bool(var.get("kan_mangle")) != kan_mangle:
                continue
            lister = [[aar] if d == "aar" else var[d] for d in k["deler"]]
            ut += [".".join(p) for p in itertools.product(*lister)]
    return ut


def innland(hode, rader):
    """Radene under «Hele landet» (Nasjonaltkode I). Uttrekk med radSti=** uten enhetsvalg har også «Utlandet» (U)."""
    if "Nasjonaltkode" not in hode:
        return rader
    jn = hode.index("Nasjonaltkode")
    return [r for r in rader if r[jn] == "I"]


def flett(hode, rader, nivaa="3"):
    """orgnr -> kolonnenavn -> mengden ulike ikke-tomme verdier, over alle radene til samme orgnr."""
    ie, io = hode.index("EnhetNivaa"), hode.index("Organisasjonsnummer")
    data = [j for j, h in enumerate(hode) if "." in h]
    ut = {}
    for r in innland(hode, rader):
        if r[ie] != nivaa:
            continue
        d = ut.setdefault(r[io].strip(), {})
        for j in data:
            v = rens(r[j])
            if v != "":
                d.setdefault(hode[j], set()).add(v)
    return ut


def utvid(monster, post):
    """Bytter {aar} i et kolonnenavnmønster med hvert år i posten."""
    if "{aar}" not in monster:
        return [monster]
    return [monster.replace("{aar}", a) for a in post["aar"]]


# ---------------------------------------------------------------------------------------------
# Kontroller

def kontroller_csv(post, raa):
    """Kontrollerer ett CSV-svar mot oppsettet. Returnerer (oppsummering, liste med avvik)."""
    hode, rader = les_csv(raa)
    avvik, merk = [], []
    ie, io = hode.index("EnhetNivaa"), hode.index("Organisasjonsnummer")
    datakol = [h for h in hode if "." in h]
    brudd = [h for h in datakol if h.endswith(".Brudd")]
    faktiske = [h for h in datakol if not h.endswith(".Brudd")]
    ventet = ventede_kolonner(post)
    valgfrie = ventede_kolonner(post, kan_mangle=True)
    mangler = [c for c in ventet if c not in faktiske]
    ekstra = [c for c in faktiske if c not in ventet and c not in valgfrie]
    if mangler or ekstra:
        avvik.append(f"kolonnene er ikke som oppsettet venter: {len(mangler)} mangler (f.eks. {mangler[:3]}), {len(ekstra)} uventede (f.eks. {ekstra[:3]})")
    utelatt = [c for c in valgfrie if c not in faktiske]
    ventet = ventet + [c for c in valgfrie if c in faktiske]
    if len(set(hode)) != len(hode):
        avvik.append("samme kolonnenavn står flere ganger")
    aar_i_fil = sorted({h.split(".")[0] for h in faktiske})
    if aar_i_fil != sorted(post["aar"]):
        avvik.append(f"årene i kolonnenavnene er {aar_i_fil}, bestilt var {post['aar']}")
    nivaa = {}
    for r in rader:
        nivaa[r[ie]] = nivaa.get(r[ie], 0) + 1
    land = [r for r in rader if r[ie] == "1"]
    skoler = [r for r in rader if r[ie] == "3"]
    orgnr = {r[io].strip() for r in skoler}
    ikke9 = sorted(o for o in orgnr if not (o.isdigit() and len(o) == 9))
    k = post.get("kontroll", {})
    if len(land) != 1:
        avvik.append(f"ventet én landsrad, fant {len(land)}")
    if len(innland(hode, rader)) != len(rader):
        avvik.append(f"{len(rader) - len(innland(hode, rader))} rader ligger ikke under «Hele landet» (Nasjonaltkode I)")
    if set(nivaa) - {"1", "2", "3"}:
        avvik.append(f"uventede radnivåer: {nivaa}")
    if "fagkode" in k:
        koder = {r[hode.index("Vurderingsfagkode")] for r in rader}
        if koder != {k["fagkode"]}:
            avvik.append(f"fagkodene i filen er {sorted(koder)}, ventet bare {k['fagkode']}")
    if "skolerader" in k and not (k["skolerader"][0] <= len(skoler) <= k["skolerader"][1]):
        avvik.append(f"{len(skoler)} skolerader; ventet mellom {k['skolerader'][0]} og {k['skolerader'][1]}")

    # Ukjent tallformat stopper: hver datacelle må være tom, «*» eller et tall.
    ukjent = 0
    for r in rader:
        for j, h in enumerate(hode):
            if "." in h and not h.endswith(".Brudd"):
                try:
                    tall(r[j])
                except ValueError:
                    ukjent += 1
                    if ukjent <= 3:
                        merk.append(f"ukjent tallformat {r[j]!r} i {h} for {r[io]}")
    if ukjent:
        avvik.append(f"{ukjent} celler har ukjent tallformat")

    ls = {}
    if land:
        lr = land[0]
        for kol, fasit in k.get("landsrad", {}).items():
            if kol not in hode:
                avvik.append(f"landsrad: kolonnen {kol} finnes ikke")
                continue
            har = rens(lr[hode.index(kol)])
            ls[kol] = har
            if har != fasit:
                avvik.append(f"landsrad {kol}: fikk {har!r}, kartleggingen har {fasit!r}")
        for gruppe in k.get("andeler_100", []):
            for aar in post["aar"]:
                kol = [m.replace("{aar}", aar) for m in gruppe]
                if any(c not in hode and c not in valgfrie for c in kol):
                    avvik.append(f"andeler: kolonne mangler for {aar}")
                    continue
                v = [tall(lr[hode.index(c)]) for c in kol if c in hode]
                s = sum(x for x in v if x is not None)
                if all(x is None for x in v):
                    merk.append(f"landsandeler {aar}: ingen tall")
                elif abs(s - 100) > 0.2:
                    avvik.append(f"landsandelene for {aar} summerer til {s:.1f}, ikke 100: {v}")

    flettet = flett(hode, rader)
    strid = sum(1 for d in flettet.values() for s in d.values() if len(s) > 1)
    if strid:
        avvik.append(f"{strid} tilfeller der samme organisasjonsnummer har to ulike verdier i samme kolonne")
    sk = None
    if "skoler" in k:
        kol = k["skoler"]["kolonne"]
        ikke_tom = sum(1 for d in flettet.values() if d.get(kol))
        med_tall = sum(1 for d in flettet.values() if d.get(kol) and "*" not in d[kol])
        sk = {"kolonne": kol, "ikke_tom": ikke_tom, "tall": med_tall}
        for navn, har in (("ikke_tom", ikke_tom), ("tall", med_tall)):
            if navn in k["skoler"] and k["skoler"][navn] != har:
                avvik.append(f"skoler med verdi i {kol}: {navn} er {har}, kartleggingen har {k['skoler'][navn]}")
    summer = {}
    for kol in k.get("sum_skoler_lik_land", []):
        if kol not in hode or not land:
            continue
        s = 0
        for d in flettet.values():
            for v in d.get(kol, ()):
                x = tall(v)
                s += x if x is not None else 0
        lv = tall(land[0][hode.index(kol)]) or 0
        summer[kol] = [int(s), int(lv)]
        if int(s) != int(lv):
            avvik.append(f"summen av skoleradene i {kol} er {int(s)}, landsraden har {int(lv)}")
    delsum_brukt = 0
    for regel in k.get("delsum", []):
        for aar in post["aar"]:
            hel = regel["lik"].replace("{aar}", aar)
            deler = [m.replace("{aar}", aar) for m in regel["sum_av"]]
            if hel not in hode or any(c not in hode and c not in valgfrie for c in deler):
                avvik.append(f"delsum: kolonne mangler for {aar}")
                continue
            jh, jd = hode.index(hel), [hode.index(c) for c in deler if c in hode]
            feil = brukt = 0
            for r in rader:
                raa_v = [rens(r[j]) for j in [jh] + jd]
                if "*" in raa_v or raa_v[0] == "":
                    continue  # skjermet, eller ingen elever dette året
                v = [tall(x) or 0 for x in raa_v]  # tom del betyr ingen overganger av dette slaget
                brukt += 1
                if abs(v[0] - sum(v[1:])) > 0.5:
                    feil += 1
                    if feil <= 2:
                        merk.append(f"delsum {aar} {r[io]}: {v[0]} mot {sum(v[1:])}")
            delsum_brukt += brukt
            if feil:
                avvik.append(f"delsum {aar}: {feil} av {brukt} rader der delene ikke summerer til helheten ({hel.split('.')[-3]})")

    # Dekning per år i første måltall, til rapporten
    forste = {v["maaltall"][0] for v in post["kolonner"]["varianter"]}
    dekning = {}
    for kol in ventet:
        if kol in hode and kol.split(".")[-1] in forste:
            aar, rest = kol.split(".", 1)
            n_tall = sum(1 for d in flettet.values() if d.get(kol) and "*" not in d[kol])
            n_skj = sum(1 for d in flettet.values() if d.get(kol) and "*" in d[kol])
            dekning.setdefault(rest, {})[aar] = [n_tall, n_skj]
    opps = {
        "byte": len(raa), "kolonner": len(hode), "datakolonner": len(faktiske), "bruddkolonner": brudd,
        "rader_per_nivaa": nivaa, "skolerader": len(skoler), "unike_orgnr": len(orgnr),
        "koder_ikke_ni_siffer": ikke9, "aar": aar_i_fil, "landsrad": ls, "skoler": sk,
        "kolonner_kilden_utelot": utelatt, "delsum_rader_kontrollert": delsum_brukt,
        "sum_skoler_mot_land": summer,
        "dekning_skoler_tall_og_skjermet": dekning, "merknader": merk,
    }
    return opps, avvik


def kontroller_json(post, raa):
    try:
        d = json.loads(raa)
    except ValueError as e:
        raise Avvik(f"ikke JSON: {e}") from e
    avvik = []
    for felt, fasit in post.get("kontroll", {}).get("json_felt", {}).items():
        if d.get(felt) != fasit:
            avvik.append(f"{felt} er {d.get(felt)!r}; kartleggingen hadde {fasit!r}. Da kan tallene være oppdatert siden kartleggingen.")
    return {"byte": len(raa), "innhold": d}, avvik


# ---------------------------------------------------------------------------------------------
# Sammenligning med lokale enkeltårsfiler (fasit), skole for skole

def _les_fasit_csv(spec):
    hode, rader = les_csv(Path(spec["fil"]).read_bytes())
    if spec.get("fagkode"):
        jk = hode.index("Vurderingsfagkode")
        rader = [r for r in rader if r[jk] == spec["fagkode"]]
    ie = hode.index("EnhetNivaa")
    land = {}
    for r in innland(hode, rader):
        if r[ie] == "1":
            land = {h: rens(r[j]) for j, h in enumerate(hode) if "." in h}
    return [h for h in hode if "." in h], flett(hode, rader), land


def _les_fasit_json(spec):
    d = json.loads(Path(spec["fil"]).read_text(encoding="utf-8"))
    fv = json.loads(Path(spec["filterverdier"]).read_text(encoding="utf-8"))
    kode = {str(e["id"]): e["kode"] for e in fv["EnhetID"]}
    nivaaer = d["metadata"]["columns"]
    n = sum(c.get("columnCount", 1) for c in nivaaer[-1])
    utv = []
    for niv in nivaaer:
        rad = []
        for c in niv:
            rad += [c["name"]] * (c.get("columnCount", 1) if len(niv) != n else 1)
        if len(rad) != n:
            raise Avvik(f"fasit {spec['fil']}: kolonnehodet lar seg ikke utvide ({len(rad)} mot {n})")
        utv.append(rad)
    kol = [".".join(utv[i][j] for i in range(len(utv))) for j in range(n)]
    hier = d["metadata"]["rowHierarchy"]
    dyp_skole, dyp_land = len(hier), hier.index("Nasjonalt") + 1
    skoler, land = {}, {}
    for r in d["rows"]:
        seg = r["id"].split(".")
        verdier = {kol[j]: rens(v) for j, v in enumerate(r["data"])}
        if len(seg) == dyp_land:
            land = verdier
        elif len(seg) == dyp_skole:
            o = kode.get(seg[-1])
            if o is None:
                raise Avvik(f"fasit {spec['fil']}: ukjent EnhetID {seg[-1]}")
            dd = skoler.setdefault(o, {})
            for c, v in verdier.items():
                if v != "":
                    dd.setdefault(c, set()).add(v)
    return kol, skoler, land


def sammenlign_fasit(post, raa, specs):
    """Sammenligner svaret med lokale enkeltårsfiler. Returnerer (liste med resultater, liste med avvik)."""
    hode, rader = les_csv(raa)
    ny = flett(hode, rader)
    ie = hode.index("EnhetNivaa")
    nyland = next(({h: rens(r[j]) for j, h in enumerate(hode) if "." in h} for r in innland(hode, rader) if r[ie] == "1"), {})
    res, avvik = [], []
    for spec in specs:
        if not Path(spec["fil"]).exists():
            res.append({"fil": spec["fil"], "status": "finnes ikke lokalt, ikke sammenlignet"})
            continue
        kol, fas, fland = (_les_fasit_json if spec["format"] == "json" else _les_fasit_csv)(spec)
        felles_kol = [c for c in kol if c in hode]
        if not felles_kol:
            avvik.append(f"fasit {Path(spec['fil']).name}: ingen felles kolonner (fasit har f.eks. {kol[:2]})")
            continue
        org = set(fas) if spec.get("delvis") else set(fas) | {o for o, d in ny.items() if any(d.get(c) for c in felles_kol)}
        ulike, eks, celler = 0, [], 0
        for o in sorted(org):
            for c in felles_kol:
                a, b = ny.get(o, {}).get(c, set()), fas.get(o, {}).get(c, set())
                celler += 1
                if a != b:
                    ulike += 1
                    if len(eks) < 5:
                        eks.append(f"{o} {c}: ny {sorted(a)} mot fasit {sorted(b)}")
        landulik = [f"{c}: ny {nyland.get(c)!r} mot fasit {fland.get(c)!r}" for c in felles_kol if fland and nyland.get(c) != fland.get(c)]
        res.append({"fil": spec["fil"], "kolonner_sammenlignet": len(felles_kol), "kolonner": felles_kol,
                    "skoler_sammenlignet": len(org), "celler_sammenlignet": celler, "ulike_celler": ulike,
                    "landsrad_ulik": landulik, "delvis": bool(spec.get("delvis")), "eksempler": eks})
        if ulike or landulik:
            avvik.append(f"fasit {Path(spec['fil']).name}: {ulike} av {celler} skoleceller er ulike, landsrad ulik i {len(landulik)} kolonner; f.eks. {(eks + landulik)[:3]}")
    return res, avvik


# ---------------------------------------------------------------------------------------------
# Krysskontroll av programfilene mot hverandre og mot samlet elevtall

def krysskontroll(oppsett, kilde):
    """Summen av utdanningsprogrammene skal være lik typen og lik skolens samlede elevtall, per trinn."""
    poster = {p["navn"]: p for p in oppsett["filer"]}
    prog = [p for p in oppsett["filer"] if "program" in p and felles.finnes(kilde, p["navn"])]
    if not prog or not felles.finnes(kilde, "elevtall_samlet"):
        return None
    kol = [f"2025-26.{t}.Alle eierformer.Alle kjønn.Antall elever" for t in ("Alle trinn", "Vg1", "Vg2", "Vg3")]

    def last(navn):
        hode, rader = les_csv(felles.les(kilde, navn))
        ie = hode.index("EnhetNivaa")
        land = next(r for r in rader if r[ie] == "1")
        fl = flett(hode, rader)
        # En trinnkolonne kilden har utelatt (programmet har ingen elever på trinnet) teller som 0.
        return ({c: int(tall(land[hode.index(c)]) or 0) if c in hode else 0 for c in kol},
                {o: {c: int(sum(tall(v) or 0 for v in d.get(c, ()))) for c in kol} for o, d in fl.items()})

    samlet_land, samlet_sk = last("elevtall_samlet")
    lest = {p["navn"]: last(p["navn"]) for p in prog}
    ut = {"filer": sorted(lest), "land": {}, "avvik": []}
    typer = {p["program"]["type"]: p["navn"] for p in prog if p["program"]["nivaa"] == "utdanningstype"}
    if len(typer) == 2:
        for c in kol:
            s = sum(lest[n][0][c] for n in typer.values())
            ut["land"][f"SFB+YRK {c.split('.')[1]}"] = [s, samlet_land[c]]
            if s != samlet_land[c]:
                ut["avvik"].append(f"landet: studieforberedende + yrkesfag = {s}, samlet = {samlet_land[c]} ({c})")
    for typ, tnavn in typer.items():
        delene = [p["navn"] for p in prog if p["program"]["nivaa"] == "utdanningsprogram" and p["program"]["type"] == typ]
        for c in kol:
            s = sum(lest[n][0][c] for n in delene)
            ut["land"][f"programmer i {typ} {c.split('.')[1]}"] = [s, lest[tnavn][0][c]]
            if s != lest[tnavn][0][c]:
                ut["avvik"].append(f"landet: summen av {len(delene)} hentede program i {typ} er {s}, typen har {lest[tnavn][0][c]} ({c.split('.')[1]}); differanse {lest[tnavn][0][c] - s}")
        ulike = 0
        for o in set(lest[tnavn][1]) | {o for n in delene for o in lest[n][1]}:
            for c in kol:
                if sum(lest[n][1].get(o, {}).get(c, 0) for n in delene) != lest[tnavn][1].get(o, {}).get(c, 0):
                    ulike += 1
        ut[f"skoleceller_ulike_{typ}"] = ulike
        if ulike:
            ut["avvik"].append(f"{ulike} skoleceller der summen av programmene i {typ} ikke er lik typen")
    if len(typer) == 2:
        ulike, skoler = 0, set(samlet_sk)
        for n in typer.values():
            skoler |= set(lest[n][1])
        for o in skoler:
            for c in kol:
                if sum(lest[n][1].get(o, {}).get(c, 0) for n in typer.values()) != samlet_sk.get(o, {}).get(c, 0):
                    ulike += 1
        ut["skoler_sammenlignet"] = len(skoler)
        ut["skoleceller_ulike_typer_mot_samlet"] = ulike
        if ulike:
            ut["avvik"].append(f"{ulike} skoleceller der studieforberedende + yrkesfag ikke er lik skolens samlede elevtall")
    ut["poster_uten_fil"] = [p["navn"] for p in poster.values() if "program" in p and p["navn"] not in lest and not p.get("valgfri")]
    return ut


# ---------------------------------------------------------------------------------------------
# Henting

def naa():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Logg:
    """kall.jsonl: én linje når et kall sendes og én når svaret (eller feilen) kommer."""

    def __init__(self, kilde):
        self.sti = felles.RAA / kilde / "kall.jsonl"
        self.sti.parent.mkdir(parents=True, exist_ok=True)

    def linjer(self):
        if not self.sti.exists():
            return []
        return [json.loads(l) for l in self.sti.read_text(encoding="utf-8").splitlines() if l.strip()]

    def sendt(self):
        return sum(1 for l in self.linjer() if l["fase"] == "sendt")

    def skriv(self, **post):
        with open(self.sti, "a", encoding="utf-8") as f:
            f.write(json.dumps(dict(post, tid=naa()), ensure_ascii=False) + "\n")


def adresse(oppsett, post):
    url = oppsett["base"] + post["endepunkt"]
    if post["type"] == "csv":
        url += f"?radSti={post['radSti']}&rapportNavn={post['rapportNavn']}&filter={post['filter']}"
    return url


def les_kontroll(kilde):
    sti = felles.RAA / kilde / "kontroll.json"
    return json.loads(sti.read_text(encoding="utf-8")) if sti.exists() else {}


def skriv_kontroll(kilde, k):
    sti = felles.RAA / kilde / "kontroll.json"
    sti.parent.mkdir(parents=True, exist_ok=True)
    sti.write_text(json.dumps(k, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def kontroller_post(post, raa, fasit):
    if post["type"] == "json":
        opps, avvik = kontroller_json(post, raa)
    else:
        opps, avvik = kontroller_csv(post, raa)
        specs = fasit.get(post["navn"], [])
        if specs:
            res, av2 = sammenlign_fasit(post, raa, specs)
            opps["fasit"] = res
            avvik += av2
        else:
            opps["fasit"] = "ingen lokal enkeltårsfil oppgitt"
    opps["status"] = "avvik" if avvik else "ok"
    opps["avvik"] = avvik
    opps["kontrollert"] = naa()
    return opps


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--kontroller", action="store_true")
    ap.add_argument("--hent", action="store_true")
    ap.add_argument("--forkast", metavar="NAVN")
    ap.add_argument("--maks", type=int, default=None, help="høyst så mange nye kall i denne kjøringen")
    ap.add_argument("--bare", default="", help="kommadelt liste med postnavn; ellers alle som ikke er valgfrie")
    ap.add_argument("--fasit", default=None)
    a = ap.parse_args()

    oppsett = json.loads(OPPSETT.read_text(encoding="utf-8"))
    kilde = oppsett["kilde"]
    logg = Logg(kilde)
    fasit = json.loads(Path(a.fasit).read_text(encoding="utf-8")) if a.fasit else {}
    poster = sorted(oppsett["filer"], key=lambda p: p["prioritet"])  # stabil: beholder rekkefølgen i oppsettet
    navn = {p["navn"] for p in poster}
    bare = [n for n in a.bare.split(",") if n]
    ukjent = [n for n in bare if n not in navn]
    if ukjent:
        sys.exit(f"ukjente postnavn: {ukjent}")
    if len(navn) != len(poster):
        sys.exit("samme postnavn står to ganger i oppsettet")
    budsjett = oppsett["budsjett_kall"]

    if a.forkast:
        fra = felles.RAA / kilde / (a.forkast + ".gz")
        if not fra.exists():
            sys.exit(f"{fra} finnes ikke")
        til = felles.RAA / kilde / "avvist" / f"{a.forkast.replace('/', '_')}_{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}.gz"
        til.parent.mkdir(parents=True, exist_ok=True)
        fra.rename(til)
        k = les_kontroll(kilde)
        k.setdefault("_forkastet", []).append({"navn": a.forkast, "flyttet_til": str(til.relative_to(felles.RAA)), "tid": naa(), "siste_kontroll": k.pop(a.forkast, None)})
        skriv_kontroll(kilde, k)
        print(f"flyttet {fra.name} til {til.relative_to(felles.RAA)}")
        return

    if a.plan or not (a.hent or a.kontroller):
        print(f"Budsjett {budsjett} kall mot {VERT}; sendt til nå: {logg.sendt()}")
        k = les_kontroll(kilde)
        for p in poster:
            lagret = felles.finnes(kilde, p["navn"])
            st = k.get(p["navn"], {}).get("status", "-") if lagret else "-"
            print(f"  {p['prioritet']} {p['navn']:34s} {'lagret' if lagret else 'mangler':8s} kontroll={st:6s} {'(valgfri) ' if p.get('valgfri') else ''}{p['hva'][:70]}")
        return

    k = les_kontroll(kilde)
    nye = 0
    for p in poster:
        if bare and p["navn"] not in bare:
            continue
        if not bare and p.get("valgfri"):
            continue
        lagret = felles.finnes(kilde, p["navn"])
        if not lagret:
            if not a.hent:
                continue
            if a.maks is not None and nye >= a.maks:
                print(f"stopper: --maks {a.maks} nådd før {p['navn']}")
                break
            url = adresse(oppsett, p)
            raa = None
            for forsok in (1, 2):
                nr = logg.sendt() + 1
                if nr > budsjett:
                    skriv_kontroll(kilde, k)
                    sys.exit(f"STOPP: budsjettet på {budsjett} kall er brukt opp før {p['navn']}")
                logg.skriv(fase="sendt", nr=nr, navn=p["navn"], forsok=forsok, url=url)
                nye += 1
                t0 = time.time()
                try:
                    status, raa = felles.hent(url, forsok=1)
                    logg.skriv(fase="svar", nr=nr, navn=p["navn"], status=status, byte=len(raa), sek=round(time.time() - t0, 1))
                    break
                except felles.Hentefeil as e:
                    logg.skriv(fase="feil", nr=nr, navn=p["navn"], feil=str(e)[:400], sek=round(time.time() - t0, 1))
                    print(f"kall {nr} {p['navn']}: FEIL {e}", flush=True)
                    if "HTTP 4" in str(e) or forsok == 2:
                        skriv_kontroll(kilde, k)
                        sys.exit(f"STOPP: {p['navn']} lot seg ikke hente. Se kall.jsonl.")
            try:
                if p["type"] == "csv":
                    les_csv(raa)
                else:
                    json.loads(raa)
            except (Avvik, ValueError) as e:
                fil = felles.lagre(kilde, f"avvist/{p['navn'].replace('/', '_')}_{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}", raa, url,
                                   merknad=f"AVVIST, ikke lesbar: {e}")
                skriv_kontroll(kilde, k)
                sys.exit(f"STOPP: svaret for {p['navn']} er ikke en lesbar fil ({e}). Lagret som {fil.name}; start: {raa[:80]!r}")
            felles.lagre(kilde, p["navn"], raa, url, merknad=f"kall nr. {nr} av budsjett {budsjett}; {p['hva'][:120]}")
            print(f"kall {nr} {p['navn']}: 200, {len(raa)} byte", flush=True)
        raa = felles.les(kilde, p["navn"])
        try:
            k[p["navn"]] = kontroller_post(p, raa, fasit)
        except Avvik as e:
            k[p["navn"]] = {"status": "avvik", "avvik": [str(e)], "kontrollert": naa()}
        skriv_kontroll(kilde, k)
        r = k[p["navn"]]
        linje = f"  kontroll {p['navn']}: {r['status']}"
        if p["type"] == "csv" and "skolerader" in r:
            linje += f"; {r['skolerader']} skolerader, {r['unike_orgnr']} orgnr, {r['datakolonner']} datakolonner, år {r['aar'][0]}–{r['aar'][-1]}"
            if isinstance(r.get("fasit"), list):
                linje += "; fasit: " + "; ".join(
                    f"{Path(f['fil']).name}: {f.get('ulike_celler', '?')} ulike av {f.get('celler_sammenlignet', '?')}" if "ulike_celler" in f else f"{Path(f['fil']).name}: {f['status']}"
                    for f in r["fasit"])
        print(linje, flush=True)
        for av in r["avvik"]:
            print("    AVVIK:", av, flush=True)
        if r["avvik"] and a.hent:
            sys.exit(f"STOPP: avvik i {p['navn']}. Ingenting hentes videre før det er sett på.")
    kk = krysskontroll(oppsett, kilde)
    if kk:
        k["_krysskontroll_program"] = kk
        skriv_kontroll(kilde, k)
        print("  krysskontroll program:", "ok" if not kk["avvik"] else kk["avvik"], flush=True)
    print(f"ferdig med denne kjøringen: {nye} nye kall, {logg.sendt()} av {budsjett} brukt til sammen", flush=True)


if __name__ == "__main__":
    main()
