<?php
/**
 * Sovrinli o'yin (Шерзодбек 08.12.2026): «Mijozlar aksiyasi» va
 * «Haydovchilar aksiyasi» — bitta sahifa, ?aud=client|driver.
 *
 * Panel faqat KO'RSATADI va backendga so'rov yuboradi: aksiya, sovg'a,
 * qur'a va «topshirildi» belgisi — /promo/internal/* (X-Admin-Secret),
 * promo_service.py. Qur'ani FAQAT server o'tkazadi; natijani baza
 * o'zgartirishga yo'l qo'ymaydi (triggerlar, migratsiya b8d2f4a6c071).
 */
require_once 'config.php';
requireAdmin();
requirePagePerm('promo');
requireCsrfToken();

$db = getDbConnection();
$db->exec("SET TIME ZONE 'Asia/Tashkent'");
$adminId = (int) $_SESSION['admin_user_id'];

$aud = ($_GET['aud'] ?? $_POST['aud'] ?? 'client') === 'driver' ? 'driver' : 'client';
$audName = $aud === 'driver' ? 'Haydovchilar aksiyasi' : 'Mijozlar aksiyasi';
$pageTitle = $audName;
$currentPage = 'promo_' . $aud;
$conditions = $aud === 'driver'
    ? ['docs_approved' => 'Hujjatlari admin tomonidan tasdiqlandi', 'first_order' => 'Birinchi buyurtmani bajardi']
    : ['registered' => "Ilovada ro'yxatdan o'tdi", 'first_order' => 'Birinchi buyurtmasi yakunlandi'];
$self = 'promo.php?aud=' . $aud;

function promoBack(string $url, string $kind, string $msg): void {
    $_SESSION['toast'] = [$kind, $msg];
    header('Location: ' . $url);
    exit;
}

function dtLocal(?string $ts): string {
    return $ts ? date('Y-m-d\TH:i', strtotime($ts)) : '';
}

// ------------------------------------------------------------------ POST
if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    $a = (string) ($_POST['action'] ?? '');
    $cid = (int) ($_POST['campaign_id'] ?? 0);
    $back = $cid ? "$self&id=$cid" : $self;

    if ($a === 'save_campaign') {
        $payload = [
            'admin_id' => $adminId, 'audience' => $aud,
            'id' => $cid ?: null,
            'title' => trim((string) ($_POST['title'] ?? '')),
            'description' => trim((string) ($_POST['description'] ?? '')),
            'starts_at' => (string) ($_POST['starts_at'] ?? ''),
            'ends_at' => (string) ($_POST['ends_at'] ?? ''),
            'condition' => (string) ($_POST['condition'] ?? ''),
            'tickets_per_referral' => (int) ($_POST['tickets_per_referral'] ?? 1),
            'winners_count' => (int) ($_POST['winners_count'] ?? 1),
            'mode' => ($_POST['mode'] ?? 'draw') === 'leaderboard' ? 'leaderboard' : 'draw',
        ];
        $r = internalApiPost('/promo/internal/campaigns', $payload);
        if (!$r['ok']) {
            $_SESSION['toast'] = ['error', $r['error']];
            $_SESSION['promo_form'] = $_POST;
            header('Location: ' . ($cid ? $back : "$self&new=1"));
            exit;
        }
        promoBack("$self&id=" . (int) $r['data']['id'], 'success', $cid ? 'Aksiya saqlandi' : 'Aksiya yaratildi');
    }
    if ($a === 'save_prize') {
        $r = internalApiPost("/promo/internal/campaigns/$cid/prizes", [
            'admin_id' => $adminId, 'id' => (int) ($_POST['prize_id'] ?? 0) ?: null,
            'title' => trim((string) ($_POST['title'] ?? '')),
            'quantity' => (int) ($_POST['quantity'] ?? 1), 'position' => (int) ($_POST['position'] ?? 0),
        ]);
        if ($r['ok'] && !empty($_FILES['image']) && ($_FILES['image']['error'] ?? UPLOAD_ERR_NO_FILE) === UPLOAD_ERR_OK) {
            $f = $_FILES['image'];
            $u = internalApiUpload('/promo/internal/prizes/' . (int) $r['data']['id'] . '/image',
                $f['tmp_name'], (string) $f['name'], (string) ($f['type'] ?: 'image/jpeg'));
            if (!$u['ok']) promoBack($back, 'error', "Sovg'a saqlandi, rasm yuklanmadi: " . $u['error']);
        }
        promoBack($back, $r['ok'] ? 'success' : 'error', $r['ok'] ? "Sovg'a saqlandi" : $r['error']);
    }
    if ($a === 'delete_prize') {
        $r = internalApiPost('/promo/internal/prizes/' . (int) $_POST['prize_id'] . '/delete', ['admin_id' => $adminId]);
        promoBack($back, $r['ok'] ? 'success' : 'error', $r['ok'] ? "Sovg'a o'chirildi" : $r['error']);
    }
    if ($a === 'draw') {
        $r = internalApiPost("/promo/internal/campaigns/$cid/draw", ['admin_id' => $adminId]);
        promoBack($back, $r['ok'] ? 'success' : 'error',
            $r['ok'] ? "G'oliblar aniqlandi: " . (int) $r['data']['winners'] . " ta g'olib" : $r['error']);
    }
    if ($a === 'delivered' || $a === 'undelivered') {
        $r = internalApiPost('/promo/internal/winners/' . (int) $_POST['winner_id'] . '/delivered',
            ['admin_id' => $adminId, 'delivered' => $a === 'delivered']);
        promoBack($back, $r['ok'] ? 'success' : 'error', $r['ok'] ? 'Belgilandi' : $r['error']);
    }
    promoBack($self, 'error', "Noma'lum amal");
}

// ------------------------------------------------------------------- ko'rinish
$id = (int) ($_GET['id'] ?? 0);
$isNew = isset($_GET['new']);
$campaign = null;
if ($id) {
    $st = $db->prepare('SELECT * FROM promo_campaigns WHERE id = ? AND audience = ?');
    $st->execute([$id, $aud]);
    $campaign = $st->fetch() ?: null;
    if (!$campaign) promoBack($self, 'error', 'Aksiya topilmadi');
}
$formOld = $_SESSION['promo_form'] ?? null;
unset($_SESSION['promo_form']);
$csrf = generateCsrfToken();
$statusBadge = ['active' => ['Faol', 'success'], 'drawn' => ["G'oliblar aniqlangan", 'secondary']];
// Rejim (e7a3c9d1b452): draw — RANDOM qur'a, leaderboard — eng ko'p ball yutadi
$modeNames = ['draw' => "RANDOM qur'a", 'leaderboard' => "Eng ko'p ball"];

if (!$campaign && !$isNew) {
    $rows = $db->prepare("
        SELECT c.*,
               (SELECT COUNT(*) FROM promo_tickets t WHERE t.campaign_id = c.id) AS tickets,
               (SELECT COUNT(DISTINCT t.user_id) FROM promo_tickets t WHERE t.campaign_id = c.id) AS participants,
               (SELECT COALESCE(SUM(p.quantity), 0) FROM promo_prizes p WHERE p.campaign_id = c.id) AS prizes,
               (SELECT COUNT(*) FROM promo_winners w WHERE w.campaign_id = c.id) AS winners
          FROM promo_campaigns c WHERE c.audience = ? ORDER BY c.starts_at DESC");
    $rows->execute([$aud]);
    $rows = $rows->fetchAll();
    $tot = $db->prepare("SELECT COUNT(*) AS invited, COUNT(qualified_at) AS confirmed, COUNT(DISTINCT inviter_id) AS inviters
                           FROM referrals WHERE audience = ?");
    $tot->execute([$aud]);
    $tot = $tot->fetch();
    $waiting = $db->prepare('SELECT COUNT(*) FROM promo_tickets WHERE audience = ? AND campaign_id IS NULL');
    $waiting->execute([$aud]);
    $waiting = (int) $waiting->fetchColumn();
}

if ($campaign) {
    $prizes = $db->prepare('SELECT * FROM promo_prizes WHERE campaign_id = ? ORDER BY position, id');
    $prizes->execute([$id]);
    $prizes = $prizes->fetchAll();
    $preview = internalApiGet("/promo/internal/campaigns/$id/preview");
    $pv = $preview['ok'] ? $preview['data'] : null;
    $top = $db->prepare("
        SELECT u.id, u.full_name, u.phone, COUNT(t.id) AS tickets
          FROM promo_tickets t JOIN users u ON u.id = t.user_id
         WHERE t.campaign_id = ? GROUP BY u.id ORDER BY tickets DESC, u.id LIMIT 10");
    $top->execute([$id]);
    $top = $top->fetchAll();
    // Tasdiqlangan — shu aksiyaga chipta bergan takliflar (chipta oraliqdagi
    // yoki kechikkan taklifdan ham tushishi mumkin, sanaga qarab emas);
    // kutilayotgan — aksiya davomida kelgan, sharti hali bajarilmagan.
    $refStats = $db->prepare("
        SELECT (SELECT COUNT(DISTINCT referral_id) FROM promo_tickets WHERE campaign_id = ?) AS confirmed,
               (SELECT COUNT(*) FROM referrals WHERE audience = ? AND qualified_at IS NULL
                   AND created_at >= ? AND created_at < ?) AS pending");
    $refStats->execute([$id, $aud, $campaign['starts_at'], $campaign['ends_at']]);
    $refStats = $refStats->fetch();
    $draw = $db->prepare('SELECT d.*, u.full_name AS by_name FROM promo_draws d LEFT JOIN users u ON u.id = d.drawn_by WHERE d.campaign_id = ?');
    $draw->execute([$id]);
    $draw = $draw->fetch() ?: null;
    $winners = [];
    $verify = null;
    if ($draw) {
        $w = $db->prepare('SELECT w.*, a.full_name AS delivered_name FROM promo_winners w
                             LEFT JOIN users a ON a.id = w.delivered_by WHERE w.draw_id = ? ORDER BY w.place');
        $w->execute([$draw['id']]);
        $winners = $w->fetchAll();
        if (isset($_GET['verify'])) {
            $vr = internalApiGet('/promo/internal/draws/' . (int) $draw['id'] . '/verify');
            $verify = $vr['ok'] ? $vr['data'] : ['ok' => false, 'error' => $vr['error']];
        }
    }
    $editable = $campaign['status'] === 'active';
    $isLb = ($campaign['mode'] ?? 'draw') === 'leaderboard';
    $ended = strtotime($campaign['ends_at']) <= time();
}

$f = $formOld ?: ($campaign ? [
    'title' => $campaign['title'], 'description' => $campaign['description'],
    'starts_at' => dtLocal($campaign['starts_at']), 'ends_at' => dtLocal($campaign['ends_at']),
    'condition' => $campaign['condition'], 'tickets_per_referral' => $campaign['tickets_per_referral'],
    'winners_count' => $campaign['winners_count'], 'mode' => $campaign['mode'] ?? 'draw',
] : [
    'title' => '', 'description' => '', 'starts_at' => date('Y-m-01\T00:00'),
    'ends_at' => date('Y-m-t\T23:59'), 'condition' => array_key_first($conditions),
    'tickets_per_referral' => 1, 'winners_count' => 3, 'mode' => 'draw',
]);

include 'includes/header.php';
?>
<div class="content">
<?php if (!$campaign && !$isNew): ?>
    <div class="page-head">
        <div><h2><?= $audName ?></h2>
            <div class="sub"><?= $aud === 'driver'
                ? "Haydovchilar tanishlarini taklif qiladi — faqat haydovchilar qur'asi"
                : "Mijozlar do'stlarini taklif qiladi — faqat mijozlar qur'asi" ?></div></div>
        <div class="page-actions"><a class="btn btn-primary" href="<?= $self ?>&new=1"><i data-lucide="plus"></i> Yangi aksiya</a></div>
    </div>
    <div class="stats-grid">
        <div class="stat-card"><div class="stat-header"><span class="stat-icon"><i data-lucide="send"></i></span><span class="stat-title">Taklif qilinganlar</span></div>
            <div class="stat-value"><?= number_format((int) $tot['invited'], 0, '', ' ') ?></div><div class="stat-change"><?= (int) $tot['inviters'] ?> kishi taklif qilgan</div></div>
        <div class="stat-card"><div class="stat-header"><span class="stat-icon success"><i data-lucide="check-circle"></i></span><span class="stat-title">Tasdiqlangan</span></div>
            <div class="stat-value"><?= number_format((int) $tot['confirmed'], 0, '', ' ') ?></div><div class="stat-change">shartni bajargan</div></div>
        <div class="stat-card"><div class="stat-header"><span class="stat-icon warning"><i data-lucide="ticket"></i></span><span class="stat-title">Aksiyasiz chiptalar</span></div>
            <div class="stat-value"><?= $waiting ?></div><div class="stat-change">keyingi aksiyaga o'tadi</div></div>
    </div>
    <div class="card">
        <?php if (!$rows): ?>
            <div class="empty-state"><i data-lucide="gift"></i><div><b>Hali aksiya yo'q</b></div>
                <div class="text-muted">Aksiya yo'q paytda ham takliflar hisoblanadi — chiptalar birinchi aksiyaga tushadi.</div>
                <div><a class="btn btn-primary btn-sm mt-1" href="<?= $self ?>&new=1">Birinchi aksiyani yaratish</a></div></div>
        <?php else: ?>
        <div class="table-responsive"><table>
            <thead><tr><th>Aksiya</th><th>Muddat</th><th>Holat</th><th class="text-right">Ishtirokchi</th><th class="text-right">Chipta</th><th class="text-right">Sovg'a</th><th class="text-right">G'olib</th></tr></thead>
            <tbody>
            <?php foreach ($rows as $r):
                [$bt, $bc] = $statusBadge[$r['status']];
                if ($r['status'] === 'active' && strtotime($r['ends_at']) <= time()) { $bt = "Natija kutilmoqda"; $bc = 'warning'; }
                elseif ($r['status'] === 'active' && strtotime($r['starts_at']) > time()) { $bt = 'Boshlanmagan'; $bc = 'info'; } ?>
                <tr>
                    <td><a href="<?= $self ?>&id=<?= (int) $r['id'] ?>"><b><?= htmlspecialchars($r['title']) ?></b></a>
                        <small class="sub"><?= htmlspecialchars($conditions[$r['condition']] ?? $r['condition']) ?> · <?= (int) $r['tickets_per_referral'] ?> chipta · <?= $modeNames[$r['mode'] ?? 'draw'] ?? '' ?></small></td>
                    <td><?= date('d.m.Y', strtotime($r['starts_at'])) ?> — <?= date('d.m.Y H:i', strtotime($r['ends_at'])) ?></td>
                    <td><span class="badge badge-<?= $bc ?>"><?= $bt ?></span></td>
                    <td class="text-right num"><?= (int) $r['participants'] ?></td>
                    <td class="text-right num"><?= (int) $r['tickets'] ?></td>
                    <td class="text-right num"><?= (int) $r['prizes'] ?></td>
                    <td class="text-right num"><?= $r['status'] === 'drawn' ? (int) $r['winners'] : '—' ?></td>
                </tr>
            <?php endforeach; ?>
            </tbody>
        </table></div>
        <?php endif; ?>
    </div>

<?php else: ?>
    <div class="page-head">
        <div style="display:flex;gap:16px;align-items:center">
            <a class="icon-btn back" href="<?= $self ?>" aria-label="Orqaga" style="border:1px solid var(--border)"><i data-lucide="chevron-left"></i></a>
            <div><h2><?= $campaign ? htmlspecialchars($campaign['title']) : 'Yangi aksiya' ?></h2><div class="sub"><?= $audName ?></div></div>
        </div>
    </div>

    <?php if ($campaign && $pv): ?>
    <div class="stats-grid">
        <div class="stat-card"><div class="stat-header"><span class="stat-icon"><i data-lucide="send"></i></span><span class="stat-title">Taklif qilingan</span></div>
            <div class="stat-value"><?= (int) $refStats['confirmed'] + (int) $refStats['pending'] ?></div><div class="stat-change"><?= (int) $refStats['confirmed'] ?> tasdiqlangan, <?= (int) $refStats['pending'] ?> shartni kutmoqda</div></div>
        <div class="stat-card"><div class="stat-header"><span class="stat-icon success"><i data-lucide="users"></i></span><span class="stat-title">Ishtirokchilar</span></div>
            <div class="stat-value"><?= (int) $pv['participants'] ?></div><div class="stat-change"><?= $isLb ? 'reytingda' : "qur'ada qatnashadi" ?></div></div>
        <div class="stat-card"><div class="stat-header"><span class="stat-icon warning"><i data-lucide="ticket"></i></span><span class="stat-title">Chiptalar</span></div>
            <div class="stat-value"><?= (int) $pv['tickets'] ?></div>
            <div class="stat-change"><?= (int) $pv['tickets_excluded'] ? (int) $pv['tickets_excluded'] . " ta chiqarilgan (bloklangan / tasdiqlanmagan)" : 'hammasi hisobda' ?></div></div>
        <div class="stat-card"><div class="stat-header"><span class="stat-icon"><i data-lucide="gift"></i></span><span class="stat-title">Sovg'alar</span></div>
            <div class="stat-value"><?= (int) $pv['prize_units'] ?></div><div class="stat-change"><?= (int) $pv['winners_planned'] ?> ta g'olib aniqlanadi</div></div>
    </div>
    <?php endif; ?>

    <?php if ($campaign && $draw): ?>
    <!-- Natijalar -->
    <div class="card">
        <div class="card-header"><h3 class="card-title"><?= $isLb ? "G'oliblar (eng ko'p ball)" : "Qur'a natijalari" ?></h3></div>
        <div class="card-body">
            <dl class="kv">
                <dt><?= $isLb ? 'Natija ID' : "Qur'a ID" ?></dt><dd class="num"><?= htmlspecialchars($draw['uid']) ?></dd>
                <dt>Sana va vaqt</dt><dd><?= date('d.m.Y H:i:s', strtotime($draw['drawn_at'])) ?> · <?= htmlspecialchars($draw['by_name'] ?? '—') ?></dd>
                <dt>Ishtirokchilar</dt><dd><?= (int) $draw['participants_count'] ?> kishi, <?= (int) $draw['tickets_count'] ?> chipta</dd>
                <dt>G'oliblar</dt><dd><?= (int) $draw['winners_count'] ?></dd>
                <dt>Algoritm</dt><dd class="num"><?= htmlspecialchars($draw['algorithm']) ?></dd>
                <dt>Ro'yxat xeshi</dt><dd class="num" style="font-size:12px"><?= htmlspecialchars($draw['snapshot_hash']) ?></dd>
                <?php if (!$isLb): ?><dt>Seed</dt><dd class="num" style="font-size:12px"><?= htmlspecialchars($draw['seed']) ?></dd><?php endif; ?>
            </dl>
            <div style="margin-top:12px;display:flex;gap:10px;align-items:center;flex-wrap:wrap">
                <a class="btn btn-secondary btn-sm" href="<?= $self ?>&id=<?= $id ?>&verify=1"><i data-lucide="shield-check"></i> Natijani tekshirish</a>
                <?php if ($verify !== null): ?>
                    <?php if (!empty($verify['ok'])): ?>
                        <span class="badge badge-success">Tekshirildi: ro'yxat va g'oliblar mos</span>
                    <?php else: ?>
                        <span class="badge badge-danger">Mos emas! <?= htmlspecialchars($verify['error'] ?? '') ?></span>
                    <?php endif; ?>
                <?php endif; ?>
            </div>
            <p class="form-hint"><?= $isLb
                ? "G'oliblar ball bo'yicha aniqlangan: ball — aksiyadagi chiptalar soni, teng bo'lsa — shu ballga birinchi yetgan. Reyting va xesh saqlangan — natijani istalgan vaqtda qayta hisoblab tekshirish mumkin. Natijani hech kim o'zgartira olmaydi."
                : "G'oliblar serverda kriptografik tasodifiy seed bilan aniqlangan. Ro'yxat, xesh va seed saqlangan — natijani istalgan vaqtda qayta hisoblab tekshirish mumkin. Natijani hech kim o'zgartira olmaydi." ?></p>
        </div>
        <div class="table-responsive"><table>
            <thead><tr><th>#</th><th>G'olib</th><th>Telefon</th><th>Sovg'a</th><th>Chipta ID</th><th>Topshirildi</th></tr></thead>
            <tbody>
            <?php foreach ($winners as $w): ?>
                <tr>
                    <td class="num"><?= (int) $w['place'] ?></td>
                    <td><a href="user.php?id=<?= (int) $w['user_id'] ?>"><?= htmlspecialchars($w['winner_name']) ?></a></td>
                    <td class="num">+<?= htmlspecialchars($w['winner_phone']) ?></td>
                    <td><?= htmlspecialchars($w['prize_title']) ?></td>
                    <td class="num"><?= htmlspecialchars($w['ticket_code']) ?></td>
                    <td>
                        <form method="post" class="inline-form"><input type="hidden" name="csrf_token" value="<?= $csrf ?>">
                            <input type="hidden" name="aud" value="<?= $aud ?>"><input type="hidden" name="campaign_id" value="<?= $id ?>">
                            <input type="hidden" name="winner_id" value="<?= (int) $w['id'] ?>">
                            <?php if ($w['delivered_at']): ?>
                                <span class="badge badge-success"><?= date('d.m.Y', strtotime($w['delivered_at'])) ?></span>
                                <small class="sub"><?= htmlspecialchars($w['delivered_name'] ?? '') ?></small>
                                <button class="btn btn-ghost btn-sm" name="action" value="undelivered" data-confirm="Belgi olib tashlansinmi?">Bekor</button>
                            <?php else: ?>
                                <button class="btn btn-secondary btn-sm" name="action" value="delivered"><i data-lucide="check"></i> Topshirildi</button>
                            <?php endif; ?>
                        </form>
                    </td>
                </tr>
            <?php endforeach; ?>
            </tbody>
        </table></div>
    </div>
    <?php elseif ($campaign && $pv): ?>
    <!-- RANDOM QUR'A / ENG KO'P BALL -->
    <div class="card"><div class="card-body">
        <div style="display:flex;justify-content:space-between;gap:16px;align-items:center;flex-wrap:wrap">
            <div><b><?= $isLb ? "G'OLIBLARNI ANIQLASH (ENG KO'P BALL)" : "RANDOM QUR'A" ?></b>
                <div class="text-muted"><?php if (!$ended): ?>
                    Aksiya <?= date('d.m.Y H:i', strtotime($campaign['ends_at'])) ?> da tugaydi — <?= $isLb ? "g'oliblar" : "qur'a" ?> shundan keyin aniqlanadi.
                <?php elseif (!$pv['prize_units']): ?>
                    Avval sovg'a qo'shing.
                <?php elseif (!$pv['participants']): ?>
                    Ishtirokchi yo'q.
                <?php else: ?>
                    <?= (int) $pv['participants'] ?> ishtirokchi, <?= (int) $pv['tickets'] ?> chipta, <?= (int) $pv['winners_planned'] ?> ta g'olib aniqlanadi.
                <?php endif; ?></div></div>
            <form method="post"><input type="hidden" name="csrf_token" value="<?= $csrf ?>">
                <input type="hidden" name="aud" value="<?= $aud ?>"><input type="hidden" name="campaign_id" value="<?= $id ?>">
                <button class="btn btn-primary" name="action" value="draw" <?= $pv['can_draw'] ? '' : 'disabled' ?>
                        data-confirm="<?= $isLb ? "G'oliblar ball bo'yicha aniqlansinmi?" : "Qur'a boshlansinmi?" ?> <?= (int) $pv['participants'] ?> ishtirokchi, <?= (int) $pv['tickets'] ?> chipta. Natijani keyin o'zgartirib bo'lmaydi.">
                    <?php if ($isLb): ?><i data-lucide="trophy"></i> G'oliblarni aniqlash<?php else: ?><i data-lucide="shuffle"></i> RANDOM QUR'A<?php endif; ?></button>
            </form>
        </div>
    </div></div>
    <?php endif; ?>

    <?php if ($campaign): ?>
    <!-- Sovg'alar -->
    <div class="card">
        <div class="card-header"><h3 class="card-title">Sovg'alar</h3></div>
        <div class="card-body">
            <p class="form-hint" style="margin-top:0">Tartib bo'yicha: 1-g'olib ro'yxatdagi birinchi sovg'ani oladi va hokazo. Soni 2 bo'lsa — ikki g'olibga.</p>
            <?php if (!$prizes): ?><div class="text-muted">Hali sovg'a yo'q.</div><?php endif; ?>
            <?php foreach ($prizes as $p): ?>
            <form method="post" enctype="multipart/form-data" class="promo-prize">
                <input type="hidden" name="csrf_token" value="<?= $csrf ?>"><input type="hidden" name="aud" value="<?= $aud ?>">
                <input type="hidden" name="campaign_id" value="<?= $id ?>"><input type="hidden" name="prize_id" value="<?= (int) $p['id'] ?>">
                <div class="promo-prize-img"><?php if ($p['image_url']): ?><img src="<?= htmlspecialchars($p['image_url']) ?>" alt=""><?php else: ?><i data-lucide="image"></i><?php endif; ?></div>
                <input type="number" name="position" value="<?= (int) $p['position'] ?>" title="Tartib" style="width:64px" <?= $editable ? '' : 'disabled' ?>>
                <input type="text" name="title" value="<?= htmlspecialchars($p['title']) ?>" required maxlength="150" <?= $editable ? '' : 'disabled' ?>>
                <input type="number" name="quantity" value="<?= (int) $p['quantity'] ?>" min="1" max="1000" title="Soni" style="width:80px" <?= $editable ? '' : 'disabled' ?>>
                <?php if ($editable): ?>
                    <input type="file" name="image" accept="image/png,image/jpeg,image/webp">
                    <button class="btn btn-secondary btn-sm" name="action" value="save_prize">Saqlash</button>
                    <button class="btn btn-ghost btn-sm text-danger" name="action" value="delete_prize" formnovalidate data-confirm="«<?= htmlspecialchars($p['title']) ?>» o'chirilsinmi?">O'chirish</button>
                <?php endif; ?>
            </form>
            <?php endforeach; ?>
            <?php if ($editable): ?>
            <form method="post" enctype="multipart/form-data" class="promo-prize promo-prize-new">
                <input type="hidden" name="csrf_token" value="<?= $csrf ?>"><input type="hidden" name="aud" value="<?= $aud ?>">
                <input type="hidden" name="campaign_id" value="<?= $id ?>">
                <div class="promo-prize-img"><i data-lucide="plus"></i></div>
                <input type="number" name="position" value="<?= count($prizes) + 1 ?>" title="Tartib" style="width:64px">
                <input type="text" name="title" required maxlength="150" placeholder="<?= $aud === 'driver' ? 'Masalan: Motor moyi 4 L' : 'Masalan: Smartfon' ?>">
                <input type="number" name="quantity" value="1" min="1" max="1000" title="Soni" style="width:80px">
                <input type="file" name="image" accept="image/png,image/jpeg,image/webp">
                <button class="btn btn-primary btn-sm" name="action" value="save_prize"><i data-lucide="plus"></i> Qo'shish</button>
            </form>
            <?php endif; ?>
        </div>
    </div>

    <?php if ($top): ?>
    <div class="card">
        <div class="card-header"><h3 class="card-title"><?= $isLb ? 'Reyting (top-10)' : "Eng ko'p chipta" ?></h3></div>
        <div class="table-responsive"><table>
            <thead><tr><?php if ($isLb): ?><th>#</th><?php endif; ?><th>Ishtirokchi</th><th>Telefon</th><th class="text-right"><?= $isLb ? 'Ball' : 'Chipta' ?></th></tr></thead>
            <tbody><?php foreach ($top as $i => $t): ?>
                <tr><?php if ($isLb): ?><td class="num"><?= $i + 1 ?></td><?php endif; ?><td><a href="user.php?id=<?= (int) $t['id'] ?>"><?= htmlspecialchars($t['full_name']) ?></a></td>
                    <td class="num">+<?= htmlspecialchars($t['phone']) ?></td><td class="text-right num"><?= (int) $t['tickets'] ?></td></tr>
            <?php endforeach; ?></tbody>
        </table></div>
    </div>
    <?php endif; ?>
    <?php endif; ?>

    <!-- Aksiya sozlamalari -->
    <div class="card"><div class="card-header"><h3 class="card-title">Aksiya sozlamalari</h3></div><div class="card-body">
        <form method="post" data-dirty-guard>
            <input type="hidden" name="csrf_token" value="<?= $csrf ?>"><input type="hidden" name="aud" value="<?= $aud ?>">
            <input type="hidden" name="campaign_id" value="<?= $id ?>">
            <?php $dis = ($campaign && !$editable) ? 'disabled' : ''; ?>
            <div class="form-group"><label>Nomi</label>
                <input type="text" name="title" required maxlength="150" value="<?= htmlspecialchars((string) $f['title']) ?>" placeholder="Dekabr sovrinli o'yini" <?= $dis ?>></div>
            <div class="form-group"><label>Tavsif (ilovada ko'rinadi)</label>
                <textarea name="description" rows="3" maxlength="1000" <?= $dis ?>><?= htmlspecialchars((string) $f['description']) ?></textarea></div>
            <div class="promo-form-row">
                <div class="form-group"><label>Boshlanishi (Toshkent)</label><input type="datetime-local" name="starts_at" required value="<?= htmlspecialchars((string) $f['starts_at']) ?>" <?= $dis ?>></div>
                <div class="form-group"><label>Tugashi (Toshkent)</label><input type="datetime-local" name="ends_at" required value="<?= htmlspecialchars((string) $f['ends_at']) ?>" <?= $dis ?>></div>
            </div>
            <div class="form-group"><label>Chipta qachon beriladi (referal sharti)</label>
                <select name="condition" <?= $dis ?>><?php foreach ($conditions as $k => $v): ?>
                    <option value="<?= $k ?>" <?= $f['condition'] === $k ? 'selected' : '' ?>>Taklif qilingan odam: <?= $v ?></option><?php endforeach; ?></select></div>
            <div class="form-group"><label>G'olib qanday aniqlanadi</label>
                <select name="mode" <?= $dis ?>>
                    <option value="draw" <?= ($f['mode'] ?? 'draw') === 'draw' ? 'selected' : '' ?>>RANDOM qur'a — har bir chipta yutish imkoniyati</option>
                    <option value="leaderboard" <?= ($f['mode'] ?? 'draw') === 'leaderboard' ? 'selected' : '' ?>>Eng ko'p ball — bali eng baland odam yutadi</option>
                </select></div>
            <div class="promo-form-row">
                <div class="form-group"><label>Bitta taklif uchun chipta (ball)</label><input type="number" name="tickets_per_referral" min="1" max="100" required value="<?= (int) $f['tickets_per_referral'] ?>" <?= $dis ?>></div>
                <div class="form-group"><label>G'oliblar soni</label><input type="number" name="winners_count" min="1" max="1000" required value="<?= (int) $f['winners_count'] ?>" <?= $dis ?>></div>
            </div>
            <p class="form-hint">Faqat <?= $aud === 'driver' ? 'haydovchi haydovchini' : 'mijoz mijozni' ?> taklif qilsa hisoblanadi. Bir guruhda aksiyalar muddati ustma-ust tushmasligi kerak. Bitta odam bitta aksiyada faqat bir marta yutadi. «Eng ko'p ball»da ball = chiptalar soni, teng bo'lsa — shu ballga birinchi yetgan yutadi.</p>
            <?php if (!$campaign || $editable): ?>
                <button class="btn btn-primary" name="action" value="save_campaign"><?= $campaign ? 'Saqlash' : 'Aksiyani yaratish' ?></button>
            <?php else: ?>
                <div class="text-muted">G'oliblar aniqlangan — aksiyani o'zgartirib bo'lmaydi.</div>
            <?php endif; ?>
        </form>
    </div></div>
<?php endif; ?>
</div>
<style>
.promo-prize { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; padding: 10px 0; border-bottom: 1px solid var(--border); }
.promo-prize:last-child { border-bottom: 0; }
.promo-prize input[type=text] { flex: 1 1 200px; min-width: 160px; }
.promo-prize input[type=file] { max-width: 220px; font-size: 12px; }
.promo-prize-img { width: 48px; height: 48px; border-radius: 10px; background: var(--gray-100); display: grid; place-items: center; overflow: hidden; flex-shrink: 0; color: var(--muted); }
.promo-prize-img img { width: 100%; height: 100%; object-fit: cover; }
.promo-form-row { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
@media (max-width: 640px) { .promo-form-row { grid-template-columns: 1fr; } }
</style>
<?php include 'includes/footer.php'; ?>
