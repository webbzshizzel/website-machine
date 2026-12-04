"""Gedeelde kop- en voettekst voor de Site2go-hoofdsite (concept). Draai: python3 bouw/bouw.py"""

LOGO_SVG = """<svg viewBox="0 0 40 40" aria-hidden="true"><rect width="40" height="40" rx="11" fill="#2450ff"/><path d="M24 11H12.5A3.5 3.5 0 0 0 9 14.5v13a3.5 3.5 0 0 0 3.5 3.5h15a3.5 3.5 0 0 0 3.5-3.5V20" fill="none" stroke="#fff" stroke-width="2.8" stroke-linecap="round"/><path d="M9.5 17.5H20" stroke="#fff" stroke-width="2.8" stroke-linecap="round"/><path d="M19 21l12-12M23.5 8.5H31.5V16.5" fill="none" stroke="#ffb020" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/></svg>"""


def kop(titel, beschrijving, thuis=""):
    """thuis = '' op de homepage, 'index.html' op andere pagina's (voor ankerlinks)."""
    t = thuis
    return f"""<!doctype html>
<html lang="nl-BE">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{titel}</title>
<meta name="description" content="{beschrijving}">
<meta name="robots" content="noindex,nofollow"><!-- CONCEPT: weghalen bij publicatie -->
<link rel="stylesheet" href="style.css">
<link rel="icon" href="data:image/svg+xml,{LOGO_SVG.replace('#', '%23').replace('"', "'")}">
</head>
<body>
<a href="#inhoud" style="position:absolute;left:-999px" onfocus="this.style.left='10px'">Ga naar inhoud</a>
<header class="kopbalk">
  <div class="wrap">
    <a class="logo" href="{t or '#top'}" aria-label="Site2go, naar de homepage">{LOGO_SVG}<span>Site<b>2</b>go</span></a>
    <input type="checkbox" id="menu-knop" aria-hidden="true">
    <label class="hamburger" for="menu-knop" aria-label="Menu openen"><span></span><span></span><span></span></label>
    <nav class="menu" aria-label="Hoofdmenu">
      <a href="{t}#hoe">Hoe het werkt</a>
      <a href="{t}#voorbeelden">Voorbeelden</a>
      <a href="{t}#prijzen">Prijzen</a>
      <a href="{t}#faq">Vragen</a>
      <a href="{t}#contact">Contact</a>
      <a class="knop" href="start.html">Start je site</a>
    </nav>
  </div>
</header>
<main id="inhoud">
"""


def voet():
    return f"""</main>
<footer class="voet">
  <div class="wrap">
    <div class="kolommen">
      <div>
        <a class="logo" href="index.html">{LOGO_SVG}<span>Site<b>2</b>go</span></a>
        <p>Je eigen website, gebouwd op basis van een paar vragen. Eerst 7 dagen gratis bekijken, dan pas beslissen.</p>
      </div>
      <div>
        <h4>Site2go</h4>
        <ul>
          <li><a href="index.html#hoe">Hoe het werkt</a></li>
          <li><a href="index.html#voorbeelden">Voorbeelden</a></li>
          <li><a href="index.html#prijzen">Prijzen</a></li>
          <li><a href="start.html">Start je site</a></li>
        </ul>
      </div>
      <div>
        <h4>Hulp</h4>
        <ul>
          <li><a href="index.html#faq">Veelgestelde vragen</a></li>
          <li><a href="index.html#contact">Contact</a></li>
        </ul>
      </div>
      <div>
        <h4>Legal hub</h4>
        <ul>
          <li><a href="privacy.html">Privacyverklaring</a><span class="tag-concept">concept</span></li>
          <li><a href="voorwaarden.html">Algemene voorwaarden</a><span class="tag-concept">concept</span></li>
          <li><a href="cookies.html">Cookiebeleid</a><span class="tag-concept">concept</span></li>
        </ul>
      </div>
    </div>
    <div class="onder">
      <span>© 2026 Site2go · <span class="ph-tekst" style="background:none;border-color:#5a4a1a;color:#ffd36b">[bedrijfsnaam] · [ondernemingsnummer]</span></span>
      <span>Deze site gebruikt geen tracking-cookies.</span>
    </div>
  </div>
</footer>
<script>document.querySelectorAll(".live").forEach(el=>{{const w=+el.dataset.w;const f=()=>el.style.setProperty("--s",el.clientWidth/w);f();new ResizeObserver(f).observe(el)}});
document.querySelectorAll(".menu a").forEach(a=>a.addEventListener("click",()=>{{document.getElementById("menu-knop").checked=false}}))</script>
</body>
</html>
"""


CONCEPT_BALK = """<div class="concept-balk" role="note">
  <strong>Concepttekst, nog niet juridisch gecontroleerd</strong>
  Deze pagina is een eerste ontwerp. Laat ze nakijken door een jurist voor je ze publiek maakt.
  Alles tussen [vierkante haken] moet nog ingevuld worden.
</div>"""


def legal_nav(actief):
    items = [("privacy.html", "Privacy"), ("voorwaarden.html", "Algemene voorwaarden"), ("cookies.html", "Cookies")]
    return '<nav class="legal-nav" aria-label="Legal hub">' + "".join(
        f'<a href="{h}"{" aria-current=page" if h == actief else ""}>{n}</a>' for h, n in items) + "</nav>"
