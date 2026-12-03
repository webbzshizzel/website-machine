"""Praat met het WordPress Multisite-netwerk (via de Website Machine Connector-plugin).

Stroom per klant:
1. maak_proefsite()      -> klantnaam.<basisdomein> (niet geïndexeerd, balk 'voorbeeldsite')
2. publiceer(...)        -> pagina's en legal hub komen op die proefsite
3. klant betaalt
4. verhuis_naar_domein() -> de site draait voortaan op het eigen domein van de klant

Instellingen in .env: WP_URL (hoofdsite van het netwerk), WP_USER, WP_APP_PASSWORD (van een netwerkbeheerder).
"""
import os
import re

import requests


def _auth():
    return (os.environ["WP_USER"], os.environ["WP_APP_PASSWORD"])


def _api() -> str:
    return os.environ["WP_URL"].rstrip("/") + "/wp-json/wm/v1"


def _fout(r: requests.Response) -> RuntimeError:
    try:
        bericht = r.json().get("message", r.text)
    except ValueError:
        bericht = r.text[:300]
    return RuntimeError(f"WordPress gaf een fout ({r.status_code}): {bericht}")


def subdomein_voor(naam: str) -> str:
    s = naam.lower()
    for a, b in {"é": "e", "è": "e", "ë": "e", "ê": "e", "à": "a", "ä": "a", "ï": "i", "ö": "o", "ü": "u", "ç": "c", "&": "en"}.items():
        s = s.replace(a, b)
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s[:50] or "klant"


def maak_proefsite(titel: str, subdomein: str, klant_id: str = "") -> dict:
    r = requests.post(f"{_api()}/sites", auth=_auth(), timeout=60,
                      json={"subdomein": subdomein, "titel": titel, "klant_id": klant_id})
    if r.status_code not in (200, 201):
        raise _fout(r)
    return r.json()


def verhuis_naar_domein(site_id: int, domein: str) -> dict:
    r = requests.post(f"{_api()}/sites/{site_id}/domein", auth=_auth(), timeout=60, json={"domein": domein})
    if r.status_code not in (200, 201):
        raise _fout(r)
    return r.json()


def lijst_sites() -> list[dict]:
    r = requests.get(f"{_api()}/sites", auth=_auth(), timeout=30)
    if r.status_code != 200:
        raise _fout(r)
    return r.json()
