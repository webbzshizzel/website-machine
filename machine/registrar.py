"""Domeinnaam registreren na betaling.

Voorlopig gebeurt dat MET DE HAND: Site2go zet een taak klaar ("registreer bakkerij.be bij Vimexx")
en jij vinkt ze af als het gebeurd is.

Automatisch registreren via Vimexx kan later. Vimexx heeft een API (die ook hun WHMCS-module gebruikt),
met een client-id, client-secret, gebruikersnaam en wachtwoord die je aanvraagt via https://my.vimexx.nl/api
of de helpdesk. De precieze adressen van die API staan niet publiek; vraag de documentatie op en vul dan
VimexxRegistrar hieronder in. Tot dan blijft de handmatige weg de standaard.
"""
import os
from datetime import datetime


class HandmatigeRegistrar:
    naam = "handmatig"

    def registreer(self, domein: str, klant: dict) -> dict:
        return {
            "status": "te_doen",
            "domein": domein,
            "sinds": datetime.now().isoformat(timespec="minutes"),
            "uitleg": (f"Registreer {domein} bij Vimexx (Domeinnamen → Registreren) op naam van "
                       f"{klant.get('bedrijfsnaam') or 'de klant'}, en vink daarna 'Domein geregistreerd' aan."),
        }


class VimexxRegistrar:
    """PLAATSHOUDER. Wordt pas gebruikt als VIMEXX_CLIENT_ID enz. in .env staan én de code hieronder af is."""
    naam = "vimexx"

    def __init__(self):
        self.client_id = os.environ["VIMEXX_CLIENT_ID"]
        self.client_secret = os.environ["VIMEXX_CLIENT_SECRET"]
        self.gebruiker = os.environ["VIMEXX_USER"]
        self.wachtwoord = os.environ["VIMEXX_PASSWORD"]

    def registreer(self, domein: str, klant: dict) -> dict:
        # TODO(vimexx): 1) token ophalen met client-id/secret + gebruiker/wachtwoord,
        #               2) domein registreren met de contactgegevens van de klant,
        #               3) nameservers op ns.zxcs.nl / ns.zxcs.be laten staan.
        raise NotImplementedError("Automatisch registreren via Vimexx is nog niet gebouwd; "
                                  "vraag de API-documentatie op bij Vimexx.")


def kies_registrar():
    if os.environ.get("VIMEXX_CLIENT_ID") and os.environ.get("VIMEXX_API_AAN") == "ja":
        return VimexxRegistrar()
    return HandmatigeRegistrar()
