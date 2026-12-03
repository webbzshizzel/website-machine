"""Publiceert een SitePlan als concept-pagina's op een WordPress.org-site via de REST API.

Werkt met een applicatiewachtwoord (WordPress > Gebruikers > Profiel > Applicatiewachtwoorden).
Alles wordt als CONCEPT (draft) aangemaakt, zodat niets live gaat zonder dat je het nakijkt.
Plugins en thema installeren doe je (voorlopig) zelf in WordPress; het plan zegt welke.
"""
import os

import requests

from .siteplan import Pagina, SitePlan

JURIDISCH_SJABLOON = (
    "<p><em>Concepttekst, nog na te kijken.</em> Deze pagina hoort bij de legal hub van {bedrijf}. "
    "{waarom}</p><p>Vul aan met een generator (bv. Complianz) of laat nakijken door een jurist.</p>"
)


def _pagina_html(p: Pagina) -> str:
    delen = []
    for s in p.secties:
        delen.append(f"<!-- wp:heading --><h2>{s.titel}</h2><!-- /wp:heading -->")
        delen.append(f"<!-- wp:html -->{s.inhoud}<!-- /wp:html -->")
        if s.knop_tekst:
            delen.append(
                f'<!-- wp:buttons --><div class="wp-block-buttons"><!-- wp:button --><div class="wp-block-button">'
                f'<a class="wp-block-button__link" href="{s.knop_link or "#"}">{s.knop_tekst}</a></div>'
                f"<!-- /wp:button --></div><!-- /wp:buttons -->"
            )
    return "\n".join(delen)


def publiceer(plan: SitePlan, url: str | None = None, gebruiker: str | None = None,
              wachtwoord: str | None = None) -> list[dict]:
    url = (url or os.environ["WP_URL"]).rstrip("/")
    auth = (gebruiker or os.environ["WP_USER"], wachtwoord or os.environ["WP_APP_PASSWORD"])
    api = f"{url}/wp-json/wp/v2"

    # Controle: kloppen de gegevens?
    r = requests.get(f"{api}/users/me", auth=auth, timeout=30)
    if r.status_code != 200:
        raise RuntimeError(f"Inloggen op WordPress mislukt ({r.status_code}). Kijk WP_URL, WP_USER en het applicatiewachtwoord na.")

    resultaat = []
    for p in plan.paginas:
        data = {"title": p.titel, "slug": p.slug, "status": "draft", "content": _pagina_html(p),
                "excerpt": p.seo_beschrijving}
        r = requests.post(f"{api}/pages", auth=auth, json=data, timeout=60)
        r.raise_for_status()
        resultaat.append({"titel": p.titel, "id": r.json()["id"], "link": r.json()["link"]})

    for j in plan.juridisch:
        data = {"title": j.titel, "slug": j.slug, "status": "draft",
                "content": JURIDISCH_SJABLOON.format(bedrijf=plan.site_titel, waarom=j.waarom)}
        r = requests.post(f"{api}/pages", auth=auth, json=data, timeout=60)
        r.raise_for_status()
        resultaat.append({"titel": j.titel, "id": r.json()["id"], "link": r.json()["link"]})

    requests.post(f"{api}/settings", auth=auth, timeout=30,
                  json={"title": plan.site_titel, "description": plan.slogan})
    return resultaat
