/* Skolesiden: skole.html?id=<organisasjonsnummer>

   Siden henter meta.json, skolefilen, kommunefilen, fylkesfilen og land.json, og viser i denne rekkefølgen:
   hodet, «Skolens bidrag», «Kort oversikt», «Tallene hver for seg» (med «Fag og SFO ved skolen» eller «Programområder ved skolen», og «Elever og lærere»),
   «Skoler av samme type og størrelse», «Skoler i nærheten» og «Slik leser du tallene».
   Alt som formaterer tall og tegner komponenter, ligger i kjerne.js. */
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
  /* Er skjermen smal når siden tegnes? Da ligger figurer, fordelinger og lange lister bak en lenke, så siden blir kortere. */
  const smal = () => !!window.matchMedia && window.matchMedia("(max-width: 620px)").matches;
  const serie = (fil, nokkel) => (fil && fil.tall && fil.tall[nokkel] && fil.tall[nokkel].s) || null;

  /* Fylker med bare én kommune (Oslo) har samme tall som kommunen. Da vises bare den ene. */
  const enKommune = () => !!F && (F.kommuner || []).length === 1;
  /* Skoleårene («2023-24») holdes samlet på én linje. Tar vanlig tekst og gir HTML. */
  const medAar = (t) => esc(t).replace(/\d{4}-\d{2}/g, (m) => '<span class="ubrutt">' + m + "</span>");
  const liten = (t) => (t ? t.charAt(0).toLowerCase() + t.slice(1) : "");
  const punktliste = (l) => '<ul class="punkter liten">' + l.map((t) => "<li>" + esc(t) + "</li>").join("") + "</ul>";

  /* Enkeltspørsmålene i Elevundersøkelsen og tallet de inngår i. Overgang til påbygg står sammen med overgang til bedrift. */
  const UNDER = { "eu.laerer_bryr_seg": "eu.stotte_laerer", "eu.laerer_hjelp": "eu.stotte_laerer", "eu.elevforslag": "eu.elevdemokrati", "vovergang.yrk.til_paabygg": "vovergang.yrk.til_bedrift" };
  const erDelt = (ind) => /^(studieforberedende|yrkesfag)$/.test((M.ind[ind] || {}).rolle || "");
  /* Tallene som hører under et annet tall: spørsmålene bak det, eller studieforberedende og yrkesfag hver for seg.
     De delte tallene tas med bare når skolen har begge delene. Ellers er delen det samme som det samlede tallet. */
  function undertall(nokkel) {
    const d = NS.del(nokkel), ut = [], delte = [];
    Object.keys(M.ind).forEach((i) => {
      const n = NS.nokkel(i, d[1]);
      if (!S.tall[n]) return;
      if (UNDER[i] === d[0]) ut.push(n);
      else if (erDelt(i) && M.ind[i].til === d[0]) { const rad = NS.siste(S.tall[n], n), k = NS.cellekode(rad ? rad[1] : null); if (k !== "null" && k !== "g") delte.push(n); }
    });
    return ut.concat(delte.length > 1 ? delte : []);
  }
  /* Navnet på et tall når det står under et annet. */
  function undernavn(n) {
    const i = NS.del(n)[0], d = M.ind[i] || {};
    return erDelt(i) ? NS.storForbokstav(d.rolle).replace("eforb", "e\u00adforb") : i === "vovergang.yrk.til_paabygg" ? "Til påbygg" : d.kort || i;
  }
  function undertittel(n) {
    const i = NS.del(n)[0];
    return erDelt(i) ? "Studieforberedende og yrkesfag hver for seg" : /^eu\./.test(i) ? "Spørsmål som inngår i tallet" : "Elever på yrkesfag kan også gå videre til påbygg";
  }

  /* Elevtallet: én del for grunnskolen og én for videregående. En skole med begge har videregående i elever.vgs. */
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
    const l = [["#bidrag", "Skolens bidrag"]].concat(oversiktgrupper().length ? [["#oversikt", "Kort oversikt"]] : [],
      [].concat.apply([], M.deler.map((d) => (d.id === "om" ? [["#del-tilbud", tilbudnavn()], ["#del-om", ELEVER]] : [["#del-" + d.id, d.navn]]))),
      [["#like", "Samme type og størrelse"], ["#naer", "I nærheten"], ["#lese", "Slik leser du tallene"]]);
    return '<div class="undermeny-feste"><nav class="ramme undermeny" aria-label="Innhold på siden">' + l.map((x) => '<a href="' + x[0] + '">' + esc(x[1]) + "</a>").join("") + "</nav></div>";
  }
  const ELEVER = "Elever og lærere";
  /* Listene viser hva elevene har i år, ikke hva skolen tilbyr. Navnet følger det som finnes for skolen. */
  function tilbudnavn() {
    const t = S.tilbud || {}, l = [t.fag || !(t.sfo || harGruppe("vgs")) ? "fag" : "", t.sfo ? "SFO" : "", harGruppe("vgs") ? "programområder" : ""].filter(Boolean);
    return NS.storForbokstav(og(l)) + " ved skolen";
  }

  /* ================= b. Kort oversikt ================= */
  /* Hovedtallene med tall, samlet per gruppe. Bare tall som står lenger ned, og samme år, antall og ord som der.
     Tallene for hele grunnskolen står i den første tabellen, så de ikke får en nesten tom tabell for seg selv. */
  function oversiktgrupper() {
    const ut = ["b", "u", "vgs"].filter(harGruppe).map((g) => [g, NS.nokler(g).hoved]);
    if (harGs() && ut.length) ut[0][1] = ut[0][1].concat(NS.nokler("gs").hoved);
    return ut.map((x) => [x[0], x[1].filter((n) => { const rad = NS.siste(S.tall[n], n); return !!rad && NS.erTall(rad[1]); }), x[1].length]).filter((x) => x[1].length);
  }
  /* En rad med skolens tall, landets tall for samme år, og ordet for forskjellen der usikkerheten er kjent.
     navn er HTML. brukt samler kodene for celler uten tall. Under 620 piksler står ordet på en egen linje. */
  function motlandet(n, navn, under, brukt, id) {
    const post = S.tall[n], per = NS.sistePeriode(n), rad = NS.siste(post, n), land = NS.rad(serie(L, n), per);
    const ord = post.nv ? NS.nivaaord(post.nv, n) : post.faa ? NS.storForbokstav(NS.faaord(n)) : "";
    const td = (rd) => { const k = NS.cellekode(rd ? rd[1] : null); if (k !== "tall") brukt[k] = 1; return '<td role="cell" class="h">' + NS.celle(rd, n, { kort: true }) + "</td>"; };
    return '<tr role="row"' + (id ? ' id="' + id + '"' : "") + ' data-nokkel="' + esc(n) + '"><th role="rowheader" scope="row">' + navn + (under ? "<small>" + medAar(under) + "</small>" : "") + "</th>" + td(rad) + td(land) +
      '<td role="cell" class="mottabell__ord">' + esc(ord) + "</td></tr>";
  }
  const MOTHODE = '<thead role="rowgroup"><tr role="row"><th role="columnheader" scope="col">Tall</th><th role="columnheader" scope="col" class="h">Skolen</th><th role="columnheader" scope="col" class="h">Landet</th><th role="columnheader" scope="col" class="mottabell__ord">Mot landet</th></tr></thead>';
  /* Har ingen av radene et ord om forskjellen fra landet, tas den kolonnen bort. */
  const mottabell = (etikett, kropp) => NS.tabellramme('<table role="table" class="tabell tabell--tett mottabell' + (/mottabell__ord">[^<]/.test(kropp) ? "" : " mottabell--uten") + '"><caption class="sr">' + esc(etikett) + "</caption>" + MOTHODE + kropp + "</table>", etikett);

  /* Opptellingen av Elevundersøkelsen: hvor mange temaer som ligger over, omtrent som og under landet. Den teller bare ordene som
     allerede står ved hvert tall. Ingenting legges sammen til et snitt, for det fraråder Utdanningsdirektoratet.
     Enkeltspørsmålene er ikke med, fordi de inngår i temaene. Støtte hjemmefra er ikke med, fordi den ikke handler om skolen. */
  const TEMA = ["trivsel", "stotte_laerer", "mestring", "motivasjon", "mobbing", "faglig_utfordring", "vurdering_for_laering", "laeringskultur", "elevdemokrati", "felles_regler", "veiledning_ungdomsskolen"];
  function opptelling(g) {
    const vis = ((M.ind["eu.trivsel"] || {}).vis || {})[g], t = vis && vis.hoved && vis.hoved[0];
    if (!t || !S.tall["eu.trivsel|" + t]) return "";
    const ut = { over: [], som: [], under: [], uten: [] };
    TEMA.forEach((x) => {
      const i = "eu." + x, d = M.ind[i], post = S.tall[NS.nokkel(i, t)];
      if (!d || !d.vis || !d.vis[g] || NS.sistePeriode(NS.nokkel(i, t)) !== NS.sistePeriode("eu.trivsel|" + t)) return;
      const nv = post && post.nv, lav = d.lavBedre === true;    // mobbing: lavere enn landet teller som over
      ut[nv === "som" ? "som" : nv === "over" ? (lav ? "under" : "over") : nv === "under" ? (lav ? "over" : "under") : "uten"].push(lav ? "lite mobbing" : liten(d.kort));
    });
    const antall = ut.over.length + ut.som.length + ut.under.length, tittel = "Elevundersøkelsen, " + NS.variantnavn(t) + ", " + NS.sistePeriode("eu.trivsel|" + t);
    /* Mobbing heter «lite mobbing» bare når den teller som over. */
    const navn = (l, ord) => l.map((x) => (x === "lite mobbing" && ord !== "over" ? "mobbing" : x));
    if (!antall) return '<div class="opptelling"><p class="opptelling__tittel">' + medAar(tittel) + "</p><p>Vi kan ikke telle opp temaene, fordi tallene er skjermet, bygger på få svar eller ikke er publisert. Det sier ikke noe om skolen.</p></div>";
    const del = (n, ord) => "<li><b>" + n + "</b> " + ord + "</li>";
    const linje = (navnet, l) => (l.length ? "<div><dt>" + navnet + "</dt><dd>" + esc(NS.storForbokstav(og(l))) + "</dd></div>" : "");
    return '<div class="opptelling" data-opptelling="' + g + '"><p class="opptelling__tittel">' + medAar(tittel) + '</p><ul class="opptelling__tall">' +
      del(ut.over.length, ut.over.length === 1 ? "tema over landet" : "temaer over landet") + del(ut.som.length, "omtrent som landet") + del(ut.under.length, "under landet") + "</ul>" +
      '<details class="mer"><summary>Vis temaene</summary><dl class="opptelling__tema">' + linje("Over landet", navn(ut.over, "over")) + linje("Omtrent som landet", navn(ut.som)) + linje("Under landet", navn(ut.under)) + linje("Ikke talt med", navn(ut.uten)) + "</dl>" +
      '<p class="cellenote">Vi teller ordene som står ved hvert tema. Vi regner ikke ut et snitt, for det fraråder Utdanningsdirektoratet. Færre mobbede enn i landet teller som over, og flere teller som under.' +
      (ut.uten.length ? " Temaer uten ord er skjermet, bygger på få svar eller mangler tall." : "") + "</p></details></div>";
  }

  function oversiktSeksjon() {
    const grupper = oversiktgrupper();
    if (!grupper.length) return "";
    const ordene = grupper.some((x) => x[1].some((n) => S.tall[n].nv));
    const flere = (S.grupper || []).length > 1, mangler = grupper.some((x) => x[1].length < x[2]) || grupper.length < (S.grupper || []).length;
    const tabell = (g, nokler) => {
      const navn = NS.gruppenavn(g), etikett = "Hovedtallene for " + navn.toLowerCase() + ", ved siden av landet";
      const kropp = M.deler.map((d) => {
        const n = nokler.filter((x) => (NS.ind(x) || {}).del === d.id);
        return !n.length ? "" : '<tbody role="rowgroup"><tr role="row" class="gruppeskille"><th role="rowheader" scope="rowgroup" colspan="4">' + esc(d.id === "om" ? ELEVER : d.navn) + "</th></tr>" + n.map((x) => {
          const v = NS.del(x)[1], hele = v === "alle" ? (NS.gruppe(x) === "gs" && flere ? "Hele grunnskolen" : "") : NS.variantnavn(v);
          return motlandet(x, '<a href="#' + kortId(x) + '">' + esc((NS.ind(x) || {}).kort || x) + "</a>", [hele, NS.sistePeriode(x)].filter(Boolean).join(", "), {}, "");
        }).join("") + "</tbody>";
      }).join("");
      return "<div>" + (flere ? "<h3>" + esc(navn) + "</h3>" : "") + opptelling(g) + mottabell(etikett, kropp) + "</div>";
    };
    return '<section id="oversikt" class="oversikt" data-km="oversikt" data-km-tittel="Kort oversikt"><h2>Kort oversikt</h2>' +
      "<p>Hovedtallene for skolen ved siden av landet. <strong>Tallene er ikke justert for hvem som går på skolen.</strong> Trykk på en rad for å se kommunen, fylket og tidligere år." +
      (ordene ? " Der det ikke står noe ord om forskjellen fra landet, vet vi ikke nok til å si om forskjellen er reell." : "") + "</p>" +
      '<div class="oversikt__grupper">' + grupper.map((x) => tabell(x[0], x[1])).join("") + "</div>" +
      (mangler ? '<p class="cellenote">Noen av hovedtallene er ikke med her, fordi de er skjermet eller ikke publisert for denne skolen. De står lenger ned.</p>' : "") + "</section>";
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
  /* Et felt som er åpent på brede skjermer og lukket på smale. */
  const felt = (tittel, inn) => '<details class="mer"' + (smal() ? "" : " open") + "><summary>" + esc(tittel) + "</summary>" + inn + "</details>";
  /* Merket øverst, og grunnlaget rett under (bestemt av eieren). Resten kan åpnes. alene: skolen har bare denne trinngruppen,
     så fordelingen får plass ved siden av på brede skjermer. */
  function bidragMedTall(post, alene) {
    const navn = NS.variantnavn(post.trinn), rader = fordelingsrader(post);
    const fordeling = !rader.length ? "" : '<p class="dempet liten">Skoler med ' + esc(navn) + ", perioden " + esc(post.periode) + ". Skoler uten skolebidrag er talt med som «uten tall».</p>" + NS.bidragfordeling(rader, post.status);
    const historikk = (post.historikk || []).length ? '<details class="mer"><summary>Vis tidligere perioder<span class="sr">, ' + esc(navn) + "</span></summary>" + NS.bidraghistorikk(post.historikk, "Skolebidrag for " + navn + " i tidligere perioder") + "</details>"
      : '<p class="dempet liten bidragkort__ingen">Skolen har ikke skolebidrag for tidligere perioder.</p>';
    return '<article class="bidragkort' + (alene ? " bidragkort--alene" : "") + '" data-trinn="' + esc(post.trinn) + '"><div><h3>' + esc(navn) + "</h3>" +
      '<p class="bidragkort__utfall">' + NS.bidragmerke(post.status, true) + "</p>" +
      '<p class="bidragkort__udir">' + esc(NS.bidragsetning(post.status)) + "</p>" + NS.bidraggrunnlag(post) + "</div><div>" +
      (alene && !smal() ? NS.bidragfigur(post) + "<h4>Slik fordeler skolene seg</h4>" + fordeling
        : '<details class="mer"><summary>Vis figur og andre skoler<span class="sr">, ' + esc(navn) + "</span></summary>" + NS.bidragfigur(post) + "<h4>Slik fordeler skolene seg</h4>" + fordeling + "</details>") +
      historikk + "</div></article>";
  }
  /* Skoler uten skolebidrag får samme korte tekst, uansett eier og skoleslag. Bare grunnen er ulik. */
  const UTENGRUNN = {
    ikke_beregnet: "Utdanningsdirektoratet publiserer ikke skolebidrag når færre enn 20 elever er med, når skolen bare har resultater for den ene av de to årgangene, når over halvparten av elevene mangler tidligere resultater, eller når skolen er en internasjonal skole.",
    privat: "Utdanningsdirektoratet publiserer ikke skolebidrag for den enkelte private skole (sist for 2018+2019).",
    vgs: "Utdanningsdirektoratet har ikke publisert skolebidrag for videregående skoler siden 2019–20."
  };
  /* Samletallet for private skoler får bare denne teksten, aldri merket «Over forventet», så det ikke leses som skolens utfall. */
  const MOT = { over: "over snittet i landet", som: "ikke forskjellig fra snittet i landet", under: "under snittet i landet" };
  function samletall(poster) {
    const finn = (fil, trinn) => ((fil && fil.bidrag) || []).filter((b) => b.trinn === trinn && b.utvalg === "priv" && NS.erTall(b.v))[0] || null;
    const t = (v) => NS.tall(v, NS.BIDRAGDES), rader = poster.map((p) => [p.trinn, finn(L, p.trinn), finn(F, p.trinn)]).filter((x) => x[1] || x[2]);
    if (!rader.length) return "";
    const visF = rader.some((x) => x[2]), perioder = [].concat.apply([], rader.map((x) => [x[1], x[2]])).filter(Boolean).map((p) => p.periode).filter((p, k, l) => l.indexOf(p) === k);
    const celle = (p) => "<td>" + (!p ? "Vises ikke" : "<b>" + esc(t(p.v)) + "</b><small>" + (NS.erTall(p.lav) && NS.erTall(p.hoy) ? "usikkerhet fra " + esc(t(p.lav) + " til " + t(p.hoy)) : "") + "</small><small>" + esc(MOT[p.status] || "") + "</small>" + (NS.erTall(p.n) ? "<small>" + esc(NS.tall(p.n, 0)) + " elever</small>" : "")) + "</td>";
    return '<details class="mer samletall"><summary>Vis samletall for alle private skoler</summary>' +
      '<p class="infoboks infoboks--obs"><strong>Dette er ikke skolens tall.</strong> Det er Utdanningsdirektoratets skolebidrag for alle private skoler regnet samlet, for ' + esc(og(perioder)) + ". Det sier ikke noe om denne skolen.</p>" +
      NS.tabellramme('<table class="tabell tabell--tett"><caption class="sr">Samletall for private skoler. Ikke denne skolens tall</caption><thead><tr>' +
      '<th scope="col">Trinn</th><th scope="col">Private i landet</th>' + (visF ? '<th scope="col">Private i ' + esc(S.fylke.navn) + "</th>" : "") + "</tr></thead><tbody>" +
      rader.map((x) => '<tr><th scope="row">' + esc(NS.variantnavn(x[0])) + "</th>" + celle(x[1]) + (visF ? celle(x[2]) : "") + "</tr>").join("") + "</tbody></table>", "Samletall for private skoler") +
      (rader.some((x) => !x[2]) ? '<p class="cellenote">Samletallet for fylket vises bare når flere private skoler i fylket har trinnene.</p>' : "") + "</details>";
  }
  /* uten: [{ grunn, trinn: [navn] }]. delvis: skolen har skolebidrag for andre trinn. */
  function bidragUten(uten, delvis, poster) {
    const navn = [].concat.apply([], uten.map((u) => u.trinn)), hist = poster.filter((p) => (p.historikk || []).length), priv = poster.filter((p) => p.status === "privat");
    return '<div class="bidraguten"><p><strong>Skolen har ikke skolebidrag' + (delvis && navn.length ? " for " + esc(og(navn)) : "") + ".</strong> " +
      esc(uten.map((u) => UTENGRUNN[u.grunn]).join(" ")) + "</p>" +
      "<p>" + (delvis ? "Det sier ingenting om skolen." : "Derfor får skolen ingen samlet vurdering, og vi kan ikke si hva den selv tilfører. Det sier ingenting om skolen. Tallene under vises hver for seg. De henger også sammen med hvem som går på skolen.") + "</p>" +
      (priv.length ? samletall(priv) : "") +
      (hist.length ? '<details class="mer"><summary>Vis skolebidrag fra tidligere perioder</summary>' + hist.map((p) => "<h3>" + esc(NS.variantnavn(p.trinn)) + "</h3>" + NS.bidraghistorikk(p.historikk, "Skolebidrag for " + NS.variantnavn(p.trinn) + " i tidligere perioder")).join("") + (delvis ? "" : '<div class="infoboks">' + NS.bidragforbehold(true) + "</div>") + "</details>" : "") + "</div>";
  }
  function bidragSeksjon() {
    const poster = S.bidrag || [], medTall = poster.filter((p) => /^(over|som|under)$/.test(p.status)), rest = poster.filter((p) => medTall.indexOf(p) < 0), uten = [];
    ["ikke_beregnet", "privat"].forEach((g) => { const l = rest.filter((p) => p.status === g); if (l.length) uten.push({ grunn: g, trinn: l.map((p) => NS.variantnavn(p.trinn)) }); });
    /* Grunnskoler uten elevtall og uten tall har ingen poster. De får samme tekst som andre skoler uten skolebidrag. */
    if (!poster.length && harGs()) uten.push({ grunn: S.eierform === "P" ? "privat" : "ikke_beregnet", trinn: [] });
    if (harGruppe("vgs") || S.bidragGrunn === "vgs") uten.push({ grunn: "vgs", trinn: ["videregående"] });
    return '<section id="bidrag" data-km="bidrag" data-km-tittel="Skolens bidrag"><h2>Skolens bidrag</h2>' +
      "<p>" + esc(NS.BIDRAGHVA) + "</p>" +
      (medTall.length ? '<div class="bidragrutenett">' + medTall.map((p) => bidragMedTall(p, medTall.length === 1)).join("") + "</div>" : "") +
      (uten.length ? bidragUten(uten, medTall.length > 0, rest) : "") +
      (medTall.length ? (smal() ? '<p class="bidraglesing">Skolebidraget kan ikke brukes til å sammenligne to skoler, eller samme skole fra år til år.</p>' : "") +
        felt("Slik skal skolebidraget leses", '<div class="infoboks">' + NS.bidragforbehold(true).replace(/^<h3>.*?<\/h3>/, "") + "</div>") : "") +
      "</section>";
  }

  /* ================= d. Tallene hver for seg ================= */
  /* Kolonnene med kommunen, fylket og landet for samme periode. */
  function kolonner(nokkel, periode, skolerad) {
    const ut = [{ navn: "Skolen", rad: skolerad, egen: true }];
    const k = serie(K, nokkel), f = serie(F, nokkel), vgs = NS.gruppe(nokkel) === "vgs";
    const visK = K && !(vgs && !k) && !(sammeSted() && !k && f), ett = visK && (sammeSted() || enKommune());
    if (visK) ut.push({ navn: NS.stedsnavn("kommune", S.kommune), rad: NS.rad(k, periode) });
    if (F && !ett) ut.push({ navn: NS.stedsnavn("fylke", S.fylke), rad: NS.rad(f, periode) });
    ut.push({ navn: "Landet", rad: NS.rad(serie(L, nokkel), periode) });
    return ut;
  }
  /* Tidsserien og forklaringen, som tegnes først når leseren åpner dem. Hører det andre tall under dette, kan de åpnes her. */
  function utvikling(nokkel, medRad, medUnder) {
    const post = S.tall[nokkel] || {}, per = NS.sistePeriode(nokkel);
    const m = (S.mestring || {})[nokkel];
    return (medRad ? '<div class="mer__bred">' + NS.sammenligningsrad({ nokkel: nokkel, periode: per, kolonner: kolonner(nokkel, per, NS.rad(post.s, per)) }) + "</div>" : "") +
      NS.tidsserie({ nokkel: nokkel, serier: [{ navn: "Skolen", s: post.s || [] }, { navn: "Landet", s: serie(L, nokkel) || [], ref: true }] }) +
      NS.forklaringsboks(nokkel) +
      (m ? NS.mestringhistorikk(nokkel, m.s, "skolen") + fylkemestring(nokkel) : "") +
      (medUnder ? undertall(nokkel).map((n) => '<details class="mer mer__bred" data-lat="' + NS.lat(() => utvikling(n, true)) + '"><summary>Utvikling, forklaring og kilde: ' + esc(undernavn(n)) + '</summary><div class="lat__inn mer__inn"></div></details>').join("") : "");
  }
  /* Fylkets fordeling på mestringsnivå, ved siden av landets. Kommunen har ikke slike tall. */
  function fylkemestring(nokkel) {
    const per = ((M.mestring || {}).siste || {})[nokkel], f = F && F.mestring && F.mestring[nokkel], l = L.mestring && L.mestring[nokkel];
    const h = NS.mestring({ nokkel: nokkel, periode: per, rader: [{ navn: NS.stedsnavn("fylke", S.fylke), rad: f ? NS.rad(f.s, per) : null }, { navn: "Landet", rad: l ? NS.rad(l.s, per) : null }] });
    return h ? '<div class="mer__bred">' + h + "</div>" : "";
  }
  /* Små linjer under tallet: fritatt og ikke deltatt for prøven. Grunnen til at en andel ikke vises, står én gang. */
  function smaalinjer(nokkel, periode) {
    const d = NS.del(nokkel), ut = [], grunn = {}, deltok = (NS.rad((S.tall[nokkel] || {}).s, periode) || [])[2];
    Object.keys(M.ind).forEach((i2) => {
      const d2 = M.ind[i2], n2 = NS.nokkel(i2, d[1]), post = S.tall[n2];
      if (!post || d2.til !== d[0] || !/^(fritatt|ikke_deltatt)$/.test(d2.rolle || "")) return;
      const rad = NS.rad(post.s, periode), skjult = !!rad && rad[1] === "x";
      /* Deltok minst fem elever, er det ikke regelen om få elever som gjelder. Da står bare den andre grunnen. */
      if (skjult) grunn[NS.visesikke(n2, "skole").replace(NS.erTall(deltok) && deltok >= 5 ? / Den vises heller ikke når den gjelder færre enn 5 elever på trinnet\./ : "", "")] = 1;
      ut.push("<li>" + (skjult ? esc(d2.kort + ": " + NS.celletekst("x")) : smaalinje(n2, d2.kort, rad, true)) + "</li>");
    });
    Object.keys(grunn).forEach((t) => ut.push('<li class="tallkort__grunn">' + esc(t) + "</li>"));
    return ut.length ? '<ul class="tallkort__smaa">' + ut.join("") + "</ul>" : "";
  }
  function smaalinje(nokkel, navn, rad, kort) {
    const c = rad ? rad[1] : null;
    return esc(navn) + ": " + (NS.erTall(c) ? "<b>" + esc(NS.verdi(c, nokkel)) + "</b>" + (NS.erTall(rad[2]) ? " (" + esc(NS.antall(rad[2], nokkel)) + ")" : "") : esc(NS.celletekst(c, kort)) + (c === "x" ? ". " + esc(NS.visesikke(nokkel, "skole")) : ""));
  }
  /* Svarprosenten gjelder hele Elevundersøkelsen for trinnet, og står derfor én gang over tallene. */
  function svarprosent(grupper) {
    return grupper.map((g) => {
      const vis = ((M.ind["eu.deltakelse"] || {}).vis || {})[g], v = vis && vis.hoved && vis.hoved[0], n = v && NS.nokkel("eu.deltakelse", v), post = n && S.tall[n];
      if (!post) return "";
      const rad = NS.siste(post, n), navn = "Svarprosent i Elevundersøkelsen på " + NS.variantnavn(v) + " i " + NS.sistePeriode(n);
      return '<div class="tallkort__svar">' + (rad && rad[1] === "x" ? '<details class="mer"><summary>' + esc(navn + ": " + NS.celletekst("x").toLowerCase()) + "</summary><p>" + esc(NS.visesikke(n, "skole")) + "</p></details>" : smaalinje(n, navn, rad)) + "</div>";
    }).join("");
  }
  /* Tallene som hører under et annet tall, med landet ved siden av. */
  function undertabell(nokkel) {
    const liste = undertall(nokkel);
    if (!liste.length) return "";
    const brukt = {}, sporsmal = /^eu\./.test(nokkel), xer = {};
    const rader = liste.map((n) => {
      const rad = NS.siste(S.tall[n], n); if (rad && rad[1] === "x") xer[NS.visesikke(n, "skole")] = 1;
      return motlandet(n, esc(undernavn(n)), NS.sistePeriode(n) !== NS.sistePeriode(nokkel) ? NS.sistePeriode(n) : "", brukt, kortId(n));
    }).join("");
    delete brukt.x;
    return '<div class="under"><p class="under__tittel">' + esc(undertittel(liste[0])) + "</p>" + mottabell(undertittel(liste[0]) + ": " + tallnavn(nokkel), '<tbody role="rowgroup">' + rader + "</tbody>") +
      (sporsmal && liste.length > 1 ? '<p class="cellenote">Spørsmålene har ulike svaralternativer. Tallene kan derfor ikke sammenlignes med hverandre.</p>' : "") + NS.cellenote(brukt) +
      Object.keys(xer).map((t) => '<p class="cellenote">Vises ikke: ' + esc(t) + "</p>").join("") + "</div>";
  }
  /* Fordelingen på mestringsnivå for prøven: skolen, og landet rett under. */
  function mestring(nokkel) {
    const m = (S.mestring || {})[nokkel], per = ((M.mestring || {}).siste || {})[nokkel];
    if (!m || !per) return "";
    const rad = NS.rad(m.s, per), l = L.mestring && L.mestring[nokkel], c = rad ? rad[1] : null;
    if (!Array.isArray(c)) return '<p class="tallkort__om">Mestringsnivå: ' + esc(NS.celletekst(c)) + (c === "x" ? ". " + esc(NS.visesikke(nokkel, "skole")) : "") + "</p>";
    return NS.mestring({ nokkel: nokkel, periode: per, rader: [{ navn: "Skolen", rad: rad, egen: true }, { navn: "Landet", rad: l ? NS.rad(l.s, per) : null }] });
  }
  function tallkort(nokkel, h) {
    const post = S.tall[nokkel], per = NS.sistePeriode(nokkel), rad = NS.siste(post, nokkel), c = rad ? rad[1] : null;
    const navn = "<" + h + ' class="tallkort__navn">' + tallnavn(nokkel, true) + "</" + h + ">";
    if (!NS.erTall(c)) {
      return '<div class="tallkort tallkort--tom" id="' + kortId(nokkel) + '" data-nokkel="' + esc(nokkel) + '">' + navn + "<p>" + esc(NS.celletekst(c)) + (per ? " (" + esc(per) + ")" : "") + "</p>" +
        (c === "x" ? '<p class="tallkort__hvorfor">' + esc(NS.visesikke(nokkel, "skole")) + "</p>" : "") + undertabell(nokkel) +
        '<details class="mer" data-lat="' + NS.lat(() => utvikling(nokkel, true, true)) + '"><summary>Vis kommunen, fylket, landet og tidligere år</summary><div class="lat__inn mer__inn"></div></details></div>';
    }
    const g = NS.gruppe(nokkel), enhet = NS.enhet(nokkel), n = NS.antall(rad[2], nokkel);
    const fLand = ((L.ford || {})[g] || {})[nokkel] || null, fLike = post.like || null;
    const merke = post.faa ? null : c;
    const dom = NS.domene([c].concat(fLand ? [fLand[0], fLand[2]] : [], fLike ? [fLike[0], fLike[2]] : []));
    const note = post.faa ? "Skolen er ikke plassert på streken, fordi tallet bygger på " + NS.faaord(nokkel) + "." : "";
    const streker = NS.fordelingsstrek({ nokkel: nokkel, navn: NS.storForbokstav(NS.gruppeflertall(g)) + " i landet", ford: fLand, verdi: merke, domene: dom, note: note }) +
      NS.fordelingsstrek({ nokkel: nokkel, navn: "Skoler av samme type og størrelse", ford: fLike, verdi: merke, domene: dom, egen: true });
    const pnote = NS.periodenote(nokkel, per), kort = smal();
    const lat = NS.lat(() => (kort ? '<div class="mer__bred strekboks">' + NS.strekforklaring() + streker + "</div>" : "") + utvikling(nokkel, false, true));
    return '<div class="tallkort" id="' + kortId(nokkel) + '" data-nokkel="' + esc(nokkel) + '"><div class="tallkort__hode">' + navn + "<span>" + (NS.erInntak(nokkel) ? '<span class="lapp">Målt ved starten av 8. trinn</span> ' : "") + NS.nivaamerke(post.nv, nokkel) + "</span></div>" +
      '<div class="tallkort__kropp"><div>' +
      '<p class="tallkort__verdi">' + esc(NS.verdi(c, nokkel)) + "</p>" +
      '<p class="tallkort__om">' + [per, n].filter(Boolean).map((t) => '<span class="ubrutt">' + esc(t) + "</span>").concat(enhet ? [esc(enhet).replace("skala 1–5", '<span class="ubrutt">skala 1–5</span>')] : []).join(" · ") + "</p>" +
      (pnote ? '<p class="tallkort__om">' + esc(pnote) + "</p>" : "") +
      (post.iv && NS.erTall(post.iv[0]) && NS.erTall(post.iv[1]) ? '<p class="tallkort__om">Usikkerhet: fra ' + esc(NS.tall(post.iv[0], 1)) + " til " + esc(NS.tall(post.iv[1], 1)) + "</p>" : "") +
      (post.faa ? '<p class="tallkort__faa">' + esc(NS.faatekst(nokkel)) + "</p>" : "") +
      ((NS.ind(nokkel) || {}).lavBedre === true ? '<p class="tallkort__lav">' + esc(NS.LAVBEDRE) + "</p>" : "") +
      smaalinjer(nokkel, per) + NS.merker(nokkel) + "</div>" +
      '<div class="tallkort__sml">' + NS.sammenligningsrad({ nokkel: nokkel, periode: per, kolonner: kolonner(nokkel, per, rad) }) + (kort ? "" : streker) + "</div></div>" +
      mestring(nokkel) + undertabell(nokkel) +
      '<details class="mer" data-lat="' + lat + '"><summary>' + (kort ? "Vis fordeling, utvikling og forklaring" : "Vis utvikling, forklaring og kilde") + '<span class="sr">: ' + esc(tallnavn(nokkel)) + '</span></summary><div class="lat__inn mer__inn"></div></details></div>';
  }
  /* Hovedtall uten tall for skolen: samlet etter grunnen, med én linje per tall som kan åpnes. */
  function tomliste(liste) {
    const grupper = [];
    liste.forEach((n) => {
      const rad = NS.siste(S.tall[n], n), c = rad ? rad[1] : null, kode = NS.cellekode(c);
      const tekst = NS.setning(NS.celletekst(c)) + (kode === "s" ? " Et skjermet tall sier ikke noe om skolen." : kode === "x" ? " " + NS.visesikke(n, "skole") : "");
      let g = grupper.filter((x) => x.tekst === tekst)[0];
      if (!g) { g = { tekst: tekst, n: [] }; grupper.push(g); }
      g.n.push(n);
    });
    return grupper.map((g) => '<div class="tomliste"><p>' + esc(g.tekst) + "</p>" + g.n.map((n) => '<details class="mer" id="' + kortId(n) + '" data-nokkel="' + esc(n) + '" data-lat="' + NS.lat(() => utvikling(n, true, true)) + '"><summary>' + esc(tallnavn(n)) + ' <span class="dempet ubrutt">' + esc(NS.sistePeriode(n) || "") + '</span><span class="sr">. Vis kommunen, fylket, landet og tidligere år</span></summary><div class="lat__inn mer__inn"></div></details>').join("") + "</div>").join("");
  }
  /* Tabellen bak «Vis flere tall». Tall som hører under et annet, står rett etter det. */
  function fleretabell(liste0, tittel) {
    const liste = [], over = {};
    liste0.forEach((n) => { if (liste.indexOf(n) >= 0) return; liste.push(n); undertall(n).forEach((u) => { if (liste.indexOf(u) < 0) { liste.push(u); over[u] = n; } }); });
    const vgs = liste.every((n) => NS.gruppe(n) === "vgs"), visK = K && !(vgs && !liste.some((n) => serie(K, n))) && !(sammeSted() && F && !liste.some((n) => serie(K, n)));
    const visF = F && !(visK && (sammeSted() || enKommune())), brukt = {}, kNavn = NS.stedsnavn("kommune", S.kommune), fNavn = NS.stedsnavn("fylke", S.fylke);
    const celle = (kol, rad, n, tillegg) => { const k = NS.cellekode(rad ? rad[1] : null); if (k !== "tall") brukt[k] = 1; return '<td class="h" data-kol="' + esc(kol) + '">' + NS.celle(rad, n, { kort: true }) + (tillegg || "") + "</td>"; };
    const antallKol = 6 + (visK ? 1 : 0) + (visF ? 1 : 0);
    const rader = liste.map((n) => {
      const post = S.tall[n], per = NS.sistePeriode(n), rad = NS.siste(post, n), rid = NS.id("rad"), lat = NS.lat(() => utvikling(n, false));
      const o = over[n];
      return '<tr data-nokkel="' + esc(n) + '"' + (o ? ' class="underrad"' : "") + '><th scope="row">' + (o ? '<small>Under «' + esc((NS.ind(o) || {}).kort || o) + "»</small>" : "") + esc(o ? undernavn(n) : (NS.ind(n) || {}).kort || n) + (NS.del(n)[1] !== "alle" ? "<small>" + esc(NS.variantnavn(NS.del(n)[1])) + "</small>" : "") +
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
  /* Skoler med elevtall per program, men ingen elever på studieforberedende («sfb») eller ingen på yrkesfag («yrk»). */
  function mangler(del) {
    const vgs = elevdeler().filter((x) => x.nivaa === "vgs")[0];
    return !!vgs && (vgs.d.program || []).length > 0 && !S.tall["velever.prog." + del + "|alle"];
  }
  /* Innholdet for én gruppe i én del: hovedtallene som kort, så de som ikke kan vises, og resten bak «Vis flere tall». */
  function blokk(grupper, delId, tittel, h) {
    const hoved = [], flere = [], vgs = grupper.indexOf("vgs") >= 0;
    grupper.forEach((g) => { const n = NS.nokler(g, delId); n.hoved.forEach((x) => hoved.push(x)); n.flere.forEach((x) => flere.push(x)); });
    /* Tall som allerede står under et annet tall i denne delen, tas ikke med for seg selv. */
    const med0 = hoved.filter((n) => S.tall[n]), under = [].concat.apply([], med0.map(undertall));
    const med = med0.filter((n) => under.indexOf(n) < 0), flereMed = flere.filter((n) => S.tall[n] && under.indexOf(n) < 0);
    let uten = hoved.filter((n) => !S.tall[n]);
    if (!hoved.length && !flereMed.length) return "";
    const tallet = (n) => { const x = NS.siste(S.tall[n], n); return !!x && NS.erTall(x[1]); };
    const synlig = (n) => tallet(n) || undertall(n).some(tallet), synlige = med.filter(synlig), tomme = [];
    /* Et hovedtall som hører under et annet hovedtall uten tall, får sin egen linje. Ellers måtte leseren åpne det andre for å finne det. */
    med.filter((n) => !synlig(n)).forEach((n) => { tomme.push(n); undertall(n).forEach((u) => { if (hoved.indexOf(u) >= 0) tomme.push(u); }); });
    let ut = (tittel ? "<" + h.gruppe + ' class="delkort__gruppe">' + esc(tittel) + "</" + h.gruppe + ">" : "") + (delId === "miljo" ? svarprosent(grupper) : "") +
      synlige.map((n) => tallkort(n, h.tall)).join("") + tomliste(tomme);
    /* Karakterene i fellesfagene gjelder studieforberedende, og overgang til bedrift gjelder yrkesfag. En skole uten slike
       elever mangler ikke tallene. */
    const linje = (t) => '<p class="tallkort__mangler">' + esc(t) + "</p>";
    if (vgs && delId === "resultat" && mangler("sfb") && uten.length && uten.every((n) => /^vkar\./.test(n)) && !med.some((n) => /^vkar\./.test(n))) {
      ut += linje("Karakterer i fellesfagene vises bare for skoler med studieforberedende utdanningsprogram. Denne skolen har bare yrkesfag."); uten = [];
    }
    if (vgs && delId === "naervaer" && mangler("yrk") && uten.some((n) => /\.yrk\./.test(n))) {
      ut += linje("Overgang til opplæring i bedrift gjelder bare yrkesfag. Denne skolen har ikke elever på yrkesfag."); uten = uten.filter((n) => !/\.yrk\./.test(n));
    }
    if (uten.length) ut += linje(NS.celletekst(null) + " for denne skolen: " + og(uten.map((n) => tallnavn(n))) + ".");
    if (!med.length && !hoved.length) ut += linje("Tallene i denne delen ligger under «Vis flere tall».");
    if (flereMed.length) {
      const navn = "Flere tall" + (tittel ? ", " + tittel.toLowerCase() : "") + ": " + ((M.deler.filter((d) => d.id === delId)[0] || {}).navn || "");
      const lat = NS.lat(() => fleretabell(flereMed, navn));
      ut += '<details class="flere" data-lat="' + lat + '"><summary>Vis flere tall</summary><div class="lat__inn"></div></details>';
    }
    return ut;
  }

  /* ---- Fag, SFO og programområder ved skolen: SFO, fag og programområder. Ren faktaliste uten nivåord og rangering ---- */
  function sfoDel(o) {
    const def = M.tilbud.sfo, ls = ((L.tilbud || {}).sfo) || {}, brukt = {}, h = "<h4>" + esc(def.navn) + " <span>" + esc(o.periode) + "</span></h4>";
    const celle = (v, enhet, land) => {
      const kode = NS.cellekode(v); if (kode !== "tall") brukt[kode] = 1;
      return (kode === "tall" ? '<span class="ubrutt"><b>' + esc(NS.tall(v, 0)) + "</b>" + enhet + "</span>" : esc(NS.celletekst(v, true))) + (land && NS.erTall(land[0]) ? '<small class="ubrutt">Landet: ' + esc(NS.tall(land[0], 0)) + "</small>" : "");
    };
    const rad = (p, t) => '<tr><th scope="row">' + esc(def.pris[p].split(", ")[0]) + "<small>" + esc(def.pris[p].split(", ")[1] || "") + '</small></th><td class="h">' + celle(o.pris[p], " kr", (ls.pris || {})[p]) + '</td><td class="h">' + celle(o.timer[t], "", (ls.timer || {})[t]) + "</td></tr>";
    const verdier = [].concat(Object.keys(o.pris).map((k) => o.pris[k]), Object.keys(o.timer).map((k) => o.timer[k]));
    if (verdier.every((v) => v === null)) return h + "<p>Pris og timer: " + esc(NS.celletekst(null).toLowerCase()) + ".</p>" + sfoBarn(o, def);
    return h + NS.tabellramme('<table class="tabell tabell--tett tabell--sfo"><caption class="sr">Pris og timer i SFO, ' + esc(o.periode) + '. Meldt inn av skolen</caption><thead><tr><th scope="col">Plass</th><th scope="col" class="h">Pris i måneden</th><th scope="col" class="h">Timer i uken</th></tr></thead><tbody>' +
      rad("heltid13", "heltid") + rad("heltid4", "heltid") + rad("deltid4", "deltid") + "</tbody></table>", "Pris og timer i SFO") +
      sfoSjekk(o) + '<p class="cellenote">Pris og timer er meldt inn av skolen. ' + esc(def.forbehold[0]) + " Spør skolen hva plassen koster for deg. " + esc(def.medianForbehold) + "</p>" + NS.cellenote(brukt) + sfoBarn(o, def);
  }
  /* Tall som ikke ser ut til å passe sammen. Vi vet ikke hva som er riktig, så siden ber leseren spørre skolen. */
  function sfoSjekk(o) {
    const p = o.pris, t = o.timer, ut = [];
    if (NS.erTall(t.heltid) && t.heltid === t.deltid && p.heltid4 !== p.deltid4) ut.push("Skolen har oppgitt like mange timer for heltid og deltid. Spør skolen hva som gjelder.");
    if (NS.erTall(p.heltid13) && (NS.erTall(p.heltid4) ? p.heltid13 * 5 < p.heltid4 : p.heltid13 < 400)) ut.push("Prisen for 1.–3. trinn er svært lav. Skolen kan ha regnet den på en annen måte enn andre skoler. Spør skolen hva du må betale.");
    return ut.map((x) => '<p class="sfo-sjekk">' + esc(x) + "</p>").join("");
  }
  const sfoBarn = (o, def) => "<p>" + esc(def.barn) + ": " + (NS.erTall(o.barn) ? "<b>" + esc(NS.tall(o.barn, 0)) + "</b>" : esc(NS.celletekst(o.barn)) + (o.barn === "x" ? ". " + esc(def.forbehold.filter((t) => /vises ikke/.test(t)).join(" ")) : "")) + "</p>";
  function fagDel(o) {
    const def = M.tilbud.fag;
    if (Object.keys(def.grupper).some((g) => o[g] === "x")) return "<h4>Fag på 8.–10. trinn <span>" + esc(o.periode) + "</span></h4><p>Vi viser ikke fagene når svært få elever går på trinnene.</p>";
    return "<h4>Fag på 8.–10. trinn <span>" + esc(o.periode) + '</span></h4><dl class="tilbudsliste">' + Object.keys(def.grupper).map((g) => {
      const x = o[g], har = (x && x.har) || [], ingen = (x && x.ingen) || [];
      const samme = (l) => l.length === 1 && l[0] === def.grupper[g]; // arbeidslivsfag er både faget og gruppen
      const linje = (t, l) => t + (samme(l) ? "." : ": " + esc(l.join(", ")) + ".");
      return "<div><dt>" + esc(def.grupper[g]) + "</dt><dd>" + (har.length ? linje("Har elever i år", har) : "") + (ingen.length ? "<small>" + linje("Ingen elever i år", ingen) + "</small>" : "") + (!har.length && !ingen.length ? esc(NS.celletekst(null)) + "." : "") + "</dd></div>";
    }).join("") + "</dl>";
  }
  function programDel(o) {
    const def = M.tilbud.programomraader, h = (per) => "<h4>" + esc(def.navn) + (per ? " <span>" + esc(per) + "</span>" : "") + "</h4>";
    if (!o || !(o.omraader || []).length) return h(def.periode) + "<p>" + esc(NS.celletekst(null)) + ".</p>";
    const navn = {}, rekke = [], prog = {};
    elevdeler().forEach((x) => (x.d.program || []).forEach((p) => { navn[p.kode] = p.navn; rekke.push(p.kode); }));
    o.omraader.forEach((a) => { if (rekke.indexOf(a[3]) < 0) rekke.push(a[3]); (prog[a[3]] = prog[a[3]] || {}); (prog[a[3]][a[2]] = prog[a[3]][a[2]] || []).push(a); });
    const lukk = smal() && o.omraader.length > 8;
    return h(o.periode) + "<p>Skolen hadde elever på disse områdene i " + esc(o.periode) + ':</p><div class="programliste">' + rekke.filter((k) => prog[k]).map((k) => '<details class="program"' + (lukk ? "" : " open") + "><summary>" + esc(navn[k] || k) + "</summary><ul>" +
      sorterTrinn(Object.keys(prog[k])).map((t) => prog[k][t].map((a) => "<li>" + esc(NS.variantnavn(t)) + ": " + esc(a[1]) + "</li>").join("")).join("") + "</ul></details>").join("") + "</div>";
  }
  function tilbudDel() {
    const t = S.tilbud || {}, ut = [], om = [];
    if (t.sfo) { ut.push(sfoDel(t.sfo)); om.push(M.tilbud.sfo); }
    if (t.fag) { ut.push(fagDel(t.fag)); om.push(M.tilbud.fag); }
    if (harGruppe("vgs")) { ut.push(programDel(t.programomraader)); om.push(M.tilbud.programomraader); }
    const inn = ut.length ? '<div class="delkort delkort--tilbud">' + ut.map((x) => "<div>" + x + "</div>").join("") + '</div><details class="mer"><summary>Forklaring, forbehold og kilde</summary>' +
      om.map((d) => "<h4>" + esc(d.navn) + '</h4><p class="liten">' + esc(d.forklaring) + "</p>" + punktliste(d.forbehold || []) + '<p class="mikro">Kilde: ' + esc(d.kilde) + "</p>").join("") + "</details>"
      : '<p class="dempet">Kildene har ingen opplysninger om SFO, fag eller programområder ved denne skolen.</p>';
    const tittel = esc(tilbudnavn());
    return '<div class="del" id="del-tilbud" data-km="del-tilbud" data-km-tittel="' + tittel + '"><h3>' + tittel + "</h3><p>" + (t.fag || harGruppe("vgs") ? (t.fag || t.sfo ? "Listene gjelder skoleåret som står ved hver av dem. " : "Listen gjelder skoleåret som står ved den. ") : "Tallene gjelder skoleåret som står ved dem. ") + "Spør skolen hva den har neste år.</p>" + inn + "</div>";
  }

  /* ---- Elever og lærere ---- */
  function elevtabeller() {
    return elevdeler().map((x) => {
      const d = x.d, trinn = sorterTrinn(Object.keys(d.trinn || {})), n0 = x.nivaa === "vgs" ? "velever|alle" : "elever|alle", begge = elevdeler().length > 1;
      const tittel = "Elever " + (begge ? (x.nivaa === "vgs" ? "på videregående" : "i grunnskolen") + " " : "") + "per trinn, " + d.periode;
      let h = "<div><h4>" + esc(tittel) + "</h4>";
      const tom = !trinn.length && !NS.erTall(d.alle); // elevtallet for siste år er ikke publisert
      if (tom) h += '<p class="dempet">' + esc(NS.celletekst(null)) + ".</p>";
      else h += NS.tabellramme('<table class="tabell tabell--tett"><caption class="sr">' + esc(tittel) + '</caption><thead><tr><th scope="col">Trinn</th><th scope="col" class="h">Elever</th></tr></thead><tbody>' +
        trinn.map((t) => '<tr><th scope="row">' + esc(NS.variantnavn(t)) + '</th><td class="h">' + esc(NS.tall(d.trinn[t], 0)) + "</td></tr>").join("") +
        (NS.erTall(d.alle) ? '<tr class="sumrad"><th scope="row">I alt</th><td class="h">' + esc(NS.tall(d.alle, 0)) + "</td></tr>" : "") + "</tbody></table>", tittel);
      if ((d.serie || []).some((r) => NS.erTall(r[1]))) {
        const lat = NS.lat(() => NS.tidsserie({ nokkel: n0, serier: [{ navn: "Skolen", s: d.serie }], tittel: "Elever ved skolen" + (begge ? (x.nivaa === "vgs" ? ", videregående" : ", grunnskolen") : "") }) + NS.forklaringsboks(n0));
        h += '<details class="mer" data-lat="' + lat + '"><summary>Vis utviklingen i elevtallet og kilden</summary><div class="lat__inn"></div></details>';
      }
      h += "</div>";
      if ((d.program || []).length) {
        const t2 = "Elever per utdanningsprogram, " + d.periode;
        h += "<div><h4>" + esc(t2) + "</h4>" + NS.tabellramme('<table class="tabell tabell--tett"><caption class="sr">' + esc(t2) + '</caption><thead><tr><th scope="col">Utdanningsprogram</th><th scope="col" class="h">Elever</th></tr></thead><tbody>' +
          d.program.map((p) => '<tr><th scope="row">' + esc(p.navn) + '</th><td class="h">' + esc(NS.tall(p.elever, 0)) + "</td></tr>").join("") + "</tbody></table>", t2) + "</div>";
      }
      return h;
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
      const om = del.id === "om", navn = om ? ELEVER : del.navn, inn = blokker.map((b) => blokk(b[0], del.id, b[1], h)).filter(Boolean).join("");
      const elever = om ? elevtabeller() : "";
      return (om ? tilbudDel() : "") + '<div class="del" id="del-' + esc(del.id) + '" data-km="del-' + esc(del.id) + '" data-km-tittel="' + esc(navn) + '"><h3>' + esc(navn) + "</h3>" +
        (del.ingress ? "<p>" + esc(del.ingress) + "</p>" : "") +
        (elever ? '<div class="delkort delkort--elever">' + elever + "</div>" : "") +
        (inn ? '<div class="delkort">' + inn + "</div>" : elever ? "" : '<p class="dempet" style="margin-top:12px">Denne delen har ingen tall for ' + esc(og((S.grupper || []).map((g) => NS.gruppenavn(g).toLowerCase()))) + ".</p>") + "</div>";
    }).join("");
    return '<section id="tallene" data-km="tallene" data-km-tittel="Tallene hver for seg"><h2>Tallene hver for seg</h2>' +
      "<p>Tallene legges aldri sammen. Året står ved hvert tall, og ikke alle er fra samme år. Der kilden oppgir det, står også hvor mange elever eller svar tallet bygger på.</p>" +
      (smal() ? "" : '<div class="tallforklaring">' + NS.strekforklaring() + "</div>") + deler + "</section>";
  }

  /* ================= e. Samme type og størrelse, og skoler i nærheten ================= */
  function likeSeksjon() {
    const grupper = ["b", "u", "vgs"].filter((g) => S.like && S.like[g]);
    const inn = grupper.map((g) => {
      const l = S.like[g], skoler = l.skoler || [];
      return (grupper.length > 1 ? "<h3>" + esc(NS.gruppenavn(g)) + "</h3>" : "") +
        "<p>" + esc(NS.setning(l.regel)) + (NS.erTall(l.antall) ? " Gruppen har " + esc(NS.tall(l.antall, 0)) + " skoler, medregnet denne skolen." : "") + "</p>" +
        (skoler.length ? '<details class="mer"' + (smal() ? "" : " open") + "><summary>" + (skoler.length === 1 ? "Skolen" : "De " + skoler.length + " skolene") + " med elevtall nærmest denne skolen</summary>" +
          '<ul class="skoleliste">' + skoler.map((s) => '<li><div><a href="' + NS.lenke.skole(s[0]) + '">' + esc(s[1]) + "</a><small>" + esc(s[2] || "") + "</small>" + NS.egenlinje(s[0]) + smlKnapp(s[0], s[1]) + "</div>" +
            (NS.erTall(s[3]) ? "<span>" + esc(NS.tall(s[3], 0)) + (s[3] === 1 ? " elev" : " elever") + "</span>" : "") + "</li>").join("") + "</ul></details>" : "");
    }).join("");
    /* Tall med variant «Hele skolen» i grunnskolen har sin egen gruppe (like.gs i skolefilen, når den finnes). */
    const gs = S.like && S.like.gs, liten = (t) => (t ? t.charAt(0).toLowerCase() + t.slice(1) : "");
    const gsTekst = gs && gs.regel ? '<p class="dempet liten" style="margin-top:14px">Tall som gjelder grunnskolen samlet, sammenlignes med ' + esc(liten(NS.setning(gs.regel))) +
      (NS.erTall(gs.antall) ? " Den gruppen har " + esc(NS.tall(gs.antall, 0)) + " skoler, medregnet denne skolen." : "") + "</p>" : "";
    return '<section id="like" data-km="like" data-km-tittel="Skoler av samme type og størrelse"><h2>Skoler av samme type og størrelse</h2>' +
      (inn || '<p class="dempet">' + esc(NS.celletekst(null)) + ".</p>") + (inn ? gsTekst : "") +
      '<p class="dempet liten" style="margin-top:14px">Både offentlige og private skoler kan være med. Tallet vi viser for gruppen, er tallet til den midterste skolen. Det har vi regnet ut selv.</p></section>';
  }
  function naerSeksjon() {
    const kommunenavn = {};
    if (K) (K.skoler || []).forEach((s) => (kommunenavn[s.orgnr] = S.kommune.navn));
    if (F) { const k = {}; (F.kommuner || []).forEach((x) => (k[x.nr] = x.navn)); (F.skoler || []).forEach((s) => { if (k[s.kommune]) kommunenavn[s.orgnr] = k[s.kommune]; }); }
    const naer = S.naer || [], slag = NS.og(["b", "u", "vgs"].filter(harGruppe).map((g) => ({ b: "barnetrinn", u: "ungdomstrinn", vgs: "videregående" }[g]))).replace(" og ", " eller ");
    let inn;
    if (!S.pos) inn = '<p class="dempet">Skolen står uten koordinat i Nasjonalt skoleregister. Derfor kan vi ikke vise skoler i nærheten.</p>';
    else if (!naer.length) inn = '<p class="dempet">Ingen andre skoler med ' + esc(slag) + " ligger innenfor 50 kilometer i luftlinje.</p>";
    else inn = '<p class="dempet liten">Andre skoler med ' + esc(slag) + ', høyst 50 kilometer unna. Avstanden er målt i luftlinje.</p><ul class="skoleliste">' +
      naer.map((s) => '<li><div><a href="' + NS.lenke.skole(s[0]) + '">' + esc(s[1]) + '</a><small data-naer="' + esc(s[0]) + '">' + esc(kommunenavn[s[0]] || "") + "</small>" + NS.egenlinje(s[0]) + smlKnapp(s[0], s[1]) + "</div>" +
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
    /* Statistisk sentralbyrås tall om gjennomføring står bare på fylkessidene. */
    const kilder = (M.kilder || []).filter((k) => k.id !== "ssb" && (k.id !== "eu" || Object.keys(S.tall).some((n) => /^eu\./.test(n)))).map((k) => k.navn + (k.utgiver ? " (" + k.utgiver + ")" : "") + (k.hentet ? ", hentet " + NS.dato(k.hentet) : ""));
    return '<section id="lese" data-km="lese" data-km-tittel="Slik leser du tallene"><h2>Slik leser du tallene</h2><ul class="punkter">' +
      "<li><strong>Ordene om landet</strong> sammenligner skolens tall med landets tall for samme år. De vises bare når vi vet hvor sikkert tallet er, og når minst 20 elever eller svar står bak det. Svarte under halvparten av elevene på Elevundersøkelsen, står det ikke noe ord. Ordene sier om tallet er høyere eller lavere, ikke om det er bra.</li>" +
      "<li><strong>Streken</strong> viser hvor åtte av ti skoler med tall ligger. Den midterste skolen er merket med en loddrett strek. Dette har vi regnet ut selv av tallene til skolene.</li>" +
      "<li><strong>Kommunen, fylket og landet</strong> er kildens egne tall. De er ikke regnet ut av skolene vi viser.</li>" +
      (harGruppe("vgs") && (M.fellesForbehold || {}).vgs ? "<li>" + esc(M.fellesForbehold.vgs) + "</li>" : "") +
      "<li><strong>«Skjermet»</strong> betyr at Utdanningsdirektoratet ikke viser tallet av hensyn til personvern. Det sier ikke noe om skolen. <strong>«Vises ikke»</strong> betyr at kilden har et tall som vi har valgt å ikke vise. Grunnen står ved tallet.</li>" +
      "<li>Vi legger ikke tallene sammen, og vi lager ingen rangering.</li></ul>" +
      (kilder.length ? '<details class="mer"><summary>Vis kildene</summary>' + punktliste(kilder) + "</details>" : "") +
      '<p style="margin-top:14px"><a class="pil" href="om-tallene.html">Les mer i Om tallene</a></p></section>';
  }

  /* ================= Oppstart ================= */
  /* Hele raden i «Kort oversikt» kan trykkes på. Tastatur og skjermleser bruker lenken i raden. */
  function radlenker(rot) {
    rot.addEventListener("click", (e) => {
      const rad = e.target.closest("#oversikt tr[data-nokkel]"); if (!rad || e.target.closest("a")) return;
      const a = NS.$("a", rad); if (a && !String(window.getSelection && window.getSelection())) a.click();
    });
  }
  function tegn(rot) {
    document.title = S.navn + " – Norske skoler";
    rot.innerHTML = hode() + undermeny() + '<div class="ramme skoleinnhold">' + bidragSeksjon() + oversiktSeksjon() + tallSeksjon() + likeSeksjon() + naerSeksjon() + leseSeksjon() + "</div>";
    fyllNaerKommuner(rot); radlenker(rot);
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
