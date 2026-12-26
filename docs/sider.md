# Sidene: felleskoden og stilklassene

For deg som lager eller endrer en side under `nettside/`. Reglene for hva som skal vises står i
`docs/beslutninger.md`, og formatet på datafilene i `docs/datakontrakt.md`. Denne filen beskriver bare
verktøyene: `assets/kjerne.js` (navnerommet `NS`) og klassene i `assets/stil.css`.

Nettstedet er rent statisk: HTML, CSS og vanlig JavaScript, uten byggetrinn og uten rammeverk. Alt lastes
fra samme mappe med relative stier. Ingenting hentes fra andre verter.

## 1. Slik er en side bygd opp

Alle sidene har samme skall. Kopier `nettside/kommune.html` og bytt tittel, `data-side`, id og skriptnavn:

```html
<!doctype html>
<html lang="nb">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>Kommune – Norske skoler</title>
<link rel="icon" href="assets/ikon.svg">
<link rel="stylesheet" href="assets/stil.css">
</head>
<body data-side="kommune">
<header data-topp></header>
<main id="innhold">
<div id="kommune" data-beholder></div>
<noscript>…beskjed om at siden trenger JavaScript…</noscript>
</main>
<footer data-bunn></footer>
<script src="assets/kjerne.js"></script>
<script src="assets/side-omraade.js"></script>
<script src="assets/kommentar-oppsett.js"></script>
<script src="assets/melding.js"></script>
<script src="assets/kommentar.js"></script>
</body>
</html>
```

| Side | `data-side` | Skript | Beholder |
|---|---|---|---|
| `index.html` | `forside` | `side-forside.js` | `[data-beholder]` (bare til feilmelding) |
| `skole.html?id=<orgnr>` | `skole` | `side-skole.js` | `#skole` |
| `kommune.html?id=<kommunenr>` | `kommune` | `side-omraade.js` | `#kommune` |
| `fylke.html?id=<fylkesnr>` | `fylke` | `side-omraade.js` | `#fylke` |
| `lister.html` | `lister` | `side-lister.js` | `#lister` |
| `sammenlign.html` | `sammenlign` | `side-sammenlign.js` | `#sammenlign` |
| `om-tallene.html` | `omtallene` | `side-om.js` | `#om-tallene` |

`data-side` styrer hvilket menypunkt som er merket, og er siden kommentarene lagres på. Navnene
leseren ser i kommentarene, står i `SIDENAVN` i `kommentar.js`. En ny side må legges til der.

Kommune- og fylkessiden deler skript (`side-omraade.js`) og leser `data-side` for å vite hvilken side det er.
De laster også `omraade.css`. Listene og sammenligningen laster `lister.css`, og «Om tallene» laster `om.css`.

Har siden fast innhold som bare gir mening når tallene er hentet (som tallene og fylkeslisten på forsiden),
merk det med `data-vent`. Kommer ikke `meta.json`, skjules slike deler, og feilmeldingen står i beholderen.

### Rekkefølgen ved lasting

1. `kjerne.js` bygger rammen når HTML-en er lest: hopp-lenke, merket for prøveversjon, topp med meny og søk
   i `[data-topp]`, og bunnen i `[data-bunn]`. Deretter sendes hendelsen `ns:klar`, som starter kommentarfunksjonen.
2. `meta.json` hentes. Datoen i merket og eierteksten i bunnen fylles inn.
3. Funksjonen siden har meldt inn med `NS.side(fn)`, kalles med meta som argument. Returnerer den et løfte
   som avvises, vises en feilmelding i beholderen.
4. `NS.tegnet()` kalles. Den sender `ns:tegnet`, så kommentarknappene settes på nye deler.

Et sideskript ser slik ut:

```js
(function () {
  "use strict";
  const NS = window.NS, esc = NS.esc;
  NS.side(function (M) {
    const rot = NS.$("#kommune"), nr = NS.param("id");
    if (!nr) { NS.melding(rot, { tittel: "Hvilken kommune leter du etter?", tekst: "Søk etter kommunen her." }); return; }
    NS.laster(rot);
    return NS.hentKommune(nr).then(
      (K) => { document.title = K.navn + " – Norske skoler"; rot.innerHTML = tegn(K); NS.tegnet(); },
      (feil) => NS.feil(rot, feil, "kommunen"));
  });
})();
```

### Kommentarfunksjonen

`assets/kommentar.js` og `assets/kommentar-oppsett.js` lastes på alle sider. `versjon` i oppsettet er med i lagringsnøklene
(`ns-prove-1-…`), og en ny versjon starter med tom liste. Navnet er frivillig. Merk hver hoveddel med
`data-km="<side>-<del>"` og `data-km-tittel="<tittel leseren kjenner igjen>"`. Elementet får da en knapp
«Kommenter». Ligger den oppå en lenke, et felt eller en overskrift, flyttes den til et annet hjørne, og til slutt til en egen linje nederst i delen (`.km-egen`). Kall `NS.tegnet()` hver gang du har satt inn nye deler etter første tegning.

## 2. Hente data

Alle funksjonene gir et løfte. Filer hentes én gang per sidevisning og ligger siden i minnet. Et mislykket
kall lagres ikke, så et nytt kall prøver igjen. Feilen har `status` (HTTP-koden) når tjeneren svarte.

| Funksjon | Argument | Gir |
|---|---|---|
| `NS.meta()` | | `meta.json`, hentet med `cache: "no-cache"`. Ligger også i `NS.M` etterpå. |
| `NS.hent(sti)` | sti under `data/`, f.eks. `"land.json"` | Filen, hentet med `?v=<meta.versjon>` |
| `NS.hentValgfri(sti)` | som over | Filen, eller `null` når den ikke finnes (404) |
| `NS.hentSkole(orgnr)` | ni sifre | `skole/<orgnr>.json`. Alt annet enn ni sifre gir en 404-feil uten nettkall |
| `NS.hentKommune(nr)` | fire sifre | `kommune/<nr>.json` |
| `NS.hentFylke(nr)` | to sifre | `fylke/<nr>.json` |
| `NS.hentLand()` | | `land.json` |
| `NS.hentSok()` | | `sok.json` |
| `NS.hentListe(gruppe)` | `"b"`, `"u"` eller `"vgs"` | `liste/<gruppe>.json` |
| `NS.finnesIkke(feil)` | feilen fra et løfte | `true` når feilen er en 404 |

`NS.DATA` er mappen filene hentes fra (`"data/"`).

## 3. Formatere

Nettleseren regner ikke ut tall og runder aldri. Den formaterer bare.

| Funksjon | Argument | Gir |
|---|---|---|
| `NS.tall(v, des)` | tall, antall desimaler | Tekst med desimalkomma, hardt mellomrom som tusenskille og ekte minustegn. `des` fyller bare på med nuller. Har tallet flere desimaler enn `des`, vises alle. Tom tekst når `v` ikke er et tall |
| `NS.erTall(c)` | celle | `true` når cellen er et tall |
| `NS.cellekode(c)` | celle | `"tall"`, `"s"`, `"u"`, `"g"`, `"x"` eller `"null"` |
| `NS.celletekst(c, kort)` | celle, `true` for kortform | Teksten for en celle uten tall, fra `meta.celletekst`. Kortformene er «Skjermet», «Feil i kilden», «Har ikke trinnet», «Vises ikke» og «Ikke publisert» |
| `NS.verdi(c, nokkel)` | celle, nøkkel | Tallet med indikatorens desimaler, og « %» når måleenheten er prosent. Tom tekst når cellen ikke er et tall |
| `NS.enhet(nokkel)` | nøkkel | Måleenheten fra meta, eller tom tekst for prosent. Er tallet en median (forklaringen har «(medianen)»), blir det «dager for eleven i midten» |
| `NS.antallord(nokkel, n)` | nøkkel, antall | «svar», «elev»/«elever», «lærer»/«lærere» eller «i grunnlaget» |
| `NS.antall(n, nokkel)` | antall, nøkkel | «189 svar», «229 elever». Tom tekst når `n` mangler |
| `NS.faaord(nokkel)` | nøkkel | «få elever», «få svar» eller «få lærere», etter hva antallet teller |
| `NS.faatekst(nokkel)` | nøkkel | «Få elever, tallet svinger mye fra år til år.» (eller «Få svar …», «Få lærere …») |
| `NS.LAVBEDRE` | | Setningen som vises ved tall med `lavBedre` |
| `NS.periodenote(nokkel, periode)` | nøkkel, periode | For overgangstallene: «Elevene fra 2024-25, status 1. oktober 2025». Tom tekst for andre tall |
| `NS.visesikke(nokkel, hvem)` | nøkkel, `"skole"` når cellen gjelder en skole | Hvorfor et tall med cellen `"x"` ikke vises. Grunnen hentes fra forbeholdene i `meta.json` (de som sier «vises ikke»), aldri fra en fast tekst. For en skole utelates forbeholdet som bare gjelder kommuner og fylker. Uten nøkkel gis en felles forklaring |
| `NS.celle(rad, nokkel, valg)` | rad `[periode, celle, n]` eller `null`; `valg.kort`, `valg.n` | HTML for cellen. Tall får antallet ved siden av. Celler uten tall får teksten, aldri et antall |
| `NS.cellenote(koder, nokkel, hvem)` | `{ s: 1, null: 1, … }`, nøkkelen når alt gjelder ett tall, og `hvem` som i `NS.visesikke` | Avsnitt som forklarer kortformene som er brukt, eller tom tekst |
| `NS.yrkstrek(rad, nokkel)`, `NS.YRKNOTE` | rad, nøkkel | Strek for tall om Vg2 yrkesfag når kilden ikke har tall for skolen, og forklaringen til den. Tom tekst for andre tall. Brukes i skoletabellene og sammenligningen |
| `NS.egentekst()` | | «Eies av Akademiet, som også eier norskeskoler.no», til rader i lister og tabeller |
| `NS.erEgen(orgnr)`, `NS.egenlinje(orgnr)` | ni sifre | Om skolen er en av eierens (`meta.eier.skoler`), og eierlinjen som liten tekst til listene over andre skoler. Tom tekst for andre skoler |
| `NS.erFagord(tekst)`, `NS.FAGSVAR` | søketekst | Om søket gjelder et fag eller et utdanningsprogram, og svaret leseren da får |
| `NS.dato(iso)` | `"2026-12-25"` | `"25.12.2026"` |
| `NS.hentetdatoer(meta)` | `meta.json` | Datoene kildene er hentet: `"25. og 26.12.2026"` |
| `NS.skoleaar(periode)` | `"2024+2025"` | `["2023-24", "2024-25"]` |
| `NS.trinntekst(trinn)` | `["8","9","10"]`, `["vg1","vg2"]` | «8.–10. trinn», «Vg1–Vg2» |
| `NS.stedsnavn(type, sted)` | `"kommune"` eller `"fylke"`, `{ nr, navn }` | «Oslo kommune», «Agder fylke». Svalbard (2100 og 21) står uten tillegg |
| `NS.setning(t)` | tekst | Teksten med punktum til slutt |
| `NS.storForbokstav(t)` | tekst | Teksten med stor forbokstav |
| `NS.og(liste)` | `["a", "b", "c"]` | «a, b og c» |

**Regelen for hva antallet teller** leser `nBetyr` for indikatoren i `meta.json`:
begynner teksten med «Antall lærere», skrives «lærere». Inneholder den «svar», skrives «svar».
Begynner den med «Antall elever», skrives «elever». Ellers skrives «i grunnlaget».

**Celler** vises etter tabellen i datakontrakten. Bruk `NS.celle` i tabeller og `NS.celletekst` i løpende
tekst. Bruker du kortformen, legg `NS.cellenote` under tabellen, så står hele teksten ett sted.

## 4. Slå opp i meta.json

En nøkkel er `"<indikator>|<variant>"`, for eksempel `"eu.trivsel|10"`. Funksjonene tar også bare indikatoren.

| Funksjon | Gir |
|---|---|
| `NS.del(nokkel)` | `[indikator, variant]` (`variant` er `null` uten strek) |
| `NS.nokkel(ind, variant)` | Nøkkelen |
| `NS.ind(nokkel)` | Indikatoren fra `meta.ind`, eller `null` |
| `NS.des(nokkel)` | Antall desimaler |
| `NS.variantnavn(variant)` | «10. trinn», «Vg1» … fra `meta.variantnavn` |
| `NS.gruppenavn(g)`, `NS.gruppeflertall(g)` | «Barnetrinn», «skoler med barnetrinn» … fra `meta.grupper` |
| `NS.gruppe(nokkel)` | Sammenligningsgruppen for tallet: `"b"`, `"u"`, `"vgs"` eller `"gs"` |
| `NS.sistePeriode(nokkel)` | Siste periode for varianten (`meta.ind[..].siste`) |
| `NS.perioder(nokkel)` | Alle perioder for varianten, eldste først |
| `NS.rad(serie, periode)` | Raden `[periode, celle, n]` for perioden, eller `null` |
| `NS.siste(post, nokkel)` | Raden for siste periode i `post.s` |
| `NS.erInntak(nokkel)` | `true` når varianten viser hva elevene kunne da de begynte |
| `NS.merketekster(nokkel)` | Tekstene for merkene på tallet (standpunkt, ikke justert, inntak). Samlede tall for sluttet og overgang får i tillegg `NS.PROGRAMMERKE`. Tallene for bare studieforberedende eller bare yrkesfag får det ikke |
| `NS.tallnavn(nokkel, medHtml)` | Navnet på tallet: «Trivsel, 10. trinn». Varianten «alle» skrives ikke. `medHtml: true` gir HTML med varianten i en egen `span` |
| `NS.nokler(gruppe, delId)` | `{ hoved: [nøkler], flere: [nøkler] }` for en gruppe (`b`, `u`, `vgs`, `gs`) i en del (`meta.deler[].id`), i rekkefølgen fra oppsettet. Uten `delId` gjelder alle delene. Indikatorer med rang `svarprosent`, `detalj`, `elevtall` og `program` er ikke med |

## 5. Rammen og søket

Rammen bygges av seg selv. `NS.MENY` er menypunktene. Lenker lages med `NS.lenke.skole(orgnr)`,
`NS.lenke.kommune(nr)` og `NS.lenke.fylke(nr)`.

| Funksjon | Gir |
|---|---|
| `NS.sokHtml(valg)` | HTML for et søkefelt. `valg.liten` gir den smale utgaven, `valg.id` setter id på feltet, `valg.hint` teksten i feltet |
| `NS.sok(rot)` | Gjør et søkeskjema levende. Kalles av seg selv for alt som står i siden ved lasting og i `NS.melding` |
| `NS.sokeindeks()` | Løfte med indeksen over `sok.json`: `{ skoler, steder, kommune, skolekommune }`. `kommune[nr].vis` er kommunenavnet, med fylket i parentes når to kommuner heter det samme. `skolekommune[orgnr]` er kommunenummeret til skolen. Bruk de to sammen når du trenger kommunenavnet til en skole du bare har organisasjonsnummeret til |
| `NS.sokTreff(indeks, tekst)` | Treffene for en søketekst: `[{ type, navn, under, href }]`. Bruk den hvis du trenger et eget søk, for eksempel for å legge til en skole i sammenligningen |
| `NS.sokenorm(tekst)` | Teksten slik søket sammenligner den: små bokstaver, æ som ae, ø som o, å og aa som a, uten aksenter |

Et stort søkefelt i siden: skriv `<div data-sokplass="sokefelt"></div>`. Det byttes ut med søket, og feltet får id-en `sokefelt`.

Søket viser steder som begynner med søketeksten først, så skoler, så andre steder. Rekkefølgen blant
treffene: navnet begynner med søket og søket er et helt ord («ris» gir «Ris skole»), navnet begynner med
søket («Risør»), alle søkeordene står først i et ord, og til slutt treff inne i ord, i kommunenavnet eller
i organisasjonsnummeret. Heter skolen noe annet i skoleregisteret (`registernavn` i `sok.json`), gir også det navnet treff, men listen viser navnet fra nettstedet. Gir søket ingen treff, prøves det på nytt uten ord som «skole» og «barneskole», og til slutt med
én skrivefeil per ord (minst fire bokstaver). To nabobokstaver som er byttet om, regnes som én feil. Da har listen `omtrent: true`, og søket sier at treffene ligner. Søket krever minst to tegn. Kommunen står ved skolenavnet. Tastatur: pil opp og
ned, Home, End, Enter og Escape.

## 6. Komponenter

Alle gir HTML som tekst. Sett den inn med `innerHTML`. Bruk `NS.esc(tekst)` på all tekst fra datafilene
som du selv setter inn i HTML.

| Funksjon | Argument | Hva den lager |
|---|---|---|
| `NS.nivaaord(nv, nokkel)` | `"over"`, `"som"`, `"under"` | «Over landet», «Omtrent som landet», «Under landet». For tall der lavt er best: «Høyere enn landet» og «Lavere enn landet». Tom tekst ellers |
| `NS.nivaamerke(nv, nokkel)` | som over | Det samme som merkelapp |
| `NS.merker(nokkel)` | nøkkel | Liste med merkene på tallet, eller tom tekst |
| `NS.tabellramme(tabellHtml, etikett, valg)` | tabellen, navn for skjermleser, `valg.smal` | Ramme som lar en bred tabell rulle inne i seg selv. Bruk den rundt alle tabeller. Er tabellen bredere enn rammen, settes et hint om å rulle over den (`NS.rullehint`) |
| `NS.stabeltabell(tabellHtml)` | tabellen | Gjør at hver rad blir et kort under 620 piksler: radhodet øverst og én linje per celle. Cellene må ha `data-kol` med navnet på kolonnen. Klassen `stabel-aar` gir året under radhodet, og `stabel-skjul` skjuler en celle på smal skjerm. Brukes på sammenligningen, talltabellene for kommune og fylke, og «Vis flere tall» på skolesiden |
| `NS.sammenligningsrad(o)` | `{ nokkel, periode, kolonner: [{ navn, rad, egen }] }` | Skolen ved siden av kommunen, fylket og landet for samme periode. `rad` er `[periode, celle, n]` eller `null`. `egen: true` framhever kolonnen |
| `NS.fordelingsstrek(o)` | `{ nokkel, navn, ford, verdi, punkter, domene, egen, note }` | Strek fra 10. til 90. prosentil med medianen, og skolens merke. `ford` er `[p10, p50, p90, antall]` eller `null`. `punkter: [{ navn, v, farge }]` brukes i stedet for `verdi` når flere skoler skal vises. `egen: true` merker medianen som vår beregning. Tallene står som tekst under |
| `NS.domene(verdier, luft)` | tall | `[min, maks]` med luft. Gi samme domene til streker som skal kunne sammenlignes |
| `NS.strekforklaring()` | | Forklaringen til strekene. Vis den én gang per del |
| `NS.tidsserie(o)` | `{ nokkel, serier: [{ navn, s, ref, farge }], tittel, des, enhet, tabell, n }` | Lite linjediagram med tabell under. `ref: true` tegner serien stiplet og grå (landet). `tabell: false` dropper tabellen, `n: false` dropper antallene. Uten `nokkel` må `des` oppgis |
| `NS.mestring(o)` | `{ nokkel, periode, rader: [{ navn, rad: [periode, fordeling, n] }] }` | Fordelingen på mestringsnivå: én stablet stripe per rad, rett under hverandre, og alle tallene i en tabell under. Farger: fem trinn av samme blåfarge (`.nivaa--1` til `.nivaa--5`), der 5. trinn bruker tre av dem. Rader uten fordeling tas ikke med. Tom tekst når ingen har det |
| `NS.mestringhistorikk(nokkel, serie, navn)` | nøkkel, `s` fra datafilen, «skolen» eller navnet på fylket | Tabell med fordelingen år for år, med forbehold og kilde |
| `NS.forklaringsboks(nokkel, valg)` | nøkkel, `valg.perioder` | Forklaring, hva antallet teller, forbehold, forbehold for enkeltår og kilde |
| `NS.bidragmerke(status, stor)` | status fra en bidragspost | Merket «Over forventet», «Som forventet», «Under forventet», «Ikke beregnet» eller «Finnes ikke for denne skolen» |
| `NS.BIDRAGHVA`, `NS.BIDRAGIKKE`, `NS.bidragforbehold(medKilde)` | `true` tar med kildelinjen | Hva skolebidraget er, hva det ikke kan brukes til, og boksen «Slik skal skolebidraget leses». Samme tekst på alle sidene |
| `NS.bidragsetning(status)` | status | Utdanningsdirektoratets formulering som setning |
| `NS.bidraggrunnlag(post, valg)` | bidragspost, `valg.hvem` | Grunnlaget i to avsnitt: resultatet, usikkerheten og hvorfor merket ble som det ble, og så kilde og periode i mindre skrift. Poster uten `faktisk` og `forventet` (kommune, fylke, land) får de to setningene utelatt |
| `NS.bidragfigur(post)` | bidragspost | Liten figur av tallet og usikkerheten mot null |
| `NS.bidragfordeling(rader, status)` | `[{ navn, f: [over, som, under, uten] }]`, skolens status | «Slik fordeler skolene seg». Med `status` pekes skolens gruppe ut, og et område med bare denne ene skolen får teksten «Denne skolen er den eneste her». Uten `status` pekes ingen ut |
| `NS.bidraghistorikk(historikk, bildetekst)` | `[[periode, status, v, lav, hoy, n]]` | Tabell med utfall per periode, nyeste først |

Tekstene for skolens bidrag ligger i `NS.BIDRAG` (merke og formulering per status) og `NS.BIDRAGTRINN`
(hva resultatet er og hva det er justert for, per trinngruppe). `NS.BIDRAGDES` er antall desimaler i
skolebidraget (én, som i kilden). `NS.FARGER` er fargene for inntil fire
serier eller skoler. Teksten skal aldri ha seriefargen. Fargen står i et lite merke ved siden av.

Diagrammene har ikke rødt og grønt. Over, som og under forventet er tre trinn av samme blåfarge, og
«uten tall» er skravert. Meningen står alltid som tekst.

## 7. Meldinger, venting og innhold som tegnes ved åpning

| Funksjon | Hva den gjør |
|---|---|
| `NS.melding(el, valg)` | Vennlig melding i `el`. `valg`: `tittel`, `tekst`, `sok` (standard ja), `lenker: [[href, tekst]]` |
| `NS.feil(el, feil, hva)` | Melding for en feil fra `NS.hent`. 404 gir «Vi fant ikke <hva>» med søk. Alt annet gir «Vi fikk ikke hentet tallene» med lenke for å laste siden på nytt |
| `NS.laster(el, tekst)` | «Henter tallene …» mens siden venter |
| `NS.lat(fn)` | Gir en id for innhold som først lages når det åpnes. `fn` skal gi HTML |
| `NS.side(fn)` | Melder inn sidens funksjon |
| `NS.tegnet()` | Sier fra at nytt innhold er satt inn |
| `NS.beholder()` | Elementet med `data-beholder`, ellers `main` |
| `NS.$(s, el)`, `NS.$$(s, el)` | `querySelector` og `querySelectorAll` som liste |
| `NS.esc(t)` | Tekst gjort trygg for HTML |
| `NS.id(forstavelse)` | Ny, entydig id |
| `NS.param(navn)` | Verdien i adressen, f.eks. `NS.param("id")` |

Slik brukes `NS.lat`, så tunge deler ikke tegnes før leseren åpner dem:

```js
// I en <details>: innholdet legges i elementet med klassen lat__inn.
'<details class="mer" data-lat="' + NS.lat(() => NS.tidsserie({ nokkel, serier })) + '">' +
'<summary>Utvikling og forklaring</summary><div class="mer__inn lat__inn"></div></details>'

// I en tabell: en knapp som åpner en rad under.
'<button type="button" class="detaljknapp" aria-expanded="false" aria-controls="' + id + '" data-lat="' + NS.lat(fn) + '">Utvikling</button>'
// ... og raden: '<tr class="detaljrad" id="' + id + '" hidden><td colspan="8"><div class="lat__inn"></div></td></tr>'
```

## 8. Stilklassene

Farger, skrifter og mål ligger som variabler øverst i `stil.css`. Bruk dem, ikke egne farger.

**Oppsett:** `.ramme` (sidebredde), `.smal` (smal spalte), `.seksjon`, `.seksjon--flate`, `.seksjon--mork`,
`.seksjon--tett`, `.seksjonshode`, `.sidehode`, `.rutenett` (rutenett, bredde på rutene med `--min`),
`.stabel` (avstand med `--gap`), `.rad`, `.mellom`, `.del` og `.delhode` (en hoveddel med overskrift).

**Tekst:** `.overlinje`, `.ingress`, `.dempet`, `.liten`, `.mikro`, `.tall` (tabelltall, ikke på store
enkelttall), `.ubrutt` (holder et skoleår som «2023-24» på én linje), `.sr` (bare for skjermleser),
`.prosa` (lengre tekst), `.brodsmuler`, `.pil` (pil etter lenketekst).

**Knapper og merker:** `.knapp` med `--primar`, `--sekundar`, `--tekst`, `--liten`; `.lenkeknapp`;
`.lapp` med `--merke` og `--obs`; `.nivaamerke--over/som/under`; `.bidragmerke--over/som/under/ikke_beregnet/privat`
og `--stor`; `.merknader` (listen med merker på et tall).

**Kort og bokser:** `.kort`, `.kort--flat`, `.kort--lenke`, `.kort--tonet`, `.kort__ikon`, `.kort__videre`,
`.infoboks`, `.infoboks--obs`, `.forklaringsboks`, `.nokkeltall` (store tall med ledetekst), `.lenkeliste`
(ruter med lenker, f.eks. fylker eller kommuner), `.skoleliste`, `.punkter`, `.fakta`.

**Tabeller:** `.tabellrulle` (bruk `NS.tabellramme`), `.tabell`, `.tabell--tett`, `th.h` og `td.h` (høyrestilt),
`.sumrad`, `.detaljknapp` og `.detaljrad` (rad som åpnes), `small.radmerke` (merke under navnet i en rad),
`.celle`, `.celle__v`, `.celle__n`, `.cellenote`.

**Tall på skolesiden:** `.mottabell` (skolen og landet side om side), `.under` (tall som hører under et annet), `.tomliste`, `.mestring`, `.tilbudsliste`, `.program`, `.bidraguten` (skoler uten skolebidrag), `.bidragrutenett`, `.tallkort` med `__hode`, `__navn`, `__variant`, `__verdi`, `__om`, `__kropp`, `__sml`,
`__smaa`, `__faa`; `.tallkort--tom` (tall som ikke kan vises); `.smlrad` (raden mot kommune, fylke og land);
`details.mer` og `.mer__inn` (åpnes for utvikling og forklaring); `details.flere` (flere tall).

**Diagrammer:** `.strek` med `__navn`, `__tekst` og `__punkter`; `.skala` og delene `.skala__spor`, `__spenn`, `__median`, `__prikk`, `__ende`,
`__ci`, `__null`; `.forklaring` med nøklene `.fk-prikk`, `.fk-spenn`, `.fk-strek`, `.fk-linje`;
`.tidsserie`; `.tips` (verktøytips); `.bidragkort`, `.grunnlag`, `.bidragfigur`, `.bfordeling`,
`.segstolpe` og `.seg--over/som/under/uten`.

**Skjema og valg:** `.felt`, `.felt--kompakt`, `.filter`, `.segment`, `.bryter`, `.sok`, `.sok--liten`.

**Ramme og meldinger:** `.prove`, `.topp`, `.meny`, `.bunn`, `.meldingsside`, `.laster`, `.undermeny`.

## 9. Listene: rekkefølge og eierens skoler

- `lister.html` uten tall i adressen åpner alfabetisk. Velger leseren et tall, står det høyeste først, eller det laveste
  først for tall med `lavBedre`. Adressen får `sort=alfa|ned|opp` når rekkefølgen er en annen enn den.
- Har skolene samme tall, står den med flest elever eller svar bak tallet først, så alfabetisk.
- Tall uten antall (lærertetthet) krever minst 20 elever ved skolen. Skoletabellene for kommune og fylke følger samme regel.
- Eierens skoler merkes på raden (feltet `egne` i listefilen) med `NS.egentekst()`. Skoletabellene for kommune og fylke bruker `egen`
  og samme tekst.
- Skolens bidrag, mestringsnivå, fag, programområder og SFO har ingen lister.

**Kommune- og fylkessiden**

- `utvikling(nokkel)` i `side-omraade.js` viser også tallene som hører under et annet (enkeltspørsmålene, og studieforberedende og yrkesfag
  hver for seg). De står ikke i selve tabellen. På fylkessiden står mestringsnivå der for de nasjonale prøvene. Kommunen har det aldri.
- «Fullført videregående» (Statistisk sentralbyrå) finnes bare på fylkessiden. `tekster` fra fylkesfilen, kilden, lenken og lisensen står alltid
  ved tallene, og året skrives med `periodenavn`. Områder uten tall i siste årskull er bare med i «Vis tidligere årskull».
- «Finn skole etter utdanningsprogram» (`#program`, bare på fylkessiden) leser `utdanningsprogram` i fylkesfilen. `programInn()` tegner skolene
  i `.programskoler`: alfabetisk, uten elevtall, med programområdene for hvert trinn og eierlinjen. Valget står i adressen
  (`?program=<kode>#program`). Skoler kilden ikke har opplysninger om, står for seg. Knappen i sidehodet (`programknapp()`) fører dit, også
  fra kommunesiden. Uten valg skrives delen ikke ut (`.uten-valg`).
- På smale skjermer er tabellen for hver gruppe og fordelingene lukket til leseren åpner dem.

## 10. Skolesiden

Rekkefølgen er hodet, «Skolens bidrag», «Kort oversikt», «Tallene hver for seg», «Skoler av samme type og størrelse»,
«Skoler i nærheten» og «Slik leser du tallene». Alt lages i `side-skole.js`.

**Skolens bidrag** (rekkefølgen er bestemt av eieren: det skal synes, og grunnlaget skal stå rett under)

- Ett kort per trinngruppe med tall: merket, Udirs formulering og grunnlaget. Figur, andre skoler og tidligere perioder kan åpnes. Har skolen
  bare én trinngruppe, står de åpent ved siden av på brede skjermer.
- Skoler uten skolebidrag får samme korte tekst, uansett eier og skoleslag. Bare grunnen er ulik (`UTENGRUNN`).
- Udirs samletall for private skoler ligger lukket, med «Dette er ikke skolens tall» først. Det får aldri merket fra `NS.bidragmerke`,
  bare «over snittet i landet» og lignende i liten skrift.

**Kort oversikt**

- Innledningen sier at tallene ikke er justert for hvem som går på skolen. Hele raden kan trykkes på og går til tallet lenger ned.
- Fire kolonner: tallet, skolen, landet og ordet for forskjellen. Hver rad har landets tall. Ordet står bare der usikkerheten er kjent.
- Skoler med både barne- og ungdomstrinn får to tabeller. Tall for hele grunnskolen står i den første, aldri i en egen tabell.
- Under 620 piksler blir hver rad et lite rutenett (`.mottabell`), med ordet på en egen linje.

**Tallene hver for seg**

- `undertall(nokkel)` gir tallene som hører under et annet: enkeltspørsmålene (listen `UNDER` øverst i filen), og studieforberedende og yrkesfag
  hver for seg (`rolle` og `til` i `meta.json`). De delte tallene vises bare når skolen har begge delene. «Til påbygg» står under
  «til opplæring i bedrift». Tall som står under et annet, gjentas ikke for seg selv.
- Arbeidsro har eget kort. Svarprosenten står én gang over tallene fra Elevundersøkelsen.
- Mestringsnivå står på kortet for prøven: skolen, og landet rett under. Fylket og tidligere år kan åpnes. Er fordelingen skjermet, står bare det.
- Hovedtall uten tall for skolen er samlet etter grunnen (`tomliste`), med én linje per tall som kan åpnes. Et hovedtall som hører under et annet uten tall, får sin egen linje.
- Når fritatt eller ikke deltatt ikke vises, står grunnen én gang under de to linjene.
- Fylker med bare én kommune (Oslo) vises ikke ved siden av kommunen, fordi tallene er de samme.

**Opptellingen av Elevundersøkelsen** (`opptelling(g)` i `side-skole.js`, `.opptelling`) står over tabellen i «Kort oversikt», én per gruppe. Den teller `nv` for temaene i `TEMA` på hovedtrinnet, og snur ordet når `lavBedre` er sann. Mangler alle ordene, sier den at temaene ikke kan telles.

**Fag og SFO ved skolen (eller Programområder ved skolen) og Elever og lærere** er de to delene av `om` i `meta.deler`. Den første er en ren faktaliste over SFO, fag og programområder.
For fag skrives «har elever i år», for programområder «hadde elever», med året. Skriv aldri at skolen tilbyr eller ikke har et fag. Pris og timer i SFO står alltid sammen, med «meldt inn av skolen».
«Landet» ved SFO er vår beregning, og står aldri ved prisen for 1.–3. trinn. `sfoSjekk` ber leseren spørre skolen når prisen for 1.–3. trinn er svært lav, og når heltid og deltid
har like mange timer. Programområdene står uten antall.

**Smale skjermer** (under 620 piksler når siden tegnes, funksjonen `smal`): figurer, fordelinger, lange lister og forbeholdene om skolebidraget er lukket.
Kortene viser bare kommunen, fylket og landet i raden, fordi skolens tall står rett over. Ris skole var 21 019 piksler høy på 390 pikslers bredde
før omleggingen 26.12.2026, 16 732 etter, og 16 840 etter sluttrunden samme dag (mer tekst i grunnlaget). Skal noe nytt inn, må det ikke gjøre siden lengre enn før.

## 11. Krav alle sidene må holde

- Ingen plassnummer og ingen rangering. Lister kan sorteres på ett tall om gangen, uten kolonne for plass.
- Antallet bak et tall vises sammen med tallet, og aldri når cellen ikke er et tall.
- Nivåord gjelder mot landet og hentes fra `NS.nivaaord`.
- Overskrifter i riktig rekkefølge (én `h1`), tabeller med `th` og `scope`, synlig fokus, og alt skal kunne
  brukes med tastatur.
- Sidene skal virke på 360 piksler bredde uten vannrett rulling. Brede tabeller legges i `NS.tabellramme`.
- Ukjent eller manglende id gir en vennlig melding med søk (`NS.melding`, `NS.feil`).
- Ordene «undefined», «null» og «NaN» skal aldri stå på en side. Bruk `NS.erTall` før et tall formateres,
  og `NS.celle` eller `NS.celletekst` for celler.
