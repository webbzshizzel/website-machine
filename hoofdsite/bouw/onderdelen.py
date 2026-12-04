"""Gedeelde kop- en voettekst voor de Site2go-hoofdsite, in het Nederlands en het Frans.

In de paginabestanden (bouw/paginas/nl/*.html en bouw/paginas/fr/*.html) gebruik je:
  {{L:sleutel}}   link naar een pagina in dezelfde taal (sleutels: zie PAGINAS hieronder)
  {{A}}           map met lettertypes, beelden en voorbeelden (wordt ingevuld per bouw)
  {{CONCEPT_BALK}} en {{LEGAL_NAV}} op de juridische pagina's.
Draai: python3 bouw/bouw.py (statische versie) of python3 bouw/bouw_wp.py (WordPress-thema).
"""

LOGO_SVG = """<svg viewBox="0 0 40 40" aria-hidden="true"><rect width="40" height="40" rx="11" fill="#2450ff"/><path d="M24 11H12.5A3.5 3.5 0 0 0 9 14.5v13a3.5 3.5 0 0 0 3.5 3.5h15a3.5 3.5 0 0 0 3.5-3.5V20" fill="none" stroke="#fff" stroke-width="2.8" stroke-linecap="round"/><path d="M9.5 17.5H20" stroke="#fff" stroke-width="2.8" stroke-linecap="round"/><path d="M19 21l12-12M23.5 8.5H31.5V16.5" fill="none" stroke="#ffb020" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/></svg>"""

# sleutel: (statisch bestand, WordPress-pad, paginatitel, beschrijving)
PAGINAS = {
    "nl": {
        "home": ("index.html", "/", "Site2go · Jouw website, scherp geprijsd en altijd van jou",
                 "Site2go bouwt websites en webshops op WordPress voor zelfstandigen en kmo's. Kleine opstartkost, lage maandprijs, en de site is van jou."),
        "start": ("start.html", "/start/", "Start je briefing · Site2go", "Start je briefing: beantwoord een paar vragen en krijg een offerte op maat."),
        "privacy": ("privacy.html", "/privacy/", "Privacyverklaring (concept) · Site2go", "Privacyverklaring van Site2go."),
        "voorwaarden": ("voorwaarden.html", "/algemene-voorwaarden/", "Algemene voorwaarden (concept) · Site2go", "Algemene voorwaarden van Site2go."),
        "verwerker": ("verwerkersovereenkomst.html", "/verwerkersovereenkomst/", "Verwerkersovereenkomst (concept) · Site2go", "Verwerkersovereenkomst van Site2go."),
        "cookies": ("cookies.html", "/cookies/", "Cookiebeleid (concept) · Site2go", "Cookiebeleid van Site2go."),
    },
    "fr": {
        "home": ("fr/index.html", "/fr/", "Site2go · Votre site web, à prix serré et toujours à vous",
                 "Site2go crée des sites web et des e-shops sous WordPress pour les indépendants et les PME. Petits frais de démarrage, mensualité basse, et le site vous appartient."),
        "start": ("fr/demarrer.html", "/fr/demarrer/", "Commencer votre briefing · Site2go", "Commencez votre briefing : répondez à quelques questions et recevez une offre sur mesure."),
        "privacy": ("fr/confidentialite.html", "/fr/confidentialite/", "Politique de confidentialité (projet) · Site2go", "Politique de confidentialité de Site2go."),
        "voorwaarden": ("fr/conditions-generales.html", "/fr/conditions-generales/", "Conditions générales (projet) · Site2go", "Conditions générales de Site2go."),
        "verwerker": ("fr/sous-traitance.html", "/fr/sous-traitance/", "Accord de sous-traitance (projet) · Site2go", "Accord de sous-traitance de Site2go."),
        "cookies": ("fr/cookies.html", "/fr/cookies/", "Politique cookies (projet) · Site2go", "Politique cookies de Site2go."),
    },
}

# sleutel -> bronbestand in bouw/paginas/<taal>/
BRON = {"home": "index.html", "start": "start.html", "privacy": "privacy.html",
        "voorwaarden": "voorwaarden.html", "verwerker": "verwerkersovereenkomst.html", "cookies": "cookies.html"}

LEGAL = ["privacy", "voorwaarden", "verwerker", "cookies"]

T = {
    "nl": {
        "html_lang": "nl-BE", "skip": "Ga naar inhoud", "home_aria": "Site2go, naar de homepage", "menu_open": "Menu openen",
        "menu": [("#hoe", "Hoe het werkt"), ("#formules", "Formules"), ("#eigendom", "Jouw site"), ("#voorbeelden", "Voorbeelden"), ("#faq", "Vragen"), ("#contact", "Contact")],
        "cta": "Start je briefing", "andere": ("FR", "Français", "Version française"),
        "voet_intro": "Webbureau voor zelfstandigen en kmo's. Een professionele website of webshop op WordPress, tegen een scherpe maandprijs. En de site is van jou.",
        "voet_kol": ("Site2go", "Hulp", "Legal hub"),
        "voet_links": [("#hoe", "Hoe het werkt"), ("#formules", "Formules en prijzen"), ("#eigendom", "Jouw site, jouw eigendom"), ("#voorbeelden", "Voorbeelden")],
        "voet_hulp": [("#faq", "Veelgestelde vragen"), ("#contact", "Contact")],
        "legal_namen": {"privacy": "Privacyverklaring", "voorwaarden": "Algemene voorwaarden", "verwerker": "Verwerkersovereenkomst", "cookies": "Cookiebeleid"},
        "legal_kort": {"privacy": "Privacy", "voorwaarden": "Algemene voorwaarden", "verwerker": "Verwerkersovereenkomst", "cookies": "Cookies"},
        "concept": "concept", "bedrijf": "[bedrijfsnaam] · [ondernemingsnummer]", "geen_tracking": "Deze site gebruikt geen tracking-cookies.",
        "concept_balk": ("Concepttekst, nog niet juridisch gecontroleerd",
                         "Deze pagina is een eerste ontwerp. Laat ze nakijken door een jurist voor je ze gebruikt. Alles tussen [vierkante haken] moet nog ingevuld of beslist worden."),
    },
    "fr": {
        "html_lang": "fr-BE", "skip": "Aller au contenu", "home_aria": "Site2go, vers la page d'accueil", "menu_open": "Ouvrir le menu",
        "menu": [("#comment", "Comment ça marche"), ("#formules", "Formules"), ("#propriete", "Votre site"), ("#exemples", "Exemples"), ("#faq", "Questions"), ("#contact", "Contact")],
        "cta": "Commencer le briefing", "andere": ("NL", "Nederlands", "Nederlandstalige versie"),
        "voet_intro": "Agence web pour indépendants et PME. Un site ou un e-shop professionnel sous WordPress, à une mensualité serrée. Et le site vous appartient.",
        "voet_kol": ("Site2go", "Aide", "Legal hub"),
        "voet_links": [("#comment", "Comment ça marche"), ("#formules", "Formules et prix"), ("#propriete", "Votre site, votre propriété"), ("#exemples", "Exemples")],
        "voet_hulp": [("#faq", "Questions fréquentes"), ("#contact", "Contact")],
        "legal_namen": {"privacy": "Politique de confidentialité", "voorwaarden": "Conditions générales", "verwerker": "Accord de sous-traitance", "cookies": "Politique cookies"},
        "legal_kort": {"privacy": "Confidentialité", "voorwaarden": "Conditions générales", "verwerker": "Sous-traitance", "cookies": "Cookies"},
        "concept": "projet", "bedrijf": "[nom de la société] · [numéro d'entreprise]", "geen_tracking": "Ce site n'utilise aucun cookie de suivi.",
        "concept_balk": ("Texte provisoire, pas encore vérifié par un juriste",
                         "Cette page est un premier projet. Faites-la relire par un juriste avant de l'utiliser. Tout ce qui figure entre [crochets] doit encore être complété ou décidé."),
    },
}


class Bouw:
    """Hoe links en bestanden eruitzien: statisch (relatieve bestanden) of WordPress (mooie adressen)."""

    def __init__(self, wp=False, thema_map="/wp-content/themes/site2go"):
        self.wp = wp
        self.thema_map = thema_map

    def link(self, taal, sleutel, van_taal):
        bestand, pad, *_ = PAGINAS[taal][sleutel]
        if self.wp:
            return pad
        # statisch: relatief vanaf de map van de huidige pagina
        voor = "../" if van_taal == "fr" else ""
        return voor + bestand

    def assets(self, taal):
        if self.wp:
            return self.thema_map
        return ".." if taal == "fr" else "."


def vul_in(html, taal, sleutel, b: Bouw):
    t = T[taal]
    for k in PAGINAS[taal]:
        html = html.replace("{{L:%s}}" % k, b.link(taal, k, taal))
    html = html.replace("{{A}}", b.assets(taal))
    balk = f"""<div class="concept-balk" role="note">
  <strong>{t['concept_balk'][0]}</strong>
  {t['concept_balk'][1]}
</div>"""
    html = html.replace("{{CONCEPT_BALK}}", balk).replace("{{LEGAL_NAV}}", legal_nav(taal, sleutel, b))
    return html


def legal_nav(taal, actief, b: Bouw):
    t = T[taal]
    return '<nav class="legal-nav" aria-label="Legal hub">' + "".join(
        f'<a href="{b.link(taal, k, taal)}"{" aria-current=page" if k == actief else ""}>{t["legal_kort"][k]}</a>' for k in LEGAL) + "</nav>"


def kop(taal, sleutel, b: Bouw, head_extra=""):
    t = T[taal]
    ander = "fr" if taal == "nl" else "nl"
    home = b.link(taal, "home", taal)
    # op de homepage zelf: alleen het anker; elders: homepage + anker
    pre = "" if sleutel == "home" else home
    menu = "\n      ".join(f'<a href="{pre}{a}">{n}</a>' for a, n in t["menu"])
    andere_link = b.link(ander, sleutel, taal)
    titel, besch = PAGINAS[taal][sleutel][2], PAGINAS[taal][sleutel][3]
    alt = "".join(f'<link rel="alternate" hreflang="{T[x]["html_lang"]}" href="{b.link(x, sleutel, taal)}">\n' for x in ("nl", "fr"))
    if b.wp:
        head = "<?php wp_head(); ?>\n"
    else:
        head = (f'<title>{titel}</title>\n<meta name="description" content="{besch}">\n'
                '<meta name="robots" content="noindex,nofollow"><!-- CONCEPT: weghalen bij publicatie -->\n'
                f'<link rel="stylesheet" href="{b.assets(taal)}/style.css">\n'
                f'<link rel="icon" href="{b.assets(taal)}/img/site2go-icoon.svg" type="image/svg+xml">\n')
    body = "<body <?php body_class(); ?>>" if b.wp else "<body>"
    return f"""<!doctype html>
<html lang="{t['html_lang']}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
{head}{alt}{head_extra}</head>
{body}
<a class="skip" href="#inhoud">{t['skip']}</a>
<header class="kopbalk">
  <div class="wrap">
    <a class="logo" href="{home if sleutel != 'home' else '#top'}" aria-label="{t['home_aria']}">{LOGO_SVG}<span>Site<b>2</b>go</span></a>
    <a class="taal taal-gsm" href="{andere_link}" hreflang="{T[ander]['html_lang']}" lang="{T[ander]['html_lang']}" title="{t['andere'][2]}">{t['andere'][0]}</a>
    <input type="checkbox" id="menu-knop" aria-hidden="true">
    <label class="hamburger" for="menu-knop" aria-label="{t['menu_open']}"><span></span><span></span><span></span></label>
    <nav class="menu" aria-label="Menu">
      {menu}
      <a class="taal" href="{andere_link}" hreflang="{T[ander]['html_lang']}" lang="{T[ander]['html_lang']}" title="{t['andere'][2]}">{t['andere'][0]}</a>
      <a class="knop" href="{b.link(taal, 'start', taal)}">{t['cta']}</a>
    </nav>
  </div>
</header>
<main id="inhoud">
"""


def voet(taal, b: Bouw):
    t = T[taal]
    home = b.link(taal, "home", taal)
    links = "".join(f'<li><a href="{home}{a}">{n}</a></li>' for a, n in t["voet_links"])
    links += f'<li><a href="{b.link(taal, "start", taal)}">{t["cta"]}</a></li>'
    hulp = "".join(f'<li><a href="{home}{a}">{n}</a></li>' for a, n in t["voet_hulp"])
    legal = "".join(f'<li><a href="{b.link(taal, k, taal)}">{t["legal_namen"][k]}</a><span class="tag-concept">{t["concept"]}</span></li>' for k in LEGAL)
    ander = "fr" if taal == "nl" else "nl"
    hulp += f'<li><a href="{b.link(ander, "home", taal)}" lang="{T[ander]["html_lang"]}">{t["andere"][1]}</a></li>'
    script = "" if b.wp else """<script>document.querySelectorAll(".live").forEach(el=>{const w=+el.dataset.w;const f=()=>el.style.setProperty("--s",el.clientWidth/w);f();new ResizeObserver(f).observe(el)});
document.querySelectorAll(".menu a").forEach(a=>a.addEventListener("click",()=>{document.getElementById("menu-knop").checked=false}))</script>
"""
    wpvoet = "<?php wp_footer(); ?>\n" if b.wp else ""
    return f"""</main>
<footer class="voet">
  <div class="wrap">
    <div class="kolommen">
      <div>
        <a class="logo" href="{home}">{LOGO_SVG}<span>Site<b>2</b>go</span></a>
        <p>{t['voet_intro']}</p>
      </div>
      <div><h4>{t['voet_kol'][0]}</h4><ul>{links}</ul></div>
      <div><h4>{t['voet_kol'][1]}</h4><ul>{hulp}</ul></div>
      <div><h4>{t['voet_kol'][2]}</h4><ul>{legal}</ul></div>
    </div>
    <div class="onder">
      <span>© 2026 Site2go · <span class="ph-tekst donker">{t['bedrijf']}</span></span>
      <span>{t['geen_tracking']}</span>
    </div>
  </div>
</footer>
{script}{wpvoet}</body>
</html>
"""
