"""De briefing- en offertetool als aparte app.

Lokaal:  python briefing_app.py   en open http://localhost:5050/briefing/
Online:  gunicorn briefing_app:app --workers 1 --threads 8 --bind 0.0.0.0:$PORT
"""
import logging
import os
from pathlib import Path

from flask import Flask, redirect

BASIS = Path(__file__).parent


def laad_env():
    env = BASIS / ".env"
    if env.exists():
        for regel in env.read_text().splitlines():
            if "=" in regel and not regel.strip().startswith("#"):
                k, v = regel.split("=", 1)
                if v.strip():
                    os.environ.setdefault(k.strip(), v.strip())


laad_env()
logging.basicConfig(level=logging.INFO)

from briefing import registreer  # noqa: E402  (na laad_env, zodat de instellingen gelden)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024  # formulieren zijn klein; grote verzoeken weigeren
if os.environ.get("ACHTER_PROXY") == "ja":
    from werkzeug.middleware.proxy_fix import ProxyFix
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
registreer(app)


@app.get("/")
def home():
    return redirect("/briefing/")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5050)), debug=False)
