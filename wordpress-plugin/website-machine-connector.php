<?php
/**
 * Plugin Name: Website Machine Connector
 * Description: Laat de Website Machine klantsites aanmaken op een subdomein van dit Multisite-netwerk en ze na betaling verhuizen naar een eigen domein.
 * Version: 0.1.0
 * Network: true
 *
 * Installeren: zet dit bestand in wp-content/mu-plugins/ (dan is het altijd actief op het hele netwerk).
 * Toegang: enkel een netwerkbeheerder (super admin), via een applicatiewachtwoord.
 */

if (!defined('ABSPATH')) {
    exit;
}

const WM_STATUS_OPTIE = 'wm_status';      // 'proef' of 'live'
const WM_KLANT_OPTIE  = 'wm_klant_id';

add_action('rest_api_init', function () {
    $mag = function () {
        return is_multisite() && current_user_can('manage_network');
    };

    register_rest_route('wm/v1', '/sites', [
        [
            'methods'             => 'GET',
            'permission_callback' => $mag,
            'callback'            => 'wm_lijst_sites',
        ],
        [
            'methods'             => 'POST',
            'permission_callback' => $mag,
            'callback'            => 'wm_maak_site',
            'args'                => [
                'subdomein' => ['required' => true, 'type' => 'string'],
                'titel'     => ['required' => true, 'type' => 'string'],
                'klant_id'  => ['required' => false, 'type' => 'string'],
            ],
        ],
    ]);

    register_rest_route('wm/v1', '/sites/(?P<id>\d+)/domein', [
        'methods'             => 'POST',
        'permission_callback' => $mag,
        'callback'            => 'wm_verhuis_site',
        'args'                => [
            'domein' => ['required' => true, 'type' => 'string'],
        ],
    ]);
});

function wm_site_info($site) {
    $id = (int) $site->blog_id;
    return [
        'id'       => $id,
        'domein'   => $site->domain,
        'url'      => get_home_url($id, '/'),
        'status'   => get_blog_option($id, WM_STATUS_OPTIE, 'onbekend'),
        'klant_id' => get_blog_option($id, WM_KLANT_OPTIE, ''),
    ];
}

function wm_lijst_sites() {
    $sites = get_sites(['number' => 500]);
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

function wm_verhuis_site(WP_REST_Request $req) {
    $id   = (int) $req['id'];
    $site = get_site($id);
    if (!$site || $id === (int) get_main_site_id()) {
        return new WP_Error('wm_niet_gevonden', 'Site niet gevonden.', ['status' => 404]);
    }
    $nieuw = strtolower(trim($req['domein']));
    $nieuw = preg_replace('#^https?://#', '', $nieuw);
    $nieuw = rtrim($nieuw, '/');
    if (!preg_match('/^([a-z0-9-]+\.)+[a-z]{2,}$/', $nieuw)) {
        return new WP_Error('wm_ongeldig', 'Ongeldige domeinnaam.', ['status' => 400]);
    }
    if (domain_exists($nieuw, '/')) {
        return new WP_Error('wm_bestaat', "Het domein $nieuw is al in gebruik op dit netwerk.", ['status' => 409]);
    }

    $oud_url  = untrailingslashit(get_home_url($id));
    $schema   = wp_parse_url($oud_url, PHP_URL_SCHEME) ?: 'https';
    $nieuw_url = $schema . '://' . $nieuw;

    $res = wp_update_site($id, ['domain' => $nieuw, 'path' => '/', 'public' => 1]);
    if (is_wp_error($res)) {
        return $res;
    }

    switch_to_blog($id);
    update_option('home', $nieuw_url);
    update_option('siteurl', $nieuw_url);
    update_option('blog_public', 1);
    update_option(WM_STATUS_OPTIE, 'live');
    // Links in de inhoud mee aanpassen.
    global $wpdb;
    $wpdb->query($wpdb->prepare(
        "UPDATE {$wpdb->posts} SET post_content = REPLACE(post_content, %s, %s)",
        $oud_url, $nieuw_url
    ));
    restore_current_blog();
    clean_blog_cache($id);

    return wm_site_info(get_site($id));
}

// Proefsites: duidelijke balk bovenaan voor bezoekers.
add_action('wp_body_open', function () {
    if (!is_multisite() || get_option(WM_STATUS_OPTIE) !== 'proef') {
        return;
    }
    echo '<div style="background:#111;color:#fff;text-align:center;padding:8px;font:14px/1.4 sans-serif">'
        . esc_html__('Voorbeeldsite: deze website is nog in opbouw en niet publiek.', 'website-machine')
        . '</div>';
});
