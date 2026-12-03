# Website Machine (testversie)

Een klant beantwoordt een intakevragenlijst. Een AI-agent (Claude) maakt daaruit een bouwplan voor een
WordPress.org-website: pagina's met uitgeschreven teksten, huisstijl, thema, plugins, domeinnaam-advies en
een legal hub (privacy, cookies, voorwaarden, en bij een webshop ook herroepingsrecht en verzending).
Elke klant krijgt eerst een **proefsite op een subdomein** (bv. `bakkerij.jouwmerk.be`, niet zichtbaar voor
zoekmachines). Na betaling verhuist de site met één klik naar het **eigen domein** van de klant.
Dit draait op een WordPress Multisite; zie [SETUP-VIMEXX.md](SETUP-VIMEXX.md) om dat op te zetten.

**Stroom:** intake → bouwplan → voorbeeld → proefsite op subdomein → klant betaalt → eigen domein.

## Wat zit erin

| Bestand | Wat het doet |
|---|---|
| `machine/vragen.yaml` | De intakevragen. Pas ze hier aan, zonder code. |
| `machine/agent.py` | De agent: antwoorden → bouwplan (Claude, of demo-modus zonder sleutel). |
| `machine/siteplan.py` | Hoe een bouwplan eruitziet. |
| `machine/voorbeeld.py` | Maakt een HTML-voorbeeld van de site. |
| `machine/wordpress.py` | Zet de pagina's op een WordPress-site via de REST API. |
| `machine/netwerk.py` | Maakt proefsites op subdomeinen en verhuist ze naar een eigen domein. |
| `wordpress-plugin/website-machine-connector.php` | Plugin voor het Multisite-netwerk (installeren in `mu-plugins`). |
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

Zet eenmalig het Multisite-netwerk op: zie [SETUP-VIMEXX.md](SETUP-VIMEXX.md).
Daarna vind je op de resultaatpagina van elke klant de knoppen **Maak proefsite** en (na betaling)
**Verhuis naar eigen domein**. Op `/klanten` zie je alle klanten met hun status.

## Nog niet in deze test

Online betaling (bv. Mollie) die de verhuis automatisch start, huisstijl en menu automatisch toepassen op de
proefsite, domeinnaam automatisch registreren, WooCommerce-producten aanmaken,
juridische teksten volledig laten genereren en nakijken, meerdere talen.
