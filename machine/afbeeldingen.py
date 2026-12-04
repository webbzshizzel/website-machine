"""Afbeeldingen voor de klantsite, op drie manieren:

1. Eigen afbeeldingen uploaden, met een verplichte verklaring dat de klant ze mag gebruiken.
2. Gratis stockfoto's van Pixabay, Pexels of Unsplash (officiële API's), voorgesteld op basis van de intake.
3. Een AI-beeld via de OpenAI-afbeeldings-API (zonder sleutel: een testbeeld, zodat je lokaal kan testen).

Per afbeelding bewaren we een record (dict) met bron, auteur, licentie en link. Dat record komt in
data/klanten/<klant>.beelden.json en gaat mee naar WordPress (bijschrift + beschrijving van het mediabestand).

Sleutels staan in .env (nooit in de code): PIXABAY_API_KEY, PEXELS_API_KEY, UNSPLASH_ACCESS_KEY, OPENAI_API_KEY.
Licenties en regels: zie AFBEELDINGEN.md.
"""
import base64
import hashlib
import io
import json
import os
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageOps, UnidentifiedImageError

APP_NAAM = "site2go"          # voor de UTM-links die Unsplash vraagt
TIMEOUT = 30


class BeeldFout(ValueError):
    """Een fout die we de klant gewoon mogen tonen."""


def nu() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ================================================================ 1. uploads

MAX_BYTES = 10 * 1024 * 1024          # 10 MB per bestand
MAX_BESTANDEN = 20
MAX_PIXELS = 40_000_000               # ± 8000 x 5000; beschermt tegen "decompressie-bommen"
MIN_ZIJDE = 200
# Enkel gewone foto-formaten. Geen SVG (kan scripts bevatten), geen GIF/TIFF/HEIC, geen PDF.
TOEGESTAAN = {"JPEG": (".jpg", "image/jpeg"), "PNG": (".png", "image/png"), "WEBP": (".webp", "image/webp")}
EXTENSIES = {".jpg", ".jpeg", ".png", ".webp"}
MAGIC = (b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")   # + RIFF....WEBP, apart nagekeken

VERKLARING_VERSIE = "2026-12-04"
VERKLARING_TEKST = (
    "Ik verklaar dat ik (of de onderneming die ik vertegenwoordig) de auteursrechten heb op de afbeeldingen "
    "die ik hier opstuur, of de uitdrukkelijke toestemming van de rechthebbende om ze te gebruiken op mijn "
    "website. Herkenbare personen op deze afbeeldingen hebben toestemming gegeven voor dat gebruik, en er "
    "staan geen logo's of merken van anderen op waarvoor ik geen toestemming heb. Ik vrijwaar Site2go voor "
    "aanspraken van derden over deze afbeeldingen."
)


def veilige_naam(naam: str) -> str:
    """Oorspronkelijke bestandsnaam, enkel om te tonen en als bewijs (nooit gebruikt als pad)."""
    naam = os.path.basename((naam or "").replace("\\", "/"))
    return re.sub(r"[^\w.\- ()]+", "_", naam)[:120] or "afbeelding"


def _schrijf_beeld(im: Image.Image, formaat: str, doelmap: Path) -> tuple[str, bytes]:
    """Slaat een afbeelding opnieuw op (zonder EXIF/GPS of verborgen extra data). Geeft (bestandsnaam, bytes)."""
    ext, _ = TOEGESTAAN[formaat]
    if formaat == "JPEG" and im.mode not in ("RGB", "L"):
        im = im.convert("RGB")
    elif im.mode not in ("RGB", "RGBA", "L", "LA"):
        im = im.convert("RGBA" if "transparency" in im.info or im.mode in ("P", "PA") else "RGB")
    buf = io.BytesIO()
    opties = {"JPEG": {"quality": 88, "optimize": True}, "PNG": {"optimize": True}, "WEBP": {"quality": 88}}[formaat]
    im.save(buf, formaat, **opties)
    data = buf.getvalue()
    doelmap.mkdir(parents=True, exist_ok=True)
    naam = uuid.uuid4().hex + ext
    (doelmap / naam).write_bytes(data)
    return naam, data


def controleer_en_bewaar(data: bytes, oorspronkelijke_naam: str, doelmap: Path) -> dict:
    """Controleert een geüploade afbeelding en bewaart een schone kopie in `doelmap`.

    Weigert: lege of te grote bestanden, andere extensies, bestanden die geen echte JPEG/PNG/WebP zijn
    (bv. een .exe met de naam foto.jpg), animaties, te kleine en te grote beelden.
    De afbeelding wordt opnieuw opgeslagen: zo verdwijnt alles wat er stiekem aan vastgeplakt is, en ook
    EXIF-gegevens zoals de GPS-locatie.
    """
    naam = veilige_naam(oorspronkelijke_naam)
    if not data:
        raise BeeldFout(f"{naam}: het bestand is leeg.")
    if len(data) > MAX_BYTES:
        raise BeeldFout(f"{naam}: te groot ({len(data) / 1048576:.1f} MB). Maximaal {MAX_BYTES // 1048576} MB.")
    if Path(naam.lower()).suffix not in EXTENSIES:
        raise BeeldFout(f"{naam}: enkel JPG, PNG of WebP is toegestaan.")
    webp = data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    if not (data.startswith(MAGIC) or webp):
        raise BeeldFout(f"{naam}: dit is geen echte JPG-, PNG- of WebP-afbeelding.")
    try:
        with Image.open(io.BytesIO(data)) as im:
            formaat, (b, h) = im.format, im.size
            if formaat not in TOEGESTAAN:
                raise BeeldFout(f"{naam}: formaat {formaat} is niet toegestaan.")
            if b * h > MAX_PIXELS:
                raise BeeldFout(f"{naam}: te veel pixels ({b}x{h}).")
            if getattr(im, "is_animated", False):
                raise BeeldFout(f"{naam}: bewegende afbeeldingen zijn niet toegestaan.")
            im.verify()
        with Image.open(io.BytesIO(data)) as im:
            im.load()
            im = ImageOps.exif_transpose(im)
    except BeeldFout:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError) as e:
        raise BeeldFout(f"{naam}: de afbeelding is beschadigd of onleesbaar.") from e
    if min(im.size) < MIN_ZIJDE:
        raise BeeldFout(f"{naam}: te klein ({im.size[0]}x{im.size[1]}). Minstens {MIN_ZIJDE} pixels breed en hoog.")
    bestand, schoon = _schrijf_beeld(im, formaat, doelmap)
    return {"bestand": bestand, "mime": TOEGESTAAN[formaat][1], "breedte": im.size[0], "hoogte": im.size[1],
            "oorspronkelijke_naam": naam, "sha256_origineel": hashlib.sha256(data).hexdigest(),
            "sha256": hashlib.sha256(schoon).hexdigest()}


def upload_record(info: dict, verklaring_id: str) -> dict:
    return info | {
        "id": uuid.uuid4().hex[:12], "bron": "upload", "auteur": None, "auteur_url": None, "bron_url": None,
        "licentie": "Eigen afbeelding van de klant (rechtenverklaring getekend)", "licentie_url": None,
        "verklaring_id": verklaring_id, "alt": Path(info["oorspronkelijke_naam"]).stem.replace("_", " "),
        "toegevoegd_op": nu(),
    }


def maak_verklaring(ondertekenaar: str, bestanden: list[dict], ip: str | None, browser: str | None) -> dict:
    """Bewijs van de rechtenverklaring: wie, wanneer, welke tekst, welke bestanden (naam + vingerafdruk)."""
    return {"id": uuid.uuid4().hex[:12], "versie": VERKLARING_VERSIE, "tekst": VERKLARING_TEKST,
            "ondertekenaar": ondertekenaar.strip()[:200], "aangevinkt": True, "tijdstip": nu(),
            "ip": ip, "browser": (browser or "")[:300],
            "bestanden": [{"naam": b["oorspronkelijke_naam"], "sha256": b["sha256_origineel"],
                           "opgeslagen_als": b["bestand"]} for b in bestanden]}


# ================================================================ 2. stockfoto's

LICENTIES = {
    "pixabay": ("Pixabay Content License", "https://pixabay.com/service/license-summary/"),
    "pexels": ("Pexels-licentie", "https://www.pexels.com/license/"),
    "unsplash": ("Unsplash-licentie", "https://unsplash.com/license"),
}
NAMEN = {"pixabay": "Pixabay", "pexels": "Pexels", "unsplash": "Unsplash"}

# Beelden met herkenbare personen of merken laten we standaard weg: geen van de drie sites heeft
# modeltoestemmingen (model releases), en merken/logo's mogen niet commercieel gebruikt worden.
# Dit is een filter op de beschrijving en de tags; het vangt veel, maar niet alles (zie AFBEELDINGEN.md).
RISICO = re.compile(r"\b(" + "|".join([
    "person", "persons", "people", "man", "men", "woman", "women", "girl", "girls", "boy", "boys", "child",
    "children", "kid", "kids", "baby", "babies", "teen", "teenager", "portrait", "face", "faces", "selfie",
    "model", "couple", "family", "crowd", "lady", "guy", "gentleman", "businessman", "businesswoman", "worker",
    "chef", "student", "bride", "groom", "celebrity", "human", "humans",
    "persoon", "personen", "mensen", "mens", "vrouw", "vrouwen", "mannen", "meisje", "jongen", "kind",
    "kinderen", "portret", "gezicht", "koppel", "gezin", "familie", "menigte",
    "logo", "logos", "brand", "brands", "trademark", "merk", "merken", "branding",
]) + r")\b", re.I)

SECTOR_ZOEKTERMEN = {
    "Horeca": ["restaurant interior", "fresh food table"],
    "Bouw & renovatie": ["house renovation", "construction tools"],
    "Gezondheid & welzijn": ["wellness spa", "healthy lifestyle"],
    "Kapper & beauty": ["hair salon interior", "beauty products"],
    "Advies & consultancy": ["modern office desk", "business meeting room"],
    "Retail / winkel": ["shop interior", "store shelves"],
    "Creatief": ["creative studio", "design workspace"],
}


def zoektermen(antwoorden: dict, extra: str = "") -> list[str]:
    """Zoektermen uit de intake: eigen zoekterm, de eerste diensten en de sector (in het Engels)."""
    termen = []
    if extra.strip():
        termen.append(extra.strip()[:100])
    for regel in (antwoorden.get("diensten") or "").splitlines():
        regel = regel.strip("-•* \t")
        if regel and len(termen) < 3:
            termen.append(regel[:60])
    termen += SECTOR_ZOEKTERMEN.get(antwoorden.get("sector", ""), ["small business", "workspace"])
    gezien, uniek = set(), []
    for t in termen:
        if t.lower() not in gezien:
            gezien.add(t.lower())
            uniek.append(t)
    return uniek[:5]


def actieve_bronnen() -> list[str]:
    sleutels = {"pixabay": "PIXABAY_API_KEY", "pexels": "PEXELS_API_KEY", "unsplash": "UNSPLASH_ACCESS_KEY"}
    return [b for b, k in sleutels.items() if os.environ.get(k)]


def _kandidaat(bron, bron_id, voorbeeld, beeld_url, auteur, auteur_url, pagina_url, alt, tags="", **extra) -> dict:
    licentie, licentie_url = LICENTIES[bron]
    return {"bron": bron, "bron_id": str(bron_id), "voorbeeld": voorbeeld, "beeld_url": beeld_url,
            "auteur": auteur or "onbekend", "auteur_url": auteur_url, "bron_url": pagina_url, "alt": alt or "",
            "tags": tags, "licentie": licentie, "licentie_url": licentie_url} | extra


def _utm(url: str) -> str:
    return f"{url}{'&' if '?' in url else '?'}utm_source={APP_NAAM}&utm_medium=referral" if url else url


def _pixabay(term: str) -> list[dict]:
    r = requests.get("https://pixabay.com/api/", timeout=TIMEOUT, params={
        "key": os.environ["PIXABAY_API_KEY"], "q": term[:100], "lang": "nl", "image_type": "photo",
        "orientation": "horizontal", "safesearch": "true", "per_page": 20, "min_width": 1200})
    r.raise_for_status()
    return [_kandidaat("pixabay", h["id"], h.get("webformatURL"), h.get("largeImageURL"), h.get("user"),
                       f"https://pixabay.com/users/{h.get('user')}-{h.get('user_id')}/", h.get("pageURL"),
                       h.get("tags", ""), h.get("tags", ""))
            for h in r.json().get("hits", [])]


def _pexels(term: str) -> list[dict]:
    r = requests.get("https://api.pexels.com/v1/search", timeout=TIMEOUT,
                     headers={"Authorization": os.environ["PEXELS_API_KEY"]},
                     params={"query": term, "orientation": "landscape", "size": "medium", "locale": "nl-NL",
                             "per_page": 20})
    r.raise_for_status()
    return [_kandidaat("pexels", p["id"], p["src"].get("medium"), p["src"].get("large2x"), p.get("photographer"),
                       p.get("photographer_url"), p.get("url"), p.get("alt", ""))
            for p in r.json().get("photos", [])]


def _unsplash(term: str) -> list[dict]:
    r = requests.get("https://api.unsplash.com/search/photos", timeout=TIMEOUT,
                     headers={"Authorization": f"Client-ID {os.environ['UNSPLASH_ACCESS_KEY']}",
                              "Accept-Version": "v1"},
                     params={"query": term, "orientation": "landscape", "content_filter": "high", "per_page": 20})
    r.raise_for_status()
    uit = []
    for p in r.json().get("results", []):
        if p.get("premium") or p.get("plus"):        # Unsplash+ valt onder een andere (betalende) licentie
            continue
        tags = " ".join(t.get("title", "") for t in p.get("tags") or [] if isinstance(t, dict))
        uit.append(_kandidaat(
            "unsplash", p["id"], p["urls"].get("small"), p["urls"].get("regular"), p["user"].get("name"),
            _utm(p["user"]["links"].get("html")), _utm(p["links"].get("html")),
            p.get("alt_description") or p.get("description") or "", f"{tags} {p.get('description') or ''}",
            download_location=p["links"].get("download_location"), hotlink=True))
    return uit


ZOEKERS = {"pixabay": _pixabay, "pexels": _pexels, "unsplash": _unsplash}


def is_veilig(k: dict) -> bool:
    return not RISICO.search(f"{k.get('alt', '')} {k.get('tags', '')}")


def zoek_stock(termen: list[str], cachemap: Path, per_bron: int = 6, veilig: bool = True) -> tuple[list[dict], list[str]]:
    """Zoekt bij alle bronnen met een sleutel. Geeft (kandidaten, meldingen) terug.

    Resultaten worden 24 uur bewaard (dat vraagt Pixabay, en het spaart de limieten van Pexels en Unsplash).
    """
    cachemap.mkdir(parents=True, exist_ok=True)
    kandidaten, meldingen, gezien = [], [], set()
    for bron in actieve_bronnen():
        gevonden = []
        for term in termen:
            sleutel = hashlib.sha256(f"{bron}|{term}".encode()).hexdigest()[:24]
            pad = cachemap / f"{sleutel}.json"
            if pad.exists() and time.time() - pad.stat().st_mtime < 86400:
                lijst = json.loads(pad.read_text(encoding="utf-8"))
            else:
                try:
                    lijst = ZOEKERS[bron](term)
                except (requests.RequestException, KeyError, ValueError) as e:
                    meldingen.append(f"{NAMEN[bron]} gaf een fout bij '{term}': {e}")
                    continue
                pad.write_text(json.dumps(lijst, ensure_ascii=False), encoding="utf-8")
            weg = 0
            for k in lijst:
                if (bron, k["bron_id"]) in gezien:
                    continue
                if veilig and not is_veilig(k):
                    weg += 1
                    continue
                gezien.add((bron, k["bron_id"]))
                gevonden.append(k | {"zoekterm": term})
            if len(gevonden) >= per_bron:
                break
        kandidaten += gevonden[:per_bron]
    if not actieve_bronnen():
        meldingen.append("Er is nog geen sleutel voor Pixabay, Pexels of Unsplash ingesteld (zie .env).")
    return kandidaten, meldingen


def kies_stock(k: dict, doelmap: Path) -> dict:
    """Maakt een record van een gekozen stockfoto.

    Pixabay en Pexels: we downloaden het beeld (Pixabay verbiedt blijvend hotlinken) en het gaat later in de
    WordPress-mediabibliotheek. Unsplash: hun API-regels eisen dat je hun beeld-URL gebruikt (hotlinken) en
    dat je een 'download' meldt; dat doen we hier.
    """
    record = {"id": uuid.uuid4().hex[:12], "bron": k["bron"], "bron_id": k["bron_id"], "auteur": k["auteur"],
              "auteur_url": k["auteur_url"], "bron_url": k["bron_url"], "licentie": k["licentie"],
              "licentie_url": k["licentie_url"], "alt": k.get("alt", "")[:200], "zoekterm": k.get("zoekterm"),
              "toegevoegd_op": nu()}
    if k["bron"] == "unsplash":
        if k.get("download_location"):
            requests.get(k["download_location"], timeout=TIMEOUT,
                         headers={"Authorization": f"Client-ID {os.environ['UNSPLASH_ACCESS_KEY']}"})
        return record | {"hotlink": True, "url": k["beeld_url"]}
    r = requests.get(k["beeld_url"], timeout=60)
    r.raise_for_status()
    naam = Path(k["beeld_url"].split("?")[0]).name or f"{k['bron']}.jpg"
    return record | controleer_en_bewaar(r.content, naam, doelmap)


# ================================================================ 3. AI-beelden (OpenAI)

OPENAI_URL = "https://api.openai.com/v1/images/generations"
# Nagekeken op 4/12/2026 in de API-referentie (developers.openai.com/api/reference/resources/images):
# gpt-image-2.6-flare is het snelle model, gpt-image-2.6-sunburst het nauwkeurigste. Aanpasbaar in .env.
OPENAI_MODEL = "gpt-image-2.6-flare"
OPENAI_VOORWAARDEN = "https://openai.com/policies/services-agreement/"


def ai_prompt(antwoorden: dict, wens: str) -> str:
    bedrijf = antwoorden.get("bedrijfsnaam") or "een klein bedrijf"
    delen = [f"Een professionele, natuurlijke foto voor de website van {bedrijf}"]
    if antwoorden.get("sector") and antwoorden["sector"] != "Andere":
        delen.append(f"(sector: {antwoorden['sector']})")
    if antwoorden.get("regio"):
        delen.append(f"in {antwoorden['regio']}")
    prompt = " ".join(delen) + f". Onderwerp: {wens.strip()[:600]}."
    if antwoorden.get("stijl"):
        prompt += f" Sfeer: {antwoorden['stijl'].lower()}."
    if antwoorden.get("kleuren"):
        prompt += f" Kleuraccenten: {antwoorden['kleuren'][:80]}."
    return prompt + (" Zonder tekst, letters, logo's of merknamen. Geen bestaande of bekende personen, geen "
                     "herkenbare gezichten. Niet in de stijl van een bestaande kunstenaar.")


def genereer_ai(prompt: str, doelmap: Path, klant_id: str) -> dict:
    """Maakt één AI-beeld. Zonder OPENAI_API_KEY: een testbeeld (stub), zodat de stroom lokaal werkt."""
    model = os.environ.get("OPENAI_BEELD_MODEL") or OPENAI_MODEL
    record = {"id": uuid.uuid4().hex[:12], "bron": "ai", "auteur": f"AI-beeld (OpenAI {model})", "auteur_url": None,
              "bron_url": None, "licentie": "Gemaakt met AI; volgens de voorwaarden van OpenAI is het beeld van ons",
              "licentie_url": OPENAI_VOORWAARDEN, "alt": prompt.split("Onderwerp: ")[-1].split(".")[0][:200],
              "ai": {"model": model, "prompt": prompt}, "toegevoegd_op": nu()}
    sleutel = os.environ.get("OPENAI_API_KEY")
    if not sleutel:
        im = Image.new("RGB", (1536, 1024), "#dfe6f3")
        d = ImageDraw.Draw(im)
        d.rectangle([40, 40, 1496, 984], outline="#2f5bea", width=8)
        d.text((80, 80), "TESTBEELD (geen OPENAI_API_KEY)\n\n" + "\n".join(
            prompt[i:i + 70] for i in range(0, min(len(prompt), 560), 70)), fill="#1f2430", font_size=34)
        bestand, data = _schrijf_beeld(im, "PNG", doelmap)
        return record | {"stub": True, "bestand": bestand, "mime": "image/png", "breedte": 1536, "hoogte": 1024,
                         "sha256": hashlib.sha256(data).hexdigest(), "auteur": "Testbeeld (stub)"}
    r = requests.post(OPENAI_URL, timeout=300, headers={"Authorization": f"Bearer {sleutel}"}, json={
        "model": model, "prompt": prompt, "n": 1, "size": "1536x1024", "quality": "medium",
        "output_format": "jpeg", "output_compression": 88,
        # Anonieme, vaste code per klant (OpenAI vraagt dit om misbruik op te sporen); geen naam of e-mail.
        "safety_identifier": hashlib.sha256(f"site2go:{klant_id}".encode()).hexdigest()[:64],
    })
    if r.status_code != 200:
        try:
            uitleg = r.json()["error"]["message"]
        except (ValueError, KeyError, TypeError):
            uitleg = r.text[:300]
        raise BeeldFout(f"OpenAI kon het beeld niet maken ({r.status_code}): {uitleg}")
    data = base64.b64decode(r.json()["data"][0]["b64_json"])
    return record | controleer_en_bewaar(data, "ai-beeld.jpg", doelmap)


# ================================================================ credits

def credit_tekst(b: dict) -> str:
    """Korte bronvermelding, bv. 'Foto: Jan Peeters via Pexels (Pexels-licentie)'."""
    if b["bron"] == "upload":
        return "Eigen beeld"
    if b["bron"] == "ai":
        return "Beeld gemaakt met AI (OpenAI)"
    return f"Foto: {b['auteur']} via {NAMEN[b['bron']]} ({b['licentie']})"


def credit_html(b: dict) -> str:
    """Bronvermelding met links. Unsplash vraagt: fotograaf + Unsplash, met link naar het profiel."""
    from html import escape
    if b["bron"] in NAMEN:
        auteur = escape(b["auteur"])
        if b.get("auteur_url"):
            auteur = f'<a href="{escape(b["auteur_url"])}" rel="nofollow">{auteur}</a>'
        site = escape(NAMEN[b["bron"]])
        if b.get("bron_url"):
            site = f'<a href="{escape(b["bron_url"])}" rel="nofollow">{site}</a>'
        lic = f'<a href="{escape(b["licentie_url"])}" rel="nofollow">{escape(b["licentie"])}</a>'
        return f"Foto: {auteur} via {site} ({lic})"
    return escape(credit_tekst(b))
