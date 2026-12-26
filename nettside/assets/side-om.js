/* Om tallene: fyller inn det som kommer fra meta.json.
   Teksten om hvem som står bak, kildene, metoden og forbeholdene står i om-tallene.html og kan leses uten tall.
   Herfra kommer: dato, eiertekst, kildetabellen, hvilke tall som får nivåord, periodene for skolebidrag,
   antall skoler, forbeholdene for enkeltår og listen over hvert tall (forklaring, kilde og forbehold).
   Ingenting regnes ut her. Tall og tekster vises slik de står i meta.json. */
(function () {
  "use strict";
  const NS = window.NS;
  if (!NS) return;
  const esc = NS.esc;
  const sett = (navn, fn) => NS.$$('[data-om="' + navn + '"]').forEach(fn);
  const liste = (l) => "<ul>" + l.map((x) => "<li>" + x + "</li>").join("") + "</ul>";
  const unike = (l) => l.filter((x, i) => l.indexOf(x) === i);
  const litenForbokstav = (t) => (t ? t.charAt(0).toLowerCase() + t.slice(1) : "");

  /* Det vi bruker hver kilde til, og lisensen. Teksten følger docs/beslutninger.md punkt 2. Nøkkelen er meta.kilder[].id. */
  const KILDEBRUK = {
    nsr: ["Hvilke skoler som finnes, med navn, sted, eier og nettadresse.", "NLOD"],
    eu: ["Tallene fra Elevundersøkelsen.", "NLOD"],
    sb: ["Alle andre tall om skolene: elevtall, nasjonale prøver, karakterer, fravær, gjennomføring, lærere og skolebidrag.", "NLOD"],
    kommuner: ["Kommuner og fylker, og hvilke kommuner som regnes som sammenlignbare (KOSTRA-gruppene).", "CC BY 4.0, © Kartverket. Opplysningene fra Utdanningsdirektoratet: NLOD"]
  };
  const NIVAAREGEL = { snitt: "Elevundersøkelsen, svar på en skala fra 1 til 5", intervall: "Nasjonale prøver", andel: "Andeler i prosent" };
  const NIVAAREKKE = ["snitt", "intervall", "andel"];
  const GRUPPER = ["b", "u", "vgs", "gs"];

  /* ---- Kildene ----
     Én rute per kilde, så alt kan leses på en smal skjerm uten å rulle sidelengs. */
  function kildeliste(M) {
    const rad = (dt, dd) => (dd ? "<div><dt>" + esc(dt) + "</dt><dd>" + esc(dd) + "</dd></div>" : "");
    const poster = (M.kilder || []).map((k) => {
      const b = KILDEBRUK[k.id] || ["", ""];
      return '<li class="om-kilde"><p class="om-kilde__navn">' + esc(k.navn || "") + "</p><dl>" +
        rad("Utgiver", k.utgiver) + rad("Brukes til", b[0]) + rad("Hentet", NS.dato(k.hentet)) + rad("Lisens", b[1]) + "</dl>" +
        (k.versjon ? '<details class="mer"><summary>Vis tekniske opplysninger<span class="sr"> om ' + esc(k.navn || "") + "</span></summary><dl>" + rad("Kildens versjonsmerke", k.versjon) + "</dl></details>" : "") +
        "</li>";
    }).join("");
    return poster ? '<ul class="om-kildeliste">' + poster + "</ul>" : "";
  }

  /* ---- Hvilke tall som får ord som «Over landet» ---- */
  function nivaaliste(M) {
    const ind = M.ind || {}, etter = {};
    Object.keys(ind).forEach((k) => { const r = ind[k].nivaa; if (r) (etter[r] = etter[r] || []).push(k); });
    const regler = NIVAAREKKE.filter((r) => etter[r]).concat(Object.keys(etter).filter((r) => NIVAAREKKE.indexOf(r) < 0));
    if (!regler.length) return "";
    const lav = [];
    regler.forEach((r) => etter[r].forEach((k) => { if (ind[k].lavBedre) lav.push(ind[k].kort || k); }));
    return "<p>Disse tallene får et slikt ord:</p>" + liste(regler.map((r) =>
      "<strong>" + esc(NIVAAREGEL[r] || r) + ":</strong> " + esc(NS.og(unike(etter[r].map((k) => ind[k].kort || k)))) + ".")) +
      (lav.length ? "<p>For " + esc(NS.og(unike(lav).map(litenForbokstav))) + " er lavt tall best. Der står det «Lavere enn landet» og «Høyere enn landet».</p>" : "");
  }

  /* ---- Periodene for skolebidrag ----
     Perioder som følger rett etter hverandre, skrives som «2014+2015 til 2018+2019». */
  function periodestrekk(perioder) {
    const strekk = [];
    perioder.forEach((p) => {
      const aar = parseInt(p, 10), siste = strekk[strekk.length - 1];
      if (siste && isFinite(aar) && siste.aar + 1 === aar) { siste.til = p; siste.aar = aar; }
      else strekk.push({ fra: p, til: p, aar: aar });
    });
    return strekk.map((s) => (s.fra === s.til ? s.fra : s.fra + " til " + s.til));
  }
  function bidragperioder(M) {
    const b = M.bidrag || {}, per = b.perioder || {}, trinn = Object.keys(per);
    if (!trinn.length) return "";
    let alle = [];
    trinn.forEach((t) => { alle = alle.concat(per[t] || []); });
    alle = unike(alle).sort();
    return "<p>Periodene vi har skolebidrag for:</p>" + liste(trinn.map((t) => {
      const mangler = alle.filter((p) => (per[t] || []).indexOf(p) < 0), siste = (b.siste || {})[t];
      return "<strong>" + esc(NS.variantnavn(t)) + ":</strong> " + esc(NS.og(periodestrekk(per[t] || []))) + "." +
        (mangler.length ? " Mangler: " + esc(NS.og(mangler)) + "." : "") + (siste ? " Siste periode er " + esc(siste) + "." : "");
    }));
  }

  /* ---- Antall skoler med side ---- */
  function antalltekst(M) {
    const a = M.antall || {};
    if (!NS.erTall(a.skoler)) return "";
    const deler = ["b", "u", "vgs"].filter((g) => NS.erTall(a[g])).map((g) => NS.tall(a[g], 0) + " " + NS.gruppeflertall(g));
    return "Nettstedet har side for " + NS.tall(a.skoler, 0) + " skoler" + (deler.length ? ": " + NS.og(deler) + ". En skole med både barnetrinn og ungdomstrinn er talt med begge steder." : ".");
  }

  /* ---- Forbehold for enkeltår, samlet fra alle tallene ----
     Bare år som faktisk vises for tallet, er med. Like tekster slås sammen. */
  function aarMedTall(def) {
    const per = def.perioder || {};
    let alle = [];
    Object.keys(per).forEach((v) => { alle = alle.concat(per[v] || []); });
    return unike(alle);
  }
  function aarsforbehold(def) {
    const vist = aarMedTall(def), af = def.aarForbehold || {};
    return Object.keys(af).filter((p) => vist.indexOf(p) >= 0).sort().map((p) => [p, [].concat(af[p]).join(" ")]);
  }
  function bruddliste(M) {
    const ind = M.ind || {}, etter = {}, rekke = [];
    Object.keys(ind).forEach((k) => aarsforbehold(ind[k]).forEach((x) => {
      if (!etter[x[1]]) { etter[x[1]] = { aar: [], tall: [] }; rekke.push(x[1]); }
      etter[x[1]].aar.push(x[0]); etter[x[1]].tall.push(ind[k].kort || k);
    }));
    if (!rekke.length) return "";
    const poster = rekke.map((t) => ({ tekst: t, aar: unike(etter[t].aar).sort(), tall: unike(etter[t].tall) }))
      .sort((x, y) => (x.aar[0] < y.aar[0] ? -1 : x.aar[0] > y.aar[0] ? 1 : 0));
    return '<details class="flere om-brudd"><summary>Vis forbeholdene for enkeltår slik de står ved tallene (' + poster.length + ")</summary>" +
      '<ul class="om-bruddliste">' + poster.map((p) =>
        '<li><p class="om-bruddliste__hode"><strong>' + esc(NS.og(p.aar)) + ":</strong> " + esc(NS.og(p.tall)) + "</p><p>" + esc(NS.setning(p.tekst)) + "</p></li>").join("") +
      "</ul></details>";
  }

  /* ---- Hvert tall: forklaring, kilde og forbehold ---- */
  /* Variantene i samme rekkefølge som i meta.variantnavn: trinnene først, så trinngruppene og Vg1–Vg3. */
  function etterVariant(a, b) {
    const rekke = Object.keys((NS.M && NS.M.variantnavn) || {});
    const i = rekke.indexOf(a), j = rekke.indexOf(b);
    return (i < 0 ? rekke.length : i) - (j < 0 ? rekke.length : j);
  }
  function visesFor(def) {
    const vis = def.vis || {};
    return GRUPPER.concat(Object.keys(vis).filter((g) => GRUPPER.indexOf(g) < 0)).filter((g) => vis[g]).map((g) => {
      const v = vis[g], varianter = unike((v.hoved || []).concat(v.inntak || [], v.flere || [])).sort(etterVariant);
      if (!varianter.length) return "";
      const bareAlle = varianter.length === 1 && varianter[0] === "alle";
      return esc(NS.storForbokstav(NS.gruppeflertall(g))) + (bareAlle ? "" : ": " + esc(NS.og(varianter.map((x) => NS.variantnavn(x)))));
    }).filter(Boolean);
  }
  function gruppelapper(def) {
    const vis = def.vis || {};
    const g = GRUPPER.filter((x) => vis[x]).map((x) => NS.gruppenavn(x));
    return g.length ? '<span class="om-tall__for">' + esc(g.join(", ")) + "</span>" : "";
  }
  function aarstekst(def) {
    const per = def.perioder || {}, etter = {}, rekke = [];
    Object.keys(per).forEach((v) => {
      const t = (per[v] || []).join(", ");
      if (!t) return;
      if (!etter[t]) { etter[t] = []; rekke.push(t); }
      etter[t].push(v);
    });
    if (!rekke.length) return [];
    if (rekke.length === 1) return [esc(rekke[0])];
    return rekke.map((t) => esc(NS.og(etter[t].sort(etterVariant).map((v) => NS.variantnavn(v)))) + ": " + esc(t));
  }
  function tallboks(M, nokkel) {
    const def = M.ind[nokkel], merker = M.merker || {};
    const rad = (dt, dd) => (dd ? "<div><dt>" + esc(dt) + "</dt><dd>" + dd + "</dd></div>" : "");
    const merk = (def.merke || []).map((k) => merker[k]).filter(Boolean);
    /* Sluttet og overgang får de samme merkene som ved tallet på skolesiden (NS.merketekster). */
    NS.merketekster(nokkel).forEach((t) => { if (merk.indexOf(t) < 0) merk.push(t); });
    const harInntak = Object.keys(def.vis || {}).some((g) => ((def.vis[g] || {}).inntak || []).length);
    if (harInntak && merker.inntak && (def.merke || []).indexOf("inntak") < 0) merk.push(merker.inntak);
    const forbehold = unike(merk.concat(def.forbehold || []));
    const aar = aarsforbehold(def), vises = visesFor(def), perioder = aarstekst(def);
    const nivaa = def.nivaa
      ? "Ja, etter regelen for " + esc(litenForbokstav(NIVAAREGEL[def.nivaa] || def.nivaa)) + ". " + (def.lavBedre ? "Lavt tall er best, så ordene er «Lavere enn landet», «Omtrent som landet» og «Høyere enn landet». " : "") + '<a href="#nivaa">Se regelen</a>'
      : "Nei. Tallet vises uten ord for nivå mot landet.";
    return '<dl class="forklaringsboks om-tallboks">' +
      rad("Hva viser tallet?", esc(def.forklaring || "") +
        (def.navn && def.navn !== def.kort ? ' <span class="dempet">Navn i kilden: ' + esc(def.navn) + ".</span>" : "") +
        (def.enhet ? ' <span class="dempet">Måleenhet: ' + esc(def.enhet) + ".</span>" : "")) +
      rad("Vises for", vises.length ? liste(vises) : "") +
      rad("År med tall", perioder.length ? (perioder.length === 1 ? perioder[0] : liste(perioder)) : "") +
      rad("Høyt eller lavt", def.lavBedre === true ? esc(NS.LAVBEDRE) : "") +
      rad("Antallet ved tallet", def.nBetyr ? esc(def.nBetyr) : "") +
      rad("Ord for nivå mot landet", nivaa) +
      rad("Forbehold", forbehold.length ? liste(forbehold.map(esc)) : "") +
      rad("Forbehold for enkeltår", aar.length ? liste(aar.map((x) => esc(x[0] + ": " + x[1]))) : "") +
      rad("Kilde", esc(NS.setning(def.kilde || ""))) +
      "</dl>";
  }
  const ankerId = (nokkel) => "tall-" + String(nokkel).replace(/[^a-zA-Z0-9_-]/g, "-");
  function talliste(M) {
    const ind = M.ind || {}, nokler = Object.keys(ind), deler = (M.deler || []).slice();
    nokler.forEach((k) => { if (!deler.some((d) => d.id === ind[k].del)) deler.push({ id: ind[k].del, navn: ind[k].del || "Andre tall", ingress: "" }); });
    return deler.map((d) => {
      const mine = nokler.filter((k) => ind[k].del === d.id);
      if (!mine.length) return "";
      return '<h3 id="' + esc(ankerId("del-" + d.id)) + '">' + esc(d.navn) + ' <span class="om-antall">' + mine.length + " tall</span></h3>" +
        (d.ingress ? "<p>" + esc(d.ingress) + "</p>" : "") +
        '<div class="om-talliste">' + mine.map((k) =>
          '<details class="flere om-tall" id="' + esc(ankerId(k)) + '" data-lat="' + NS.lat(() => tallboks(M, k)) + '"><summary><span class="om-tall__navn">' + esc(ind[k].kort || k) + "</span>" +
          gruppelapper(ind[k]) + '</summary><div class="lat__inn"></div></details>').join("") + "</div>";
    }).join("");
  }

  /* Innhold som settes inn, flytter resten av siden. Når siden er tegnet, går vi derfor til ankeret i adressen på nytt.
     Peker ankeret på et tall, åpnes det. Ved senere klikk på en lenke ruller nettleseren selv. */
  function tilAnker(rull) {
    let id = "";
    try { id = decodeURIComponent(location.hash.slice(1)); } catch (e) { id = ""; }
    const el = id ? document.getElementById(id) : null;
    if (!el) return;
    if (el.tagName === "DETAILS") el.open = true;
    if (rull) el.scrollIntoView({ behavior: "instant", block: "start" });
  }

  NS.side(function (M) {
    const dato = NS.dato(M.hentet);
    sett("eier", (el) => { if (M.eier && M.eier.bunntekst) el.textContent = M.eier.bunntekst; });
    sett("skoletekst", (el) => { if (M.eier && M.eier.skoletekst) el.textContent = M.eier.skoletekst; });
    sett("hentet", (el) => { if (dato) el.textContent = " " + dato; });
    sett("kilder", (el) => { el.innerHTML = kildeliste(M); });
    sett("nivaaliste", (el) => { el.innerHTML = nivaaliste(M); });
    sett("bidragperioder", (el) => { el.innerHTML = bidragperioder(M); });
    sett("bidragkilde", (el) => { const k = (M.bidrag || {}).kilde; if (k) el.textContent = "Kilde: " + NS.setning(k); else el.hidden = true; });
    sett("antall", (el) => { const t = antalltekst(M); if (t) el.textContent = t; else el.hidden = true; });
    sett("elevtallaar", (el) => {
      const gs = ((M.ind || {}).elever || {}).siste, vgs = ((M.ind || {}).velever || {}).siste;
      const d = [];
      if (gs && gs.alle) d.push(gs.alle + " for grunnskoler");
      if (vgs && vgs.alle) d.push(vgs.alle + " for videregående skoler");
      if (d.length) el.textContent = " (" + NS.og(d) + ")";
    });
    sett("bruddtabell", (el) => { el.innerHTML = bruddliste(M); });
    sett("tall", (el) => { el.innerHTML = talliste(M); });
    Object.keys(M.celletekst || {}).forEach((k) => sett("celle-" + k, (el) => { el.textContent = M.celletekst[k]; }));
    window.addEventListener("hashchange", () => tilAnker(false));
    setTimeout(() => tilAnker(true), 0);
    NS.tegnet();
  });
})();
