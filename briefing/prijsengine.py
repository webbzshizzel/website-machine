"""Deterministische prijsberekening: kenmerken + prijslijst (prijzen.yaml) -> offerte.

Geen AI in dit bestand. Dezelfde kenmerken en dezelfde prijslijst geven altijd dezelfde offerte.
Bedragen zijn Decimal en worden als tekst met 2 decimalen bewaard (bv. "390.00"), excl. btw.
"""
import math
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import yaml

from .kenmerken import Kenmerken

PRIJSLIJST = Path(__file__).parent / "prijzen.yaml"
FUNCTIES = ["bestelformulier", "afspraken_boeken", "online_betalen", "blog"]
VOLGORDE = ["start", "website", "website_plus", "webshop"]
STANDAARD_PAGINAS = 5


def laad_prijzen(pad: Path | None = None) -> dict:
    return yaml.safe_load(Path(pad or PRIJSLIJST).read_text(encoding="utf-8"))


def _d(x) -> Decimal:
    return Decimal(str(x))


def _r(x: Decimal) -> Decimal:
    return x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _s(x: Decimal) -> str:
    return str(_r(x))


class NietMogelijk(Exception):
    pass


def _regels_voor(formule_id: str, k: Kenmerken, p: dict, taal: str) -> tuple[list[dict], list[str]]:
    """Regels (formule + opties) voor één formule. NietMogelijk als de formule niet past."""
    f = p["formules"][formule_id]
    o = p["opties"]
    if bool(k.webshop) != bool(f.get("webshop")):
        raise NietMogelijk("webshop" if k.webshop else "geen webshop")

    def optie(sleutel, aantal=1, detail=""):
        x = o[sleutel]
        return {"soort": "optie", "sleutel": sleutel, "naam": x["naam"][taal], "detail": detail, "aantal": aantal,
                "opstart": _s(_d(x.get("opstart", 0)) * aantal), "maand": _s(_d(x.get("maand", 0)) * aantal)}

    regels = [{"soort": "formule", "sleutel": formule_id, "naam": f["naam"][taal], "detail": f["inbegrepen"][taal],
               "aantal": 1, "opstart": _s(_d(f["opstart"])), "maand": _s(_d(f["maand"]))}]
    open_punten = []

    for functie in FUNCTIES:
        if not getattr(k, functie):
            continue
        if functie in f.get("inclusief", []):
            continue
        if functie in f.get("kan_niet", []):
            raise NietMogelijk(functie)
        regels.append(optie(functie))

    paginas = k.aantal_paginas or STANDAARD_PAGINAS
    extra = max(0, paginas - f["max_paginas"])
    if extra:
        if "extra_paginas" in f.get("kan_niet", []):
            raise NietMogelijk("extra_paginas")
        blokken = math.ceil(extra / 5)
        regels.append(optie("extra_paginas", blokken, f"{paginas} / {f['max_paginas']}"))

    talen = max(1, len(k.talen))
    if talen > f["max_talen"]:
        regels.append(optie("extra_taal", talen - f["max_talen"], ", ".join(t.upper() for t in k.talen)))

    if k.webshop:
        producten = k.aantal_producten or 0
        extra = max(0, producten - f.get("max_producten", 0))
        if extra:
            regels.append(optie("extra_producten", math.ceil(extra / 100), f"{producten} / {f['max_producten']}"))

    if k.teksten == "site2go":
        regels.append(optie("teksten_schrijven", paginas))
    elif k.teksten == "samen":
        regels.append(optie("teksten_samen", paginas))

    if k.beelden in ("stock", "samen"):
        regels.append(optie("stockfotos"))
    elif k.beelden == "fotograaf":
        open_punten.append({"nl": "Fotograaf: prijs op aanvraag, niet in deze offerte.",
                            "fr": "Photographe : prix sur demande, non compris dans cette offre."}[taal])

    if k.logo_nodig:
        regels.append(optie("logo"))
    if k.bestaande_site_overzetten:
        regels.append(optie("overzetten"))
    if k.heeft_domein:
        regels.append(optie("domein_verhuizen", 1, k.domeinnaam or ""))

    if k.deadline == "binnen_2_weken":
        basis = sum(_d(r["opstart"]) for r in regels)
        pct = _d(o["spoed"]["opstart_pct"])
        regels.append({"soort": "optie", "sleutel": "spoed", "naam": o["spoed"]["naam"][taal], "detail": f"+{pct}%",
                       "aantal": 1, "opstart": _s(basis * pct / 100), "maand": "0.00"})

    if k.maatwerk:
        open_punten.append({"nl": f"Maatwerk: {k.maatwerk}", "fr": f"Sur mesure : {k.maatwerk}"}[taal])
    return regels, open_punten


def _totalen(regels: list[dict], p: dict, taal: str) -> dict:
    opstart = sum((_d(r["opstart"]) for r in regels), Decimal(0))
    maand = sum((_d(r["maand"]) for r in regels), Decimal(0))
    btw = _d(p["btw_pct"]) / 100
    wijzen = {}
    for sleutel, w in p["betaalwijzen"].items():
        n = int(w["maanden"])
        if w.get("vooruit"):
            jaarbedrag = maand * (12 - int(w.get("gratis_maanden", 0)))
            maand_eff = jaarbedrag / 12
            korting_maand = maand - maand_eff
        else:
            maand_eff = maand * (1 - _d(w.get("korting_pct", 0)) / 100)
            korting_maand = maand - maand_eff
            jaarbedrag = None
        totaal = opstart + maand_eff * n
        wijzen[sleutel] = {
            "naam": w["naam"][taal], "maanden": n, "vooruit": bool(w.get("vooruit")),
            "maand": _s(maand_eff), "maand_incl": _s(maand_eff * (1 + btw)),
            "korting_per_maand": _s(korting_maand),
            "jaarbedrag": _s(jaarbedrag) if jaarbedrag is not None else None,
            "eerste_betaling": _s(opstart + (jaarbedrag if jaarbedrag is not None else maand_eff)),
            "totaal": _s(totaal), "totaal_incl": _s(totaal * (1 + btw)),
        }
    return {"opstart": _s(opstart), "opstart_incl": _s(opstart * (1 + btw)),
            "maand": _s(maand), "maand_incl": _s(maand * (1 + btw)),
            "jaar1": _s(opstart + maand * 12), "betaalwijzen": wijzen}


def bereken(k: Kenmerken, p: dict | None = None, taal: str = "nl", aanpassingen: dict | None = None) -> dict:
    """Maak de offerte.

    aanpassingen (uit het beheerscherm, door David):
      formule: andere formule dan de automatische keuze
      weglaten: lijst opties (sleutels) om te schrappen
      maatwerk_uren: uren maatwerk x uurtarief uit de prijslijst
      extra_regels: [{naam, opstart, maand}] met bedragen die David zelf invult
    """
    p = p or laad_prijzen()
    a = aanpassingen or {}
    taal = taal if taal in ("nl", "fr") else "nl"

    mogelijk, redenen = {}, {}
    for fid in VOLGORDE:
        if fid not in p["formules"]:
            continue
        try:
            regels, open_punten = _regels_voor(fid, k, p, taal)
            mogelijk[fid] = (regels, open_punten, _totalen(regels, p, taal))
        except NietMogelijk as e:
            redenen[fid] = str(e)
    if not mogelijk:
        raise ValueError("Geen enkele formule past bij deze kenmerken.")

    automatisch = min(mogelijk, key=lambda f: (_d(mogelijk[f][2]["jaar1"]), VOLGORDE.index(f)))
    gekozen = a.get("formule") if a.get("formule") in mogelijk else automatisch
    regels, open_punten, _ = mogelijk[gekozen]

    weg = set(a.get("weglaten") or [])
    regels = [r for r in regels if r["soort"] == "formule" or r["sleutel"] not in weg]
    uren = _d(a.get("maatwerk_uren") or 0)
    if uren > 0:
        regels.append({"soort": "maatwerk", "sleutel": "maatwerk", "aantal": float(uren),
                       "naam": {"nl": "Maatwerk", "fr": "Sur mesure"}[taal],
                       "detail": f"{uren} u x € {p['uurtarief']}",
                       "opstart": _s(uren * _d(p["uurtarief"])), "maand": "0.00"})
    for x in a.get("extra_regels") or []:
        regels.append({"soort": "manueel", "sleutel": "manueel", "aantal": 1, "naam": str(x["naam"])[:120], "detail": "",
                       "opstart": _s(_d(x.get("opstart") or 0)), "maand": _s(_d(x.get("maand") or 0))})

    return {
        "formule": gekozen, "automatische_formule": automatisch,
        "andere_formules": {f: mogelijk[f][2]["jaar1"] for f in mogelijk if f != gekozen},
        "niet_mogelijk": redenen,
        "regels": regels, "open_punten": open_punten,
        "totalen": _totalen(regels, p, taal),
        "btw_pct": p["btw_pct"], "minimum_maanden": p["minimum_maanden"], "geldig_dagen": p["geldig_dagen"],
        "voorlopig": bool(p.get("voorlopig", True)), "taal": taal,
    }
