"""Het 'bouwplan' van een website: wat de agent maakt op basis van de intake."""
from typing import Literal

from pydantic import BaseModel, Field


class Sectie(BaseModel):
    type: Literal["hero", "tekst", "diensten", "usp", "cta", "faq", "contact", "galerij", "prijzen", "testimonials"]
    titel: str
    inhoud: str = Field(description="Uitgeschreven tekst voor deze sectie, klaar om te publiceren. Mag eenvoudige HTML bevatten (p, ul, li, strong).")
    knop_tekst: str | None = None
    knop_link: str | None = None


class Pagina(BaseModel):
    titel: str
    slug: str = Field(description="URL-deel, kleine letters met koppeltekens, bv. 'over-ons'. Homepagina: 'home'.")
    seo_titel: str
    seo_beschrijving: str = Field(description="Meta description, max. 155 tekens.")
    secties: list[Sectie]


class Huisstijl(BaseModel):
    primaire_kleur: str = Field(description="Hex-kleurcode, bv. #1d3557")
    accent_kleur: str = Field(description="Hex-kleurcode")
    achtergrond_kleur: str = Field(description="Hex-kleurcode")
    tekst_kleur: str = Field(description="Hex-kleurcode")
    lettertype_titels: str = Field(description="Google Font-naam")
    lettertype_tekst: str = Field(description="Google Font-naam")
    sfeer: str


class Plugin(BaseModel):
    naam: str = Field(description="Officiële naam van de WordPress.org-plugin")
    slug: str = Field(description="Slug op wordpress.org/plugins")
    reden: str


class JuridischePagina(BaseModel):
    titel: str
    slug: str
    waarom: str


class SitePlan(BaseModel):
    site_titel: str
    slogan: str
    taal: str
    huisstijl: Huisstijl
    thema: str = Field(description="Aanbevolen gratis WordPress.org-thema (bv. Astra, Kadence, GeneratePress, Twenty Twenty-Five)")
    menu: list[str] = Field(description="Slugs van de pagina's in het hoofdmenu, in volgorde")
    paginas: list[Pagina]
    juridisch: list[JuridischePagina] = Field(description="Legal hub: privacy, cookies, voorwaarden, ...")
    plugins: list[Plugin]
    webshop: bool
    domeinnaam_advies: str
    open_vragen: list[str] = Field(description="Wat nog ontbreekt of nagevraagd moet worden bij de klant")
