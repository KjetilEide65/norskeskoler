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

## 4. Sammenligningsgrupper og «skoler av samme type»

- Gruppe `b`: skolen har elever på barnetrinnet (1.–7. trinn). Gruppe `u`: skolen har elever på 8.–10. trinn. Gruppe `vgs`: videregående. En 1–10-skole er med i både `b` og `u`. Hvilke trinn skolen har, tas fra elevtallet per trinn siste år, ikke fra NSR.
- En skole regnes ikke med i en gruppe når den har under 10 elever på gruppens trinn **og** de er under 10 prosent av skolens elever. En barneskole med 4 av 440 elever på ungdomstrinnet er ikke en ungdomsskole. En liten fådelt skole blir stående i begge gruppene. Elevtallet per trinn vises likevel.
- «Skoler av samme type og størrelse» er skoler i samme gruppe, i samme størrelsesbånd (grunnskole: under 100, 100–299, 300 eller flere elever; videregående: under 170, 170–677, over 677) og med samme kommunetype (grunnskole: kommuner i samme KOSTRA-gruppe, som er Statistisk sentralbyrås gruppering av sammenlignbare kommuner) eller programprofil (videregående: studieforberedende, yrkesfag eller begge, utledet av elevtall per program; «begge» krever at den minste delen har minst 10 prosent av elevene). Blir gruppen mindre enn 10 skoler, slippes først kommunetype eller programprofil, deretter utvides størrelsesbåndet. Siden sier hvilken regel som ble brukt.
- Eierform er ikke et kriterium. Den vises.
- Overskriften er «Skoler av samme type og størrelse», aldri «lignende elevgrunnlag».

## 5. Tallene og hvordan de vises

Samme regler på alle sider:

- **Siste publiserte år er hovedtallet**, og året står ved tallet. Ulike tall har ulikt siste år. Tidsserien vises ved siden av. Vi regner ikke egne snitt over flere år.
- Kommune-, fylkes- og landstall er kildens egne tall. De regnes aldri ut som snitt av skolene. Tallet for «skoler av samme type og størrelse» er medianen i gruppen og merkes som vår beregning.
- En celle er alltid én av disse: tall, «Skjermet av Utdanningsdirektoratet av hensyn til personvern», «Ikke publisert», «Skolen har ikke trinnet», «Tallet i kilden er åpenbart feil», «Vises ikke» eller «Publiseres ikke for denne skoletypen». Skjermede tall regnes aldri tilbake, og antallet bak dem vises aldri.
- **Verdien bak et skjermet tall skal aldri kunne regnes ut av det vi viser.** Antall svar kan i noen få tilfeller anslås, for eksempel av landets tall minus de andre fylkene. Det godtas, fordi kilden selv viser grunnlaget. Regelen gir dette:
  - Et tall for en kommune eller et fylke vises ikke når nøyaktig én enhet i området har tallet skjermet. Alle enheter i registeret teller, også de som ikke har side. Er flere skjermet, kan ingen av dem regnes ut, og kildens tall vises.
  - Et tall for et fylke vises heller ikke når nøyaktig én kommune i fylket har et tall som er skjermet, eller som ikke vises etter regelen over. Ellers kunne kommunens tall, og så skolens, regnes ut den veien.
  - Svarprosenten vises ikke når minst ett av de andre tallene fra undersøkelsen er skjermet for samme trinn og år og ingen av dem vises med antall svar. Når nøyaktig én skole i en kommune eller et fylke ikke viser svarprosenten, vises heller ikke områdets.
  - Avrundingen verner landstallet: feilen fra landstallet alene er for en enkelt skole større enn avstanden mellom 10. og 90. prosentil blant skolene (målt i 158 tilfeller 26.12.2026).
- **Andeler regnet av færre enn 5 personer vises ikke.** Det gjelder lærere, sluttet, overganger, svarprosent og fritatt og ikke deltatt på nasjonale prøver, for skoler, kommuner og fylker, også i lister og tabeller. Oppgir kilden ikke nevneren, brukes elevtallet på trinnet samme skoleår. Det er telt på et annet tidspunkt enn undersøkelsen eller prøven, så nevneren er da omtrentlig. Er nevneren ukjent, vises andelen. Mobbing er unntatt: mobbeandelen følger kilden og vises der kilden viser den.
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
  - Andeler (mobbing, sluttet, overgang): eksakt binomisk prøving mot **landets** andel, tosidig på 5 prosent nivå. Prøvingen spør hvor sannsynlig skolens utfall, eller et som ligger lenger ut på samme side, ville vært med landets andel, og ganger svaret med to. «Over» eller «under» når det er høyst 5 prosent **og** forskjellen er minst 2 prosentpoeng. Da får ikke en skole med null sluttet et nivåord bare fordi den har få elever. For mobbing er antall svar en tilnærmet nevner.
  - Minste antall: nivåord, plass på fordelingsstreken og plass i sorterte lister krever minst 20 elever eller svar bak tallet. Tallet vises likevel på skolesiden, med antallet ved siden av og teksten «få elever, tallet svinger mye fra år til år». Teksten brukes bare når antallet er elever eller svar, ikke når det er lærere.
  - Tall uten kjent usikkerhet (grunnskolepoeng, karakterer, fravær, lærertetthet): ikke noe nivåord, bare tallene og fordelingen.
  - For tall der lavt er bra (mobbing, sluttet, fravær) sier teksten «lavere enn landet», ikke «under».
- **Fordelingen** vises som en strek fra 10. til 90. prosentil blant skolene i gruppen, med medianen og skolens merke.
- Udirs forbehold gjengis der de gjelder. Elevundersøkelsens indikatorer slås aldri sammen til et snitt. Standpunktkarakterer vises, men merkes «settes av skolen selv».
- Kjente brudd merkes ved tallet: mobbetall før 2023-24 (annen skjerming), nasjonale prøver 2022-23 (høyt frafall), fravær 2021-22, grunnskolepoeng 2021-22, norsk skriftlig eksamen i videregående 2022-23, totalt fravær i videregående før 2024-25.
- Åpenbart gale verdier i kilden vises ikke. For lærertetthet har vi satt grensen selv: verdier under 1 og over 40 elever per lærer vises som «tallet i kilden er åpenbart feil». Det gjelder også 0,00 når skolen hadde elever på trinnene. Hadde den ikke det, står det «Skolen har ikke trinnet».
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
- **Skoleside:** som beskrevet over, pluss skoler i nærheten (høyst 50 km unna i luftlinje; listen kan være tom) og skoler av samme type og størrelse.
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
