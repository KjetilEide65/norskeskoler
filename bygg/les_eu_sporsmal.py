#!/usr/bin/env python3
"""Leser fire enkeltspørsmål fra Elevundersøkelsen til mellomformatet.

    python3 -I bygg/les_eu_sporsmal.py

Inn:  raadata/eu/, tabell 148 (grunnskole) og 152 (videregående). Formatet på filene, og alt
      som gjelder manifest, sider, sjekksummer og like linjer, står i bygg/les_eu.py. Den
      leseren skriver indikatorene. Denne skriver bare enkeltspørsmålene (SpoersmaalNivaa 2)
      i SPORSMAAL, og bruker de samme funksjonene for å lese sider, enheter, trinn og celler.
Ut:   mellomlager_sporsmal/tall/eusp_<gs|vgs>.jsonl.gz
      mellomlager_sporsmal/avvist/eusp_<gs|vgs>.jsonl.gz     skolene i utlandet og samleradene deres
      mellomlager_sporsmal/katalog/eusp.json
      mellomlager_sporsmal/rapport/eusp.md

Filene begynner med vilje på «eusp» og ikke «eu_»: bygg/les_eu.py fjerner filer som heter
eu_*.jsonl.gz og som den ikke selv skriver, når mappene en gang flettes sammen.

HVA LINJENE BLIR
  Som for indikatorene: v = Score (snitt på skala 1–5), sd = Standardavvik, n = AntallBesvart,
  variant er trinnet (vg1–vg3 også med .SFB og .YRK), utvalg er alltid alle.
  Skjermingen er den samme som i bygg/les_eu.py (tolk_indikatorcelle): «*» i verdi eller antall
  gir st skjermet, og en skjermet linje har aldri n.

SVARALTERNATIVENE LESES BARE TIL KONTROLL
  Kolonnene AndelSvaralternativ1–5 og AntallBesvartSvaralternativ1–5 skrives aldri ut, verken i
  linjer, rapport eller feilmeldinger. På skjermede rader kan kilden la antallet stå åpent for
  noen av alternativene. Radene med verdi brukes til å kontrollere at Score er snittet av
  alternativene med verdiene 1 til 5, i alle år.

LESEREN STOPPER, OG SKRIVER INGENTING, NÅR
  - noe av det bygg/les_eu.py stopper for, er galt med sidene i de to tabellene
  - en av de fire kodene har en annen tekst eller hører til en annen indikator enn ventet, på
    en eneste rad, eller en av tekstene står under en annen kode
  - et av spørsmålene mangler for en tabell eller et skoleår
  - en kontroll ikke stemmer (se kontroller())

    python3 -I bygg/les_eu_sporsmal.py --uten-tellinger    når rådataene er hentet på nytt og ikke målt ennå
    python3 -I bygg/les_eu_sporsmal.py --raadata <mappe> --mellomlager <mappe>      prøvekjøring
"""
from __future__ import annotations

import argparse
import math
import sys
import time
from collections import Counter
from decimal import Decimal
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bygg import les_eu, mellom, udircsv  # noqa: E402
from bygg.les_eu import EuFeil, Formatfeil, Poster  # noqa: E402

UTMAPPE = les_eu.ROT / "mellomlager_sporsmal"
NAVN = "eusp"
TABELLNUMRE = (148, 152)


class Sporsmaal(NamedTuple):
    ind: str
    indikator: str       # kildens id for indikatoren spørsmålet inngår i
    tekst: str           # ordlyden, nøyaktig som i kilden
    alternativer: tuple  # svaralternativene fra 1 til 5, etter ALTERNATIVKILDE


_ENIG = ("Helt uenig", "Litt uenig", "Verken uenig eller enig", "Litt enig", "Helt enig")
_LAERERE = ("Ingen", "Bare en", "Noen få", "De fleste", "Alle")
_OFTE = ("Aldri", "Sjelden", "Av og til", "Ofte", "Svært ofte eller alltid")

# Kildens spørsmålskode -> spørsmålet. Tekst og indikator kontrolleres mot hver eneste rad.
SPORSMAAL = {
    "EUSpoersmaal_Q6849": Sporsmaal("eu.arbeidsro", "EUIndeks_1383", "Det er god arbeidsro i timene", _ENIG),
    "EUSpoersmaal_Q6843": Sporsmaal("eu.laerer_bryr_seg", "EUIndeks_1380",
                                    "Opplever du at lærerne dine bryr seg om deg?", _LAERERE),
    "EUSpoersmaal_Q6846": Sporsmaal("eu.laerer_hjelp", "EUIndeks_1380",
                                    "Når jeg har problemer med å forstå arbeidsoppgaver på skolen, får jeg god hjelp av "
                                    "lærerne", _LAERERE),
    "EUSpoersmaal_Q6873": Sporsmaal("eu.elevforslag", "EUIndeks_1386", "Hører skolen på elevenes forslag?", _OFTE),
}
KODE_FOR = {s.ind: kode for kode, s in SPORSMAAL.items()}
KODE_FOR_TEKST = {s.tekst: kode for kode, s in SPORSMAAL.items()}
FORELDRE = {s.indikator for s in SPORSMAAL.values()}

ALTERNATIVKILDE = ("Wendelborg og Utmo: Elevundersøkelsen 2021. Analyse av Utdanningsdirektoratets brukerundersøkelser, "
                   "NTNU Samfunnsforskning 2022, tabell 7.1, 11.1 og 14.1")

# Tallene i tabell 7.2, 11.2 og 14.2 i ALTERNATIVKILDE: antall svar i alt på 5. trinn til Vg3
# skoleåret 2021-22, og andelen i prosent for svaralternativ 1 til 5. Laget av andre enn oss.
NTNU_AAR = "2021-22"
NTNU = {
    "eu.arbeidsro": (439835, ("4.1", "10.8", "23.9", "41.9", "19.3")),
    "eu.laerer_bryr_seg": (438557, ("1.6", "2.0", "14.2", "47.4", "34.9")),
    "eu.laerer_hjelp": (435870, ("1.0", "1.5", "12.9", "44.1", "40.5")),
    "eu.elevforslag": (431402, ("2.8", "10.2", "36.2", "34.3", "16.5")),
}
_T = les_eu.KONTROLLORENS_TELLINGER
TELLINGER = {
    "rader_per_aar": (_T["rader_per_aar"][0], {nr: _T["rader_per_aar"][1][nr] for nr in TABELLNUMRE}),
    "like_linjer": _T["like_linjer"],
    "kildeversjon": _T["kildeversjon"],
    "ntnu": NTNU,
}

NAER = Decimal("0.6")      # bredden på et mulig område som regnes som at tallet i praksis er kjent
HALV = Decimal("0.05")     # største avvik når kilden oppgir én desimal


# ---------------------------------------------------------------- regning

def snitt_av_alternativer(antall):
    """Snittet når svaralternativ 1 til 5 har verdiene 1 til 5. antall er fem heltall."""
    return Decimal(sum(i * a for i, a in enumerate(antall, start=1))) / Decimal(sum(antall))


def mulig_omraade(indikator, antall_sporsmaal, aapne=()):
    """Hvor et skjermet spørsmål må ligge når indikatoren det inngår i, er åpen.

    indikator er indikatorens snitt med én desimal, antall_sporsmaal er hvor mange spørsmål den
    bygger på, og aapne er de andre åpne spørsmålene i den samme indikatoren. Gir (lavest, høyest).
    Regnestykket går ut fra at indikatoren er snittet av spørsmålene. Det stemmer på en desimal
    nær når noen elever har hoppet over et spørsmål, så grensene er omtrentlige.
    """
    ukjente = antall_sporsmaal - 1 - len(aapne)
    if ukjente < 0:
        raise ValueError("flere åpne spørsmål enn indikatoren har")
    i, kjent = Decimal(str(indikator)) * antall_sporsmaal, sum((Decimal(str(x)) for x in aapne), Decimal(0))
    slakk = HALV * (antall_sporsmaal + len(aapne))
    return max(Decimal(1), i - kjent - 5 * ukjente - slakk), min(Decimal(5), i - kjent - ukjente + slakk)


def kvantil(sortert, andel):
    """Verdien på plass andel i en sortert liste, med lineær mellomregning, som tekst med én desimal."""
    plass = Decimal(len(sortert) - 1) * Decimal(str(andel))
    i = int(plass)
    a, b = Decimal(str(sortert[i])), Decimal(str(sortert[min(i + 1, len(sortert) - 1)]))
    return str((a + (b - a) * (plass - i)).quantize(Decimal("0.1"), rounding="ROUND_HALF_UP")).replace(".", ",")


# ---------------------------------------------------------------- lesing

class Lest(les_eu.Lest):
    """Det leseren har hentet ut, før noe er skrevet. Tellerne rader, like og sider er som i les_eu."""

    def __init__(self):
        super().__init__()
        self.poster = {navn(nr): [] for nr in TABELLNUMRE}
        self.tekster = {}               # (tabell, skoleår) -> {spørsmålskode: (indikator-id, tekst)}, alle spørsmål
        self.rader_sporsmaal = Counter()    # (ind, tabell, skoleår) -> rader
        self.skala = {}                 # (ind, tabell, skoleår) -> [kontrollerte rader, største avvik, feil i antall]
        self.land_svar = {}             # (ind, skoleår) -> fem antall, landet, alle trinn, alle program
        self.celler = {}                # (grunn, enhet, variant, skoleår) -> {ind eller indikator-id: (v, st, n)}
        self.land_deler = {}            # (indikator-id, variant, skoleår) -> {kode eller "samlet": verdi}
        self.skjermet_med_svarantall = 0    # skjermede rader der kilden viser antallet for minst ett alternativ


def navn(nr):
    return f"{NAVN}_{les_eu.TABELLER[nr].nivaa}"


def _les_tabell(tabell, sider, lest):
    hode = les_eu.HODER[tabell.nr]
    ix = hode.index
    nokkelkol = ["SpoersmaalNivaa", "Spoersmaalgruppekode", "Spoersmaalkode", "EnhetNivaa", "Nasjonaltkode",
                 "Organisasjonsnummer", "TrinnKode"] + (["UtdanningstypeKode", "Utdanningsprogramkode"] if tabell.vgs else []) \
        + ["Eierformkode", "KjoennKode"]
    hent_nokkel = les_eu._hent(hode, *nokkelkol)
    hent_verdi = les_eu._hent(hode, "Score", "Standardavvik", "AntallBesvart", *les_eu._SVAR)
    hent_fast = les_eu._hent(hode, "Skoleaarnavn", "Sidenummer", "Eierformkode", "KjoennKode")
    hent_svar = les_eu._hent(hode, *(f"AntallBesvartSvaralternativ{i}" for i in range(1, 6)))
    i_nivaa, i_gruppe, i_indnavn, i_kode = ix("SpoersmaalNivaa"), ix("Spoersmaalgruppekode"), ix("Indikator"), ix("Spoersmaalkode")
    i_tekst = ix("Spørsmål") if "Spørsmål" in hode else ix("Spoersmaalnavn")
    i_enhet = [ix("EnhetNivaa"), ix("Nasjonaltkode"), ix("Organisasjonsnummer"), ix("Fylkekode")]
    i_kommune = ix("Kommunekode") if "Kommunekode" in hode else None
    i_trinn = ix("TrinnKode")
    i_type, i_prog = (ix("UtdanningstypeKode"), ix("Utdanningsprogramkode")) if tabell.vgs else (None, None)
    i_score, i_sd, i_n = ix("Score"), ix("Standardavvik"), ix("AntallBesvart")
    enheter, varianter = {}, {}
    ut = lest.poster[navn(tabell.nr)]
    tekster = lest.tekster.setdefault((tabell.nr, sider[0].aar), {})

    def ventet_for(side):
        return (side.aar, str(side.nr), "-10", "A")

    def radtype(f):
        return "indikatornivå" if f[i_nivaa] == "1" else "enkeltspørsmål"

    for side, nr, f, ventet in les_eu._les_sider(sider, len(hode), hent_nokkel, hent_verdi, ventet_for, lest, radtype):
        hvor = f"{side.fil} linje {nr}"
        if hent_fast(f) != ventet:
            raise Formatfeil(f"{hvor}: skoleår, sidenummer, eierform og kjønn er {hent_fast(f)}, ventet {ventet}")
        gruppe, kode, tekst = f[i_gruppe], f[i_kode], f[i_tekst]
        if gruppe not in les_eu.INDIKATORER or gruppe == les_eu.MOBBEKODE:
            raise Formatfeil(f"{hvor}: ukjent indikator {gruppe!r} i tabell {tabell.nr}")
        if f[i_indnavn] != les_eu.INDIKATORER[gruppe][1]:
            raise Formatfeil(f"{hvor}: {gruppe} heter {f[i_indnavn]!r} i kilden, ventet {les_eu.INDIKATORER[gruppe][1]!r}")
        if f[i_nivaa] == "2":
            sp = SPORSMAAL.get(kode)
            if sp is None:
                if tekst in KODE_FOR_TEKST:
                    raise Formatfeil(f"{hvor}: «{tekst}» har koden {kode}, ventet {KODE_FOR_TEKST[tekst]}")
            elif (gruppe, tekst) != (sp.indikator, sp.tekst):
                raise Formatfeil(f"{hvor}: {kode} er «{tekst}» under {gruppe}, ventet «{sp.tekst}» under {sp.indikator}")
            if tekster.setdefault(kode, (gruppe, tekst)) != (gruppe, tekst):
                raise Formatfeil(f"{hvor}: spørsmålet {kode} har to ulike tekster eller indikatorer samme år")
        elif f[i_nivaa] == "1":
            sp = None
        else:
            raise Formatfeil(f"{hvor}: ukjent SpoersmaalNivaa {f[i_nivaa]!r}")
        if gruppe not in FORELDRE:
            continue
        try:
            if tabell.vgs and (f[i_type] not in les_eu.PROGRAMMER or f[i_prog] != "Alle"):
                raise Formatfeil(f"UtdanningstypeKode {f[i_type]!r} og Utdanningsprogramkode {f[i_prog]!r} er ikke som ventet")
            ek = tuple(f[i] for i in i_enhet) + (f[i_kommune] if i_kommune is not None else None,)
            if ek not in enheter:
                enheter[ek] = les_eu.tolk_enhet(tabell, *ek)
            enhet, grunn = enheter[ek]
            vk = (f[i_trinn], f[i_type]) if tabell.vgs else (f[i_trinn],)
            if vk not in varianter:
                varianter[vk] = les_eu.tolk_variant(tabell, *vk)
            variant = varianter[vk]
            v, st, n, nst, sd = les_eu.tolk_indikatorcelle(f[i_score], f[i_sd], f[i_n])
            if enhet == "I" and grunn is None and st == "tall":
                lest.land_deler.setdefault((gruppe, variant, side.aar), {})[kode if f[i_nivaa] == "2" else "samlet"] = v
            if sp is None:
                if f[i_nivaa] == "1":
                    lest.celler.setdefault((grunn, enhet, variant, side.aar), {})[gruppe] = (v, st, n)
                continue
            svar = [udircsv.tolk_celle(x.strip()) for x in hent_svar(f)]
        except (Formatfeil, udircsv.Cellefeil) as feil:
            raise Formatfeil(f"{hvor}: {feil}") from None
        lest.celler.setdefault((grunn, enhet, variant, side.aar), {})[sp.ind] = (v, st, n)
        lest.rader_sporsmaal[(sp.ind, tabell.nr, side.aar)] += 1
        tall = [c.verdi for c in svar if c.status == udircsv.TALL]
        if st == "skjermet" and any(tall):
            lest.skjermet_med_svarantall += 1
        if st == "tall" and len(tall) == 5:
            s = lest.skala.setdefault((sp.ind, tabell.nr, side.aar), [0, Decimal(0), 0])
            s[0] += 1
            if sum(tall) != n:
                s[2] += 1
            elif n:
                s[1] = max(s[1], abs(snitt_av_alternativer(tall) - Decimal(str(v))))
            if enhet == "I" and grunn is None and "." not in variant:
                sum_ = lest.land_svar.setdefault((sp.ind, side.aar), [0] * 5)
                for i, a in enumerate(tall):
                    sum_[i] += a
        ut.append(Poster(enhet, grunn, sp.ind, variant, side.aar, "alle", v, st, n, nst, sd, side.fil, f[i_score] == ""))
        lest.tabeller_for.setdefault(sp.ind, set()).add(tabell.nr)
        lest.filer_for.setdefault(sp.ind, set()).add(side.fil)


def les_alt(raamappe=les_eu.RAAMAPPE, si=None):
    """Leser tabell 148 og 152 for alle skoleår. Gir Lest. Skriver ingenting."""
    raamappe = Path(raamappe)
    si = si or (lambda tekst: None)
    manifest = les_eu.les_manifest(raamappe)
    sider = les_eu.finn_sider(raamappe, manifest)
    lest = Lest()
    lest.kildeversjon = les_eu.les_kildeversjon(raamappe, manifest)
    aarene = sorted({aar for _, aar in sider})
    for nr in TABELLNUMRE:
        tabell = les_eu.TABELLER[nr]
        start = time.monotonic()
        if nr not in lest.kildeversjon:
            raise Formatfeil(f"tabellisten har ikke tabell {nr}, så kildens OppdatertDatoTid er ukjent")
        for aar in aarene:
            aarssider = sider.get((nr, aar))
            if not aarssider:
                raise Formatfeil(f"tabell {nr} mangler sider for {aar}")
            antall, sidetall = les_eu.les_sidedata(raamappe, manifest, tabell, aarssider[0].tid)
            if len(aarssider) != sidetall:
                raise Formatfeil(f"tabell {nr}, {aar}: {len(aarssider)} sider i manifestet, API-et oppga {sidetall}")
            _les_tabell(tabell, aarssider, lest)
            if lest.rader[(nr, aar)] != antall:
                raise Formatfeil(f"tabell {nr}, {aar}: {lest.rader[(nr, aar)]} rader lest, API-et oppga {antall}")
            mangler = [s.tekst for s in SPORSMAAL.values() if not lest.rader_sporsmaal[(s.ind, nr, aar)]]
            if mangler:
                raise Formatfeil(f"tabell {nr}, {aar} har ingen rader for: " + "; ".join(f"«{t}»" for t in mangler))
            lest.sider[nr] += len(aarssider)
        si(f"tabell {nr}: {lest.sider[nr]} sider, {len(lest.poster[navn(nr)])} linjer, {time.monotonic() - start:.0f} s")
    return lest


# ---------------------------------------------------------------- kontroller

def _er_skole(p):
    return p.grunn is None and mellom.er_orgnr(p.enhet)


def _alle(lest):
    for poster in lest.poster.values():
        yield from poster


def utledning(lest):
    """Teller skjermede spørsmål ved siden av åpen indikator, og hvor trangt området for svaret blir.

    Gir {(ind, "skole"|"område"): Counter}. Nøklene i telleren: begge_aapne, begge_skjermet,
    bare_indikator_skjermet, bare_sporsmaal_skjermet, og av den siste: naer_av_indikator (indikatoren
    alene gir et område på høyst NAER) og naer_av_nettstedet (når også de andre av de fire
    spørsmålene i samme indikator vises). Bare enheter i Norge.
    """
    deler = {g: len({k for t in lest.tekster.values() for k, (gr, _) in t.items() if gr == g}) for g in FORELDRE}
    ut = {}
    for (grunn, enhet, _variant, _aar), celler in lest.celler.items():
        if grunn is not None:
            continue
        hva = "skole" if mellom.er_orgnr(enhet) else "område"
        for s in SPORSMAAL.values():
            if s.ind not in celler or s.indikator not in celler:
                continue
            t = ut.setdefault((s.ind, hva), Counter())
            (_, st, _), (iv, ist, _) = celler[s.ind], celler[s.indikator]
            if "tom" in (st, ist):
                t["tom"] += 1
            elif st == ist:
                t["begge_aapne" if st == "tall" else "begge_skjermet"] += 1
            elif st == "tall":
                t["bare_indikator_skjermet"] += 1
            else:
                t["bare_sporsmaal_skjermet"] += 1
                sosken = [celler[a.ind][0] for a in SPORSMAAL.values() if a.indikator == s.indikator and a.ind != s.ind
                          and celler.get(a.ind, (None, None))[1] == "tall"]
                for navn_, aapne in (("naer_av_indikator", ()), ("naer_av_nettstedet", sosken)):
                    lav, hoy = mulig_omraade(iv, deler[s.indikator], aapne)
                    t[navn_] += hoy - lav <= NAER
    return ut


def program_utledning(lest):
    """Antall tilfeller der ett program er skjermet mens det andre og summen er åpne, per tall."""
    ut = Counter()
    for (grunn, enhet, variant, aar), celler in lest.celler.items():
        if grunn is not None or not variant.startswith("vg") or "." in variant:
            continue
        deler = [lest.celler.get((None, enhet, variant + p, aar), {}) for p in (".SFB", ".YRK")]
        for ind, (_, st, _) in celler.items():
            tilstander = sorted(d[ind][1] for d in deler if ind in d)
            if st == "tall" and tilstander == ["skjermet", "tall"]:
                ut[ind] += 1
    return ut


def kontroller(lest, tellinger=None):
    """Listen med (kontroll, resultat, detaljer) til rapporten."""
    ut = []
    aarene = sorted({aar for _, aar in lest.rader})
    spenn = f"{aarene[0]} til {aarene[-1]}"
    tusen, komma = les_eu._tusen, les_eu._komma

    def legg(hva, ok, detaljer):
        ut.append((hva, "ok" if ok else "AVVIK", detaljer))

    def mot(hva, maalt, nokkel, detaljer):
        if tellinger is None:
            legg(hva, True, detaljer + " Ikke sammenlignet med kontrollørens tall.")
        else:
            likt = maalt == tellinger[nokkel]
            legg(hva, likt, detaljer + (" Likt kontrollørens tall." if likt else f" Målt {maalt}, ventet {tellinger[nokkel]}."))

    legg("Sidene mot manifestet", True,
         f"{sum(lest.sider.values())} sider er pakket ut. Størrelse, sha256, hodelinje, antall felt, skoleår og sidenummer "
         "stemmer. Avvik ville stoppet lesingen.")
    per_aar = {nr: [lest.rader[(nr, aar)] for aar in aarene] for nr in TABELLNUMRE}
    mot("Rader per tabell og skoleår", (aarene, per_aar), "rader_per_aar",
        f"{spenn}. " + "; ".join(f"{nr}: {les_eu._rekke(per_aar[nr])}" for nr in TABELLNUMRE) + ".")
    mot("Like linjer", dict(lest.like), "like_linjer",
        f"{sum(lest.like.values())} linjer i de to tabellene var helt like en tidligere linje og er slått sammen.")
    versjon = {les_eu.TABELLER[nr].nivaa: lest.kildeversjon[nr] for nr in TABELLNUMRE}
    mot("Kildens OppdatertDatoTid", versjon, "kildeversjon", f"Grunnskole {versjon['gs']}, videregående {versjon['vgs']}.")

    legg("Kode og ordlyd i alle år", True,
         "Hver rad for de fire spørsmålene har den ventede teksten og hører til den ventede indikatoren, i begge tabellene "
         f"og alle år ({spenn}). Tekstene står ikke under noen annen kode. Avvik ville stoppet lesingen. "
         + "; ".join(f"{kode.rpartition('_')[2]} «{s.tekst}»: "
                     + " og ".join(tusen(sum(lest.rader_sporsmaal[(s.ind, nr, aar)] for aar in aarene)) for nr in TABELLNUMRE)
                     + " rader" for kode, s in SPORSMAAL.items()) + ".")
    ulike = []
    deler = []
    for g in sorted(FORELDRE):
        sett = {(nr, aar): {(k, t) for k, (gr, t) in tekst.items() if gr == g} for (nr, aar), tekst in lest.tekster.items()}
        forste = next(iter(sett.values()))
        ulike += [f"{g} {nr} {aar}" for (nr, aar), s in sett.items() if s != forste]
        deler.append(f"«{les_eu.INDIKATORER[g][1]}» har {len(forste)}")
    legg("De samme spørsmålene bak indikatorene", not ulike,
         "Antall spørsmål i kilden: " + ", ".join(deler) + ". "
         + ("De er de samme i begge tabellene og alle år." if not ulike else "Ulike: " + "; ".join(ulike) + "."))

    storste = max((s[1] for s in lest.skala.values()), default=Decimal(0))
    feil_antall = sum(s[2] for s in lest.skala.values())
    uten = [f"{s.ind} {nr} {aar}" for s in SPORSMAAL.values() for nr in TABELLNUMRE for aar in aarene
            if not lest.skala.get((s.ind, nr, aar))]
    legg("Skalaen er 1 til 5 i alle år", storste <= HALV and not feil_antall and (not uten or tellinger is None),
         f"På {tusen(sum(s[0] for s in lest.skala.values()))} rader viser kilden antall svar for alle fem alternativene. Der er "
         "summen lik antall svar, og verdien er snittet når alternativ 1 til 5 teller 1 til 5: største avvik er "
         f"{komma(storste.quantize(Decimal('0.0001')))}, som er avrundingen til én desimal. {feil_antall} rader har en annen sum. "
         + ("Hvert spørsmål er kontrollert i begge tabellene og alle år." if not uten else "Uten slike rader: " + "; ".join(uten) + "."))
    avvik, sammenlignet = Decimal(0), 0
    antall_i = {g: len({k for t in lest.tekster.values() for k, (gr, _) in t.items() if gr == g}) for g in FORELDRE}
    for (g, _variant, _aar), d in lest.land_deler.items():
        sp = [Decimal(str(v)) for k, v in d.items() if k != "samlet"]
        if "samlet" in d and len(sp) == antall_i[g]:
            sammenlignet += 1
            avvik = max(avvik, abs(Decimal(str(d["samlet"])) - sum(sp) / len(sp)))
    legg("Alle spørsmålene peker samme vei som indikatoren", avvik < Decimal("0.15"),
         f"For {sammenlignet} landsrader er indikatoren sammenlignet med snittet av spørsmålene under den. Største avvik er "
         f"{komma(avvik.quantize(Decimal('0.01')))}. Et spørsmål med omvendt skala ville gitt et langt større avvik.")
    if tellinger is None:
        legg("Svarfordelingen mot NTNUs rapport", True, "Ikke sammenlignet.")
    else:
        feil = []
        for ind, (n, andeler) in tellinger["ntnu"].items():
            a = lest.land_svar.get((ind, NTNU_AAR), [0] * 5)
            maalt = tuple(str((Decimal(100 * x) / Decimal(sum(a) or 1)).quantize(Decimal("0.1"), rounding="ROUND_HALF_UP")) for x in a)
            if (sum(a), maalt) != (n, andeler):
                feil.append(f"{ind}: målt {sum(a)} {maalt}, rapporten har {n} {andeler}")
        legg("Svarfordelingen mot NTNUs rapport", not feil,
             f"Landet {NTNU_AAR}, alle trinn samlet: antall svar og andelen for hvert av de fem svaralternativene er "
             + ("like tabell 7.2, 11.2 og 14.2 i rapporten for alle fire spørsmålene. Rekkefølgen på alternativene er dermed den "
                "rapporten oppgir, med det mest positive som nummer 5. " if not feil else "ikke like: " + "; ".join(feil) + ". ")
             + f"Kilde: {ALTERNATIVKILDE}.")

    med_n = sum(1 for p in _alle(lest) if p.st == "skjermet" and p.n is not None)
    legg("Ingen skjermet linje har antall", not med_n, f"{med_n} linjer med st skjermet har n, de avviste medregnet.")
    uten_n = sum(1 for p in _alle(lest) if p.st == "tall" and p.n is None)
    legg("Alle tall har antall svar", not uten_n, f"{uten_n} linjer med tall mangler n.")
    land = [p for p in _alle(lest) if p.enhet == "I" and p.grunn is None]
    legg("Landsrader", bool(land) and all(p.st == "tall" for p in land),
         f"{len(land)} landslinjer, {sum(p.st != 'tall' for p in land)} uten tall.")
    program = program_utledning(lest)
    legg("Program mot alle program samlet", True,
         f"{sum(program.values())} tilfeller (de fire spørsmålene og indikatorene deres) der ett av programmene er skjermet mens "
         "det andre programmet og summen er åpne. I slike tilfeller kunne det skjermede tallet vært regnet ut.")
    return ut


# ---------------------------------------------------------------- katalog, rapport og skriving

def lag_katalog(lest):
    katalog = []
    deler = {g: len({k for t in lest.tekster.values() for k, (gr, _) in t.items() if gr == g}) for g in FORELDRE}
    for ind in sorted(KODE_FOR):
        kode, s = KODE_FOR[ind], SPORSMAAL[KODE_FOR[ind]]
        egne = [p for p in _alle(lest) if p.ind == ind and p.grunn is None]
        numre = lest.tabeller_for[ind]
        katalog.append({
            "ind": ind, "navn": s.tekst, "maaleenhet": "gjennomsnitt på skala 1–5", "desimaler": 1, "lavBedre": False,
            "varianter": les_eu._sorter_varianter({p.variant for p in egne}), "aar": sorted({p.aar for p in egne}),
            "utvalg": ["alle"],
            "kilde": {"rapport": f"Elevundersøkelsen, spørsmålet «{s.tekst}» ({kode}). Utdanningsdirektoratet, Eksport-API, "
                                 f"tabell {les_eu._tabelltekst(numre)}.", "filer": sorted(lest.filer_for[ind])},
            "n_betyr": "Antall elever som har svart på spørsmålet (kildens AntallBesvart).",
            "forbehold": [
                "Gjennomsnittet av elevenes svar på en skala fra 1 til 5. Høy verdi er best.",
                "Svaralternativene fra 1 til 5 er: " + "; ".join(f"{i} «{a}»" for i, a in enumerate(s.alternativer, 1)) + ".",
                f"Svaralternativene er hentet fra rapporten om undersøkelsen i 2021-22 ({ALTERNATIVKILDE}). Kilden for tallene "
                "oppgir ikke hva alternativene heter, men har samme kode og ordlyd i alle år.",
                "Spørsmålene i undersøkelsen har ulike svaralternativer. Gjennomsnittet for ett spørsmål kan derfor ikke "
                "sammenlignes med gjennomsnittet for et annet.",
                f"Spørsmålet er ett av {deler[s.indikator]} i indikatoren «{les_eu.INDIKATORER[s.indikator][1]}».",
                "Skjerming og antall svar gjelder per spørsmål. Et spørsmål kan være skjermet selv om indikatoren det inngår i, "
                "har tall, og antall svar kan være et annet.",
                les_eu.FAA_SVAR, les_eu.SKJERMET_OG_TOM, les_eu._versjonstekst(lest, numre),
            ],
            "aar_forbehold": {},
        })
    return katalog


def spredning(lest, variant, aar):
    """{ind: ordbok} med fordelingen blant skolene i Norge som har tall."""
    ut = {}
    for ind in KODE_FOR:
        poster = [p for p in _alle(lest) if p.ind == ind and p.variant == variant and p.aar == aar and p.st == "tall"]
        skoler = sorted(p.v for p in poster if _er_skole(p))
        land = next((p.v for p in poster if p.enhet == "I"), None)
        if not skoler or land is None:
            continue
        nivaa = Counter()
        for p in poster:
            if _er_skole(p) and p.n is not None and p.n >= 20 and p.sd is not None:
                diff = Decimal(str(p.v)) - Decimal(str(land))
                skiller = abs(diff) >= Decimal("0.3") and abs(diff) > Decimal(str(1.96 * p.sd / math.sqrt(p.n)))
                nivaa["over" if skiller and diff > 0 else "under" if skiller else "som"] += 1
        ut[ind] = {"antall": len(skoler), "land": land, "lav": skoler[0], "hoy": skoler[-1], "ulike": len(set(skoler)),
                   "p10": kvantil(skoler, 0.1), "p50": kvantil(skoler, 0.5), "p90": kvantil(skoler, 0.9),
                   "over": nivaa["over"], "som": nivaa["som"], "under": nivaa["under"]}
    return ut


def merknader(lest):
    komma, tusen = les_eu._komma, les_eu._tusen
    ut = [
        "Kolonnene for hvert svaralternativ er bare brukt til kontroll av skalaen. De er ikke skrevet noe sted og skal ikke "
        f"vises: på {tusen(lest.skjermet_med_svarantall)} skjermede rader (de avviste medregnet) viser kilden likevel antallet "
        "for minst ett alternativ.",
        "Skolene i utlandet og samleradene deres står i avvist/. Kommuner og fylker har kodene kilden bruker det skoleåret.",
    ]
    siste = max(aar for _, aar in lest.rader)
    for variant in ("7", "10", "vg1"):
        for ind, s in spredning(lest, variant, siste).items():
            ut.append(
                f"Spredning {ind} {variant} {siste}: {tusen(s['antall'])} skoler med tall, landet {komma(s['land'])}, 10. prosentil "
                f"{s['p10']}, median {s['p50']}, 90. prosentil {s['p90']}, laveste {komma(s['lav'])}, høyeste {komma(s['hoy'])}, "
                f"{s['ulike']} ulike verdier. Med regelen for nivå mot landet og minst 20 svar: {s['over']} over, {s['som']} omtrent "
                f"som, {s['under']} under.")
    for (ind, hva), t in sorted(utledning(lest).items()):
        ut.append(
            f"{ind} mot indikatoren, {hva}, alle år og varianter: begge åpne {tusen(t['begge_aapne'])}, begge skjermet "
            f"{tusen(t['begge_skjermet'])}, bare indikatoren skjermet {tusen(t['bare_indikator_skjermet'])}, bare spørsmålet skjermet "
            f"{tusen(t['bare_sporsmaal_skjermet'])}. Av de siste er svaret i praksis kjent (innenfor {komma(NAER)} poeng) i "
            f"{t['naer_av_indikator']} av indikatoren alene, og i {t['naer_av_nettstedet']} når også de andre av de fire "
            "spørsmålene vises.")
    ut.append("Et skjermet indikatortall kan aldri regnes ut av spørsmålene her: minst to av spørsmålene bak hver indikator "
              "er ikke tatt med, og hvert av dem kan ligge hvor som helst fra 1 til 5.")
    return ut


def skriv(lest, kontrolliste, mellomlager=None):
    """Skriver tall, avvist, katalog og rapport. Alt kontrolleres før den første filen skrives."""
    rot = Path(UTMAPPE if mellomlager is None else mellomlager)
    katalog = lag_katalog(lest)
    feil = [f"katalogposten {post['ind']}: {t}" for post in katalog for t in mellom.feil_i_katalogpost(post)]
    linjer = {}
    for filnavn, poster in lest.poster.items():
        for del_, avvist in (("tall", False), ("avvist", True)):
            linjer[(filnavn, del_)] = egne = [les_eu._linje(p) for p in poster if (p.grunn is not None) == avvist]
            feil += [f"{filnavn}: {t}" for linje in egne for t in mellom.feil_i_linje(linje, avvist)]
            if len({mellom.nokkel(linje) for linje in egne}) != len(egne):
                feil.append(f"{filnavn}: samme nøkkel to ganger i {del_}")
    if feil:
        raise EuFeil("linjene følger ikke mellomformatet, og ingenting er skrevet: " + "; ".join(feil[:20]))
    stier = []
    for (filnavn, del_), egne in linjer.items():
        if del_ == "tall":
            stier.append(mellom.skriv_tall(filnavn, egne, rot=rot))
        elif egne:
            stier.append(mellom.skriv_avvist(filnavn, egne, rot=rot))
        else:
            (rot / "avvist" / f"{filnavn}.jsonl.gz").unlink(missing_ok=True)
    stier.append(mellom.skriv_katalog(NAVN, katalog, rot=rot))
    rapport = mellom.lag_rapport(NAVN, [x for (_, d), e in linjer.items() if d == "tall" for x in e],
                                 [x for (_, d), e in linjer.items() if d == "avvist" for x in e], kontrolliste, merknader(lest))
    stier.append(mellom.skriv_rapport(NAVN, rapport, rot=rot))
    return stier


def kjor(raamappe=les_eu.RAAMAPPE, mellomlager=None, tellinger=None, stille=False):
    """Leser, kontrollerer og skriver. Gir 0 når alt er i orden, 1 når lesingen stoppet."""
    si = (lambda tekst: None) if stille else (lambda tekst: print(tekst, flush=True))
    try:
        lest = les_alt(raamappe, si)
        kontrolliste = kontroller(lest, tellinger)
        avvik = [k for k in kontrolliste if k[1] != "ok"]
        if avvik:
            for hva, _, detaljer in avvik:
                print(f"AVVIK {hva}: {detaljer}", file=sys.stderr)
            raise EuFeil(f"{len(avvik)} av {len(kontrolliste)} kontroller stemmer ikke. Ingenting er skrevet")
        stier = skriv(lest, kontrolliste, mellomlager)
    except (EuFeil, udircsv.UdirCsvFeil, mellom.MellomFeil) as feil:
        print(f"STOPP: {feil}", file=sys.stderr)
        return 1
    si(f"{len(kontrolliste)} kontroller, alle ok{'' if tellinger else ' (uten kontrollørens tellinger)'}. {len(stier)} filer skrevet.")
    return 0


def main(argv=None):
    tolker = argparse.ArgumentParser(description="Leser fire enkeltspørsmål fra Elevundersøkelsen til mellomformatet.")
    tolker.add_argument("--raadata", default=str(les_eu.RAAMAPPE), help="mappen med manifest.jsonl og sidene")
    tolker.add_argument("--mellomlager", default=str(UTMAPPE), help="mappen det skrives til")
    tolker.add_argument("--uten-tellinger", action="store_true",
                        help="hopp over sammenligningen med kontrollørens tellinger og NTNUs rapport")
    tolker.add_argument("--stille", action="store_true", help="skriv bare feil")
    valg = tolker.parse_args(argv)
    return kjor(Path(valg.raadata), Path(valg.mellomlager), None if valg.uten_tellinger else TELLINGER, valg.stille)


if __name__ == "__main__":
    sys.exit(main())
