"""Praat met het WordPress Multisite-netwerk (via de Site2go Connector-plugin).

Stroom per klant:
1. maak_proefsite()      -> klantnaam.<basisdomein> (niet geïndexeerd, balk 'voorbeeldsite'), 7 dagen geldig
2. publiceer(...)        -> pagina's en legal hub komen op die proefsite
3. niet betaald na 7 dagen -> WordPress haalt de site zelf offline (niet verwijderd); zie onderhoud()
4. klant betaalt         -> zet_status(id, "betaald"): weer online, geen vervaldatum meer
5. maak_export() + download_export() -> pakket om de site als losse WordPress op het eigen domein te zetten
   (alternatief: verhuis_naar_domein() laat de site op het netwerk draaien onder het eigen domein)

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


PROEF_DAGEN = int(os.environ.get("PROEF_DAGEN", "7"))


def maak_proefsite(titel: str, subdomein: str, klant_id: str = "", dagen: int | None = None) -> dict:
    r = requests.post(f"{_api()}/sites", auth=_auth(), timeout=60,
                      json={"subdomein": subdomein, "titel": titel, "klant_id": klant_id,
                            "dagen": dagen or PROEF_DAGEN})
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


def site_info(site_id: int) -> dict:
    r = requests.get(f"{_api()}/sites/{site_id}", auth=_auth(), timeout=30)
    if r.status_code != 200:
        raise _fout(r)
    return r.json()


def zet_status(site_id: int, actie: str, dagen: int | None = None) -> dict:
    """actie: offline | online | verleng | betaald | geexporteerd. Er wordt nooit iets verwijderd."""
    r = requests.post(f"{_api()}/sites/{site_id}/status", auth=_auth(), timeout=60,
                      json={"actie": actie, "dagen": dagen or PROEF_DAGEN})
    if r.status_code != 200:
        raise _fout(r)
    return r.json()


def onderhoud() -> list[int]:
    """Laat WordPress meteen alle verlopen proefsites offline halen (gebeurt anders elk uur vanzelf)."""
    r = requests.post(f"{_api()}/onderhoud", auth=_auth(), timeout=120)
    if r.status_code != 200:
        raise _fout(r)
    return r.json().get("offline_gehaald", [])


def maak_export(site_id: int, domein: str) -> dict:
    """Laat WordPress een exportpakket maken (WordPress + thema + plugins + media + database + installer)."""
    r = requests.post(f"{_api()}/sites/{site_id}/export", auth=_auth(), timeout=900, json={"domein": domein})
    if r.status_code != 200:
        raise _fout(r)
    return r.json()


def download_export(site_id: int, doel) -> int:
    """Haalt het exportpakket op en bewaart het in `doel`. Geeft de grootte in bytes terug."""
    with requests.get(f"{_api()}/sites/{site_id}/export", auth=_auth(), timeout=900, stream=True) as r:
        if r.status_code != 200:
            raise _fout(r)
        grootte = 0
        with open(doel, "wb") as f:
            for blok in r.iter_content(1024 * 1024):
                f.write(blok)
                grootte += len(blok)
    return grootte
