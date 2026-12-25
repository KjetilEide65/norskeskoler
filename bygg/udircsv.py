"""Leser en lagret fil fra Udirs statistikkbank (gzip) til en tabell.

Formatet, slik det er sett i alle de 50 lagrede CSV-svarene:
- UTF-16LE uten BOM. Første linje er «sep=<tab>», så en hodelinje, så én linje per rad.
- Tabulator skiller feltene. Ingen anførselstegn. Linjeskift er LF (CRLF og BOM tåles).
- Tall er tekst med desimalkomma og mellomrom som tusenskille: «634 674», «47,1»,
  «2 178,53». Negative tall har minus og mellomrom foran: «-  0,5».
- «*» betyr skjermet. Tom celle betyr ingen data.
- Kolonner med punktum i navnet er verdikolonner. De som slutter på «.Brudd», er fritekst
  om brudd i tidsserien for kolonnen med samme navn uten endelsen.
- Kolonner uten punktum er nøkkelkolonner. EnhetNivaa sier hvilket nivå raden har, og
  Organisasjonsnummer bærer radens egen kode på alle nivåer («I», fylkesnummer,
  kommunenummer eller organisasjonsnummer).

Leseren antar ingenting om hvilke tall en fil inneholder. Den finner kolonner på navn, aldri
på plass, og den stopper med en klar feil på alt den ikke kjenner igjen: en ukjent celle, en
ukjent nøkkelkolonne, en rad med feil bredde, et nivå som ikke passer med koden, eller to
ulike verdier for samme enhet og kolonne.

Bruk:
    from bygg import udircsv
    tabell = udircsv.les_tabell("raadata/statistikkbank/grunnskole/gspoeng_202206-202606.gz")
    for kolonne, treff in tabell.finn(r"(?P<aar>\\d{4}-\\d{2})\\.Alle eierformer\\.Alle kjønn\\.Grunnskolepoeng"):
        for rad in tabell.rader:
            celle = rad[kolonne]          # Celle(status, verdi, raa)

Røykprøve mot alle lagrede CSV-filer (ingen nettkall):
    python3 -I bygg/udircsv.py
"""
from __future__ import annotations

import gzip
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import NamedTuple

ROT = Path(__file__).resolve().parent.parent
RAADATAMAPPER = (
    ROT / "raadata" / "statistikkbank" / "grunnskole",
    ROT / "raadata" / "statistikkbank" / "videregaende",
)

# Cellestatus
TALL = "tall"
SKJERMET = "skjermet"
TOM = "tom"
TEKST = "tekst"
STATUSER = (TALL, SKJERMET, TOM, TEKST)

# Enhetstype
SKOLE = "skole"
KOMMUNE = "kommune"
FYLKE = "fylke"
LAND = "land"
AVVIST = "avvist"
ENHETSTYPER = (SKOLE, KOMMUNE, FYLKE, LAND)

# Grunner til at en rad er avvist
SENTRALT = "sentralt"        # skolenivå, koden er ikke ni siffer og navnet har «(SENTRALT)»
FAGRAD = "fagrad"            # EnhetNivaa 0: fagets egen rad i karakterfilene (lik landsraden)
UKJENT_KODE = "ukjent_kode"  # skolenivå, koden er ikke ni siffer og navnet har ikke «(SENTRALT)»

# Nøkkelkolonner leseren kjenner. En kolonne uten punktum som ikke står her, stopper lesingen.
ENHETSKOLONNER = (
    "EnhetNivaa", "Nasjonaltkode", "Fylkekode", "Kommunekode", "Organisasjonsnummer",
    "Nasjonalt", "Fylke", "Kommune", "EnhetNavn",
)
# Kolonner som deler radene i grupper i tillegg til enheten. Samme skole har én rad per fag i
# karakterfilene, og de radene skal ikke slås sammen.
GRUPPEKOLONNER = ("FagNivaa", "Vurderingsfagkode")
# Navn som følger en gruppekolonne. Leses ikke.
ANDRE_NOKKELKOLONNER = ("Vurderingsfagnavn",)
PAAKREVDE_KOLONNER = ("EnhetNivaa", "Organisasjonsnummer")

_MELLOMROM = " \u00a0\u202f"   # vanlig, hardt og smalt hardt mellomrom
_TALLFORM = re.compile(
    r"(?P<minus>[-\u2212][" + _MELLOMROM + r"]*)?"
    r"(?P<hel>\d{1,3}(?:[" + _MELLOMROM + r"]\d{3})+|\d+)"
    r"(?:,(?P<des>\d+))?"
)
_FJERN_MELLOMROM = str.maketrans("", "", _MELLOMROM)
# Et punktum skiller to deler av et kolonnenavn, unntatt når det står foran mellomrom,
# bindestrek eller sluttparentes, eller sist i navnet. Da hører det til teksten:
# «1.-4. årstrinn», «8. årstrinn», «Norsk 1.-7. tr. - Oppfyller krav (minst 30 stp.)».
_DELESKILLE = re.compile(r"\.(?![ \-)]|$)")


class UdirCsvFeil(Exception):
    """Felles for alt leseren stopper på."""


class Formatfeil(UdirCsvFeil):
    """Filen har ikke formatet leseren kjenner."""


class Cellefeil(UdirCsvFeil):
    """En celle har en form leseren ikke kjenner igjen."""


class ManglerKolonne(UdirCsvFeil):
    """Det er spurt etter en kolonne som ikke finnes i filen."""


class Konflikt(UdirCsvFeil):
    """To rader for samme enhet har ulike, ikke-tomme verdier i samme kolonne.

    Feltene gjelder den første konflikten: enhet, gruppe, kolonne, verdier (de to råtekstene)
    og linjer (linjenumrene i filen). Listen alle har én post per konflikt i filen.
    """

    def __init__(self, fil, alle):
        self.fil = fil
        self.alle = list(alle)
        forste = self.alle[0]
        self.enhet = forste["enhet"]
        self.gruppe = forste["gruppe"]
        self.kolonne = forste["kolonne"]
        self.verdier = forste["verdier"]
        self.linjer = forste["linjer"]
        gruppe = f" ({', '.join(f'{k}={v}' for k, v in self.gruppe.items())})" if self.gruppe else ""
        super().__init__(
            f"{fil}: enhet {self.enhet}{gruppe} har to ulike verdier i kolonnen «{self.kolonne}»: "
            f"{self.verdier[0]!r} på linje {self.linjer[0]} og {self.verdier[1]!r} på linje {self.linjer[1]}. "
            f"Konflikter i filen i alt: {len(self.alle)}."
        )

    def __reduce__(self):
        # Feilen må kunne sendes fra en arbeidsprosess (ProcessPoolExecutor). Uten denne lager
        # pickle den på nytt fra meldingen alene, og da stopper det med TypeError fordi «alle» mangler.
        return (type(self), (self.fil, self.alle))


class Celle(NamedTuple):
    """Én celle: status (tall, skjermet, tom eller tekst), tolket verdi og råteksten fra filen."""
    status: str
    verdi: object
    raa: str


class Kolonne(NamedTuple):
    """En kolonne med punktum i navnet: navnet slik filen skriver det, og navnet delt i deler."""
    navn: str
    deler: tuple

    @property
    def brudd(self):
        """Sann for fritekstkolonnene som slutter på «.Brudd»."""
        return self.navn.endswith(".Brudd")

    @property
    def gjelder(self):
        """For en bruddkolonne: navnet på kolonnen teksten gjelder. Ellers kolonnens eget navn."""
        return self.navn[: -len(".Brudd")] if self.brudd else self.navn


class Enhet(NamedTuple):
    """Radens enhet. kode er mellomformatets enhet (organisasjonsnummer, K…, F… eller I) når
    type er skole, kommune, fylke eller land. For type «avvist» er kode kildens egen kode,
    og grunn sier hvorfor raden er avvist."""
    kode: str
    type: str
    grunn: str | None


_TOM_CELLE = Celle(TOM, None, "")


def del_kolonnenavn(navn):
    """Deler et kolonnenavn på punktum og gir delene uten mellomrom i endene.

    Punktum foran mellomrom, bindestrek eller sluttparentes, og punktum sist i navnet, er
    ikke skille. Slik holder «1.-4. årstrinn» og «(minst 30 stp.)» seg hele. Regelen er
    prøvd mot alle kolonnenavn i de lagrede filene. Er du i tvil, bruk Tabell.finn() og
    match hele navnet mot et regulært uttrykk.
    """
    return tuple(d.strip() for d in _DELESKILLE.split(navn))


def tolk_celle(raa, brudd=False):
    """Tolker råteksten i en celle til Celle(status, verdi, raa).

    Verdikolonner: «» gir tom, «*» gir skjermet, og et tall gir status tall med verdi som
    int (uten desimaler) eller float (med desimalkomma). Alt annet gir Cellefeil.
    Bruddkolonner (brudd=True): «» gir tom, ellers status tekst med teksten som verdi.
    """
    if raa == "":
        return _TOM_CELLE
    if brudd:
        tekst = raa.strip()
        return Celle(TEKST, tekst, raa) if tekst else Celle(TOM, None, raa)
    if raa == "*":
        return Celle(SKJERMET, None, raa)
    treff = _TALLFORM.fullmatch(raa)
    if treff is None:
        raise Cellefeil(f"kjenner ikke igjen cellen {raa!r} (ventet tall, «*» eller tom)")
    hel = treff["hel"].translate(_FJERN_MELLOMROM)
    verdi = int(hel) if treff["des"] is None else float(f"{hel}.{treff['des']}")
    if treff["minus"] and verdi != 0:
        verdi = -verdi
    return Celle(TALL, verdi, raa)


def tolk_enhet(nivaa, kode, navn="", har_kommunenivaa=True, fylkekode=None, kommunekode=None):
    """Gir radens enhet i mellomformatets form, eller «avvist» med grunn.

    nivaa er EnhetNivaa og kode er Organisasjonsnummer-kolonnen. I filer med kolonnen
    Kommunekode er nivåene 1 landet, 2 fylke, 3 kommune og 4 skole. I filer uten (videregående)
    er de 1 landet, 2 fylke og 3 skole. Nivå 0 er fagets egen rad i karakterfilene.
    Koden må ha formen nivået krever, ellers stopper lesingen med Formatfeil. Unntaket er
    skolenivået: en kode som ikke er ni siffer, gir en avvist enhet («sentralt» når navnet
    har «(SENTRALT)», ellers «ukjent_kode»).
    """
    typer = {"1": LAND, "2": FYLKE, "3": KOMMUNE, "4": SKOLE} if har_kommunenivaa else {"1": LAND, "2": FYLKE, "3": SKOLE}
    if nivaa == "0":
        return Enhet(kode, AVVIST, FAGRAD)
    if nivaa not in typer:
        raise Formatfeil(f"ukjent EnhetNivaa {nivaa!r} (kode {kode!r})")
    type_ = typer[nivaa]
    if type_ == LAND:
        if kode != "I":
            raise Formatfeil(f"landsraden (EnhetNivaa {nivaa}) har koden {kode!r}, ventet «I»")
        return Enhet("I", LAND, None)
    if type_ == FYLKE:
        if not re.fullmatch(r"\d{2}", kode):
            raise Formatfeil(f"fylkesraden (EnhetNivaa {nivaa}) har koden {kode!r}, ventet to siffer")
        if fylkekode is not None and fylkekode != kode:
            raise Formatfeil(f"fylkesraden har koden {kode!r}, men Fylkekode er {fylkekode!r}")
        return Enhet("F" + kode, FYLKE, None)
    if type_ == KOMMUNE:
        if not re.fullmatch(r"\d{4}", kode):
            raise Formatfeil(f"kommuneraden (EnhetNivaa {nivaa}) har koden {kode!r}, ventet fire siffer")
        if kommunekode is not None and kommunekode != kode:
            raise Formatfeil(f"kommuneraden har koden {kode!r}, men Kommunekode er {kommunekode!r}")
        return Enhet("K" + kode, KOMMUNE, None)
    if re.fullmatch(r"\d{9}", kode):
        return Enhet(kode, SKOLE, None)
    if kode == "" or kode != kode.strip() or re.fullmatch(r"I|Alle|\d{1,8}", kode):
        raise Formatfeil(f"skoleraden (EnhetNivaa {nivaa}) har koden {kode!r}, som ikke kan være en skole eller en sentral enhet")
    return Enhet(kode, AVVIST, SENTRALT if "(SENTRALT)" in navn else UKJENT_KODE)


class Rad:
    """Én enhet (og gruppe) etter sammenslåing av radene i filen.

    enhet   mellomformatets enhet, eller kildens kode når raden er avvist
    type    skole, kommune, fylke, land eller avvist
    grunn   hvorfor raden er avvist, ellers None
    gruppe  verdiene i gruppekolonnene, f.eks. {"Vurderingsfagkode": "ENG0030"}. Tom i de fleste filer.
    navn    EnhetNavn fra første rad, uten mellomrom i endene. Bare til rapporter;
            navn, kommune og fylke for en skole hentes fra skoleregisteret.
    linjer  linjenumrene i filen radene kom fra
    Cellen i en kolonne hentes med rad[kolonne] eller rad.celle(kolonne), der kolonne er
    et kolonnenavn eller en Kolonne. En kolonne som ikke finnes i filen, gir ManglerKolonne.
    """
    __slots__ = ("enhet", "type", "grunn", "gruppe", "navn", "linjer", "_celler", "_tabell")

    def __init__(self, enhet, gruppe, navn, linjer, celler, tabell):
        self.enhet = enhet.kode
        self.type = enhet.type
        self.grunn = enhet.grunn
        self.gruppe = gruppe
        self.navn = navn
        self.linjer = linjer
        self._celler = celler
        self._tabell = tabell

    def celle(self, kolonne):
        return self._celler[self._tabell._plass(kolonne)]

    __getitem__ = celle

    def celler(self):
        """Alle cellene som (Kolonne, Celle), i filens kolonnerekkefølge."""
        return list(zip(self._tabell.kolonner, self._celler))

    def __repr__(self):
        return f"Rad({self.enhet!r}, {self.type}, gruppe={self.gruppe!r}, linjer={self.linjer!r})"


class Tabell:
    """En lest fil.

    navn            filnavnet uten «.gz»
    nokkelkolonner  kolonnene uten punktum, i filens rekkefølge
    gruppekolonner  de av dem som deler radene i grupper (f.eks. Vurderingsfagkode)
    har_kommunenivaa  sann når filen har kolonnen Kommunekode (da er nivå 3 kommune og 4 skole)
    kolonner        alle kolonner med punktum, som Kolonne(navn, deler), i filens rekkefølge
    verdikolonner   de av dem som ikke er bruddkolonner
    bruddkolonner   de som slutter på «.Brudd»
    rader           sammenslåtte rader for skoler, kommuner, fylker og landet
    avvist          sammenslåtte rader som ikke er en gyldig enhet, med grunn
    antall_rader    datarader i filen før sammenslåing
    antall_avviste_rader  de av dem som er avvist
    """

    def __init__(self, navn):
        self.navn = navn
        self.nokkelkolonner = ()
        self.gruppekolonner = ()
        self.har_kommunenivaa = False
        self.kolonner = ()
        self.verdikolonner = ()
        self.bruddkolonner = ()
        self.rader = []
        self.avvist = []
        self.antall_rader = 0
        self.antall_avviste_rader = 0
        self._indeks = {}
        self._celler_raa = Counter()
        self._lik = 0
        self._utfylt = 0

    def har(self, navn):
        """Sann når filen har en kolonne med nøyaktig dette navnet."""
        return navn in self._indeks

    def kolonne(self, navn):
        """Kolonnen med nøyaktig dette navnet. Finnes den ikke, kommer ManglerKolonne.

        En kolonne som mangler, kan bety 0 eller «finnes ikke». Det avgjør oppsettet for
        filen, ikke leseren. Spør derfor med har() før du slår opp en kolonne som kan mangle.
        """
        return self.kolonner[self._plass(navn)]

    def brudd_for(self, kolonne):
        """Bruddkolonnen som hører til en verdikolonne, eller None når filen ikke har den."""
        navn = (kolonne.navn if isinstance(kolonne, Kolonne) else kolonne) + ".Brudd"
        return self.kolonner[self._indeks[navn]] if navn in self._indeks else None

    def finn(self, monster, brudd=False):
        """Kolonnene der HELE navnet treffer det regulære uttrykket, som (Kolonne, treff).

        monster er en tekst eller et kompilert uttrykk. Navngitte grupper hentes fra treffet:
        treff["aar"]. Uten brudd=True letes det bare i verdikolonnene, med brudd=True bare i
        bruddkolonnene. Rekkefølgen er filens.
        """
        uttrykk = re.compile(monster) if isinstance(monster, str) else monster
        funn = []
        for kolonne in (self.bruddkolonner if brudd else self.verdikolonner):
            treff = uttrykk.fullmatch(kolonne.navn)
            if treff is not None:
                funn.append((kolonne, treff))
        return funn

    def rad(self, enhet, **gruppe):
        """Raden for en enhet (og gruppe), eller None. Leter også blant de avviste."""
        for rad in self.rader + self.avvist:
            if rad.enhet == enhet and all(rad.gruppe.get(k) == v for k, v in gruppe.items()):
                return rad
        return None

    def statistikk(self):
        """Nøkkeltall for filen: rader, enheter, avviste, celler per status og sammenslåing."""
        enheter = {t: len({r.enhet for r in self.rader if r.type == t}) for t in ENHETSTYPER}
        avviste = Counter()
        for grunn, kode in {(r.grunn, r.enhet) for r in self.avvist}:
            avviste[grunn] += 1
        celler, celler_avvist = Counter(), Counter()
        for rader, teller in ((self.rader, celler), (self.avvist, celler_avvist)):
            for rad in rader:
                for celle in rad._celler:
                    teller[celle.status] += 1
        return {
            "fil": self.navn,
            "verdikolonner": len(self.verdikolonner),
            "bruddkolonner": len(self.bruddkolonner),
            "rader": self.antall_rader,
            "sammenslaatte_rader": len(self.rader),
            "enheter": enheter,
            "avviste_rader": self.antall_avviste_rader,
            "avviste_enheter": dict(sorted(avviste.items())),
            "celler_raa": {s: self._celler_raa.get(s, 0) for s in STATUSER},
            "celler": {s: celler.get(s, 0) for s in STATUSER},
            "celler_avvist": {s: celler_avvist.get(s, 0) for s in STATUSER},
            "celler_lik_paa_flere_rader": self._lik,
            "celler_utfylt_fra_en_rad": self._utfylt,
            "konflikter": 0,
        }

    def _plass(self, kolonne):
        navn = kolonne.navn if isinstance(kolonne, Kolonne) else kolonne
        try:
            return self._indeks[navn]
        except KeyError:
            raise ManglerKolonne(f"{self.navn}: filen har ingen kolonne som heter «{navn}»") from None


def tolk_tabell(data, navn=""):
    """Leser utpakkede byte fra statistikkbanken til en Tabell. Se les_tabell()."""
    if data[:2] == b"\xff\xfe":
        data = data[2:]
    try:
        tekst = data.decode("utf-16-le")
    except UnicodeDecodeError as feil:
        raise Formatfeil(f"{navn}: innholdet er ikke UTF-16LE ({feil})") from None
    linjer = [linje[:-1] if linje.endswith("\r") else linje for linje in tekst.split("\n")]
    while linjer and linjer[-1] == "":
        linjer.pop()
    if not linjer or linjer[0] != "sep=\t":
        raise Formatfeil(f"{navn}: første linje er ikke «sep=<tab>». Dette er ikke en CSV-fil fra statistikkbanken.")
    if len(linjer) < 2:
        raise Formatfeil(f"{navn}: filen har ingen hodelinje")

    hode = linjer[1].split("\t")
    if "" in hode:
        raise Formatfeil(f"{navn}: hodelinjen har en kolonne uten navn")
    doble = [k for k, antall in Counter(hode).items() if antall > 1]
    if doble:
        raise Formatfeil(f"{navn}: kolonnenavn står flere ganger i hodelinjen: {doble[:3]}")
    plass = {k: i for i, k in enumerate(hode)}
    nokkelkolonner = tuple(k for k in hode if "." not in k)
    kjente = ENHETSKOLONNER + GRUPPEKOLONNER + ANDRE_NOKKELKOLONNER
    ukjente = [k for k in nokkelkolonner if k not in kjente]
    if ukjente:
        raise Formatfeil(f"{navn}: ukjent nøkkelkolonne {ukjente}. Leseren må få vite hva den betyr før filen leses.")
    mangler = [k for k in PAAKREVDE_KOLONNER if k not in plass]
    if mangler:
        raise Formatfeil(f"{navn}: filen mangler kolonnen {mangler}")

    tabell = Tabell(navn)
    tabell.nokkelkolonner = nokkelkolonner
    tabell.gruppekolonner = tuple(k for k in nokkelkolonner if k in GRUPPEKOLONNER)
    tabell.har_kommunenivaa = "Kommunekode" in plass
    tabell.kolonner = tuple(Kolonne(k, del_kolonnenavn(k)) for k in hode if "." in k)
    tabell.verdikolonner = tuple(k for k in tabell.kolonner if not k.brudd)
    tabell.bruddkolonner = tuple(k for k in tabell.kolonner if k.brudd)
    tabell._indeks = {k.navn: i for i, k in enumerate(tabell.kolonner)}

    i_nivaa, i_kode = plass["EnhetNivaa"], plass["Organisasjonsnummer"]
    i_navn = plass.get("EnhetNavn")
    i_fylke, i_kommune = plass.get("Fylkekode"), plass.get("Kommunekode")
    i_gruppe = [plass[k] for k in tabell.gruppekolonner]
    i_celler = [(plass[k.navn], k.brudd, k.navn) for k in tabell.kolonner]
    bredde = len(hode)
    tolket = ({}, {})   # mellomlager for tolkede celler: verdikolonner og bruddkolonner

    grupper = {}        # (avvisningsgrunn, kode, gruppeverdier) -> [enhet, navn, [linjenr], [cellerader]]
    for nr, linje in enumerate(linjer[2:], start=3):
        felt = linje.split("\t")
        if len(felt) != bredde:
            raise Formatfeil(f"{navn} linje {nr}: raden har {len(felt)} felt, hodelinjen har {bredde}")
        radnavn = felt[i_navn] if i_navn is not None else ""
        try:
            enhet = tolk_enhet(
                felt[i_nivaa], felt[i_kode], radnavn, tabell.har_kommunenivaa,
                fylkekode=felt[i_fylke] if i_fylke is not None else None,
                kommunekode=felt[i_kommune] if i_kommune is not None else None,
            )
        except Formatfeil as feil:
            raise Formatfeil(f"{navn} linje {nr}: {feil}") from None
        celler = []
        for i, brudd, kolonnenavn in i_celler:
            raa = felt[i]
            celle = tolket[brudd].get(raa)
            if celle is None:
                try:
                    celle = tolk_celle(raa, brudd)
                except Cellefeil as feil:
                    raise Cellefeil(f"{navn} linje {nr}, kolonne «{kolonnenavn}»: {feil}") from None
                tolket[brudd][raa] = celle
            celler.append(celle)
            tabell._celler_raa[celle.status] += 1
        tabell.antall_rader += 1
        if enhet.type == AVVIST:
            tabell.antall_avviste_rader += 1
        nokkel = (enhet.grunn, enhet.kode, tuple(felt[i] for i in i_gruppe))
        if nokkel in grupper:
            grupper[nokkel][2].append(nr)
            grupper[nokkel][3].append(celler)
        else:
            grupper[nokkel] = [enhet, radnavn.strip(), [nr], [celler]]

    konflikter = []
    for (_, _, gruppeverdier), (enhet, radnavn, linjenr, cellerader) in grupper.items():
        gruppe = dict(zip(tabell.gruppekolonner, gruppeverdier))
        if len(cellerader) == 1:
            samlet = cellerader[0]
        else:
            samlet = []
            for k, kolonne in enumerate(tabell.kolonner):
                valgt, valgt_linje, antall = _TOM_CELLE, None, 0
                for linje_nr, celler in zip(linjenr, cellerader):
                    celle = celler[k]
                    if celle.status == TOM:
                        continue
                    antall += 1
                    if valgt.status == TOM:
                        valgt, valgt_linje = celle, linje_nr
                    elif (celle.status, celle.verdi) != (valgt.status, valgt.verdi):
                        konflikter.append({
                            "enhet": enhet.kode, "gruppe": gruppe, "kolonne": kolonne.navn,
                            "verdier": (valgt.raa, celle.raa), "linjer": (valgt_linje, linje_nr),
                        })
                        break
                if antall > 1:
                    tabell._lik += 1
                elif antall == 1:
                    tabell._utfylt += 1
                samlet.append(valgt)
        rad = Rad(enhet, gruppe, radnavn, tuple(linjenr), tuple(samlet), tabell)
        (tabell.avvist if enhet.type == AVVIST else tabell.rader).append(rad)
    if konflikter:
        raise Konflikt(navn, konflikter)
    return tabell


def les_tabell(sti):
    """Leser en lagret statistikkbankfil (gzip) til en Tabell.

    Rader for samme enhet (og gruppe) slås sammen per kolonne: lik verdi, eller tom mot verdi,
    gir verdien. To ulike ikke-tomme verdier gir Konflikt, også «*» mot et tall. Det gjelder
    alle kolonner med punktum, bruddkolonnene medregnet.
    Feil: Formatfeil (ikke gzip, feil tegnsett, ingen «sep=»-linje, feil radbredde, ukjent
    nøkkelkolonne, nivå som ikke passer med koden), Cellefeil (ukjent celle) og Konflikt.
    """
    sti = Path(sti)
    navn = sti.name[:-3] if sti.name.endswith(".gz") else sti.name
    try:
        with gzip.open(sti, "rb") as f:
            data = f.read()
    except (gzip.BadGzipFile, EOFError) as feil:
        raise Formatfeil(f"{navn}: filen er ikke gyldig gzip ({feil})") from None
    return tolk_tabell(data, navn)


def csv_filer(mappe):
    """CSV-svarene i en rådatamappe etter manifestet, og postene som ikke er CSV.

    Gir (csv, andre): to lister med stier. En post er CSV når adressen den ble hentet fra,
    inneholder «/data.csv». Metadatasvarene (JSON) havner i den andre listen.
    """
    mappe = Path(mappe)
    raarot = next((p for p in mappe.parents if p.name == "raadata"), None)
    csv, andre = [], []
    with open(mappe / "manifest.jsonl", encoding="utf-8") as f:
        for linje in f:
            if not linje.strip():
                continue
            post = json.loads(linje)
            sti = (raarot / post["fil"]) if raarot is not None else (mappe / Path(post["fil"]).name)
            (csv if "/data.csv" in post["url"] else andre).append(sti)
    return csv, andre


def _tusen(tall):
    return f"{tall:,}".replace(",", " ")


def roykprove(stier, ut=sys.stdout):
    """Leser hver fil og skriver nøkkeltallene. Gir antall filer leseren stoppet på."""
    hode = ("fil", "rader", "skoler", "kommuner", "fylker", "land", "sammenslått", "avviste rader",
            "avviste enheter", "tall", "skjermet", "tom", "tekst", "lik", "utfylt", "konflikter")
    print("| " + " | ".join(hode) + " |", file=ut)
    print("|" + "---|" * len(hode), file=ut)
    sum_ = Counter()
    feil = []
    for sti in stier:
        try:
            s = les_tabell(sti).statistikk()
        except UdirCsvFeil as stopp:
            feil.append(f"{Path(sti).name}: {type(stopp).__name__}: {stopp}")
            continue
        avviste = ", ".join(f"{antall} {grunn}" for grunn, antall in s["avviste_enheter"].items()) or "0"
        rad = (
            s["fil"], _tusen(s["rader"]), _tusen(s["enheter"][SKOLE]), _tusen(s["enheter"][KOMMUNE]),
            _tusen(s["enheter"][FYLKE]), _tusen(s["enheter"][LAND]), _tusen(s["sammenslaatte_rader"]),
            _tusen(s["avviste_rader"]), avviste,
            _tusen(s["celler_raa"][TALL]), _tusen(s["celler_raa"][SKJERMET]), _tusen(s["celler_raa"][TOM]),
            _tusen(s["celler_raa"][TEKST]), _tusen(s["celler_lik_paa_flere_rader"]),
            _tusen(s["celler_utfylt_fra_en_rad"]), str(s["konflikter"]),
        )
        print("| " + " | ".join(rad) + " |", file=ut)
        sum_["filer"] += 1
        sum_["rader"] += s["rader"]
        sum_["avviste_rader"] += s["avviste_rader"]
        for status in STATUSER:
            sum_[status] += s["celler_raa"][status]
    print(file=ut)
    print(
        f"Lest uten stopp: {sum_['filer']} av {len(stier)} filer, {_tusen(sum_['rader'])} rader "
        f"({_tusen(sum_['avviste_rader'])} avvist), celler: {_tusen(sum_[TALL])} tall, "
        f"{_tusen(sum_[SKJERMET])} skjermet, {_tusen(sum_[TOM])} tomme, {_tusen(sum_[TEKST])} tekst. "
        f"Konflikter: 0 i filene som ble lest.",
        file=ut,
    )
    print("Cellene er talt før sammenslåing (alle rader i filen). «lik» og «utfylt» er celler i "
          "enheter med flere rader: samme verdi på flere rader, eller verdi på bare én av dem.", file=ut)
    for melding in feil:
        print(f"STOPP {melding}", file=ut)
    return len(feil)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv:
        stier = [Path(a) for a in argv]
    else:
        stier = []
        for mappe in RAADATAMAPPER:
            csv, andre = csv_filer(mappe)
            stier += csv
            for sti in andre:
                print(f"Hopper over {sti.relative_to(ROT)} (ikke CSV etter manifestet)")
        print()
    return 1 if roykprove(stier) else 0


if __name__ == "__main__":
    sys.exit(main())
