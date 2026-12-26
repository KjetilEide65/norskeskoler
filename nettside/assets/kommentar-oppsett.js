/* Oppsett for kommentarer og feilmeldinger i prøveversjonen.

   versjon:             står i e-posten og i nøklene kommentarene lagres under i nettleseren. En ny versjon starter med tom liste.

   levering: "epost"  – kommentarene samles i nettleseren og sendes som én e-post når man er ferdig.
                        Står epost.til tom, må avsenderen selv skrive inn mottakeren.
   levering: "skjema" – hver kommentar sendes rett til et Google-skjema (svarene havner i et regneark).
                        Fyll inn skjema.url (slutter på /formResponse) og feltnavnene (entry.123456).
*/
window.KOMMENTAR_OPPSETT = {
  versjon: "prove-1",
  levering: "epost",
  epost: { til: "post@norskeskoler.no" },
  skjema: {
    url: "",
    felt: { navn: "", side: "", seksjon: "", type: "", tekst: "", lenke: "", versjon: "" }
  }
};
