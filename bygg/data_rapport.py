"""Skriver byggrapporten mellomlager/rapport/bygg.md (docs/datakontrakt.md punkt 10).

Brukes av bygg/bygg_data.py. Rapporten har ikke klokkeslett eller kjøretid, slik at to bygg av
samme inndata gir samme rapport.
"""
from __future__ import annotations

from collections import Counter

from bygg import data_regler as regler

GRUPPENAVN = regler.GRUPPENAVN
MERKEFLAGG = ("internasjonal_skole", "privatskole_kap6a", "ingen_elever")
UTVIDET = ("0: bånd og kommunetype eller programprofil", "1: bare størrelsesbånd", "2: hele gruppen")


def t(n):
    """Heltall med mellomrom mellom tusener."""
    return f"{n:,}".replace(",", " ")


def _tabell(hode, rader):
    ut = ["| " + " | ".join(hode) + " |", "|" + "|".join("---" for _ in hode) + "|"]
    for rad in rader:
        ut.append("| " + " | ".join("" if c is None else str(c).replace("|", "/") for c in rad) + " |")
    return ut


def lag_rapport(b):
    """Rapporten som tekst. b er byggeobjektet etter at filene er satt sammen og kontrollert."""
    s = b.stat
    linjer = ["# Byggrapport for datafilene", ""]
    linjer += ["Skrevet av `bygg/bygg_data.py` sammen med filene i `nettside/data/`. Publiseres ikke.",
               "Rapporten har ikke klokkeslett, slik at to bygg av samme inndata gir samme rapport.", ""]

    linjer += ["## Nøkkeltall", ""]
    linjer += [f"- Versjon (de første 12 tegnene av SHA-256 over alle filene unntatt `meta.json`): `{b.versjon}`"]
    for k in b.kildeliste:
        linjer.append(f"- {k['navn']} ({k['utgiver']}): hentet {k['hentet']}, kildens versjonsmerke: {k['versjon'] or 'ikke oppgitt'}")
    linjer += [
        f"- Linjer lest fra mellomlageret: {t(s['linjer_lest'])}, hvorav {t(s['linjer_brukt'])} gjelder tall nettstedet bruker",
        f"- Tall i oppsettet: {len(b.ind)} indikatorer og {len(b.nokler)} nøkler (indikator og variant). "
        f"Siste elevtall: grunnskole {b.gs_siste}, videregående {b.vgs_siste}",
        f"- Filer skrevet: {t(s['filer'])}, til sammen {t(s['byte'])} byte ({s['byte'] / 1e6:.1f} MB)",
        f"- Største fil: `{s['storste_fil'][0]}` med {t(s['storste_fil'][1])} byte",
    ]
    for mappe, antall in sorted(s["byte_per_mappe"].items(), key=lambda x: (-x[1], x[0])):
        linjer.append(f"  - `{mappe}`: {t(antall)} byte ({s['filer_per_mappe'][mappe]} filer)")
    linjer.append("")

    # ---------------------------------------------------------------- skoler med side
    linjer += ["## Skoler med side", ""]
    linjer.append(f"{t(len(b.sider))} skoler har side. Registeret har {t(len(b.reg_skoler))} aktive enheter med grunnskole "
                  f"eller videregående, {t(len(b.reg_utenfor))} aktive enheter utenfor (bare «grunnopplæring») og "
                  f"{t(len(b.reg_ikke_aktive))} som ikke er aktive. De to siste gruppene vurderes ikke.")
    linjer.append("")
    linjer += _tabell(("Gruppe", "Skoler"), [(GRUPPENAVN[g], t(len(b.medlemmer[g]))) for g in regler.GRUPPER])
    linjer.append("")
    kombinasjoner = Counter("+".join(b.grupper[o]) for o in b.sider)
    linjer += _tabell(("Kombinasjon av grupper", "Skoler"), [(k, t(n)) for k, n in sorted(kombinasjoner.items(), key=lambda x: (-x[1], x[0]))])
    linjer.append("")
    eierform = Counter(x["eierform"] for x in b.sider.values())
    linjer += _tabell(("Eierform", "Skoler"), [("Offentlig (O)", t(eierform["O"])), ("Privat (P)", t(eierform["P"]))])
    linjer.append("")
    rader = []
    for nr in sorted(b.fylker):
        mine = b.i_fylke.get(nr, [])
        rader.append((nr, b.fylker[nr]["navn"], t(len(mine))) + tuple(t(sum(1 for o in mine if g in b.grupper[o])) for g in regler.GRUPPER)
                     + (t(sum(1 for o in mine if b.sider[o]["eierform"] == "P")),))
    linjer += _tabell(("Fylke", "Navn", "Skoler", "b", "u", "vgs", "Private"), rader)
    linjer.append("")
    uten_skoler = sorted(nr for nr in b.kommuner if not b.i_kommune.get(nr))
    linjer.append(f"Kommuner uten noen skole med side: {len(uten_skoler)}"
                  + (" (" + ", ".join(f"{nr} {b.kommuner[nr]['navn']}" for nr in uten_skoler) + ")" if uten_skoler else "") + ".")
    linjer.append("")

    # ---------------------------------------------------------------- uten side
    linjer += ["## Aktive enheter uten side", ""]
    per_grunn, med_noe = Counter(), Counter()
    for orgnr, navn, grunn, gs, vgs, tall in b.uten_side:
        per_grunn[grunn] += 1
        if gs or vgs or tall:
            med_noe[grunn] += 1
    linjer.append(f"{t(len(b.uten_side))} aktive enheter i registeret får ikke side.")
    linjer.append("")
    linjer += _tabell(("Grunn", "Enheter", "Av dem med elever i siste elevtall eller publiserte tall"),
                      [(g, t(n), t(med_noe[g])) for g, n in sorted(per_grunn.items(), key=lambda x: (-x[1], x[0]))])
    linjer.append("")
    linjer += ["### Enheter med elever eller tall, men uten side", "",
               "Elever er siste elevtall (grunnskole og videregående). Tall er antall publiserte tall i de to siste "
               "periodene for tall i oppsettet.", ""]
    med = [x for x in b.uten_side if x[3] or x[4] or x[5]]
    linjer += _tabell(("Orgnr", "Navn", "Grunn", "Elever gs", "Elever vgs", "Tall"),
                      [(o, n, g, gs, vgs, tall) for o, n, g, gs, vgs, tall in
                       sorted(med, key=lambda x: (x[2], -((x[3] or 0) + (x[4] or 0)), x[0]))]) if med else ["Ingen."]
    linjer.append("")
    linjer += ["### Alle aktive enheter uten side", ""]
    linjer += _tabell(("Orgnr", "Navn", "Grunn", "Elever gs", "Elever vgs", "Tall"),
                      [(o, n, g, gs, vgs, tall or None) for o, n, g, gs, vgs, tall in
                       sorted(b.uten_side, key=lambda x: (x[2], regler.sorteringsnokkel(x[1]), x[0]))])
    linjer.append("")

    # ---------------------------------------------------------------- side til tross for flagg
    linjer += ["## Skoler med side som har et merkeflagg i registeret", "",
               "Flaggene internasjonal_skole, privatskole_kap6a og ingen_elever holder ikke en skole utenfor alene.", ""]
    for flagg in MERKEFLAGG:
        mine = sorted((o for o, x in b.sider.items() if any(f["kode"] == flagg for f in x.get("flagg", []))),
                      key=lambda o: (regler.sorteringsnokkel(b.sider[o]["navn"]), o))
        linjer.append(f"### {flagg}: {len(mine)} skoler med side")
        linjer.append("")
        if mine:
            linjer += _tabell(("Orgnr", "Navn", "Grupper", "Elever gs", "Elever vgs"),
                              [(o, b.sider[o]["navn"], "+".join(b.grupper[o]), b.gs_elever[o], b.vgs_elever[o]) for o in mine])
            linjer.append("")
    linjer += ["## Skoler med side uten elever i siste elevtall", "",
               f"{len(b.bare_tall)} skoler har side fordi de har publiserte tall i en av de to siste periodene. "
               "Gruppene deres følger av tallene.", ""]
    if b.bare_tall:
        linjer += _tabell(("Orgnr", "Navn", "Grupper", "Tall"),
                          [(o, b.sider[o]["navn"], "+".join(b.grupper[o]), b.antall_tall.get(o, 0)) for o in sorted(b.bare_tall)])
        linjer.append("")
    utenfor = []
    for o in sorted(b.sider):
        andre = [g for g in regler.GRUPPER if g in b.tallgrupper.get(o, ()) and g not in b.grupper[o]]
        if andre:
            utenfor.append((o, b.sider[o]["navn"], "+".join(b.grupper[o]), "+".join(andre)))
    linjer += ["## Skoler med publiserte tall i en gruppe de ikke har", "",
               f"{len(utenfor)} skoler med side har tall i de to siste periodene som hører til en gruppe skolen ikke har "
               "elever i etter siste elevtall. De tallene vises ikke.", ""]
    if utenfor:
        linjer += _tabell(("Orgnr", "Navn", "Skolens grupper", "Tall som ikke vises, hører til"), utenfor)
        linjer.append("")
    if b.utelat or b.ta_med:
        linjer += ["## Oppsettets egne valg", "",
                   f"- `oppsett/utelat.json`: {len(b.utelat)} enheter ({', '.join(sorted(b.utelat)) or 'ingen'})",
                   f"- `oppsett/ta_med.json`: {len(b.ta_med)} enheter, {len(b.ta_med_brukt)} fikk side "
                   f"({', '.join(sorted(b.ta_med_brukt)) or 'ingen'})", ""]

    # ---------------------------------------------------------------- eierens skoler
    linjer += ["## Skolene som traff eierens mønster", "",
               f"Mønsteret i `oppsett/eier.json` (`{b.eier['monster']}`, uten hensyn til store og små bokstaver) traff "
               f"{len(b.egne)} skoler med side.", ""]
    if b.egne:
        linjer += _tabell(("Orgnr", "Navn", "Kommune", "Grupper", "Eier i registeret"),
                          [(o, b.sider[o]["navn"], b.kommunevisning[b.sider[o]["kommune"]], "+".join(b.grupper[o]),
                            (b.sider[o].get("eier") or {}).get("navn")) for o in b.egne])
        linjer.append("")
    uten = [(o, n) for o, n, *_ in b.uten_side if b.eiermonster.search(n)]
    linjer.append("Enheter uten side som også treffer mønsteret: "
                  + (", ".join(f"{o} {n}" for o, n in sorted(uten)) if uten else "ingen") + ".")
    linjer.append("")

    # ---------------------------------------------------------------- samme type og størrelse
    linjer += ["## Skoler av samme type og størrelse", "",
               "Hvor mange skoler som fikk hver utgave av regelen. Regelen utvides når færre enn "
               f"{regler.MINSTE_LIKE} skoler (medregnet skolen selv) passer.", ""]
    linjer += _tabell(("Gruppe",) + UTVIDET, [(GRUPPENAVN[g],) + tuple(t(s["utvidet"][g][u]) for u in (0, 1, 2))
                                              for g in regler.ALLE_GRUPPER])
    linjer.append("")
    for tekst in s["utvidet_merknader"]:
        linjer.append(f"- {tekst}")
    linjer.append("")

    # ---------------------------------------------------------------- nivåord, få og celler
    linjer += ["## Nivåord mot landet", "",
               "Én telling for hver nøkkel med nivåregel i hver skolefil, for siste periode.", ""]
    linjer += _tabell(("Regel", "over", "som", "under", "ikke satt"),
                      [(regel,) + tuple(t(s["nivaaord"].get(regel, Counter())[o]) for o in ("over", "som", "under", "ikke satt"))
                       for regel in ("snitt", "intervall", "andel")])
    linjer.append("")
    linjer.append(f"Tall i siste periode merket «få elever» (n kjent og under {regler.MINSTE_ANTALL}): {t(s['faa'])}.")
    linjer.append("")
    linjer += ["## Celler i skolenes serier", ""]
    linjer += _tabell(("Celle", "Antall"), [(navn, t(s["celler"][kode])) for kode, navn in
                                            (("tall", "tall"), ("s", "«s» skjermet"), ("u", "«u» åpenbart feil"),
                                             ("g", "«g» skolen har ikke trinnet"), ("x", "«x» vises ikke"),
                                             ("null", "null, ikke publisert"))])
    linjer.append("")
    linjer.append(f"Celler som er null fordi kilden har en tom linje, der elevtallet samme periode viser at skolen ikke "
                  f"hadde trinnet: {t(s['tom_uten_trinn'])}. De får ikke «g», fordi «g» bare brukes når linjen mangler.")
    linjer.append("")

    # ---------------------------------------------------------------- skolebidrag
    linjer += ["## Skolebidrag", "",
               "Status i siste periode for skolene med side, per trinngruppe "
               f"(siste periode: {', '.join(f'{tr} {b.bidragsiste[tr]}' for tr in b.bidragsiste)}).", ""]
    statuser = ("over", "som", "under", "ikke_beregnet", "privat")
    linjer += _tabell(("Trinngruppe",) + statuser + ("I alt",),
                      [(tr,) + tuple(t(s["bidragstatus"][tr][st]) for st in statuser) + (t(sum(s["bidragstatus"][tr].values())),)
                       for tr in s["bidragstatus"]])
    linjer.append("")
    linjer.append("Private skoler med tall i siste periode (får status etter tallet): "
                  + (", ".join(s["privat_med_tall"]) if s["privat_med_tall"] else "ingen") + ".")
    linjer.append(f"Private skoler med status «privat» og eldre tall i historikken: {t(s['privat_med_historikk'])}.")
    linjer.append(f"Skolebidrag i siste periode som ikke vises fordi skolen ikke har gruppen trinngruppen hører til: "
                  f"{t(len(s['bidrag_utenfor_gruppe']))}"
                  + (" (" + ", ".join(s["bidrag_utenfor_gruppe"]) + ")" if s["bidrag_utenfor_gruppe"] else "") + ".")
    linjer.append("")

    # ---------------------------------------------------------------- gamle numre
    linjer += ["## Gamle kommune- og fylkesnumre", "",
               "Linjer under et gammelt nummer flyttes til dagens nummer bare når registeret sier «en-til-en», og bare "
               "for perioder der dagens nummer ikke har linje.", "",
               f"- Flyttet til dagens kommunenummer: {t(s['flyttet']['K'])} linjer. Til dagens fylkesnummer: {t(s['flyttet']['F'])}.",
               f"- Ikke flyttet, selv om det gamle nummeret har tall og dagens nummer har en linje uten tall i samme periode: "
               f"{t(s['ikke_flyttet_tall']['K'] + s['ikke_flyttet_tall']['F'])} linjer. Tallet vises da ikke."]
    if s["ikke_flyttet_enheter"]:
        navn = []
        for enhet in sorted(s["ikke_flyttet_enheter"]):
            register = b.kommuner if enhet[0] == "K" else b.fylker
            navn.append(f"{enhet[1:]} {register[enhet[1:]]['navn']}")
        linjer.append(f"  Gjelder: {', '.join(navn)}.")
    linjer.append("")

    linjer += ["## Forbehold fra katalogen som ikke er tatt med", "",
               "Et forbehold som nevner organisasjonsnummeret til en enhet uten side, tas ikke med i `meta.json`, "
               "fordi enheter uten side ikke skal stå i filene.", ""]
    if s["forbehold_utelatt"]:
        linjer += [f"- `{ind}`: {tekst}" for ind, tekst in s["forbehold_utelatt"]]
    else:
        linjer.append("Ingen.")
    linjer.append("")

    # ---------------------------------------------------------------- kontroller
    linjer += ["## Kontroller", ""]
    linjer += _tabell(("Kontroll", "Resultat", "Grunnlag eller avvik"), b.kontroller)
    linjer.append("")
    return "\n".join(linjer)
