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
MINSTE_FORDELING = 10       # færre skoler med tall gir ingen fordeling
MINSTE_LIKE = 10            # færre skoler i gruppen utvider regelen for «samme type og størrelse»

_KVANT = tuple(Decimal(1).scaleb(-d) for d in range(7))
_D196 = Decimal("1.96")
_D02 = Decimal("0.2")
_D2 = Decimal(2)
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


# ---------------------------------------------------------------- celler

# Linjene fra mellomlageret holdes i minnet som korte tupler. Første ledd er tilstanden:
#   ("t", v, n, lav, hoy, sd)   tall
#   ("s",)                      skjermet
#   ("o",)                      tom
#   ("u", raa)                  ugyldig, med råverdien
SKJERMET = ("s",)
TOM = ("o",)


def pakk_linje(linje):
    """En linje fra mellomformatet som tuppel. Antallet bak et skjermet tall tas aldri med."""
    st = linje["st"]
    if st == "tall":
        return ("t", linje["v"], linje["n"], linje["lav"], linje["hoy"], linje["sd"])
    if st == "skjermet":
        return SKJERMET
    if st == "tom":
        return TOM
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
    """Elevundersøkelsen: «over» eller «under» når forskjellen er større enn 1,96 standardfeil og minst 0,2."""
    if v is None or sd is None or n is None or land is None or n < MINSTE_ANTALL:
        return None
    d = desimal(v) - desimal(land)
    a = abs(d)
    # a > 1,96 · sd / √n er det samme som a² · n > (1,96 · sd)², og det siste regnes nøyaktig.
    if a >= _D02 and a * a * n > (_D196 * desimal(sd)) ** 2:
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


def nivaa_andel(v, n, land):
    """Andeler i prosent: standardfeilen regnes av landets andel og skolens antall.

    «Over» eller «under» når forskjellen er større enn 1,96 standardfeil og minst 2,0 prosentpoeng.
    """
    if v is None or n is None or land is None or n < MINSTE_ANTALL:
        return None
    p = desimal(land)
    d = desimal(v) - p
    a = abs(d)
    # Standardfeilen i prosentpoeng er √(p · (100 − p) / n). Sammenligningen kvadreres og regnes nøyaktig.
    if a >= _D2 and a * a * n > _D196 * _D196 * p * (_D100 - p):
        return "over" if d > 0 else "under"
    return "som"


def nivaa(regel, t, land):
    """Nivåordet for en pakket linje mot landets pakkede linje, etter indikatorens regel."""
    if regel is None or t is None or land is None or t[0] != "t" or land[0] != "t":
        return None
    if regel == "snitt":
        return nivaa_snitt(t[1], t[5], t[2], land[1])
    if regel == "intervall":
        return nivaa_intervall(t[3], t[4], t[2], land[1])
    if regel == "andel":
        return nivaa_andel(t[1], t[2], land[1])
    raise Regelfeil(f"ukjent nivåregel: {regel!r}")


def faa(t):
    """Sann når tallet bygger på færre enn 20 elever eller svar."""
    return bool(t is not None and t[0] == "t" and t[2] is not None and t[2] < MINSTE_ANTALL)


def teller_i_fordeling(t):
    """Sann når linjen er et tall med minst 20 bak seg, eller et tall uten antall."""
    return t is not None and t[0] == "t" and (t[2] is None or t[2] >= MINSTE_ANTALL)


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

def bidragsstatus(lav, hoy):
    """Udirs regel: «over» når hele intervallet ligger over null, «under» når hele ligger under."""
    if lav is None or hoy is None:
        raise Regelfeil("skolebidrag uten usikkerhetsintervall kan ikke få status")
    if lav > 0:
        return "over"
    if hoy < 0:
        return "under"
    return "som"


# ---------------------------------------------------------------- skoler av samme type og størrelse

BAAND_GS = ((100, "under 100 elever"), (300, "100–299 elever"), (None, "300 elever eller flere"))
BAAND_VGS = ((170, "under 170 elever"), (678, "170–677 elever"), (None, "over 677 elever"))
PROFILNAVN = {"sfb": "bare studieforberedende", "yrk": "bare yrkesfag",
              "begge": "både studieforberedende og yrkesfag"}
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
    """Bare studieforberedende, bare yrkesfag eller begge, av elevtallene. None når ingen av dem har elever."""
    har_sfb, har_yrk = bool(sfb), bool(yrk)
    if har_sfb and har_yrk:
        return "begge"
    if har_sfb:
        return "sfb"
    if har_yrk:
        return "yrk"
    return None


def regeltekst(gruppe, utvidet, baandtekst=None, kommune=None, kostrakode=None, profil=None, periode=None):
    """Setningen som sier hvilke skoler som er med i «skoler av samme type og størrelse».

    utvidet 0: gruppe, størrelsesbånd og kommunetype (grunnskole) eller programprofil (videregående).
    utvidet 1: gruppe og størrelsesbånd. utvidet 2: hele gruppen. Setningen sier hva som faktisk gjelder.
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
    sammenlignbare = (f"kommuner Statistisk sentralbyrå regner som sammenlignbare med {kommune} "
                      f"(KOSTRA-gruppe {kostrakode})")
    if utvidet == 0:
        return f"{stor}{med}{baandtekst}, i {sammenlignbare}"
    if kostrakode is None:
        return f"{stor}{med}{baandtekst}, i hele landet, fordi {kommune} ikke har noen KOSTRA-gruppe"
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

    Andre tegn med aksent sorteres som grunnbokstaven (é som e, ü som u).
    """
    ut = []
    for tegn in navn.casefold():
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

_TELEFON = re.compile(r"(?<!\d)(?:\+47 ?)?(?:\d{8}|\d{2} \d{2} \d{2} \d{2}|\d{3} \d{2} \d{3})(?!\d)")
_PERSONLEDD = re.compile(r"(?:\bc/o\b|\bv/|\batt(?:n)?\b[.:]?|\bpostboks\b|\bpb\.? ?\d)", re.IGNORECASE)


def ser_ut_som_telefon(tekst):
    """Sann når teksten har åtte siffer på rad eller i vanlige telefongrupper."""
    return bool(tekst) and _TELEFON.search(tekst) is not None


def har_person_eller_postledd(tekst):
    """Sann når en gateadresse har «c/o», «v/», «att» eller postboks i seg."""
    return bool(tekst) and _PERSONLEDD.search(tekst) is not None
