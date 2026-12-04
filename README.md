# Site2go (testversie)

> **Nieuw: briefing- en offertetool.** Een AI stelt gerichte vragen aan een klant en de tool maakt een offerte
> uit een vaste prijslijst, die jij nakijkt. Zie [BRIEFING.md](BRIEFING.md). Starten: `python briefing_app.py`.

Een klant beantwoordt een intakevragenlijst. Een AI-agent (Claude) maakt daaruit een bouwplan voor een
WordPress.org-website: pagina's met uitgeschreven teksten, huisstijl, thema, plugins, domeinnaam-advies en
een legal hub (privacy, cookies, voorwaarden, en bij een webshop ook herroepingsrecht en verzending).
Elke klant krijgt eerst een **proefsite op een subdomein** (bv. `bakkerij.site2go.be`, niet zichtbaar voor
zoekmachines), die **7 dagen** online blijft. Betaalt de klant niet, dan gaat de proefsite vanzelf offline
(ze wordt niet verwijderd). Na betaling wordt de site een **losse WordPress op het eigen domein** van de klant.
De proefsites draaien op een WordPress Multisite; zie [SETUP-VIMEXX.md](SETUP-VIMEXX.md) om dat op te zetten.

**Stroom:**

1. **Intake**: de klant beantwoordt de vragen en kiest een domeinnaam (knop *Controleer* kijkt of ze vrij is).
2. **Bouwplan + voorbeeld** door de agent. Daarna kiest de klant **afbeeldingen**: eigen foto's (met
   rechtenverklaring), gratis stockfoto's of AI-beelden. Zie [AFBEELDINGEN.md](AFBEELDINGEN.md).
3. **Proefsite** op `klant.site2go.be`, 7 dagen geldig. Je kan verlengen of meteen offline halen.
4. **Betaling** (Mollie, voorlopig testmodus). Na betaling staat de proefsite weer online zonder vervaldatum,
   en Site2go zet een taak klaar om het domein te registreren.
5. **Export**: één klik maakt een zip-pakket (WordPress, thema, plugins, media, database, ook WooCommerce).
   Je zet het op het domein van de klant en opent het installatiescript. Daarna gaat de kopie op het
   netwerk offline (niet verwijderd), als reserve.

Op de resultaatpagina van elke klant staan die stappen onder elkaar; op `/klanten` zie je iedereen met status.

## Wat zit erin

| Bestand | Wat het doet |
|---|---|
| `machine/vragen.yaml` | De intakevragen. Pas ze hier aan, zonder code. |
| `machine/agent.py` | De agent: antwoorden → bouwplan (Claude, of demo-modus zonder sleutel). |
| `machine/siteplan.py` | Hoe een bouwplan eruitziet. |
| `machine/afbeeldingen.py` | Afbeeldingen: uploads controleren, stockfoto's zoeken (Pixabay, Pexels, Unsplash), AI-beelden (OpenAI). |
| `machine/voorbeeld.py` | Maakt een HTML-voorbeeld van de site. |
| `machine/wordpress.py` | Zet de pagina's op een WordPress-site via de REST API. |
| `machine/netwerk.py` | Praat met het netwerk: proefsites maken, offline/online zetten, exporteren. |
| `machine/domeinen.py` | Domeinvoorstellen en controle of een domein vrij is (DNS Belgium voor .be, RDAP voor de rest). |
| `machine/registrar.py` | Domein registreren na betaling: voorlopig een taak voor jou; plaats voor de Vimexx-API. |
| `machine/betaling.py` | Betaling: plaatshouder voor Mollie, met testmodus. |
| `wordpress-plugin/site2go-connector.php` | Plugin voor het Multisite-netwerk (installeren in `mu-plugins`). |
| `wordpress-plugin/site2go/installer.php` | Installatiescript dat in elk exportpakket zit. |
| `tests/` | Automatische tests (`python -m pytest tests`). |
| `app.py` | De webpagina met het formulier. |

## Opstarten (op je eigen computer)

1. Installeer Python 3.11 of nieuwer.
2. In deze map:
   ```
   python -m venv .venv
   .venv/bin/pip install -r requirements.txt      (Windows: .venv\Scripts\pip ...)
   cp .env.example .env
   .venv/bin/python app.py
   ```
3. Open http://localhost:5000

Zonder Claude-sleutel draait alles in **demo-modus** (eenvoudig sjabloon). Voor echte AI-teksten:
`ant auth login` (Claude Console-account) of zet `ANTHROPIC_API_KEY` in `.env`.

## Proefsites en eigen domeinen

Zet eenmalig het Multisite-netwerk op: zie [SETUP-VIMEXX.md](SETUP-VIMEXX.md). Daar staat ook hoe je een
klant na betaling naar zijn eigen domein verhuist.

### Hoe de 7 dagen werken
- Bij het maken van de proefsite krijgt ze een vervaldatum. Bezoekers zien bovenaan "Voorbeeldsite ... beschikbaar tot ...".
- WordPress kijkt **elk uur** of er proefsites verlopen zijn en zet die offline. Bezoekers zien dan
  "Website tijdelijk offline"; jij (netwerkbeheerder) ziet de site nog wel.
- Er wordt **nooit iets verwijderd**. Verlengen of betalen zet de site meteen terug online.
- Knop op `/klanten`: *Verlopen proefsites nu offline halen* (doet hetzelfde meteen, en werkt de lijst bij).

### Betalen (testmodus)
Zolang `MOLLIE_API_KEY` leeg is, opent *Maak betaallink* een nagemaakte betaalpagina met de knoppen
*Betaling geslaagd* en *Betaling mislukt*. Zo kan je de hele stroom uitproberen zonder geld.
Betaalde een klant via overschrijving? Gebruik *Klant betaalde anders*.

## Testen

`python -m pytest tests` test domeinnamen, betalen en het installatiescript zonder echte Vimexx-verbinding.
De hele stroom (proefsite, offline na 7 dagen, betalen, export, installeren op een nieuw domein, ook met
een webshop-tabel) is ook getest op een nagebouwd Multisite-netwerk op een testcomputer.

## Nog niet in deze test

Mollie echt koppelen, domeinnaam automatisch registreren via de Vimexx-API, het exportpakket automatisch op
de hosting van de klant zetten (nu: uploaden en het installatiescript openen), huisstijl en menu automatisch
toepassen op de proefsite, WooCommerce-producten aanmaken, juridische teksten volledig laten genereren en
nakijken, meerdere talen, e-mails naar de klant (bv. "je proefsite verloopt morgen").
