"""Site2go: start met `python app.py` en open http://localhost:5000"""
import json
import math
import os
import re
from datetime import datetime, timezone
from pathlib import Path

import yaml
from flask import Flask, abort, jsonify, redirect, render_template, request, send_file, session, url_for

from machine import afbeeldingen, beheer, betaling, domeinen
from machine.agent import heeft_claude_toegang, maak_siteplan
from machine.registrar import kies_registrar
from machine.siteplan import SitePlan
from machine.voorbeeld import render_voorbeeld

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
# Op een server zet je SITE2GO_DATA op een blijvende schijf (bv. /var/data); anders de mappen naast de code.
_DATA = Path(os.environ["SITE2GO_DATA"]) if os.environ.get("SITE2GO_DATA") else None
KLANTEN = _DATA / "klanten" if _DATA else BASIS / "data" / "klanten"
OUTPUT = _DATA / "output" if _DATA else BASIS / "output"
if _DATA:
    betaling.BETALINGEN = _DATA / "betalingen"
for _map in (KLANTEN, OUTPUT):
    _map.mkdir(parents=True, exist_ok=True)
app = Flask(__name__)
if os.environ.get("ACHTER_PROXY") == "ja":
    # Op Render komt elk bezoek via hun proxy binnen; zo zien we het echte IP-adres van de bezoeker.
    from werkzeug.middleware.proxy_fix import ProxyFix
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
# Geheime sleutel voor de inlogcookie (SECRET_KEY in .env; zonder sleutel blijft niemand ingelogd na een herstart).
app.secret_key = os.environ.get("SECRET_KEY") or os.urandom(32)
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                  SESSION_COOKIE_SECURE=os.environ.get("WP_URL", "").startswith("https"),
                  PERMANENT_SESSION_LIFETIME=12 * 3600)
# Uploads: max. 20 foto's van 10 MB (zie machine/afbeeldingen.py), plus wat ruimte voor de rest van het formulier.
app.config["MAX_CONTENT_LENGTH"] = afbeeldingen.MAX_BESTANDEN * afbeeldingen.MAX_BYTES + 5 * 1024 * 1024
app.jinja_env.globals["STATUS"] = {
    "plan": "Plan klaar", "proef": "Proefsite (wacht op betaling)", "verlopen": "Proefperiode verlopen (offline)",
    "betaald": "Betaald, nog te verhuizen", "live": "Live op eigen domein (in netwerk)",
    "geexporteerd": "Live op eigen domein (losse WordPress)",
}
app.jinja_env.filters["datum"] = lambda iso: datetime.fromisoformat(iso).astimezone().strftime("%d/%m/%Y %H:%M") if iso else ""
VRAGEN = yaml.safe_load((BASIS / "machine" / "vragen.yaml").read_text(encoding="utf-8"))


def is_beheerder() -> bool:
    if session.get("beheer"):
        return True
    return not beheer.wachtwoord_ingesteld() and beheer.lokaal(request.remote_addr)


app.jinja_env.globals["is_beheerder"] = is_beheerder


@app.before_request
def bescherm_beheer():
    if request.endpoint in beheer.PUBLIEK or request.endpoint is None or is_beheerder():
        return None
    if request.method == "GET":
        return redirect(url_for("login", volgende=request.full_path.rstrip("?")))
    abort(403)


@app.after_request
def veilige_headers(antwoord):
    antwoord.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    antwoord.headers.setdefault("X-Content-Type-Options", "nosniff")
    antwoord.headers.setdefault("Referrer-Policy", "same-origin")
    return antwoord


@app.route("/login", methods=["GET", "POST"])
def login():
    volgende = request.values.get("volgende", "")
    if not volgende.startswith("/") or volgende.startswith("//"):
        volgende = url_for("klanten")
    fout = None
    if request.method == "POST":
        ip = request.remote_addr or ""
        if beheer.geblokkeerd(ip):
            fout = "Te veel foute pogingen. Probeer het over 15 minuten opnieuw."
        elif not beheer.wachtwoord_ingesteld():
            fout = "Er is nog geen BEHEER_WACHTWOORD ingesteld in .env."
        elif beheer.controleer(ip, request.form.get("gebruiker", ""), request.form.get("wachtwoord", "")):
            session.clear()
            session["beheer"] = True
            session.permanent = True
            return redirect(volgende)
        else:
            fout = "Gebruikersnaam of wachtwoord klopt niet."
    return render_template("login.html", fout=fout, volgende=volgende), (401 if fout else 200)


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("intake"))


def klant_id(naam: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", naam.lower()).strip("-") or "klant"
    return f"{datetime.now():%Y%m%d-%H%M%S}-{slug}"


@app.get("/")
def intake(fout=None):
    return render_template("intake.html", vragen=VRAGEN, claude=heeft_claude_toegang(), fout=fout,
                           verklaring=afbeeldingen.VERKLARING_TEKST, max_mb=afbeeldingen.MAX_BYTES // 1048576,
                           max_aantal=afbeeldingen.MAX_BESTANDEN)


def gekozen_bestanden(veld: str) -> list:
    return [f for f in request.files.getlist(veld) if f and f.filename]


def verklaring_ok() -> bool:
    return request.form.get("verklaring") == "ja" and len(request.form.get("verklaring_naam", "").strip()) >= 3


@app.post("/")
def verwerk():
    if not is_beheerder() and not beheer.intake_toegestaan(request.remote_addr or ""):
        return intake(fout="Je hebt het formulier al enkele keren verstuurd. Probeer het binnen een uur opnieuw."), 429
    upload_vragen = [v["id"] for s in VRAGEN["secties"] for v in s["vragen"] if v["type"] == "upload"]
    bestanden = [f for veld in upload_vragen for f in gekozen_bestanden(veld)]
    if bestanden and not verklaring_ok():
        return intake(fout="Je hebt afbeeldingen gekozen. Vink de verklaring aan en vul je naam in, "
                           "of laat de afbeeldingen weg."), 400
    if len(bestanden) > afbeeldingen.MAX_BESTANDEN:
        return intake(fout=f"Maximaal {afbeeldingen.MAX_BESTANDEN} afbeeldingen."), 400
    antwoorden = {}
    for sectie in VRAGEN["secties"]:
        for v in sectie["vragen"]:
            if v["type"] == "upload":
                antwoorden[v["id"]] = [afbeeldingen.veilige_naam(f.filename) for f in gekozen_bestanden(v["id"])]
            elif v["type"] == "meerkeuze":
                antwoorden[v["id"]] = request.form.getlist(v["id"])
            elif v["type"] == "janee":
                antwoorden[v["id"]] = request.form.get(v["id"]) == "ja"
            else:
                antwoorden[v["id"]] = request.form.get(v["id"], "").strip()
    kid = klant_id(antwoorden.get("bedrijfsnaam", ""))
    (KLANTEN / f"{kid}.json").write_text(json.dumps(antwoorden, ensure_ascii=False, indent=2), encoding="utf-8")
    if bestanden:
        bewaar_uploads(kid, bestanden)

    # Gewenste domeinnaam uit de intake meteen nakijken en onthouden.
    if antwoorden.get("domeinnaam"):
        check = domeinen.controleer(antwoorden["domeinnaam"])
        eigen = bool(antwoorden.get("domein_al_van_mij"))
        if check["status"] in ("vrij", "onbekend") or (eigen and check["status"] == "bezet"):
            bewaar_status(kid, {"status": "plan", "gekozen_domein": check["domein"], "domein_al_van_klant": eigen,
                                "domein_check": check | {"op": nu().isoformat(timespec="minutes")}})

    plan, modus = maak_siteplan(antwoorden, VRAGEN)
    (OUTPUT / f"{kid}.plan.json").write_text(plan.model_dump_json(indent=2), encoding="utf-8")
    (OUTPUT / f"{kid}.html").write_text(render_voorbeeld(plan), encoding="utf-8")
    if not is_beheerder():
        return render_template("bedankt.html", naam=plan.site_titel)
    return redirect(url_for("resultaat", kid=kid, modus=modus))


@app.get("/resultaat/<kid>")
def resultaat(kid):
    plan = laad_plan(kid)
    from machine.netwerk import subdomein_voor
    antwoorden = laad_antwoorden(kid)
    st = laad_status(kid)
    return render_template("resultaat.html", plan=plan, kid=kid, modus=request.args.get("modus"),
                           wp=wp_ingesteld(), st=st, dagen_over=dagen_over(st),
                           fout=request.args.get("fout"), melding=request.args.get("melding"),
                           voorstel=subdomein_voor(plan.site_titel),
                           domeinvoorstellen=domeinen.voorstellen(plan.site_titel, antwoorden.get("domeinnaam", ""),
                                                                  antwoorden.get("regio", "")),
                           eigen_domein=bool(antwoorden.get("domein_al_van_mij")),
                           prijs=betaling.prijs(plan.webshop), testbetaling=betaling.testmodus(),
                           basis=os.environ.get("WP_URL", "").split("://")[-1].strip("/"),
                           aantal_beelden=len(laad_beelden(kid)["beelden"]))


def wp_ingesteld() -> bool:
    return bool(os.environ.get("WP_APP_PASSWORD"))


def nu() -> datetime:
    return datetime.now(timezone.utc)


def dagen_over(st: dict) -> int | None:
    """Hoeveel (begonnen) dagen de proefsite nog online blijft (1 = laatste dag), of None."""
    if st.get("status") != "proef" or not st.get("vervalt_op"):
        return None
    rest = (datetime.fromisoformat(st["vervalt_op"]) - nu()).total_seconds()
    return max(0, math.ceil(rest / 86400))


def laad_antwoorden(kid: str) -> dict:
    pad = KLANTEN / f"{kid}.json"
    return json.loads(pad.read_text(encoding="utf-8")) if pad.exists() else {}


def terug(kid, fout=None, melding=None):
    return redirect(url_for("resultaat", kid=kid, fout=fout, melding=melding))


@app.get("/voorbeeld/<kid>")
def voorbeeld(kid):
    plan = laad_plan(kid)
    return render_voorbeeld(plan, laad_beelden(kid)["beelden"], beeld_src=lambda b: beeld_url(kid, b))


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
    if st.get("gepubliceerd") or st.get("status") not in ("plan", "proef"):
        return redirect(url_for("resultaat", kid=kid))
    try:
        if not st.get("site_id"):
            sub = netwerk.subdomein_voor(request.form.get("subdomein") or plan.site_titel)
            site = netwerk.maak_proefsite(plan.site_titel, sub, kid)
            # Meteen bewaren: lukt het publiceren niet, dan kan je opnieuw proberen zonder dubbele site.
            st |= {"status": "proef", "site_id": site["id"], "url": site["url"], "subdomein": site["domein"],
                   "vervalt_op": site.get("vervalt_op"), "gepubliceerd": False}
            bewaar_status(kid, st)
        bd = laad_beelden(kid)
        try:
            wordpress.publiceer(plan, url=st["url"], status="publish", beelden=bd["beelden"], beeldmap=beeldmap(kid))
        finally:
            bewaar_beelden(kid, bd)   # media-id's onthouden, ook als iets halverwege misloopt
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
    if st.get("status") != "betaald":
        return terug(kid, fout="Verhuizen kan pas als de klant betaald heeft.")
    try:
        site = netwerk.verhuis_naar_domein(st["site_id"], request.form.get("domein", ""))
        st |= {"status": "live", "url": site["url"], "domein": site["domein"]}
        bewaar_status(kid, st)
        fout = None
    except Exception as e:
        fout = str(e)
    return redirect(url_for("resultaat", kid=kid, fout=fout))


# ---------------------------------------------------------------- afbeeldingen

def beeldmap(kid: str) -> Path:
    if not re.fullmatch(r"[\w-]+", kid):
        abort(404)
    return KLANTEN / kid / "beelden"


def laad_beelden(kid: str) -> dict:
    """Alles over de afbeeldingen van een klant: gekozen beelden, getekende verklaringen, laatste suggesties."""
    pad = KLANTEN / f"{kid}.beelden.json"
    leeg = {"beelden": [], "verklaringen": [], "suggesties": None, "zoektermen": [], "meldingen": []}
    return leeg | (json.loads(pad.read_text(encoding="utf-8")) if pad.exists() else {})


def bewaar_beelden(kid: str, bd: dict):
    (KLANTEN / f"{kid}.beelden.json").write_text(json.dumps(bd, ensure_ascii=False, indent=2), encoding="utf-8")


def beeld_url(kid: str, b: dict) -> str:
    return b["url"] if b.get("hotlink") else url_for("beeld_bestand", kid=kid, bestand=b["bestand"])


def bewaar_uploads(kid: str, bestanden: list) -> list[str]:
    """Controleert en bewaart uploads, met de getekende verklaring als bewijs. Geeft de fouten terug."""
    bd = laad_beelden(kid)
    goed, fouten = [], []
    for f in bestanden:
        try:
            goed.append(afbeeldingen.controleer_en_bewaar(f.read(afbeeldingen.MAX_BYTES + 1), f.filename, beeldmap(kid)))
        except afbeeldingen.BeeldFout as e:
            fouten.append(str(e))
    if goed:
        v = afbeeldingen.maak_verklaring(request.form.get("verklaring_naam", ""), goed, request.remote_addr,
                                         request.headers.get("User-Agent"))
        bd["verklaringen"].append(v)
        bd["beelden"] += [afbeeldingen.upload_record(info, v["id"]) for info in goed]
    bd["meldingen"] = fouten
    bewaar_beelden(kid, bd)
    return fouten


@app.get("/beelden/<kid>")
def beelden(kid):
    plan = laad_plan(kid)
    antwoorden = laad_antwoorden(kid)
    bd = laad_beelden(kid)
    # De eerste keer meteen stockfoto's voorstellen op basis van de intake.
    if bd["suggesties"] is None and afbeeldingen.actieve_bronnen():
        bd["zoektermen"] = afbeeldingen.zoektermen(antwoorden)
        bd["suggesties"], fouten = afbeeldingen.zoek_stock(bd["zoektermen"], KLANTEN.parent / "cache" / "stock")
        bd["meldingen"] = fouten
        bewaar_beelden(kid, bd)
    meldingen, bd["meldingen"] = bd["meldingen"], []
    if meldingen:
        bewaar_beelden(kid, bd)
    gekozen = {(b["bron"], b.get("bron_id")) for b in bd["beelden"]}
    return render_template("beelden.html", plan=plan, kid=kid, bd=bd, gekozen=gekozen, meldingen=meldingen,
                           bronnen=afbeeldingen.actieve_bronnen(), namen=afbeeldingen.NAMEN,
                           openai=bool(os.environ.get("OPENAI_API_KEY")), credit=afbeeldingen.credit_html,
                           src=lambda b: beeld_url(kid, b), verklaring=afbeeldingen.VERKLARING_TEKST,
                           ai_wens=antwoorden.get("beelden_ai_wens", ""), st=laad_status(kid),
                           max_mb=afbeeldingen.MAX_BYTES // 1048576, max_aantal=afbeeldingen.MAX_BESTANDEN,
                           fout=request.args.get("fout"), melding=request.args.get("melding"))


def naar_beelden(kid, fout=None, melding=None):
    return redirect(url_for("beelden", kid=kid, fout=fout, melding=melding))


@app.post("/beelden/<kid>/upload")
def beelden_upload(kid):
    laad_plan(kid)
    bestanden = gekozen_bestanden("bestanden")
    if not bestanden:
        return naar_beelden(kid, fout="Kies eerst een of meer afbeeldingen.")
    if not verklaring_ok():
        return naar_beelden(kid, fout="Vink de verklaring aan en vul je naam in.")
    if len(bestanden) + len(laad_beelden(kid)["beelden"]) > afbeeldingen.MAX_BESTANDEN * 2:
        return naar_beelden(kid, fout="Te veel afbeeldingen voor één site.")
    fouten = bewaar_uploads(kid, bestanden)
    n = len(bestanden) - len(fouten)
    return naar_beelden(kid, melding=f"{n} afbeelding{'en' if n != 1 else ''} toegevoegd." if n else None)


@app.post("/beelden/<kid>/zoek")
def beelden_zoek(kid):
    laad_plan(kid)
    bd = laad_beelden(kid)
    bd["zoektermen"] = afbeeldingen.zoektermen(laad_antwoorden(kid), request.form.get("term", ""))
    if request.form.get("term", "").strip():
        bd["zoektermen"] = bd["zoektermen"][:1]
    bd["suggesties"], bd["meldingen"] = afbeeldingen.zoek_stock(bd["zoektermen"], KLANTEN.parent / "cache" / "stock")
    bewaar_beelden(kid, bd)
    return naar_beelden(kid)


@app.post("/beelden/<kid>/kies")
def beelden_kies(kid):
    laad_plan(kid)
    bd = laad_beelden(kid)
    # Enkel iets uit de eigen suggestielijst: zo kan niemand ons een willekeurige URL laten downloaden.
    k = next((k for k in bd["suggesties"] or [] if k["bron"] == request.form.get("bron")
              and k["bron_id"] == request.form.get("bron_id")), None)
    if not k:
        return naar_beelden(kid, fout="Die foto staat niet (meer) in de voorstellen. Zoek opnieuw.")
    if any((b["bron"], b.get("bron_id")) == (k["bron"], k["bron_id"]) for b in bd["beelden"]):
        return naar_beelden(kid, melding="Die foto had je al gekozen.")
    try:
        bd["beelden"].append(afbeeldingen.kies_stock(k, beeldmap(kid)))
    except Exception as e:
        return naar_beelden(kid, fout=f"Ophalen lukte niet: {e}")
    bewaar_beelden(kid, bd)
    return naar_beelden(kid, melding=f"Foto van {k['auteur']} ({afbeeldingen.NAMEN[k['bron']]}) toegevoegd.")


@app.post("/beelden/<kid>/ai")
def beelden_ai(kid):
    laad_plan(kid)
    wens = request.form.get("wens", "").strip()
    if len(wens) < 5:
        return naar_beelden(kid, fout="Beschrijf wat er op het beeld moet staan.")
    bd = laad_beelden(kid)
    if sum(b["bron"] == "ai" for b in bd["beelden"]) >= 10:
        return naar_beelden(kid, fout="Maximaal 10 AI-beelden per site.")
    prompt = afbeeldingen.ai_prompt(laad_antwoorden(kid), wens)
    try:
        bd["beelden"].append(afbeeldingen.genereer_ai(prompt, beeldmap(kid), kid))
    except Exception as e:
        return naar_beelden(kid, fout=str(e))
    bewaar_beelden(kid, bd)
    return naar_beelden(kid, melding="AI-beeld gemaakt." if os.environ.get("OPENAI_API_KEY")
                        else "Testbeeld gemaakt (er is nog geen OPENAI_API_KEY ingesteld).")


@app.post("/beelden/<kid>/<bid>/<actie>")
def beeld_actie(kid, bid, actie):
    """actie: weg (uit de site halen; het bestand en het bewijs blijven bewaard) of eerst (wordt het grote beeld)."""
    laad_plan(kid)
    bd = laad_beelden(kid)
    b = next((b for b in bd["beelden"] if b["id"] == bid), None)
    if not b or actie not in ("weg", "eerst"):
        abort(404)
    bd["beelden"].remove(b)
    if actie == "eerst":
        bd["beelden"].insert(0, b)
    else:
        bd.setdefault("verwijderd", []).append(b | {"verwijderd_op": nu().isoformat(timespec="seconds")})
    bewaar_beelden(kid, bd)
    return naar_beelden(kid)


@app.post("/beelden/<kid>/naar-wordpress")
def beelden_naar_wp(kid):
    """Na de proefsite toegevoegde beelden alsnog in de mediabibliotheek zetten."""
    from machine import wordpress
    laad_plan(kid)
    st = laad_status(kid)
    if not st.get("url"):
        return naar_beelden(kid, fout="Er is nog geen proefsite.")
    bd = laad_beelden(kid)
    try:
        wordpress.upload_media(bd["beelden"], beeldmap(kid), url=st["url"])
    except Exception as e:
        return naar_beelden(kid, fout=str(e))
    finally:
        bewaar_beelden(kid, bd)
    return naar_beelden(kid, melding="Afbeeldingen staan in de mediabibliotheek van de proefsite.")


@app.get("/beeld/<kid>/<bestand>")
def beeld_bestand(kid, bestand):
    if not re.fullmatch(r"[0-9a-f]{32}\.(jpg|png|webp)", bestand):
        abort(404)
    pad = beeldmap(kid) / bestand
    if not pad.exists():
        abort(404)
    mime = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}[bestand.rsplit(".", 1)[1]]
    antwoord = send_file(pad, mimetype=mime)
    antwoord.headers["X-Content-Type-Options"] = "nosniff"
    return antwoord


# ---------------------------------------------------------------- domeinnaam

@app.get("/api/domein")
def api_domein():
    """Voor de knop 'Controleer' in de intake en op de resultaatpagina."""
    return jsonify(domeinen.controleer(request.args.get("naam", "")))


@app.post("/domein/<kid>")
def kies_domein(kid):
    laad_plan(kid)
    st = laad_status(kid)
    check = domeinen.controleer(request.form.get("domein", ""))
    eigen = request.form.get("eigen") == "ja"
    if check["status"] == "ongeldig":
        return terug(kid, fout=f"{check['domein']}: {check['uitleg']}")
    if check["status"] == "bezet" and not eigen:
        return terug(kid, fout=f"{check['domein']} is al bezet. Kies een andere naam, of vink aan dat de klant "
                               f"dit domein zelf al heeft.")
    st |= {"gekozen_domein": check["domein"], "domein_check": check | {"op": nu().isoformat(timespec="minutes")},
           "domein_al_van_klant": eigen}
    bewaar_status(kid, st)
    melding = f"Domein {check['domein']} gekozen."
    if check["status"] == "onbekend":
        melding += " Let op: de beschikbaarheid kon niet nagekeken worden; kijk het na bij Vimexx."
    return terug(kid, melding=melding)


# ---------------------------------------------------------------- proefperiode

@app.post("/proef/<kid>/<actie>")
def proef_actie(kid, actie):
    """Handmatig: proefperiode verlengen, of de proefsite meteen offline/online zetten."""
    from machine import netwerk
    if actie not in ("verleng", "offline", "online"):
        abort(400)
    laad_plan(kid)
    st = laad_status(kid)
    if st.get("status") not in ("proef", "verlopen") or not st.get("site_id"):
        return terug(kid, fout="Er is geen proefsite om aan te passen.")
    try:
        site = netwerk.zet_status(st["site_id"], actie)
        st |= {"status": site["status"], "vervalt_op": site.get("vervalt_op")}
        bewaar_status(kid, st)
    except Exception as e:
        return terug(kid, fout=str(e))
    return terug(kid, melding={"verleng": "Proefperiode verlengd.", "offline": "Proefsite staat offline.",
                               "online": "Proefsite staat weer online."}[actie])


@app.post("/onderhoud")
def onderhoud():
    """Haalt verlopen proefsites offline en werkt de statussen hier bij. Gebeurt in WordPress ook elk uur vanzelf."""
    from machine import netwerk
    try:
        offline = set(netwerk.onderhoud())
        sites = {s["id"]: s for s in netwerk.lijst_sites()}
    except Exception as e:
        return redirect(url_for("klanten", fout=str(e)))
    n = 0
    for pad in KLANTEN.glob("*.status.json"):
        kid = pad.name.removesuffix(".status.json")
        st = laad_status(kid)
        site = sites.get(st.get("site_id"))
        if site and st.get("status") in ("proef", "verlopen") and site["status"] != st["status"]:
            st |= {"status": site["status"], "vervalt_op": site.get("vervalt_op")}
            bewaar_status(kid, st)
            n += 1
    return redirect(url_for("klanten", melding=f"{len(offline)} proefsite(s) offline gehaald, {n} status(sen) bijgewerkt."))


# ---------------------------------------------------------------- betaling (Mollie-plaatshouder)

@app.post("/betaal/<kid>")
def betaal(kid):
    plan = laad_plan(kid)
    st = laad_status(kid)
    if st.get("status") in ("betaald", "live", "geexporteerd"):
        return terug(kid, melding="Er is al betaald.")
    try:
        b = betaling.maak_betaling(kid, betaling.prijs(plan.webshop), f"Site2go website {plan.site_titel}",
                                   terug_url=url_for("resultaat", kid=kid, _external=True),
                                   webhook_url=url_for("betaling_webhook", _external=True))
    except Exception as e:
        return terug(kid, fout=str(e))
    st["betaling"] = {"id": b["id"], "status": b["status"], "bedrag": b["bedrag"], "link": b["checkout_url"]}
    bewaar_status(kid, st)
    return redirect(b["checkout_url"])


@app.post("/betaling/webhook")
def betaling_webhook():
    """Hier roept Mollie ons op als de status van een betaling verandert (enkel met het id)."""
    try:
        verwerk_betaling(request.form.get("id", ""))
    except (KeyError, ValueError):
        abort(404)
    return "", 200


@app.route("/betaling/test/<bid>", methods=["GET", "POST"])
def testbetaling(bid):
    """Testmodus: nagemaakte betaalpagina."""
    try:
        b = betaling.haal_status(bid)
    except (KeyError, ValueError, NotImplementedError):
        abort(404)
    if not b.get("test"):
        abort(404)
    if request.method == "POST":
        betaling.simuleer(bid, "paid" if request.form.get("uitkomst") == "betaald" else "failed")
        verwerk_betaling(bid)
        return redirect(url_for("resultaat", kid=b["klant"]))
    return render_template("testbetaling.html", b=b)


@app.post("/betaald/<kid>")
def handmatig_betaald(kid):
    """Klant betaalde op een andere manier (bv. overschrijving)."""
    laad_plan(kid)
    if request.form.get("zeker") != "ja":
        return terug(kid, fout="Vink aan dat de betaling echt ontvangen is.")
    fout = bij_betaald(kid, {"id": "handmatig", "status": "paid"})
    return terug(kid, fout=fout, melding=None if fout else "Betaling geregistreerd.")


def verwerk_betaling(bid: str):
    b = betaling.haal_status(bid)
    kid = b["klant"]
    st = laad_status(kid)
    st["betaling"] = (st.get("betaling") or {}) | {"id": b["id"], "status": b["status"]}
    bewaar_status(kid, st)
    if b["status"] == "paid":
        bij_betaald(kid, b)


def bij_betaald(kid: str, b: dict) -> str | None:
    """Alles wat na een geslaagde betaling gebeurt. Geeft een foutmelding terug, of None.

    HAAK: wil je na betaling nog iets automatisch laten gebeuren (factuur maken, mail sturen, export
    starten), voeg het hier toe.
    """
    from machine import netwerk
    st = laad_status(kid)
    if st.get("betaald_op"):
        return None  # al verwerkt (Mollie kan de webhook meer dan eens oproepen)
    st |= {"betaald_op": nu().isoformat(timespec="minutes"),
           "betaling": (st.get("betaling") or {}) | {"id": b["id"], "status": "paid"}}
    if st.get("status") in ("plan", "proef", "verlopen"):
        st["status"] = "betaald"
    st.pop("vervalt_op", None)
    fout = None
    if st.get("site_id") and wp_ingesteld():
        try:
            netwerk.zet_status(st["site_id"], "betaald")   # weer online, geen vervaldatum meer
        except Exception as e:
            fout = f"Betaling bewaard, maar de proefsite kon niet online gezet worden: {e}"
    if st.get("gekozen_domein") and not st.get("domein_al_van_klant") and not st.get("registratie"):
        try:
            st["registratie"] = kies_registrar().registreer(st["gekozen_domein"], laad_antwoorden(kid))
        except Exception as e:
            st["registratie"] = {"status": "fout", "uitleg": str(e)}
    bewaar_status(kid, st)
    return fout


@app.post("/registratie/<kid>/klaar")
def registratie_klaar(kid):
    laad_plan(kid)
    st = laad_status(kid)
    if st.get("registratie"):
        st["registratie"] |= {"status": "gedaan", "gedaan_op": nu().isoformat(timespec="minutes")}
        bewaar_status(kid, st)
    return terug(kid, melding="Domeinregistratie afgevinkt.")


# ---------------------------------------------------------------- export naar losse WordPress

@app.post("/export/<kid>")
def export(kid):
    from machine import netwerk
    laad_plan(kid)
    st = laad_status(kid)
    if st.get("status") not in ("betaald", "geexporteerd") or not st.get("site_id"):
        return terug(kid, fout="Exporteren kan pas na betaling, en er moet een proefsite zijn.")
    domein = domeinen.normaliseer(request.form.get("domein") or st.get("gekozen_domein") or "")
    if not domein:
        return terug(kid, fout="Kies eerst een domeinnaam.")
    try:
        info = netwerk.maak_export(st["site_id"], domein)
        doel = OUTPUT / "export"
        doel.mkdir(exist_ok=True)
        grootte = netwerk.download_export(st["site_id"], doel / f"{kid}.zip")
    except Exception as e:
        return terug(kid, fout=str(e))
    st["export"] = {"domein": domein, "url": info["manifest"]["nieuwe_url"], "grootte": grootte,
                    "sleutel": info["manifest"]["sleutel"], "webshop": info["manifest"]["webshop"],
                    "gemaakt": nu().isoformat(timespec="minutes")}
    bewaar_status(kid, st)
    return terug(kid, melding="Exportpakket klaar.")


@app.get("/export/<kid>/download")
def export_download(kid):
    laad_plan(kid)
    pad = OUTPUT / "export" / f"{kid}.zip"
    if not pad.exists():
        abort(404)
    return send_file(pad, as_attachment=True, download_name=f"site2go-{kid}.zip")


@app.post("/export/<kid>/klaar")
def export_klaar(kid):
    """De site draait op het nieuwe domein: kopie in het netwerk offline zetten (niet verwijderen)."""
    from machine import netwerk
    laad_plan(kid)
    st = laad_status(kid)
    if not st.get("export"):
        abort(400)
    try:
        netwerk.zet_status(st["site_id"], "geexporteerd")
    except Exception as e:
        return terug(kid, fout=str(e))
    st |= {"status": "geexporteerd", "url": st["export"]["url"] + "/", "domein": st["export"]["domein"]}
    bewaar_status(kid, st)
    return terug(kid, melding="Klaar: de site draait op haar eigen domein.")


@app.get("/klanten")
def klanten():
    rijen = []
    for pad in sorted(OUTPUT.glob("*.plan.json"), reverse=True):
        kid = pad.name.removesuffix(".plan.json")
        plan = SitePlan.model_validate_json(pad.read_text(encoding="utf-8"))
        rijen.append({"kid": kid, "naam": plan.site_titel, **laad_status(kid)})
    return render_template("klanten.html", rijen=rijen, wp=wp_ingesteld(),
                           fout=request.args.get("fout"), melding=request.args.get("melding"))


if __name__ == "__main__":
    app.run(debug=True, port=5000)
