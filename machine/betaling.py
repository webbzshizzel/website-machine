"""Betaling: PLAATSHOUDER voor Mollie.

Zolang MOLLIE_API_KEY leeg is, draait dit in TESTMODUS: er wordt geen echt geld gevraagd. De "betaallink"
leidt naar een testpagina in Site2go zelf, waar je op "Betaling geslaagd" of "Mislukt" klikt.
Zo kan je de hele stroom (betalen -> site online -> domein registreren -> exporteren) al uitproberen.

Mollie later inpluggen = enkel de twee functies met TODO(mollie) invullen:
  maak_betaling()   -> bij Mollie: POST https://api.mollie.com/v2/payments
                       met amount, description, redirectUrl, webhookUrl en metadata {"klant": kid}
  haal_status()     -> bij Mollie: GET https://api.mollie.com/v2/payments/<id>, veld "status" ("paid" = betaald)
De webhook (/betaling/webhook in app.py) en wat er na betaling gebeurt (bij_betaald) blijven hetzelfde.
Let op: Mollie stuurt in de webhook enkel het id; vraag de status dus altijd zelf op (haal_status).
"""
import json
import os
import secrets
from datetime import datetime
from pathlib import Path

BETALINGEN = (Path(os.environ["SITE2GO_DATA"]) if os.environ.get("SITE2GO_DATA")
              else Path(__file__).parent.parent / "data") / "betalingen"


def testmodus() -> bool:
    return not os.environ.get("MOLLIE_API_KEY")


def prijs(webshop: bool) -> str:
    """Bedrag in euro als tekst, zoals Mollie het wil ('299.00'). Pas aan in .env."""
    return os.environ.get("PRIJS_WEBSHOP" if webshop else "PRIJS_WEBSITE", "499.00" if webshop else "299.00")


def _pad(betaling_id: str) -> Path:
    if not betaling_id.replace("_", "").isalnum():
        raise ValueError("ongeldig betaling-id")
    return BETALINGEN / f"{betaling_id}.json"


def _bewaar(b: dict):
    BETALINGEN.mkdir(parents=True, exist_ok=True)
    _pad(b["id"]).write_text(json.dumps(b, indent=2), encoding="utf-8")


def laad(betaling_id: str) -> dict | None:
    p = _pad(betaling_id)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def maak_betaling(kid: str, bedrag: str, omschrijving: str, terug_url: str, webhook_url: str) -> dict:
    """Maakt een betaling aan. Geeft {'id', 'checkout_url', 'status', ...} terug."""
    if not testmodus():
        # TODO(mollie): echte betaling aanmaken met de Mollie-API (pip install mollie-api-python), bv.
        #   client = Client(); client.set_api_key(os.environ["MOLLIE_API_KEY"])
        #   p = client.payments.create({"amount": {"currency": "EUR", "value": bedrag}, "description": omschrijving,
        #        "redirectUrl": terug_url, "webhookUrl": webhook_url, "metadata": {"klant": kid}})
        #   return {"id": p.id, "checkout_url": p.checkout_url, "status": p.status, ...}
        raise NotImplementedError("Mollie is nog niet gekoppeld. Maak MOLLIE_API_KEY leeg om in testmodus te werken.")
    b = {"id": "tst_" + secrets.token_hex(6), "klant": kid, "bedrag": bedrag, "omschrijving": omschrijving,
         "status": "open", "test": True, "gemaakt": datetime.now().isoformat(timespec="seconds"),
         "terug_url": terug_url}
    b["checkout_url"] = f"/betaling/test/{b['id']}"
    _bewaar(b)
    return b


def haal_status(betaling_id: str) -> dict:
    """Vraagt de actuele status op. 'paid' = betaald; ook: open, failed, canceled, expired."""
    if not testmodus() and not betaling_id.startswith("tst_"):
        # TODO(mollie): p = client.payments.get(betaling_id); return {"id": p.id, "status": p.status,
        #               "klant": p.metadata["klant"], "bedrag": p.amount["value"]}
        raise NotImplementedError("Mollie is nog niet gekoppeld.")
    b = laad(betaling_id)
    if not b:
        raise KeyError(betaling_id)
    return b


def simuleer(betaling_id: str, status: str) -> dict:
    """Enkel testmodus: doet alsof de klant betaald heeft (of niet)."""
    b = haal_status(betaling_id)
    if not b.get("test"):
        raise PermissionError("enkel voor testbetalingen")
    b["status"] = status
    _bewaar(b)
    return b
