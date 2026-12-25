# Beslutninger for den ekte versjonen

Dette dokumentet styrer byggingen. Står noe her i strid med eldre planer eller med utkastets tekster, gjelder dette.
Punkter merket **(eier)** er bestemt av eieren. Resten er valg gjort i byggearbeidet, og kan endres av eieren.

## 1. Hva nettstedet er

- **(eier)** Nøytralt nettsted om norske grunnskoler og videregående skoler. Ingen annonser, ingen sporing, ingen salg av data.
- **(eier)** Det skal stå i klartekst hvem som står bak. Tekst i bunnen av alle sider: «norskeskoler.no eies av Akademiet, som selv driver private skoler. Akademiets skoler vises med de samme tallene og de samme reglene som alle andre.» På sidene til Akademiets egne skoler står i tillegg: «Denne skolen eies av Akademiet, som også eier norskeskoler.no.» Hvilke skoler det gjelder, står i `oppsett/eier.json`.
- **(eier)** Man skal kunne se hvordan en skole ligger an i kommunen, i fylket, i landet og mot skoler av samme type.
- Første utgave er en prøveversjon. Alle sider har `<meta name="robots" content="noindex, nofollow">` og et synlig merke: «Prøveversjon. Tallene er hentet fra offentlige kilder 25.12.2026 og kan inneholde feil.»
- Alt innhold er ekte. Oppdiktede skoler, tall og sitater fra høringsutkastet fjernes helt. Det som ikke finnes åpent, står tomt med forklaring. Ekte og oppdiktede tall blandes aldri.
- Rent statisk nettsted. Ingen kall til andre verter fra den besøkendes nettleser (ingen kartfliser, ingen eksterne skrifter eller skript). Adresse vises som tekst, med lenke til et eksternt kart.
- Kommentarfunksjonen fra høringsutkastet (`kommentar.js` og `kommentar-oppsett.js`) beholdes uendret i prøveversjonen.

## 2. Kilder

- Skoleregister: Nasjonalt skoleregister (NSR) er eneste kilde for hvilke skoler som finnes, navn, sted og eier.
- Elevundersøkelsen: Udirs dokumenterte eksport-API.
- Øvrige tall: ett uttrekk fra Udirs statistikkbank 25.12.2026, etter ja fra eieren. Fast, automatisk henting er ikke avtalt.
- Hver side sier hvor tallene kommer fra. Udirs navn og logo brukes ikke til å anbefale nettstedet.
- Rådata sjekkes ikke inn i dette repoet. De bygde filene under `nettside/data/` sjekkes inn.

## 3. Hvem får side

En skole får side når alt dette gjelder:

1. Den er aktiv i NSR med kategorien grunnskole eller videregående skole, og ligger i Norge (Svalbard regnes med).
2. Den er ikke merket som voksenopplæring, nettskole, eksamenskontor, fengselsundervisning, sykehusskole, ren spesialskole eller norsk skole i utlandet.
3. Den har elever i siste elevtall fra statistikkbanken (grunnskole 2026-27, videregående 2025-26), eller minst ett publisert tall i ett av de to siste årene.

Unntak styres av `oppsett/utelat.json` og `oppsett/ta_med.json`, hver med begrunnelse per organisasjonsnummer. Bygget skriver en liste over alle aktive enheter som ikke fikk side, med grunn.
Tall hører til organisasjonsnummeret kilden bruker. De flyttes ikke mellom avdeling og hovedenhet.

Presiseringer etter kontrollen av registeret:

- Flaggene i registeret er en nedre grense. Det som avgjør, er om skolen har elever og tall i statistikken.
- Nedlagte skoler, rene spesialskoler og norske skoler i utlandet får ikke side. Tallene deres vises ikke og er ikke med i fordelinger for skoler. De ligger fortsatt inne i kildens egne kommune-, fylkes- og landstall. Bygget teller og lister dem i byggrapporten.
- Skolens størrelse og trinn tas fra elevtallet i statistikkbanken, aldri fra registerets felt for elevtall og trinn (de gjelder bare grunnskoleelever og stemmer ikke for videregående).
- Skolen plasseres i kommunen og fylket registeret har i dag.
- Kommunen står alltid ved siden av skolenavnet. Fylket står ved kommunenavnet der to kommuner heter det samme (Herøy, Våler).
- Nettadressen merkes «ifølge Nasjonalt skoleregister».

## 4. Sammenligningsgrupper og «skoler av samme type»

- Gruppe `b`: skolen har elever på barnetrinnet (1.–7. trinn). Gruppe `u`: skolen har elever på 8.–10. trinn. Gruppe `vgs`: videregående. En 1–10-skole er med i både `b` og `u`. Hvilke trinn skolen har, tas fra elevtallet per trinn siste år, ikke fra NSR.
- «Skoler av samme type og størrelse» er skoler i samme gruppe, i samme størrelsesbånd (grunnskole: under 100, 100–299, 300 eller flere elever; videregående: under 170, 170–677, over 677) og med samme kommunetype (grunnskole: kommuner i samme KOSTRA-gruppe, som er Statistisk sentralbyrås gruppering av sammenlignbare kommuner) eller programprofil (videregående: bare studieforberedende, bare yrkesfag eller begge, utledet av elevtall per program). Blir gruppen mindre enn 10 skoler, slippes først kommunetype eller programprofil, deretter utvides størrelsesbåndet. Siden sier hvilken regel som ble brukt.
- Eierform er ikke et kriterium. Den vises.
- Overskriften er «Skoler av samme type og størrelse», aldri «lignende elevgrunnlag».

## 5. Tallene og hvordan de vises

Samme regler på alle sider:

- **Siste publiserte år er hovedtallet**, og året står ved tallet. Ulike tall har ulikt siste år. Tidsserien vises ved siden av. Vi regner ikke egne snitt over flere år.
- Kommune-, fylkes- og landstall er kildens egne tall. De regnes aldri ut som snitt av skolene. Tallet for «skoler av samme type og størrelse» er medianen i gruppen og merkes som vår beregning.
- En celle er alltid én av disse: tall, «Skjermet av Utdanningsdirektoratet av hensyn til personvern», «Ikke publisert», «Skolen har ikke trinnet» eller «Publiseres ikke for denne skoletypen». Skjermede tall regnes aldri tilbake, og antallet bak dem vises aldri.
- Antall elever eller svar bak tallet vises sammen med tallet. Når tallet er skjermet, vises og brukes antallet aldri, heller ikke når kilden viser det åpent for et annet tall.
- Vi forklarer ikke hvor grensene for skjerming går, og skriver aldri noe som lar leseren regne seg fram til et skjermet tall.
- Mobbetall for skoler og kommuner vises fra 2023-24. Eldre tall vises ikke, heller ikke som «skjermet», fordi kilden skjermet dem på en annen måte. Landstallet vises for alle år.
- Der kilden aldri skriver 0 (antall lærere, elever på et trinn), og resten av raden viser at tallet er 0, vises 0.
- **Ingen plassnummer** («nr. 8 av 29») og ingen samlet rangering. Lister kan sorteres på ett tall om gangen.
- **Nivå mot landet** vises bare der usikkerheten er kjent: «Over», «Omtrent som» eller «Under» landet. Regelen:
  - Elevundersøkelsen (skala 1–5): standardfeil = standardavvik / kvadratrot av antall svar. «Over» eller «under» når forskjellen fra landstallet for samme trinn og år er større enn 1,96 standardfeil **og** minst 0,2. Grensen er 0,2 fordi kilden bare oppgir én desimal.
  - Nasjonale prøver: kildens egen usikkerhet. «Over» eller «under» når landstallet ligger utenfor skolens intervall.
  - Andeler (mobbing, sluttet, overgang): standardfeilen regnes av **landets** andel og skolens antall: kvadratroten av p × (1 − p) / n. Da får ikke en skole med null sluttet et nivåord bare fordi den har få elever. «Over» eller «under» når forskjellen er større enn 1,96 standardfeil **og** minst 2 prosentpoeng.
  - Minste antall: nivåord, plass på fordelingsstreken og plass i sorterte lister krever minst 20 elever eller svar bak tallet. Tallet vises likevel på skolesiden, med antallet ved siden av og teksten «få elever, tallet svinger mye fra år til år».
  - Tall uten kjent usikkerhet (grunnskolepoeng, karakterer, fravær, lærertetthet): ikke noe nivåord, bare tallene og fordelingen.
  - For tall der lavt er bra (mobbing, sluttet, fravær) sier teksten «lavere enn landet», ikke «under».
- **Fordelingen** vises som en strek fra 10. til 90. prosentil blant skolene i gruppen, med medianen og skolens merke.
- Udirs forbehold gjengis der de gjelder. Elevundersøkelsens indikatorer slås aldri sammen til et snitt. Standpunktkarakterer vises, men merkes «settes av skolen selv».
- Kjente brudd merkes ved tallet: mobbetall før 2023-24 (annen skjerming), nasjonale prøver 2022-23 (høyt frafall), fravær 2021-22, grunnskolepoeng 2021-22, norsk skriftlig eksamen i videregående 2022-23, totalt fravær i videregående før 2024-25.
- Åpenbart gale verdier i kilden vises ikke. For lærertetthet har vi satt grensen selv: verdier under 1 og over 40 elever per lærer vises som «tallet i kilden er åpenbart feil».
- Avrunding skjer i bygget, med desimalregning og «halv opp». Nettleseren runder aldri.

## 6. Samlet vurdering: skolens bidrag

**(eier, 25.12.2026)** Den samlede vurderingen bygger på Utdanningsdirektoratets skolebidrag alene, og grunnlaget for tallet skal stå rett under.

- Vises per trinngruppe (1.–4., 5.–7., 8.–10.), aldri som ett tall på tvers av trinn.
- Tre utfall, etter Udirs egen regel for siste periode: «Over forventet» når hele usikkerhetsintervallet ligger over null, «Under forventet» når hele intervallet ligger under null, ellers «Som forventet». Ingen egne vekter og ingen omregning. Under merket står Udirs egen formulering: «Skolens bidrag er over landsgjennomsnittet», «ikke forskjellig fra landsgjennomsnittet» eller «under landsgjennomsnittet».
- Perioden forklares med Udirs definisjon: «2024+2025» er kullene som gikk i 4. trinn (for 1.–4. trinn), 7. trinn (for 5.–7. trinn) eller 10. trinn (for 8.–10. trinn) skoleårene 2023-24 og 2024-25.
- Rett under merket står grunnlaget, med skolens egne tall: kilde (Utdanningsdirektoratets skolebidrag, beregnet av Statistisk sentralbyrå), periode, faktiske og forventede poeng, skolebidraget med usikkerhetsintervall, antall elever, og hva tallet er justert for. Eksempel (8.–10. trinn):
  «Grunnlag: Utdanningsdirektoratets skolebidrag for 2024+2025, beregnet av Statistisk sentralbyrå. Elevene fikk i snitt 44,7 karakterpoeng på skriftlig eksamen i 10. trinn. Elever i landet med samme resultater på nasjonale prøver i 8. trinn og samme familiebakgrunn fikk 43,3. Udir oppgir skolebidraget til 1,5 poeng, med usikkerhet fra 0,7 til 2,3. Tallet bygger på 467 elever i kullene som gikk ut våren 2024 og 2025.»
  For 1.–4. trinn er resultatet nasjonale prøver på 5. trinn, justert for familiebakgrunn. For 5.–7. trinn er resultatet nasjonale prøver på 8. trinn, justert for nasjonale prøver på 5. trinn og familiebakgrunn. Familiebakgrunn er foreldrenes utdanning, husholdningens inntekt og innvandringsbakgrunn.
- Sammenligning: fordelingen av de tre utfallene blant skolene i kommunen, fylket, landet og blant skoler av samme type og størrelse, for samme trinngruppe. Eksempel: «Ungdomstrinn i Stavanger: 2 over forventet (denne skolen er en av dem), 12 som forventet, 1 under.» Ingen plassnummer.
- Historikk vises som utfall per periode, uten piler.
- Skoler uten skolebidrag får ingen samlet vurdering, og samme tekst uansett eier:
  - Private grunnskoler: «Skolens bidrag: finnes ikke for denne skolen. Utdanningsdirektoratet publiserer ikke skolebidrag for den enkelte private skole (sist for 2018+2019). Vi kan derfor ikke si hva skolen selv tilfører. Tallene under viser resultater og elevenes opplevelse, og de henger også sammen med hvem som går på skolen.» Under teksten vises Udirs samlede tall for private skoler i landet og i fylket, merket som nettopp det.
  - Videregående: «Utdanningsdirektoratet har ikke publisert skolebidrag for videregående skoler siden 2019–20.»
  - Offentlige grunnskoler uten tall: «Udir publiserer ikke skolebidrag når færre enn 20 elever er med, når skolen bare har resultater for den ene av de to årgangene, når over halvparten av elevene mangler tidligere resultater, eller når skolen er en internasjonal skole. Det sier ingenting om skolen.»
- Faste forbehold på siden: usikkerheten gjelder mot landsgjennomsnittet, ikke skole mot skole eller over tid; skolebidraget henger også sammen med elevgrunnlag og landsdel; det dekker lesing, regning, engelsk og skriftlig eksamen, ikke alt en skole gjør.
- Skolebidraget får ingen sortert liste i første utgave.

## 7. Resten av skolesiden: vist hver for seg, aldri lagt sammen

Under den samlede vurderingen kommer «Tallene hver for seg»:

| Del | Grunnskole | Videregående |
|---|---|---|
| Trivsel og læringsmiljø | Elevundersøkelsen på 7. trinn (gruppe b) og 10. trinn (gruppe u): trivsel, støtte fra lærerne, mestring, motivasjon, mobbing. Øvrige områder og trinn kan åpnes. Svarprosent vises. | Elevundersøkelsen på Vg1, alle program. Studieforberedende, yrkesfag og øvrige trinn kan åpnes. |
| Faglige resultater | Nasjonale prøver 5. trinn (b). Nasjonale prøver 8. og 9. trinn, grunnskolepoeng og skriftlig eksamen (u). Nasjonale prøver på 8. trinn merkes «viser hva elevene kunne da de begynte». Standpunkt kan åpnes. | Karakterer i fellesfagene (eksamen og standpunkt), bare for skoler med studieforberedende. |
| Nærvær og gjennomføring | Fravær på 10. trinn. | Sluttet i løpet av skoleåret, fravær, overgang fra Vg1 og Vg2. |
| Om skolen | Elevtall per trinn, lærertetthet, andel undervisning gitt av lærere uten godkjent utdanning. | Elevtall per trinn og utdanningsprogram. |

Tallene for individuelt tilrettelagt opplæring vises ikke i første utgave.
Faglige resultater som ikke er justert for elevgrunnlaget, merkes «ikke justert for hvem som går på skolen».

## 8. Sidene

- **Forside:** søk etter skole og kommune, kort om hva siden er, innganger til lister og kommuner.
- **Skoleside:** som beskrevet over, pluss skoler i nærheten og skoler av samme type og størrelse.
- **Kommuneside og fylkeside:** kildens tall for området, og tabell over skolene med de viktigste tallene side om side.
- **Lister:** velg gruppe, tall, område og eierform. Sortert på siste år, med antall elever eller svar, og filter på minste antall. Skjermede skoler telles, men navngis ikke. Ingen plasskolonne.
- **Sammenlign:** inntil fire skoler side om side.
- **Om tallene:** kilder, lisenser, metode, forbehold, hva som mangler og hvorfor, hvem som står bak, hvordan feil meldes.
- Høringssidene «Om forslaget» og «Dataforslag» tas ut.

## 9. Kontroll før publisering

- Hver leser kontrolleres uavhengig mot råfilene. Fasit med landstall og navngitte skoler skal treffes.
- Bygget stopper hvis krøllalfa finnes i noe felt som skal ut, hvis et oppdiktet navn fra høringsutkastet finnes igjen, eller hvis en datafil ikke følger kontrakten.
- Hver påstand i tekstene skal kunne belegges. Påstander fra utkastet som ikke er belagt, strykes.
- Nettlesertest av alle sidetyper før noe publiseres.
