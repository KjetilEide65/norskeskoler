/* Kommunesiden og fylkessiden: kommune.html?id=<kommunenummer> og fylke.html?id=<fylkesnummer>

   Ett skript for begge sidene. data-side på <body> sier hvilken det er.
   Kommunesiden henter meta.json, kommunefilen, fylkesfilen og land.json. Fylkessiden henter meta.json, fylkesfilen og land.json.

   Rekkefølgen på siden: hodet, (fylke: kommunene, og videregående skoler etter utdanningsprogram), skolebidrag, kildens tall for området ved siden av fylket og landet,
   (fylke: hvor mange som fullførte videregående, og fordelingen blant skolene), skolene i én tabell per gruppe, og «Slik leser du tallene».

   Reglene siden følger (docs/beslutninger.md):
   - Tallene for kommunen, fylket og landet er kildens egne. Ingenting regnes ut her, og ingenting rundes.
   - Skoletabellene kan sorteres på én kolonne om gangen. De har ingen kolonne for plass, og skolebidraget kan ikke sorteres.
   - Mestringsnivå vises for fylket og landet, aldri for en kommune. SFO og fag står bare på skolesiden.
   - Skoler etter utdanningsprogram (bare fylkessiden) er en alfabetisk liste med navn, uten antall elever og uten rekkefølge etter tall.
   - Gjennomføring (Statistisk sentralbyrå) vises bare på fylkessiden, med kilde og lisens, og aldri som tall for en skole.
     Har fylket flere områder i kilden (Innlandet, Agder, Vestland), står de hver for seg. De legges aldri sammen.
   - Skoler med færre enn 20 elever eller svar bak tallet, og skoler uten tall, plasseres ikke i rekkefølgen.
   Alt som formaterer tall og tegner komponenter, ligger i kjerne.js. Egen stil ligger i omraade.css. */
(function () {
  "use strict";
  const NS = window.NS, esc = NS.esc, og = NS.og;
  const TYPE = document.body.dataset.side === "fylke" ? "fylke" : "kommune";
  const MINSTE = 20;                    // beslutningene punkt 5: plass i en sortert liste krever minst 20 bak tallet
  const VIS_FORST = 30, KORT_NOK = 40;  // tabeller med flere enn 40 skoler viser de 30 første, resten bak en knapp
  const HOY_FRA = 12;                   // tabeller med flere rader enn dette ruller inne i rammen, med kolonnehodene fast øverst
  const GRUPPER = ["b", "u", "vgs"], TRINN = ["1-4", "5-7", "8-10"];
  const TRINN_I = { b: ["1-4", "5-7"], u: ["8-10"], vgs: [] };  // trinngruppene for skolebidrag i hver skoletabell
  const BESTEMT = { b: "barnetrinnet", u: "ungdomstrinnet", gs: "grunnskolen samlet", vgs: "videregående" };
  /* Hva skolebidraget måler i hver trinngruppe (beslutningene punkt 6). */
  const BIDRAGHVA = {
    "1-4": "Resultatet er nasjonale prøver på 5. trinn, justert for familiebakgrunn.",
    "5-7": "Resultatet er nasjonale prøver på 8. trinn, justert for nasjonale prøver på 5. trinn og familiebakgrunn.",
    "8-10": "Resultatet er skriftlig eksamen i 10. trinn, justert for nasjonale prøver på 8. trinn og familiebakgrunn."
  };
  const PIL = '<svg class="sortpil" width="8" height="13" viewBox="0 0 8 13" aria-hidden="true"><path class="opp" d="M4 0 8 5H0z"/><path class="ned" d="M4 13 0 8h8z"/></svg>';

  let M, O, F, L, rot;        // meta, området (kommune- eller fylkesfilen), fylkesfilen (bare på kommunesiden), landet, beholderen
  const T = {};               // tilstanden for hver skoletabell: { del, kol, ned, alle }
  const kolLager = {};        // kolonnene for hver gruppe
  let kommunenavn = {};       // fylkessiden: kommunenummer -> navn
  let valgtKommune = "";      // fylkessiden: filteret på kommune
  let valgtProgram = "";      // fylkessiden: utdanningsprogrammet leseren har valgt (kode)
  let fordGruppe = "";        // fylkessiden: gruppen fordelingsstrekene vises for

  /* ---------- Små hjelpere ---------- */
  const erSted = (type, sted) => !!sted && NS.stedsnavn(type, sted) !== sted.navn; // usann for Svalbard, som verken er kommune eller fylke
  const navn = () => NS.stedsnavn(TYPE, O);                                         // «Oslo kommune», «Rogaland fylke», «Svalbard»
  const iSted = (type, sted) => (erSted(type, sted) ? "i " : "på ") + NS.stedsnavn(type, sted); // «i Oslo kommune», «på Svalbard»
  const iNavn = () => iSted(TYPE, O);
  const hva = () => (erSted(TYPE, O) ? (TYPE === "fylke" ? "fylket" : "kommunen") : O.navn);    // «kommunen», «fylket», «Svalbard»
  const fylket = () => (TYPE === "kommune" && O.fylke && erSted("fylke", O.fylke) ? O.fylke : null);
  const serie = (fil, nokkel) => (fil && fil.tall && fil.tall[nokkel] && fil.tall[nokkel].s) || null;
  const harTall = (fil) => !!fil && Object.keys(fil.tall || {}).length > 0;
  const iGruppe = (g) => (O.skoler || []).filter((s) => (s.grupper || []).indexOf(g) >= 0);
  const entall = (n, en, fler) => NS.tall(n, 0) + " " + (n === 1 ? en : fler);
  const gruppeord = (g, n) => (n === 1 ? NS.gruppeflertall(g).replace("skoler", "skole") : NS.gruppeflertall(g)); // «skole med barnetrinn»
  const ubrutt = (t) => '<span class="ubrutt">' + esc(t) + "</span>";
  const liten = (t) => (t ? t.charAt(0).toLowerCase() + t.slice(1) : "");
  const km = (del) => TYPE + "-" + del;
  /* Smale skjermer: lange deler er lukket til leseren åpner dem. Avgjøres når siden tegnes, som på skolesiden. */
  const smal = () => !!window.matchMedia && window.matchMedia("(max-width: 620px)").matches;
  const lukket = (tekst, html) => '<details class="flere"><summary>' + esc(tekst) + "</summary>" + html + "</details>";
  /* Listene for området: lister.html?gruppe=<b|u|vgs>&kommune=<nr> eller &fylke=<nr>, slik side-lister.js leser adressen. */
  const listelenke = (g) => "lister.html?gruppe=" + encodeURIComponent(g) + "&" + (valgtKommune ? "kommune=" + encodeURIComponent(valgtKommune) : TYPE + "=" + encodeURIComponent(O.nr));

  /* ================= a. Hodet ================= */
  function hode() {
    const alle = O.skoler || [], fy = fylket(), smuler = [["index.html", "Forside"]];
    if (fy) smuler.push([NS.lenke.fylke(fy.nr), fy.navn === O.navn ? NS.stedsnavn("fylke", fy) : fy.navn]);

    const fakta = [entall(alle.length, "skole", "skoler") + " på nettstedet"];
    if (TYPE === "fylke" && erSted("fylke", O) && (O.kommuner || []).length) fakta.push(entall(O.kommuner.length, "kommune", "kommuner"));
    [["b", "med barnetrinn"], ["u", "med ungdomstrinn"], ["vgs", "videregående"]].forEach((x) => { const n = iGruppe(x[0]).length; if (n) fakta.push(NS.tall(n, 0) + " " + x[1]); });
    /* Kildens eget elevtall for området, når det finnes. */
    [["elever|alle", "i grunnskolen"], ["velever|alle", "i videregående"]].forEach((x) => {
      const rad = NS.siste(O.tall && O.tall[x[0]], x[0]);
      if (rad && NS.erTall(rad[1])) fakta.push(entall(rad[1], "elev", "elever") + " " + x[1] + " (" + rad[0] + ")");
    });

    const andre = (O.andreNavn || []).map((a) => (typeof a === "string" ? a : a && a.navn ? a.navn + (a.sprak ? " (" + a.sprak + ")" : "") : "")).filter(Boolean);
    const sted = fy ? '<p class="skolehode__sted">Kommune i <a href="' + NS.lenke.fylke(fy.nr) + '">' + esc(NS.stedsnavn("fylke", fy)) + "</a></p>" : "";
    const her = erSted(TYPE, O) ? (TYPE === "fylke" ? "i fylket" : "i kommunen") : "på " + O.navn;
    const ingress = enkel()
      ? ""
      : "Utdanningsdirektoratets tall for " + hva() + (TYPE === "fylke" ? ", kommunene i fylket" : "") + ", og skolene " + her + " side om side.";

    return '<header class="skolehode omraadehode" data-km="' + km("hode") + '" data-km-tittel="Toppen av ' + (TYPE === "fylke" ? "fylkessiden" : "kommunesiden") + '"><div class="ramme">' +
      '<nav aria-label="Du er her"><ol class="brodsmuler">' + smuler.map((l) => '<li><a href="' + l[0] + '">' + esc(l[1]) + "</a></li>").join("") + '<li aria-current="page">' + esc(navn()) + "</li></ol></nav>" +
      "<h1>" + esc(navn()) + "</h1>" + sted +
      (andre.length ? '<p class="omraadehode__andre">' + (andre.length === 1 ? "Annet navn: " : "Andre navn: ") + esc(og(andre)) + "</p>" : "") +
      (ingress ? '<p class="ingress">' + esc(ingress) + "</p>" : "") +
      '<ul class="skolehode__fakta">' + fakta.map((t) => '<li class="lapp">' + esc(t) + "</li>").join("") + "</ul>" +
      (enkel() ? enkelBoks() : "") +
      (alle.length ? '<p class="skolehode__valg"><a class="knapp knapp--sekundar" href="#skoler">Gå til skolene</a>' + programknapp() + "</p>" : "") +
      "</div></header>";
  }
  /* Veien til skolene etter utdanningsprogram. På kommunesiden går den til fylket, der listen står. */
  function programknapp() {
    const fil = TYPE === "fylke" ? O : F;
    if (!fil || !fil.utdanningsprogram || !fil.utdanningsprogram.skoler.length) return "";
    return ' <a class="knapp knapp--sekundar" href="' + (TYPE === "fylke" ? "#program" : NS.lenke.fylke(fil.nr) + "#program") + '">Finn utdanningsprogram' + (TYPE === "fylke" ? "" : " " + esc((erSted("fylke", fil) ? "i " : "på ") + fil.navn)) + "</a>";
  }
  /* Et «fylke» uten egne tall i filen (Svalbard). Siden viser da bare skolene, og peker til siden som har tallene. */
  function enkel() { return TYPE === "fylke" && !harTall(O) && !(O.bidrag || []).length; }
  function enkelBoks() {
    const k = (O.kommuner || []).length === 1 ? O.kommuner[0] : null;
    return '<p class="infoboks">Her står bare skolene ' + esc(iNavn()) + "." +
      (k ? " Utdanningsdirektoratets tall for " + esc(NS.stedsnavn("kommune", k)) + ' står på <a href="' + NS.lenke.kommune(k.nr) + '">en egen side</a>.' : " Vi har ingen egne tall for " + esc(hva()) + ".") + "</p>";
  }

  function undermeny(lenker) {
    return '<div class="undermeny-feste"><nav class="ramme undermeny" aria-label="Innhold på siden">' + lenker.map((x) => '<a href="' + x[0] + '">' + esc(x[1]) + "</a>").join("") + "</nav></div>";
  }

  /* ================= b. Kommunene i fylket ================= */
  function kommunerSeksjon() {
    const k = O.kommuner || [];
    /* Et «fylke» uten egne tall og med ett sted (Svalbard) peker allerede til siden for stedet i hodet. */
    if (TYPE !== "fylke" || !k.length || (enkel() && k.length === 1)) return "";
    return '<section id="kommuner" data-km="' + km("kommuner") + '" data-km-tittel="Kommunene"><h2>' + (k.length === 1 ? "Kommunen " : "Kommunene ") + esc(iNavn()) + "</h2>" +
      "<p>Kommunesiden viser Utdanningsdirektoratets tall for kommunen, og skolene der.</p>" +
      '<ul class="lenkeliste omr-kommuner">' + k.map((x) => '<li><a href="' + NS.lenke.kommune(x.nr) + '">' + esc(x.navn) +
        (NS.erTall(x.skoler) ? "<span>" + esc(entall(x.skoler, "skole", "skoler")) + "</span>" : "") + "</a></li>").join("") + "</ul></section>";
  }

  /* ================= b2. Videregående skoler etter utdanningsprogram (bare fylkessiden) ================= */
  const programmer = () => (((M.tilbud || {}).programomraader || {}).utdanningsprogram || []).map((x) => ({ kode: x[0], navn: x[1], slag: x[2] }));
  const harProgram = (kode) => ((O.utdanningsprogram || {}).skoler || []).filter((x) => x[1].some((o) => o[0] === kode));
  function programSeksjon() {
    const u = TYPE === "fylke" ? O.utdanningsprogram : null;
    if (!u || !u.skoler.length) return "";
    const alle = programmer(), med = alle.filter((p) => harProgram(p.kode).length);
    const skoler = {}; (O.skoler || []).forEach((s) => (skoler[s.orgnr] = s));
    const slag = [["yrkesfag", "Yrkesfag"], ["studieforberedende", "Studieforberedende"]].map((x) => [x[1], med.filter((p) => p.slag === x[0])]).filter((x) => x[1].length);
    return '<section id="program"' + (valgtProgram ? "" : ' class="uten-valg"') + ' data-km="' + km("program") + '" data-km-tittel="Skoler etter utdanningsprogram"><h2>Finn skole etter utdanningsprogram</h2>' +
      "<p>Velg et utdanningsprogram, og se hvilke videregående skoler " + esc(iNavn()) + " som hadde elever på det i skoleåret " + ubrutt(u.periode) + ". <strong>Listen viser ikke hva skolene tilbyr neste skoleår.</strong> Spør skolen om det.</p>" +
      '<div class="omr-verktoy omr-filter"><div class="felt felt--kompakt"><label for="omr-program">Utdanningsprogram</label><select id="omr-program" data-program>' +
      '<option value="">Velg utdanningsprogram</option>' + slag.map((g) => '<optgroup label="' + g[0] + '">' + g[1].map((p) =>
        '<option value="' + esc(p.kode) + '"' + (p.kode === valgtProgram ? " selected" : "") + ">" + esc(p.navn) + " (" + esc(entall(harProgram(p.kode).length, "skole", "skoler")) + ")</option>").join("") + "</optgroup>").join("") +
      '</select></div></div><p class="sr" role="status" data-programstatus></p><div data-programinn>' + programInn() + "</div>" +
      '<p class="omr-note">' + esc((M.tilbud.programomraader.forbehold || []).filter((t) => /ikke med i oversikten/.test(t)).join(" ")) +
      (med.length < alle.length ? " For programmer som ikke står i valget, viser kilden ingen elever ved skolene her." : "") + "</p>" +
      (u.uten.length ? '<p class="omr-note">Kilden har ingen opplysninger om utdanningsprogram for ' + og(u.uten.map((o) => '<a href="' + NS.lenke.skole(o) + '">' + esc((skoler[o] || {}).navn || o) + "</a>")) + ".</p>" : "") +
      '<p class="mikro">Kilde: ' + esc(M.tilbud.programomraader.kilde) + "</p></section>";
  }
  /* Skolene som hadde elever på det valgte programmet, i alfabetisk rekkefølge, med programområdene for hvert trinn. */
  function programInn() {
    const p = programmer().filter((x) => x.kode === valgtProgram)[0]; if (!p) return "";
    const skoler = {}; (O.skoler || []).forEach((s) => (skoler[s.orgnr] = s));
    const rader = harProgram(p.kode);
    return "<h3>" + esc(p.navn) + "</h3><p>" + esc(entall(rader.length, "skole", "skoler")) + (rader.length > 1 ? ", i alfabetisk rekkefølge" : "") + ".</p>" +
      '<ul class="programskoler">' + rader.map((x) => {
        const s = skoler[x[0]], trinn = {}, rekke = [];
        x[1].filter((o) => o[0] === p.kode).forEach((o) => { if (!trinn[o[1]]) { trinn[o[1]] = []; rekke.push(o[1]); } trinn[o[1]].push(o[2]); });
        /* Heter området det samme på alle trinnene, står det på én linje: «Vg1, Vg2 og Vg3: Idrettsfag». */
        const linjer = rekke.map((t) => [NS.variantnavn(t), trinn[t].join("; ")]);
        const vis = linjer.length > 1 && linjer.every((l) => l[1] === linjer[0][1]) ? [[og(linjer.map((l) => l[0])), linjer[0][1]]] : linjer;
        return '<li><a href="' + NS.lenke.skole(s.orgnr) + '">' + esc(s.navn) + "</a><small>" + esc((kommunenavn[s.kommune] || "") + ", " + (s.eierform === "P" ? "privat skole" : "offentlig skole")) + "</small>" + NS.egenlinje(s.orgnr) +
          "<ul>" + vis.map((l) => "<li><b>" + esc(l[0]) + ":</b> " + esc(l[1]) + "</li>").join("") + "</ul></li>";
      }).join("") + "</ul>";
  }

  /* ================= c. Skolebidrag ================= */
  const bidragpost = (fil, trinn, utvalg) => ((fil && fil.bidrag) || []).filter((b) => b.trinn === trinn && b.utvalg === utvalg)[0] || null;
  const bidragperiode = (trinn, post) => (post && post.periode) || (M.bidrag && M.bidrag.siste && M.bidrag.siste[trinn]) || "";
  const harUtfall = (post) => !!post && !!(NS.BIDRAG[post.status] || {}).mot && NS.erTall(post.v);

  /* Merket, setningen, grunnlaget og figuren for ett utvalg (offentlige eller private skoler) i én trinngruppe. */
  function bidragdel(post, trinn, utvalg, medOverskrift) {
    const hvem = (utvalg === "priv" ? "de private skolene " : "de offentlige skolene ") + iNavn();
    const periode = bidragperiode(trinn, post);
    let h = medOverskrift ? "<h4>" + (utvalg === "priv" ? "Private skoler" : "Offentlige skoler") + "</h4>" : "";
    if (harUtfall(post)) {
      h += '<p class="bidragkort__utfall">' + NS.bidragmerke(post.status, true) + "</p>" +
        '<p class="bidragkort__udir">Skolebidraget for ' + esc(hvem) + " er " + esc(NS.BIDRAG[post.status].mot) + ".</p>" +
        NS.bidraggrunnlag(post) + NS.bidragfigur(post);
    } else {
      h += '<p class="bidragkort__utfall"><span class="lapp bidragmerke bidragmerke--ikke_beregnet bidragmerke--stor">' + esc(NS.celletekst(null)) + "</span></p>" +
        '<p class="bidragkort__udir">Skolebidraget for ' + esc(hvem) + " er ikke publisert" + (periode ? " for " + esc(periode) : "") + ".</p>";
    }
    return '<div class="bidragdel" data-utvalg="' + utvalg + '">' + h + "</div>";
  }
  function fordelingsrader(trinn) {
    const f = (fil) => (fil && fil.bidragFordeling && fil.bidragFordeling[trinn]) || null, rader = [];
    const o = f(O), fy = TYPE === "kommune" ? f(F) : null;
    if (o && fy && F && F.navn === O.navn && o.join() === fy.join()) rader.push({ navn: O.navn, f: o });
    else {
      if (o) rader.push({ navn: navn(), f: o });
      if (fy) rader.push({ navn: NS.stedsnavn("fylke", F), f: fy });
    }
    if (f(L)) rader.push({ navn: "Hele landet", f: f(L) });
    return rader;
  }
  function bidragkort(trinn) {
    const utvalg = TYPE === "fylke" ? ["off", "priv"] : ["off"];
    const poster = utvalg.map((u) => bidragpost(O, trinn, u));
    const tn = NS.variantnavn(trinn), f = (O.bidragFordeling || {})[trinn] || null;
    const harSkoler = !!f && f.some((n) => n > 0);
    if (!poster.some(Boolean) && !harSkoler) return "";
    const rader = fordelingsrader(trinn), periode = bidragperiode(trinn, poster.filter(Boolean)[0]);
    const historikk = poster.map((p, i) => ((p && p.historikk) || []).length
      ? (utvalg.length > 1 ? "<h4>" + (utvalg[i] === "priv" ? "Private skoler" : "Offentlige skoler") + "</h4>" : "") +
        NS.bidraghistorikk(p.historikk, "Skolebidrag for " + tn + " i tidligere perioder, " + (utvalg[i] === "priv" ? "private" : "offentlige") + " skoler " + iNavn())
      : "").join("");
    return '<article class="bidragkort" data-trinn="' + esc(trinn) + '"><h3>' + esc(tn) + "</h3>" +
      '<p class="bidragkort__hva">' + esc(BIDRAGHVA[trinn] || "") + "</p>" +
      poster.map((p, i) => bidragdel(p, trinn, utvalg[i], utvalg.length > 1)).join("") +
      (rader.length ? "<h4>Slik fordeler skolene seg</h4><p class=\"dempet liten\">Skoler med " + esc(tn) + (periode ? ", perioden " + esc(periode) : "") +
        ". Skoler uten skolebidrag er talt med som «uten tall». Det gjelder også alle private skoler.</p>" + NS.bidragfordeling(rader) : "") +
      (historikk ? '<details class="mer"><summary>Vis skolebidrag fra tidligere perioder<span class="sr">, ' + esc(tn) + "</span></summary>" + historikk + "</details>" : "") +
      "</article>";
  }
  function bidragSeksjon() {
    const kort = TRINN.map(bidragkort).filter(Boolean);
    if (!kort.length) return "";
    const noeTall = (O.bidrag || []).some((p) => harUtfall(p) || (p.historikk || []).length);
    const innledning = TYPE === "fylke"
      ? "Utdanningsdirektoratets skolebidrag for " + hva() + " vises for offentlige og private skoler hver for seg, og for 1.–4., 5.–7. og 8.–10. trinn hver for seg. Grunnlaget for tallet står rett under."
      : "Utdanningsdirektoratets skolebidrag for " + hva() + " gjelder de offentlige skolene samlet. Private skoler er ikke med i tallet. Det vises for 1.–4., 5.–7. og 8.–10. trinn hver for seg, med grunnlaget rett under.";
    return '<section id="bidrag" data-km="' + km("bidrag") + '" data-km-tittel="Skolebidrag"><h2>Skolebidrag</h2>' +
      "<p>Skolebidraget viser om elevene har fått bedre eller dårligere resultater enn ventet ut fra forutsetningene sine. " + esc(innledning) + "</p>" +
      '<div class="bidragrekke">' + kort.join("") + "</div>" +
      (noeTall ? '<div class="infoboks omr-forbehold">' + NS.bidragforbehold(true) + "</div>" : "") +
      "</section>";
  }

  /* ================= d. Kildens tall for området, ved siden av fylket og landet ================= */
  function omraadekolonner() {
    const ut = [{ navn: navn(), fil: O }];
    if (TYPE === "kommune" && harTall(F)) ut.push({ navn: NS.stedsnavn("fylke", F), fil: F });
    ut.push({ navn: "Landet", fil: L });
    return ut;
  }
  /* Tallene som hører under et annet tall og står i raden som åpnes: enkeltspørsmålene i Elevundersøkelsen, og studieforberedende og
     yrkesfag hver for seg. Samme inndeling som på skolesiden. */
  const UNDER = { "eu.laerer_bryr_seg": "eu.stotte_laerer", "eu.laerer_hjelp": "eu.stotte_laerer", "eu.elevforslag": "eu.elevdemokrati" };
  const erDelt = (ind) => /^(studieforberedende|yrkesfag)$/.test((M.ind[ind] || {}).rolle || "");
  function undertall(nokkel) {
    const d = NS.del(nokkel);
    return Object.keys(M.ind).filter((i) => UNDER[i] === d[0] || (erDelt(i) && M.ind[i].til === d[0])).map((i) => NS.nokkel(i, d[1])).filter((n) => serie(O, n));
  }
  function undertabell(nokkel) {
    const liste = undertall(nokkel);
    if (!liste.length) return "";
    const kol = omraadekolonner(), brukt = {}, sporsmal = /^eu\./.test(nokkel);
    const tittel = sporsmal ? "Spørsmål som inngår i tallet" : "Studieforberedende og yrkesfag hver for seg";
    const rader = liste.map((n) => {
      const d = M.ind[NS.del(n)[0]], per = NS.sistePeriode(n);
      return '<tr data-nokkel="' + esc(n) + '"><th scope="row">' + esc(sporsmal ? d.kort : NS.storForbokstav(d.rolle)) + "<small>" + ubrutt(per || "") + "</small></th>" + kol.map((k) => {
        const r = NS.rad(serie(k.fil, n), per), kode = NS.cellekode(r ? r[1] : null);
        if (kode !== "tall") brukt[kode] = 1;
        return '<td class="h" data-kol="' + esc(k.navn) + '">' + NS.celle(r, n, { kort: true }) + "</td>";
      }).join("") + "</tr>";
    }).join("");
    return '<div class="under omr-under"><p class="under__tittel">' + esc(tittel) + "</p>" +
      NS.tabellramme(NS.stabeltabell('<table class="tabell tabell--tett"><caption class="sr">' + esc(tittel + ": " + NS.tallnavn(nokkel)) + '</caption><thead><tr><th scope="col">Gjelder</th>' +
        kol.map((k) => '<th scope="col" class="h">' + esc(k.navn) + "</th>").join("") + "</tr></thead><tbody>" + rader + "</tbody></table>"), tittel) +
      (sporsmal && liste.length > 1 ? '<p class="cellenote">Spørsmålene har ulike svaralternativer. Tallene kan derfor ikke sammenlignes med hverandre.</p>' : "") + NS.cellenote(brukt) + "</div>";
  }
  /* Mestringsnivå for fylket og landet. Kommunefilene har ikke feltet, og kommunen vises aldri. */
  function fylkemestring(nokkel) {
    const s = TYPE === "fylke" && ((O.mestring || {})[nokkel] || {}).s, per = ((M.mestring || {}).siste || {})[nokkel];
    if (!s || !per) return "";
    const land = ((L.mestring || {})[nokkel] || {}).s;
    const na = NS.mestring({ nokkel: nokkel, periode: per, rader: [{ navn: "Fylket", rad: NS.rad(s, per) }, { navn: "Landet", rad: NS.rad(land, per) }] });
    /* Er fordelingen for fylket lukket i siste periode, står ikke landets alene. */
    return (Array.isArray((NS.rad(s, per) || [])[1]) ? '<div class="mer__bred">' + na + "</div>" : "") + NS.mestringhistorikk(nokkel, s, navn());
  }
  /* Tidsserien og forklaringen for ett tall. Tegnes først når leseren åpner raden. */
  function utvikling(nokkel) {
    return undertabell(nokkel) + fylkemestring(nokkel) + NS.tidsserie({ nokkel: nokkel, serier: [{ navn: navn(), s: serie(O, nokkel) || [] }, { navn: "Landet", s: serie(L, nokkel) || [], ref: true }] }) +
      NS.forklaringsboks(nokkel);
  }
  function talltabell(liste, tittel) {
    const kol = omraadekolonner(), brukt = {}, antallKol = 3 + kol.length;
    const rad = (n) => {
      const per = NS.sistePeriode(n), def = NS.ind(n) || {}, variant = NS.del(n)[1], rid = NS.id("rad"), lat = NS.lat(() => utvikling(n));
      const celler = kol.map((k) => {
        const r = NS.rad(serie(k.fil, n), per), kode = NS.cellekode(r ? r[1] : null);
        if (kode !== "tall") brukt[kode] = 1;
        return '<td class="h" data-kol="' + esc(k.navn) + '">' + NS.celle(r, n, { kort: true }) + "</td>";
      }).join("");
      return '<tr data-nokkel="' + esc(n) + '"><th scope="row">' + esc(def.kort || n) + (variant && variant !== "alle" ? "<small>" + esc(NS.variantnavn(variant)) + "</small>" : "") +
        NS.merketekster(n).map((t) => '<small class="radmerke">' + esc(t) + "</small>").join("") + (def.lavBedre === true ? '<small class="radmerke">Lavt tall er bra.</small>' : "") + '</th><td class="ubrutt stabel-aar" data-kol="År">' + esc(per || "") + "</td>" + celler +
        '<td><button type="button" class="detaljknapp" data-lat="' + lat + '" aria-controls="' + rid + '" aria-expanded="false">Utvikling<span class="sr"> for ' + esc(NS.tallnavn(n)) + "</span></button></td></tr>" +
        '<tr class="detaljrad" id="' + rid + '" hidden><td colspan="' + antallKol + '"><div class="lat__inn mer__inn"></div></td></tr>';
    };
    const deler = (M.deler || []).map((d) => ({ d: d, n: liste.filter((n) => (NS.ind(n) || {}).del === d.id) })).filter((x) => x.n.length);
    const kropp = deler.map((x) => "<tbody>" +
      (deler.length > 1 ? '<tr class="gruppeskille"><th colspan="' + antallKol + '" scope="rowgroup">' + esc(x.d.navn) + "</th></tr>" : "") +
      x.n.map(rad).join("") + "</tbody>").join("");
    return NS.tabellramme(NS.stabeltabell('<table class="tabell tabell--tett"><caption class="sr">' + esc(tittel) + '</caption><thead><tr><th scope="col">Tall</th><th scope="col">År</th>' +
      kol.map((k) => '<th scope="col" class="h">' + esc(k.navn) + "</th>").join("") + '<th scope="col"><span class="sr">Mer</span></th></tr></thead>' + kropp + "</table>"), tittel) + NS.cellenote(brukt);
  }
  /* Forbeholdene som gjelder hele tabellen for videregående. Det andre står bare når fylket mangler tidlige år. */
  function vgsnoter(liste) {
    const f = M.fellesForbehold || {}, forste = (s) => ((s || []).filter((r) => NS.erTall(r[1]))[0] || [])[0] || "";
    const mangler = TYPE === "fylke" && liste.some((n) => { const a = forste(serie(O, n)), b = forste(serie(L, n)); return a && b && a > b; });
    return [f.vgs, mangler ? f.fylker : ""].filter(Boolean).map((t) => '<p class="omr-note">' + esc(t) + "</p>").join("");
  }
  /* Hva som ligger bak «Utvikling» i tillegg til tidligere år. */
  function utviklingnote() {
    if (TYPE !== "fylke") return "";
    const ut = [];
    if (Object.keys(O.mestring || {}).length) ut.push("Ved de nasjonale prøvene står også hvor stor del av elevene som er på hvert mestringsnivå.");
    if (Object.keys(O.tall).some((n) => erDelt(NS.del(n)[0]))) ut.push("Ved sluttet, fravær og overgang i videregående står studieforberedende og yrkesfag hver for seg.");
    return ut.length ? " " + ut.join(" ") : "";
  }
  function tallSeksjon() {
    if (!harTall(O)) return "";
    const fy = fylket();
    const blokker = [["b", NS.gruppenavn("b")], ["u", NS.gruppenavn("u")], ["gs", "Grunnskolen samlet"], ["vgs", NS.gruppenavn("vgs")]].map((b) => {
      const g = b[0], n = NS.nokler(g), iFil = (x) => !!serie(O, x);
      const harSkoler = g === "gs" ? iGruppe("b").length + iGruppe("u").length > 0 : iGruppe(g).length > 0;
      /* Kommunefilene har ingen tall for videregående. Da vises ingen tom tabell, bare en linje om hvor tallene står. */
      if (!n.hoved.concat(n.flere).some(iFil) && !(harSkoler && g !== "vgs")) return "";
      const hoved = n.hoved.filter((x) => iFil(x) || serie(L, x)), flere = n.flere.filter((x) => (iFil(x) || serie(L, x)) && !UNDER[NS.del(x)[0]]);
      if (!hoved.length && !flere.length) return "";
      const tittel = "Tall for " + BESTEMT[g] + " " + iNavn();
      const lat = flere.length ? NS.lat(() => talltabell(flere, "Flere tall for " + BESTEMT[g] + " " + iNavn())) : "";
      return '<div class="del" id="tall-' + g + '"><h3>' + esc(b[1]) + "</h3>" +
        (hoved.length ? (smal() ? lukket("Vis tallene for " + BESTEMT[g] + " (" + hoved.length + ")", talltabell(hoved, tittel)) : talltabell(hoved, tittel)) : "") + (g === "vgs" ? vgsnoter(hoved) : "") +
        (flere.length ? '<details class="flere" data-lat="' + lat + '"><summary>Vis flere tall for ' + esc(BESTEMT[g]) + " (" + flere.length + ')</summary><div class="lat__inn"></div></details>' : "") + "</div>";
    }).filter(Boolean).join("");
    if (!blokker) return "";
    const vgsMangler = iGruppe("vgs").length > 0 && !NS.nokler("vgs").hoved.some((x) => serie(O, x));
    const med = TYPE === "kommune" && harTall(F) ? ", fylket og landet" : " og landet";
    return '<section id="tall" class="omr-tall" data-km="' + km("tall") + '" data-km-tittel="Tallene for ' + esc(hva()) + '"><h2>Tallene for ' + esc(navn()) + "</h2>" +
      "<p>Dette er Utdanningsdirektoratets egne tall for " + esc(hva()) + esc(med) + ". De er ikke regnet ut fra skolene lenger ned på siden, og de gjelder offentlige og private skoler samlet. " +
      "Tabellen viser siste publiserte år for hvert tall. Antallet elever eller svar står under tallet. Trykk på «Utvikling» for å se tidligere år, forklaring og kilde." + esc(utviklingnote()) + "</p>" + blokker +
      (vgsMangler ? '<p class="omr-note">Vi har ikke egne tall for videregående for ' + esc(hva()) + "." +
        (fy ? ' Tallene for fylket står på <a href="' + NS.lenke.fylke(fy.nr) + '#tall-vgs">siden for ' + esc(NS.stedsnavn("fylke", fy)) + "</a>." : "") + "</p>" : "") +
      "</section>";
  }

  /* ================= Fylket: hvor mange som fullførte videregående (Statistisk sentralbyrå) =================
     Året elevene begynte skrives alltid med periodenavn («Begynte høsten 2019»). Variantnavnene, kilden, lenken og lisensen
     kommer fra meta.gjennomforing, og «tekster» i fylkesfilen står alltid sammen med tallene. */
  const VARIANTER = ["alle", "vg1.SFB", "vg1.YRK"];
  function gcelle(G, ind, omr, variant, per) {
    const r = NS.rad((((omr.tall || {})[ind + "|" + variant]) || {}).s, per);
    if (!r || !NS.erTall(r[1])) return '<span class="celle"><span aria-hidden="true">–</span><span class="sr">Ikke eget tall</span></span>';
    return '<span class="celle celle--tall"><span class="celle__v tall">' + esc(NS.tall(r[1], G.ind[ind].des)) + "\u00a0%</span> " +
      (NS.erTall(r[2]) ? '<span class="celle__n">' + esc(NS.tall(r[2], 0)) + "\u00a0elever</span>" : "") + "</span>";
  }
  const harPeriode = (omr, per) => Object.keys(omr.tall || {}).some((n) => { const r = NS.rad(omr.tall[n].s, per); return !!r && NS.erTall(r[1]); });
  function gtabell(tittel, forste, kol, kropp) {
    return NS.tabellramme(NS.stabeltabell('<table class="tabell tabell--tett omr-gjennomforing"><caption class="sr">' + esc(tittel) + '</caption><thead><tr><th scope="col">' + esc(forste) + "</th>" +
      kol.map((o) => '<th scope="col" class="h">' + esc(o.navn) + "</th>").join("") + "</tr></thead>" + kropp + "</table>"), tittel);
  }
  const alleNavn = (kol) => kol.map((o) => o.navn);
  /* Tidligere årskull for ett av tallene: én blokk for alle elever, én for studieforberedende og én for yrkesfag. */
  function gtidligere(G, ind, kol) {
    const per = G.perioder.slice().reverse(), strek = kol.some((o) => per.some((p) => !harPeriode(o, p)));
    const kropp = VARIANTER.map((v) => '<tbody><tr class="gruppeskille"><th colspan="' + (kol.length + 1) + '" scope="rowgroup">' + esc(G.variantnavn[v]) + "</th></tr>" +
      per.map((p) => '<tr><th scope="row">' + esc(G.periodenavn[p]) + "</th>" + kol.map((o) => '<td class="h' + (harPeriode(o, p) ? "" : " omr-ingen") + '" data-kol="' + esc(o.navn) + '">' + gcelle(G, ind, o, v, p) + "</td>").join("") + "</tr>").join("") + "</tbody>").join("");
    /* Forbeholdet om at Trøndelag ble ett fylke, hører bare hjemme på siden for Trøndelag. */
    const aar = G.ind[ind].aarForbehold || {}, gjelder = (p) => !/^Trøndelag /.test([].concat(aar[p]).join(" ")) || alleNavn(kol).indexOf("Trøndelag") >= 0;
    return gtabell(G.ind[ind].kort + ", etter året elevene begynte", "Årskull", kol, kropp) +
      (strek ? '<p class="cellenote omr-streknote">Strek (–) betyr at området ikke har eget tall for årskullet.</p>' : "") +
      '<ul class="punkter liten">' + Object.keys(aar).filter(gjelder).sort().map((p) => "<li><strong>" + esc(G.periodenavn[p] || p) + ":</strong> " + esc([].concat(aar[p]).join(" ")) + "</li>").join("") + "</ul>";
  }
  function gjennomforingSeksjon() {
    const G = M.gjennomforing, g = TYPE === "fylke" ? O.gjennomforing : null, lg = L.gjennomforing;
    if (!G || !g || !(g.omraader || []).length) return "";
    const inder = Object.keys(G.ind), hoved = G.ind[inder[0]], landet = ((lg && lg.omraader) || []).map((o) => ({ navn: "Landet", tall: o.tall }));
    const na = g.omraader.filter((o) => harPeriode(o, G.siste)).concat(landet), alle = g.omraader.concat(landet);
    if (na.length === landet.length) return "";
    const kropp = VARIANTER.map((v) => '<tbody><tr class="gruppeskille"><th colspan="' + (na.length + 1) + '" scope="rowgroup">' + esc(G.variantnavn[v]) + "</th></tr>" +
      inder.map((i) => '<tr><th scope="row">' + esc(G.ind[i].kort) + "</th>" + na.map((o) => '<td class="h" data-kol="' + esc(o.navn) + '">' + gcelle(G, i, o, v, G.siste) + "</td>").join("") + "</tr>").join("") + "</tbody>").join("");
    /* Forbeholdene for hvert av de tre tallene er nesten like. Hver tekst står én gang. */
    const forbehold = [];
    inder.forEach((i) => (G.ind[i].forbehold || []).forEach((t) => { if (forbehold.indexOf(t) < 0) forbehold.push(t); }));
    const perSkole = forbehold.filter((t) => /den enkelte skolen/.test(t));
    const tidligere = inder.slice(0, 2).map((i) => '<details class="mer" data-lat="' + NS.lat(() => gtidligere(G, i, alle)) + '"><summary>Vis tidligere årskull: ' + esc(liten(G.ind[i].kort)) + '</summary><div class="lat__inn"></div></details>').join("");
    return '<section id="gjennomforing" class="omr-tall" data-km="' + km("gjennomforing") + '" data-km-tittel="' + esc(G.navn) + '"><h2>' + esc(G.navn) + "</h2>" +
      "<p>" + esc(hoved.forklaring) + "</p>" +
      '<div class="infoboks omr-forbehold">' + (g.tekster || []).concat(perSkole).map((t) => "<p>" + esc(t) + "</p>").join("") + "</div>" +
      '<h3 class="omr-kull">' + esc(G.periodenavn[G.siste]) + "</h3>" +
      gtabell(G.navn + ". " + G.periodenavn[G.siste], "Tall", na, kropp) +
      '<p class="omr-kilde">' + esc(G.kilde) + ' <a href="' + esc(G.lenke) + '" rel="noopener">Se tabellen hos Statistisk sentralbyrå</a>. <a href="' + esc(G.lisens.lenke) + '" rel="noopener">Les om lisensen ' + esc(G.lisens.navn) + "</a>.</p>" +
      tidligere +
      '<details class="mer"><summary>Vis forklaring og forbehold</summary><ul class="punkter liten">' +
      inder.slice(1).map((i) => "<li><strong>" + esc(G.ind[i].kort) + ":</strong> " + esc(G.ind[i].forklaring) + "</li>").join("") +
      "<li><strong>Antallet ved tallet:</strong> " + esc(hoved.nBetyr) + "</li>" +
      forbehold.filter((t) => perSkole.indexOf(t) < 0).concat(G.forbehold || []).map((t) => "<li>" + esc(t) + "</li>").join("") + "</ul></details></section>";
  }

  /* ================= e. Fylket: fordelingen blant skolene ================= */
  function fordnokler(g) {
    const ford = O.ford || {}, land = L.ford || {};
    const liste = NS.nokler(g).hoved.concat(g === "vgs" ? [] : NS.nokler("gs").hoved);
    const finnes = (fil, n) => !!(fil[NS.gruppe(n)] || {})[n];
    return liste.some((n) => finnes(ford, n)) ? liste.filter((n) => finnes(ford, n) || finnes(land, n)) : [];
  }
  function fordelingInn(g) {
    return '<div class="strekrutenett">' + fordnokler(g).map((n) => {
      const gg = NS.gruppe(n), f = ((O.ford || {})[gg] || {})[n] || null, l = ((L.ford || {})[gg] || {})[n] || null;
      const dom = NS.domene([].concat(f ? [f[0], f[2]] : [], l ? [l[0], l[2]] : []));
      const om = [NS.sistePeriode(n), NS.enhet(n)].filter(Boolean);
      return '<div class="strekkort" data-nokkel="' + esc(n) + '"><div><h3>' + NS.tallnavn(n, true) + "</h3>" +
        (om.length ? '<p class="strekkort__om">' + om.map(ubrutt).join(" · ") + "</p>" : "") + "</div>" +
        NS.fordelingsstrek({ nokkel: n, navn: NS.storForbokstav(NS.gruppeflertall(gg)) + " " + iNavn(), ford: f, domene: dom }) +
        NS.fordelingsstrek({ nokkel: n, navn: NS.storForbokstav(NS.gruppeflertall(gg)) + " i landet", ford: l, domene: dom }) +
        NS.merker(n) + "</div>";
    }).join("") + "</div>";
  }
  function fordelingSeksjon() {
    if (TYPE !== "fylke") return "";
    const grupper = GRUPPER.filter((g) => fordnokler(g).length);
    if (!grupper.length) return "";
    fordGruppe = grupper[0];
    return '<section id="fordeling" data-km="' + km("fordeling") + '" data-km-tittel="Slik fordeler skolene seg"><h2>Slik fordeler skolene ' + esc(iNavn()) + " seg</h2>" +
      "<p>Streken viser hvor åtte av ti skoler ligger, og den loddrette streken er den midterste skolen. Dette har vi regnet ut selv av tallene til skolene. " +
      "Skoler med færre enn " + MINSTE + " elever eller svar bak tallet er ikke med. De to strekene i hvert kort har samme skala, så fylket kan sammenlignes med landet.</p>" +
      (grupper.length > 1 ? '<div class="segment omr-segment" role="group" aria-label="Velg gruppe">' + grupper.map((g) =>
        '<button type="button" data-fordgruppe="' + g + '" aria-pressed="' + (g === fordGruppe) + '">' + esc(NS.gruppenavn(g)) + "</button>").join("") + "</div>" : "") +
      '<div class="forklaring" aria-hidden="true" style="margin-top:14px"><span><i class="fk-spenn"></i>Åtte av ti skoler</span><span><i class="fk-strek"></i>Den midterste skolen</span></div>' +
      (smal() ? lukket("Vis fordelingen for hvert tall", '<div data-fordeling>' + fordelingInn(fordGruppe) + "</div>") : '<div data-fordeling>' + fordelingInn(fordGruppe) + "</div>") + "</section>";
  }

  /* ================= f. Skolene: én tabell per gruppe ================= */
  /* Kolonnene er hovedtallene for gruppen som finnes i skoler[].t, i rekkefølgen fra oppsettet. */
  function kolonnerFor(g) {
    if (!kolLager[g]) {
      const iT = {};
      iGruppe(g).forEach((s) => Object.keys(s.t || {}).forEach((n) => (iT[n] = 1)));
      kolLager[g] = NS.nokler(g).hoved.concat(g === "vgs" ? [] : NS.nokler("gs").hoved).filter((n) => iT[n]);
    }
    return kolLager[g];
  }
  const delerFor = (g) => (M.deler || []).filter((d) => kolonnerFor(g).some((n) => (NS.ind(n) || {}).del === d.id));
  const synlige = (g) => kolonnerFor(g).filter((n) => T[g].del === "alle" || (NS.ind(n) || {}).del === T[g].del);
  const filtrert = (g) => iGruppe(g).filter((s) => !valgtKommune || s.kommune === valgtKommune);
  const valgtSted = () => (valgtKommune ? iSted("kommune", { nr: valgtKommune, navn: kommunenavn[valgtKommune] || "" }) : iNavn());
  /* Elevtallet i kommune- og fylkesfilen gjelder grunnskolen når skolen har både grunnskole og videregående. */
  const elevtallGjelder = (s, g) => !(g === "vgs" && (s.grupper || []).some((x) => x !== "vgs"));
  const elevperiode = (g) => NS.sistePeriode(g === "vgs" ? "velever|alle" : "elever|alle") || "";
  const faaord = NS.faaord; // «få elever» eller «få svar»

  /* Rekkefølgen. Gir radene og hvor mange skoler som ikke er plassert. Ingen plassnummer. */
  function sorter(skoler, g) {
    const st = T[g], f = st.ned ? -1 : 1;
    const alfa = (a, b) => String(a.navn).localeCompare(String(b.navn), "nb") || String(a.orgnr).localeCompare(String(b.orgnr));
    const rader = (l) => l.map((s) => ({ s: s }));
    if (st.kol === "navn") return { rader: rader(skoler.slice().sort((a, b) => f * alfa(a, b))), faa: 0, uten: 0 };
    if (st.kol === "eier") return { rader: rader(skoler.slice().sort((a, b) => f * String(a.eierform).localeCompare(String(b.eierform)) || alfa(a, b))), faa: 0, uten: 0 };
    let verdi, faa, utenAntall = false;
    if (st.kol === "elever") {
      verdi = (s) => (elevtallGjelder(s, g) && NS.erTall(s.elever) ? s.elever : null);
      faa = () => false;
    } else {
      const rad = (s) => (s.t || {})[st.kol] || null;
      verdi = (s) => { const r = rad(s); return r && NS.erTall(r[1]) ? r[1] : null; };
      /* Noen tall (lærertetthet) har ikke antall. Da gjelder grensen elevtallet ved skolen, som i listene. */
      utenAntall = !skoler.some((s) => { const r = rad(s); return !!r && NS.erTall(r[1]) && NS.erTall(r[2]); });
      faa = (s) => { const r = rad(s); return utenAntall ? NS.erTall(s.elever) && s.elever < MINSTE : !!r && NS.erTall(r[2]) && r[2] < MINSTE; };
    }
    const med = skoler.filter((s) => verdi(s) != null && !faa(s)).sort((a, b) => f * (verdi(a) - verdi(b)) || alfa(a, b));
    const faaL = skoler.filter((s) => verdi(s) != null && faa(s)).sort(alfa), uten = skoler.filter((s) => verdi(s) == null).sort(alfa);
    let ut = rader(med);
    if (faaL.length) ut = ut.concat([{ skille: "Færre enn " + MINSTE + " " + (utenAntall ? "elever ved skolen" : NS.antallord(st.kol, 2) + " bak tallet") + ". Disse skolene er ikke plassert i rekkefølgen og står alfabetisk." }], rader(faaL));
    if (uten.length) ut = ut.concat([{ skille: "Uten tall i denne kolonnen. Skolene står alfabetisk." }], rader(uten));
    return { rader: ut, faa: faaL.length, uten: uten.length, hvem: utenAntall ? "elever ved skolen" : NS.antallord(st.kol, 2) + " bak tallet" };
  }
  function statustekst(g, res) {
    const st = T[g];
    if (st.kol === "navn") return "Sortert på skolenavn, " + (st.ned ? "Å til A" : "A til Å") + ".";
    if (st.kol === "eier") return "Sortert på eierform, " + (st.ned ? "private skoler først" : "offentlige skoler først") + ".";
    const hvaSort = st.kol === "elever" ? "elevtall" : NS.tallnavn(st.kol);
    return "Sortert på " + hvaSort + ", " + (st.ned ? "høyest først" : "lavest først") + "." +
      (res.faa || res.uten ? " Skoler " + [res.faa ? "med færre enn " + MINSTE + " " + res.hvem : "", res.uten ? "uten tall" : ""].filter(Boolean).join(" og skoler ") + " står nederst, i alfabetisk rekkefølge." : "");
  }

  function hodecelle(g, id, tittel, under, hoyre, sorterbar) {
    const st = T[g], aktiv = st.kol === id;
    const inn = '<span class="kolhode"><span>' + esc(tittel) + "</span>" + (under ? "<small>" + under + "</small>" : "") + "</span>";
    if (!sorterbar) return '<th scope="col"' + (hoyre ? ' class="h"' : "") + ">" + inn + "</th>";
    return '<th scope="col"' + (hoyre ? ' class="h"' : "") + ' aria-sort="' + (aktiv ? (st.ned ? "descending" : "ascending") : "none") + '">' +
      '<button type="button" data-sorter="' + esc(id) + '" data-g="' + g + '" title="Sorter på denne kolonnen">' + inn + PIL + "</button></th>";
  }
  function tabellHtml(g) {
    const st = T[g], skoler = filtrert(g), kol = synlige(g), trinn = TRINN_I[g] || [];
    const res = sorter(skoler, g), brukt = {}, bidragnote = {}, merk = { faa: 0, kombinert: 0 };
    const antallKol = 3 + trinn.length + kol.length, eiertekst = NS.egentekst();
    const kutt = !st.alle && skoler.length > KORT_NOK;
    let vist = 0;

    const skolerad = (s) => {
      const kNavn = TYPE === "fylke" && (O.kommuner || []).length > 1 ? kommunenavn[s.kommune] || "" : "";
      let h = '<tr><th scope="row"><a href="' + NS.lenke.skole(s.orgnr) + '">' + esc(s.navn) + "</a>" + (kNavn ? "<small>" + esc(kNavn) + "</small>" : "") +
        (s.egen && eiertekst ? '<small class="radmerke">' + esc(eiertekst) + "</small>" : "") + "</th>" +
        "<td>" + (s.eierform === "P" ? "Privat" : s.eierform === "O" ? "Offentlig" : esc(NS.celletekst(null, true))) + "</td>";
      if (!elevtallGjelder(s, g)) { merk.kombinert = 1; h += '<td class="h"><span class="celle">Se skolesiden</span></td>'; }
      else if (NS.erTall(s.elever)) h += '<td class="h tall">' + esc(NS.tall(s.elever, 0)) + "</td>";
      else { brukt["null"] = 1; h += '<td class="h"><span class="celle">' + esc(NS.celletekst(null, true)) + "</span></td>"; }
      trinn.forEach((t) => {
        const status = (s.bidrag || {})[t];
        if (status === "over" || status === "som" || status === "under") h += '<td class="omr-bred">' + NS.bidragmerke(status) + "</td>";
        else if (status === "ikke_beregnet" || status === "privat") { bidragnote[status] = 1; h += '<td class="omr-bred"><span class="celle">' + esc(NS.BIDRAG[status].merke) + "</span></td>"; }
        else {
          /* Ingen post for trinngruppen: skolen har ikke trinnene. Har skolen ingen poster i det hele tatt, er ingenting publisert. */
          const kode = trinn.some((x) => (s.bidrag || {})[x]) ? "g" : null;
          brukt[NS.cellekode(kode)] = 1;
          h += '<td class="omr-bred"><span class="celle" title="' + esc(NS.celletekst(kode)) + '">' + esc(NS.celletekst(kode, true)) + "</span></td>";
        }
      });
      kol.forEach((n) => {
        const rad = (s.t || {})[n] || null, kode = NS.cellekode(rad ? rad[1] : null), per = NS.sistePeriode(n);
        const strek = NS.yrkstrek(rad, n);
        if (strek) { merk.yrk = 1; h += '<td class="h">' + strek + "</td>"; return; }
        if (kode !== "tall") brukt[kode] = 1;
        /* «få elever» og «få svar». Når antallet er lærere, står det ingen slik merknad (beslutningene punkt 5). */
        const faa = kode === "tall" && NS.erTall(rad[2]) && rad[2] < MINSTE && !/^Antall lærere/.test((NS.ind(n) || {}).nBetyr || "");
        if (faa) merk.faa = 1;
        h += '<td class="h">' + NS.celle(rad, n, { kort: true }) + (faa ? "<small>" + esc(faaord(n)) + "</small>" : "") +
          (kode === "tall" && per && rad[0] !== per ? "<small>" + esc(rad[0]) + "</small>" : "") + "</td>";
      });
      return h + "</tr>";
    };

    let kropp = "";
    for (let i = 0; i < res.rader.length; i++) {
      const r = res.rader[i];
      if (r.skille) { kropp += '<tr class="gruppeskille"><td colspan="' + antallKol + '"><span class="skilletekst">' + esc(r.skille) + "</span></td></tr>"; continue; }
      if (kutt && vist >= VIS_FORST) break;
      kropp += skolerad(r.s); vist++;
    }
    const tittel = NS.storForbokstav(NS.gruppeflertall(g)) + " " + valgtSted();
    const under = (n) => { const v = NS.del(n)[1], p = NS.sistePeriode(n); return [v && v !== "alle" ? esc(NS.variantnavn(v)) : "", p ? ubrutt(p) : ""].filter(Boolean).join(" · "); };
    const tabell = '<table class="tabell tabell--tett skoletabell"><caption class="sr">' + esc(tittel) + ". Trykk på en kolonneoverskrift for å sortere.</caption><thead><tr>" +
      hodecelle(g, "navn", "Skole", "", false, true) + hodecelle(g, "eier", "Eierform", "", false, true) +
      hodecelle(g, "elever", "Elever", elevperiode(g) ? ubrutt(elevperiode(g)) : "", true, true) +
      trinn.map((t) => hodecelle(g, "", "Skolebidrag", esc(NS.variantnavn(t)) + (bidragperiode(t) ? " · " + ubrutt(bidragperiode(t)) : ""), false, false)).join("") +
      kol.map((n) => hodecelle(g, n, (NS.ind(n) || {}).kort || n, under(n), true, true)).join("") +
      "</tr></thead><tbody>" + kropp + "</tbody></table>";

    /* Under tabellen: knapp for resten av skolene, forklaring til cellene og merkene på tallene. */
    const noter = [];
    if (merk.faa) noter.push("Tall som bygger på færre enn " + MINSTE + " elever eller svar, svinger mye fra år til år.");
    if (merk.yrk) noter.push(NS.YRKNOTE);
    if (merk.kombinert) noter.push("Se skolesiden: skolen har også grunnskole. Elevtallet for videregående står på skolesiden.");
    if (g !== "vgs") noter.push("Elevtallet gjelder alle trinnene i grunnskolen ved skolen.");
    if (bidragnote.ikke_beregnet) noter.push(NS.BIDRAG.ikke_beregnet.merke + ": Utdanningsdirektoratet publiserer ikke skolebidrag når færre enn 20 elever er med, når skolen bare har resultater for den ene av de to årgangene, når over halvparten av elevene mangler tidligere resultater, eller når skolen er en internasjonal skole. Det sier ingenting om skolen.");
    if (bidragnote.privat) noter.push(NS.BIDRAG.privat.merke + ": Utdanningsdirektoratet publiserer ikke skolebidrag for den enkelte private skole (sist for 2018+2019).");
    if (g === "vgs") noter.push("Utdanningsdirektoratet har ikke publisert skolebidrag for videregående skoler siden 2019–20.");
    const merker = {};
    kol.forEach((n) => NS.merketekster(n).forEach((t) => (merker[t] = merker[t] || []).push(NS.tallnavn(n))));
    Object.keys(merker).forEach((t) => noter.push(merker[t].length === kol.length ? "Alle tallene i tabellen: " + liten(t) : og(merker[t]) + ": " + liten(t)));

    const forklaring = kol.length ? '<details class="mer" data-kolforklaring><summary>Hva viser kolonnene?</summary><dl class="kolforklaring">' + kol.map((n) => {
      const d = NS.ind(n) || {};
      return "<div><dt>" + esc(NS.tallnavn(n)) + "</dt><dd>" + esc(NS.setning(d.forklaring || "")) + (d.enhet ? " Måleenhet: " + esc(d.enhet) + "." : "") +
        (d.nBetyr ? " Antallet under tallet: " + esc(NS.setning(liten(d.nBetyr))) : "") + (d.kilde ? " Kilde: " + esc(NS.setning(d.kilde)) : "") + "</dd></div>";
    }).join("") + '</dl><p class="liten" style="margin-top:10px"><a href="om-tallene.html">Mer om kildene i Om tallene</a></p></details>' : "";

    /* hoy: tabellen er lang nok til at den ruller inne i rammen, med kolonnehodene fast øverst (se omraade.css). */
    return { status: statustekst(g, res), hoy: vist > HOY_FRA, html:
      (kol.length ? "" : '<p class="omr-note">Denne gruppen har ingen hovedtall i delen du har valgt.</p>') +
      '<p class="omr-rull" data-rullehint hidden>Tabellen er bredere enn skjermen. Rull sidelengs for å se alle kolonnene.</p>' +
      NS.tabellramme(tabell, tittel) +
      (skoler.length > KORT_NOK ? '<p class="vismer"><span>Viser ' + esc(NS.tall(vist, 0)) + " av " + esc(NS.tall(skoler.length, 0)) + " skoler.</span>" +
        '<button type="button" class="knapp knapp--sekundar knapp--liten" data-visalle="' + g + '">' + (kutt ? "Vis alle " + esc(NS.tall(skoler.length, 0)) + " skolene" : "Vis bare de " + VIS_FORST + " første") + "</button></p>" : "") +
      '<div class="tabellnoter">' + NS.cellenote(brukt) + noter.map((t) => '<p class="cellenote">' + esc(t) + "</p>").join("") + "</div>" + forklaring };
  }
  /* Viser hintet om sidelengs rulling over de tabellene som er bredere enn rammen sin. */
  function rullehint() {
    NS.$$("[data-tabell]", rot).forEach((el) => {
      const hint = NS.$("[data-rullehint]", el), rulle = NS.$(".tabellrulle", el);
      if (hint && rulle) hint.hidden = rulle.scrollWidth <= rulle.clientWidth + 1;
    });
  }
  /* Tegner tabellen for en gruppe på nytt. fokus: funksjon som finner elementet som skal ha fokus etterpå. */
  function tegnTabell(g, fokus) {
    const el = NS.$('[data-tabell="' + g + '"]', rot); if (!el) return;
    const gammel = NS.$("details[data-kolforklaring]", el), apen = !!gammel && gammel.open;
    const forrige = NS.$(".tabellrulle", el), venstre = forrige ? forrige.scrollLeft : 0;
    const ut = tabellHtml(g);
    el.innerHTML = ut.html;
    el.classList.toggle("omr-hoy", ut.hoy);
    if (apen) { const ny = NS.$("details[data-kolforklaring]", el); if (ny) ny.open = true; }
    const status = NS.$('[data-sortstatus="' + g + '"]', rot); if (status) status.textContent = ut.status;
    rullehint();
    /* Leseren blir stående ved samme kolonner etter ny sortering, også når tabellen er rullet sidelengs. */
    const rulle = NS.$(".tabellrulle", el); if (rulle && venstre) rulle.scrollLeft = venstre;
    if (fokus) { const f = fokus(el); if (f) f.focus(); }
  }
  /* Innholdet i en gruppe: antallet, valget av tall, lenken til listene og tabellen. Tegnes på nytt når kommunefilteret endres. */
  function gruppeInn(g) {
    const skoler = filtrert(g), deler = delerFor(g);
    if (!skoler.length) return '<p class="omr-antall">Ingen ' + esc(NS.gruppeflertall(g)) + " " + esc(valgtSted()) + " er med på nettstedet.</p>";
    const id = "omr-del-" + g, ut = tabellHtml(g);
    return '<p class="omr-antall">' + esc(NS.tall(skoler.length, 0) + " " + gruppeord(g, skoler.length) + " " + valgtSted()) + ".</p>" +
      '<div class="omr-verktoy">' +
      (deler.length ? '<div class="felt felt--kompakt"><label for="' + id + '">Vis tall om</label><select id="' + id + '" data-del="' + g + '">' +
        deler.map((d) => '<option value="' + esc(d.id) + '"' + (T[g].del === d.id ? " selected" : "") + ">" + esc(d.navn) + "</option>").join("") +
        (deler.length > 1 ? '<option value="alle"' + (T[g].del === "alle" ? " selected" : "") + ">Alle hovedtallene</option>" : "") + "</select></div>" : "") +
      '<a class="omr-lister pil" href="' + listelenke(g) + '">Se listene for ' + esc(BESTEMT[g]) + " " + esc(valgtSted()) + "</a></div>" +
      '<p class="omr-status" role="status" aria-live="polite" data-sortstatus="' + g + '">' + esc(ut.status) + "</p>" +
      '<div data-tabell="' + g + '"' + (ut.hoy ? ' class="omr-hoy"' : "") + ">" + ut.html + "</div>";
  }
  function tegnGruppe(g) {
    const el = NS.$('[data-gruppeinn="' + g + '"]', rot); if (!el) return;
    el.innerHTML = gruppeInn(g);
  }
  function skolerSeksjon() {
    const grupper = GRUPPER.filter((g) => iGruppe(g).length);
    grupper.forEach((g) => { const d = delerFor(g); T[g] = { del: d.length ? d[0].id : "alle", kol: "navn", ned: false, alle: false }; });
    const mangler = GRUPPER.filter((g) => !iGruppe(g).length).map((g) => "Ingen " + NS.gruppeflertall(g) + " " + iNavn() + " er med på nettstedet.");
    const filter = TYPE === "fylke" && (O.kommuner || []).length > 1
      ? '<div class="omr-verktoy omr-filter"><div class="felt felt--kompakt"><label for="omr-kommune">Vis skoler i</label><select id="omr-kommune" data-kommunefilter>' +
        '<option value="">Hele fylket (' + esc(entall((O.skoler || []).length, "skole", "skoler")) + ")</option>" +
        O.kommuner.map((k) => '<option value="' + esc(k.nr) + '"' + (k.nr === valgtKommune ? " selected" : "") + ">" + esc(k.navn) + (NS.erTall(k.skoler) ? " (" + esc(NS.tall(k.skoler, 0)) + ")" : "") + "</option>").join("") +
        '</select></div><span data-kommunelenke></span></div>'
      : "";
    return '<section id="skoler" data-km="' + km("skoler") + '" data-km-tittel="Skolene"><h2>Skolene ' + esc(iNavn()) + "</h2>" +
      "<p>Én tabell for hver gruppe. Tabellene viser siste publiserte år for hvert tall. Året står i kolonneoverskriften, og antallet elever eller svar står under tallet. " +
      "Trykk på en kolonneoverskrift for å sortere. Tabellene har ingen kolonne for plass. Bare skolebidraget er justert for hvem som går på skolen. En skole med både barnetrinn og ungdomstrinn står i begge tabellene.</p>" +
      filter +
      grupper.map((g) => '<div class="del omr-gruppe" id="skoler-' + g + '" data-km="' + km("skoler-" + g) + '" data-km-tittel="Skolene: ' + esc(liten(NS.gruppenavn(g))) + '"><h3>' + esc(NS.gruppenavn(g)) + "</h3>" +
        '<div data-gruppeinn="' + g + '"></div></div>').join("") +
      (mangler.length ? '<p class="omr-mangler">' + esc(mangler.join(" ")) + "</p>" : "") +
      "</section>";
  }
  function kommunelenke() {
    const el = NS.$("[data-kommunelenke]", rot); if (!el) return;
    el.innerHTML = valgtKommune ? '<a class="omr-lister pil" href="' + NS.lenke.kommune(valgtKommune) + '">Til siden for ' + esc(NS.stedsnavn("kommune", { nr: valgtKommune, navn: kommunenavn[valgtKommune] || "" })) + "</a>" : "";
  }

  /* ================= g. Slik leser du tallene ================= */
  function leseSeksjon(medFordeling, medGjennomforing) {
    const kilder = (M.kilder || []).filter((k) => k.id !== "ssb" || medGjennomforing).map((k) => k.navn + (k.utgiver ? " (" + k.utgiver + ")" : "") + (k.hentet ? ", hentet " + NS.dato(k.hentet) : ""));
    return '<section id="lese" data-km="' + km("lese") + '" data-km-tittel="Slik leser du tallene"><h2>Slik leser du tallene</h2><ul class="punkter">' +
      "<li>Tallene for kommunen, fylket og landet er Utdanningsdirektoratets egne tall. Vi regner dem aldri ut som snitt av skolene. De kan også omfatte skoler som ikke har egen side her.</li>" +
      (medGjennomforing ? "<li>Tallene for hvor mange som fullførte videregående, er fra Statistisk sentralbyrå. De gjelder fylket og landet. Kilden har ikke tall for den enkelte skolen.</li>" : "") +
      "<li>Ved hvert tall står året. Der kilden oppgir det, står også hvor mange elever eller svar tallet bygger på. Ikke alle tall er fra samme år.</li>" +
      "<li>«Skjermet» betyr at Utdanningsdirektoratet ikke viser tallet av hensyn til personvern. Et skjermet tall sier ikke noe om skolen. Vi viser aldri antallet bak det.</li>" +
      "<li>«Vises ikke» betyr at kilden har et tall som vi har valgt å ikke vise. Grunnen står i forklaringen til tallet.</li>" +
      "<li>Skoletabellene kan sorteres på ett tall om gangen. Vi lager ingen rangering og ingen plassnummer. Skoler med færre enn " + MINSTE + " elever eller svar bak tallet står nederst, i alfabetisk rekkefølge, og skolebidraget kan ikke sorteres.</li>" +
      "<li>Bare skolebidraget er justert for hvem som går på skolen. De andre tallene er ikke det.</li>" +
      (medFordeling ? "<li>Streken for skolene i fylket viser hvor åtte av ti skoler ligger, og den midterste skolen. Den har vi regnet ut selv av tallene til skolene.</li>" : "") +
      "</ul>" +
      (kilder.length ? '<details class="mer"><summary>Vis kildene</summary><ul class="punkter liten">' + kilder.map((t) => "<li>" + esc(t) + "</li>").join("") + "</ul></details>" : "") +
      '<p style="margin-top:14px"><a class="pil" href="om-tallene.html">Les mer i Om tallene</a></p></section>';
  }

  /* ================= Oppstart ================= */
  function tegn() {
    const fy = fylket();
    document.title = navn() + (fy && fy.navn !== O.navn ? ", " + fy.navn : "") + " – Norske skoler";
    kommunenavn = Object.create(null);     // uten innebygde navn, så ?kommune=constructor ikke er en kommune
    (O.kommuner || []).forEach((k) => (kommunenavn[k.nr] = k.navn));
    if (TYPE === "fylke") {
      const k = NS.param("kommune"), p = NS.param("program");
      valgtKommune = k && kommunenavn[k] ? k : "";
      valgtProgram = p && programmer().some((x) => x.kode === p) && harProgram(p).length ? p : "";
    }

    const fordeling = enkel() ? "" : fordelingSeksjon(), gjennomforing = gjennomforingSeksjon();
    const seksjoner = [
      ["#kommuner", (O.kommuner || []).length === 1 ? "Kommunen" : "Kommunene", kommunerSeksjon()],
      ["#program", "Utdanningsprogram", programSeksjon()],
      ["#bidrag", "Skolebidrag", enkel() ? "" : bidragSeksjon()],
      ["#tall", "Tallene for " + hva(), tallSeksjon()],
      ["#gjennomforing", (M.gjennomforing || {}).navn || "", gjennomforing],
      ["#fordeling", "Fordeling", fordeling],
      ["#skoler", "Skolene", skolerSeksjon()],
      ["#lese", "Slik leser du tallene", leseSeksjon(!!fordeling, !!gjennomforing)]
    ].filter((x) => x[2]);
    /* Hver gruppe i skoletabellene får sitt eget punkt i undermenyen, rett etter «Skolene». */
    const lenker = [];
    seksjoner.forEach((x) => {
      lenker.push([x[0], x[1]]);
      if (x[0] === "#skoler") GRUPPER.filter((g) => iGruppe(g).length).forEach((g) => lenker.push(["#skoler-" + g, NS.gruppenavn(g)]));
    });
    rot.innerHTML = hode() + undermeny(lenker) + '<div class="ramme skoleinnhold">' + seksjoner.map((x) => x[2]).join("") + "</div>";
    GRUPPER.forEach(tegnGruppe);
    kommunelenke();
    rullehint();
    /* Innholdet finnes først nå, så et anker i adressen («#program») må følges på nytt. */
    const maal = location.hash.length > 1 ? document.getElementById(location.hash.slice(1)) : null;
    if (maal) maal.scrollIntoView({ block: "start", behavior: "instant" });
    NS.tegnet();
  }

  /* Valget står i adressen, så lenken kan deles. Med et anker åpner lenken, og tilbakeknappen, ved listen. */
  function iAdressen(navn, verdi, anker) {
    try {
      const u = new URL(location.href);
      if (verdi) u.searchParams.set(navn, verdi); else u.searchParams.delete(navn);
      if (anker) u.hash = anker;
      history.replaceState(null, "", u);
    } catch (f) { /* adressen kan ikke endres her. Valget virker likevel. */ }
  }
  function lytt() {
    let venter = 0;
    window.addEventListener("resize", () => { if (!venter) venter = requestAnimationFrame(() => { venter = 0; if (O && L) rullehint(); }); });
    rot.addEventListener("click", (e) => {
      const sorter = e.target.closest("[data-sorter]");
      if (sorter) {
        const g = sorter.dataset.g, kol = sorter.dataset.sorter, st = T[g]; if (!st) return;
        if (st.kol === kol) st.ned = !st.ned; else { st.kol = kol; st.ned = !(kol === "navn" || kol === "eier"); }
        tegnTabell(g, (el) => NS.$$("[data-sorter]", el).filter((b) => b.dataset.sorter === kol)[0]);
        return;
      }
      const vis = e.target.closest("[data-visalle]");
      if (vis) { const g = vis.dataset.visalle; if (!T[g]) return; T[g].alle = !T[g].alle; tegnTabell(g, (el) => NS.$("[data-visalle]", el)); return; }
      const fg = e.target.closest("[data-fordgruppe]");
      if (fg && fg.dataset.fordgruppe !== fordGruppe) {
        fordGruppe = fg.dataset.fordgruppe;
        NS.$$("[data-fordgruppe]", rot).forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.fordgruppe === fordGruppe)));
        const el = NS.$("[data-fordeling]", rot); if (el) el.innerHTML = fordelingInn(fordGruppe);
      }
    });
    rot.addEventListener("change", (e) => {
      const del = e.target.closest("select[data-del]");
      if (del) {
        const g = del.dataset.del, st = T[g]; if (!st) return;
        st.del = del.value;
        /* Sorteringen står på en kolonne som ikke lenger vises: tilbake til skolenavn. */
        if (["navn", "eier", "elever"].indexOf(st.kol) < 0 && synlige(g).indexOf(st.kol) < 0) { st.kol = "navn"; st.ned = false; }
        tegnTabell(g);
        return;
      }
      const program = e.target.closest("select[data-program]");
      if (program) {
        valgtProgram = program.value;
        const el = NS.$("[data-programinn]", rot), p = programmer().filter((x) => x.kode === valgtProgram)[0];
        el.innerHTML = programInn();
        document.getElementById("program").classList.toggle("uten-valg", !p);
        NS.$("[data-programstatus]", rot).textContent = p ? p.navn + ": " + entall(harProgram(p.kode).length, "skole", "skoler") + "." : "";
        iAdressen("program", valgtProgram, "#program");
        return;
      }
      const filter = e.target.closest("select[data-kommunefilter]");
      if (filter) {
        valgtKommune = kommunenavn[filter.value] ? filter.value : "";
        GRUPPER.forEach((g) => { if (T[g]) { T[g].alle = false; tegnGruppe(g); } });
        kommunelenke();
        rullehint();
        iAdressen("kommune", valgtKommune);
      }
    });
  }

  /* Fylkesfilen og land.json hører til siden. Mangler en av dem, er det en feil i dataene, ikke et ukjent område. */
  const stotte = (p) => p.catch((f) => { const e = new Error(f && f.message ? f.message : "Fikk ikke hentet en datafil"); e.status = 0; throw e; });

  NS.side(function (meta) {
    M = meta;
    rot = document.getElementById(TYPE);
    const id = NS.param("id"), ordet = TYPE === "fylke" ? "fylket" : "kommunen";
    if (!rot) return null;
    if (!id) {
      NS.melding(rot, {
        tittel: TYPE === "fylke" ? "Hvilket fylke leter du etter?" : "Hvilken kommune leter du etter?",
        tekst: "Adressen mangler nummeret til " + ordet + ". Søk etter en kommune, et fylke eller en skole her, eller velg fylke på forsiden.",
        lenker: [["index.html#fylker", "Velg fylke på forsiden"]]
      });
      return null;
    }
    NS.laster(rot, "Henter tallene for " + ordet + " …");
    lytt();
    return (TYPE === "fylke" ? NS.hentFylke(id) : NS.hentKommune(id)).then((omraade) => {
      O = omraade;
      return Promise.all([
        TYPE === "kommune" && omraade.fylke ? stotte(NS.hentFylke(omraade.fylke.nr)) : null,
        stotte(NS.hentLand())
      ]);
    }).then((filer) => { F = filer[0]; L = filer[1]; tegn(); })
      .catch((f) => NS.feil(rot, f, ordet));
  });
})();
