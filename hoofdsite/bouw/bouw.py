"""Maakt de HTML-pagina's van de Site2go-hoofdsite (concept) uit de bestanden in bouw/paginas/."""
import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from onderdelen import kop, voet, CONCEPT_BALK, legal_nav

HIER = pathlib.Path(__file__).parent
UIT = HIER.parent

PAGINAS = {
    "index.html": ("Site2go · Je website, gebouwd op basis van een paar vragen",
                   "Beantwoord een paar vragen en krijg je eigen website. Bekijk hem 7 dagen gratis als proefsite en hou hem met je eigen domeinnaam.", ""),
    "start.html": ("Start je site · Site2go", "Start je eigen website met Site2go.", "index.html"),
    "privacy.html": ("Privacyverklaring (concept) · Site2go", "Privacyverklaring van Site2go.", "index.html"),
    "voorwaarden.html": ("Algemene voorwaarden (concept) · Site2go", "Algemene voorwaarden van Site2go.", "index.html"),
    "cookies.html": ("Cookiebeleid (concept) · Site2go", "Cookiebeleid van Site2go.", "index.html"),
}

for naam, (titel, besch, thuis) in PAGINAS.items():
    inhoud = (HIER / "paginas" / naam).read_text(encoding="utf-8")
    inhoud = inhoud.replace("{{CONCEPT_BALK}}", CONCEPT_BALK).replace("{{LEGAL_NAV}}", legal_nav(naam))
    (UIT / naam).write_text(kop(titel, besch, thuis) + inhoud + voet(), encoding="utf-8")
    print("gemaakt:", naam)
