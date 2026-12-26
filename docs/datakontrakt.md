# Datakontrakt for nettsidene

Dette er avtalen mellom byggeløpet (`bygg/bygg_data.py`) og sidene under `nettside/`.
Bygget skriver filene under `nettside/data/`. Sidene leser bare disse filene.
Reglene for hva som vises og hvorfor, står i `docs/beslutninger.md`. Der de to dokumentene er uenige, gjelder beslutningene, og kontrakten rettes.

Alle filer er UTF-8 JSON, uten byterekkefølgemerke, med nøkler i fast rekkefølge, slik at to bygg av samme inndata gir like byte.
Nettleseren regner ikke ut tall og runder aldri. Alt som vises, står ferdig i filene.

## 1. Felles begreper

### Celle

En celle er verdien av ett tall for én enhet i én periode. Den er alltid én av disse:

| Verdi | Betyr | Tekst på siden |
|---|---|---|
| tall | Publisert tall, ferdig avrundet til indikatorens antall desimaler | tallet |
| `"s"` | Skjermet i kilden | «Skjermet av Utdanningsdirektoratet av hensyn til personvern» |
| `"u"` | Tallet i kilden er åpenbart feil | «Tallet i kilden er åpenbart feil» |
| `"g"` | Skolen hadde ikke trinnet eller tilbudet | «Skolen har ikke trinnet» |
| `"x"` | Kilden har tallet, men det vises ikke på nettstedet | «Vises ikke» med forklaring fra indikatoren |
| `null` | Ikke publisert | «Ikke publisert» |

Tegnet `"x"` brukes i disse tilfellene, og bare der. Hver indikator som har slike celler, har forbeholdet som forklarer dem, i `forbehold` i `meta.json`. Med «enhet» menes alle skoler i registeret, med eller uten side.

| Tilfelle | Gjelder |
|---|---|
| Mobbetall før 2023-24 | Skoler, kommuner og fylker med bare én kommune (Oslo) |
| Nøyaktig én enhet i området har tallet skjermet i kilden. Unntak: medianer, når området har mer enn én skole med åpent tall | Kommuner og fylker |
| Andelen er 0 eller 100, og minst én enhet i området har den skjermet | Kommuner og fylker |
| Områdets antall minus de åpne enhetene er nøyaktig 0, eller nøyaktig alle som er igjen, og minst én enhet er skjermet | Kommuner og fylker |
| Det samlede tallet er 0 eller 100 prosent, og studieforberedende eller yrkesfag er skjermet | Skoler, kommuner og fylker |
| Tallet i Elevundersøkelsen gjør et skjermet enkeltspørsmål nesten kjent: spørsmålet må da ligge innenfor høyst 0,6 poeng (`inngaarI` i oppsettet sier hvilke tall det gjelder) | Skoler, kommuner og fylker |
| Områdets tall og de åpne skolene gir tallet til den ene skolen som er lukket etter linjen over, så nøyaktig at spørsmålet er nesten kjent likevel | Kommuner og fylker |
| Siden viser bare én skole med tallet (cellen er et tall eller `"s"` i skolefilen), og den er `"s"`. Gjelder ikke svarprosenten | Kommuner og fylker |
| Snittet til en skjermet enhet må ligge innenfor et smalt område når områdets tall og de åpne enhetene er kjent: 0,6 på skalaene 1–5 og 1–6, 6 for grunnskolepoeng | Kommuner og fylker |
| Fritatt eller ikke deltatt på nasjonale prøver, når minst én av andelene for samme trinn og periode er `"s"`, i noen av prøvene (for områder også `"x"` etter linjene over) | Skoler, kommuner og fylker |
| Andelen for studieforberedende eller yrkesfag når det samlede tallet er åpent og den andre delen gjelder færre enn 5 personer | Skoler, kommuner og fylker |
| Nøyaktig ett av de tre tallene samlet, studieforberedende og yrkesfag er `"s"`, eller `"x"` etter linjene over: da er ett til `"x"`. Det samme gjelder utfallene som summerer til `vovergang.ikke_progresjon` | Kommuner og fylker |
| Andel i prosent regnet av færre enn 5 personer (ikke mobbing). Oppgir kilden ikke nevneren, er den det største av elevtallet på trinnet samme skoleår og antallet som svarte eller deltok | Skoler, kommuner og fylker |
| Svarprosent der minst ett av de andre tallene fra undersøkelsen er skjermet eller vises ikke for samme trinn og periode, og ingen av dem vises med antall | Skoler, kommuner og fylker |
| Svarprosent der nøyaktig én skole med side i området har `"x"`, eller der den er 0 eller 100 og minst én har det | Kommuner og fylker |
| Fordeling på mestringsnivå der færre enn 5 elever deltok, eller som ville røpet en skjermet skole | Skoler og fylker |
| Færre enn 5 barn i SFO | Skoler (`tilbud.sfo.barn`) |
| Færre enn 5 elever på 8.–10. trinn i siste elevtall | Skoler (hver faggruppe i `tilbud.fag`) |

Landstallet er aldri `"x"`. Siden kan derfor ikke anta én bestemt grunn for en `"x"`: den viser indikatorens forbehold.

Tegnet `"g"` brukes bare for skoler, og etter denne regelen:

- Kilden har ikke noe tall (linjen mangler, er tom eller har råverdi 0), og skolens elevtall samme periode viser 0 elever på trinnene tallet gjelder. For elevtallet på et trinn er `"g"` det samme som 0 elever, i grunnskolen og i videregående.
- `"g"` settes aldri når skolen har et tall eller et skjermet tall for samme trinn og periode. Elevtallet på trinnet er da `0`, og et annet tall er `null`.
- Uten elevtall for perioden er cellen `null`. Tall med kalenderår som periode (overgangene i videregående) får derfor aldri `"g"`.

Lærertetthet 0,00 i kilden er `"u"` når skolen hadde elever på trinnene, og `"g"` når den ikke hadde det. For kommuner og fylker er en tom linje for elevtallet på et trinn `0` når området har elevtall samme år.

### Serie

En serie er en liste med rader `[periode, celle, n]`, eldste først, med én rad for hver periode indikatoren har landstall for.
`n` er antallet bak tallet (elever, svar eller lærere, se indikatorens `nBetyr`) og er `null` når antallet ikke finnes. **`n` er alltid `null` når cellen ikke er et tall.**

### Nøkkel for tall

`"<ind>|<variant>"`, for eksempel `"eu.trivsel|10"`. `ind` og `variant` er de samme som i mellomlageret og i `oppsett/indikatorer.json`.

### Sammenligningsgruppe

`b` barnetrinn (elever på 1.–7. trinn), `u` ungdomstrinn (8.–10.), `vgs` videregående, og `gs` hele grunnskolen (brukes bare for tall med variant «alle»).
Hvilken gruppe et tall hører til, følger av varianten: 1–7, «1-4», «5-7» og «1-7» er `b`. 8–10 og «8-10» er `u`. Varianter som begynner med «vg», og variant «alle» på indikatorer for videregående, er `vgs`. Variant «alle» på indikatorer for grunnskolen er `gs`.

### Nivå mot landet

`nv` er `"over"`, `"som"`, `"under"` eller `null`. Ordet gjelder tallverdien, ikke om den er bra. Regelen står i `docs/beslutninger.md` punkt 5, med disse presiseringene:

- Sammenligningen gjelder skolens tall og landstallet for samme indikator, variant og periode (siste periode). Nivået regnes av tallene slik de står i filene, etter avrunding.
- `snitt` (Elevundersøkelsen): standardfeil = standardavvik / kvadratrot av antall svar. «Over» eller «under» når forskjellen er større enn 1,96 standardfeil **og** minst 0,3.
- `intervall` (nasjonale prøver): «over» når nedre grense i skolens intervall er høyere enn landstallet, «under» når øvre grense er lavere.
- `andel`: eksakt binomisk prøving. Skolens antall treff k er andelen ganger n, rundet til nærmeste hele tall. Med landets andel p er halen sannsynligheten for k eller færre av n når k ligger på eller under n × p, og for k eller flere når k ligger over. «Over» eller «under» når to ganger halen er høyst 0,05 **og** forskjellen er minst 2,0 prosentpoeng.
- `nv` er `null` når indikatoren ikke har nivåregel, når noe av grunnlaget mangler, eller når `n` er under 20. For tall fra Elevundersøkelsen er `nv` også `null` når svarprosenten for trinnet i siste periode er under 50.
- `faa` er `true` når `n` i siste periode er kjent og under 20, og `nBetyr` begynner med «Antall elever» eller «Antall svar». Da vises tallet med teksten «få elever, tallet svinger mye fra år til år». For tall der antallet er lærere, er `faa` alltid `false`.

### Fordeling

En fordeling er `[p10, p50, p90, antall]` for skolene i en gruppe og et område, for siste periode, eller `null` når færre enn 10 skoler har tall.
Bare skoler med side, med tall i skolefilen, og med `n` på minst 20 (der `n` finnes) er med. Prosentilene regnes med lineær interpolasjon og rundes som indikatoren.

### Skolebidrag

`status` er én av:

| Status | Betyr |
|---|---|
| `over` | Hele usikkerhetsintervallet ligger over null: «Over forventet» |
| `som` | Intervallet overlapper null: «Som forventet» |
| `under` | Hele intervallet ligger under null: «Under forventet» |
| `ikke_beregnet` | Offentlig grunnskole med trinnet, uten tall i siste periode |
| `privat` | Privat grunnskole: Udir publiserer ikke skolebidrag per privat skole |

Regelen bruker tallene slik kilden oppgir dem. `over` krever at nedre grense er større enn 0, `under` at øvre grense er mindre enn 0.
Videregående skoler har ingen skolebidrag (`bidrag` er en tom liste og `bidragGrunn` er `"vgs"`).

## 2. `meta.json`

```json
{
  "proveversjon": true,
  "hentet": "2026-12-25",
  "versjon": "<12 tegn, avledet av alle filene>",
  "eier": {"navn": "Akademiet", "bunntekst": "…", "skoletekst": "…", "skoler": ["919233532"]},
  "kilder": [{"id": "nsr", "navn": "Nasjonalt skoleregister", "utgiver": "Utdanningsdirektoratet", "hentet": "2026-12-25", "versjon": null,
              "lisens": {"navn": "Norsk lisens for offentlige data (NLOD)", "lenke": "https://…"}}],
  "antall": {"skoler": 0, "b": 0, "u": 0, "vgs": 0, "kommuner": 357, "fylker": 15},
  "deler": [{"id": "miljo", "navn": "…", "ingress": "…"}],
  "merker": {"standpunkt": "…", "ujustert": "…", "inntak": "…"},
  "variantnavn": {"10": "10. trinn"},
  "grupper": {"b": {"navn": "Barnetrinn", "flertall": "skoler med barnetrinn"}},
  "celletekst": {"s": "…", "u": "…", "g": "…", "x": "…", "null": "…"},
  "fylker": [{"nr": "03", "navn": "Oslo", "skoler": 0}],
  "ind": {
    "eu.trivsel": {
      "navn": "<kildens navn på tallet, eller navnet i oppsett/tekster.json>",
      "kort": "Trivsel",
      "forklaring": "…",
      "enhet": "gjennomsnitt på skala 1–5",
      "des": 1,
      "lavBedre": false,
      "del": "miljo",
      "rang": "hoved",
      "rolle": null,
      "til": null,
      "nivaa": "snitt",
      "liste": true,
      "merke": [],
      "vis": {"b": {"hoved": ["7"], "flere": ["5", "6"]}},
      "kilde": "…",
      "nBetyr": "…",
      "forbehold": ["<høyst tre>"],
      "aarForbehold": {"2022-23": ["…"]},
      "perioder": {"10": ["2021-22", "2022-23"]},
      "siste": {"10": "2026-27"},
      "land": {"10": 4.1}
    }
  },
  "bidrag": {
    "perioder": {"1-4": ["…"], "5-7": ["…"], "8-10": ["…"]},
    "siste": {"1-4": "2024+2025", "5-7": "2024+2025", "8-10": "2024+2025"},
    "enhet": {"1-4": "skalapoeng", "5-7": "skalapoeng", "8-10": "karakterpoeng"},
    "kilde": "…",
    "forbehold": ["…"]
  },
  "mestring": {
    "navn": "Mestringsnivå", "forklaring": "…", "nBetyr": "…", "merke": ["ujustert"],
    "nivaaer": {"np.lesing|5": 3, "np.lesing|8": 5},
    "perioder": {"np.lesing|5": ["2022-23", "…"]},
    "siste": {"np.lesing|5": "2026-27"},
    "land": {"np.lesing|5": ["2026-27", [28.0, 47.8, 24.2], 56527]},
    "kilde": "…", "forbehold": ["…"], "aarForbehold": {"2022-23": ["…"]}
  },
  "tilbud": {
    "programomraader": {"navn": "…", "forklaring": "…", "periode": "2025-26", "utdanningsprogram": [["ba", "Bygg- og anleggsteknikk", "yrkesfag"]], "kilde": "…", "forbehold": ["…"]},
    "fag": {"navn": "…", "forklaring": "…", "periode": "2026-27", "grupper": {"valgfag": "Valgfag"}, "kilde": "…", "forbehold": ["…"]},
    "sfo": {"navn": "SFO", "forklaring": "…", "periode": "2026-27", "pris": {"heltid13": "Heltidsplass, 1.–3. trinn"},
            "timer": {"heltid": "Heltidsplass"}, "barn": "Barn i SFO", "kilde": "…", "forbehold": ["…"], "medianForbehold": "…"}
  },
  "gjennomforing": {
    "navn": "Fullført videregående", "forklaring": "…",
    "ind": {"vfullfort": {"navn": "…", "kort": "Fullførte videregående", "forklaring": "…", "enhet": "prosent", "des": 1,
                          "lavBedre": false, "nBetyr": "…", "forbehold": ["…"], "aarForbehold": {"2016": ["…"]}}},
    "variantnavn": {"alle": "Alle elever", "vg1.SFB": "Begynte på studieforberedende", "vg1.YRK": "Begynte på yrkesfag"},
    "perioder": ["2014", "…", "2019"], "periodenavn": {"2019": "Begynte høsten 2019"}, "siste": "2019",
    "land": {"vfullfort|alle": [81.8, 65293]},
    "kilde": "<kildelinje med lisens>", "lenke": "https://…", "lisens": {"navn": "CC BY 4.0", "lenke": "https://…"},
    "forbehold": ["…"]
  },
  "fellesForbehold": {"vgs": "…", "fylker": "…"}
}
```

- `eier.skoler` er organisasjonsnumrene til skolene med side der `egen` er `true`, sortert. Sidene bruker listen til å merke eierens skoler der de foreslås på en annen skoles side.
- `ind`, `bidrag`, `mestring`, `tilbud`, `gjennomforing` og `fellesForbehold` står i den rekkefølgen, sist i filen.
- **Tekstene** (`navn` der kildens navn ikke egner seg, `forklaring`, `nBetyr`, `kilde`, `forbehold` og `aarForbehold`) er de ferdige tekstene i `oppsett/tekster.json`. Bygget slår opp hver tekst i katalogene og oppsettet der, og stopper når en av dem ikke er vurdert. `nBetyr` begynner alltid med «Antall elever», «Antall svar» eller «Antall lærere».
- `gjennomforing` er tallene fra Statistisk sentralbyrå for fylker og landet. De har egne navn på variantene: `variantnavn` øverst i filen skal ikke brukes. Perioden er året elevene begynte, og vises alltid med `periodenavn`. `kilde` skal stå ved tallene, med `lenke` og `lisens`. `land` er `[andel, antall elever]` i siste periode.
- `fellesForbehold` gjelder flere tall: `vgs` når skolen eller fylket sammenlignes med fylkets eller landets tall i videregående, og `fylker` når serier for fylker i videregående mangler tidlige år.
- `kilder[].lisens` er lisensen kilden selv oppgir.
- `perioder` og `siste` gjelder landstallet: `siste` er nyeste periode der landet har tall for varianten. `land` er landets tall i den perioden, det samme som siste rad i `land.json`. Skolesiden trenger derfor ikke hente `land.json` for å vise landet ved siden av skolen.
- `rolle` og `til` knytter et tall til tallet det vises under. `rolle` er `"studieforberedende"` eller `"yrkesfag"` når tallet er en del av tallet i `til`, for eksempel `vsluttet.yrk` under `vsluttet`. De delte tallene har `rang` `"detalj"` og står ikke i tabeller eller lister. De andre rollene er `svarprosent`, `fritatt`, `ikke_deltatt`, `elevtall` og `program`.
- `mestring` og `tilbud` beskriver feltene med samme navn i skole-, fylkes- og landsfilene. Tekstene kommer fra `oppsett/tilbud.json`. `tilbud.sfo.pris` og `.timer` er navnene på feltene i skolefilen.
- `ind` inneholder nøyaktig indikatorene i `oppsett/indikatorer.json`.
- `versjon` brukes av sidene som tillegg i adressen når datafiler hentes, så en gammel kopi i nettleseren ikke blandes med ny. Den er de første 12 tegnene av SHA-256 over alle filene i sortert rekkefølge, der `meta.json` inngår slik den er med tomt versjonsfelt. Versjonen endres derfor også når bare en tekst i `meta.json` endres.
- `forbehold` har høyst tre tekster: først de som er vurdert for tallet, og etter dem byggets egne forklaringer på hvorfor noen celler er `"x"`. De siste tas bare med for indikatorer som har slike celler. Blir det flere enn tre, stopper bygget.

## 3. `sok.json`

```json
{
  "skoler": [["974590824", "Ris skole", "0301", "u", "O"]],
  "kommuner": [["0301", "Oslo", "03"]],
  "fylker": [["03", "Oslo"]],
  "registernavn": {"973616870": "Holmen videregående skole skole"}
}
```

Rad for skole: organisasjonsnummer, navn, kommunenummer, grupper som streng (`b`, `u`, `bu`, `v`, `buv` osv., der `v` er videregående) og eierform (`O` eller `P`). Sortert på navn, så organisasjonsnummer.
`registernavn` har navnet i Nasjonalt skoleregister for skolene som vises med et annet navn, sortert på organisasjonsnummer. Søket bør treffe på begge navnene, og vise navnet i `skoler`.

## 4. `skole/<orgnr>.json`

```json
{
  "orgnr": "974590824",
  "navn": "Ris skole",
  "registernavn": null,
  "kommune": {"nr": "0301", "navn": "Oslo"},
  "fylke": {"nr": "03", "navn": "Oslo"},
  "eierform": "O",
  "eier": "Oslo kommune",
  "egen": false,
  "adr": {"gate": "Ris skolevei 24A", "postnr": "0373", "sted": "Oslo"},
  "pos": [59.94617, 10.70866],
  "nett": "https://ris.osloskolen.no/",
  "maalform": "B",
  "grupper": ["u"],
  "elever": {
    "periode": "2026-27",
    "alle": 644,
    "trinn": {"8": 210, "9": 215, "10": 219},
    "program": [],
    "serie": [["2021-22", 630, null]]
  },
  "like": {
    "u": {"regel": "…", "utvidet": 0, "antall": 34, "skoler": [["<orgnr>", "<navn>", "<kommunenavn>", 610]]}
  },
  "bidrag": [
    {
      "trinn": "8-10",
      "status": "over",
      "periode": "2024+2025",
      "v": 1.5, "lav": 0.7, "hoy": 2.3, "n": 467,
      "faktisk": 44.7, "forventet": 43.3,
      "historikk": [["2022+2023", "som", 0.4, -0.5, 1.3, 455]],
      "fordeling": {
        "kommune": [0, 0, 0, 0],
        "fylke": [0, 0, 0, 0],
        "land": [0, 0, 0, 0],
        "like": [0, 0, 0, 0]
      }
    }
  ],
  "bidragGrunn": null,
  "tall": {
    "eu.trivsel|10": {"s": [["2026-27", 4.2, 189]], "nv": "som", "faa": false, "like": [3.9, 4.1, 4.3, 31]},
    "np.lesing|9": {"s": [["2026-27", 55, 210]], "iv": [53.9, 56.1], "nv": "over", "faa": false, "like": null}
  },
  "mestring": {
    "np.lesing|8": {"s": [["2025-26", "s", null], ["2026-27", [2.3, 9.3, 27.1, 32.2, 29.0], 214]]}
  },
  "tilbud": {
    "programomraader": {"periode": "2025-26", "omraader": [["stssa2", "Språk, samfunnsfag og økonomi", "vg2", "st"]]},
    "fag": {"periode": "2026-27", "valgfag": {"har": ["Friluftsliv"], "ingen": ["Trafikk"]}, "spraak": null,
            "fordypning": {"har": [], "ingen": []}, "arbeidslivsfag": {"har": ["Arbeidslivsfag"], "ingen": []}},
    "sfo": {"periode": "2026-27", "pris": {"heltid13": 1170, "heltid4": 3162, "deltid4": "u"},
            "timer": {"heltid": 24, "deltid": null}, "barn": 30}
  },
  "naer": [["<orgnr>", "<navn>", 1.2]]
}
```

- `navn` er navnet skolen vises med, det samme i alle filer. `registernavn` er navnet i skoleregisteret når det er et annet (`visningsnavn` i `oppsett/tekster.json`), ellers `null`. Mønsteret i `oppsett/eier.json` holdes mot registernavnet.
- `sted` skrives med stor forbokstav i hvert ord («Oslo», «Nord-Odal»), ikke med store bokstaver som i registeret. «i», «og», «på» og «ved» skrives med små bokstaver når de ikke står først («Mo i Rana»).
- `grupper`: en gruppe er ikke med når skolen har under 10 elever på gruppens trinn og de er under 10 prosent av skolens elever. Unntak: skolen har et skolebidrag med tall i siste periode for gruppens trinn. `elever.trinn` viser elevene uansett.
- `egen` er `true` for skolene som eies av nettstedets eier (se `oppsett/eier.json`).
- `elever`: for grunnskolen er `trinn` nøklene «1»–«10» (bare trinn med elever), for videregående «vg1»–«vg3». `program` er `[{"kode": "st", "navn": "…", "elever": 0}]` for videregående og en tom liste for grunnskolen. `serie` gjelder elevtallet for hele skolen.
- En skole med både grunnskole og videregående har elevtallet for grunnskolen i `elever`, og i tillegg feltet `elever.vgs`, sist i objektet, med samme form for videregående.
- `like` har én post for hver av skolens grupper, og `gs` i tillegg for skoler med grunnskole.
- `like[gruppe]`: `regel` er en ferdig setning om hvilke skoler som er med, `utvidet` er 0, 1 eller 2 etter hvor mange ganger regelen måtte utvides for å nå 10 skoler, `antall` teller skolen selv, og `skoler` er inntil åtte andre skoler i gruppen med elevtall nærmest skolens (organisasjonsnummer, navn, kommunenavn, elevtall).
- `bidrag` har én post for hver trinngruppe som hører til en av skolens grupper (`1-4` og `5-7` til `b`, `8-10` til `u`), når skolen har elever på minst ett av trinnene i siste elevtall eller tall i siste periode, i rekkefølgen 1-4, 5-7, 8-10. For status `ikke_beregnet` og `privat` er `v`, `lav`, `hoy`, `n`, `faktisk` og `forventet` `null`. `historikk` har én rad for hver tidligere periode der skolen har tall: periode, status, verdi, nedre grense, øvre grense, antall elever. `fordeling` teller skolene med side og trinngruppen i hvert område som `[over, som, under, uten tall]`, medregnet skolen selv. `like` er `null` når skolen ikke har gruppen.
- `bidragGrunn` er `"vgs"` for rene videregående skoler, ellers `null`.
- `tall` har én post for hver nøkkel der skolen har minst én linje i mellomlageret (også når alt er skjermet), og bare for indikatorer og varianter i `oppsett/indikatorer.json` som gjelder en av skolens grupper. `iv` finnes bare for nasjonale prøver og gjelder siste periode: `[nedre, øvre]`, alltid med én desimal, også når tallet selv er et heltall, eller `null`. `like` er fordelingen blant skoler av samme type og størrelse.
- `mestring` er fordelingen på mestringsnivå, med samme nøkler som skalapoengene (`np.lesing|5` osv.), for skolens grupper og bare når kilden har linjer for skolen. Raden er `[periode, fordeling, n]`. `fordeling` er en liste med andelen på hvert nivå, fra nivå 1 og oppover (tre tall på 5. trinn, fem på 8. og 9.), eller `"s"`, `"x"`, `"u"`, `"g"` eller `null`. **Er ett av nivåene skjermet i kilden, er hele fordelingen `"s"`.** En delvis fordeling finnes aldri i filene. `n` er antall elever som deltok, og `null` når fordelingen ikke er en liste.
- `tilbud` er siste år og ikke serier. Alle tre feltene finnes alltid:
  - `programomraader` er `null` for skoler uten videregående, og når kilden ikke har linjer for skolen. `omraader` har bare områder med elever: `[kode, navn, trinn, utdanningsprogram]`, sortert på trinn, utdanningsprogram og navn. `utdanningsprogram` er koden i `elever.program`. Antallet elever står aldri her.
  - `fag` er `null` for skoler uten ungdomstrinn. Hver faggruppe er `null` når kilden ikke har linje for skolen («Ikke publisert»), `"x"` når færre enn 5 elever går på 8.–10. trinn, ellers `{"har": [navn], "ingen": [navn]}`. `ingen` er fagene kilden viser at ingen elever har i år. Et fag som ikke står i noen av listene, er ukjent og nevnes ikke. Feltet har aldri tall.
  - `sfo` er `null` for skoler som verken har elever på 1.–4. trinn eller linje i kilden. `pris` er kroner i måneden: `heltid13` (heltidsplass 1.–3. trinn), `heltid4` og `deltid4` (4. trinn). `timer` er timer i uken: `heltid` og `deltid`. Verdiene er hele tall, `"u"` når tallet i kilden er åpenbart feil, eller `null`. `barn` er antall barn i SFO, `"x"` når det er færre enn 5, eller `null`.
- `naer` er inntil seks skoler i nærheten som deler minst én gruppe med skolen, med avstand i kilometer (luftlinje, én desimal). Skoler mer enn 50 km unna er ikke med. Listen er tom når skolen mangler koordinat eller ingen slik skole ligger innenfor 50 km.

## 5. `kommune/<nr>.json`

```json
{
  "nr": "0301",
  "navn": "Oslo",
  "andreNavn": [],
  "fylke": {"nr": "03", "navn": "Oslo"},
  "tall": {"eu.trivsel|10": {"s": [["2026-27", 4.1, 5120]]}},
  "bidrag": [{"trinn": "8-10", "utvalg": "off", "status": "over", "periode": "2024+2025", "v": 1.0, "lav": 0.7, "hoy": 1.3, "n": 11334, "historikk": []}],
  "bidragFordeling": {"1-4": [0, 0, 0, 0], "5-7": [0, 0, 0, 0], "8-10": [0, 0, 0, 0]},
  "skoler": [
    {
      "orgnr": "974590824", "navn": "Ris skole", "grupper": ["u"], "eierform": "O", "egen": false, "elever": 644,
      "bidrag": {"8-10": "over"},
      "t": {"eu.trivsel|10": ["2026-27", 4.2, 189]}
    }
  ]
}
```

- `tall` er kildens egne tall for kommunen (utvalg «alle»). De regnes aldri ut fra skolene. Linjer under et gammelt kommunenummer flyttes til dagens nummer bare når registeret sier at flyttingen er én-til-én, og bare for perioder der dagens nummer ikke har linje eller har en tom linje.
- `bidrag` for kommuner gjelder de offentlige skolene (`utvalg` er `"off"`).
- `skoler[].elever` er grunnskolens elevtall for skoler med grunnskole, ellers elevtallet i videregående. En skole med begge deler har i tillegg `skoler[].eleverVgs`, rett etter `elever`, med elevtallet i videregående. Feltet finnes bare for disse skolene.
- `skoler[].t` har siste periode for alle hovedtall (rang «hoved») og alle tall med `liste: true` som gjelder skolens grupper. Raden er `[periode, celle, n]`.
- `skoler` er sortert på navn.
- Kommunefilen har ikke mestringsnivå, gjennomføring, programområder, fag eller SFO.

## 6. `fylke/<nr>.json`

Som kommunefilen, med disse forskjellene:

- `kommuner`: `[{"nr": "…", "navn": "…", "skoler": 0}]`, sortert på navn.
- `bidrag` kan ha poster for både `"off"` og `"priv"`. En post for `"priv"` finnes bare når minst fem private skoler med trinngruppen har side i fylket.
- `mestring`, rett etter `tall`: kildens egne fordelinger på mestringsnivå for fylket, i samme form som i skolefilen.
- `utdanningsprogram`, rett etter `gjennomforing`: de videregående skolene i fylket med programområdene fra skolefilen, uten antall, eller `null` når fylket ikke har videregående skoler. `{"periode": "2025-26", "skoler": [["987654321", [["el", "vg1", "Elektro og datateknologi"]]]], "uten": ["…"]}`. Hver skole står én gang, i samme rekkefølge som i `skoler`. `uten` er skolene kilden ikke har programområder for. Navnene på programmene står i `meta.tilbud.programomraader.utdanningsprogram`: `[kode, navn, "yrkesfag" | "studieforberedende"]`.
- `gjennomforing`, rett etter `mestring`: tallene fra Statistisk sentralbyrå, eller `null` for Svalbard:

```json
{"tekster": ["Tallene gjelder alle skolene i fylket samlet, ikke den enkelte skolen.", "Innlandet fantes ikke som fylke …"],
 "omraader": [{"navn": "Hedmark", "tall": {"vfullfort|alle": {"s": [["2014", 78.1, 2322], ["2019", 81.5, 2324]]}}},
              {"navn": "Oppland", "tall": {}}]}
```

  `tekster` skal alltid vises sammen med tallene. `omraader` er områdene kilden har tall for: ett for de fleste fylkene, to for Innlandet, Agder og Vestland. For Trøndelag er det tre, der de to siste bare har tall til og med 2017. Et område uten `siste` periode (`meta.gjennomforing.siste`) er med bare for historikken. `tall` har én nøkkel for hver indikator og variant i `meta.gjennomforing`, og én rad for hvert årskull området har tall for. Alle celler er tall. To områder legges aldri sammen.
- `ford`: `{"<gruppe>": {"<nøkkel>": [p10, p50, p90, antall]}}` for skolene i fylket.
- `skoler` har i tillegg `"kommune": "<nr>"`.

## 7. `land.json`

```json
{
  "tall": {"eu.trivsel|10": {"s": [["2026-27", 4.1, 55158]]}},
  "utvalg": {"off": {"eu.deltakelse|10": {"s": []}}, "priv": {}},
  "mestring": {"np.lesing|5": {"s": [["2026-27", [28.0, 47.8, 24.2], 56527]]}},
  "tilbud": {"sfo": {"periode": "2026-27", "pris": {"heltid4": [3438, 2000], "deltid4": [2171, 1885]},
                     "timer": {"heltid": [22, 1999], "deltid": [12, 1973]}}},
  "gjennomforing": {"tekster": ["…"], "omraader": [{"navn": "Hele landet", "tall": {}}]},
  "bidrag": [{"trinn": "8-10", "utvalg": "priv", "status": "som", "periode": "2024+2025", "v": 0.2, "lav": -0.1, "hoy": 0.6, "n": 5527, "historikk": []}],
  "bidragFordeling": {"1-4": [0, 0, 0, 0], "5-7": [0, 0, 0, 0], "8-10": [0, 0, 0, 0]},
  "ford": {"u": {"eu.trivsel|10": [3.9, 4.1, 4.3, 910]}}
}
```

`gjennomforing` har samme form som i fylkesfilen, med ett område.

`tilbud.sfo` er vår beregning: den midterste verdien blant skolene med side og godkjent tall, og antallet skoler. `null` når færre enn 10 skoler har tall. Prisen for 1.–3. trinn er ikke med, fordi skolene har regnet den på ulike måter.

## 8. `liste/<gruppe>.json` (b, u og vgs)

```json
{
  "gruppe": "u",
  "kolonner": ["eu.trivsel|10", "gsp|10"],
  "periode": {"eu.trivsel|10": "2026-27", "gsp|10": "2025-26"},
  "egne": ["919233532"],
  "skoler": [["974590824", "Ris skole", "0301", "O", 644, [4.2, 47.1], [189, 229]]]
}
```

- `kolonner` er alle nøkler med `liste: true` som er hovedvariant for gruppen, i rekkefølgen fra oppsettet. Tall med variant «alle» for grunnskolen står i både `b` og `u`.
- `egne` er organisasjonsnumrene til skolene i gruppen som eies av nettstedets eier, etter mønsteret i `oppsett/eier.json`, sortert.
- Rad for skole: organisasjonsnummer, navn, kommunenummer, eierform, elevtall, celler og antall i samme rekkefølge som `kolonner`.
- SFO, fag, programområder, mestringsnivå og gjennomføring er aldri kolonner.
- Alle skoler i gruppen er med, også de uten tall. Siden navngir ikke skoler uten tall i en sortert liste, men teller dem.

## 9. Det som aldri skal stå i filene

- Krøllalfa i noe felt, telefonnumre, e-postadresser, postadresser og navn på personer.
- Antall bak et skjermet tall.
- En delvis fordeling på mestringsnivå, og mestringsnivå for kommuner.
- Antall elever i et fag eller på et programområde, og antall under 5 i SFO.
- Antall elever som oppgir mobbing. Mobbetabellens kolonne med dette antallet lagres og vises aldri, verken som `n` eller på annen måte. Mobbeandelen vises der kilden viser den, sammen med antall svar.
- Andeler i prosent regnet av færre enn 5 personer, der nevneren er kjent (gjelder ikke mobbing).
- Plassnummer eller rangering.
- Hvor mange elever som valgte hvert svaralternativ i Elevundersøkelsen.
- Tall om gjennomføring i en skole- eller kommunefil.
- Tekster som ikke er vurdert i `oppsett/tekster.json`.
- Navn fra `oppsett/oppdiktet.json`.
- Enheter som ikke har side, bortsett fra som del av kildens egne kommune-, fylkes- og landstall.

Bygget stopper uten å skrive noe hvis en av disse reglene brytes, eller hvis en fil ikke følger formen i dette dokumentet.

## 10. Byggrapport

Bygget skriver `mellomlager/rapport/bygg.md` (publiseres ikke) med: antall skoler med side per gruppe, eierform og fylke; alle aktive enheter uten side, med grunn; skolene som traff eierens mønster; skoler som har tall, men ingen side; grupper som ikke teller fordi skolen har få elever der; tall som ikke vises, med grunn; mestringsnivå, programområder, fag og SFO; hvilke områder gjennomføringstallene gjelder; skolene som vises med et annet navn enn i registeret; samletall for private skoler som ikke er tatt med; hvor mange ganger regelen for skoler av samme type ble utvidet; fordelingen av nivåord og av status for skolebidrag; og alle kontroller med resultat.
