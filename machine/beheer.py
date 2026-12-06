"""Inlog voor de beheerpagina's.

Klanten mogen enkel de intake invullen. Al de rest (klantenlijst, proefsites, betalingen, export)
vraagt een inlog met BEHEER_GEBRUIKER en BEHEER_WACHTWOORD uit .env.
Staat er geen BEHEER_WACHTWOORD in .env, dan kan je enkel beheren vanaf de eigen computer (localhost).
"""
import hmac
import os
import time
from collections import defaultdict, deque

# Pagina's die iedereen mag openen.
PUBLIEK = {"intake", "verwerk", "api_domein", "betaling_webhook", "login", "logout", "static"}

MAX_POGINGEN = 5          # foute inlogpogingen per IP ...
BLOKKEER_SEC = 15 * 60    # ... daarna 15 minuten geblokkeerd
MAX_INTAKES_PER_UUR = 5   # per IP, zodat niemand de AI-kosten kan opdrijven

_fout = defaultdict(deque)
_intakes = defaultdict(deque)


def wachtwoord_ingesteld() -> bool:
    return bool(os.environ.get("BEHEER_WACHTWOORD"))


def lokaal(ip: str | None) -> bool:
    return ip in ("127.0.0.1", "::1")


def _schoon(rij: deque, venster: int):
    grens = time.time() - venster
    while rij and rij[0] < grens:
        rij.popleft()


def geblokkeerd(ip: str) -> bool:
    _schoon(_fout[ip], BLOKKEER_SEC)
    return len(_fout[ip]) >= MAX_POGINGEN


def controleer(ip: str, gebruiker: str, wachtwoord: str) -> bool:
    if not wachtwoord_ingesteld() or geblokkeerd(ip):
        return False
    goed_g = os.environ.get("BEHEER_GEBRUIKER", "beheer")
    goed_w = os.environ.get("BEHEER_WACHTWOORD", "")
    ok = hmac.compare_digest(gebruiker.encode(), goed_g.encode()) & hmac.compare_digest(wachtwoord.encode(), goed_w.encode())
    if not ok:
        _fout[ip].append(time.time())
    return ok


def intake_toegestaan(ip: str) -> bool:
    _schoon(_intakes[ip], 3600)
    if len(_intakes[ip]) >= MAX_INTAKES_PER_UUR:
        return False
    _intakes[ip].append(time.time())
    return True
