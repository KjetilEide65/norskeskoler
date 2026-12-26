"""Gjennomføring i videregående, fra Statistisk sentralbyrå (SSB). Vises for fylker og landet, aldri for skoler.

Brukes av bygg/bygg_data.py. Linjene ligger i mellomlager_ssb/ (bygg/les_ssb.py), og hva som er med, står i
«gjennomforing» i oppsett/tilbud.json. Formen på feltene står i docs/datakontrakt.md punkt 2, 6 og 7.

SSB fører tallene på fylkene slik de var til og med 2019. Derfor passer de ikke i de vanlige seriene: noen av dagens
fylker har tall under en gammel kode, og Innlandet, Agder og Vestland har tall for hvert av de to gamle fylkene.
Koblingen står i mellomlager_ssb/visning/ssb.json. Bygget regner aldri ut et samlet tall for to fylker.
"""
from __future__ import annotations

from bygg import data_regler as regler


class Gjennomforing:
    """b er byggeobjektet, oppsett er «gjennomforing» i oppsett/tilbud.json, visning er visning/ssb.json."""

    def __init__(self, b, oppsett, visning):
        self.b, self.o, self.v = b, oppsett, visning
        try:
            self.inder = list(oppsett["indikatorer"])
            self.varianter = list(visning["variantnavn"])
            self.kobling = {post["nr"]: post for post in visning["fylker"]}
            self.vis_ikke = set(visning["vis_ikke"])
            self.kilde, self.lisens = visning["kilde"], visning["kilde"]["lisens"]
            self.perioder = sorted(visning["kull"])
            self.siste = visning["siste"]
            oppsett["navn"], oppsett["forklaring"], oppsett["forbehold"], oppsett["omraadetekst"]["fylke"], oppsett["omraadetekst"]["land"]
            visning["kildelinje"], self.lisens["navn"], self.lisens["lenke"]
        except (KeyError, TypeError) as feil:
            raise regler.Regelfeil(f"gjennomføring: oppsett/tilbud.json eller visning/ssb.json har ikke riktig form "
                                   f"({type(feil).__name__}: {feil})") from None
        if sorted(self.inder) != sorted(visning["indikatorer"]) or any(
                i not in b.katalog or b.katalog[i]["varianter"] != self.varianter for i in self.inder):
            raise regler.Regelfeil("gjennomføring: indikatorene i oppsett/tilbud.json er ikke de samme som i mellomlager_ssb/")
        if self.siste != self.perioder[-1]:
            raise regler.Regelfeil(f"gjennomføring: siste kull er {self.siste}, men {self.perioder[-1]} er nyest")

    def lesepar(self):
        return {(ind, v) for ind in self.inder for v in self.varianter}

    def forbered(self):
        """Kontrollerer koblingen når linjene er lest: hvert fylke på fastlandet har tall, og ingen kode er glemt."""
        fastland = {nr for nr, f in self.b.fylker.items() if f.get("merke") != "svalbard"}
        if set(self.kobling) != fastland:
            raise regler.Regelfeil(f"gjennomføring: koblingen har fylkene {sorted(self.kobling)}, registeret har {sorted(fastland)}")
        koder = {enhet for par in self.lesepar() for enhet in self.b.ekstra.get(par, {})}
        koblet = {"I"} | self.vis_ikke | {d["enhet"] for post in self.kobling.values() for d in post["ssb"]}
        if koder != koblet:
            raise regler.Regelfeil(f"gjennomføring: SSB har tall for koder uten kobling, eller mangler: {sorted(koder ^ koblet)}")
        for nr, post in self.kobling.items():
            if not any(self.siste in d["kull"] for d in post["ssb"]):
                raise regler.Regelfeil(f"gjennomføring: fylke {nr} har ikke tall for siste kull")

    def _tall(self, enhet, perioder):
        ut = {}
        for ind in self.inder:
            des = self.b.katalog[ind]["desimaler"]
            for v in self.varianter:
                rader = []
                for p in perioder:
                    t = self.b.ekstra.get((ind, v), {}).get(enhet, {}).get(p)
                    if t is None or t[0] != "t" or t[2] is None:
                        raise regler.Regelfeil(f"gjennomføring: {enhet} mangler tall for {ind}|{v} {p}")
                    rader.append([p, regler.avrund(t[1], des), t[2]])
                ut[f"{ind}|{v}"] = {"s": rader}
        return ut

    def fylke(self, nr):
        """Feltet for ett av dagens fylker, eller None når SSB-tallene ikke vises der (Svalbard)."""
        post = self.kobling.get(nr)
        if post is None:
            return None
        return {"tekster": [self.o["omraadetekst"]["fylke"]] + ([post["tekst"]] if post["tekst"] else []),
                "omraader": [{"navn": d["navn"], "tall": self._tall(d["enhet"], d["kull"])} for d in post["ssb"]]}

    def land(self):
        return {"tekster": [self.o["omraadetekst"]["land"]], "omraader": [{"navn": "Hele landet", "tall": self._tall("I", self.perioder)}]}

    # ------------------------------------------------------------ meta.json

    def kildetekster(self, ind):
        """Tekstene slik de er i katalogen og visningsfilen, til oppslaget i oppsett/tekster.json."""
        kat = self.b.katalog[ind]
        return {"navn": kat["navn"], "forklaring": self.v["indikatorer"][ind]["forklaring"], "nBetyr": kat["n_betyr"],
                "kilde": kat["kilde"]["rapport"], "forbehold": kat["forbehold"],
                "aarForbehold": {p: t if isinstance(t, list) else [t] for p, t in kat["aar_forbehold"].items()}}

    def egne_tekster(self):
        return [self.o["navn"], self.o["forklaring"], *self.o["forbehold"], *self.o["omraadetekst"].values()]

    def meta(self, tekster):
        """tekster er {indikator: ferdige tekster}."""
        ind = {}
        for i in self.inder:
            kat, t = self.b.katalog[i], tekster[i]
            ind[i] = {"navn": t["navn"], "kort": self.v["indikatorer"][i]["kort"], "forklaring": t["forklaring"],
                      "enhet": kat["maaleenhet"], "des": kat["desimaler"], "lavBedre": kat["lavBedre"], "nBetyr": t["nBetyr"],
                      "forbehold": t["forbehold"], "aarForbehold": t["aarForbehold"]}
        land = self._tall("I", [self.siste])
        return {"navn": self.o["navn"], "forklaring": self.o["forklaring"], "ind": ind, "variantnavn": dict(self.v["variantnavn"]),
                "perioder": list(self.perioder), "periodenavn": {p: self.v["kull"][p]["navn"] for p in self.perioder},
                "siste": self.siste, "land": {nid: post["s"][0][1:] for nid, post in land.items()},
                "kilde": self.v["kildelinje"], "lenke": self.kilde["tabell"],
                "lisens": {"navn": self.lisens["navn"], "lenke": self.lisens["lenke"]}, "forbehold": list(self.o["forbehold"])}
