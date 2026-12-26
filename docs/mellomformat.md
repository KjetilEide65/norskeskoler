# Mellomformatet og grunnmuren

Dette er det ene formatet resten av byggeløpet leser. En leser henter tall ut av en råfil og
skriver dem hit. Alt etter mellomlageret (skolesider, sammenligning, samlet vurdering) leser
bare mellomformatet og katalogen.

To moduler gjør arbeidet, og de bruker bare Pythons standardbibliotek:

- `bygg/udircsv.py` leser en lagret fil fra Udirs statistikkbank til en tabell.
- `bygg/mellom.py` skriver, leser og kontrollerer mellomformatet.

Skript i repoet kjøres med `python3 -I` og legger selv repo-roten på `sys.path`:

```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bygg import mellom, udircsv
```

## 1. Mappene

```
mellomlager/tall/<navn>.jsonl.gz     én JSON-linje per enhet, indikator, variant, periode og utvalg
mellomlager/avvist/<navn>.jsonl.gz   linjer for rader som ikke er en gyldig enhet, med feltet grunn
mellomlager/katalog/<navn>.json      én post per indikator: hva tallet er, og hva det bygger på
mellomlager/rapport/<navn>.md        dekning, avviste rader og kontroller
kontroll/fasit/<navn>.json           kontrolltall og regler som mellomlageret skal stemme med
```

`<navn>` er leserens navn: små bokstaver a–z, tall, bindestrek og understrek. Samme navn
brukes i alle fire mappene. En leser kan dele linjene på flere filer med navnet som
forstavelse fulgt av understrek, og ha én katalog, én rapport og én fasit:
`tall/sb_gs_np.jsonl.gz` og `tall/sb_gs_gsp.jsonl.gz` hører til `katalog/sb_gs.json`
(se `katalog_for()`). `mellomlager/` er ikke under versjonskontroll.

## 2. Linjen

```json
{"enhet":"974590824","ind":"gsp","variant":"10","aar":"2025-26","utvalg":"alle","v":47.1,"st":"tall","n":229,"nst":null,"lav":null,"hoy":null,"sd":null,"kilde":"sb","fil":"gspoeng_202206-202606"}
```

| Felt | Innhold |
|---|---|
| `enhet` | Organisasjonsnummer (ni siffer), `K` + kommunenummer (fire siffer), `F` + fylkesnummer (to siffer) eller `I` for landet |
| `ind` | Indikatoren: små bokstaver a–z, tall, punktum og understrek |
| `variant` | Trinn eller annen inndeling, som tekst: `5`, `10`, `1-4`, `8-10`, `vg1`, `alle`, `vg1.SFB` |
| `aar` | Perioden slik kilden skriver den: `2025-26`, `2024+2025` eller `2025` |
| `utvalg` | `alle`, eller `off` / `priv` der kilden deler aggregerte tall på eierform |
| `v` | Verdien: et tall, eller `null` |
| `st` | `tall`, `skjermet`, `tom` eller `ugyldig` |
| `n` | Antallet tallet bygger på: et heltall, eller `null` |
| `nst` | `skjermet` når selve antallet er «*» i kilden, ellers `null` |
| `lav`, `hoy` | Grensene i usikkerhetsintervallet, eller `null` |
| `sd` | Standardavviket, eller `null` |
| `kilde` | Kort kode for kilden, f.eks. `sb` for statistikkbanken |
| `fil` | Råfilen tallet er lest fra, uten `.gz` |
| `raa` | Bare når `st` er `ugyldig`: råverdien som ble forkastet |

Nøkkelen er `(enhet, ind, variant, aar, utvalg)`. Den finnes bare én gang i hele mellomlageret.

Regler skriveren håndhever:

- Alle feltene over skal være med, og ingen andre. `raa` er påkrevd når `st` er `ugyldig`,
  og forbudt ellers.
- `st` er `tall` hvis og bare hvis `v` er et tall. Ellers er `v` `null`.
- `n` er et heltall som ikke er negativt, eller `null`. Når `nst` er `skjermet`, er `n` `null`.
- Skolelinjer (enhet med ni siffer) har alltid `utvalg` `alle`.
- `aar` må ha en av de tre formene. `2025-27` og `2024+2026` avvises.
- `lav` er ikke større enn `hoy`. `sd` er ikke negativ. NaN og uendelig avvises.

Regler leseren må følge selv:

- En skole uten rad i kilden får ingen linje. En skole med rad får en linje for hver celle,
  også tomme (`st` `tom`) og skjermede (`st` `skjermet`).
- `ugyldig` brukes når en verdi forkastes etter en regel. Regelen skal stå i katalogens
  `forbehold` for indikatoren.
- Navn, kommune og fylke for en skole hentes fra skoleregisteret, ikke fra raden.
  Aggregerte rader beholder kildens koder. Gamle koder, som `F30` for Viken, beholdes.

## 3. Avviste rader

En rad som ikke er en gyldig enhet, skrives til `mellomlager/avvist/` i stedet for `tall/`.
Linjen er som i avsnitt 2, med tre forskjeller: `enhet` er kildens egen kode som tekst,
feltet `grunn` er påkrevd, og feltet `navn` (kildens navn på enheten) kan være med.

| `grunn` | Hva raden er |
|---|---|
| `sentralt` | Rad på skolenivå med kode som `964083266S` og «(SENTRALT)» i navnet. Tallene inngår i landstallet, men hører ikke til noen skole. |
| `fagrad` | Rad på nivå 0 i karakterfilen for grunnskolen. Den er lik landsraden for faget. |
| `ukjent_kode` | Rad på skolenivå med en kode som ikke er ni siffer, og uten «(SENTRALT)» i navnet. Finnes ikke i dagens filer. |

## 4. Katalogen: grunnlaget for tallet

Katalogen er der grunnlaget for hvert tall står: hvilken rapport og hvilke råfiler det kommer
fra, hvilke perioder og trinn det dekker, hva antallet betyr, og hvilke forbehold som gjelder.
Det er disse feltene, sammen med linjens `n`, `lav`, `hoy`, `st` og `aar`, nettstedet skal
bruke når det viser grunnlaget under et tall eller en vurdering. Feltene kan derfor ikke stå
tomme, og hver linje må ha en katalogpost (se `kontroller_katalog()`).

`mellomlager/katalog/<navn>.json` er en liste med én post per indikator:

```json
{
 "ind": "gsp",
 "navn": "Grunnskolepoeng",
 "maaleenhet": "poeng",
 "desimaler": 1,
 "lavBedre": false,
 "varianter": ["10"],
 "aar": ["2021-22", "2022-23", "2023-24", "2024-25", "2025-26"],
 "utvalg": ["alle"],
 "kilde": {"rapport": "Grunnskolepoeng (Udir, Statistikkbanken)", "filer": ["gspoeng_202206-202606"]},
 "n_betyr": "Antall elever tallet bygger på",
 "forbehold": ["Tall for skoler med få elever er skjermet."],
 "aar_forbehold": {"2021-22": "Tekst om brudd i tidsserien, slik kilden skriver den."}
}
```

- Alle tolv feltene skal være med, og ingen andre.
- `lavBedre` er `true`, `false` eller `null` (når ingen retning er bedre).
- `desimaler` er et heltall fra 0 til 6.
- `varianter`, `aar` og `utvalg` er lister uten gjentakelser med minst én verdi.
- `kilde.rapport` er en tekst. `kilde.filer` har minst ett filnavn.
- `n_betyr` er en tekst, eller `null` når indikatoren ikke har `n`.
- `forbehold` er en liste med tekster og kan være tom.
- `aar_forbehold` går fra periode til tekst. Perioden må stå i `aar`.

## 5. Rapporten

`mellomlager/rapport/<navn>.md` lages med `lag_rapport()`. Den har en tabell med dekningen per
indikator, variant og periode (skoler med rad, med tall, skjermet, tom, ugyldig, og linjer for
andre enheter), de avviste radene per grunn, og kontrollene leseren har kjørt med resultat.
Rapporten har ingen dato, så lik inndata gir lik tekst.

## 6. Fasiten og kontrollen

`kontroll/fasit/<navn>.json` er en liste. Hver post er et kontrolltall eller en regel.
Fasittallene skal komme fra en annen kilde enn leseren som skrev linjen.

Kontrolltall: én linje skal ha akkurat disse verdiene.

```json
{"enhet": "I", "ind": "gsp", "variant": "10", "aar": "2025-26", "utvalg": "alle",
 "v": 42.4, "n": 62633, "kilde_for_fasit": "Kontrollørens målerapport, avsnitt 13"}
```

- `enhet`, `ind`, `variant`, `aar` og `kilde_for_fasit` er påkrevd. `utvalg` er `alle` når det ikke står.
- Feltene `v`, `n`, `st`, `nst`, `lav`, `hoy` og `sd` sammenlignes når de står i posten.
  Minst ett må stå der. `null` betyr at linjen skal ha `null`. Et felt som ikke står, kontrolleres ikke.
- `toleranse` er tillatt forskjell for tall. Uten den må tallene være like (forskjell høyst 0,000000001).

Regel: summen av skolene, pluss de avviste radene som inngår i landstallet, er lik landstallet.

```json
{"type": "sum_skoler_lik_land", "ind": "elever", "variant": "*", "aar": "*", "felt": "v",
 "kilde_for_fasit": "Kontrollørens målerapport, avsnitt 6"}
```

| Felt | Betydning |
|---|---|
| `felt` | `v` eller `n`: hvilket felt som summeres. Påkrevd. |
| `variant`, `aar` | En verdi, en liste, eller `*` for alle som landet har linje for. Påkrevd. |
| `utvalg` | Utvalget på landslinjen. `alle` når det ikke står. |
| `avvist_grunner` | Hvilke grunner i `avvist/` som regnes med. `["sentralt"]` når det ikke står. |
| `skjermet` | `feil` (standard): en skjermet skole er et avvik. `nedre_grense`: summen skal da være mindre enn eller lik landstallet. |
| `toleranse` | Tillatt forskjell. 0 når det ikke står. |

Summen regnes med desimaltall, ikke flyttall.

```
python3 -I kontroll/sjekk_fasit.py [--fasit <mappe>] [--mellomlager <mappe>] [--vis]
```

Skriptet melder hvert avvik på egen linje og går ut med 0 når alt stemmer, 1 ved avvik og 2
når det ikke er noe å kontrollere (ingen fasit eller ingen linjer). Ugyldige linjer i
mellomlageret, samme nøkkel i to filer og feil i fasiten regnes som avvik. `--vis` skriver også
kontrollene som stemmer. Fra Python: `sjekk_fasit.sjekk(fasitmappe, mellomlager) -> (avvik, telling)`.

## 7. `bygg/udircsv.py`

Formatet på råfilene: UTF-16LE uten BOM, første linje `sep=<tab>`, så hodelinje og én linje per
rad, tabulator mellom feltene, ingen anførselstegn, linjeskift LF. Kolonner uten punktum i
navnet er nøkkelkolonner. Kolonner med punktum er verdikolonner. De som slutter på `.Brudd`,
er fritekst om brudd i tidsserien for kolonnen med samme navn uten endelsen.

```python
les_tabell(sti) -> Tabell                  # leser en gzip-fil fra raadata/
tolk_tabell(data: bytes, navn="") -> Tabell  # det samme fra utpakkede byte
tolk_celle(raa, brudd=False) -> Celle      # Celle(status, verdi, raa)
tolk_enhet(nivaa, kode, navn="", har_kommunenivaa=True, fylkekode=None, kommunekode=None) -> Enhet
del_kolonnenavn(navn) -> tuple             # navnet delt i deler
csv_filer(mappe) -> (csv, andre)           # stiene i en råmappe, delt etter manifestet
roykprove(stier, ut=sys.stdout) -> int     # leser alle og skriver en tabell; gir antall filer som stoppet
```

**`Tabell`**

| Navn | Innhold |
|---|---|
| `navn` | Filnavnet uten `.gz`. Brukes som `fil` i linjene. |
| `nokkelkolonner`, `gruppekolonner` | Kolonnene uten punktum, og de av dem som deler radene i grupper |
| `har_kommunenivaa` | Sann når filen har kolonnen `Kommunekode` |
| `kolonner`, `verdikolonner`, `bruddkolonner` | `Kolonne(navn, deler)` i filens rekkefølge |
| `rader` | Sammenslåtte rader for skoler, kommuner, fylker og landet |
| `avvist` | Sammenslåtte rader som ikke er en gyldig enhet |
| `antall_rader`, `antall_avviste_rader` | Datarader i filen før sammenslåing |
| `har(navn) -> bool` | Om filen har en kolonne med nøyaktig dette navnet |
| `kolonne(navn) -> Kolonne` | Kolonnen med nøyaktig dette navnet, ellers `ManglerKolonne` |
| `finn(monster, brudd=False) -> [(Kolonne, re.Match)]` | Kolonnene der HELE navnet treffer det regulære uttrykket |
| `brudd_for(kolonne) -> Kolonne \| None` | Bruddkolonnen til en verdikolonne |
| `rad(enhet, **gruppe) -> Rad \| None` | Raden for en enhet, f.eks. `rad("I")` eller `rad("974590824", Vurderingsfagkode="ENG0030")` |
| `statistikk() -> dict` | Rader, enheter, avviste, celler per status, sammenslåing |

**`Rad`**: `enhet` (mellomformatets enhet, eller kildens kode når raden er avvist), `type`
(`skole`, `kommune`, `fylke`, `land` eller `avvist`), `grunn`, `gruppe` (ordbok, tom i de
fleste filer), `navn` (bare til rapporter), `linjer` (linjenumrene i filen). `rad[kolonne]`
gir cellen, der `kolonne` er et navn eller en `Kolonne`. `rad.celler()` gir alle som
`(Kolonne, Celle)`.

**`Celle(status, verdi, raa)`**

| Råtekst | `status` | `verdi` |
|---|---|---|
| `475`, `634 674` | `tall` | `int` |
| `47,1`, `2 178,53`, `-  0,5` | `tall` | `float` |
| `*` | `skjermet` | `None` |
| tom | `tom` | `None` |
| tekst i en `.Brudd`-kolonne | `tekst` | teksten |

Tusenskillet kan være vanlig, hardt eller smalt hardt mellomrom. Alt annet i en verdikolonne,
også desimalpunktum og mellomrom i endene, stopper lesingen med `Cellefeil`.

**`Kolonne(navn, deler)`**: `navn` er nøyaktig som i filen. `deler` er navnet delt på punktum.
Punktum foran mellomrom, bindestrek eller sluttparentes, og punktum sist i navnet, er ikke
skille. Delene har ikke mellomrom i endene.

```
Elever ved skolen.2025-26.Alle eierformer.1.-4. årstrinn.1. årstrinn.Alle kjønn.Antall
-> ("Elever ved skolen", "2025-26", "Alle eierformer", "1.-4. årstrinn", "1. årstrinn", "Alle kjønn", "Antall")
```

`kolonne.brudd` er sann for bruddkolonner, og `kolonne.gjelder` er navnet på kolonnen teksten
gjelder.

**Enheten på raden.** `Organisasjonsnummer` bærer radens egen kode på alle nivåer, og
`EnhetNivaa` sier hvilket nivå raden har:

| Fil | 0 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|
| Med kolonnen `Kommunekode` (grunnskole) | fagrad | landet `I` | fylke | kommune | skole |
| Uten (videregående) | | landet `I` | fylke | skole | |

Koden må ha formen nivået krever, ellers stopper lesingen. Unntaket er skolenivået, der en
kode som ikke er ni siffer, gir en avvist rad (avsnitt 3).

**Sammenslåing.** Samme enhet kan stå på flere rader, for eksempel én per fylke eller kommune
skolen har hørt til. Radene slås sammen per kolonne: like verdier gir verdien, tom og verdi gir
verdien, og to ulike verdier som ikke er tomme, stopper lesingen med `Konflikt`. «*» og et
tall er en konflikt. Regelen gjelder også bruddkolonnene.

**Grupper.** I karakterfilene har samme skole én rad per fag. Der slås radene sammen per enhet
og gruppe (`Vurderingsfagkode`, og `FagNivaa` i videregående). `rad.gruppe` sier hvilken
gruppe raden gjelder. I filer uten gruppekolonner er `rad.gruppe` tom.

**Kolonner som mangler.** Leseren antar ingenting om hvilke tall en fil har. `kolonne()` og
`rad[...]` gir `ManglerKolonne` for en kolonne som ikke finnes, aldri en tom celle. Om en
manglende kolonne betyr 0 eller «finnes ikke», står i oppsettet for filen. Spør med `har()`
eller bruk `finn()`.

**Feilklasser**, alle under `UdirCsvFeil`: `Formatfeil` (ikke UTF-16LE, mangler `sep=`-linjen,
ukjent nøkkelkolonne, dobbelt kolonnenavn, feil bredde på en rad, nivå som ikke passer med
koden), `Cellefeil`, `ManglerKolonne` og `Konflikt` (med `enhet`, `gruppe`, `kolonne`,
`verdier`, `linjer` og `alle`).

## 8. `bygg/mellom.py`

`rot` er mappen mellomlageret ligger i. Uten `rot` brukes `mellomlager/` i repoet. Alle feil
kommer som `MellomFeil`.

```python
# Linjer
lag_linje(enhet, ind, variant, aar, fil, verdi, n=None, lav=None, hoy=None, sd=None,
          utvalg="alle", kilde="sb", grunn=None, navn=None) -> dict
gjor_ugyldig(linje, raa) -> dict           # kopi med st «ugyldig», v null og råverdien i raa
gjor_avvist(linje, grunn, navn=None) -> dict
feil_i_linje(linje, avvist=False) -> list  # alle regelbrudd som tekster; tom liste er gyldig
valider_linje(linje, avvist=False)         # MellomFeil ved regelbrudd
nokkel(linje) -> tuple                     # (enhet, ind, variant, aar, utvalg)
er_orgnr(enhet) -> bool
gyldig_aar(aar) -> bool

# Filer med linjer
skriv_tall(navn, linjer, rot=None) -> Path
les_tall(sti, valider=True)                # generator over linjene
skriv_avvist(navn, linjer, rot=None) -> Path
les_avvist(sti, valider=True)
tallfiler(rot=None) -> list                # stiene i tall/, sortert
avvistfiler(rot=None) -> list
kontroller_unike_nokler(rot=None, stopp=True) -> list   # [(nøkkel, [filnavn])]

# Katalog
feil_i_katalogpost(post) -> list
skriv_katalog(navn, poster, rot=None) -> Path
les_katalog(sti, valider=True) -> list
katalog_for(navn, rot=None) -> str | None  # katalogen som gjelder tall/<navn>.jsonl.gz
kontroller_katalog(rot=None) -> list       # avvik som tekster; tom liste er i orden

# Rapport
dekning(linjer) -> dict                    # (ind, variant, aar) -> {rad, tall, skjermet, tom, ugyldig, andre}
lag_rapport(navn, linjer, avviste=(), kontroller=(), merknader=()) -> str
skriv_rapport(navn, tekst, rot=None) -> Path
```

- `lag_linje()` tar celler fra `udircsv`, rene tall eller `None`. `verdi`: tall gir `v` og `st`
  `tall`, skjermet gir `st` `skjermet`, tom eller `None` gir `st` `tom`. `n`: heltall gir `n`,
  skjermet gir `nst` `skjermet`, og et antall som ikke er et heltall, stopper. `lav`, `hoy` og
  `sd`: tall gir tallet, alt annet `null`. Med `grunn` blir det en linje for `avvist/`.
- `skriv_tall()` og `skriv_avvist()` validerer hver linje, nekter samme nøkkel to ganger,
  sorterer på nøkkelen og skriver slik at lik inndata gir like byte. Filen byttes inn til
  slutt, så en stoppet skriving lar den gamle filen ligge urørt.
- `kontroller_unike_nokler()` kontrollerer at ingen nøkkel står i to ulike filer i `tall/`.
  Med `stopp=True` kommer `MellomFeil` når den finner noen.
- `katalog_for()` gir katalogen med samme navn som tallfilen når den finnes, ellers katalogen
  med det lengste navnet som tallfilens navn begynner med, fulgt av understrek.
- `kontroller_katalog()` kontrollerer hver tallfil mot katalogen `katalog_for()` gir: at
  indikatoren har en post, at linjens variant, periode, utvalg og råfil står i posten, at
  posten ikke oppgir varianter eller perioder uten linjer (regnet samlet over tallfilene som
  deler katalogen), og at en indikator bare står i én katalog.
- `lag_rapport()`: `kontroller` er en liste med `(kontroll, resultat, detaljer)`.

```
python3 -I bygg/mellom.py [mellomlager-mappe]
```

validerer alle linjene, kontrollerer nøklene på tvers av filer og katalogen mot linjene. Den
går ut med 0 når alt er i orden, 1 ved avvik og 2 når mappen mangler.

## 9. Brukseksempel

En hel leser for grunnskolepoeng. Den skriver til `mellomlager/` i repoet.

```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bygg import mellom, udircsv

NAVN = "sb_gsp"
tabell = udircsv.les_tabell(udircsv.ROT / "raadata/statistikkbank/grunnskole/gspoeng_202206-202606.gz")

tall, avvist, aar_sett, aar_forbehold = [], [], [], {}
funn = tabell.finn(r"(?P<aar>\d{4}-\d{2})\.Alle eierformer\.Alle kjønn\.Grunnskolepoeng")
if not funn:
    raise SystemExit("fant ingen kolonner med grunnskolepoeng")
for kolonne, treff in funn:
    aar = treff["aar"]
    aar_sett.append(aar)
    antall = tabell.kolonne(f"{aar}.Alle eierformer.Alle kjønn.Antall elever")
    brudd = tabell.brudd_for(kolonne)
    if brudd and tabell.rad("I")[brudd].status == "tekst":
        aar_forbehold[aar] = tabell.rad("I")[brudd].verdi
    for rad in tabell.rader + tabell.avvist:
        linje = mellom.lag_linje(rad.enhet, "gsp", "10", aar, tabell.navn, rad[kolonne], n=rad[antall],
                                 grunn=rad.grunn, navn=rad.navn if rad.grunn else None)
        (avvist if rad.grunn else tall).append(linje)

mellom.skriv_tall(NAVN, tall)
if avvist:
    mellom.skriv_avvist(NAVN, avvist)
mellom.skriv_katalog(NAVN, [{
    "ind": "gsp", "navn": "Grunnskolepoeng", "maaleenhet": "poeng", "desimaler": 1, "lavBedre": False,
    "varianter": ["10"], "aar": aar_sett, "utvalg": ["alle"],
    "kilde": {"rapport": "Grunnskolepoeng (Udir, Statistikkbanken)", "filer": [tabell.navn]},
    "n_betyr": "Antall elever tallet bygger på",
    "forbehold": ["Tall for skoler med få elever er skjermet."],
    "aar_forbehold": aar_forbehold,
}])
s = tabell.statistikk()
rapport = mellom.lag_rapport(NAVN, tall, avvist, kontroller=[
    ("Sammenslåing av doble rader", "ok", f"{s['rader']} rader ble {s['sammenslaatte_rader']}, 0 konflikter"),
])
mellom.skriv_rapport(NAVN, rapport)
```

Etterpå:

```
python3 -I bygg/mellom.py            # linjer, nøkler på tvers og katalog
python3 -I kontroll/sjekk_fasit.py   # mot kontroll/fasit/*.json
```

## 10. Tester og røykprøve

```
python3 -I kontroll/test_udircsv.py
python3 -I kontroll/test_mellom.py
python3 -I bygg/udircsv.py              # leser alle lagrede CSV-filer i begge råmappene
python3 -I bygg/udircsv.py <fil> ...    # leser bare disse
```

Testene bruker små, konstruerte filer i `kontroll/testdata/`. De lages av
`kontroll/testdata/lag_testdata.py`, og alt i dem er oppdiktet. Røykprøven hopper over
filene manifestet ikke fører som CSV, og viser for hver fil rader, enheter etter sammenslåing,
avviste rader, celler per status og konflikter.

## Tillegg etter kontrollen av leserne (25.12.2026)

Disse reglene gjelder for alle lesere og for bygget som bruker mellomlageret.

**Tom celle som betyr 0.** `st` «tom» betyr at cellen er tom i kilden. Én leser kan likevel skrive `v` 0 med `st` «tall» der råcellen er tom eller kolonnen mangler, når 0 er bevist av andre tall for samme enhet og år (delene summerer til helheten). Leseren stopper når beviset ikke holder, og katalogen og rapporten sier hvor mange linjer det gjelder. Det brukes i dag for elever per trinn og utfall for overgang i videregående.
For grunnskolen er regelen lagt til bygget i stedet: i indikatorene `elever` (per trinn), `laerere.uten_godkjent` og `laerere.studiepoeng.*` skriver kilden aldri 0. En linje med `st` «tom» betyr der 0 når enheten har tall for helheten samme år (`elever` variant «alle», eller `n` som er et tall). Bygget viser da 0 for kommuner og fylker. For skoler vises «Skolen har ikke trinnet» (`"g"`), unntatt når skolen har et tall eller et skjermet tall for trinnet samme periode.

**Skjermet verdi og antall.** Når verdien er skjermet, brukes og vises `n` aldri, uansett om feltet er fylt ut. En rad med tom verdi og «*» i antallet regnes som skjermet.

**Avviste linjer.** I tillegg til «sentralt», «fagrad» og «ukjent_kode» finnes grunnene «utland_skole» (skoler med U-nummer) og «utland_samlerad» (kildens samlerader for utlandet, med kodene U, 25 og 2599). I `mellomlager_tillegg/` finnes også «sfo_uten_skole»: SFO-er med eget organisasjonsnummer som verken kilden eller registeret knytter til en skole.

**Flere mellomlagre.** Et nytt uttrekk kan ligge i en egen mappe ved siden av `mellomlager/`, med samme form (`tall/`, `katalog/`). Bygget leser mappene som står i `TILLEGG` i `bygg/bygg_data.py`, i dag `mellomlager_tillegg/`, `mellomlager_sporsmal/` og `mellomlager_ssb/`. `kontroll/sjekk_data.py` har sin egen liste. Ingen indikator kan stå i to kataloger.

**Enkeltspørsmål.** `mellomlager_sporsmal/` har fire enkeltspørsmål fra Elevundersøkelsen i samme form som de andre tallene der (`bygg/les_eu_sporsmal.py`). `inngaarI` i `oppsett/indikatorer.json` sier hvilket tall spørsmålet inngår i, og hvor mange spørsmål det tallet bygger på.

**Statistisk sentralbyrå.** I `mellomlager_ssb/` (`bygg/les_ssb.py`) er `aar` året elevene begynte på videregående, for eksempel `2019`. Det er SSBs `2019-2025`. Enhetene er `I` og `F` med SSBs fylkeskode, som følger fylkene til og med 2019 (`F01`, `F04` …). De passer derfor ikke med fylkeskodene i de andre linjene. Mappen `visning/` har koblingen til dagens fylker, navn på årskullene, og kilde og lisens. Bygget krever at koblingen dekker nøyaktig kodene i linjene.

**Tekstene i katalogene** er skrevet for den som bygger, og vises ikke på nettstedet. Endres en tekst i en katalog, stopper bygget til den er vurdert i `oppsett/tekster.json`.

**Koder for kommune og fylke.** Linjer for kommuner og fylker har koden kilden brukte det året. Bygget sammenligner skole, kommune og fylke innen samme år, og flytter gamle koder til dagens bare der registeret sier at flyttingen er én-til-én.

**Registeret.** `mellomlager/register/skoler.json`, `kommuner.json` og `fylker.json` skrives av `bygg/les_register.py`. Formen står øverst i den filen. Registerets felt for elevtall og trinn brukes ikke til å avgjøre størrelse eller trinn (se `docs/beslutninger.md` punkt 3).
