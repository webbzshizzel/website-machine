<?php
/**
 * Plugin Name: Site2go Connector
 * Description: Laat Site2go klantsites aanmaken op een subdomein van dit Multisite-netwerk, proefsites na 7 dagen offline halen, en betaalde sites exporteren naar een losse WordPress op het eigen domein van de klant.
 * Version: 0.2.0
 * Network: true
 *
 * Installeren: zet dit bestand EN de map "site2go" (met installer.php) in wp-content/mu-plugins/.
 * Dan is de plugin altijd actief op het hele netwerk.
 * Toegang: enkel een netwerkbeheerder (super admin), via een applicatiewachtwoord.
 *
 * Status van een klantsite (optie wm_status):
 *   proef        -> proefsite op een subdomein, vervalt op wm_vervalt_op
 *   verlopen     -> proefperiode voorbij: site staat offline (gearchiveerd), NIET verwijderd
 *   betaald      -> klant heeft betaald: site staat online, geen vervaldatum meer
 *   live         -> draait op het eigen domein, binnen dit netwerk (domeinkoppeling)
 *   geexporteerd -> verhuisd naar een losse WordPress; kopie hier staat offline als reserve
 */

if (!defined('ABSPATH')) {
    exit;
}

const WM_STATUS_OPTIE  = 'wm_status';
const WM_KLANT_OPTIE   = 'wm_klant_id';
const WM_VERVAL_OPTIE  = 'wm_vervalt_op';   // unix-tijd
const WM_CRON_HOOK     = 'wm_controleer_verlopen';
const WM_PROEF_DAGEN   = 7;

/* ------------------------------------------------------------------ REST API */

add_action('rest_api_init', function () {
    $mag = function () {
        return is_multisite() && current_user_can('manage_network');
    };

    register_rest_route('wm/v1', '/sites', [
        ['methods' => 'GET', 'permission_callback' => $mag, 'callback' => 'wm_lijst_sites'],
        [
            'methods'             => 'POST',
            'permission_callback' => $mag,
            'callback'            => 'wm_maak_site',
            'args'                => [
                'subdomein' => ['required' => true, 'type' => 'string'],
                'titel'     => ['required' => true, 'type' => 'string'],
                'klant_id'  => ['required' => false, 'type' => 'string'],
                'dagen'     => ['required' => false, 'type' => 'integer', 'default' => WM_PROEF_DAGEN],
            ],
        ],
    ]);

    register_rest_route('wm/v1', '/sites/(?P<id>\d+)', [
        'methods' => 'GET', 'permission_callback' => $mag,
        'callback' => function (WP_REST_Request $req) {
            $site = wm_klantsite((int) $req['id']);
            return is_wp_error($site) ? $site : wm_site_info($site);
        },
    ]);

    register_rest_route('wm/v1', '/sites/(?P<id>\d+)/status', [
        'methods'             => 'POST',
        'permission_callback' => $mag,
        'callback'            => 'wm_zet_status',
        'args'                => [
            'actie' => ['required' => true, 'type' => 'string', 'enum' => ['offline', 'online', 'verleng', 'betaald', 'geexporteerd']],
            'dagen' => ['required' => false, 'type' => 'integer', 'default' => WM_PROEF_DAGEN],
        ],
    ]);

    register_rest_route('wm/v1', '/sites/(?P<id>\d+)/domein', [
        'methods'             => 'POST',
        'permission_callback' => $mag,
        'callback'            => 'wm_verhuis_site',
        'args'                => ['domein' => ['required' => true, 'type' => 'string']],
    ]);

    register_rest_route('wm/v1', '/sites/(?P<id>\d+)/export', [
        [
            'methods'             => 'POST',
            'permission_callback' => $mag,
            'callback'            => 'wm_maak_export',
            'args'                => ['domein' => ['required' => true, 'type' => 'string']],
        ],
        ['methods' => 'GET', 'permission_callback' => $mag, 'callback' => 'wm_download_export'],
    ]);

    register_rest_route('wm/v1', '/onderhoud', [
        'methods' => 'POST', 'permission_callback' => $mag,
        'callback' => function () {
            return ['offline_gehaald' => wm_controleer_verlopen()];
        },
    ]);
});

function wm_site_info($site) {
    $id = (int) $site->blog_id;
    $verval = (int) get_blog_option($id, WM_VERVAL_OPTIE, 0);
    return [
        'id'        => $id,
        'domein'    => $site->domain,
        'url'       => get_home_url($id, '/'),
        'status'    => get_blog_option($id, WM_STATUS_OPTIE, 'onbekend'),
        'klant_id'  => get_blog_option($id, WM_KLANT_OPTIE, ''),
        'vervalt_op' => $verval ? gmdate('c', $verval) : null,
        'offline'   => (int) $site->archived === 1,
    ];
}

function wm_klantsite($id) {
    $site = get_site($id);
    if (!$site || $id === (int) get_main_site_id()) {
        return new WP_Error('wm_niet_gevonden', 'Site niet gevonden.', ['status' => 404]);
    }
    return $site;
}

function wm_lijst_sites() {
    $sites = get_sites(['number' => 1000]);
    return array_values(array_map('wm_site_info', array_filter($sites, function ($s) {
        return (int) $s->blog_id !== (int) get_main_site_id();
    })));
}

function wm_maak_site(WP_REST_Request $req) {
    if (!is_subdomain_install()) {
        return new WP_Error('wm_geen_subdomeinen', 'Dit netwerk gebruikt geen subdomeinen (SUBDOMAIN_INSTALL staat uit).', ['status' => 400]);
    }
    $sub = sanitize_title($req['subdomein']);
    if ($sub === '' || strlen($sub) > 63) {
        return new WP_Error('wm_ongeldig', 'Ongeldige subdomeinnaam.', ['status' => 400]);
    }
    $netwerk = get_network();
    $domein  = $sub . '.' . preg_replace('/^www\./', '', $netwerk->domain);
    if (domain_exists($domein, $netwerk->path, $netwerk->id)) {
        return new WP_Error('wm_bestaat', "Het subdomein $domein bestaat al.", ['status' => 409]);
    }
    $dagen = max(1, min(90, (int) $req['dagen']));

    $id = wp_insert_site([
        'domain'     => $domein,
        'path'       => $netwerk->path,
        'network_id' => $netwerk->id,
        'title'      => sanitize_text_field($req['titel']),
        'user_id'    => get_current_user_id(),
        'public'     => 0, // proefsite: niet indexeren door zoekmachines
        'options'    => [
            WM_STATUS_OPTIE => 'proef',
            WM_KLANT_OPTIE  => sanitize_text_field((string) $req['klant_id']),
            WM_VERVAL_OPTIE => time() + $dagen * DAY_IN_SECONDS,
            'blog_public'   => 0,
        ],
    ]);
    if (is_wp_error($id)) {
        return $id;
    }
    // Standaardinhoud van WordPress (voorbeeldpagina, eerste bericht) opruimen.
    switch_to_blog($id);
    foreach (get_posts(['post_type' => ['post', 'page'], 'post_status' => 'any', 'numberposts' => 10]) as $p) {
        wp_delete_post($p->ID, true);
    }
    restore_current_blog();
    return wm_site_info(get_site($id));
}

/** Offline = gearchiveerd in het netwerk. Niets wordt verwijderd; 'online' zet alles terug. */
function wm_zet_offline($id, $offline) {
    wp_update_site($id, ['archived' => $offline ? 1 : 0]);
    clean_blog_cache($id);
}

function wm_zet_status(WP_REST_Request $req) {
    $id   = (int) $req['id'];
    $site = wm_klantsite($id);
    if (is_wp_error($site)) {
        return $site;
    }
    $dagen = max(1, min(90, (int) $req['dagen']));
    switch ($req['actie']) {
        case 'offline':
            update_blog_option($id, WM_STATUS_OPTIE, 'verlopen');
            wm_zet_offline($id, true);
            break;
        case 'online':   // terug online, bv. na een vergissing; vervaldatum blijft
            if (get_blog_option($id, WM_STATUS_OPTIE) === 'verlopen') {
                update_blog_option($id, WM_STATUS_OPTIE, 'proef');
            }
            wm_zet_offline($id, false);
            break;
        case 'verleng':  // proefperiode verlengen (vanaf nu)
            update_blog_option($id, WM_STATUS_OPTIE, 'proef');
            update_blog_option($id, WM_VERVAL_OPTIE, time() + $dagen * DAY_IN_SECONDS);
            wm_zet_offline($id, false);
            break;
        case 'betaald':
            update_blog_option($id, WM_STATUS_OPTIE, 'betaald');
            delete_blog_option($id, WM_VERVAL_OPTIE);
            wm_zet_offline($id, false);
            break;
        case 'geexporteerd': // site draait nu elders; kopie hier blijft bewaard maar offline
            update_blog_option($id, WM_STATUS_OPTIE, 'geexporteerd');
            delete_blog_option($id, WM_VERVAL_OPTIE);
            wm_zet_offline($id, true);
            break;
    }
    return wm_site_info(get_site($id));
}

/* ------------------------------------------------- proefperiode: automatisch offline */

/** Haalt alle proefsites waarvan de vervaldatum voorbij is offline. Geeft hun id's terug. */
function wm_controleer_verlopen() {
    $nu = time();
    $offline = [];
    foreach (get_sites(['number' => 0, 'archived' => 0, 'fields' => 'ids']) as $id) {
        $id = (int) $id;
        if ($id === (int) get_main_site_id() || get_blog_option($id, WM_STATUS_OPTIE) !== 'proef') {
            continue;
        }
        $verval = (int) get_blog_option($id, WM_VERVAL_OPTIE, 0);
        if ($verval && $verval <= $nu) {
            update_blog_option($id, WM_STATUS_OPTIE, 'verlopen');
            wm_zet_offline($id, true);
            $offline[] = $id;
        }
    }
    return $offline;
}

add_action(WM_CRON_HOOK, 'wm_controleer_verlopen');
add_action('init', function () {
    if (is_main_site() && !wp_next_scheduled(WM_CRON_HOOK)) {
        wp_schedule_event(time() + 60, 'hourly', WM_CRON_HOOK);
    }
});

/* Bezoekers van een verlopen proefsite krijgen een nette pagina i.p.v. de standaardmelding van WordPress. */
add_filter('ms_site_check', function ($check) {
    $site = get_site();
    if (null !== $check || !$site || (int) $site->archived !== 1 || is_super_admin()) {
        return $check;
    }
    $status = get_blog_option((int) $site->blog_id, WM_STATUS_OPTIE);
    if (!in_array($status, ['verlopen', 'geexporteerd'], true)) {
        return $check;
    }
    $tekst = $status === 'verlopen'
        ? 'De proefperiode van deze website is afgelopen. De website staat tijdelijk offline en is niet verwijderd: na betaling staat ze meteen weer online.'
        : 'Deze website is verhuisd naar haar eigen domein.';
    status_header(503);
    header('Retry-After: 86400');
    nocache_headers();
    header('Content-Type: text/html; charset=utf-8');
    echo '<!doctype html><html lang="nl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        . '<meta name="robots" content="noindex"><title>Website offline</title></head>'
        . '<body style="font:16px/1.5 system-ui,sans-serif;max-width:560px;margin:15vh auto;padding:0 16px;color:#1f2430">'
        . '<h1>Website tijdelijk offline</h1><p>' . esc_html($tekst) . '</p>'
        . '<p style="color:#888">Site2go</p></body></html>';
    exit;
});

/* Proefsites: duidelijke balk bovenaan voor bezoekers, met de vervaldatum. */
add_action('wp_body_open', function () {
    if (!is_multisite() || get_option(WM_STATUS_OPTIE) !== 'proef') {
        return;
    }
    $verval = (int) get_option(WM_VERVAL_OPTIE, 0);
    $extra  = $verval ? ' Beschikbaar tot ' . wp_date('j F Y', $verval) . '.' : '';
    echo '<div style="background:#111;color:#fff;text-align:center;padding:8px;font:14px/1.4 sans-serif">'
        . esc_html('Voorbeeldsite: deze website is nog in opbouw en niet publiek.' . $extra)
        . '</div>';
});

/* ------------------------------------------- domein koppelen binnen het netwerk */

function wm_schoon_domein($domein) {
    $d = strtolower(trim((string) $domein));
    $d = preg_replace('#^https?://#', '', $d);
    $d = rtrim($d, '/');
    return preg_match('/^([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}$/', $d) ? $d : '';
}

function wm_verhuis_site(WP_REST_Request $req) {
    $id   = (int) $req['id'];
    $site = wm_klantsite($id);
    if (is_wp_error($site)) {
        return $site;
    }
    $nieuw = wm_schoon_domein($req['domein']);
    if ($nieuw === '') {
        return new WP_Error('wm_ongeldig', 'Ongeldige domeinnaam.', ['status' => 400]);
    }
    if (domain_exists($nieuw, '/')) {
        return new WP_Error('wm_bestaat', "Het domein $nieuw is al in gebruik op dit netwerk.", ['status' => 409]);
    }

    $oud_url   = untrailingslashit(get_home_url($id));
    $schema    = wp_parse_url($oud_url, PHP_URL_SCHEME) ?: 'https';
    $nieuw_url = $schema . '://' . $nieuw;

    $res = wp_update_site($id, ['domain' => $nieuw, 'path' => '/', 'public' => 1, 'archived' => 0]);
    if (is_wp_error($res)) {
        return $res;
    }

    switch_to_blog($id);
    update_option('home', $nieuw_url);
    update_option('siteurl', $nieuw_url);
    update_option('blog_public', 1);
    update_option(WM_STATUS_OPTIE, 'live');
    delete_option(WM_VERVAL_OPTIE);
    global $wpdb;
    $wpdb->query($wpdb->prepare(
        "UPDATE {$wpdb->posts} SET post_content = REPLACE(post_content, %s, %s)",
        $oud_url, $nieuw_url
    ));
    restore_current_blog();
    clean_blog_cache($id);

    return wm_site_info(get_site($id));
}

/* ------------------------------------------- export naar een losse WordPress */

function wm_export_map() {
    $map = WP_CONTENT_DIR . '/site2go-export';
    if (!is_dir($map)) {
        wp_mkdir_p($map);
    }
    // Nooit rechtstreeks downloadbaar via de webserver; enkel via de beveiligde REST-route.
    if (!file_exists("$map/.htaccess")) {
        file_put_contents("$map/.htaccess", "Require all denied\nDeny from all\n");
        file_put_contents("$map/index.php", "<?php // stil\n");
    }
    return $map;
}

function wm_export_pad($id) {
    return wm_export_map() . "/site-$id.zip";
}

/** Voegt een map recursief toe aan het zip-bestand. $sla_over: relatieve paden die niet mee moeten. */
function wm_zip_map(ZipArchive $zip, $bron, $doel, $sla_over = []) {
    $bron = rtrim($bron, '/');
    if (!is_dir($bron)) {
        return;
    }
    $it = new RecursiveIteratorIterator(
        new RecursiveDirectoryIterator($bron, FilesystemIterator::SKIP_DOTS),
        RecursiveIteratorIterator::SELF_FIRST
    );
    foreach ($it as $bestand) {
        $rel = substr($bestand->getPathname(), strlen($bron) + 1);
        foreach ($sla_over as $s) {
            if ($rel === $s || strpos($rel, $s . '/') === 0) {
                continue 2;
            }
        }
        $naar = ltrim($doel . '/' . $rel, '/');
        if ($bestand->isDir()) {
            $zip->addEmptyDir($naar);
        } elseif ($bestand->isFile() && $bestand->isReadable()) {
            $zip->addFile($bestand->getPathname(), $naar);
        }
    }
}

function wm_sql_waarde($wpdb, $v) {
    if ($v === null) {
        return 'NULL';
    }
    return "'" . $wpdb->remove_placeholder_escape($wpdb->_real_escape($v)) . "'";
}

/** Schrijft de tabellen van één site als een gewone (niet-Multisite) database met prefix $wpdb->base_prefix. */
function wm_dump_database($id, $bestand) {
    global $wpdb;
    $basis  = $wpdb->base_prefix;               // bv. wp_
    $prefix = $wpdb->get_blog_prefix($id);      // bv. wp_5_
    $fh = fopen($bestand, 'w');
    fwrite($fh, "-- Site2go export van site $id\nSET NAMES utf8mb4;\nSET FOREIGN_KEY_CHECKS=0;\n");

    $tabellen = $wpdb->get_col($wpdb->prepare('SHOW TABLES LIKE %s', $wpdb->esc_like($prefix) . '%'));
    $schrijf_tabel = function ($bron, $doel, $where = '', $rij_filter = null) use ($wpdb, $fh) {
        $create = $wpdb->get_row("SHOW CREATE TABLE `$bron`", ARRAY_N)[1];
        $create = preg_replace('/^CREATE TABLE `[^`]+`/', "CREATE TABLE `$doel`", $create);
        fwrite($fh, "DROP TABLE IF EXISTS `$doel`;\n" . str_replace(["\r", "\n"], ' ', $create) . ";\n");
        $stap = 100;
        for ($start = 0; ; $start += $stap) {
            $rijen = $wpdb->get_results("SELECT * FROM `$bron` $where LIMIT $start, $stap", ARRAY_A);
            if (!$rijen) {
                break;
            }
            $waarden = [];
            $kolommen = '`' . implode('`,`', array_keys($rijen[0])) . '`';
            foreach ($rijen as $rij) {
                if ($rij_filter && null === ($rij = $rij_filter($rij))) {
                    continue;   // filter mag rijen weglaten of waarden aanpassen, geen kolommen
                }
                $waarden[] = '(' . implode(',', array_map(function ($v) use ($wpdb) { return wm_sql_waarde($wpdb, $v); }, $rij)) . ')';
            }
            if ($waarden) {
                fwrite($fh, "INSERT INTO `$doel` ($kolommen) VALUES " . implode(',', $waarden) . ";\n");
            }
        }
    };

    foreach ($tabellen as $t) {
        // wp_5_posts -> wp_posts. (LIKE 'wp\_5\_%' vangt wp_50_ niet, door de laatste underscore.)
        $schrijf_tabel($t, $basis . substr($t, strlen($prefix)));
    }

    // Enkel de gebruikers van deze site, met hun rol omgezet naar een gewone installatie.
    $ids = array_map('intval', $wpdb->get_col($wpdb->prepare(
        "SELECT user_id FROM {$wpdb->usermeta} WHERE meta_key = %s", $prefix . 'capabilities'
    )));
    if (!$ids) {
        $ids = [0];
    }
    $lijst = implode(',', $ids);
    // (De Multisite-kolommen spam/deleted gaan mee; een gewone WordPress negeert ze.)
    $schrijf_tabel($wpdb->users, $basis . 'users', "WHERE ID IN ($lijst)");
    $schrijf_tabel($wpdb->usermeta, $basis . 'usermeta', "WHERE user_id IN ($lijst)", function ($rij) use ($basis, $prefix) {
        $k = $rij['meta_key'];
        if (strpos($k, $prefix) === 0) {
            $rij['meta_key'] = $basis . substr($k, strlen($prefix));   // wp_5_capabilities -> wp_capabilities
        } elseif (preg_match('/^' . preg_quote($basis, '/') . '\d+_/', $k) || in_array($k, ['primary_blog', 'source_domain'], true)) {
            return null;                                                // rechten op andere sites: weglaten
        }
        return $rij;
    });
    fwrite($fh, "SET FOREIGN_KEY_CHECKS=1;\n");
    fclose($fh);
}

function wm_maak_export(WP_REST_Request $req) {
    if (!class_exists('ZipArchive')) {
        return new WP_Error('wm_geen_zip', 'De PHP-extensie "zip" ontbreekt op de server.', ['status' => 500]);
    }
    $id   = (int) $req['id'];
    $site = wm_klantsite($id);
    if (is_wp_error($site)) {
        return $site;
    }
    $domein = wm_schoon_domein($req['domein']);
    if ($domein === '') {
        return new WP_Error('wm_ongeldig', 'Ongeldige domeinnaam.', ['status' => 400]);
    }
    $installer = __DIR__ . '/site2go/installer.php';
    if (!file_exists($installer)) {
        return new WP_Error('wm_installer', 'site2go/installer.php ontbreekt naast de connector-plugin in mu-plugins.', ['status' => 500]);
    }
    @set_time_limit(0);
    global $wpdb;

    switch_to_blog($id);
    $oud_url   = untrailingslashit(get_option('home'));
    $uploads   = wp_upload_dir(null, false);
    $thema     = get_stylesheet();
    $ouder     = get_template();
    $plugins   = (array) get_option('active_plugins', []);
    restore_current_blog();
    $netwerk_plugins = array_keys((array) get_site_option('active_sitewide_plugins', []));
    $plugins = array_values(array_unique(array_merge($netwerk_plugins, $plugins)));
    $schema = wp_parse_url($oud_url, PHP_URL_SCHEME) ?: 'https';

    $map = wm_export_map();
    $sql = "$map/site-$id.sql";
    wm_dump_database($id, $sql);

    $manifest = [
        'versie'       => 1,
        'gemaakt'      => gmdate('c'),
        'blog_id'      => $id,
        'prefix'       => $wpdb->base_prefix,
        'oude_prefix'  => $wpdb->get_blog_prefix($id),
        'oude_url'     => $oud_url,
        'nieuwe_url'   => $schema . '://' . $domein,
        // Pad van de uploads op het adres van de klantsite (baseurl kan na switch_to_blog de hoofdsite tonen).
        'oude_uploads_url' => $oud_url . untrailingslashit((string) wp_parse_url($uploads['baseurl'], PHP_URL_PATH)),
        'thema'        => $thema,
        'ouder_thema'  => $ouder,
        'plugins'      => $plugins,
        'webshop'      => in_array('woocommerce/woocommerce.php', $plugins, true),
        'wp_versie'    => get_bloginfo('version'),
        // Wie het installatiescript opent, moet deze sleutel kennen (staat in Site2go bij de klant).
        'sleutel'      => wp_generate_password(16, false),
    ];

    $zip_pad = wm_export_pad($id);
    @unlink($zip_pad);
    $zip = new ZipArchive();
    if (true !== $zip->open($zip_pad, ZipArchive::CREATE | ZipArchive::OVERWRITE)) {
        return new WP_Error('wm_zip', 'Kon het exportbestand niet aanmaken.', ['status' => 500]);
    }
    // 1. WordPress zelf (zonder wp-content en zonder de netwerk-config).
    $kern_weg = ['wp-content', 'wp-config.php', '.htaccess', '.user.ini', 'error_log', 'wp-config-sample.php'];
    wm_zip_map($zip, ABSPATH, '', $kern_weg);
    $zip->addEmptyDir('wp-content');
    $zip->addEmptyDir('wp-content/plugins');
    $zip->addEmptyDir('wp-content/themes');
    $zip->addEmptyDir('wp-content/uploads');
    if (file_exists(WP_CONTENT_DIR . '/index.php')) {
        $zip->addFile(WP_CONTENT_DIR . '/index.php', 'wp-content/index.php');
    }
    // 2. Thema (en hoofdthema bij een child theme).
    foreach (array_unique([$thema, $ouder]) as $t) {
        wm_zip_map($zip, get_theme_root($t) . '/' . $t, 'wp-content/themes/' . $t);
    }
    // 3. Actieve plugins (site + netwerkbreed), zonder Site2go zelf.
    foreach ($plugins as $p) {
        $map_of_bestand = dirname($p) === '.' ? $p : dirname($p);
        $bron = WP_PLUGIN_DIR . '/' . $map_of_bestand;
        if (is_dir($bron)) {
            wm_zip_map($zip, $bron, 'wp-content/plugins/' . $map_of_bestand);
        } elseif (is_file($bron)) {
            $zip->addFile($bron, 'wp-content/plugins/' . $map_of_bestand);
        }
    }
    // 4. Media van deze site (uploads/sites/N -> uploads).
    wm_zip_map($zip, $uploads['basedir'], 'wp-content/uploads');
    // 5. Database, gegevens en installatiescript.
    $zip->addFile($sql, 'site2go-export/database.sql');
    $zip->addFromString('site2go-export/.htaccess', "Require all denied\nDeny from all\n");
    $zip->addFromString('site2go-export/manifest.json', wp_json_encode($manifest, JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES));
    $zip->addFile($installer, 'site2go-installer.php');
    $zip->addFromString('LEESMIJ.txt',
        "Site2go-export van {$oud_url} naar {$manifest['nieuwe_url']}\n\n" .
        "1. Pak dit zip-bestand uit in de webmap (public_html) van het nieuwe domein.\n" .
        "2. Maak een lege MySQL-database met gebruiker aan.\n" .
        "3. Open {$manifest['nieuwe_url']}/site2go-installer.php en vul de databasegegevens in.\n" .
        "Het installatiescript verwijdert zichzelf en de exportgegevens als het klaar is.\n");
    $zip->close();
    @unlink($sql);

    return [
        'bestand'  => basename($zip_pad),
        'grootte'  => filesize($zip_pad),
        'manifest' => $manifest,
    ];
}

function wm_download_export(WP_REST_Request $req) {
    $id  = (int) $req['id'];
    $pad = wm_export_pad($id);
    if (!file_exists($pad)) {
        return new WP_Error('wm_geen_export', 'Er is nog geen export voor deze site. Maak er eerst een.', ['status' => 404]);
    }
    while (ob_get_level()) {
        ob_end_clean();
    }
    header('Content-Type: application/zip');
    header('Content-Length: ' . filesize($pad));
    header('Content-Disposition: attachment; filename="site2go-export-' . $id . '.zip"');
    readfile($pad);
    exit;
}
