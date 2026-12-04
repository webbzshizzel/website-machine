"""Beveiliging: rate limiting, kostenlimiet, inlog voor het beheer, CSRF en headers."""
import hmac
import os
import secrets
import time
from collections import defaultdict, deque
from functools import wraps

from flask import abort, redirect, request, session, url_for


class Teller:
    """Hoeveel keer iets mocht gebeuren in een tijdvenster (per sleutel, bv. per IP)."""

    def __init__(self, maximum: int, venster_sec: int):
        self.maximum, self.venster = maximum, venster_sec
        self.rijen = defaultdict(deque)

    def mag(self, sleutel: str, tel: bool = True) -> bool:
        rij = self.rijen[sleutel]
        grens = time.time() - self.venster
        while rij and rij[0] < grens:
            rij.popleft()
        if len(rij) >= self.maximum:
            return False
        if tel:
            rij.append(time.time())
        return True

    def tel(self, sleutel: str):
        self.rijen[sleutel].append(time.time())


# Grenzen (per app-proces). Aan te passen in .env.
NIEUWE_BRIEFINGS = Teller(int(os.environ.get("BRIEFING_PER_IP_PER_UUR", 5)), 3600)
ANTWOORDEN = Teller(int(os.environ.get("BRIEFING_ANTWOORDEN_PER_MINUUT", 15)), 60)          # per briefing
ANTWOORDEN_IP = Teller(int(os.environ.get("BRIEFING_ANTWOORDEN_PER_IP_PER_MINUUT", 40)), 60)  # per IP (kantoren delen soms één IP)
AI_PER_DAG = Teller(int(os.environ.get("BRIEFING_MAX_AI_PER_DAG", 600)), 86400)   # kostenrem voor de hele app
FOUTE_LOGINS = Teller(5, 15 * 60)


def client_ip() -> str:
    # Achter een proxy (Render, Cloudflare) zet ProxyFix in de app request.remote_addr juist.
    return request.remote_addr or "?"


# ----------------------------------------------------------------------------- beheer-inlog

def wachtwoord_ingesteld() -> bool:
    return bool(os.environ.get("BEHEER_WACHTWOORD"))


def controleer_login(gebruiker: str, wachtwoord: str) -> bool:
    ip = client_ip()
    if not wachtwoord_ingesteld() or not FOUTE_LOGINS.mag(ip, tel=False):
        return False
    goed_g = os.environ.get("BEHEER_GEBRUIKER", "beheer").encode()
    goed_w = os.environ.get("BEHEER_WACHTWOORD", "").encode()
    ok = hmac.compare_digest(gebruiker.encode(), goed_g) & hmac.compare_digest(wachtwoord.encode(), goed_w)
    if not ok:
        FOUTE_LOGINS.tel(ip)
    return ok


def login_geblokkeerd() -> bool:
    return not FOUTE_LOGINS.mag(client_ip(), tel=False)


def beheer_nodig(f):
    @wraps(f)
    def binnen(*a, **kw):
        if not session.get("briefing_beheer"):
            return redirect(url_for("briefing.beheer_login", verder=request.path))
        return f(*a, **kw)
    return binnen


# ----------------------------------------------------------------------------- CSRF (enkel beheer)

def csrf_token() -> str:
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(24)
    return session["csrf"]


def controleer_csrf():
    if not hmac.compare_digest(request.form.get("csrf", ""), session.get("csrf", "-")):
        abort(400, "Formulier verlopen. Laad de pagina opnieuw.")


# ----------------------------------------------------------------------------- headers

def zet_headers(resp, embed_toegestaan: str, beheer: bool):
    resp.headers["X-Content-Type-Options"] = "nosniff"
    # De link van de klant bevat een geheim token: nooit doorsturen naar andere sites.
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["Cache-Control"] = "no-store"
    voorouders = "'none'" if beheer else ("'self' " + embed_toegestaan).strip()
    resp.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
        f"form-action 'self'; base-uri 'none'; object-src 'none'; frame-ancestors {voorouders}")
    if beheer:
        resp.headers["X-Frame-Options"] = "DENY"
    return resp
