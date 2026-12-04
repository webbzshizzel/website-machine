"""Domeinnamen: voorstellen maken en nakijken of ze nog vrij zijn.

Hoe de controle werkt:
- .be  -> DNS Belgium "Domain Availability Service" (das.dns.be, poort 4343). Max. 50 vragen per minuut.
- rest -> RDAP, de opvolger van whois (adressen via de officiële IANA-lijst). 404 = vrij, 200 = bezet.
- lukt dat niet -> "onbekend". Dan kijk je het zelf na bij Vimexx voor je de klant iets belooft.

Een "vrij" resultaat is een momentopname: registreer zo snel mogelijk na de betaling.
"""
import re
import socket
import time

import requests

STANDAARD_EXTENSIES = ["be", "com", "eu", "nl"]

# Reserve als de IANA-lijst niet bereikbaar is.
RDAP_RESERVE = {
    "com": "https://rdap.verisign.com/com/v1/",
    "net": "https://rdap.verisign.com/net/v1/",
    "nl": "https://rdap.sidn.nl/",
    "org": "https://rdap.publicinterestregistry.org/rdap/",
}
_rdap_cache: dict = {"tijd": 0, "lijst": {}}

VERVANG = {"é": "e", "è": "e", "ë": "e", "ê": "e", "à": "a", "á": "a", "ä": "a", "â": "a", "ï": "i", "î": "i",
           "ö": "o", "ô": "o", "ü": "u", "û": "u", "ç": "c", "ñ": "n", "&": "en", "'": "", "’": ""}
LABEL = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")


def naar_label(tekst: str) -> str:
    """'Bakkerij De Zonnebloem' -> 'bakkerijdezonnebloem'."""
    s = tekst.lower().strip()
    for a, b in VERVANG.items():
        s = s.replace(a, b)
    s = re.sub(r"[^a-z0-9-]+", "", s.replace(" ", ""))
    return s.strip("-")[:63]


def normaliseer(invoer: str, standaard_extensie: str = "be") -> str | None:
    """Maakt van wat de klant typt een domeinnaam, of None als dat niet kan.
    'www.Bakkerij.be' -> 'bakkerij.be', 'bakkerij' -> 'bakkerij.be'."""
    s = (invoer or "").strip().lower()
    s = re.sub(r"^https?://", "", s).split("/")[0]
    s = s.removeprefix("www.")
    if not s:
        return None
    if "." not in s:
        s = f"{naar_label(s)}.{standaard_extensie}"
    delen = s.split(".")
    naam, ext = ".".join(delen[:-1]), delen[-1]
    naam = ".".join(naar_label(d) if not LABEL.match(d) else d for d in naam.split("."))
    if not ext.isalpha() or len(ext) < 2 or not all(LABEL.match(d) for d in naam.split(".")):
        return None
    if len(naam.split(".")[-1]) < 2 and ext == "be":   # .be vraagt min. 2 tekens
        return None
    return f"{naam}.{ext}"


def voorstellen(bedrijfsnaam: str, gewenst: str = "", regio: str = "") -> list[str]:
    """Een korte lijst kandidaten: eerst wat de klant zelf vroeg, dan varianten op de bedrijfsnaam."""
    uit: list[str] = []

    def voeg(d):
        if d and d not in uit:
            uit.append(d)

    for stuk in re.split(r"[,;\s]+(?:of\s+)?", gewenst or ""):
        voeg(normaliseer(stuk))
    basis = naar_label(bedrijfsnaam)
    kort = naar_label(re.sub(r"^(bakkerij|kapsalon|restaurant|garage|bvba|bv|nv)\s+", "", bedrijfsnaam.lower()))
    for label in filter(None, [basis, kort if kort != basis else None]):
        for ext in STANDAARD_EXTENSIES:
            voeg(normaliseer(f"{label}.{ext}"))
    if regio and basis:
        voeg(normaliseer(f"{basis}-{naar_label(regio)}.be"))
    return uit[:8]


def _das_be(domein: str, timeout: float = 5) -> str:
    with socket.create_connection(("das.dns.be", 4343), timeout=timeout) as s:
        s.sendall(f"{domein}\r\n".encode())
        antwoord = b""
        while blok := s.recv(4096):
            antwoord += blok
    tekst = antwoord.decode(errors="replace")
    m = re.search(r"^Status:\s*(.+)$", tekst, re.M)
    if not m:
        if "Excessive querying" in tekst:
            raise RuntimeError("te veel vragen aan DNS Belgium; probeer binnen een minuut opnieuw")
        raise RuntimeError("onverwacht antwoord van DNS Belgium")
    status = m.group(1).strip().upper()
    if status == "AVAILABLE":
        return "vrij"
    if status == "NOT ALLOWED":
        return "ongeldig"
    return "bezet"   # NOT AVAILABLE, REGISTERED, QUARANTINE, ...


def _rdap_basis(ext: str) -> str | None:
    if time.time() - _rdap_cache["tijd"] > 86400:
        try:
            d = requests.get("https://data.iana.org/rdap/dns.json", timeout=10).json()
            _rdap_cache["lijst"] = {t: urls[0] for tlds, urls in d["services"] for t in tlds}
            _rdap_cache["tijd"] = time.time()
        except (requests.RequestException, ValueError, KeyError):
            pass
    return _rdap_cache["lijst"].get(ext) or RDAP_RESERVE.get(ext)


def _rdap(domein: str) -> str:
    basis = _rdap_basis(domein.rsplit(".", 1)[-1])
    if not basis:
        raise RuntimeError("geen RDAP-dienst gekend voor deze extensie")
    r = requests.get(basis.rstrip("/") + "/domain/" + domein, timeout=10,
                     headers={"Accept": "application/rdap+json"})
    if r.status_code == 404:
        return "vrij"
    if r.status_code == 200:
        return "bezet"
    raise RuntimeError(f"RDAP gaf status {r.status_code}")


def controleer(domein: str) -> dict:
    """{'domein', 'status': vrij|bezet|ongeldig|onbekend, 'uitleg'}"""
    d = normaliseer(domein)
    if not d:
        return {"domein": domein, "status": "ongeldig", "uitleg": "Geen geldige domeinnaam."}
    try:
        status = _das_be(d) if d.endswith(".be") else _rdap(d)
        uitleg = {"vrij": "Nog vrij.", "bezet": "Al geregistreerd door iemand anders.",
                  "ongeldig": "Deze naam is niet toegelaten."}[status]
        return {"domein": d, "status": status, "uitleg": uitleg}
    except (OSError, RuntimeError, requests.RequestException) as e:
        return {"domein": d, "status": "onbekend", "uitleg": f"Kon het niet nakijken ({e}). Kijk het na bij Vimexx."}
