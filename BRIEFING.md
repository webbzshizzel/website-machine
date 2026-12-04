# Briefing- en offertetool

Een klant die een website of webshop wil, beantwoordt op `site2go.be` een paar vragen van een AI-assistent.
Daaruit maakt de tool een **offerte op maat**. Jij kijkt elke offerte na en keurt ze goed; pas dan ziet de
klant ze en kan hij online akkoord geven.

```
Klant                                           Jij (beheer)
1. Start briefing (toestemming, NL of FR)
2. Gesprek met de AI (± 5 min, max. 18 vragen)
3. Contactgegevens (formulier, zonder AI)  ──►  4. Nakijken, aanpassen, goedkeuren
5. Offerte bekijken, looptijd kiezen, akkoord ◄──  (link naar de klant mailen)
```

## Hoe de prijs ontstaat

De AI **bepaalt geen bedragen**. Ze haalt alleen vaste kenmerken uit het gesprek (webshop ja/nee, aantal
pagina's, talen, bestelformulier, online betalen, afspraken boeken, teksten, foto's, deadline...).
Daarna rekent `briefing/prijsengine.py` met de vaste prijslijst **`briefing/prijzen.yaml`**:

1. Voor elke formule (Start, Website, Website Plus, Webshop) kijkt de engine of ze past en welke opties erbij
   moeten (bv. extra taal, extra pagina's, bestelformulier, teksten schrijven).
2. Ze kiest de formule die **over 12 maanden het goedkoopst** is voor de klant. In het beheerscherm kan je
   een andere kiezen.
3. Ze toont de opbouw: opstartkost, maandprijs, opties, en per betaalwijze de korting
   (jaar vooruit = 1 maand gratis, 24 maanden -10%, 36 maanden -15%), excl. en incl. 21% btw.

**Prijzen aanpassen:** open `briefing/prijzen.yaml`, verander de bedragen en herstart de app.
Zolang daar `voorlopig: true` staat, krijgt elke offerte de melding "voorlopige prijzen".
Een offerte die al bestaat, houdt haar bedragen tot jij ze in het beheerscherm opnieuw opslaat.

## Beheerscherm

`/beheer/briefings/` (inloggen met `BEHEER_GEBRUIKER` en `BEHEER_WACHTWOORD` uit `.env`). Per briefing zie je:
contactgegevens, samenvatting, het volledige gesprek, de offerte, en de kenmerken. Je kan:

- kenmerken verbeteren (als de AI iets verkeerd begreep) en opnieuw laten rekenen;
- een andere formule kiezen, opties schrappen, maatwerk-uren toevoegen (x uurtarief), eigen regels met
  eigen bedragen toevoegen (bv. een korting);
- een opmerking voor de klant en een interne notitie schrijven;
- **Goedkeuren en vrijgeven**: de klant ziet dan de offerte (30 dagen geldig). Mail hem de link met de knop
  *Mail de klant*. E-mails versturen doet de app zelf nog niet;
- een offerte intrekken of een briefing definitief wissen (bv. op vraag van de klant).

## Privacy (AVG) en beveiliging

- **Dataminimalisatie.** In het gesprek worden geen persoonsgegevens gevraagd. Typt de klant toch een
  e-mailadres, telefoonnummer, rekeningnummer of rijksregisternummer, dan wordt dat vervangen door
  `[verwijderd]` voor het naar de AI gaat of bewaard wordt. Contactgegevens (naam, zaak, e-mail, optioneel
  telefoon en ondernemingsnummer) komen pas daarna, in een gewoon formulier dat **niet** naar de AI gaat.
- **Toestemming** met verwijzing naar de privacyverklaring is verplicht om te starten; het tijdstip wordt bewaard.
  De startpagina zegt dat de vragen door een AI (Claude van Anthropic) gesteld worden.
- **Versleutelde opslag.** Alles staat versleuteld in een SQLite-database (`BRIEFING_SLEUTEL`). De link van de
  klant bevat een geheim van 256 bits en staat alleen als hash (en versleuteld voor jou) in de database.
- **Bewaartermijnen** (aan te passen in `.env`): onafgemaakt gesprek 30 dagen, offerte zonder akkoord
  180 dagen, aanvaarde offerte 10 jaar (vraag je boekhouder of dat klopt voor jou). Daarna wordt alles
  automatisch gewist. De klant kan zelf tijdens het gesprek alles wissen.
- **Misbruik en kosten:** max. 5 nieuwe briefings per IP per uur, 15 antwoorden per minuut per briefing (40 per IP), 18 vragen en
  600 tekens per antwoord, 60.000 AI-tokens per briefing (met Claude Opus 5.5 geschat 10 à 30 cent per briefing, hooguit ongeveer € 1) en
  600 AI-beurten per dag voor de hele app. Daarboven gaat het gesprek verder met vaste vragen, zonder AI.
- **Prompt-injectie:** wat de klant typt, krijgt de AI als gegevens, niet als opdracht. De AI kan alleen
  kenmerken uit vaste keuzes teruggeven; een "prijs" of "korting" van de AI wordt genegeerd. Wil de AI
  stoppen terwijl er nog iets ontbreekt, dan vraagt de app zelf verder. En jij keurt elke offerte goed.
- **Beheer:** wachtwoord, blokkering na 5 foute pogingen (15 min), CSRF-bescherming, cookies alleen via
  HTTPS als `ACHTER_PROXY=ja`. Pagina's mogen niet in andere sites ingebed worden, behalve de briefing op
  `site2go.be`.

Nog te doen voor je live gaat: de privacyverklaring van site2go.be aanvullen met de briefing (doel: offerte
maken; grondslag: precontractuele maatregelen en toestemming; ontvanger: Anthropic als verwerker;
bewaartermijnen hierboven), en een verwerkersovereenkomst met Anthropic (zit in hun commerciële voorwaarden).

## Lokaal testen

```bash
pip install -r requirements.txt
python briefing_app.py          # open http://localhost:5050/briefing/
```

Zonder `ANTHROPIC_API_KEY` werkt een **nagebootste AI**: vaste vragen, antwoorden herkend met eenvoudige
regels. Ideaal om de flow te testen. Met een sleutel in `.env` (nooit in de chat!) stelt Claude de vragen.
Tests: `python -m pytest tests/test_briefing.py`.

## Online zetten

Vimexx kan geen Python-apps draaien. De tool is een **aparte app** (`briefing_app.py`) die je op bv.
`app.site2go.be` zet, en die je in de pagina *Start je briefing* van site2go.be inbedt.

**Met Render (aanbevolen, ± € 7 per maand):**
1. Op render.com: *New > Web Service*, kies de GitHub-repo `website-machine`.
2. Build: `pip install -r requirements.txt` · Start: `gunicorn briefing_app:app --workers 1 --threads 8 --bind 0.0.0.0:$PORT`
3. Voeg een *Disk* toe (1 GB, map `/var/data`) en zet `SITE2GO_DATA=/var/data`.
4. Zet onder *Environment*: `BEHEER_WACHTWOORD`, `SECRET_KEY`, `BRIEFING_SLEUTEL`, `ANTHROPIC_API_KEY`, `ACHTER_PROXY=ja`.
5. Bij Vimexx in de DNS van site2go.be: een CNAME `app` naar het Render-adres; in Render het domein `app.site2go.be` toevoegen.
   Let op: site2go.be heeft een wildcard (`*.site2go.be`) voor proefsites; een aparte `app`-record gaat daarboven.

**Inbedden in site2go.be** (WordPress, blok *Aangepaste HTML* op de pagina *Start je briefing*):

```html
<div id="site2go-briefing" data-app="https://app.site2go.be" data-taal="nl"></div>
<script src="https://app.site2go.be/briefing/static/inbedden.js" defer></script>
```

Voor de Franse pagina `data-taal="fr"`. Of eenvoudiger: een knop die linkt naar `https://app.site2go.be/briefing/?taal=nl`.

**Alternatief:** de tool herbouwen als WordPress-plugin (PHP), dan draait alles op Vimexx. Meer werk, en de
AI-aanroep en versleuteling moeten dan in PHP.

## Bestanden

| Bestand | Wat het doet |
|---|---|
| `briefing/prijzen.yaml` | **De prijslijst.** Alle bedragen komen hieruit. |
| `briefing/prijsengine.py` | Rekent kenmerken + prijslijst om naar een offerte. Geen AI. |
| `briefing/kenmerken.py` | Welke kenmerken de AI mag teruggeven, en welke nodig zijn voor een prijs. |
| `briefing/llm.py` | De AI: Claude (Anthropic-API) of de nagebootste AI. Nieuwe aanbieder = nieuwe klasse. |
| `briefing/gesprek.py` | Eén antwoord verwerken: grenzen, persoonsgegevens weghalen, volgende vraag. |
| `briefing/opslag.py` | Versleutelde opslag en bewaartermijnen. |
| `briefing/beveiliging.py` | Rate limiting, inlog, CSRF, beveiligingsheaders. |
| `briefing/web.py` | De pagina's voor klant en beheer. |
| `briefing/teksten.py` | Alle teksten in NL en FR. |
| `briefing_app.py` | Start de tool als aparte app. |
