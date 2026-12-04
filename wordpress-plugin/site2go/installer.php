<?php
/**
 * Site2go-installatiescript: zet een geëxporteerde klantsite op als losse WordPress.
 *
 * Dit bestand zit in elk exportpakket (site2go-export-N.zip). Gebruik:
 *   - In de browser: pak het zip-bestand uit in public_html van het nieuwe domein en open
 *     https://<domein>/site2go-installer.php. Vul de sleutel en de databasegegevens in.
 *   - Op de commandoregel (SSH):
 *     php site2go-installer.php --sleutel=... --db-host=localhost --db-name=... --db-user=... --db-pass=...
 *     optioneel: --url=https://ander-domein.be  --houd (exportbestanden niet opruimen, voor tests)
 *
 * Wat het doet: database importeren, oude adressen (proefsite) vervangen door het nieuwe domein (ook in
 * geserialiseerde gegevens van plugins zoals WooCommerce), wp-config.php en .htaccess schrijven, en
 * zichzelf + de exportgegevens verwijderen.
 */

const S2G_MAP = __DIR__ . '/site2go-export';

function s2g_manifest() {
    $pad = S2G_MAP . '/manifest.json';
    if (!file_exists($pad)) {
        throw new RuntimeException('site2go-export/manifest.json niet gevonden. Is het zip-bestand volledig uitgepakt, of is de installatie al klaar?');
    }
    return json_decode(file_get_contents($pad), true);
}

/** Vervangt tekst, ook binnen geserialiseerde PHP-gegevens (zodat de lengtes blijven kloppen). */
function s2g_vervang($data, array $paren) {
    if (is_string($data)) {
        $ser = s2g_is_geserialiseerd($data) ? @unserialize($data, ['allowed_classes' => false]) : false;
        if ($ser !== false || $data === 'b:0;') {
            return serialize(s2g_vervang($ser, $paren));
        }
        return strtr($data, $paren);
    }
    if (is_array($data)) {
        $uit = [];
        foreach ($data as $k => $v) {
            $uit[is_string($k) ? strtr($k, $paren) : $k] = s2g_vervang($v, $paren);
        }
        return $uit;
    }
    return $data; // getallen, booleans, objecten van onbekende klassen: ongemoeid laten
}

function s2g_is_geserialiseerd($s) {
    $s = trim($s);
    if ($s === 'N;') {
        return true;
    }
    return (bool) preg_match('/^([adObis]):/', $s) && in_array(substr($s, -1), [';', '}'], true);
}

function s2g_verwijder_map($map) {
    if (!is_dir($map)) {
        return;
    }
    $it = new RecursiveIteratorIterator(new RecursiveDirectoryIterator($map, FilesystemIterator::SKIP_DOTS), RecursiveIteratorIterator::CHILD_FIRST);
    foreach ($it as $f) {
        $f->isDir() ? rmdir($f->getPathname()) : unlink($f->getPathname());
    }
    rmdir($map);
}

function s2g_installeer(array $inv, callable $log) {
    $m = s2g_manifest();
    if (!hash_equals((string) $m['sleutel'], (string) ($inv['sleutel'] ?? ''))) {
        throw new RuntimeException('De sleutel klopt niet. Je vindt ze in Site2go bij de export van deze klant.');
    }
    $nieuw = rtrim($inv['url'] ?: $m['nieuwe_url'], '/');
    if (!preg_match('#^https?://[^/]+$#', $nieuw)) {
        throw new RuntimeException('Ongeldig adres: ' . $nieuw);
    }
    $prefix = $m['prefix'];

    mysqli_report(MYSQLI_REPORT_ERROR | MYSQLI_REPORT_STRICT);
    $db = new mysqli($inv['db_host'], $inv['db_user'], $inv['db_pass'], $inv['db_name']);
    $db->set_charset('utf8mb4');

    // 1. Database importeren (één opdracht per regel, zo schrijft de export ze weg).
    $fh = fopen(S2G_MAP . '/database.sql', 'r');
    $n = 0;
    while (($regel = fgets($fh)) !== false) {
        $regel = rtrim($regel, "\r\n");
        if ($regel === '' || strpos($regel, '--') === 0) {
            continue;
        }
        $db->query($regel);
        $n++;
    }
    fclose($fh);
    $log("Database geïmporteerd ($n opdrachten).");

    // 2. Van Multisite-site naar gewone site.
    $opt = $prefix . 'options';
    $esc = function ($s) use ($db) { return $db->real_escape_string($s); };
    $db->query("DELETE FROM `$opt` WHERE option_name = '{$esc($prefix . 'user_roles')}'");
    $db->query("UPDATE `$opt` SET option_name = '{$esc($prefix . 'user_roles')}' WHERE option_name = '{$esc($m['oude_prefix'] . 'user_roles')}'");
    $db->query("DELETE FROM `$opt` WHERE option_name LIKE 'wm\\_%' OR option_name = 'rewrite_rules' OR option_name LIKE '\\_transient\\_%' OR option_name LIKE '\\_site\\_transient\\_%'");
    $plugins = array_values(array_filter($m['plugins'], function ($p) {
        return strpos($p, 'site2go') === false && file_exists(__DIR__ . '/wp-content/plugins/' . $p);
    }));
    $zet = function ($naam, $waarde) use ($db, $opt, $esc) {
        $db->query("INSERT INTO `$opt` (option_name, option_value, autoload) VALUES ('{$esc($naam)}', '{$esc($waarde)}', 'yes')
                    ON DUPLICATE KEY UPDATE option_value = VALUES(option_value)");
    };
    $zet('active_plugins', serialize($plugins));
    $zet('blog_public', '1');
    $zet('upload_path', '');
    $zet('upload_url_path', '');
    $log('Instellingen omgezet naar een gewone WordPress (' . count($plugins) . ' plugins actief).');

    // 3. Adressen vervangen: proefsite -> nieuw domein, uploads/sites/N -> uploads.
    $oud_host   = parse_url($m['oude_url'], PHP_URL_HOST);
    $nieuw_host = substr($nieuw, strpos($nieuw, '//') + 2);   // host, met poort als die er is
    $oud_uploads_pad = parse_url($m['oude_uploads_url'], PHP_URL_PATH);   // /wp-content/uploads/sites/5
    $paren = [];
    foreach (['https://', 'http://', '//'] as $schema) {
        $paren[$schema . $oud_host . $oud_uploads_pad] = ($schema === '//' ? '//' . $nieuw_host : $nieuw) . '/wp-content/uploads';
    }
    $paren['https://' . $oud_host] = $nieuw;
    $paren['http://' . $oud_host]  = $nieuw;
    $paren['//' . $oud_host]       = '//' . $nieuw_host;
    foreach ($paren as $van => $naar) {   // ook JSON-varianten (blokeditor, WooCommerce): https:\/\/...
        $paren[str_replace('/', '\\/', $van)] = str_replace('/', '\\/', $naar);
    }

    $aangepast = 0;
    $tabellen = $db->query("SHOW TABLES LIKE '" . $esc(addcslashes($prefix, '_%')) . "%'")->fetch_all();
    foreach ($tabellen as [$tabel]) {
        $sleutels = array_column($db->query("SHOW KEYS FROM `$tabel` WHERE Key_name = 'PRIMARY'")->fetch_all(MYSQLI_ASSOC), 'Column_name');
        if (!$sleutels) {
            continue;
        }
        $tekst = [];
        foreach ($db->query("SHOW COLUMNS FROM `$tabel`")->fetch_all(MYSQLI_ASSOC) as $k) {
            if (preg_match('/char|text/i', $k['Type']) && !in_array($k['Field'], $sleutels, true)) {
                $tekst[] = $k['Field'];
            }
        }
        if (!$tekst) {
            continue;
        }
        $waar = implode(' OR ', array_map(function ($k) use ($esc, $oud_host) {
            return "`$k` LIKE '%" . $esc(addcslashes($oud_host, '_%')) . "%'";
        }, $tekst));
        $sel = '`' . implode('`,`', array_merge($sleutels, $tekst)) . '`';
        $res = $db->query("SELECT $sel FROM `$tabel` WHERE $waar", MYSQLI_USE_RESULT);
        $rijen = $res->fetch_all(MYSQLI_ASSOC);
        $res->free();
        foreach ($rijen as $rij) {
            $set = [];
            foreach ($tekst as $k) {
                if ($rij[$k] === null) {
                    continue;
                }
                $nieuw_waarde = s2g_vervang($rij[$k], $paren);
                if ($nieuw_waarde !== $rij[$k]) {
                    $set[] = "`$k` = '" . $esc($nieuw_waarde) . "'";
                }
            }
            if ($set) {
                $w = implode(' AND ', array_map(function ($s) use ($rij, $esc) { return "`$s` = '" . $esc($rij[$s]) . "'"; }, $sleutels));
                $db->query("UPDATE `$tabel` SET " . implode(', ', $set) . " WHERE $w");
                $aangepast++;
            }
        }
    }
    $zet('home', $nieuw);
    $zet('siteurl', $nieuw);
    $log("Adressen aangepast naar $nieuw ($aangepast rijen).");

    // 4. wp-config.php en .htaccess.
    $zout = '';
    foreach (['AUTH_KEY', 'SECURE_AUTH_KEY', 'LOGGED_IN_KEY', 'NONCE_KEY', 'AUTH_SALT', 'SECURE_AUTH_SALT', 'LOGGED_IN_SALT', 'NONCE_SALT'] as $s) {
        $zout .= "define('$s', " . var_export(bin2hex(random_bytes(32)), true) . ");\n";
    }
    $config = "<?php\n// Gemaakt door het Site2go-installatiescript op " . date('c') . "\n"
        . "define('DB_NAME', " . var_export($inv['db_name'], true) . ");\n"
        . "define('DB_USER', " . var_export($inv['db_user'], true) . ");\n"
        . "define('DB_PASSWORD', " . var_export($inv['db_pass'], true) . ");\n"
        . "define('DB_HOST', " . var_export($inv['db_host'], true) . ");\n"
        . "define('DB_CHARSET', 'utf8mb4');\ndefine('DB_COLLATE', '');\n"
        . $zout
        . "\$table_prefix = " . var_export($prefix, true) . ";\n"
        . "define('WP_DEBUG', false);\n"
        . "if (!defined('ABSPATH')) { define('ABSPATH', __DIR__ . '/'); }\n"
        . "require_once ABSPATH . 'wp-settings.php';\n";
    file_put_contents(__DIR__ . '/wp-config.php', $config);
    if (!file_exists(__DIR__ . '/.htaccess')) {
        file_put_contents(__DIR__ . '/.htaccess', "# BEGIN WordPress\n<IfModule mod_rewrite.c>\nRewriteEngine On\nRewriteBase /\n"
            . "RewriteRule ^index\\.php$ - [L]\nRewriteCond %{REQUEST_FILENAME} !-f\nRewriteCond %{REQUEST_FILENAME} !-d\n"
            . "RewriteRule . /index.php [L]\n</IfModule>\n# END WordPress\n");
    }
    $log('wp-config.php en .htaccess geschreven.');

    // 5. Opruimen: de export bevat de volledige database, die mag niet blijven staan.
    if (empty($inv['houd'])) {
        s2g_verwijder_map(S2G_MAP);
        foreach (glob(__DIR__ . '/site2go-export*.zip') as $z) {
            unlink($z);
        }
        @unlink(__DIR__ . '/LEESMIJ.txt');
        @unlink(__FILE__);
        $log('Exportbestanden en dit installatiescript verwijderd.');
    }
    return $nieuw;
}

if (defined('S2G_TEST')) {
    return; // enkel de functies laden (voor de tests)
}

/* ---------------------------------------------------------------- commandoregel */
if (PHP_SAPI === 'cli') {
    $o = getopt('', ['sleutel:', 'db-host:', 'db-name:', 'db-user:', 'db-pass:', 'url::', 'houd']);
    try {
        $url = s2g_installeer([
            'sleutel' => $o['sleutel'] ?? '', 'db_host' => $o['db-host'] ?? 'localhost', 'db_name' => $o['db-name'] ?? '',
            'db_user' => $o['db-user'] ?? '', 'db_pass' => $o['db-pass'] ?? '', 'url' => $o['url'] ?? '', 'houd' => isset($o['houd']),
        ], function ($t) { echo $t, "\n"; });
        echo "Klaar: $url\n";
        exit(0);
    } catch (Throwable $e) {
        fwrite(STDERR, 'Fout: ' . $e->getMessage() . "\n");
        exit(1);
    }
}

/* ---------------------------------------------------------------- browser */
header('Content-Type: text/html; charset=utf-8');
header('X-Robots-Tag: noindex');
$h = function ($s) { return htmlspecialchars((string) $s, ENT_QUOTES, 'UTF-8'); };
$meldingen = [];
$fout = null;
$klaar = null;
try {
    $m = s2g_manifest();
} catch (Throwable $e) {
    $m = null;
    $fout = $e->getMessage();
}
if ($m && $_SERVER['REQUEST_METHOD'] === 'POST') {
    try {
        @set_time_limit(0);
        $klaar = s2g_installeer([
            'sleutel' => $_POST['sleutel'] ?? '', 'db_host' => $_POST['db_host'] ?? 'localhost', 'db_name' => $_POST['db_name'] ?? '',
            'db_user' => $_POST['db_user'] ?? '', 'db_pass' => $_POST['db_pass'] ?? '', 'url' => $_POST['url'] ?? '',
        ], function ($t) use (&$meldingen) { $meldingen[] = $t; });
    } catch (Throwable $e) {
        $fout = $e->getMessage();
    }
}
?><!doctype html><html lang="nl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Site2go-installatie</title>
<style>body{font:16px/1.5 system-ui,sans-serif;max-width:560px;margin:5vh auto;padding:0 16px;color:#1f2430}
label{display:block;font-weight:600;margin-top:12px}input{width:100%;box-sizing:border-box;padding:8px;font:inherit}
button{margin-top:16px;padding:10px 20px;font:inherit;font-weight:600;background:#2f5bea;color:#fff;border:0;border-radius:6px}
.fout{background:#fdecea;padding:10px}.ok{background:#e8f6ee;padding:10px}</style></head><body>
<h1>Site2go-installatie</h1>
<?php if ($fout): ?><p class="fout"><?= $h($fout) ?></p><?php endif; ?>
<?php if ($klaar): ?>
  <div class="ok"><p><strong>Klaar.</strong> De website staat op <a href="<?= $h($klaar) ?>"><?= $h($klaar) ?></a>.</p>
  <ul><?php foreach ($meldingen as $t): ?><li><?= $h($t) ?></li><?php endforeach; ?></ul>
  <p>Log in op <a href="<?= $h($klaar) ?>/wp-admin/"><?= $h($klaar) ?>/wp-admin/</a> met je gewone gegevens.</p></div>
<?php elseif ($m): ?>
  <p>Je zet <strong><?= $h($m['oude_url']) ?></strong> over naar dit domein. Maak eerst een lege database aan in het hostingpaneel.</p>
  <form method="post">
    <label>Sleutel (staat in Site2go bij deze klant)</label><input name="sleutel" required autocomplete="off">
    <label>Adres van de nieuwe site</label><input name="url" value="<?= $h($m['nieuwe_url']) ?>">
    <label>Databaseserver</label><input name="db_host" value="localhost">
    <label>Databasenaam</label><input name="db_name" required>
    <label>Databasegebruiker</label><input name="db_user" required>
    <label>Wachtwoord database</label><input name="db_pass" type="password">
    <button>Installeer</button>
  </form>
<?php endif; ?>
</body></html>
