<?php
/**
 * Go bonus (Шерзодбек 31.12.2026): sovg'alar, arizalar, vazifalar,
 * balanslar va reyting — bitta sahifa, ?tab=gifts|redemptions|tasks|balances|rating.
 *
 * Panel faqat KO'RSATADI; har bir o'zgarish backend orqali (/go/internal/*,
 * go_service.py): Go harakati, qoldiq va audit u yerda bitta tranzaksiyada.
 */
require_once 'config.php';
requireAdmin();
requirePagePerm('promo');
requireCsrfToken();

$db = getDbConnection();
$db->exec("SET TIME ZONE 'Asia/Tashkent'");
$adminId = (int) $_SESSION['admin_user_id'];
$isSuper = currentAdminRole() === 'super_admin';

$tabs = ['gifts' => "Sovg'alar", 'redemptions' => 'Almashtirish arizalari', 'tasks' => 'Vazifalar',
         'balances' => 'Go balanslar', 'rating' => 'Reyting'];
$tab = (string) ($_GET['tab'] ?? $_POST['tab'] ?? 'gifts');
if (!isset($tabs[$tab])) $tab = 'gifts';
$self = 'go.php?tab=' . $tab;
$pageTitle = 'Go bonus — ' . $tabs[$tab];
$currentPage = 'go_' . $tab;

$cats = ['free' => 'Komissiyasiz kunlar', 'fuel' => "Yoqilg'i", 'paynet' => 'Paynet', 'clothes' => 'Kiyim',
         'priority' => 'Ustuvorlik', 'other' => 'Boshqa'];
$auds = ['driver' => 'Haydovchi', 'client' => 'Mijoz', 'all' => 'Hamma'];
$giftStatus = ['active' => ['Faol', 'success'], 'hidden' => ['Yashirin', 'secondary'], 'archived' => ['Arxiv', 'secondary']];
$redStatus = ['new' => ['Yangi', 'warning'], 'done' => ['Berildi', 'success'], 'rejected' => ['Rad etildi', 'danger']];

function h($v): string { return htmlspecialchars((string) $v, ENT_QUOTES); }
function nf($v): string { return number_format((float) $v, 0, '', ' '); }
function goBack(string $url, string $kind, string $msg): void {
    $_SESSION['toast'] = [$kind, $msg];
    header('Location: ' . $url);
    exit;
}
function goRun(string $back, array $r, string $ok): void {
    goBack($back, $r['ok'] ? 'success' : 'error', $r['ok'] ? $ok : (string) $r['error']);
}
function intOrNull(string $k): ?int {
    $v = trim((string) ($_POST[$k] ?? ''));
    return $v === '' ? null : (int) $v;
}

// ------------------------------------------------------------------ POST
if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    $a = (string) ($_POST['action'] ?? '');
    // Faqat shu sahifaning o'z manziliga qaytamiz
    $q = (string) ($_POST['back'] ?? '');
    $back = $self . (preg_match('~^(&[a-z_]+=[^&\s]*)*$~u', $q) ? $q : '');
    if ($a === 'save_gift') {
        $id = (int) ($_POST['id'] ?? 0);
        $auto = ($_POST['delivery'] ?? '') === 'auto';
        $payload = [
            'admin_id' => $adminId, 'id' => $id ?: null,
            'title' => trim((string) $_POST['title']), 'description' => trim((string) $_POST['description']),
            'category' => (string) $_POST['category'], 'price_go' => (int) $_POST['price_go'],
            'cost_sum' => (float) ($_POST['cost_sum'] ?: 0), 'stock' => intOrNull('stock'),
            'audience' => (string) $_POST['audience'], 'delivery' => $auto ? 'auto' : 'manual',
            'auto_action' => $auto ? (string) $_POST['auto_action'] : null,
            'auto_value' => $auto ? (int) $_POST['auto_value'] : null,
            'per_user_limit' => intOrNull('per_user_limit'), 'limit_period' => (string) $_POST['limit_period'],
            'starts_at' => $_POST['starts_at'] ?: null, 'ends_at' => $_POST['ends_at'] ?: null,
            'sort' => (int) $_POST['sort'],
        ];
        $want = (string) $_POST['status'];
        $f = $_FILES['image'] ?? null;
        $hasFile = $f && ($f['error'] ?? UPLOAD_ERR_NO_FILE) !== UPLOAD_ERR_NO_FILE;
        $fail = function (string $msg) use ($id, $self) {
            $_SESSION['go_form'] = $_POST;
            goBack($self . ($id ? "&id=$id" : '&new=1'), 'error', $msg);
        };
        if ($hasFile) {
            if ($f['error'] !== UPLOAD_ERR_OK || $f['size'] > 2 * 1024 * 1024) $fail('Rasm 2 MB dan oshmasin');
            $mime = (new finfo(FILEINFO_MIME_TYPE))->file($f['tmp_name']);
            if (!in_array($mime, ['image/jpeg', 'image/png'], true)) $fail('Rasm JPG yoki PNG bo\'lsin');
        }
        // Faol qilish uchun rasm kerak: yangi sovg'a avval yashirin saqlanadi
        $r = internalApiPost('/go/internal/gifts', $payload + ['status' => $hasFile && $want === 'active' ? 'hidden' : $want]);
        if (!$r['ok']) $fail((string) $r['error']);
        $gid = (int) $r['data']['id'];
        if ($hasFile) {
            $u = internalApiUpload("/go/internal/gifts/$gid/image", $f['tmp_name'], (string) $f['name'], $mime);
            if (!$u['ok']) goBack("$self&id=$gid", 'error', "Sovg'a yashirin saqlandi, rasm yuklanmadi: " . $u['error']);
            if ($want === 'active') {
                $r = internalApiPost('/go/internal/gifts', array_merge($payload, ['id' => $gid, 'status' => 'active']));
                if (!$r['ok']) goBack("$self&id=$gid", 'error', (string) $r['error']);
            }
        }
        goBack($self, 'success', "Sovg'a saqlandi");
    }
    if ($a === 'redeem_ok' || $a === 'redeem_no') {
        goRun($back, internalApiPost('/go/internal/redemptions/' . (int) $_POST['id'],
            ['admin_id' => $adminId, 'ok' => $a === 'redeem_ok', 'note' => trim((string) ($_POST['note'] ?? ''))]),
            $a === 'redeem_ok' ? 'Berildi deb belgilandi' : 'Rad etildi, Go qaytarildi');
    }
    if ($a === 'photo_ok' || $a === 'photo_no') {
        goRun($back, internalApiPost('/go/internal/submissions/' . (int) $_POST['id'],
            ['admin_id' => $adminId, 'ok' => $a === 'photo_ok', 'note' => trim((string) ($_POST['note'] ?? ''))]),
            $a === 'photo_ok' ? 'Tasdiqlandi, Go berildi' : 'Rad etildi');
    }
    if ($a === 'save_task') {
        goRun($back, internalApiPost('/go/internal/tasks/' . rawurlencode((string) $_POST['code']),
            ['admin_id' => $adminId, 'amount' => (int) $_POST['amount'],
             'limit_value' => (int) ($_POST['limit_value'] ?? 1), 'active' => !empty($_POST['active'])]), 'Vazifa saqlandi');
    }
    if ($a === 'settings') {
        $v = ['go_enabled' => empty($_POST['go_enabled']) ? 0 : 1];
        foreach (['go_day_price', 'go_min_orders', 'go_online_hours', 'go_points_per_order', 'go_monthly_budget', 'go_channel', 'go_regions'] as $k) {
            if (isset($_POST[$k])) $v[$k] = trim((string) $_POST[$k]);
        }
        if (isset($v['go_monthly_budget'])) $v['go_monthly_budget'] = preg_replace('/\s+/u', '', $v['go_monthly_budget']) ?: '0';
        goRun($back, internalApiPost('/go/internal/settings', ['admin_id' => $adminId, 'values' => $v]), 'Sozlamalar saqlandi');
    }
    if ($a === 'adjust') {
        if (!$isSuper) goBack($back, 'error', 'Faqat super admin');
        $n = abs((int) $_POST['amount']) * (($_POST['sign'] ?? '+') === '-' ? -1 : 1);
        goRun($back, internalApiPost('/go/internal/adjust', ['admin_id' => $adminId, 'user_id' => (int) $_POST['user_id'],
            'amount' => $n, 'reason' => trim((string) $_POST['reason'])]), "Balans o'zgartirildi");
    }
    if ($a === 'prize') {
        goRun($back, internalApiPost('/go/internal/results/' . (int) $_POST['id'] . '/prize', ['admin_id' => $adminId,
            'prize' => trim((string) $_POST['prize']), 'go' => (int) ($_POST['go'] ?? 0)]), "Sovg'a belgilandi");
    }
    if ($a === 'close_month') {
        $r = internalApiPost('/go/internal/close', ['admin_id' => $adminId, 'month' => (string) $_POST['month']]);
        if ($r['ok'] && empty($r['data']['closed'])) goBack($back, 'error', 'Oy allaqachon yopilgan yoki Go undan keyin ishga tushgan');
        goRun($back, $r, 'Oy yopildi');
    }
    goBack($self, 'error', "Noma'lum amal");
}

// --------------------------------------------------------------- ma'lumot
$csrf = generateCsrfToken();
$set = [];
foreach ($db->query("SELECT key, value FROM app_settings WHERE key LIKE 'go\\_%'") as $r) {
    $set[$r['key']] = (string) json_decode((string) $r['value'], true);
}
$counts = $db->query("SELECT (SELECT COUNT(*) FROM gift_redemptions WHERE status = 'new') AS red,
                             (SELECT COUNT(*) FROM go_task_submissions WHERE status = 'pending') AS sub")->fetch();
$regions = array_values(array_filter(array_map('trim', preg_split('/[,\n]/u', $set['go_regions'] ?? ''))));
$hidden = fn(string $back = '') => '<input type="hidden" name="tab" value="'
    . h($tab) . '"><input type="hidden" name="back" value="' . h($back) . '">';
$perPage = 50;
$page = max(1, (int) ($_GET['page'] ?? 1));
$off = ($page - 1) * $perPage;
$pager = function (int $total, string $q) use ($page, $perPage, $self) {
    if ($total <= $perPage) return;
    echo '<div class="card-body" style="display:flex;gap:10px;align-items:center">';
    if ($page > 1) echo '<a class="btn btn-secondary btn-sm" href="' . h("$self$q&page=" . ($page - 1)) . '">Oldingi</a>';
    echo '<span class="text-muted">' . $page . ' / ' . (int) ceil($total / $perPage) . '</span>';
    if ($page * $perPage < $total) echo '<a class="btn btn-secondary btn-sm" href="' . h("$self$q&page=" . ($page + 1)) . '">Keyingi</a>';
    echo '</div>';
};

include 'includes/header.php';
?>
<div class="content">
<div class="page-head">
    <div><h2>Go bonus</h2><div class="sub"><?= h($tabs[$tab]) ?><?= ($set['go_enabled'] ?? '1') === '1' ? '' : " · <b>hozir o'chirilgan</b>" ?></div></div>
    <?php if ($tab === 'gifts' && !isset($_GET['new']) && !isset($_GET['id'])): ?>
        <div class="page-actions"><a class="btn btn-primary" href="<?= $self ?>&new=1"><i data-lucide="plus"></i> Yangi sovg'a</a></div>
    <?php endif; ?>
</div>
<div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:16px">
    <?php foreach ($tabs as $k => $n): $c = ['redemptions' => (int) $counts['red'], 'tasks' => (int) $counts['sub']][$k] ?? 0; ?>
        <a class="btn btn-sm <?= $k === $tab ? 'btn-primary' : 'btn-secondary' ?>" href="go.php?tab=<?= $k ?>"><?= h($n) ?><?= $c ? " ($c)" : '' ?></a>
    <?php endforeach; ?>
</div>

<?php if ($tab === 'gifts' && (isset($_GET['new']) || isset($_GET['id']))):
    $g = ['id' => 0, 'title' => '', 'description' => '', 'image_url' => null, 'category' => 'other', 'price_go' => '', 'cost_sum' => '',
          'stock' => '', 'audience' => 'driver', 'delivery' => 'manual', 'auto_action' => 'commission_free', 'auto_value' => 1,
          'per_user_limit' => '', 'limit_period' => 'total', 'starts_at' => '', 'ends_at' => '', 'sort' => 0, 'status' => 'active'];
    if (!empty($_GET['id'])) {
        $st = $db->prepare('SELECT * FROM gifts WHERE id = ?');
        $st->execute([(int) $_GET['id']]);
        $row = $st->fetch();
        if ($row) {
            $g = $row;
            foreach (['starts_at', 'ends_at'] as $k) $g[$k] = $g[$k] ? date('Y-m-d\TH:i', strtotime($g[$k])) : '';
            $g['cost_sum'] = (float) $g['cost_sum'] ? (string) (float) $g['cost_sum'] : '';
        }
    }
    if (!empty($_SESSION['go_form'])) $g = array_merge($g, array_intersect_key($_SESSION['go_form'], $g));
    unset($_SESSION['go_form']);
    $opt = function (array $list, $cur) {
        foreach ($list as $k => $n) echo '<option value="' . h($k) . '"' . ((string) $k === (string) $cur ? ' selected' : '') . '>' . h($n) . '</option>';
    }; ?>
    <div class="card"><div class="card-body">
        <form method="post" enctype="multipart/form-data">
            <input type="hidden" name="csrf_token" value="<?= h($csrf) ?>"><?= $hidden() ?><input type="hidden" name="id" value="<?= (int) $g['id'] ?>">
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:14px">
                <div class="form-group"><label>Nomi (60 belgigacha)</label><input class="form-control" name="title" maxlength="60" required value="<?= h($g['title']) ?>"></div>
                <div class="form-group"><label>Turkum</label><select class="form-control" name="category"><?php $opt($cats, $g['category']); ?></select></div>
                <div class="form-group"><label>Narxi, Go</label><input class="form-control" type="number" name="price_go" min="2" required value="<?= h($g['price_go']) ?>"></div>
                <div class="form-group"><label>Bizga tannarxi, so'm</label><input class="form-control" type="number" name="cost_sum" min="0" value="<?= h($g['cost_sum']) ?>">
                    <div class="form-hint">Oylik byudjet shu bo'yicha hisoblanadi.</div></div>
                <div class="form-group"><label>Qoldiq</label><input class="form-control" type="number" name="stock" min="0" value="<?= h($g['stock']) ?>" placeholder="bo'sh — cheksiz"></div>
                <div class="form-group"><label>Kimga</label><select class="form-control" name="audience"><?php $opt($auds, $g['audience']); ?></select></div>
                <div class="form-group"><label>Berish usuli</label><select class="form-control" name="delivery" id="goDelivery"><?php $opt(['manual' => "Qo'lda (ariza tushadi)", 'auto' => 'Avtomatik'], $g['delivery']); ?></select></div>
                <div class="form-group go-auto"><label>Avtomatik amal</label><select class="form-control" name="auto_action"><?php $opt(['commission_free' => 'Komissiya 0%', 'priority' => 'Buyurtma birinchi unga'], $g['auto_action']); ?></select></div>
                <div class="form-group go-auto"><label>Necha kun</label><input class="form-control" type="number" name="auto_value" min="1" max="365" value="<?= h($g['auto_value'] ?: 1) ?>"></div>
                <div class="form-group"><label>Bir kishiga limit</label><input class="form-control" type="number" name="per_user_limit" min="1" value="<?= h($g['per_user_limit']) ?>" placeholder="bo'sh — cheksiz"></div>
                <div class="form-group"><label>Limit davri</label><select class="form-control" name="limit_period"><?php $opt(['total' => 'Jami', 'month' => 'Har oyda'], $g['limit_period']); ?></select></div>
                <div class="form-group"><label>Boshlanishi</label><input class="form-control" type="datetime-local" name="starts_at" value="<?= h($g['starts_at']) ?>"></div>
                <div class="form-group"><label>Tugashi</label><input class="form-control" type="datetime-local" name="ends_at" value="<?= h($g['ends_at']) ?>"></div>
                <div class="form-group"><label>Tartib raqami</label><input class="form-control" type="number" name="sort" value="<?= h($g['sort']) ?>"></div>
                <div class="form-group"><label>Holat</label><select class="form-control" name="status"><?php $opt(['active' => 'Faol', 'hidden' => 'Yashirin', 'archived' => 'Arxiv'], $g['status']); ?></select></div>
            </div>
            <div class="form-group"><label>Tavsif (300 belgigacha)</label><textarea class="form-control" name="description" maxlength="300" rows="3"><?= h($g['description']) ?></textarea></div>
            <div class="form-group"><label>Rasm (JPG yoki PNG, 2 MB gacha)</label>
                <?php if ($g['image_url']): ?><div style="margin-bottom:8px"><img src="<?= h((string) ($g['image_url'])) ?>" alt="" style="height:90px;border-radius:12px"></div><?php endif; ?>
                <input type="file" name="image" accept="image/jpeg,image/png"></div>
            <div style="display:flex;gap:10px"><button class="btn btn-primary" name="action" value="save_gift">Saqlash</button>
                <a class="btn btn-ghost" href="<?= $self ?>">Bekor</a></div>
            <p class="form-hint">Narx o'zgarsa ham, avval yuborilgan arizalarda eski narx qoladi. O'chirish o'rniga arxivlanadi.</p>
        </form>
    </div></div>
    <script>
    (function () {
        var s = document.getElementById('goDelivery');
        function f() { document.querySelectorAll('.go-auto').forEach(function (e) { e.style.display = s.value === 'auto' ? '' : 'none'; }); }
        s.addEventListener('change', f); f();
    })();
    </script>

<?php elseif ($tab === 'gifts'):
    $arch = isset($_GET['archive']);
    $list = $db->query("SELECT g.*, (SELECT COUNT(*) FROM gift_redemptions r WHERE r.gift_id = g.id AND r.status <> 'rejected') AS taken
                          FROM gifts g WHERE g.status " . ($arch ? '=' : '<>') . " 'archived' ORDER BY g.sort, g.id")->fetchAll();
    $spent = (float) $db->query("SELECT COALESCE(SUM(cost_sum),0) FROM gift_redemptions WHERE status <> 'rejected' AND created_at >= date_trunc('month', now())")->fetchColumn(); ?>
    <div class="card"><div class="card-body">
        <form method="post" style="display:flex;gap:12px;align-items:flex-end;flex-wrap:wrap"><input type="hidden" name="csrf_token" value="<?= h($csrf) ?>"><?= $hidden() ?>
            <input type="hidden" name="go_enabled" value="<?= ($set['go_enabled'] ?? '1') === '1' ? 1 : '' ?>">
            <div class="form-group" style="margin:0"><label>Oylik sovg'a byudjeti, so'm (0 — cheklanmagan)</label>
                <input class="form-control" name="go_monthly_budget" inputmode="numeric" value="<?= h($set['go_monthly_budget'] ?? '0') ?>"></div>
            <button class="btn btn-secondary" name="action" value="settings">Saqlash</button>
            <span class="text-muted">Shu oyda: <b><?= nf($spent) ?></b> so'm. Byudjet tugasa, qo'lda beriladigan sovg'alar «Tugadi» bo'ladi.</span>
        </form>
    </div></div>
    <div class="card">
        <?php if (!$list): ?><div class="empty-state"><i data-lucide="gift"></i><div><b>Sovg'a yo'q</b></div></div><?php else: ?>
        <div class="table-responsive"><table>
            <thead><tr><th></th><th>Sovg'a</th><th>Kimga</th><th>Berish</th><th class="text-right">Narxi</th><th class="text-right">Tannarxi</th><th class="text-right">Qoldiq</th><th class="text-right">Olingan</th><th>Holat</th></tr></thead><tbody>
            <?php foreach ($list as $g): [$bt, $bc] = $giftStatus[$g['status']]; ?>
                <tr>
                    <td><?php if ($g['image_url']): ?><img src="<?= h((string) ($g['image_url'])) ?>" alt="" style="width:44px;height:44px;object-fit:cover;border-radius:10px"><?php endif; ?></td>
                    <td><a href="<?= $self ?>&id=<?= (int) $g['id'] ?>"><b><?= h($g['title']) ?></b></a><small class="sub"><?= h($cats[$g['category']]) ?></small></td>
                    <td><?= h($auds[$g['audience']]) ?></td>
                    <td><?= $g['delivery'] === 'auto' ? 'Avtomatik: ' . ($g['auto_action'] === 'priority' ? 'ustuvorlik' : '0%') . ', ' . (int) $g['auto_value'] . ' kun' : "Qo'lda" ?></td>
                    <td class="text-right num"><?= nf($g['price_go']) ?> Go</td>
                    <td class="text-right num"><?= nf($g['cost_sum']) ?></td>
                    <td class="text-right num"><?= $g['stock'] === null ? '∞' : (int) $g['stock'] ?></td>
                    <td class="text-right num"><?= (int) $g['taken'] ?></td>
                    <td><span class="badge badge-<?= $bc ?>"><?= $bt ?></span></td>
                </tr>
            <?php endforeach; ?></tbody></table></div>
        <?php endif; ?>
    </div>
    <p><a href="<?= $self . ($arch ? '' : '&archive=1') ?>"><?= $arch ? 'Faol ro\'yxatga qaytish' : 'Arxivni ko\'rish' ?></a></p>

<?php elseif ($tab === 'redemptions'):
    $f = ['status' => $_GET['status'] ?? 'new', 'gift' => (int) ($_GET['gift'] ?? 0), 'from' => $_GET['from'] ?? '', 'to' => $_GET['to'] ?? '', 'region' => $_GET['region'] ?? ''];
    $w = ['1=1']; $p = [];
    if (isset($redStatus[$f['status']])) { $w[] = 'r.status = ?'; $p[] = $f['status']; }
    if ($f['gift']) { $w[] = 'r.gift_id = ?'; $p[] = $f['gift']; }
    foreach (['from' => '>=', 'to' => '<='] as $k => $op) {
        if (preg_match('/^\d{4}-\d\d-\d\d$/', $f[$k])) { $w[] = "r.created_at::date $op ?::date"; $p[] = $f[$k]; }
    }
    if ($f['region'] !== '') { $w[] = 'b.region = ?'; $p[] = $f['region']; }
    $from = "FROM gift_redemptions r JOIN users u ON u.id = r.user_id LEFT JOIN go_balances b ON b.user_id = u.id
             LEFT JOIN users a ON a.id = r.handled_by WHERE " . implode(' AND ', $w);
    $st = $db->prepare("SELECT COUNT(*) $from"); $st->execute($p); $total = (int) $st->fetchColumn();
    $st = $db->prepare("SELECT r.*, u.full_name, u.phone, u.role, b.region, a.full_name AS admin_name $from
                        ORDER BY (r.status = 'new') DESC, r.id DESC LIMIT $perPage OFFSET $off");
    $st->execute($p); $list = $st->fetchAll();
    $qs = ''; foreach ($f as $k => $v) $qs .= "&$k=" . rawurlencode((string) $v); ?>
    <div class="card"><div class="card-body"><form method="get" style="display:flex;gap:10px;flex-wrap:wrap;align-items:flex-end">
        <input type="hidden" name="tab" value="redemptions">
        <select class="form-control" name="status" style="width:auto"><option value="all">Hamma holat</option><?php foreach ($redStatus as $k => $v): ?><option value="<?= $k ?>" <?= $f['status'] === $k ? 'selected' : '' ?>><?= $v[0] ?></option><?php endforeach; ?></select>
        <select class="form-control" name="gift" style="width:auto"><option value="0">Hamma sovg'a</option><?php foreach ($db->query('SELECT id, title FROM gifts ORDER BY title') as $g): ?><option value="<?= (int) $g['id'] ?>" <?= $f['gift'] === (int) $g['id'] ? 'selected' : '' ?>><?= h($g['title']) ?></option><?php endforeach; ?></select>
        <select class="form-control" name="region" style="width:auto"><option value="">Hamma hudud</option><?php foreach ($regions as $r): ?><option <?= $f['region'] === $r ? 'selected' : '' ?>><?= h($r) ?></option><?php endforeach; ?></select>
        <input class="form-control" type="date" name="from" style="width:auto" value="<?= h($f['from']) ?>"><input class="form-control" type="date" name="to" style="width:auto" value="<?= h($f['to']) ?>">
        <button class="btn btn-secondary">Ko'rsatish</button></form></div></div>
    <div class="card">
        <?php if (!$list): ?><div class="empty-state"><i data-lucide="inbox"></i><div><b>Ariza yo'q</b></div></div><?php else: ?>
        <div class="table-responsive"><table><thead><tr><th>#</th><th>Kim</th><th>Sovg'a</th><th>Sana</th><th>Holat</th><th>Amal</th></tr></thead><tbody>
        <?php foreach ($list as $r): [$bt, $bc] = $redStatus[$r['status']]; ?>
            <tr>
                <td class="num"><?= (int) $r['id'] ?></td>
                <td><a href="user.php?id=<?= (int) $r['user_id'] ?>"><?= h($r['full_name']) ?></a><small class="sub">+<?= h($r['phone']) ?> · <?= $r['role'] === 'owner' ? 'haydovchi' : 'mijoz' ?><?= $r['region'] ? ' · ' . h($r['region']) : '' ?></small></td>
                <td><b><?= h($r['gift_title']) ?></b><small class="sub"><?= nf($r['price_go']) ?> Go</small></td>
                <td><?= date('d.m.Y H:i', strtotime($r['created_at'])) ?></td>
                <td><span class="badge badge-<?= $bc ?>"><?= $bt ?></span>
                    <?php if ($r['handled_at']): ?><small class="sub"><?= h($r['admin_name'] ?? 'avtomatik') ?> · <?= date('d.m.Y H:i', strtotime($r['handled_at'])) ?></small><?php endif; ?>
                    <?php if ($r['reject_reason'] || $r['admin_note']): ?><small class="sub"><?= h($r['reject_reason'] ?: $r['admin_note']) ?></small><?php endif; ?></td>
                <td><?php if ($r['status'] === 'new'): ?><form method="post" class="inline-form"><input type="hidden" name="csrf_token" value="<?= h($csrf) ?>"><?= $hidden($qs) ?><input type="hidden" name="id" value="<?= (int) $r['id'] ?>">
                    <input class="form-control" name="note" maxlength="300" placeholder="Izoh / rad sababi" style="min-width:180px">
                    <button class="btn btn-primary btn-sm" name="action" value="redeem_ok" data-confirm="Sovg'a haqiqatan berildimi?">Berildi</button>
                    <button class="btn btn-ghost btn-sm" name="action" value="redeem_no" data-confirm="Rad etilsinmi? Go qaytariladi.">Rad etish</button></form><?php endif; ?></td>
            </tr>
        <?php endforeach; ?></tbody></table></div><?php $pager($total, $qs); ?>
        <?php endif; ?>
    </div>

<?php elseif ($tab === 'tasks'):
    $tasks = $db->query("SELECT t.*, (SELECT COUNT(*) FROM go_transactions x WHERE x.reason = t.code) AS times FROM go_tasks t ORDER BY sort")->fetchAll();
    $subs = $db->query("SELECT s.*, u.full_name, u.phone, t.title_uz, t.amount FROM go_task_submissions s JOIN users u ON u.id = s.user_id
                          JOIN go_tasks t ON t.code = s.task_code WHERE s.status = 'pending' ORDER BY s.id LIMIT 100")->fetchAll();
    $limNames = ['once' => '1 marta', 'day' => 'kuniga', 'week' => 'haftada 1 marta', 'per_invite' => 'har taklif uchun 1 marta']; ?>
    <div class="card"><div class="card-header"><h3 class="card-title">Tekshiruvdagi rasmlar</h3></div>
        <?php if (!$subs): ?><div class="empty-state"><i data-lucide="image"></i><div>Tekshiriladigan rasm yo'q</div></div><?php else: ?>
        <div class="table-responsive"><table><thead><tr><th>Rasm</th><th>Kim</th><th>Vazifa</th><th>Sana</th><th>Amal</th></tr></thead><tbody>
        <?php foreach ($subs as $s): ?><tr>
            <td><a href="<?= h((string) ($s['photo_url'])) ?>" target="_blank" rel="noopener"><img src="<?= h((string) ($s['photo_url'])) ?>" alt="" style="height:90px;border-radius:10px"></a></td>
            <td><a href="user.php?id=<?= (int) $s['user_id'] ?>"><?= h($s['full_name']) ?></a><small class="sub">+<?= h($s['phone']) ?></small></td>
            <td><?= h($s['title_uz']) ?><small class="sub">+<?= (int) $s['amount'] ?> Go</small></td>
            <td><?= date('d.m.Y H:i', strtotime($s['created_at'])) ?></td>
            <td><form method="post" class="inline-form"><input type="hidden" name="csrf_token" value="<?= h($csrf) ?>"><?= $hidden() ?><input type="hidden" name="id" value="<?= (int) $s['id'] ?>">
                <input class="form-control" name="note" maxlength="300" placeholder="Rad sababi">
                <button class="btn btn-primary btn-sm" name="action" value="photo_ok">Tasdiqlash</button>
                <button class="btn btn-ghost btn-sm" name="action" value="photo_no">Rad etish</button></form></td></tr>
        <?php endforeach; ?></tbody></table></div><?php endif; ?>
        <div class="card-body"><p class="form-hint">Profil hujjatlari <a href="drivers.php">«Hujjatlar tekshiruvi»</a>da tasdiqlanadi — Go o'zi tushadi.</p></div>
    </div>
    <div class="card"><div class="card-header"><h3 class="card-title">Vazifalar</h3></div>
        <div class="table-responsive"><table><thead><tr><th>Vazifa</th><th>Kimga</th><th class="text-right">Berilgan</th><th>Go, limit, holat</th></tr></thead><tbody>
        <?php foreach ($tasks as $t): ?><tr>
            <td><b><?= h($t['title_uz']) ?></b><small class="sub"><?= h($t['sub_uz']) ?></small></td>
            <td><?= h($auds[$t['audience']]) ?></td><td class="text-right num"><?= (int) $t['times'] ?></td>
            <td><form method="post" class="inline-form"><input type="hidden" name="csrf_token" value="<?= h($csrf) ?>"><?= $hidden() ?><input type="hidden" name="code" value="<?= h($t['code']) ?>">
                <input class="form-control" type="number" name="amount" min="1" max="10000" style="width:90px" value="<?= (int) $t['amount'] ?>" aria-label="Go"> Go,
                <?php if ($t['limit_type'] === 'day'): ?>kuniga <input class="form-control" type="number" name="limit_value" min="1" max="1000" style="width:80px" value="<?= (int) $t['limit_value'] ?>" aria-label="Limit"><?php else: ?><span class="text-muted"><?= $limNames[$t['limit_type']] ?? '' ?></span><?php endif; ?>
                <label><input type="checkbox" name="active" value="1" <?= $t['is_active'] ? 'checked' : '' ?>> yoqilgan</label>
                <button class="btn btn-secondary btn-sm" name="action" value="save_task">Saqlash</button></form></td></tr>
        <?php endforeach; ?></tbody></table></div>
    </div>
    <div class="card"><div class="card-header"><h3 class="card-title">Umumiy sozlamalar</h3></div><div class="card-body"><form method="post"><input type="hidden" name="csrf_token" value="<?= h($csrf) ?>"><?= $hidden() ?>
        <label><input type="checkbox" name="go_enabled" value="1" <?= ($set['go_enabled'] ?? '1') === '1' ? 'checked' : '' ?>> Go bonus ilovada yoqilgan</label>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:14px;margin-top:12px">
        <?php foreach (['go_day_price' => 'Kurs: necha Go = 1 kun komissiyasiz', 'go_min_orders' => "Sovg'a olish uchun eng kam buyurtma (haydovchi)",
                        'go_online_hours' => '«7 kun onlayn»: kuniga necha soat', 'go_points_per_order' => 'Reyting: 1 buyurtma uchun ball'] as $k => $n): ?>
            <div class="form-group"><label><?= h($n) ?></label><input class="form-control" type="number" name="<?= $k ?>" min="0" required value="<?= h($set[$k] ?? '') ?>"></div>
        <?php endforeach; ?>
            <div class="form-group"><label>Telegram kanal</label><input class="form-control" name="go_channel" required value="<?= h($set['go_channel'] ?? '') ?>">
                <div class="form-hint">Bot shu kanalda admin bo'lishi shart, aks holda a'zolik tekshirilmaydi.</div></div>
        </div>
        <div class="form-group"><label>Hududlar (vergul bilan)</label><textarea class="form-control" name="go_regions" rows="3"><?= h($set['go_regions'] ?? '') ?></textarea></div>
        <p class="form-hint">Kurs — ilovadagi yozuv. «1 kun komissiyasiz» sovg'asining narxi «Sovg'alar»da alohida o'zgartiriladi.</p>
        <button class="btn btn-primary" name="action" value="settings">Saqlash</button></form></div></div>

<?php elseif ($tab === 'balances'):
    $uid = (int) ($_GET['user'] ?? 0);
    $q = trim((string) ($_GET['q'] ?? '')); $sus = !empty($_GET['sus']);
    if ($uid):
        $st = $db->prepare('SELECT u.id, u.full_name, u.phone, u.role, COALESCE(b.balance,0) AS balance, b.region FROM users u LEFT JOIN go_balances b ON b.user_id = u.id WHERE u.id = ?');
        $st->execute([$uid]); $u = $st->fetch();
        if ($u):
        $st = $db->prepare('SELECT COUNT(*) FROM go_transactions WHERE user_id = ?'); $st->execute([$uid]); $total = (int) $st->fetchColumn();
        $st = $db->prepare("SELECT t.*, k.title_uz, a.full_name AS admin_name FROM go_transactions t LEFT JOIN go_tasks k ON k.code = t.reason
                             LEFT JOIN users a ON a.id = t.admin_id WHERE t.user_id = ? ORDER BY t.id DESC LIMIT $perPage OFFSET $off");
        $st->execute([$uid]); $tx = $st->fetchAll();
        $rn = ['redeem' => "Sovg'aga almashtirildi", 'refund' => 'Qaytarildi', 'admin' => 'Admin', 'prize' => "Reyting sovg'asi"]; ?>
        <div class="card"><div class="card-body"><dl class="kv"><dt>Foydalanuvchi</dt><dd><a href="user.php?id=<?= $uid ?>"><?= h($u['full_name']) ?></a> · +<?= h($u['phone']) ?></dd>
            <dt>Balans</dt><dd><b><?= nf($u['balance']) ?> Go</b></dd><dt>Hudud</dt><dd><?= h($u['region'] ?? '—') ?></dd></dl>
            <?php if ($isSuper): ?><form method="post" class="inline-form" style="margin-top:12px"><input type="hidden" name="csrf_token" value="<?= h($csrf) ?>"><?= $hidden("&user=$uid") ?><input type="hidden" name="user_id" value="<?= $uid ?>">
                <select class="form-control" name="sign" style="width:auto"><option value="+">Qo'shish</option><option value="-">Yechish</option></select>
                <input class="form-control" type="number" name="amount" min="1" max="100000" required placeholder="Go" style="width:110px">
                <input class="form-control" name="reason" maxlength="200" required placeholder="Sababi (foydalanuvchi ko'radi)">
                <button class="btn btn-primary btn-sm" name="action" value="adjust" data-confirm="Balans o'zgartirilsinmi?">Bajarish</button></form>
            <?php else: ?><p class="form-hint">Go qo'shish va yechish — faqat super admin.</p><?php endif; ?></div>
            <div class="table-responsive"><table><thead><tr><th>Sana</th><th>Nima uchun</th><th class="text-right">Go</th></tr></thead><tbody>
            <?php foreach ($tx as $t): ?><tr><td><?= date('d.m.Y H:i', strtotime($t['created_at'])) ?></td>
                <td><?= h($t['title_uz'] ?? $rn[$t['reason']] ?? $t['reason']) ?><?php if (in_array($t['reason'], ['admin', 'prize'], true)): ?><small class="sub"><?= h($t['note']) ?> · <?= h($t['admin_name'] ?? '') ?></small><?php endif; ?></td>
                <td class="text-right num"><?= $t['amount'] > 0 ? '+' : '' ?><?= nf($t['amount']) ?></td></tr><?php endforeach; ?>
            </tbody></table></div><?php $pager($total, "&user=$uid"); ?></div>
        <?php endif; ?>
    <?php else:
        // Shubhali: bitta telefondan ikkinchi hisob yoki kunlik limitdan oshgan takliflar
        $susSql = "SELECT inviter_id, COUNT(*) FILTER (WHERE go_block IS NOT NULL) AS blocked,
                          (SELECT MAX(n) FROM (SELECT COUNT(*) AS n FROM referrals x WHERE x.inviter_id = r.inviter_id GROUP BY x.created_at::date) d) AS day_max
                     FROM referrals r GROUP BY inviter_id";
        $lim = (int) $db->query("SELECT COALESCE(MAX(limit_value), 20) FROM go_tasks WHERE limit_type = 'day'")->fetchColumn();
        $w = ["u.role IN ('client','owner')", "u.phone NOT LIKE 'deleted-%'"]; $p = [];
        if ($q !== '') { $w[] = '(u.full_name ILIKE ? OR u.phone LIKE ?)'; $p[] = "%$q%"; $p[] = '%' . (preg_replace('/\D/', '', $q) ?: $q) . '%'; }
        else $w[] = $sus ? '1=1' : 'b.balance IS NOT NULL';
        if ($sus) $w[] = "(s.blocked > 0 OR s.day_max > $lim)";
        $from = "FROM users u LEFT JOIN go_balances b ON b.user_id = u.id LEFT JOIN ($susSql) s ON s.inviter_id = u.id WHERE " . implode(' AND ', $w);
        $st = $db->prepare("SELECT COUNT(*) $from"); $st->execute($p); $total = (int) $st->fetchColumn();
        $st = $db->prepare("SELECT u.id, u.full_name, u.phone, u.role, COALESCE(b.balance,0) AS balance, b.region, s.blocked, s.day_max $from ORDER BY balance DESC, u.id LIMIT $perPage OFFSET $off");
        $st->execute($p); $list = $st->fetchAll(); ?>
        <div class="card"><div class="card-body"><form method="get" style="display:flex;gap:10px;flex-wrap:wrap;align-items:center"><input type="hidden" name="tab" value="balances">
            <input class="form-control" name="q" value="<?= h($q) ?>" placeholder="Ism yoki telefon" style="max-width:260px">
            <label><input type="checkbox" name="sus" value="1" <?= $sus ? 'checked' : '' ?>> Shubhali</label><button class="btn btn-secondary">Qidirish</button></form></div>
        <?php if (!$list): ?><div class="empty-state"><i data-lucide="search"></i><div>Topilmadi</div></div><?php else: ?>
            <div class="table-responsive"><table><thead><tr><th>Kim</th><th>Hudud</th><th>Belgi</th><th class="text-right">Balans</th></tr></thead><tbody>
            <?php foreach ($list as $u): ?><tr><td><a href="<?= $self ?>&user=<?= (int) $u['id'] ?>"><b><?= h($u['full_name']) ?></b></a><small class="sub">+<?= h($u['phone']) ?> · <?= $u['role'] === 'owner' ? 'haydovchi' : 'mijoz' ?></small></td>
                <td><?= h($u['region'] ?? '—') ?></td>
                <td><?php if ((int) $u['blocked']): ?><span class="badge badge-danger">bitta telefondan <?= (int) $u['blocked'] ?> ta</span><?php endif; ?>
                    <?php if ((int) $u['day_max'] > $lim): ?><span class="badge badge-warning">kuniga <?= (int) $u['day_max'] ?> taklif</span><?php endif; ?></td>
                <td class="text-right num"><?= nf($u['balance']) ?> Go</td></tr><?php endforeach; ?></tbody></table></div><?php $pager($total, '&q=' . rawurlencode($q) . ($sus ? '&sus=1' : '')); ?>
        <?php endif; ?></div>
    <?php endif; ?>

<?php else:
    $month = preg_match('/^\d{4}-\d\d$/', (string) ($_GET['month'] ?? '')) ? $_GET['month'] : date('Y-m');
    $region = (string) ($_GET['region'] ?? '');
    $isCur = $month >= date('Y-m');
    $st = $db->prepare('SELECT closed_at FROM go_months WHERE month = ?'); $st->execute(["$month-01"]); $closed = $st->fetchColumn();
    $rows = $regs = []; $err = '';
    if ($closed) {
        $st = $db->prepare('SELECT r.*, a.full_name AS admin_name FROM go_month_results r LEFT JOIN users a ON a.id = r.prize_by WHERE month = ? ORDER BY place');
        $st->execute(["$month-01"]);
        foreach ($st->fetchAll() as $r) { if ($r['kind'] === 'driver') $rows[] = $r; else $regs[] = $r; }
    } else {
        $r = internalApiGet('/go/internal/scores?month=' . $month . ($region !== '' ? '&region=' . rawurlencode($region) : ''));
        if ($r['ok']) { $rows = $r['data']['drivers']; $regs = $r['data']['regions']; } else $err = (string) $r['error'];
    }
    $prizeForm = function (array $r) use ($hidden, $month) {
        if (!empty($r['prize_at'])) { echo '<span class="badge badge-success">' . h($r['prize']) . '</span><small class="sub">' . h($r['admin_name'] ?? '') . ' · ' . date('d.m.Y', strtotime($r['prize_at'])) . '</small>'; return; }
        echo '<form method="post" class="inline-form"><input type="hidden" name="csrf_token" value="' . h($csrf) . '">' . $hidden("&month=$month") . '<input type="hidden" name="id" value="' . (int) $r['id'] . '"><input class="form-control" name="prize" maxlength="200" placeholder="Sovg\'a">'
            . ($r['kind'] === 'driver' ? '<input class="form-control" type="number" name="go" min="0" placeholder="Go" style="width:90px">' : '')
            . '<button class="btn btn-secondary btn-sm" name="action" value="prize" data-confirm="Sovg\'a berildi deb belgilansinmi?">Berish</button></form>';
    }; ?>
    <div class="card"><div class="card-body"><form method="get" style="display:flex;gap:10px;flex-wrap:wrap;align-items:center"><input type="hidden" name="tab" value="rating">
        <input class="form-control" type="month" name="month" value="<?= h($month) ?>" max="<?= date('Y-m') ?>" style="width:auto">
        <?php if (!$closed): ?><select class="form-control" name="region" style="width:auto"><option value="">Hamma hudud</option><?php foreach ($regions as $r): ?><option <?= $region === $r ? 'selected' : '' ?>><?= h($r) ?></option><?php endforeach; ?></select><?php endif; ?>
        <button class="btn btn-secondary">Ko'rsatish</button>
        <span class="text-muted"><?= $closed ? 'Yopilgan: ' . date('d.m.Y H:i', strtotime($closed)) : ($isCur ? "Oy davom etmoqda — 1-kuni o'zi yopiladi" : 'Yopilmagan') ?></span></form>
        <?php if (!$closed && !$isCur): ?><form method="post" style="margin-top:10px"><input type="hidden" name="csrf_token" value="<?= h($csrf) ?>"><?= $hidden("&month=$month") ?><input type="hidden" name="month" value="<?= h($month) ?>"><button class="btn btn-primary btn-sm" name="action" value="close_month">Oyni yopish</button></form><?php endif; ?>
        <?php if ($err): ?><p class="text-danger"><?= h($err) ?></p><?php endif; ?></div></div>
    <?php foreach ([['Haydovchilar', $rows, 'ball'], ['Hududlar', $regs, 'faol yangi haydovchi']] as [$n, $l, $unit]): ?>
    <div class="card"><div class="card-header"><h3 class="card-title"><?= $n ?></h3></div>
        <?php if (!$l): ?><div class="empty-state"><i data-lucide="trophy"></i><div>Natija yo'q</div></div><?php else: ?>
        <div class="table-responsive"><table><thead><tr><th>#</th><th>Nomi</th><th class="text-right"><?= $unit ?></th><?= $closed ? "<th>Sovg'a</th>" : '' ?></tr></thead><tbody>
        <?php foreach ($l as $r): ?><tr><td class="num"><?= (int) $r['place'] ?></td>
            <td><?php if (!empty($r['user_id'])): ?><a href="user.php?id=<?= (int) $r['user_id'] ?>"><?= h($r['name']) ?></a><?php else: ?><?= h($r['name']) ?><?php endif; ?><?php if (!empty($r['region'])): ?><small class="sub"><?= h($r['region']) ?></small><?php endif; ?></td>
            <td class="text-right num"><?= nf($r['score']) ?></td><?php if ($closed): ?><td><?php $prizeForm($r); ?></td><?php endif; ?></tr><?php endforeach; ?>
        </tbody></table></div><?php endif; ?></div>
    <?php endforeach; ?>
<?php endif; ?>
</div>

<?php include 'includes/footer.php'; ?>
