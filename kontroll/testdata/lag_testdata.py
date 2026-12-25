"""Lager de konstruerte testfilene i denne mappen.

    python3 -I kontroll/testdata/lag_testdata.py

Filene har samme format som svarene fra Udirs statistikkbank: UTF-16LE uten BOM, første linje
«sep=<tab>», tabulatordelt, pakket med gzip. Alle enheter, navn og tall er oppdiktet.
Organisasjonsnumrene 900000001–900000004 og fylkene 90 og 91 finnes ikke.

Hver fil gjenskaper feller som er sett i de ekte filene. Testene i kontroll/test_udircsv.py
og kontroll/test_mellom.py leser filene, og én test kontrollerer at filene på disk er de
samme som dette skriptet lager.
"""
import gzip
from pathlib import Path

MAPPE = Path(__file__).resolve().parent

# Nøkkelkolonner slik grunnskolefilene har dem.
NOKLER = ["EnhetNivaa", "Nasjonaltkode", "Fylkekode", "Kommunekode", "Organisasjonsnummer",
          "Nasjonalt", "Fylke", "Kommune", "EnhetNavn"]

E_ALT = "Elever ved skolen.2025-26.Alle eierformer.Alle trinn.Alle trinn.Alle kjønn.Antall"
E_1 = "Elever ved skolen.2025-26.Alle eierformer.1.-4. årstrinn.1. årstrinn.Alle kjønn.Antall"
GSP_BRUDD = "2025-26.Alle eierformer.Alle kjønn.Grunnskolepoeng.Brudd"
GSP = "2025-26.Alle eierformer.Alle kjønn.Grunnskolepoeng"
GSP_N = "2025-26.Alle eierformer.Alle kjønn.Antall elever"
GSP_FJOR = "2024-25.Alle eierformer.Alle kjønn.Grunnskolepoeng"
GSP_FJOR_N = "2024-25.Alle eierformer.Alle kjønn.Antall elever"
BIDRAG = "2024+2025.Offentlig skole.Skolebidrag.Skolebidrag"
# Kilden har mellomrom foran punktumet og sist i navnet på denne kolonnen.
FORVENTET = "2024+2025.Offentlig skole.Forventede karakterpoeng .Forventede karakterpoeng "
TETTHET = "Lærertetthet (gruppestørrelse 1).2025-26.Alle trinn.Alle eierformer.Verdi"
STUDIEPOENG = ("2025-26.1.-7. årstrinn.Norsk 1.-7. tr. - Oppfyller krav (minst 30 stp.)"
               ".Alle eierformer.Antall lærere")
VERDIER = [E_ALT, E_1, GSP_BRUDD, GSP, GSP_N, GSP_FJOR, GSP_FJOR_N, BIDRAG, FORVENTET, TETTHET, STUDIEPOENG]

HARDT = "\u00a0"       # hardt mellomrom
SMALT = "\u202f"       # smalt hardt mellomrom

LANDET = ["1", "I", "00", "0000", "I", "Hele landet", "Alle fylker", "Alle kommuner", "Alle skoler"]
FYLKE_NY = ["2", "I", "91", "0000", "91", "Hele landet", "Eksempelfylke", "Alle kommuner", "Alle skoler"]
FYLKE_GAMMEL = ["2", "I", "90", "0000", "90", "Hele landet", "Gammelfylke (2020 - 2023)", "Alle kommuner", "Alle skoler"]


def skole(orgnr, navn, gammel=False, kommune="9101"):
    """Nøkkelfeltene for en skolerad, under dagens fylke og kommune eller under de gamle."""
    if gammel:
        return ["4", "I", "90", "9001", orgnr, "Hele landet", "Gammelfylke (2020 - 2023)", "Gammelby (2020 - 2023)", navn]
    return ["4", "I", "91", kommune, orgnr, "Hele landet", "Eksempelfylke", "Eksempelby", navn]


def tabell(hode_nokler, verdikolonner, rader):
    """rader er (nøkkelfelt, {kolonnenavn: celle}). Celler som ikke er nevnt, er tomme."""
    hode = hode_nokler + verdikolonner
    linjer = [hode]
    for nokkelfelt, celler in rader:
        ukjente = set(celler) - set(verdikolonner)
        assert not ukjente, ukjente
        linjer.append(nokkelfelt + [celler.get(k, "") for k in verdikolonner])
    return linjer


def kod(linjer, linjeskift="\n", bom=False):
    """Koder en tabell slik statistikkbanken leverer den."""
    tekst = "sep=\t" + linjeskift + "".join("\t".join(felt) + linjeskift for felt in linjer)
    return (b"\xff\xfe" if bom else b"") + tekst.encode("utf-16-le")


def feller():
    """Hovedfilen: tallformer, skjerming, tomme celler, bruddtekst, doble rader og sentral rad.

    Elever i alt: 1 200 + 345 + 10 800 i de tre skolene med tall, pluss 55 på den sentrale
    raden, er lik landstallet 12 400. Summerer man rå skolerader, får man 13 545.
    """
    return tabell(NOKLER, VERDIER, [
        (LANDET, {E_ALT: "12 400", E_1: "1 540", GSP: "42,4", GSP_N: "1 320", GSP_FJOR: "41,9",
                  GSP_FJOR_N: "1 250", BIDRAG: "0,0", FORVENTET: "42,3", TETTHET: "12,48", STUDIEPOENG: "1 234"}),
        # Tusenskille med hardt og smalt hardt mellomrom, og en bruddtekst.
        (FYLKE_NY, {E_ALT: f"12{HARDT}400", E_1: f"1{SMALT}540", GSP: "42,4", GSP_N: "1 320",
                    GSP_BRUDD: "Eksempelfylke er resultatet av en oppdeling og har derfor ikke tall for tidligere årganger"}),
        # Eldre fylkeskode beholdes slik kilden skriver den.
        (FYLKE_GAMMEL, {GSP_FJOR: "41,9", GSP_FJOR_N: "1 250"}),
        (["3", "I", "91", "9101", "9101", "Hele landet", "Eksempelfylke", "Eksempelby", "Alle skoler"],
         {E_ALT: "12 055", E_1: "1 500", GSP: "42,0", GSP_N: "1 309"}),
        # Samme kommune under to fylker (som Svalbard i de ekte filene): radene utfyller hverandre.
        (["3", "I", "91", "9102", "9102", "Hele landet", "Eksempelfylke", "Nabobygd", "Alle skoler"],
         {E_ALT: "345", E_1: "40", GSP: "*", GSP_N: "*"}),
        (["3", "I", "90", "9102", "9102", "Hele landet", "Gammelfylke (2020 - 2023)", "Nabobygd", "Alle skoler"],
         {GSP_FJOR: "*", GSP_FJOR_N: "*"}),
        # Skole A på to rader: like verdier for 2025-26, og 2024-25 bare på den gamle raden.
        (skole("900000001", "Eksempel skole "),
         {E_ALT: "1 200", E_1: "150", GSP_BRUDD: "Eksamen var avlyst. Tallet bygger bare på standpunkt.",
          GSP: "47,1", GSP_N: "229", BIDRAG: "-  0,5", FORVENTET: "41,7", TETTHET: "16,25", STUDIEPOENG: "24"}),
        (skole("900000001", "Eksempel skole", gammel=True),
         {E_ALT: "1 200", E_1: "150", GSP: "47,1", GSP_N: "229", GSP_FJOR: "46,0", GSP_FJOR_N: "210", BIDRAG: "-  0,5"}),
        # Skole B: skjermet, uttrykt null og negativt tall.
        (skole("900000002", "Liten skole", kommune="9102"),
         {E_ALT: "345", E_1: "40", GSP: "*", GSP_N: "*", BIDRAG: "0,3", FORVENTET: "40,0",
          TETTHET: "-  40,94", STUDIEPOENG: "0"}),
        # Skole C: tusenskille og desimaler i samme tall, og rader som utfyller hverandre.
        (skole("900000003", "Stor skole"),
         {E_ALT: "10 800", E_1: "1 350", GSP: "41,0", GSP_N: "1 080", BIDRAG: "-  1,2",
          TETTHET: "2 178,53", STUDIEPOENG: "210"}),
        (skole("900000003", "Stor skole", gammel=True), {GSP_FJOR: "40,5", GSP_FJOR_N: "1 000"}),
        # Skole D har rad, men ingen tall.
        (skole("900000004", "Tom skole"), {}),
        # Sentral rad: ikke en skole, men tallet inngår i landstallet.
        (skole("900000009S", " Eksempelby kommune (SENTRALT)"), {E_ALT: "55"}),
    ])


def liten(celler_a, celler_a2=None, verdikolonner=(E_ALT, GSP)):
    """En liten tabell med landet og skole A, eventuelt på to rader."""
    rader = [(LANDET, {E_ALT: "1 200"}), (skole("900000001", "Eksempel skole"), celler_a)]
    if celler_a2 is not None:
        rader.append((skole("900000001", "Eksempel skole", gammel=True), celler_a2))
    return tabell(NOKLER, list(verdikolonner), rader)


FAGNOKLER = ["EnhetNivaa", "Vurderingsfagkode", "Nasjonaltkode", "Fylkekode", "Kommunekode",
             "Organisasjonsnummer", "Vurderingsfagnavn", "Nasjonalt", "Fylke", "Kommune", "EnhetNavn"]
STP_22 = "2021-22.Standpunkt.Alle eierformer.Alle kjønn.Snittkarakter"
STP_22_N = "2021-22.Standpunkt.Alle eierformer.Alle kjønn.Antall elever"
STP_23 = "2022-23.Standpunkt.Alle eierformer.Alle kjønn.Snittkarakter"
STP_23_N = "2022-23.Standpunkt.Alle eierformer.Alle kjønn.Antall elever"
EKS_23 = "2022-23.Skriftlig eksamen.Alle eierformer.Alle kjønn.Snittkarakter"
EKS_23_N = "2022-23.Skriftlig eksamen.Alle eierformer.Alle kjønn.Antall elever"
# Kolonnene for skriftlig eksamen 2021-22 mangler helt, som i den ekte filen.
EKS_22 = "2021-22.Skriftlig eksamen.Alle eierformer.Alle kjønn.Snittkarakter"


def fagrad(nivaa, kode, fag, fagnavn, orgnr, navn, gammel=False):
    if nivaa in ("0", "1"):
        return [nivaa, fag, kode, "00", "0000", kode, fagnavn, "Hele landet", "Alle fylker", "Alle kommuner", "Alle skoler"]
    fylke, kommune = ("90", "9001") if gammel else ("91", "9101")
    return [nivaa, fag, "I", fylke, kommune, orgnr, fagnavn, "Hele landet", "Fylke", "Kommune", navn]


def fag_grunnskole():
    """Karakterfil: fag som egen radnøkkel, fagrad på nivå 0, og en kolonne som mangler.

    Skole A har én rad per fag med ulike tall. De skal ikke slås sammen på tvers av fag.
    I engelsk står skolen på to rader som utfyller hverandre.
    """
    eng, mat = "Engelsk 10. årstrinn", "Matematikk 10. årstrinn"
    return tabell(FAGNOKLER, [STP_22, STP_22_N, STP_23, STP_23_N, EKS_23, EKS_23_N], [
        (fagrad("0", "Alle", "ENG0030", eng, "", ""), {STP_22: "4,3", STP_22_N: "59 424", STP_23: "4,2", STP_23_N: "59 054", EKS_23: "3,7", EKS_23_N: "20 468"}),
        (fagrad("1", "I", "ENG0030", eng, "", ""), {STP_22: "4,3", STP_22_N: "59 424", STP_23: "4,2", STP_23_N: "59 054", EKS_23: "3,7", EKS_23_N: "20 468"}),
        (fagrad("4", "", "ENG0030", eng, "900000001", "Eksempel skole"), {STP_23: "4,5", STP_23_N: "60", EKS_23: "", EKS_23_N: ""}),
        (fagrad("4", "", "ENG0030", eng, "900000001", "Eksempel skole", gammel=True), {STP_22: "4,4", STP_22_N: "58"}),
        (fagrad("0", "Alle", "MAT0015", mat, "", ""), {STP_22: "3,8", STP_22_N: "58 968", STP_23: "3,7", STP_23_N: "58 608", EKS_23: "3,5", EKS_23_N: "18 695"}),
        (fagrad("1", "I", "MAT0015", mat, "", ""), {STP_22: "3,8", STP_22_N: "58 968", STP_23: "3,7", STP_23_N: "58 608", EKS_23: "3,5", EKS_23_N: "18 695"}),
        (fagrad("4", "", "MAT0015", mat, "900000001", "Eksempel skole"), {STP_22: "3,9", STP_22_N: "57", STP_23: "3,6", STP_23_N: "61", EKS_23: "*", EKS_23_N: "*"}),
    ])


VGS_NOKLER = ["EnhetNivaa", "Nasjonaltkode", "Fylkekode", "Organisasjonsnummer", "Nasjonalt", "Fylke", "EnhetNavn"]
VGS_ALLE = "2025-26.Alle trinn.Alle eierformer.Alle kjønn.Antall elever"
VGS_VG1 = "2025-26.Vg1.Alle eierformer.Alle kjønn.Antall elever"
VGS_VG3 = "2025-26.Vg3.Alle eierformer.Alle kjønn.Antall elever"


def vgs():
    """Videregående: ingen kommunekolonne, så nivå 3 er skole. Kolonnene for Vg1 og Vg2 mangler."""
    return tabell(VGS_NOKLER, [VGS_ALLE, VGS_VG3], [
        (["1", "I", "", "I", "Hele landet", "Alle fylker", "Alle skoler"], {VGS_ALLE: "1 500", VGS_VG3: "1 500"}),
        (["2", "I", "91", "91", "Hele landet", "Eksempelfylke", "Alle skoler"], {VGS_ALLE: "1 500", VGS_VG3: "1 500"}),
        (["2", "I", "90", "90", "Hele landet", "Gammelfylke (2020 - 2023)", "Alle skoler"], {}),
        (["3", "I", "91", "900000001", "Hele landet", "Eksempelfylke", "Eksempel videregående skole "], {VGS_ALLE: "1 100", VGS_VG3: "1 100"}),
        (["3", "I", "90", "900000001", "Hele landet", "Gammelfylke (2020 - 2023)", "Eksempel videregående skole"], {VGS_ALLE: "1 100", VGS_VG3: "1 100"}),
        (["3", "I", "91", "900000002", "Hele landet", "Eksempelfylke", "Liten videregående skole"], {VGS_ALLE: "400", VGS_VG3: "400"}),
    ])


def fag_vgs():
    """Karakterfil for videregående: kolonnen FagNivaa i tillegg til fagkoden."""
    nokler = ["FagNivaa", "EnhetNivaa", "Vurderingsfagkode", "Nasjonaltkode", "Fylkekode",
              "Organisasjonsnummer", "Vurderingsfagnavn", "Nasjonalt", "Fylke", "EnhetNavn"]
    snitt = "2025-26.Standpunkt.Alle eierformer.Alle kjønn.Snittkarakter"
    antall = "2025-26.Standpunkt.Alle eierformer.Alle kjønn.Antall elever"
    fag = "Matematikk 1T"
    return tabell(nokler, [snitt + ".Brudd", snitt, antall], [
        (["2", "1", "MAT1021", "I", "00", "I", fag, "Hele landet", "Alle fylker", "Alle skoler"], {snitt: "3,8", antall: "21 000"}),
        (["2", "2", "MAT1021", "I", "91", "91", fag, "Hele landet", "Eksempelfylke", "Alle skoler"], {snitt: "3,9", antall: "1 900"}),
        (["2", "3", "MAT1021", "I", "91", "900000001", fag, "Hele landet", "Eksempelfylke", "Eksempel videregående skole"], {snitt: "4,1", antall: "120"}),
    ])


def filer():
    """Alle testfilene: navn -> utpakkede byte."""
    rad_for_kort = liten({E_ALT: "1 200", GSP: "47,1"})
    rad_for_kort[2] = rad_for_kort[2][:-1]
    ukjent_nokkel = tabell(NOKLER + ["Skoletype"], [E_ALT], [(LANDET + ["Alle"], {E_ALT: "1 200"})])
    nivaa_mot_kode = tabell(NOKLER, [E_ALT], [
        (LANDET, {E_ALT: "1 200"}),
        (["2", "I", "91", "9101", "9101", "Hele landet", "Eksempelfylke", "Eksempelby", "Alle skoler"], {E_ALT: "1 200"}),
    ])
    ukjent_kode = tabell(NOKLER, [E_ALT], [
        (LANDET, {E_ALT: "1 200"}),
        (skole("X900000005", "Enhet uten gyldig nummer"), {E_ALT: "12"}),
    ])
    return {
        "feller": kod(feller()),
        # Dobbel rad med to ulike tall: skal stoppe lesingen.
        "konflikt": kod(liten({E_ALT: "1 200", GSP: "47,1"}, {E_ALT: "1 250", GSP: "47,1"})),
        # Dobbel rad med skjermet mot tall: også en konflikt.
        "konflikt_skjermet": kod(liten({E_ALT: "1 200", GSP: "*"}, {E_ALT: "1 200", GSP: "47,1"})),
        # Desimalpunktum i stedet for komma: en celle leseren ikke kjenner.
        "ukjent_celle": kod(liten({E_ALT: "1 200", GSP: "47.1"})),
        "fag_grunnskole": kod(fag_grunnskole()),
        "vgs": kod(vgs()),
        "fag_vgs": kod(fag_vgs()),
        # Samme innhold med BOM og CRLF: skal tåles.
        "crlf_bom": kod(liten({E_ALT: "1 200", GSP: "47,1"}), linjeskift="\r\n", bom=True),
        "feil_bredde": kod(rad_for_kort),
        # Metadatasvaret er JSON i UTF-8, ikke en tabell.
        "ikke_csv": b'{"zone":"Pub","type":"Open","env":"Prod","apiVersion":"20.3"}',
        "ukjent_nokkelkolonne": kod(ukjent_nokkel),
        "nivaa_mot_kode": kod(nivaa_mot_kode),
        "ukjent_kode": kod(ukjent_kode),
    }


def skriv(mappe=MAPPE):
    for navn, data in sorted(filer().items()):
        (Path(mappe) / f"{navn}.gz").write_bytes(gzip.compress(data, compresslevel=9, mtime=0))
        print(f"{navn}.gz: {len(data)} byte utpakket")


if __name__ == "__main__":
    skriv()
