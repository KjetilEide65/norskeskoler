# Beslutninger for den ekte versjonen

Dette dokumentet styrer byggingen. Står noe her i strid med eldre planer eller med utkastets tekster, gjelder dette.
Punkter merket **(eier)** er bestemt av eieren. Resten er valg gjort i byggearbeidet, og kan endres av eieren.

## 1. Hva nettstedet er

- **(eier)** Nøytralt nettsted om norske grunnskoler og videregående skoler. Ingen annonser, ingen sporing, ingen salg av data.
- **(eier)** Det skal stå i klartekst hvem som står bak. Tekst i bunnen av alle sider: «norskeskoler.no eies av Akademiet, som selv driver private skoler. Akademiets skoler vises med de samme tallene og de samme reglene som alle andre.» På sidene til Akademiets egne skoler står i tillegg: «Denne skolen eies av Akademiet, som også eier norskeskoler.no.» Hvilke skoler det gjelder, står i `oppsett/eier.json`.
- **(eier)** Man skal kunne se hvordan en skole ligger an i kommunen, i fylket, i landet og mot skoler av samme type.
- Første utgave er en prøveversjon. Alle sider har `<meta name="robots" content="noindex, nofollow">` og et synlig merke: «Prøveversjon. Tallene er hentet fra offentlige kilder 25. og 26.12.2026 og kan inneholde feil.»
- Alt innhold er ekte. Oppdiktede skoler, tall og sitater fra høringsutkastet fjernes helt. Det som ikke finnes åpent, står tomt med forklaring. Ekte og oppdiktede tall blandes aldri.
- Rent statisk nettsted. Ingen kall til andre verter fra den besøkendes nettleser (ingen kartfliser, ingen eksterne skrifter eller skript). Adresse vises som tekst, med lenke til et eksternt kart.
- Kommentarfunksjonen beholdes i prøveversjonen og heter «Kommentarer og feilmeldinger». Navn og type er frivillig, og ingen type er valgt på forhånd. Knappen øverst heter «Meld feil eller kommenter», og «Kontakt oss» står i bunnen på alle sider. Leseren kan sende med en gang, eller lagre flere og sende dem samlet. **(eier, 26.12.2026)** Meldinger sendes med et eget skjema (`kontakt.html` og kommentarpanelet) til et mottak på norskeskoler.no, som sender dem til eieren på e-post. Ingen e-postadresse står på nettstedet. En melding er sendt først når mottaket har svart. Ellers får leseren beskjed og en annen vei. Kommentarene lagres under versjonen «prove-1», så gamle kommentarer til høringsutkastet blandes ikke inn. Endret 26.12.2026.

## 2. Kilder

- Skoleregister: Nasjonalt skoleregister (NSR) er eneste kilde for hvilke skoler som finnes, navn, sted og eier.
- Elevundersøkelsen: Udirs dokumenterte eksport-API.
- Øvrige tall: to uttrekk fra Udirs statistikkbank, 25.12.2026 og 26.12.2026, etter ja fra eieren. Det andre har tall delt på yrkesfag og studieforberedende, programområder, fag på ungdomstrinnet, SFO og mestringsnivå. Fast, automatisk henting er ikke avtalt.
- Fire enkeltspørsmål fra Elevundersøkelsen (arbeidsro i timene, om lærerne bryr seg, om lærerne gir god hjelp, og om skolen hører på elevenes forslag) kommer fra samme uttrekk som resten av undersøkelsen.
- Gjennomføring i videregående: Statistisk sentralbyrå, tabell 14867, lisens CC BY 4.0. Hentet 26.12.2026. Vises bare for fylker og landet, med kilde og lisens ved tallene.
- Hver side sier hvor tallene kommer fra. Udirs navn og logo brukes ikke til å anbefale nettstedet.
- Rådata sjekkes ikke inn i dette repoet. De bygde filene under `nettside/data/` sjekkes inn.

## 3. Hvem får side

En skole får side når alt dette gjelder:

1. Den er aktiv i NSR med kategorien grunnskole eller videregående skole, og ligger i Norge (Svalbard regnes med).
2. Den er ikke merket som voksenopplæring, nettskole, eksamenskontor, fengselsundervisning, sykehusskole, ren spesialskole, norsk skole i utlandet, grunnskole drevet av fylkeskommunen (opplæring i institusjon) eller skole der godkjenningen er lagt ned.
3. Den har elever i siste elevtall fra statistikkbanken (grunnskole 2026-27, videregående 2025-26), eller minst ett publisert tall i nyeste periode. Nyeste periode er det siste skoleåret kilden har tall for (2026-27). En skole uten elever som bare har eldre tall, er lagt ned eller slått sammen og får ikke side.

Unntak styres av `oppsett/utelat.json` og `oppsett/ta_med.json`, hver med begrunnelse per organisasjonsnummer. Bygget skriver en liste over alle aktive enheter som ikke fikk side, med grunn.
Alternative opplæringsarenaer og kompetansesentre med få elever er ikke vanlige skoler og får ikke side. Registeret merker dem ikke, så de vurderes enkeltvis og føres opp i `oppsett/utelat.json`.
Tall hører til organisasjonsnummeret kilden bruker. De flyttes ikke mellom avdeling og hovedenhet.

Presiseringer etter kontrollen av registeret:

- Flaggene i registeret er en nedre grense. Det som avgjør, er om skolen har elever og tall i statistikken.
- «Ren spesialskole» er en enhet registeret merker som spesialskole. Er det likevel en vanlig skole etter elevtall og tall i statistikken, tas den med gjennom `oppsett/ta_med.json`.
- «Grunnskole drevet av fylkeskommunen» er en enhet registeret fører som grunnskole med fylkeskommunen som eier (flagget `fylkeskommunal_grunnskole`). Fylkeskommunen har ansvaret for grunnskoleopplæring i institusjoner, og enhetene ser ut til å gi slik opplæring. Sommerschild skole (932343150) treffes av regelen, men har 72 elever i videregående. Den står uten side til eieren har tatt stilling.
- «Godkjenningen er lagt ned» er flagget `godkjenning_lagt_ned`: registeret oppgir at godkjenningen som privat skole ikke gjelder lenger.
- Nedlagte skoler, rene spesialskoler og norske skoler i utlandet får ikke side. Tallene deres vises ikke og er ikke med i fordelinger for skoler. De ligger fortsatt inne i kildens egne kommune-, fylkes- og landstall. Bygget teller og lister dem i byggrapporten.
- Skolens størrelse og trinn tas fra elevtallet i statistikkbanken, aldri fra registerets felt for elevtall og trinn (de gjelder bare grunnskoleelever og stemmer ikke for videregående).
- Skolen plasseres i kommunen og fylket registeret har i dag.
- Kommunen står alltid ved siden av skolenavnet. Fylket står ved kommunenavnet der to kommuner heter det samme (Herøy, Våler).
- Nettadressen merkes «ifølge Nasjonalt skoleregister».
- 67 skoler vises med et annet navn enn i registeret, fordi navnet der er avkortet, doblet eller feilskrevet («Holmen videregående skole skole» blir «Holmen videregående skole», og «Sti» blir «(stiftelse)»). Navnene står i `oppsett/tekster.json`. Registernavnet følger med i datafilene, så søket kan finne begge. Bygget stopper når registeret endrer et av navnene, og når to skoler i samme kommune ville fått likt navn.

## 4. Sammenligningsgrupper og «skoler av samme type»

- Gruppe `b`: skolen har elever på barnetrinnet (1.–7. trinn). Gruppe `u`: skolen har elever på 8.–10. trinn. Gruppe `vgs`: videregående. En 1–10-skole er med i både `b` og `u`. Hvilke trinn skolen har, tas fra elevtallet per trinn siste år, ikke fra NSR.
- En skole regnes ikke med i en gruppe når den har under 10 elever på gruppens trinn **og** de er under 10 prosent av skolens elever. En barneskole med 4 av 440 elever på ungdomstrinnet er ikke en ungdomsskole. En liten fådelt skole blir stående i begge gruppene. Elevtallet per trinn vises likevel. En skole med publisert skolebidrag i siste periode for trinngruppen beholder gruppen så lenge den har elever på trinnene (Vanvikan skole i Indre Fosen).
- «Skoler av samme type og størrelse» er skoler i samme gruppe, i samme størrelsesbånd (grunnskole: under 100, 100–299, 300 eller flere elever; videregående: under 170, 170–677, over 677) og med samme kommunetype (grunnskole: kommuner i samme KOSTRA-gruppe, som er Statistisk sentralbyrås gruppering av sammenlignbare kommuner) eller programprofil (videregående: studieforberedende, yrkesfag eller begge, utledet av elevtall per program; «begge» krever at den minste delen har minst 10 prosent av elevene). Blir gruppen mindre enn 10 skoler, slippes først kommunetype eller programprofil, deretter utvides størrelsesbåndet. Siden sier hvilken regel som ble brukt.
- Eierform er ikke et kriterium. Den vises. Siden sier at både offentlige og private skoler kan være med.
- Der en av eierens skoler foreslås på en annen skoles side (samme type og størrelse, i nærheten), står «Eies av Akademiet, som også eier norskeskoler.no» under navnet, som i listene.
- Overskriften er «Skoler av samme type og størrelse», aldri «lignende elevgrunnlag».

## 5. Tallene og hvordan de vises

Samme regler på alle sider:

- **Siste publiserte år er hovedtallet**, og året står ved tallet. Ulike tall har ulikt siste år. Tidsserien vises ved siden av. Vi regner ikke egne snitt over flere år.
- Kommune-, fylkes- og landstall er kildens egne tall. De regnes aldri ut som snitt av skolene. Tallet for «skoler av samme type og størrelse» er medianen i gruppen og merkes som vår beregning.
- En celle er alltid én av disse: tall, «Skjermet av Utdanningsdirektoratet av hensyn til personvern», «Ikke publisert», «Skolen har ikke trinnet», «Tallet i kilden er åpenbart feil», «Vises ikke» eller «Publiseres ikke for denne skoletypen». Skjermede tall regnes aldri tilbake, og antallet bak dem vises aldri.
- **Verdien bak et skjermet tall skal aldri kunne regnes ut nøyaktig av det vi viser.** Den kan i noen tilfeller anslås. Det gjelder skolens samlede tall når yrkesfag er skjermet og nesten alle elevene går der. Regelen gir dette:
  - Et tall for en kommune eller et fylke vises ikke når nøyaktig én enhet i området har tallet skjermet. Alle enheter i registeret teller, også de som ikke har side. Er flere skjermet, kan ingen av dem regnes ut nøyaktig, og kildens tall vises, med unntakene under.
  - Et tall for en kommune eller et fylke vises ikke når siden bare viser én skole med tallet, og den er skjermet. Andre skjermede enheter i registeret har da ikke side, og leseren ville tatt områdets tall for skolens. Gjelder også medianer.
  - Et snitt for en kommune eller et fylke vises ikke når snittet til en skjermet skole da må ligge innenfor et smalt område: høyst 0,6 på skalaene 1–5 og 1–6, og høyst 6 grunnskolepoeng. Vi regner med at det høyst kan stå så mange svar bak de andre skjermede enhetene som de har elever på trinnet. Regelen slår til når den andre skjermede skolen er svært liten, og når snittet ligger helt i enden av skalaen. Den gjelder ikke skalapoeng i nasjonale prøver, som ikke har faste ender. Innført 26.12.2026. De to reglene lukker til sammen rundt 4 500 celler for kommuner over seks år, av rundt 258 000.
  - Medianer (fravær) er unntatt når området har mer enn én skole med åpent tall. En median kan da ikke regnes tilbake.
  - En andel for en kommune eller et fylke vises ikke når den er 0 eller 100 og minst én enhet i området er skjermet. Da har alle enhetene samme andel, også de skjermede. Det samme gjelder når områdets antall minus de åpne enhetene er nøyaktig 0, eller nøyaktig alle som er igjen.
  - Et samlet tall (hele trinnet eller hele skolen) på 0 eller 100 prosent vises ikke når studieforberedende eller yrkesfag er skjermet.
  - Er nøyaktig ett av de tre tallene samlet, studieforberedende og yrkesfag lukket for et område, lukkes ett til. Ellers gir de to andre det tredje. Det samme gjelder utfallene som summerer til «ikke videre til et høyere nivå». For andeler gjelder regelen også skolene, og også når delen er lukket fordi den gjelder færre enn 5 personer: da lukkes den andre delen, og det samlede tallet står.
  - Andelen fritatt og andelen som ikke deltok på nasjonale prøver, vises bare når ingen av andelene for trinnet og året er skjermet, i noen av prøvene. Antallet som deltok, står åpent, så én åpen andel gir hvor mange elever det var i alt, og dermed den skjermede.
  - At nøyaktig én kommune i et fylke er lukket, skjuler ikke fylkets tall. Avrundingen er for grov til at kommunens tall kan regnes ut (målt for alle 107 tilfellene 26.12.2026).
  - Svarprosenten vises ikke når minst ett av de andre tallene fra undersøkelsen er skjermet eller vises ikke for samme trinn og år, og ingen av dem vises med antall svar. Når nøyaktig én skole i en kommune eller et fylke ikke viser svarprosenten, vises heller ikke områdets. Er områdets svarprosent 0 eller 100, holder det at minst én skole ikke viser sin.
  - Avrundingen verner landstallet: feilen fra landstallet alene er for en enkelt skole større enn avstanden mellom 10. og 90. prosentil blant skolene (målt i 158 tilfeller 26.12.2026).
  - **Enkeltspørsmål i Elevundersøkelsen:** Når et spørsmål er skjermet og tallet det inngår i, ligger helt i enden av skalaen, er svaret nesten kjent. Da vises ikke tallet det inngår i. Grensen er at spørsmålet må ligge innenfor et område på høyst 0,6 poeng, regnet av tallet og de spørsmålene vi ellers viser. Det samme gjelder kommunens tall når det og de andre skolene gir skolens tall like nøyaktig, og bygget stopper hvis skolens samlede tall og en av delene gjør det. Regelen er strengere enn hovedregelen over, fordi kilden viser begge tallene, og vi viser dem ved siden av hverandre. Den gjelder 86 skoleceller over seks år, og i tillegg noen få kommuneceller.
  - Forklaringen på siden sier bare at tallet kunne røpet et skjermet tall. Den sier ikke at andelen er 0 eller 100, eller at tallet ligger i enden av skalaen.
- **Andeler regnet av færre enn 5 personer vises ikke.** Det gjelder lærere, sluttet, overganger, svarprosent og fritatt og ikke deltatt på nasjonale prøver, for skoler, kommuner og fylker, også i lister og tabeller. Oppgir kilden ikke nevneren, brukes det største av elevtallet på trinnet samme skoleår og antallet som svarte på undersøkelsen eller deltok på prøven. Elevtallet er telt på et annet tidspunkt, så nevneren er da omtrentlig. Har skolen elevtall for året, men ingen elever på trinnet, er elevtallet 0. Er både elevtall og antall svar ukjent, vises andelen. Regelen handler om at så små andeler er lite å stole på. Den er ikke et vern: for lærerne viser kilden tallene åpent, og kommunens tall med antall står på siden. Mobbing er unntatt: mobbeandelen følger kilden og vises der kilden viser den.
- Antall elever eller svar bak tallet vises sammen med tallet. Når tallet er skjermet, vises og brukes antallet aldri, heller ikke når kilden viser det åpent for et annet tall.
- Vi forklarer ikke hvor grensene for skjerming går, og skriver aldri noe som lar leseren regne seg fram til et skjermet tall.
- Mobbetall for skoler og kommuner vises fra 2023-24. Det samme gjelder et fylke som består av én kommune (Oslo). Eldre tall vises ikke, heller ikke som «skjermet», fordi kilden skjermet dem på en annen måte. Landstallet og tallene for de andre fylkene vises for alle år.
- Der kilden aldri skriver 0 (antall lærere, elever på et trinn), og resten av raden viser at tallet er 0, vises 0 for kommuner og fylker. For skoler står det «Skolen har ikke trinnet» når elevtallet på trinnet er 0. Det samme gjelder videregående, der kilden skriver 0.
- «Skolen har ikke trinnet» brukes aldri når skolen har et tall eller et skjermet tall for samme trinn og periode. Elevtallet og undersøkelsene telles på ulike tidspunkt. Elevtallet på trinnet vises da som 0, slik kilden har det, og et tall kilden mangler, som «Ikke publisert».
- Tall under et gammelt kommunenummer flyttes til dagens nummer bare når registeret sier at endringen er én-til-én. En tom linje under dagens nummer regnes som ingen linje. Har dagens nummer et tall, et skjermet tall eller et ugyldig tall for perioden, vinner det.
- **Ingen plassnummer** («nr. 8 av 29») og ingen samlet rangering. Lister kan sorteres på ett tall om gangen.
- **Nivå mot landet** vises bare der usikkerheten er kjent: «Over», «Omtrent som» eller «Under» landet. Regelen:
  - Elevundersøkelsen (skala 1–5): standardfeil = standardavvik / kvadratrot av antall svar. «Over» eller «under» når forskjellen fra landstallet for samme trinn og år er større enn 1,96 standardfeil **og** minst 0,3. Kilden oppgir bare én desimal, så en forskjell på 0,2 kan være litt over 0,1.
  - Nasjonale prøver: kildens egen usikkerhet. «Over» eller «under» når landstallet ligger utenfor skolens intervall.
  - Mobbing: eksakt binomisk prøving mot **landets** andel, tosidig på 5 prosent nivå. Prøvingen spør hvor sannsynlig skolens utfall, eller et som ligger lenger ut på samme side, ville vært med landets andel, og ganger svaret med to. «Over» eller «under» når det er høyst 5 prosent **og** forskjellen er minst 2 prosentpoeng. Antall svar er en tilnærmet nevner.
  - Sluttet og overganger har ikke nivåord. Tallene er ikke justert for hvem som går på skolen eller hvilke utdanningsprogram den har, og de merkes «ikke justert for hvem som går på skolen».
  - Minste antall: nivåord, plass på fordelingsstreken og plass i sorterte lister krever minst 20 elever eller svar bak tallet. Tallet vises likevel på skolesiden, med antallet ved siden av og teksten «få elever, tallet svinger mye fra år til år». Teksten brukes bare når antallet er elever eller svar, ikke når det er lærere.
  - Svarte under 50 prosent av elevene på trinnet på Elevundersøkelsen, settes ikke noe nivåord ved tallene derfra, heller ikke mobbing. De som svarte, kan skille seg fra resten på en måte usikkerheten ikke dekker.
  - Tall uten kjent usikkerhet (grunnskolepoeng, karakterer, fravær, lærertetthet): ikke noe nivåord, bare tallene og fordelingen.
  - For tall der lavt er bra (mobbing) sier teksten «lavere enn landet», ikke «under».
- **Fordelingen** vises som en strek fra 10. til 90. prosentil blant skolene i gruppen, med medianen og skolens merke. Ved mobbing står det at skoler med skjermet tall ikke er med, så streken ikke viser alle skolene.
- Udirs forbehold gjengis der de gjelder. Elevundersøkelsens indikatorer slås aldri sammen til et snitt. Standpunktkarakterer vises, men merkes «settes av skolen selv».
- Kjente brudd merkes ved tallet: mobbetall før 2023-24 (annen skjerming), nasjonale prøver 2022-23 (høyt frafall), fravær 2021-22, grunnskolepoeng 2021-22, norsk skriftlig eksamen i videregående 2022-23, totalt fravær i videregående før 2024-25.
- Åpenbart gale verdier i kilden vises ikke. For lærertetthet har vi satt grensen selv: verdier under 1 og over 40 elever per lærer vises som «tallet i kilden er åpenbart feil». Det gjelder også 0,00 når skolen hadde elever på trinnene. Hadde den ikke det, står det «Skolen har ikke trinnet».
- Avrunding skjer i bygget, med desimalregning og «halv opp». Nettleseren runder aldri.

## 6. Samlet vurdering: skolens bidrag

**(eier, 25.12.2026)** Den samlede vurderingen bygger på Utdanningsdirektoratets skolebidrag alene, og grunnlaget for tallet skal stå rett under.

- Vises per trinngruppe (1.–4., 5.–7., 8.–10.), aldri som ett tall på tvers av trinn.
- Tre utfall, etter Udirs egen regel for siste periode: «Over forventet» når hele usikkerhetsintervallet ligger over null, «Under forventet» når hele intervallet ligger under null, ellers «Som forventet». Ingen egne vekter og ingen omregning. Under merket står Udirs egen formulering: «Skolens bidrag er over landsgjennomsnittet», «ikke forskjellig fra landsgjennomsnittet» eller «under landsgjennomsnittet».
- Perioden forklares med Udirs definisjon: «2024+2025» er kullene som gikk i 4. trinn (for 1.–4. trinn), 7. trinn (for 5.–7. trinn) eller 10. trinn (for 8.–10. trinn) skoleårene 2023-24 og 2024-25.
- Rett under merket står grunnlaget, med skolens egne tall: faktiske og forventede poeng, skolebidraget med usikkerhetsintervall, hvorfor merket ble som det ble, og antall elever. Kilden (Utdanningsdirektoratets skolebidrag, beregnet av Statistisk sentralbyrå), perioden og hva tallet er justert for, står til slutt i mindre skrift, alltid synlig. Eksempel (8.–10. trinn):
  «Grunnlag: Elevene fikk i snitt 44,7 poeng på skriftlig eksamen i 10. trinn. Elever i landet med samme resultater på nasjonale prøver i 8. trinn og samme familiebakgrunn fikk 43,3. Skolens bidrag er regnet til 1,5 poeng. Tallet er usikkert og kan ligge mellom 0,7 og 2,3. Hele området ligger over landsgjennomsnittet, som er 0. Derfor står det «Over forventet». Tallet gjelder 467 elever som gikk i 10. trinn i 2023-24 og 2024-25. Kilde: Utdanningsdirektoratets skolebidrag for 2024+2025, beregnet av Statistisk sentralbyrå. Poengene er karakterpoeng. Familiebakgrunn er foreldrenes utdanning, husholdningens inntekt og innvandringsbakgrunn. Tallene er rundet av, så regnestykket kan avvike med 0,1.»
  For 1.–4. trinn er resultatet nasjonale prøver på 5. trinn, justert for familiebakgrunn. For 5.–7. trinn er resultatet nasjonale prøver på 8. trinn, justert for nasjonale prøver på 5. trinn og familiebakgrunn. Familiebakgrunn er foreldrenes utdanning, husholdningens inntekt og innvandringsbakgrunn.
- Sammenligning: fordelingen av de tre utfallene blant skolene i kommunen, fylket, landet og blant skoler av samme type og størrelse, for samme trinngruppe. Eksempel: «Ungdomstrinn i Stavanger: 2 over forventet (denne skolen er en av dem), 12 som forventet, 1 under.» Ingen plassnummer.
- Historikk vises som utfall per periode, uten piler.
- Skoler uten skolebidrag får ingen samlet vurdering, og samme tekst uansett eier:
  - Private grunnskoler: «Skolen har ikke skolebidrag. Utdanningsdirektoratet publiserer ikke skolebidrag for den enkelte private skole (sist for 2018+2019). Derfor får skolen ingen samlet vurdering, og vi kan ikke si hva den selv tilfører. Det sier ingenting om skolen. Tallene under vises hver for seg. De henger også sammen med hvem som går på skolen.» Under teksten kan Udirs samlede tall for private skoler i landet og i fylket åpnes, merket som nettopp det. Tallet for fylket tas bare med når minst fem private skoler med trinnene har side der. Ellers ville det nesten vært tallet for én skole.
  - Videregående: «Utdanningsdirektoratet har ikke publisert skolebidrag for videregående skoler siden 2019–20.»
  - Offentlige grunnskoler uten tall: «Utdanningsdirektoratet publiserer ikke skolebidrag når færre enn 20 elever er med, når skolen bare har resultater for den ene av de to årgangene, når over halvparten av elevene mangler tidligere resultater, eller når skolen er en internasjonal skole. Det sier ingenting om skolen.»
- Faste forbehold på siden: «Skolens bidrag viser hvordan skolen ligger an mot landsgjennomsnittet. Det kan ikke brukes til å si at den ene skolen er bedre enn den andre, eller at en skole er blitt bedre eller dårligere.» (på sammenligningen står det rett over tabellen); skolebidraget henger også sammen med elevgrunnlag og landsdel; det dekker lesing, regning, engelsk og skriftlig eksamen, ikke alt en skole gjør.
- Skolebidraget får ingen sortert liste i første utgave.

## 7. Resten av skolesiden: vist hver for seg, aldri lagt sammen

Under den samlede vurderingen kommer «Tallene hver for seg»:

| Del | Grunnskole | Videregående |
|---|---|---|
| Trivsel og læringsmiljø | Elevundersøkelsen på 7. trinn (gruppe b) og 10. trinn (gruppe u): trivsel, støtte fra lærerne, mestring, motivasjon, arbeidsro, mobbing. Øvrige områder og trinn kan åpnes. Svarprosent vises. | Elevundersøkelsen på Vg1, alle program. Studieforberedende, yrkesfag og øvrige trinn kan åpnes. |
| Faglige resultater | Nasjonale prøver 5. trinn (b). Nasjonale prøver 8. og 9. trinn, grunnskolepoeng og skriftlig eksamen (u). Nasjonale prøver på 8. trinn merkes «viser hva elevene kunne da de begynte». Standpunkt kan åpnes. | Karakterer i fellesfagene (eksamen og standpunkt), bare for skoler med studieforberedende. |
| Nærvær og gjennomføring | Fravær på 10. trinn. | Sluttet i løpet av skoleåret, fravær, overgang fra Vg1 og Vg2, og overgang fra Vg2 yrkesfag til opplæring i bedrift og til påbygg. |
| Om skolen | Elevtall per trinn, lærertetthet, andel lærere uten godkjent utdanning. Fag på 8.–10. trinn. SFO. | Elevtall per trinn og utdanningsprogram. Programområder. |

**(eier, 26.12.2026) Opptelling, ikke snitt.** Eieren vurderte et snitt av Elevundersøkelsen og valgte det bort, etter råd fra Utdanningsdirektoratet: «Merk at det ikke er mulig å sammenlikne resultatene på tvers av indikatorer ved for eksempel å regne ut et gjennomsnitt for alle indikatorene.» «Kort oversikt» viser i stedet hvor mange temaer som ligger over, omtrent som og under landet på 7. trinn, 10. trinn og Vg1. Den teller nivåordene som allerede står ved tallene (punkt 5). Mobbing teller omvendt, så færre mobbede enn i landet er «over». Støtte hjemmefra, enkeltspørsmålene og (i videregående) veiledning fra ungdomsskolen er ikke med. Temaer uten nivåord står som «Ikke talt med». Ingen liste, sortering eller farge.

Tallene for individuelt tilrettelagt opplæring vises ikke i første utgave.
Faglige resultater, sluttet og overganger er ikke justert for elevgrunnlaget, og merkes «ikke justert for hvem som går på skolen». «Kort oversikt» og delen «Trivsel og læringsmiljø» sier det i innledningen.
Delen med SFO, fag og programområder heter «Fag og SFO ved skolen» eller «Programområder ved skolen», etter hva skolen har. Den heter aldri «Dette tilbyr skolen»: listene viser hva elevene har eller hadde i skoleåret som står ved listen.

Regler for tallene fra det andre uttrekket (26.12.2026):

- **Yrkesfag og studieforberedende hver for seg:** Det samlede tallet for sluttet, fravær og «gikk videre til et høyere nivå» er hovedtallet. De delte tallene vises under det. Er begge delene skjermet, står det «Skjermet» ved begge, uten elevtall for hver av dem. Siden skriver aldri at det samlede tallet «i hovedsak gjelder yrkesfag». Bygget stopper hvis det samlede og nøyaktig én av delene er åpne, eller hvis begge delene er åpne og det samlede er skjermet.
- «Gikk ikke videre», «fortsatte på samme trinn», «gjorde omvalg» og «var ute av videregående» vises bare samlet, aldri delt.
- **Overgang til opplæring i bedrift** vises for elever på Vg2 yrkesfag, med antall elever, og med overgang til påbygg ved siden av. Den samlede andelen av alle elever på trinnet er tatt ut: den er misvisende for skoler som også har studieforberedende. Høyt eller lavt markeres ikke som bra.
- **Mestringsnivå** i nasjonale prøver vises for skolen bare når alle nivåene er åpne for prøven, trinnet og året. Ellers står det «Skjermet» for hele fordelingen, uten åpne nivåer, uten antall og uten å si hvor mange nivåer som er skjult. Landet og fylket vises som sammenligning. Kommunen vises ikke. 5. trinn har tre nivåer og 8. og 9. trinn har fem, og de sammenlignes ikke. Siden sier hvilket nivå som er høyest.
- **Programområder** er en liste over områdene skolen hadde elever på det siste skoleåret kilden har, per trinn. Teksten er «hadde elever», med året, aldri «tilbyr». Bare navnene vises, uten antall. Kilden skjermer ikke små tall her, og et skjult antall kunne vært regnet ut av elevtallet på utdanningsprogrammet, som står på samme side. Elevtall per trinn og utdanningsprogram vises slik kilden viser dem. Det står at noen svært små områder ikke er med. Endret 26.12.2026.
- **Valgfag, språk, fordypning og arbeidslivsfag** vises som navn, uten antall, fordi kilden ikke skjermer små tall her. Fag kilden viser at ingen har, står som «ingen elever i år». Er det ukjent, utelates faget, og siden skriver aldri at skolen ikke har det. «Ikke valgt valgfag ennå» og «fordypning i arbeid» vises ikke. Går færre enn 5 elever på 8.–10. trinn, vises ikke fagene. Listen ville sagt hvilke fag bestemte elever har. Siden skriver: «Vi viser ikke fagene når svært få elever går på trinnene.»
- **SFO:** Pris og timer vises alltid sammen, med året og «meldt inn av skolen». Et tall som er åpenbart feil, vises som «Tallet i kilden er åpenbart feil»: mer enn 40 timer i uken, en heltidsplass på under 6 timer i uken, eller en pris under en femtedel av den midterste ved de andre offentlige skolene i kommunen. Prisregelen gjelder bare offentlige skoler: de private har ingen felles pris å måles mot. Er prisen for 1.–3. trinn under en femtedel av skolens egen pris for 4. trinn, eller under 400 kroner når skolen ikke oppgir pris for 4. trinn, står prisen med en merknad om å spørre skolen. Det samme gjelder skoler som oppgir like mange timer for heltid og deltid. Antall barn vises bare fra 5, og aldri som andel av elevene. Kildens gjennomsnitt for kommuner, fylker og landet brukes ikke. Trengs en sammenligning, brukes den midterste verdien blant skolene med godkjent tall, merket som vår beregning, og aldri for prisen for 1.–3. trinn, som skolene har regnet på ulike måter.
- Ingen lister, tabeller eller sortering på SFO, fag, programområder eller mestringsnivå, med ett unntak: **(eier, 26.12.2026)** Fylkessiden har valget «Finn skole etter utdanningsprogram». Det gir de videregående skolene som hadde elever på programmet, i alfabetisk rekkefølge, med programområdene for hvert trinn. Ingen elevtall, og ingen rekkefølge etter tall. Skoler uten opplysninger i kilden står for seg. Siden sier hvilket skoleår listen gjelder, og at den ikke viser hva skolene tilbyr neste år.
- Skoler uten linje i kilden får «Ikke publisert».

Enkeltspørsmålene i Elevundersøkelsen følger de samme reglene som de andre snittene i undersøkelsen. **Arbeidsro** er hovedtall og kan velges i listene. De tre andre kan åpnes og står ikke i lister eller områdetabeller. Spørsmålene har ulike svaralternativer, så snittene sammenlignes aldri med hverandre. Fordelingen på svaralternativer vises aldri.

**Gjennomføring i videregående** (Statistisk sentralbyrå) vises på fylkessidene og for landet, aldri på en skole- eller kommuneside som om det gjaldt skolen:

- Hovedtallet er andelen som fullførte og besto innen fem år (studieforberedende) eller seks år (yrkesfag). Under det vises hvor mange som brukte vanlig tid og lengre tid, og tallene etter hva elevene begynte på.
- Året skrives alltid «Begynte høsten 2019», aldri bare «2019».
- Tallene følger fylkene slik de var til og med 2019. Innlandet, Agder og Vestland vises med ett tall for hvert av de to gamle fylkene. Vi regner ikke ut et samlet tall. Teksten ved tallet sier hvilke grenser det gjelder. Svalbard vises ikke.
- Ingen nivåord, ingen lister og ingen sammenligning med skoler.

## 8. Sidene

- **Søket** finner skoler, kommuner og fylker, og tåler én skrivefeil per ord, også to nabobokstaver som er byttet om. Skriver leseren et fag eller et utdanningsprogram, sier søket at det ikke finner fag, og viser til valget av utdanningsprogram på fylkessiden og til fagene på siden til hver skole.
- **Forside:** søk etter skole og kommune, kort om hva siden er, innganger til lister og kommuner.
- **Skoleside:** som beskrevet over, pluss skoler i nærheten (høyst 50 km unna i luftlinje; listen kan være tom) og skoler av samme type og størrelse.
- **Kommuneside og fylkeside:** kildens tall for området, og tabell over skolene med de viktigste tallene side om side.
- **Lister:** velg gruppe, tall, område og eierform. Sortert på siste år, med antall elever eller svar, og filter på minste antall. **(eier, 26.12.2026)** Standardgrensen er 20 elever eller svar bak tallet. 50 ble prøvd og valgt bort: da forsvinner nesten tre av fire barneskoler fra listen over trivsel, og to eksamenslister blir tomme. Over en sortert liste står det at små skoler oftere havner øverst og nederst. Skjermede skoler telles, men navngis ikke. Ingen plasskolonne.
- **Sammenlign:** inntil fire skoler side om side.
- **Om tallene:** kilder, lisenser, metode, forbehold, hva som mangler og hvorfor, hvem som står bak, hvordan feil meldes.
- Høringssidene «Om forslaget» og «Dataforslag» tas ut.

## 9. Kontroll før publisering

- Hver leser kontrolleres uavhengig mot råfilene. Fasit med landstall og navngitte skoler skal treffes.
- Bygget stopper hvis krøllalfa finnes i noe felt som skal ut, hvis et oppdiktet navn fra høringsutkastet finnes igjen, eller hvis en datafil ikke følger kontrakten.
- Hver tekst leserne ser ved et tall, skal være lest og vurdert i `oppsett/tekster.json`. Bygget stopper på en tekst som ikke står der, også når bare et tall inne i teksten er nytt. Et tall har høyst tre forbehold, medregnet dem bygget selv legger til.
- Hver påstand i tekstene skal kunne belegges. Påstander fra utkastet som ikke er belagt, strykes.
- Nettlesertest av alle sidetyper før noe publiseres.
