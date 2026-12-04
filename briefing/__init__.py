"""Briefing- en offertetool van Site2go.

Gebruik als aparte app:   python briefing_app.py   (of gunicorn briefing_app:app)
Of in een bestaande Flask-app:   from briefing import registreer; registreer(app)
Uitleg: BRIEFING.md
"""
import logging
import os
import secrets
from datetime import timedelta


def registreer(app):
    from .web import bp
    if not app.config.get("SECRET_KEY"):
        sleutel = os.environ.get("SECRET_KEY")
        if not sleutel:
            logging.getLogger("briefing").warning("Geen SECRET_KEY in .env: beheer-inlog geldt tot de app herstart.")
            sleutel = secrets.token_hex(32)
        app.config["SECRET_KEY"] = sleutel
    app.config.setdefault("SESSION_COOKIE_HTTPONLY", True)
    app.config.setdefault("SESSION_COOKIE_SAMESITE", "Lax")
    app.config["SESSION_COOKIE_SECURE"] = os.environ.get("HTTPS", os.environ.get("ACHTER_PROXY", "nee")) == "ja"
    app.config.setdefault("PERMANENT_SESSION_LIFETIME", timedelta(hours=8))

    app.register_blueprint(bp)
    return app
