"""Publiceert een SitePlan als concept-pagina's op een WordPress.org-site via de REST API.

Werkt met een applicatiewachtwoord (WordPress > Gebruikers > Profiel > Applicatiewachtwoorden).
Op een proefsite (subdomein, niet geïndexeerd) worden pagina's meteen gepubliceerd zodat de klant ze kan
bekijken. Op een gewone site kies je status="draft" (concept).
Plugins en thema installeren doe je (voorlopig) zelf in WordPress; het plan zegt welke.
"""
import os
from html import escape
from pathlib import Path

import requests

from .afbeeldingen import credit_html, credit_tekst
from .siteplan import Pagina, SitePlan

JURIDISCH_SJABLOON = (
    "<p><em>Concepttekst, nog na te kijken.</em> Deze pagina hoort bij de legal hub van {bedrijf}. "
    "{waarom}</p><p>Vul aan met een generator (bv. Complianz) of laat nakijken door een jurist.</p>"
)


def _beeld_blok(b: dict) -> str:
    """Gutenberg-afbeeldingsblok met bronvermelding als bijschrift (behalve bij eigen beelden)."""
    url, alt = escape(b["wp_url"] if b.get("wp_url") else b["url"]), escape(b.get("alt", ""))
    attrs = f'{{"id":{b["wp_media_id"]},"sizeSlug":"large"}}' if b.get("wp_media_id") else '{"sizeSlug":"large"}'
    klasse = f' class="wp-image-{b["wp_media_id"]}"' if b.get("wp_media_id") else ""
    onder = "" if b["bron"] == "upload" else f'<figcaption class="wp-element-caption">{credit_html(b)}</figcaption>'
    return (f'<!-- wp:image {attrs} --><figure class="wp-block-image size-large"><img src="{url}" alt="{alt}"'
            f'{klasse}/>{onder}</figure><!-- /wp:image -->')


def _pagina_html(p: Pagina, beelden: list[dict] | None = None) -> str:
    beelden = [b for b in beelden or [] if b.get("wp_url") or b.get("url")]
    delen = []
    for i, s in enumerate(p.secties):
        if p.slug == "home" and beelden and s.type == "hero":
            delen.append(_beeld_blok(beelden[0]))
        if p.slug == "home" and len(beelden) > 1 and i == len(p.secties) - 1 and i > 0:
            delen.append('<!-- wp:gallery {"linkTo":"none"} --><figure class="wp-block-gallery has-nested-images '
                         'columns-default is-cropped">' + "".join(_beeld_blok(b) for b in beelden[1:])
                         + "</figure><!-- /wp:gallery -->")
        delen.append(f"<!-- wp:heading --><h2>{s.titel}</h2><!-- /wp:heading -->")
        delen.append(f"<!-- wp:html -->{s.inhoud}<!-- /wp:html -->")
        if s.knop_tekst:
            delen.append(
                f'<!-- wp:buttons --><div class="wp-block-buttons"><!-- wp:button --><div class="wp-block-button">'
                f'<a class="wp-block-button__link" href="{s.knop_link or "#"}">{s.knop_tekst}</a></div>'
                f"<!-- /wp:button --></div><!-- /wp:buttons -->"
            )
    return "\n".join(delen)


def upload_media(beelden: list[dict], beeldmap: Path, url: str | None = None, gebruiker: str | None = None,
                 wachtwoord: str | None = None) -> list[dict]:
    """Zet de afbeeldingen in de mediabibliotheek van de site (en dus later ook in het exportpakket).

    Bron, auteur, licentie en link komen in het bijschrift en de beschrijving van elk mediabestand.
    Unsplash-beelden worden niet geüpload: hun API-regels eisen dat je hun eigen beeld-URL gebruikt.
    Zet bij elk geüpload beeld wp_media_id en wp_url; geeft de lijst terug.
    """
    url = (url or os.environ["WP_URL"]).rstrip("/")
    auth = (gebruiker or os.environ["WP_USER"], wachtwoord or os.environ["WP_APP_PASSWORD"])
    api = f"{url}/wp-json/wp/v2"
    for b in beelden:
        if b.get("hotlink") or (b.get("wp_media_id") and b.get("wp_site") == url) or not b.get("bestand"):
            continue
        data = (beeldmap / b["bestand"]).read_bytes()
        r = requests.post(f"{api}/media", auth=auth, data=data, timeout=120, headers={
            "Content-Type": b.get("mime", "image/jpeg"),
            "Content-Disposition": f'attachment; filename="site2go-{b["id"]}{Path(b["bestand"]).suffix}"'})
        r.raise_for_status()
        media = r.json()
        beschrijving = [credit_tekst(b)]
        if b.get("bron_url"):
            beschrijving.append(f"Bron: {b['bron_url']}")
        if b.get("licentie_url"):
            beschrijving.append(f"Licentie: {b['licentie']} ({b['licentie_url']})")
        if b["bron"] == "upload":
            beschrijving.append(f"Rechtenverklaring {b.get('verklaring_id')} (Site2go), "
                                f"origineel {b.get('oorspronkelijke_naam')}, sha256 {b.get('sha256_origineel')}")
        if b["bron"] == "ai":
            beschrijving.append(f"Model: {b['ai']['model']}. Prompt: {b['ai']['prompt']}")
        requests.post(f"{api}/media/{media['id']}", auth=auth, timeout=60, json={
            "alt_text": b.get("alt", ""), "caption": "" if b["bron"] == "upload" else credit_html(b),
            "description": "\n".join(beschrijving), "title": b.get("alt") or credit_tekst(b)})
        b |= {"wp_media_id": media["id"], "wp_url": media.get("source_url"), "wp_site": url}
    return beelden


def beeldverantwoording(beelden: list[dict]) -> str:
    regels = [f"<li>{credit_html(b)}</li>" for b in beelden if b["bron"] != "upload"]
    eigen = sum(b["bron"] == "upload" for b in beelden)
    if eigen:
        regels.append(f"<li>{eigen} eigen beeld{'en' if eigen != 1 else ''} van {{bedrijf}}.</li>")
    return "<p>Bronnen van de afbeeldingen op deze website:</p><ul>" + "".join(regels) + "</ul>"


def publiceer(plan: SitePlan, url: str | None = None, gebruiker: str | None = None,
              wachtwoord: str | None = None, status: str = "draft", beelden: list[dict] | None = None,
              beeldmap: Path | None = None) -> list[dict]:
    url = (url or os.environ["WP_URL"]).rstrip("/")
    auth = (gebruiker or os.environ["WP_USER"], wachtwoord or os.environ["WP_APP_PASSWORD"])
    api = f"{url}/wp-json/wp/v2"

    # Controle: kloppen de gegevens?
    r = requests.get(f"{api}/users/me", auth=auth, timeout=30)
    if r.status_code != 200:
        raise RuntimeError(f"Inloggen op WordPress mislukt ({r.status_code}). Kijk WP_URL, WP_USER en het applicatiewachtwoord na.")

    if beelden and beeldmap:
        upload_media(beelden, beeldmap, url, *auth)

    resultaat = []
    for p in plan.paginas:
        data = {"title": p.titel, "slug": p.slug, "status": status, "content": _pagina_html(p, beelden),
                "excerpt": p.seo_beschrijving}
        r = requests.post(f"{api}/pages", auth=auth, json=data, timeout=60)
        r.raise_for_status()
        resultaat.append({"titel": p.titel, "id": r.json()["id"], "link": r.json()["link"]})

    for j in plan.juridisch:
        data = {"title": j.titel, "slug": j.slug, "status": status,
                "content": JURIDISCH_SJABLOON.format(bedrijf=plan.site_titel, waarom=j.waarom)}
        r = requests.post(f"{api}/pages", auth=auth, json=data, timeout=60)
        r.raise_for_status()
        resultaat.append({"titel": j.titel, "id": r.json()["id"], "link": r.json()["link"]})

    if beelden and any(b["bron"] != "upload" for b in beelden):
        data = {"title": "Beeldverantwoording", "slug": "beeldverantwoording", "status": status,
                "content": "<!-- wp:html -->" + beeldverantwoording(beelden).replace("{bedrijf}", escape(plan.site_titel))
                           + "<!-- /wp:html -->"}
        r = requests.post(f"{api}/pages", auth=auth, json=data, timeout=60)
        r.raise_for_status()
        resultaat.append({"titel": "Beeldverantwoording", "id": r.json()["id"], "link": r.json()["link"]})

    instellingen = {"title": plan.site_titel, "description": plan.slogan}
    home = next((r for r, p in zip(resultaat, plan.paginas) if p.slug == "home"), None)
    if home and status == "publish":
        instellingen |= {"show_on_front": "page", "page_on_front": home["id"]}
    requests.post(f"{api}/settings", auth=auth, json=instellingen, timeout=30)
    return resultaat
