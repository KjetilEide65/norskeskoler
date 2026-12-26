/* Forsiden: fyller inn det som kommer fra meta.json (antall, fylker, kilder, dato, delene og eiertekst).
   Resten av teksten står i index.html. */
(function () {
  "use strict";
  const NS = window.NS, esc = NS.esc;
  const sett = (navn, fn) => NS.$$('[data-f="' + navn + '"]').forEach(fn);

  NS.side(function (M) {
    const a = M.antall || {}, dato = NS.hentetdatoer(M);
    const tall = [
      [a.skoler, "skoler i alt"], [a.b, NS.gruppeflertall("b")], [a.u, NS.gruppeflertall("u")], [a.vgs, NS.gruppeflertall("vgs")],
      [a.kommuner, "kommuner"], [a.fylker, "fylker"]
    ].filter((x) => NS.erTall(x[0]));
    sett("antall", (el) => { el.innerHTML = tall.map((x) => "<div><dt>" + esc(x[1]) + "</dt><dd>" + esc(NS.tall(x[0], 0)) + "</dd></div>").join(""); });

    sett("fylker", (el) => {
      el.innerHTML = (M.fylker || []).slice().sort((x, y) => x.navn.localeCompare(y.navn, "nb")).map((f) =>
        '<li><a href="' + NS.lenke.fylke(f.nr) + '">' + esc(f.navn) + (NS.erTall(f.skoler) ? "<span>" + esc(NS.tall(f.skoler, 0)) + (f.skoler === 1 ? " skole" : " skoler") + "</span>" : "") + "</a></li>").join("");
    });

    /* Svalbard står i listen sammen med fylkene, men er ikke et fylke. Da sier siden det. */
    sett("svalbard", (el) => { el.hidden = !(M.fylker || []).some((f) => f.nr === "21"); });

    sett("hentet", (el) => { if (dato) el.textContent = "Prøveversjon. Tallene er hentet " + dato; });
    sett("prove", (el) => { if (dato) el.textContent = "Dette er en prøveversjon. Tallene er hentet fra offentlige kilder " + dato + " og kan inneholde feil."; });
    sett("eier", (el) => { if (M.eier && M.eier.bunntekst) el.textContent = M.eier.bunntekst; });
    sett("deler", (el) => {
      const d = (M.deler || []).map((x, i) => (i ? x.navn.charAt(0).toLowerCase() + x.navn.slice(1) : x.navn));
      if (d.length > 1) el.textContent = d.slice(0, -1).join(", ") + " og " + d[d.length - 1] + ".";
    });
    sett("kildeliste", (el) => {
      if (!(M.kilder || []).length) return;
      el.innerHTML = '<h3 style="margin-top:36px">Kildene</h3><ul class="kildeliste">' + M.kilder.map((k) =>
        "<li><strong>" + esc(k.navn) + "</strong>" + (k.utgiver ? ", " + esc(k.utgiver) : "") + (k.hentet ? ". Hentet " + esc(NS.dato(k.hentet)) + "." : ".") + "</li>").join("") + "</ul>";
    });
  });
})();
