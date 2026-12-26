# Tekstkontroll

Kontroll av at faktapåstandene i tekstene på nettstedet kan belegges (beslutningene punkt 9).
Gjort 26.12.2026, mot datafilene som ble bygget 25.12.2026 (`nettside/data/meta.json`, versjon `5fc12135c360`).

## Hva som er kontrollert

1. Tekstfeltene `kort`, `forklaring`, `ingress` og `merker` i `oppsett/indikatorer.json`.
2. Tekstene på «Om tallene» (`nettside/om-tallene.html` og `nettside/assets/side-om.js`).
3. Forsiden (`nettside/index.html` og `nettside/assets/side-forside.js`).
4. Skolesiden (`nettside/assets/side-skole.js`, og setningene den henter fra `nettside/assets/kjerne.js`).
5. Forbeholdene i `mellomlager/katalog/*.json` som er skrevet som antakelser («trolig», «ikke kontrollert», «ikke bekreftet» og lignende).

Ikke kontrollert her: kommunesiden, fylkessiden, listene og sammenligningen. Ett funn derfra er likevel tatt med i punkt 5.2, fordi samme setning står på skolesiden.

## Dommene

- **belagt**: påstanden står i en kilde som er lest, eller følger rett av tallene.
- **omskrevet**: påstanden var feil, upresis eller ikke belagt, og er skrevet om til noe som er belagt.
- **strøket**: påstanden er tatt bort.
- **forslag**: gjelder tekster denne kontrollen ikke eier (forsiden, skolesiden og forbeholdene som bygget lager). Teksten står urettet, og forslaget til ny tekst står her.

## Samlet resultat

| Tekst | Påstander | Belagt | Omskrevet | Strøket | Forslag til andre |
|---|---|---|---|---|---|
| `oppsett/indikatorer.json`: 98 tall, 2 ingresser og 3 merker | 103 | 56 | 47 | 2 (telt blant de omskrevne) | 0 |
| «Om tallene» | 53 rader i punkt 4 | 52 | 0 | 1 | 0 |
| Forsiden | 22 | 18 | 0 | 0 | 4 |
| Skolesiden | 22 | 18 | 0 | 0 | 4 |
| Antakelser i katalogene | 13 typer | 4 | 0 | 0 | 9 |

De to strøkne påstandene i oppsettet er at «Støtte hjemmefra» «sier mer om hjemmene enn om skolen», og at gruppestørrelse 1 omfatter spesialundervisning og særskilt språkopplæring. De ligger i de omskrevne feltene.
Påstanden som er strøket på «Om tallene», er at skolebidraget henger sammen med elevgrunnlag og landsdel. Se punkt 5.2, linje 160.

**Viktig for den som bygger:** `nettside/data/meta.json` har fortsatt de gamle tekstene. De nye kommer først med når `python3 -I bygg/bygg_data.py` kjøres på nytt. Til da viser sidene de gamle tekstene, og `kontroll/sjekk_data.py` melder at oppsett og datafiler ikke stemmer overens.

## 1. Kildene påstandene er holdt mot

### Filer i dette repoet og i grunnlaget

| Kode | Kilde |
|---|---|
| B1–B9 | `docs/beslutninger.md`, punkt 1–9 |
| DK | `docs/datakontrakt.md` |
| META | `nettside/data/meta.json` |
| K-eu, K-gs, K-vgs | `mellomlager/katalog/eu.json`, `sb_gs.json` og `sb_vgs.json`. Katalogene gjengir blant annet spørsmålene, kolonnenavnene og fagkodene i kildens filer |
| OMSTAT-B, OMSTAT-U | Utdanningsdirektoratets «Om statistikken» for skolebidrag, lagret i `/home/user/generelt/norskeskoler/grunnlag/kilder/omstat_156810.txt` (barnetrinn) og `omstat_156811.txt` (ungdomstrinn) |
| VILKÅR | `/home/user/generelt/norskeskoler/grunnlag/resultat/kartlegg_vilkaar.json`, med ordrette sitater fra vilkårene til Utdanningsdirektoratet, Kartverket og Statistisk sentralbyrå |
| MÅL | `/home/user/generelt/norskeskoler/grunnlag/maalerapporter/` (kontrollrapportene fra lesingen av kildene) |

### Åpne nettsider som er lest

25 sider ble lest 26.12.2026, én om gangen, uten innlogging. Ingen flere er lest. Statistikkbanken (`statistikkportalen.udir.no`) er ikke åpnet, så Utdanningsdirektoratets «Om statistikken» for hvert tall er ikke lest der. `U` står for `https://www.udir.no/tall-og-forskning`.

| Kode | Adresse | Brukt til |
|---|---|---|
| N01 | `U/statistikk/` | Oversikt, bare lenker |
| N02 | `U/statistikk/statistikk-grunnskole/` | Oversikt, bare lenker |
| N03 | `U/statistikk/statistikk-grunnskole/gsi-rapporter/larertetthet/` | Ingen definisjon av gruppestørrelse |
| N04 | `U/statistikk/statistikk-grunnskole/analyser/2026/fakta-grunnskolen/` | Forside |
| N05 | `U/statistikk/statistikk-grunnskole/analyser/2026/fakta-grunnskolen/larertetthet-og-larernes-kompetanse/` | Lærere uten godkjent utdanning, krav om studiepoeng |
| N06 | `U/statistikk/statistikk-grunnskole/analyser/2026/fakta-grunnskolen/om-statistikken/` | At GSI-tallene gjelder 1. oktober |
| N07 | `https://www.ssb.no/utdanning/grunnskoler/statistikk/elevar-i-grunnskolen` | Ingen definisjon av gruppestørrelse |
| N08 | `U/innrapportering/` | Bare lenker |
| N09 | `U/brukerundersokelser/elevundersokelsen/` | Forside |
| N10 | `U/brukerundersokelser/elevundersokelsen/resultater/` | At noen resultater skjermes av hensyn til personvern |
| N11 | `U/brukerundersokelser/elevundersokelsen/visning-av-resultater-og-skjermingsregler/` | Hvorfor tall skjermes. Siden oppgir også grensene. De er ikke gjengitt hos oss (B5) |
| N12 | `U/statistikk/statistikk-grunnskole/analyser/2026/sma-endringer-i-elevenes-fravar/` | Fravær på 10. trinn |
| N13 | `U/statistikk/statistikk-grunnskole/analyser/2026/karakterer-pa-10.-trinn-20252026/` | Grunnskolepoeng, avlyst eksamen i grunnskolen |
| N14 | `U/statistikk/statistikk-videregaende-skole/` | Lenketeksten «Skolebidragsindikatorer (avsluttet)» |
| N15 | `U/statistikk/statistikk-videregaende-skole/analyser/2026/stor-nedgang-dagsfravar-videregaende/` | Forside |
| N16 | `U/statistikk/statistikk-videregaende-skole/analyser/2026/stor-nedgang-dagsfravar-videregaende/fravar-i-videregaende-opplaring/` | Vitnemålsfravær og totalt fravær i videregående |
| N17 | `U/brukerundersokelser/elevundersokelsen/sporsmalene-i-Elevundersokelsen/` | Bare lenker |
| N18 | `U/statistikk/analyser/2025/elevundersokelsen-farre-opplever-mobbing-flere-motiverte/` | Forside |
| N19 | `U/statistikk/analyser/2025/elevundersokelsen-farre-opplever-mobbing-flere-motiverte/overordnede-tall-pa-laringsmiljoet-i-skolen/` | At høyere skår betyr mer fornøyde elever |
| N20 | `U/statistikk/statistikk-videregaende-skole/analyser/2026/fire-av-fem-yrkesfagelever-gar-rett-fra-vg2-til-vg3-eller-lare/` | «Progresjon» og de andre utfallene i overgangene |
| N21 | `U/statistikk/statistikk-videregaende-skole/analyser/2026/lavere-snittkarakterer-i-realfag-enn-i-andre-programfag/` | Nye læreplaner og fagkoder (LK20), trekkfag |
| N22 | `U/statistikk/statistikk-videregaende-skole/analyser/2025/karakterer-i-videregaende-skole-2025/` | At skriftlig eksamen ble avlyst under pandemien |
| N23 | `U/statistikk/statistikk-grunnskole/analyser/2025/resultater-fra-nasjonale-prover-for-ungdomstrinnet-2025/` | Nasjonale prøver om høsten, skalapoeng |
| N24 | `https://www.udir.no/regelverkstolkninger/opplaring/Skoleeiers-ansvar/larernorm/` | Ga 404. Gitt opp |
| N25 | `U/statistikk/statistikk-videregaende-skole/skolebidrag-videregaende--deltatt-og-bestatt/` | At skolebidrag for videregående ikke lenger oppdateres |

## 2. De åtte punktene som var kjent på forhånd

### 2.1 Udirs setning om at indikatorene i Elevundersøkelsen ikke kan slås sammen til ett snitt

- **Står:** som forbehold ved hver indikator fra Elevundersøkelsen i META (fra K-eu): «Utdanningsdirektoratet skriver i «Om statistikken» for Elevundersøkelsen: «Merk at det ikke er mulig å sammenlikne resultatene på tvers av indikatorer ved for eksempel å regne ut et gjennomsnitt for alle indikatorene.»»
- **Bygger på:** en gjengivelse i det gamle verktøyets README (`/home/user/generelt/elevundersokelsen/README.md`). En merknad i `grunnlag/lesing/register_eu.json` sier at ordlyden er antatt, og at setningen ikke er sett i rådataene. Setningen ble ikke funnet på noen av de 25 nettsidene (N09, N10, N11, N17, N18 og N19 handler om Elevundersøkelsen). Den skal stå i «Om statistikken» i statistikkbanken, som ikke er åpnet.
- **Dom:** Sitatet er **ikke belagt** som ordrett sitat. Regelen vår, at vi aldri slår indikatorene sammen, er belagt av B5 og trenger ikke sitatet.
- **Forslag til bygget:** Enten kontrollerer noen ordlyden mot «Om statistikken» for Elevundersøkelsen i statistikkbanken og lar sitatet stå, eller så byttes forbeholdet til: «Vi slår aldri indikatorene fra Elevundersøkelsen sammen til ett snitt.»
- **På «Om tallene»** står regelen uten sitat: «Indikatorene i Elevundersøkelsen slås aldri sammen til et snitt.»

### 2.2 At høy verdi er best på skalaen fra 1 til 5

- **Står:** `deler.miljo.ingress` i oppsettet, og som forbehold i META (fra K-eu): «Gjennomsnittet av elevenes svar på en skala fra 1 til 5. Høy verdi er best.»
- **Bygger på:** K-eu (måleenheten «gjennomsnitt på skala 1–5» og tallene selv, som ligger mellom 1 og 5). N19 omtaler høyere skår som mer fornøyde elever: «Jentene skårer derimot høyere enn guttene på faglig utfordring på alle trinn, som er det eneste området hvor jentene er tydelig mer fornøyde enn guttene.» En setning fra Utdanningsdirektoratet som sier rett ut at skalaen går fra 1 til 5, ble ikke funnet på de åpne sidene.
- **Dom:** **belagt** av tallene og katalogen, og av N19 når det gjelder retningen. Ingressen er **omskrevet**, se punkt 3.1.

### 2.3 Hva gruppestørrelse 1 og gruppestørrelse 2 er

- **Stod:** at gruppestørrelse 1 også omfatter spesialundervisning og særskilt språkopplæring, mens gruppestørrelse 2 er ordinær undervisning.
- **Bygger på:** K-gs har bare kildens navn, «Lærertetthet (gruppestørrelse 1)» og «Lærertetthet i ordinær undervisning (gruppestørrelse 2)», og at tallet er «et beregnet forholdstall for hvor mange elever det er per lærer i undervisningen». Ingen definisjon ble funnet på N03, N05, N06 eller N07. N24 ga 404.
- **Dom:** Påstanden om hva gruppestørrelse 1 omfatter, er **strøket**. Tekstene er **omskrevet**: tallet for ordinær undervisning heter nå «Elever per lærer i ordinær undervisning», og forklaringen til det andre sier «Kilden kaller tallet gruppestørrelse 1, og forklarer ikke i filene hva som skiller det fra tallet for ordinær undervisning.»
- **Åpent:** Definisjonen finnes trolig i veiledningen til GSI eller i «Om statistikken» i statistikkbanken. Den som har lest den, kan skrive forklaringen ferdig.

### 2.4 Hva som regnes som fravær i grunnskolen og i videregående

- **Grunnskolen, bygger på N12:** «Statistikken viser medianen for antall dager og timer fravær for elever på 10. trinn, slik det er ført på vitnemålet. Fravær som unntas fra vitnemålet er altså ikke med i statistikken.»
- **Videregående, bygger på N16:** «Vitnemålsfraværet viser til det fraværet som skal føres på vitnemålet eller kompetansebeviset. Eleven kan kreve at inntil 10 skoledager dokumentert fravær per skoleår ikke føres på vitnemålet.» Og: «Analysen omtaler også totalt fravær som viser til alt fravær fra undervisning. Denne statistikken inkluderer fravær som elevene kan fjerne fra vitnemålet, i tillegg til andre typer fravær som ikke føres på vitnemålet.»
- **Dom:** **belagt**. Forklaringene til de tolv fraværstallene er **omskrevet** etter disse definisjonene. Åtte av dem viste før bare til «Om tallene».

### 2.5 Hva «progresjon» i overgangene betyr

- **Bygger på N20:** ««Progresjon» vil si at eleven går direkte fra et nivå et skoleår til et høyere nivå neste skoleår, for eksempel fra vg1 til vg2. «Ikke progresjon» betyr at eleven ikke befinner seg på et høyere nivå neste skoleår. […] Status blir målt 1. oktober.» Siden lister også underkategoriene, sier at påbygg og alternativ til læreplass bare gjelder Vg2, og forklarer repetisjon og «ute av videregående opplæring».
- **Dom:** **belagt**. De elleve overgangstallene er **omskrevet**. «Gikk videre til neste trinn» er blitt «Gikk videre til et høyere nivå», fordi en elev som går fra Vg2 til lære, også har progresjon.
- **Ikke belagt:** hva kilden legger i «omvalg» og «ukjent». Forklaringene sier derfor bare at kilden fører elevene med dette utfallet.

### 2.6 Hva grunnskolepoeng er

- **Bygger på N13:** «Grunnskolepoengene beregnes ved å summere tallkarakterene i alle fag, både standpunkt- og eksamenskarakterer, og dele på antall karakterer. Gjennomsnittet, med to desimaler, multipliseres deretter med 10.»
- **Dom:** **belagt**, og forklaringen er **omskrevet** etter dette.

### 2.7 Hvorfor eksamen mangler 2020-21 og 2021-22

- **Grunnskolen, bygger på N13:** «Skoleårene 2019–2020 til 2021–2022 ble alle eksamener for elever i grunnskolen avlyst på grunn av koronapandemien. Grunnskolepoengene for disse skoleårene er derfor kun basert på standpunktkarakterer.» **Dom: belagt.**
- **Videregående, bygger på N22:** «Ettersom skriftlig eksamen ble avlyst under pandemien, fikk elevene disse årene høyere karaktersnitt.» Siden sier ikke hvilke år. Forbeholdet i K-vgs sier «Eksamen ble i hovedsak avlyst våren 2021 og våren 2022 under koronapandemien, og det er trolig forklaringen.» Årstallene er ikke belagt.
- **Dom for videregående:** **forslag** til bygget, se punkt 6 rad g.

### 2.8 Hva som menes med lærere uten godkjent utdanning

- **Bygger på N05:** «Andelen lærere som ikke oppfyller kompetansekravene for tilsetting, er på 4 prosent i 2026–27.» Og: «… det som rapporteres til GSI er andelen lærere som ikke oppfyller kompetansekravene slik de er definert i opplæringsloven.»
- **Dom:** **belagt**, og forklaringen er **omskrevet** til «Andelen av lærerne ved skolen som ikke oppfyller kompetansekravene for tilsetting. Vi har regnet andelen ut av antallene kilden oppgir.»
- **Merk:** B7 kaller tallet «andel undervisning gitt av lærere uten godkjent utdanning». Dataene har andel lærere, ikke andel undervisning. Tekstene følger dataene.

## 3. `oppsett/indikatorer.json`

Alle de 98 tallene er gått gjennom, sammen med ingressene til de fire delene og de tre merkene. 59 tekster er endret, fordelt på 45 tall, én ingress og ett merke. Ingen andre felt i filen er rørt, og filen er kontrollert som gyldig JSON etterpå.

### 3.1 Delene og merkene

| Felt | Teksten nå | Bygger på | Dom |
|---|---|---|---|
| `deler.miljo.ingress` | Elevenes egne svar i Elevundersøkelsen. De fleste tallene er gjennomsnitt på en skala fra 1 til 5, der høyere tall betyr mer positive svar. Mobbing og svarprosent står i prosent. | K-eu, N19. Se punkt 2.2 | omskrevet |
| `deler.resultat.ingress` | Resultatene er ikke justert for hvem som går på skolen. | B7 | belagt |
| `deler.naervaer.ingress`, `deler.om.ingress` | (tomme) | | |
| `merker.standpunkt` | Standpunktkarakterer settes av skolen selv. | B5 bestemmer ordlyden. Ikke holdt mot en kilde på nett | belagt |
| `merker.ujustert` | Ikke justert for hvem som går på skolen. | B7 | belagt |
| `merker.inntak` | Prøven tas om høsten på 8. trinn og viser hva elevene kunne da de begynte på ungdomstrinnet. | B7, N23 («Høsten 2025 gjennomførte 61 000 elever på 8. trinn nasjonale prøver …») | omskrevet |

### 3.2 Alle tallene

| Nøkkel | Kort navn | Forklaring | Bygger på | Dom |
|---|---|---|---|---|
| `eu.trivsel` | Trivsel | Hvor godt elevene sier at de trives på skolen. | Kildens spørsmål: «Trives du på skolen?» (K-eu) | belagt |
| `eu.stotte_laerer` | Støtte fra lærerne | Om elevene opplever at lærerne bryr seg om dem, har tro på dem og hjelper dem. | Spørsmålene kilden oppgir for indikatoren (K-eu) | belagt |
| `eu.mestring` | Mestring | Om elevene klarer oppgaver og lekser på egen hånd, og forstår det læreren forklarer. | Spørsmålene kilden oppgir for indikatoren (K-eu) | omskrevet |
| `eu.motivasjon` | Motivasjon | Om elevene er interessert i å lære og liker skolearbeidet. | Spørsmålene kilden oppgir for indikatoren (K-eu) | belagt |
| `eu.mobbing` | Mobbing | Andelen elever som svarer at de er blitt mobbet de siste månedene, av andre elever, digitalt eller av voksne på skolen. | Kildens tre spørsmål under «Mobbing på skolen» (K-eu) | omskrevet |
| `eu.faglig_utfordring` | Faglig utfordring | Om elevene svarer at de får nok utfordringer på skolen. | Spørsmålene kilden oppgir for indikatoren (K-eu) | omskrevet |
| `eu.vurdering_for_laering` | Vurdering for læring | Om lærerne forklarer målene, gir tilbakemeldinger elevene kan bruke til å bli bedre, og lar elevene være med og vurdere arbeidet sitt. | Spørsmålene kilden oppgir for indikatoren (K-eu) | omskrevet |
| `eu.laeringskultur` | Læringskultur | Om det er arbeidsro i timene, om klassen synes det er viktig å jobbe godt, og om lærerne synes det er greit at elevene gjør feil. | Spørsmålene kilden oppgir for indikatoren (K-eu) | omskrevet |
| `eu.elevdemokrati` | Elevdemokrati og medvirkning | Om elevene får være med og foreslå hvordan de skal arbeide og hvilke regler klassen skal ha, og om skolen hører på forslagene deres. | Spørsmålene kilden oppgir for indikatoren (K-eu) | omskrevet |
| `eu.felles_regler` | Felles regler | Om elevene vet hvilke regler som gjelder, og om de voksne følger dem opp likt. | Spørsmålene kilden oppgir for indikatoren (K-eu) | belagt |
| `eu.stotte_hjemmefra` | Støtte hjemmefra | Om elevene opplever at de hjemme viser interesse for skolearbeidet, hjelper med leksene og oppmuntrer dem. Spørsmålene handler om hjemmet, ikke om skolen. | Spørsmålene kilden oppgir for indikatoren (K-eu) | omskrevet |
| `eu.veiledning_ungdomsskolen` | Utdannings- og yrkesveiledning | Om elevene mener de har fått et godt grunnlag for å velge utdanning og yrke, så langt på ungdomsskolen. | Spørsmålene kilden oppgir for indikatoren (K-eu) | omskrevet |
| `eu.deltakelse` | Svarprosent | Andelen av elevene på trinnet som svarte på Elevundersøkelsen. | Kildens kolonne AndelDeltatt (K-eu) | belagt |
| `np.lesing` | Nasjonale prøver: lesing | Gjennomsnittlige skalapoeng for elevene som deltok på den nasjonale prøven i lesing. Prøven tas om høsten. | K-gs («Prøvene tas om høsten i skoleåret»), N23 | omskrevet |
| `np.lesing.fritatt` | Fritatt | Andelen elever som var fritatt fra prøven. | Kildens kolonner for fritatt og ikke deltatt (K-gs) | belagt |
| `np.lesing.ikke_deltatt` | Ikke deltatt | Andelen elever som ikke deltok på prøven. | Kildens kolonner for fritatt og ikke deltatt (K-gs) | belagt |
| `np.regning` | Nasjonale prøver: regning | Gjennomsnittlige skalapoeng for elevene som deltok på den nasjonale prøven i regning. Prøven tas om høsten. | K-gs («Prøvene tas om høsten i skoleåret»), N23 | omskrevet |
| `np.regning.fritatt` | Fritatt | Andelen elever som var fritatt fra prøven. | Kildens kolonner for fritatt og ikke deltatt (K-gs) | belagt |
| `np.regning.ikke_deltatt` | Ikke deltatt | Andelen elever som ikke deltok på prøven. | Kildens kolonner for fritatt og ikke deltatt (K-gs) | belagt |
| `np.engelsk` | Nasjonale prøver: engelsk | Gjennomsnittlige skalapoeng for elevene som deltok på den nasjonale prøven i engelsk. Prøven tas om høsten. | K-gs («Prøvene tas om høsten i skoleåret»), N23 | omskrevet |
| `np.engelsk.fritatt` | Fritatt | Andelen elever som var fritatt fra prøven. | Kildens kolonner for fritatt og ikke deltatt (K-gs) | belagt |
| `np.engelsk.ikke_deltatt` | Ikke deltatt | Andelen elever som ikke deltok på prøven. | Kildens kolonner for fritatt og ikke deltatt (K-gs) | belagt |
| `gsp` | Grunnskolepoeng | Alle standpunkt- og eksamenskarakterene på vitnemålet legges sammen, deles på antall karakterer og ganges med ti. | N13 (Udirs beskrivelse av utregningen) | omskrevet |
| `kar.norsk.eksamen` | Skriftlig eksamen i norsk hovedmål | Gjennomsnittskarakteren for elevene på 10. trinn som var oppe til skriftlig eksamen i norsk hovedmål. | K-gs («Bare elevene som var oppe til skriftlig eksamen i faget, er med.») | omskrevet |
| `kar.matematikk.eksamen` | Skriftlig eksamen i matematikk | Gjennomsnittskarakteren for elevene på 10. trinn som var oppe til skriftlig eksamen i matematikk. | K-gs («Bare elevene som var oppe til skriftlig eksamen i faget, er med.») | omskrevet |
| `kar.engelsk.eksamen` | Skriftlig eksamen i engelsk | Gjennomsnittskarakteren for elevene på 10. trinn som var oppe til skriftlig eksamen i engelsk. | K-gs («Bare elevene som var oppe til skriftlig eksamen i faget, er med.») | omskrevet |
| `kar.norsk.standpunkt` | Standpunkt i norsk hovedmål skriftlig | Gjennomsnittet av standpunktkarakterene i norsk hovedmål skriftlig på 10. trinn. | K-gs (gjennomsnitt av karakterene for elevene på 10. trinn) | omskrevet |
| `kar.matematikk.standpunkt` | Standpunkt i matematikk | Gjennomsnittet av standpunktkarakterene i matematikk på 10. trinn. | K-gs (gjennomsnitt av karakterene for elevene på 10. trinn) | belagt |
| `kar.engelsk.standpunkt` | Standpunkt i engelsk | Gjennomsnittet av standpunktkarakterene i engelsk på 10. trinn. | K-gs (gjennomsnitt av karakterene for elevene på 10. trinn) | belagt |
| `vkar.nor1267.eksamen_skriftlig` | Norsk hovedmål, skriftlig eksamen | Gjennomsnittskarakteren for elevene som fikk karakter i faget ved skolen. | K-vgs (gjennomsnittskarakter for elevene ved skolen i faget) | belagt |
| `vkar.eng1007.eksamen_skriftlig` | Engelsk, skriftlig eksamen | Gjennomsnittskarakteren for elevene som fikk karakter i faget ved skolen. | K-vgs (gjennomsnittskarakter for elevene ved skolen i faget) | belagt |
| `vkar.mat1019.eksamen_skriftlig` | Matematikk 1P, skriftlig eksamen | Gjennomsnittskarakteren for elevene som fikk karakter i faget ved skolen. | K-vgs (gjennomsnittskarakter for elevene ved skolen i faget) | belagt |
| `vkar.mat1021.eksamen_skriftlig` | Matematikk 1T, skriftlig eksamen | Gjennomsnittskarakteren for elevene som fikk karakter i faget ved skolen. | K-vgs (gjennomsnittskarakter for elevene ved skolen i faget) | belagt |
| `vkar.mat1023.eksamen_skriftlig` | Matematikk 2P, skriftlig eksamen | Gjennomsnittskarakteren for elevene som fikk karakter i faget ved skolen. | K-vgs (gjennomsnittskarakter for elevene ved skolen i faget) | belagt |
| `vkar.eng1008.eksamen_muntlig` | Engelsk, muntlig eksamen | Gjennomsnittskarakteren for elevene som fikk karakter i faget ved skolen. | K-vgs (gjennomsnittskarakter for elevene ved skolen i faget) | belagt |
| `vkar.his1010.eksamen_muntlig` | Historie, muntlig eksamen | Gjennomsnittskarakteren for elevene som fikk karakter i faget ved skolen. | K-vgs (gjennomsnittskarakter for elevene ved skolen i faget) | belagt |
| `vkar.nat1007.eksamen_muntlig` | Naturfag, muntlig eksamen | Gjennomsnittskarakteren for elevene som fikk karakter i faget ved skolen. | K-vgs (gjennomsnittskarakter for elevene ved skolen i faget) | belagt |
| `vkar.mat1020.eksamen_muntlig` | Matematikk 1P, muntlig eksamen | Gjennomsnittskarakteren for elevene som fikk karakter i faget ved skolen. | K-vgs (gjennomsnittskarakter for elevene ved skolen i faget) | belagt |
| `vkar.mat1022.eksamen_muntlig` | Matematikk 1T, muntlig eksamen | Gjennomsnittskarakteren for elevene som fikk karakter i faget ved skolen. | K-vgs (gjennomsnittskarakter for elevene ved skolen i faget) | belagt |
| `vkar.mat1024.eksamen_muntlig` | Matematikk 2P, muntlig eksamen | Gjennomsnittskarakteren for elevene som fikk karakter i faget ved skolen. | K-vgs (gjennomsnittskarakter for elevene ved skolen i faget) | belagt |
| `vkar.nor1267.standpunkt` | Norsk hovedmål skriftlig, standpunkt | Gjennomsnittskarakteren for elevene som fikk karakter i faget ved skolen. | K-vgs (gjennomsnittskarakter for elevene ved skolen i faget) | belagt |
| `vkar.eng1007.standpunkt` | Engelsk, standpunkt | Gjennomsnittskarakteren for elevene som fikk karakter i faget ved skolen. | K-vgs (gjennomsnittskarakter for elevene ved skolen i faget) | belagt |
| `vkar.his1010.standpunkt` | Historie, standpunkt | Gjennomsnittskarakteren for elevene som fikk karakter i faget ved skolen. | K-vgs (gjennomsnittskarakter for elevene ved skolen i faget) | belagt |
| `vkar.nat1007.standpunkt` | Naturfag, standpunkt | Gjennomsnittskarakteren for elevene som fikk karakter i faget ved skolen. | K-vgs (gjennomsnittskarakter for elevene ved skolen i faget) | belagt |
| `vkar.mat1019.standpunkt` | Matematikk 1P, standpunkt | Gjennomsnittskarakteren for elevene som fikk karakter i faget ved skolen. | K-vgs (gjennomsnittskarakter for elevene ved skolen i faget) | belagt |
| `vkar.mat1021.standpunkt` | Matematikk 1T, standpunkt | Gjennomsnittskarakteren for elevene som fikk karakter i faget ved skolen. | K-vgs (gjennomsnittskarakter for elevene ved skolen i faget) | belagt |
| `vkar.mat1023.standpunkt` | Matematikk 2P, standpunkt | Gjennomsnittskarakteren for elevene som fikk karakter i faget ved skolen. | K-vgs (gjennomsnittskarakter for elevene ved skolen i faget) | belagt |
| `fravaer.dager` | Fravær i dager | Antall hele dager fravær den midterste eleven på 10. trinn har ført på vitnemålet (medianen). Fravær som ikke føres på vitnemålet, er ikke med. | N12 (median, og bare fravær ført på vitnemålet) | omskrevet |
| `fravaer.timer` | Fravær i enkelttimer | Antall enkelttimer fravær den midterste eleven på 10. trinn har ført på vitnemålet (medianen). Fravær som ikke føres på vitnemålet, er ikke med. | N12 (median, og bare fravær ført på vitnemålet) | omskrevet |
| `fravaer.dager.snitt` | Fravær i dager, gjennomsnitt | Gjennomsnittlig antall hele dager fravær per elev på 10. trinn. | K-gs, N12 | omskrevet |
| `fravaer.timer.snitt` | Fravær i enkelttimer, gjennomsnitt | Gjennomsnittlig antall enkelttimer fravær per elev på 10. trinn. | K-gs, N12 | omskrevet |
| `vsluttet` | Sluttet i løpet av skoleåret | Andelen av elevene som sluttet på skolen i løpet av skoleåret. | K-vgs («Andel av elevene som sluttet i løpet av skoleåret») | belagt |
| `vovergang.progresjon` | Gikk videre til et høyere nivå | Andelen av elevene som 1. oktober året etter var på et høyere nivå, for eksempel gikk fra Vg1 til Vg2, eller fra Vg2 til Vg3 eller lære. | N20 (Udirs definisjon av utfallene, målt 1. oktober) | omskrevet |
| `vfravaer.vitnemaal.dager_median` | Fravær i dager | Antall hele dager fravær den midterste eleven får ført på vitnemålet (medianen). Eleven kan kreve at inntil ti dager dokumentert fravær i året ikke føres. | N16 (vitnemålsfravær) | omskrevet |
| `vfravaer.vitnemaal.timer_median` | Fravær i enkelttimer | Antall enkelttimer fravær den midterste eleven får ført på vitnemålet (medianen). | N16 (vitnemålsfravær) | omskrevet |
| `vfravaer.vitnemaal.dager_snitt` | Fravær i dager, gjennomsnitt | Gjennomsnittlig antall hele dager fravær per elev, av fraværet som føres på vitnemålet. | N16 (vitnemålsfravær) | omskrevet |
| `vfravaer.vitnemaal.timer_snitt` | Fravær i enkelttimer, gjennomsnitt | Gjennomsnittlig antall enkelttimer fravær per elev, av fraværet som føres på vitnemålet. | N16 (vitnemålsfravær) | omskrevet |
| `vfravaer.totalt.dager_median` | Totalt fravær i dager | Antall hele dager den midterste eleven var borte fra undervisningen (medianen). Fravær som ikke føres på vitnemålet, er også med. | N16 (totalt fravær) | omskrevet |
| `vfravaer.totalt.timer_median` | Totalt fravær i enkelttimer | Antall enkelttimer den midterste eleven var borte fra undervisningen (medianen). Fravær som ikke føres på vitnemålet, er også med. | N16 (totalt fravær) | omskrevet |
| `vfravaer.totalt.dager_snitt` | Totalt fravær i dager, gjennomsnitt | Gjennomsnittlig antall hele dager elevene var borte fra undervisningen. Fravær som ikke føres på vitnemålet, er også med. | N16 (totalt fravær) | omskrevet |
| `vfravaer.totalt.timer_snitt` | Totalt fravær i enkelttimer, gjennomsnitt | Gjennomsnittlig antall enkelttimer elevene var borte fra undervisningen. Fravær som ikke føres på vitnemålet, er også med. | N16 (totalt fravær) | omskrevet |
| `vovergang.ikke_progresjon` | Gikk ikke videre til et høyere nivå | Andelen av elevene som 1. oktober året etter ikke var på et høyere nivå. De fortsatte på samme trinn, gjorde omvalg eller var ute av videregående opplæring. | N20 (Udirs definisjon av utfallene, målt 1. oktober) | omskrevet |
| `vovergang.repetisjon` | Fortsatte på samme trinn | Andelen av elevene som året etter gikk på samme trinn i samme utdanningsprogram. Kilden kaller det repetisjon. Det gjelder for eksempel elever som har vedtak om å ta trinnet over to år. | N20 (Udirs definisjon av utfallene, målt 1. oktober) | omskrevet |
| `vovergang.omvalg` | Gjorde omvalg | Andelen av elevene som kilden fører med utfallet «omvalg» året etter. De har da ikke gått videre til et høyere nivå. | N20 (Udirs definisjon av utfallene, målt 1. oktober) | omskrevet |
| `vovergang.ute` | Var ute av videregående opplæring året etter | Andelen av elevene som ikke var i videregående opplæring 1. oktober året etter. Elever som søkte læreplass og ikke hadde kontrakt 1. oktober, og elever på skole i utlandet som fylkeskommunen ikke har organisert, regnes med her. | N20 (Udirs definisjon av utfallene, målt 1. oktober) | omskrevet |
| `vovergang.til_studieforberedende` | Gikk videre på studieforberedende | Andelen av elevene som 1. oktober året etter hadde gått videre til et studieforberedende utdanningsprogram. | N20 (Udirs definisjon av utfallene, målt 1. oktober) | omskrevet |
| `vovergang.til_yrkesfag` | Gikk videre på yrkesfag | Andelen av elevene som 1. oktober året etter hadde gått videre til et yrkesfaglig utdanningsprogram. | N20 (Udirs definisjon av utfallene, målt 1. oktober) | omskrevet |
| `vovergang.til_paabygg` | Gikk videre til påbygg | Andelen av elevene som 1. oktober året etter gikk på påbygg. Utdanningsdirektoratet fører dette utfallet bare for elever som gikk på Vg2. | N20 (Udirs definisjon av utfallene, målt 1. oktober) | omskrevet |
| `vovergang.til_bedrift` | Gikk videre til opplæring i bedrift | Andelen av elevene som 1. oktober året etter var i opplæring i bedrift (lære). | N20 (Udirs definisjon av utfallene, målt 1. oktober) | omskrevet |
| `vovergang.til_alternativ` | Gikk videre til alternativ til læreplass | Andelen av elevene som 1. oktober året etter var på et alternativ til læreplass i bedrift. Utdanningsdirektoratet fører dette utfallet bare for elever som gikk på Vg2. | N20 (Udirs definisjon av utfallene, målt 1. oktober) | omskrevet |
| `vovergang.ukjent` | Ukjent utfall | Andelen av elevene som kilden fører med ukjent utfall året etter. | N20 (Udirs definisjon av utfallene, målt 1. oktober) | omskrevet |
| `elever` | Elever | Antall elever ved skolen 1. oktober. | K-gs og K-vgs (elever per 1. oktober) | belagt |
| `velever` | Elever | Antall elever ved skolen 1. oktober. | K-gs og K-vgs (elever per 1. oktober) | belagt |
| `velever.prog.ba` | Elever på utdanningsprogrammet Bygg- og anleggsteknikk | Antall elever på utdanningsprogrammet. | K-vgs (kildens navn på utdanningsprogrammene) | belagt |
| `velever.prog.dt` | Elever på utdanningsprogrammet Håndverk, design og produktutvikling | Antall elever på utdanningsprogrammet. | K-vgs (kildens navn på utdanningsprogrammene) | belagt |
| `velever.prog.el` | Elever på utdanningsprogrammet Elektro og datateknologi | Antall elever på utdanningsprogrammet. | K-vgs (kildens navn på utdanningsprogrammene) | belagt |
| `velever.prog.fd` | Elever på utdanningsprogrammet Frisør, blomster, interiør og eksponeringsdesign | Antall elever på utdanningsprogrammet. | K-vgs (kildens navn på utdanningsprogrammene) | belagt |
| `velever.prog.hs` | Elever på utdanningsprogrammet Helse- og oppvekstfag | Antall elever på utdanningsprogrammet. | K-vgs (kildens navn på utdanningsprogrammene) | belagt |
| `velever.prog.id` | Elever på utdanningsprogrammet Idrettsfag | Antall elever på utdanningsprogrammet. | K-vgs (kildens navn på utdanningsprogrammene) | belagt |
| `velever.prog.im` | Elever på utdanningsprogrammet Informasjonsteknologi og medieproduksjon | Antall elever på utdanningsprogrammet. | K-vgs (kildens navn på utdanningsprogrammene) | belagt |
| `velever.prog.kd` | Elever på utdanningsprogrammet Kunst, design og arkitektur | Antall elever på utdanningsprogrammet. | K-vgs (kildens navn på utdanningsprogrammene) | belagt |
| `velever.prog.md` | Elever på utdanningsprogrammet Musikk, dans og drama | Antall elever på utdanningsprogrammet. | K-vgs (kildens navn på utdanningsprogrammene) | belagt |
| `velever.prog.me` | Elever på utdanningsprogrammet Medier og kommunikasjon | Antall elever på utdanningsprogrammet. | K-vgs (kildens navn på utdanningsprogrammene) | belagt |
| `velever.prog.na` | Elever på utdanningsprogrammet Naturbruk | Antall elever på utdanningsprogrammet. | K-vgs (kildens navn på utdanningsprogrammene) | belagt |
| `velever.prog.pb` | Elever på utdanningsprogrammet Påbygging til generell studiekompetanse | Antall elever på utdanningsprogrammet. | K-vgs (kildens navn på utdanningsprogrammene) | belagt |
| `velever.prog.rm` | Elever på utdanningsprogrammet Restaurant- og matfag | Antall elever på utdanningsprogrammet. | K-vgs (kildens navn på utdanningsprogrammene) | belagt |
| `velever.prog.sfb` | Elever på studieforberedende utdanningsprogram | Antall elever på utdanningsprogrammet. | K-vgs (kildens navn på utdanningsprogrammene) | belagt |
| `velever.prog.sn` | Elever på utdanningsprogrammet Studieforberedende Vg3 Naturbruk | Antall elever på utdanningsprogrammet. | K-vgs (kildens navn på utdanningsprogrammene) | belagt |
| `velever.prog.sr` | Elever på utdanningsprogrammet Salg, service og reiseliv | Antall elever på utdanningsprogrammet. | K-vgs (kildens navn på utdanningsprogrammene) | belagt |
| `velever.prog.st` | Elever på utdanningsprogrammet Studiespesialisering | Antall elever på utdanningsprogrammet. | K-vgs (kildens navn på utdanningsprogrammene) | belagt |
| `velever.prog.tp` | Elever på utdanningsprogrammet Teknologi- og industrifag | Antall elever på utdanningsprogrammet. | K-vgs (kildens navn på utdanningsprogrammene) | belagt |
| `velever.prog.yrk` | Elever på yrkesfaglige utdanningsprogram | Antall elever på utdanningsprogrammet. | K-vgs (kildens navn på utdanningsprogrammene) | belagt |
| `laerertetthet.g2` | Elever per lærer i ordinær undervisning | Et beregnet forholdstall for hvor mange elever det er per lærer i ordinær undervisning. Kilden kaller tallet gruppestørrelse 2. Lavt tall betyr høy lærertetthet. | K-gs (kildens navn «Lærertetthet i ordinær undervisning (gruppestørrelse 2)»). Definisjon ikke funnet på nett | omskrevet |
| `laerertetthet.g1` | Elever per lærer (gruppestørrelse 1) | Et beregnet forholdstall for hvor mange elever det er per lærer. Kilden kaller tallet gruppestørrelse 1, og forklarer ikke i filene hva som skiller det fra tallet for ordinær undervisning. Lavt tall betyr høy lærertetthet. | K-gs. Definisjon ikke funnet, verken i filene eller på nett (N03, N05, N06, N07) | omskrevet |
| `laerere.uten_godkjent.andel` | Lærere uten godkjent utdanning | Andelen av lærerne ved skolen som ikke oppfyller kompetansekravene for tilsetting. Vi har regnet andelen ut av antallene kilden oppgir. | N05, K-gs («Regnet ut av leseren») | omskrevet |
| `laerere.studiepoeng.norsk.andel` | Lærere med fordypning i norsk | Andelen av lærerne som underviser i norsk, som oppfyller kravet om studiepoeng i faget: minst 30 på 1.–7. trinn og minst 60 på 8.–10. trinn. Vi har regnet andelen ut av antallene kilden oppgir. | K-gs (kravet per trinngruppe), N05 | omskrevet |
| `laerere.studiepoeng.matematikk.andel` | Lærere med fordypning i matematikk | Andelen av lærerne som underviser i matematikk, som oppfyller kravet om studiepoeng i faget: minst 30 på 1.–7. trinn og minst 60 på 8.–10. trinn. Vi har regnet andelen ut av antallene kilden oppgir. | K-gs (kravet per trinngruppe), N05 | omskrevet |
| `laerere.studiepoeng.engelsk.andel` | Lærere med fordypning i engelsk | Andelen av lærerne som underviser i engelsk, som oppfyller kravet om studiepoeng i faget: minst 30 på 1.–7. trinn og minst 60 på 8.–10. trinn. Vi har regnet andelen ut av antallene kilden oppgir. | K-gs (kravet per trinngruppe), N05 | omskrevet |

### 3.3 Endringene, før og etter

| Felt | Før | Nå | Hvorfor |
|---|---|---|---|
| `deler.miljo.ingress` | Elevenes egne svar i Elevundersøkelsen. Skalaen går fra 1 til 5. | Elevenes egne svar i Elevundersøkelsen. De fleste tallene er gjennomsnitt på en skala fra 1 til 5, der høyere tall betyr mer positive svar. Mobbing og svarprosent står i prosent. | Den gamle teksten gjaldt ikke mobbing og svarprosent, som står i prosent, og sa ikke hvilken vei skalaen går. |
| `merker.inntak` | Prøven tas om høsten på 8. trinn og viser hva elevene kunne da de begynte på skolen. | Prøven tas om høsten på 8. trinn og viser hva elevene kunne da de begynte på ungdomstrinnet. | «Da de begynte på skolen» er feil for skoler som har både barnetrinn og ungdomstrinn. |
| `eu.mestring.forklaring` | Om elevene opplever at de får til skolearbeidet. | Om elevene klarer oppgaver og lekser på egen hånd, og forstår det læreren forklarer. | Lagt tett på spørsmålene kilden oppgir for indikatoren. |
| `eu.mobbing.forklaring` | Andelen elever som oppgir at de blir mobbet på skolen. | Andelen elever som svarer at de er blitt mobbet de siste månedene, av andre elever, digitalt eller av voksne på skolen. | Lagt tett på spørsmålene kilden oppgir for indikatoren. |
| `eu.faglig_utfordring.forklaring` | Om elevene får utfordringer som gjør at de får vist hva de kan. | Om elevene svarer at de får nok utfordringer på skolen. | Lagt tett på spørsmålene kilden oppgir for indikatoren. |
| `eu.vurdering_for_laering.forklaring` | Om elevene får tilbakemeldinger de kan bruke til å bli bedre. | Om lærerne forklarer målene, gir tilbakemeldinger elevene kan bruke til å bli bedre, og lar elevene være med og vurdere arbeidet sitt. | Lagt tett på spørsmålene kilden oppgir for indikatoren. |
| `eu.laeringskultur.forklaring` | Om det er arbeidsro i timene og om klassen synes det er viktig å jobbe godt. | Om det er arbeidsro i timene, om klassen synes det er viktig å jobbe godt, og om lærerne synes det er greit at elevene gjør feil. | Lagt tett på spørsmålene kilden oppgir for indikatoren. |
| `eu.elevdemokrati.forklaring` | Om elevene får være med og bestemme, og om skolen hører på dem. | Om elevene får være med og foreslå hvordan de skal arbeide og hvilke regler klassen skal ha, og om skolen hører på forslagene deres. | Lagt tett på spørsmålene kilden oppgir for indikatoren. |
| `eu.stotte_hjemmefra.forklaring` | Om elevene opplever at de hjemme viser interesse for skolearbeidet. Sier mer om hjemmene enn om skolen. | Om elevene opplever at de hjemme viser interesse for skolearbeidet, hjelper med leksene og oppmuntrer dem. Spørsmålene handler om hjemmet, ikke om skolen. | Strøket: at tallet «sier mer om hjemmene enn om skolen». Det er ikke belagt. Erstattet med hva spørsmålene handler om. |
| `eu.veiledning_ungdomsskolen.forklaring` | Om elevene er fornøyd med veiledningen om videre utdanning og yrke. | Om elevene mener de har fått et godt grunnlag for å velge utdanning og yrke, så langt på ungdomsskolen. | Lagt tett på spørsmålene kilden oppgir for indikatoren. |
| `np.lesing.forklaring` | Resultatet på nasjonal prøve i lesing, i skalapoeng. | Gjennomsnittlige skalapoeng for elevene som deltok på den nasjonale prøven i lesing. Prøven tas om høsten. | Presisert hva tallet er, og hvem som er med. «Resultatet» sa ikke at det er et gjennomsnitt. |
| `np.regning.forklaring` | Resultatet på nasjonal prøve i regning, i skalapoeng. | Gjennomsnittlige skalapoeng for elevene som deltok på den nasjonale prøven i regning. Prøven tas om høsten. | Presisert hva tallet er, og hvem som er med. «Resultatet» sa ikke at det er et gjennomsnitt. |
| `np.engelsk.forklaring` | Resultatet på nasjonal prøve i engelsk, i skalapoeng. | Gjennomsnittlige skalapoeng for elevene som deltok på den nasjonale prøven i engelsk. Prøven tas om høsten. | Presisert hva tallet er, og hvem som er med. «Resultatet» sa ikke at det er et gjennomsnitt. |
| `gsp.forklaring` | Summen av alle avsluttende karakterer på vitnemålet, delt på antall karakterer og ganget med ti. | Alle standpunkt- og eksamenskarakterene på vitnemålet legges sammen, deles på antall karakterer og ganges med ti. | Erstattet med Udirs beskrivelse av utregningen. |
| `kar.norsk.eksamen.kort` | Skriftlig eksamen i norsk | Skriftlig eksamen i norsk hovedmål | Presisert at det gjelder norsk hovedmål, og at bare elever som var oppe til skriftlig eksamen, er med. |
| `kar.norsk.eksamen.forklaring` | Gjennomsnittskarakteren til skriftlig eksamen i norsk på 10. trinn. | Gjennomsnittskarakteren for elevene på 10. trinn som var oppe til skriftlig eksamen i norsk hovedmål. | Presisert at det gjelder norsk hovedmål, og at bare elever som var oppe til skriftlig eksamen, er med. |
| `kar.matematikk.eksamen.forklaring` | Gjennomsnittskarakteren til skriftlig eksamen i matematikk på 10. trinn. | Gjennomsnittskarakteren for elevene på 10. trinn som var oppe til skriftlig eksamen i matematikk. | Presisert at det gjelder norsk hovedmål, og at bare elever som var oppe til skriftlig eksamen, er med. |
| `kar.engelsk.eksamen.forklaring` | Gjennomsnittskarakteren til skriftlig eksamen i engelsk på 10. trinn. | Gjennomsnittskarakteren for elevene på 10. trinn som var oppe til skriftlig eksamen i engelsk. | Presisert at det gjelder norsk hovedmål, og at bare elever som var oppe til skriftlig eksamen, er med. |
| `kar.norsk.standpunkt.kort` | Standpunkt i norsk | Standpunkt i norsk hovedmål skriftlig | Presisert at det gjelder norsk hovedmål, og at bare elever som var oppe til skriftlig eksamen, er med. |
| `kar.norsk.standpunkt.forklaring` | Gjennomsnittet av standpunktkarakterene i norsk på 10. trinn. | Gjennomsnittet av standpunktkarakterene i norsk hovedmål skriftlig på 10. trinn. | Presisert at det gjelder norsk hovedmål, og at bare elever som var oppe til skriftlig eksamen, er med. |
| `fravaer.dager.forklaring` | Antall hele dager den midterste eleven på 10. trinn var borte i løpet av skoleåret (medianen). | Antall hele dager fravær den midterste eleven på 10. trinn har ført på vitnemålet (medianen). Fravær som ikke føres på vitnemålet, er ikke med. | Skrevet inn Udirs definisjon: medianen, og bare fravær som er ført på vitnemålet. |
| `fravaer.timer.forklaring` | Antall enkelttimer den midterste eleven på 10. trinn var borte i løpet av skoleåret (medianen). | Antall enkelttimer fravær den midterste eleven på 10. trinn har ført på vitnemålet (medianen). Fravær som ikke føres på vitnemålet, er ikke med. | Skrevet inn Udirs definisjon: medianen, og bare fravær som er ført på vitnemålet. |
| `fravaer.dager.snitt.forklaring` | Gjennomsnittlig antall hele dager borte på 10. trinn. | Gjennomsnittlig antall hele dager fravær per elev på 10. trinn. | Skrevet inn Udirs definisjon: medianen, og bare fravær som er ført på vitnemålet. |
| `fravaer.timer.snitt.forklaring` | Gjennomsnittlig antall enkelttimer borte på 10. trinn. | Gjennomsnittlig antall enkelttimer fravær per elev på 10. trinn. | Skrevet inn Udirs definisjon: medianen, og bare fravær som er ført på vitnemålet. |
| `vovergang.progresjon.kort` | Gikk videre til neste trinn | Gikk videre til et høyere nivå | Skrevet om etter Udirs definisjon av «progresjon» og underkategoriene. «Neste trinn» var upresist. |
| `vovergang.progresjon.forklaring` | Andelen av elevene som året etter var på neste trinn eller i lære. | Andelen av elevene som 1. oktober året etter var på et høyere nivå, for eksempel gikk fra Vg1 til Vg2, eller fra Vg2 til Vg3 eller lære. | Skrevet om etter Udirs definisjon av «progresjon» og underkategoriene. «Neste trinn» var upresist. |
| `vfravaer.vitnemaal.dager_median.forklaring` | Antall hele dager den midterste eleven har ført på vitnemålet (medianen). | Antall hele dager fravær den midterste eleven får ført på vitnemålet (medianen). Eleven kan kreve at inntil ti dager dokumentert fravær i året ikke føres. | Den gamle teksten viste bare til «Om tallene». Nå står Udirs definisjon ved tallet. |
| `vfravaer.vitnemaal.timer_median.forklaring` | Antall enkelttimer den midterste eleven har ført på vitnemålet (medianen). | Antall enkelttimer fravær den midterste eleven får ført på vitnemålet (medianen). | Den gamle teksten viste bare til «Om tallene». Nå står Udirs definisjon ved tallet. |
| `vfravaer.vitnemaal.dager_snitt.forklaring` | Se «Om tallene» for hva som regnes med. | Gjennomsnittlig antall hele dager fravær per elev, av fraværet som føres på vitnemålet. | Den gamle teksten viste bare til «Om tallene». Nå står Udirs definisjon ved tallet. |
| `vfravaer.vitnemaal.timer_snitt.forklaring` | Se «Om tallene» for hva som regnes med. | Gjennomsnittlig antall enkelttimer fravær per elev, av fraværet som føres på vitnemålet. | Den gamle teksten viste bare til «Om tallene». Nå står Udirs definisjon ved tallet. |
| `vfravaer.totalt.dager_median.forklaring` | Se «Om tallene» for hva som regnes med. | Antall hele dager den midterste eleven var borte fra undervisningen (medianen). Fravær som ikke føres på vitnemålet, er også med. | Den gamle teksten viste bare til «Om tallene». Nå står Udirs definisjon ved tallet. |
| `vfravaer.totalt.timer_median.forklaring` | Se «Om tallene» for hva som regnes med. | Antall enkelttimer den midterste eleven var borte fra undervisningen (medianen). Fravær som ikke føres på vitnemålet, er også med. | Den gamle teksten viste bare til «Om tallene». Nå står Udirs definisjon ved tallet. |
| `vfravaer.totalt.dager_snitt.forklaring` | Se «Om tallene» for hva som regnes med. | Gjennomsnittlig antall hele dager elevene var borte fra undervisningen. Fravær som ikke føres på vitnemålet, er også med. | Den gamle teksten viste bare til «Om tallene». Nå står Udirs definisjon ved tallet. |
| `vfravaer.totalt.timer_snitt.forklaring` | Se «Om tallene» for hva som regnes med. | Gjennomsnittlig antall enkelttimer elevene var borte fra undervisningen. Fravær som ikke føres på vitnemålet, er også med. | Den gamle teksten viste bare til «Om tallene». Nå står Udirs definisjon ved tallet. |
| `vovergang.ikke_progresjon.kort` | Gikk ikke videre til neste trinn | Gikk ikke videre til et høyere nivå | Skrevet om etter Udirs definisjon av «progresjon» og underkategoriene. «Neste trinn» var upresist. |
| `vovergang.ikke_progresjon.forklaring` | Andelen av elevene på trinnet med dette utfallet året etter. | Andelen av elevene som 1. oktober året etter ikke var på et høyere nivå. De fortsatte på samme trinn, gjorde omvalg eller var ute av videregående opplæring. | Skrevet om etter Udirs definisjon av «progresjon» og underkategoriene. «Neste trinn» var upresist. |
| `vovergang.repetisjon.kort` | Tok samme trinn om igjen | Fortsatte på samme trinn | Kildens fagord er forklart. Det kilden ikke forklarer, sier teksten ikke noe om. |
| `vovergang.repetisjon.forklaring` | Andelen av elevene på trinnet med dette utfallet året etter. | Andelen av elevene som året etter gikk på samme trinn i samme utdanningsprogram. Kilden kaller det repetisjon. Det gjelder for eksempel elever som har vedtak om å ta trinnet over to år. | Kildens fagord er forklart. Det kilden ikke forklarer, sier teksten ikke noe om. |
| `vovergang.omvalg.kort` | Byttet utdanningsprogram | Gjorde omvalg | Kildens fagord er forklart. Det kilden ikke forklarer, sier teksten ikke noe om. |
| `vovergang.omvalg.forklaring` | Andelen av elevene på trinnet med dette utfallet året etter. | Andelen av elevene som kilden fører med utfallet «omvalg» året etter. De har da ikke gått videre til et høyere nivå. | Kildens fagord er forklart. Det kilden ikke forklarer, sier teksten ikke noe om. |
| `vovergang.ute.forklaring` | Andelen av elevene på trinnet med dette utfallet året etter. | Andelen av elevene som ikke var i videregående opplæring 1. oktober året etter. Elever som søkte læreplass og ikke hadde kontrakt 1. oktober, og elever på skole i utlandet som fylkeskommunen ikke har organisert, regnes med her. | Skrevet om etter Udirs definisjon av «progresjon» og underkategoriene. «Neste trinn» var upresist. |
| `vovergang.til_studieforberedende.forklaring` | Andelen av elevene på trinnet med dette utfallet året etter. | Andelen av elevene som 1. oktober året etter hadde gått videre til et studieforberedende utdanningsprogram. | Skrevet om etter Udirs definisjon av «progresjon» og underkategoriene. «Neste trinn» var upresist. |
| `vovergang.til_yrkesfag.forklaring` | Andelen av elevene på trinnet med dette utfallet året etter. | Andelen av elevene som 1. oktober året etter hadde gått videre til et yrkesfaglig utdanningsprogram. | Skrevet om etter Udirs definisjon av «progresjon» og underkategoriene. «Neste trinn» var upresist. |
| `vovergang.til_paabygg.kort` | Gikk videre til påbygging | Gikk videre til påbygg | Skrevet om etter Udirs definisjon av «progresjon» og underkategoriene. «Neste trinn» var upresist. |
| `vovergang.til_paabygg.forklaring` | Andelen av elevene på trinnet med dette utfallet året etter. | Andelen av elevene som 1. oktober året etter gikk på påbygg. Utdanningsdirektoratet fører dette utfallet bare for elever som gikk på Vg2. | Skrevet om etter Udirs definisjon av «progresjon» og underkategoriene. «Neste trinn» var upresist. |
| `vovergang.til_bedrift.kort` | Gikk videre til lære i bedrift | Gikk videre til opplæring i bedrift | Skrevet om etter Udirs definisjon av «progresjon» og underkategoriene. «Neste trinn» var upresist. |
| `vovergang.til_bedrift.forklaring` | Andelen av elevene på trinnet med dette utfallet året etter. | Andelen av elevene som 1. oktober året etter var i opplæring i bedrift (lære). | Skrevet om etter Udirs definisjon av «progresjon» og underkategoriene. «Neste trinn» var upresist. |
| `vovergang.til_alternativ.kort` | Gikk videre til alternativ opplæring | Gikk videre til alternativ til læreplass | Skrevet om etter Udirs definisjon av «progresjon» og underkategoriene. «Neste trinn» var upresist. |
| `vovergang.til_alternativ.forklaring` | Andelen av elevene på trinnet med dette utfallet året etter. | Andelen av elevene som 1. oktober året etter var på et alternativ til læreplass i bedrift. Utdanningsdirektoratet fører dette utfallet bare for elever som gikk på Vg2. | Skrevet om etter Udirs definisjon av «progresjon» og underkategoriene. «Neste trinn» var upresist. |
| `vovergang.ukjent.kort` | Ukjent | Ukjent utfall | Kildens fagord er forklart. Det kilden ikke forklarer, sier teksten ikke noe om. |
| `vovergang.ukjent.forklaring` | Andelen av elevene på trinnet med dette utfallet året etter. | Andelen av elevene som kilden fører med ukjent utfall året etter. | Kildens fagord er forklart. Det kilden ikke forklarer, sier teksten ikke noe om. |
| `laerertetthet.g2.kort` | Elever per lærer i vanlig undervisning | Elever per lærer i ordinær undervisning | Navnet sier nå hva tallet er. Kildens fagord står i forklaringen. |
| `laerertetthet.g2.forklaring` | Hvor mange elever det i snitt er per lærer i en vanlig undervisningstime (gruppestørrelse 2). | Et beregnet forholdstall for hvor mange elever det er per lærer i ordinær undervisning. Kilden kaller tallet gruppestørrelse 2. Lavt tall betyr høy lærertetthet. | Navnet sier nå hva tallet er. Kildens fagord står i forklaringen. |
| `laerertetthet.g1.kort` | Elever per lærer, alle timer | Elever per lærer (gruppestørrelse 1) | Strøket: at gruppestørrelse 1 også omfatter spesialundervisning og særskilt språkopplæring. Ikke belagt. |
| `laerertetthet.g1.forklaring` | Hvor mange elever det i snitt er per lærer når også timer til spesialundervisning og særskilt språkopplæring regnes med (gruppestørrelse 1). | Et beregnet forholdstall for hvor mange elever det er per lærer. Kilden kaller tallet gruppestørrelse 1, og forklarer ikke i filene hva som skiller det fra tallet for ordinær undervisning. Lavt tall betyr høy lærertetthet. | Strøket: at gruppestørrelse 1 også omfatter spesialundervisning og særskilt språkopplæring. Ikke belagt. |
| `laerere.uten_godkjent.andel.forklaring` | Andelen av lærerne som ikke oppfyller kompetansekravene for tilsetting. | Andelen av lærerne ved skolen som ikke oppfyller kompetansekravene for tilsetting. Vi har regnet andelen ut av antallene kilden oppgir. | Udirs formulering: lærere som ikke oppfyller kompetansekravene for tilsetting. Sier også at andelen er regnet ut av oss. |
| `laerere.studiepoeng.norsk.andel.forklaring` | Andelen av lærerne som underviser i norsk, som oppfyller kravet om studiepoeng i faget. | Andelen av lærerne som underviser i norsk, som oppfyller kravet om studiepoeng i faget: minst 30 på 1.–7. trinn og minst 60 på 8.–10. trinn. Vi har regnet andelen ut av antallene kilden oppgir. | Skrevet inn hva kravet er, og at andelen er regnet ut av oss. |
| `laerere.studiepoeng.matematikk.andel.forklaring` | Andelen av lærerne som underviser i matematikk, som oppfyller kravet om studiepoeng i faget. | Andelen av lærerne som underviser i matematikk, som oppfyller kravet om studiepoeng i faget: minst 30 på 1.–7. trinn og minst 60 på 8.–10. trinn. Vi har regnet andelen ut av antallene kilden oppgir. | Skrevet inn hva kravet er, og at andelen er regnet ut av oss. |
| `laerere.studiepoeng.engelsk.andel.forklaring` | Andelen av lærerne som underviser i engelsk, som oppfyller kravet om studiepoeng i faget. | Andelen av lærerne som underviser i engelsk, som oppfyller kravet om studiepoeng i faget: minst 30 på 1.–7. trinn og minst 60 på 8.–10. trinn. Vi har regnet andelen ut av antallene kilden oppgir. | Skrevet inn hva kravet er, og at andelen er regnet ut av oss. |

### 3.4 Det som fortsatt er svakt belagt i oppsettet

- **«Lærere med fordypning i norsk» (og matematikk og engelsk).** Ordet «fordypning» er vårt. Kilden kaller rapporten «Lærere med godkjent utdanning i norsk, matematikk og engelsk». Forklaringen sier hva som telles, så navnet er latt stå. Et navn nærmere kilden er «Lærere som oppfyller kravet om studiepoeng i norsk».
- **«Standpunktkarakterer settes av skolen selv.»** Ordlyden er bestemt i B5. Den er ikke holdt mot regelverket.
- **Trinnet for matematikkfagene i videregående** (1P og 1T på Vg1, 2P på Vg2) er satt etter læreplanen og ikke kontrollert mot Utdanningsdirektoratets dokumentasjon. Det står som forbehold i katalogen. Se punkt 6 rad i.

## 4. «Om tallene» (`nettside/om-tallene.html` og `nettside/assets/side-om.js`)

Tall, datoer, eiertekst, kildeliste, perioder og forbehold hentes fra META når siden lastes. De er ikke skrevet for hånd, og er ikke ført opp her. Listen under gjelder setningene som står fast i siden.

| Del | Påstand | Bygger på | Dom |
|---|---|---|---|
| Hvem står bak | Eierteksten og teksten på eierens skolesider | B1 (ordrett), META `eier` | belagt |
| Hvem står bak | Nøytralt sted for offentlige tall. Ingen annonser, ingen sporing og ingen salg av data | B1 | belagt |
| Hvem står bak | Eierteksten står nederst på hver side | B1, `kjerne.js` (bunnen bygges der) | belagt |
| Hvem står bak | Eierform er ikke med i regelen for hvem en skole sammenlignes med. Skoler uten skolebidrag får samme tekst uansett eier | B4, B6 | belagt |
| Prøveversjon | Første utgave er en prøveversjon, og tallene kan inneholde feil | B1, META `proveversjon` | belagt |
| Prøveversjon | Tallene oppdateres ikke av seg selv. Fast, automatisk henting er ikke avtalt | B2 | belagt |
| Prøveversjon | Sidene ber søkemotorer om ikke å vise dem | B1 (`noindex, nofollow` på alle sider) | belagt |
| Kilder | Alle tallene om skolene kommer fra Utdanningsdirektoratet. Skoleregisteret er eneste kilde for hvilke skoler som finnes, navn, sted og eier. Elevundersøkelsen fra eksporttjenesten. Resten i to enkeltuttrekk fra statistikkbanken, 25.12. og 26.12.2026 | B2, META `kilder`, kildeteksten ved hvert tall i META | belagt |
| Kilder | Kommuner og fylker følger Kartverkets inndeling | META `kilder`, `hent/hent_kommuner.py` | belagt |
| Kilder | Udir legger dataene ut under NLOD og ber om kildelinjen «Inneholder data under NLOD, tilgjengeliggjort på data.udir.no» | VILKÅR (ordrett fra Udirs vilkår) | belagt |
| Kilder | Skoleregisteret og statistikkbanken står på data.norge.no med lisensen NLOD 2.0 | VILKÅR | belagt |
| Kilder | Kommuneinndelingen er lisensiert med CC BY 4.0, «© Kartverket» | VILKÅR (ordrett fra Kartverkets vilkår) | belagt |
| Kilder | Skolebidraget er beregnet av Statistisk sentralbyrå og publisert av Utdanningsdirektoratet | OMSTAT-U: «Det er Statistisk sentralbyrå (SSB) som har beregnet skolebidragsindikatorene.» | belagt |
| Kilder | Lisensene krever at vi sier fra når tallene er bearbeidet | VILKÅR (NLOD 2.0 og CC BY 4.0) | belagt |
| Kilder | Utdanningsdirektoratet, Statistisk sentralbyrå og Kartverket har ikke vært med på å lage nettstedet, og anbefaler det ikke | B2 («Udirs navn og logo brukes ikke til å anbefale nettstedet»). At de ikke har vært med, følger av hvordan arbeidet er gjort, og står ikke i noen kilde | **ny påstand**, se punkt 4.1 |
| Det vi har regnet ut | Tall for kommuner, fylker og landet er kildens egne. Ingen egne snitt over flere år. Ingen rangering | B5 | belagt |
| Det vi har regnet ut | Reglene for ordene mot landet, med grensene 1,96 standardfeil, 0,3 og 2 prosentpoeng, eksakt binomisk prøving for mobbing, og minst 20 elever eller svar | B5, DK | belagt |
| Det vi har regnet ut | Sluttet og overgang får ikke ord, fordi tallene også henger sammen med hvilke utdanningsprogram skolen har, og hvem som går der | B5 | belagt |
| Det vi har regnet ut | Grunnskolepoeng, karakterer, fravær og lærertetthet får ikke ord, fordi usikkerheten ikke er kjent | B5 | belagt |
| Det vi har regnet ut | Streken går fra 10. til 90. prosentil med medianen. Bare skoler med side og tall, og minst 20 bak tallet der antallet finnes. Ingen fordeling under 10 skoler | B5, DK | belagt |
| Det vi har regnet ut | Skoler av samme type og størrelse: gruppene, størrelsesbåndene, KOSTRA-gruppe eller programtilbud, og hvordan regelen utvides | B4, DK | belagt |
| Det vi har regnet ut | Tall for hele grunnskolen sammenlignes med grunnskoler | DK (gruppen `gs`) | belagt |
| Det vi har regnet ut | Skoler uten elevtall i siste telling sammenlignes med alle skoler av samme slag | Følger av tallene: regelteksten i skolefilene («Alle skoler med barnetrinn, fordi skolen ikke har elevtall for 2026-27») | belagt |
| Det vi har regnet ut | Svalbard har ingen KOSTRA-gruppe, og grunnskolen der sammenlignes med skoler av samme størrelse i hele landet | Følger av tallene: regelteksten i skolefilen for grunnskolen på Svalbard | belagt |
| Det vi har regnet ut | Andelene for lærere er regnet ut av antallene | K-gs («Regnet ut av leseren … Kilden oppgir bare antallene.») | belagt |
| Det vi har regnet ut | Intervallet for nasjonale prøver er snittet minus og pluss usikkerheten kilden oppgir | K-gs | belagt |
| Det vi har regnet ut | Kilden skriver aldri 0 for antall elever på et trinn, og vi viser 0 når resten av tallene viser det | B5, K-gs | belagt |
| Det vi har regnet ut | Lærertetthet under 1 og over 40 vises som åpenbart feil. Grensen er vår, og noen tall like over 40 kan være riktige | B5, K-gs | belagt |
| Det vi har regnet ut | Mobbetall for skoler og kommuner vises fra 2023-24, landstallet for alle år | B5, DK | belagt |
| Skolens bidrag | Hva skolebidraget er, og at det er null når skolens bidrag er likt landsgjennomsnittet | OMSTAT-B og OMSTAT-U | belagt |
| Skolens bidrag | Hva som måles og justeres for i hver trinngruppe, og hva familiebakgrunn er | B6, OMSTAT-B og OMSTAT-U | belagt |
| Skolens bidrag | Skalapoeng for 1.–4. og 5.–7. trinn, karakterpoeng for 8.–10. trinn | META `bidrag.enhet`, OMSTAT | belagt |
| Skolens bidrag | De tre utfallene, Udirs formuleringer, og at ordene er våre | B6, DK, OMSTAT | belagt |
| Skolens bidrag | Opptellingen av utfall i kommunen, fylket, landet og gruppen har vi gjort selv | DK (`bidragFordeling`), `side-skole.js` | belagt |
| Skolens bidrag | Hva perioden «2024+2025» betyr | B6. OMSTAT-U: «Med årgangen 2018+19 menes kullene som gikk i 10. trinn skoleårene 2017-18 og 2018-19.» OMSTAT-B: tilsvarende for 4. trinn | belagt |
| Skolens bidrag | Udirs setning om at det ikke er beregnet skolebidrag for ungdomstrinnet for 2019+20 og 2020+21 | OMSTAT-U (ordrett) | belagt |
| Skolens bidrag | Eksamen ble avlyst også skoleåret 2021-22, og periodene som mangler, er de der minst ett kull ikke hadde eksamen | N13 og periodene i META `bidrag.perioder` | **ny påstand**, se punkt 4.1 |
| Skolens bidrag | De fire Udir-sitatene under «Hva skolebidraget ikke er» | OMSTAT-B og OMSTAT-U (ordrett) | belagt |
| Skolens bidrag | Skolebidraget dekker lesing, regning, engelsk og skriftlig eksamen, ikke alt en skole gjør | B6, OMSTAT-B («i lesing, regning og engelsk») | belagt |
| Skolens bidrag | Hvorfor private grunnskoler, videregående skoler, noen offentlige skoler og kommuner mangler tall | B6 (ordrett), OMSTAT, N25, og tallene (ingen privat skole har tall etter 2018+2019) | belagt |
| Skolens bidrag | Skolebidraget henger også sammen med elevgrunnlag og landsdel | Står bare i B6. Ikke funnet i OMSTAT eller i noen annen kilde som er lest | **strøket** på «Om tallene». Se punkt 5.2, linje 160 |
| Når det ikke står et tall | De fem tekstene og hva de betyr | DK, META `celletekst` | belagt |
| Når det ikke står et tall | Udir skjermer tall for å ivareta personvernet | N10: «Vi skjermer noen resultater ("prikking") for å ivareta elevenes personvern.» | belagt |
| Når det ikke står et tall | Skjermede tall regnes aldri tilbake, antallet bak vises aldri, og vi forklarer ikke hvor grensene går | B5, DK | belagt, men se punkt 7.1 |
| Når det ikke står et tall | I listene telles skoler med skjermet tall, men de navngis ikke | B7 | belagt |
| Det som ikke finnes | Punktene om skolebidrag, justering, samlet tall, rangering, yrkesfag, individuelt tilrettelagt opplæring, mobbetall, nivåord og kart | B1, B5, B6, B7 | belagt |
| Skoler med og uten side | Vilkårene for å få side, og hva som skjer med tallene til skoler uten side | B3 | belagt |
| Skoler med og uten side | Tall flyttes ikke mellom avdeling og hovedenhet. Størrelse og trinn fra statistikkbanken. Dagens kommune og fylke. Nettadresse fra skoleregisteret | B3 | belagt |
| Brudd i tidsseriene | De seks bruddene i B5 | B5, og forbeholdene for enkeltår i META | belagt |
| Brudd i tidsseriene | Udir-sitatene om fravær, grunnskolepoeng, fravær i videregående og nye læreplaner | N12, N13, N16, N21 (ordrett) | belagt |
| Brudd i tidsseriene | Kilden har ingen eller svært få eksamenskarakterer i videregående 2020-21 og 2021-22. Udir skriver at skriftlig eksamen ble avlyst under pandemien | Forbeholdene for enkeltår i META, N22. Hvilke år eksamen ble avlyst, sier siden ikke noe om | belagt |
| Meld feil | Hvordan kommentarfunksjonen brukes | `nettside/assets/kommentar.js` (knappen «Kommenter», typen «Feil eller mangel», «Lagre kommentar», lagring i nettleseren, «Kopier alle») | belagt |
| `side-om.js` | Hva hver kilde brukes til, og lisensen | B2, B3, VILKÅR, kildetekstene i META | belagt |

### 4.1 Nye påstander på «Om tallene»

Disse står ikke ordrett i beslutningene eller i META. De er ført opp her så eieren kan se dem:

1. «Utdanningsdirektoratet, Statistisk sentralbyrå og Kartverket har ikke vært med på å lage det. At vi bruker tallene deres, betyr ikke at de anbefaler nettstedet eller eieren.» (delen om kilder)
2. «Eksamen ble avlyst også skoleåret 2021-22. Periodene som mangler i tallene vi har hentet, er de der minst ett av kullene ikke hadde eksamen.» (delen om skolens bidrag). Følger av N13 og periodene i META.
3. «Skjermingen er ikke en vurdering av skolen.» (delen om tomme ruter). Følger av at skjerming gjøres av hensyn til personvern (N10, N11).
4. «Regelen er vår egen, ikke Utdanningsdirektoratets.» om ordene mot landet. Følger av B5.
5. «Er feilen i kilden, kan vi ikke rette tallet selv, men vi kan la være å vise det eller skrive et forbehold ved det.» (delen om å melde feil). Følger av B5.
6. «Den bygger ikke på hvem elevene er.» om gruppen «skoler av samme type og størrelse». Følger av B4.

## 5. Forsiden og skolesiden

Disse sidene er ikke rettet her. Radene merket **forslag** bør rettes av den som eier siden. Forslagene ble tatt inn 26.12.2026, se punkt 9. Tabellene under viser tekstene slik de var før det.

### 5.1 Forsiden (`nettside/index.html`)

Linjenumrene gjelder filen slik den var 26.12.2026. `side-forside.js` setter bare inn verdier fra META (antall, fylker, dato, eiertekst, delene og kildelisten) og har ingen egne påstander.

| Linje | Påstand | Bygger på | Dom |
|---|---|---|---|
| 12 | Offentlige tall, samlet og forklart. Ingen annonser, ingen sporing og ingen salg av data. De samme reglene gjelder for alle skoler | B1 | belagt |
| 15 | Tall fra offentlige kilder, med kilden ved hvert tall | B2. Forklaringsboksen ved hvert tall har kilden | belagt |
| 17 | Ingen plassnummer og ingen samlet rangering | B5 | belagt |
| 32 | Skolesiden viser skolens bidrag og tallene hver for seg | B6, B7 | belagt |
| 38 | Kildens tall for kommunen, og skolene i kommunen side om side | B5, B7 | belagt |
| 44 | Sorter på ett tall om gangen. Ingen kolonne for plass | B7 | belagt |
| 50 | Inntil fire skoler side om side | B7, `side-sammenlign.js` (grensen er 4) | belagt |
| 66 | En skole er med når den er aktiv i skoleregisteret som grunnskole eller videregående, ligger i Norge og har elever eller publiserte tall | B3 | belagt |
| 66 | «Voksenopplæring, nettskoler, sykehusskoler, rene spesialskoler og norske skoler i utlandet er ikke med.» | B3 nevner også eksamenskontor og fengselsundervisning | **forslag**: «Enheter som skoleregisteret merker som voksenopplæring, nettskole, eksamenskontor, fengselsundervisning, sykehusskole, ren spesialskole eller norsk skole i utlandet, er ikke med.» |
| 66 | En skole med både barnetrinn og ungdomstrinn er talt med begge steder | B4, META `antall` | belagt |
| 72 | Svalbard er ikke et fylke, men står i listen | B3, META `fylker` | belagt |
| 83 | Den samlede vurderingen bygger på skolebidraget alene, vises per trinngruppe, med grunnlaget rett under | B6 | belagt |
| 84 | Udir publiserer ikke skolebidrag for den enkelte private skole, og ikke for videregående siden 2019–20 | B6, N25, og tallene | belagt |
| 89 | «Tallene legges aldri sammen.» | B5 | belagt |
| 89 | «Året og antallet elever eller svar står ved hvert tall.» | 30 av de 98 tallene har ikke noe antall (`nBetyr` er tom i META): elevtall, elever per program, lærertetthet, svarprosent, og andel fritatt og ikke deltatt | **forslag**: «Året står ved hvert tall. Antallet elever eller svar står ved tallet når kilden oppgir det.» |
| 93 | «Hvert tall står ved siden av kommunen, fylket, landet og skoler av samme type og størrelse.» | Kommunefilene har ingen tall for videregående, så tall for videregående står uten kommune. Gruppen mangler når færre enn 10 skoler har tall | **forslag**: «Tallene står ved siden av kommunen, fylket og landet, og ved siden av skoler av samme type og størrelse. Tall for videregående skoler finnes ikke for kommunen.» |
| 94 | Tall for kommunen, fylket og landet er kildens egne. Tallet for gruppen har vi regnet ut selv | B5 | belagt |
| 104 | Eierteksten | B1 | belagt |
| 107 | Vi regner aldri tall for kommuner, fylker og landet som snitt av skolene | B5 | belagt |
| 108 | Ingen plassnummer og ingen samlet rangering. Lister kan sorteres på ett tall | B5, B7 | belagt |
| 109 | «Antallet elever eller svar bak tallet vises sammen med tallet. Skjermede tall regnes aldri tilbake.» | Som linje 89: gjelder ikke alle tall | **forslag**: «Antallet elever eller svar bak tallet vises sammen med tallet når kilden oppgir det. Skjermede tall regnes aldri tilbake.» |
| 110 | Vi selger ikke annonser eller data | B1 | belagt |

### 5.2 Skolesiden (`nettside/assets/side-skole.js` og `nettside/assets/kjerne.js`)

| Linje | Påstand | Bygger på | Dom |
|---|---|---|---|
| 68–69 | Kart hos en annen tjeneste. «Nettadresse ifølge Nasjonalt skoleregister» | B1, B3 | belagt |
| 97 | Skoler uten skolebidrag er talt med som «uten tall» | DK (`bidragFordeling`) | belagt |
| 119 | Når Udir ikke publiserer skolebidrag for en offentlig skole | B6 (ordrett), OMSTAT-B («… færre enn 20 elevobservasjoner», «… bare har resultater for én av de to sammenslåtte årgangene … eller der over halvparten av elevene mangler tidligere resultater») | belagt |
| 135 | Udir publiserer ikke skolebidrag for den enkelte private skole (sist for 2018+2019) | B6 (ordrett). Tallene: ingen privat skole har tall etter 2018+2019 | belagt |
| 135 | Tallene under henger også sammen med hvem som går på skolen | B7 («ikke justert for hvem som går på skolen»), OMSTAT (skolebidraget finnes fordi resultater henger sammen med elevenes forutsetninger) | belagt |
| 137 | Udirs samlede tall for private skoler er ikke denne skolens tall | B6, OMSTAT («For fylkene vises bidraget for alle eierformer, men med mulighet for å velge utvalg offentlig eller privat») | belagt |
| 152 | Udir har ikke publisert skolebidrag for videregående skoler siden 2019–20 | B6 (ordrett), N25 («Denne statistikken blir ikke lenger oppdatert», med lenke til analysen for 2019–20) | belagt |
| 157 | Den samlede vurderingen bygger på skolebidraget alene | B6 | belagt |
| 159 | Usikkerheten gjelder mot landsgjennomsnittet, ikke skole mot skole eller over tid | B6, OMSTAT (ordrett: «… ikke opp mot andre skoler eller på tvers av år») | belagt |
| 160 | «Skolebidraget henger også sammen med elevgrunnlag og landsdel.» | Står i B6 som fast forbehold. Ikke funnet i OMSTAT, og ikke i noen annen fil i grunnlaget. Samme setning står på kommune- og fylkessiden og i sammenligningen | **forslag**: finn kilden og før den opp her, eller bytt til Udirs egen setning: «Utdanningsdirektoratet skriver at beregningene ikke har tatt høyde for alle forhold som skolen ikke rår over.» B6 må da endres av eieren |
| 161 | Skolebidraget dekker lesing, regning, engelsk og skriftlig eksamen | B6, OMSTAT-B | belagt |
| `kjerne.js` 698–710 | Grunnlagsteksten: periode, faktiske og forventede poeng, usikkerhet, antall elever, kull og hva familiebakgrunn er | B6 (ordrett mønster), OMSTAT-U («registerdata om elevenes familiebakgrunn (foreldres utdanning, husholdningsinntekt og innvandringsbakgrunn)») | belagt |
| 298 | «Året og antallet bak tallet står ved tallet …» | Som forsiden linje 89 | **forslag**: «Året står ved tallet, og antallet bak tallet står der når kilden oppgir det. Ulike tall har ulikt siste år.» |
| 298 | Tallene legges aldri sammen | B5 | belagt |
| 319 | Eierform er ikke med i regelen. Tallet for gruppen er den midterste skolen, regnet ut av oss | B4, B5 | belagt |
| 329 | Avstanden er målt i luftlinje | DK (`naer`) | belagt |
| 349 | «Året og antallet elever eller svar bak tallet står ved tallet.» | Som linje 298 | **forslag**: som linje 298 |
| 350 | Ordene mot landet: når de vises, og hva de gjelder | B5, DK | belagt |
| 351 | «Streken viser hvor åtte av ti skoler ligger …» | DK: bare skoler med tall er med, og bare skoler med minst 20 bak tallet der antallet finnes. Streken gjelder altså ikke åtte av ti av alle skolene | **forslag**: «Streken viser hvor åtte av ti skoler med tall ligger, med den midterste skolen som en loddrett strek. Skoler med færre enn 20 elever eller svar bak tallet er ikke med. Den har vi regnet ut selv av tallene til skolene.» |
| 352 | Tall for kommunen, fylket og landet er kildens egne | B5 | belagt |
| 353 | «Skjermet» betyr at Udir ikke viser tallet av hensyn til personvern. Antallet bak vises aldri | B5, N10 | belagt |
| 354 | Ingen rangering og ingen plassnummer | B5 | belagt |

## 6. Forbehold i katalogene som er skrevet som antakelser

Forbeholdene lages når kildene leses inn (`bygg/les_*.py`), legges i `mellomlager/katalog/`, og kommer derfra til META og sidene. De er ikke rettet her. Der en antakelse nå er bekreftet, står forslaget til ny tekst.

| | Forbeholdet (forkortet) | Gjelder | Holdt mot | Dom og forslag |
|---|---|---|---|---|
| a | «Antall svar er en tilnærmet nevner. Kilden oppgir ikke hvor mange som svarte på spørsmålene om mobbing …» | `eu.mobbing` | K-eu, MÅL | **belagt** som beskrivelse av vår egen metode. Kan stå |
| b | «Perioden er to år slått sammen. Filen sier ikke hvilke to år det er. […] Tolkningen er sluttet fra elevtallene. Den er ikke bekreftet mot Udirs beskrivelse av indikatoren.» | skolebidrag (META `bidrag.forbehold`) | OMSTAT-U og OMSTAT-B | Tolkningen er nå **bekreftet**. **Forslag:** «Perioden er to årskull slått sammen. 2024+2025 gjelder kullene som gikk i 4., 7. eller 10. trinn skoleårene 2023-24 og 2024-25.» |
| c | «Kilden skriver aldri 0 i denne kolonnen. Tom verdi […] betyr etter alt å dømme 0 […] Udir har ikke bekreftet det, men summen av skolene og «(SENTRALT)» er lik landstallet alle år når tom regnes som 0.» | `laerere.uten_godkjent` | K-gs, MÅL | **belagt** av kontrollen forbeholdet selv beskriver. Ikke bekreftet av Udir. **Forslag** til klarere tekst: «Kilden skriver aldri 0. Står feltet tomt for en skole som har lærere, viser vi 0. Da stemmer summen av skolene med landstallet.» |
| d | «Grensene 1 og 40 er valgt i lesingen av dataene, ikke av Udir. […] noen forkastede tall like over 40 kan være riktige.» | `laerertetthet.g1`, `laerertetthet.g2` | B5 | **belagt**. Det er vårt valg, og teksten sier det. Kan stå |
| e | «Kilden har to fraværsmål […] Vi leser vitnemålsfravær som fraværet som føres på vitnemålet, og totalt fravær som alt registrert fravær. Lesingen er ikke kontrollert mot Utdanningsdirektoratets definisjon.» | alle `vfravaer.*` | N16 | Lesingen er nå **bekreftet**. **Forslag:** «Vitnemålsfravær er fraværet som skal føres på vitnemålet eller kompetansebeviset. Totalt fravær er alt fravær fra undervisningen, også fravær som ikke føres på vitnemålet. Elever som slutter i løpet av året, er ikke med.» |
| f | «Landets median for vitnemålsfravær er 0,0 dager dette året […] Unntak fra fraværsreglene under koronapandemien er trolig forklaringen.» | `vfravaer.vitnemaal.*`, 2020-21 og 2021-22 | N16 | **Bekreftet**. **Forslag:** bytt siste del til «Utdanningsdirektoratet skriver at det var unntaksregler for fravær fra mars 2020 til og med skoleåret 2021–22, og at disse skoleårene ikke kan sammenlignes med de andre.» |
| g | «Ingen eksamenstall i kilden dette året. Kilden sier ikke hvorfor. Eksamen ble i hovedsak avlyst våren 2021 og våren 2022 under koronapandemien, og det er trolig forklaringen.» (også variantene «Bare skjermede eksamenstall …» og «Bare 6 / 12 / 20 elever i landet …») | `vkar.*` eksamen, 2020-21 og 2021-22 | N22 | Delvis belagt. N22 sier at skriftlig eksamen ble avlyst under pandemien, men ikke hvilke år, og ikke noe om muntlig eksamen. **Forslag:** «Ingen eksamenstall i kilden dette året. Utdanningsdirektoratet skriver at skriftlig eksamen ble avlyst under koronapandemien.» For muntlig eksamen: «Ingen eksamenstall i kilden dette året. Kilden sier ikke hvorfor.» |
| h | «Ingen tall dette året. Fagkoden NOR1267 har ikke standpunkttall for landet dette året. Eldre år ligger trolig på fagkoder fra forrige læreplan. De er ikke hentet, og hvilke år de dekker, er ikke testet.» (også HIS1010 og MAT1023) | `vkar.nor1267.*`, `vkar.his1010.*`, `vkar.mat1023.*`, `vkar.mat1024.*` | N21 | Delvis belagt. N21: «Skoleåret 2020–21 var det første året med nye fag etter nytt læreplanverk LK20/LK20S. 2022–23 var første skoleår hvor alle trinn fulgte den nye læreplanen.» At eldre tall ligger på andre fagkoder, er ikke kontrollert. **Forslag:** «Kilden har ikke tall på denne fagkoden dette året. Utdanningsdirektoratet skriver at 2022–23 var første skoleår der alle trinn fulgte den nye læreplanen. Tall på eldre fagkoder er ikke hentet.» |
| i | «Kilden sier ikke hvilket trinn og utdanningsprogram fagkoden MAT1019 hører til. Vg1 studieforberedende er satt etter læreplanen og er ikke kontrollert mot Utdanningsdirektoratets dokumentasjon.» (også MAT1020–MAT1024) | matematikkfagene i `vkar.*` | Ingen kilde lest | **Ikke belagt** her. Antakelsen står, og er tydelig merket. Bør kontrolleres mot læreplanene på udir.no før trinnet vises som fakta. **Forslag** til klarere tekst: «Kilden sier ikke hvilket trinn faget hører til. Vi har plassert det på Vg1 studieforberedende etter læreplanen.» |
| j | «Perioden er kalenderåret overgangen måles. Slik leser vi kilden: 2025 gjelder elevene som gikk på trinnet skoleåret 2024-25, og hvor de var høsten 2025.» | alle `vovergang.*` | N20 | Lesingen er nå **bekreftet**: «Av elevene som gikk på vg1 per 1. oktober 2024, gikk 88 prosent på vg2 per 1. oktober 2025.» **Forslag:** «Året er året overgangen måles. 2025 gjelder elevene som gikk på trinnet 1. oktober 2024, og hvor de var 1. oktober 2025.» |
| k | «Kilden forklarer ikke utfallene nærmere i filene.» | alle `vovergang.*` | N20 | Sant om filene, men Udir forklarer utfallene på N20. **Forslag:** stryk setningen. Forklaringene i oppsettet sier nå hva utfallene betyr. For «omvalg» og «ukjent» finnes fortsatt ingen forklaring |
| l | «Tallet henger ikke sammen med årene etter […] Årsaken er ikke funnet i kilden.» | `vkar.nor1267.eksamen_skriftlig`, 2022-23 | N21, N22 | **belagt** som det står: årsaken er fortsatt ikke funnet. N21 sier at de fleste fag er trekkfag, men forklarer ikke dette året. Kan stå |
| m | «2021-22 finnes ikke i kilden. Skriftlig eksamen ble avlyst våren 2022.» | `kar.*.eksamen` | N13 | **belagt** |

## 7. Andre funn i tekstene som kommer fra bygget

### 7.1 Forbehold som sier noe om hvor grensene for skjerming går

B5 sier: «Vi forklarer ikke hvor grensene for skjerming går, og skriver aldri noe som lar leseren regne seg fram til et skjermet tall.» 22 ulike forbehold i META bryter med første del av dette. De vises ordrett ved tallene på skolesidene og i listen på «Om tallene». Eksempler:

- Alle 18 karaktertall i videregående: «Kilden skjermer snitt og antall elever når få elever har karakter. Laveste antall elever bak et vist snitt for en skole i uttrekket er 6.»
- Overgangene: «Regelen for skjerming står ikke i filene: 329 av 1 159 skjermede skoletall har over 10 elever i hovedgruppen, mens 360 av 3 660 viste har 1–4.»
- Sluttet og fravær i videregående: «… av 622 skjermede skoletall […] er 400 fra skoler med over 100 elever per 1. oktober samme år.»

Ingen av dem gjør det mulig å regne seg fram til et skjermet tall. Men de sier noe om hvor grensene går, og «Om tallene» lover at vi ikke gjør det. **Forslag:** Bygget tar ut tallfestede opplysninger om skjerming fra forbeholdene som publiseres, og lar det stå: «Kilden skjermer tallet for noen skoler av hensyn til personvern.» Opplysningene kan bli stående i kontrollrapportene, som ikke publiseres.

Utdanningsdirektoratet oppgir selv grensene for Elevundersøkelsen på N11. De er ikke gjengitt noe sted hos oss.

### 7.2 Forbehold skrevet for den som bygger, ikke for foreldre

Av 567 forbehold i META har om lag hundre ord fra innsiden av bygget: kolonnenavn, «st «tom»», «nst», «avvist/», «lav og hoy», «Leseren har regnet …», «(v)», «OppdatertDatoTid i Udirs Eksport-API». De vises ordrett på skolesidene og på «Om tallene». **Forslag:** Bygget skiller mellom forbehold til leseren og merknader til den som bygger, og publiserer bare de første.

### 7.3 Forbeholdene for skolebidrag

META `bidrag.forbehold` har åtte forbehold i samme stil. Nummer tre er antakelsen i punkt 6 rad b. Ingen av sidene viser dem i dag. «Om tallene» viser dem ikke, og forklarer skolebidraget med Udirs egne ord i stedet.

### 7.4 Kommentarfunksjonen

Rettet 26.12.2026: Panelet heter nå «Kommentarer og feilmeldinger», og oppsettet har versjonen «prove-1». «Om tallene» viser til knappen «Kommentarer» øverst på siden.

## 8. Det som ikke lot seg belegge

| Påstand | Hva som er gjort |
|---|---|
| Det ordrette Udir-sitatet om snitt på tvers av indikatorene i Elevundersøkelsen | Står som forbehold fra bygget. Forslag i punkt 2.1 |
| Hva gruppestørrelse 1 er, og hva som skiller den fra gruppestørrelse 2 | Påstanden er strøket. Teksten sier at kilden ikke forklarer det |
| At «Støtte hjemmefra» sier mer om hjemmene enn om skolen | Strøket. Teksten sier hva spørsmålene handler om |
| At skolebidraget henger sammen med elevgrunnlag og landsdel | Strøket på «Om tallene». Står på skolesiden etter B6. Forslag i punkt 5.2 |
| Hvilke år eksamen i videregående ble avlyst | Forslag i punkt 6 rad g |
| At eldre karaktertall i videregående ligger på fagkoder fra forrige læreplan | Forslag i punkt 6 rad h |
| Hvilket trinn matematikkfagene i videregående hører til | Antakelsen står, merket. Punkt 6 rad i |
| Hva kilden legger i «omvalg» og «ukjent» i overgangene | Forklaringene sier bare at kilden fører elevene slik |
| At Udir sier rett ut at skalaen i Elevundersøkelsen går fra 1 til 5 | Belagt av tallene og katalogen, ikke av en setning fra Udir |

## 9. Tekster endret etter kontrollen av sidene (26.12.2026)

Tre kontrollører gikk gjennom de ferdige sidene. Tekstene under er nye eller omskrevne, og ble holdt mot kildene på nytt.

| Hvor | Ny tekst (forkortet) | Bygger på | Dom |
|---|---|---|---|
| Forsiden, skolesiden, «Om tallene» | «Skolens bidrag viser om elevene har fått bedre eller dårligere resultater enn ventet ut fra forutsetningene sine.» | OMSTAT, B6 | belagt |
| Alle sider med skolebidrag | «Den kan altså ikke brukes til å sammenligne to skoler, eller samme skole fra år til år.» | OMSTAT («ikke opp mot andre skoler eller på tvers av år») | belagt |
| Alle sider med skolebidrag | «For små skoler svinger tallet mye», med Udirs sitat om små skoler | OMSTAT (sitatet) | belagt |
| Skolesiden, skolebidrag | «Tallene er avrundet hver for seg. Derfor kan faktisk minus forventet avvike litt fra skolebidraget.» | Tallene: i 926 av 3 647 poster er de ikke like (kontrollørens opptelling) | belagt |
| Tall for sluttet og overgang | «Tallet henger også sammen med hvilke utdanningsprogram skolen har. Landstallet gjelder alle programmene samlet.» | Tallene: 53 av 91 rene studieforberedende skoler ligger over landet for overgang fra Vg1, og 1 av 10 rene yrkesfagskoler (kontrollørens opptelling) | belagt av tallene, ikke av en setning fra Udir |
| Overgangstallene | «Elevene fra 2024-25, status 1. oktober 2025» | N20 | belagt |
| Nasjonale prøver, 8. trinn | «Målt ved starten av 8. trinn» | Merket «inntak» i oppsettet | belagt |
| Skoler med bare yrkesfag | «Karakterer i fellesfagene vises bare for skoler med studieforberedende utdanningsprogram. Denne skolen har bare yrkesfag.» | B7, elevtallet per program | belagt |
| Celler som ikke vises | «Vi viser ikke mobbetall for skoler og kommuner før 2023-24, fordi Utdanningsdirektoratet skjermet dem på en annen måte», og regelen om tall som ville røpet noe skjermet | B5, `bygg/bygg_data.py` | belagt |
| Skjermede tall | «Et skjermet tall sier ikke noe om skolen.» | Forbeholdet for mobbing i META | belagt |
| Listene | «Tallene henger også sammen med hvem som går på skolen, og er ikke justert for det.» | B6 | belagt |
| Listene, Elevundersøkelsen | «Kilden oppgir tallet med én desimal. Vi regner ikke en forskjell på under 0,3 som en forskjell fra landet.» | B5 | belagt |
| «Om tallene», skolebidrag | Vilkåret om 20 elever er direktoratets eget og offentlige, og er ikke skjerming | OMSTAT-B | belagt |
| Skolesiden, kommune, fylke, sammenligning | «Skolebidraget henger også sammen med elevgrunnlag og landsdel.» | Bare B6 | **står fortsatt uten kilde.** Eieren må endre B6 før den kan strykes |

Forslag til nye forbehold (punkt 6 og 7) er ikke tatt inn. De må endres der bygget henter dem.

## 10. De ferdige tekstene i `oppsett/tekster.json` (26.12.2026)

Tekstene ved tallene er skrevet på nytt for foreldre, og en uavhengig kontroll har lest dem. Forslagene i punkt 6 og 7 er tatt inn der ikke annet står. Kildene under er lest av den som skrev eller kontrollerte teksten, og er ikke åpnet på nytt i byggearbeidet.

| Tekst | Bygger på | Dom |
|---|---|---|
| Eksamen i NAT1007, MAT1020, MAT1022 og MAT1024 er «muntlig-praktisk eksamen» | Utdanningsdirektoratets fagkoderegister, `data.udir.no/kl06/v201906/fagkoder/` | belagt |
| Matematikk 1P og 1T: «Faget er et fellesfag på studieforberedende.» | Fagkoderegisteret («Matematikk 1P/1T studieforberedende utdanningsprogram») | belagt. Erstatter antakelsen i punkt 6 rad i |
| Matematikk 2P: «Faget er et fellesfag i videregående. Vi regner det til studieforberedende, men det står ikke uttrykkelig hos Utdanningsdirektoratet.» | Fagkoderegisteret sier fellesfag, men ikke hvilket program | belagt, og resten er merket som vår antakelse |
| Svaralternativene i de fire enkeltspørsmålene («Helt uenig» til «Helt enig» og de andre) | Wendelborg og Utmo: «Elevundersøkelsen 2021», NTNU Samfunnsforskning 2022, tabell 7.1, 11.1 og 14.1 | belagt for 2021-22. For senere år bygger det på at kode, ordlyd og skala er de samme |
| «Spørsmålet er ett av tre bak tallet for læringskultur» og lignende | Kildens egen kobling, lik på hver rad i alle år | belagt |
| «Fra 2023-24 har nesten alle elevene som har standpunktkarakter i faget, også eksamenskarakter» (norsk hovedmål) | Tallene: 8 989 av 32 777 i 2022-23, og nesten alle i årene etter | belagt |
| «Alle eksamenstallene for faget er skjermet dette året» | Mellomlageret | belagt |
| Elever ute av videregående: «også utvekslingselever på skoler som fylkeskommunen ikke har avtale med» | Utdanningsdirektoratets side om overganger | belagt |
| Gjennomføring: hvem som er fulgt, hvor lenge, vanlig tid, støylegging og grensene for fylkene | Statistisk sentralbyrås statistikkside og «Om statistikken» for tabell 14867 | belagt |
| «Vi har regnet andelen ut» (fullførte videregående) | Regnet av SSBs antall. 17 av 18 landstall er like SSBs egen artikkel, og det siste er omtalt ved tallet | belagt |
| «Noen kommuner har byttet fylke rundt 2019 og 2020: …» | Kommuneregisteret og kommunehistorikken | belagt |
| Fylkets og landets tall i videregående omfatter også voksenopplæring, nettskoler, eksamenskontor og privatister | Enhetene i statistikkbankens uttrekk | belagt. Står på «Om tallene» og i `fellesForbehold` i `meta.json` |

Fortsatt ikke belagt: hva kilden legger i «omvalg». At nivået på usikkerheten i nasjonale prøver er 95 prosent, er ikke bekreftet hos Utdanningsdirektoratet og står derfor ikke i tekstene.

## 11. Nye tekster på kommunesiden, fylkessiden, listene, sammenligningen, forsiden og «Om tallene» (26.12.2026)

Ingen nye nettsider er åpnet for dette punktet. Påstandene er holdt mot beslutningene, datakontrakten, datafilene og kildene i punkt 1 og 10.
Tekster som hentes ferdige fra `meta.json` og fylkesfilene, er vurdert i `oppsett/tekster.json` og ikke ført opp her.

| Hvor | Ny tekst (forkortet) | Bygger på | Dom |
|---|---|---|---|
| Alle sider, forsiden, «Om tallene» | «Tallene er hentet fra offentlige kilder 25. og 26.12.2026» | META `kilder[].hentet`, B2 | belagt |
| Lister, kommune, fylke | «Eies av Akademiet, som også eier norskeskoler.no» på raden | B1, `oppsett/eier.json`, feltene `egne` og `egen` | belagt |
| Lister | Akademiets skoler «står der etter de samme reglene som alle andre» | B1, `side-lister.js`: samme utvalg, grense og sortering for alle | belagt |
| Lister | «Skolens bidrag, mestringsnivå, fag, programområder og SFO har ingen lister» | B6, B7, DK punkt 8 | belagt |
| Fylke, «Om tallene» | «Tallene for hvor mange som fullførte videregående, er fra Statistisk sentralbyrå … Kilden har ikke tall for den enkelte skolen.» | B7, forbeholdet i META `gjennomforing` («i denne tabellen») | belagt for tabell 14867 |
| Fylke, sammenligning, «Om tallene» | «Strek (–) … betyr at kilden ikke har tall for slike elever ved skolen. Det gjelder blant annet skoler uten yrkesfag.» | Datafilene: tallet er tomt, B7 | belagt. Vi sier ikke at skolen mangler yrkesfag |
| Kommune, fylke, sammenligning | «Vises ikke» betyr at kilden har et tall som vi har valgt å ikke vise | DK punkt 1 | belagt |
| Fylke | «Ved de nasjonale prøvene står også hvor stor del av elevene som er på hvert mestringsnivå» | Fylkesfilene, B7 | belagt |
| Forsiden | «Tallene for kommuner, fylker og landet er fra Utdanningsdirektoratet og Statistisk sentralbyrå. Vi regner dem aldri ut som snitt av skolene.» | B2, B5 | belagt. Andelen som fullførte, er regnet av SSBs antall, og det står ved tallet |
| «Om tallene», kilder | Hva de to uttrekkene fra statistikkbanken inneholder, og hvilke fire enkeltspørsmål som vises | B2 | belagt |
| «Om tallene», kilder | Tallene fra Statistisk sentralbyrå har lisensen CC BY 4.0, og kilden er tabell 14867 | B2, VILKÅR, META | belagt |
| «Om tallene», nivåord | «Kilden oppgir tallene med bare én desimal, så en forskjell på 0,2 kan i virkeligheten være litt over 0,1.» | B5 | belagt |
| «Om tallene», nivåord | Hvordan mobbetallene prøves, og at antallet som svarte på undersøkelsen brukes | B5, DK, `nBetyr` for mobbing i META | belagt |
| «Om tallene», grupper | Under 10 elever på trinnene og under 10 prosent av elevene: skolen regnes ikke med i gruppen. «Begge» krever minst 10 prosent på hver del | B4 | belagt |
| «Om tallene», åpenbart gale tall | Grensene for timer og pris i SFO, og at regelen om pris bare brukes for offentlige skoler | B7, `bygg/les_sb_tillegg.py` | belagt. Det siste følger av koden og av ordlyden «de andre offentlige skolene» i B7 |
| «Om tallene», SFO | Den midterste verdien er vår beregning, og vises ikke for prisen på 1.–3. trinn | B7, DK punkt 7 | belagt |
| «Om tallene», få personer | Hvilke andeler regelen om færre enn 5 personer gjelder | B5 | belagt |
| «Om tallene», mobbetall | Oslo følger regelen for kommuner, fordi fylket bare har én kommune | B5 | belagt |
| «Om tallene», gjennomføring | Hvem som er fulgt, årskullene, fylkene, og at tallene er endret litt av hensyn til personvern | B7, META `gjennomforing`, punkt 10 | belagt |
| «Om tallene», gjennomføring | «For hele landet er tallene like dem Statistisk sentralbyrå selv har skrevet om, med ett unntak … 82,0 prosent, og vi får 82,1» | Punkt 10 (17 av 18 landstall), META | belagt |
| «Om tallene», skjerming | Er noe av fordelingen på mestringsnivå skjermet, vises ingenting av den. Er begge deler skjermet, står «Skjermet» ved begge | B7, DK | belagt |
| «Om tallene», det som ikke finnes | Fagene vises uten antall. «Kilden skjermer ikke små tall her, og det kan være svært få elever bak dem.» | B7 | belagt |
| «Om tallene», det som ikke finnes | «Tallene vi har hentet fra statistikkbanken, gjelder skolen, fylket og landet» i videregående. Heller ikke Elevundersøkelsen for videregående vises for kommunen | Datafilene: ingen av de 357 kommunefilene har tall for videregående | belagt for tallene vi har hentet |
| «Om tallene», skoler med side | Grunnskoler drevet av fylkeskommunen, skoler uten godkjenning, alternative opplæringssteder, kravet om tall for 2026-27, og navn som er rettet | B3 | belagt |
| «Om tallene», brudd | Sluttet fra 2018-19, norsk eksamen 2022-23 og medier og kommunikasjon fra 2016 | Forbeholdene for enkeltår i META | belagt |
| Kommentarpanelet | «Ikke skriv om enkeltelever eller andre personer.» | En oppfordring, ikke en påstand | ikke aktuelt |

## 12. Tekster endret i sluttrunden (26.12.2026)

Ingen nye kilder er lest. Tekstene under er enten egne regler, omskrivinger av påstander som er belagt lenger opp, eller råd om å spørre skolen.

| Sted | Ny tekst | Grunnlag | Dom |
|---|---|---|---|
| Skolens bidrag, grunnlaget | Samme opplysninger som før, i ny rekkefølge. «Hele området ligger over landsgjennomsnittet, som er 0. Derfor står det «Over forventet».» | B6, og grensene i datafilene. Setningen følger av status i filen | belagt |
| Skolens bidrag, forbeholdet | «Det kan ikke brukes til å si at den ene skolen er bedre enn den andre, eller at en skole er blitt bedre eller dårligere.» | Omskriving av Utdanningsdirektoratets setning om at intervallene gjelder mot landsgjennomsnittet, «ikke opp mot andre skoler eller på tvers av år» | belagt |
| Skolens bidrag, grunnlaget | «Tallene er rundet av, så regnestykket kan avvike med 0,1.» | Tre tall med én desimal: summen av avrundingene er høyst 0,15, så forskjellen i det som vises, er høyst 0,1 | belagt |
| Kort oversikt, Trivsel og læringsmiljø | «Tallene er ikke justert for hvem som går på skolen.» | B7 | belagt |
| Lister | «Små skoler havner oftere øverst og nederst, fordi få elever gir større utslag.» | Følger av at usikkerheten i et snitt øker når antallet er lite | belagt |
| Mobbing, streken | «Skoler med skjermet tall er ikke med, så streken viser ikke alle skolene.» | DK, «Fordeling» | belagt |
| SFO | «Skolen har oppgitt like mange timer for heltid og deltid. Spør skolen hva som gjelder.» og «Prisen for 1.–3. trinn er svært lav. Skolen kan ha regnet den på en annen måte enn andre skoler. Spør skolen hva du må betale.» | Tallene i datafilene. Vi sier ikke hvorfor. Retten til gratis timer i SFO er **ikke** kontrollert mot kilde, og er derfor ikke nevnt | belagt |
| Fag | «Vi viser ikke fagene når svært få elever går på trinnene.» | B7 | egen regel |
| Programområder | «Vi viser ikke hvor mange elever det er på hvert område. Elevtallet på hvert utdanningsprogram står under «Elever og lærere».» | B7 | egen regel |
| Forbehold for kommuner og fylker | «Tall for kommuner og fylker vises ikke når de kunne røpet et skjermet tall for en skole.» | B5 | egen regel |
| Fritatt og ikke deltatt | «Andelen vises ikke når den kunne røpet en skjermet andel for samme trinn. Den vises heller ikke når den gjelder færre enn 5 elever på trinnet.» | B5. Femgrensen er vår egen regel for andeler, ikke grensen for skjerming, og står i en egen setning | egen regel |
| Studieforberedende og yrkesfag | «Kan ikke andelen for den ene av studieforberedende og yrkesfag vises, vises heller ikke den andre. Ellers kunne den regnes ut.» | B5 | egen regel |
| Matematikk 2P | Setningen om at faget regnes til studieforberedende, er strøket på siden. Antakelsen er vår: fagkoderegisteret sier fellesfag, men ikke hvilket program | Punkt 10 | strøket |
| Lærertetthet, gruppestørrelse 1 | «Kilden har to slike tall, og vi har ikke funnet noen forklaring på forskjellen. Bruk helst tallet for ordinær undervisning.» | Punkt 2.3 | belagt |
| Lærere, 0 | «Når kilden ikke oppgir noen slike lærere ved en skole som har lærere, viser vi 0.» | Punkt 6 c | belagt |
| Gjennomføring, 2018 | Forskjellen mellom 82,0 og 82,1 prosent står nå bare på «Om tallene» | Punkt 10 | flyttet |

## 13. Skoler etter utdanningsprogram (26.12.2026)

Ingen nye kilder er lest. Skoleåret kommer fra datafilen.

| Sted | Ny tekst | Grunnlag | Dom |
|---|---|---|---|
| Fylke, `#program` | «… hvilke videregående skoler … som hadde elever på det i skoleåret 2025-26. Listen viser ikke hva skolene tilbyr neste skoleår. Spør skolen om det.» | Feltet `utdanningsprogram` i fylkesfilen. Tallene er elever 1. oktober | belagt, og et råd |
| Fylke, `#program` | «For programmer som ikke står i valget, viser kilden ingen elever ved skolene her.» og «Kilden har ingen opplysninger om utdanningsprogram for …» | Samme felt (`skoler` og `uten`) | belagt |
| Skolesiden og fylke | «Noen svært små programområder er ikke med i oversikten …» | Vurdert fra før. Fem skoler har elever på et program uten at området står i listen | belagt |
| Programområder | «Programområdene skolen hadde elever på i skoleåret som står ved listen.» og «Listen viser hvor det gikk elever i det skoleåret. …» | Tallene er fra 2025-26. Den gamle teksten sa «nå» | rettet |
| Søket | «Søket finner ikke fag eller utdanningsprogram. … Søk etter fylket, og velg utdanningsprogram på fylkessiden.» | Beskriver nettstedet | belagt |

## 14. Opptellingen av Elevundersøkelsen (26.12.2026)

| Sted | Ny tekst | Grunnlag | Dom |
|---|---|---|---|
| Kort oversikt, «Om tallene» | «Vi regner ikke ut et snitt, for det fraråder Utdanningsdirektoratet.» | «Om statistikken» for Elevundersøkelsen, sitert ordrett i B7 | belagt |
| Kort oversikt | «… temaer over landet», «omtrent som landet», «under landet» | Teller feltet `nv` i skolefilen, etter reglene i B5 | belagt |
| «Om tallene» | «Temaene henger sammen. …» | Følger av at de samme elevene svarer på alle temaene | egen vurdering |
