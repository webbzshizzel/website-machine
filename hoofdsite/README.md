# Site2go hoofdsite (site2go.be)

De publieke website van Site2go, het webbureau: homepage, startpagina voor de briefing (plaatshouder tot de
briefing-app draait), Legal hub (privacy, algemene voorwaarden, verwerkersovereenkomst, cookies; nog CONCEPT,
juridisch te controleren) en een voorbeeldsite van een fictieve bakkerij.

**Tweetalig:** Nederlands op `/`, Frans onder `/fr/`. Geen extra plugin (zoals Polylang) nodig: elke pagina
bestaat in beide talen en de taalknop in de kopbalk springt naar dezelfde pagina in de andere taal.

| Pagina | NL | FR |
|---|---|---|
| Homepage | `/` | `/fr/` |
| Briefing | `/start/` | `/fr/demarrer/` |
| Privacy | `/privacy/` | `/fr/confidentialite/` |
| Voorwaarden | `/algemene-voorwaarden/` | `/fr/conditions-generales/` |
| Verwerkersovereenkomst | `/verwerkersovereenkomst/` | `/fr/sous-traitance/` |
| Cookies | `/cookies/` | `/fr/cookies/` |

## Teksten aanpassen

- Paginateksten: `bouw/paginas/nl/*.html` en `bouw/paginas/fr/*.html`.
- Kop, voet, menu, paginatitels en adressen: `bouw/onderdelen.py`.
- Links schrijf je als `{{L:start}}`, `{{L:privacy}}` enz.; beelden en voorbeelden als `{{A}}/...`.
- Statische versie maken (om te bekijken): `python3 bouw/bouw.py` (NL in deze map, FR in `fr/`).
- WordPress-thema maken: `python3 bouw/bouw_wp.py` (maakt `wp-thema/site2go/` en `site2go.zip`).

## Prijzen

De prijzen op de site zijn een **voorstel** (hybride model: opstartkost + maandprijs, minimaal 12 maanden) en staan
duidelijk als "voorlopig" gemarkeerd. Pas ze aan in `bouw/paginas/*/index.html` (sectie `#formules`) zodra ze
beslist zijn, en haal dan de melding "Voorlopig" weg.

## WordPress

Het thema **Site2go** is alleen ingeschakeld voor de hoofdsite van het netwerk (niet netwerkbreed).
Bij activeren, en telkens als je een nieuwe themaversie uploadt (het versienummer in `bouw/bouw_wp.py`),
maakt het thema de pagina's aan en zet het de teksten uit de themabestanden erin. De Franse pagina's zijn
kindpagina's van de pagina `fr`. WordPress bewaart de vorige tekst als revisie (Pagina bewerken > Revisies).

Let op: pas je teksten aan in WordPress zelf, dan overschrijft de volgende themaversie ze. Pas ze daarom bij
voorkeur aan in `bouw/paginas/` en upload een nieuwe versie.

Terugdraaien: activeer op de hoofdsite weer Twenty Twenty-Five en zet Instellingen > Lezen terug op
"Je laatste berichten", of zet via Revisies een vorige tekst terug.

Alle beelden zijn zelfgemaakte SVG-illustraties. Lettertypes: Figtree en Fraunces (SIL Open Font License).
