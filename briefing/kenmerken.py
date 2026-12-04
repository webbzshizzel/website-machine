"""Wat de AI uit de briefing haalt: enkel gestructureerde kenmerken, nooit bedragen.

De prijs berekent prijsengine.py uit deze kenmerken en de vaste prijslijst (prijzen.yaml).
Alle velden hebben vaste keuzes of grenzen, zodat een klant (of een prompt-injectie)
de AI geen rare waarden kan laten teruggeven: wat niet past, wordt geweigerd of afgekapt.
"""
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

Doel = Literal["gevonden_worden", "aanvragen", "afspraken", "verkopen", "informeren", "portfolio"]
Sociaal = Literal["facebook", "instagram", "linkedin", "tiktok", "youtube", "google_bedrijfsprofiel"]
Taal = Literal["nl", "fr", "en", "de"]
Sector = Literal["horeca", "bouw", "gezondheid", "beauty", "advies", "winkel", "creatief", "vrij_beroep", "vereniging", "andere"]


class Kenmerken(BaseModel):
    """De gestructureerde briefing. None = nog niet gevraagd of onbekend."""
    bedrijfstype: Optional[str] = Field(None, description="Kort, bv. 'bakkerij' of 'loodgieter' (max. 80 tekens). Geen namen van personen.")
    sector: Optional[Sector] = None
    doelen: list[Doel] = Field(default_factory=list, description="Wat de site moet opleveren.")
    aantal_paginas: Optional[int] = Field(None, description="Geschat aantal pagina's (1-60), zonder juridische pagina's.")
    zelf_aanpassen: Optional[bool] = Field(None, description="Wil de klant zelf teksten/foto's aanpassen (true) of mag het statisch blijven (false)?")
    webshop: Optional[bool] = None
    aantal_producten: Optional[int] = Field(None, description="Enkel bij webshop: geschat aantal producten (0-20000).")
    bestelformulier: Optional[bool] = Field(None, description="Bestel- of offerteformulier zonder volledige webshop.")
    afspraken_boeken: Optional[bool] = Field(None, description="Online afspraken of reservaties boeken.")
    online_betalen: Optional[bool] = Field(None, description="Online betalen (Bancontact, Wero, kaart) buiten een webshop, bv. bij bestelformulier of boeking.")
    blog: Optional[bool] = Field(None, description="Nieuws of blog die de klant zelf bijhoudt.")
    sociale_kanalen: list[Sociaal] = Field(default_factory=list, description="Kanalen om te koppelen of te tonen.")
    talen: list[Taal] = Field(default_factory=list, description="Talen van de website.")
    heeft_domein: Optional[bool] = Field(None, description="Heeft de klant al een domeinnaam?")
    domeinnaam: Optional[str] = Field(None, description="Bestaande of gewenste domeinnaam, bv. 'bakkerij.be'.")
    bestaande_site_overzetten: Optional[bool] = Field(None, description="Is er een bestaande website waarvan inhoud moet worden overgezet?")
    teksten: Optional[Literal["klant", "site2go", "samen"]] = Field(None, description="Wie schrijft de teksten?")
    beelden: Optional[Literal["klant", "stock", "fotograaf", "samen"]] = Field(None, description="Waar komen de foto's vandaan?")
    logo_nodig: Optional[bool] = Field(None, description="Moet er een logo ontworpen worden?")
    deadline: Optional[Literal["geen", "binnen_2_weken", "binnen_1_maand", "binnen_3_maanden", "later"]] = None
    maatwerk: Optional[str] = Field(None, description="Speciale wensen die buiten een standaardsite vallen (max. 300 tekens), anders null.")

    @field_validator("bedrijfstype")
    @classmethod
    def _kort(cls, v):
        return v.strip()[:80] if v else v

    @field_validator("maatwerk")
    @classmethod
    def _maatwerk(cls, v):
        v = (v or "").strip()
        return v[:300] or None

    @field_validator("domeinnaam")
    @classmethod
    def _domein(cls, v):
        if not v:
            return None
        v = v.strip().lower().removeprefix("https://").removeprefix("http://").removeprefix("www.").split("/")[0]
        return v[:80] if "." in v and " " not in v else None

    @field_validator("aantal_paginas")
    @classmethod
    def _paginas(cls, v):
        return None if v is None else max(1, min(int(v), 60))

    @field_validator("aantal_producten")
    @classmethod
    def _producten(cls, v):
        return None if v is None else max(0, min(int(v), 20000))

    @field_validator("doelen", "sociale_kanalen", "talen")
    @classmethod
    def _uniek(cls, v):
        return list(dict.fromkeys(v))


class Beurt(BaseModel):
    """Wat de AI na elk antwoord teruggeeft."""
    kenmerken: Kenmerken = Field(description="De volledige, bijgewerkte kenmerken (neem alles over wat al gekend was).")
    volgende_vraag: str = Field(description="De volgende korte vraag aan de klant, of een afsluitende zin als klaar=true.")
    snelle_antwoorden: list[str] = Field(default_factory=list, description="0 tot 6 korte antwoordknoppen bij de vraag.")
    klaar: bool = Field(description="True als alle nodige kenmerken gekend zijn.")
    samenvatting: str = Field(description="Samenvatting van het project in 2-4 zinnen, in de taal van het gesprek.")

    @field_validator("volgende_vraag")
    @classmethod
    def _vraag(cls, v):
        return v.strip()[:400]

    @field_validator("samenvatting")
    @classmethod
    def _samenvatting(cls, v):
        return v.strip()[:900]

    @field_validator("snelle_antwoorden")
    @classmethod
    def _knoppen(cls, v):
        return [k.strip()[:40] for k in v if k and k.strip()][:6]


def nodige_velden(k: Kenmerken) -> list[str]:
    """Welke kenmerken nog ontbreken om een prijs te kunnen maken.

    Zo vraagt de briefing enkel wat nodig is: bv. het aantal producten alleen bij een webshop,
    online betalen alleen als er een bestelformulier of boekingen zijn.
    """
    nodig = []
    if not k.bedrijfstype:
        nodig.append("bedrijfstype")
    if not k.doelen:
        nodig.append("doelen")
    if k.webshop is None:
        nodig.append("webshop")
    if k.webshop and k.aantal_producten is None:
        nodig.append("aantal_producten")
    if not k.webshop:
        if k.bestelformulier is None:
            nodig.append("bestelformulier")
        if k.afspraken_boeken is None:
            nodig.append("afspraken_boeken")
        if (k.bestelformulier or k.afspraken_boeken) and k.online_betalen is None:
            nodig.append("online_betalen")
    if k.aantal_paginas is None:
        nodig.append("aantal_paginas")
    if k.zelf_aanpassen is None:
        nodig.append("zelf_aanpassen")
    if not k.talen:
        nodig.append("talen")
    if k.heeft_domein is None:
        nodig.append("heeft_domein")
    if k.teksten is None:
        nodig.append("teksten")
    if k.beelden is None:
        nodig.append("beelden")
    if k.deadline is None:
        nodig.append("deadline")
    return nodig


# Velden die nuttig zijn maar niet verplicht: de AI mag ernaar vragen als het past.
OPTIONEEL = ["sector", "sociale_kanalen", "blog", "logo_nodig", "bestaande_site_overzetten", "maatwerk", "domeinnaam"]
