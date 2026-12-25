/* Sidene som tegnes fra eksempeldataene: skoleside, lister, sammenlign og kommuneside. */
(function () {
  "use strict";
  const NS = window.NS, $ = NS.$, $$ = NS.$$, esc = NS.esc;
  const AAR = NS.AAR[4];
  const FARGER = ["var(--serie-1)", "var(--serie-2)", "var(--serie-3)"];

  const retning = (o) => (o.kode === "ingen" ? "" : '<span class="retning retning--' + o.kode + '" aria-hidden="true">' + o.tegn + "</span>");
  const forklaring = (medKommune, medCi) =>
    '<div class="forklaring" aria-hidden="true"><span><i class="fk-prikk"></i>Skolen</span>' + (medCi ? '<span><i class="fk-ci"></i>Usikkerhet</span>' : "") +
    (medKommune ? '<span><i class="fk-ruter"></i>Kommunen</span>' : "") + '<span><i class="fk-strek"></i>' + (medCi ? "Forventet" : "Landet") + '</span><span><i class="fk-spenn"></i>De fleste skoler (åtte av ti)</span></div>';
  // Kildelinje. «nokkel» er et tall i delen; perioden og publiseringsdatoen hentes fra det, ikke fra en felles dato.
  const kilde = (tekst, nokkel, anker, tillegg) => { const p = NS.periode(nokkel); return '<p class="kilde"><span>Kilde: ' + tekst + ". Gjelder " + p.periode + (tillegg ? ". " + tillegg : "") + ".</span><span>Publisert av kilden " + p.hentet + '.</span><a href="om-tallene.html#' + (anker || "kilder") + '">Om tallene</a></p>'; };

  function indrad(s, k, under) {
    const d = NS.IND[k];
    if (s.v[k] == null) return "";
    const navn = '<div class="ind__navn"><button type="button" data-forklar="' + k + '">' + esc(d.navn) + "</button>" + (under ? "<small>" + under + "</small>" : "") + "</div>";
    if (!NS.harTall(s, k)) return '<div class="ind">' + navn + '<div class="ind__skala"><span class="lapp lapp--usikker">For få elever til å vise tall</span></div><div class="ind__verdi">–</div></div>';
    const kom = NS.kommunesnitt(s.kommune, s.slag, k);
    return '<div class="ind">' + navn + '<div class="ind__skala">' + NS.skala({ def: d, prikker: [{ v: s.v[k], navn: s.navn }], kommune: kom, kommunenavn: s.kommunenavn + " kommune", ci: s.bidrag[k] }) +
      '</div><div class="ind__verdi">' + NS.verdi(s, k) + "<small>" + d.enhet + "</small></div></div>";
  }
  function trendkort(s, k, tittel) {
    const d = NS.IND[k];
    if (!NS.harTall(s, k)) return "";
    return '<div class="diagramkort"><h4>' + esc(tittel || d.navn) + '</h4><p class="undertittel">Fem siste skoleår, ' + d.enhet + "</p>" +
      NS.trend({ def: d, aar: NS.AAR, serier: [{ navn: s.navn, kort: "Skolen", data: s.hist[k], farge: "#1B4B8F" }, { navn: "Landet", data: NS.landhist(k), farge: "#5D6A7C", stiplet: true }] }) + "</div>";
  }
  function nokkel(s, k, navn) {
    const d = NS.IND[k];
    if (s.v[k] == null) return "";
    if (!NS.harTall(s, k)) return '<div class="nokkel"><span class="nokkel__navn">' + esc(navn || d.navn) + '</span><span class="nokkel__verdi">–</span><span class="nokkel__sml">For få elever til å vise tall</span></div>';
    let under;
    if (s.bidrag[k]) { const b = NS.bidragtekst(s.bidrag[k]); under = retning({ kode: b.kode, tegn: b.kode === "over" ? "↑" : b.kode === "under" ? "↓" : "=" }) + b.kort; }
    else if (d.noytral) under = "Landet: " + NS.tall(d.land, d.des);
    else { const o = NS.sml(s, k); under = retning(o) + o.tekst + " (" + NS.tall(d.land, d.des) + ")"; }
    return '<div class="nokkel"><span class="nokkel__navn">' + esc(navn || d.navn) + '</span><span class="nokkel__verdi">' + NS.verdi(s, k) + "<small>" + (d.enhet === "snitt" ? "" : d.enhet) + '</small></span><span class="nokkel__sml">' + under + "</span>" + plasslinje(s, k) + "</div>";
  }

  /* ===================== Plassering: slik ligger skolen an ===================== */
  const PLASSTALL = { vgs: ["standpunkt", "eksamen", "sluttet", "fravaer", "trivsel", "stotte"], u: ["gsp", "np8les", "np8reg", "trivsel", "stotte"], b: ["np5les", "np5reg", "trivsel", "stotte"] };
  // Etikettene beskriver tallet, ikke skolen. Indeksen er femdelen, fra de laveste tallene (0) til de høyeste (4).
  const FEMDEL = ["blant de 20 % laveste", "blant de 40 % laveste", "rundt midten", "blant de 40 % høyeste", "blant de 20 % høyeste"];
  const stor = (t) => t.charAt(0).toUpperCase() + t.slice(1);
  const spor = (pos) => '<span class="plasspor" aria-hidden="true"><i style="left:' + Math.round(Math.max(0.03, Math.min(0.97, pos)) * 100) + '%"></i></span>';
  function plassniva(p, d, navnFlertall, s, k) {
    if (p.type === "eneste") return "<span>Eneste skole med dette tallet i " + esc(p.navn) + ".</span>";
    if (p.type === "faa") return "<span>" + stor(tallord(p.n)) + " " + navnFlertall + " i " + esc(p.navn) + " har tallet. Det er for få til å gi plass, så vi viser dem side om side:</span>" +
      '<ul class="plassliste">' + p.skoler.map((x) => "<li" + (x.id === s.id ? ' class="denne"' : "") + ">" + (x.id === s.id ? esc(x.navn) : '<a href="skole.html?id=' + x.id + '">' + esc(x.navn) + "</a>") + " <b>" + NS.tall(NS.snitt3(x, k), d.des) + "</b></li>").join("") + "</ul>";
    return "<span><b>" + (p.delt ? "Delt nr. " : "Nr. ") + p.plass + " av " + p.n + "</b> " + navnFlertall + " i " + esc(p.navn) + (d.lavBedre ? " (lavest er nr. 1)" : "") + ".</span>" + spor(p.pos) +
      '<small>De tre siste periodene: nr. ' + p.historikk.slice(0, 2).join(", ") + " og " + p.historikk[2] + ".</small>";
  }
  const tallord = (n) => ["null", "én", "to", "tre", "fire", "fem", "seks"][n] || String(n);
  function plasskort(s, k, eier, apen) {
    const d = NS.IND[k], p = NS.plassering(s, k, eier);
    if (!p) return NS.harTall(s, k) || s.v[k] == null ? "" : '<div class="plasskort plasskort--note"><div class="plasskort__hode"><h3>' + esc(d.navn) + '</h3><span class="lapp lapp--usikker">Ingen plassering</span></div><p>For få elever til at tallet kan vises. Da gir vi heller ingen plassering.</p></div>';
    const fl = NS.GRUPPENAVN[p.gruppe][1], lik = p.lignende;
    const rad = (navn, innhold) => '<div class="plassrad"><dt>' + navn + "</dt><dd>" + innhold + "</dd></div>";
    // Kortversjonen som står i den lukkede raden: nærmeste nivå med plass, og landet.
    const n = p.kommune.type === "plass" ? p.kommune : p.fylke.type === "plass" ? p.fylke : null;
    const kort = (n ? (n.delt ? "Delt nr. " : "Nr. ") + n.plass + " av " + n.n + " i " + esc(n.navn) + " · " : "") + stor(FEMDEL[p.land.femdel]) + " i landet";
    return '<details class="plasskort"' + (apen ? " open" : "") + '><summary><span class="plasskort__navn">' + esc(d.navn) + '</span><span class="plasskort__verdi">' + NS.tall(p.verdi, d.des) + '</span><span class="plasskort__kort">' + kort + "</span></summary>" +
      '<p class="plasskort__om">' + (d.enhet === "snitt" ? "Snitt" : stor(d.enhet) + ", snitt") + " av de tre siste årene. Siste år: " + NS.tall(p.siste, d.des) + '. <button type="button" class="lenkeknapp" data-forklar="' + k + '">Hva betyr tallet?</button></p>' +
      '<dl class="plassrader">' +
      rad("I kommunen", plassniva(p.kommune, d, fl, s, k)) +
      rad("I fylket", plassniva(p.fylke, d, fl, s, k)) +
      rad("I landet", "<span><b>" + stor(FEMDEL[p.land.femdel]) + "</b> av om lag " + NS.tall(p.land.n) + " " + fl + (d.lavBedre ? ". Lavt tall er best her" : "") + ".</span>" + spor(p.land.pos)) +
      rad("Skoler som ligner", lik ? "<span><b>" + (d.lavBedre ? "Lavere enn " + lik.lavereEnn : "Høyere enn " + lik.hoyereEnn) + " av de " + lik.n + "</b> skolene som ligner mest.</span>" + '<small><a href="sammenlign.html?s=' + s.id + "," + lik.skoler.slice(0, 2).map((x) => x.id).join(",") + '">Se skolene side om side</a></small>' : "<span>For få skoler som ligner har dette tallet.</span>") +
      '</dl><p class="plasskort__lenker"><a href="lister.html?slag=' + s.slag + "&ind=" + k + "&fylke=" + encodeURIComponent(s.fylke) + '">Hele listen for ' + esc(s.fylke) + '</a><a href="lister.html?slag=' + s.slag + "&ind=" + k + "&fylke=k:" + s.kommune + '">Listen for ' + esc(s.kommunenavn) + "</a></p></details>";
  }
  function plasseringHtml(s, eier) {
    const vgs = s.slag === "vgs";
    // Det første tallet står åpent, resten åpnes med ett trykk.
    const rekke = (liste) => liste.map((k, i) => plasskort(s, k, eier, i === 0)).join("");
    let h = "";
    if (vgs) h += rekke(PLASSTALL.vgs);
    else {
      if (s.harU) h += (s.harB ? '<h3 class="plassgruppe">Ungdomstrinnet</h3>' : "") + rekke(PLASSTALL.u);
      if (s.harB) h += s.harU ? '<h3 class="plassgruppe">Barnetrinnet</h3>' + PLASSTALL.b.slice(0, 2).map((k) => plasskort(s, k, eier, false)).join("") : rekke(PLASSTALL.b);
    }
    if (!h) h = '<div class="infoboks">Skolen har for få elever til at vi kan gi plassering på noen av tallene.</div>';
    // Skolens bidrag: aldri plass, bare tre grupper.
    if (!vgs) {
      const bk = s.harU ? "bidragU" : "bidragB", b = s.bidrag[bk];
      if (s.ikkePublisert[bk]) h += '<div class="plasskort plasskort--note"><div class="plasskort__hode"><h3>Skolens bidrag</h3><span class="lapp lapp--usikker">Finnes ikke for private skoler</span></div><p>Plasseringene over er derfor ikke justert for hvem som går på skolen. Høye resultater kan like gjerne skyldes elevgrunnlaget som undervisningen.</p></div>';
      else if (b && NS.harTall(s, bk)) { const t = NS.bidragtekst(b), f = NS.bidragfordeling(s, bk);
        h += '<div class="plasskort plasskort--note"><div class="plasskort__hode"><h3><button type="button" data-forklar="' + bk + '">Skolens bidrag</button></h3><span class="lapp lapp--' + t.kode + '">' + t.kort + "</span></div><p>" + t.lang + " Anslaget er " + NS.tall(b.est, 1, true) + ", med usikkerhet fra " + NS.tall(b.lo, 1, true) + " til " + NS.tall(b.hi, 1, true) + ". <strong>Skoler kan ikke rangeres på dette tallet</strong>, så vi viser bare gruppen. I " + esc(s.fylke) + " ligger " + f.over + " av " + f.n + " skoler over forventet, " + f.lik + " som forventet og " + f.under + ' under.</p><p class="plasskort__lenker"><a href="#bidrag">Mer om skolens bidrag</a></p></div>'; }
    } else h += '<div class="plasskort plasskort--note"><div class="plasskort__hode"><h3>Skolens bidrag</h3><span class="lapp lapp--usikker">Finnes ikke for videregående</span></div><p>Plasseringene over er ikke justert for hvem som går på skolen. Karakterer følger i stor grad inntakspoengene, så se dem sammen med <a href="#tilbud">poenggrensene</a>.' + (s.eier === "priv" ? " Private skoler har eget inntak, og elevgrunnlaget er ikke kjent fra offentlige kilder." : "") + "</p></div>";
    return h;
  }
  // Én linje under nøkkeltallene i «Kort fortalt»: plass i kommunen når den finnes, ellers i fylket.
  function plasslinje(s, k) {
    const p = NS.plassering(s, k); if (!p) return "";
    const n = p.kommune.type === "plass" ? p.kommune : p.fylke.type === "plass" ? p.fylke : null;
    return n ? '<a class="nokkel__plass" href="#plassering">' + (n.delt ? "Delt nr. " : "Nr. ") + n.plass + " av " + n.n + " i " + esc(n.navn) + "</a>" : "";
  }

  /* ===================== Skoleside ===================== */
  function visSkole() {
    const rot = $("#skole"); if (!rot) return;
    const s = NS.skole(NS.param("id")) || NS.skole("tindvik-vgs");
    const vgs = s.slag === "vgs";
    document.title = s.navn + " – Norske skoler (utkast)";
    const bk = vgs ? null : s.harU ? "bidragU" : "bidragB";
    const fagk = vgs ? "standpunkt" : s.harU ? "gsp" : "np5les";
    // Skoler i nærheten: først samme skoleslag (og for grunnskoler: skoler med overlappende trinn), så resten.
    const iKommunen = NS.SKOLER.filter((x) => x.kommune === s.kommune && x.id !== s.id);
    const nar = (x) => (x.slag !== s.slag ? 2 : s.slag === "vgs" || (x.harB && s.harB) || (x.harU && s.harU) ? 0 : 1);
    const naboer = iKommunen.slice().sort((a, b) => nar(a) - nar(b)).slice(0, 5);
    const ukjent = NS.param("id") && !NS.skole(NS.param("id"));
    const like = NS.lignende(s, 4);

    // Kort fortalt
    const t = NS.sml(s, "trivsel");
    let lede = { over: "Elevene sier at de trives bedre enn snittet for landet.", lik: "Elevene sier at de trives omtrent som elever i resten av landet.", under: "Elevene sier at de trives noe dårligere enn snittet for landet." }[t.kode] + " ";
    if (vgs) lede += "Standpunktkarakterene i fellesfagene var " + NS.verdi(s, "standpunkt") + " i snitt, mot " + NS.tall(NS.IND.standpunkt.land, 1) + " i landet. " + NS.verdi(s, "sluttet") + " prosent av elevene sluttet i løpet av skoleåret (landet: " + NS.tall(NS.IND.sluttet.land, 1) + ").";
    else if (s.harU) lede += "Avgangselevene hadde " + NS.verdi(s, "gsp") + " grunnskolepoeng i snitt, mot " + NS.tall(NS.IND.gsp.land, 1) + " i landet. ";
    else lede += NS.harTall(s, "np5les") ? "På nasjonal prøve i lesing på 5. trinn fikk elevene " + NS.verdi(s, "np5les") + " skalapoeng, mot " + NS.tall(NS.IND.np5les.land, 0) + " i landet. " : "Skolen har for få elever til at resultatene fra nasjonale prøver kan vises. ";
    if (bk && NS.harTall(s, bk)) lede += NS.bidragtekst(s.bidrag[bk]).lang;

    let h = (ukjent ? '<div class="ramme" style="padding-top:20px"><div class="infoboks infoboks--obs"><strong>Vi fant ikke skolen du lette etter.</strong> Adressen kan være feil. Under vises en annen skole som eksempel. <a href="forside.html#sok">Søk etter skolen</a></div></div>' : "") +
      '<div class="skolehode" data-km="skole-hode" data-km-tittel="Toppen av skolesiden"><div class="ramme">' +
      '<ol class="brodsmuler"><li><a href="forside.html">Forside</a></li><li><a href="kommune.html?id=' + s.kommune + '">' + s.fylke + '</a></li><li><a href="kommune.html?id=' + s.kommune + '">' + s.kommunenavn + "</a></li><li>" + esc(s.navn) + "</li></ol>" +
      '<div class="skolehode__rad"><div><h1>' + esc(s.navn) + '</h1><div class="skolehode__fakta"><span class="lapp lapp--merke">' + NS.slagtekst(s) + '</span><span class="lapp">' + NS.eiertekst(s) + '</span><span class="lapp">' + NS.tall(s.elever) + ' elever</span><span class="lapp">' + s.trinn + '</span><span class="lapp">' + s.maalform + "</span></div>" +
      '<p class="skolehode__adresse"><span>' + esc(s.adresse) + '</span><a href="#om">' + esc(s.nettsted) + "</a></p></div>" +
      '<div class="skolehode__handling"><a class="knapp knapp--primar" href="sammenlign.html?s=' + s.id + "," + like.slice(0, 2).map((x) => x.id).join(",") + '">Sammenlign</a><button class="knapp knapp--sekundar" type="button">Del</button><button class="knapp knapp--sekundar" type="button" onclick="window.print()">Skriv ut</button></div></div>' +
      "</div></div>";
    const anker = [["kort", "Kort fortalt"], ["plassering", "Slik ligger skolen an"], ["elevene", "Elevenes stemme"], ["resultater", "Faglige resultater"], ["bidrag", "Skolens bidrag"]].concat(vgs ? [["tilbud", "Tilbud og poenggrenser"]] : []).concat([["om", "Om skolen"], ["kilder", "Om tallene"]]);
    h += '<div class="undermeny-feste"><div class="ramme"><nav class="undermeny" aria-label="Innhold på siden">' + anker.map((a, i) => '<a href="#' + a[0] + '"' + (i ? "" : ' class="aktiv"') + ">" + a[1] + "</a>").join("") + "</nav></div></div>";

    h += '<div class="ramme profil"><div class="profil__hoved">';

    // 1 Kort fortalt
    h += '<section id="kort" data-km="skole-kort" data-km-tittel="Kort fortalt"><div class="kortfortalt"><span class="overlinje">Kort fortalt · skoleåret ' + AAR + '</span><p class="lede" style="margin-top:8px">' + lede + "</p>" +
      '<div class="nokkelrad">' + nokkel(s, "trivsel") + nokkel(s, fagk) + (vgs ? nokkel(s, "sluttet", "Sluttet underveis") + nokkel(s, "fravaer") : (s.ikkePublisert[bk] ? '<div class="nokkel"><span class="nokkel__navn">Skolens bidrag</span><span class="nokkel__verdi">–</span><span class="nokkel__sml">Publiseres ikke for private skoler</span></div>' : nokkel(s, bk, "Skolens bidrag")) + nokkel(s, "laerertett")) + "</div>" +
      '<p class="mikro" style="margin-top:14px">Teksten lages automatisk av tallene, etter de samme reglene for alle skoler. <a href="om-tallene.html#prinsipper">Slik gjør vi det</a></p></div></section>';

    // 1b Slik ligger skolen an
    const flGruppe = NS.GRUPPENAVN[vgs ? "vgs" : s.harU ? "u" : "b"][1];
    h += '<section id="plassering" data-km="skole-plassering" data-km-tittel="Slik ligger skolen an (plassering i kommune, fylke, land og blant like skoler)"><div class="delhode"><div><span class="overlinje">Plassering · snitt av de tre siste årene</span><h2>Slik ligger skolen an</h2></div>' +
      '<div class="felt felt--kompakt"><label for="pl-eier">Sammenlign med</label><select id="pl-eier"><option value="">Alle ' + flGruppe + '</option><option value="off">Bare offentlige skoler</option><option value="priv">Bare private skoler</option></select></div></div>' +
      "<p>Her ser du hvor skolen ligger på ett tall om gangen: i kommunen, i fylket, i landet og blant skoler som ligner. Plasseringen gjelder tallet, ikke hele skolen." + (s.elever < 100 ? ' <span class="lapp lapp--usikker">Få elever: plasseringen er usikker</span>' : "") + "</p>" +
      '<div id="pl-kort" class="plasskortene" aria-live="polite">' + plasseringHtml(s, "") + "</div>" +
      '<p style="margin-top:10px"><button type="button" class="knapp knapp--tekst knapp--liten" id="pl-alle" aria-pressed="false">Åpne alle tallene</button></p>' +
      '<div class="infoboks" style="margin-top:18px"><strong>Små forskjeller i plass betyr lite.</strong> To skoler med nesten like tall kan bytte plass fra år til år uten at noe har endret seg. Derfor bruker vi snittet av tre år, viser hvordan plassen har svingt, og gir ikke plass når færre enn fem skoler har tallet. Vi lager ingen samlet plassering av skolen, og vi gir ikke plass på mobbing, skolens bidrag, elevtall eller lærertetthet. <a href="om-tallene.html#plassering">Slik regner vi plassering</a></div>' +
      '<p class="kilde"><span>Kilde: Utdanningsdirektoratet. Plasseringen er vår beregning av offentlige tall.</span><a href="om-tallene.html#plassering">Om tallene</a></p></section>';

    // 2 Elevenes stemme
    h += '<section id="elevene" data-km="skole-elevene" data-km-tittel="Elevenes stemme"><div class="delhode"><div><span class="overlinje">Elevundersøkelsen</span><h2>Elevenes stemme</h2></div><span class="lapp">' + (vgs ? "Vg1" : s.harU ? "10. trinn" : "7. trinn") + " · svarprosent " + s.svarprosent + "</span></div>" +
      "<p>Slik svarer elevene selv på hvordan de har det på skolen. Skalaen går fra 1 til 5, der 5 er best. Trykk på navnet til en indikator for å se hva den måler.</p>" +
      '<div class="indikatorer">' + NS.ELEVIND.map((k) => indrad(s, k)).join("") + indrad(s, "mobbing", "Lavere er bedre") + "</div>" + forklaring(true) +
      '<div class="todelt">' + trendkort(s, "trivsel", "Trivsel over tid") + trendkort(s, "stotte", "Støtte fra lærerne over tid") + "</div>" + kilde("Utdanningsdirektoratet, Elevundersøkelsen", "trivsel") + "</section>";

    // 3 Faglige resultater
    h += '<section id="resultater" data-km="skole-resultater" data-km-tittel="Faglige resultater"><div class="delhode"><div><span class="overlinje">Resultater</span><h2>Faglige resultater</h2></div></div>';
    if (vgs) {
      const st = s.poenggrenser.find((p) => p.grense != null);
      h += "<p>Karakterer, fravær og hvor mange som går videre, viser hva elevene oppnår. Tallene henger tett sammen med hvilke elever skolen tar inn, så se dem sammen med elevgrunnlaget.</p>" +
        '<div class="indikatorer">' + indrad(s, "standpunkt", "Fellesfag") + indrad(s, "eksamen", "Sentralt gitt") + indrad(s, "overgang") + indrad(s, "sluttet", "Lavere er bedre") + indrad(s, "fravaer", "Lavere er bedre") + "</div>" + forklaring(true) +
        '<div class="infoboks" style="margin-top:20px"><strong>Elevgrunnlag.</strong> ' + (s.eier === "priv" ? "Private skoler har eget inntak, og det finnes ikke offentlige tall for elevgrunnlaget. Les derfor karaktertallene med det i mente. " : st ? "Poenggrensen for " + st.navn.toLowerCase() + " var " + NS.tall(st.grense, 1) + " i 2026. Den forteller hvem som kommer inn på skolen, ikke hva skolen gjør. " : "Alle søkere kom inn på skolen i 2026. ") + '<a href="#tilbud">Se tilbud og inntak</a></div>' +
        '<div class="todelt">' + trendkort(s, "standpunkt", "Standpunktkarakterer over tid") + trendkort(s, "sluttet", "Sluttet i løpet av skoleåret, over tid") + "</div>" + kilde("Utdanningsdirektoratet, statistikkbanken", "standpunkt", null, "Overganger gjelder fra 2024–25 til 2025–26");
    } else {
      h += "<p>Nasjonale prøver og karakterer viser hva elevene oppnår. Tallene henger tett sammen med elevenes bakgrunn, så se dem sammen med skolens bidrag.</p>";
      if (s.harB) h += '<h3 style="margin-top:22px">Nasjonale prøver, 5. trinn</h3><div class="indikatorer" style="margin-top:10px">' + indrad(s, "np5les") + indrad(s, "np5reg") + indrad(s, "np5eng") + "</div>" + (s.niva5 ? NS.nivaa("Lesing 5. trinn, fordelt på mestringsnivå", s.niva5.les, NS.LANDNIVA[3]) : "");
      if (s.harU) h += '<h3 style="margin-top:28px">Nasjonale prøver, 8. og 9. trinn</h3><div class="indikatorer" style="margin-top:10px">' + indrad(s, "np8les") + indrad(s, "np8reg") + indrad(s, "np9les") + "</div>" + NS.nivaa("Lesing 8. trinn, fordelt på mestringsnivå", s.niva8.les, NS.LANDNIVA[5]) +
        '<h3 style="margin-top:28px">Avgangskarakterer, 10. trinn</h3><div class="indikatorer" style="margin-top:10px">' + indrad(s, "gsp") + indrad(s, "eks10") + indrad(s, "fravaer", "10. trinn, lavere er bedre") + "</div>";
      h += forklaring(true) + '<div class="todelt">' + (s.harU ? trendkort(s, "gsp", "Grunnskolepoeng over tid") + trendkort(s, "np8les", "Lesing 8. trinn over tid") : trendkort(s, "np5les", "Lesing 5. trinn over tid") + trendkort(s, "np5reg", "Regning 5. trinn over tid")) + "</div>" + kilde("Utdanningsdirektoratet, nasjonale prøver og statistikkbanken", "np8les", null, "Karakterer og fravær gjelder skoleåret 2025–26");
    }
    h += "</section>";

    // 4 Skolens bidrag
    const bidragkort = (k) => {
      const d = NS.IND[k], b = s.bidrag[k];
      if (s.ikkePublisert[k]) return '<div class="bidragkort"><div class="rad mellom"><span class="overlinje">' + esc(d.navn) + '</span><span class="lapp lapp--usikker">Publiseres ikke</span></div><p class="bidragkort__dom" style="margin-top:8px">Skolebidrag publiseres ikke for private skoler.</p><p class="dempet" style="margin-top:10px">Statistisk sentralbyrå beregner skolebidraget, men offentliggjør det bare for offentlige skoler. Det finnes derfor ikke noe offentlig tall for hva denne skolen selv tilfører. Resultatene under «Faglige resultater» sier mest om hvem som går på skolen.</p></div>';
      if (!b) return "";
      if (!NS.harTall(s, k)) return '<div class="bidragkort"><span class="overlinje">' + esc(d.navn) + '</span><p class="bidragkort__dom" style="margin-top:6px">Skolen har for få elever til at bidraget kan beregnes sikkert.</p></div>';
      const tk = NS.bidragtekst(b);
      // Regnestykket vises bare for ungdomstrinnet, der resultatet er skolens egen eksamenskarakter ganget med ti.
      const faktisk = k === "bidragU" && NS.harTall(s, "eks10") ? s.v.eks10 * 10 : null;
      return '<div class="bidragkort"><div class="rad mellom"><span class="overlinje">' + esc(d.navn) + '</span><span class="lapp lapp--' + tk.kode + '">' + tk.kort + '</span></div><p class="bidragkort__dom" style="margin-top:8px">' + tk.lang + "</p>" +
        '<div style="margin-top:22px">' + NS.skala({ def: d, prikker: [{ v: b.est, navn: s.navn }], ci: b }) + "</div>" + forklaring(false, true) +
        (faktisk == null ? "" : '<div class="regnestykke"><div>Faktisk resultat<b>' + NS.tall(faktisk, 1) + "</b></div><div>Forventet<b>" + NS.tall(faktisk - b.est, 1) + "</b></div><div>Avvik<b>" + NS.tall(b.est, d.des, true) + "</b></div></div>") +
        '<p class="mikro" style="margin-top:8px">' + (faktisk == null ? "Målt på nasjonale prøver på 8. trinn (snittet av lesing, regning og engelsk) for elevene som gikk her på 5.–7. trinn. " : "Målt på skriftlig eksamen, i karakterpoeng. Ti karakterpoeng er én hel karakter. ") + "Usikkerheten går fra " + NS.tall(b.lo, d.des, true) + " til " + NS.tall(b.hi, d.des, true) + " " + d.enhet + ".</p></div>";
    };
    h += '<section id="bidrag" data-km="skole-bidrag" data-km-tittel="Skolens bidrag"><div class="delhode"><div><span class="overlinje">Skolebidragsindikatorer</span><h2>Skolens bidrag</h2></div></div>' +
      "<p>Her sammenlignes elevenes resultater med det man kunne vente ut fra tidligere resultater og familiebakgrunn. Det er det nærmeste vi kommer et svar på hva skolen selv tilfører. Tallet finnes bare for offentlige grunnskoler.</p>" +
      (vgs
        ? '<div class="bidragkort"><div class="rad mellom"><span class="overlinje">Videregående skoler</span><span class="lapp lapp--usikker">Finnes ikke i dag</span></div><p class="bidragkort__dom" style="margin-top:8px">Det finnes ingen offentlige tall for skolens bidrag i videregående.</p><p class="dempet" style="margin-top:10px">Utdanningsdirektoratet publiserte slike beregninger for videregående skoler til og med 2019–20, men har ikke gjort det siden. Vi regner ikke ut våre egne. Derfor viser vi karakterene sammen med poenggrensene, som forteller noe om elevenes utgangspunkt.</p><p style="margin-top:14px"><a href="#tilbud" class="pil">Se poenggrensene for skolen</a></p></div>' +
          '<div class="infoboks infoboks--utkast" style="margin-top:20px"><strong>Spørsmål til kommentarrunden:</strong> Bør vi be et uavhengig fagmiljø beregne skolebidrag for videregående, slik at vi kan vise det her? Se <a href="dataforslag.html#hull">dataforslaget</a>.</div>'
        : (s.harU ? bidragkort("bidragU") : "") + (s.harB ? bidragkort("bidragB") : "") +
          '<div class="infoboks infoboks--obs" style="margin-top:20px"><strong>Les dette med forsiktighet.</strong> Skolebidraget er et anslag, beregnet av SSB for Utdanningsdirektoratet over to årskull. Når det skraverte feltet krysser streken for «forventet», kan vi ikke si sikkert at skolen skiller seg fra andre. Det gjelder to av tre skoler i landet. <a href="om-tallene.html#usikkerhet">Mer om usikkerhet</a></div>' +
          kilde("Utdanningsdirektoratet, skolebidragsindikatorer, beregnet av SSB", "bidragU", "usikkerhet")) + "</section>";

    // 5 Tilbud og poenggrenser
    if (vgs) {
      h += '<section id="tilbud" data-km="skole-tilbud" data-km-tittel="Tilbud og poenggrenser"><div class="delhode"><div><span class="overlinje">Inntak</span><h2>Tilbud og poenggrenser</h2></div></div><p>Utdanningsprogrammene på Vg1 og hvor mange poeng den sist inntatte søkeren hadde i førsteinntaket 2026.</p>' +
        '<div class="tabellrulle" style="margin-top:18px"><table class="tabell"><thead><tr><th>Utdanningsprogram</th><th class="h">Plasser Vg1</th><th class="h">Poenggrense 2026</th><th class="h">Endring fra 2025</th></tr></thead><tbody>' +
        s.poenggrenser.map((p, i) => { const e = ((i * 7 + s.elever) % 9) / 5 - 0.8; return "<tr><td><b>" + p.navn + '</b></td><td class="h">' + p.plasser + '</td><td class="h">' + (p.egetInntak ? "Eget inntak" : p.grense == null ? "Alle kom inn" : NS.tall(p.grense, 1)) + '</td><td class="h endring">' + (p.grense == null ? "–" : NS.tall(e, 1, true)) + "</td></tr>"; }).join("") +
        "</tbody></table></div>" + (s.eier === "priv" ? '<p class="mikro" style="margin-top:10px">Private skoler har eget inntak og står ikke i fylkets poenggrenser. Vi viser bare tall fra offentlige kilder, og bruker ikke tall skolene selv oppgir.</p>' : "") + '<p class="kilde"><span>Kilde: ' + s.fylke + " fylkeskommune, førsteinntaket 2026.</span><span>Publisert av kilden 8. juli 2026.</span></p></section>";
    }

    // 6 Om skolen
    h += '<section id="om" data-km="skole-om" data-km-tittel="Om skolen"><div class="delhode"><div><span class="overlinje">Fakta</span><h2>Om skolen</h2></div></div>' +
      '<dl class="fakta"><div><dt>Skoleslag</dt><dd>' + NS.slagtekst(s) + "</dd></div><div><dt>Eier</dt><dd>" + (s.eier === "priv" ? "Privat stiftelse" : vgs ? s.fylke + " fylkeskommune" : s.kommunenavn + " kommune") + "</dd></div><div><dt>Elever</dt><dd>" + NS.tall(s.elever) + "</dd></div><div><dt>Trinn</dt><dd>" + s.trinn + "</dd></div><div><dt>Målform</dt><dd>" + s.maalform + "</dd></div><div><dt>Organisasjonsnummer</dt><dd>" + s.orgnr.replace(/(\d{3})(\d{3})(\d{3})/, "$1 $2 $3") + "</dd></div>" +
      (vgs ? "<div><dt>Utdanningsprogram</dt><dd>" + s.programmer.length + "</dd></div>" : "<div><dt>SFO</dt><dd>" + (s.harB ? "Ja" : "Nei") + "</dd></div>") + "<div><dt>Nettsted</dt><dd>" + esc(s.nettsted) + "</dd></div></dl>" +
      (vgs ? "" : '<h3 style="margin-top:28px">Lærere og ressurser</h3><div class="indikatorer" style="margin-top:10px">' + indrad(s, "laerertett") + indrad(s, "kompetanse") + indrad(s, "spesund") + "</div>" + forklaring(true)) +
      '<div class="todelt"><div class="diagramkort"><h4>Elevtall over tid</h4><p class="undertittel">Antall elever per 1. oktober</p>' + NS.trend({ def: { navn: "Elevtall", des: 0, sd: s.elever * 0.05 }, aar: NS.AAR, serier: [{ navn: s.navn, kort: "Elever", data: s.elevhist, farge: "#1B4B8F" }] }) + "</div>" +
      '<div class="sitatboks" data-km="skole-kommentar" data-km-tittel="Skolens egen kommentar"><span class="overlinje">Skolens egen kommentar</span><p class="sitat" style="margin-top:8px">«Vi har de siste årene jobbet systematisk med overgangen fra ungdomsskolen, og ser at flere fullfører første året. Tallene for eksamen svinger fordi få elever trekkes ut i hvert fag.»</p><p class="mikro" style="margin-top:10px">Skrevet av rektor 3. desember 2026. Teksten er skolens egen og er ikke redigert av Norske skoler.</p></div></div>' +
      kilde("Nasjonalt skoleregister og GSI, Utdanningsdirektoratet", "laerertett") + "</section>";

    // 7 Om tallene
    const kilder = [["Elevenes stemme", "Elevundersøkelsen, Udir", "Høsten 2026", "16.12.2026"], ["Faglige resultater", vgs ? "Statistikkbanken, Udir" : "Nasjonale prøver og statistikkbanken, Udir", vgs ? "2025–26" : "Høsten 2026 og 2025–26", vgs ? "14.10.2026" : "12.11.2026"]].concat(vgs ? (s.eier === "priv" ? [] : [["Poenggrenser", s.fylke + " fylkeskommune", "Førsteinntaket 2026", "08.07.2026"]]) : (s.eier === "priv" ? [] : [["Skolens bidrag", "Skolebidragsindikatorer, Udir (beregnet av SSB)", "Årgangene 2024 og 2025 samlet", "12.03.2026"]]).concat([["Lærere og ressurser", "GSI, Udir", "1. oktober 2026", "17.12.2026"]])).concat([["Fakta om skolen", "Nasjonalt skoleregister", "Løpende", "17.12.2026"]]);
    h += '<section id="kilder" data-km="skole-kilder" data-km-tittel="Om tallene på skolesiden"><div class="delhode"><div><span class="overlinje">Åpenhet</span><h2>Om tallene på denne siden</h2></div></div><p>Alle tall er hentet fra offentlige kilder og vises slik kilden har publisert dem. Når et tall mangler, er det enten fordi det bygger på for få elever, eller fordi kilden ikke publiserer tallet for denne typen skole.</p>' +
      '<div class="tabellrulle" style="margin-top:18px"><table class="tabell"><thead><tr><th>Del</th><th>Kilde</th><th>Gjelder</th><th class="h">Publisert av kilden</th></tr></thead><tbody>' + kilder.map((r) => "<tr><td><b>" + r[0] + "</b></td><td>" + r[1] + "</td><td>" + r[2] + '</td><td class="h">' + r[3] + "</td></tr>").join("") + "</tbody></table></div>" +
      '<div class="rad" style="margin-top:18px"><button class="knapp knapp--sekundar knapp--liten" type="button">Last ned tallene (CSV)</button><button class="knapp knapp--sekundar knapp--liten" type="button">Sitér siden</button><a class="knapp knapp--tekst knapp--liten" href="om-tallene.html#feil">Meld feil</a></div></section>';

    h += '</div><aside class="profil__side" data-km="skole-side" data-km-tittel="Sidefeltet (kart, i nærheten, lignende skoler)">' +
      '<div class="sidekort"><div class="kartrute">' + NS.kart(naboer.concat([s]), s.id, 180) + '</div><p class="liten" style="margin-top:10px">' + esc(s.adresse) + '</p><a class="liten" href="kommune.html?id=' + s.kommune + '">Alle skoler i ' + s.kommunenavn + "</a></div>" +
      '<div class="sidekort"><h3>Lignende skoler</h3><p class="mikro" style="margin-bottom:8px">Samme skoleslag, omtrent samme elevgrunnlag og størrelse.</p><ul>' + like.map((x) => '<li><a href="skole.html?id=' + x.id + '">' + esc(x.navn) + "<span>" + x.kommunenavn + "</span></a></li>").join("") + '</ul><a class="knapp knapp--sekundar knapp--liten" style="margin-top:12px;width:100%" href="sammenlign.html?s=' + s.id + "," + like.slice(0, 2).map((x) => x.id).join(",") + '">Sammenlign med disse</a></div>' +
      (naboer.length ? '<div class="sidekort"><h3>Skoler i nærheten</h3><ul>' + naboer.map((x) => '<li><a href="skole.html?id=' + x.id + '">' + esc(x.navn) + "<span>" + NS.tall(x.elever) + " elever</span></a></li>").join("") + "</ul></div>" : "") +
      "</aside></div>";
    rot.innerHTML = h;
    const plEier = $("#pl-eier", rot);
    const plAlle = $("#pl-alle", rot);
    if (plEier) plEier.addEventListener("change", () => { $("#pl-kort", rot).innerHTML = plasseringHtml(s, plEier.value); plAlle.setAttribute("aria-pressed", "false"); plAlle.textContent = "Åpne alle tallene"; });
    if (plAlle) plAlle.addEventListener("click", () => { const apne = plAlle.getAttribute("aria-pressed") !== "true"; $$("#pl-kort details", rot).forEach((d) => (d.open = apne)); plAlle.setAttribute("aria-pressed", String(apne)); plAlle.textContent = apne ? "Lukk alle tallene" : "Åpne alle tallene"; });

    // Marker aktivt menypunkt mens man blar
    const lenker = $$(".undermeny a", rot);
    if ("IntersectionObserver" in window) {
      const obs = new IntersectionObserver((poster) => { poster.forEach((p) => { if (p.isIntersecting) lenker.forEach((a) => a.classList.toggle("aktiv", a.getAttribute("href") === "#" + p.target.id)); }); }, { rootMargin: "-30% 0px -60% 0px" });
      $$(".profil__hoved > section", rot).forEach((sek) => obs.observe(sek));
    }
  }

  /* ===================== Lister ===================== */
  const LISTEVALG = {
    vgs: [["Elevenes stemme", ["trivsel", "stotte", "motivasjon", "mestring", "vfl", "medvirkning"]], ["Faglige resultater", ["standpunkt", "eksamen", "overgang", "sluttet", "fravaer"]]],
    gs: [["Skolens bidrag", ["bidragU", "bidragB"]], ["Elevenes stemme", ["trivsel", "stotte", "motivasjon", "mestring", "vfl", "medvirkning"]], ["Faglige resultater", ["gsp", "eks10", "np8les", "np8reg", "np5les", "np5reg"]]]
  };
  function hentSml() { try { return JSON.parse(localStorage.getItem("ns-sml") || "[]"); } catch (e) { return []; } }
  function lagreSml(l) { try { localStorage.setItem("ns-sml", JSON.stringify(l)); } catch (e) {} }

  function visLister() {
    const rot = $("#liste"); if (!rot) return;
    const st = { slag: NS.param("slag") === "gs" ? "gs" : "vgs", ind: NS.param("ind"), fylke: NS.param("fylke") || "", eier: NS.param("eier") || "", smaa: false };
    const velgInd = $("#f-ind"), velgFylke = $("#f-fylke"), velgEier = $("#f-eier"), smaa = $("#f-smaa");
    velgFylke.innerHTML = '<option value="">Hele landet</option><optgroup label="Fylke">' + NS.FYLKER.map((f) => "<option>" + f + "</option>").join("") + '</optgroup><optgroup label="Kommune">' + NS.KOMMUNER.map((k) => '<option value="k:' + k.id + '">' + k.navn + "</option>").join("") + "</optgroup>";
    const iOmrade = (s) => !st.fylke || s.fylke === st.fylke || "k:" + s.kommune === st.fylke;
    velgFylke.value = st.fylke; velgEier.value = st.eier;

    function fyllInd() {
      velgInd.innerHTML = LISTEVALG[st.slag].map((g) => '<optgroup label="' + g[0] + '">' + g[1].map((k) => '<option value="' + k + '">' + NS.IND[k].navn + "</option>").join("") + "</optgroup>").join("");
      if (!NS.IND[st.ind] || !LISTEVALG[st.slag].some((g) => g[1].includes(st.ind))) st.ind = LISTEVALG[st.slag][0][1][0];
      velgInd.value = st.ind;
      $$("[data-slag]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.slag === st.slag)));
    }
    function tegn() {
      const d = NS.IND[st.ind], erBidrag = d.gruppe === "bidrag";
      const utvalg = NS.SKOLER.filter((s) => s.slag === st.slag && iOmrade(s) && (!st.eier || s.eier === st.eier) && s.v[st.ind] != null);
      const med = utvalg.filter((s) => NS.harTall(s, st.ind) && !(st.smaa && s.elever < 150));
      const uten = utvalg.filter((s) => !med.includes(s));
      const fortegn = d.lavBedre ? 1 : -1;
      // Skolebidrag rangeres ikke: tre grupper, og alfabetisk innenfor hver gruppe.
      const bgr = (s) => ({ over: 0, lik: 1, under: 2 })[NS.bidragtekst(s.bidrag[st.ind]).kode];
      med.sort((a, b) => (erBidrag ? bgr(a) - bgr(b) : fortegn * (a.v[st.ind] - b.v[st.ind])) || a.navn.localeCompare(b.navn, "nb"));
      const valgt = hentSml();
      const sted = !st.fylke ? "hele landet" : st.fylke.indexOf("k:") === 0 ? NS.kommune(st.fylke.slice(2)).navn : st.fylke;
      $("#liste-tittel").textContent = d.navn + ": " + (st.slag === "vgs" ? "videregående skoler" : "grunnskoler") + " i " + sted;
      $("#liste-antall").textContent = med.length + " skoler med tall" + (uten.length ? ", " + uten.length + " uten" : "");
      $("#leseveiledning").innerHTML = "<strong>Slik leser du listen.</strong> " + esc(d.hva) + " " + esc(d.ikke || "") + " " +
        (erBidrag ? "Skoler i samme gruppe kan ikke skilles sikkert fra hverandre. Derfor står de alfabetisk og uten plass." : d.noytral ? "Listen er sortert, men ikke rangert: tallet beskriver elevene, ikke skolen." : "Skoler med samme tall deler plass." + (st.slag === "gs" ? ' Vil du se hva skolen selv tilfører, velg <a href="?slag=gs&ind=bidragU">Skolens bidrag</a>.' : " Det finnes ikke tall for skolens bidrag i videregående, så les listen i lys av elevgrunnlaget."));

      let rader = "", forrigeGruppe = null, plass = 0, forrigeVerdi = null;
      med.forEach((s, i) => {
        const v = s.v[st.ind];
        if (erBidrag) { const g = NS.bidragtekst(s.bidrag[st.ind]); if (g.kode !== forrigeGruppe) { forrigeGruppe = g.kode; rader += '<tr class="gruppeskille"><td colspan="7"><b>' + { over: "Over forventet", lik: "Som forventet", under: "Under forventet" }[g.kode] + "</b> · " + { over: "hele usikkerhetsfeltet ligger over streken", lik: "kan ikke skilles sikkert fra det forventede", under: "hele usikkerhetsfeltet ligger under streken" }[g.kode] + "</td></tr>"; } }
        if (v !== forrigeVerdi) { plass = i + 1; forrigeVerdi = v; }
        const delt = med.filter((x) => x.v[st.ind] === v).length > 1;
        const endr = rundet(v - s.hist[st.ind][3], d.des);
        const erValgt = valgt.includes(s.id);
        rader += "<tr><td class=\"plass\">" + (d.noytral || erBidrag ? "" : plass + (delt ? '<small style="font-weight:400">delt</small>' : "")) + '</td><td><a href="skole.html?id=' + s.id + '">' + esc(s.navn) + "</a><small>" + s.kommunenavn + " · " + (s.eier === "priv" ? "privat" : "offentlig") + '</small></td><td class="stolpecelle">' +
          NS.skala({ def: d, prikker: [{ v: v, navn: s.navn }], ci: s.bidrag[st.ind] }).replace('class="skala"', 'class="skala skala--liten"') + '</td><td class="h"><b>' + NS.tall(v, d.des, d.fortegn) + '</b></td><td class="h endring">' + (endr === 0 ? "uendret" : (endr > 0 ? "↑ " : "↓ ") + NS.tall(Math.abs(endr), d.des)) + '</td><td class="h">' + NS.tall(s.elever) + '</td><td class="h"><button type="button" class="knapp knapp--sekundar knapp--liten" data-sml="' + s.id + '" aria-pressed="' + erValgt + '">' + (erValgt ? "Valgt" : "Sammenlign") + "</button></td></tr>";
      });
      if (uten.length) rader += '<tr class="gruppeskille"><td colspan="7"><b>Ikke med i listen</b> · ' + (st.smaa ? "færre enn 150 elever, eller " : "") + "for få elever til at tallet kan offentliggjøres: " + uten.map((s) => esc(s.navn)).join(", ") + "</td></tr>";
      rot.innerHTML = '<div class="tabellrulle"><table class="tabell"><caption class="sr">' + esc($("#liste-tittel").textContent) + '</caption><thead><tr><th>' + (d.noytral || erBidrag ? "" : "Plass") + "</th><th>Skole</th><th>" + (erBidrag ? "Anslag med usikkerhet" : "Plassering på skalaen") + '</th><th class="h">' + esc(d.enhet.charAt(0).toUpperCase() + d.enhet.slice(1)) + '</th><th class="h">Fra i fjor</th><th class="h">Elever</th><th class="h"><span class="sr">Sammenlign</span></th></tr></thead><tbody>' + rader + "</tbody></table></div>";
      $("#liste-kilde").innerHTML = "Kilde: " + esc(d.kilde) + ". " + "Gjelder " + NS.periode(st.ind).periode + ". Publisert av kilden " + NS.periode(st.ind).hentet + ".";
      const n = valgt.length; const smlLenke = $("#sml-lenke"); smlLenke.hidden = !n; smlLenke.href = "sammenlign.html?s=" + valgt.join(","); smlLenke.textContent = "Sammenlign valgte (" + n + ")";
      history.replaceState(null, "", "?slag=" + st.slag + "&ind=" + st.ind + (st.fylke ? "&fylke=" + encodeURIComponent(st.fylke) : "") + (st.eier ? "&eier=" + st.eier : ""));
    }
    const rundet = (v, des) => { const f = Math.pow(10, des); return Math.round(v * f) / f; };
    $$("[data-slag]").forEach((b) => b.addEventListener("click", () => { st.slag = b.dataset.slag; st.ind = null; fyllInd(); tegn(); }));
    velgInd.addEventListener("change", () => { st.ind = velgInd.value; tegn(); });
    velgFylke.addEventListener("change", () => { st.fylke = velgFylke.value; tegn(); });
    velgEier.addEventListener("change", () => { st.eier = velgEier.value; tegn(); });
    smaa.addEventListener("change", () => { st.smaa = smaa.checked; tegn(); });
    rot.addEventListener("click", (e) => { const b = e.target.closest("[data-sml]"); if (!b) return; let l = hentSml(); const id = b.dataset.sml; if (l.includes(id)) l = l.filter((x) => x !== id); else { l.push(id); if (l.length > 3) l.shift(); } lagreSml(l); tegn(); });
    fyllInd(); tegn();
  }

  /* ===================== Sammenlign ===================== */
  function visSammenlign() {
    const rot = $("#sammenlign"); if (!rot) return;
    let ider = (NS.param("s") || "").split(",").filter((id) => NS.skole(id));
    if (!ider.length) ider = hentSml().filter((id) => NS.skole(id));
    if (!ider.length) ider = ["tindvik-vgs", "furulia-vgs", "steinvoll-gym"];
    const slag = NS.skole(ider[0]).slag;
    ider = ider.filter((id) => NS.skole(id).slag === slag).slice(0, 3);

    function tegn() {
      const skoler = ider.map(NS.skole);
      let h = '<div class="sml-hode" data-km="sml-valg" data-km-tittel="Valg av skoler">' + skoler.map((s, i) => '<div class="sml-skole" style="--farge:' + FARGER[i] + '"><button class="fjern" type="button" data-fjern="' + s.id + '" aria-label="Fjern ' + esc(s.navn) + '">×</button><h3><a href="skole.html?id=' + s.id + '" style="color:inherit;text-decoration:none">' + esc(s.navn) + '</a></h3><p class="mikro" style="margin-top:4px">' + s.kommunenavn + " · " + NS.eiertekst(s) + " · " + NS.tall(s.elever) + " elever</p></div>").join("");
      if (skoler.length < 3) h += '<div class="sml-skole sml-skole--tom"><div class="felt" style="width:100%"><label for="leggtil">Legg til skole</label><select id="leggtil"><option value="">Velg skole</option>' + NS.SKOLER.filter((s) => s.slag === slag && !ider.includes(s.id)).sort((a, b) => a.navn.localeCompare(b.navn, "nb")).map((s) => '<option value="' + s.id + '">' + esc(s.navn) + " (" + s.kommunenavn + ")</option>").join("") + "</select></div></div>";
      h += "</div>";
      const grupper = slag === "vgs"
        ? [["Elevenes stemme", "Elevundersøkelsen, Vg1. Skala 1–5.", NS.ELEVIND.concat(["mobbing"])], ["Faglige resultater", "Henger tett sammen med elevgrunnlaget.", ["standpunkt", "eksamen", "overgang", "sluttet", "fravaer"]]]
        : [["Elevenes stemme", "Elevundersøkelsen. Skala 1–5.", NS.ELEVIND.concat(["mobbing"])], ["Faglige resultater", "Henger tett sammen med elevenes bakgrunn.", ["np5les", "np5reg", "np8les", "np8reg", "gsp", "eks10", "fravaer"]], ["Skolens bidrag", "Anslag. Streken viser det som er forventet ut fra elevenes utgangspunkt.", ["bidragB", "bidragU"]], ["Lærere og ressurser", "GSI, per 1. oktober.", ["laerertett", "kompetanse", "spesund"]]];
      grupper.forEach((g, gi) => {
        const rader = g[2].filter((k) => skoler.some((s) => s.v[k] != null)).map((k) => {
          const d = NS.IND[k], med = skoler.map((s, i) => ({ s, i })).filter((o) => NS.harTall(o.s, k));
          return '<div class="sml-rad"><div class="ind__navn"><button type="button" data-forklar="' + k + '">' + esc(d.navn) + "</button><small>" + d.enhet + (d.lavBedre ? " · lavere er bedre" : "") + '</small></div><div>' + (med.length ? NS.skala({ def: d, prikker: med.map((o) => ({ v: o.s.v[k], navn: o.s.navn, farge: FARGER[o.i] })) }) : "") +
            '<div class="sml-verdier">' + skoler.map((s, i) => '<span><i style="background:' + FARGER[i] + '"></i>' + esc(s.navn.split(" ")[0]) + " <b>" + NS.verdi(s, k) + "</b></span>").join("") + "<span>Landet <b>" + NS.tall(d.land, d.des, d.fortegn) + "</b></span></div></div></div>";
        }).join("");
        if (rader) h += '<section class="kort" style="margin-top:20px" data-km="sml-' + gi + '" data-km-tittel="Sammenlign: ' + g[0] + '"><h2 style="font-size:1.4rem">' + g[0] + '</h2><p class="liten dempet" style="margin-top:4px">' + g[1] + "</p><div style=\"margin-top:8px\">" + rader + "</div></section>";
      });
      rot.innerHTML = h;
      history.replaceState(null, "", "?s=" + ider.join(","));
      document.dispatchEvent(new Event("ns:tegnet"));
    }
    rot.addEventListener("click", (e) => { const b = e.target.closest("[data-fjern]"); if (b && ider.length > 1) { ider = ider.filter((x) => x !== b.dataset.fjern); tegn(); } });
    rot.addEventListener("change", (e) => { if (e.target.id === "leggtil" && e.target.value) { ider.push(e.target.value); tegn(); } });
    tegn();
  }

  /* ===================== Kommuneside ===================== */
  function visKommune() {
    const rot = $("#kommune"); if (!rot) return;
    const k = NS.kommune(NS.param("id")) || NS.kommune("tindvik");
    document.title = "Skoler i " + k.navn + " – Norske skoler (utkast)";
    const alle = NS.SKOLER.filter((s) => s.kommune === k.id), gs = alle.filter((s) => s.slag === "gs"), vgs = alle.filter((s) => s.slag === "vgs");
    const elever = alle.reduce((a, s) => a + s.elever, 0);
    const snittkort = (slag, nokkel, navn) => { const v = NS.kommunesnitt(k.id, slag, nokkel), d = NS.IND[nokkel]; if (v == null) return ""; const diff = v - d.land; const o = Math.abs(diff) < d.sd * 0.35 ? { kode: "lik", tegn: "=", tekst: "På nivå med landet" } : diff > 0 ? { kode: "over", tegn: "↑", tekst: "Over landet" } : { kode: "under", tegn: "↓", tekst: "Under landet" }; return '<div class="nokkel"><span class="nokkel__navn">' + navn + '</span><span class="nokkel__verdi">' + NS.tall(v, d.des) + "<small>" + (d.enhet === "snitt" ? "" : d.enhet) + '</small></span><span class="nokkel__sml">' + retning(o) + o.tekst + " (" + NS.tall(d.land, d.des) + ")</span></div>"; };
    const bidraglapp = (s, nokkel) => { if (!NS.harTall(s, nokkel)) return '<span class="mikro">–</span>'; const b = NS.bidragtekst(s.bidrag[nokkel]); return '<span class="lapp lapp--' + b.kode + '">' + b.kort + "</span>"; };
    const tabell = (liste, kol) => '<div class="tabellrulle"><table class="tabell"><thead><tr><th>Skole</th>' + kol.map((c) => '<th class="h">' + c[0] + "</th>").join("") + "</tr></thead><tbody>" + liste.map((s) => '<tr><td><a href="skole.html?id=' + s.id + '">' + esc(s.navn) + "</a><small>" + NS.slagtekst(s) + " · " + (s.eier === "priv" ? "privat" : "offentlig") + "</small></td>" + kol.map((c) => '<td class="h">' + c[1](s) + "</td>").join("") + "</tr>").join("") + "</tbody></table></div>";

    let h = '<div class="sidehode" data-km="kom-hode" data-km-tittel="Toppen av kommunesiden"><div class="ramme"><ol class="brodsmuler"><li><a href="forside.html">Forside</a></li><li>' + k.fylke + "</li><li>" + k.navn + '</li></ol><h1>Skoler i ' + k.navn + '</h1><p class="ingress">' + gs.length + " grunnskoler og " + vgs.length + " videregående skoler med til sammen " + NS.tall(elever) + " elever. Her ser du skolene samlet, med de viktigste tallene side om side.</p>" +
      '<div class="snarveier" style="margin-top:20px"><span>Andre kommuner:</span>' + NS.KOMMUNER.filter((x) => x.id !== k.id).slice(0, 5).map((x) => '<a href="kommune.html?id=' + x.id + '">' + x.navn + "</a>").join("") + "</div></div></div>";
    h += '<div class="ramme seksjon--tett seksjon"><div class="rutenett" style="--min:300px;align-items:start" data-km="kom-oversikt" data-km-tittel="Kart og kommunens nøkkeltall"><div class="kort"><span class="overlinje">Kommunen samlet · ' + AAR + '</span><div class="nokkelrad" style="margin-top:12px">' + snittkort("gs", "trivsel", "Trivsel, grunnskole") + snittkort("gs", "gsp", "Grunnskolepoeng") + snittkort("vgs", "standpunkt", "Standpunkt, videregående") + snittkort("gs", "laerertett", "Elever per lærer") + '</div><p class="mikro" style="margin-top:12px">Elevvektet snitt av skolene i kommunen. Vises bare når minst to skoler har tall.</p></div>' +
      '<div class="kort" style="padding:14px"><div class="kartrute">' + NS.kart(alle, null, 230) + '</div><div class="forklaring" style="margin:10px 6px 2px"><span><i class="fk-prikk" style="background:#13233A"></i>Videregående</span><span><i class="fk-prikk" style="background:#fff;box-shadow:0 0 0 2px #13233A inset"></i>Grunnskole</span><span class="mikro">Kartet er en skisse</span></div></div></div>';
    if (gs.length) h += '<section style="margin-top:44px" data-km="kom-gs" data-km-tittel="Tabellen over grunnskoler"><div class="seksjonshode"><div><h2>Grunnskoler</h2></div><a class="knapp knapp--sekundar knapp--liten" href="lister.html?slag=gs&fylke=' + encodeURIComponent(k.fylke) + '">Se listene for ' + k.fylke + "</a></div>" +
      tabell(gs, [["Trinn", (s) => s.trinn.replace(". trinn", "")], ["Elever", (s) => NS.tall(s.elever)], ["Trivsel", (s) => NS.verdi(s, "trivsel")], ["Lesing 5. trinn", (s) => (s.v.np5les == null ? '<span class="mikro">–</span>' : NS.verdi(s, "np5les"))], ["Grunnskolepoeng", (s) => (s.v.gsp == null ? '<span class="mikro">–</span>' : NS.verdi(s, "gsp"))], ["Skolens bidrag", (s) => bidraglapp(s, s.harU ? "bidragU" : "bidragB")]]) + "</section>";
    if (vgs.length) h += '<section style="margin-top:44px" data-km="kom-vgs" data-km-tittel="Tabellen over videregående skoler"><div class="seksjonshode"><div><h2>Videregående skoler</h2></div><a class="knapp knapp--sekundar knapp--liten" href="lister.html?slag=vgs&fylke=' + encodeURIComponent(k.fylke) + '">Se listene for ' + k.fylke + "</a></div>" +
      tabell(vgs, [["Elever", (s) => NS.tall(s.elever)], ["Trivsel", (s) => NS.verdi(s, "trivsel")], ["Støtte fra lærerne", (s) => NS.verdi(s, "stotte")], ["Standpunkt", (s) => NS.verdi(s, "standpunkt")], ["Sluttet underveis", (s) => NS.verdi(s, "sluttet", true)], ["Høyeste poenggrense", (s) => { const g = s.poenggrenser.filter((p) => p.grense != null).map((p) => p.grense); return g.length ? NS.tall(Math.max.apply(null, g), 1) : "Alle kom inn"; }]]) + "</section>";
    h += '<p class="kilde" style="margin-top:20px"><span>Kilder: Utdanningsdirektoratet og Nasjonalt skoleregister. Skoleåret ' + AAR + ".</span><span>Hentet " + NS.OPPDATERT + ".</span></p></div>";
    rot.innerHTML = h;
  }

  NS.start = function () { visSkole(); visLister(); visSammenlign(); visKommune(); };
})();
