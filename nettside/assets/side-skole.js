/* Skolesiden: skole.html?id=<organisasjonsnummer>

   Siden henter meta.json, skolefilen, kommunefilen, fylkesfilen og land.json, og viser i denne rekkefølgen:
   hodet, «Kort oversikt», «Skolens bidrag», «Tallene hver for seg», «Skoler av samme type og størrelse», «Skoler i nærheten»
   og «Slik leser du tallene». Alt som formaterer tall og tegner komponenter, ligger i kjerne.js. */
(function () {
  "use strict";
  const NS = window.NS, esc = NS.esc;
  const TRINNREKKE = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "vg1", "vg2", "vg3"];
  let M, S, K, F, L; // meta, skolen, kommunen, fylket, landet

  /* ---------- Små hjelpere ---------- */
  const og = NS.og, tallnavn = NS.tallnavn;
  const harGruppe = (g) => (S.grupper || []).indexOf(g) >= 0;
  const harGs = () => harGruppe("b") || harGruppe("u");
  const sammeSted = () => !!S.kommune && !!S.fylke && NS.stedsnavn("kommune", S.kommune) === NS.stedsnavn("fylke", S.fylke);
  /* Mange private skoler er sin egen eier i registeret. Da gjentar vi ikke navnet. */
  const sammeNavn = (a, b) => String(a || "").trim().toLowerCase() === String(b || "").trim().toLowerCase();
  const kortId = (nokkel) => "tall-" + String(nokkel).replace(/[^a-zA-Z0-9_-]/g, "-");
  const smlLenke = (orgnr) => "sammenlign.html?id=" + encodeURIComponent(S.orgnr) + (orgnr ? "," + encodeURIComponent(orgnr) : "");
  /* Lenken «Sammenlign» ved en annen skole i listene. */
  const smlKnapp = (orgnr, navn) => '<a class="skoleliste__sml" href="' + smlLenke(orgnr) + '">Sammenlign<span class="sr"> med ' + esc(navn) + "</span></a>";
  /* Er skjermen smal når siden tegnes? Da ligger fordelingsstrekene bak «Vis fordelingen». */
  const smal = () => !!window.matchMedia && window.matchMedia("(max-width: 620px)").matches;
  const serie = (fil, nokkel) => (fil && fil.tall && fil.tall[nokkel] && fil.tall[nokkel].s) || null;

  /* Elevtallet: én del for grunnskolen og én for videregående. Skolefilen til en skole med begge har videregående i
     tillegget elever.vgs. Tillegget står ikke i datakontrakten (per 25.12.2026). Siden leser det når det finnes. */
  function elevdeler() {
    const e = S.elever; if (!e) return [];
    const erVgs = (d) => Object.keys(d.trinn || {}).some((t) => /^vg/.test(t)) || (d.program || []).length > 0 || !harGs();
    const ut = [{ nivaa: erVgs(e) ? "vgs" : "gs", d: e }];
    if (e.vgs) ut.push({ nivaa: "vgs", d: e.vgs });
    return ut;
  }
  const sorterTrinn = (l) => l.slice().sort((a, b) => TRINNREKKE.indexOf(a) - TRINNREKKE.indexOf(b));

  /* ================= a. Hodet ================= */
  function hode() {
    const deler = elevdeler();
    const trinn = sorterTrinn([].concat.apply([], deler.map((x) => Object.keys(x.d.trinn || {}))));
    const fakta = [];
    if (trinn.length) fakta.push(NS.trinntekst(trinn));
    deler.forEach((x) => {
      if (!NS.erTall(x.d.alle)) return;
      const hvor = deler.length > 1 ? (x.nivaa === "vgs" ? " på videregående" : " i grunnskolen") : "";
      fakta.push(NS.tall(x.d.alle, 0) + (x.d.alle === 1 ? " elev" : " elever") + hvor + " (" + x.d.periode + ")");
    });
    if (deler.length && !deler.some((x) => NS.erTall(x.d.alle))) fakta.push("Elevtall: " + NS.celletekst(null).toLowerCase() + (deler[0].d.periode ? " (" + deler[0].d.periode + ")" : ""));
    if (S.maalform === "B" || S.maalform === "N") fakta.push("Målform: " + (S.maalform === "B" ? "bokmål" : "nynorsk"));

    const kNavn = NS.stedsnavn("kommune", S.kommune), fNavn = NS.stedsnavn("fylke", S.fylke);
    const kLenke = S.kommune ? '<a href="' + NS.lenke.kommune(S.kommune.nr) + '">' + esc(kNavn) + "</a>" : "";
    const fLenke = S.fylke ? '<a href="' + NS.lenke.fylke(S.fylke.nr) + '">' + esc(fNavn) + "</a>" : "";
    const sted = sammeSted() ? kLenke : [kLenke, fLenke].filter(Boolean).join(", ");
    const smuler = [['index.html', "Forside"]];
    if (S.fylke && !(S.kommune && S.kommune.navn === S.fylke.navn)) smuler.push([NS.lenke.fylke(S.fylke.nr), S.fylke.navn]);
    if (S.kommune) smuler.push([NS.lenke.kommune(S.kommune.nr), S.kommune.navn]);

    const a = S.adr || {};
    const adresse = [a.gate, [a.postnr, a.sted].filter(Boolean).join(" ")].filter(Boolean).join(", ");
    let kart = "";
    if (S.pos && NS.erTall(S.pos[0]) && NS.erTall(S.pos[1])) {
      kart = "https://www.openstreetmap.org/?mlat=" + S.pos[0] + "&mlon=" + S.pos[1] + "#map=16/" + S.pos[0] + "/" + S.pos[1];
    } else if (adresse) kart = "https://www.openstreetmap.org/search?query=" + encodeURIComponent(adresse);
    const nett = typeof S.nett === "string" && /^https?:\/\//i.test(S.nett) ? S.nett : "";

    return '<header class="skolehode" data-km="hode" data-km-tittel="Toppen av skolesiden"><div class="ramme">' +
      '<nav aria-label="Du er her"><ol class="brodsmuler">' + smuler.map((l) => '<li><a href="' + l[0] + '">' + esc(l[1]) + "</a></li>").join("") + '<li aria-current="page">' + esc(S.navn) + "</li></ol></nav>" +
      "<h1>" + esc(S.navn) + "</h1>" +
      (sted ? '<p class="skolehode__sted">' + sted + "</p>" : "") +
      '<p class="skolehode__eier">' + (S.eierform === "P" ? "Privat skole" : "Offentlig skole") + (S.eier && !sammeNavn(S.eier, S.navn) ? ", eies av " + esc(S.eier) : "") + "</p>" +
      (S.egen && M.eier && M.eier.skoletekst ? '<p class="infoboks"><strong>' + esc(M.eier.skoletekst) + "</strong></p>" : "") +
      (fakta.length ? '<ul class="skolehode__fakta">' + fakta.map((t) => '<li class="lapp">' + esc(t) + "</li>").join("") + "</ul>" : "") +
      '<p class="skolehode__adresse">' + (adresse ? "<span>Besøksadresse: " + esc(adresse) + "</span>" : "") +
      (kart ? '<a href="' + esc(kart) + '" rel="noopener nofollow">Se adressen på kart hos OpenStreetMap</a>' : "") +
      (nett ? '<a href="' + esc(nett) + '" rel="noopener nofollow">Skolens nettsted, ifølge Nasjonalt skoleregister</a>' : "") + "</p>" +
      '<p class="skolehode__valg"><a class="knapp knapp--sekundar" href="' + smlLenke() + '">Sammenlign med en annen skole</a></p>' +
      "</div></header>";
  }

  function undermeny() {
    const l = (oversiktgrupper().length ? [["#oversikt", "Kort oversikt"]] : []).concat([["#bidrag", "Skolens bidrag"]]).concat(M.deler.map((d) => ["#del-" + d.id, d.navn]), [["#like", "Samme type og størrelse"], ["#naer", "I nærheten"], ["#lese", "Slik leser du tallene"]]);
    return '<div class="undermeny-feste"><nav class="ramme undermeny" aria-label="Innhold på siden">' + l.map((x) => '<a href="' + x[0] + '">' + esc(x[1]) + "</a>").join("") + "</nav></div>";
  }

  /* ================= b. Kort oversikt ================= */
  /* Hovedtallene med tall, samlet per gruppe. Bare tall som har kort lenger ned, og samme år, antall og ord som der. */
  function oversiktgrupper() {
    return ["b", "u", "gs", "vgs"].filter((g) => (g === "gs" ? harGs() : harGruppe(g))).map((g) => {
      const n = NS.nokler(g).hoved.filter((x) => { const rad = NS.siste(S.tall[x], x); return !!rad && NS.erTall(rad[1]); });
      return [g, n];
    }).filter((x) => x[1].length);
  }
  function oversiktSeksjon() {
    const grupper = oversiktgrupper();
    if (!grupper.length) return "";
    const tabell = (g, nokler) => {
      const navn = g === "gs" ? "Hele grunnskolen" : NS.gruppenavn(g);
      return "<div><h3>" + esc(navn) + "</h3>" + NS.tabellramme('<table class="tabell tabell--tett"><caption class="sr">Hovedtallene for ' + esc(navn.toLowerCase()) +
        '</caption><thead><tr><th scope="col">Tall</th><th scope="col" class="h">Skolen</th><th scope="col">Mot landet</th></tr></thead><tbody>' +
        nokler.map((n) => {
          const post = S.tall[n], per = NS.sistePeriode(n), d = NS.ind(n) || {}, v = NS.del(n)[1];
          return '<tr><th scope="row"><a href="#' + kortId(n) + '">' + esc(d.kort || n) + "</a><small>" + esc([v !== "alle" ? NS.variantnavn(v) : "", per].filter(Boolean).join(", ")) + "</small></th>" +
            '<td class="h">' + NS.celle(NS.siste(post, n), n) + "</td><td>" + (post.nv ? esc(NS.nivaaord(post.nv, n)) : post.faa ? esc(NS.storForbokstav(NS.faaord(n))) : "") + "</td></tr>";
        }).join("") + "</tbody></table>", "Hovedtallene for " + navn.toLowerCase()) + "</div>";
    };
    return '<section id="oversikt" class="oversikt" data-km="oversikt" data-km-tittel="Kort oversikt"><h2>Kort oversikt</h2>' +
      "<p>De viktigste tallene for skolen. Trykk på et tall for å se det ved siden av kommunen, fylket og landet. Er ruten til høyre tom, kan vi ikke si hvor sikker forskjellen fra landet er.</p>" +
      '<div class="oversikt__grupper">' + grupper.map((x) => tabell(x[0], x[1])).join("") + "</div></section>";
  }

  /* ================= c. Skolens bidrag ================= */
  function fordelingsrader(post) {
    const f = post.fordeling || {}, rader = [];
    const lik = f.kommune && f.fylke && f.kommune.join() === f.fylke.join();
    if (f.kommune && f.fylke && lik && S.kommune.navn === S.fylke.navn) rader.push({ navn: S.kommune.navn, f: f.kommune });
    else {
      if (f.kommune) rader.push({ navn: NS.stedsnavn("kommune", S.kommune), f: f.kommune });
      if (f.fylke) rader.push({ navn: NS.stedsnavn("fylke", S.fylke), f: f.fylke });
    }
    if (f.land) rader.push({ navn: "Hele landet", f: f.land });
    if (f.like) rader.push({ navn: "Skoler av samme type og størrelse", f: f.like });
    return rader;
  }
  function bidragMedTall(post) {
    const navn = NS.variantnavn(post.trinn), rader = fordelingsrader(post);
    return '<article class="bidragkort" data-trinn="' + esc(post.trinn) + '"><h3>' + esc(navn) + "</h3>" +
      '<p class="bidragkort__utfall">' + NS.bidragmerke(post.status, true) + "</p>" +
      '<p class="bidragkort__udir">' + esc(NS.bidragsetning(post.status)) + "</p>" +
      NS.bidraggrunnlag(post) + NS.bidragfigur(post) +
      (rader.length ? (smal() ? '<details class="mer"><summary>Vis hvordan skolene fordeler seg<span class="sr">, ' + esc(navn) + "</span></summary>" : "") + "<h4>Slik fordeler skolene seg</h4><p class=\"dempet liten\">Skoler med " + esc(navn) + ", perioden " + esc(post.periode) + ". Skoler uten skolebidrag er talt med som «uten tall».</p>" + NS.bidragfordeling(rader, post.status) + (smal() ? "</details>" : "") : "") +
      ((post.historikk || []).length ? '<details class="mer"><summary>Vis skolebidrag fra tidligere perioder<span class="sr">, ' + esc(navn) + "</span></summary>" + NS.bidraghistorikk(post.historikk, "Skolebidrag for " + navn + " i tidligere perioder") + "</details>"
        : '<p class="dempet liten" style="margin-top:18px">Skolen har ikke skolebidrag for tidligere perioder.</p>') +
      "</article>";
  }
  function historikkSkjult(poster) {
    const med = poster.filter((p) => (p.historikk || []).length);
    if (!med.length) return "";
    return '<details class="mer"><summary>Vis skolebidrag fra tidligere perioder</summary>' +
      med.map((p) => "<h4>" + esc(NS.variantnavn(p.trinn)) + "</h4>" + NS.bidraghistorikk(p.historikk, "Skolebidrag for " + NS.variantnavn(p.trinn) + " i tidligere perioder")).join("") + "</details>";
  }
  /* Overskrift for et kort når skolen ikke har noen bidragsposter (skoler uten elevtall og uten tall). */
  function gruppeoverskrift() {
    const g = (S.grupper || []).filter((x) => x !== "vgs").map((x, i) => (i ? NS.gruppenavn(x).toLowerCase() : NS.gruppenavn(x)));
    return g.length ? og(g) : "Grunnskolen";
  }
  function bidragIkkeBeregnet(poster) {
    const navn = poster.length ? poster.map((p) => NS.variantnavn(p.trinn)) : [gruppeoverskrift()];
    const perioder = poster.map((p) => p.periode || (M.bidrag && M.bidrag.siste && M.bidrag.siste[p.trinn])).filter((p, i, l) => p && l.indexOf(p) === i);
    return '<article class="bidragkort"><h3>' + esc(og(navn)) + "</h3>" +
      '<p class="bidragkort__utfall">' + NS.bidragmerke("ikke_beregnet", true) + "</p>" +
      '<p class="bidragkort__udir">Skolen har ikke skolebidrag' + (perioder.length ? " for " + esc(og(perioder)) : "") + ".</p>" +
      '<p class="bidragkort__tekst">Udir publiserer ikke skolebidrag når færre enn 20 elever er med, når skolen bare har resultater for den ene av de to årgangene, når over halvparten av elevene mangler tidligere resultater, eller når skolen er en internasjonal skole. Det sier ingenting om skolen.</p>' +
      historikkSkjult(poster) + "</article>";
  }
  function samletallrad(trinn, hvem, post) {
    const th = '<th scope="row">' + esc(NS.variantnavn(trinn)) + "</th><td>" + esc(hvem) + "</td>";
    if (!post || !NS.erTall(post.v)) return "<tr>" + th + '<td colspan="5">' + esc(NS.celletekst(null)) + "</td></tr>";
    const t = (v) => NS.tall(v, NS.BIDRAGDES);
    return "<tr>" + th + "<td>" + esc((NS.BIDRAG[post.status] || {}).merke || "") + '</td><td class="h">' + esc(t(post.v)) + '</td><td class="h">' +
      (NS.erTall(post.lav) && NS.erTall(post.hoy) ? esc(t(post.lav) + " til " + t(post.hoy)) : "") + '</td><td class="h">' + (NS.erTall(post.n) ? esc(NS.tall(post.n, 0)) : "") + "</td><td>" + esc(post.periode || "") + "</td></tr>";
  }
  function bidragPrivat(poster) {
    const finn = (fil, trinn) => ((fil && fil.bidrag) || []).filter((b) => b.trinn === trinn && b.utvalg === "priv")[0] || null;
    const rader = poster.map((p) => samletallrad(p.trinn, "Private skoler i landet", finn(L, p.trinn)) +
      (F ? samletallrad(p.trinn, "Private skoler i " + NS.stedsnavn("fylke", S.fylke), finn(F, p.trinn)) : "")).join("");
    return '<article class="bidragkort"><h3>' + esc(poster.length ? og(poster.map((p) => NS.variantnavn(p.trinn))) : gruppeoverskrift()) + "</h3>" +
      '<p class="bidragkort__udir">Skolens bidrag: finnes ikke for denne skolen.</p>' +
      '<p class="bidragkort__tekst">Utdanningsdirektoratet publiserer ikke skolebidrag for den enkelte private skole (sist for 2018+2019). Vi kan derfor ikke si hva skolen selv tilfører. Tallene under viser resultater og elevenes opplevelse, og de henger også sammen med hvem som går på skolen.</p>' +
      (!rader ? "" : '<details class="mer samletall"><summary>Vis Utdanningsdirektoratets samlede tall for private skoler</summary><h4>Samlede tall for private skoler (gjelder ikke denne skolen)</h4>' +
      '<p class="infoboks infoboks--obs">Dette er Utdanningsdirektoratets tall for alle private skoler samlet. Det er ikke denne skolens tall.</p>' +
      NS.tabellramme('<table class="tabell tabell--tett"><caption class="sr">Utdanningsdirektoratets samlede skolebidrag for private skoler i landet og i fylket</caption><thead><tr>' +
      '<th scope="col">Trinn</th><th scope="col">Gjelder</th><th scope="col">Utfall</th><th scope="col" class="h">Skolebidrag</th><th scope="col" class="h">Usikkerhet</th><th scope="col" class="h">Elever</th><th scope="col">Periode</th></tr></thead><tbody>' +
      rader + "</tbody></table>", "Samlede skolebidrag for private skoler") + "</details>") + historikkSkjult(poster) + "</article>";
  }
  function bidragSeksjon() {
    const poster = S.bidrag || [], er = (p, s) => p.status === s;
    const medTall = poster.filter((p) => er(p, "over") || er(p, "som") || er(p, "under"));
    const ikke = poster.filter((p) => er(p, "ikke_beregnet")), priv = poster.filter((p) => er(p, "privat"));
    let h = medTall.map(bidragMedTall).join("");
    if (ikke.length) h += bidragIkkeBeregnet(ikke);
    if (priv.length) h += bidragPrivat(priv);
    /* Grunnskoler uten elevtall og uten tall har ingen poster. De får samme tekst som andre skoler uten skolebidrag. */
    if (!poster.length && S.bidragGrunn !== "vgs" && (S.grupper || []).some((g) => g !== "vgs")) h += S.eierform === "P" ? bidragPrivat([]) : bidragIkkeBeregnet([]);
    if (harGruppe("vgs") || S.bidragGrunn === "vgs") {
      h += '<article class="bidragkort"><h3>Videregående</h3><p class="bidragkort__udir">Utdanningsdirektoratet har ikke publisert skolebidrag for videregående skoler siden 2019–20.</p>' +
        '<p class="bidragkort__tekst">' + (harGs() ? "Videregående på denne skolen" : "Denne skolen") + " har derfor ingen samlet vurdering. Tallene under vises hver for seg.</p></article>";
    }
    if (!h) h = '<article class="bidragkort"><p class="bidragkort__udir">' + esc(NS.celletekst(null)) + ".</p></article>";
    const visForbehold = medTall.length || priv.length || poster.some((p) => (p.historikk || []).length);
    return '<section id="bidrag" data-km="bidrag" data-km-tittel="Skolens bidrag"><h2>Skolens bidrag</h2>' +
      "<p>" + esc(NS.BIDRAGHVA) + (medTall.length ? " Det vises for 1.–4., 5.–7. og 8.–10. trinn hver for seg, med grunnlaget rett under." : "") + "</p>" + h +
      (visForbehold ? '<div class="infoboks" style="margin-top:20px">' + NS.bidragforbehold(true) + "</div>" : "") +
      "</section>";
  }

  /* ================= d. Tallene hver for seg ================= */
  /* Kolonnene med kommunen, fylket og landet for samme periode. */
  function kolonner(nokkel, periode, skolerad) {
    const ut = [{ navn: "Skolen", rad: skolerad, egen: true }];
    const k = serie(K, nokkel), f = serie(F, nokkel), vgs = NS.gruppe(nokkel) === "vgs";
    const visK = K && !(vgs && !k) && !(sammeSted() && !k && f);
    if (visK) ut.push({ navn: NS.stedsnavn("kommune", S.kommune), rad: NS.rad(k, periode) });
    if (F && !(sammeSted() && visK)) ut.push({ navn: NS.stedsnavn("fylke", S.fylke), rad: NS.rad(f, periode) });
    ut.push({ navn: "Landet", rad: NS.rad(serie(L, nokkel), periode) });
    return ut;
  }
  /* Tidsserien og forklaringen, som tegnes først når leseren åpner dem. */
  function utvikling(nokkel, medRad) {
    const post = S.tall[nokkel] || {}, per = NS.sistePeriode(nokkel);
    return (medRad ? '<div class="mer__bred">' + NS.sammenligningsrad({ nokkel: nokkel, periode: per, kolonner: kolonner(nokkel, per, NS.rad(post.s, per)) }) + "</div>" : "") +
      NS.tidsserie({ nokkel: nokkel, serier: [{ navn: "Skolen", s: post.s || [] }, { navn: "Landet", s: serie(L, nokkel) || [], ref: true }] }) +
      NS.forklaringsboks(nokkel);
  }
  /* Små linjer under tallet: fritatt og ikke deltatt for prøven, og svarprosenten for Elevundersøkelsen. */
  function smaalinjer(nokkel, periode) {
    const d = NS.del(nokkel), ind = d[0], variant = d[1], def = NS.ind(nokkel) || {}, ut = [];
    Object.keys(M.ind).forEach((i2) => {
      const d2 = M.ind[i2];
      const hoererTil = d2.til === ind || (d2.rolle === "svarprosent" && d2.del === def.del && i2.split(".")[0] === ind.split(".")[0]);
      if (!hoererTil || i2 === ind) return;
      const n2 = NS.nokkel(i2, variant), post = S.tall[n2];
      if (!post) return;
      const rad = NS.rad(post.s, periode), c = rad ? rad[1] : null;
      ut.push("<li>" + esc(d2.kort) + ": " + (NS.erTall(c) ? "<b>" + esc(NS.verdi(c, n2)) + "</b>" + (NS.erTall(rad[2]) ? " (" + esc(NS.antall(rad[2], n2)) + ")" : "") : esc(NS.celletekst(c))) + "</li>");
    });
    return ut.length ? '<ul class="tallkort__smaa">' + ut.join("") + "</ul>" : "";
  }
  function tallkort(nokkel, h) {
    const post = S.tall[nokkel], per = NS.sistePeriode(nokkel), rad = NS.siste(post, nokkel), c = rad ? rad[1] : null;
    const lat = NS.lat(() => utvikling(nokkel, !NS.erTall(c)));
    const navn = "<" + h + ' class="tallkort__navn">' + tallnavn(nokkel, true) + "</" + h + ">";
    if (!NS.erTall(c)) {
      return '<div class="tallkort tallkort--tom" id="' + kortId(nokkel) + '" data-nokkel="' + esc(nokkel) + '">' + navn + "<p>" + esc(NS.celletekst(c)) + (per ? " (" + esc(per) + ")" : "") + "</p>" +
        (c === "x" ? '<p class="tallkort__hvorfor">' + esc(NS.visesikke(nokkel)) + "</p>" : c === "s" ? '<p class="tallkort__hvorfor">Et skjermet tall sier ikke noe om skolen.</p>' : "") +
        '<details class="mer" data-lat="' + lat + '"><summary>Vis kommunen, fylket, landet og tidligere år</summary><div class="lat__inn mer__inn"></div></details></div>';
    }
    const g = NS.gruppe(nokkel), enhet = NS.enhet(nokkel), n = NS.antall(rad[2], nokkel);
    const fLand = ((L.ford || {})[g] || {})[nokkel] || null, fLike = post.like || null;
    const merke = post.faa ? null : c;
    const dom = NS.domene([c].concat(fLand ? [fLand[0], fLand[2]] : [], fLike ? [fLike[0], fLike[2]] : []));
    const note = post.faa ? "Skolen er ikke plassert på streken, fordi tallet bygger på " + NS.faaord(nokkel) + "." : "";
    const streker = NS.fordelingsstrek({ nokkel: nokkel, navn: NS.storForbokstav(NS.gruppeflertall(g)) + " i landet", ford: fLand, verdi: merke, domene: dom, note: note }) +
      NS.fordelingsstrek({ nokkel: nokkel, navn: "Skoler av samme type og størrelse", ford: fLike, verdi: merke, domene: dom, egen: true });
    const pnote = NS.periodenote(nokkel, per);
    return '<div class="tallkort" id="' + kortId(nokkel) + '" data-nokkel="' + esc(nokkel) + '"><div class="tallkort__hode">' + navn + "<span>" + (NS.erInntak(nokkel) ? '<span class="lapp">Målt ved starten av 8. trinn</span> ' : "") + NS.nivaamerke(post.nv, nokkel) + "</span></div>" +
      '<div class="tallkort__kropp"><div>' +
      '<p class="tallkort__verdi">' + esc(NS.verdi(c, nokkel)) + "</p>" +
      '<p class="tallkort__om">' + [per, n].filter(Boolean).map((t) => '<span class="ubrutt">' + esc(t) + "</span>").join(" · ") + "</p>" +
      (enhet ? '<p class="tallkort__om">' + esc(enhet) + "</p>" : "") +
      (pnote ? '<p class="tallkort__om">' + esc(pnote) + "</p>" : "") +
      (post.iv && NS.erTall(post.iv[0]) && NS.erTall(post.iv[1]) ? '<p class="tallkort__om">Usikkerhet: fra ' + esc(NS.tall(post.iv[0], 1)) + " til " + esc(NS.tall(post.iv[1], 1)) + "</p>" : "") +
      (post.faa ? '<p class="tallkort__faa">' + esc(NS.faatekst(nokkel)) + "</p>" : "") +
      ((NS.ind(nokkel) || {}).lavBedre === true ? '<p class="tallkort__lav">' + esc(NS.LAVBEDRE) + "</p>" : "") +
      smaalinjer(nokkel, per) + NS.merker(nokkel) + "</div>" +
      '<div class="tallkort__sml">' + NS.sammenligningsrad({ nokkel: nokkel, periode: per, kolonner: kolonner(nokkel, per, rad) }) +
      (smal() ? '<details class="mer strekboks"><summary>Vis fordelingen blant skolene<span class="sr">: ' + esc(tallnavn(nokkel)) + "</span></summary>" + streker + "</details>" : streker) + "</div></div>" +
      '<details class="mer" data-lat="' + lat + '"><summary>Vis utvikling, forklaring og kilde</summary><div class="lat__inn mer__inn"></div></details></div>';
  }
  /* Tabellen bak «Vis flere tall». */
  function fleretabell(liste, tittel) {
    const vgs = liste.every((n) => NS.gruppe(n) === "vgs"), visK = K && !(vgs && !liste.some((n) => serie(K, n))) && !(sammeSted() && F && !liste.some((n) => serie(K, n)));
    const visF = F && !(sammeSted() && visK), brukt = {}, kNavn = NS.stedsnavn("kommune", S.kommune), fNavn = NS.stedsnavn("fylke", S.fylke);
    const celle = (kol, rad, n, tillegg) => { const k = NS.cellekode(rad ? rad[1] : null); if (k !== "tall") brukt[k] = 1; return '<td class="h" data-kol="' + esc(kol) + '">' + NS.celle(rad, n, { kort: true }) + (tillegg || "") + "</td>"; };
    const antallKol = 6 + (visK ? 1 : 0) + (visF ? 1 : 0);
    const rader = liste.map((n) => {
      const post = S.tall[n], per = NS.sistePeriode(n), rad = NS.siste(post, n), rid = NS.id("rad"), lat = NS.lat(() => utvikling(n, false));
      return '<tr data-nokkel="' + esc(n) + '"><th scope="row">' + esc((NS.ind(n) || {}).kort || n) + (NS.del(n)[1] !== "alle" ? "<small>" + esc(NS.variantnavn(NS.del(n)[1])) + "</small>" : "") +
        NS.merketekster(n).map((t) => '<small class="radmerke">' + esc(t) + "</small>").join("") + '</th><td class="ubrutt stabel-aar" data-kol="År">' + esc(per || "") + "</td>" +
        celle("Skolen", rad, n, post.faa ? "<small>" + esc(NS.faaord(n)) + "</small>" : "") +
        (visK ? celle(kNavn, NS.rad(serie(K, n), per), n) : "") + (visF ? celle(fNavn, NS.rad(serie(F, n), per), n) : "") + celle("Landet", NS.rad(serie(L, n), per), n) +
        '<td data-kol="Mot landet">' + esc(NS.nivaaord(post.nv, n)) + '</td><td><button type="button" class="detaljknapp" data-lat="' + lat + '" aria-controls="' + rid + '" aria-expanded="false">Utvikling<span class="sr"> for ' + esc(tallnavn(n)) + "</span></button></td></tr>" +
        '<tr class="detaljrad" id="' + rid + '" hidden><td colspan="' + antallKol + '"><div class="lat__inn mer__inn"></div></td></tr>';
    }).join("");
    return NS.tabellramme(NS.stabeltabell('<table class="tabell tabell--tett"><caption class="sr">' + esc(tittel) + "</caption><thead><tr>" +
      '<th scope="col">Tall</th><th scope="col">År</th><th scope="col" class="h">Skolen</th>' + (visK ? '<th scope="col" class="h">' + esc(NS.stedsnavn("kommune", S.kommune)) + "</th>" : "") +
      (visF ? '<th scope="col" class="h">' + esc(NS.stedsnavn("fylke", S.fylke)) + "</th>" : "") + '<th scope="col" class="h">Landet</th><th scope="col">Mot landet</th><th scope="col"><span class="sr">Mer</span></th></tr></thead><tbody>' +
      rader + "</tbody></table>"), tittel) + NS.cellenote(brukt);
  }
  /* Skoler med elevtall per program, men ingen elever på studieforberedende. */
  function bareYrkesfag() {
    const vgs = elevdeler().filter((x) => x.nivaa === "vgs")[0];
    return !!vgs && (vgs.d.program || []).length > 0 && !S.tall["velever.prog.sfb|alle"];
  }
  /* Innholdet for én gruppe i én del: hovedtallene som kort, det som ikke er publisert som én linje, og resten bak «Vis flere tall». */
  function blokk(grupper, delId, tittel, h) {
    const hoved = [], flere = [];
    grupper.forEach((g) => { const n = NS.nokler(g, delId); n.hoved.forEach((x) => hoved.push(x)); n.flere.forEach((x) => flere.push(x)); });
    const med = hoved.filter((n) => S.tall[n]), uten = hoved.filter((n) => !S.tall[n]), flereMed = flere.filter((n) => S.tall[n]);
    if (!hoved.length && !flereMed.length) return "";
    let ut = (tittel ? "<" + h.gruppe + ' class="delkort__gruppe">' + esc(tittel) + "</" + h.gruppe + ">" : "") + med.map((n) => tallkort(n, h.tall)).join("");
    /* Karakterene i fellesfagene gjelder studieforberedende. En skole som bare har yrkesfag, mangler dem ikke. */
    if (uten.length && delId === "resultat" && grupper.indexOf("vgs") >= 0 && bareYrkesfag() && uten.every((n) => /^vkar\./.test(n)) && !med.some((n) => /^vkar\./.test(n))) {
      ut += '<p class="tallkort__mangler">Karakterer i fellesfagene vises bare for skoler med studieforberedende utdanningsprogram. Denne skolen har bare yrkesfag.</p>';
    } else if (uten.length) ut += '<p class="tallkort__mangler">' + esc(NS.celletekst(null)) + " for denne skolen: " + esc(og(uten.map((n) => tallnavn(n)))) + ".</p>";
    if (!med.length && !uten.length) ut += '<p class="tallkort__mangler">Tallene i denne delen ligger under «Vis flere tall».</p>';
    if (flereMed.length) {
      const navn = "Flere tall" + (tittel ? ", " + tittel.toLowerCase() : "") + ": " + ((M.deler.filter((d) => d.id === delId)[0] || {}).navn || "");
      const lat = NS.lat(() => fleretabell(flereMed, navn));
      ut += '<details class="flere" data-lat="' + lat + '"><summary>Vis flere tall (' + flereMed.length + ')</summary><div class="lat__inn"></div></details>';
    }
    return ut;
  }
  function elevtabeller() {
    return elevdeler().map((x) => {
      const d = x.d, trinn = sorterTrinn(Object.keys(d.trinn || {})), n0 = x.nivaa === "vgs" ? "velever|alle" : "elever|alle";
      const tittel = "Elever " + (elevdeler().length > 1 ? (x.nivaa === "vgs" ? "på videregående" : "i grunnskolen") + " " : "") + "per trinn, " + d.periode;
      let h = "<h4>" + esc(tittel) + "</h4>";
      const tom = !trinn.length && !NS.erTall(d.alle); // elevtallet for siste år er ikke publisert
      if (tom) h += '<p class="dempet">' + esc(NS.celletekst(null)) + ".</p>";
      else h += NS.tabellramme('<table class="tabell tabell--tett"><caption class="sr">' + esc(tittel) + '</caption><thead><tr><th scope="col">Trinn</th><th scope="col" class="h">Elever</th></tr></thead><tbody>' +
        trinn.map((t) => '<tr><th scope="row">' + esc(NS.variantnavn(t)) + '</th><td class="h">' + esc(NS.tall(d.trinn[t], 0)) + "</td></tr>").join("") +
        (NS.erTall(d.alle) ? '<tr class="sumrad"><th scope="row">I alt</th><td class="h">' + esc(NS.tall(d.alle, 0)) + "</td></tr>" : "") + "</tbody></table>", tittel, { smal: true });
      if ((d.program || []).length) {
        const t2 = "Elever per utdanningsprogram, " + d.periode;
        h += "<h4>" + esc(t2) + "</h4>" + NS.tabellramme('<table class="tabell tabell--tett"><caption class="sr">' + esc(t2) + '</caption><thead><tr><th scope="col">Utdanningsprogram</th><th scope="col" class="h">Elever</th></tr></thead><tbody>' +
          d.program.map((p) => '<tr><th scope="row">' + esc(p.navn) + '</th><td class="h">' + esc(NS.tall(p.elever, 0)) + "</td></tr>").join("") + "</tbody></table>", t2, { smal: true });
      }
      if ((d.serie || []).some((r) => NS.erTall(r[1]))) {
        const lat = NS.lat(() => NS.tidsserie({ nokkel: n0, serier: [{ navn: "Skolen", s: d.serie }], tittel: "Elever ved skolen" + (elevdeler().length > 1 ? (x.nivaa === "vgs" ? ", videregående" : ", grunnskolen") : "") }) + NS.forklaringsboks(n0));
        h += '<details class="mer" data-lat="' + lat + '"><summary>Vis utviklingen i elevtallet og kilden</summary><div class="lat__inn mer__inn"></div></details>';
      }
      return '<div class="elevdel">' + h + "</div>";
    }).join("");
  }
  function tallSeksjon() {
    const flere = (S.grupper || []).length > 1;
    const navnGs = harGruppe("vgs") ? "Grunnskolen samlet" : "Hele skolen";
    const blokker = flere
      ? ["b", "u"].filter(harGruppe).map((g) => [[g], NS.gruppenavn(g)]).concat(harGs() ? [[["gs"], navnGs]] : [], harGruppe("vgs") ? [[["vgs"], NS.gruppenavn("vgs")]] : [])
      : [[(S.grupper || []).concat(harGs() ? ["gs"] : []), ""]];
    const h = flere ? { gruppe: "h4", tall: "h5" } : { gruppe: "h4", tall: "h4" };
    const deler = M.deler.map((del) => {
      const inn = blokker.map((b) => blokk(b[0], del.id, b[1], h)).filter(Boolean).join("");
      const elever = del.id === "om" ? elevtabeller() : "";
      return '<div class="del" id="del-' + esc(del.id) + '" data-km="del-' + esc(del.id) + '" data-km-tittel="' + esc(del.navn) + '"><h3>' + esc(del.navn) + "</h3>" +
        (del.ingress ? "<p>" + esc(del.ingress) + "</p>" : "") +
        (elever ? '<div class="delkort delkort--elever">' + elever + "</div>" : "") +
        (inn ? '<div class="delkort">' + inn + "</div>" : elever ? "" : '<p class="dempet" style="margin-top:12px">Denne delen har ingen tall for ' + esc(og((S.grupper || []).map((g) => NS.gruppenavn(g).toLowerCase()))) + ".</p>") + "</div>";
    }).join("");
    return '<section id="tallene" data-km="tallene" data-km-tittel="Tallene hver for seg"><h2>Tallene hver for seg</h2>' +
      "<p>Her står tallene ett for ett. De legges aldri sammen. Ved hvert tall står året. Der kilden oppgir det, står også hvor mange elever eller svar tallet bygger på. Ikke alle tall er fra samme år.</p>" +
      '<div class="tallforklaring">' + NS.strekforklaring() + "</div>" + deler + "</section>";
  }

  /* ================= e. Samme type og størrelse, og skoler i nærheten ================= */
  function likeSeksjon() {
    const grupper = ["b", "u", "vgs"].filter((g) => S.like && S.like[g]);
    const inn = grupper.map((g) => {
      const l = S.like[g], skoler = l.skoler || [];
      return (grupper.length > 1 ? "<h3>" + esc(NS.gruppenavn(g)) + "</h3>" : "") +
        "<p>" + esc(NS.setning(l.regel)) + (NS.erTall(l.antall) ? " Gruppen har " + esc(NS.tall(l.antall, 0)) + " skoler, medregnet denne skolen." : "") + "</p>" +
        (skoler.length ? '<p class="dempet liten" style="margin-top:10px">' + (skoler.length === 1 ? "Skolen i gruppen" : "De " + skoler.length + " skolene i gruppen") + " med elevtall nærmest denne skolen:</p>" +
          '<ul class="skoleliste">' + skoler.map((s) => '<li><div><a href="' + NS.lenke.skole(s[0]) + '">' + esc(s[1]) + "</a><small>" + esc(s[2] || "") + "</small>" + smlKnapp(s[0], s[1]) + "</div>" +
            (NS.erTall(s[3]) ? "<span>" + esc(NS.tall(s[3], 0)) + (s[3] === 1 ? " elev" : " elever") + "</span>" : "") + "</li>").join("") + "</ul>" : "");
    }).join("");
    /* Tall med variant «Hele skolen» i grunnskolen har sin egen gruppe (like.gs i skolefilen, når den finnes). */
    const gs = S.like && S.like.gs, liten = (t) => (t ? t.charAt(0).toLowerCase() + t.slice(1) : "");
    const gsTekst = gs && gs.regel ? '<p class="dempet liten" style="margin-top:14px">Tall som gjelder grunnskolen samlet, sammenlignes med ' + esc(liten(NS.setning(gs.regel))) +
      (NS.erTall(gs.antall) ? " Den gruppen har " + esc(NS.tall(gs.antall, 0)) + " skoler, medregnet denne skolen." : "") + "</p>" : "";
    return '<section id="like" data-km="like" data-km-tittel="Skoler av samme type og størrelse"><h2>Skoler av samme type og størrelse</h2>' +
      (inn || '<p class="dempet">' + esc(NS.celletekst(null)) + ".</p>") + (inn ? gsTekst : "") +
      '<p class="dempet liten" style="margin-top:14px">Eierform er ikke med i regelen. Tallet vi viser for gruppen, er tallet til den midterste skolen. Det har vi regnet ut selv.</p></section>';
  }
  function naerSeksjon() {
    const kommunenavn = {};
    if (K) (K.skoler || []).forEach((s) => (kommunenavn[s.orgnr] = S.kommune.navn));
    if (F) { const k = {}; (F.kommuner || []).forEach((x) => (k[x.nr] = x.navn)); (F.skoler || []).forEach((s) => { if (k[s.kommune]) kommunenavn[s.orgnr] = k[s.kommune]; }); }
    const naer = S.naer || [];
    let inn;
    if (!S.pos) inn = '<p class="dempet">Skolen står uten koordinat i Nasjonalt skoleregister. Derfor kan vi ikke vise skoler i nærheten.</p>';
    else if (!naer.length) inn = '<p class="dempet">Vi har ingen skoler å vise her.</p>';
    else inn = '<p class="dempet liten">Andre skoler med ' + esc(NS.og(["b", "u", "vgs"].filter(harGruppe).map((g) => ({ b: "barnetrinn", u: "ungdomstrinn", vgs: "videregående" }[g]))).replace(" og ", " eller ")) + ' i nærheten. Avstanden er målt i luftlinje.</p><ul class="skoleliste">' +
      naer.map((s) => '<li><div><a href="' + NS.lenke.skole(s[0]) + '">' + esc(s[1]) + '</a><small data-naer="' + esc(s[0]) + '">' + esc(kommunenavn[s[0]] || "") + "</small>" + smlKnapp(s[0], s[1]) + "</div>" +
        (NS.erTall(s[2]) ? "<span>" + esc(NS.tall(s[2], 1)) + " km</span>" : "") + "</li>").join("") + "</ul>";
    return '<section id="naer" data-km="naer" data-km-tittel="Skoler i nærheten"><h2>Skoler i nærheten</h2>' + inn + "</section>";
  }

  /* Skoler i et annet fylke står ikke i kommune- og fylkesfilen. Kommunenavnet deres hentes fra søkelisten,
     og bare når det trengs. Går det ikke, står skolen uten kommune. */
  function fyllNaerKommuner(rot) {
    const tomme = NS.$$("[data-naer]", rot).filter((el) => !el.textContent);
    if (!tomme.length) return;
    NS.sokeindeks().then((ix) => {
      tomme.forEach((el) => { const k = ix.kommune[ix.skolekommune[el.dataset.naer]]; if (k && k.vis) el.textContent = k.vis; });
    }).catch(() => {});
  }

  /* ================= f. Slik leser du tallene ================= */
  function leseSeksjon() {
    const kilder = (M.kilder || []).map((k) => k.navn + (k.utgiver ? " (" + k.utgiver + ")" : "") + (k.hentet ? ", hentet " + NS.dato(k.hentet) : ""));
    return '<section id="lese" data-km="lese" data-km-tittel="Slik leser du tallene"><h2>Slik leser du tallene</h2><ul class="punkter">' +
      "<li>Ved hvert tall står året. Der kilden oppgir det, står også hvor mange elever eller svar tallet bygger på. Ikke alle tall er fra samme år.</li>" +
      "<li>Ordene «Over landet», «Omtrent som landet» og «Under landet» sammenligner skolens tall med landstallet for samme år. De vises bare der usikkerheten er kjent og minst 20 elever eller svar står bak tallet. Ordet sier om tallet er høyere eller lavere enn landets, ikke om det er bra eller dårlig. For tall der lavt er best, står det «Lavere enn landet» og «Høyere enn landet».</li>" +
      "<li>Streken viser hvor åtte av ti skoler med tall ligger, med den midterste skolen som en loddrett strek. Den har vi regnet ut selv av tallene til skolene. Skolen er ikke plassert på streken når færre enn 20 elever eller svar står bak tallet.</li>" +
      "<li>Tallene for kommunen, fylket og landet er Utdanningsdirektoratets egne tall. Tallet for skoler av samme type og størrelse er den midterste skolen i gruppen, og det har vi regnet ut selv.</li>" +
      "<li>«Skjermet» betyr at Utdanningsdirektoratet ikke viser tallet av hensyn til personvern. Et skjermet tall sier ikke noe om skolen. Vi viser aldri antallet bak det.</li>" +
      "<li>Tallene vises hver for seg. Vi lager ingen rangering og ingen plassnummer.</li></ul>" +
      (kilder.length ? '<p class="dempet liten" style="margin-top:14px">Tallene på nettstedet kommer fra: ' + esc(kilder.join("; ")) + ".</p>" : "") +
      '<p style="margin-top:14px"><a class="pil" href="om-tallene.html">Les mer i Om tallene</a></p></section>';
  }

  /* ================= Oppstart ================= */
  function tegn(rot) {
    document.title = S.navn + " – Norske skoler";
    rot.innerHTML = hode() + undermeny() + '<div class="ramme skoleinnhold">' + oversiktSeksjon() + bidragSeksjon() + tallSeksjon() + likeSeksjon() + naerSeksjon() + leseSeksjon() + "</div>";
    fyllNaerKommuner(rot);
    /* Innholdet finnes først nå, så et anker i adressen («#del-miljo») må følges på nytt. */
    const maal = location.hash.length > 1 ? document.getElementById(location.hash.slice(1)) : null;
    if (maal) maal.scrollIntoView({ block: "start", behavior: "instant" });
    NS.tegnet();
  }
  /* Kommune-, fylkes- og landsfilen hører til skolen. Mangler en av dem, er det en feil i dataene, ikke en ukjent skole. */
  const stotte = (p) => p.catch((f) => { const e = new Error(f && f.message ? f.message : "Fikk ikke hentet en datafil"); e.status = 0; throw e; });

  NS.side(function (meta) {
    M = meta;
    const rot = document.getElementById("skole"), id = NS.param("id");
    if (!id) {
      NS.melding(rot, { tittel: "Hvilken skole leter du etter?", tekst: "Adressen mangler nummeret til skolen. Søk etter skolen, kommunen eller fylket her." });
      return null;
    }
    NS.laster(rot, "Henter tallene for skolen …");
    return NS.hentSkole(id).then((skole) => {
      S = skole;
      return Promise.all([
        skole.kommune ? stotte(NS.hentKommune(skole.kommune.nr)) : null,
        skole.fylke ? stotte(NS.hentFylke(skole.fylke.nr)) : null,
        stotte(NS.hentLand())
      ]);
    }).then((filer) => { K = filer[0]; F = filer[1]; L = filer[2]; tegn(rot); })
      .catch((f) => NS.feil(rot, f, "skolen"));
  });
})();
