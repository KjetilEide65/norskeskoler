# Forslag til nye norskeskoler.no

Et klikkbart utkast til et nettsted om norske grunnskoler og videregående skoler. Utkastet kan deles
og kommenteres.

**Alle skoler, steder og tall i denne versjonen er oppdiktet.** Navnene er sjekket mot Nasjonalt
skoleregister 18.12.2026, slik at ingen av dem er navnet på en virkelig skole. En versjon med ekte,
åpne data er under arbeid.

## Innhold

- `nettside/index.html` er introduksjonen til kommentarrunden («Om forslaget»).
- `nettside/forside.html`, `skole.html`, `lister.html`, `sammenlign.html`, `kommune.html` og
  `om-tallene.html` er selve utkastet.
- `nettside/dataforslag.html` er forslaget til hvilke tall nettstedet skal vise.
- `nettside/assets/data.js` lager eksempeldataene. `app.js` har ramme, søk og diagrammer, `sider.js`
  tegner sidene, og `stil.css` er hele designet.

## Se utkastet lokalt

```bash
cd nettside && python3 -m http.server 8000
```

## Publisering

Arbeidsflyten `.github/workflows/publiser.yml` legger innholdet i `nettside/` ut på GitHub Pages hver
gang noe der endres på `main`. Siden er merket slik at søkemotorer ikke skal vise den.

## Kommentarfunksjonen

Hver del av en side som er merket med `data-km`, får en gul «Kommenter»-knapp. Kommentarene lagres i
nettleseren til den som skriver, og leveres slik `nettside/assets/kommentar-oppsett.js` sier: samlet i
én e-post, eller rett inn i et Google-skjema. «Kopier alle» virker uansett.
