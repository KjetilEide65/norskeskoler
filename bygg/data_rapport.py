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
    linjer += [f"- Versjon (de første 12 tegnene av SHA-256 over alle filene i sortert rekkefølge, med `meta.json` slik den "
               f"er med tomt versjonsfelt): `{b.versjon}`"]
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
                  f"{t(len(b.reg_ikke_aktive))} som ikke er aktive. De to siste gruppene får ikke side. De av dem som har "
                  "elever eller publiserte tall, står i egen tabell under.")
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
               "periodene for tall i oppsettet. Skolebidrag regnes ikke som publisert tall her: en enhet som bare har "
               "skolebidrag, får ikke side av den grunn.", ""]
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

    # ---------------------------------------------------------------- utenfor skolelisten
    linjer += ["## Enheter utenfor registerets skoleliste med elever eller tall", "",
               "Enheter som ikke står blant de aktive skolene i registeret, men som har elever i siste elevtall eller "
               "publiserte tall i de to siste periodene. De får ikke side og vurderes ikke. Flytter registeret en vanlig "
               "skole hit ved en ny henting, skal den synes i denne tabellen.", ""]
    if b.utenfor_med_noe:
        per_sted = Counter(x[2] for x in b.utenfor_med_noe)
        linjer.append(f"{t(len(b.utenfor_med_noe))} enheter: " + ", ".join(f"{t(n)} {hvor}" for hvor, n in sorted(per_sted.items())) + ".")
        linjer.append("")
        linjer += _tabell(("Orgnr", "Navn", "Hvor i registeret", "Elever gs", "Elever vgs", "Tall", "Tallene hører til"),
                          sorted(b.utenfor_med_noe, key=lambda x: (x[2], -((x[3] or 0) + (x[4] or 0)), -x[5], x[0])))
    else:
        linjer.append("Ingen.")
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
               f"{len(b.bare_tall)} skoler har side fordi de har publiserte tall i nyeste periode (grunnskole {b.nyeste['gs']}, "
               f"videregående {b.nyeste['vgs']}). Gruppene deres følger av tallene i de to siste periodene.", ""]
    if b.bare_tall:
        linjer += _tabell(("Orgnr", "Navn", "Grupper", "Tall"),
                          [(o, b.sider[o]["navn"], "+".join(b.grupper[o]), b.antall_tall.get(o, 0)) for o in sorted(b.bare_tall)])
        linjer.append("")
    linjer += ["## Grupper som ikke teller fordi skolen har for få elever der", "",
               f"En skole regnes ikke med i en gruppe når den har under {regler.MINSTE_I_GRUPPE} elever på gruppens trinn og de er "
               f"under {regler.MINSTE_ANDEL_I_GRUPPE} prosent av skolens elever. Det gjelder {len(b.faa_i_gruppen)} skoler med side. En "
               "skole med skolebidrag i siste periode for trinnene beholder gruppen.", ""]
    if b.faa_i_gruppen:
        linjer += _tabell(("Orgnr", "Navn", "Gruppe som ikke teller", "Elever på gruppens trinn", "Elever i alt"),
                          [(o, b.sider[o]["navn"], GRUPPENAVN[g], n, alle) for o, g, n, alle in sorted(b.faa_i_gruppen)])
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
    linjer.append("«g» settes når kilden ikke har noe tall (linjen mangler, er tom eller har råverdi 0) og elevtallet samme "
                  "periode viser at skolen ikke hadde elever på trinnet. Uten elevtall for perioden står cellen som null. Har "
                  "skolen et tall eller et skjermet tall for trinnet samme periode, settes ikke «g». Elevtallet på trinnet står da "
                  f"som 0: {t(s['g_ikke_satt'])} celler.")
    linjer.append(f"- «g» der kilden har en tom linje: {t(s['g_fra_tom'])} celler.")
    linjer.append(f"- «g» der kilden har råverdi 0 (lærertetthet 0,00): {t(s['g_fra_null'])} celler.")
    linjer.append(f"- «u» der kilden har råverdi 0 og skolen hadde elever på trinnene: {t(s['u_fra_null'])} celler.")
    linjer.append("")

    # ---------------------------------------------------------------- tall som ikke vises
    linjer += ["## Tall som ikke vises fordi de ville røpet et skjermet tall", "",
               "Områdets celle settes til «x» når et skjermet skoletall ellers kunne regnes ut nøyaktig. Enheter uten side "
               "telles med. Grunnene er: nøyaktig én enhet er skjermet (medianer er unntatt når området har mer enn én skole "
               "med åpent tall), områdets andel er 0 eller 100, områdets antall minus de åpne enhetene er 0 eller alle, "
               "eller to av de tre tallene samlet, studieforberedende og yrkesfag ga det tredje.", ""]
    grunner = (("en", "Nøyaktig én enhet er skjermet"), ("ytter", "Andelen er 0 eller 100"), ("rest", "Resten er 0 eller alle"),
               ("svar", "Et skjermet enkeltspørsmål ved en skole er nesten kjent"),
               ("alene", "Siden viser bare én skole med tallet, og den er skjermet"),
               ("smalt", "Snittet til en skjermet skole er nesten kjent"),
               ("sammen", "En andel for fritatt eller ikke deltatt på trinnet er lukket"),
               ("del", "To av tre ga det tredje"))
    linjer += _tabell(("Grunn", "Celler for kommuner", "Celler for fylker"),
                      [(navn, t(s["skjult_grunn"]["K"][kode]), t(s["skjult_grunn"]["F"][kode])) for kode, navn in grunner])
    linjer.append("")
    skoler_del = sorted(x for x in b.del_skjult if len(x[1]) == 9)
    linjer.append(f"Et samlet tall for en skole settes til «x» når det er 0 eller 100 og en av delene er skjermet: {t(len(skoler_del))} "
                  "celler. Det samme gjelder kommuner og fylker: " + t(len(b.del_skjult) - len(skoler_del)) + ".")
    linjer.append("")
    hvem = Counter("skoler" if len(x[1]) == 9 else "kommuner" if x[1][0] == "K" else "fylker" for x in b.sporsmaal_skjult)
    linjer.append("Et tall i Elevundersøkelsen settes til «x» når det ligger så nær enden av skalaen at et skjermet enkeltspørsmål i det må "
                  f"ligge i et område på høyst {str(regler.SMALT_OMRAADE).replace('.', ',')} poeng: {t(hvem['skoler'])} celler for skoler, "
                  f"{t(hvem['kommuner'])} for kommuner og {t(hvem['fylker'])} for fylker.")
    linjer.append("")
    familier = sorted(set(s["skjult_utledbar"]["K"]) | set(s["skjult_utledbar"]["F"]))
    linjer += _tabell(("Indikator", "Celler for kommuner", "Celler for fylker"),
                      [(i, t(s["skjult_utledbar"]["K"][i]), t(s["skjult_utledbar"]["F"][i])) for i in familier]
                      + [("I alt", t(sum(s["skjult_utledbar"]["K"].values())), t(sum(s["skjult_utledbar"]["F"].values())))])
    linjer.append("")
    linjer.append(f"Av dem i siste periode: {t(s['skjult_utledbar_siste']['K'])} for kommuner og "
                  f"{t(s['skjult_utledbar_siste']['F'])} for fylker.")
    linjer.append("")
    linjer.append("Ikke stengt, og godtatt i docs/beslutninger.md punkt 5: verdien bak et skjermet tall kan i noen tilfeller "
                  "anslås, for eksempel når en stor og en svært liten skole er skjermet i samme kommune. Den kan ikke regnes ut "
                  "nøyaktig, fordi tallene er avrundet. Bygget teller ikke disse veiene.")
    linjer.append("")
    linjer.append("Svarprosenten settes til «x» når ingen av de andre tallene fra samme undersøkelse, trinn og periode står "
                  "åpent med antall, og minst ett av dem er skjermet. For en kommune eller et fylke settes den også til «x» når "
                  "nøyaktig én skole med side har den som «x», eller når den er 0 eller 100 og minst én skole har den som «x» "
                  f"({t(s['svar_skjult_en_skole']['K'])} celler for kommuner og {t(s['svar_skjult_en_skole']['F'])} for fylker). I alt "
                  f"{t(s['svar_skjult']['S'])} celler for skoler, {t(s['svar_skjult']['K'])} for kommuner og "
                  f"{t(s['svar_skjult']['F'])} for fylker.")
    linjer.append("")
    linjer += ["## Andeler som ikke vises fordi nevneren er under 5 personer", "",
               f"En andel i prosent settes til «x» når den er regnet av færre enn {regler.MINSTE_NEVNER} personer. Mobbetall er "
               "unntatt og følger kilden. Oppgir kilden ikke nevneren (svarprosent, fritatt og ikke deltatt), brukes det største av "
               "elevtallet på trinnet samme skoleår og antallet som svarte eller deltok. Er begge ukjente, vises andelen.", ""]
    skjult = s["nevner_skjult"]
    linjer += _tabell(("Indikator", "Celler for skoler", "Celler for kommuner", "Celler for fylker"),
                      [(i, t(skjult["S"][i]), t(skjult["K"][i]), t(skjult["F"][i]))
                       for i in sorted(i for i in set(skjult["S"]) | set(skjult["K"]) | set(skjult["F"])
                                       if skjult["S"][i] or skjult["K"][i] or skjult["F"][i])]
                      + [("I alt",) + tuple(t(sum(skjult[x].values())) for x in "SKF")])
    linjer.append("")

    # ---------------------------------------------------------------- dekning
    linjer += ["## Dekning i siste periode", "",
               "Hvor mange skoler med side som har tall i siste periode og i perioden før, per nøkkel. Bygget stopper når "
               "siste periode har under halvparten så mange som perioden før (og perioden før hadde minst 20). "
               "Tabellen viser de 15 nøklene med lavest dekning, og skolebidraget.", ""]
    dekning = [(navn, siste, a, forrige, bb, (a / bb if bb else None)) for navn, siste, a, forrige, bb in s["dekning"]]
    lavest = sorted((d for d in dekning if d[5] is not None and not d[0].startswith("skolebidrag")), key=lambda d: (d[5], d[0]))[:15]
    lavest += [d for d in dekning if d[0].startswith("skolebidrag")]
    linjer += _tabell(("Tall", "Siste periode", "Skoler med tall", "Perioden før", "Skoler med tall", "Forhold"),
                      [(navn, siste, t(a), forrige, t(bb), "" if f is None else f"{f:.2f}".replace(".", ","))
                       for navn, siste, a, forrige, bb, f in lavest])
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

    linjer.append("Samletall for private skoler i et fylke som ikke tas med, fordi færre enn "
                  f"{regler.MINSTE_PRIVATE} private skoler med trinnene har side der: "
                  + (", ".join(f"{b.fylker[nr]['navn']} {trinn} ({n})" for nr, trinn, n in s["bidrag_priv_utelatt"]) or "ingen") + ".")
    linjer.append("")

    # ---------------------------------------------------------------- gjennomføring og navn
    g = b.gjennomforing
    linjer += ["## Gjennomføring fra Statistisk sentralbyrå", "",
               f"{g.v['kildelinje']} Siste kull begynte høsten {g.siste}. Tallene står bare i fylkes- og landsfilene.", ""]
    linjer += _tabell(("Fylke", "Områder i filen"), [(f"{nr} {post['navn']}", ", ".join(f"{d['navn']} ({d['kull'][0]}–{d['kull'][-1]})" for d in post["ssb"]))
                                                     for nr, post in sorted(g.kobling.items())])
    linjer += ["", "## Skoler som vises med et annet navn enn i registeret", "",
               f"{len(b.tekster.visningsnavn)} skoler, fra «visningsnavn» i oppsett/tekster.json.", ""]
    linjer += _tabell(("Orgnr", "Navn i registeret", "Navn på nettstedet", "Slag"),
                      [(x["orgnr"], x["registernavn"], x["visningsnavn"], x.get("slag")) for x in b.tekster.visningsnavn])
    linjer.append("")

    # ---------------------------------------------------------------- mestringsnivå og tilbud
    m = b.tilbud.stat
    linjer += ["## Mestringsnivå, programområder, fag og SFO", "",
               f"- Mestringsnivå: {t(m['hel'])} hele fordelinger for skoler vises. {t(m['skjermet'])} er skjermet, og av dem er {t(m['delvis'])} "
               f"bare delvis skjermet i kilden og vises likevel som skjermet. {t(m['faa_deltok'])} vises ikke fordi færre enn 5 deltok. "
               f"{t(m['fylke_skjult'])} fordelinger for fylker vises ikke fordi de ville røpet et skjermet skoletall.",
               f"- Programområder {b.tilbud.omr_periode}: {t(m['omr'])} skoler. Områdene står uten antall.",
               f"- Fag på 8.–10. trinn {b.tilbud.fag_periode}: {t(m['fag'])} skoler med minst én linje i kilden. Ved {t(m['fag_faa'])} "
               f"skoler vises ikke fagene, fordi færre enn {regler.MINSTE_ELEVER_VIST} elever går på trinnene.",
               f"- SFO {b.tilbud.sfo_periode}: {t(m['sfo'])} skoler med minst én linje i kilden. {t(m['sfo_feil'])} tall er åpenbart feil («u»), og "
               f"{t(m['barn_faa'])} skoler har færre enn {regler.MINSTE_ELEVER_VIST} barn («x»).", ""]

    # ---------------------------------------------------------------- gamle numre
    linjer += ["## Gamle kommune- og fylkesnumre", "",
               "Linjer under et gammelt nummer flyttes til dagens nummer bare når registeret sier «en-til-en». En tom linje "
               "under dagens nummer regnes som ingen linje. Har dagens nummer et tall, et skjermet tall eller et ugyldig "
               "tall for perioden, vinner det.", "",
               f"- Flyttet til dagens kommunenummer: {t(s['flyttet']['K'])} linjer. Til dagens fylkesnummer: {t(s['flyttet']['F'])}.",
               f"- Av dem flyttet over en tom linje under dagens nummer: {t(s['flyttet_over_tom']['K'])} for kommuner og "
               f"{t(s['flyttet_over_tom']['F'])} for fylker.",
               f"- Ikke flyttet, fordi dagens nummer har et skjermet eller ugyldig tall i samme periode mens det gamle nummeret "
               f"har et tall: {t(s['ikke_flyttet_tall']['K'] + s['ikke_flyttet_tall']['F'])} linjer. Dagens linje vises."]
    if s["ikke_flyttet_enheter"]:
        navn = []
        for enhet in sorted(s["ikke_flyttet_enheter"]):
            register = b.kommuner if enhet[0] == "K" else b.fylker
            navn.append(f"{enhet[1:]} {register[enhet[1:]]['navn']}")
        linjer.append(f"  Gjelder: {', '.join(navn)}.")
    linjer.append("")

    koder, antall_linjer, antall_tall = s["ukjente_omraader"]
    linjer.append(f"Linjer under kommune- og fylkeskoder registeret ikke kjenner, verken som dagens eller som gamle: "
                  f"{t(antall_linjer)} linjer under {len(koder)} koder, hvorav {t(antall_tall)} tall. De vises ikke. "
                  "Ingen av dem har tall i siste periode (da stopper bygget).")
    if koder:
        linjer.append(f"  Kodene: {', '.join(koder)}.")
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
