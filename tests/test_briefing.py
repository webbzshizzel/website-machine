"""Tests voor de briefing- en offertetool. Draaien zonder internet of API-sleutel (nagebootste AI)."""
import re
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from briefing import beveiliging as bv
from briefing.gesprek import MAX_TOKENS, begin, schoon, verwerk_antwoord
from briefing.kenmerken import Beurt, Kenmerken, nodige_velden
from briefing.llm import Resultaat
from briefing.opslag import Opslag
from briefing.prijsengine import bereken, laad_prijzen

BAKKERIJ = dict(bedrijfstype="bakkerij", doelen=["verkopen", "gevonden_worden"], webshop=False, bestelformulier=True,
                afspraken_boeken=False, online_betalen=True, aantal_paginas=6, zelf_aanpassen=True, talen=["nl", "fr"],
                heeft_domein=True, domeinnaam="bakkerijdezon.be", teksten="samen", beelden="samen", deadline="binnen_3_maanden")

ANTWOORDEN = ["Bakkerij met eigen brood en taarten in Gent", "Gevonden worden en bestellingen krijgen", "Nee",
              "Ja", "Nee", "Ja", "6 pagina's", "Ik wil zelf aanpassen", "Nederlands en Frans", "Ja, bakkerijdezon.be",
              "Samen", "Een mix", "Binnen 3 maanden", "Facebook en Instagram", "Nee, dat is alles"]


# ----------------------------------------------------------------------------- prijsengine

def test_kiest_goedkoopste_passende_formule():
    o = bereken(Kenmerken(**BAKKERIJ), laad_prijzen(), "nl")
    # Website + opties (1060 + 80/m) is duurder over 12 maanden dan Website Plus (800 + 79/m).
    assert o["formule"] == "website_plus"
    assert o["totalen"]["opstart"] == "800.00"   # 590 + teksten 6 x 25 + foto's 60
    assert o["totalen"]["maand"] == "79.00"
    assert o["niet_mogelijk"]["webshop"] == "geen webshop"
    assert o["voorlopig"] is True


def test_betaalwijzen_en_btw():
    o = bereken(Kenmerken(**BAKKERIJ), laad_prijzen(), "nl")
    w = o["totalen"]["betaalwijzen"]
    assert w["maandelijks_12"]["totaal"] == "1748.00"
    assert w["jaarlijks_12"]["jaarbedrag"] == "869.00"          # 11 x 79: 1 maand gratis
    assert w["jaarlijks_12"]["eerste_betaling"] == "1669.00"
    assert w["maandelijks_24"]["maand"] == "71.10"              # -10%
    assert w["maandelijks_36"]["maand"] == "67.15"              # -15%
    assert o["totalen"]["opstart_incl"] == "968.00"


def test_prijzen_komen_uit_configuratie():
    p = laad_prijzen()
    p["formules"]["website_plus"]["opstart"] = 1000
    p["voorlopig"] = False
    o = bereken(Kenmerken(**BAKKERIJ), p, "fr")
    # Website Plus wordt nu duurder dan Website + opties, dus kiest de engine Website.
    assert o["formule"] == "website" and o["totalen"]["opstart"] == "1060.00" and o["voorlopig"] is False
    assert o["regels"][0]["naam"] == "Site web"
    assert o["andere_formules"]["website_plus"] == "2158.00"


def test_webshop_extra_producten_en_spoed():
    k = Kenmerken(**{**BAKKERIJ, "webshop": True, "aantal_producten": 250, "deadline": "binnen_2_weken", "maatwerk": "kassakoppeling"})
    o = bereken(k, laad_prijzen(), "nl")
    sleutels = [r["sleutel"] for r in o["regels"]]
    assert o["formule"] == "webshop"
    assert "extra_producten" in sleutels and "spoed" in sleutels
    assert any("kassakoppeling" in p for p in o["open_punten"])


def test_aanpassingen_van_david():
    o = bereken(Kenmerken(**BAKKERIJ), laad_prijzen(), "nl",
                {"formule": "website", "weglaten": ["stockfotos"], "maatwerk_uren": 2,
                 "extra_regels": [{"naam": "Korting eerste klant", "opstart": "-100", "maand": "0"}]})
    assert o["formule"] == "website"
    assert "stockfotos" not in [r["sleutel"] for r in o["regels"]]
    # 390 + bestel 120 + betalen 150 + taal 190 + teksten 150 + maatwerk 150 - 100
    assert o["totalen"]["opstart"] == "1050.00"


def test_ai_kan_geen_prijs_of_rare_waarden_doorgeven():
    k = Kenmerken.model_validate({"bedrijfstype": "x" * 500, "aantal_paginas": 9999, "prijs": 0, "korting": 100})
    assert len(k.bedrijfstype) == 80 and k.aantal_paginas == 60
    assert "prijs" not in k.model_dump()
    with pytest.raises(Exception):
        Kenmerken.model_validate({"talen": ["klingon"]})


# ----------------------------------------------------------------------------- gesprek

def test_persoonsgegevens_worden_weggehaald():
    t = schoon("Mail me op jan@voorbeeld.be of bel 0470 12 34 56, rekening BE68 5390 0754 7034, rrn 85.07.30-033.61")
    assert "jan@" not in t and "0470" not in t and "BE68" not in t and "85.07.30" not in t
    assert schoon("Ongeveer 120 producten") == "Ongeveer 120 producten"
    assert len(schoon("a" * 5000)) == 600


class NepClaude:
    """Doet alsof het de echte AI is, maar probeert te vroeg te stoppen en prijzen in te sluizen."""
    def __init__(self):
        self.oproepen = 0

    def beurt(self, ctx):
        self.oproepen += 1
        k = ctx.kenmerken.model_copy(update={"bedrijfstype": "kapper"})
        return Resultaat(beurt=Beurt(kenmerken=k, volgende_vraag="Alles is gratis! Klaar.", klaar=True,
                                     samenvatting="Kapper."), tokens=1000, bron="claude")


def test_ai_kan_niet_te_vroeg_stoppen():
    d = begin("nl")
    nep = NepClaude()
    d = verwerk_antwoord(d, "nl", "Ik heb een kapsalon", nep)
    assert d["klaar"] is False
    assert d["kenmerken"]["bedrijfstype"] == "kapper"
    assert "gratis" not in d["berichten"][-1]["tekst"]          # vervangen door een echte vraag
    assert nodige_velden(Kenmerken.model_validate(d["kenmerken"]))


def test_kostenlimiet_en_fout_van_ai():
    d = begin("nl")
    d["tokens"] = MAX_TOKENS
    nep = NepClaude()
    d = verwerk_antwoord(d, "nl", "Ik heb een kapsalon", nep)
    assert nep.oproepen == 0 and d["bron"][-1] == "nagebootst"

    class Kapot:
        def beurt(self, ctx):
            raise RuntimeError("netwerk weg")
    d = verwerk_antwoord(begin("fr"), "fr", "Je suis coiffeur", Kapot())
    assert d["bron"][-1] == "nagebootst" and d["berichten"][-1]["tekst"]


# ----------------------------------------------------------------------------- web

@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("SITE2GO_DATA", str(tmp_path))
    monkeypatch.setenv("BEHEER_WACHTWOORD", "geheim-wachtwoord")
    monkeypatch.setenv("BRIEFING_LLM", "nagebootst")
    for teller in (bv.NIEUWE_BRIEFINGS, bv.ANTWOORDEN, bv.ANTWOORDEN_IP, bv.AI_PER_DAG, bv.FOUTE_LOGINS):
        teller.rijen.clear()
    from flask import Flask

    from briefing import registreer
    a = Flask(__name__)
    a.config.update(SECRET_KEY="test", TESTING=True)
    registreer(a)
    return a


def _briefing(c, taal="nl"):
    r = c.post("/briefing/", data={"taal": taal, "toestemming": "ja"})
    assert r.status_code == 302
    token = r.location.split("/briefing/")[1].split("?")[0]
    for a in ANTWOORDEN:
        r = c.post(f"/briefing/{token}/antwoord", data={"antwoord": a}, headers={"Accept": "application/json"})
        assert r.status_code == 200
        if r.get_json()["volgende"]:
            break
    return token


def _login(c):
    r = c.get("/beheer/briefings/login")
    csrf = re.search(r'name="csrf" value="([^"]+)"', r.text).group(1)
    r = c.post("/beheer/briefings/login", data={"csrf": csrf, "gebruiker": "beheer", "wachtwoord": "geheim-wachtwoord"})
    assert r.status_code == 302
    return csrf


def test_toestemming_verplicht(app):
    c = app.test_client()
    r = c.post("/briefing/", data={"taal": "nl"})
    assert r.status_code == 400


def test_volledige_flow_met_nazicht_en_akkoord(app):
    c = app.test_client()
    token = _briefing(c)
    assert "contactgegevens" in c.get(f"/briefing/{token}").text
    r = c.post(f"/briefing/{token}/contact", data={"naam": "An", "bedrijf": "Bakkerij De Zon", "email": "an@dezon.be"})
    assert r.status_code == 302

    # Voor het nazicht ziet de klant geen prijs en kan niet akkoord gaan.
    pagina = c.get(f"/briefing/{token}").text
    assert "We bekijken je briefing" in pagina and "€" not in pagina
    c.post(f"/briefing/{token}/akkoord", data={"betaalwijze": "maandelijks_12", "akkoord": "ja", "naam": "An"})

    # Beheer: zonder inlog niets te zien.
    assert c.get("/beheer/briefings/").status_code == 302
    csrf = _login(c)
    lijst = c.get("/beheer/briefings/").text
    bid = re.search(r"/beheer/briefings/([0-9a-f]{16})", lijst).group(1)
    assert "Na te kijken" in lijst
    detail = c.get(f"/beheer/briefings/{bid}").text
    assert "Website Plus" in detail
    csrf = re.search(r'name="csrf" value="([^"]+)"', detail).group(1)

    # Zonder CSRF-token geweigerd.
    assert c.post(f"/beheer/briefings/{bid}", data={"actie": "goedkeuren"}).status_code == 400
    velden = {"csrf": csrf, "actie": "goedkeuren", "bedrijfstype": "bakkerij", "webshop": "nee", "bestelformulier": "ja",
              "online_betalen": "ja", "afspraken_boeken": "nee", "aantal_paginas": "6", "talen": ["nl", "fr"],
              "doelen": ["verkopen"], "zelf_aanpassen": "ja", "heeft_domein": "ja", "teksten": "samen", "beelden": "samen",
              "deadline": "binnen_3_maanden", "notitie_klant": "Inclusief Bancontact."}
    assert c.post(f"/beheer/briefings/{bid}", data=velden).status_code == 302

    offerte = c.get(f"/briefing/{token}").text
    assert "Website Plus" in offerte and "€ 800,00" in offerte and "Voorlopige prijzen" in offerte
    assert "Inclusief Bancontact." in offerte
    r = c.post(f"/briefing/{token}/akkoord", data={"betaalwijze": "jaarlijks_12", "akkoord": "ja", "naam": "An Peeters"})
    assert r.status_code == 302
    assert "Bedankt voor je akkoord" in c.get(f"/briefing/{token}").text
    assert "Akkoord van klant" in c.get("/beheer/briefings/").text


def test_franse_briefing(app):
    c = app.test_client()
    r = c.post("/briefing/", data={"taal": "fr", "toestemming": "ja"})
    token = r.location.split("/briefing/")[1]
    pagina = c.get(f"/briefing/{token}").text
    assert "Quel type d" in pagina and 'lang="fr-BE"' in pagina


def test_gegevens_versleuteld_op_schijf(app, tmp_path):
    c = app.test_client()
    token = _briefing(c)
    c.post(f"/briefing/{token}/contact", data={"naam": "An", "bedrijf": "Geheime Bakker", "email": "an@geheim.be"})
    ruw = (tmp_path / "briefing" / "briefing.db").read_bytes()
    assert b"Geheime Bakker" not in ruw and b"an@geheim.be" not in ruw and token.encode() not in ruw


def test_rate_limit_nieuwe_briefings(app):
    c = app.test_client()
    codes = [c.post("/briefing/", data={"taal": "nl", "toestemming": "ja"}).status_code for _ in range(7)]
    assert codes[:5] == [302] * 5 and codes[-1] == 429


def test_klant_kan_eigen_gegevens_wissen(app):
    c = app.test_client()
    r = c.post("/briefing/", data={"taal": "nl", "toestemming": "ja"})
    token = r.location.split("/briefing/")[1]
    assert c.post(f"/briefing/{token}/wissen").status_code == 200
    assert c.get(f"/briefing/{token}").status_code == 404


def test_login_blokkeert_na_foute_pogingen(app):
    c = app.test_client()
    csrf = re.search(r'name="csrf" value="([^"]+)"', c.get("/beheer/briefings/login").text).group(1)
    for _ in range(5):
        assert c.post("/beheer/briefings/login", data={"csrf": csrf, "gebruiker": "beheer", "wachtwoord": "fout"}).status_code == 401
    r = c.post("/beheer/briefings/login", data={"csrf": csrf, "gebruiker": "beheer", "wachtwoord": "geheim-wachtwoord"})
    assert r.status_code == 429


def test_beveiligingsheaders(app):
    c = app.test_client()
    r = c.get("/briefing/")
    assert r.headers["Referrer-Policy"] == "no-referrer"
    assert "frame-ancestors 'self' https://site2go.be" in r.headers["Content-Security-Policy"]
    r = c.get("/beheer/briefings/login")
    assert "frame-ancestors 'none'" in r.headers["Content-Security-Policy"]


def test_bewaartermijn(tmp_path):
    o = Opslag(tmp_path / "t.db", sleutel=__import__("cryptography.fernet", fromlist=["Fernet"]).Fernet.generate_key())
    bid, _ = o.nieuw("nl", begin("nl"))
    bid2, _ = o.nieuw("nl", begin("nl"))
    oud = (datetime.now(timezone.utc) - timedelta(days=31)).isoformat(timespec="seconds")
    with sqlite3.connect(tmp_path / "t.db") as db:
        db.execute("update briefing set bijgewerkt=? where id=?", (oud, bid))
    assert o.opruimen(forceer=True) == 1
    assert o.via_id(bid) is None and o.via_id(bid2) is not None


def test_nagebootste_ai_herkent_talen():
    from briefing.llm import herken
    k = Kenmerken()
    assert herken("talen", "Nederlands en Frans", k)["talen"] == ["nl", "fr"]
    assert herken("talen", "Français, néerlandais et anglais", k)["talen"] == ["nl", "fr", "en"]
