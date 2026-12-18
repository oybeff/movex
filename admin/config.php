<?php
/**
 * Admin Panel Configuration
 * Movex GO Admin Panel - Database va API sozlamalari
 */

// Muhit: APP_ENV=development bo'lgandagina xatolar ekranga chiqadi.
// Ilgari display_errors doim yoqilgan edi — bu prodda tashqi odamga
// stek va baza haqidagi ma'lumotni ko'rsatib qo'yardi.
define('IS_DEV', getenv('APP_ENV') === 'development');

error_reporting(E_ALL);
ini_set('display_errors', IS_DEV ? '1' : '0');
ini_set('log_errors', '1');

// Session sozlamalari
ini_set('session.cookie_httponly', 1);
ini_set('session.use_only_cookies', 1);
// HTTPS aniqlansa — cookie faqat shifrlangan ulanish orqali yuboriladi.
// Ilgari bu doim 0 edi, ya'ni prod HTTPS da ham sessiya ochiq HTTP orqali
// ketishi va o'g'irlanishi mumkin edi.
$isHttps = (!empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off')
    || (($_SERVER['HTTP_X_FORWARDED_PROTO'] ?? '') === 'https')
    || (($_SERVER['SERVER_PORT'] ?? '') == 443);
ini_set('session.cookie_secure', $isHttps ? '1' : '0');
ini_set('session.cookie_samesite', 'Strict');

// Timezone
date_default_timezone_set('Asia/Tashkent');

// Database Configuration
//
// Ulanish sozlamalari backend'ning .env faylidagi DATABASE_URL dan olinadi —
// ilova aynan shundan foydalanadi, ya'ni ikkinchi manba bo'lmaydi.
//
// Ilgari bu yerda faqat POSTGRES_* o'zgaruvchilari o'qilardi. Ular .env da
// yo'q, shuning uchun adminka standart qiymatlarga tushardi — foydalanuvchi
// "shohruxbek", boshqa mashinadan qolgan — va butun panel
// "role does not exist" bilan yiqilardi.
$movexDb = ['host' => 'localhost', 'port' => '5432',
            'name' => 'movex_go', 'user' => get_current_user(), 'pass' => ''];

// Butun .env bir marta o'qiladi: ilgari bu yerda faqat DATABASE_URL
// satri izlanardi, va keyin kerak bo'lgan har bir qiymat uchun fayl
// yana bir marta ko'rib chiqilishi kerak bo'lardi.
$movexEnv = [];
$movexEnvFile = dirname(__DIR__) . '/backend/.env';
if (is_readable($movexEnvFile)) {
    foreach (file($movexEnvFile, FILE_IGNORE_NEW_LINES | FILE_SKIP_EMPTY_LINES) as $line) {
        $line = ltrim($line);
        if ($line === '' || $line[0] === '#' || strpos($line, '=') === false) {
            continue;
        }
        [$key, $value] = explode('=', $line, 2);
        $movexEnv[trim($key)] = trim($value, " \t\"'");
    }
}

if (!empty($movexEnv['DATABASE_URL'])) {
    $parts = parse_url($movexEnv['DATABASE_URL']);
    if ($parts !== false) {
        if (!empty($parts['host'])) $movexDb['host'] = $parts['host'];
        if (!empty($parts['port'])) $movexDb['port'] = (string)$parts['port'];
        if (!empty($parts['user'])) $movexDb['user'] = urldecode($parts['user']);
        if (isset($parts['pass'])) $movexDb['pass'] = urldecode($parts['pass']);
        if (!empty($parts['path'])) $movexDb['name'] = ltrim($parts['path'], '/');
    }
}

define('DB_HOST', getenv('POSTGRES_HOST') ?: $movexDb['host']);
define('DB_PORT', getenv('POSTGRES_PORT') ?: $movexDb['port']);
define('DB_NAME', getenv('POSTGRES_DB') ?: $movexDb['name']);
define('DB_USER', getenv('POSTGRES_USER') ?: $movexDb['user']);
define('DB_PASSWORD', getenv('POSTGRES_PASSWORD') ?: $movexDb['pass']);

// API Configuration
//
// Panel asosan bazaga TO'G'RIDAN-TO'G'RI boradi, lekin bitta narsa uchun
// backend kerak: kartaga pul o'tkazish. U Multicard shlyuzi orqali
// bajariladi, ya'ni mantiq BITTA joyda — payout_service da — turishi
// kerak. Ilgari payouts.php pul harakatini o'zi takrorlardi va ikkisi
// ajralib ketishi mumkin edi.
define('API_BASE_URL', getenv('INTERNAL_API_URL') ?: ($movexEnv['INTERNAL_API_URL'] ?? 'http://127.0.0.1:8000'));
define('API_TIMEOUT', 45);
//: Bo'sh bo'lsa ichki manzillar 404 qaytaradi va panel pul o'tkaza olmaydi —
//: bu himoya, nosozlik emas. Kalit backend/.env da.
define('ADMIN_INTERNAL_SECRET', $movexEnv['ADMIN_INTERNAL_SECRET'] ?? '');

// Admin Panel Configuration
define('ADMIN_SESSION_NAME', 'movex_admin_session');
define('ADMIN_SESSION_LIFETIME', 3600 * 8); // 8 soat
define('ITEMS_PER_PAGE', 20);

// Backup Configuration
// Zaxira nusxalar backend/scripts/backup.sh yozadigan joyda yotadi.
define('BACKUP_DIR', dirname(__DIR__) . '/backend/database/backups');
define('BACKUP_RETENTION_DAYS', 30);

// ADMIN_SECRET_KEY olib tashlandi: u shu yerda ochiq yozilgan edi, lekin
// kodning birorta joyida ishlatilmasdi. Kirish parol bilan tekshiriladi
// (adminLogin), sessiya esa PHP ning o'z mexanizmi bilan himoyalangan.

/**
 * Database Connection
 */
function getDbConnection() {
    static $conn = null;
    
    if ($conn === null) {
        try {
            $dsn = sprintf(
                "pgsql:host=%s;port=%s;dbname=%s",
                DB_HOST,
                DB_PORT,
                DB_NAME
            );
            
            $conn = new PDO($dsn, DB_USER, DB_PASSWORD, [
                PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
                PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC,
                PDO::ATTR_EMULATE_PREPARES => false,
            ]);
        } catch (PDOException $e) {
            die("Database connection failed: " . $e->getMessage());
        }
    }
    
    return $conn;
}

/**
 * Session Management
 */
function startAdminSession() {
    if (session_status() === PHP_SESSION_NONE) {
        session_name(ADMIN_SESSION_NAME);
        session_start();
    }
}

function isAdminLoggedIn() {
    startAdminSession();
    return isset($_SESSION['admin_user_id']) && isset($_SESSION['admin_role']);
}

/**
 * Har bir sahifa boshida. P5 dan beri: 30 daqiqa harakatsizlik — sessiya
 * tugaydi (E5), «ishdan ketgan» admin darhol chiqariladi, rol har so'rovda
 * bazadan yangilanadi (super admin rolni o'zgartirsa — keyingi bosishda
 * kuchga kiradi, qayta kirish shart emas).
 */
function requireAdmin() {
    if (!isAdminLoggedIn()) {
        header('Location: login.php');
        exit;
    }
    if ($_SESSION['admin_role'] !== 'admin') {
        die('Access denied. Admin role required.');
    }
    $last = (int) ($_SESSION['admin_last_activity'] ?? time());
    if (time() - $last > IDLE_MINUTES * 60) {
        session_unset();
        session_destroy();
        header('Location: login.php?expired=1');
        exit;
    }
    $_SESSION['admin_last_activity'] = time();
    $st = getDbConnection()->prepare("SELECT admin_role, admin_disabled_at FROM users WHERE id = ? AND role = 'admin'");
    $st->execute([$_SESSION['admin_user_id']]);
    $me = $st->fetch();
    if (!$me || $me['admin_disabled_at']) {
        session_unset();
        session_destroy();
        header('Location: login.php?disabled=1');
        exit;
    }
    $_SESSION['admin_perm_role'] = $me['admin_role'] ?: 'super_admin';
}

/**
 * Zaprosning haqiqatan shu paneldan kelganini tekshirish (CSRF).
 *
 * Nega kerak. Panel faqat cookie bilan ishlaydi. Cookie esa brauzer
 * tomonidan HAR QANDAY saytdan yuborilgan so'rovga ham qo'shiladi. Ya'ni
 * admin panelga kirgan holda begona sahifani ochsa, o'sha sahifadagi
 * yashirin forma o'zi jo'nab, admin nomidan amal bajarardi: foydalanuvchini
 * o'chirish, parolini almashtirish, pul yechishni tasdiqlash.
 *
 * Tekshiruv yo'q edi — hech bir sahifada. Endi POST qabul qiladigan har
 * bir forma token bilan yuboriladi va u sessiyadagisi bilan solishtiriladi:
 * begona sayt sessiyadagi tokenni o'qiy olmaydi.
 *
 * Solishtirish hash_equals bilan — oddiy === javob vaqti bo'yicha tokenni
 * belgima-belgi topishga imkon beradi.
 */
function generateCsrfToken() {
    startAdminSession();
    if (empty($_SESSION['csrf_token'])) {
        $_SESSION['csrf_token'] = bin2hex(random_bytes(32));
    }
    return $_SESSION['csrf_token'];
}

function verifyCsrfToken($token) {
    startAdminSession();
    if (empty($_SESSION['csrf_token']) || !is_string($token) || $token === '') {
        return false;
    }
    return hash_equals($_SESSION['csrf_token'], $token);
}

/**
 * Tekshiruvdan o'tmagan POST ni to'xtatadi.
 *
 * Sahifa o'zi hal qilmasin: unutilgan bitta forma butun himoyani bekor
 * qiladi. Shuning uchun bitta chaqiruv — va amal bajarilmaydi.
 */
function requireCsrfToken() {
    if ($_SERVER['REQUEST_METHOD'] !== 'POST') {
        return;
    }
    if (!verifyCsrfToken($_POST['csrf_token'] ?? '')) {
        http_response_code(403);
        die('Sessiya eskirgan yoki so\'rov boshqa saytdan kelgan. '
            . 'Sahifani yangilab, amalni qaytaring.');
    }
}

function getAdminUser() {
    if (!isAdminLoggedIn()) {
        return null;
    }
    
    $db = getDbConnection();
    $stmt = $db->prepare("SELECT id, full_name, email, phone, role, admin_role FROM users WHERE id = ? AND role = 'admin'");
    $stmt->execute([$_SESSION['admin_user_id']]);
    return $stmt->fetch();
}

function adminLogout() {
    startAdminSession();
    session_destroy();
    header('Location: login.php');
    exit;
}

/**
 * app_settings dan qiymat olish.
 *
 * Ustun JSON, PostgreSQL uni qo'shtirnoq bilan qaytaradi ("fixed") — shuning
 * uchun json_decode kerak.
 *
 * commission.php da xuddi shunday settingValue() bor. Uni bu yerga
 * ko'chirmadim ataylab: o'sha sahifa ulushni almashtiradi, ya'ni pulga
 * tegadi, va uni tegmasdan qoldirish xavfsizroq. Ikkalasi bir xil ishlaydi.
 */
function appSettingValue(PDO $db, string $key, string $fallback): string {
    $stmt = $db->prepare("SELECT value FROM app_settings WHERE key = ?");
    $stmt->execute([$key]);
    $row = $stmt->fetch();
    if (!$row || $row['value'] === null) {
        return $fallback;
    }
    $decoded = json_decode((string)$row['value'], true);
    if ($decoded === null && json_last_error() !== JSON_ERROR_NONE) {
        return (string)$row['value'];
    }
    return is_scalar($decoded) ? (string)$decoded : $fallback;
}

/**
 * Texnika turining o'qiladigan nomi.
 *
 * Bazada tur KOD bo'lib yotadi ('excavator'). Adminkada u to'g'ridan-to'g'ri
 * chiqarilardi va admin "excavator - Komatsu PC200" ko'rardi. Ro'yxat
 * backend'dagi app/core/equipment_types.py bilan bir xil bo'lishi kerak.
 */
function equipmentTypeName($code) {
    static $names = [
        'excavator'       => 'Ekskavator',
        'mini_excavator'  => 'Mini ekskavator',
        'backhoe_loader'  => 'Ekskavator-yuklagich',
        'bulldozer'       => 'Buldozer',
        'front_loader'    => 'Frontal yuklagich',
        'grader'          => 'Greyder',
        'roller'          => 'Katok',
        'truck_crane'     => 'Avtokran',
        'manipulator'     => 'Manipulyator',
        'aerial_platform' => 'Avtovishka',
        'dump_truck'      => 'Samosval',
        'concrete_mixer'  => 'Beton aralashtirgich',
        'concrete_pump'   => 'Betonnasos',
        'auger_drill'     => 'Yamobur',
        'tow_truck'       => 'Tral / Evakuator',
        'compressor'      => 'Kompressor',
        'other'           => 'Boshqa texnika',
    ];
    if ($code === null || $code === '') return '—';
    // С 23.11.2026 типы ведёт catalog.php (таблица equipment_catalog):
    // там их переименовывают и заводят новые. Таблицы нет — список выше.
    static $db = null;
    if ($db === null) {
        $db = [];
        try {
            foreach (getDbConnection()->query('SELECT code, name_uz FROM equipment_catalog') as $r) {
                $db[$r['code']] = $r['name_uz'];
            }
        } catch (Throwable $e) {
            // миграция ещё не прошла
        }
    }
    return $db[$code] ?? $names[$code] ?? $code;
}

/**
 * Коды типов техники для выпадающих списков — из catalog.php, включённые
 * и выключенные (тариф можно завести заранее).
 */
function equipmentTypeCodes(): array {
    try {
        $codes = getDbConnection()
            ->query('SELECT code FROM equipment_catalog ORDER BY sort_order, code')
            ->fetchAll(PDO::FETCH_COLUMN);
        if ($codes) return $codes;
    } catch (Throwable $e) {
    }
    return ['excavator', 'mini_excavator', 'backhoe_loader', 'bulldozer', 'front_loader',
            'grader', 'roller', 'truck_crane', 'manipulator', 'aerial_platform',
            'dump_truck', 'concrete_mixer', 'concrete_pump', 'auger_drill', 'tow_truck',
            'compressor', 'other'];
}

/**
 * Material turi: bazada KOD, ekranda esa nomi.
 *
 * Xuddi texnika turlaridagi kabi. Kod foydalanuvchiga chiqib ketmasligi
 * kerak — bu loyihada allaqachon to'rt marta bo'lgan xato.
 * Ro'yxat backend/app/core/material_types.py bilan bir xil.
 */
function materialTypeName($code) {
    static $names = [
        'brick'     => "G'isht",
        'gas_block' => 'Gazoblok',
        'cement'    => 'Sement',
        'sand'      => 'Qum',
        'gravel'    => "Shag'al",
        'stone'     => 'Tosh',
        'rebar'     => 'Armatura',
        'concrete'  => 'Beton',
        'lumber'    => "Yog'och",
        'other'     => 'Boshqa material',
    ];
    if ($code === null || $code === '') return '—';
    return $names[$code] ?? $code;
}

/** O'lchov birligi: piece → dona. */
function materialUnitName($unit) {
    static $units = [
        'piece' => 'dona',
        'bag'   => 'qop',
        'tonne' => 'tonna',
        'm3'    => 'm³',
    ];
    return $units[$unit] ?? ($unit ?? '');
}

/** Yetkazadigan mashina: kod → nomi va sig'imi. */
function deliveryVehicleName($code) {
    // Nomlar admin katalogidan (delivery_vehicles, catalog.php) — 24.11.2026
    // gacha bu yerda 4 ta qattiq yozilgan nom bor edi va qolgan mashinalar
    // (gazel, porter, …) panelda kod bo'lib chiqardi.
    static $vehicles = null;
    if ($vehicles === null) {
        $vehicles = [];
        try {
            foreach (getDbConnection()->query('SELECT code, name, capacity_kg FROM delivery_vehicles') as $r) {
                $t = (float) $r['capacity_kg'] / 1000;
                $vehicles[$r['code']] = $r['name'] . ' (' . rtrim(rtrim(number_format($t, 1, '.', ''), '0'), '.') . ' t)';
            }
        } catch (Throwable $e) {
            $vehicles = [];
        }
    }
    return $vehicles[$code] ?? ($code ?? '—');
}

/**
 * Backend'ning ichki manziliga murojaat.
 *
 * Faqat pul harakati uchun ishlatiladi (kartaga o'tkazish): u Multicard
 * shlyuzi orqali o'tadi va uni bajaradigan kod BITTA bo'lishi kerak.
 * Qolgan hamma joyda panel bazaga o'zi boradi — bu tezroq va oddiyroq.
 *
 * Qaytaradi: ['ok' => bool, 'data' => array|null, 'error' => string].
 * Xato matni foydalanuvchiga ko'rsatiladi, shuning uchun u tushunarli
 * bo'lishi kerak: "javob kelmadi" degan xabar admin nima qilishini
 * bilmay qolishiga olib keladi.
 */
function internalApiPost(string $path, array $payload = [], int $timeout = API_TIMEOUT): array {
    if (ADMIN_INTERNAL_SECRET === '') {
        return [
            'ok' => false,
            'data' => null,
            'error' => 'ADMIN_INTERNAL_SECRET backend/.env da to\'ldirilmagan — '
                     . 'panel pul o\'tkaza olmaydi',
        ];
    }

    $ch = curl_init(rtrim(API_BASE_URL, '/') . $path);
    curl_setopt_array($ch, [
        CURLOPT_POST => true,
        CURLOPT_POSTFIELDS => json_encode($payload, JSON_UNESCAPED_UNICODE),
        CURLOPT_RETURNTRANSFER => true,
        CURLOPT_TIMEOUT => $timeout,
        CURLOPT_HTTPHEADER => [
            'Content-Type: application/json',
            'X-Admin-Secret: ' . ADMIN_INTERNAL_SECRET,
        ],
    ]);
    $body = curl_exec($ch);
    $status = (int) curl_getinfo($ch, CURLINFO_HTTP_CODE);
    $curlError = curl_error($ch);
    curl_close($ch);

    if ($body === false) {
        // Javob kelmadi. Bu holat ALOHIDA muhim: pul ketgan bo'lishi
        // MUMKIN. Shuning uchun "qayta bosing" deb aytmaymiz — holatni
        // sverka qilishni taklif qilamiz.
        return [
            'ok' => false,
            'data' => null,
            'error' => 'Backend javob bermadi (' . $curlError . '). '
                     . 'Qayta bosmang — "Holatni tekshirish" tugmasidan foydalaning',
        ];
    }

    $decoded = json_decode($body, true);
    if (isset($payload['admin_id']) && function_exists('auditStampIp')) {
        auditStampIp((int) $payload['admin_id']);
    }
    if ($status >= 200 && $status < 300) {
        return ['ok' => true, 'data' => is_array($decoded) ? $decoded : null, 'error' => ''];
    }

    $detail = is_array($decoded) && isset($decoded['detail'])
        ? (is_string($decoded['detail']) ? $decoded['detail'] : json_encode($decoded['detail']))
        : ('HTTP ' . $status);

    return ['ok' => false, 'data' => null, 'error' => $detail];
}

/**
 * Загрузка файла во внутренний адрес бэкенда (иконка типа в catalog.php).
 * Файл сохраняет бэкенд — у него свои права на media/ и свои правила
 * (расширение, размер, имя задаёт сервер).
 */
function internalApiUpload(string $path, string $tmpFile, string $fileName, string $mime): array {
    if (ADMIN_INTERNAL_SECRET === '') {
        return ['ok' => false, 'data' => null, 'error' => "ADMIN_INTERNAL_SECRET backend/.env da to'ldirilmagan"];
    }
    $ch = curl_init(rtrim(API_BASE_URL, '/') . $path);
    curl_setopt_array($ch, [
        CURLOPT_POST => true,
        CURLOPT_POSTFIELDS => ['file' => new CURLFile($tmpFile, $mime, $fileName)],
        CURLOPT_RETURNTRANSFER => true,
        CURLOPT_TIMEOUT => API_TIMEOUT,
        CURLOPT_HTTPHEADER => ['X-Admin-Secret: ' . ADMIN_INTERNAL_SECRET],
    ]);
    $body = curl_exec($ch);
    $status = (int) curl_getinfo($ch, CURLINFO_HTTP_CODE);
    $curlError = curl_error($ch);
    curl_close($ch);
    if ($body === false) {
        return ['ok' => false, 'data' => null, 'error' => 'Backend javob bermadi (' . $curlError . ')'];
    }
    $decoded = json_decode($body, true);
    if ($status >= 200 && $status < 300) {
        return ['ok' => true, 'data' => $decoded, 'error' => ''];
    }
    $detail = is_array($decoded) && isset($decoded['detail']) && is_string($decoded['detail'])
        ? $decoded['detail'] : ('HTTP ' . $status);
    return ['ok' => false, 'data' => null, 'error' => $detail];
}

/**
 * GET к внутренним адресам бэкенда (X-Admin-Secret). $raw — вернуть тело
 * как есть (фото документа водителя), иначе — разобранный JSON.
 */
function internalApiGet(string $path, bool $raw = false): array {
    if (ADMIN_INTERNAL_SECRET === '') {
        return ['ok' => false, 'data' => null, 'type' => '', 'error' => 'ADMIN_INTERNAL_SECRET backend/.env da to\'ldirilmagan'];
    }
    $ch = curl_init(rtrim(API_BASE_URL, '/') . $path);
    curl_setopt_array($ch, [
        CURLOPT_RETURNTRANSFER => true,
        CURLOPT_TIMEOUT => API_TIMEOUT,
        CURLOPT_HTTPHEADER => ['X-Admin-Secret: ' . ADMIN_INTERNAL_SECRET],
    ]);
    $body = curl_exec($ch);
    $status = (int) curl_getinfo($ch, CURLINFO_HTTP_CODE);
    $type = (string) curl_getinfo($ch, CURLINFO_CONTENT_TYPE);
    $curlError = curl_error($ch);
    curl_close($ch);
    if ($body === false) {
        return ['ok' => false, 'data' => null, 'type' => '', 'error' => 'Backend javob bermadi (' . $curlError . ')'];
    }
    if ($status < 200 || $status >= 300) {
        return ['ok' => false, 'data' => null, 'type' => '', 'error' => 'HTTP ' . $status];
    }
    return ['ok' => true, 'data' => $raw ? $body : json_decode($body, true), 'type' => $type, 'error' => ''];
}

/**
 * Utility Functions
 */
/**
 * Texnika anketasi (equipment.specs): [['label' => 'Yurish qismi', 'value' => 'Zanjirli'], ...].
 * Savollar va variantlar nomi serverda (equipment_specs.py) — bu yerda takrorlanmaydi.
 */
function equipmentSpecRows(array $eq): array {
    $specs = json_decode((string) ($eq['specs'] ?? ''), true);
    if (!is_array($specs) || !$specs) return [];
    $res = internalApiGet('/equipment/spec-fields?type=' . rawurlencode((string) $eq['type']));
    $fields = $res['data'] ?? [];
    $rows = [];
    foreach (is_array($fields) ? $fields : [] as $f) {
        if (!empty($f['column']) || !isset($specs[$f['key']])) continue;
        $v = $specs[$f['key']];
        if ($f['kind'] === 'choice') {
            foreach ($f['options'] as $o) if ($o['code'] === $v) $v = $o['uz'];
        } else {
            $v = trim($v . ' ' . ($f['unit_uz'] ?? ''));
        }
        $rows[] = ['label' => $f['uz'], 'value' => (string) $v];
    }
    return $rows;
}

function formatBytes($bytes, $precision = 2) {
    $units = ['B', 'KB', 'MB', 'GB', 'TB'];
    
    for ($i = 0; $bytes > 1024 && $i < count($units) - 1; $i++) {
        $bytes /= 1024;
    }
    
    return round($bytes, $precision) . ' ' . $units[$i];
}

function formatDate($date, $format = 'Y-m-d H:i:s') {
    if (empty($date)) return '-';
    return date($format, strtotime($date));
}

function sanitizeInput($data) {
    return htmlspecialchars(strip_tags(trim($data)));
}

require_once __DIR__ . '/includes/auth.php';

/**
 * E3 · 500: kutilmagan xato — xato ID bilan sahifa, tafsilot faqat logda.
 * Dev muhitida PHP o'z xabarini ham ko'rsatadi (display_errors).
 */
set_exception_handler(function (Throwable $e) {
    $rid = 'req_' . substr(bin2hex(random_bytes(4)), 0, 7);
    error_log("[$rid] " . get_class($e) . ': ' . $e->getMessage() . ' @ ' . $e->getFile() . ':' . $e->getLine());
    if (!headers_sent()) http_response_code(500);
    $GLOBALS['errorId'] = $rid;
    $GLOBALS['errorDetail'] = IS_DEV ? $e->getMessage() : '';
    require __DIR__ . '/errors/500.php';
});
