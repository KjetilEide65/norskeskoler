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
| `"x"` | Vises ikke på nettstedet | «Vises ikke» med forklaring fra indikatoren |
| `null` | Ikke publisert | «Ikke publisert» |

Tegnet `"x"` brukes i dag bare for mobbetall for skoler og kommuner før 2023-24.

### Serie

En serie er en liste med rader `[periode, celle, n]`, eldste først, med én rad for hver periode indikatoren har landstall for.
`n` er antallet bak tallet (elever eller svar, se indikatorens `nBetyr`) og er `null` når antallet ikke finnes. **`n` er alltid `null` når cellen ikke er et tall.**

### Nøkkel for tall

`"<ind>|<variant>"`, for eksempel `"eu.trivsel|10"`. `ind` og `variant` er de samme som i mellomlageret og i `oppsett/indikatorer.json`.

### Sammenligningsgruppe

`b` barnetrinn (elever på 1.–7. trinn), `u` ungdomstrinn (8.–10.), `vgs` videregående, og `gs` hele grunnskolen (brukes bare for tall med variant «alle»).
Hvilken gruppe et tall hører til, følger av varianten: 1–7, «1-4», «5-7» og «1-7» er `b`. 8–10 og «8-10» er `u`. Varianter som begynner med «vg», og variant «alle» på indikatorer for videregående, er `vgs`. Variant «alle» på indikatorer for grunnskolen er `gs`.

### Nivå mot landet

`nv` er `"over"`, `"som"`, `"under"` eller `null`. Ordet gjelder tallverdien, ikke om den er bra. Regelen står i `docs/beslutninger.md` punkt 5, med disse presiseringene:

- Sammenligningen gjelder skolens tall og landstallet for samme indikator, variant og periode (siste periode).
- `snitt` (Elevundersøkelsen): standardfeil = standardavvik / kvadratrot av antall svar. «Over» eller «under» når forskjellen er større enn 1,96 standardfeil **og** minst 0,2. Grensen er 0,2 fordi kilden bare oppgir én desimal.
- `intervall` (nasjonale prøver): «over» når nedre grense i skolens intervall er høyere enn landstallet, «under» når øvre grense er lavere.
- `andel`: standardfeil = kvadratrot av p × (1 − p) / n, der p er landets andel og n skolens antall. «Over» eller «under» når forskjellen er større enn 1,96 standardfeil **og** minst 2,0 prosentpoeng.
- `nv` er `null` når indikatoren ikke har nivåregel, når noe av grunnlaget mangler, eller når `n` er under 20.
- `faa` er `true` når `n` er kjent og under 20. Da vises tallet med teksten «få elever, tallet svinger mye fra år til år».

### Fordeling

En fordeling er `[p10, p50, p90, antall]` for skolene i en gruppe og et område, for siste periode, eller `null` når færre enn 10 skoler har tall.
Bare skoler med side, med tall, og med `n` på minst 20 (der `n` finnes) er med. Prosentilene regnes med lineær interpolasjon og rundes som indikatoren.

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
  "versjon": "<12 tegn, avledet av inndataene>",
  "eier": {"navn": "Akademiet", "bunntekst": "…", "skoletekst": "…"},
  "kilder": [{"id": "nsr", "navn": "Nasjonalt skoleregister", "utgiver": "Utdanningsdirektoratet", "hentet": "2026-12-25", "versjon": null}],
  "antall": {"skoler": 0, "b": 0, "u": 0, "vgs": 0, "kommuner": 357, "fylker": 15},
  "deler": [{"id": "miljo", "navn": "…", "ingress": "…"}],
  "merker": {"standpunkt": "…", "ujustert": "…", "inntak": "…"},
  "variantnavn": {"10": "10. trinn"},
  "grupper": {"b": {"navn": "Barnetrinn", "flertall": "skoler med barnetrinn"}},
  "celletekst": {"s": "…", "u": "…", "g": "…", "x": "…", "null": "…"},
  "fylker": [{"nr": "03", "navn": "Oslo", "skoler": 0}],
  "ind": {
    "eu.trivsel": {
      "navn": "<fullt navn fra katalogen>",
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
      "kilde": "<katalogens kildetekst>",
      "nBetyr": "…",
      "forbehold": ["…"],
      "aarForbehold": {"2022-23": ["…"]},
      "perioder": {"10": ["2021-22", "2022-23"]},
      "siste": {"10": "2026-27"}
    }
  },
  "bidrag": {
    "perioder": {"1-4": ["…"], "5-7": ["…"], "8-10": ["…"]},
    "siste": {"1-4": "2024+2025", "5-7": "2024+2025", "8-10": "2024+2025"},
    "enhet": {"1-4": "skalapoeng", "5-7": "skalapoeng", "8-10": "karakterpoeng"},
    "kilde": "…",
    "forbehold": ["…"]
  }
}
```

- `perioder` og `siste` gjelder landstallet: `siste` er nyeste periode der landet har tall for varianten.
- `ind` inneholder nøyaktig indikatorene i `oppsett/indikatorer.json`.
- `versjon` brukes av sidene som tillegg i adressen når datafiler hentes, så en gammel kopi i nettleseren ikke blandes med ny.

## 3. `sok.json`

```json
{
  "skoler": [["974590824", "Ris skole", "0301", "u", "O"]],
  "kommuner": [["0301", "Oslo", "03"]],
  "fylker": [["03", "Oslo"]]
}
```

Rad for skole: organisasjonsnummer, navn, kommunenummer, grupper som streng (`b`, `u`, `bu`, `v`, `buv` osv., der `v` er videregående) og eierform (`O` eller `P`). Sortert på navn, så organisasjonsnummer.

## 4. `skole/<orgnr>.json`

```json
{
  "orgnr": "974590824",
  "navn": "Ris skole",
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
  "naer": [["<orgnr>", "<navn>", 1.2]]
}
```

- `sted` skrives med stor forbokstav i hvert ord («Oslo», «Nord-Odal»), ikke med store bokstaver som i registeret.
- `egen` er `true` for skolene som eies av nettstedets eier (se `oppsett/eier.json`).
- `elever`: for grunnskolen er `trinn` nøklene «1»–«10» (bare trinn med elever), for videregående «vg1»–«vg3». `program` er `[{"kode": "st", "navn": "…", "elever": 0}]` for videregående og en tom liste for grunnskolen. `serie` gjelder elevtallet for hele skolen.
- `like[gruppe]`: `regel` er en ferdig setning om hvilke skoler som er med, `utvidet` er 0, 1 eller 2 etter hvor mange ganger regelen måtte utvides for å nå 10 skoler, `antall` teller skolen selv, og `skoler` er inntil åtte andre skoler i gruppen med elevtall nærmest skolens (organisasjonsnummer, navn, kommunenavn, elevtall).
- `bidrag` har én post for hver trinngruppe skolen har (elever på minst ett av trinnene i siste elevtall, eller tall i siste periode), i rekkefølgen 1-4, 5-7, 8-10. For status `ikke_beregnet` og `privat` er `v`, `lav`, `hoy`, `n`, `faktisk` og `forventet` `null`. `historikk` har én rad for hver tidligere periode der skolen har tall: periode, status, verdi, nedre grense, øvre grense, antall elever. `fordeling` teller skolene med side og trinngruppen i hvert område som `[over, som, under, uten tall]`, medregnet skolen selv. `like` er `null` når skolen ikke har gruppen.
- `bidragGrunn` er `"vgs"` for rene videregående skoler, ellers `null`.
- `tall` har én post for hver nøkkel der skolen har minst én linje i mellomlageret (også når alt er skjermet), og bare for indikatorer og varianter i `oppsett/indikatorer.json` som gjelder en av skolens grupper. `iv` finnes bare for nasjonale prøver og gjelder siste periode: `[nedre, øvre]`, eller `null`. `like` er fordelingen blant skoler av samme type og størrelse.
- `naer` er inntil seks skoler i nærheten som deler minst én gruppe med skolen, med avstand i kilometer (luftlinje, én desimal). Tom liste når skolen mangler koordinat.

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

- `tall` er kildens egne tall for kommunen (utvalg «alle»). De regnes aldri ut fra skolene. Linjer under et gammelt kommunenummer flyttes til dagens nummer bare når registeret sier at flyttingen er én-til-én, og bare for perioder der dagens nummer ikke har linje.
- `bidrag` for kommuner gjelder de offentlige skolene (`utvalg` er `"off"`).
- `skoler[].t` har siste periode for alle hovedtall (rang «hoved») og alle tall med `liste: true` som gjelder skolens grupper. Raden er `[periode, celle, n]`.
- `skoler` er sortert på navn.

## 6. `fylke/<nr>.json`

Som kommunefilen, med disse forskjellene:

- `kommuner`: `[{"nr": "…", "navn": "…", "skoler": 0}]`, sortert på navn.
- `bidrag` kan ha poster for både `"off"` og `"priv"`.
- `ford`: `{"<gruppe>": {"<nøkkel>": [p10, p50, p90, antall]}}` for skolene i fylket.
- `skoler` har i tillegg `"kommune": "<nr>"`.

## 7. `land.json`

```json
{
  "tall": {"eu.trivsel|10": {"s": [["2026-27", 4.1, 55158]]}},
  "utvalg": {"off": {"eu.deltakelse|10": {"s": []}}, "priv": {}},
  "bidrag": [{"trinn": "8-10", "utvalg": "priv", "status": "som", "periode": "2024+2025", "v": 0.2, "lav": -0.1, "hoy": 0.6, "n": 5527, "historikk": []}],
  "bidragFordeling": {"1-4": [0, 0, 0, 0], "5-7": [0, 0, 0, 0], "8-10": [0, 0, 0, 0]},
  "ford": {"u": {"eu.trivsel|10": [3.9, 4.1, 4.3, 910]}}
}
```

## 8. `liste/<gruppe>.json` (b, u og vgs)

```json
{
  "gruppe": "u",
  "kolonner": ["eu.trivsel|10", "gsp|10"],
  "periode": {"eu.trivsel|10": "2026-27", "gsp|10": "2025-26"},
  "skoler": [["974590824", "Ris skole", "0301", "O", 644, [4.2, 47.1], [189, 229]]]
}
```

- `kolonner` er alle nøkler med `liste: true` som er hovedvariant for gruppen, i rekkefølgen fra oppsettet. Tall med variant «alle» for grunnskolen står i både `b` og `u`.
- Rad for skole: organisasjonsnummer, navn, kommunenummer, eierform, elevtall, celler og antall i samme rekkefølge som `kolonner`.
- Alle skoler i gruppen er med, også de uten tall. Siden navngir ikke skoler uten tall i en sortert liste, men teller dem.

## 9. Det som aldri skal stå i filene

- Krøllalfa i noe felt, telefonnumre, e-postadresser, postadresser og navn på personer.
- Antall bak et skjermet tall.
- Mobbetabellens antall elever som oppgir mobbing.
- Plassnummer eller rangering.
- Navn fra `oppsett/oppdiktet.json`.
- Enheter som ikke har side, bortsett fra som del av kildens egne kommune-, fylkes- og landstall.

Bygget stopper uten å skrive noe hvis en av disse reglene brytes, eller hvis en fil ikke følger formen i dette dokumentet.

## 10. Byggrapport

Bygget skriver `mellomlager/rapport/bygg.md` (publiseres ikke) med: antall skoler med side per gruppe, eierform og fylke; alle aktive enheter uten side, med grunn; skolene som traff eierens mønster; skoler som har tall, men ingen side; hvor mange ganger regelen for skoler av samme type ble utvidet; fordelingen av nivåord og av status for skolebidrag; og alle kontroller med resultat.
