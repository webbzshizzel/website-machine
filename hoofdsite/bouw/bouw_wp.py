"""Maakt het WordPress-thema 'site2go' (alleen voor de hoofdsite site2go.be) uit dezelfde bronbestanden,
in het Nederlands (/) en het Frans (/fr/).
Resultaat: ../wp-thema/site2go/ en ../wp-thema/site2go.zip"""
import pathlib, sys, shutil, zipfile, json
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from onderdelen import kop, voet, vul_in, PAGINAS, BRON, Bouw

VERSIE = "2.0.0"
DOMEIN = "https://site2go.be"
HIER = pathlib.Path(__file__).parent
ROOT = HIER.parent
DOEL = ROOT / "wp-thema" / "site2go"

b = Bouw(wp=True)

if DOEL.exists():
    shutil.rmtree(DOEL)
for d in ("inhoud/nl", "inhoud/fr", "kop"):
    (DOEL / d).mkdir(parents=True)


def absolute_alternates(html):
    # hreflang-links moeten volledige adressen zijn
    return html.replace('hreflang="nl-BE" href="/', f'hreflang="nl-BE" href="{DOMEIN}/').replace(
        'hreflang="fr-BE" href="/', f'hreflang="fr-BE" href="{DOMEIN}/')


# kop per taal en pagina (de taalknop wijst telkens naar dezelfde pagina in de andere taal)
for taal in ("nl", "fr"):
    for sleutel in BRON:
        k = kop(taal, sleutel, b)
        # alternates alleen in de <head>, niet de taalknoppen in het menu
        head, rest = k.split("</head>", 1)
        (DOEL / "kop" / f"{taal}-{sleutel}.php").write_text(absolute_alternates(head) + "</head>" + rest, encoding="utf-8")
    # kop voor andere WordPress-pagina's (bv. een blogbericht): ankers naar de homepage, geen alternates
    k = kop(taal, "start", b)
    head, rest = k.split("</head>", 1)
    head = "\n".join(r for r in head.split("\n") if 'rel="alternate"' not in r)
    ander = "fr" if taal == "nl" else "nl"
    rest = rest.replace(f'href="{PAGINAS[ander]["start"][1]}"', f'href="{PAGINAS[ander]["home"][1]}"')
    (DOEL / "kop" / f"{taal}-overig.php").write_text(head + "</head>" + rest, encoding="utf-8")
    (DOEL / "kop" / f"voet-{taal}.php").write_text(voet(taal, b), encoding="utf-8")

# pagina-inhoud
for taal in ("nl", "fr"):
    for sleutel, bron in BRON.items():
        inhoud = vul_in((HIER / "paginas" / taal / bron).read_text(encoding="utf-8"), taal, sleutel, b)
        (DOEL / "inhoud" / taal / bron).write_text(inhoud, encoding="utf-8")

# css met thema-kop
css = (ROOT / "style.css").read_text(encoding="utf-8")
kopcss = f"""/*
Theme Name: Site2go
Description: Thema voor de hoofdsite site2go.be in het Nederlands en het Frans (alleen voor de hoofdsite, niet voor klantensites).
Version: {VERSIE}
Author: Site2go
Text Domain: site2go
License: GPLv2 or later
*/
/* Tijdens het aanmelden toont WordPress een balk bovenaan: schuif de kopbalk mee. */
.admin-bar .kopbalk{{top:32px}}@media (max-width:782px){{.admin-bar .kopbalk{{top:46px}}}}
"""
(DOEL / "style.css").write_text(kopcss + css, encoding="utf-8")

for d in ["img", "fonts", "voorbeelden"]:
    shutil.copytree(ROOT / d, DOEL / d)

(DOEL / "menu.js").write_text("""document.querySelectorAll(".live").forEach(el=>{const w=+el.dataset.w;const f=()=>el.style.setProperty("--s",el.clientWidth/w);f();new ResizeObserver(f).observe(el)});
document.querySelectorAll(".menu a").forEach(a=>a.addEventListener("click",()=>{document.getElementById("menu-knop").checked=false}))
""", encoding="utf-8")

# kaart van de pagina's voor PHP: pad -> [taal, sleutel, titel, beschrijving, bronbestand, paginatitel in WP]
WP_TITELS = {
    "nl": {"home": "Home", "start": "Start je briefing", "privacy": "Privacyverklaring", "voorwaarden": "Algemene voorwaarden",
           "verwerker": "Verwerkersovereenkomst", "cookies": "Cookiebeleid"},
    "fr": {"home": "Accueil (FR)", "start": "Commencer le briefing", "privacy": "Politique de confidentialité",
           "voorwaarden": "Conditions générales", "verwerker": "Accord de sous-traitance", "cookies": "Politique cookies"},
}
kaart = {}
for taal in ("nl", "fr"):
    for sleutel, bron in BRON.items():
        _, pad, titel, besch = PAGINAS[taal][sleutel]
        kaart[pad.strip("/") or "home"] = [taal, sleutel, titel, besch, f"{taal}/{bron}", WP_TITELS[taal][sleutel]]
php_kaart = json.dumps(kaart, ensure_ascii=False, indent=1)

(DOEL / "functions.php").write_text(r"""<?php
/* Site2go hoofdsite-thema (NL + FR).
   Pagina's: NL op /, FR onder /fr/ (kindpagina's van de pagina "fr").
   Bij activeren of bij een nieuwe themaversie maakt het thema de pagina's aan en zet het de teksten
   uit de themabestanden erin. WordPress bewaart de vorige tekst als revisie (Pagina > Revisies). */
if ( ! defined( 'ABSPATH' ) ) { exit; }

define( 'SITE2GO_THEMA_VERSIE', '""" + VERSIE + r"""' );

function site2go_kaart() {
	static $k = null;
	if ( null === $k ) {
		$k = json_decode( '""" + php_kaart.replace("\\", "\\\\").replace("'", "\\'") + r"""', true );
	}
	return $k;
}

/* Welke pagina van de kaart is dit? Geeft [taal, sleutel, ...] of null. */
function site2go_huidige() {
	if ( is_front_page() ) {
		return site2go_kaart()['home'];
	}
	if ( is_page() ) {
		$pad = get_page_uri( get_queried_object_id() );
		$k   = site2go_kaart();
		if ( isset( $k[ $pad ] ) ) {
			return $k[ $pad ];
		}
		if ( 0 === strpos( $pad, 'fr/' ) || 'fr' === $pad ) {
			return array( 'fr', 'overig' );
		}
	}
	return null;
}

function site2go_kop() {
	$h = site2go_huidige();
	$bestand = $h ? $h[0] . '-' . $h[1] : 'nl-overig';
	include get_template_directory() . '/kop/' . $bestand . '.php';
}

function site2go_voet() {
	$h = site2go_huidige();
	include get_template_directory() . '/kop/voet-' . ( $h ? $h[0] : 'nl' ) . '.php';
}

add_action( 'after_setup_theme', function () {
	add_theme_support( 'title-tag' );
} );

add_filter( 'pre_get_document_title', function ( $titel ) {
	$h = site2go_huidige();
	return ( $h && isset( $h[2] ) ) ? $h[2] : $titel;
} );

add_action( 'wp_enqueue_scripts', function () {
	wp_enqueue_style( 'site2go', get_stylesheet_uri(), array(), SITE2GO_THEMA_VERSIE );
	wp_enqueue_script( 'site2go-menu', get_template_directory_uri() . '/menu.js', array(), SITE2GO_THEMA_VERSIE, true );
} );

add_action( 'wp_head', function () {
	$h = site2go_huidige();
	if ( $h && isset( $h[3] ) ) {
		echo '<meta name="description" content="' . esc_attr( $h[3] ) . '">' . "\n";
	}
	echo '<link rel="icon" href="' . esc_url( get_template_directory_uri() . '/img/site2go-icoon.svg' ) . '" type="image/svg+xml">' . "\n";
}, 1 );

function site2go_inhoud( $bestand ) {
	$html = file_get_contents( get_template_directory() . '/inhoud/' . $bestand );
	return "<!-- wp:html -->\n" . $html . "\n<!-- /wp:html -->";
}

/* Maakt de pagina's aan of zet de teksten van het thema erin. */
function site2go_maak_paginas() {
	$ids = array();
	$kaart = site2go_kaart();
	/* eerst de pagina's zonder ouder (NL en de FR-homepage 'fr'), dan de FR-kindpagina's */
	uksort( $kaart, function ( $a, $b ) { return substr_count( $a, '/' ) - substr_count( $b, '/' ); } );
	foreach ( $kaart as $pad => $p ) {
		$slug   = ( 'home' === $pad ) ? 'home' : basename( $pad );
		$ouder  = ( false !== strpos( $pad, '/' ) ) ? ( $ids['fr'] ?? 0 ) : 0;
		$bestaand = get_page_by_path( 'home' === $pad ? 'home' : $pad, OBJECT, 'page' );
		$data = array(
			'post_type'    => 'page',
			'post_status'  => 'publish',
			'post_title'   => $p[5],
			'post_name'    => $slug,
			'post_parent'  => $ouder,
			'post_content' => site2go_inhoud( $p[4] ),
		);
		if ( $bestaand ) {
			$data['ID'] = $bestaand->ID;
			$ids[ $pad ] = wp_update_post( wp_slash( $data ) );
		} else {
			$ids[ $pad ] = wp_insert_post( wp_slash( $data ) );
		}
	}
	/* oude slug van de startpagina bleef 'start': de NL-titel is nu 'Start je briefing' */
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
	update_option( 'site2go_thema_versie', SITE2GO_THEMA_VERSIE );
	flush_rewrite_rules();
}
add_action( 'after_switch_theme', 'site2go_maak_paginas' );

/* Nieuwe themaversie geüpload? Dan de teksten bijwerken (vorige tekst blijft als revisie bewaard). */
add_action( 'admin_init', function () {
	if ( is_main_site() && current_user_can( 'edit_pages' ) && get_option( 'site2go_thema_versie' ) !== SITE2GO_THEMA_VERSIE ) {
		site2go_maak_paginas();
	}
} );

/* Alleen bedoeld voor de hoofdsite van het netwerk. */
add_action( 'admin_notices', function () {
	if ( is_multisite() && ! is_main_site() ) {
		echo '<div class="notice notice-warning"><p>Het Site2go-thema is bedoeld voor de hoofdsite site2go.be, niet voor klantensites.</p></div>';
	}
} );
""", encoding="utf-8")

sjabloon = """<?php site2go_kop(); ?>
<?php while ( have_posts() ) : the_post(); ?>
<?php if ( site2go_huidige() && 'overig' !== ( site2go_huidige()[1] ?? '' ) ) : the_content(); else : ?>
<article class="pagina"><div class="wrap"><h1><?php the_title(); ?></h1><?php the_content(); ?></div></article>
<?php endif; endwhile; ?>
<?php if ( ! have_posts() ) : ?>
<section class="pagina"><div class="wrap"><div class="leeg"><h1>Pagina niet gevonden</h1><p>Deze pagina bestaat niet (meer).</p><p><a class="knop" href="/">Naar de homepage</a></p></div></div></section>
<?php endif; ?>
<?php site2go_voet(); ?>
"""
(DOEL / "index.php").write_text(sjabloon, encoding="utf-8")
(DOEL / "404.php").write_text("""<?php site2go_kop(); ?>
<section class="pagina"><div class="wrap"><div class="leeg"><h1>Pagina niet gevonden · Page introuvable</h1><p>Deze pagina bestaat niet (meer). Cette page n'existe pas (ou plus).</p><p><a class="knop" href="/">Naar de homepage</a> <a class="knop licht" href="/fr/">Vers l'accueil</a></p></div></div></section>
<?php site2go_voet(); ?>
""", encoding="utf-8")

zp = ROOT / "wp-thema" / "site2go.zip"
with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
    for p in sorted(DOEL.rglob("*")):
        if p.is_file():
            z.write(p, "site2go/" + str(p.relative_to(DOEL)))
print("thema klaar:", zp, zp.stat().st_size, "bytes")
