/* Kommentarer og feilmeldinger i prøveversjonen. Ikke en del av designet.
   Hver seksjon som er merket med data-km får en «Kommenter»-knapp. Leseren kan sende med en gang, eller lagre flere kommentarer i
   nettleseren og sende dem samlet. melding.js sender dem til mottaket i kommentar-oppsett.js.

   Regler som skal holde:
   - En kommentar merkes som sendt bare når mottaket har svart at den er sendt.
   - Tekst som står i feltet, tas vare på: den lagres som utkast mens man skriver, og tas med når man sender.
   - Navn og e-post er frivillig.
   - Lagringsnøklene har versjonen fra kommentar-oppsett.js i seg. Kommentarer fra en annen versjon blandes derfor aldri inn. */
(function () {
  "use strict";
  const O = Object.assign({ versjon: "prove-1" }, window.KOMMENTAR_OPPSETT || {}), N = window.NSMelding;
  const ROT = "ns-" + O.versjon + "-", UTKASTROT = ROT + "utkast:";
  const NOKKEL = ROT + "kommentarer", NAVN = ROT + "navn", EPOST = ROT + "epost", UTKAST = UTKASTROT + (document.body.dataset.side || "ukjent"), APEN = ROT + "panel";
  const MAKS_TEKST = 7500; // mer enn dette deles på flere meldinger. Mottaket tar imot høyst 8000 tegn
  const BRED = 1100;       // fra denne bredden skyves siden til side i stedet for å dekkes av panelet
  const $ = (s, el) => (el || document).querySelector(s);
  const $$ = (s, el) => Array.from((el || document).querySelectorAll(s));
  const esc = (t) => String(t == null ? "" : t).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const side = document.body.dataset.side || "ukjent";
  const SIDENAVN = { forside: "Forside", skole: "Skoleside", kommune: "Kommuneside", fylke: "Fylkesside", lister: "Lister", sammenlign: "Sammenlign", omtallene: "Om tallene", kontakt: "Kontakt oss" };
  const TYPER = N.TYPER;

  /* ---------- Lagring, med kontroll av at det faktisk ble lagret ---------- */
  let minne = null, lagringOk = true;
  function hent() { try { const r = localStorage.getItem(NOKKEL); if (r != null) minne = JSON.parse(r); } catch (e) { lagringOk = false; } return minne || (minne = []); }
  function lagre(l) { minne = l; try { const t = JSON.stringify(l); localStorage.setItem(NOKKEL, t); lagringOk = localStorage.getItem(NOKKEL) === t; } catch (e) { lagringOk = false; } return lagringOk; }
  function les(k) { try { return localStorage.getItem(k) || ""; } catch (e) { return ""; } }
  function skriv(k, v) { try { if (v) localStorage.setItem(k, v); else localStorage.removeItem(k); } catch (e) { lagringOk = false; } }

  let panel, valgt = "", redigerer = null, sender = false, angre = null;
  const felt = (id) => $("#" + id, panel);

  function seksjoner() { return $$("[data-km]").map((el) => ({ id: el.dataset.km, tittel: el.dataset.kmTittel || el.dataset.km, el })); }

  /* ---------- Knapper på seksjonene ---------- */
  function merk() {
    const alle = hent(), her = alle.filter((k) => k.side === side), usendt = alle.filter((k) => !k.sendt).length;
    seksjoner().forEach((s) => {
      let b = $(":scope > .km-knapp", s.el);
      if (!b) {
        b = document.createElement("button"); b.type = "button"; b.className = "km-knapp"; b.dataset.kmFor = s.id;
        b.setAttribute("aria-label", "Kommenter: " + s.tittel);
        b.innerHTML = '<svg width="14" height="14" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" aria-hidden="true"><path d="M3 4h14v10H9l-4 3v-3H3Z"/></svg><span class="km-tekst">Kommenter</span><span class="km-n" hidden></span>';
        s.el.appendChild(b);
      }
      const n = her.filter((k) => k.seksjon === s.id).length, merke = $(".km-n", b);
      merke.hidden = !n; merke.textContent = n; b.classList.toggle("har", n > 0);
    });
    $$("[data-km-antall]").forEach((el) => { el.textContent = alle.length; el.hidden = !alle.length; });
    $$("[data-km-apne]").forEach((knapp) => {
      let u = $(".km-usendt", knapp);
      if (!u) { u = document.createElement("span"); u.className = "km-usendt"; knapp.appendChild(u); }
      u.hidden = !usendt; u.textContent = usendt ? usendt + " ikke sendt" : "";
    });
    plasser();
  }

  /* En knapp som havner oppå en lenke, en knapp, et felt eller en overskrift, flyttes til et annet hjørne av delen. Er ingen av dem
     ledige, får den sin egen linje nederst i delen. */
  function kolliderer(b) {
    const r = b.getBoundingClientRect();
    if (!r.width) return false;
    return $$("a[href], button, select, input, textarea, h1, h2, h3, .brodsmuler, [tabindex]:not([tabindex='-1'])").some((el) => {
      if (el === b || el.classList.contains("km-knapp") || el.closest(".km-panel, .utkast, .km-knapp")) return false;
      const e = el.getBoundingClientRect();
      if (!e.width || !e.height) return false;
      if (/^H[1-3]$/.test(el.tagName) || el.classList.contains("brodsmuler")) {
        // For tekst teller bare selve tekstens bredde, ikke hele blokken.
        const omr = document.createRange(); omr.selectNodeContents(el); const t = omr.getBoundingClientRect();
        return !(t.right < r.left - 2 || t.left > r.right + 2 || t.bottom < r.top - 2 || t.top > r.bottom + 2);
      }
      return !(e.right < r.left - 2 || e.left > r.right + 2 || e.bottom < r.top - 2 || e.top > r.bottom + 2);
    });
  }
  function plasser() {
    $$(".km-knapp").forEach((b) => {
      const plasser = [[], ["km-ute"], ["km-ute", "km-venstre"], ["km-egen"]];
      for (let i = 0; i < plasser.length; i++) {
        b.classList.remove("km-ute", "km-venstre", "km-egen");
        plasser[i].forEach((k) => b.classList.add(k));
        if (!kolliderer(b)) return;
      }
    });
  }
  let plasserTimer; const plasserSnart = () => { clearTimeout(plasserTimer); plasserTimer = setTimeout(plasser, 150); };

  /* ---------- Panelet ---------- */
  function byggPanel() {
    panel = document.createElement("aside");
    panel.className = "km-panel"; panel.setAttribute("aria-label", "Kommentarer og feilmeldinger"); panel.hidden = true;
    panel.innerHTML =
      '<header><h2>Kommentarer og feilmeldinger</h2><button type="button" data-km-lukk aria-label="Lukk kommentarer">×</button></header>' +
      '<div class="km-kropp">' +
      '<p class="km-varsel" id="km-lagringsfeil" role="alert" hidden>Nettleseren din lar oss ikke lagre kommentarer. Send eller kopier dem før du går videre, ellers kan de forsvinne.</p>' +
      '<form class="km-skjema" novalidate>' +
      '<div class="felt"><label for="km-navn">Navnet ditt (frivillig)</label><input type="text" id="km-navn" autocomplete="name" maxlength="100"></div>' +
      '<div class="felt"><label for="km-seksjon">Hva gjelder det?</label><select id="km-seksjon"></select><p class="mikro" id="km-laast" hidden></p></div>' +
      '<div class="felt"><span class="etikett">Hva slags kommentar er det? (frivillig)</span><div class="km-typer">' + Object.keys(TYPER).map((k) => '<label><input type="radio" name="km-type" value="' + k + '"><span>' + TYPER[k] + "</span></label>").join("") + "</div></div>" +
      '<div class="felt"><label for="km-tekst">Kommentar</label><textarea id="km-tekst" required maxlength="5000" aria-describedby="km-teksthjelp" placeholder="Hva er feil, eller hva kan bli bedre?"></textarea><p class="mikro" id="km-teksthjelp">Ikke skriv om enkeltelever eller andre personer.</p></div>' +
      '<div class="felt"><label for="km-epost">E-post (hvis du vil ha svar)</label><input type="email" id="km-epost" autocomplete="email" maxlength="200"></div>' +
      '<div class="rad" style="--gap:8px"><button class="knapp knapp--primar knapp--liten" type="submit" id="km-lagre">Send</button><button class="knapp knapp--sekundar knapp--liten" type="button" id="km-flere">Lagre og skriv flere</button><button class="knapp knapp--tekst knapp--liten" type="button" id="km-avbryt" hidden>Avbryt</button></div>' +
      '<p class="km-melding" id="km-skjemamelding" role="status" aria-live="polite"></p><p class="mikro" id="km-andreutkast" hidden></p></form>' +
      '<div><h3 style="font-size:.95rem;margin-bottom:10px">Dine kommentarer <span class="mikro" id="km-teller"></span></h3><ul class="km-liste"></ul><p class="mikro" id="km-tom">Du har ikke skrevet noen kommentarer ennå. Trykk «Kommenter» på en del av siden, eller skriv om hele siden her. Ingenting sendes før du trykker Send.</p></div>' +
      "</div>" +
      '<div class="km-fot" id="km-fot" hidden>' +
      '<div id="km-vanlig"><p class="liten" id="km-hvordan"></p><div class="rad"><button class="knapp knapp--primar knapp--liten" type="button" id="km-send"></button><button class="knapp knapp--sekundar knapp--liten" type="button" id="km-kopier">Kopier alle</button></div>' +
      '<p class="mikro" id="km-utvei" hidden></p></div>' +
      '<textarea id="km-reserve" class="km-reserve" readonly hidden aria-label="Kommentarene dine som tekst. Merk alt og kopier."></textarea>' +
      '<p class="km-melding" id="km-fotmelding" role="status" aria-live="polite"></p></div>';
    document.body.appendChild(panel);

    $("[data-km-lukk]", panel).addEventListener("click", () => lukk(true));
    $(".km-skjema", panel).addEventListener("submit", (e) => { e.preventDefault(); if (redigerer) lagreKommentar(); else if (!felt("km-tekst").value.trim()) lagreKommentar(); else send(); });
    felt("km-flere").addEventListener("click", () => { if (lagreKommentar()) felt("km-tekst").focus(); });
    felt("km-avbryt").addEventListener("click", () => { redigerer = null; felt("km-tekst").value = ""; velgType(""); lagreUtkast(); tegnPanel(); });
    felt("km-seksjon").addEventListener("change", (e) => { valgt = e.target.value; lagreUtkast(); marker(true); });
    felt("km-tekst").addEventListener("input", lagreUtkast);
    $$('input[name="km-type"]', panel).forEach((r) => r.addEventListener("change", lagreUtkast));
    felt("km-navn").addEventListener("change", () => skriv(NAVN, felt("km-navn").value.trim()));
    felt("km-epost").addEventListener("change", () => skriv(EPOST, felt("km-epost").value.trim()));
    felt("km-kopier").addEventListener("click", () => { taMedUlagret(); kopier(somTekst(hent()), "Kopiert."); tegnPanel(); });
    felt("km-send").addEventListener("click", send);
    felt("km-fotmelding").addEventListener("click", (e) => { if (e.target.closest("[data-angre]") && angre) { const alle = hent(); alle.splice(Math.min(angre.plass, alle.length), 0, angre.k); lagre(alle); angre = null; felt("km-fotmelding").textContent = ""; tegnPanel(); merk(); } });
    $(".km-liste", panel).addEventListener("click", (e) => {
      const b = e.target.closest("button[data-id]"); if (!b) return;
      const alle = hent(), i = alle.findIndex((x) => x.id === b.dataset.id), k = alle[i]; if (!k) return;
      if (b.dataset.h === "slett") {
        alle.splice(i, 1); lagre(alle); if (redigerer === k.id) redigerer = null; angre = { k: k, plass: i };
        tegnPanel(); merk(); felt("km-fotmelding").innerHTML = 'Kommentaren er slettet. <button type="button" class="km-lenke" data-angre>Angre</button>'; felt("km-fot").hidden = false;
      } else if (b.dataset.h === "endre") {
        if (felt("km-tekst").value.trim() && redigerer !== k.id && !lagreKommentar(true)) return; // ta vare på det som står i feltet først
        redigerer = k.id; if (k.side === side) valgt = k.seksjon; tegnPanel(); felt("km-tekst").value = k.tekst;
        velgType(k.type); felt("km-tekst").focus();
      } else if (b.dataset.h === "usendt") { k.sendt = false; lagre(alle); tegnPanel(); merk(); }
    });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && panel.classList.contains("apen")) lukk(true); });
    window.addEventListener("pagehide", lagreUtkast);
    window.addEventListener("storage", (e) => { if (e.key === NOKKEL) { minne = null; if (panel.classList.contains("apen")) tegnPanel(); merk(); } });
    window.addEventListener("resize", plasserSnart);
  }

  function marker(rull) {
    $$("[data-km].km-aktiv").forEach((el) => el.classList.remove("km-aktiv"));
    if (!panel.classList.contains("apen")) return;
    const s = seksjoner().find((x) => x.id === valgt);
    if (!s) return;
    s.el.classList.add("km-aktiv");
    if (rull && window.innerWidth >= BRED) s.el.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }

  /* Typen er frivillig, og ingen er valgt på forhånd. Ellers ble feilmeldinger merket som noe annet. */
  const valgtType = () => ($('input[name="km-type"]:checked', panel) || {}).value || "";
  const velgType = (type) => $$('input[name="km-type"]', panel).forEach((r) => { r.checked = r.value === type; });

  function lagreUtkast() {
    if (!panel || redigerer) return;
    const tekst = felt("km-tekst").value;
    skriv(UTKAST, tekst.trim() ? JSON.stringify({ side: side, seksjon: valgt, type: valgtType(), tekst: tekst }) : "");
  }
  function hentUtkast() { try { return JSON.parse(les(UTKAST) || "null"); } catch (e) { return null; } }
  /* Påbegynt tekst på andre sider, så brukeren får vite om den. */
  function andreUtkast() {
    const ut = [];
    try { for (let i = 0; i < localStorage.length; i++) { const k = localStorage.key(i); if (k && k.indexOf(UTKASTROT) === 0 && k !== UTKAST) { const s = k.slice(UTKASTROT.length); ut.push(SIDENAVN[s] || s); } } } catch (e) {}
    return ut;
  }

  function tegnPanel() {
    const alle = hent(), usendt = alle.filter((k) => !k.sendt);
    if (!felt("km-navn").value) felt("km-navn").value = les(NAVN);
    if (!felt("km-epost").value) felt("km-epost").value = les(EPOST);
    const red = redigerer && alle.find((x) => x.id === redigerer);
    const annenSide = red && red.side !== side;
    felt("km-seksjon").innerHTML = '<option value="">Hele siden: ' + esc(SIDENAVN[side] || side) + "</option>" + seksjoner().map((s) => '<option value="' + esc(s.id) + '"' + (s.id === valgt ? " selected" : "") + ">" + esc(s.tittel) + "</option>").join("");
    felt("km-seksjon").hidden = !!annenSide; felt("km-laast").hidden = !annenSide;
    if (annenSide) felt("km-laast").textContent = (SIDENAVN[red.side] || red.side) + (red.seksjonstittel ? " › " + red.seksjonstittel : "") + " (kommentaren hører til en annen side)";
    felt("km-lagre").textContent = redigerer ? "Lagre endringen" : "Send"; felt("km-flere").hidden = !!redigerer;
    felt("km-avbryt").hidden = !redigerer;
    felt("km-teller").textContent = alle.length ? "(" + alle.length + ")" : "";
    felt("km-tom").hidden = alle.length > 0;
    felt("km-lagringsfeil").hidden = lagringOk;
    const andre = andreUtkast(); felt("km-andreutkast").hidden = !andre.length;
    felt("km-andreutkast").textContent = andre.length ? "Du har påbegynt tekst som ikke er lagret på: " + andre.join(", ") + ". Gå dit for å fullføre den." : "";
    $(".km-liste", panel).innerHTML = alle.slice().reverse().map((k) =>
      '<li><div class="km-hvor"><span>' + esc((SIDENAVN[k.side] || k.side) + (k.seksjonstittel ? " › " + k.seksjonstittel : "")) + '</span><span class="km-status' + (k.sendt ? " km-status--sendt" : "") + '">' + (k.sendt ? "Sendt" : "Ikke sendt") + "</span></div>" +
      "<p>" + (TYPER[k.type] ? "<b>" + esc(TYPER[k.type]) + ":</b> " : "") + esc(k.tekst) + '</p><div class="km-handl"><button type="button" data-h="endre" data-id="' + k.id + '">Endre</button><button type="button" data-h="slett" data-id="' + k.id + '">Slett</button>' + (k.sendt ? '<button type="button" data-h="usendt" data-id="' + k.id + '">Send på nytt</button>' : "") + "</div></li>").join("");
    // Bunnfeltet vises bare når det finnes noe å sende eller kopiere.
    felt("km-fot").hidden = alle.length === 0 && !felt("km-fotmelding").textContent;
    const send = felt("km-send"), n = usendt.length;
    felt("km-hvordan").textContent = n ? (n === 1 ? "Én kommentar er" : n + " kommentarer er") + " lagret her, men ikke sendt." : "Alle kommentarene dine er sendt. Takk!";
    send.hidden = !n; send.textContent = sender ? "Sender …" : n === 1 ? "Send kommentaren" : "Send alle (" + n + ")";
    send.disabled = felt("km-lagre").disabled = sender;
    felt("km-kopier").hidden = alle.length === 0;
    marker(false);
  }

  function apne(seksjonId, stille) {
    valgt = seksjonId || ""; redigerer = null; panel.hidden = false;
    const utkast = hentUtkast();
    if (utkast && !felt("km-tekst").value) { felt("km-tekst").value = utkast.tekst; if (!seksjonId && utkast.seksjon) valgt = utkast.seksjon; velgType(utkast.type); }
    skriv(APEN, "1");
    requestAnimationFrame(() => {
      panel.classList.add("apen"); document.body.classList.add("km-apen", "km-vis"); tegnPanel(); marker(!stille); plasserSnart();
      if (!stille) felt("km-tekst").focus();
    });
  }
  let sisteUtloser = null;
  function lukk(avBruker) {
    lagreUtkast(); redigerer = null;
    panel.classList.remove("apen"); document.body.classList.remove("km-apen", "km-vis"); marker(false); plasserSnart();
    if (avBruker) { skriv(APEN, ""); if (sisteUtloser && document.contains(sisteUtloser)) sisteUtloser.focus(); }
    setTimeout(() => { if (!panel.classList.contains("apen")) panel.hidden = true; }, 250);
  }

  function melding(id, tekst, feil) { const el = felt(id); el.textContent = tekst; el.classList.toggle("feil", !!feil); if (id === "km-fotmelding") felt("km-fot").hidden = false; if (tekst && !feil) setTimeout(() => { if (el.textContent === tekst) el.textContent = ""; }, 8000); }

  /* Lagrer det som står i skjemaet. Returnerer false når teksten mangler. Navnet er frivillig. */
  function lagreKommentar(stille) {
    const navn = felt("km-navn").value.trim(), tekst = felt("km-tekst").value.trim();
    if (!tekst) { if (!stille) { melding("km-skjemamelding", "Skriv en kommentar først.", true); felt("km-tekst").focus(); } return false; }
    skriv(NAVN, navn);
    const type = valgtType();
    const s = seksjoner().find((x) => x.id === valgt);
    const alle = hent();
    let k = redigerer && alle.find((x) => x.id === redigerer);
    if (k) { if (k.sendt) k.endret = true; k.tekst = tekst; k.type = type; k.navn = navn; k.sendt = false; if (k.side === side) { k.seksjon = valgt; k.seksjonstittel = s ? s.tittel : ""; } }
    else { k = { id: Date.now().toString(36) + Math.random().toString(36).slice(2, 6), navn: navn, side: side, seksjon: valgt, seksjonstittel: s ? s.tittel : "", type: type, tekst: tekst, tid: new Date().toISOString(), url: location.href.split("#")[0], versjon: O.versjon, sendt: false }; alle.push(k); }
    const ok = lagre(alle);
    if (!ok) { tegnPanel(); melding("km-skjemamelding", "Kommentaren kunne ikke lagres i nettleseren. Teksten står fortsatt i feltet. Bruk «Kopier alle» eller send den nå.", true); merk(); return true; }
    redigerer = null; felt("km-tekst").value = ""; skriv(UTKAST, "");
    velgType("");
    tegnPanel(); merk();
    if (!stille) melding("km-skjemamelding", "Kommentaren er lagret, men ikke sendt.");
    return true;
  }
  /* Tar med tekst som står i feltet uten å være lagret. */
  function taMedUlagret() { return !felt("km-tekst").value.trim() || lagreKommentar(true); }

  /* Navnet som står i feltet nå. Er det tatt bort, brukes ikke et navn fra eldre kommentarer. */
  const avsender = () => felt("km-navn").value.trim();
  function somTekst(liste) {
    return "Kommentarer og feilmeldinger (" + O.versjon + ")\n\n" +
      liste.map((k, i) => (i + 1) + ". [" + (SIDENAVN[k.side] || k.side) + (k.seksjonstittel ? " › " + k.seksjonstittel : "") + "]" + (TYPER[k.type] ? " " + TYPER[k.type] : "") + (k.endret ? " (endret, erstatter tidligere versjon)" : "") + "\n" + k.tekst + "\n(" + k.url + ")").join("\n\n") + "\n";
  }

  /* Deler kommentarene i meldinger som mottaket tar imot. En kommentar deles aldri i to. */
  function bunker(liste) {
    const ut = [];
    liste.forEach((k) => { const b = ut[ut.length - 1]; if (b && somTekst(b.concat(k)).length <= MAKS_TEKST) b.push(k); else ut.push([k]); });
    return ut;
  }

  /* Kopierer i samme brukerhandling. Går det ikke, vises teksten slik at den kan merkes og kopieres for hånd. */
  function kopier(tekst, kvittering) {
    let ok = false;
    const t = document.createElement("textarea"); t.value = tekst; t.setAttribute("readonly", ""); t.style.cssText = "position:fixed;top:0;left:0;opacity:0"; document.body.appendChild(t); t.select();
    try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
    t.remove();
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(tekst).then(() => { if (!ok) { felt("km-reserve").hidden = true; melding("km-fotmelding", kvittering); } }, () => {});
    if (ok) { felt("km-reserve").hidden = true; melding("km-fotmelding", kvittering); }
    else { const r = felt("km-reserve"); r.value = tekst; r.hidden = false; felt("km-fot").hidden = false; melding("km-fotmelding", "Klarte ikke å kopiere automatisk. Merk teksten over og kopier den selv.", true); }
    return ok;
  }

  /* Sender alt som ikke er sendt, også teksten som står i feltet. Stopper ved første feil, så ingenting merkes som sendt uten å være det. */
  function send() {
    if (sender) return;
    const epost = felt("km-epost").value.trim(), utvei = felt("km-utvei");
    if (!N.gyldigEpost(epost)) { melding("km-skjemamelding", "E-postadressen ser ikke riktig ut.", true); felt("km-epost").focus(); return; }
    skriv(EPOST, epost);
    if (!taMedUlagret()) return;
    const usendt = hent().filter((k) => !k.sendt);
    if (!usendt.length) return;
    sender = true; utvei.hidden = true; tegnPanel();
    bunker(usendt).reduce((foer, b) => foer.then((feil) => {
      if (feil) return feil;
      const en = b.length === 1 ? b[0] : null;
      return N.send({ tekst: somTekst(b), navn: avsender(), epost: epost, type: en ? en.type : "", gjelder: en ? (SIDENAVN[en.side] || en.side) + (en.seksjonstittel ? ", " + en.seksjonstittel : "") : b.length + " kommentarer", side: en ? en.url : "" }).then((svar) => {
        if (!svar.sendt) return svar.feil;
        const alle = hent(); alle.forEach((k) => { if (b.some((x) => x.id === k.id && x.tekst === k.tekst)) { k.sendt = true; k.endret = false; } }); lagre(alle);
        return "";
      });
    }), Promise.resolve("")).then((feil) => {
      sender = false; tegnPanel(); merk();
      melding("km-skjemamelding", feil ? "" : "Takk! Kommentaren er sendt.");
      melding("km-fotmelding", feil ? feil + " Kommentarene ligger fortsatt her. Prøv igjen om litt." : "", !!feil);
      utvei.hidden = !feil || !N.reserve;
      if (feil && N.reserve) utvei.innerHTML = 'Hjelper ikke det, kan du trykke «Kopier alle» og lime inn i <a href="' + esc(N.reserve) + '" target="_blank" rel="noopener">skjemaet på dagens norskeskoler.no</a>.';
      if (feil) felt("km-fotmelding").scrollIntoView({ block: "nearest" });
    });
  }

  function start() {
    if (panel) { merk(); return; }
    byggPanel(); merk();
    document.addEventListener("click", (e) => {
      const b = e.target.closest(".km-knapp"); if (b) { e.preventDefault(); e.stopPropagation(); sisteUtloser = b; apne(b.dataset.kmFor); return; }
      const topp = e.target.closest("[data-km-apne]"); if (topp) { sisteUtloser = topp; panel.classList.contains("apen") ? lukk(true) : apne(""); }
    });
    // Hadde brukeren panelet åpent på forrige side, og er skjermen bred nok til at siden ikke dekkes, åpnes det igjen.
    if (les(APEN) === "1" && window.innerWidth >= BRED) apne("", true);
    window.addEventListener("load", plasserSnart);
  }
  document.addEventListener("ns:klar", start);
  document.addEventListener("ns:tegnet", () => panel && merk());
})();
