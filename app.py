"""Website Machine: start met `python app.py` en open http://localhost:5000"""
import json
import os
import re
from datetime import datetime
from pathlib import Path

import yaml
from flask import Flask, abort, redirect, render_template, request, url_for

from machine.agent import heeft_claude_toegang, maak_siteplan
from machine.siteplan import SitePlan
from machine.voorbeeld import render_voorbeeld

BASIS = Path(__file__).parent
KLANTEN = BASIS / "data" / "klanten"
OUTPUT = BASIS / "output"


def laad_env():
    env = BASIS / ".env"
    if env.exists():
        for regel in env.read_text().splitlines():
            if "=" in regel and not regel.strip().startswith("#"):
                k, v = regel.split("=", 1)
                if v.strip():
                    os.environ.setdefault(k.strip(), v.strip())


laad_env()
app = Flask(__name__)
VRAGEN = yaml.safe_load((BASIS / "machine" / "vragen.yaml").read_text(encoding="utf-8"))


def klant_id(naam: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", naam.lower()).strip("-") or "klant"
    return f"{datetime.now():%Y%m%d-%H%M%S}-{slug}"


@app.get("/")
def intake():
    return render_template("intake.html", vragen=VRAGEN, claude=heeft_claude_toegang())


@app.post("/")
def verwerk():
    antwoorden = {}
    for sectie in VRAGEN["secties"]:
        for v in sectie["vragen"]:
            if v["type"] == "meerkeuze":
                antwoorden[v["id"]] = request.form.getlist(v["id"])
            elif v["type"] == "janee":
                antwoorden[v["id"]] = request.form.get(v["id"]) == "ja"
            else:
                antwoorden[v["id"]] = request.form.get(v["id"], "").strip()
    kid = klant_id(antwoorden.get("bedrijfsnaam", ""))
    (KLANTEN / f"{kid}.json").write_text(json.dumps(antwoorden, ensure_ascii=False, indent=2), encoding="utf-8")

    plan, modus = maak_siteplan(antwoorden, VRAGEN)
    (OUTPUT / f"{kid}.plan.json").write_text(plan.model_dump_json(indent=2), encoding="utf-8")
    (OUTPUT / f"{kid}.html").write_text(render_voorbeeld(plan), encoding="utf-8")
    return redirect(url_for("resultaat", kid=kid, modus=modus))


@app.get("/resultaat/<kid>")
def resultaat(kid):
    pad = OUTPUT / f"{kid}.plan.json"
    if not re.fullmatch(r"[\w-]+", kid) or not pad.exists():
        abort(404)
    plan = SitePlan.model_validate_json(pad.read_text(encoding="utf-8"))
    return render_template("resultaat.html", plan=plan, kid=kid, modus=request.args.get("modus"),
                           wp=bool(os.environ.get("WP_APP_PASSWORD")))


@app.get("/voorbeeld/<kid>")
def voorbeeld(kid):
    pad = OUTPUT / f"{kid}.html"
    if not re.fullmatch(r"[\w-]+", kid) or not pad.exists():
        abort(404)
    return pad.read_text(encoding="utf-8")


@app.post("/publiceer/<kid>")
def publiceer(kid):
    from machine.wordpress import publiceer as wp_publiceer
    pad = OUTPUT / f"{kid}.plan.json"
    if not re.fullmatch(r"[\w-]+", kid) or not pad.exists():
        abort(404)
    plan = SitePlan.model_validate_json(pad.read_text(encoding="utf-8"))
    try:
        paginas = wp_publiceer(plan)
        fout = None
    except Exception as e:  # toon de fout leesbaar in de browser
        paginas, fout = [], str(e)
    return render_template("gepubliceerd.html", paginas=paginas, fout=fout, kid=kid)


if __name__ == "__main__":
    app.run(debug=True, port=5000)
