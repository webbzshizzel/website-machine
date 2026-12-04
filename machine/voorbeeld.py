"""Maakt een HTML-voorbeeld van een SitePlan, zodat je het resultaat ziet vóór publicatie op WordPress."""
from html import escape

from .siteplan import SitePlan


def render_voorbeeld(plan: SitePlan, beelden: list[dict] | None = None, beeld_src=None) -> str:
    """beelden: gekozen afbeeldingen (zie machine/afbeeldingen.py); beeld_src(b) geeft de URL om ze te tonen.
    De eerste afbeelding komt in de hero van de homepagina, de rest in een galerij op de homepagina."""
    from .afbeeldingen import credit_html
    beelden = [b for b in (beelden or []) if beeld_src]
    s = plan.huisstijl
    fonts = "&family=".join(f.replace(" ", "+") for f in {s.lettertype_titels, s.lettertype_tekst})
    menu = "".join(
        f'<a href="#{escape(p.slug)}">{escape(p.titel)}</a>' for p in plan.paginas if p.slug in plan.menu
    )
    paginas = []
    for p in plan.paginas:
        blokken = []
        for sec in p.secties:
            knop = (f'<a class="knop" href="#">{escape(sec.knop_tekst)}</a>' if sec.knop_tekst else "")
            stijl = ""
            if p.slug == "home" and sec.type == "hero" and beelden:
                stijl = (f' style="background:linear-gradient(rgba(0,0,0,.45),rgba(0,0,0,.45)),'
                         f'url(\'{escape(beeld_src(beelden[0]))}\') center/cover"')
            # inhoud is door de agent gemaakte HTML (p, ul, li, strong)
            blokken.append(f'<section class="sec {sec.type}"{stijl}><h2>{escape(sec.titel)}</h2>{sec.inhoud}{knop}</section>')
        if p.slug == "home" and len(beelden) > 1:
            fotos = "".join(f'<figure><img src="{escape(beeld_src(b))}" alt="{escape(b.get("alt", ""))}" loading="lazy">'
                            f'</figure>' for b in beelden[1:])
            blokken.insert(max(len(blokken) - 1, 1), f'<section class="sec galerij"><div class="fotos">{fotos}</div></section>')
        paginas.append(
            f'<article id="{escape(p.slug)}"><div class="label">Pagina: {escape(p.titel)} '
            f'<span>/{escape(p.slug)} · SEO: {escape(p.seo_titel)}</span></div>{"".join(blokken)}</article>'
        )
    legal = " · ".join(escape(j.titel) for j in plan.juridisch)
    credits = [credit_html(b) for b in beelden if b["bron"] != "upload"]
    if credits:
        legal += " · Beeldverantwoording: " + "; ".join(credits)
    plugins = "".join(f"<li><strong>{escape(x.naam)}</strong>: {escape(x.reden)}</li>" for x in plan.plugins)
    vragen = "".join(f"<li>{escape(v)}</li>" for v in plan.open_vragen) or "<li>Geen</li>"
    return f"""<!doctype html><html lang="nl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(plan.site_titel)} (voorbeeld)</title>
<link href="https://fonts.googleapis.com/css2?family={fonts}&display=swap" rel="stylesheet">
<style>
:root{{--p:{s.primaire_kleur};--a:{s.accent_kleur};--bg:{s.achtergrond_kleur};--t:{s.tekst_kleur}}}
body{{margin:0;background:var(--bg);color:var(--t);font-family:'{s.lettertype_tekst}',sans-serif;line-height:1.6}}
header{{background:var(--p);color:#fff;padding:16px 24px;display:flex;flex-wrap:wrap;gap:16px;align-items:center;justify-content:space-between}}
header b{{font-family:'{s.lettertype_titels}',serif;font-size:1.4rem}} header nav a{{color:#fff;margin-left:16px;text-decoration:none}}
h1,h2{{font-family:'{s.lettertype_titels}',serif;color:var(--p)}}
article{{max-width:960px;margin:0 auto;padding:24px 16px;border-bottom:4px dashed #ddd}}
.label{{font-size:.8rem;background:#fffbe6;border:1px solid #f0d36b;padding:6px 10px;border-radius:6px;margin-bottom:12px}} .label span{{color:#888}}
.sec{{padding:24px 0}} .hero{{background:var(--p);color:#fff;padding:48px 24px;border-radius:12px}} .hero h2{{color:#fff;font-size:2.2rem}}
.cta{{background:#f4f4f4;padding:32px 24px;border-radius:12px;text-align:center}}
.knop{{display:inline-block;background:var(--a);color:#fff;padding:12px 22px;border-radius:8px;text-decoration:none;font-weight:600;margin-top:8px}}
.info{{max-width:960px;margin:0 auto;padding:24px 16px;font-size:.95rem}}
.fotos{{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:12px}} .fotos figure{{margin:0}}
.fotos img{{width:100%;aspect-ratio:3/2;object-fit:cover;border-radius:8px;display:block}}
footer a{{color:#eee}}
footer{{background:#222;color:#ccc;padding:20px;text-align:center;font-size:.85rem}}
</style></head><body>
<header><b>{escape(plan.site_titel)}</b><nav>{menu}</nav></header>
{"".join(paginas)}
<div class="info"><h2>Technisch bouwplan</h2>
<p><strong>Thema:</strong> {escape(plan.thema)} · <strong>Webshop:</strong> {"ja" if plan.webshop else "nee"} · <strong>Taal:</strong> {escape(plan.taal)}</p>
<p><strong>Domeinnaam:</strong> {escape(plan.domeinnaam_advies)}</p>
<h3>Plugins</h3><ul>{plugins}</ul>
<h3>Nog na te vragen bij de klant</h3><ul>{vragen}</ul></div>
<footer>{escape(plan.slogan)}<br>Legal hub: {legal}</footer>
</body></html>"""
