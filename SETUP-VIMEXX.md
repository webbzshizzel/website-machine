# Het netwerk opzetten op Vimexx (eenmalig)

Site2go bouwt elke klantsite eerst op een **subdomein** van het Site2go-domein
(bv. `bakkerij.site2go.be`). Pas na betaling verhuist de site naar het eigen domein van de klant.

Daarvoor draait alles op één **WordPress Multisite**: één WordPress-installatie die veel losse sites kan beheren.
Voordeel: één keer updaten, één plek voor thema's en plugins, en een nieuwe klantsite is een kwestie van seconden.

## Wat je nodig hebt van Vimexx (vraag dit na bij hun support)

1. **Wildcard-subdomein**: een DNS-record `*` (A-record naar het IP-adres van je hosting) en een
   wildcard-subdomein in het hostingpaneel dat naar dezelfde map wijst als je hoofddomein.
2. **Wildcard-SSL** voor `*.site2go.be`, zodat elke proefsite meteen https heeft.
3. Liefst ook **SSH-toegang**: niet nodig voor de machine, maar handig voor onderhoud.

Kan Vimexx geen wildcard aan? Dan werkt het ook, maar moet je per klant zelf een subdomein toevoegen in het paneel.

## Stappen

1. **Registreer `site2go.be`** bij Vimexx (Domeinnamen → Registreren), in hetzelfde account als je hosting,
   en koppel het aan je hostingpakket. Doe dit snel: zolang het niet geregistreerd is, kan iemand anders het nemen.
2. **Installeer WordPress** op `site2go.be` (via de installer in het Vimexx-paneel).
3. **Zet Multisite aan**:
   - Zet in `wp-config.php`, boven de regel `/* That's all, stop editing! */`: `define('WP_ALLOW_MULTISITE', true);`
   - Ga in WordPress naar **Extra → Netwerkinstallatie**, kies **Subdomeinen** en klik op Installeren.
   - WordPress toont twee stukjes code: plak ze in `wp-config.php` en `.htaccess` zoals aangegeven. Log opnieuw in.
4. **Installeer de connector-plugin**: upload `wordpress-plugin/site2go-connector.php` naar de map
   `wp-content/mu-plugins/` (maak die map aan als ze niet bestaat). Ze is dan automatisch actief.
5. **Installeer thema en plugins netwerkbreed** (Netwerkbeheer → Thema's / Plugins): bv. Kadence, Complianz,
   Contact Form 7, Yoast SEO, UpdraftPlus, Wordfence, WooCommerce.
6. **Maak een applicatiewachtwoord** voor je netwerkbeheerder: Gebruikers → Profiel → Applicatiewachtwoorden.
7. Zet in `.env` van Site2go:
   ```
   WP_URL=https://site2go.be
   WP_USER=je-gebruikersnaam
   WP_APP_PASSWORD=de code uit stap 6
   ```
   Plak dit wachtwoord nooit in een chat of e-mail.

## Een klant verhuizen naar zijn eigen domein (na betaling)

1. Registreer het domein van de klant (of laat het verhuizen naar Vimexx).
2. Zet bij dat domein de A-record naar het IP-adres van je hosting.
3. Voeg het domein in Vimexx toe als **extra domein / domeinalias** op het hostingpakket van het netwerk,
   wijzend naar dezelfde map, en vraag een SSL-certificaat aan.
4. Klik in Site2go op **Verhuis naar eigen domein**. De site, links en instellingen gaan mee;
   zoekmachines mogen de site vanaf dan indexeren en de balk "Voorbeeldsite" verdwijnt.
