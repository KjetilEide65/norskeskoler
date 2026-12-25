#!/usr/bin/env python3
"""Henter Elevundersøkelsen fra Udirs dokumenterte Eksport-API v2 og lagrer svarene urørt.

Kilde:  https://api.statistikkbanken.udir.no/api/rest/v2/Eksport  (NLOD)
Lagres: raadata/eu/<grunnskole|vgs>/...  og føres i raadata/eu/manifest.jsonl

Utsnitt (det samme som dagens verktøy i elevundersokelsen/hent_data.py bruker):
  alle skoleår kilden har, alle kjønn samlet, alle eierformer samlet, hvert trinn for seg,
  alle skoler, kommuner (grunnskole), fylker og hele landet. For videregående hentes
  utdanningsprogram samlet og delt i studieforberedende og yrkesfaglig. Deltakelsestabellen
  hentes uten filter på kjønn og eierform.

Tabeller: grunnskole 148 (indikator), 150 (mobbing), 151 (deltakelse)
          videregående 152 (indikator), 154 (mobbing), 243 (deltakelse)

Bruk:
  python3 -I hent/hent_elevundersokelsen.py                  henter alt som mangler
  python3 -I hent/hent_elevundersokelsen.py --nivaa vgs      bare videregående
  python3 -I hent/hent_elevundersokelsen.py --bare-plan      bare tabelliste, filterverdier og sidetall
  python3 -I hent/hent_elevundersokelsen.py --kontroll       ingen nettkall; teller rader i lagrede sider

Skriptet kan avbrytes og startes på nytt. En side regnes som hentet først når den står i
manifestet; sider som alt er hentet, hoppes over. Alle nettkall går gjennom felles.hent(), så
pausen per vert holdes også når flere skript kjører samtidig.

HVA KOLONNENE INNEHOLDER
Målt på hele uttrekket 25.12.2026 (kildens OppdatertDatoTid 16.12.2026, 3 855 031 rader).
Svarene er UTF-16 little endian uten byterekkefølgemerke, semikolondelt, én hodelinje per side.

Felles for alle tabellene
  EnhetNivaa           1 = land, 2 = fylke. Grunnskole: 3 = kommune, 4 = skole. Videregående: 3 = skole.
  Nasjonaltkode        I = hele landet, U = norske skoler i utlandet. U har egne samlerader på
                       «lands»-nivå (Organisasjonsnummer U), fylke 25 og kommune 2599. De er ikke
                       landstall og må holdes utenfor.
  Organisasjonsnummer  Skolens organisasjonsnummer på skolerader (U-nummer for skoler i utlandet).
                       På samlerader står enhetens egen kode her: kommunenummer, fylkesnummer, I eller U.
  Fylkekode, Kommunekode  Kodene kilden bruker for skoleåret. 2021-22 og 2022-23 har de gamle fylkene
                       30, 38 og 54 og 114 gamle kommunenumre; fra 2023-24 brukes dagens koder.
                       00 og 0000 er samlerader, 25 og 2599 er utlandet, 2100 er Svalbard.
  TrinnKode            5–10 i grunnskolen, 1–3 (Vg1–Vg3) i videregående. Ingen rad for alle trinn samlet.
  Eierformkode, KjoennKode  Bare filterverdien (-10 alle eierformer, A alle kjønn), unntatt i
                       deltakelsestabellen (se under).
  UtdanningstypeKode   Bare videregående: Alle, SFB (studieforberedende) eller YRK (yrkesfaglig).
  Sidenummer           Siden raden kom på.
  RaderSide            Sidestørrelsen det ble bedt om, ikke antall rader i svaret.
  RaderTotalt          Antall rader i hele uttrekket (samme tall som sideData oppgir).

Indikatortabellen (148 grunnskole, 152 videregående)
  SpoersmaalNivaa      1 = indikator (spørsmålsteksten er «Alle spørsmål»), 2 = enkeltspørsmål.
  Score                Gjennomsnitt på skalaen 1–5, desimalkomma.
  Standardavvik        Standardavviket for svarene, desimalkomma.
  AntallBesvart        Antall elever som har svart. Mellomrom som tusenskille.
  AndelSvaralternativ1–5 og AntallBesvartSvaralternativ1–5  Bare utfylt for enkeltspørsmål.
  Skjerming            «*» står i Score, Standardavvik og AntallBesvart samtidig, på en rad som finnes.
                       Antall svar er altså skjermet sammen med verdien. Sjeldnere mønstre for
                       Score/Standardavvik/AntallBesvart: */tom/*, tom/tom/*, tom/tom/tall (nesten
                       alltid 0 svar) og tall/tom/tall.

Mobbetabellen (150 grunnskole, 154 videregående)
  SpoersmaalNivaa      1 = samlet («Mobbing på skolen», Alle spørsmål), 2 = tre enkeltspørsmål
                       (mobbet av andre elever, digitalt, av voksne på skolen).
  AndelMobbet          Prosent av elevene som oppgir mobbing, desimalkomma, «*» når skjermet.
  AntallBesvart        IKKE antall svar. Kolonnen er antall elever som oppgir mobbing. Kontrollert på
                       alle samlede rader der begge tallene finnes (26 525 i grunnskolen, 10 610 i
                       videregående): AntallBesvart delt på antall svar på Trivsel i indikatortabellen
                       (samme enhet, trinn, program og år) treffer AndelMobbet innen 0,5 prosentpoeng i
                       26 141 og 10 600 av radene, og AntallBesvart er aldri større enn antall svar.
                       Eksempel, landet 8. trinn 2026-27: 4 239 av 48 090 svar = 8,8 %. På skolenivå
                       er medianen 6 (grunnskole) og 5 (videregående), og tallet står også på en del
                       rader der andelen er skjermet. Antall svar for mobbing må hentes fra
                       indikatortabellen, og denne kolonnen bør ikke føres videre for navngitte skoler.
  NB                   I kildens tabelliste heter 154 «EUV - Tema» og 153 «EUV - Mobbing», men det er
                       154 som inneholder mobbetallene (AndelMobbet).

Deltakelsestabellen (151 grunnskole, 243 videregående)
  AndelDeltatt         Prosent av elevene som deltok, desimalkomma. Tabellen har ingen antall, verken
                       inviterte eller svar, og ingen skjerming.
  Eierformkode         Hver skole har én rad for alle eierformer (-10) og én for sin egen eierform
                       (3 offentlig, 4 privat). Det er slik skolens eierform kan leses ut.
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

KILDE = "eu"
BASE = "https://api.statistikkbanken.udir.no/api/rest/v2/Eksport"
SAMLET = "KjoennID(-10)_EierformID(-10)"
# Tabell-ID -> filter (i tillegg til skoleår). Deltakelsestabellen hentes uten filter på
# eierform, fordi den også brukes til å finne skolens eierform.
NIVAAER = {
    "vgs": {
        152: SAMLET + "_ProgramomraadeID(-10_-12_-13)",   # indikatorer og enkeltspørsmål
        154: SAMLET + "_ProgramomraadeID(-10_-12_-13)",   # mobbing
        243: "",                                          # deltakelse
    },
    "grunnskole": {
        148: SAMLET,   # indikatorer og enkeltspørsmål
        150: SAMLET,   # mobbing
        151: "",       # deltakelse
    },
}
CSV = 5   # format=5 gir semikolonseparert CSV i UTF-16
# NB: APIet blar bare riktig når antallRader er lik den sidestørrelsen det selv oppgir
# (CSVMaksRaderPrSide). Med andre verdier returnerer det side 2 om igjen for side 3 og utover.
# Derfor kontrolleres kolonnen Sidenummer i hvert svar før siden godtas.

FEILLOGG = felles.RAA / KILDE / "feilforsok.jsonl"


def naa():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def kall(url, forsok=8):
    """Ett nettkall gjennom felles.hent(). Hvert mislykket forsøk føres i feilforsok.jsonl,
    slik at antall kall kan telles nøyaktig (manifestlinjer + feilforsøk)."""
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


def dekod(data):
    """Svarene er UTF-16 (little endian), med eller uten byterekkefølgemerke."""
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16")
    return data.decode("utf-16-le")


def filtertekst(tid, filt):
    return "_".join(d for d in (f"TidID({tid})", filt) if d)


class Lager:
    """Holder rede på hva som står i manifestet, så hentingen kan gjenopptas."""

    def __init__(self):
        self.poster = {}
        for p in felles.manifest(KILDE):
            self.poster[p["fil"]] = p

    def har(self, navn):
        return (f"{KILDE}/{navn}.gz" in self.poster) and felles.finnes(KILDE, navn)

    def lagre(self, navn, data, url, merknad=""):
        felles.lagre(KILDE, navn, data, url, merknad=merknad)
        self.poster[f"{KILDE}/{navn}.gz"] = {"fil": f"{KILDE}/{navn}.gz"}

    def json(self, navn, url, merknad="", paa_nytt=False):
        """Henter et lite JSON-svar (eller leser det lagrede) og returnerer det tolket."""
        if paa_nytt or not self.har(navn):
            data = kall(url)
            self.lagre(navn, data, url, merknad)
        return json.loads(felles.les(KILDE, navn).decode("utf-8-sig"))


def les_side(data):
    """Returnerer (kolonner, rader som tekstlinjer) for et sidesvar."""
    linjer = dekod(data).splitlines()
    if not linjer:
        return [], []
    return linjer[0].split(";"), linjer[1:]


def hent_side(lager, nivaa, tabell, tid, side, filt, storrelse, ventet):
    navn = f"{nivaa}/{tabell}_{tid}_{side:03d}.csv"
    if lager.har(navn):
        return 0
    url = (f"{BASE}/{tabell}/data?filter={filtertekst(tid, filt)}&format={CSV}"
           f"&sideNummer={side}&antallRader={storrelse}")
    for nr in range(1, 6):
        data = kall(url)
        kol, rader = les_side(data)
        grunn = ""
        if not rader or "Sidenummer" not in kol:
            grunn = "tomt svar eller ukjent hode"
        else:
            forste = rader[0].split(";")
            if forste[kol.index("Sidenummer")] != str(side):
                grunn = f"fikk side {forste[kol.index('Sidenummer')]}, ba om {side}"
            elif "RaderTotalt" in kol and forste[kol.index("RaderTotalt")] != str(ventet):
                grunn = f"RaderTotalt {forste[kol.index('RaderTotalt')]} er ulikt sideData {ventet}"
        if not grunn:
            lager.lagre(navn, data, url, merknad=f"tabell {tabell}, TidID {tid}, side {side}, {len(rader)} rader")
            print(f"  {navn}: {len(rader)} rader, {len(data)} byte", flush=True)
            return 1
        # Svaret lagres likevel urørt, under avvist/, så manifestet viser alle kall.
        lager.lagre(f"{nivaa}/avvist/{tabell}_{tid}_{side:03d}_forsok{nr}_{int(time.time())}.csv", data, url,
                    merknad="AVVIST: " + grunn)
        print(f"  {navn}: avvist ({grunn}), forsøk {nr}", flush=True)
        time.sleep(5)
    raise RuntimeError(f"Fikk ikke riktig side for {url}")


def planlegg(lager, nivaaer, stempel):
    """Tabelliste, filterverdier og sidetall. Returnerer (plan, eksporter)."""
    eksporter = lager.json(f"eksporter_{stempel}.json", BASE, "tabelliste med OppdatertDatoTid, ved start")
    oppdatert = {e["EksportID"]: e.get("OppdatertDatoTid") for e in eksporter}
    plan = []
    for nivaa in nivaaer:
        for tabell, filt in NIVAAER[nivaa].items():
            # En ny kildeversjon midt i en henting ville gitt sider fra to versjoner. Da stoppes det.
            vnavn = f"{nivaa}/kildeversjon_{tabell}.json"
            if felles.finnes(KILDE, vnavn):
                forrige = json.loads(felles.les(KILDE, vnavn))["OppdatertDatoTid"]
                if forrige != oppdatert.get(tabell):
                    raise SystemExit(f"STOPP: tabell {tabell} er oppdatert i kilden ({forrige} -> "
                                     f"{oppdatert.get(tabell)}). Flytt raadata/eu til side og hent alt på nytt.")
            else:
                # Egen notatfil (ikke et nettsvar): hvilken kildeversjon sidene i denne mappen hører til.
                sti = felles.RAA / KILDE / (vnavn + ".gz")
                sti.parent.mkdir(parents=True, exist_ok=True)
                with gzip.open(sti, "wb") as f:
                    f.write(json.dumps({"EksportID": tabell, "OppdatertDatoTid": oppdatert.get(tabell),
                                        "notert": naa()}).encode("utf-8"))
            fv = lager.json(f"{nivaa}/filterverdier_{tabell}.json", f"{BASE}/{tabell}/filterVerdier",
                            f"filterverdier for tabell {tabell}")
            for t in fv["TidID"]:
                tid = t["id"]
                sd = lager.json(f"{nivaa}/sidedata_{tabell}_{tid}.json",
                                f"{BASE}/{tabell}/sideData?filter={filtertekst(tid, filt)}&antallRader=10000",
                                f"sidetall for tabell {tabell}, {t['navn']}")[0]
                plan.append({"nivaa": nivaa, "tabell": tabell, "tid": tid, "aar": t["navn"], "filter": filt,
                             "antall": sd["Antall"], "sider": sd["CSVSider"], "storrelse": sd["CSVMaksRaderPrSide"]})
                print(f"tabell {tabell}, {t['navn']}: {sd['Antall']} rader, {sd['CSVSider']} sider "
                      f"à {sd['CSVMaksRaderPrSide']}", flush=True)
    return plan, eksporter


def kontroller(plan):
    """Teller rader i de lagrede sidene mot antallet APIet oppgir. Ingen nettkall."""
    ok, rapport = True, []
    for p in plan:
        funnet, unike, sider_funnet, feil_side = 0, set(), 0, 0
        for side in range(1, p["sider"] + 1):
            navn = f"{p['nivaa']}/{p['tabell']}_{p['tid']}_{side:03d}.csv"
            if not felles.finnes(KILDE, navn):
                continue
            sider_funnet += 1
            kol, rader = les_side(felles.les(KILDE, navn))
            i_side = kol.index("Sidenummer")
            n_meta = len(kol) - i_side   # Sidenummer, RaderSide, RaderTotalt står sist
            for r in rader:
                deler = r.split(";")
                if deler[i_side] != str(side):
                    feil_side += 1
                unike.add(hashlib.blake2b(";".join(deler[:-n_meta]).encode("utf-8"), digest_size=12).digest())
            funnet += len(rader)
        like = funnet - len(unike)
        status = "ok"
        if sider_funnet != p["sider"]:
            status = "mangler sider"
        elif funnet != p["antall"] or feil_side:
            status = "AVVIK"
        if status != "ok":
            ok = False
        rapport.append({"nivaa": p["nivaa"], "tabell": p["tabell"], "tid": p["tid"], "aar": p["aar"],
                        "ventet_rader": p["antall"], "funnet_rader": funnet, "like_rader_i_kilden": like,
                        "sider": p["sider"], "sider_funnet": sider_funnet, "rader_med_feil_sidenummer": feil_side,
                        "status": status})
        print(f"kontroll {p['nivaa']} {p['tabell']} {p['aar']}: {funnet} av {p['antall']} rader, "
              f"{sider_funnet} av {p['sider']} sider, {like} like rader – {status}", flush=True)
    return ok, rapport


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--nivaa", choices=["vgs", "grunnskole", "begge"], default="begge")
    p.add_argument("--bare-plan", action="store_true")
    p.add_argument("--kontroll", action="store_true", help="ingen nye sidekall; bare telling av lagrede sider")
    p.add_argument("--rapport", type=Path, help="skriv kontrollresultatet som JSON hit")
    a = p.parse_args()
    nivaaer = ["vgs", "grunnskole"] if a.nivaa == "begge" else [a.nivaa]

    lager = Lager()
    stempel = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    if a.kontroll:
        # Bruker lagrede svar; planen bygges uten nye kall når alt alt er hentet.
        eksisterende = sorted((felles.RAA / KILDE).glob("eksporter_*.json.gz"))
        if not eksisterende:
            raise SystemExit("Ingenting er hentet ennå.")
        stempel = eksisterende[0].name[len("eksporter_"):-len(".json.gz")]
    plan, eksporter = planlegg(lager, nivaaer, stempel)
    print(f"I alt {sum(x['antall'] for x in plan)} rader på {sum(x['sider'] for x in plan)} sider.", flush=True)
    if a.bare_plan:
        return

    if not a.kontroll:
        nye = 0
        for x in plan:
            for side in range(1, x["sider"] + 1):
                nye += hent_side(lager, x["nivaa"], x["tabell"], x["tid"], side, x["filter"], x["storrelse"], x["antall"])
        print(f"Hentet {nye} nye sider.", flush=True)
        # Tabellisten hentes en gang til, for å se om kilden ble oppdatert mens hentingen gikk.
        slutt = lager.json(f"eksporter_{stempel}_slutt.json", BASE, "tabelliste med OppdatertDatoTid, ved slutt",
                           paa_nytt=True)
        foer = {e["EksportID"]: e.get("OppdatertDatoTid") for e in eksporter}
        for e in slutt:
            if e["EksportID"] in foer and foer[e["EksportID"]] != e.get("OppdatertDatoTid"):
                print(f"ADVARSEL: tabell {e['EksportID']} ble oppdatert i kilden under hentingen "
                      f"({foer[e['EksportID']]} -> {e.get('OppdatertDatoTid')}).", flush=True)

    ok, rapport = kontroller(plan)
    if a.rapport:
        a.rapport.parent.mkdir(parents=True, exist_ok=True)
        a.rapport.write_text(json.dumps({"kontrollert": naa(), "ok": ok, "tabeller": rapport,
                                         "eksporter": eksporter}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("Ferdig." if ok else "Ferdig, men med avvik.", flush=True)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
