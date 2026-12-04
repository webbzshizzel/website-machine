"""Beveiligde opslag van briefings en offertes (SQLite + versleuteling).

- Alle inhoud (gesprek, kenmerken, contactgegevens, offerte) staat VERSLEUTELD in de database
  (Fernet: AES-128-CBC + HMAC-SHA256). Zonder de sleutel BRIEFING_SLEUTEL is ze onleesbaar.
- De link van de klant (token) staat er alleen als hash in, plus versleuteld voor het beheerscherm.
- Bewaartermijnen: zie opruimen(). Wat ouder is, wordt definitief gewist.
"""
import hashlib
import json
import logging
import os
import secrets
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

log = logging.getLogger("briefing")

# Bewaartermijnen in dagen (aan te passen in .env).
BEWAAR = {
    "onvolledig": int(os.environ.get("BEWAAR_ONVOLLEDIG_DAGEN", 30)),   # gesprek niet afgemaakt
    "offerte": int(os.environ.get("BEWAAR_OFFERTE_DAGEN", 180)),        # offerte niet aanvaard
    "akkoord": int(os.environ.get("BEWAAR_AKKOORD_DAGEN", 3650)),       # aanvaard: contract/boekhouding
}
STATUSSEN = {
    "gesprek": ("Gesprek bezig", "Conversation en cours"),
    "contact": ("Wacht op contactgegevens", "En attente des coordonnées"),
    "nazicht": ("Na te kijken door Site2go", "En cours de vérification"),
    "goedgekeurd": ("Offerte verstuurd", "Offre envoyée"),
    "akkoord": ("Akkoord van klant", "Acceptée par le client"),
}


def _datamap() -> Path:
    basis = Path(os.environ.get("SITE2GO_DATA") or Path(__file__).resolve().parent.parent / "data")
    pad = basis / "briefing"
    pad.mkdir(parents=True, exist_ok=True)
    return pad


def _sleutel() -> bytes:
    s = os.environ.get("BRIEFING_SLEUTEL")
    if s:
        return s.encode()
    # Geen sleutel in .env: maak er één op schijf (enkel voor lokaal testen).
    bestand = _datamap() / "briefing.sleutel"
    if not bestand.exists():
        bestand.write_bytes(Fernet.generate_key())
        bestand.chmod(0o600)
        log.warning("Geen BRIEFING_SLEUTEL in .env: sleutel aangemaakt in %s. Zet voor online gebruik een eigen sleutel in .env.", bestand)
    return bestand.read_bytes().strip()


def nu() -> datetime:
    return datetime.now(timezone.utc)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Opslag:
    def __init__(self, pad: Path | None = None, sleutel: bytes | None = None):
        self.pad = Path(pad or _datamap() / "briefing.db")
        self.f = Fernet(sleutel or _sleutel())
        self.lock = threading.Lock()
        self._laatst_opgeruimd = None
        with self._db() as db:
            db.execute("""create table if not exists briefing (
                id text primary key, token_hash text unique not null, token_enc blob not null,
                taal text not null, status text not null, aangemaakt text not null, bijgewerkt text not null,
                data_enc blob not null)""")
            db.execute("create index if not exists idx_status on briefing(status, bijgewerkt)")
        try:
            self.pad.chmod(0o600)
        except OSError:
            pass

    def _db(self):
        db = sqlite3.connect(self.pad, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("pragma secure_delete=on")  # gewiste gegevens worden overschreven
        return db

    def _versleutel(self, data: dict) -> bytes:
        return self.f.encrypt(json.dumps(data, ensure_ascii=False).encode())

    def _ontsleutel(self, blob: bytes) -> dict:
        try:
            return json.loads(self.f.decrypt(blob))
        except InvalidToken:
            raise RuntimeError("Kan briefing niet ontsleutelen: verkeerde BRIEFING_SLEUTEL?")

    def _rij(self, r) -> dict:
        return {"id": r["id"], "taal": r["taal"], "status": r["status"], "aangemaakt": r["aangemaakt"],
                "bijgewerkt": r["bijgewerkt"], "token": self.f.decrypt(r["token_enc"]).decode(),
                "data": self._ontsleutel(r["data_enc"])}

    def nieuw(self, taal: str, data: dict) -> tuple[str, str]:
        """Maakt een briefing. Geeft (id, token) terug; het token is de geheime link van de klant."""
        token = secrets.token_urlsafe(32)
        bid = secrets.token_hex(8)
        t = nu().isoformat(timespec="seconds")
        with self.lock, self._db() as db:
            db.execute("insert into briefing values (?,?,?,?,?,?,?,?)",
                       (bid, hash_token(token), self.f.encrypt(token.encode()), taal, "gesprek", t, t, self._versleutel(data)))
        return bid, token

    def via_token(self, token: str) -> dict | None:
        if not token or len(token) > 100:
            return None
        with self._db() as db:
            r = db.execute("select * from briefing where token_hash=?", (hash_token(token),)).fetchone()
        return self._rij(r) if r else None

    def via_id(self, bid: str) -> dict | None:
        with self._db() as db:
            r = db.execute("select * from briefing where id=?", (bid,)).fetchone()
        return self._rij(r) if r else None

    def bewaar(self, bid: str, data: dict, status: str | None = None):
        with self.lock, self._db() as db:
            if status:
                db.execute("update briefing set data_enc=?, status=?, bijgewerkt=? where id=?",
                           (self._versleutel(data), status, nu().isoformat(timespec="seconds"), bid))
            else:
                db.execute("update briefing set data_enc=?, bijgewerkt=? where id=?",
                           (self._versleutel(data), nu().isoformat(timespec="seconds"), bid))

    def alle(self) -> list[dict]:
        with self._db() as db:
            rijen = db.execute("select * from briefing order by aangemaakt desc").fetchall()
        return [self._rij(r) for r in rijen]

    def verwijder(self, bid: str):
        with self.lock, self._db() as db:
            db.execute("delete from briefing where id=?", (bid,))

    def opruimen(self, forceer: bool = False) -> int:
        """Wis briefings waarvan de bewaartermijn voorbij is. Hooguit één keer per uur, tenzij forceer."""
        if not forceer and self._laatst_opgeruimd and nu() - self._laatst_opgeruimd < timedelta(hours=1):
            return 0
        self._laatst_opgeruimd = nu()
        grens = {k: (nu() - timedelta(days=d)).isoformat(timespec="seconds") for k, d in BEWAAR.items()}
        with self.lock, self._db() as db:
            n = db.execute("delete from briefing where status in ('gesprek','contact') and bijgewerkt < ?", (grens["onvolledig"],)).rowcount
            n += db.execute("delete from briefing where status in ('nazicht','goedgekeurd') and bijgewerkt < ?", (grens["offerte"],)).rowcount
            n += db.execute("delete from briefing where status = 'akkoord' and bijgewerkt < ?", (grens["akkoord"],)).rowcount
        if n:
            with self._db() as db:
                db.execute("vacuum")
            log.info("Opgeruimd: %s briefing(s) na bewaartermijn gewist.", n)
        return n
