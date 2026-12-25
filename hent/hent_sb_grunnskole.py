#!/usr/bin/env python3
"""Henter grunnskolerapportene fra Udirs statistikkbank, hele landet på skolenivå.

Hva som hentes står i oppsett/sb_grunnskole.json: én post per fil, med rapport, endepunkt, filter, radSti, år
og hvilke kolonnenavn som bærer hvilket tall. Svarene lagres urørt under raadata/statistikkbank/grunnskole/.

Tjenesten er udokumentert og har stille feller (den svarer 200 også når filteret gir blandede tall, og den
gir forrige år uten varsel når et upublisert år bes om). Derfor kontrolleres hvert svar før neste kall:
  1. HTTP 200, UTF-16LE uten BOM, «sep=»-linje, kolonnene EnhetNivaa og Organisasjonsnummer.
  2. Like mange felt på hver linje.
  3. Hver datakolonne treffer nøyaktig ett mønster i oppsettet, og hvert år har det antallet kolonner oppsettet sier.
  4. Antall skolerader ligger innenfor det oppsettet venter, og landsraden finnes.
  5. Tallene er like, celle for celle, som i kontrollgrunnlaget (enkeltårsfiler og stikkprøver fra kartleggingen),
     når raadata/statistikkbank/grunnskole/kontroll_fasit.json finnes.
Ved avvik stopper skriptet. Det gjør aldri mer enn ett forsøk per kall og aldri flere kall enn budsjettet.

Bruk (kjør med python3 -I):
  hent_sb_grunnskole.py                      viser planen og kontrollerer det som alt er lagret (ingen nettkall)
  hent_sb_grunnskole.py --hent               henter det som mangler, i oppsettets rekkefølge
  hent_sb_grunnskole.py --hent --bare a,b    henter bare de navngitte filene
  hent_sb_grunnskole.py --hent --maks 3      gjør høyst tre kall i denne kjøringen
  hent_sb_grunnskole.py --prov navn fil      kontrollerer en lokal fil som om den var svaret for «navn»
  hent_sb_grunnskole.py --forkast navn --grunn "..."   flytter et lagret svar til avvik/ (ingen nettkall)

Skriptet kan startes på nytt: filer som alt er lagret, hentes ikke igjen.
"""
import argparse
import gzip
import hashlib
import json
import re
import sys
import time
import urllib.parse
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import felles  # noqa: E402

KILDE = "statistikkbank/grunnskole"
MAPPE = felles.RAA / KILDE
OPPSETT = felles.ROT / "oppsett" / "sb_grunnskole.json"
FORSOK = MAPPE / "forsok.jsonl"          # ett linje per HTTP-forsøk, også mislykkede: dette er budsjettregnskapet
RAPPORT = MAPPE / "kontrollrapport.json"  # siste kontrollresultat per fil
FASIT = MAPPE / "kontroll_fasit.json"     # kontrollgrunnlag fra kartleggingen (utenfor git)

ID_KOLONNER = ["EnhetNivaa", "Vurderingsfagkode", "Nasjonaltkode", "Fylkekode", "Kommunekode", "Organisasjonsnummer",
               "Vurderingsfagnavn", "Nasjonalt", "Fylke", "Kommune", "EnhetNavn"]
PAAKREVD = ["EnhetNivaa", "Nasjonaltkode", "Fylkekode", "Kommunekode", "Organisasjonsnummer", "EnhetNavn"]
AAR = re.compile(r"(?:^|\.)(\d{4}-\d{2}|\d{4}\+\d{4})(?=\.|$)")
ORGNR = re.compile(r"^\d{9}$")


class Avvik(Exception):
    pass


def naa():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def les_oppsett():
    return json.loads(OPPSETT.read_text(encoding="utf-8"))


def adresse(opp, fil):
    return (opp["base"] + fil["endepunkt"] + "?radSti=" + fil["radSti"] + "&rapportNavn="
            + urllib.parse.quote(fil["rapportnavn"].strip()) + "&filter=" + fil["filter"])


# ---------- budsjett ----------

def forsok_hittil():
    if not FORSOK.exists():
        return []
    return [json.loads(l) for l in FORSOK.read_text(encoding="utf-8").splitlines() if l.strip()]


def logg_forsok(post):
    MAPPE.mkdir(parents=True, exist_ok=True)
    with open(FORSOK, "a", encoding="utf-8") as f:
        f.write(json.dumps(post, ensure_ascii=False) + "\n")


def ett_kall(navn, url, budsjett, tidsgrense):
    """Gjør nøyaktig ett HTTP-forsøk og fører det i budsjettregnskapet, enten det lykkes eller ikke."""
    brukt = len(forsok_hittil())
    if brukt >= budsjett:
        raise Avvik(f"Budsjettet er brukt opp ({brukt} av {budsjett} kall). Henter ikke {navn}.")
    start = time.time()
    post = {"nr": brukt + 1, "navn": navn, "url": url, "startet": naa()}
    try:
        status, innhold = felles.hent(url, forsok=1, tidsgrense=tidsgrense)
    except felles.Hentefeil as e:
        post.update({"status": None, "feil": str(e)[:500], "sekunder": round(time.time() - start, 1)})
        logg_forsok(post)
        raise Avvik(f"Kall {post['nr']} ({navn}) feilet: {e}") from e
    post.update({"status": status, "byte": len(innhold), "sekunder": round(time.time() - start, 1)})
    logg_forsok(post)
    return status, innhold, post


# ---------- tolking av svaret ----------

def tolk(raa):
    """Sjekker grunnformatet og gir (hode, rader). Reiser Avvik når svaret ikke er en statistikkbank-CSV."""
    if not raa:
        raise Avvik("tomt svar")
    if raa[:2] in (b"\xff\xfe", b"\xfe\xff"):
        raise Avvik("svaret har BOM; ventet UTF-16LE uten BOM")
    if len(raa) % 2:
        raise Avvik("odde antall byte; ikke UTF-16")
    try:
        tekst = raa.decode("utf-16-le")
    except UnicodeDecodeError as e:
        raise Avvik(f"ikke gyldig UTF-16LE: {e}") from e
    linjer = tekst.split("\n")
    if not linjer[0].startswith("sep="):
        raise Avvik(f"første linje er ikke «sep=»: {linjer[0][:60]!r}")
    skille = linjer[0][4:].rstrip("\r") or "\t"
    if skille != "\t":
        raise Avvik(f"uventet skilletegn {skille!r}")
    innhold = [l.rstrip("\r") for l in linjer[1:]]
    while innhold and innhold[-1] == "":
        innhold.pop()
    if len(innhold) < 2:
        raise Avvik("ingen datarader")
    hode = innhold[0].split("\t")
    for k in PAAKREVD:
        if k not in hode:
            raise Avvik(f"kolonnen {k} mangler i hodet: {hode[:12]}")
    if len(set(hode)) != len(hode):
        dobbel = [k for k, n in Counter(hode).items() if n > 1]
        raise Avvik(f"kolonnenavn står flere ganger: {dobbel[:5]}")
    rader = [l.split("\t") for l in innhold[1:]]
    feil = [i for i, r in enumerate(rader) if len(r) != len(hode)]
    if feil:
        raise Avvik(f"{len(feil)} linjer har annet antall felt enn hodet ({len(hode)}), første er datalinje {feil[0] + 1}")
    return hode, rader


def nokler(hode, rader):
    """Rader samlet per nøkkel fagkode|nivå|kode. Kolonnen Organisasjonsnummer bærer radens egen kode på alle nivåer."""
    ni, oi = hode.index("EnhetNivaa"), hode.index("Organisasjonsnummer")
    fi = hode.index("Vurderingsfagkode") if "Vurderingsfagkode" in hode else None
    ut = {}
    for r in rader:
        ut.setdefault(f"{r[fi].strip() if fi is not None else ''}|{r[ni].strip()}|{r[oi].strip()}", []).append(r)
    return ut


def verdier(radliste, i):
    """Mengden ikke-tomme verdier i kolonne i for radene med samme nøkkel."""
    return {r[i] for r in radliste if r[i] != ""}


# ---------- kontroller ----------

def kontroller_kolonner(fil, hode):
    avvik, treff = [], {}
    data = [k for k in hode if k not in ID_KOLONNER]
    brudd = [k for k in data if k.endswith(".Brudd")]
    vanlige = [k for k in data if not k.endswith(".Brudd")]
    for b in brudd:
        if b[:-len(".Brudd")] not in vanlige:
            avvik.append(f"bruddkolonne uten hovedkolonne: {b}")
    monstre = [(re.compile(k["monster"]), k) for k in fil["kolonner"]]
    aarsnavn = set(fil["aar"].values())
    per = Counter()
    for navn in vanlige:
        m = [(rx.match(navn), k) for rx, k in monstre]
        m = [(x, k) for x, k in m if x]
        if len(m) != 1:
            avvik.append(f"kolonnen treffer {len(m)} mønstre: {navn}")
            continue
        aar = m[0][0].group("aar")
        if aar not in aarsnavn:
            avvik.append(f"kolonne for år som ikke er bedt om ({aar}): {navn}")
        per[(m[0][1]["tall"], aar)] += 1
        treff[navn] = {"tall": m[0][1]["tall"], **m[0][0].groupdict()}
    tillatt = {(t["tall"], t["aar"]): t for t in fil.get("tillatt_mangler", [])}
    mangler = []
    for k in fil["kolonner"]:
        for aar in sorted(aarsnavn):
            har, skal = per.get((k["tall"], aar), 0), k["per_aar"]
            if (k["tall"], aar) in tillatt:
                skal = tillatt[(k["tall"], aar)].get("per_aar", 0)
            if har != skal:
                mangler.append(f"{k['tall']} {aar}: {har} kolonner, ventet {skal}")
    avvik.extend(mangler)
    aar_sett = sorted({a for k in vanlige for a in AAR.findall(k)})
    return avvik, {"datakolonner": len(vanlige), "bruddkolonner": len(brudd), "aar_i_svaret": aar_sett, "treff": treff}


def kontroller_rader(fil, hode, rader):
    avvik = []
    ni, oi, nk = hode.index("EnhetNivaa"), hode.index("Organisasjonsnummer"), hode.index("Nasjonaltkode")
    fi = hode.index("Vurderingsfagkode") if "Vurderingsfagkode" in hode else None
    nivaa = Counter(r[ni] for r in rader)
    skoler = [r for r in rader if r[ni] == "4"]
    koder = Counter(r[oi].strip() for r in skoler)
    orgnr = [k for k in koder if ORGNR.match(k)]
    andre = [k for k in koder if not ORGNR.match(k)]
    lo, hi = fil["skolerader"]
    if not lo <= len(skoler) <= hi:
        avvik.append(f"{len(skoler)} skolerader, ventet mellom {lo} og {hi}")
    land = [r for r in rader if r[ni] == "1" and r[nk].strip() == "I"]
    fag = sorted({r[fi].strip() for r in rader}) if fi is not None else []
    ventet_land = len(fag) if fag else 1
    if len(land) != ventet_land:
        avvik.append(f"{len(land)} landsrader («I»), ventet {ventet_land}")
    if "fag" in fil and sorted(fil["fag"].values()) != fag:
        avvik.append(f"fagkoder i svaret {fag}, ventet {sorted(fil['fag'].values())}")
    # samme skole på flere rader: to ulike ikke-tomme verdier i samme kolonne skal ikke forekomme
    konflikt = 0
    datai = [i for i, k in enumerate(hode) if k not in ID_KOLONNER and not k.endswith(".Brudd")]
    flere = 0
    for n, rl in nokler(hode, rader).items():
        if n.split("|")[1] != "4" or len(rl) < 2:
            continue
        flere += 1
        if any(len(verdier(rl, i)) > 1 for i in datai):
            konflikt += 1
    if konflikt:
        avvik.append(f"{konflikt} skoler har to ulike verdier i samme kolonne på ulike rader")
    return avvik, {"rader": len(rader), "rader_per_nivaa": dict(sorted(nivaa.items())), "skolerader": len(skoler),
                   "unike_orgnr": len(orgnr), "koder_som_ikke_er_orgnr": len(andre),
                   "eksempel_andre_koder": sorted(andre)[:3], "orgnr_paa_flere_rader": flere,
                   "nasjonaltkoder": dict(Counter(r[nk].strip() for r in rader if r[ni] == "1")), "fagkoder": fag}


def bytt(navn, regler):
    for a, b in regler:
        navn = navn.replace(a, b)
    return navn


def kontroller_fasit(navn, hode, rader, raa):
    """Sammenligner med kontrollgrunnlaget fra kartleggingen. Gir (avvik, tall)."""
    if not FASIT.exists():
        return [], {"fasit": "finnes ikke; tallkontroll ikke gjort"}
    fasit = json.loads(FASIT.read_text(encoding="utf-8"))
    post = fasit["filer"].get(navn)
    if not post:
        return [], {"fasit": "ingen fasit for denne filen"}
    rot = Path(fasit["rot"])
    avvik, tall = [], {"csv": [], "stikkprover": {}}
    nye = nokler(hode, rader)
    indeks = {k: i for i, k in enumerate(hode)}
    for kilde in post["csv"]:
        sti = rot / kilde["sti"]
        res = {"kilde": kilde["sti"], "toveis": kilde["toveis"]}
        tall["csv"].append(res)
        if not sti.exists():
            res["status"] = "kontrollfilen finnes ikke lenger; ikke sammenlignet"
            continue
        fraa = sti.read_bytes()
        res["byteidentisk"] = hashlib.sha256(fraa).hexdigest() == hashlib.sha256(raa).hexdigest()
        fh, fr = tolk(fraa)
        if kilde.get("nasjonalt"):  # kontrollfilen har rader som uttrekket ikke skal ha (f.eks. Utlandet)
            ni = fh.index("Nasjonaltkode")
            fr = [r for r in fr if r[ni].strip() == kilde["nasjonalt"]]
            res["bare_nasjonaltkode"] = kilde["nasjonalt"]
        gamle = nokler(fh, fr)
        felles_kol = [(i, indeks[bytt(k, kilde["bytt"])]) for i, k in enumerate(fh)
                      if k not in ID_KOLONNER and bytt(k, kilde["bytt"]) in indeks]
        bare_fasit = [k for k in fh if k not in ID_KOLONNER and bytt(k, kilde["bytt"]) not in indeks]
        res.update({"kolonner_sammenlignet": len(felles_kol), "kolonner_bare_i_kontrollfilen": len(bare_fasit)})
        if not felles_kol:
            avvik.append(f"{kilde['sti']}: ingen felles kolonner, kontrollen er tom")
            continue
        sml = ulike = 0
        eks = []
        for n, rl in gamle.items():
            if n.split("|")[1] not in kilde["nivaaer"]:
                continue
            nl = nye.get(n, [])
            for gi, nyi in felles_kol:
                a, b = verdier(rl, gi), verdier(nl, nyi)
                if not a and kilde.get("bare_utfylte"):
                    continue  # kontrollfilen er kjent ufullstendig: tomt felt der sier ikke at tallet mangler
                sml += 1
                if a != b:
                    ulike += 1
                    if len(eks) < 8:
                        eks.append(f"{n} {hode[nyi]}: kontrollfil {sorted(a)} mot svar {sorted(b)}")
        ekstra = 0
        if kilde["toveis"]:
            fag_i_kontrollfilen = {n.split("|")[0] for n in gamle}
            for n, nl in nye.items():
                if n in gamle or n.split("|")[1] not in kilde["nivaaer"]:
                    continue
                if n.split("|")[0] not in fag_i_kontrollfilen:
                    continue  # kontrollfilen dekker bare ett fag; andre fag kan den ikke si noe om
                for _, nyi in felles_kol:
                    if verdier(nl, nyi):
                        ekstra += 1
                        if len(eks) < 8:
                            eks.append(f"{n} {hode[nyi]}: svar {sorted(verdier(nl, nyi))}, raden mangler i kontrollfilen")
        res.update({"celler_sammenlignet": sml, "ulike": ulike, "verdier_uten_rad_i_kontrollfilen": ekstra})
        if ulike or ekstra:
            avvik.append(f"{kilde['sti']}: {ulike} ulike celler og {ekstra} verdier uten rad i kontrollfilen. " + " | ".join(eks))
    sml = ulike = utenfor = 0
    eks, kilder = [], Counter()
    fag_i_svaret = {n.split("|")[0] for n in nye}
    for c in post["celler"]:
        i = indeks.get(c["kolonne"])
        if i is None or c["nokkel"].split("|")[0] not in fag_i_svaret:
            utenfor += 1  # stikkprøven gjelder et år, et mål eller et fag som uttrekket ikke ber om
            continue
        sml += 1
        kilder[c["kilde"]] += 1
        a, b = ({c["verdi"]} if c["verdi"] != "" else set()), verdier(nye.get(c["nokkel"], []), i)
        if a != b:
            ulike += 1
            if len(eks) < 8:
                eks.append(f"{c['kilde']} {c['nokkel']} ({c['navn']}) {c['kolonne']}: stikkprøve {sorted(a)} mot svar {sorted(b)}")
    tall["stikkprover"] = {"celler_sammenlignet": sml, "ulike": ulike, "celler_utenfor_uttrekket": utenfor,
                           "per_kilde": dict(kilder)}
    if ulike:
        avvik.append(f"stikkprøver: {ulike} av {sml} celler er ulike. " + " | ".join(eks))
    if not post["csv"] and sml == 0:
        avvik.append("ingen tall kunne kontrolleres mot kartleggingen")
    return avvik, tall


def kontroller(fil, raa):
    """Alle kontroller for ett svar. Gir en rapportpost med «godkjent» og listen «avvik»."""
    post = {"navn": fil["navn"], "kontrollert": naa(), "byte": len(raa), "sha256": hashlib.sha256(raa).hexdigest(), "avvik": []}
    try:
        hode, rader = tolk(raa)
    except Avvik as e:
        post["avvik"].append(f"format: {e}")
        post["godkjent"] = False
        return post
    a1, t1 = kontroller_kolonner(fil, hode)
    a2, t2 = kontroller_rader(fil, hode, rader)
    a3, t3 = kontroller_fasit(fil["navn"], hode, rader, raa)
    t1.pop("treff")
    post.update({"kolonner": len(hode), **t1, **t2, "mot_kartleggingen": t3})
    post["avvik"] = a1 + a2 + a3
    post["godkjent"] = not post["avvik"]
    return post


def skriv_rapport(post):
    rapport = json.loads(RAPPORT.read_text(encoding="utf-8")) if RAPPORT.exists() else {}
    rapport[post["navn"]] = post
    MAPPE.mkdir(parents=True, exist_ok=True)
    RAPPORT.write_text(json.dumps(rapport, ensure_ascii=False, indent=1), encoding="utf-8")


def vis(post):
    print(f"  {post['navn']}: {'GODKJENT' if post['godkjent'] else 'AVVIK'} | {post['byte']} byte"
          f" | skolerader {post.get('skolerader')} | unike orgnr {post.get('unike_orgnr')}"
          f" | datakolonner {post.get('datakolonner')} (+{post.get('bruddkolonner')} brudd) | år {post.get('aar_i_svaret')}")
    m = post.get("mot_kartleggingen", {})
    for c in m.get("csv", []):
        print(f"    mot {c['kilde']}: {c.get('celler_sammenlignet', 0)} celler i {c.get('kolonner_sammenlignet', 0)} kolonner,"
              f" {c.get('ulike', '-')} ulike, {c.get('verdier_uten_rad_i_kontrollfilen', '-')} uten rad"
              f"{', byteidentisk' if c.get('byteidentisk') else ''}{' | ' + c['status'] if 'status' in c else ''}")
    s = m.get("stikkprover")
    if s:
        print(f"    stikkprøver: {s['celler_sammenlignet']} celler, {s['ulike']} ulike ({s['celler_utenfor_uttrekket']} utenfor uttrekket)")
    if "fasit" in m:
        print("    ", m["fasit"])
    for a in post["avvik"]:
        print("    AVVIK:", a[:1500])


# ---------- kommandoer ----------

def hent_metadata(opp, budsjett):
    for m in opp.get("metadata", []):
        if felles.finnes(KILDE, m["navn"]):
            continue
        url = opp["base"] + m["endepunkt"]
        status, innhold, post = ett_kall(m["navn"], url, budsjett, 60)
        felles.lagre(KILDE, m["navn"], innhold, url, merknad=f"metadata; kall {post['nr']}; HTTP {status}")
        print(f"  kall {post['nr']}: {m['navn']} HTTP {status}, {len(innhold)} byte: {innhold[:300].decode('utf-8', 'replace')}")


def kjor(args):
    opp = les_oppsett()
    budsjett = min(args.budsjett or opp["budsjett_kall"], opp["budsjett_kall"])
    filer = opp["filer"]
    if args.bare:
        onsket = args.bare.split(",")
        ukjent = [n for n in onsket if n not in {f["navn"] for f in filer}]
        if ukjent:
            raise SystemExit(f"Ukjente filnavn: {ukjent}")
        filer = [f for f in filer if f["navn"] in onsket]
    print(f"Oppsett: {len(opp['filer'])} filer. Kall brukt hittil: {len(forsok_hittil())} av {budsjett}.")
    if args.hent:
        hent_metadata(opp, budsjett)
    gjort = 0
    for fil in filer:
        navn = fil["navn"]
        if felles.finnes(KILDE, navn):
            post = kontroller(fil, felles.les(KILDE, navn))
            post["hentet"] = "lagret fra før"
            skriv_rapport(post)
            vis(post)
            if not post["godkjent"] and args.hent:
                print("Stopper: et lagret svar har avvik. Rett oppsettet eller forkast svaret før flere kall gjøres.")
                return 2
            continue
        if not args.hent:
            print(f"  {navn}: ikke hentet. Kall: GET {adresse(opp, fil)}")
            continue
        if args.maks is not None and gjort >= args.maks:
            print(f"Stopper: --maks {args.maks} er nådd.")
            return 0
        url = adresse(opp, fil)
        try:
            status, innhold, f = ett_kall(navn, url, budsjett, fil.get("tidsgrense", 300))
        except Avvik as e:
            print("Stopper:", e)
            return 2
        gjort += 1
        print(f"  kall {f['nr']}: {navn} HTTP {status}, {len(innhold)} byte, {f['sekunder']} s")
        try:
            if status != 200:
                raise Avvik(f"HTTP {status}")
            tolk(innhold)
        except Avvik as e:
            vrak = f"avvik/{navn}_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
            felles.lagre(KILDE, vrak, innhold, url, merknad=f"FORKASTET, kall {f['nr']}: {e}")
            print(f"Stopper: svaret for {navn} er ikke en gyldig CSV ({e}). Lagret urørt som {vrak}.")
            return 2
        felles.lagre(KILDE, navn, innhold, url, merknad=f"kall {f['nr']}; HTTP {status}; {fil['rapport']}; {fil['innhold']}")
        post = kontroller(fil, innhold)
        post["hentet"] = f["startet"]
        post["kall_nr"] = f["nr"]
        post["sekunder"] = f["sekunder"]
        skriv_rapport(post)
        vis(post)
        if not post["godkjent"]:
            print("Stopper: svaret er lagret, men har avvik. Ingen flere kall før det er avklart.")
            return 2
    print(f"Ferdig. Kall brukt i alt: {len(forsok_hittil())} av {budsjett}.")
    return 0


def prov(navn, sti):
    opp = les_oppsett()
    fil = next(f for f in opp["filer"] if f["navn"] == navn)
    raa = Path(sti).read_bytes()
    if sti.endswith(".gz"):
        raa = gzip.decompress(raa)
    post = kontroller(fil, raa)
    vis(post)
    return 0 if post["godkjent"] else 2


def forkast(navn, grunn):
    if not felles.finnes(KILDE, navn):
        raise SystemExit(f"{navn} er ikke lagret")
    raa = felles.les(KILDE, navn)
    vrak = f"avvik/{navn}_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
    felles.lagre(KILDE, vrak, raa, "(flyttet lokalt, ikke hentet på nytt)", merknad=f"FORKASTET: {grunn}. Opprinnelig fil: {navn}.gz")
    (MAPPE / (navn + ".gz")).unlink()
    print(f"{navn} er flyttet til {vrak}. Grunn: {grunn}")
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--hent", action="store_true", help="gjør nettkall (uten denne gjøres ingen)")
    p.add_argument("--bare", help="kommadelt liste med filnavn fra oppsettet")
    p.add_argument("--maks", type=int, help="høyeste antall datakall i denne kjøringen")
    p.add_argument("--budsjett", type=int, help="lavere tak enn oppsettets budsjett_kall")
    p.add_argument("--prov", nargs=2, metavar=("NAVN", "FIL"), help="kontroller en lokal fil mot oppsettet for NAVN")
    p.add_argument("--forkast", metavar="NAVN", help="flytt et lagret svar til avvik/")
    p.add_argument("--grunn", default="", help="begrunnelse for --forkast")
    a = p.parse_args()
    if a.prov:
        return prov(*a.prov)
    if a.forkast:
        return forkast(a.forkast, a.grunn)
    return kjor(a)


if __name__ == "__main__":
    sys.exit(main())
