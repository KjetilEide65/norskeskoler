"""Tekstene leserne ser ved tallene, og navnene skolene vises med. Brukes av bygg/bygg_data.py.

Katalogene i mellomlageret er skrevet for den som bygger. Det leserne ser, er skrevet for foreldre og står i
oppsett/tekster.json. Filen har to ting for hver indikator:

  tabell       hver tekst slik den er i katalogen eller oppsettet («gammel»), og hva som skjer med den: en ny
               tekst («ny»), eller null når den ikke vises. En rad gjelder ett felt og en eller flere indikatorer.
  indikatorer  de ferdige tekstene, i den rekkefølgen de skal stå.

Bygget stopper når en tekst ikke har noen rad: da er den ikke vurdert. Det stopper også når de ferdige tekstene ikke
er nøyaktig det tabellen gir, så en ny tekst ikke kan bli borte eller stå uten grunnlag. En tekst med tall fra
uttrekket endrer seg når tallene gjør det, og må da vurderes på nytt. I kildetekstene ser vi bort fra dato for
henting og versjonsmerke.

Andre tekster nettstedet selv har skrevet (oppsett/tilbud.json, merkene, ingressene og byggets egne forbehold), skal
stå ordrett i «vurdert».
"""
from __future__ import annotations

import re

from bygg import data_regler as regler

ENKELTFELT = ("forklaring", "nBetyr", "kilde", "navn")
FELT = ENKELTFELT + ("forbehold", "aarForbehold")
MAKS_FORBEHOLD = 3
# Det i en kildetekst som er nytt for hver henting, og som ikke sier noe om teksten er vurdert.
_HENTING = re.compile(r"\d{2}\.\d{2}\.\d{4}|\d{4}-\d{2}-\d{2}[T_][\d:]+")


def _uten_henting(tekst):
    return _HENTING.sub("…", tekst)


def kort(tekst):
    return f"«{tekst[:90]}{'…' if len(tekst) > 90 else ''}»"


class Tekster:
    """oppsett er oppsett/tekster.json."""

    def __init__(self, oppsett):
        try:
            self.ferdige = oppsett["indikatorer"]
            self.vurdert = set(oppsett["vurdert"])
            self.felles = oppsett["felles"]
            self.visningsnavn = oppsett["visningsnavn"]
            self.rader = {}
            for rad in oppsett["tabell"]:
                for ind in rad["gjelder"]:
                    nokkel = self._nokkel(rad["felt"], ind, rad["gammel"])
                    if nokkel in self.rader:
                        raise regler.Regelfeil(f"oppsett/tekster.json har to rader for {rad['felt']} ved {ind}: {kort(rad['gammel'])}")
                    self.rader[nokkel] = rad["ny"]
            for post in self.visningsnavn:
                post["orgnr"], post["registernavn"], post["visningsnavn"]
        except (KeyError, TypeError, AttributeError) as feil:
            raise regler.Regelfeil(f"oppsett/tekster.json har ikke riktig form ({type(feil).__name__}: {feil})") from None
        self.feil = []
        self.brukt = set()

    @staticmethod
    def _nokkel(felt, ind, gammel):
        return felt, ind, _uten_henting(gammel) if felt == "kilde" else gammel

    def slaa_opp(self, felt, ind, gammel):
        """Den nye teksten, eller None når teksten er strøket. En tekst uten rad er ikke vurdert og blir en feil."""
        nokkel = self._nokkel(felt, ind, gammel)
        if nokkel not in self.rader:
            self.feil.append(f"{felt} ved {ind}: {kort(gammel)}")
            return None
        self.brukt.add(nokkel)
        return self.rader[nokkel]

    def liste(self, felt, ind, gamle, ferdig, hvor=""):
        """Kontrollerer at de ferdige tekstene er nøyaktig det tabellen gir for de gamle. Rekkefølgen er den ferdige."""
        nye = {ny for ny in (self.slaa_opp(felt, ind, g) for g in gamle) if ny is not None}
        for tekst in sorted(nye - set(ferdig)):
            self.feil.append(f"{felt}{hvor} ved {ind}: tabellen gir {kort(tekst)}, men den står ikke blant de ferdige tekstene")
        for tekst in ferdig:
            if tekst not in nye:
                self.feil.append(f"{felt}{hvor} ved {ind}: {kort(tekst)} står blant de ferdige tekstene uten at noen tekst i kilden gir den")
        return list(ferdig)

    def for_indikator(self, ind, kilde):
        """De ferdige tekstene for en indikator. kilde er tekstene i katalogen og oppsettet, med feltene i FELT:
        én tekst eller None for ENKELTFELT, en liste for forbehold, og {periode: [tekster]} for aarForbehold."""
        ferdig = self.ferdige.get(ind)
        if ferdig is None:
            self.feil.append(f"{ind} har ingen ferdige tekster")
            return dict(kilde)
        ut = {}
        for felt in ENKELTFELT:
            if felt == "navn" and "navn" not in ferdig:
                ut[felt] = kilde[felt]                 # kildens eget navn på tallet
                continue
            ut[felt], antall_feil = ferdig.get(felt), len(self.feil)
            ny = self.slaa_opp(felt, ind, kilde[felt]) if kilde[felt] is not None else None
            if ny != ut[felt] and len(self.feil) == antall_feil:
                self.feil.append(f"{felt} ved {ind}: den ferdige teksten er ikke den tabellen gir")
        ut["forbehold"] = self.liste("forbehold", ind, kilde["forbehold"], ferdig.get("forbehold", []))
        aar = ferdig.get("aarForbehold", {})
        for p in sorted(set(aar) - set(kilde["aarForbehold"])):
            self.feil.append(f"aarForbehold ved {ind}: kilden har ingen tekst for {p}")
        ut["aarForbehold"] = {}
        for p, gamle in sorted(kilde["aarForbehold"].items()):
            tekster = self.liste("aarForbehold", ind, gamle, aar.get(p, []), f" {p}")
            if tekster:
                ut["aarForbehold"][p] = tekster
        return ut

    def krev_vurdert(self, hvor, tekster):
        """Tekster nettstedet selv har skrevet, skal stå ordrett i «vurdert»."""
        for tekst in tekster:
            if tekst and tekst not in self.vurdert:
                self.feil.append(f"{hvor}: {kort(tekst)}")

    def sett_sammen(self, ind, forbehold, egne):
        """Forbeholdene ved et tall: først de fra kilden, så byggets egne om hva som ikke vises. Høyst tre."""
        ut = list(forbehold) + [t for t in egne if t not in forbehold]
        if len(ut) > MAKS_FORBEHOLD:
            raise regler.Regelfeil(f"{ind} får {len(ut)} forbehold, og skal ha høyst {MAKS_FORBEHOLD}. Stryk eller slå sammen i "
                                   "oppsett/tekster.json: " + " ".join(kort(t) for t in ut))
        return ut

    def ubrukte(self):
        """Radene i tabellen som ingen tekst i kildene treffer lenger."""
        return sorted(f"{felt} ved {ind}: {kort(gammel)}" for felt, ind, gammel in set(self.rader) - self.brukt)

    def stopp_ved_feil(self):
        if self.feil:
            raise regler.Regelfeil(f"{len(self.feil)} tekster er ikke vurdert, eller stemmer ikke med oppsett/tekster.json: "
                                   + "; ".join(self.feil[:15]) + (f" … og {len(self.feil) - 15} til" if len(self.feil) > 15 else ""))
