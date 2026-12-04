"""Tests voor afbeeldingen (uploads, stockfoto's, AI), zonder echte API's. Starten met:  python -m pytest tests"""
import base64
import io
import json
import sys
from pathlib import Path

import pytest
from PIL import Image

BASIS = Path(__file__).parent.parent
sys.path.insert(0, str(BASIS))

from machine import afbeeldingen as af  # noqa: E402
from machine import domeinen  # noqa: E402


def jpeg(b=800, h=600, exif=None) -> bytes:
    buf = io.BytesIO()
    im = Image.new("RGB", (b, h), "#c96")
    im.save(buf, "JPEG", exif=exif) if exif else im.save(buf, "JPEG")
    return buf.getvalue()


# ------------------------------------------------------------------ uploads

def test_goede_upload_wordt_schoon_bewaard(tmp_path):
    exif = Image.Exif()
    exif[0x8825] = {2: (51.0, 3.0, 0.0)}          # GPS-gegevens
    exif[0x010F] = "CameraMerk"
    data = jpeg(exif=exif) + b"<?php system($_GET['x']); ?>"   # verstopte code achteraan
    info = af.controleer_en_bewaar(data, "../../Foto van de zaak.JPG", tmp_path)
    opgeslagen = (tmp_path / info["bestand"]).read_bytes()
    assert info["oorspronkelijke_naam"] == "Foto van de zaak.JPG"
    assert info["bestand"].endswith(".jpg") and len(info["bestand"]) == 36
    assert b"<?php" not in opgeslagen and b"CameraMerk" not in opgeslagen
    assert not Image.open(io.BytesIO(opgeslagen)).getexif()
    assert info["sha256_origineel"] != info["sha256"]


@pytest.mark.parametrize("naam,data,fout", [
    ("virus.jpg", b"MZ\x90\x00" + b"\x00" * 5000, "geen echte"),
    ("tekening.svg", b"<svg onload='alert(1)'></svg>", "enkel JPG"),
    ("programma.exe", jpeg(), "enkel JPG"),
    ("foto.php", jpeg(), "enkel JPG"),
    ("leeg.png", b"", "leeg"),
    ("klein.jpg", jpeg(100, 100), "te klein"),
    ("kapot.jpg", jpeg()[:200], "beschadigd"),
])
def test_slechte_uploads_worden_geweigerd(tmp_path, naam, data, fout):
    with pytest.raises(af.BeeldFout, match=fout):
        af.controleer_en_bewaar(data, naam, tmp_path)
    assert not list(tmp_path.iterdir())


def test_te_groot(tmp_path, monkeypatch):
    monkeypatch.setattr(af, "MAX_BYTES", 1000)
    with pytest.raises(af.BeeldFout, match="te groot"):
        af.controleer_en_bewaar(jpeg(), "a.jpg", tmp_path)


def test_gif_en_animatie_geweigerd(tmp_path):
    buf = io.BytesIO()
    Image.new("RGB", (300, 300)).save(buf, "GIF")
    with pytest.raises(af.BeeldFout):
        af.controleer_en_bewaar(buf.getvalue(), "a.gif", tmp_path)
    buf = io.BytesIO()
    beelden = [Image.new("RGB", (300, 300), c) for c in ("red", "blue")]
    beelden[0].save(buf, "WEBP", save_all=True, append_images=beelden[1:])
    with pytest.raises(af.BeeldFout, match="bewegende"):
        af.controleer_en_bewaar(buf.getvalue(), "a.webp", tmp_path)


def test_verklaring_bewaart_bewijs(tmp_path):
    info = af.controleer_en_bewaar(jpeg(), "zaak.jpg", tmp_path)
    v = af.maak_verklaring("  Jan Peeters ", [info], "1.2.3.4", "Firefox")
    assert v["ondertekenaar"] == "Jan Peeters" and v["tekst"] == af.VERKLARING_TEKST and v["tijdstip"]
    assert v["bestanden"] == [{"naam": "zaak.jpg", "sha256": info["sha256_origineel"], "opgeslagen_als": info["bestand"]}]


# ------------------------------------------------------------------ stockfoto's

class Antwoord:
    def __init__(self, data=None, content=b"", status=200):
        self._data, self.content, self.status_code = data, content, status

    def json(self):
        return self._data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise af.requests.HTTPError(str(self.status_code))


PIXABAY = {"hits": [
    {"id": 1, "pageURL": "https://pixabay.com/photos/brood-1/", "webformatURL": "https://cdn/p1_640.jpg",
     "largeImageURL": "https://cdn/p1_1280.jpg", "user": "bakker", "user_id": 9, "tags": "bread, bakery, wheat"},
    {"id": 2, "pageURL": "https://pixabay.com/photos/x-2/", "webformatURL": "w", "largeImageURL": "l",
     "user": "u", "user_id": 3, "tags": "woman, bread, kitchen"},
]}
PEXELS = {"photos": [
    {"id": 10, "url": "https://www.pexels.com/photo/10/", "photographer": "Ann", "photographer_url": "https://www.pexels.com/@ann",
     "alt": "Fresh loaves on a wooden table", "src": {"medium": "https://img/10m.jpg", "large2x": "https://img/10l.jpg"}},
    {"id": 11, "url": "u", "photographer": "B", "photographer_url": "u", "alt": "Man holding Nike logo shirt",
     "src": {"medium": "m", "large2x": "l"}},
]}
UNSPLASH = {"results": [
    {"id": "abc", "alt_description": "croissants in a basket", "description": None,
     "urls": {"small": "https://images.unsplash.com/abc?ixid=1&w=400", "regular": "https://images.unsplash.com/abc?ixid=1&w=1080"},
     "links": {"html": "https://unsplash.com/photos/abc", "download_location": "https://api.unsplash.com/photos/abc/download?ixid=1"},
     "user": {"name": "Cee", "links": {"html": "https://unsplash.com/@cee"}}},
    {"id": "plus1", "premium": True, "alt_description": "bread", "urls": {"small": "s", "regular": "r"},
     "links": {"html": "h", "download_location": "d"}, "user": {"name": "P", "links": {"html": "h"}}},
]}


@pytest.fixture
def nep_api(monkeypatch):
    for k in ("PIXABAY_API_KEY", "PEXELS_API_KEY", "UNSPLASH_ACCESS_KEY"):
        monkeypatch.setenv(k, "sleutel-" + k)
    oproepen = []

    def get(url, **kw):
        oproepen.append((url, kw))
        if "pixabay.com/api" in url:
            return Antwoord(PIXABAY)
        if "api.pexels.com" in url:
            return Antwoord(PEXELS)
        if "search/photos" in url:
            return Antwoord(UNSPLASH)
        if "download" in url:
            return Antwoord({"url": "x"})
        return Antwoord(content=jpeg(1280, 853))
    monkeypatch.setattr(af.requests, "get", get)
    return oproepen


def test_zoek_stock_filtert_en_bewaart_24u(nep_api, tmp_path):
    k, meldingen = af.zoek_stock(["brood"], tmp_path)
    assert meldingen == []
    assert {(x["bron"], x["bron_id"]) for x in k} == {("pixabay", "1"), ("pexels", "10"), ("unsplash", "abc")}
    pix = next(x for x in k if x["bron"] == "pixabay")
    assert pix["licentie_url"] == "https://pixabay.com/service/license-summary/"
    assert pix["auteur_url"] == "https://pixabay.com/users/bakker-9/"
    uns = next(x for x in k if x["bron"] == "unsplash")
    assert "utm_source=site2go" in uns["auteur_url"] and uns["hotlink"]
    # Pixabay: veilig zoeken; Unsplash: strengste inhoudsfilter; sleutels in een header waar het kan
    pix_kw = next(kw for u, kw in nep_api if "pixabay" in u)
    assert pix_kw["params"]["safesearch"] == "true" and pix_kw["params"]["image_type"] == "photo"
    assert next(kw for u, kw in nep_api if "unsplash" in u)["params"]["content_filter"] == "high"
    n = len(nep_api)
    af.zoek_stock(["brood"], tmp_path)
    assert len(nep_api) == n          # tweede keer uit de cache
    alles, _ = af.zoek_stock(["brood"], tmp_path, veilig=False)
    assert len(alles) == 5            # zonder filter wel de mensen/merken, nooit Unsplash+


def test_zonder_sleutels(monkeypatch, tmp_path):
    for k in ("PIXABAY_API_KEY", "PEXELS_API_KEY", "UNSPLASH_ACCESS_KEY"):
        monkeypatch.delenv(k, raising=False)
    k, meldingen = af.zoek_stock(["brood"], tmp_path)
    assert k == [] and "sleutel" in meldingen[0]


def test_kies_pexels_downloadt_unsplash_hotlinkt(nep_api, tmp_path):
    k, _ = af.zoek_stock(["brood"], tmp_path / "cache")
    pex = af.kies_stock(next(x for x in k if x["bron"] == "pexels"), tmp_path)
    assert (tmp_path / pex["bestand"]).exists() and pex["auteur"] == "Ann" and pex["licentie"] == "Pexels-licentie"
    uns = af.kies_stock(next(x for x in k if x["bron"] == "unsplash"), tmp_path)
    assert uns["hotlink"] and "ixid" in uns["url"] and "bestand" not in uns
    assert any("photos/abc/download" in u for u, _ in nep_api)       # download gemeld bij Unsplash
    assert "Cee" in af.credit_html(uns) and "Unsplash" in af.credit_html(uns)


def test_zoektermen():
    t = af.zoektermen({"sector": "Horeca", "diensten": "- Brood\nTaarten\n\nKoffie\nIjs"})
    assert t[:3] == ["Brood", "Taarten", "Koffie"] and "restaurant interior" in t and len(t) <= 5


# ------------------------------------------------------------------ AI-beelden

def test_ai_stub_zonder_sleutel(monkeypatch, tmp_path):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    b = af.genereer_ai(af.ai_prompt({"bedrijfsnaam": "Bakkerij X"}, "verse broden"), tmp_path, "k1")
    assert b["stub"] and (tmp_path / b["bestand"]).exists() and b["bron"] == "ai"


def test_ai_met_sleutel(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.delenv("OPENAI_BEELD_MODEL", raising=False)
    gestuurd = {}

    def post(url, json=None, headers=None, **kw):
        gestuurd.update(url=url, json=json, headers=headers)
        return Antwoord({"data": [{"b64_json": base64.b64encode(jpeg(1536, 1024)).decode()}]})
    monkeypatch.setattr(af.requests, "post", post)
    prompt = af.ai_prompt({"bedrijfsnaam": "Bakkerij X", "email": "jan@x.be"}, "verse broden")
    b = af.genereer_ai(prompt, tmp_path, "20261204-bakkerij-x")
    assert gestuurd["url"] == "https://api.openai.com/v1/images/generations"
    assert gestuurd["json"]["model"] == "gpt-image-2.6-flare" and gestuurd["json"]["size"] == "1536x1024"
    assert "bakkerij" not in gestuurd["json"]["safety_identifier"] and "jan@x.be" not in prompt
    assert "Zonder tekst" in prompt and b["ai"]["prompt"] == prompt and not b.get("stub")
    assert (tmp_path / b["bestand"]).exists()


def test_ai_fout_leesbaar(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setattr(af.requests, "post", lambda *a, **k: Antwoord({"error": {"message": "safety system"}}, status=400))
    with pytest.raises(af.BeeldFout, match="safety system"):
        af.genereer_ai("x", tmp_path, "k")


# ------------------------------------------------------------------ WordPress-mediabibliotheek

def test_upload_media_naar_wordpress(monkeypatch, tmp_path):
    from machine import wordpress
    info = af.controleer_en_bewaar(jpeg(), "zaak.jpg", tmp_path)
    beelden = [af.upload_record(info, "v1"),
               {"id": "u1", "bron": "unsplash", "hotlink": True, "url": "https://images.unsplash.com/a?ixid=1",
                "auteur": "Cee", "auteur_url": "https://unsplash.com/@cee", "bron_url": "https://unsplash.com/photos/a",
                "licentie": "Unsplash-licentie", "licentie_url": "https://unsplash.com/license", "alt": "x"}]
    posts = []

    def post(url, **kw):
        posts.append((url, kw))
        return Antwoord({"id": 77, "source_url": "https://proef.site2go.be/wp-content/uploads/a.jpg"})
    monkeypatch.setattr(wordpress.requests, "post", post)
    wordpress.upload_media(beelden, tmp_path, url="https://proef.site2go.be", gebruiker="u", wachtwoord="p")
    assert len(posts) == 2                                   # 1 upload + 1 keer gegevens; Unsplash niet geüpload
    assert posts[0][0].endswith("/wp/v2/media") and posts[0][1]["headers"]["Content-Type"] == "image/jpeg"
    assert "Rechtenverklaring v1" in posts[1][1]["json"]["description"]
    assert beelden[0]["wp_media_id"] == 77 and "wp_media_id" not in beelden[1]
    wordpress.upload_media(beelden, tmp_path, url="https://proef.site2go.be", gebruiker="u", wachtwoord="p")
    assert len(posts) == 2                                   # geen dubbele upload
    html = wordpress._pagina_html(__import__("machine.agent", fromlist=["x"]).demo_siteplan(
        {"bedrijfsnaam": "X", "paginas": ["Home"]}).paginas[0], beelden)
    assert "wp-image-77" in html and "wp:gallery" in html and "unsplash.com/@cee" in html


# ------------------------------------------------------------------ app

@pytest.fixture
def app_c(monkeypatch, tmp_path):
    monkeypatch.delenv("WP_APP_PASSWORD", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    for k in ("PIXABAY_API_KEY", "PEXELS_API_KEY", "UNSPLASH_ACCESS_KEY"):
        monkeypatch.delenv(k, raising=False)
    import app as app_mod
    (tmp_path / "klanten").mkdir()
    monkeypatch.setattr(app_mod, "KLANTEN", tmp_path / "klanten")
    monkeypatch.setattr(app_mod, "OUTPUT", tmp_path)
    monkeypatch.setattr(domeinen, "controleer", lambda d: {"domein": d, "status": "vrij", "uitleg": ""})
    return app_mod, app_mod.app.test_client()


INTAKE = {"bedrijfsnaam": "Bakkerij Test", "sector": "Horeca", "omschrijving": "x", "doelgroep": "x",
          "diensten": "brood", "actie": "Iets kopen", "stijl": "Strak en modern", "paginas": ["Home", "Contact"],
          "talen": ["Nederlands"], "email": "a@b.be", "ondernemingsnummer": "1"}


def test_intake_upload_zonder_verklaring_geweigerd(app_c):
    app_mod, c = app_c
    r = c.post("/", data=INTAKE | {"beelden": [(io.BytesIO(jpeg()), "zaak.jpg")]}, content_type="multipart/form-data")
    assert r.status_code == 400 and "verklaring" in r.get_data(as_text=True)
    assert not list(app_mod.KLANTEN.glob("*.json"))


def test_intake_upload_met_verklaring(app_c):
    app_mod, c = app_c
    r = c.post("/", data=INTAKE | {"beelden": [(io.BytesIO(jpeg()), "zaak.jpg"), (io.BytesIO(b"MZ" * 100), "virus.jpg")],
                                   "verklaring": "ja", "verklaring_naam": "Jan Peeters"},
               content_type="multipart/form-data")
    kid = r.headers["Location"].split("/resultaat/")[1].split("?")[0]
    bd = app_mod.laad_beelden(kid)
    assert len(bd["beelden"]) == 1 and bd["beelden"][0]["oorspronkelijke_naam"] == "zaak.jpg"
    assert bd["verklaringen"][0]["ondertekenaar"] == "Jan Peeters"
    assert bd["beelden"][0]["verklaring_id"] == bd["verklaringen"][0]["id"]
    pagina = c.get(f"/beelden/{kid}").get_data(as_text=True)
    assert "virus.jpg" in pagina                              # fout wordt één keer getoond
    assert "virus.jpg" not in c.get(f"/beelden/{kid}").get_data(as_text=True)
    beeld = bd["beelden"][0]["bestand"]
    assert c.get(f"/beeld/{kid}/{beeld}").status_code == 200
    assert c.get(f"/beeld/{kid}/..%2F..%2F{kid}.json").status_code == 404
    assert beeld in c.get(f"/voorbeeld/{kid}").get_data(as_text=True)
    # AI-testbeeld erbij, bovenaan zetten, weghalen
    c.post(f"/beelden/{kid}/ai", data={"wens": "verse broden op een toonbank"})
    bd = app_mod.laad_beelden(kid)
    assert [b["bron"] for b in bd["beelden"]] == ["upload", "ai"]
    c.post(f"/beelden/{kid}/{bd['beelden'][1]['id']}/eerst")
    assert app_mod.laad_beelden(kid)["beelden"][0]["bron"] == "ai"
    c.post(f"/beelden/{kid}/{bd['beelden'][1]['id']}/weg")
    bd = app_mod.laad_beelden(kid)
    assert len(bd["beelden"]) == 1 and len(bd["verwijderd"]) == 1   # bewijs blijft bewaard


def test_kies_enkel_uit_eigen_voorstellen(app_c):
    app_mod, c = app_c
    kid = c.post("/", data=INTAKE).headers["Location"].split("/resultaat/")[1].split("?")[0]
    r = c.post(f"/beelden/{kid}/kies", data={"bron": "pexels", "bron_id": "999"})
    assert "fout=" in r.headers["Location"] and app_mod.laad_beelden(kid)["beelden"] == []
    assert c.get(f"/resultaat/{kid}").status_code == 200


def test_beeldenpagina_met_stockvoorstellen(app_c, monkeypatch, nep_api):
    app_mod, c = app_c
    monkeypatch.setattr(app_mod, "KLANTEN", app_mod.KLANTEN)
    kid = c.post("/", data=INTAKE).headers["Location"].split("/resultaat/")[1].split("?")[0]
    pagina = c.get(f"/beelden/{kid}").get_data(as_text=True)          # zoekt meteen op basis van de intake
    assert "Pixabay, Pexels, Unsplash" in pagina and "bakker" in pagina and "Ann" in pagina
    assert app_mod.laad_beelden(kid)["zoektermen"][0] == "brood"
    r = c.post(f"/beelden/{kid}/kies", data={"bron": "pexels", "bron_id": "10"})
    assert "melding=" in r.headers["Location"]
    b = app_mod.laad_beelden(kid)["beelden"][0]
    assert b["auteur"] == "Ann" and b["bron_url"] == "https://www.pexels.com/photo/10/"
    c.post(f"/beelden/{kid}/zoek", data={"term": "taart"})
    assert app_mod.laad_beelden(kid)["zoektermen"] == ["taart"]
