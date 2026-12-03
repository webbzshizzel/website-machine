# Website Machine (testversie)

Een klant beantwoordt een intakevragenlijst. Een AI-agent (Claude) maakt daaruit een bouwplan voor een
WordPress.org-website: pagina's met uitgeschreven teksten, huisstijl, thema, plugins, domeinnaam-advies en
een legal hub (privacy, cookies, voorwaarden, en bij een webshop ook herroepingsrecht en verzending).
Met één klik zet je dat plan als **concept**-pagina's op een WordPress-site.

## Wat zit erin

| Bestand | Wat het doet |
|---|---|
| `machine/vragen.yaml` | De intakevragen. Pas ze hier aan, zonder code. |
| `machine/agent.py` | De agent: antwoorden → bouwplan (Claude, of demo-modus zonder sleutel). |
| `machine/siteplan.py` | Hoe een bouwplan eruitziet. |
| `machine/voorbeeld.py` | Maakt een HTML-voorbeeld van de site. |
| `machine/wordpress.py` | Zet het plan als concept op WordPress via de REST API. |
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

## Publiceren naar WordPress

Maak in WordPress een **applicatiewachtwoord** aan (Gebruikers → Profiel → Applicatiewachtwoorden) en zet
`WP_URL`, `WP_USER` en `WP_APP_PASSWORD` in `.env`. Dat bestand komt nooit op GitHub.
Alles wordt als concept aangemaakt: je kijkt het na en zet het zelf live.

## Nog niet in deze test

Automatisch thema en plugins installeren, domeinnaam registreren, WooCommerce-producten aanmaken,
juridische teksten volledig laten genereren en nakijken, meerdere talen.
