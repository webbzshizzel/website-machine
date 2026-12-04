"""Maakt het WordPress-thema 'site2go' (alleen voor de hoofdsite site2go.be) uit dezelfde bronbestanden.
Resultaat: ../wp-thema/site2go/ en ../wp-thema/site2go.zip"""
import pathlib, sys, shutil, re, zipfile
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from onderdelen import kop, voet, CONCEPT_BALK, legal_nav

HIER = pathlib.Path(__file__).parent
ROOT = HIER.parent
DOEL = ROOT / "wp-thema" / "site2go"
TD = "/wp-content/themes/site2go"

SLUGS = {"start.html": "start", "privacy.html": "privacy", "voorwaarden.html": "algemene-voorwaarden", "cookies.html": "cookies"}


def links(html):
    html = html.replace('href="#top"', 'href="/"')
    html = re.sub(r'href="index\.html#', 'href="/#', html)
    html = html.replace('href="index.html"', 'href="/"')
    for f, slug in SLUGS.items():
        html = html.replace(f'href="{f}"', f'href="/{slug}/"')
    html = html.replace('href="voorbeelden/', f'href="{TD}/voorbeelden/')
    html = html.replace('src="img/', f'src="{TD}/img/')
    html = html.replace('src="voorbeelden/', f'src="{TD}/voorbeelden/')
    return html


if DOEL.exists():
    shutil.rmtree(DOEL)
(DOEL / "inhoud").mkdir(parents=True)

# kop en voet
k = links(kop("x", "x", "index.html"))
k = re.sub(r"<title>.*?<meta name=\"robots\"[^>]*>(<!--.*?-->)?\n", "", k, flags=re.S)
k = k.replace('<link rel="stylesheet" href="style.css">', "<?php wp_head(); ?>")
k = re.sub(r'<link rel="icon".*\n', f'<link rel="icon" href="{TD}/img/site2go-icoon.svg" type="image/svg+xml">\n', k)
k = k.replace("<html lang=\"nl-BE\">", "<html <?php language_attributes(); ?>>")
k = k.replace("<body>", "<body <?php body_class(); ?>>")
(DOEL / "header.php").write_text(k, encoding="utf-8")
v = links(voet()).replace("</body>", "<?php wp_footer(); ?>\n</body>")
(DOEL / "footer.php").write_text(v, encoding="utf-8")

# pagina-inhoud
for naam in ["index.html", "start.html", "privacy.html", "voorwaarden.html", "cookies.html"]:
    inhoud = (HIER / "paginas" / naam).read_text(encoding="utf-8")
    inhoud = inhoud.replace("{{CONCEPT_BALK}}", CONCEPT_BALK).replace("{{LEGAL_NAV}}", legal_nav(naam))
    (DOEL / "inhoud" / naam).write_text(links(inhoud), encoding="utf-8")

# css met thema-kop
css = (ROOT / "style.css").read_text(encoding="utf-8")
kopcss = """/*
Theme Name: Site2go
Description: Thema voor de hoofdsite site2go.be (alleen voor de hoofdsite, niet voor klantensites).
Version: 1.0.0
Author: Site2go
Text Domain: site2go
License: GPLv2 or later
*/
/* Tijdens het aanmelden toont WordPress een balk bovenaan: schuif de kopbalk mee. */
.admin-bar .kopbalk{top:32px}@media (max-width:782px){.admin-bar .kopbalk{top:46px}}
"""
(DOEL / "style.css").write_text(kopcss + css, encoding="utf-8")

for d in ["img", "fonts", "voorbeelden"]:
    shutil.copytree(ROOT / d, DOEL / d)

(DOEL / "functions.php").write_text(r"""<?php
/* Site2go hoofdsite-thema. Bij activeren maakt het de pagina's aan (als ze nog niet bestaan)
   en zet het de homepage. Bestaande pagina's worden nooit overschreven. */
if ( ! defined( 'ABSPATH' ) ) { exit; }

add_action( 'after_setup_theme', function () {
	add_theme_support( 'title-tag' );
} );

add_action( 'wp_enqueue_scripts', function () {
	wp_enqueue_style( 'site2go', get_stylesheet_uri(), array(), wp_get_theme()->get( 'Version' ) );
	wp_enqueue_script( 'site2go-menu', get_template_directory_uri() . '/menu.js', array(), wp_get_theme()->get( 'Version' ), true );
} );

add_action( 'wp_head', function () {
	if ( is_front_page() ) {
		echo '<meta name="description" content="Beantwoord een paar vragen en krijg je eigen website. Bekijk hem 7 dagen gratis als proefsite en hou hem met je eigen domeinnaam.">' . "\n";
	}
}, 1 );

function site2go_inhoud( $bestand ) {
	$html = file_get_contents( get_template_directory() . '/inhoud/' . $bestand );
	return "<!-- wp:html -->\n" . $html . "\n<!-- /wp:html -->";
}

function site2go_maak_paginas() {
	$paginas = array(
		'home'                 => array( 'Home', 'index.html' ),
		'start'                => array( 'Start je site', 'start.html' ),
		'privacy'              => array( 'Privacyverklaring', 'privacy.html' ),
		'algemene-voorwaarden' => array( 'Algemene voorwaarden', 'voorwaarden.html' ),
		'cookies'              => array( 'Cookiebeleid', 'cookies.html' ),
	);
	$ids = array();
	foreach ( $paginas as $slug => $p ) {
		$bestaand = get_page_by_path( $slug, OBJECT, 'page' );
		if ( $bestaand ) {
			$ids[ $slug ] = $bestaand->ID;
			continue;
		}
		$ids[ $slug ] = wp_insert_post( array(
			'post_type'    => 'page',
			'post_status'  => 'publish',
			'post_title'   => $p[0],
			'post_name'    => $slug,
			'post_content' => site2go_inhoud( $p[1] ),
		) );
	}
	if ( ! empty( $ids['home'] ) && ! is_wp_error( $ids['home'] ) ) {
		update_option( 'show_on_front', 'page' );
		update_option( 'page_on_front', (int) $ids['home'] );
	}
	if ( ! empty( $ids['privacy'] ) && ! is_wp_error( $ids['privacy'] ) ) {
		update_option( 'wp_page_for_privacy_policy', (int) $ids['privacy'] );
	}
	if ( get_option( 'permalink_structure' ) === '' ) {
		update_option( 'permalink_structure', '/%postname%/' );
	}
	flush_rewrite_rules();
}
add_action( 'after_switch_theme', 'site2go_maak_paginas' );

/* Alleen bedoeld voor de hoofdsite van het netwerk. */
add_action( 'admin_notices', function () {
	if ( is_multisite() && ! is_main_site() ) {
		echo '<div class="notice notice-warning"><p>Het Site2go-thema is bedoeld voor de hoofdsite site2go.be, niet voor klantensites.</p></div>';
	}
} );
""", encoding="utf-8")

sjabloon = """<?php get_header(); ?>
<?php while ( have_posts() ) : the_post(); ?>
<?php if ( is_front_page() || is_page( array( 'start', 'privacy', 'algemene-voorwaarden', 'cookies' ) ) ) : the_content(); else : ?>
<article class="pagina"><div class="wrap"><h1><?php the_title(); ?></h1><?php the_content(); ?></div></article>
<?php endif; endwhile; ?>
<?php if ( ! have_posts() ) : ?>
<section class="pagina"><div class="wrap"><div class="leeg"><h1>Pagina niet gevonden</h1><p>Deze pagina bestaat niet (meer).</p><p><a class="knop" href="/">Naar de homepage</a></p></div></div></section>
<?php endif; ?>
<?php get_footer(); ?>
"""
(DOEL / "index.php").write_text(sjabloon, encoding="utf-8")
(DOEL / "404.php").write_text("""<?php get_header(); ?>
<section class="pagina"><div class="wrap"><div class="leeg"><h1>Pagina niet gevonden</h1><p>Deze pagina bestaat niet (meer).</p><p><a class="knop" href="/">Naar de homepage</a></p></div></div></section>
<?php get_footer(); ?>
""", encoding="utf-8")

# menu-script uit de voettekst halen naar een bestand
f = (DOEL / "footer.php").read_text(encoding="utf-8")
m = re.search(r"<script>(.*?)</script>\n", f, flags=re.S)
(DOEL / "menu.js").write_text(m.group(1) + "\n", encoding="utf-8")
(DOEL / "footer.php").write_text(f.replace(m.group(0), ""), encoding="utf-8")

zp = ROOT / "wp-thema" / "site2go.zip"
with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
    for p in sorted(DOEL.rglob("*")):
        if p.is_file():
            z.write(p, "site2go/" + str(p.relative_to(DOEL)))
print("thema klaar:", zp, zp.stat().st_size, "bytes")
