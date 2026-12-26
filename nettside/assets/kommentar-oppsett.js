/* Oppsett for kontaktskjemaet og kommentarene.

   versjon:  står i nøklene kommentarene lagres under i nettleseren. En ny versjon starter med tom liste.
   mottak:   adressen som tar imot meldingene. Det er WordPress-tillegget «Norske skoler – kontaktskjema» på norskeskoler.no,
             som sender hver melding på e-post til eieren. E-postadressen står bare i tillegget, aldri på nettstedet.
   reserve:  siden leseren får lenke til når mottaket ikke svarer. */
window.KOMMENTAR_OPPSETT = {
  versjon: "prove-1",
  mottak: "https://www.norskeskoler.no/wp-json/norskeskoler/v1/melding",
  reserve: "https://www.norskeskoler.no/kontakt-oss/"
};
