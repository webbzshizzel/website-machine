# Afbeeldingen in Site2go

Een klant kan zijn site op drie manieren van afbeeldingen voorzien. Dat kan al in de intake (eigen foto's
opladen) en daarna op de pagina **Afbeeldingen kiezen** (knop op de resultaatpagina, adres `/beelden/<klant>`).

1. **Eigen foto's opladen**, met een verplichte rechtenverklaring.
2. **Gratis stockfoto's** van Pixabay, Pexels of Unsplash: de machine stelt er voor op basis van de intake
   (diensten en sector), de klant kiest. Zelf zoeken kan ook.
3. **Een AI-beeld** via de OpenAI-afbeeldings-API (het model achter de beelden in ChatGPT).

Het eerste beeld komt groot bovenaan de homepagina, de andere in een galerij op de homepagina. Bij het maken
van de proefsite gaan de beelden in de **WordPress-mediabibliotheek** van die site, en zo ook mee in het
exportpakket. Bron, auteur, licentie en link staan in het bijschrift en de beschrijving van elk mediabestand,
en er komt een pagina **Beeldverantwoording** bij de legal hub.

Alles over de beelden van een klant staat in `data/klanten/<klant>.beelden.json`; de bestanden zelf in
`data/klanten/<klant>/beelden/`. Weggehaalde beelden blijven in dat bestand staan (onder `verwijderd`), samen
met het bewijs.

## Sleutels (in `.env`, nooit in de code of in een chat)

| Sleutel | Waar aanvragen | Kost |
|---|---|---|
| `PIXABAY_API_KEY` | pixabay.com/api/docs (inloggen, de sleutel staat op die pagina) | gratis |
| `PEXELS_API_KEY` | pexels.com/api (account maken, "Your API Key") | gratis |
| `UNSPLASH_ACCESS_KEY` | unsplash.com/developers, "New Application", de *Access Key* | gratis; eerst 50 zoekopdrachten per uur, meer na goedkeuring door Unsplash |
| `OPENAI_API_KEY` | platform.openai.com, API keys | betalend per beeld; mogelijk moet je organisatie eerst geverifieerd worden |

Een bron zonder sleutel staat gewoon uit. Zonder `OPENAI_API_KEY` maakt de knop *Maak beeld* een testbeeld,
zodat je alles lokaal kan uitproberen zonder kosten. Het beeldmodel staat standaard op
`gpt-image-2.6-flare` (snel); `OPENAI_BEELD_MODEL=gpt-image-2.6-sunburst` geeft meer detail. Nagekeken in de
API-referentie van OpenAI op 4 december 2026.

## 1. Eigen foto's: controle en bewijs

- Enkel **JPG, PNG en WebP**, maximaal **10 MB** per foto en 20 per keer, minstens 200 pixels.
  Geen SVG (kan code bevatten), geen GIF, PDF, ZIP of programma's.
- We kijken niet alleen naar de naam: het bestand moet echt een afbeelding zijn (een `virus.exe` hernoemd
  naar `foto.jpg` wordt geweigerd).
- Elke foto wordt **opnieuw opgeslagen**. Zo verdwijnt alles wat eraan vastgeplakt is, en ook de
  EXIF-gegevens (zoals de GPS-locatie van de gsm). De opgeslagen naam is willekeurig.
- **Rechtenverklaring**: wie foto's oplaadt, moet een vinkje zetten bij een duidelijke tekst en zijn naam
  invullen. We bewaren: de volledige tekst en versie, de naam, het tijdstip (UTC), het IP-adres, de browser,
  en per bestand de oorspronkelijke naam en een vingerafdruk (SHA-256) van het origineel. Zo kan je later
  aantonen welke foto de klant opstuurde en wat hij verklaarde.
- Let op: het IP-adres en de naam zijn persoonsgegevens. Vermeld dit in de privacyverklaring van Site2go.

## 2. Stockfoto's: wat mag, wat niet, en wat we doen

De drie licenties laten gratis commercieel gebruik toe, ook aangepast, en **zonder verplichte
naamsvermelding**. Nagelezen op 4 december 2026:

| | Mag | Mag niet |
|---|---|---|
| [Pixabay Content License](https://pixabay.com/service/license-summary/) | gratis, ook commercieel, aanpassen, zonder naamsvermelding | onaangepast verkopen of verdelen als los bestand (bv. als poster); merken/logo's die op een foto staan commercieel gebruiken; herkenbare personen in een kwaad daglicht; misleidend gebruik; als (deel van een) logo of handelsnaam |
| [Pexels-licentie](https://www.pexels.com/license/) | idem | herkenbare personen negatief tonen; doen alsof mensen of merken op de foto je product aanprijzen; onaangepast verkopen; doorverdelen op andere stock- of wallpapersites; als logo of handelsnaam |
| [Unsplash-licentie](https://unsplash.com/license) | idem | foto's verzamelen om een gelijkaardige of concurrerende dienst te maken. *Unsplash+* valt onder een andere, betalende licentie |

Bovenop de licenties gelden de **API-regels** van elke site, en die volgen we zo:

- **Pixabay**: blijvend hotlinken mag niet, dus we downloaden de gekozen foto en zetten ze in de
  mediabibliotheek. Zoekresultaten worden 24 uur bewaard (dat vraagt Pixabay). We zoeken met *SafeSearch*
  en enkel foto's.
- **Pexels**: we tonen bij de resultaten een link naar Pexels en de naam van de fotograaf, en zetten de
  gekozen foto in de mediabibliotheek.
- **Unsplash**: hun API-regels eisen dat je de foto toont via **hun eigen beeld-URL** (hotlinken), dat je
  een "download" meldt als iemand een foto kiest, en dat je de fotograaf en Unsplash vermeldt met een link.
  Dat doen we alle drie. Een Unsplash-foto komt daarom **niet** in de mediabibliotheek en ook niet als
  bestand in het exportpakket: de site blijft ze laden van Unsplash. Wil je dat niet, zet dan geen
  `UNSPLASH_ACCESS_KEY`. Unsplash+-foto's filteren we weg; we zoeken met het strengste inhoudsfilter.

Wat we extra doen om zo veilig mogelijk te zijn:

- **Mensen en merken weglaten.** Geen van de drie sites heeft toestemmingen van de mensen op de foto's
  (model releases) of van merken. Daarom laten we standaard foto's weg waarvan de beschrijving of de tags
  op mensen of merken wijzen (bv. *woman*, *portrait*, *logo*, *mensen*).
- Per gekozen foto bewaren we bron, id, fotograaf, link naar de foto, licentie en de zoekterm, en we zetten
  een bronvermelding in het bijschrift en op de pagina Beeldverantwoording (verplicht voor Unsplash,
  netjes voor de rest).

### Eerlijk: wat blijft er over aan risico

"100 % rechtenvrij" kan niemand garanderen voor foto's die anderen opladen. Wat overblijft:

- **Foute uploads op de stocksites zelf.** Soms zet iemand een foto op Pixabay, Pexels of Unsplash die niet
  van hem is. De sites geven daar geen garantie op en schuiven de verantwoordelijkheid door naar de
  gebruiker. Het risico is klein, maar niet nul.
- **Het filter op mensen en merken is niet perfect.** Het leest de beschrijving en de tags, niet de foto
  zelf. Een foto met een persoon op de achtergrond of een merk op een verpakking kan erdoor glippen. Kijk
  elke gekozen foto even na, zeker op gezichten, logo's, kunstwerken en herkenbare gebouwen.
- **Gebruik een stockfoto nooit als logo** of op producten om te verkopen. Dat verbieden de licenties.
- **De licenties kunnen veranderen.** Ze gelden voor de foto op het moment dat je hem kiest; daarom bewaren
  we de datum. Kijk de voorwaarden af en toe opnieuw na.
- **Unsplash-foto's** blijven van Unsplash laden. Haalt Unsplash een foto weg, dan verdwijnt hij van de site.

## 3. AI-beelden (OpenAI)

- De klant beschrijft wat erop moet staan. Site2go maakt daar een opdracht van met de gegevens van de intake
  (bedrijf, sector, regio, stijl, kleuren) en vraagt altijd: geen tekst, geen logo's of merknamen, geen
  bestaande of herkenbare personen, niet in de stijl van een bestaande kunstenaar. Er gaan geen e-mailadressen
  of telefoonnummers naar OpenAI. OpenAI krijgt per klant wel een anonieme vaste code (`safety_identifier`),
  zoals OpenAI vraagt om misbruik op te sporen.
- Volgens de [OpenAI Services Agreement](https://openai.com/policies/services-agreement/) (art. 4) is de
  output van de klant van OpenAI, in dit geval van jou, en draagt OpenAI zijn rechten erop over.
- **Restrisico's**: AI-beelden zijn niet uniek (een ander kan een gelijkaardig beeld krijgen); in de EU zijn
  puur door AI gemaakte beelden waarschijnlijk niet auteursrechtelijk beschermd, dus anderen mogen ze ook
  gebruiken; en een AI-beeld kan toevallig op bestaand werk lijken. Kijk elk beeld na voor je het gebruikt.
- Bij elk AI-beeld bewaren we het model en de volledige opdracht. Op de site staat "Beeld gemaakt met AI"
  in de beeldverantwoording; dat is eerlijk naar bezoekers toe.
- Maximaal 10 AI-beelden per site, om de kosten in de hand te houden.
