"""De agent: zet intake-antwoorden om in een SitePlan.

Met een ANTHROPIC_API_KEY (of `ant auth login`) schrijft Claude het plan.
Zonder sleutel draait de demo-modus: een eenvoudig sjabloon, zodat je de flow kan testen.
"""
import os
import re

import anthropic

from .siteplan import (Huisstijl, JuridischePagina, Pagina, Plugin, Sectie,
                       SitePlan)

MODEL = "claude-opus-5-5"

SYSTEEM = """Je bent een ervaren webbouwer en copywriter voor kleine Belgische ondernemingen.
Je krijgt de antwoorden van een klant op een intakevragenlijst en maakt daaruit een compleet
bouwplan voor een WordPress.org-website.

Richtlijnen:
- Schrijf alle teksten volledig uit in de taal van de klant (standaard Nederlands, Belgisch taalgebruik),
  concreet en zonder holle marketingtaal. Gebruik enkel feiten uit de intake; verzin geen prijzen,
  klantnamen, getuigenissen of cijfers. Ontbreekt iets, zet het dan bij open_vragen.
- Elke pagina krijgt 3 tot 6 secties. De homepagina begint met een hero en eindigt met een call-to-action
  die past bij de gewenste actie van de bezoeker.
- Kies kleuren die passen bij de opgegeven huisstijl of stijl, met voldoende contrast (WCAG AA).
- Kies enkel gratis plugins van wordpress.org. Webshop = WooCommerce. Voorzie altijd een
  contactformulier, een cookiebanner, SEO en beveiliging/back-ups.
- Legal hub: voorzie minstens privacyverklaring (GDPR), cookiebeleid en algemene voorwaarden;
  bij een webshop ook herroepingsrecht en verzending/retour. Een juridische pagina komt NIET in
  'paginas' maar in 'juridisch'.
- Geef bij domeinnaam_advies een kort advies (bv. .be voor lokale klanten)."""


def _intake_als_tekst(antwoorden: dict, vragen: dict) -> str:
    regels = []
    for sectie in vragen["secties"]:
        regels.append(f"## {sectie['titel']}")
        for v in sectie["vragen"]:
            a = antwoorden.get(v["id"])
            if isinstance(a, list):
                a = ", ".join(a)
            regels.append(f"- {v['vraag']}\n  {a if a not in (None, '') else '(niet ingevuld)'}")
    return "\n".join(regels)


def heeft_claude_toegang() -> bool:
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return True
    return os.path.isdir(os.path.expanduser("~/.config/anthropic"))


def maak_siteplan(antwoorden: dict, vragen: dict) -> tuple[SitePlan, str]:
    """Geeft (plan, modus) terug. modus is 'claude' of 'demo'."""
    if not heeft_claude_toegang():
        return demo_siteplan(antwoorden), "demo"

    client = anthropic.Anthropic()
    with client.beta.messages.stream(
        model=MODEL,
        max_tokens=64000,
        system=SYSTEEM,
        thinking={"type": "adaptive"},
        output_config={"effort": "medium"},
        # Als het model een vraag weigert, probeert de API automatisch een ander model.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        messages=[{
            "role": "user",
            "content": "Hier is de intake van de klant. Maak het bouwplan.\n\n"
                       + _intake_als_tekst(antwoorden, vragen),
        }],
        output_format=SitePlan,
    ) as stream:
        bericht = stream.get_final_message()

    if bericht.stop_reason == "refusal":
        raise RuntimeError("Claude weigerde dit verzoek. Controleer de intake-antwoorden.")
    if bericht.stop_reason == "max_tokens":
        raise RuntimeError("Het plan werd te lang en is afgebroken. Probeer opnieuw.")
    return bericht.parsed_output, "claude"


# ---------------------------------------------------------------- demo-modus

STIJLKLEUREN = {
    "Strak en modern": ("#1d3557", "#e76f51", "Inter", "Inter"),
    "Warm en persoonlijk": ("#6b4226", "#d4a373", "Lora", "Source Sans 3"),
    "Speels en kleurrijk": ("#5a189a", "#ffb703", "Poppins", "Nunito"),
    "Luxe en elegant": ("#1b1b1b", "#b08d57", "Playfair Display", "Lato"),
    "Stoer en robuust": ("#2b2d42", "#ef233c", "Oswald", "Roboto"),
}

ACTIE_KNOP = {
    "Bellen of mailen": "Neem contact op",
    "Afspraak boeken": "Maak een afspraak",
    "Offerte aanvragen": "Vraag een offerte",
    "Iets kopen": "Bekijk de webshop",
    "Langskomen in de zaak": "Plan je bezoek",
}


def _slug(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-") or "pagina"


def demo_siteplan(a: dict) -> SitePlan:
    naam = a.get("bedrijfsnaam") or "Jouw bedrijf"
    stijl = a.get("stijl") or "Strak en modern"
    prim, acc, ft, fb = STIJLKLEUREN.get(stijl, STIJLKLEUREN["Strak en modern"])
    knop = ACTIE_KNOP.get(a.get("actie"), "Neem contact op")
    diensten = [d.strip("-• ").strip() for d in (a.get("diensten") or "").splitlines() if d.strip()]
    dienstenlijst = "<ul>" + "".join(f"<li>{d}</li>" for d in diensten) + "</ul>" if diensten else "<p>(diensten aanvullen)</p>"
    webshop = a.get("webshop") in (True, "ja", "Ja", "on")
    regio = a.get("regio") or ""
    gekozen = a.get("paginas") or ["Home", "Over ons", "Diensten", "Contact"]
    if "Home" not in gekozen:
        gekozen = ["Home", *gekozen]

    def pagina(titel: str) -> Pagina:
        slug = "home" if titel == "Home" else _slug(titel)
        if titel == "Home":
            secties = [
                Sectie(type="hero", titel=naam, inhoud=f"<p>{a.get('omschrijving', '')}</p>", knop_tekst=knop, knop_link="/contact"),
                Sectie(type="diensten", titel="Wat we doen", inhoud=dienstenlijst),
                Sectie(type="usp", titel="Waarom kiezen voor ons", inhoud=f"<p>{a.get('uniek') or '(nog aan te vullen)'}</p>"),
                Sectie(type="cta", titel="Klaar om te starten?", inhoud=f"<p>Actief in {regio}.</p>" if regio else "<p></p>", knop_tekst=knop, knop_link="/contact"),
            ]
        elif titel == "Contact":
            gegevens = "".join(f"<li>{x}</li>" for x in [a.get("email"), a.get("telefoon"), a.get("adres")] if x)
            secties = [Sectie(type="contact", titel="Contacteer ons", inhoud=f"<ul>{gegevens}</ul><p>[contactformulier]</p>")]
        elif titel == "Diensten":
            secties = [Sectie(type="diensten", titel="Onze diensten", inhoud=dienstenlijst)]
        else:
            secties = [Sectie(type="tekst", titel=titel, inhoud="<p>(Demo-modus: deze tekst schrijft de AI zodra een API-sleutel is ingesteld.)</p>")]
        return Pagina(titel=titel, slug=slug, seo_titel=f"{titel} | {naam}",
                      seo_beschrijving=(a.get("omschrijving") or naam)[:155], secties=secties)

    paginas = [pagina(t) for t in gekozen]
    juridisch = [
        JuridischePagina(titel="Privacyverklaring", slug="privacy", waarom="Verplicht door de GDPR zodra je persoonsgegevens verwerkt (contactformulier)."),
        JuridischePagina(titel="Cookiebeleid", slug="cookies", waarom="Verplicht bij gebruik van niet-essentiële cookies (bv. analytics)."),
        JuridischePagina(titel="Algemene voorwaarden", slug="voorwaarden", waarom="Legt de afspraken met klanten vast."),
    ]
    plugins = [
        Plugin(naam="Contact Form 7", slug="contact-form-7", reden="Contactformulier"),
        Plugin(naam="Complianz", slug="complianz-gdpr", reden="Cookiebanner en GDPR"),
        Plugin(naam="Yoast SEO", slug="wordpress-seo", reden="Zoekmachineoptimalisatie"),
        Plugin(naam="UpdraftPlus", slug="updraftplus", reden="Back-ups"),
        Plugin(naam="Wordfence", slug="wordfence", reden="Beveiliging"),
    ]
    if webshop:
        plugins.insert(0, Plugin(naam="WooCommerce", slug="woocommerce", reden="Webshop"))
        juridisch += [
            JuridischePagina(titel="Herroepingsrecht", slug="herroepingsrecht", waarom="Consumenten hebben 14 dagen bedenktijd bij online aankopen."),
            JuridischePagina(titel="Verzending en retour", slug="verzending-retour", waarom="Duidelijkheid over leveringen en retouren."),
        ]
    dom = a.get("domeinnaam") or ""
    return SitePlan(
        site_titel=naam, slogan=(a.get("omschrijving") or "").split(".")[0][:80], taal="nl-BE",
        huisstijl=Huisstijl(primaire_kleur=prim, accent_kleur=acc, achtergrond_kleur="#ffffff", tekst_kleur="#222222",
                            lettertype_titels=ft, lettertype_tekst=fb, sfeer=stijl),
        thema="Kadence", menu=[p.slug for p in paginas], paginas=paginas, juridisch=juridisch, plugins=plugins,
        webshop=webshop,
        domeinnaam_advies=f"Gebruik {dom}." if dom else f"Registreer bv. {_slug(naam).replace('-', '')}.be (lokale klanten vertrouwen .be).",
        open_vragen=["Demo-modus: stel een ANTHROPIC_API_KEY in voor uitgeschreven teksten en een volledige analyse."],
    )
