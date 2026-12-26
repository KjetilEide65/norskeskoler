/* Norske skoler – felleskoden for alle sidene.

   Ett globalt navnerom: NS. Innhold, i denne rekkefølgen:
     1. Små hjelpere
     2. Henting av datafiler (med hurtiglager i minnet)
     3. Formatering av tall, celler, antall og perioder
     4. Oppslag i meta.json (indikator, variant, gruppe, siste periode)
     5. Rammen: topp, meny, søk, merket for prøveversjon og bunnen
     6. Søk over sok.json
     7. Komponenter: nivåmerke, merker, rad mot kommune/fylke/land, fordelingsstrek, mestringsnivå, tidsserie,
        forklaringsboks, skolens bidrag
     8. Feilmeldinger, innhold som tegnes først når det åpnes, og oppstart

   Reglene koden følger, står i docs/beslutninger.md og docs/datakontrakt.md. De viktigste:
   - Nettleseren regner ikke ut tall og runder aldri. Den formaterer bare.
   - Antallet bak et tall vises sammen med tallet, og aldri når cellen ikke er et tall.
   - Ingen plassnummer og ingen rangering.
   Beskrivelse for dem som lager sider: docs/sider.md. */
(function () {
  "use strict";
  const NS = (window.NS = window.NS || {});

  /* ================= 1. Små hjelpere ================= */
  const $ = (s, el) => (el || document).querySelector(s);
  const $$ = (s, el) => Array.from((el || document).querySelectorAll(s));
  const esc = (t) => String(t == null ? "" : t).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const klem = (v, a, b) => Math.max(a, Math.min(b, v));
  let lopenr = 0;
  NS.$ = $; NS.$$ = $$; NS.esc = esc;
  NS.id = (forstavelse) => (forstavelse || "ns") + "-" + ++lopenr;
  NS.param = (navn) => new URLSearchParams(location.search).get(navn);
  NS.storForbokstav = (t) => (t ? t.charAt(0).toUpperCase() + t.slice(1) : "");
  /* Setter punktum etter en setning som mangler det. */
  NS.setning = (t) => { t = String(t == null ? "" : t).trim(); return !t || /[.!?][»")]?$/.test(t) ? t : t + "."; };
  NS.lenke = {
    skole: (orgnr) => "skole.html?id=" + encodeURIComponent(orgnr),
    kommune: (nr) => "kommune.html?id=" + encodeURIComponent(nr),
    fylke: (nr) => "fylke.html?id=" + encodeURIComponent(nr)
  };

  /* ================= 2. Henting av datafiler ================= */
  NS.DATA = "data/";
  NS.M = null; // meta.json, satt når den er hentet
  const lager = new Map();

  function hentJson(adresse, valg) {
    return fetch(adresse, valg).then((svar) => {
      if (!svar.ok) { const f = new Error("Fikk ikke hentet " + adresse + " (" + svar.status + ")"); f.status = svar.status; throw f; }
      return svar.json();
    });
  }
  function feil404(hva) { const f = new Error("Ukjent " + hva); f.status = 404; return Promise.reject(f); }

  /* meta.json hentes alltid med «no-cache», så nettleseren spør tjeneren om den er ny. */
  NS.meta = function () {
    if (!lager.has("meta.json")) {
      const p = hentJson(NS.DATA + "meta.json", { cache: "no-cache" }).then((m) => (NS.M = m));
      lager.set("meta.json", p);
      p.catch(() => lager.delete("meta.json"));
    }
    return lager.get("meta.json");
  };
  /* Alle andre filer hentes med ?v=<meta.versjon>, så en gammel kopi aldri blandes med ny. */
  NS.hent = function (sti) {
    if (sti === "meta.json") return NS.meta();
    if (!lager.has(sti)) {
      const p = NS.meta().then((m) => hentJson(NS.DATA + sti + "?v=" + encodeURIComponent(m.versjon)));
      lager.set(sti, p);
      p.catch(() => lager.delete(sti));
    }
    return lager.get(sti);
  };
  /* Som NS.hent, men gir null når filen ikke finnes (404). Andre feil kastes videre. */
  NS.hentValgfri = (sti) => NS.hent(sti).catch((f) => { if (f && f.status === 404) return null; throw f; });
  NS.hentSkole = (orgnr) => (/^\d{9}$/.test(orgnr || "") ? NS.hent("skole/" + orgnr + ".json") : feil404("skole"));
  NS.hentKommune = (nr) => (/^\d{4}$/.test(nr || "") ? NS.hent("kommune/" + nr + ".json") : feil404("kommune"));
  NS.hentFylke = (nr) => (/^\d{2}$/.test(nr || "") ? NS.hent("fylke/" + nr + ".json") : feil404("fylke"));
  NS.hentLand = () => NS.hent("land.json");
  NS.hentSok = () => NS.hent("sok.json");
  NS.hentListe = (gruppe) => (/^(b|u|vgs)$/.test(gruppe || "") ? NS.hent("liste/" + gruppe + ".json") : feil404("liste"));
  NS.finnesIkke = (feil) => !!feil && feil.status === 404;

  /* ================= 3. Formatering ================= */
  const NBSP = "\u00a0", MINUS = "\u2212";
  const CELLETEKST = { s: "Skjermet av Utdanningsdirektoratet av hensyn til personvern", u: "Tallet i kilden er åpenbart feil", g: "Skolen har ikke trinnet", x: "Vises ikke", "null": "Ikke publisert" };
  const CELLEKORT = { s: "Skjermet", u: "Feil i kilden", g: "Har ikke trinnet", x: "Vises ikke", "null": "Ikke publisert" };

  /* Tall med desimalkomma, mellomrom som tusenskille og ekte minustegn. Runder aldri:
     des fyller bare på med nuller. Har tallet flere desimaler enn des, vises alle. */
  NS.tall = function (v, des) {
    if (typeof v !== "number" || !isFinite(v)) return "";
    const a = Math.abs(v);
    let s = String(a);
    if (/e/i.test(s)) s = a.toLocaleString("en-US", { useGrouping: false, maximumFractionDigits: 20 });
    const deler = s.split(".");
    let brok = deler[1] || "";
    while (brok.length < (des || 0)) brok += "0";
    return (v < 0 ? MINUS : "") + deler[0].replace(/\B(?=(\d{3})+(?!\d))/g, NBSP) + (brok ? "," + brok : "");
  };
  NS.erTall = (c) => typeof c === "number" && isFinite(c);
  /* "tall", "s", "u", "g", "x" eller "null" (ikke publisert, også når raden mangler). */
  NS.cellekode = (c) => (NS.erTall(c) ? "tall" : c === "s" || c === "u" || c === "g" || c === "x" ? c : "null");
  /* Teksten for en celle som ikke er et tall. kort = true gir kortformen for trange tabeller. */
  NS.celletekst = function (c, kort) {
    const k = NS.cellekode(c);
    if (k === "tall") return "";
    if (kort) return CELLEKORT[k];
    return (NS.M && NS.M.celletekst && NS.M.celletekst[k]) || CELLETEKST[k];
  };

  /* Oppslag: tar både "eu.trivsel|10" og "eu.trivsel". */
  NS.del = (nokkel) => { const i = String(nokkel).indexOf("|"); return i < 0 ? [String(nokkel), null] : [nokkel.slice(0, i), nokkel.slice(i + 1)]; };
  NS.nokkel = (ind, variant) => ind + "|" + variant;
  NS.ind = (nokkel) => (NS.M && NS.M.ind && NS.M.ind[NS.del(nokkel)[0]]) || null;
  NS.des = (nokkel) => { const d = NS.ind(nokkel); return d && d.des != null ? d.des : 0; };

  /* Tallverdien som tekst, med prosenttegn når måleenheten er prosent. Tom tekst når cellen ikke er et tall. */
  NS.verdi = function (c, nokkel) {
    if (!NS.erTall(c)) return "";
    const d = NS.ind(nokkel);
    return NS.tall(c, d ? d.des : 0) + (d && d.enhet === "prosent" ? NBSP + "%" : "");
  };
  /* Måleenheten slik den står i meta.json, eller tom tekst for prosent (da står tegnet ved tallet).
     Er tallet en median (forklaringen sier «(medianen)»), står det i enheten: «dager for eleven i midten». */
  NS.enhet = function (nokkel) {
    const d = NS.ind(nokkel);
    if (!d || !d.enhet || d.enhet === "prosent") return "";
    return d.enhet + (/\(medianen\)/i.test(d.forklaring || "") ? " for eleven i midten" : "");
  };
  /* Overgangstallene har kalenderår som periode. «2025» gjelder elevene fra 2024-25 og hvor de var 1. oktober 2025.
     Gir en forklarende linje, eller tom tekst for andre tall. */
  NS.periodenote = function (nokkel, periode) {
    if (!/^vovergang\./.test(String(nokkel)) || !/^\d{4}$/.test(periode || "")) return "";
    return "Elevene fra " + (Number(periode) - 1) + "-" + periode.slice(2) + ", status 1. oktober " + periode;
  };

  /* Hva antallet teller. Regelen er enkel og leser indikatorens nBetyr:
       begynner den med «Antall lærere»      -> lærere
       inneholder den «svar» (svart, svar)   -> svar
       begynner den med «Antall elever»      -> elever
       ellers (også når nBetyr mangler)      -> «i grunnlaget» */
  NS.antallord = function (nokkel, n) {
    const t = (NS.ind(nokkel) || {}).nBetyr || "";
    if (/^Antall lærere/i.test(t)) return n === 1 ? "lærer" : "lærere";
    if (/svar/i.test(t)) return "svar";
    if (/^Antall elever/i.test(t)) return n === 1 ? "elev" : "elever";
    return "i grunnlaget";
  };
  /* «189 svar», «229 elever». Tom tekst når n mangler. Kall den bare for celler som er tall. */
  NS.antall = (n, nokkel) => (NS.erTall(n) ? NS.tall(n, 0) + NBSP + NS.antallord(nokkel, n) : "");
  /* Setningen som vises ved tall der lavt er best (lavBedre i meta.json). */
  NS.LAVBEDRE = "For dette tallet er et lavt tall bra.";
  /* «få elever», «få svar» eller «få lærere», etter hva antallet teller. */
  NS.faaord = (nokkel) => { const o = NS.antallord(nokkel, 2); return "få " + (o === "i grunnlaget" ? "elever" : o); };
  /* Teksten som vises når tallet bygger på færre enn 20 (faa er sann). */
  NS.faatekst = (nokkel) => NS.storForbokstav(NS.faaord(nokkel)) + ", tallet svinger mye fra år til år.";

  /* En celle som HTML. rad er [periode, celle, n]. valg: kort (kortform for celler uten tall), n (vis antallet, standard ja). */
  NS.celle = function (rad, nokkel, valg) {
    valg = valg || {};
    const c = rad ? rad[1] : null, kode = NS.cellekode(c);
    if (kode !== "tall") {
      return '<span class="celle celle--' + (kode === "null" ? "ip" : kode) + '"' + (valg.kort ? ' title="' + esc(NS.celletekst(c)) + '"' : "") + ">" + esc(NS.celletekst(c, valg.kort)) + "</span>";
    }
    const n = valg.n === false ? "" : NS.antall(rad[2], nokkel);
    return '<span class="celle celle--tall"><span class="celle__v tall">' + esc(NS.verdi(c, nokkel)) + "</span>" + (n ? ' <span class="celle__n">' + esc(n) + "</span>" : "") + "</span>";
  };

  /* Hvorfor et tall ikke vises (cellen «x»). Grunnen varierer, og står ferdig i forbeholdene for tallet i meta.json: det er
     de som sier at noe «vises ikke». hvem: "skole" når cellen gjelder en skole. Da utelates forbeholdet som bare gjelder
     kommuner og fylker. Uten nokkel (en tabell med flere tall) gis en felles forklaring. */
  const X_FELLES = "Tallet kunne røpet noe Utdanningsdirektoratet har skjermet, eller det gjelder svært få personer. Mobbetall for skoler og kommuner før 2023-24 vises heller ikke, fordi de ble skjermet på en annen måte. Forklaringen til hvert tall sier hva som gjelder.";
  NS.visesikke = function (nokkel, hvem) {
    const grunner = ((nokkel && NS.ind(nokkel)) || {}).forbehold || [];
    let t = grunner.filter((x) => /vises (heller )?ikke/i.test(x));
    if (hvem === "skole") { const s = t.filter((x) => !/^Tall for kommuner og fylker/.test(x)); if (s.length) t = s; }
    return t.length ? t.join(" ") : X_FELLES;
  };
  /* Fotnote til en tabell eller rad som bruker kortformene. koder: { s: 1, null: 1, … } for kodene som er brukt.
     nokkel (og hvem, som i NS.visesikke) gir grunnen for akkurat det tallet når noe ikke vises. */
  NS.cellenote = function (koder, nokkel, hvem) {
    const ut = [];
    ["s", "u", "g", "x", "null"].forEach((k) => {
      if (!koder || !koder[k]) return;
      const full = NS.celletekst(k === "null" ? null : k);
      if (k === "x") ut.push(CELLEKORT.x + ": " + NS.visesikke(nokkel, hvem));
      else if (full !== CELLEKORT[k]) ut.push(CELLEKORT[k] + ": " + full + ".");
    });
    return ut.length ? '<p class="cellenote">' + esc(ut.join(" ")) + "</p>" : "";
  };

  /* Skoler uten yrkesfag har ikke tall for elevene på Vg2 yrkesfag. I tabeller med mange skoler står det da en strek i stedet for
     «Ikke publisert», og NS.YRKNOTE under tabellen. Kilden skiller ikke mellom «ingen elever» og «ingen tall». */
  NS.YRKNOTE = "Strek (–) i kolonnene om Vg2 yrkesfag betyr at kilden ikke har tall for slike elever ved skolen. Det gjelder blant annet skoler uten yrkesfag.";
  NS.yrkstrek = (rad, nokkel) => (/^vovergang\.yrk\./.test(String(nokkel)) && NS.cellekode(rad ? rad[1] : null) === "null"
    ? '<span class="celle" title="Kilden har ikke tall for elever på Vg2 yrkesfag ved skolen"><span aria-hidden="true">–</span><span class="sr">Ingen tall for elever på Vg2 yrkesfag</span></span>' : "");
  /* «Eies av Akademiet, som også eier norskeskoler.no»: kortformen av eiers skoletekst, til radene i lister og tabeller. */
  NS.egentekst = () => NS.storForbokstav(((NS.M && NS.M.eier && NS.M.eier.skoletekst) || "").replace(/^Denne skolen /, "").replace(/\.$/, ""));

  /* Er skolen en av eierens? Listen står i meta.json. */
  NS.erEgen = (orgnr) => (((NS.M && NS.M.eier) || {}).skoler || []).indexOf(orgnr) >= 0;
  /* Eierlinjen som liten tekst under navnet på en av eierens skoler, ellers tom tekst. */
  NS.egenlinje = (orgnr) => (NS.erEgen(orgnr) && NS.egentekst() ? '<small class="radmerke">' + esc(NS.egentekst()) + "</small>" : "");

  NS.dato = (iso) => { const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || ""); return m ? m[3] + "." + m[2] + "." + m[1] : ""; };
  /* Datoene kildene er hentet: «25. og 26.12.2026». Er det flere måneder, skrives datoene fullt ut. */
  NS.hentetdatoer = function (m) {
    const d = ((m && m.kilder) || []).map((k) => NS.dato(k.hentet)).filter((x, i, l) => x && l.indexOf(x) === i)
      .sort((a, b) => (a.split(".").reverse().join() < b.split(".").reverse().join() ? -1 : 1));
    if (!d.length) return NS.dato(m && m.hentet);
    const siste = d[d.length - 1], likt = d.every((x) => x.slice(3) === siste.slice(3));
    return NS.og(d.map((x) => (likt && x !== siste ? x.slice(0, 3) : x)));
  };
  /* Skoleårene bak en periode for skolebidrag: «2024+2025» er skoleårene 2023-24 og 2024-25. */
  NS.skoleaar = function (periode) {
    return String(periode || "").split("+").map((a) => (/^\d{4}$/.test(a) ? (Number(a) - 1) + "-" + a.slice(2) : a));
  };
  /* «8.–10. trinn» for en liste trinn fra elevtallet. Tar "1"–"10" og "vg1"–"vg3". */
  NS.trinntekst = function (trinn) {
    const gs = trinn.filter((t) => /^\d+$/.test(t)).map(Number).sort((a, b) => a - b);
    const vg = trinn.filter((t) => /^vg\d$/.test(t)).map((t) => Number(t.slice(2))).sort((a, b) => a - b);
    const spenn = (liste, f) => {
      const ut = [];
      liste.forEach((t) => { const s = ut[ut.length - 1]; if (s && s[1] === t - 1) s[1] = t; else ut.push([t, t]); });
      return ut.map((s) => (s[0] === s[1] ? f(s[0]) : f(s[0]) + "–" + f(s[1])));
    };
    const og = (l) => (l.length > 1 ? l.slice(0, -1).join(", ") + " og " + l[l.length - 1] : l.join(""));
    const ut = [];
    if (gs.length) ut.push(og(spenn(gs, (t) => t + ".")) + " trinn");
    if (vg.length) ut.push(og(spenn(vg, (t) => "Vg" + t)));
    return ut.join(" og ");
  };
  /* Navn på kommune og fylke i løpende tekst. Svalbard er verken kommune eller fylke. */
  NS.stedsnavn = function (type, sted) {
    if (!sted) return "";
    if (sted.nr === "2100" || sted.nr === "21") return sted.navn;
    return sted.navn + (type === "fylke" ? " fylke" : " kommune");
  };

  /* ================= 4. Oppslag i meta.json ================= */
  NS.variantnavn = (variant) => (NS.M && NS.M.variantnavn && NS.M.variantnavn[variant]) || String(variant == null ? "" : variant);
  NS.gruppenavn = (g) => ((NS.M && NS.M.grupper && NS.M.grupper[g]) || {}).navn || g;
  NS.gruppeflertall = (g) => ((NS.M && NS.M.grupper && NS.M.grupper[g]) || {}).flertall || "skoler";
  /* Sammenligningsgruppen et tall hører til (datakontrakten punkt 1). */
  NS.gruppe = function (nokkel) {
    const d = NS.del(nokkel), v = d[1] || "";
    if (/^([1-7]|1-4|5-7|1-7)$/.test(v)) return "b";
    if (/^(8|9|10|8-10)$/.test(v)) return "u";
    if (/^vg/.test(v)) return "vgs";
    const def = NS.ind(nokkel);
    return def && def.vis && def.vis.vgs ? "vgs" : "gs";
  };
  NS.sistePeriode = function (nokkel) { const d = NS.del(nokkel), def = NS.ind(nokkel); return (def && def.siste && def.siste[d[1]]) || null; };
  NS.perioder = function (nokkel) { const d = NS.del(nokkel), def = NS.ind(nokkel); return (def && def.perioder && def.perioder[d[1]]) || []; };
  /* Raden [periode, celle, n] for en periode i en serie, eller null. */
  NS.rad = function (serie, periode) {
    if (!serie) return null;
    for (let i = serie.length - 1; i >= 0; i--) if (serie[i][0] === periode) return serie[i];
    return null;
  };
  /* Raden for siste periode (meta.ind[..].siste). post er {s: serie} fra en skole-, kommune-, fylkes- eller landsfil. */
  NS.siste = function (post, nokkel) {
    if (!post || !post.s || !post.s.length) return null;
    const p = NS.sistePeriode(nokkel);
    return p ? NS.rad(post.s, p) : post.s[post.s.length - 1];
  };
  /* Er varianten merket «inntak» (viser hva elevene kunne da de begynte)? */
  NS.erInntak = function (nokkel) {
    const d = NS.del(nokkel), def = NS.ind(nokkel);
    return !!def && Object.keys(def.vis || {}).some((g) => (def.vis[g].inntak || []).indexOf(d[1]) >= 0);
  };

  /* «a, b og c» */
  NS.og = (l) => (l.length > 1 ? l.slice(0, -1).join(", ") + " og " + l[l.length - 1] : l.join(""));
  /* Navnet på et tall: kortnavnet og varianten, «Trivsel, 10. trinn». Varianten «alle» skrives ikke.
     medHtml = true gir HTML der varianten står i en egen <span class="tallkort__variant">. */
  NS.tallnavn = function (nokkel, medHtml) {
    const d = NS.ind(nokkel) || {}, v = NS.del(nokkel)[1], vis = v && v !== "alle";
    if (!medHtml) return (d.kort || String(nokkel)) + (vis ? ", " + NS.variantnavn(v) : "");
    return esc(d.kort || nokkel) + (vis ? ' <span class="tallkort__variant">' + esc(NS.variantnavn(v)) + "</span>" : "");
  };
  /* Nøklene som vises for en sammenligningsgruppe (b, u, vgs eller gs) i en del (meta.deler[].id), i rekkefølgen fra oppsettet:
     hoved er hovedtallene (også variantene merket «inntak»), flere er tallene som kan åpnes.
     Indikatorer med rang svarprosent, detalj, elevtall og program er ikke med: de vises sammen med tallet de hører til. */
  NS.nokler = function (gruppe, delId) {
    const hoved = [], flere = [];
    Object.keys((NS.M && NS.M.ind) || {}).forEach((ind) => {
      const d = NS.M.ind[ind], v = d.vis && d.vis[gruppe];
      if (!v || (delId && d.del !== delId)) return;
      const h = (v.hoved || []).concat(v.inntak || []), f = v.flere || [];
      if (d.rang === "hoved") { h.forEach((x) => hoved.push(NS.nokkel(ind, x))); f.forEach((x) => flere.push(NS.nokkel(ind, x))); }
      else if (d.rang === "flere") h.concat(f).forEach((x) => flere.push(NS.nokkel(ind, x)));
    });
    return { hoved: hoved, flere: flere };
  };

  /* ================= 5. Rammen ================= */
  const BUNNTEKST = "norskeskoler.no eies av Akademiet, som selv driver private skoler. Akademiets skoler vises med de samme tallene og de samme reglene som alle andre.";
  const LOGO = '<svg width="34" height="34" viewBox="0 0 34 34" aria-hidden="true"><rect width="34" height="34" rx="8" fill="#1B4B8F"/><path d="M7.5 15.5 17 8l9.5 7.5" fill="none" stroke="#fff" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/><rect x="10" y="19" width="3.4" height="7" rx="1" fill="#fff"/><rect x="15.3" y="16.5" width="3.4" height="9.5" rx="1" fill="#fff"/><rect x="20.6" y="21" width="3.4" height="5" rx="1" fill="#fff"/></svg>';
  const SOKIKON = '<svg width="20" height="20" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="9" cy="9" r="6"/><path d="m14 14 4 4"/></svg>';
  NS.MENY = [["forside", "index.html", "Forside"], ["lister", "lister.html", "Lister"], ["sammenlign", "sammenlign.html", "Sammenlign"], ["omtallene", "om-tallene.html", "Om tallene"]];

  function byggRamme() {
    const side = document.body.dataset.side || "";
    const hopp = document.createElement("a"); hopp.className = "hopp"; hopp.href = "#innhold"; hopp.textContent = "Hopp til innholdet";
    const prove = document.createElement("div");
    prove.className = "prove"; prove.setAttribute("role", "note"); prove.setAttribute("aria-label", "Om prøveversjonen");
    prove.innerHTML = '<div class="prove__inn"><span class="prove__merke">Prøveversjon</span>' +
      '<p class="prove__tekst"><span class="sr">Prøveversjon. </span><span data-prove-tekst>Tallene er hentet fra offentlige kilder og kan inneholde feil.</span></p>' +
      '<button type="button" class="prove__km" data-km-apne>Meld feil eller kommenter <span class="km-antall" data-km-antall hidden>0</span></button></div>';
    document.body.prepend(prove); document.body.prepend(hopp);

    const topp = $("[data-topp]");
    if (topp) {
      topp.className = "topp";
      topp.innerHTML = '<div class="ramme topp__inn"><a class="logo" href="index.html">' + LOGO + "<span>Norske skoler</span></a>" +
        '<nav class="meny" aria-label="Hovedmeny">' + NS.MENY.map((m) => '<a href="' + m[1] + '"' + (m[0] === side ? ' aria-current="page"' : "") + ">" + m[2] + "</a>").join("") + "</nav>" +
        (side === "forside" ? "" : NS.sokHtml({ liten: true })) + "</div>";
    }
    const bunn = $("[data-bunn]");
    if (bunn) {
      bunn.className = "bunn";
      bunn.innerHTML = '<div class="ramme"><div class="bunn__rad">' +
        '<div class="bunn__om"><a class="logo logo--liten" href="index.html">' + LOGO + "<span>Norske skoler</span></a>" +
        '<p class="bunn__eier" data-eiertekst>' + esc(BUNNTEKST) + "</p></div>" +
        '<nav aria-label="Lenker i bunnen"><ul>' + NS.MENY.map((m) => '<li><a href="' + m[1] + '">' + (m[0] === "forside" ? "Finn skole" : m[2]) + "</a></li>").join("") + "</ul></nav></div>" +
        '<div class="bunn__under"><span>Inneholder data under NLOD, tilgjengeliggjort på data.udir.no</span><span>Gjennomføring i videregående: Statistisk sentralbyrå (CC BY 4.0)</span><span>Kommuneinndeling: © Kartverket (CC BY 4.0)</span><a href="om-tallene.html">Om tallene</a><a href="om-tallene.html#feil">Meld feil</a><a href="mailto:post@norskeskoler.no">post@norskeskoler.no</a></div></div>';
    }
    const hoved = $("main");
    if (hoved && !hoved.hasAttribute("tabindex")) hoved.setAttribute("tabindex", "-1");
    /* <div data-sokplass></div> i en side byttes ut med det store søkefeltet. */
    $$("[data-sokplass]").forEach((el) => { el.outerHTML = NS.sokHtml({ id: el.dataset.sokplass || "", hint: el.dataset.hint || "" }); });
    $$("[data-sok]").forEach(NS.sok);
  }
  function fyllRamme(m) {
    const t = $("[data-prove-tekst]");
    if (t) t.textContent = "Tallene er hentet fra offentlige kilder " + NS.hentetdatoer(m) + " og kan inneholde feil.";
    const p = $(".prove"); if (p && m.proveversjon === false) p.classList.add("prove--av");
    const e = $("[data-eiertekst]"); if (e && m.eier && m.eier.bunntekst) e.textContent = m.eier.bunntekst;
  }

  /* ================= 6. Søk ================= */
  /* HTML for et søkefelt. valg: liten (den smale utgaven i toppen), id, hint (tekst i feltet). */
  NS.sokHtml = function (valg) {
    valg = valg || {};
    const id = valg.id || NS.id("sok"), etikett = "Søk etter skole, kommune eller fylke";
    if (!/^[A-Za-z][\w-]*$/.test(id)) throw new Error("Ugyldig id for søkefeltet");
    return '<form class="sok' + (valg.liten ? " sok--liten" : "") + '" role="search" data-sok>' +
      '<label class="sr" for="' + id + '">' + etikett + "</label>" +
      '<div class="sok__felt">' + SOKIKON +
      '<input id="' + id + '" type="search" role="combobox" aria-expanded="false" aria-autocomplete="list" aria-controls="' + id + '-liste" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="' + esc(valg.hint || (valg.liten ? "Søk etter skole eller sted" : etikett)) + '">' +
      '<button type="submit"' + (valg.liten ? ' tabindex="-1"' : "") + ">Søk</button></div>" +
      '<ul class="sok__liste" id="' + id + '-liste" role="listbox" aria-label="Søkeforslag" hidden></ul>' +
      '<p class="sr" role="status" aria-live="polite" data-sok-status></p></form>';
  };

  /* Små og store bokstaver er like, æ/ø/å kan skrives ae/o/a (og å som aa), og aksenter ses bort fra. */
  NS.sokenorm = (t) => String(t || "").toLowerCase().replace(/æ/g, "ae").replace(/ø/g, "o").replace(/å/g, "a")
    .normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/aa/g, "a").replace(/[^a-z0-9]+/g, " ").trim();

  const GRUPPETEKST = { b: "Barnetrinn", u: "Ungdomstrinn", bu: "Barne- og ungdomstrinn", v: "Videregående", bv: "Barnetrinn og videregående", uv: "Ungdomstrinn og videregående", buv: "Grunnskole og videregående" };
  let sokeindeks = null;
  function lagSokeindeks(d) {
    const fylke = {}; (d.fylker || []).forEach((f) => (fylke[f[0]] = f[1]));
    const antallNavn = {}; (d.kommuner || []).forEach((k) => (antallNavn[k[1]] = (antallNavn[k[1]] || 0) + 1));
    const kommune = {};
    (d.kommuner || []).forEach((k) => (kommune[k[0]] = { navn: k[1], fylke: fylke[k[2]] || "", vis: antallNavn[k[1]] > 1 && fylke[k[2]] ? k[1] + " (" + fylke[k[2]] + ")" : k[1] }));
    const post = (type, navn, under, href, ekstra) => { const n = NS.sokenorm(navn); return { type: type, navn: navn, under: under, href: href, n: n, ord: n.split(" "), ekstra: NS.sokenorm(ekstra || "") }; };
    const register = d.registernavn || {}; // navnet i skoleregisteret, når siden viser et annet
    const skolekommune = {}; (d.skoler || []).forEach((s) => (skolekommune[s[0]] = s[2]));
    return {
      kommune: kommune,
      skolekommune: skolekommune,
      skoler: (d.skoler || []).map((s) => { const k = kommune[s[2]] || { vis: "", navn: "" }; return post("skole", s[1], [k.vis, GRUPPETEKST[s[3]] || ""].filter(Boolean).join(" · "), NS.lenke.skole(s[0]), k.navn + " " + s[0] + " " + (register[s[0]] || "")); }),
      steder: (d.kommuner || []).map((k) => post("kommune", k[1], "Kommune" + (fylke[k[2]] && fylke[k[2]] !== k[1] ? " i " + fylke[k[2]] : ""), NS.lenke.kommune(k[0])))
        .concat((d.fylker || []).map((f) => post("fylke", f[1], "Fylke", NS.lenke.fylke(f[0]))))
    };
  }
  /* Indeksen over sok.json, hentet én gang. Gir også kommune[nr].vis (navnet, med fylket når to kommuner heter det samme)
     og skolekommune[orgnr] (kommunenummeret til en skole). */
  NS.sokeindeks = () => sokeindeks || (sokeindeks = NS.hentSok().then(lagSokeindeks).catch((f) => { sokeindeks = null; throw f; }));

  /* Poeng for ett treff, lavest er best:
       0 navnet begynner med søket, og søket slutter ved et ordskille («ris» treffer «Ris skole»)
       1 navnet begynner med søket («ris» treffer «Risør»)
       2 alle søkeordene står først i et ord i navnet
       3 og 4 alle søkeordene finnes et sted i navnet, kommunenavnet eller organisasjonsnummeret
      -1 ikke treff */
  function sokepoeng(p, q, qord) {
    if (p.n === q || p.n.indexOf(q + " ") === 0) return 0;
    if (p.n.indexOf(q) === 0) return 1;
    if (qord.every((o) => p.ord.some((w) => w.indexOf(o) === 0))) return 2;
    const alt = p.n + " " + p.ekstra;
    if (qord.every((o) => alt.indexOf(o) >= 0)) return alt.split(" ").some((w) => w.indexOf(qord[0]) === 0) ? 3 : 4;
    return -1;
  }
  /* Ord folk ofte skriver i søket uten at de står i navnet: «Prestrud barneskole» heter «Prestrud skole». */
  const SKOLEORD = /^(skole|skolen|skule|skulen|barneskole|barneskolen|barneskule|barneskulen|ungdomsskole|ungdomsskolen|ungdomsskule|ungdomsskulen|grunnskole|grunnskolen|grunnskule|videregaende|vgs)$/;
  /* Fag og utdanningsprogram folk søker på. Søket finner bare skoler og steder, og sier da hvor fagene står. Ordene er skrevet
     slik NS.sokenorm gir dem. Den første gruppen gjelder også når ordet er lengre («elektrofag»), den andre bare hele ord. */
  const FAGORD = /(^| )((elektro|elektrik|rorlegg|tomrer|tomrar|snekker|murer|betong|byggfag|bygg og anlegg|anleggs|frisor|helsefag|helsearbeid|helse og|barne og ungdomsarb|barnearbeid|oppvekstfag|kokk|servitor|restaurantfag|matfag|bilfag|bilmek|mekaniker|sveis|industrifag|industrimek|teknologifag|datafag|dataelektro|informasjonstek|medieprod|medier og kom|salgsfag|salg og|reiselivsfag|landbruksfag|gartner|akvakultur|skogbruk|blomsterdek|hudpleie|tannhelse|apotektek|ambulanse|idrettsfag|idrettslin|toppidrett|studiespes|studieforb|programomrad|utdanningsprog|yrkesfag|laerefag|valgfag|fremmedsprak|arbeidslivsfag)[a-z]*|pabygg|pabygging|naturbruk|kunst|handverk|helse|bygg|medier|service|salg|data|realfag|musikk|dans|drama|spansk|tysk|fransk)( |$)/;
  NS.FAGSVAR = "Søket finner ikke fag eller utdanningsprogram. Leter du etter en videregående skole? Søk etter fylket, og velg utdanningsprogram på fylkessiden. Fag på 8.–10. trinn står på siden til hver skole.";
  NS.erFagord = (tekst) => FAGORD.test(NS.sokenorm(tekst));
  /* Er to ord like når vi tåler én skrivefeil (én bokstav for mye, for lite eller feil, eller to nabobokstaver som er byttet om)? */
  function nestenLik(a, b) {
    if (a === b) return true;
    const la = a.length, lb = b.length;
    if (Math.abs(la - lb) > 1) return false;
    let i = 0; while (i < la && i < lb && a[i] === b[i]) i++;
    let j = 0; while (j < la - i && j < lb - i && a[la - 1 - j] === b[lb - 1 - j]) j++;
    if (la === lb && la - i - j === 2 && a[i] === b[i + 1] && a[i + 1] === b[i]) return true;
    return Math.max(la, lb) - i - j <= 1;
  }
  /* Treffer søkeordet et ord i navnet med én skrivefeil? Bare for ord på minst fire bokstaver. Ordet i navnet kan være lengre. */
  function omtrentOrd(o, w) {
    if (w.indexOf(o) === 0) return true;
    if (o.length < 4) return false;
    return nestenLik(o, w) || nestenLik(o, w.slice(0, o.length)) || nestenLik(o, w.slice(0, o.length + 1)) || (o.length > 4 && nestenLik(o, w.slice(0, o.length - 1)));
  }
  /* Gir treffene for et søk. Finnes ingen, prøver vi på nytt uten ordene «skole», «barneskole» og lignende,
     og til slutt med én skrivefeil per ord. Listen får da omtrent = true, så siden kan si at treffene ligner på søket. */
  NS.sokTreff = function (indeks, tekst) {
    const q0 = NS.sokenorm(tekst);
    if (q0.length < 2) return [];
    const sorter = (ut, maks) => ut.sort((a, b) => a.s - b.s || a.p.n.length - b.p.n.length || a.p.navn.localeCompare(b.p.navn, "nb")).slice(0, maks);
    const sok = (q) => {
      const qord = q.split(" ").filter(Boolean);
      const finn = (liste, maks) => { const ut = []; liste.forEach((p) => { const s = sokepoeng(p, q, qord); if (s >= 0) ut.push({ p: p, s: s }); }); return sorter(ut, maks); };
      const steder = finn(indeks.steder, 5), skoler = finn(indeks.skoler, 8);
      /* Steder som begynner med søket, står først. Så skolene. Så resten av stedene. */
      return steder.filter((t) => t.s <= 1).concat(skoler, steder.filter((t) => t.s > 1)).map((t) => t.p);
    };
    let treff = sok(q0);
    if (treff.length) return treff;
    const ord0 = q0.split(" ").filter(Boolean), kjerne = ord0.filter((o) => !SKOLEORD.test(o));
    const uten = kjerne.length && kjerne.length < ord0.length ? kjerne.join(" ") : "";
    if (uten.length >= 2) { treff = sok(uten); if (treff.length) { treff.omtrent = true; return treff; } }
    const qord = (uten ? kjerne : ord0).filter((o) => o.length >= 2);
    if (!qord.some((o) => o.length >= 4)) return [];
    const omtrent = (liste, maks) => { const ut = []; liste.forEach((p) => { const ord = p.ord.concat(p.ekstra ? p.ekstra.split(" ") : []); if (qord.every((o) => ord.some((w) => omtrentOrd(o, w)))) ut.push({ p: p, s: p.ord.some((w) => omtrentOrd(qord[0], w)) ? 0 : 1 }); }); return sorter(ut, maks).map((t) => t.p); };
    treff = omtrent(indeks.skoler, 8).concat(omtrent(indeks.steder, 3));
    if (treff.length) treff.omtrent = true;
    return treff;
  };

  /* Gjør et søkeskjema (fra NS.sokHtml) levende. Trygt å kalle flere ganger på samme element. */
  NS.sok = function (rot) {
    if (!rot || rot.dataset.sokKlar) return;
    rot.dataset.sokKlar = "1";
    const felt = $("input", rot), liste = $(".sok__liste", rot), status = $("[data-sok-status]", rot);
    if (!felt || !liste) return;
    let treff = [], aktiv = -1, indeks = null, feilet = false, sist = null;

    const lukk = () => { liste.hidden = true; felt.setAttribute("aria-expanded", "false"); felt.removeAttribute("aria-activedescendant"); aktiv = -1; };
    const merk = () => {
      $$('[role="option"]', liste).forEach((li, i) => { li.setAttribute("aria-selected", i === aktiv ? "true" : "false"); li.classList.toggle("aktiv", i === aktiv); if (i === aktiv) li.scrollIntoView({ block: "nearest" }); });
      if (aktiv >= 0) felt.setAttribute("aria-activedescendant", liste.id + "-" + aktiv); else felt.removeAttribute("aria-activedescendant");
    };
    const melding = (tekst) => { liste.innerHTML = '<li class="sok__tom" role="presentation"></li>'; liste.firstChild.textContent = tekst; liste.hidden = false; felt.setAttribute("aria-expanded", "true"); status.textContent = tekst; treff = []; aktiv = -1; };
    function tegn() {
      const tekst = felt.value.trim();
      if (NS.sokenorm(tekst).length < 2) { treff = []; lukk(); status.textContent = ""; return; }
      if (feilet) { melding("Søket virker ikke akkurat nå. Prøv å laste siden på nytt."); return; }
      if (!indeks) { melding("Henter søkelisten …"); return; }
      treff = NS.sokTreff(indeks, tekst); aktiv = -1;
      const fag = NS.erFagord(tekst);
      if (fag && (!treff.length || treff.omtrent)) { melding(NS.FAGSVAR); return; }
      if (!treff.length) { melding("Ingen treff på «" + tekst + "». Prøv en kortere del av navnet, eller bare stedsnavnet. Du kan også søke etter kommunen."); return; }
      liste.textContent = "";
      const navnPaa = treff.omtrent ? { skole: "Skoler som ligner på søket", kommune: "Steder som ligner på søket", fylke: "Steder som ligner på søket" } : { skole: "Skoler", kommune: "Kommuner og fylker", fylke: "Kommuner og fylker" };
      treff.forEach((t, i) => {
        if (i === 0 || navnPaa[treff[i - 1].type] !== navnPaa[t.type]) {
          const g = document.createElement("li"); g.className = "sok__gruppe"; g.setAttribute("role", "presentation"); g.setAttribute("aria-hidden", "true"); g.textContent = navnPaa[t.type]; liste.appendChild(g);
        }
        const li = document.createElement("li"); li.className = "sok__valg"; li.id = liste.id + "-" + i; li.setAttribute("role", "option"); li.setAttribute("aria-selected", "false"); li.dataset.i = i;
        const a = document.createElement("span"); a.className = "sok__navn"; a.textContent = t.navn;
        const b = document.createElement("span"); b.className = "sok__under"; b.textContent = t.under;
        li.appendChild(a); li.appendChild(b); liste.appendChild(li);
      });
      if (fag) { const n = document.createElement("li"); n.className = "sok__tom"; n.setAttribute("role", "presentation"); n.textContent = NS.FAGSVAR; liste.appendChild(n); }
      liste.hidden = false; felt.setAttribute("aria-expanded", "true");
      status.textContent = (fag ? NS.FAGSVAR + " " : "") + (treff.omtrent ? "Ingen treff på akkurat det du skrev. " : "") + treff.length + (treff.length === 1 ? " forslag. Trykk Enter for å åpne det." : " forslag. Bruk piltastene for å velge.");
    }
    function oppdater() {
      const na = felt.value; if (na === sist && !liste.hidden) return; sist = na;
      tegn();
    }
    function last() {
      if (indeks || feilet) return;
      NS.sokeindeks().then((i) => { indeks = i; if (document.activeElement === felt) { sist = null; oppdater(); } }, () => { feilet = true; if (document.activeElement === felt) { sist = null; oppdater(); } });
    }
    const gaa = (i) => { const t = treff[i]; if (t) location.href = t.href; };

    felt.addEventListener("focus", () => { last(); sist = null; oppdater(); });
    felt.addEventListener("input", () => { last(); oppdater(); });
    felt.addEventListener("keydown", (e) => {
      const apen = !liste.hidden && treff.length;
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        if (!apen) { sist = null; oppdater(); if (!treff.length) return; }
        e.preventDefault();
        aktiv = aktiv < 0 ? (e.key === "ArrowDown" ? 0 : treff.length - 1) : (aktiv + (e.key === "ArrowDown" ? 1 : -1) + treff.length) % treff.length;
        merk();
      } else if (apen && (e.key === "Home" || e.key === "End") && aktiv >= 0) { e.preventDefault(); aktiv = e.key === "Home" ? 0 : treff.length - 1; merk(); }
      else if (e.key === "Escape") { if (!liste.hidden) { e.preventDefault(); lukk(); } }
      else if (e.key === "Tab") lukk();
    });
    rot.addEventListener("submit", (e) => {
      e.preventDefault();
      if (liste.hidden || !treff.length) { sist = null; last(); oppdater(); }
      if (treff.length) gaa(Math.max(aktiv, 0));
    });
    liste.addEventListener("mousedown", (e) => e.preventDefault()); // feltet beholder fokus når man trykker i listen
    liste.addEventListener("click", (e) => { const li = e.target.closest('[role="option"]'); if (li) gaa(Number(li.dataset.i)); });
    liste.addEventListener("mousemove", (e) => { const li = e.target.closest('[role="option"]'); if (li && Number(li.dataset.i) !== aktiv) { aktiv = Number(li.dataset.i); merk(); } });
    document.addEventListener("click", (e) => { if (!rot.contains(e.target)) lukk(); });
  };

  /* ================= 7. Komponenter ================= */

  /* ---- Nivå mot landet ---- */
  /* «Over landet», «Omtrent som landet», «Under landet». Der lavt er best: «Høyere enn landet» og «Lavere enn landet». */
  NS.nivaaord = function (nv, nokkel) {
    if (nv !== "over" && nv !== "som" && nv !== "under") return "";
    if (nv === "som") return "Omtrent som landet";
    const lav = !!(NS.ind(nokkel) || {}).lavBedre;
    return nv === "over" ? (lav ? "Høyere enn landet" : "Over landet") : (lav ? "Lavere enn landet" : "Under landet");
  };
  NS.nivaamerke = function (nv, nokkel) {
    const t = NS.nivaaord(nv, nokkel);
    return t ? '<span class="lapp nivaamerke nivaamerke--' + nv + '">' + esc(t) + "</span>" : "";
  };

  /* ---- Merker: standpunkt, ikke justert, inntak ---- */
  NS.merketekster = function (nokkel) {
    const def = NS.ind(nokkel), m = (NS.M && NS.M.merker) || {};
    if (!def) return [];
    const koder = (def.merke || []).slice();
    if (NS.erInntak(nokkel) && koder.indexOf("inntak") < 0) koder.unshift("inntak");
    const ut = koder.map((k) => m[k]).filter(Boolean);
    /* Sluttet og overganger samlet for alle elevene avhenger også av hvilke program skolen har. Tallene for bare
       studieforberedende eller bare yrkesfag (…sfb…, …yrk…) sammenlignes med samme del av landet, og får ikke merket. */
    if (/^(vsluttet|vovergang\.)/.test(String(nokkel)) && !/\.(sfb|yrk)\b/.test(String(nokkel))) ut.push(NS.PROGRAMMERKE);
    return ut;
  };
  NS.PROGRAMMERKE = "Tallet henger også sammen med hvilke utdanningsprogram skolen har. Landstallet gjelder alle programmene samlet.";
  NS.merker = function (nokkel) {
    const t = NS.merketekster(nokkel);
    return t.length ? '<ul class="merknader">' + t.map((x) => "<li>" + esc(x) + "</li>").join("") + "</ul>" : "";
  };

  /* ---- Ramme rundt en tabell som kan bli bredere enn skjermen ----
     Tabellen ruller inne i rammen, og rammen kan nås med tastaturet. etikett leses opp for rammen. valg.smal gir en smal ramme. */
  NS.tabellramme = function (tabellHtml, etikett, valg) {
    return '<div class="tabellrulle' + (valg && valg.smal ? " tabellrulle--smal" : "") + '" tabindex="0" role="group" aria-label="' + esc(etikett || "Tabell") + '">' + tabellHtml + "</div>";
  };

  /* ---- Tabell som blir til kort på smale skjermer ----
     Under 620 piksler vises hver rad som et kort: radhodet øverst, og hver celle på sin linje med navnet fra data-kol foran.
     Da trengs ingen rulling sidelengs. Se .stabel-tabell i stil.css. Rollene settes, fordi display: block ellers fjerner
     tabellen for skjermlesere. Tar tabellen som HTML, før innholdet i radene som åpnes er tegnet. */
  NS.stabeltabell = function (html) {
    return html.replace(/<table class="/, '<table role="table" class="stabel-tabell ')
      .replace(/<(thead|tbody)>/g, '<$1 role="rowgroup">')
      .replace(/<tr(?=[ >])/g, '<tr role="row"')
      .replace(/<th(?=[^>]*\sscope="col")/g, '<th role="columnheader"')
      .replace(/<th(?=[^>]*\sscope="row(?:group)?")/g, '<th role="rowheader"')
      .replace(/<td(?=[ >])/g, '<td role="cell"');
  };

  /* ---- Skolen ved siden av kommunen, fylket og landet for samme periode ----
     o = { nokkel, periode, kolonner: [{ navn, rad: [periode, celle, n] eller null, egen: true for skolen }] }
     Celler uten tall vises i kortform, med hele teksten i en linje under. */
  NS.sammenligningsrad = function (o) {
    const brukt = {};
    const celler = o.kolonner.map((k) => {
      const kode = NS.cellekode(k.rad ? k.rad[1] : null);
      if (kode !== "tall") brukt[kode] = 1;
      return '<div class="smlrad__celle' + (k.egen ? " smlrad__celle--egen" : "") + '"><dt>' + esc(k.navn) + "</dt><dd>" + NS.celle(k.rad, o.nokkel, { kort: true }) + "</dd></div>";
    }).join("");
    return '<div class="smlrad">' + (o.periode ? '<p class="smlrad__periode">Samme periode (' + esc(o.periode) + ")</p>" : "") + "<dl>" + celler + "</dl>" + NS.cellenote(brukt, o.nokkel) + "</div>";
  };

  /* ---- Fordelingsstrek: 10.–90. prosentil med median, skolens merke og eventuelt andre punkter ---- */
  /* Tallområdet for en strek, med luft i begge ender. Bruk samme domene på streker som skal kunne sammenlignes. */
  NS.domene = function (verdier, luft) {
    const v = (verdier || []).filter(NS.erTall);
    if (!v.length) return null;
    let a = Math.min.apply(null, v), b = Math.max.apply(null, v);
    if (a === b) { const d = Math.abs(a) * 0.1 || 1; a -= d; b += d; }
    const l = (b - a) * (luft == null ? 0.22 : luft);
    return [a - l, b + l];
  };
  /* o = { nokkel, navn (hvem fordelingen gjelder), ford: [p10, p50, p90, antall] eller null,
           verdi: skolens tall eller null, punkter: [{ navn, v, farge }] (i stedet for verdi, f.eks. flere skoler),
           domene: [min, maks], egen (true: fordelingen er vår beregning for «samme type og størrelse»),
           note: tekst som legges til (f.eks. hvorfor skolen ikke er plassert) } */
  NS.fordelingsstrek = function (o) {
    const f = o.ford, t = (v) => NS.verdi(v, o.nokkel);
    const hode = '<p class="strek__navn">' + esc(o.navn || "") + "</p>";
    if (!f) return '<div class="strek strek--tom">' + hode + '<p class="strek__tekst">Færre enn ti skoler har tall, så vi viser ingen fordeling.' + (o.note ? " " + esc(o.note) : "") + "</p></div>";
    const punkter = (o.punkter || (NS.erTall(o.verdi) ? [{ navn: "Denne skolen", v: o.verdi }] : [])).filter((p) => NS.erTall(p.v));
    const dom = o.domene || NS.domene([f[0], f[2]].concat(punkter.map((p) => p.v)));
    const pos = (v) => klem(((v - dom[0]) / (dom[1] - dom[0])) * 100, 0, 100);
    let h = '<div class="skala" aria-hidden="true"><span class="skala__spor"></span>' +
      '<span class="skala__spenn" style="left:' + pos(f[0]) + "%;width:" + Math.max(pos(f[2]) - pos(f[0]), 0.6) + '%"></span>' +
      '<span class="skala__median" style="left:' + pos(f[1]) + '%"></span>' +
      '<span class="skala__ende skala__ende--lav" style="right:' + (100 - pos(f[0])) + '%">' + esc(t(f[0])) + "</span>" +
      '<span class="skala__ende skala__ende--hoy" style="left:' + pos(f[2]) + '%">' + esc(t(f[2])) + "</span>";
    punkter.forEach((p, i) => {
      h += '<span class="skala__prikk' + (punkter.length > 1 ? " skala__prikk--" + (i + 1) : "") + '" style="left:' + pos(p.v) + "%" + (p.farge ? ";--f:" + esc(p.farge) : "") + '">' +
        (punkter.length === 1 ? "<i>" + esc(t(p.v)) + "</i>" : "") + "</span>";
    });
    h += "</div>";
    const tekst = "Åtte av ti skoler ligger mellom " + t(f[0]) + " og " + t(f[2]) + ". Den midterste har " + t(f[1]) + (o.egen ? " (vår beregning)" : "") + ". " +
      NS.tall(f[3], 0) + " skoler er med." + (/^eu\.mobbing\|/.test(String(o.nokkel)) ? " Skoler med skjermet tall er ikke med, så streken viser ikke alle skolene." : "");
    const liste = punkter.length > 1 ? '<ul class="strek__punkter">' + punkter.map((p, i) => '<li><i class="fk-prikk" style="' + (p.farge ? "background:" + esc(p.farge) : "") + '"></i>' + esc(p.navn) + ": <b>" + esc(t(p.v)) + "</b></li>").join("") + "</ul>" : "";
    return '<div class="strek">' + hode + h + liste + '<p class="strek__tekst">' + esc(tekst) + (o.note ? " " + esc(o.note) : "") + "</p></div>";
  };
  /* Forklaringen til strekene, vist én gang per del av en side. */
  NS.strekforklaring = () => '<div class="forklaring" aria-hidden="true"><span><i class="fk-prikk"></i>Skolen</span><span><i class="fk-spenn"></i>Åtte av ti skoler</span><span><i class="fk-strek"></i>Den midterste skolen</span></div>';

  /* ---- Mestringsnivå: stablede striper rett under hverandre, med tallene i en tabell under ----
     o = { nokkel, periode, rader: [{ navn, rad: [periode, fordeling, n], egen: true for skolen }] }
     Fordelingen har tre nivåer (5. trinn) eller fem (8. og 9. trinn). Rader uten fordeling får teksten for cellen. */
  const NIVAASTEG = { 3: [1, 3, 5], 5: [1, 2, 3, 4, 5] };
  NS.mestring = function (o) {
    const def = (NS.M && NS.M.mestring) || {}, antall = (def.nivaaer || {})[o.nokkel] || 0, steg = NIVAASTEG[antall];
    const med = o.rader.filter((r) => r.rad && Array.isArray(r.rad[1]) && r.rad[1].length === antall);
    if (!steg || !med.length) return "";
    const nr = steg.map((x, i) => i + 1);
    const striper = med.map((r) => '<div class="mestring__rad"><span>' + esc(r.navn) + '</span><span class="mestring__stripe">' +
      r.rad[1].map((v, i) => (v > 0 ? '<i class="nivaa nivaa--' + steg[i] + '" style="flex-grow:' + v + '" title="' + esc("Nivå " + nr[i] + ": " + NS.tall(v, 1) + NBSP + "%") + '"></i>' : "")).join("") + "</span></div>").join("");
    return '<div class="mestring"><p class="mestring__tittel">Mestringsnivå, prosent av elevene' + (o.periode ? ' <span class="dempet">(' + esc(o.periode) + ")</span>" : "") + "</p>" +
      '<div aria-hidden="true">' + striper + "</div>" + mestringtabell(o.nokkel, med.map((r) => ({ navn: r.navn, rad: r.rad })), "Mestringsnivå for " + NS.og(med.map((r) => r.navn.toLowerCase())), "", steg) +
      '<p class="cellenote">Nivå ' + antall + " er det høyeste. " + med.map((r) => esc(r.navn) + ": " + esc(NS.tall(r.rad[2], 0)) + " elever.").join(" ") + "</p></div>";
  };
  function mestringtabell(nokkel, rader, etikett, forste, steg) {
    return NS.tabellramme('<table class="tabell tabell--tett mestring__tabell"><caption class="sr">' + esc(etikett) + ', prosent av elevene</caption><thead><tr><th scope="col">' + (forste ? esc(forste) : '<span class="sr">Gjelder</span>') + "</th>" +
      steg.map((x, i) => '<th scope="col" class="h"><i class="nivaa nivaa--' + x + ' nivaa--nokkel" aria-hidden="true"></i><span class="mestring__ord">Nivå </span>' + (i + 1) + "</th>").join("") + "</tr></thead><tbody>" +
      rader.map((r) => '<tr><th scope="row">' + esc(r.navn) + "</th>" + (Array.isArray(r.rad && r.rad[1]) ? r.rad[1].map((v) => '<td class="h">' + esc(NS.tall(v, 1)) + "</td>").join("") : '<td class="h" colspan="' + steg.length + '">' + esc(NS.celletekst(r.rad ? r.rad[1] : null, true)) + "</td>") + "</tr>").join("") + "</tbody></table>", etikett);
  }
  /* Utviklingen i mestringsnivå for én enhet, med forbehold og kilde. serie er s-listen fra datafilen. */
  NS.mestringhistorikk = function (nokkel, serie, navn) {
    const def = (NS.M && NS.M.mestring) || {}, steg = NIVAASTEG[(def.nivaaer || {})[nokkel]];
    if (!steg || !(serie || []).some((r) => Array.isArray(r[1]))) return "";
    const brukt = {}; serie.forEach((r) => { if (!Array.isArray(r[1])) brukt[NS.cellekode(r[1])] = 1; });
    const aar = def.aarForbehold || {}, merknader = serie.map((r) => r[0]).filter((p) => aar[p]);
    return '<div class="mer__bred"><p class="mestring__tittel">' + esc("Mestringsnivå år for år, " + navn) + ' <span class="dempet">(prosent av elevene)</span></p><p class="dempet liten">' + esc(def.forklaring || "") + "</p>" +
      mestringtabell(nokkel, serie.slice().reverse().map((r) => ({ navn: r[0], rad: r })), "Mestringsnivå per år, " + navn, "År", steg) + NS.cellenote(brukt) +
      '<ul class="punkter liten">' + (def.forbehold || []).map((t) => "<li>" + esc(t) + "</li>").join("") + merknader.map((p) => "<li>" + esc(p + ": " + [].concat(aar[p]).join(" ")) + "</li>").join("") + "</ul>" +
      '<p class="mikro">Kilde: ' + esc(NS.setning(def.kilde || "")) + "</p></div>";
  };

  /* ---- Tidsserie: liten SVG, skolen mot landet, med perioder ----
     o = { nokkel, serier: [{ navn, s: serie, ref: true for landet/sammenligning, farge }], tittel, des, enhet, tabell (standard ja) }
     Tallene står også i tabellen under diagrammet. */
  NS.FARGER = ["#1B4B8F", "#F47230", "#00B894", "#F2A600"];
  function penetrinn(min, maks, antall) {
    const raa = (maks - min) / Math.max(antall, 1), p = Math.pow(10, Math.floor(Math.log10(raa))), r = raa / p;
    const steg = (r <= 1 ? 1 : r <= 2 ? 2 : r <= 5 ? 5 : 10) * p, des = Math.max(0, -Math.floor(Math.log10(steg) + 1e-9));
    const ut = [];
    for (let k = Math.ceil(min / steg - 1e-9); k * steg <= maks + steg * 1e-9; k++) ut.push(Number((k * steg).toFixed(des)));
    return { ticks: ut, des: des };
  }
  NS.tidsserie = function (o) {
    const def = NS.ind(o.nokkel) || {}, des = o.des != null ? o.des : def.des || 0;
    const fmt = (v) => (o.nokkel && o.des == null ? NS.verdi(v, o.nokkel) : NS.tall(v, des));
    let perioder = o.nokkel ? NS.perioder(o.nokkel).slice() : [];
    o.serier.forEach((r) => (r.s || []).forEach((rad) => { if (perioder.indexOf(rad[0]) < 0) perioder.push(rad[0]); }));
    perioder.sort();
    const serier = o.serier.map((r, i) => ({ navn: r.navn, ref: !!r.ref, farge: r.farge || (r.ref ? "#5D6A7C" : NS.FARGER[o.serier.slice(0, i).filter((x) => !x.ref).length % NS.FARGER.length]), rader: perioder.map((p) => NS.rad(r.s, p)) }));
    const merknader = def.aarForbehold || {};
    const tittel = o.tittel || (o.nokkel ? NS.tallnavn(o.nokkel) : "");
    const alle = [];
    serier.forEach((r) => r.rader.forEach((rad) => { if (rad && NS.erTall(rad[1])) alle.push(rad[1]); }));

    /* Tabellen: samme tall som i diagrammet, og tilstanden for celler uten tall. */
    const stjerne = (p) => (merknader[p] ? '<span aria-hidden="true">*</span><span class="sr"> (se forbehold for dette året)</span>' : "");
    const brukt = {};
    serier.forEach((r) => r.rader.forEach((rad) => { const k = NS.cellekode(rad ? rad[1] : null); if (k !== "tall") brukt[k] = 1; }));
    let tabell = NS.tabellramme('<table class="tabell tabell--tett"><caption class="sr">' + esc(tittel) + ", tall per periode</caption><thead><tr><th scope=\"col\">Periode</th>" +
      serier.map((r) => '<th scope="col" class="h">' + esc(r.navn) + "</th>").join("") + "</tr></thead><tbody>" +
      perioder.map((p, i) => '<tr><th scope="row">' + esc(p) + stjerne(p) + "</th>" + serier.map((r) => '<td class="h">' + NS.celle(r.rader[i], o.nokkel, { kort: true, n: o.n !== false }) + "</td>").join("") + "</tr>").join("") +
      "</tbody></table>", tittel + ", tall per periode") + (perioder.some((p) => merknader[p]) ? '<p class="cellenote">* Det gjelder et forbehold for dette året. Se forbeholdene for tallet.</p>' : "") + NS.cellenote(brukt, o.nokkel);
    if (o.tabell === false) tabell = "";
    if (!alle.length || perioder.length < 2) return '<div class="tidsserie"><p class="dempet liten">' + (alle.length ? "Det finnes bare tall for én periode, så vi tegner ikke noe diagram." : "Det finnes ingen tall å tegne.") + "</p>" + tabell + "</div>";

    const B = 330, H = 170, t = 14, b = 30; // smal tegneflate, så teksten er lesbar også på 360 piksler bred skjerm
    let lav = Math.min.apply(null, alle), hoy = Math.max.apply(null, alle);
    const minst = Math.max(10 * Math.pow(10, -des), Math.abs(hoy) * 0.08);
    if (hoy - lav < minst) { const m = (hoy + lav) / 2; lav = m - minst / 2; hoy = m + minst / 2; }
    const luft = (hoy - lav) * 0.12; lav -= luft; hoy += luft;
    const akse = penetrinn(lav, hoy, 3);
    /* Margene følger teksten som skal stå i dem: tallene på aksen til venstre, og etiketten på siste punkt til høyre. */
    const forste = serier.filter((r) => !r.ref)[0];
    let sisteTekst = "";
    if (forste) for (let i = forste.rader.length - 1; i >= 0; i--) { const rad = forste.rader[i]; if (rad && NS.erTall(rad[1])) { sisteTekst = fmt(rad[1]); break; } }
    const v = Math.max(40, 14 + 7.4 * Math.max.apply(null, [0].concat(akse.ticks.map((tv) => NS.tall(tv, akse.des).length))));
    const h = Math.max(52, 16 + 8.2 * sisteTekst.length);
    const n = perioder.length, x = (i) => v + (i * (B - v - h)) / (n - 1), y = (val) => t + (1 - (val - lav) / (hoy - lav)) * (H - t - b);
    let s = '<svg class="tidsserie__svg" viewBox="0 0 ' + B + " " + H + '" role="img" tabindex="0" aria-label="' + esc(tittel + ". Linjediagram for " + n + " perioder, fra " + perioder[0] + " til " + perioder[n - 1] + ". Bruk piltastene for å lese av en periode. Tallene står også i tabellen under.") + '">';
    akse.ticks.forEach((tv) => {
      s += '<line x1="' + v + '" x2="' + (B - h) + '" y1="' + y(tv) + '" y2="' + y(tv) + '" stroke="#EAE6DC" stroke-width="1"/>' +
        '<text x="' + (v - 8) + '" y="' + (y(tv) + 4) + '" font-size="13" fill="#5D6A7C" text-anchor="end">' + esc(NS.tall(tv, akse.des)) + "</text>";
    });
    /* Periodene under aksen: så mange som får plass uten å støte sammen, og alltid den siste. */
    const hverN = Math.max(1, Math.ceil(68 / ((B - v - h) / (n - 1))));
    perioder.forEach((p, i) => {
      if ((n - 1 - i) % hverN) return;
      s += '<text x="' + x(i) + '" y="' + (H - 9) + '" font-size="12.5" fill="#5D6A7C" text-anchor="middle">' + esc(p) + (merknader[p] ? "*" : "") + "</text>";
    });
    s += '<line class="tidsserie__sikte" x1="0" x2="0" y1="' + t + '" y2="' + (H - b) + '" stroke="#13233A" stroke-width="1" opacity="0"/>';
    /* Sammenligningen tegnes først, så skolens linje ligger øverst. */
    serier.slice().sort((a, c) => (c.ref ? 1 : 0) - (a.ref ? 1 : 0)).forEach((r) => {
      let d = "", penn = false;
      r.rader.forEach((rad, i) => { if (rad && NS.erTall(rad[1])) { d += (penn ? "L" : "M") + x(i).toFixed(1) + " " + y(rad[1]).toFixed(1); penn = true; } else penn = false; });
      s += '<path d="' + d + '" fill="none" stroke="' + r.farge + '" stroke-width="' + (r.ref ? 1.5 : 2) + '" stroke-linejoin="round" stroke-linecap="round"' + (r.ref ? ' stroke-dasharray="6 4"' : "") + "/>";
      let sisteI = -1;
      r.rader.forEach((rad, i) => { if (rad && NS.erTall(rad[1])) sisteI = i; });
      r.rader.forEach((rad, i) => {
        if (!rad || !NS.erTall(rad[1])) return;
        const alene = !(r.rader[i - 1] && NS.erTall(r.rader[i - 1][1])) && !(r.rader[i + 1] && NS.erTall(r.rader[i + 1][1]));
        if (r.ref && !alene) return;
        s += '<circle cx="' + x(i).toFixed(1) + '" cy="' + y(rad[1]).toFixed(1) + '" r="' + (r.ref ? 3 : i === sisteI ? 5 : 4) + '" fill="' + r.farge + '" stroke="#fff" stroke-width="2"/>';
      });
      r.sisteI = sisteI;
    });
    /* Direkte etikett bare på den første hovedserien. Verdiene for de andre står i forklaringen og tabellen. */
    const hoved = serier.filter((r) => !r.ref)[0];
    if (hoved && hoved.sisteI >= 0) {
      const rad = hoved.rader[hoved.sisteI];
      s += '<text x="' + (x(hoved.sisteI) + 10) + '" y="' + (y(rad[1]) + 4.5) + '" font-size="14" font-weight="650" fill="#13233A">' + esc(fmt(rad[1])) + "</text>";
    }
    s += "</svg>";
    const data = { x: perioder.map((p, i) => x(i) / B), y0: t / H, p: perioder, r: serier.map((r) => ({ n: r.navn, f: r.farge, ref: r.ref, v: r.rader.map((rad) => (rad && NS.erTall(rad[1]) ? fmt(rad[1]) + (o.n !== false && NS.erTall(rad[2]) ? " (" + NS.antall(rad[2], o.nokkel) + ")" : "") : NS.celletekst(rad ? rad[1] : null, true))) })) };
    const forklaring = '<div class="forklaring">' + serier.map((r) => {
      const sr = r.sisteI >= 0 ? r.rader[r.sisteI] : null;
      return '<span><i class="fk-linje' + (r.ref ? " fk-linje--ref" : "") + '" style="border-color:' + r.farge + '"></i>' + esc(r.navn) + (sr ? ": <b>" + esc(fmt(sr[1])) + "</b> (" + esc(sr[0]) + ")" : "") + "</span>";
    }).join("") + "</div>";
    return '<figure class="tidsserie" data-ts="' + esc(JSON.stringify(data)) + '"><figcaption class="tidsserie__tittel">' + esc(tittel) + (o.enhet || NS.enhet(o.nokkel) ? '<span class="tidsserie__enhet">' + esc(o.enhet || NS.enhet(o.nokkel)) + "</span>" : "") + "</figcaption>" + s + forklaring + tabell + "</figure>";
  };

  /* Sikte og verktøytips for tidsserien. Samme innhold med mus, berøring og piltaster. Verdiene står også i tabellen. */
  let tips = null;
  function skjulTips() {
    if (!tips || !tips.classList.contains("synlig")) return;
    tips.classList.remove("synlig"); $$(".tidsserie__sikte").forEach((l) => l.setAttribute("opacity", "0"));
  }
  function visPeriode(fig, i) {
    let d; try { d = JSON.parse(fig.dataset.ts); } catch (e) { return; }
    const svg = $("svg", fig), sikte = $(".tidsserie__sikte", fig); if (!svg || !sikte) return;
    i = klem(i, 0, d.p.length - 1); fig.dataset.tsI = i;
    const vb = svg.viewBox.baseVal, r = svg.getBoundingClientRect();
    sikte.setAttribute("x1", d.x[i] * vb.width); sikte.setAttribute("x2", d.x[i] * vb.width); sikte.setAttribute("opacity", "0.35");
    if (!tips) { tips = document.createElement("div"); tips.className = "tips"; tips.setAttribute("role", "status"); document.body.appendChild(tips); }
    tips.textContent = "";
    const hode = document.createElement("b"); hode.textContent = d.p[i]; tips.appendChild(hode);
    d.r.forEach((sr) => {
      const rad = document.createElement("div"); rad.className = "tips__rad";
      const navn = document.createElement("span"), nokkel = document.createElement("i"), verdi = document.createElement("span");
      nokkel.className = "tips__strek" + (sr.ref ? " tips__strek--ref" : ""); nokkel.style.borderColor = sr.ref ? "#C5CFDC" : sr.f;
      navn.appendChild(nokkel); navn.appendChild(document.createTextNode(sr.n)); verdi.textContent = sr.v[i];
      rad.appendChild(verdi); rad.appendChild(navn); tips.appendChild(rad);
    });
    tips.classList.add("synlig");
    const bredde = tips.offsetWidth, hoyde = tips.offsetHeight, px = r.left + d.x[i] * r.width, py = r.top + d.y0 * r.height;
    tips.style.left = klem(px - bredde / 2, 8, window.innerWidth - bredde - 8) + "px";
    tips.style.top = (py - hoyde - 8 < 8 ? r.bottom + 8 : py - hoyde - 8) + "px";
  }
  function naermeste(fig, klientX) {
    let d; try { d = JSON.parse(fig.dataset.ts); } catch (e) { return 0; }
    const r = $("svg", fig).getBoundingClientRect(), rel = (klientX - r.left) / r.width;
    let best = 0; d.x.forEach((xi, i) => { if (Math.abs(xi - rel) < Math.abs(d.x[best] - rel)) best = i; });
    return best;
  }
  document.addEventListener("pointermove", (e) => { const svg = e.target.closest && e.target.closest(".tidsserie__svg"); if (!svg) { if (tips && tips.classList.contains("synlig") && e.pointerType === "mouse") skjulTips(); return; } const fig = svg.closest(".tidsserie"); visPeriode(fig, naermeste(fig, e.clientX)); });
  document.addEventListener("pointerdown", (e) => { const svg = e.target.closest && e.target.closest(".tidsserie__svg"); if (!svg) { skjulTips(); return; } const fig = svg.closest(".tidsserie"); visPeriode(fig, naermeste(fig, e.clientX)); });
  document.addEventListener("keydown", (e) => {
    const svg = e.target.closest && e.target.closest(".tidsserie__svg"); if (!svg) return;
    const fig = svg.closest(".tidsserie");
    if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
      e.preventDefault();
      const hoyre = e.key === "ArrowRight", synlig = tips && tips.classList.contains("synlig") && fig.dataset.tsI != null;
      visPeriode(fig, synlig ? Number(fig.dataset.tsI) + (hoyre ? 1 : -1) : hoyre ? 0 : 1e9);
    }
    else if (e.key === "Escape") skjulTips();
  });
  document.addEventListener("focusout", (e) => { if (e.target.closest && e.target.closest(".tidsserie__svg")) skjulTips(); });
  document.addEventListener("scroll", skjulTips, true);

  /* ---- Forklaringsboks: forklaring, forbehold, forbehold for enkeltår og kilde ----
     valg: perioder (bare forbehold for disse årene vises; standard alle perioder for varianten) */
  NS.forklaringsboks = function (nokkel, valg) {
    valg = valg || {};
    const def = NS.ind(nokkel);
    if (!def) return "";
    const variant = NS.del(nokkel)[1], per = valg.perioder || (variant ? NS.perioder(nokkel) : null);
    const aar = Object.keys(def.aarForbehold || {}).filter((p) => !per || !per.length || per.indexOf(p) >= 0).sort();
    const liste = (l) => "<ul>" + l.map((x) => "<li>" + esc(x) + "</li>").join("") + "</ul>";
    const merk = NS.merketekster(nokkel);
    /* Et merke (for eksempel «Ikke justert for hvem som går på skolen.») kan også stå blant forbeholdene. Det vises én gang. */
    const forbehold = merk.concat(def.forbehold || []).filter((t, i, l) => l.indexOf(t) === i);
    return '<dl class="forklaringsboks">' +
      "<div><dt>Hva viser tallet?</dt><dd>" + esc(def.forklaring || "") + (def.navn && def.navn !== def.kort ? ' <span class="dempet">Fullt navn: ' + esc(def.navn) + ".</span>" : "") +
      (def.enhet ? ' <span class="dempet">Måleenhet: ' + esc(def.enhet) + ".</span>" : "") + "</dd></div>" +
      (def.nBetyr ? "<div><dt>Antallet ved tallet</dt><dd>" + esc(def.nBetyr) + "</dd></div>" : "") +
      (def.lavBedre === true ? "<div><dt>Høyt eller lavt</dt><dd>" + esc(NS.LAVBEDRE) + "</dd></div>" : "") +
      (forbehold.length ? "<div><dt>Forbehold</dt><dd>" + liste(forbehold) + "</dd></div>" : "") +
      (aar.length ? "<div><dt>Forbehold for enkeltår</dt><dd>" + liste(aar.map((p) => p + ": " + [].concat(def.aarForbehold[p]).join(" "))) + "</dd></div>" : "") +
      "<div><dt>Kilde</dt><dd>" + esc(NS.setning(def.kilde || "")) + ' <a href="om-tallene.html">Mer om kildene i Om tallene</a></dd></div></dl>';
  };

  /* ---- Skolens bidrag: merket, Udirs formulering, grunnlaget, figuren, fordelingen og historikken ---- */
  NS.BIDRAG = {
    over: { merke: "Over forventet", udir: "Skolens bidrag er over landsgjennomsnittet", kort: "over forventet", mot: "over landsgjennomsnittet" },
    som: { merke: "Som forventet", udir: "Skolens bidrag er ikke forskjellig fra landsgjennomsnittet", kort: "som forventet", mot: "ikke forskjellig fra landsgjennomsnittet" },
    under: { merke: "Under forventet", udir: "Skolens bidrag er under landsgjennomsnittet", kort: "under forventet", mot: "under landsgjennomsnittet" },
    ikke_beregnet: { merke: "Ikke beregnet", kort: "uten tall" },
    privat: { merke: "Finnes ikke for denne skolen", kort: "uten tall" }
  };
  /* Hva resultatet er, hva det er justert for, og hvilket trinn kullene gikk i (beslutningene punkt 6). */
  NS.BIDRAGTRINN = {
    "1-4": { resultat: "på nasjonale prøver i 5. trinn", maal: "Prøvene i 5. trinn brukes til å måle 1.–4. trinn.", like: "samme familiebakgrunn", kull: "4. trinn" },
    "5-7": { resultat: "på nasjonale prøver i 8. trinn", maal: "Prøvene i 8. trinn brukes til å måle 5.–7. trinn.", like: "samme resultater på nasjonale prøver i 5. trinn og samme familiebakgrunn", kull: "7. trinn" },
    "8-10": { resultat: "på skriftlig eksamen i 10. trinn", like: "samme resultater på nasjonale prøver i 8. trinn og samme familiebakgrunn", kull: "10. trinn" }
  };
  NS.BIDRAGDES = 1; // kilden oppgir skolebidraget med én desimal
  const bt = (v) => NS.tall(v, NS.BIDRAGDES);
  NS.bidragmerke = function (status, stor) {
    const d = NS.BIDRAG[status];
    return d ? '<span class="lapp bidragmerke bidragmerke--' + esc(status) + (stor ? " bidragmerke--stor" : "") + '">' + esc(d.merke) + "</span>" : "";
  };
  /* Udirs egen formulering for de tre utfallene, som hel setning. Tom tekst ellers. */
  NS.bidragsetning = (status) => { const d = NS.BIDRAG[status]; return d && d.udir ? d.udir + "." : ""; };
  /* Grunnlaget som løpende tekst, med enhetens egne tall: først resultatet, så usikkerheten og hvorfor merket ble som det ble. Kilden,
     perioden og hva familiebakgrunn er, står til slutt i mindre skrift. post er en bidragspost fra en skolefil.
     Poster uten faktisk og forventet (kommune, fylke, land) får setningene om resultatet utelatt. valg.hvem: «Elevene». */
  NS.bidraggrunnlag = function (post, valg) {
    valg = valg || {};
    const tr = NS.BIDRAGTRINN[post.trinn]; if (!tr || !NS.erTall(post.v)) return "";
    const enhet = ((NS.M && NS.M.bidrag && NS.M.bidrag.enhet) || {})[post.trinn] || "", skole = NS.erTall(post.faktisk);
    const medAar = (x) => esc(x).replace(/\d{4}-\d{2}/g, (m) => '<span class="ubrutt">' + m + "</span>"); // skoleårene holdes samlet på én linje
    let s = "";
    if (skole) s += (valg.hvem || "Elevene") + " fikk i snitt " + bt(post.faktisk) + " poeng " + tr.resultat + ". " + (tr.maal ? tr.maal + " " : "");
    if (skole && NS.erTall(post.forventet)) s += "Elever i landet med " + tr.like + " fikk " + bt(post.forventet) + ". ";
    s += (skole ? "Skolens bidrag" : "Skolebidraget") + " er regnet til " + bt(post.v) + " poeng. ";
    if (NS.erTall(post.lav) && NS.erTall(post.hoy)) {
      s += "Tallet er usikkert og kan ligge mellom " + bt(post.lav) + " og " + bt(post.hoy) + ". ";
      const merke = (NS.BIDRAG[post.status] || {}).merke;
      if (post.status === "som") s += "Landsgjennomsnittet, som er 0, ligger innenfor dette området. Derfor står det «" + merke + "». ";
      else if (post.status === "over" || post.status === "under") s += "Hele området ligger " + post.status + " landsgjennomsnittet, som er 0. Derfor står det «" + merke + "». ";
    }
    s += "Tallet gjelder " + (NS.erTall(post.n) ? NS.tall(post.n, 0) + (post.n === 1 ? " elev" : " elever") : "elevene") + " som gikk i " + tr.kull + " i " + NS.skoleaar(post.periode).join(" og ") + ".";
    const kilde = "Kilde: Utdanningsdirektoratets skolebidrag for " + post.periode + ", beregnet av Statistisk sentralbyrå." + (enhet ? " Poengene er " + enhet + "." : "") +
      " Familiebakgrunn er foreldrenes utdanning, husholdningens inntekt og innvandringsbakgrunn." +
      (skole ? " Tallene er rundet av, så regnestykket kan avvike med 0,1." : "");
    return '<div class="grunnlag"><p><strong>Grunnlag:</strong> ' + medAar(s) + '</p> <p class="mikro">' + medAar(kilde) + "</p></div>";
  };
  /* Liten figur: tallet og usikkerheten mot null (landsgjennomsnittet). Tallene står i teksten under. */
  NS.bidragfigur = function (post) {
    if (!NS.erTall(post.v)) return "";
    const har = NS.erTall(post.lav) && NS.erTall(post.hoy);
    const m = Math.max(Math.abs(post.v), har ? Math.abs(post.lav) : 0, har ? Math.abs(post.hoy) : 0, 1.5) * 1.3;
    const pos = (v) => klem(((v + m) / (2 * m)) * 100, 0, 100);
    return '<div class="bidragfigur"><div class="skala skala--bidrag" aria-hidden="true"><span class="skala__spor"></span>' +
      '<span class="skala__null" style="left:50%"><i>Landsgjennomsnittet</i></span>' +
      (har ? '<span class="skala__ci" style="left:' + pos(post.lav) + "%;width:" + Math.max(pos(post.hoy) - pos(post.lav), 0.6) + '%"></span>' : "") +
      '<span class="skala__prikk" style="left:' + pos(post.v) + '%"><i>' + esc(bt(post.v)) + "</i></span></div>" +
      '<p class="mikro">Prikken er skolebidraget (' + esc(bt(post.v)) + ")." + (har ? " Feltet rundt viser usikkerheten (fra " + esc(bt(post.lav)) + " til " + esc(bt(post.hoy)) + ")." : "") + " Streken er landsgjennomsnittet, som er satt til 0." +
      "</p></div>";
  };
  /* Hva skolebidraget er, og hvordan det skal leses. Samme tekst på alle sidene som viser det (beslutningene punkt 6). */
  NS.BIDRAGHVA = "Skolens bidrag viser om elevene har fått bedre eller dårligere resultater enn ventet ut fra forutsetningene sine. Tallet er Utdanningsdirektoratets skolebidrag.";
  NS.BIDRAGIKKE = "Skolens bidrag viser hvordan skolen ligger an mot landsgjennomsnittet. Det kan ikke brukes til å si at den ene skolen er bedre enn den andre, eller at en skole er blitt bedre eller dårligere.";
  NS.bidragforbehold = (medKilde) => '<h3>Slik skal skolebidraget leses</h3><ul class="punkter">' +
    "<li>" + NS.BIDRAGIKKE + "</li>" +
    "<li>Skolebidraget henger også sammen med elevgrunnlag og landsdel.</li>" +
    "<li>Skolebidraget dekker lesing, regning, engelsk og skriftlig eksamen, ikke alt en skole gjør.</li>" +
    "<li>For små skoler svinger tallet mye. Utdanningsdirektoratet skriver: «Skolebidragsindikatorer beregnet for små skoler og kommuner vil være sårbare for enkeltprestasjoner.»</li></ul>" +
    (medKilde ? '<p class="liten">Kilde: Utdanningsdirektoratets statistikkbank, tabellene for skolebidrag. <a href="om-tallene.html#bidrag">Mer om skolens bidrag</a></p>' : "");
  /* «Slik fordeler skolene seg». rader: [{ navn, f: [over, som, under, uten tall] }]. status: skolens egen, så den kan pekes ut. */
  NS.bidragfordeling = function (rader, status) {
    const ord = ["over forventet", "som forventet", "under forventet", "uten tall"], klasse = ["over", "som", "under", "uten"];
    const egen = status === "over" ? 0 : status === "som" ? 1 : status === "under" ? 2 : status ? 3 : -1;
    const li = rader.filter((r) => r && r.f).map((r) => {
      const sum = r.f.reduce((a, c) => a + c, 0);
      const deler = r.f.map((n, i) => NS.tall(n, 0) + " " + ord[i] + (i === egen && n > 0 ? (n === 1 ? " (denne skolen)" : " (denne skolen er en av dem)") : ""));
      const alene = sum === 1 && egen >= 0 && r.f[egen] === 1; // skolen er den eneste i området
      const tekst = alene ? "Denne skolen er den eneste her (" + ord[egen] + ")." : sum ? deler.slice(0, 3).join(", ") + " og " + deler[3] + "." : "Ingen skoler.";
      const stolpe = sum ? '<span class="segstolpe" aria-hidden="true">' + r.f.map((n, i) => (n ? '<i class="seg seg--' + klasse[i] + '" style="flex-grow:' + n + '"></i>' : "")).join("") + "</span>" : "";
      return '<li><span class="bfordeling__navn">' + esc(r.navn) + "</span>" + stolpe + '<span class="bfordeling__tekst">' + esc(tekst) + "</span></li>";
    }).join("");
    return '<div class="bfordeling"><div class="forklaring" aria-hidden="true">' + klasse.map((k, i) => '<span><i class="seg seg--' + k + ' seg--nokkel"></i>' + NS.storForbokstav(ord[i]) + "</span>").join("") + "</div><ul>" + li + "</ul></div>";
  };
  /* Historikk som utfall per periode, uten piler. historikk: [[periode, status, verdi, nedre, øvre, antall]], eldste først. */
  NS.bidraghistorikk = function (historikk, bildetekst) {
    if (!historikk || !historikk.length) return "";
    const etikett = bildetekst || "Skolebidrag i tidligere perioder";
    return NS.tabellramme('<table class="tabell tabell--tett"><caption class="sr">' + esc(etikett) + "</caption><thead><tr>" +
      '<th scope="col">Periode</th><th scope="col">Utfall</th><th scope="col" class="h">Skolebidrag</th><th scope="col" class="h">Usikkerhet</th><th scope="col" class="h">Elever</th></tr></thead><tbody>' +
      historikk.slice().reverse().map((r) => '<tr><th scope="row">' + esc(r[0]) + "</th><td>" + esc((NS.BIDRAG[r[1]] || {}).merke || "") + '</td><td class="h">' + esc(bt(r[2])) + '</td><td class="h">' +
        (NS.erTall(r[3]) && NS.erTall(r[4]) ? esc(bt(r[3]) + " til " + bt(r[4])) : "") + '</td><td class="h">' + esc(NS.erTall(r[5]) ? NS.tall(r[5], 0) : "") + "</td></tr>").join("") +
      "</tbody></table>", etikett);
  };

  /* ================= 8. Feil, innhold som tegnes ved åpning, og oppstart ================= */

  /* Vennlig melding med søk. valg: { tittel, tekst, sok (standard ja), lenker: [[href, tekst]] } */
  NS.melding = function (el, valg) {
    if (!el) return;
    valg = valg || {};
    const h1 = $("h1"), h = h1 && !el.contains(h1) ? "h2" : "h1"; // har siden allerede en hovedoverskrift, blir meldingen en h2
    el.innerHTML = '<div class="ramme smal meldingsside"><' + h + ' class="meldingsside__tittel">' + esc(valg.tittel || "") + "</" + h + '><p class="ingress">' + esc(valg.tekst || "") + "</p>" +
      (valg.sok === false ? "" : NS.sokHtml({ hint: "Søk etter skole, kommune eller fylke" })) +
      (valg.lenker ? '<p class="meldingsside__lenker">' + valg.lenker.map((l) => '<a href="' + esc(l[0]) + '">' + esc(l[1]) + "</a>").join("") + "</p>" : "") + "</div>";
    $$("[data-sok]", el).forEach(NS.sok);
  };
  /* Melding for en feil fra NS.hent. hva: «skolen», «kommunen» … 404 gir «fant ikke», alt annet «fikk ikke hentet». */
  NS.feil = function (el, feil, hva) {
    if (NS.finnesIkke(feil)) NS.melding(el, { tittel: "Vi fant ikke " + (hva || "siden"), tekst: "Adressen kan være feil, eller så er " + (hva || "den") + " ikke med på nettstedet. Prøv å søke i stedet." });
    else NS.melding(el, { tittel: "Vi fikk ikke hentet tallene", tekst: "Noe gikk galt da siden skulle hente tallene. Sjekk nettforbindelsen og prøv å laste siden på nytt.", sok: false, lenker: [[location.href, "Last siden på nytt"]].concat(document.body.dataset.side === "forside" ? [] : [["index.html", "Til forsiden"]]) });
    if (!NS.finnesIkke(feil) && window.console) console.warn("Norske skoler: " + (feil && feil.message ? feil.message : feil));
  };
  NS.laster = (el, tekst) => { if (el) el.innerHTML = '<div class="ramme laster" role="status">' + esc(tekst || "Henter tallene …") + "</div>"; };

  /* Innhold som først tegnes når det åpnes. NS.lat(fn) gir en id. Sett den som data-lat på en <details>
     (innholdet legges i elementet med klassen lat__inn inni), eller på en knapp med aria-controls. */
  const late = new Map();
  NS.lat = function (fn) { const id = NS.id("lat"); late.set(id, fn); return id; };
  function fyllLat(id, maal) {
    const fn = late.get(id); if (!fn || !maal) return;
    late.delete(id);
    try { maal.innerHTML = fn(); } catch (e) { maal.innerHTML = '<p class="dempet">Dette innholdet kunne ikke vises.</p>'; if (window.console) console.warn(e); }
    NS.tegnet();
  }
  document.addEventListener("toggle", (e) => {
    const d = e.target; if (!d || !d.matches || !d.matches("details[data-lat]") || !d.open) return;
    fyllLat(d.dataset.lat, $(".lat__inn", d));
  }, true);
  document.addEventListener("click", (e) => {
    const b = e.target.closest && e.target.closest("button[data-lat][aria-controls]"); if (!b) return;
    const maal = document.getElementById(b.getAttribute("aria-controls")); if (!maal) return;
    const apen = b.getAttribute("aria-expanded") !== "true";
    b.setAttribute("aria-expanded", String(apen)); maal.hidden = !apen;
    if (apen) fyllLat(b.dataset.lat, $(".lat__inn", maal) || maal);
  });

  /* Hint over tabeller som er bredere enn rammen sin: «Rull sidelengs …». Settes inn og skjules av seg selv.
     Tabeller med eget hint (data-rullehint i nærheten) og rammer merket data-uten-hint er ikke med. */
  NS.RULLETEKST = "Tabellen er bredere enn skjermen. Rull sidelengs for å se alle kolonnene.";
  NS.rullehint = function () {
    $$("main .tabellrulle").forEach((r) => {
      if (r.hasAttribute("data-uten-hint") || r.closest("[data-tabell]")) return;
      let hint = r.previousElementSibling && r.previousElementSibling.hasAttribute("data-rull") ? r.previousElementSibling : null;
      const bred = r.clientWidth > 0 && r.scrollWidth > r.clientWidth + 1;
      if (!hint && !bred) return;
      if (!hint) { hint = document.createElement("p"); hint.className = "rullehint"; hint.setAttribute("data-rull", ""); hint.textContent = NS.RULLETEKST; r.parentNode.insertBefore(hint, r); }
      hint.hidden = !bred;
    });
  };
  let rullTimer = 0;
  const rullSnart = () => { clearTimeout(rullTimer); rullTimer = setTimeout(NS.rullehint, 60); };
  document.addEventListener("ns:tegnet", rullSnart);
  document.addEventListener("toggle", rullSnart, true);
  document.addEventListener("click", (e) => { if (e.target.closest && e.target.closest("button[aria-controls]")) rullSnart(); });
  window.addEventListener("resize", rullSnart);

  /* Sidene melder seg med NS.side(fn). fn(meta) kalles når rammen står og meta.json er hentet.
     Kall NS.tegnet() når innhold er tegnet, så kommentarknappene settes på de nye delene. */
  let sidefn = null;
  NS.side = (fn) => { sidefn = fn; };
  let tegnTimer = null;
  NS.tegnet = () => { clearTimeout(tegnTimer); tegnTimer = setTimeout(() => document.dispatchEvent(new Event("ns:tegnet")), 0); };
  NS.beholder = () => $("[data-beholder]") || $("main");

  document.addEventListener("DOMContentLoaded", () => {
    byggRamme();
    document.dispatchEvent(new Event("ns:klar"));
    NS.meta().then((m) => {
      fyllRamme(m);
      if (!sidefn) { const b = $("[data-beholder]"); if (b && !b.children.length) NS.melding(b, { tittel: "Denne siden er ikke ferdig", tekst: "Siden er under arbeid. Du kan søke etter en skole, en kommune eller et fylke i mellomtiden." }); return null; }
      return sidefn(m);
    }).catch((f) => {
      /* Deler av en side som bare gir mening med tall (merket data-vent), skjules når tallene ikke kom. */
      $$("[data-vent]").forEach((el) => (el.hidden = true));
      NS.feil(NS.beholder(), f);
    }).then(() => NS.tegnet());
  });
})();
