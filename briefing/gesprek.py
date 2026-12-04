"""Het briefinggesprek: één antwoord van de klant verwerken en de volgende vraag bepalen.

Hier zitten de harde grenzen, los van wat de AI doet:
- maximaal MAX_BEURTEN vragen en MAX_TEKENS tekens per antwoord;
- maximaal MAX_TOKENS AI-tokens per briefing (kostenlimiet);
- e-mailadressen, telefoonnummers, rekeningnummers en rijksregisternummers worden uit
  het antwoord gehaald voor het naar de AI gaat of bewaard wordt (dataminimalisatie);
- de briefing is pas klaar als alle nodige kenmerken gekend zijn (of de vragen op zijn).
"""
import logging
import os
import re
from datetime import datetime, timezone

from .kenmerken import Kenmerken, nodige_velden
from .llm import Context, NagebootsteLLM, Resultaat, VRAGEN, samenvatting

log = logging.getLogger("briefing")

MAX_BEURTEN = int(os.environ.get("BRIEFING_MAX_VRAGEN", 18))
MAX_TEKENS = 600
MAX_TOKENS = int(os.environ.get("BRIEFING_MAX_TOKENS", 60000))

WEG = {"nl": "[verwijderd]", "fr": "[supprimé]"}
PATRONEN = [
    re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+"),                                    # e-mail
    re.compile(r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){2,7}(?:\s?[A-Z0-9]{1,4})?\b", re.I),  # IBAN
    re.compile(r"\b\d{2}[.\s]?\d{2}[.\s]?\d{2}[-\s]?\d{3}[.\s]?\d{2}\b"),           # rijksregisternummer
    re.compile(r"(?<!\w)(?:\+|00)?(?:32|31|33)?[\s/.-]?\(?0?\d{1,3}\)?(?:[\s/.-]?\d{2,3}){3,4}(?!\w)"),  # telefoon
]


def schoon(tekst: str, taal: str = "nl") -> str:
    """Knip af, haal stuurtekens weg en vervang persoonsgegevens door [verwijderd]."""
    tekst = "".join(c for c in (tekst or "") if c.isprintable() or c in "\n\t")[:MAX_TEKENS].strip()
    for p in PATRONEN:
        tekst = p.sub(WEG[taal], tekst)
    return tekst


def nu() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def begin(taal: str) -> dict:
    """De gegevens van een nieuwe briefing, met de eerste vraag (altijd dezelfde, zonder AI)."""
    vraag, knoppen = VRAGEN["bedrijfstype"][taal]
    welkom = {"nl": "Hallo! Ik stel je een paar korte vragen over je website. Het duurt ongeveer 5 minuten.",
              "fr": "Bonjour ! Je vais vous poser quelques questions sur votre site. Cela prend environ 5 minutes."}[taal]
    return {
        "berichten": [{"rol": "ai", "tekst": welkom, "t": nu()}, {"rol": "ai", "tekst": vraag, "t": nu()}],
        "kenmerken": Kenmerken().model_dump(), "laatste_veld": "bedrijfstype", "gevraagd": ["bedrijfstype"],
        "snelle_antwoorden": knoppen, "samenvatting": "", "beurten": 0, "tokens": 0, "bron": [],
    }


def samenvoegen(oud: Kenmerken, nieuw: Kenmerken) -> Kenmerken:
    """Nieuwe waarden van de AI overnemen, maar gekende waarden niet laten wissen."""
    data = oud.model_dump()
    for sleutel, waarde in nieuw.model_dump().items():
        if waarde not in (None, [], ""):
            data[sleutel] = waarde
    return Kenmerken.model_validate(data)


def verwerk_antwoord(data: dict, taal: str, antwoord: str, llm) -> dict:
    """Verwerk één antwoord. Geeft de bijgewerkte data terug; data['klaar'] zegt of het gesprek af is."""
    tekst = schoon(antwoord, taal)
    if not tekst:
        return data
    data["berichten"].append({"rol": "klant", "tekst": tekst, "t": nu()})
    data["beurten"] += 1
    oud = Kenmerken.model_validate(data["kenmerken"])
    ctx = Context(taal=taal, kenmerken=oud, nodig=nodige_velden(oud), berichten=data["berichten"],
                  laatste_veld=data.get("laatste_veld"), gevraagd=data.get("gevraagd", []),
                  beurten_over=MAX_BEURTEN - data["beurten"])

    res: Resultaat | None = None
    if llm is not None and data["tokens"] < MAX_TOKENS and not isinstance(llm, NagebootsteLLM):
        try:
            res = llm.beurt(ctx)
        except Exception as e:
            log.warning("AI-beurt mislukt, reserve gebruikt: %s", e)
    if res is None:
        res = NagebootsteLLM().beurt(ctx)

    k = samenvoegen(oud, res.beurt.kenmerken)
    nodig = nodige_velden(k)
    vraag, knoppen, veld = res.beurt.volgende_vraag, res.beurt.snelle_antwoorden, res.veld
    op = data["beurten"] >= MAX_BEURTEN
    klaar = (not nodig and res.beurt.klaar) or op
    if not klaar and nodig and res.beurt.klaar:
        # De AI wil stoppen, maar er ontbreekt nog iets: dan vragen we het zelf.
        veld = nodig[0]
        vraag, knoppen = VRAGEN[veld][taal]
    if klaar:
        vraag = {"nl": "Bedankt, ik heb alles wat ik nodig heb. Vul nog je contactgegevens in, dan maken we je offerte.",
                 "fr": "Merci, j'ai tout ce qu'il me faut. Complétez encore vos coordonnées et nous préparons votre offre."}[taal]
        knoppen = []

    data["kenmerken"] = k.model_dump()
    data["berichten"].append({"rol": "ai", "tekst": vraag, "t": nu()})
    data["snelle_antwoorden"] = knoppen
    data["laatste_veld"] = veld
    if veld:
        data.setdefault("gevraagd", []).append(veld)
    data["samenvatting"] = res.beurt.samenvatting or samenvatting(k, taal)
    data["tokens"] += res.tokens
    data["bron"].append(res.bron)
    data["klaar"] = klaar
    return data


def voortgang(data: dict) -> int:
    """Percentage voor de voortgangsbalk."""
    k = Kenmerken.model_validate(data["kenmerken"])
    totaal = 13
    return max(5, min(95, round(100 * (totaal - len(nodige_velden(k))) / totaal)))
