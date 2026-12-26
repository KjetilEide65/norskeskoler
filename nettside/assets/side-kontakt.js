/* Kontaktsiden: kontakt.html. Skjemaet sendes med melding.js. Teksten lagres ikke i nettleseren. */
(function () {
  "use strict";
  window.NS.side(() => null);            // siden viser ingen tall
  const N = window.NSMelding, skjema = document.getElementById("kontaktskjema");
  if (!N || !skjema) return;
  const felt = (id) => document.getElementById("k-" + id), svar = felt("svar"), knapp = felt("send");
  /* Kom leseren fra en annen side her, følger adressen med, så vi vet hva meldingen gjelder. */
  let fra = "";
  try { const u = new URL(document.referrer); if (u.origin === location.origin && u.pathname !== location.pathname) fra = u.href.split("#")[0]; } catch (e) { /* ingen side å vise til */ }
  function feil(id, tekst) {
    const f = felt(id), m = felt(id + "-feil");
    m.textContent = tekst; m.hidden = !tekst;
    if (tekst) f.setAttribute("aria-invalid", "true"); else f.removeAttribute("aria-invalid");
    return !tekst;
  }
  ["tekst", "epost"].forEach((id) => felt(id).addEventListener("input", () => feil(id, "")));
  skjema.addEventListener("submit", (e) => {
    e.preventDefault();
    const tekst = felt("tekst").value.trim(), epost = felt("epost").value.trim();
    const ok1 = feil("epost", N.gyldigEpost(epost) ? "" : "E-postadressen ser ikke riktig ut."), ok2 = feil("tekst", tekst ? "" : "Skriv en melding først.");
    if (!ok1 || !ok2) { felt(ok1 ? "tekst" : "epost").focus(); return; }
    knapp.disabled = true; knapp.textContent = "Sender …"; svar.innerHTML = "";
    const type = (skjema.querySelector('input[name="type"]:checked') || {}).value || "";
    N.send({ tekst: tekst, navn: felt("navn").value.trim(), epost: epost, type: type, gjelder: "Kontaktskjemaet", side: fra, nettsted: felt("nettsted").value }).then((r) => {
      knapp.disabled = false; knapp.textContent = "Send melding";
      if (r.sendt) {
        skjema.hidden = true;
        svar.innerHTML = '<div class="kontakt__takk"><h2 tabindex="-1">Takk, meldingen er sendt</h2><p>' + (epost ? "Vi svarer på e-post." : "Du oppga ingen e-postadresse, så vi kan ikke svare deg.") + '</p><p><button type="button" class="knapp knapp--sekundar" data-ny>Skriv en ny melding</button></p></div>';
        svar.querySelector("h2").focus();
        return;
      }
      svar.innerHTML = '<div class="kontakt__feil"><p><strong></strong> Teksten din står fortsatt i skjemaet. Prøv igjen om litt.</p>' +
        (N.reserve ? '<p>Hjelper ikke det, kan du kopiere meldingen og bruke <a rel="noopener" target="_blank">skjemaet på dagens norskeskoler.no</a>.</p>' : "") + '<p><button type="button" class="knapp knapp--sekundar knapp--liten" data-kopier>Kopier meldingen</button> <span role="status"></span></p></div>';
      svar.querySelector("strong").textContent = r.feil;
      const a = svar.querySelector("a"); if (a) a.href = N.reserve;
    });
  });
  svar.addEventListener("click", (e) => {
    if (e.target.closest("[data-kopier]")) N.kopier(felt("tekst").value).then((ok) => { svar.querySelector('[role="status"]').textContent = ok ? "Kopiert." : "Merk teksten i skjemaet og kopier den selv."; });
    if (e.target.closest("[data-ny]")) { svar.innerHTML = ""; skjema.reset(); skjema.hidden = false; felt("tekst").focus(); }
  });
})();
