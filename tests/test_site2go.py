"""Tests zonder echte Vimexx- of WordPress-verbinding. Starten met:  python -m pytest tests"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

BASIS = Path(__file__).parent.parent
sys.path.insert(0, str(BASIS))

from machine import betaling, domeinen  # noqa: E402


# ------------------------------------------------------------------ domeinnamen

@pytest.mark.parametrize("invoer,verwacht", [
    ("bakkerij.be", "bakkerij.be"),
    ("https://www.Bakkerij.BE/", "bakkerij.be"),
    ("Bakkerij De Zonnebloem", "bakkerijdezonnebloem.be"),
    ("café-één.com", "cafe-een.com"),
    ("", None),
    ("x.be", None),          # .be vraagt minstens 2 tekens
    ("bakkerij.b3", None),
])
def test_normaliseer(invoer, verwacht):
    assert domeinen.normaliseer(invoer) == verwacht


def test_voorstellen_begint_met_wens_van_klant():
    v = domeinen.voorstellen("Bakkerij De Zonnebloem", "zonnebloem.be", "Gent")
    assert v[0] == "zonnebloem.be"
    assert "bakkerijdezonnebloem.be" in v and "dezonnebloem.com" in v
    assert len(v) == len(set(v)) <= 8


class NepSocket:
    def __init__(self, antwoord):
        self.antwoord = [antwoord.encode(), b""]
        self.verstuurd = b""

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass

    def sendall(self, data):
        self.verstuurd += data

    def recv(self, n):
        return self.antwoord.pop(0)


@pytest.mark.parametrize("status,verwacht", [("AVAILABLE", "vrij"), ("NOT AVAILABLE", "bezet"), ("NOT ALLOWED", "ongeldig")])
def test_be_via_dns_belgium(monkeypatch, status, verwacht):
    sock = NepSocket(f"% .be Domain Availability Server 4.0\n%% RC=0\nDomain: test.be\nStatus: {status}\n")
    monkeypatch.setattr(domeinen.socket, "create_connection", lambda *a, **k: sock)
    assert domeinen.controleer("test.be")["status"] == verwacht
    assert sock.verstuurd == b"test.be\r\n"


def test_be_te_veel_vragen_geeft_onbekend(monkeypatch):
    monkeypatch.setattr(domeinen.socket, "create_connection", lambda *a, **k: NepSocket("%% RC=-2\n% Excessive querying\n"))
    assert domeinen.controleer("test.be")["status"] == "onbekend"


class NepAntwoord:
    def __init__(self, code):
        self.status_code = code


@pytest.mark.parametrize("code,verwacht", [(404, "vrij"), (200, "bezet"), (500, "onbekend")])
def test_com_via_rdap(monkeypatch, code, verwacht):
    domeinen._rdap_cache.update(tijd=9e99, lijst={"com": "https://rdap.voorbeeld/com/v1/"})
    gevraagd = []
    monkeypatch.setattr(domeinen.requests, "get", lambda url, **k: gevraagd.append(url) or NepAntwoord(code))
    assert domeinen.controleer("Voorbeeld.com")["status"] == verwacht
    assert gevraagd == ["https://rdap.voorbeeld/com/v1/domain/voorbeeld.com"]


# ------------------------------------------------------------------ betaling (testmodus)

def test_testbetaling(monkeypatch, tmp_path):
    monkeypatch.delenv("MOLLIE_API_KEY", raising=False)
    monkeypatch.setattr(betaling, "BETALINGEN", tmp_path)
    b = betaling.maak_betaling("klant-1", "299.00", "test", "http://terug", "http://webhook")
    assert b["status"] == "open" and b["checkout_url"].endswith(b["id"])
    assert betaling.simuleer(b["id"], "paid")["status"] == "paid"
    assert betaling.haal_status(b["id"])["klant"] == "klant-1"
    with pytest.raises(ValueError):
        betaling.laad("../../etc/passwd")


def test_mollie_nog_niet_gekoppeld(monkeypatch):
    monkeypatch.setenv("MOLLIE_API_KEY", "test_x")
    with pytest.raises(NotImplementedError):
        betaling.maak_betaling("k", "1.00", "t", "u", "w")


# ------------------------------------------------------------------ app: betalen zonder WordPress

@pytest.fixture
def app_klant(monkeypatch, tmp_path):
    monkeypatch.delenv("MOLLIE_API_KEY", raising=False)
    monkeypatch.delenv("WP_APP_PASSWORD", raising=False)
    import app as app_mod
    monkeypatch.setattr(app_mod, "KLANTEN", tmp_path)
    monkeypatch.setattr(app_mod, "OUTPUT", tmp_path)
    monkeypatch.setattr(betaling, "BETALINGEN", tmp_path / "betalingen")
    monkeypatch.setattr(domeinen, "controleer", lambda d: {"domein": domeinen.normaliseer(d), "status": "vrij", "uitleg": "Nog vrij."})
    c = app_mod.app.test_client()
    r = c.post("/", data={"bedrijfsnaam": "Bakkerij Test", "sector": "Horeca", "omschrijving": "x", "doelgroep": "x",
                          "diensten": "brood", "actie": "Iets kopen", "stijl": "Strak en modern", "paginas": ["Home"],
                          "talen": ["Nederlands"], "email": "a@b.be", "ondernemingsnummer": "1",
                          "domeinnaam": "bakkerijtest.be"})
    kid = r.headers["Location"].split("/resultaat/")[1].split("?")[0]
    return app_mod, c, kid


def test_stroom_betalen_en_registratietaak(app_klant):
    app_mod, c, kid = app_klant
    assert app_mod.laad_status(kid)["gekozen_domein"] == "bakkerijtest.be"
    assert c.get(f"/resultaat/{kid}").status_code == 200
    link = c.post(f"/betaal/{kid}").headers["Location"]
    assert c.get(link).status_code == 200
    c.post(link, data={"uitkomst": "betaald"})
    c.post("/betaling/webhook", data={"id": link.rsplit("/", 1)[1]})  # dubbele webhook mag geen kwaad
    st = app_mod.laad_status(kid)
    assert st["status"] == "betaald" and st["betaling"]["status"] == "paid"
    assert st["registratie"]["status"] == "te_doen" and st["registratie"]["domein"] == "bakkerijtest.be"
    assert c.get(f"/resultaat/{kid}").status_code == 200
    c.post(f"/registratie/{kid}/klaar")
    assert app_mod.laad_status(kid)["registratie"]["status"] == "gedaan"


def test_mislukte_betaling(app_klant):
    app_mod, c, kid = app_klant
    link = c.post(f"/betaal/{kid}").headers["Location"]
    c.post(link, data={"uitkomst": "mislukt"})
    st = app_mod.laad_status(kid)
    assert st["status"] == "plan" and st["betaling"]["status"] == "failed" and "registratie" not in st


def test_bezet_domein_wordt_geweigerd(app_klant, monkeypatch):
    app_mod, c, kid = app_klant
    monkeypatch.setattr(domeinen, "controleer", lambda d: {"domein": d, "status": "bezet", "uitleg": "Bezet."})
    r = c.post(f"/domein/{kid}", data={"domein": "google.be"})
    assert "fout=" in r.headers["Location"]
    r = c.post(f"/domein/{kid}", data={"domein": "google.be", "eigen": "ja"})   # klant heeft het zelf al
    assert app_mod.laad_status(kid)["gekozen_domein"] == "google.be"


# ------------------------------------------------------------------ installer: vervangen in geserialiseerde data

@pytest.mark.skipif(not shutil.which("php"), reason="php niet geïnstalleerd")
def test_installer_vervangt_geserialiseerd():
    code = r"""
    define('S2G_TEST', 1);
    $_SERVER['REQUEST_METHOD'] = 'GET';
    ob_start(); require $argv[1]; ob_end_clean();
    $p = ['https://oud.site2go.be' => 'https://klant.be', 'https:\/\/oud.site2go.be' => 'https:\/\/klant.be'];
    $in = serialize(['url' => 'https://oud.site2go.be/x', 'n' => 5, 'diep' => [serialize(['a' => 'https://oud.site2go.be'])]]);
    echo json_encode([
      unserialize(s2g_vervang($in, $p)),
      s2g_vervang('{"u":"https:\/\/oud.site2go.be\/y"}', $p),
      s2g_vervang('b:0;', $p),
    ]);
    """
    uit = subprocess.run(["php", "-r", code, "--", str(BASIS / "wordpress-plugin/site2go/installer.php")],
                         capture_output=True, text=True, check=True).stdout
    arr, js, b0 = json.loads(uit[uit.index("["):])
    assert arr["url"] == "https://klant.be/x" and arr["n"] == 5
    assert "https://klant.be" in arr["diep"][0] and 's:16:"https://klant.be"' in arr["diep"][0]
    assert js == '{"u":"https:\\/\\/klant.be\\/y"}' and b0 == "b:0;"
