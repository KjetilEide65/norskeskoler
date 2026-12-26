/* Sender en melding til mottaket i kommentar-oppsett.js. Brukes av kontaktsiden og av kommentarpanelet.
   En melding regnes som sendt bare når mottaket svarer at den er sendt. */
(function () {
  "use strict";
  const O = window.KOMMENTAR_OPPSETT || {};
  const TYPER = { feil: "Feil eller mangel", forslag: "Forslag", sporsmal: "Spørsmål", ros: "Dette liker jeg" };
  const IKKE = "Meldingen ble ikke sendt.";
  /* m: { tekst, navn, epost, type, gjelder, side, nettsted }. Gir { sendt, feil }, og kaster aldri. */
  function send(m) {
    const data = new URLSearchParams();
    ["tekst", "navn", "epost", "gjelder", "side", "nettsted"].forEach((f) => { if (m[f]) data.append(f, m[f]); });
    if (TYPER[m.type]) data.append("type", TYPER[m.type]);
    const stopp = new AbortController(), ur = setTimeout(() => stopp.abort(), 20000);
    return fetch(O.mottak, { method: "POST", body: data, credentials: "omit", signal: stopp.signal })
      .then((r) => r.json().catch(() => ({})).then((svar) => {
        if (r.ok && svar.sendt === true) return { sendt: true, feil: "" };
        /* Mottakets egne feil er skrevet for leseren. Andre svar er det ikke. */
        const egen = /^nsk_/.test(svar.code || "") && typeof svar.message === "string" ? svar.message : "";
        return { sendt: false, feil: egen || IKKE };
      }), () => ({ sendt: false, feil: IKKE }))
      .then((svar) => { clearTimeout(ur); return svar; });
  }
  const gyldigEpost = (t) => !t || /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(t);
  /* Kopierer teksten. Gir et løfte om true når det gikk. */
  function kopier(tekst) {
    const t = document.createElement("textarea"); t.value = tekst; t.setAttribute("readonly", ""); t.style.cssText = "position:fixed;top:0;left:0;opacity:0";
    document.body.appendChild(t); t.select(); let ok = false;
    try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
    t.remove();
    return navigator.clipboard && navigator.clipboard.writeText ? navigator.clipboard.writeText(tekst).then(() => true, () => ok) : Promise.resolve(ok);
  }
  window.NSMelding = { send: send, kopier: kopier, gyldigEpost: gyldigEpost, TYPER: TYPER, reserve: O.reserve || "" };
})();
