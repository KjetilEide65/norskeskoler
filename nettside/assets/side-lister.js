/* Listene: lister.html?gruppe=<b|u|vgs>&tall=<nøkkel>&fylke=<nr>&kommune=<nr>&eier=<offentlig|privat>&min=<antall>&sort=<alfa|ned|opp>

   Siden henter meta.json, sok.json (kommuner og fylker), land.json (landstallet og fordelingen) og liste/<gruppe>.json.
   Den viser én liste om gangen: skolene i en gruppe, med ett tall for siste publiserte år.
   Uten et tall i adressen står listen alfabetisk. Den sorteres på tallet først når leseren velger det selv.
   Når leseren velger et tall, står det høyeste først, eller det laveste først for tall der lavt er best.

   Reglene siden følger (docs/beslutninger.md punkt 5 og 8):
   - Ingen kolonne for plass og ingen nummerering. Har skolene samme tall, står den med flest elever eller svar bak
     tallet først, så alfabetisk. Da avgjør ikke forbokstaven i navnet hvem som står øverst.
   - Skoler med skjermet tall, uten tall eller med færre enn minste antall bak tallet navngis ikke. De telles over tabellen.
   - Minste antall er 50 til vanlig (bestemt av eieren). Leseren kan heve det, eller senke det til 20, aldri lavere.
     For tall som vises uten antall (lærertetthet), gjelder en grense på 20 elevtallet ved skolen.
   - Eierens egne skoler merkes på raden (feltet «egne» i listefilen), men følger de samme reglene som alle andre.
   - SFO, fag, programområder og mestringsnivå har ingen lister.
   - Nettleseren regner ikke ut tall. Den velger ut, sorterer og teller rader.
   Valgene ligger i adressen, så en liste kan deles som lenke. Skolebidraget har ingen liste. */
(function () {
  "use strict";
  const NS = window.NS, esc = NS.esc;
  const GRUPPER = ["b", "u", "vgs"];
  const MIN = 20;                           // laveste grense leseren kan velge for antallet bak tallet
  const STANDARD = 50;                      // grensen når leseren ikke har valgt
  const MINVALG = [20, 30, 50, 100, 200];
  const FORSTE = 50, STEG = 100;            // rader som vises først, og hvor mange «Vis flere» legger til
  const alfabet = new Intl.Collator("nb");

  let M, LAND, rot;
  const FYLKE = {}, KOMMUNE = {};           // nr -> { nr, navn } og nr -> { nr, navn, vis, fylke }
  let liste = null;                         // liste/<gruppe>.json for gruppen som er valgt
  let utvalg = null;                        // resultatet av del(): skolene i listen og tellingen av dem som står utenfor
  let vist = FORSTE, lopenr = 0;
  let ukjent = [];                          // valg i adressen som ikke ble kjent igjen
  const st = { gruppe: "b", tall: null, fylke: "", kommune: "", eier: "", min: STANDARD, sort: "alfa" };
  const onsket = { tall: null, fylke: null, kommune: null, sort: null };
  const SORT = ["alfa", "ned", "opp"];
  /* Rekkefølgen når leseren velger et tall: høyest først, eller lavest først når lavt er best. */
  const tallsort = (nokkel) => ((NS.ind(nokkel) || {}).lavBedre === true ? "opp" : "ned");

  const el = (id) => document.getElementById(id);
  const tall0 = (n) => NS.tall(n, 0);

  /* ================= Adressen ================= */
  function lesAdresse() {
    const p = new URLSearchParams(location.search), har = (v) => v != null && v !== "";
    const g = p.get("gruppe");
    if (har(g)) { if (GRUPPER.indexOf(g) >= 0) st.gruppe = g; else ukjent.push("trinnet"); }
    /* Uten trinn i adressen følger trinnet av tallet: «tall=gsp|10» gir ungdomstrinnet. */
    else if (har(p.get("tall")) && GRUPPER.indexOf(NS.gruppe(p.get("tall"))) >= 0) st.gruppe = NS.gruppe(p.get("tall"));
    const e = p.get("eier");
    if (e === "offentlig") st.eier = "O"; else if (e === "privat") st.eier = "P"; else if (har(e)) ukjent.push("eierformen");
    const m = p.get("min");
    if (har(m)) { if (/^\d{1,5}$/.test(m) && Number(m) >= MIN) st.min = Number(m); else ukjent.push("minste antall"); }
    /* Er rekkefølgen ikke oppgitt, følger den av om adressen har et tall. Settes i velgTall. */
    const s = p.get("sort");
    if (SORT.indexOf(s) >= 0) onsket.sort = s; else if (har(s)) ukjent.push("rekkefølgen");
    onsket.tall = p.get("tall"); onsket.fylke = p.get("fylke"); onsket.kommune = p.get("kommune");
  }
  function skrivAdresse() {
    const p = ["gruppe=" + st.gruppe];
    if (st.tall) p.push("tall=" + encodeURIComponent(st.tall));
    if (st.kommune) p.push("kommune=" + st.kommune); else if (st.fylke) p.push("fylke=" + st.fylke);
    if (st.eier) p.push("eier=" + (st.eier === "P" ? "privat" : "offentlig"));
    if (st.min !== STANDARD) p.push("min=" + st.min);
    if (st.tall && st.sort !== tallsort(st.tall)) p.push("sort=" + st.sort);
    try { history.replaceState(null, "", "?" + p.join("&")); } catch (e) { /* adressen kan ikke endres her, listen virker likevel */ }
  }

  /* ================= Steder ================= */
  function byggSteder(sok, indeks) {
    (sok.fylker || []).forEach((f) => (FYLKE[f[0]] = { nr: f[0], navn: f[1] }));
    (sok.kommuner || []).forEach((k) => (KOMMUNE[k[0]] = { nr: k[0], navn: k[1], fylke: k[2], vis: ((indeks.kommune || {})[k[0]] || {}).vis || k[1] }));
    if (onsket.kommune) {
      if (KOMMUNE[onsket.kommune]) { st.kommune = onsket.kommune; st.fylke = FYLKE[KOMMUNE[onsket.kommune].fylke] ? KOMMUNE[onsket.kommune].fylke : ""; }
      else ukjent.push("kommunen");
    } else if (onsket.fylke) {
      if (FYLKE[onsket.fylke]) st.fylke = onsket.fylke; else ukjent.push("fylket");
    }
  }
  const erSvalbard = (nr) => nr === "2100" || nr === "21";
  /* «i hele landet», «i Akershus fylke», «i Herøy kommune i Nordland», «på Svalbard» */
  function omraade() {
    if (st.kommune) {
      const k = KOMMUNE[st.kommune], f = FYLKE[k.fylke];
      return (erSvalbard(k.nr) ? "på " : "i ") + NS.stedsnavn("kommune", k) + (k.vis !== k.navn && f ? " i " + f.navn : "");
    }
    if (st.fylke) return (erSvalbard(st.fylke) ? "på " : "i ") + NS.stedsnavn("fylke", FYLKE[st.fylke]);
    return "i hele landet";
  }
  /* «skoler med barnetrinn», «private videregående skoler», og i entall når n er 1 */
  function hvem(n) {
    const en = n === 1, fl = NS.gruppeflertall(st.gruppe);
    return (st.eier === "P" ? (en ? "privat " : "private ") : st.eier === "O" ? (en ? "offentlig " : "offentlige ") : "") + (en ? fl.replace("skoler", "skole") : fl);
  }
  const periode = () => (liste && liste.periode && liste.periode[st.tall]) || NS.sistePeriode(st.tall) || "";
  /* Har tallet et antall bak seg? Hvis ikke (som for lærertetthet), gjelder ikke grensen for minste antall. */
  function harAntall() {
    const i = liste.kolonner.indexOf(st.tall);
    return liste.skoler.some((r) => NS.erTall(r[5][i]) && NS.erTall(r[6][i]));
  }
  /* «svar bak tallet», «elever bak tallet» eller «elever ved skolen» (for tall uten antall) */
  function bakTallet() { if (liste && !harAntall()) return "elever ved skolen"; const o = NS.antallord(st.tall, 2); return o === "i grunnlaget" ? o : o + " bak tallet"; }

  /* ================= Utvalget ================= */
  /* Deler skolene i gruppen, området og eierformen i dem som står i listen, og dem som bare telles. */
  function del() {
    const i = liste.kolonner.indexOf(st.tall), grense = harAntall();
    const ut = { med: [], alle: 0, s: 0, ip: 0, g: 0, u: 0, x: 0, under: 0, mellom: 0 };   // mellom: de av «under» som kommer med på laveste grense
    liste.skoler.forEach((r) => {
      if (st.eier && r[3] !== st.eier) return;
      if (st.kommune ? r[2] !== st.kommune : st.fylke ? (KOMMUNE[r[2]] || {}).fylke !== st.fylke : false) return;
      ut.alle++;
      const c = r[5][i], n = r[6][i], kode = NS.cellekode(c);
      if (kode !== "tall") { ut[kode === "null" ? "ip" : kode]++; return; }
      if (grense ? NS.erTall(n) && n < st.min : NS.erTall(r[4]) && r[4] < MIN) { ut.under++; if (grense && n >= MIN) ut.mellom++; return; }
      ut.med.push(r);
    });
    const alfa = (a, b) => alfabet.compare(a[1], b[1]) || (a[0] < b[0] ? -1 : 1);
    const bak = (r) => { const n = grense ? r[6][i] : r[4]; return NS.erTall(n) ? n : -1; };
    const fortegn = st.sort === "opp" ? 1 : -1;
    ut.med.sort(st.sort === "alfa" ? alfa : (a, b) => fortegn * (a[5][i] - b[5][i]) || bak(b) - bak(a) || alfa(a, b));
    return ut;
  }

  /* ================= Skallet og valgene ================= */
  function skall() {
    return '<div class="ramme seksjon seksjon--tett liste">' +
      '<section aria-labelledby="l-valg" data-km="lister-filter" data-km-tittel="Valgene over listen">' +
      '<h2 id="l-valg" class="sr">Velg liste</h2><div class="filter">' +
      '<div class="felt filter__bred"><span class="etikett" id="l-gruppe-navn">Trinn</span><div class="segment" role="group" aria-labelledby="l-gruppe-navn">' +
      GRUPPER.map((g) => '<button type="button" data-gruppe="' + g + '" aria-pressed="false">' + esc(NS.gruppenavn(g)) + "</button>").join("") + "</div></div>" +
      '<div class="felt"><label for="l-tall">Tall</label><select id="l-tall"></select></div>' +
      '<div class="felt"><label for="l-fylke">Fylke</label><select id="l-fylke"></select></div>' +
      '<div class="felt"><label for="l-kommune">Kommune</label><select id="l-kommune"></select></div>' +
      '<div class="felt"><label for="l-eier">Eierform</label><select id="l-eier"><option value="">Alle skoler</option><option value="O">Offentlige skoler</option><option value="P">Private skoler</option></select></div>' +
      '<div class="felt"><label for="l-min">Vis bare skoler med minst så mange elever eller svar</label><select id="l-min" aria-describedby="l-min-hjelp"></select><p class="felt__hjelp" id="l-min-hjelp"></p></div>' +
      '<div class="felt"><label for="l-sort">Rekkefølge</label><select id="l-sort"><option value="alfa">Alfabetisk</option><option value="ned">Høyest tall først</option><option value="opp">Lavest tall først</option></select></div>' +
      "</div>" +
      '<p class="dempet liten liste__del">Adressen i nettleseren følger valgene dine. Kopier den hvis du vil dele listen med andre.</p>' +
      "</section>" +
      '<div id="l-varsel" class="liste__varsel"></div>' +
      '<p class="sr" role="status" aria-live="polite" id="l-status"></p>' +
      '<section id="l-om" class="liste__om" data-km="lister-tallet" data-km-tittel="Forklaringen av tallet over listen"></section>' +
      '<section id="l-liste" class="liste__tabell" data-km="lister-tabell" data-km-tittel="Selve listen"></section>' +
      '<section class="liste__les" data-km="lister-om" data-km-tittel="Om listene"><h2>Om listene</h2><ul class="punkter">' +
      "<li>Hver liste viser ett tall for siste publiserte år. Ikke alle tall er fra samme år.</li>" +
      "<li>Listene har ingen kolonne for plass, og vi lager ingen samlet rangering. Har skolene samme tall, står den med flest elever eller svar bak tallet først.</li>" +
      "<li>Der antallet bak tallet er kjent, viser listen til vanlig skoler med minst " + STANDARD + " elever eller svar bak. Tall fra få elever svinger mye fra år til år. Du kan heve grensen, eller senke den til " + MIN + ". For tall uten antall må skolen ha minst " + MIN + " elever.</li>" +
      "<li>Skoler med skjermet tall og skoler uten tall er talt opp over tabellen, men ikke navngitt. «Skjermet» betyr at Utdanningsdirektoratet ikke viser tallet av hensyn til personvern. Et skjermet tall sier ikke noe om skolen.</li>" +
      "<li>Akademiet, som eier nettstedet, driver selv skoler. De er merket i listene, og står der etter de samme reglene som alle andre.</li>" +
      "<li>Skolens bidrag, mestringsnivå, fag, programområder og SFO har ingen lister. De står på siden til hver skole.</li></ul>" +
      '<p><a class="pil" href="om-tallene.html">Les mer i Om tallene</a></p></section>' +
      "</div>";
  }
  function fyllFylker() {
    const nr = Object.keys(FYLKE).sort((a, b) => alfabet.compare(FYLKE[a].navn, FYLKE[b].navn));
    el("l-fylke").innerHTML = '<option value="">Hele landet</option>' + nr.map((f) => '<option value="' + esc(f) + '">' + esc(FYLKE[f].navn) + "</option>").join("");
  }
  /* Kommunene som har skoler i gruppen. Er et fylke valgt, vises bare kommunene i fylket. */
  function fyllKommuner() {
    const har = {};
    liste.skoler.forEach((r) => (har[r[2]] = 1));
    const nr = Object.keys(KOMMUNE).filter((k) => (har[k] || k === st.kommune) && (!st.fylke || KOMMUNE[k].fylke === st.fylke))
      .sort((a, b) => alfabet.compare(KOMMUNE[a].vis, KOMMUNE[b].vis));
    el("l-kommune").innerHTML = '<option value="">' + esc(st.fylke ? "Alle kommuner i " + FYLKE[st.fylke].navn : "Alle kommuner") + "</option>" +
      nr.map((k) => '<option value="' + esc(k) + '">' + esc(KOMMUNE[k].vis) + "</option>").join("");
  }
  /* Tallene i listen, ordnet etter delene i meta.json. */
  function fyllTall() {
    const grupper = [];
    (M.deler || []).forEach((d) => { const k = liste.kolonner.filter((n) => (NS.ind(n) || {}).del === d.id); if (k.length) grupper.push([d.navn, k]); });
    const rest = liste.kolonner.filter((n) => !grupper.some((g) => g[1].indexOf(n) >= 0));
    if (rest.length) grupper.push(["Andre tall", rest]);
    el("l-tall").innerHTML = grupper.map((g) => '<optgroup label="' + esc(g[0]) + '">' + g[1].map((n) => '<option value="' + esc(n) + '">' + esc(NS.tallnavn(n)) + "</option>").join("") + "</optgroup>").join("");
  }
  function fyllMin() {
    const valg = MINVALG.indexOf(st.min) < 0 ? MINVALG.concat([st.min]).sort((a, b) => a - b) : MINVALG;
    el("l-min").innerHTML = valg.map((v) => '<option value="' + v + '">' + v + (v === STANDARD ? " (standard)" : "") + "</option>").join("");
  }
  /* Feltene viser det som er valgt. */
  function synk() {
    NS.$$("[data-gruppe]", rot).forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.gruppe === st.gruppe)));
    el("l-tall").value = st.tall || ""; el("l-fylke").value = st.fylke; el("l-kommune").value = st.kommune;
    el("l-eier").value = st.eier; el("l-min").value = String(st.min); el("l-sort").value = st.sort;
    const kjent = !!st.tall && !!liste && liste.kolonner.indexOf(st.tall) >= 0, grense = kjent && harAntall();
    el("l-min").disabled = kjent && !grense;
    el("l-min-hjelp").textContent = !kjent ? "" : grense ? "Skoler med færre enn " + st.min + " " + bakTallet() + " står ikke i listen."
      : "Dette tallet vises uten antall. Skoler med færre enn " + MIN + " elever står ikke i listen.";
  }
  /* Velger tallet: det ønskede hvis listen har det, ellers samme indikator i denne gruppen, ellers det første. */
  function velgTall(onske, fraAdressen) {
    if (onske && liste.kolonner.indexOf(onske) >= 0) { st.tall = onske; return; }
    if (onske && fraAdressen) ukjent.push("tallet");
    const ind = onske ? NS.del(onske)[0] : null;
    st.tall = (ind && liste.kolonner.filter((k) => NS.del(k)[0] === ind)[0]) || liste.kolonner[0] || null;
  }
  /* Rekkefølgen når siden åpnes: den adressen ber om, ellers etter tallet når adressen har et, ellers alfabetisk. */
  function startsort() { st.sort = onsket.sort || (onsket.tall && st.tall === onsket.tall ? tallsort(st.tall) : "alfa"); }

  /* ================= Forklaringen av tallet ================= */
  function tegnOm() {
    const boks = el("l-om"), nokkel = st.tall, def = NS.ind(nokkel);
    if (!def) { boks.innerHTML = ""; return; }
    const per = periode(), grense = harAntall();
    const land = NS.rad((((LAND.tall || {})[nokkel]) || {}).s, per);
    const ford = ((LAND.ford || {})[st.gruppe] || {})[nokkel] || null;
    const aar = (def.aarForbehold || {})[per];
    const lat = NS.lat(() => NS.forklaringsboks(nokkel, { perioder: [per] }));
    const bare = grense ? "Bare skoler med minst " + MIN + " " + bakTallet() + " er regnet med." : "";
    const snitt = def.nivaa === "snitt" ? "<p>Kilden oppgir tallet med én desimal. Vi regner ikke en forskjell på under 0,3 som en forskjell fra landet.</p>" : "";
    const pnote = NS.periodenote(nokkel, per);
    const note = ford ? "Fordelingen har vi regnet ut selv av tallene til skolene." + (bare ? " " + bare : "") : bare;
    boks.innerHTML = "<h2>" + esc(NS.tallnavn(nokkel)) + "</h2>" +
      '<p class="liste__hvem">' + esc(NS.storForbokstav(hvem(2)) + " " + omraade() + ". Tallene gjelder " + per + ".") + "</p>" +
      '<div class="liste__omgrid"><div class="liste__forklaring">' +
      "<p>" + esc(NS.setning(def.forklaring || "")) + (def.enhet ? ' <span class="dempet">Måleenhet: ' + esc(def.enhet) + ".</span>" : "") +
      (def.lavBedre === true ? " " + esc(NS.LAVBEDRE) : "") + (pnote ? " " + esc(pnote) + "." : "") + "</p>" + snitt +
      NS.merker(nokkel) +
      (aar ? '<div class="infoboks infoboks--obs"><p><strong>Forbehold for ' + esc(per) + ":</strong> " + esc([].concat(aar).join(" ")) + "</p></div>" : "") +
      '<details class="mer" data-lat="' + lat + '"><summary>Vis forbehold og kilde for tallet</summary><div class="lat__inn"></div></details>' +
      '</div><div class="liste__land">' +
      '<p class="listeland"><span class="listeland__navn">Landet, <span class="ubrutt">' + esc(per) + "</span></span> " + NS.celle(land, nokkel) + "</p>" +
      NS.fordelingsstrek({ nokkel: nokkel, navn: NS.storForbokstav(NS.gruppeflertall(st.gruppe)) + " i landet", ford: ford, note: note }) +
      (ford ? '<div class="forklaring" aria-hidden="true"><span><i class="fk-spenn"></i>Åtte av ti skoler</span><span><i class="fk-strek"></i>Den midterste skolen</span></div>' : "") +
      "</div></div>";
  }

  /* ================= Selve listen ================= */
  function radHtml(r) {
    const i = liste.kolonner.indexOf(st.tall), k = KOMMUNE[r[2]];
    /* På smale skjermer er kolonnen for kommune skjult. Da står kommunen i linjen under skolenavnet. */
    const egen = (liste.egne || []).indexOf(r[0]) >= 0 && NS.egentekst() ? '<small class="radmerke">' + esc(NS.egentekst()) + "</small>" : "";
    return '<tr><th scope="row"><a href="' + NS.lenke.skole(r[0]) + '">' + esc(r[1]) + "</a><small>" + (k ? '<span class="listetabell__komliten">' + esc(k.vis) + " · </span>" : "") +
      (r[3] === "P" ? "Privat skole" : "Offentlig skole") + "</small>" + egen + "</th>" +
      '<td class="listetabell__kom">' + (k ? '<a href="' + NS.lenke.kommune(r[2]) + '">' + esc(k.vis) + "</a>" : "") + "</td>" +
      '<td class="h">' + NS.celle([periode(), r[5][i], r[6][i]], st.tall) + "</td></tr>";
  }
  /* «328 skoler har skjermet tall, 81 har ikke publisert tall og 500 har færre enn 20 svar bak tallet.» */
  function utenforTekst(d) {
    const deler = [];
    if (d.s) deler.push([d.s, "har skjermet tall"]);
    if (d.ip) deler.push([d.ip, "har ikke publisert tall"]);
    if (d.g) deler.push([d.g, "har ikke trinnet"]);
    if (d.u) deler.push([d.u, d.u === 1 ? "har et tall som er åpenbart feil i kilden" : "har tall som er åpenbart feil i kilden"]);
    if (d.x) deler.push([d.x, d.x === 1 ? "har et tall som ikke vises" : "har tall som ikke vises"]);
    if (d.under) deler.push([d.under, "har færre enn " + (harAntall() ? st.min : MIN) + " " + bakTallet()]);
    if (!deler.length) return "";
    return NS.og(deler.map((x, j) => tall0(x[0]) + (j ? " " : x[0] === 1 ? " skole " : " skoler ") + x[1])) + ".";
  }
  function fotTekst() {
    const n = utvalg.med.length;
    if (n === 1) return "Listen har én skole.";
    return vist >= n ? "Alle " + tall0(n) + " skolene i listen vises." : "Viser " + tall0(vist) + " av " + tall0(n) + " skoler.";
  }
  function oppdaterFot() {
    const n = utvalg.med.length, igjen = n - vist, fot = NS.$(".listefot", rot);
    if (!fot) return;
    NS.$("p", fot).textContent = fotTekst();
    const flere = NS.$("[data-flere]", fot), alle = NS.$("[data-alle]", fot);
    flere.hidden = alle.hidden = igjen <= 0;
    if (igjen > 0) { flere.textContent = igjen > STEG ? "Vis " + STEG + " flere" : "Vis de siste " + tall0(igjen); alle.hidden = igjen <= STEG; alle.textContent = "Vis alle " + tall0(n); }
  }
  function tegnListe(valg) {
    const boks = el("l-liste"), def = NS.ind(st.tall) || {}, per = periode(), opp = st.sort === "opp", alfa = st.sort === "alfa";
    const d = (utvalg = del()), n = d.med.length, utenfor = utenforTekst(d), antallUtenfor = d.alle - n;
    vist = Math.min(FORSTE, n);
    let hode;
    if (!d.alle) hode = "Ingen " + hvem(2) + " " + omraade() + " er med på nettstedet.";
    else if (!n) hode = "Listen er tom.";
    else if (n === d.alle) hode = n === 1 ? "Listen viser den ene skolen som passer med valgene." : "Listen viser alle " + tall0(n) + " " + hvem(n) + " " + omraade() + ".";
    else hode = "Listen viser " + tall0(n) + " av " + tall0(d.alle) + " " + hvem(d.alle) + " " + omraade() + ".";
    const sortert = alfa ? "alfabetisk" : opp ? "lavest tall først" : "høyest tall først";
    /* Tallene om elevene er ikke justert for hvem de er. Det skal stå synlig over listen, ikke bare i forbeholdene. */
    const justert = ["miljo", "resultat", "naervaer"].indexOf(def.del) >= 0 ? "Tallene henger også sammen med hvem som går på skolen, og er ikke justert for det. " : "";
    let h = "<h3>Skolene i listen</h3>" + '<p class="liste__telling">' + esc(hode) +
      (utenfor ? " " + esc(utenfor) + (n ? (antallUtenfor === 1 ? " Den står ikke i listen." : " De står ikke i listen.") : "") : "") + "</p>";
    if (d.mellom) h += '<p class="liste__senk"><button type="button" class="knapp knapp--sekundar knapp--liten" data-senk>' +
      (d.mellom === 1 ? "Vis også skolen" : "Vis også " + tall0(d.mellom) + " skoler") + " med " + MIN + "–" + (st.min - 1) + " " + esc(bakTallet()) + "</button></p>";
    if (n) {
      const variant = NS.del(st.tall)[1];
      const omrekken = (n > 1 ? (alfa ? "Listen står alfabetisk. " : "Listen er sortert med " + sortert + ". Har skolene samme tall, står den med flest " + (harAntall() ? bakTallet() : "elever") + " først. Små skoler havner oftere øverst og nederst, fordi få elever gir større utslag. ") : "") + justert;
      h += (omrekken ? '<p class="liste__telling">' + omrekken + "</p>" : "") +
        NS.tabellramme('<table class="tabell listetabell"><caption class="sr">' + esc(NS.tallnavn(st.tall) + ", " + per + ". " + NS.storForbokstav(hvem(2)) + " " + omraade() + ", " + sortert + ".") + "</caption>" +
        '<thead><tr><th scope="col"' + (alfa ? ' aria-sort="ascending"' : "") + '>Skole</th><th scope="col" class="listetabell__kom">Kommune</th>' +
        '<th scope="col" class="h" aria-sort="' + (alfa ? "none" : opp ? "ascending" : "descending") + '"><button type="button" data-snu>' + esc(def.kort || st.tall) +
        '<span class="pilspiss" aria-hidden="true">' + (alfa ? "↕" : opp ? "↑" : "↓") + '</span><span class="sr">. ' + (alfa ? "Trykk for å sortere på tallet." : "Sortert med " + sortert + ". Trykk for å snu rekkefølgen.") + "</span></button>" +
        "<small>" + esc((variant && variant !== "alle" ? NS.variantnavn(variant) + ", " : "") + per) + "</small></th></tr></thead>" +
        '<tbody id="l-rader">' + d.med.slice(0, vist).map(radHtml).join("") + "</tbody></table>", NS.tallnavn(st.tall) + ", liste over skoler") +
        '<div class="listefot"><p></p><button type="button" class="knapp knapp--sekundar" data-flere></button><button type="button" class="knapp knapp--tekst" data-alle></button></div>';
    } else if (d.alle) {
      h += '<div class="infoboks"><p>Prøv et annet tall, et større område' + (d.under && st.min > MIN ? ", en lavere grense for minste antall" : "") +
        " eller en annen eierform. Tallene til hver skole står på siden til skolen.</p></div>";
    } else {
      h += '<div class="infoboks"><p>Prøv et større område, en annen eierform eller et annet trinn.</p></div>';
    }
    boks.innerHTML = h;
    oppdaterFot();
    el("l-status").textContent = hode;
    if (valg && valg.fokusSnu) { const b = NS.$("[data-snu]", boks); if (b) b.focus(); }
  }
  function visFlere(alle) {
    const fra = vist, n = utvalg.med.length;
    vist = alle ? n : Math.min(vist + STEG, n);
    el("l-rader").insertAdjacentHTML("beforeend", utvalg.med.slice(fra, vist).map(radHtml).join(""));
    oppdaterFot();
    el("l-status").textContent = fotTekst();
    /* Når knappene forsvinner, flyttes fokus til den første nye raden. */
    if (vist >= n) { const a = NS.$("#l-rader tr:nth-child(" + (fra + 1) + ") a", rot); if (a) a.focus(); }
  }

  function tegnVarsel() {
    el("l-varsel").innerHTML = ukjent.length
      ? '<div class="infoboks infoboks--obs"><p><strong>Adressen hadde et valg vi ikke kjenner igjen</strong> (' + esc(NS.og(ukjent)) + "). Vi viser standardvalget i stedet.</p></div>" : "";
  }
  /* «Trivsel, 7. trinn, Oslo – Lister – Norske skoler»: en delt lenke eller et bokmerke sier hvilken liste det er. */
  function settTittel() {
    const sted = st.kommune ? KOMMUNE[st.kommune].vis : st.fylke ? FYLKE[st.fylke].navn : "";
    const eier = st.eier === "P" ? "private skoler" : st.eier === "O" ? "offentlige skoler" : "";
    document.title = [st.tall ? NS.tallnavn(st.tall) : NS.gruppenavn(st.gruppe), sted, eier].filter(Boolean).join(", ") + " – Lister – Norske skoler";
  }
  function oppdater(valg) {
    synk(); tegnVarsel(); settTittel();
    if (!st.tall) { el("l-om").innerHTML = ""; el("l-liste").innerHTML = '<p class="dempet">Denne listen har ingen tall å vise.</p>'; return; }
    tegnOm(); tegnListe(valg); skrivAdresse(); NS.tegnet();
  }

  /* ================= Bytte av gruppe ================= */
  function hentGruppe(onske) {
    const nr = ++lopenr;
    liste = null; // feltene gjør ingenting før den nye listen er hentet
    synk();
    el("l-om").innerHTML = ""; el("l-liste").innerHTML = '<p class="laster" role="status">Henter listen …</p>';
    return NS.hentListe(st.gruppe).then((l) => {
      if (nr !== lopenr) return;
      liste = l; velgTall(onske, false); if (st.sort !== "alfa") st.sort = tallsort(st.tall); fyllTall(); fyllKommuner(); oppdater();
    }, (feil) => {
      if (nr !== lopenr) return;
      liste = null;
      el("l-liste").innerHTML = '<div class="infoboks infoboks--obs"><p><strong>Vi fikk ikke hentet listen.</strong> Sjekk nettforbindelsen og prøv igjen.</p>' +
        '<p><button type="button" class="knapp knapp--sekundar knapp--liten" data-igjen>Prøv igjen</button></p></div>';
      if (window.console) console.warn("Norske skoler: " + (feil && feil.message ? feil.message : feil));
    });
  }

  function koble() {
    rot.addEventListener("click", (e) => {
      const t = e.target.closest ? e.target : null; if (!t) return;
      if (t.closest("[data-senk]")) { ukjent = []; st.min = MIN; oppdater(); el("l-min").focus(); return; }
      const g = t.closest("[data-gruppe]");
      if (g) { if (g.dataset.gruppe !== st.gruppe || !liste) { ukjent = []; st.gruppe = g.dataset.gruppe; hentGruppe(st.tall); } return; }
      if (t.closest("[data-igjen]")) { hentGruppe(st.tall); return; }
      if (!liste) return;
      if (t.closest("[data-snu]")) { ukjent = []; st.sort = st.sort === "alfa" ? tallsort(st.tall) : st.sort === "opp" ? "ned" : "opp"; synk(); tegnVarsel(); tegnListe({ fokusSnu: true }); skrivAdresse(); NS.tegnet(); return; }
      if (t.closest("[data-flere]")) visFlere(false);
      else if (t.closest("[data-alle]")) visFlere(true);
    });
    rot.addEventListener("change", (e) => {
      const t = e.target; if (!t || !t.id || !liste) return;
      ukjent = [];
      if (t.id === "l-tall") { st.tall = t.value; st.sort = tallsort(st.tall); }
      else if (t.id === "l-fylke") { st.fylke = FYLKE[t.value] ? t.value : ""; st.kommune = ""; fyllKommuner(); }
      else if (t.id === "l-kommune") {
        st.kommune = KOMMUNE[t.value] ? t.value : "";
        if (st.kommune && FYLKE[KOMMUNE[st.kommune].fylke] && st.fylke !== KOMMUNE[st.kommune].fylke) { st.fylke = KOMMUNE[st.kommune].fylke; fyllKommuner(); }
      }
      else if (t.id === "l-eier") st.eier = t.value === "O" || t.value === "P" ? t.value : "";
      else if (t.id === "l-min") st.min = Math.max(MIN, Number(t.value) || STANDARD);
      else if (t.id === "l-sort") st.sort = SORT.indexOf(t.value) >= 0 ? t.value : "alfa";
      else return;
      oppdater();
    });
  }

  /* ================= Oppstart ================= */
  NS.side(function (meta) {
    M = meta; rot = el("lister");
    lesAdresse();
    NS.laster(rot, "Henter listen …");
    return Promise.all([NS.hentSok(), NS.sokeindeks(), NS.hentLand(), NS.hentListe(st.gruppe)]).then((d) => {
      byggSteder(d[0], d[1]); LAND = d[2]; liste = d[3];
      rot.innerHTML = skall();
      koble();
      velgTall(onsket.tall, true); startsort();
      fyllFylker(); fyllKommuner(); fyllTall(); fyllMin();
      oppdater();
    }).catch((feil) => NS.feil(rot, feil, "listen"));
  });
})();
