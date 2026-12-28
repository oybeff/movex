<?php
/**
 * Reklama va yuklab olishlar (Sherzodbek, 28.12.2026).
 *
 * Yo'l: saytga kirdi → «Google Play» ni bosdi → o'rnatdi (ilovani birinchi
 * marta ochdi) → ro'yxatdan o'tdi → ishni boshladi. Manba — traffic_events
 * (backend: traffic_service.py) va users. Sahifa faqat o'qiydi; yozadigan
 * yagona narsasi — kampaniyaga nom berish (Meta raqam yuboradi).
 *
 * «O'rnatdi» — o'rnatib, OCHGANLAR. Yuklab, ochmaganlar faqat Google Play
 * Console'da ko'rinadi.
 */
require_once 'config.php';
requireAdmin();
requirePagePerm('promo');
requireCsrfToken();
$db = getDbConnection();
$db->exec("SET TIME ZONE 'Asia/Tashkent'");

$pageTitle = 'Reklama va yuklab olishlar';
$currentPage = 'analytics';
$message = null;

$row = $db->query("SELECT value FROM app_settings WHERE key = 'traffic_campaign_names'")->fetch();
$names = $row ? json_decode((string) $row['value'], true) : [];
$names = is_array($names) ? $names : [];

if ($_SERVER['REQUEST_METHOD'] === 'POST' && ($_POST['form'] ?? '') === 'campaign_name') {
    $c = mb_substr(trim((string) ($_POST['campaign'] ?? '')), 0, 100);
    $n = mb_substr(trim((string) ($_POST['name'] ?? '')), 0, 60);
    if ($c !== '') {
        if ($n === '') unset($names[$c]); else $names[$c] = $n;
        $json = json_encode($names ?: new stdClass(), JSON_UNESCAPED_UNICODE);
        $upd = $db->prepare("UPDATE app_settings SET value = CAST(? AS json), updated_at = NOW() WHERE key = 'traffic_campaign_names'");
        $upd->execute([$json]);
        if ($upd->rowCount() === 0) {
            $db->prepare("INSERT INTO app_settings (key, value) VALUES ('traffic_campaign_names', CAST(? AS json))")->execute([$json]);
        }
        auditLog('settings_changed', 'settings', null, ['traffic_campaign' => $c, 'name' => $n]);
        $message = 'Saqlandi';
    }
}

$validDate = fn($s) => preg_match('/^\d{4}-\d{2}-\d{2}$/', (string) $s) && checkdate((int) substr($s, 5, 2), (int) substr($s, 8, 2), (int) substr($s, 0, 4));
$today = date('Y-m-d', time() + 5 * 3600 - (int) date('Z'));
$to = $validDate($_GET['to'] ?? '') ? $_GET['to'] : $today;
$from = $validDate($_GET['from'] ?? '') ? $_GET['from'] : date('Y-m-d', strtotime($to . ' -6 days'));
if ($from > $to) [$from, $to] = [$to, $from];
if (strtotime($to) - strtotime($from) > 366 * 86400) $from = date('Y-m-d', strtotime($to . ' -366 days'));
$app = in_array($_GET['app'] ?? '', ['client', 'driver'], true) ? $_GET['app'] : '';

// Faol: haydovchi — barcha hujjatni yukladi, mijoz — buyurtma berdi.
const ACTIVE_SQL = "(CASE WHEN u.role = 'owner'
    THEN (SELECT COUNT(DISTINCT d.kind) FROM driver_documents d WHERE d.user_id = u.id AND d.status <> 'rejected'
            AND d.kind IN ('id_front','id_back','license_front','license_back','tech_front','tech_back','car_front','car_back','car_left','car_right')) = 10
    ELSE EXISTS (SELECT 1 FROM equipment_requests x WHERE x.client_id = u.id)
      OR EXISTS (SELECT 1 FROM orders x WHERE x.user_id = u.id)
      OR EXISTS (SELECT 1 FROM freight_orders x WHERE x.client_id = u.id)
      OR EXISTS (SELECT 1 FROM material_orders x WHERE x.buyer_id = u.id) END)";
// Yangi ro'yxatdan o'tgan: hisob o'rnatishdan keyin ochilgan (eski mijoz qayta o'rnatsa — hisoblanmaydi).
const NEW_USER_SQL = "(u.id IS NOT NULL AND u.created_at >= e.created_at - INTERVAL '10 minutes')";

$args = [':f' => $from, ':t' => $to];
$appEv = $app ? " AND (e.app = :a OR e.kind = 'visit')" : '';
$appUs = $app ? ' AND u.app_flavor = :a' : '';
if ($app) $args[':a'] = $app;
$all = function (string $sql) use ($db, $args) { $s = $db->prepare($sql); $s->execute($args); return $s->fetchAll(); };

$tot = $all("SELECT COUNT(DISTINCT e.visitor_id) FILTER (WHERE e.kind = 'visit') AS visits,
                    COUNT(DISTINCT e.visitor_id) FILTER (WHERE e.kind = 'click') AS clicks,
                    COUNT(*) FILTER (WHERE e.kind = 'install') AS installs,
                    COUNT(*) FILTER (WHERE e.kind = 'install' AND e.installer = 'apk') AS apk
               FROM traffic_events e WHERE e.day BETWEEN :f AND :t $appEv")[0];
$reg = $all("SELECT COUNT(*) AS n, COUNT(*) FILTER (WHERE " . ACTIVE_SQL . ") AS active,
                    COUNT(*) FILTER (WHERE NOT EXISTS (SELECT 1 FROM traffic_events e WHERE e.user_id = u.id)) AS unknown
               FROM users u WHERE u.role <> 'admin' AND u.phone NOT LIKE 'deleted-%'
                AND u.created_at::date BETWEEN :f AND :t $appUs")[0];

$sources = $all("SELECT e.source, e.campaign,
                        COUNT(DISTINCT e.visitor_id) FILTER (WHERE e.kind = 'visit') AS visits,
                        COUNT(DISTINCT e.visitor_id) FILTER (WHERE e.kind = 'click') AS clicks,
                        COUNT(*) FILTER (WHERE e.kind = 'install') AS installs,
                        COUNT(DISTINCT u.id) FILTER (WHERE e.kind = 'install' AND " . NEW_USER_SQL . ") AS regs,
                        COUNT(DISTINCT u.id) FILTER (WHERE e.kind = 'install' AND " . NEW_USER_SQL . " AND " . ACTIVE_SQL . ") AS active
                   FROM traffic_events e LEFT JOIN users u ON u.id = e.user_id
                  WHERE e.day BETWEEN :f AND :t $appEv
                  GROUP BY e.source, e.campaign ORDER BY installs DESC, visits DESC LIMIT 100");

$days = $all("SELECT g.d::date::text AS day,
                     COALESCE(t.visits, 0) AS visits, COALESCE(t.clicks, 0) AS clicks, COALESCE(t.installs, 0) AS installs,
                     COALESCE(r.client, 0) AS client, COALESCE(r.driver, 0) AS driver
                FROM generate_series(CAST(:f AS date), CAST(:t AS date), INTERVAL '1 day') AS g(d)
                LEFT JOIN (SELECT e.day, COUNT(DISTINCT e.visitor_id) FILTER (WHERE e.kind = 'visit') AS visits,
                                  COUNT(DISTINCT e.visitor_id) FILTER (WHERE e.kind = 'click') AS clicks,
                                  COUNT(*) FILTER (WHERE e.kind = 'install') AS installs
                             FROM traffic_events e WHERE TRUE $appEv GROUP BY e.day) t ON t.day = g.d::date
                LEFT JOIN (SELECT u.created_at::date AS day, COUNT(*) FILTER (WHERE u.role = 'client') AS client,
                                  COUNT(*) FILTER (WHERE u.role = 'owner') AS driver
                             FROM users u WHERE u.role <> 'admin' AND u.phone NOT LIKE 'deleted-%' $appUs
                            GROUP BY 1) r ON r.day = g.d::date
               ORDER BY 1 DESC");

const SOURCE_NAMES = ['instagram' => 'Instagram', 'facebook' => 'Facebook', 'telegram' => 'Telegram', 'google' => 'Google qidiruv',
    'google-play' => "Google Play (o'zi topgan)", 'direct' => "To'g'ridan-to'g'ri", 'referral' => "Do'st taklifi",
    'apk' => 'APK fayl (Play emas)', 'unknown' => "Noma'lum (Play)", 'movexgo.uz' => 'Sayt (reklamasiz)'];
$pct = fn($a, $b) => (int) $b > 0 ? round(100 * (int) $a / (int) $b) . '%' : '—';
$link = fn(array $q) => 'analytics.php?' . htmlspecialchars(http_build_query(array_merge(['from' => $from, 'to' => $to, 'app' => $app], $q)));

include 'includes/header.php';
?>
<div class="content">
    <div class="page-head">
        <div><h2>Reklama va yuklab olishlar</h2>
            <div class="sub">Reklamadan kelgan odam qayergacha yetdi: sayt → Google Play → ilova → ro'yxat → ish</div></div>
    </div>
    <?php if ($message): ?><div class="alert alert-success"><?= htmlspecialchars($message) ?></div><?php endif; ?>

    <div class="tabs">
        <?php foreach (['' => 'Ikkala ilova', 'client' => 'MoveXgo (mijoz)', 'driver' => 'MoveX GO Driver'] as $k => $v): ?>
            <a href="<?= $link(['app' => $k]) ?>" class="<?= $app === $k ? 'active' : '' ?>"><?= $v ?></a>
        <?php endforeach; ?>
    </div>
    <form method="get" class="mb-3" style="display:flex;gap:8px;flex-wrap:wrap;align-items:flex-end">
        <input type="hidden" name="app" value="<?= $app ?>">
        <label>Dan<br><input type="date" name="from" value="<?= $from ?>"></label>
        <label>Gacha<br><input type="date" name="to" value="<?= $to ?>"></label>
        <button class="btn btn-primary">Ko'rsatish</button>
        <?php foreach (['Bugun' => 0, '7 kun' => 6, '30 kun' => 29] as $label => $back): ?>
            <a class="btn btn-secondary" href="<?= $link(['from' => date('Y-m-d', strtotime("$today -$back days")), 'to' => $today]) ?>"><?= $label ?></a>
        <?php endforeach; ?>
    </form>

    <div class="mb-3" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px">
        <?php foreach ([
            [$tot['visits'], 'saytga kirdi', 'odam (brauzer)'],
            [$tot['clicks'], 'Google Play ni bosdi', $pct($tot['clicks'], $tot['visits']) . ' saytdan'],
            [$tot['installs'], "o'rnatdi va ochdi", (int) $tot['apk'] ? (int) $tot['apk'] . ' tasi APK fayldan' : 'ilova 1.0.31 dan boshlab'],
            [$reg['n'], "ro'yxatdan o'tdi", 'hamma manbadan'],
            [$reg['active'], 'ish boshladi', $pct($reg['active'], $reg['n']) . " ro'yxatdan"],
        ] as [$v, $title, $sub]): ?>
            <div class="stat-card"><div class="stat-value"><?= number_format((int) $v, 0, '.', ' ') ?></div>
                <div class="stat-title"><?= $title ?></div><div class="text-muted" style="font-size:12px"><?= $sub ?></div></div>
        <?php endforeach; ?>
    </div>

    <div class="card mb-3">
        <div class="card-header"><h3 class="card-title">Qaysi reklama ishladi</h3></div>
        <div class="card-body"><div class="table-responsive"><table>
            <thead><tr><th>Manba</th><th>Kampaniya</th><th>Saytga kirdi</th><th>Play bosdi</th><th>O'rnatdi</th><th>Ro'yxatdan o'tdi</th><th>Ish boshladi</th></tr></thead>
            <tbody>
            <?php foreach ($sources as $s): ?>
                <tr>
                    <td><strong><?= htmlspecialchars(SOURCE_NAMES[$s['source']] ?? $s['source']) ?></strong></td>
                    <td><?php if ($s['campaign'] !== ''): ?>
                        <form method="post" style="display:flex;gap:6px;align-items:center">
                            <input type="hidden" name="csrf_token" value="<?= generateCsrfToken() ?>">
                            <input type="hidden" name="form" value="campaign_name">
                            <input type="hidden" name="campaign" value="<?= htmlspecialchars($s['campaign']) ?>">
                            <input name="name" maxlength="60" style="width:170px" title="<?= htmlspecialchars($s['campaign']) ?>"
                                   value="<?= htmlspecialchars($names[$s['campaign']] ?? '') ?>" placeholder="<?= htmlspecialchars($s['campaign']) ?>">
                            <button class="btn btn-secondary btn-sm">Nom berish</button>
                        </form><?php else: ?>—<?php endif; ?></td>
                    <td><?= (int) $s['visits'] ?></td>
                    <td><?= (int) $s['clicks'] ?> <span class="text-muted"><?= $pct($s['clicks'], $s['visits']) ?></span></td>
                    <td><?= (int) $s['installs'] ?></td>
                    <td><?= (int) $s['regs'] ?> <span class="text-muted"><?= $pct($s['regs'], $s['installs']) ?></span></td>
                    <td><?= (int) $s['active'] ?></td>
                </tr>
            <?php endforeach; ?>
            <?php if (!$sources): ?><tr><td colspan="7" class="text-muted">Bu davrda ma'lumot yo'q</td></tr><?php endif; ?>
            </tbody></table></div>
            <?php if ((int) $reg['unknown'] > 0): ?>
                <p class="text-muted" style="margin-top:10px">Ro'yxatdan o'tganlarning <?= (int) $reg['unknown'] ?> tasi qayerdan kelgani hali noma'lum: ularda eski versiya. Ilova 1.0.31 ga yangilansa, o'zi jadvalga tushadi.</p>
            <?php endif; ?>
        </div>
    </div>

    <div class="card mb-3">
        <div class="card-header"><h3 class="card-title">Kunlar bo'yicha</h3></div>
        <div class="card-body"><div class="table-responsive"><table>
            <thead><tr><th>Kun</th><th>Saytga kirdi</th><th>Play bosdi</th><th>O'rnatdi</th><th>Yangi mijoz</th><th>Yangi haydovchi</th></tr></thead>
            <tbody><?php foreach ($days as $d): ?>
                <tr><td><?= date('d.m.Y', strtotime($d['day'])) ?></td>
                    <?php foreach (['visits', 'clicks', 'installs', 'client', 'driver'] as $k): ?><td><?= (int) $d[$k] ?></td><?php endforeach; ?></tr>
            <?php endforeach; ?></tbody></table></div>
        </div>
    </div>

    <div class="card"><div class="card-body text-muted">
        <p><strong>O'rnatdi</strong> — ilovani o'rnatib, bir marta ochganlar. Yuklab, ochmaganlar bu yerda ko'rinmaydi: ular Google Play Console'da (u yerda ma'lumot 1–2 kun kechikadi).</p>
        <p><strong>Ish boshladi</strong> — haydovchi 10 ta hujjat suratini yukladi, mijoz birinchi buyurtmani berdi.</p>
    </div></div>
</div>
<?php include 'includes/footer.php'; ?>
