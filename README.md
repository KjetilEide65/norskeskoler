# norskeskoler.no

Et nettsted med offentlige tall om norske grunnskoler og videregående skoler, forklart i vanlig språk.
Nettstedet eies av Akademiet, som selv driver private skoler. Det står nederst på alle sider, og Akademiets
skoler vises med de samme tallene og de samme reglene som alle andre.

Dette er en **prøveversjon**. Tallene ble hentet fra offentlige kilder 25. og 26.12.2026 og kan inneholde feil.
Sidene ber søkemotorer om ikke å vise dem (`noindex, nofollow`).

**Høringsutkastet er erstattet.** Den forrige versjonen i dette repoet var et klikkbart utkast der alle
skoler, steder og tall var oppdiktet. Alt det er fjernet. Denne versjonen viser bare ekte tall. Det som
ikke finnes åpent, står tomt med en forklaring. Bygget stopper hvis et navn fra utkastet dukker opp i
datafilene (`oppsett/oppdiktet.json`).

## Styrende dokumenter

| Fil | Innhold |
|---|---|
| `docs/beslutninger.md` | Hva nettstedet er, hvilke kilder som brukes, hvilke skoler som får side, og reglene for tall, sammenligning og skolens bidrag. Gjelder foran alt annet |
| `docs/datakontrakt.md` | Formatet på filene under `nettside/data/`, som sidene leser |
| `docs/mellomformat.md` | Formatet på mellomlageret mellom lesing og bygg |
| `docs/sider.md` | Hvordan sidene er satt sammen, og hva `kjerne.js` tilbyr |
| `docs/tekstkontroll.md` | Kontroll av at påstandene i tekstene kan belegges, med kilde for hver |

## Kildene

| Kilde | Utgiver | Brukes til | Lisens |
|---|---|---|---|
| Nasjonalt skoleregister (NSR) | Utdanningsdirektoratet | Hvilke skoler som finnes, navn, sted, eier | NLOD |
| Elevundersøkelsen, eksporttjenesten | Utdanningsdirektoratet | Trivsel og læringsmiljø | NLOD |
| Statistikkbanken | Utdanningsdirektoratet | Elevtall, nasjonale prøver, karakterer, fravær, overganger, fag, SFO, lærere og skolebidrag | NLOD |
| Tabell 14867 | Statistisk sentralbyrå | Gjennomføring i videregående, for fylker og landet | CC BY 4.0 |
| Kommuneinndelingen | Kartverket | Kommuner og fylker | CC BY 4.0 |
| Kommunehistorikk og KOSTRA-grupper (NXR) | Utdanningsdirektoratet | Hvilke kommuner som regnes som sammenlignbare | NLOD |

Skolebidraget er beregnet av Statistisk sentralbyrå og publisert av Utdanningsdirektoratet.

Kildehenvisningene står nederst på alle sider: «Inneholder data under NLOD, tilgjengeliggjort på data.udir.no»,
«Gjennomføring i videregående: Statistisk sentralbyrå (CC BY 4.0)» og «Kommuneinndeling: © Kartverket (CC BY 4.0)».
På fylkessidene står kilde, lenke og lisens også ved tallene fra Statistisk sentralbyrå. Utdanningsdirektoratets navn og logo brukes ikke til å anbefale
nettstedet. Siden «Om tallene» (`nettside/om-tallene.html`) forklarer kildene, metoden og forbeholdene for
leserne.

Tallene fra statistikkbanken er hentet i to uttrekk, 25.12.2026 og 26.12.2026. Fast, automatisk henting er ikke avtalt.
Ikke kjør hentingen på nytt uten at eieren har sagt ja.

## Mappene

| Mappe | Innhold | I repoet |
|---|---|---|
| `hent/` | Programmene som henter rådata fra kildene | ja |
| `raadata/` | Svarene fra kildene, lagret urørt, med manifest | **nei** |
| `bygg/` | Programmene som leser rådata og bygger datafilene | ja |
| `mellomlager/` og `mellomlager_*/` | Det leserne skriver: tall, avviste linjer, kataloger og rapporter | **nei** |
| `oppsett/` | Hvilke tall som vises og hvordan de forklares, eierens skoler, unntak | ja |
| `kontroll/` | Kontroller og tester, med fasit og testdata | ja |
| `nettside/` | Selve nettstedet. `nettside/data/` er de bygde datafilene | ja |
| `docs/` | Beslutninger, kontrakter og kontroller | ja |

### Det som ikke ligger i repoet, og hvorfor

- **`raadata/`** er de urørte svarene fra kildene. De er store, og de kan hentes på nytt. Manifestene sier hva
  som ble hentet, når, og med hvilken sjekksum.
- **`mellomlager/`** lages på nytt av leserne og er bare et mellomledd. Byggerapporten
  (`mellomlager/rapport/bygg.md`) publiseres ikke. Den lister blant annet enhetene som ikke har fått side, og
  hvorfor.
- De bygde filene under **`nettside/data/`** skal ligge i repoet (`docs/beslutninger.md` punkt 2), fordi det
  er dem nettstedet leser, og fordi GitHub Pages publiserer mappen `nettside/` som den er.

Mangler `raadata/` og `mellomlager/`, kan nettstedet likevel kjøres og testes lokalt, men datafilene kan ikke
bygges på nytt.

## Fra kilde til nettsted

Alle programmene bruker bare Pythons standardbibliotek og kjøres med `python3 -I` fra roten av repoet.

### 1. Hente (`hent/`)

Hentingen er skånsom: ett kall om gangen per vert med fast pause, et nøytralt klientnavn, og ingenting som
alt er hentet, hentes på nytt. Svarene lagres urørt under `raadata/`.

```bash
python3 -I hent/hent_nsr.py                    # Nasjonalt skoleregister
python3 -I hent/hent_kommuner.py               # kommuner og fylker (Kartverket), historikk og KOSTRA-grupper (NXR)
python3 -I hent/hent_elevundersokelsen.py      # Elevundersøkelsen
python3 -I hent/hent_sb_grunnskole.py --hent   # statistikkbanken, grunnskole
python3 -I hent/hent_sb_videregaende.py --hent # statistikkbanken, videregående
python3 -I hent/hent_sb_tillegg.py --hent --fase hoved   # statistikkbanken, det andre uttrekket (se øverst i filen)
python3 -I hent/hent_ssb.py                    # Statistisk sentralbyrå, tabell 14867
```

Uten `--hent` gjør de tre programmene for statistikkbanken ingen nettkall. `hent_sb_grunnskole.py` viser da planen og kontrollerer det som
er lagret. `hent_sb_videregaende.py --plan` og `--kontroller` gjør det samme for videregående.
`hent_elevundersokelsen.py --kontroll` teller rader i det som er lagret, uten nettkall.
`hent/hent_geonorge_skoler.py` finnes, men filene derfra brukes ikke i bygget.

### 2. Lese (`bygg/les_*.py`)

Leserne gjør ingen nettkall. De kontrollerer råfilene mot manifestet og skriver til `mellomlager/`.

```bash
python3 -I bygg/les_register.py
python3 -I bygg/les_eu.py
python3 -I bygg/les_sb_grunnskole.py
python3 -I bygg/les_sb_videregaende.py
python3 -I bygg/les_sb_tillegg.py       # til mellomlager_tillegg/
python3 -I bygg/les_eu_sporsmal.py      # til mellomlager_sporsmal/
python3 -I bygg/les_ssb.py              # til mellomlager_ssb/. Trenger registeret
```

### 3. Bygge (`bygg/bygg_data.py`)

```bash
python3 -I bygg/bygg_data.py
```

Leser `mellomlager/`, `oppsett/` og manifestene i `raadata/`. Skriver `nettside/data/` etter
`docs/datakontrakt.md`, og rapporten `mellomlager/rapport/bygg.md`. Like inndata gir like filer.
Bygget må kjøres på nytt hver gang noe i `oppsett/` er endret, også når bare en tekst er rettet.
Bygget stopper på en tekst som ikke er vurdert. Les den, og før den inn i `oppsett/tekster.json` slik det står
øverst i filen.

### 4. Kontrollere (`kontroll/`)

```bash
python3 -I kontroll/sjekk_fasit.py   # mellomlageret mot fasiten i kontroll/fasit/
python3 -I kontroll/sjekk_data.py    # datafilene mot datakontrakten. Kjøres før hver publisering
```

`sjekk_data.py` endrer ingenting, og avslutter med 1 når den finner brudd. Testene kjøres én og én:

```bash
python3 -I kontroll/test_udircsv.py
python3 -I kontroll/test_mellom.py
python3 -I kontroll/test_register.py
python3 -I kontroll/test_les_eu.py
python3 -I kontroll/test_les_eu_sporsmal.py
python3 -I kontroll/test_les_sb_tillegg.py
python3 -I kontroll/test_les_ssb.py
python3 -I kontroll/test_bygg_data.py
```

## Nettstedet

Rent statisk: HTML, CSS og vanlig JavaScript, uten byggesteg og uten rammeverk. Nettleseren henter ingenting
fra andre nettsteder. Skriftene ligger i `nettside/assets/fonter/`.

| Side | Fil | Skript |
|---|---|---|
| Forsiden | `nettside/index.html` | `assets/side-forside.js` |
| Skolesiden | `nettside/skole.html` | `assets/side-skole.js` |
| Kommunesiden og fylkessiden | `nettside/kommune.html`, `nettside/fylke.html` | `assets/side-omraade.js` |
| Lister | `nettside/lister.html` | `assets/side-lister.js` |
| Sammenligning | `nettside/sammenlign.html` | `assets/side-sammenlign.js` |
| Om tallene | `nettside/om-tallene.html` | `assets/side-om.js` |

Hva som vises hvor:

- **Skolesiden:** skolens bidrag, kort oversikt, alle tallene hver for seg, mestringsnivå, fag, programområder og SFO.
- **Kommunesiden:** tallene for kommunen, fylket og landet, og skolene i kommunen. Ikke mestringsnivå og ikke gjennomføring.
- **Fylkessiden:** det samme for fylket, og i tillegg mestringsnivå, hvor mange som fullførte videregående, og valget «Finn skole etter utdanningsprogram».
- **Lister:** ett tall om gangen. Eierens skoler er merket på raden. Ingen lister over skolens bidrag, mestringsnivå, fag eller SFO.
- **Sammenligning:** hovedtallene for inntil fire skoler.

`assets/kjerne.js` bygger rammen (merket for prøveversjon, menyen, søket og bunnen), henter datafilene og
har fellesdelene sidene bruker. `assets/stil.css` er designet. Nettleseren regner ikke ut og avrunder ikke
tall. Det gjør bygget.

### Se nettstedet lokalt

Sidene henter datafiler, så de må åpnes gjennom en tjener, ikke rett fra filsystemet:

```bash
python3 -m http.server 8000 --directory nettside
```

Åpne så `http://localhost:8000/`.

### Teste

- Kjør `python3 -I kontroll/sjekk_data.py` etter hvert bygg.
- Åpne hver side i en nettleser, også med 360 punkters bredde. Ingen side skal rulle sidelengs.
- Se i nettleserens nettverksfane at ingenting hentes fra andre nettsteder.
- Prøv en skoleside med et organisasjonsnummer som ikke finnes. Siden skal gi en vennlig melding med søk.

## Kommentarer og feilmeldinger

Kontaktsiden (`kontakt.html`) og kommentarpanelet sender meldinger med `nettside/assets/melding.js` til adressen `mottak` i
`nettside/assets/kommentar-oppsett.js`. Mottaket er et lite WordPress-tillegg på norskeskoler.no, som sender hver melding på
e-post til eieren og ikke lagrer noe. E-postadressen står bare i tillegget. Svarer ikke mottaket, får leseren beskjed om at
meldingen ikke er sendt, og lenke til siden `reserve`.

Hver del av en side som er merket med `data-km`, får en knapp, «Kommenter». Leseren kan sende med en gang, eller lagre flere
kommentarer i nettleseren og sende dem samlet. Navn og e-post er frivillig.

`versjon` i oppsettet (nå `prove-1`) er med i nøklene kommentarene lagres under. Når den endres, starter alle med en tom
liste, og eldre kommentarer blir liggende urørt i nettleseren uten å bli vist. Bytt den bare når det er meningen.

## Publisering

Arbeidsflyten `.github/workflows/publiser.yml` legger innholdet i `nettside/` ut på GitHub Pages når noe der
endres på `main`, eller når arbeidsflyten startes for hånd.
