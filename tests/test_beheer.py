import importlib

import pytest


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("BEHEER_GEBRUIKER", "beheer")
    monkeypatch.setenv("BEHEER_WACHTWOORD", "een-lang-test-wachtwoord")
    import app as appmod
    from machine import beheer
    beheer._fout.clear(); beheer._intakes.clear()
    appmod.app.config["TESTING"] = True
    return appmod.app.test_client()


def test_intake_is_publiek(client):
    assert client.get("/").status_code == 200
    assert b"Alle klanten" not in client.get("/").data


def test_beheer_vraagt_inlog(client):
    r = client.get("/klanten")
    assert r.status_code == 302 and "/login" in r.headers["Location"]
    assert client.post("/onderhoud").status_code == 403
    assert client.post("/export/x").status_code == 403


def test_inloggen(client):
    assert client.post("/login", data={"gebruiker": "beheer", "wachtwoord": "fout"}).status_code == 401
    r = client.post("/login", data={"gebruiker": "beheer", "wachtwoord": "een-lang-test-wachtwoord", "volgende": "/klanten"})
    assert r.status_code == 302 and r.headers["Location"].endswith("/klanten")
    assert client.get("/klanten").status_code == 200
    client.post("/logout")
    assert client.get("/klanten").status_code == 302


def test_blokkeert_na_te_veel_pogingen(client):
    for _ in range(5):
        client.post("/login", data={"gebruiker": "beheer", "wachtwoord": "fout"})
    r = client.post("/login", data={"gebruiker": "beheer", "wachtwoord": "een-lang-test-wachtwoord"})
    assert r.status_code == 401 and "Te veel".encode() in r.data


def test_geen_open_redirect(client):
    r = client.post("/login", data={"gebruiker": "beheer", "wachtwoord": "een-lang-test-wachtwoord",
                                    "volgende": "//kwaad.example"})
    assert r.headers["Location"].endswith("/klanten")
