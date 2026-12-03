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
    plan = laad_plan(kid)
    from machine.netwerk import subdomein_voor
    return render_template("resultaat.html", plan=plan, kid=kid, modus=request.args.get("modus"),
                           wp=bool(os.environ.get("WP_APP_PASSWORD")), st=laad_status(kid),
                           fout=request.args.get("fout"), voorstel=subdomein_voor(plan.site_titel),
                           basis=os.environ.get("WP_URL", "").split("://")[-1].strip("/"))


@app.get("/voorbeeld/<kid>")
def voorbeeld(kid):
    pad = OUTPUT / f"{kid}.html"
    if not re.fullmatch(r"[\w-]+", kid) or not pad.exists():
        abort(404)
    return pad.read_text(encoding="utf-8")


def laad_plan(kid: str) -> SitePlan:
    pad = OUTPUT / f"{kid}.plan.json"
    if not re.fullmatch(r"[\w-]+", kid) or not pad.exists():
        abort(404)
    return SitePlan.model_validate_json(pad.read_text(encoding="utf-8"))


def laad_status(kid: str) -> dict:
    pad = KLANTEN / f"{kid}.status.json"
    return json.loads(pad.read_text(encoding="utf-8")) if pad.exists() else {"status": "plan"}


def bewaar_status(kid: str, status: dict):
    (KLANTEN / f"{kid}.status.json").write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")


@app.post("/proefsite/<kid>")
def proefsite(kid):
    from machine import netwerk, wordpress
    plan = laad_plan(kid)
    st = laad_status(kid)
    if st.get("gepubliceerd"):
        return redirect(url_for("resultaat", kid=kid))
    try:
        if not st.get("site_id"):
            sub = netwerk.subdomein_voor(request.form.get("subdomein") or plan.site_titel)
            site = netwerk.maak_proefsite(plan.site_titel, sub, kid)
            # Meteen bewaren: lukt het publiceren niet, dan kan je opnieuw proberen zonder dubbele site.
            st = {"status": "proef", "site_id": site["id"], "url": site["url"], "subdomein": site["domein"],
                  "gepubliceerd": False}
            bewaar_status(kid, st)
        wordpress.publiceer(plan, url=st["url"], status="publish")
        st["gepubliceerd"] = True
        bewaar_status(kid, st)
        fout = None
    except Exception as e:  # toon de fout leesbaar in de browser
        fout = str(e)
    return redirect(url_for("resultaat", kid=kid, fout=fout))


@app.post("/verhuis/<kid>")
def verhuis(kid):
    from machine import netwerk
    laad_plan(kid)
    st = laad_status(kid)
    if st.get("status") != "proef":
        abort(400)
    if request.form.get("betaald") != "ja":
        return redirect(url_for("resultaat", kid=kid, fout="Vink eerst aan dat de klant betaald heeft."))
    try:
        site = netwerk.verhuis_naar_domein(st["site_id"], request.form.get("domein", ""))
        st |= {"status": "live", "url": site["url"], "domein": site["domein"]}
        bewaar_status(kid, st)
        fout = None
    except Exception as e:
        fout = str(e)
    return redirect(url_for("resultaat", kid=kid, fout=fout))


@app.get("/klanten")
def klanten():
    rijen = []
    for pad in sorted(OUTPUT.glob("*.plan.json"), reverse=True):
        kid = pad.name.removesuffix(".plan.json")
        plan = SitePlan.model_validate_json(pad.read_text(encoding="utf-8"))
        rijen.append({"kid": kid, "naam": plan.site_titel, **laad_status(kid)})
    return render_template("klanten.html", rijen=rijen)


if __name__ == "__main__":
    app.run(debug=True, port=5000)
