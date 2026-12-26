"""Reglene byggeløpet for datafilene regner etter. Rene funksjoner uten filer og uten tilstand.

Brukes av bygg/bygg_data.py. Reglene står i docs/beslutninger.md punkt 4–6 og i
docs/datakontrakt.md punkt 1. Alt som avgjør et utfall (avrunding, grenser, nivå mot landet,
prosentiler), regnes med desimaltall og ikke flyttall, slik at 4,1 − 3,9 er nøyaktig 0,2.
"""
from __future__ import annotations

import math
import re
import unicodedata
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from functools import lru_cache

GRUPPER = ("b", "u", "vgs")
ALLE_GRUPPER = ("b", "u", "vgs", "gs")
B_TRINN = ("1", "2", "3", "4", "5", "6", "7")
U_TRINN = ("8", "9", "10")
VGS_TRINN = ("vg1", "vg2", "vg3")
TRINNGRUPPER = {"1-4": ("1", "2", "3", "4"), "5-7": ("5", "6", "7"), "8-10": ("8", "9", "10"),
                "1-7": B_TRINN}
GRUPPE_FOR_TRINNGRUPPE = {"1-4": "b", "5-7": "b", "8-10": "u"}
GRUPPENAVN = {"b": "Barnetrinn (b)", "u": "Ungdomstrinn (u)", "vgs": "Videregående (vgs)", "gs": "Hele grunnskolen (gs)"}
MINSTE_ANTALL = 20          # nivåord, fordeling og sorterte lister krever minst så mange bak tallet
MINSTE_SVARPROSENT = 50     # svarte en mindre del av trinnet på Elevundersøkelsen, settes ikke nivåordet
MINSTE_FORDELING = 10       # færre skoler med tall gir ingen fordeling
MINSTE_LIKE = 10            # færre skoler i gruppen utvider regelen for «samme type og størrelse»
MINSTE_NEVNER = 5           # en andel med færre personer i nevneren vises ikke («x»)
MINSTE_I_GRUPPE = 10        # færre elever enn dette på gruppens trinn, og ...
MINSTE_ANDEL_I_GRUPPE = 10  # ... under så mange prosent av skolens elever, og skolen regnes ikke med i gruppen
MINSTE_ANDEL_PROFIL = 10    # prosent av elevene i den minste delen for at programprofilen skal være «begge»
MAKS_NAER_KM = 50           # skoler lenger unna er ikke «i nærheten»
# Utfall som summerer til et annet tall. Er nøyaktig ett av dem lukket, gir de andre det.
SUMGRUPPER = {"vovergang.ikke_progresjon": ("vovergang.repetisjon", "vovergang.omvalg", "vovergang.ute")}
SMALT_OMRAADE = Decimal("0.6")      # et skjermet svar som må ligge i et så smalt område, er nesten kjent
# Snitt med faste ender: måleenhet -> (laveste, høyeste, hvor smalt et område må være for at tallet er nesten kjent).
# Grunnskolepoeng er snittet av karakterene ganget med ti. Skalapoeng har ingen faste ender.
SNITTSKALAER = {"gjennomsnitt på skala 1–5": (1, 5, SMALT_OMRAADE), "karakter": (1, 6, SMALT_OMRAADE),
                "karakter (1–6)": (1, 6, SMALT_OMRAADE), "poeng": (10, 60, SMALT_OMRAADE * 10)}
MINSTE_ELEVER_VIST = 5      # færre barn i SFO vises ikke som antall, og fagene ved skolen vises ikke ved færre elever
MINSTE_PRIVATE = 5          # færre private skoler med trinnene i fylket: samletallet for private vises ikke

_KVANT = tuple(Decimal(1).scaleb(-d) for d in range(7))
_D196 = Decimal("1.96")
_D03 = Decimal("0.3")
_HALV = Decimal("0.05")     # avrundingen til én desimal
_D2 = Decimal(2)
_D005 = Decimal("0.05")
_D100 = Decimal(100)


class Regelfeil(Exception):
    """Inndata passer ikke med reglene (ukjent variant, status uten grenser og lignende)."""


# ---------------------------------------------------------------- tall og avrunding

def desimal(v):
    """Tallet som desimaltall, slik kilden skriver det (47.1 blir 47,1 og ikke 47,100000000000001)."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise Regelfeil(f"ikke et tall: {v!r}")
    return Decimal(v) if isinstance(v, int) else Decimal(repr(v))


def avrund_desimal(d, des):
    """Runder et desimaltall «halv opp» til des desimaler. Gir heltall når des er 0, ellers flyttall.

    «Halv opp» gjelder tallverdien: 0,25 blir 0,3 og −0,25 blir −0,3. Null skrives aldri som −0,0.
    """
    r = d.quantize(_KVANT[des], rounding=ROUND_HALF_UP)
    if des == 0:
        return int(r)
    f = float(r)
    return 0.0 if f == 0 else f


def avrund(v, des):
    """Runder et tall fra kilden med desimalregning og «halv opp»."""
    return avrund_desimal(desimal(v), des)


def registernavn(skole):
    """Navnet skolen har i Nasjonalt skoleregister, også når den vises med et annet navn."""
    return skole.get("registernavn") or skole["navn"]


# ---------------------------------------------------------------- celler

# Linjene fra mellomlageret holdes i minnet som korte tupler. Første ledd er tilstanden:
#   ("t", v, n, lav, hoy, sd)   tall
#   ("s",)                      skjermet
#   ("o",)                      tom
#   ("u", raa)                  ugyldig, med råverdien
SKJERMET = ("s",)
TOM = ("o",)


def _er_tall(x):
    return type(x) in (int, float) and math.isfinite(x)


def pakk_linje(linje):
    """En linje fra mellomformatet som tuppel. Antallet bak et skjermet tall tas aldri med.

    En tom verdi med skjermet antall er et skjermet tall (docs/mellomformat.md, tillegget): kilden har
    skjermet raden, og «ikke publisert» ville sagt noe annet enn kilden gjør. En linje med st «tall»
    må ha et tall som verdi, og antallet må være et heltall eller mangle. Ellers stopper bygget.
    """
    st = linje["st"]
    if st == "tall":
        v, n, lav, hoy, sd = linje["v"], linje["n"], linje["lav"], linje["hoy"], linje["sd"]
        if not _er_tall(v):
            raise Regelfeil(f"st er «tall», men verdien er {v!r}")
        if n is not None and (type(n) is not int or n < 0):
            raise Regelfeil(f"antallet skal være et heltall eller mangle, er {n!r}")
        for navn, x in (("lav", lav), ("hoy", hoy), ("sd", sd)):
            if x is not None and not _er_tall(x):
                raise Regelfeil(f"{navn} skal være et tall eller mangle, er {x!r}")
        return ("t", v, n, lav, hoy, sd)
    if st == "skjermet":
        return SKJERMET
    if st == "tom":
        return SKJERMET if linje.get("nst") == "skjermet" else TOM
    if st == "ugyldig":
        return ("u", linje.get("raa"))
    raise Regelfeil(f"ukjent st: {st!r}")


def celle(t, des):
    """(celle, n) for en pakket linje, eller (None, None) når linjen mangler.

    Tall gir tallet avrundet og antallet. Skjermet gir "s", tom gir None, og ugyldig gir "u",
    unntatt når råverdien er 0 (da mangler tallet i kilden, og cellen er None). n er alltid None
    når cellen ikke er et tall.
    """
    if t is None:
        return None, None
    st = t[0]
    if st == "t":
        return avrund(t[1], des), t[2]
    if st == "s":
        return "s", None
    if st == "o":
        return None, None
    return (None, None) if raaverdi_er_null(t[1]) else ("u", None)


def raaverdi_er_null(raa):
    """Sann når råverdien bak en ugyldig linje er 0. Kilden skriver «0,00» når tallet mangler."""
    if isinstance(raa, bool):
        return False
    if isinstance(raa, (int, float)):
        return raa == 0
    if not isinstance(raa, str):
        return False
    try:
        return Decimal(raa.replace(" ", "").replace("\u00a0", "").replace(",", ".")) == 0
    except InvalidOperation:
        return False


def er_tall(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _svaromraade(lavest, hoyest, antall, aapne):
    """Hvor snittet for et skjermet enkeltspørsmål må ligge når tallet det inngår i, ligger fra lavest til hoyest.

    antall er hvor mange spørsmål tallet bygger på, og aapne er de andre spørsmålene i det som står åpent, med én
    desimal. Gir (lavest, høyest) på skalaen 1–5. Regnestykket går ut fra at tallet er snittet av spørsmålene. Det
    stemmer nesten: noen elever hopper over spørsmål.
    """
    ukjente = antall - 1 - len(aapne)
    if ukjente < 0:
        raise Regelfeil(f"{len(aapne) + 1} spørsmål i et tall som bygger på {antall}")
    kjent, slakk = sum((desimal(x) for x in aapne), Decimal(0)), _HALV * len(aapne)
    return max(Decimal(1), lavest * antall - kjent - 5 * ukjente - slakk), min(Decimal(5), hoyest * antall - kjent - ukjente + slakk)


def roper_et_svar(v, antall, aapne=()):
    """Sann når et skjermet enkeltspørsmål er nesten kjent, fordi det åpne tallet det inngår i, ligger helt i enden av
    skalaen. v er tallet med én desimal."""
    lavest, hoyest = _svaromraade(desimal(v) - _HALV, desimal(v) + _HALV, antall, aapne)
    return hoyest - lavest <= SMALT_OMRAADE


def omraadet_roper_et_svar(v, n, aapne_skoler, antall, aapne=()):
    """Det samme når skolens tall ikke vises, men kan anslås av kommunens eller fylkets tall v (n svar) og de åpne
    skolene der, [(tall, svar)]."""
    andre = sum(m for _, m in aapne_skoler)
    rest = n - andre
    if rest <= 0:
        return False
    sum_igjen = desimal(v) * n - sum((desimal(x) * m for x, m in aapne_skoler), Decimal(0))
    feil = _HALV * (n + andre)
    lavest = min(max((sum_igjen - feil) / rest, Decimal(1)), Decimal(5))
    hoyest = min(max((sum_igjen + feil) / rest, Decimal(1)), Decimal(5))
    lavest, hoyest = _svaromraade(lavest, hoyest, antall, aapne)
    return hoyest - lavest <= SMALT_OMRAADE


def omraadet_roper_et_snitt(v, n, aapne, flest, skala):
    """Sann når kommunens eller fylkets snitt v (av n) gjør et skjermet skolesnitt nesten kjent.

    aapne er [(snitt, antall)] for enhetene med åpent tall. flest er hvor mange som høyst kan stå bak tallet ved hver av
    de skjermede enhetene (elevtallet på trinnet), None når det ikke er kjent. skala er en post i SNITTSKALAER. Står det
    svært få bak de andre skjermede tallene, eller ligger snittet helt i enden av skalaen, er området skolens snitt må
    ligge i, smalt. Snittene har én desimal.
    """
    if v is None or n is None or any(m is None for _, m in aapne):
        return False
    bunn, topp, smalt = skala
    andre_aapne = sum(m for _, m in aapne)
    rest = n - andre_aapne
    if rest <= 0:
        return False
    sum_igjen = desimal(v) * n - sum((desimal(x) * m for x, m in aapne), Decimal(0))
    feil = _HALV * (n + andre_aapne)
    for nr in range(len(flest)):
        resten = flest[:nr] + flest[nr + 1:]
        # Så mange kan høre til de andre skjermede enhetene. Hver av dem har minst én.
        andre = rest - 1 if None in resten else min(rest - 1, sum(max(int(x), 1) for x in resten))
        lavest = max(Decimal(bunn), (sum_igjen - feil - topp * andre) / (rest - andre))
        hoyest = min(Decimal(topp), (sum_igjen + feil - bunn * andre) / (rest - andre))
        if hoyest - lavest <= smalt:
            return True
    return False


# ---------------------------------------------------------------- grupper, varianter og trinn

def gruppe_for(variant, vis_gruppe):
    """Sammenligningsgruppen et tall hører til. Følger av varianten (datakontrakten punkt 1).

    vis_gruppe er gruppen varianten står under i oppsettet. Den avgjør bare variant «alle»:
    under «vgs» er tallet for videregående, under «gs» for hele grunnskolen.
    """
    if variant in B_TRINN or variant in ("1-4", "5-7", "1-7"):
        return "b"
    if variant in U_TRINN or variant == "8-10":
        return "u"
    if variant.startswith("vg"):
        return "vgs"
    if variant == "alle" and vis_gruppe in ("vgs", "gs"):
        return vis_gruppe
    raise Regelfeil(f"varianten {variant!r} under gruppen {vis_gruppe!r} hører ikke til noen sammenligningsgruppe")


def grupper_av_elevtall(elever, med_bidrag=()):
    """Gruppene en skole regnes med i, av antall elever per gruppe: {"b": n, "u": n, "vgs": n}.

    En gruppe teller ikke når skolen har under 10 elever på gruppens trinn OG de er under 10 prosent av
    skolens elever. Noen få elever på ungdomstrinnet gjør ikke en barneskole til en ungdomsskole, mens
    en liten fådelt skole blir stående i begge gruppene. med_bidrag er gruppene der skolen har et
    publisert skolebidrag i siste periode. De teller så lenge skolen har elever på trinnene.
    """
    alle = sum(elever.get(g, 0) for g in GRUPPER)
    ut = []
    for g in GRUPPER:
        n = elever.get(g, 0)
        if n > 0 and (g in med_bidrag or not (n < MINSTE_I_GRUPPE and n * 100 < MINSTE_ANDEL_I_GRUPPE * alle)):
            ut.append(g)
    return ut


def trinn_for(variant, gruppe):
    """Trinnene en variant gjelder: «5» er 5. trinn, «8-10» er 8.–10., «vg1.SFB» er Vg1."""
    if variant in TRINNGRUPPER:
        return TRINNGRUPPER[variant]
    if variant == "alle":
        return VGS_TRINN if gruppe == "vgs" else B_TRINN + U_TRINN
    if variant.startswith("vg"):
        return (variant.split(".")[0],)
    return (variant,)


def gruppetegn(grupper):
    """Gruppene som streng i sok.json: b, u, bu, v, buv."""
    return "".join("v" if g == "vgs" else g for g in GRUPPER if g in grupper)


# ---------------------------------------------------------------- nivå mot landet

def nivaa_snitt(v, sd, n, land):
    """Elevundersøkelsen: «over» eller «under» når forskjellen er større enn 1,96 standardfeil og minst 0,3."""
    if v is None or sd is None or n is None or land is None or n < MINSTE_ANTALL:
        return None
    d = desimal(v) - desimal(land)
    a = abs(d)
    # a > 1,96 · sd / √n er det samme som a² · n > (1,96 · sd)², og det siste regnes nøyaktig.
    if a >= _D03 and a * a * n > (_D196 * desimal(sd)) ** 2:
        return "over" if d > 0 else "under"
    return "som"


def nivaa_intervall(lav, hoy, n, land):
    """Nasjonale prøver: «over» når nedre grense er høyere enn landstallet, «under» når øvre er lavere."""
    if lav is None or hoy is None or n is None or land is None or n < MINSTE_ANTALL:
        return None
    grense = desimal(land)
    if desimal(lav) > grense:
        return "over"
    if desimal(hoy) < grense:
        return "under"
    return "som"


def binomisk_hale(k, n, a, nevner):
    """Den minste halen i binomialfordelingen, regnet nøyaktig med heltall: (teller, nevner ** n).

    Hver av de n trekningene er et treff med sannsynlighet a / nevner. Halen er sannsynligheten for k
    eller færre treff når k ligger på eller under forventningen, og for k eller flere når den ligger over.
    """
    b = nevner - a
    hel = nevner ** n
    if a == 0:
        return (hel if k == 0 else 0), hel
    if b == 0:
        return (hel if k == n else 0), hel
    under = k * nevner <= n * a
    siste = k if under else k - 1              # summen fra 0 til og med siste
    ledd = b ** n                              # C(n, i) · a^i · b^(n − i) for i = 0
    summen = ledd if siste >= 0 else 0
    for i in range(siste):
        ledd = ledd * (n - i) * a // ((i + 1) * b)      # neste ledd er et helt tall, så divisjonen går opp
        summen += ledd
    return (summen if under else hel - summen), hel


@lru_cache(maxsize=None)
def skiller_seg_fra(k, n, land):
    """Sann når k av n skiller seg fra landets andel (desimaltall i prosent) på 5 prosent nivå.

    Eksakt binomisk prøving, tosidig: sannsynligheten for et utfall minst så langt ut på samme side,
    ganget med to, er høyst 5 prosent. Regnes med heltall, så svaret er det samme på alle maskiner.
    """
    teller, nevner = (land / _D100).as_integer_ratio()
    hale, hel = binomisk_hale(k, n, teller, nevner)
    return 2 * hale * 20 <= hel


def nivaa_andel(v, n, land):
    """Andeler i prosent: eksakt binomisk prøving mot landets andel, og minst 2,0 prosentpoeng forskjell.

    Antallet bak andelen er v · n / 100 rundet til nærmeste hele person. Kilden oppgir andelen med én
    desimal, så utregningen treffer når n er under 1 000.
    """
    if v is None or n is None or land is None or n < MINSTE_ANTALL:
        return None
    p = desimal(land)
    d = desimal(v) - p
    if abs(d) < _D2:
        return "som"
    k = min(n, int((desimal(v) * n / _D100).quantize(_KVANT[0], rounding=ROUND_HALF_UP)))
    if skiller_seg_fra(k, n, p):
        return "over" if d > 0 else "under"
    return "som"


def nivaa(regel, t, land, des=None):
    """Nivåordet for en pakket linje mot landets pakkede linje, etter indikatorens regel.

    Med des rundes tallene først, slik de står i filene, og nivået regnes av de avrundede tallene.
    Da kan leseren regne nivået etter av det som vises. Intervallet rundes til én desimal, som i filene.
    """
    if regel is None or t is None or land is None or t[0] != "t" or land[0] != "t":
        return None
    v, landv, lav, hoy = t[1], land[1], t[3], t[4]
    if des is not None:
        v, landv = avrund(v, des), avrund(landv, des)
        if lav is not None and hoy is not None:
            lav, hoy = avrund(lav, 1), avrund(hoy, 1)
    if regel == "snitt":
        return nivaa_snitt(v, t[5], t[2], landv)
    if regel == "intervall":
        return nivaa_intervall(lav, hoy, t[2], landv)
    if regel == "andel":
        return nivaa_andel(v, t[2], landv)
    raise Regelfeil(f"ukjent nivåregel: {regel!r}")


_TELLER_ELEVER = re.compile(r"antall (?:elever|svar)\b", re.IGNORECASE)


def teller_elever_eller_svar(n_betyr):
    """Sann når antallet bak tallet er elever eller svar, etter katalogens tekst. For lærertall er
    antallet lærere, og teksten «få elever» ville vært feil."""
    return bool(n_betyr) and _TELLER_ELEVER.match(n_betyr) is not None


def faa(t):
    """Sann når tallet bygger på færre enn 20 elever eller svar. Den som spør, må vite at antallet er
    elever eller svar og ikke lærere (teller_elever_eller_svar)."""
    return bool(t is not None and t[0] == "t" and t[2] is not None and t[2] < MINSTE_ANTALL)


# ---------------------------------------------------------------- tall som røper et skjermet tall

def er_ytterandel(v):
    """Sann når en andel vises som 0 eller 100 prosent. Da har alle delene bak den samme andel."""
    return v is not None and (v <= 0 or v >= 100)


def treffgrenser(v, n):
    """(færrest, flest) personer en andel på v prosent av n kan bety, når andelen er rundet til én desimal.

    Når n er under 1 000, er de to like: andelen gir da antallet nøyaktig.
    """
    p = desimal(v)
    lavest = math.ceil((p - _D005) * n / _D100)
    hoyest = math.ceil((p + _D005) * n / _D100) - 1
    if lavest > hoyest:                   # kilden har rundet på en annen måte: bruk det nærmeste antallet
        lavest = hoyest = int((p * n / _D100).quantize(_KVANT[0], rounding=ROUND_HALF_UP))
    return max(0, min(n, lavest)), max(0, min(n, hoyest))


def rest_er_ytterandel(v, n, aapne):
    """Sann når områdets andel (v prosent av n) minus de åpne enhetene viser at resten er 0 eller alle.

    aapne er (andel, antall) for hver enhet med åpent tall. Da har hver av de skjermede enhetene også 0
    eller 100 prosent, uansett hvor mange de er. Mangler et antall, kan ingen regne det ut.
    """
    if v is None or n is None or any(a is None or m is None for a, m in aapne):
        return False
    lavest, hoyest = treffgrenser(v, n)
    grenser = [treffgrenser(a, m) for a, m in aapne]
    rest = n - sum(m for _, m in aapne)
    if rest <= 0:
        return False
    # Går regnestykket under null, eller over resten, er områdets og skolenes tall ikke talt likt i kilden, og da
    # viser det ingenting. Derfor nøyaktig likhet.
    return hoyest - sum(g[0] for g in grenser) == 0 or lavest - sum(g[1] for g in grenser) == rest


# ---------------------------------------------------------------- fordeling

def fordeling(verdier, des):
    """[p10, p50, p90, antall] for en liste desimaltall, eller None når det er færre enn 10.

    Prosentilene regnes med lineær interpolasjon mellom de to nærmeste verdiene (plass
    (antall − 1) · p / 100 i den sorterte listen) og rundes som indikatoren.
    """
    antall = len(verdier)
    if antall < MINSTE_FORDELING:
        return None
    x = sorted(verdier)

    def prosentil(p):
        hel, rest = divmod((antall - 1) * p, 100)
        if rest == 0:
            return x[hel]
        return x[hel] + (x[hel + 1] - x[hel]) * Decimal(rest) / _D100

    return [avrund_desimal(prosentil(p), des) for p in (10, 50, 90)] + [antall]


# ---------------------------------------------------------------- skolebidrag

def bidragsstatus(lav, hoy, des=1):
    """Udirs regel: «over» når hele intervallet ligger over null, «under» når hele ligger under.

    Status settes på grensene slik de vises (avrundet til des desimaler), så status og tall alltid
    stemmer overens. En grense som vises som 0,0, gir «som».
    """
    if lav is None or hoy is None:
        raise Regelfeil("skolebidrag uten usikkerhetsintervall kan ikke få status")
    lav, hoy = avrund(lav, des), avrund(hoy, des)
    if lav > 0:
        return "over"
    if hoy < 0:
        return "under"
    return "som"


# ---------------------------------------------------------------- skoler av samme type og størrelse

BAAND_GS = ((100, "under 100 elever"), (300, "100–299 elever"), (None, "300 elever eller flere"))
BAAND_VGS = ((170, "under 170 elever"), (678, "170–677 elever"), (None, "over 677 elever"))
PROFILNAVN = {"sfb": "mer enn 90 prosent av elevene på studieforberedende",
              "yrk": "mer enn 90 prosent av elevene på yrkesfag",
              "begge": "minst 10 prosent av elevene på studieforberedende og minst 10 prosent på yrkesfag"}
_GRUPPEORD = {"b": "Skoler med barnetrinn", "u": "Skoler med ungdomstrinn", "gs": "Grunnskoler",
              "vgs": "Videregående skoler"}
_GRUPPEORD_SMAA = {"b": "skoler med barnetrinn", "u": "skoler med ungdomstrinn", "gs": "grunnskoler",
                   "vgs": "videregående skoler"}


def baand(elever, gruppe):
    """Størrelsesbåndet som (nummer, tekst), eller None når skolen ikke har elevtall."""
    if elever is None:
        return None
    for nr, (grense, tekst) in enumerate(BAAND_VGS if gruppe == "vgs" else BAAND_GS):
        if grense is None or elever < grense:
            return nr, tekst
    return None


def programprofil(sfb, yrk):
    """Studieforberedende, yrkesfag eller begge, av elevtallene. None når ingen av dem har elever.

    «begge» krever at den minste delen har minst 10 prosent av elevene. Ellers følger skolen den største.
    """
    sfb, yrk = sfb or 0, yrk or 0
    if sfb + yrk <= 0:
        return None
    if min(sfb, yrk) * 100 >= MINSTE_ANDEL_PROFIL * (sfb + yrk):
        return "begge"
    return "sfb" if sfb > yrk else "yrk"


def regeltekst(gruppe, utvidet, baandtekst=None, kommune=None, kostrakode=None, profil=None, periode=None,
               fylke=None, alene=False):
    """Setningen som sier hvilke skoler som er med i «skoler av samme type og størrelse».

    utvidet 0: gruppe, størrelsesbånd og kommunetype (grunnskole) eller programprofil (videregående).
    utvidet 1: gruppe og størrelsesbånd. utvidet 2: hele gruppen. Setningen sier hva som faktisk gjelder.
    fylke gis når to kommuner heter det samme: «Herøy i Møre og Romsdal», så setningen ikke får to
    parenteser etter hverandre. alene er sann når kommunen er den eneste i KOSTRA-gruppen sin. Da er
    kommunetypen ingen sammenligning med andre kommuner, og setningen sier bare kommunen.
    """
    stor, liten = _GRUPPEORD[gruppe], _GRUPPEORD_SMAA[gruppe]
    med = " med " if gruppe in ("gs", "vgs") else " og "
    if utvidet == 2:
        alle = "Alle " + liten
        if baandtekst is None:
            return f"{alle}, fordi skolen ikke har elevtall for {periode}"
        return f"{alle}, fordi færre enn {MINSTE_LIKE} {liten} har {baandtekst}"
    if gruppe == "vgs":
        if utvidet == 0:
            return f"{stor} med {baandtekst} og {PROFILNAVN[profil]}"
        if profil is None:
            return f"{stor} med {baandtekst}, fordi elevtallet ikke sier hvilke utdanningsprogram skolen har"
        return f"{stor} med {baandtekst}, fordi færre enn {MINSTE_LIKE} slike skoler har {PROFILNAVN[profil]}"
    sted = f"{kommune} i {fylke}" if fylke else kommune
    if alene:
        sammenlignbare = sted
    else:
        sammenlignbare = (f"kommuner Statistisk sentralbyrå regner som sammenlignbare med {sted} "
                          f"(KOSTRA-gruppe {kostrakode})")
    if utvidet == 0:
        return f"{stor}{med}{baandtekst}, i {sammenlignbare}"
    if kostrakode is None:
        return f"{stor}{med}{baandtekst}, i hele landet, fordi {sted} ikke har noen KOSTRA-gruppe"
    return (f"{stor}{med}{baandtekst}, i hele landet, fordi færre enn {MINSTE_LIKE} slike skoler ligger i "
            f"{sammenlignbare}")


# ---------------------------------------------------------------- navn, sted og avstand

_SMAAORD = frozenset(("i", "og", "på", "ved"))


def pent_sted(sted):
    """Poststedet med stor forbokstav i hvert ord og etter bindestrek: «MO I RANA» blir «Mo i Rana».

    «i», «og», «på» og «ved» får små bokstaver når de ikke står først.
    """
    if sted is None:
        return None
    ut = []
    for nr, ordet in enumerate(sted.split()):
        smaa = ordet.lower()
        if nr > 0 and smaa in _SMAAORD:
            ut.append(smaa)
        else:
            ut.append("-".join(d[:1].upper() + d[1:].lower() for d in ordet.split("-")))
    return " ".join(ut) or None


_ETTER_Z = str.maketrans({"æ": "{", "ø": "|", "å": "}"})


def sorteringsnokkel(navn):
    """Nøkkel for norsk alfabetisk rekkefølge uten hensyn til store og små bokstaver: æ, ø og å sist.

    Andre tegn med aksent sorteres som grunnbokstaven (é som e, ü som u). Navnet settes først sammen
    (NFC), så en «å» skrevet som a med løs ring sorteres som å og ikke som a.
    """
    ut = []
    for tegn in unicodedata.normalize("NFC", navn).casefold():
        if tegn in "æøå":
            ut.append(tegn)
        else:
            ut.append("".join(c for c in unicodedata.normalize("NFD", tegn) if not unicodedata.combining(c)))
    return "".join(ut).translate(_ETTER_Z)


JORDRADIUS_KM = 6371.0


def avstand_km(a, b):
    """Storsirkelavstanden i kilometer mellom to punkter [breddegrad, lengdegrad] (haversine)."""
    b1, l1, b2, l2 = math.radians(a[0]), math.radians(a[1]), math.radians(b[0]), math.radians(b[1])
    h = math.sin((b2 - b1) / 2) ** 2 + math.cos(b1) * math.cos(b2) * math.sin((l2 - l1) / 2) ** 2
    return 2 * JORDRADIUS_KM * math.asin(min(1.0, math.sqrt(h)))


# ---------------------------------------------------------------- det som aldri skal ut

# Åtte siffer på rad, i par (22 33 44 55), som 3+2+3 (913 45 678) eller 4+4 (2233 4455), med mellomrom,
# punktum eller bindestrek mellom gruppene, med eller uten +47 foran. Samme skilletegn hele veien.
# To årstall etter hverandre («2021-2022») er ikke et telefonnummer.
_TELEFON = re.compile(r"(?<![\d.,])(?:\+47[ -]?)?(?:\d{8}|\d{2}([ .-])\d{2}\1\d{2}\1\d{2}|\d{3}([ .-])\d{2}\2\d{3}"
                      r"|(?!(?:19[89]\d|20[0-3]\d)[ -](?:19[89]\d|20[0-3]\d))\d{4}[ -]\d{4})(?!\d)")
_NETTADRESSE = re.compile(r"https?://[^\s\"<>]+")
_POSTLEDD = re.compile(r"(?i)(\bpostboks\b|\bpost ?box\b|\bp\.?b\.? ?\d|\bpb\b|\bboks \d|\bserviceboks\b|\bpostadresse\b)")
_PERSONLEDD = re.compile(r"(?i)(\bc/o\b|\bv/|\batt(?:n)?\b[.:]?|\bkontaktperson\b|\bkontakt:|\bdaglig leder\b|"
                         r"\bstyreleder\b|\binnehaver\b|\btlf\b|\btelefon\b(?!veien|vegen)|\be-?post\b)")
# En tittel foran et navn. «Rektorveien 10» og «Rektor Berntsens gate 9» er gatenavn og slipper gjennom.
_TITTEL = re.compile(r"(?i)\b(rektor|styrer|inspektør|avdelingsleder|skoleleder)\b"
                     r"(?!\s+\S+s\s+(?:gate|gata|vei|veg|veien|vegen|plass|allé|alle)\b)")
# Ord som viser at et navn er en skole eller en organisasjon og ikke en person.
_ORGORD = re.compile(
    r"(?i)(\bkommune\b|\bfylkeskommune\b|\bherad\b|\bsuohkan\b|\bgielda\b|\btjïelte\b|\blokalstyre\b|"
    r"\bas\b|\ba/s\b|\bsa\b|\bba\b|\bsti\b|\biks\b|\bkf\b|\bstiftelse|\bstifting|\bforening|\bassociation\b|"
    r"lag\b|skole|skule|skuvla|skuvle|skåvllå|school|gymnas|\bvgs\b|videregående|vidaregåande|akademi|college|lycee|"
    r"montessori|steiner|waldorf|"
    r"oppvekst|senter\b|sentret\b|\bgard\b|opplæring|læring|\btun\b|\bskoler\b|\bskular\b|utdanning|"
    r"\bstaten\b|departement|direktorat|\bkirke|\bmenighet|\bmisjon|samfunn|\bfond\b|\blegat\b)")


def ser_ut_som_telefon(tekst):
    """Sann når teksten har åtte siffer på rad eller i vanlige telefongrupper. En ren nettadresse er
    ikke et telefonnummer, selv om den har åtte siffer i seg."""
    if not tekst or _NETTADRESSE.fullmatch(tekst):
        return False
    return _TELEFON.search(tekst) is not None


def har_person_eller_postledd(tekst):
    """Sann når et navn eller en gateadresse har postboks, «c/o», «v/», «att», kontaktperson, telefon,
    e-post eller en tittel foran et navn i seg."""
    return bool(tekst) and (_POSTLEDD.search(tekst) is not None or _PERSONLEDD.search(tekst) is not None
                            or _TITTEL.search(tekst) is not None)


def mangler_organisasjonsord(navn):
    """Sann når et skolenavn eller eiernavn ikke har noe ord som viser at det er en skole eller en
    organisasjon. Et slikt navn kan være et personnavn og må leses av et menneske."""
    return bool(navn) and _ORGORD.search(navn) is None


def oppdiktet_i_tekst(tekst, navn):
    """Sann når det oppdiktede navnet står som hele ord inne i teksten, uten hensyn til store og små bokstaver."""
    return re.search(r"(?<![\wæøåÆØÅ])" + re.escape(navn) + r"(?![\wæøåÆØÅ])", tekst, re.IGNORECASE) is not None
