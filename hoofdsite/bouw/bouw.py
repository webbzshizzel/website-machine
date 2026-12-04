"""Maakt de statische HTML-pagina's van de Site2go-hoofdsite (NL in deze map, FR in fr/)
uit de bestanden in bouw/paginas/nl/ en bouw/paginas/fr/. Draai: python3 bouw/bouw.py"""
import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from onderdelen import kop, voet, vul_in, PAGINAS, BRON, Bouw

HIER = pathlib.Path(__file__).parent
UIT = HIER.parent


b = Bouw(wp=False)
for taal in ("nl", "fr"):
    for sleutel, bron in BRON.items():
        inhoud = vul_in((HIER / "paginas" / taal / bron).read_text(encoding="utf-8"), taal, sleutel, b)
        doel = UIT / PAGINAS[taal][sleutel][0]
        doel.parent.mkdir(exist_ok=True)
        doel.write_text(kop(taal, sleutel, b) + inhoud + voet(taal, b), encoding="utf-8")
        print("gemaakt:", doel.relative_to(UIT))
