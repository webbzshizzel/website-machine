"""Webpagina's van de briefing (voor klanten) en het beheerscherm (voor David).

Klant:   /briefing/            start, met toestemming
         /briefing/<token>     gesprek -> contactgegevens -> wachten -> offerte -> akkoord
Beheer:  /beheer/briefings/    lijst, nakijken, aanpassen, goedkeuren, wissen (met inlog)

Het <token> in de link is geheim (256 bits) en werkt als sleutel voor die ene briefing.
"""
import os
import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Literal, get_args, get_origin
from urllib.parse import quote

from flask import (Blueprint, abort, current_app, jsonify, redirect, render_template, request, session,
                   url_for)

from . import beveiliging as bv
from .gesprek import begin, nu, verwerk_antwoord, voortgang
from .kenmerken import Kenmerken, nodige_velden
from .llm import kies_llm
from .opslag import STATUSSEN, Opslag
from .prijsengine import bereken, laad_prijzen
from .teksten import T

bp = Blueprint("briefing", __name__, template_folder="templates", static_folder="static",
               static_url_path="/briefing/static")

EMAIL = re.compile(r"^[^@\s<>]{1,64}@[^@\s<>]{1,190}\.[a-z]{2,}$", re.I)
HOOFDSITE = os.environ.get("SITE2GO_HOOFDSITE", "https://site2go.be").rstrip("/")
LINKS = {"nl": {"privacy": "/privacy/", "voorwaarden": "/algemene-voorwaarden/"},
         "fr": {"privacy": "/fr/confidentialite/", "voorwaarden": "/fr/conditions-generales/"}}


def opslag() -> Opslag:
    if "briefing_opslag" not in current_app.extensions:
        current_app.extensions["briefing_opslag"] = Opslag()
    return current_app.extensions["briefing_opslag"]


def llm():
    if "briefing_llm" not in current_app.extensions:
        current_app.extensions["briefing_llm"] = kies_llm()
    return current_app.extensions["briefing_llm"]


def taal_kies() -> str:
    t = request.args.get("taal") or request.form.get("taal")
    if t in ("nl", "fr"):
        return t
    return request.accept_languages.best_match(["nl", "fr"]) or "nl"


def link(taal: str, soort: str) -> str:
    return HOOFDSITE + LINKS[taal][soort]


def pagina(sjabloon: str, taal: str, **kw):
    return render_template(f"briefing/{sjabloon}", taal=taal, t=T[taal], embed=request.args.get("embed") == "1",
                           privacy_url=link(taal, "privacy"), voorwaarden_url=link(taal, "voorwaarden"), **kw)


@bp.app_template_filter("euro")
def euro(bedrag) -> str:
    """'1234.5' -> '€ 1.234,50' (Belgische notatie)."""
    try:
        d = Decimal(str(bedrag)).quantize(Decimal("0.01"))
    except (InvalidOperation, TypeError):
        return str(bedrag)
    geheel, dec = f"{abs(d):.2f}".split(".")
    geheel = f"{int(geheel):,}".replace(",", ".")
    return f"{'-' if d < 0 else ''}€ {geheel},{dec}"


@bp.app_template_filter("dag")
def dag(iso: str | None) -> str:
    if not iso:
        return ""
    return datetime.fromisoformat(iso).astimezone().strftime("%d/%m/%Y")


@bp.before_app_request
def _opruimen():
    if request.blueprint == "briefing":
        opslag().opruimen()


@bp.after_app_request
def _headers(resp):
    if request.blueprint == "briefing":
        beheer = request.path.startswith("/beheer/")
        bv.zet_headers(resp, os.environ.get("BRIEFING_EMBED_TOEGESTAAN", "https://site2go.be https://*.site2go.be"), beheer)
    return resp


# ============================================================================= klant

@bp.get("/briefing/")
def start():
    taal = taal_kies()
    return pagina("start.html", taal, fout=request.args.get("fout"))


@bp.post("/briefing/")
def start_post():
    taal = taal_kies()
    embed = "1" if request.form.get("embed") == "1" else None
    if request.form.get("toestemming") != "ja":
        return pagina("start.html", taal, fout=T[taal]["toestemming_nodig"]), 400
    if not bv.NIEUWE_BRIEFINGS.mag(bv.client_ip()):
        return pagina("start.html", taal, fout=T[taal]["te_veel"]), 429
    data = begin(taal)
    data["toestemming"] = {"op": nu(), "tekst": T[taal]["toestemming"] + " " + T[taal]["privacy"], "privacy_url": link(taal, "privacy")}
    _, token = opslag().nieuw(taal, data)
    return redirect(url_for("briefing.briefing", token=token, embed=embed))


def _laad(token: str) -> dict:
    b = opslag().via_token(token)
    if not b:
        abort(404)
    return b


@bp.get("/briefing/<token>")
def briefing(token):
    b = _laad(token)
    taal, d, st = b["taal"], b["data"], b["status"]
    if st == "gesprek":
        return pagina("gesprek.html", taal, token=token, d=d, voortgang=voortgang(d))
    if st == "contact":
        return pagina("contact.html", taal, token=token, d=d, fout=None, waarden={})
    if st == "nazicht":
        return pagina("wacht.html", taal, token=token, d=d)
    verlopen = st == "goedgekeurd" and d.get("geldig_tot") and d["geldig_tot"] < nu()
    return pagina("offerte.html", taal, token=token, d=d, o=d["offerte"], st=st, verlopen=verlopen, fout=None)


@bp.post("/briefing/<token>/antwoord")
def antwoord(token):
    b = _laad(token)
    taal, d = b["taal"], b["data"]
    wil_json = request.accept_mimetypes.best == "application/json"
    if b["status"] != "gesprek":
        return jsonify(volgende=url_for("briefing.briefing", token=token)) if wil_json else redirect(url_for("briefing.briefing", token=token))
    if not bv.ANTWOORDEN.mag(token) or not bv.ANTWOORDEN_IP.mag(bv.client_ip()):
        if wil_json:
            return jsonify(fout=T[taal]["te_snel"]), 429
        abort(429)
    tekst = (request.form.get("antwoord") or "").strip()
    if tekst:
        gebruik_ai = bv.AI_PER_DAG.mag("app")
        d = verwerk_antwoord(d, taal, tekst, llm() if gebruik_ai else None)
    status = "contact" if d.get("klaar") else None
    opslag().bewaar(b["id"], d, status)
    if wil_json:
        laatste = d["berichten"][-1]
        klant = d["berichten"][-2] if len(d["berichten"]) > 1 and d["berichten"][-2]["rol"] == "klant" else None
        return jsonify(vraag=laatste["tekst"], klant=klant["tekst"] if klant else None, knoppen=d.get("snelle_antwoorden", []),
                       voortgang=voortgang(d), volgende=url_for("briefing.briefing", token=token) if status else None)
    return redirect(url_for("briefing.briefing", token=token, embed=request.args.get("embed")) + "#einde")


@bp.post("/briefing/<token>/contact")
def contact(token):
    b = _laad(token)
    taal, d = b["taal"], b["data"]
    if b["status"] != "contact":
        return redirect(url_for("briefing.briefing", token=token))
    w = {k: (request.form.get(k) or "").strip()[:120] for k in ("naam", "bedrijf", "email", "telefoon", "btw")}
    if len(w["naam"]) < 2 or len(w["bedrijf"]) < 2 or not EMAIL.match(w["email"]):
        return pagina("contact.html", taal, token=token, d=d, fout=T[taal]["contact_fout"], waarden=w), 400
    w["telefoon"] = re.sub(r"[^\d+ /.-]", "", w["telefoon"])[:30]
    w["btw"] = re.sub(r"[^A-Za-z0-9 .]", "", w["btw"])[:20]
    d["contact"] = w
    d["offerte"] = bereken(Kenmerken.model_validate(d["kenmerken"]), laad_prijzen(), taal)
    opslag().bewaar(b["id"], d, "nazicht")
    return redirect(url_for("briefing.briefing", token=token, embed=request.args.get("embed")))


@bp.post("/briefing/<token>/akkoord")
def akkoord(token):
    b = _laad(token)
    taal, d = b["taal"], b["data"]
    if b["status"] != "goedgekeurd" or (d.get("geldig_tot") and d["geldig_tot"] < nu()):
        return redirect(url_for("briefing.briefing", token=token))
    wijze = request.form.get("betaalwijze")
    naam = (request.form.get("naam") or "").strip()[:120]
    if wijze not in d["offerte"]["totalen"]["betaalwijzen"] or request.form.get("akkoord") != "ja" or len(naam) < 2:
        return pagina("offerte.html", taal, token=token, d=d, o=d["offerte"], st=b["status"], verlopen=False,
                      fout=T[taal]["akkoord_fout"]), 400
    d["akkoord"] = {"op": nu(), "naam": naam, "betaalwijze": wijze, "voorwaarden_url": link(taal, "voorwaarden"),
                    "offerte_versie": d.get("goedgekeurd_op")}
    opslag().bewaar(b["id"], d, "akkoord")
    return redirect(url_for("briefing.briefing", token=token, embed=request.args.get("embed")))


@bp.post("/briefing/<token>/wissen")
def wissen(token):
    b = _laad(token)
    if b["status"] == "akkoord":
        abort(400)  # een aanvaarde offerte is een contract: wissen via e-mail aan Site2go
    opslag().verwijder(b["id"])
    return pagina("gewist.html", b["taal"])


@bp.app_errorhandler(404)
def niet_gevonden(e):
    if request.path.startswith("/briefing/"):
        taal = taal_kies()
        return pagina("fout.html", taal, melding=T[taal]["niet_gevonden"]), 404
    return e


# ============================================================================= beheer

@bp.get("/beheer/briefings/login")
def beheer_login():
    return render_template("briefing/beheer_login.html", fout=None, ingesteld=bv.wachtwoord_ingesteld(),
                           csrf=bv.csrf_token())


@bp.post("/beheer/briefings/login")
def beheer_login_post():
    bv.controleer_csrf()
    if bv.login_geblokkeerd():
        return render_template("briefing/beheer_login.html", fout="Te veel foute pogingen. Probeer over 15 minuten opnieuw.",
                               ingesteld=True, csrf=bv.csrf_token()), 429
    if not bv.controleer_login(request.form.get("gebruiker", ""), request.form.get("wachtwoord", "")):
        return render_template("briefing/beheer_login.html", fout="Gebruiker of wachtwoord klopt niet.",
                               ingesteld=bv.wachtwoord_ingesteld(), csrf=bv.csrf_token()), 401
    session.clear()
    session["briefing_beheer"] = True
    session.permanent = True
    verder = request.args.get("verder") or ""
    return redirect(verder if verder.startswith("/beheer/briefings") else url_for("briefing.beheer_lijst"))


@bp.post("/beheer/briefings/uitloggen")
@bv.beheer_nodig
def beheer_uitloggen():
    bv.controleer_csrf()
    session.clear()
    return redirect(url_for("briefing.beheer_login"))


@bp.get("/beheer/briefings/")
@bv.beheer_nodig
def beheer_lijst():
    return render_template("briefing/beheer_lijst.html", briefings=opslag().alle(), statussen=STATUSSEN, csrf=bv.csrf_token())


def _velden() -> list[dict]:
    """Beschrijving van de kenmerken voor het formulier in het beheerscherm."""
    uit = []
    for naam, info in Kenmerken.model_fields.items():
        tp = info.annotation
        args = [a for a in get_args(tp) if a is not type(None)]
        kern = args[0] if args and get_origin(tp) is not list else tp
        if get_origin(tp) is list:
            uit.append({"naam": naam, "soort": "lijst", "opties": list(get_args(get_args(tp)[0]))})
        elif get_origin(kern) is Literal:
            uit.append({"naam": naam, "soort": "keuze", "opties": list(get_args(kern))})
        elif kern is bool:
            uit.append({"naam": naam, "soort": "janee"})
        elif kern is int:
            uit.append({"naam": naam, "soort": "getal"})
        else:
            uit.append({"naam": naam, "soort": "tekst"})
    return uit


def _bedrag(x: str) -> str:
    try:
        return str(Decimal((x or "0").replace(",", ".").replace("€", "").strip() or "0"))
    except InvalidOperation:
        return "0"


def _mailto(b: dict, d: dict, klantlink: str) -> str:
    c = d.get("contact") or {}
    if b["taal"] == "fr":
        onderwerp, tekst = "Votre offre Site2go", f"Bonjour {c.get('naam', '')},\n\nVotre offre est prête : {klantlink}\n\nCordialement,\nSite2go"
    else:
        onderwerp, tekst = "Je offerte van Site2go", f"Hallo {c.get('naam', '')},\n\nJe offerte staat klaar: {klantlink}\n\nMet vriendelijke groeten,\nSite2go"
    return f"mailto:{quote(c.get('email', ''))}?subject={quote(onderwerp)}&body={quote(tekst)}"


@bp.get("/beheer/briefings/<bid>")
@bv.beheer_nodig
def beheer_detail(bid):
    b = opslag().via_id(bid)
    if not b:
        abort(404)
    d = b["data"]
    k = Kenmerken.model_validate(d["kenmerken"])
    prijzen = laad_prijzen()
    klantlink = url_for("briefing.briefing", token=b["token"], _external=True)
    return render_template("briefing/beheer_detail.html", b=b, d=d, k=k.model_dump(), t=T[b["taal"]], velden=_velden(),
                           nodig=nodige_velden(k), o=d.get("offerte"), statussen=STATUSSEN, prijzen=prijzen,
                           a=d.get("aanpassingen", {}), csrf=bv.csrf_token(),
                           link=klantlink, mailto=_mailto(b, d, klantlink),
                           melding=request.args.get("melding"))


@bp.post("/beheer/briefings/<bid>")
@bv.beheer_nodig
def beheer_opslaan(bid):
    bv.controleer_csrf()
    b = opslag().via_id(bid)
    if not b:
        abort(404)
    d, f = b["data"], request.form
    if b["status"] == "akkoord":
        return redirect(url_for("briefing.beheer_detail", bid=bid, melding="Aanvaarde offertes kan je niet meer wijzigen."))

    # Kenmerken die David verbeterde.
    nieuw = {}
    for v in _velden():
        n = v["naam"]
        if v["soort"] == "lijst":
            nieuw[n] = [x for x in f.getlist(n) if x in v["opties"]]
        elif v["soort"] == "janee":
            nieuw[n] = {"ja": True, "nee": False}.get(f.get(n))
        elif v["soort"] == "getal":
            nieuw[n] = int(f[n]) if (f.get(n) or "").isdigit() else None
        elif v["soort"] == "keuze":
            nieuw[n] = f.get(n) if f.get(n) in v["opties"] else None
        else:
            nieuw[n] = (f.get(n) or "").strip() or None
    k = Kenmerken.model_validate(nieuw)
    d["kenmerken"] = k.model_dump()

    extra = []
    for i in range(3):
        naam = (f.get(f"extra_naam_{i}") or "").strip()
        if naam:
            extra.append({"naam": naam, "opstart": _bedrag(f.get(f"extra_opstart_{i}")), "maand": _bedrag(f.get(f"extra_maand_{i}"))})
    uren = f.get("maatwerk_uren", "").replace(",", ".")
    d["aanpassingen"] = {
        "formule": f.get("formule") or None,
        "weglaten": f.getlist("weglaten"),
        "maatwerk_uren": float(uren) if re.fullmatch(r"\d{1,3}(\.\d{1,2})?", uren) else 0,
        "extra_regels": extra,
    }
    d["notitie_klant"] = (f.get("notitie_klant") or "").strip()[:1000]
    d["notitie_intern"] = (f.get("notitie_intern") or "").strip()[:2000]
    if d.get("contact"):
        d["offerte"] = bereken(k, laad_prijzen(), b["taal"], d["aanpassingen"])

    actie = f.get("actie")
    status = None
    melding = "Opgeslagen en herberekend."
    if actie == "goedkeuren" and d.get("offerte"):
        d["goedgekeurd_op"] = nu()
        d["geldig_tot"] = (datetime.now(timezone.utc) + timedelta(days=int(d["offerte"]["geldig_dagen"]))).isoformat(timespec="seconds")
        status, melding = "goedgekeurd", "Goedgekeurd. Stuur de klant nu de link hieronder."
    elif actie == "intrekken" and b["status"] == "goedgekeurd":
        d.pop("goedgekeurd_op", None)
        d.pop("geldig_tot", None)
        status, melding = "nazicht", "Offerte ingetrokken: de klant ziet ze niet meer."
    opslag().bewaar(bid, d, status)
    return redirect(url_for("briefing.beheer_detail", bid=bid, melding=melding))


@bp.post("/beheer/briefings/<bid>/wissen")
@bv.beheer_nodig
def beheer_wissen(bid):
    bv.controleer_csrf()
    opslag().verwijder(bid)
    return redirect(url_for("briefing.beheer_lijst"))
