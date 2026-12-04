# Site2go hoofdsite (site2go.be)

De publieke website van Site2go: homepage, startpagina (plaatshouder tot de vragenlijst gekoppeld is),
Legal hub (privacy, algemene voorwaarden, cookies; nog CONCEPT, juridisch te controleren) en een
voorbeeldsite van een fictieve bakkerij.

- Teksten aanpassen: `bouw/paginas/*.html` (en kop/voet in `bouw/onderdelen.py`).
- Statische versie maken: `python3 bouw/bouw.py` (maakt de .html-bestanden in deze map).
- WordPress-thema maken: `python3 bouw/bouw_wp.py` (maakt `wp-thema/site2go/` en `site2go.zip`).

Live sinds 4 december 2026 als thema **Site2go**, alleen ingeschakeld voor de hoofdsite van het netwerk
(niet netwerkbreed). Bij activeren maakt het thema de pagina's Home, Start je site, Privacyverklaring,
Algemene voorwaarden en Cookiebeleid aan (bestaande pagina's worden niet overschreven) en zet Home als
voorpagina. Daarna pas je de teksten aan in WordPress zelf (Pagina's).

Terugdraaien: activeer op de hoofdsite weer Twenty Twenty-Five en zet Instellingen > Lezen terug op
"Je laatste berichten".

Alle beelden zijn zelfgemaakte SVG-illustraties. Lettertypes: Figtree en Fraunces (SIL Open Font License).
