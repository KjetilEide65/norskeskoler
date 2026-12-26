/* Sammenligningen: sammenlign.html?id=<organisasjonsnummer>,<organisasjonsnummer>… (inntil fire skoler)

   Siden henter meta.json, land.json og skolefilen til hver skole. Skoler legges til med søk (sok.json) og fjernes
   med en knapp. Valget ligger i adressen, så en sammenligning kan deles som lenke.

   Det som vises, i denne rekkefølgen: skolene som er valgt, «Om skolene» (kommune, eierform, trinn og elevtall),
   «Skolens bidrag» (utfall per trinngruppe, med periode) og «Tallene hver for seg» (hovedtallene for barnetrinn,
   ungdomstrinn, grunnskolen samlet og videregående, når minst to av skolene har trinnene).

   Reglene siden følger (docs/beslutninger.md):
   - Ingen vinner, ingen rangering og ingen utheving av høyeste tall. Nivåordene gjelder hver skole mot landet.
   - Siste publiserte år er hovedtallet. Året og antallet bak tallet står ved tallet.
   - Tall som ikke gjelder en skole, får celleteksten fra datakontrakten, aldri et antall.
   - Nettleseren regner ikke ut tall. Den setter tallene fra filene ved siden av hverandre. */
(function () {
  "use strict";
  const NS = window.NS, esc = NS.esc, og = NS.og;
  const MAKS = 4;
  const TRINNREKKE = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "vg1", "vg2", "vg3"];
  const BIDRAGTRINN = ["1-4", "5-7", "8-10"];
  const GRUPPER = ["b", "u", "gs", "vgs"];
  const SOKIKON = '<svg width="20" height="20" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="9" cy="9" r="6"/><path d="m14 14 4 4"/></svg>';

  let M, L, rot, inn;
  let ider = [];            // organisasjonsnumrene som er valgt, i rekkefølgen de ble lagt til
  const filer = {};         // organisasjonsnummer -> skolefilen
  const farge = {};         // organisasjonsnummer -> plass i NS.FARGER. Fargen følger skolen mens siden er åpen.
  let merknader = [];       // beskjeder om adressen: ukjente numre og for mange skoler
  let lukkVelger = null;

  const si = (tekst) => { const s = document.getElementById("sml-status"); if (s) s.textContent = tekst; };
  const eierform = (S) => (S.eierform === "P" ? "Privat skole" : "Offentlig skole");
  const harGruppe = (S, g) => (g === "gs" ? (S.grupper || []).some((x) => x === "b" || x === "u") : (S.grupper || []).indexOf(g) >= 0);
  const gruppetittel = (g) => (g === "gs" ? "Grunnskolen samlet" : NS.gruppenavn(g));

  /* ================= Valget: adressen, fargene, legg til og fjern ================= */
  function lesAdresse() {
    const raa = (NS.param("id") || "").split(/[,;\s]+/).filter(Boolean);
    const unike = raa.filter((x, i) => raa.indexOf(x) === i);
    if (unike.length > MAKS) merknader.push("Du kan sammenligne inntil fire skoler om gangen. Vi viser de fire første i adressen.");
    return unike.slice(0, MAKS);
  }
  function skrivAdresse() {
    try { history.replaceState(null, "", ider.length ? "?id=" + ider.join(",") : location.pathname); } catch (e) { /* adressen kan ikke endres her, siden virker likevel */ }
  }
  function giFarge(orgnr) {
    if (farge[orgnr] != null) return;
    const brukt = ider.filter((x) => x !== orgnr).map((x) => farge[x]);
    for (let i = 0; i < MAKS; i++) if (brukt.indexOf(i) < 0) { farge[orgnr] = i; return; }
    farge[orgnr] = 0;
  }
  const fargekode = (S) => NS.FARGER[(farge[S.orgnr] || 0) % NS.FARGER.length];
  const antalltekst = () => (ider.length === 1 ? "Én skole er valgt." : ider.length + " skoler er valgt.");

  /* Henter skolefilene. Et nummer uten skolefil gir null. Andre feil kastes videre. */
  function hentAlle(liste) {
    return Promise.all(liste.map((id) => NS.hentSkole(id).then((S) => ({ id: id, S: S }), (f) => { if (NS.finnesIkke(f)) return { id: id, S: null }; throw f; })));
  }
  function leggTil(orgnr) {
    if (ider.length >= MAKS || ider.indexOf(orgnr) >= 0) return Promise.resolve(true);
    return NS.hentSkole(orgnr).then((S) => {
      if (ider.indexOf(orgnr) < 0 && ider.length < MAKS) { ider.push(orgnr); filer[orgnr] = S; giFarge(orgnr); }
      merknader = []; skrivAdresse();
      /* Når to skoler er valgt, er det sammenligningen leseren vil se. Da flyttes fokus dit, så tastaturet på en telefon ikke dekker den. */
      tegn({ fokus: ider.length < 2 ? "sok" : "tittel", si: S.navn + " er lagt til. " + antalltekst() });
      return true;
    }, () => false);
  }
  function fjern(orgnr) {
    const i = ider.indexOf(orgnr); if (i < 0) return;
    const navn = filer[orgnr] ? filer[orgnr].navn : "Skolen";
    ider.splice(i, 1); delete farge[orgnr];
    merknader = []; skrivAdresse();
    tegn({ fokus: "fjern", plass: i, si: navn + " er fjernet. " + (ider.length ? antalltekst() : "Ingen skoler er valgt.") });
  }

  /* ================= Skolene som er valgt, og søket ================= */
  /* «Bærum, Akershus». Fylket står ikke når det heter det samme som kommunen. */
  function sted(S) {
    const k = S.kommune && S.kommune.navn, f = S.fylke && S.fylke.navn;
    return [k, f && f !== k ? f : null].filter(Boolean).join(", ");
  }
  function kort(S) {
    return '<li class="sml-skole" style="--farge:' + fargekode(S) + '"><h3><a href="' + NS.lenke.skole(S.orgnr) + '">' + esc(S.navn) + "</a></h3>" +
      '<p class="mikro">' + esc([sted(S), eierform(S)].filter(Boolean).join(" · ")) + "</p>" +
      '<button type="button" class="fjern" data-fjern="' + esc(S.orgnr) + '" title="Fjern" aria-label="Fjern ' + esc(S.navn) + ' fra sammenligningen">×</button></li>';
  }
  function velgerHtml(n) {
    return '<div class="sok sml-velger" data-velger><label for="sml-sok">' + (n ? "Legg til en skole i sammenligningen" : "Søk etter den første skolen") + "</label>" +
      '<div class="sok__felt">' + SOKIKON + '<input id="sml-sok" type="search" role="combobox" aria-expanded="false" aria-autocomplete="list" aria-controls="sml-sok-liste" ' +
      'autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="Skriv navnet på skolen"></div>' +
      '<ul class="sok__liste" id="sml-sok-liste" role="listbox" aria-label="Skoler du kan legge til" hidden></ul></div>';
  }
  function valgSeksjon(skoler) {
    const n = skoler.length;
    let h = '<section data-km="sml-valg" data-km-tittel="Valg av skoler"><h2 id="sml-valgte" tabindex="-1">' + (n > 1 ? "Skolene du sammenligner" : n ? "Skolen du har valgt" : "Velg skoler") + "</h2>";
    h += merknader.map((t) => '<div class="infoboks infoboks--obs"><p>' + esc(t) + "</p></div>").join("");
    if (!n) h += '<p class="sml__tom">Søk etter den første skolen i feltet under. Du kan legge til inntil fire skoler. Adressen i nettleseren følger valget ditt, så du kan dele sammenligningen med andre.</p>';
    /* Feltet står først til to skoler er valgt, så det ikke forveksles med søket i toppen, som åpner en skoleside. */
    if (n > 1) h += '<p class="sml__til"><a href="#sml-bidrag">Gå til tallene</a></p>';
    const kortliste = n ? '<ul class="sml-hode">' + skoler.map(kort).join("") + "</ul>" : "";
    if (n === 1) return h + velgerHtml(n) + kortliste + "</section>";
    h += kortliste;
    h += n < MAKS ? velgerHtml(n) : '<p class="sml__fullt">Du har valgt fire skoler. Fjern en skole for å legge til en annen.</p>';
    return h + "</section>";
  }

  /* Søket etter skoler å legge til. Samme tastatur som søket i toppen: pil opp og ned, Home, End, Enter og Escape. */
  function kobleVelger() {
    const boks = NS.$("[data-velger]", rot);
    lukkVelger = null;
    if (!boks) return;
    const felt = NS.$("input", boks), liste = NS.$(".sok__liste", boks);
    let treff = [], aktiv = -1, indeks = null, feilet = false, opptatt = false;

    const lukk = (lukkVelger = () => { liste.hidden = true; felt.setAttribute("aria-expanded", "false"); felt.removeAttribute("aria-activedescendant"); aktiv = -1; });
    const merk = () => {
      NS.$$('[role="option"]', liste).forEach((li, i) => { li.setAttribute("aria-selected", i === aktiv ? "true" : "false"); li.classList.toggle("aktiv", i === aktiv); if (i === aktiv) li.scrollIntoView({ block: "nearest" }); });
      if (aktiv >= 0) felt.setAttribute("aria-activedescendant", "sml-sok-" + aktiv); else felt.removeAttribute("aria-activedescendant");
    };
    const melding = (tekst) => {
      liste.innerHTML = '<li class="sok__tom" role="presentation"></li>'; liste.firstChild.textContent = tekst;
      liste.hidden = false; felt.setAttribute("aria-expanded", "true"); felt.removeAttribute("aria-activedescendant"); si(tekst); treff = []; aktiv = -1;
    };
    function vis() {
      const tekst = felt.value.trim();
      if (NS.sokenorm(tekst).length < 2) { treff = []; lukk(); return; }
      if (feilet) { melding("Søket virker ikke akkurat nå. Prøv å laste siden på nytt."); return; }
      if (!indeks) { melding("Henter søkelisten …"); return; }
      treff = NS.sokTreff(indeks, tekst).filter((t) => t.type === "skole")
        .map((t) => ({ t: t, orgnr: (/[?&]id=(\d{9})(?:&|$)/.exec(t.href) || [])[1] })).filter((x) => x.orgnr);
      aktiv = -1;
      if (!treff.length) { melding("Ingen skoler passer med «" + tekst + "». Prøv navnet på skolen eller kommunen."); return; }
      liste.textContent = "";
      treff.forEach((x, i) => {
        const valgt = ider.indexOf(x.orgnr) >= 0;
        const li = document.createElement("li"); li.className = "sok__valg"; li.id = "sml-sok-" + i; li.setAttribute("role", "option"); li.setAttribute("aria-selected", "false"); li.dataset.i = i;
        if (valgt) li.setAttribute("aria-disabled", "true");
        const a = document.createElement("span"); a.className = "sok__navn"; a.textContent = x.t.navn;
        const b = document.createElement("span"); b.className = "sok__under"; b.textContent = valgt ? "Allerede valgt" : x.t.under;
        li.appendChild(a); li.appendChild(b); liste.appendChild(li);
      });
      liste.hidden = false; felt.setAttribute("aria-expanded", "true"); felt.removeAttribute("aria-activedescendant");
      si(treff.length + (treff.length === 1 ? " forslag. Trykk Enter for å legge til skolen." : " forslag. Bruk piltastene for å velge."));
    }
    function last() {
      if (indeks || feilet) return;
      NS.sokeindeks().then((i) => { indeks = i; if (document.activeElement === felt) vis(); }, () => { feilet = true; if (document.activeElement === felt) vis(); });
    }
    function velg(i) {
      const x = treff[i];
      if (!x || opptatt || ider.indexOf(x.orgnr) >= 0) return;
      opptatt = true; melding("Henter " + x.t.navn + " …");
      leggTil(x.orgnr).then((ok) => { opptatt = false; if (!ok && document.body.contains(felt)) melding("Vi fikk ikke hentet skolen. Prøv igjen."); });
    }
    felt.addEventListener("focus", () => { last(); vis(); });
    felt.addEventListener("input", () => { last(); vis(); });
    felt.addEventListener("keydown", (e) => {
      const apen = !liste.hidden && treff.length;
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        if (!apen) { vis(); if (!treff.length) return; }
        e.preventDefault();
        aktiv = aktiv < 0 ? (e.key === "ArrowDown" ? 0 : treff.length - 1) : (aktiv + (e.key === "ArrowDown" ? 1 : -1) + treff.length) % treff.length;
        merk();
      } else if (apen && (e.key === "Home" || e.key === "End") && aktiv >= 0) { e.preventDefault(); aktiv = e.key === "Home" ? 0 : treff.length - 1; merk(); }
      else if (e.key === "Enter") {
        e.preventDefault();
        if (!apen) { last(); vis(); }
        if (!treff.length) return;
        /* Uten et merket forslag velges det første som ikke alt er valgt. */
        let i = aktiv;
        if (i < 0) for (let j = 0; j < treff.length; j++) if (ider.indexOf(treff[j].orgnr) < 0) { i = j; break; }
        if (i >= 0) velg(i);
      }
      else if (e.key === "Escape") { if (!liste.hidden) { e.preventDefault(); lukk(); } }
      else if (e.key === "Tab") lukk();
    });
    liste.addEventListener("mousedown", (e) => e.preventDefault()); // feltet beholder fokus når man trykker i listen
    liste.addEventListener("click", (e) => { const li = e.target.closest('[role="option"]'); if (li) velg(Number(li.dataset.i)); });
    liste.addEventListener("mousemove", (e) => { const li = e.target.closest('[role="option"]'); if (li && Number(li.dataset.i) !== aktiv) { aktiv = Number(li.dataset.i); merk(); } });
  }

  /* ================= Tabellene ================= */
  /* Kolonnehodene for skolene. Det lille merket har skolens farge, den samme som i fordelingene. */
  function skolehoder(skoler, hoyre) {
    return skoler.map((S) => '<th scope="col"' + (hoyre ? ' class="h"' : "") + '><span class="smlkol"><i class="fk-prikk" style="background:' + fargekode(S) + '" aria-hidden="true"></i>' +
      '<a href="' + NS.lenke.skole(S.orgnr) + '">' + esc(S.navn) + "</a></span></th>").join("");
  }
  /* På smale skjermer blir hver rad et kort med skolene under hverandre (NS.stabeltabell), så alle skolene synes samtidig. */
  const tabell = (bildetekst, hode, kropp) => NS.tabellramme(NS.stabeltabell('<table class="tabell tabell--tett smltabell"><caption class="sr">' + esc(bildetekst) + "</caption><thead><tr>" + hode + "</tr></thead>" + kropp + "</table>"), bildetekst);
  const kol = (S) => ' data-kol="' + esc(S.navn) + '" style="--farge:' + fargekode(S) + '"';

  /* ---- Om skolene ---- */
  /* Elevtallet: én del for grunnskolen og én for videregående (tillegget elever.vgs hos skoler med begge), som på skolesiden. */
  function elevdeler(S) {
    const e = S.elever; if (!e) return [];
    const erVgs = (d) => Object.keys(d.trinn || {}).some((t) => /^vg/.test(t)) || (d.program || []).length > 0 || !harGruppe(S, "gs");
    const ut = [{ nivaa: erVgs(e) ? "vgs" : "gs", d: e }];
    if (e.vgs) ut.push({ nivaa: "vgs", d: e.vgs });
    return ut;
  }
  function trinn(S) {
    const t = [].concat.apply([], elevdeler(S).map((x) => Object.keys(x.d.trinn || {})));
    return NS.trinntekst(t.sort((a, b) => TRINNREKKE.indexOf(a) - TRINNREKKE.indexOf(b)));
  }
  function elevcelle(S) {
    const deler = elevdeler(S);
    if (!deler.length) return esc(NS.celletekst(null));
    return deler.map((x) => {
      const hvor = deler.length > 1 ? (x.nivaa === "vgs" ? " på videregående" : " i grunnskolen") : "";
      const tekst = NS.erTall(x.d.alle) ? '<span class="tall">' + esc(NS.tall(x.d.alle, 0)) + "</span>" + (x.d.alle === 1 ? " elev" : " elever") + hvor
        : esc(NS.celletekst(null)) + (hvor ? " (" + hvor.trim() + ")" : "");
      return "<div>" + tekst + (x.d.periode ? '<small class="ubrutt">' + esc(x.d.periode) + "</small>" : "") + "</div>";
    }).join("");
  }
  function omSeksjon(skoler) {
    const rad = (navn, fn) => '<tr><th scope="row">' + esc(navn) + "</th>" + skoler.map((S) => '<td class="smltabell__tekst"' + kol(S) + ">" + fn(S) + "</td>").join("") + "</tr>";
    const kropp = "<tbody>" +
      rad("Kommune", (S) => (S.kommune ? '<a href="' + NS.lenke.kommune(S.kommune.nr) + '">' + esc(S.kommune.navn) + "</a>" : "") +
        (S.fylke && !(S.kommune && S.kommune.navn === S.fylke.navn) ? "<small>" + esc(S.fylke.navn) + "</small>" : "")) +
      rad("Eierform", (S) => esc(eierform(S)) + (S.eier && S.eier.trim().toLowerCase() !== S.navn.trim().toLowerCase() ? "<small>Eies av " + esc(S.eier) + "</small>" : "") +
        (S.egen && M.eier && M.eier.skoletekst ? "<small>" + esc(M.eier.skoletekst) + "</small>" : "")) +
      rad("Trinn", (S) => esc(trinn(S) || NS.celletekst(null))) +
      rad("Elever", elevcelle) + "</tbody>";
    return '<section data-km="sml-om" data-km-tittel="Om skolene"><h2>Om skolene</h2>' +
      tabell("Om skolene: kommune, eierform, trinn og elevtall", '<th scope="col">Om skolen</th>' + skolehoder(skoler, false), kropp) + "</section>";
  }

  /* ---- Skolens bidrag ---- */
  function bidragpost(S, trinngruppe) {
    const post = (S.bidrag || []).filter((b) => b.trinn === trinngruppe)[0];
    if (post) return post;
    /* Grunnskoler uten elevtall og uten tall har ingen poster. De får samme utfall som andre skoler uten skolebidrag. */
    if (!(S.bidrag || []).length && S.bidragGrunn !== "vgs" && harGruppe(S, trinngruppe === "8-10" ? "u" : "b")) return { trinn: trinngruppe, status: S.eierform === "P" ? "privat" : "ikke_beregnet", periode: null };
    return null;
  }
  const harBidragstall = (p) => !!p && NS.erTall(p.v) && (p.status === "over" || p.status === "som" || p.status === "under");
  function grunnlagliste(skoler, trinngrupper) {
    return '<div class="grunnlagliste">' + skoler.map((S) => trinngrupper.map((t) => {
      const p = bidragpost(S, t);
      return harBidragstall(p) ? "<h4>" + esc(S.navn + ", " + NS.variantnavn(t) + ": " + NS.BIDRAG[p.status].merke) + "</h4>" + NS.bidraggrunnlag(p) : "";
    }).join("")).join("") + "</div>";
  }
  function bidragSeksjon(skoler) {
    const trinngrupper = BIDRAGTRINN.filter((t) => skoler.some((S) => bidragpost(S, t)));
    const status = {}, brukt = {};
    const kropp = "<tbody>" + trinngrupper.map((t) => {
      const siste = (M.bidrag && M.bidrag.siste && M.bidrag.siste[t]) || "";
      return '<tr><th scope="row">' + esc(NS.variantnavn(t)) + (siste ? '<small class="smltabell__aarliten">' + esc(siste) + "</small>" : "") +
        '</th><td class="ubrutt smltabell__aar stabel-skjul">' + esc(siste) + "</td>" + skoler.map((S) => {
        const p = bidragpost(S, t);
        if (!p) { brukt.g = 1; return '<td class="smltabell__tekst"' + kol(S) + ">" + NS.celle([null, "g", null], "", { kort: true }) + "</td>"; }
        status[p.status] = 1;
        return '<td class="smltabell__tekst"' + kol(S) + ">" + esc((NS.BIDRAG[p.status] || {}).merke || NS.celletekst(null)) +
          (p.periode && p.periode !== siste ? '<small class="ubrutt">' + esc(p.periode) + "</small>" : "") + "</td>";
      }).join("") + "</tr>";
    }).join("") + "</tbody>";
    const medTall = status.over || status.som || status.under;
    const noter = [];
    if (medTall) noter.push("«Over forventet» betyr at skolebidraget ligger over landsgjennomsnittet også når vi tar hensyn til usikkerheten. «Under forventet» betyr at det ligger under også når vi gjør det. Ellers står det «Som forventet».");
    if (status.privat) noter.push("Finnes ikke for denne skolen: Utdanningsdirektoratet publiserer ikke skolebidrag for den enkelte private skole (sist for 2018+2019).");
    if (status.ikke_beregnet) noter.push("Ikke beregnet: Utdanningsdirektoratet publiserer ikke skolebidrag når færre enn 20 elever er med, når skolen bare har resultater for den ene av de to årgangene, når over halvparten av elevene mangler tidligere resultater, eller når skolen er en internasjonal skole. Det sier ingenting om skolen.");
    if (skoler.some((S) => harGruppe(S, "vgs") || S.bidragGrunn === "vgs")) noter.push("Utdanningsdirektoratet har ikke publisert skolebidrag for videregående skoler siden 2019–20.");
    let h = '<section id="sml-bidrag" data-km="sml-bidrag" data-km-tittel="Skolens bidrag"><h2>Skolens bidrag</h2>' +
      "<p>" + esc(NS.BIDRAGHVA) + " Det vises for 1.–4., 5.–7. og 8.–10. trinn hver for seg.</p>" +
      (medTall ? '<p class="sml__obs"><strong>' + esc(NS.BIDRAGIKKE) + "</strong></p>" : "");
    if (trinngrupper.length) {
      h += tabell("Skolens bidrag: utfall per trinngruppe", '<th scope="col">Trinngruppe</th><th scope="col" class="smltabell__smal smltabell__aar">Periode</th>' + skolehoder(skoler, false), kropp) + NS.cellenote(brukt);
    }
    h += '<div class="sml__merknader">' + noter.map((t) => "<p>" + esc(t) + "</p>").join("") + "</div>";
    if (medTall) {
      h += '<div class="infoboks">' + NS.bidragforbehold(false) + "</div>" +
        '<details class="mer" data-lat="' + NS.lat(() => grunnlagliste(skoler, trinngrupper)) + '"><summary>Vis tallene bak «Over», «Som» og «Under forventet»</summary><div class="lat__inn"></div></details>';
    }
    return h + "</section>";
  }

  /* ---- Tallene hver for seg ---- */
  /* Fordelingen blant skolene i landet, med skolene som har tall og minst 20 bak tallet, som prikker. */
  function strek(nokkel, g, skoler) {
    const ford = ((L.ford || {})[g] || {})[nokkel] || null, per = NS.sistePeriode(nokkel), punkter = [], utenfor = [];
    skoler.forEach((S) => {
      const post = harGruppe(S, g) ? (S.tall || {})[nokkel] : null, rad = post ? NS.siste(post, nokkel) : null;
      if (!rad || !NS.erTall(rad[1])) return;
      if (post.faa) { utenfor.push(S.navn); return; }
      punkter.push({ navn: S.navn, v: rad[1], farge: fargekode(S) });
    });
    const faa = NS.faaord(nokkel); // «få elever», «få svar» eller «få lærere»
    const note = "Fordelingen har vi regnet ut selv av tallene til skolene." + (punkter.length === 1 ? " Prikken viser " + punkter[0].navn + "." : "") +
      (utenfor.length ? " " + og(utenfor) + " er ikke plassert på streken, fordi tallet bygger på " + faa + "." : "");
    return NS.fordelingsstrek({ nokkel: nokkel, navn: NS.storForbokstav(NS.gruppeflertall(g)) + " i landet" + (per ? ", " + per : ""), ford: ford, punkter: punkter, note: note }) +
      '<div class="forklaring" aria-hidden="true"><span><i class="fk-spenn"></i>Åtte av ti skoler</span><span><i class="fk-strek"></i>Den midterste skolen</span></div>';
  }
  function tallrad(nokkel, g, skoler, brukt, antallKol) {
    const per = NS.sistePeriode(nokkel), variant = NS.del(nokkel)[1], def = NS.ind(nokkel) || {}, enhet = NS.enhet(nokkel);
    const celle = (attr, rad, tillegg) => { const strek = NS.yrkstrek(rad, nokkel); if (strek) { brukt.yrk = 1; return '<td class="h"' + attr + ">" + strek + "</td>"; } const k = NS.cellekode(rad ? rad[1] : null); if (k !== "tall") brukt[k] = 1; return '<td class="h"' + attr + ">" + NS.celle(rad, nokkel, { kort: true }) + (tillegg || "") + "</td>"; };
    let paaStreken = 0;
    const celler = skoler.map((S) => {
      if (!harGruppe(S, g)) return celle(kol(S), [per, "g", null]);
      const post = (S.tall || {})[nokkel], rad = post ? NS.siste(post, nokkel) : null;
      if (!rad || !NS.erTall(rad[1])) return celle(kol(S), rad);
      if (!post.faa) paaStreken++;
      const nv = NS.nivaaord(post.nv, nokkel);
      return celle(kol(S), rad, (nv ? '<small class="sml-nv">' + esc(nv) + "</small>" : "") + (post.faa ? "<small>" + esc(NS.faaord(nokkel)) + "</small>" : ""));
    }).join("");
    const ford = ((L.ford || {})[g] || {})[nokkel] || null, rid = NS.id("smlrad");
    const knapp = ford && paaStreken ? '<button type="button" class="detaljknapp" data-lat="' + NS.lat(() => strek(nokkel, g, skoler)) + '" aria-controls="' + rid + '" aria-expanded="false">Fordeling<span class="sr"> for ' + esc(NS.tallnavn(nokkel)) + "</span></button>" : "";
    return '<tr><th scope="row">' + esc(def.kort || nokkel) + (variant && variant !== "alle" ? "<small>" + esc(NS.variantnavn(variant)) + "</small>" : "") + (enhet ? "<small>" + esc(enhet) + "</small>" : "") +
      (per ? '<small class="smltabell__aarliten">' + esc(per) + "</small>" : "") +
      (def.lavBedre === true ? '<small class="radmerke">Lavt tall er bra.</small>' : "") +
      NS.merketekster(nokkel).map((t) => '<small class="radmerke">' + esc(t) + "</small>").join("") + "</th>" +
      '<td class="ubrutt smltabell__aar stabel-skjul">' + esc(per || "") + "</td>" + celler + celle(' data-kol="Landet"', NS.rad((((L.tall || {})[nokkel]) || {}).s, per)) + "<td>" + knapp + "</td></tr>" +
      (knapp ? '<tr class="detaljrad" id="' + rid + '" hidden><td colspan="' + antallKol + '"><div class="lat__inn"></div></td></tr>' : "");
  }
  function gruppetabell(g, skoler) {
    const brukt = {}, antallKol = skoler.length + 4; // tall, år, skolene, landet og knappen for fordelingen
    let kropp = "";
    (M.deler || []).forEach((del) => {
      const nokler = NS.nokler(g, del.id).hoved;
      if (!nokler.length) return;
      kropp += '<tbody><tr class="gruppeskille"><th colspan="' + antallKol + '" scope="rowgroup"><span>' + esc(del.navn) + "</span></th></tr>" +
        nokler.map((n) => tallrad(n, g, skoler, brukt, antallKol)).join("") + "</tbody>";
    });
    const med = skoler.filter((S) => harGruppe(S, g)), navn = { b: "barnetrinn", u: "ungdomstrinn", vgs: "videregående", gs: "barnetrinn eller ungdomstrinn" }[g];
    const hvem = med.length === skoler.length ? "" : '<p class="dempet liten">' + esc(og(med.map((S) => S.navn)) + " har " + navn + ".") + "</p>";
    const tittel = gruppetittel(g) + ": hovedtallene side om side";
    return "<h3>" + esc(gruppetittel(g)) + "</h3>" + hvem +
      tabell(tittel, '<th scope="col">Tall</th><th scope="col" class="smltabell__smal smltabell__aar">År</th>' + skolehoder(skoler, true) +
        '<th scope="col" class="h">Landet</th><th scope="col" class="smltabell__smal"><span class="sr">Fordeling</span></th>', kropp) + NS.cellenote(brukt) + (brukt.yrk ? '<p class="cellenote">' + esc(NS.YRKNOTE) + "</p>" : "") +
      (g === "vgs" && (M.fellesForbehold || {}).vgs ? '<p class="cellenote">' + esc(M.fellesForbehold.vgs) + "</p>" : "");
  }
  function tallSeksjon(skoler) {
    const krav = Math.min(2, skoler.length);
    const grupper = GRUPPER.filter((g) => skoler.filter((S) => harGruppe(S, g)).length >= krav && NS.nokler(g).hoved.length);
    let h = '<section data-km="sml-tall" data-km-tittel="Tallene hver for seg"><h2>Tallene hver for seg</h2>';
    if (!grupper.length) {
      h += '<div class="infoboks"><p><strong>Skolene har ingen trinn til felles.</strong> Derfor har vi ingen tall å sette side om side. Tallene til hver skole står på siden til skolen:</p>' +
        '<ul class="punkter">' + skoler.map((S) => '<li><a href="' + NS.lenke.skole(S.orgnr) + '">' + esc(S.navn) + "</a></li>").join("") + "</ul></div>";
      return h + "</section>";
    }
    h += "<p>" + (skoler.length > 1 ? "Her står de viktigste tallene for trinnene som minst to av skolene har. " : "Her står de viktigste tallene for skolen. ") +
      "Året gjelder både skolene og landet, og antallet elever eller svar står under tallet. " +
      "Ordene «Over landet», «Omtrent som landet» og «Under landet» sammenligner hver skole med landstallet for samme år, ikke skolene med hverandre.</p>";
    return h + grupper.map((g) => gruppetabell(g, skoler)).join("") + "</section>";
  }

  function leseSeksjon() {
    return '<section class="sml__les" data-km="sml-lese" data-km-tittel="Slik leser du sammenligningen"><h2>Slik leser du sammenligningen</h2><ul class="punkter">' +
      "<li>Ved hvert tall står året. Der kilden oppgir det, står også hvor mange elever eller svar tallet bygger på. Ikke alle tall er fra samme år.</li>" +
      "<li>Ordene «Over landet», «Omtrent som landet» og «Under landet» sammenligner skolens tall med landstallet for samme år. De vises bare der usikkerheten er kjent og minst 20 elever eller svar står bak tallet, og ikke når under halvparten av elevene svarte på Elevundersøkelsen. Ordet sier om tallet er høyere eller lavere enn landets, ikke om det er bra eller dårlig. For tall der lavt er best, står det «Lavere enn landet» og «Høyere enn landet».</li>" +
      "<li>Tallene for landet er Utdanningsdirektoratets egne tall. Fordelingen blant skolene har vi regnet ut selv. En skole er ikke plassert på streken når færre enn 20 elever eller svar står bak tallet.</li>" +
      "<li>«Skjermet» betyr at Utdanningsdirektoratet ikke viser tallet av hensyn til personvern. Et skjermet tall sier ikke noe om skolen. Vi viser aldri antallet bak det. «Vises ikke» betyr at kilden har et tall som vi har valgt å ikke vise.</li>" +
      "<li>Sammenligningen viser de viktigste tallene. Flere tall, mestringsnivå, fag og SFO står på siden til hver skole.</li>" +
      "<li>Tallene vises hver for seg og legges aldri sammen. Vi kårer ingen vinner og framhever ikke det høyeste tallet.</li></ul>" +
      '<p><a class="pil" href="om-tallene.html">Les mer i Om tallene</a></p></section>';
  }

  /* ================= Tegning og oppstart ================= */
  function tegn(valg) {
    const skoler = ider.map((id) => filer[id]).filter(Boolean);
    document.title = (skoler.length ? "Sammenlign " + og(skoler.map((S) => S.navn)) : "Sammenlign") + " – Norske skoler";
    inn.innerHTML = valgSeksjon(skoler) + (skoler.length ? omSeksjon(skoler) + bidragSeksjon(skoler) + tallSeksjon(skoler) + leseSeksjon() : "");
    kobleVelger();
    NS.tegnet();
    if (!valg) return;
    if (valg.si) si(valg.si);
    let maal = null;
    if (valg.fokus === "sok") maal = NS.$("#sml-sok", rot);
    else if (valg.fokus === "fjern") { const k = NS.$$("[data-fjern]", rot); maal = k.length ? k[Math.min(valg.plass, k.length - 1)] : null; }
    if (valg.fokus) (maal || NS.$("#sml-valgte", rot)).focus();
  }

  NS.side(function (meta) {
    M = meta; rot = document.getElementById("sammenlign");
    const onsket = lesAdresse();
    rot.innerHTML = '<div class="ramme seksjon seksjon--tett sml"><p class="sr" role="status" aria-live="polite" id="sml-status"></p>' +
      '<div id="sml-inn" class="sml__inn"><p class="laster" role="status">Henter skolene …</p></div></div>';
    inn = document.getElementById("sml-inn");
    rot.addEventListener("click", (e) => { const b = e.target.closest && e.target.closest("[data-fjern]"); if (b) fjern(b.dataset.fjern); });
    document.addEventListener("click", (e) => { const boks = NS.$("[data-velger]", rot); if (lukkVelger && boks && !boks.contains(e.target)) lukkVelger(); });
    return Promise.all([NS.hentLand(), hentAlle(onsket)]).then((d) => {
      L = d[0];
      const ukjente = [];
      d[1].forEach((x) => { if (x.S) { ider.push(x.id); filer[x.id] = x.S; giFarge(x.id); } else ukjente.push(x.id.length > 20 ? x.id.slice(0, 20) + "…" : x.id); });
      if (ukjente.length) merknader.push((ukjente.length === 1 ? "Vi fant ingen skole med nummeret " : "Vi fant ingen skoler med numrene ") + og(ukjente.map((x) => "«" + x + "»")) +
        ". Adressen kan være feil, eller så er skolen ikke med på nettstedet. Søk etter skolen under.");
      tegn();
    }).catch((feil) => NS.feil(rot, feil, "skolene"));
  });
})();
