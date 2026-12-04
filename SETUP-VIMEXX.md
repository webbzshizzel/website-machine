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
4. **Installeer de connector-plugin**: upload `wordpress-plugin/site2go-connector.php` **en de map
   `wordpress-plugin/site2go`** naar de map `wp-content/mu-plugins/` (maak die map aan als ze niet bestaat).
   De plugin is dan automatisch actief. De map `site2go` bevat het installatiescript voor exports.
5. **Zet een echte cron-taak** zodat verlopen proefsites ook offline gaan als er weinig bezoek is.
   In DirectAdmin: *Cronjobs* → elk kwartier (minuut `*/15`, rest `*`), opdracht:
   `wget -q -O /dev/null https://site2go.be/wp-cron.php?doing_wp_cron`
6. **Installeer thema en plugins netwerkbreed** (Netwerkbeheer → Thema's / Plugins): bv. Kadence, Complianz,
   Contact Form 7, Yoast SEO, UpdraftPlus, Wordfence, WooCommerce.
7. **Maak een applicatiewachtwoord** voor je netwerkbeheerder: Gebruikers → Profiel → Applicatiewachtwoorden.
8. Zet in `.env` van Site2go:
   ```
   WP_URL=https://site2go.be
   WP_USER=je-gebruikersnaam
   WP_APP_PASSWORD=de code uit stap 6
   ```
   Plak dit wachtwoord nooit in een chat of e-mail.

## Een klant verhuizen naar zijn eigen domein (na betaling)

Na betaling wordt de site een **losse WordPress** op het domein van de klant. Zo staat elke betalende klant
apart (eigen database, eigen updates), en kan je hem later makkelijk naar een andere hosting laten gaan.

1. **Domein registreren**: Site2go toont na betaling de taak "registreer ... bij Vimexx". Doe dat in Vimexx
   (Domeinnamen → Registreren) en vink het af. Heeft de klant het domein al, laat dan de A-record naar je
   hosting wijzen (IP `185.220.172.2`) of verhuis het domein naar Vimexx.
2. **Hosting klaarzetten** in DirectAdmin: voeg het domein toe (bv. in een eigen gebruikersaccount per klant),
   vraag een SSL-certificaat aan (Let's Encrypt) en maak een lege MySQL-database met gebruiker.
3. **Pakket maken**: klik in Site2go op *Maak exportpakket* en daarna op *Download het pakket*.
   Het pakket bevat WordPress, het thema, de plugins (ook WooCommerce), de media en de database.
4. **Uploaden**: zet het zip-bestand in `public_html` van het domein (Bestandsbeheer → Uploaden) en pak het
   daar uit (rechtsklik → Uitpakken).
5. **Installeren**: open `https://domein-van-de-klant.be/site2go-installer.php`. Vul de **sleutel** in (staat
   in Site2go bij de klant) en de databasegegevens. Het script zet alles klaar, past alle adressen aan en
   verwijdert daarna zichzelf en de exportbestanden. Doe stap 4 en 5 kort na elkaar: zolang het pakket
   er staat, staat er een kopie van de database in de webmap.
6. **Nakijken**: open de site en log in op `/wp-admin` met je gewone gegevens. Klopt alles, klik dan in
   Site2go op *De site draait op het eigen domein*. De kopie op het netwerk gaat offline (niet verwijderd).

### Alternatief: op het netwerk blijven
Wil je een klant toch op het netwerk laten, dan kan je enkel het domein koppelen: zet de A-record naar je
hosting, voeg het domein in DirectAdmin toe als **domeinalias (pointer)** van het netwerk met SSL, en kies in
Site2go *Alternatief: de site op het netwerk laten*.
