<?php
/**
 * Promokodlar va blogerlar (Sherzodbek, 17.12.2026).
 *
 * Mijoz buyurtma berishda (yoki balans ekranida) promokod kiritadi —
 * bonus balansiga tushadi (kartaga yechib bo'lmaydi, faqat buyurtmaga).
 * Haqiqiy pul va bonus alohida: mijoz profilida «Sovg'a (yechilmaydi)».
 *
 * Bloger @movexgo_bot ga 6 xonali kodini yuborib, faqat O'Z kodlari
 * statistikasini ko'radi. Yozish backend orqali (promo_code_service.py) —
 * tekshiruv va Audit jurnali bitta joyda.
 */
require_once 'config.php';
requireAdmin();
requirePagePerm('promo');
requireCsrfToken();
$db = getDbConnection();

$pageTitle = 'Promokod va blogerlar';
$currentPage = 'promocodes';
$message = null;
$error = null;
$adminId = (int) ($_SESSION['admin_user_id'] ?? 0);

if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    $form = $_POST['form'] ?? '';
    if ($form === 'code_save') {
        $cid = (int) ($_POST['id'] ?? 0);
        $r = internalApiPost('/promo-codes/internal/code', [
            'admin_id' => $adminId,
            'code_id' => $cid ?: null,
            'data' => [
                'code' => (string) ($_POST['code'] ?? ''),
                'bonus_amount' => str_replace([' ', ','], '', (string) ($_POST['bonus_amount'] ?? '')),
                'audience' => (string) ($_POST['audience'] ?? 'client'),
                'blogger_id' => (int) ($_POST['blogger_id'] ?? 0) ?: null,
                'max_uses' => (int) ($_POST['max_uses'] ?? 0) ?: null,
                'expires_at' => trim((string) ($_POST['expires_at'] ?? '')) ?: null,
                'note' => trim((string) ($_POST['note'] ?? '')),
                'is_active' => !isset($_POST['is_active']) || $_POST['is_active'] === '1',
            ],
        ]);
        if ($r['ok']) { $message = 'Promokod saqlandi: ' . ($r['data']['code'] ?? ''); } else { $error = $r['error']; }
    } elseif ($form === 'code_toggle') {
        $db->prepare('UPDATE promo_codes SET is_active = NOT is_active WHERE id = ?')->execute([(int) ($_POST['id'] ?? 0)]);
        auditLog('promo_code_toggle', 'promo_code', (int) ($_POST['id'] ?? 0));
        $message = 'Saqlandi';
    } elseif ($form === 'blogger_save') {
        $bid = (int) ($_POST['id'] ?? 0);
        $r = internalApiPost('/promo-codes/internal/blogger', [
            'admin_id' => $adminId,
            'blogger_id' => $bid ?: null,
            'data' => [
                'name' => (string) ($_POST['name'] ?? ''),
                'phone' => (string) ($_POST['phone'] ?? ''),
                'telegram' => (string) ($_POST['telegram'] ?? ''),
                'note' => (string) ($_POST['note'] ?? ''),
            ],
        ]);
        if ($r['ok']) { $message = 'Bloger saqlandi. Bot kodi: ' . ($r['data']['access_code'] ?? ''); } else { $error = $r['error']; }
    } elseif ($form === 'blogger_toggle') {
        $db->prepare('UPDATE bloggers SET is_active = NOT is_active WHERE id = ?')->execute([(int) ($_POST['id'] ?? 0)]);
        auditLog('blogger_toggle', 'blogger', (int) ($_POST['id'] ?? 0));
        $message = 'Saqlandi';
    } elseif ($form === 'blogger_unlink') {
        $db->prepare('UPDATE bloggers SET tg_chat_id = NULL WHERE id = ?')->execute([(int) ($_POST['id'] ?? 0)]);
        auditLog('blogger_unlink', 'blogger', (int) ($_POST['id'] ?? 0));
        $message = 'Telegram uzildi — bloger kodni qayta yuborib ulanadi';
    }
}

$bloggers = $db->query('SELECT * FROM bloggers ORDER BY is_active DESC, name')->fetchAll();
$codes = $db->query("
    SELECT p.*, b.name AS blogger_name,
           COALESCE(st.users, 0) AS users, COALESCE(st.bonus, 0) AS bonus_total,
           COALESCE(st.ordered, 0) AS ordered, COALESCE(st.orders, 0) AS orders_cnt, COALESCE(st.revenue, 0) AS revenue
      FROM promo_codes p
      LEFT JOIN bloggers b ON b.id = p.blogger_id
      LEFT JOIN (
        SELECT u.code_id, COUNT(*) AS users, SUM(u.amount) AS bonus,
               COUNT(*) FILTER (WHERE COALESCE(o.cnt, 0) + COALESCE(f.cnt, 0) > 0) AS ordered,
               SUM(COALESCE(o.cnt, 0) + COALESCE(f.cnt, 0)) AS orders,
               SUM(COALESCE(o.total, 0) + COALESCE(f.total, 0)) AS revenue
          FROM promo_code_uses u
          LEFT JOIN (SELECT user_id, COUNT(*) cnt, SUM(total_amount) total FROM orders WHERE status = 'completed' GROUP BY user_id) o ON o.user_id = u.user_id
          LEFT JOIN (SELECT client_id, COUNT(*) cnt, SUM(price) total FROM freight_orders WHERE status = 'done' GROUP BY client_id) f ON f.client_id = u.user_id
         GROUP BY u.code_id
      ) st ON st.code_id = p.id
     ORDER BY p.is_active DESC, p.id DESC
")->fetchAll();
$totals = $db->query("SELECT COUNT(*) AS n, COALESCE(SUM(amount), 0) AS s FROM promo_code_uses")->fetch();
$uses = $db->query("
    SELECT u.created_at, u.amount, p.code, us.id AS user_id, us.full_name, us.phone
      FROM promo_code_uses u JOIN promo_codes p ON p.id = u.code_id JOIN users us ON us.id = u.user_id
     ORDER BY u.id DESC LIMIT 30
")->fetchAll();
$audNames = ['client' => 'Mijozlar', 'driver' => 'Haydovchilar', 'all' => 'Hammasi'];
$editCode = null;
if (isset($_GET['edit'])) {
    foreach ($codes as $c) if ((int) $c['id'] === (int) $_GET['edit']) $editCode = $c;
}
function pcMoney($v) { return number_format((float) $v, 0, '.', ' '); }

include 'includes/header.php';
?>
<div class="content">
    <div class="page-head">
        <div><h2>Promokod va blogerlar</h2>
            <div class="sub">Promokod — bonus balansiga tushadi (kartaga yechilmaydi). Bitta odam — bitta promokod.</div></div>
        <div class="page-actions"><a class="btn btn-secondary" href="ai.php"><i data-lucide="sparkles"></i> AI orqali yaratish</a></div>
    </div>
    <?php if ($message): ?><div class="alert alert-success"><?= htmlspecialchars($message) ?></div><?php endif; ?>
    <?php if ($error): ?><div class="alert alert-danger"><?= htmlspecialchars($error) ?></div><?php endif; ?>

    <div class="stats-grid mb-3" style="display:grid;grid-template-columns:repeat(3,1fr);gap:12px">
        <div class="stat-card"><div class="stat-value"><?= count($codes) ?></div><div class="stat-title">promokod</div></div>
        <div class="stat-card"><div class="stat-value"><?= (int) $totals['n'] ?></div><div class="stat-title">marta ishlatilgan</div></div>
        <div class="stat-card"><div class="stat-value"><?= pcMoney($totals['s']) ?></div><div class="stat-title">bonus berilgan, so'm</div></div>
    </div>

    <div class="card mb-3">
        <div class="card-header"><h3 class="card-title"><?= $editCode ? 'Promokodni tahrirlash: ' . htmlspecialchars($editCode['code']) : 'Yangi promokod' ?></h3></div>
        <div class="card-body">
            <form method="post" style="display:flex;gap:8px;flex-wrap:wrap;align-items:flex-end">
                <input type="hidden" name="csrf_token" value="<?= generateCsrfToken() ?>">
                <input type="hidden" name="form" value="code_save">
                <input type="hidden" name="id" value="<?= $editCode ? (int) $editCode['id'] : 0 ?>">
                <label>Kod<br><input name="code" required maxlength="20" placeholder="ALI50" style="width:120px;text-transform:uppercase"
                                     value="<?= htmlspecialchars($editCode['code'] ?? '') ?>"></label>
                <label>Bonus, so'm<br><input name="bonus_amount" required placeholder="50000" style="width:110px"
                                             value="<?= $editCode ? (int) $editCode['bonus_amount'] : '' ?>"></label>
                <label>Kimlar uchun<br><select name="audience">
                    <?php foreach ($audNames as $k => $v): ?><option value="<?= $k ?>" <?= ($editCode['audience'] ?? 'client') === $k ? 'selected' : '' ?>><?= $v ?></option><?php endforeach; ?>
                </select></label>
                <label>Bloger<br><select name="blogger_id"><option value="0">— yo'q —</option>
                    <?php foreach ($bloggers as $b): ?><option value="<?= (int) $b['id'] ?>" <?= (int) ($editCode['blogger_id'] ?? 0) === (int) $b['id'] ? 'selected' : '' ?>><?= htmlspecialchars($b['name']) ?></option><?php endforeach; ?>
                </select></label>
                <label>Limit (bo'sh — cheksiz)<br><input name="max_uses" style="width:90px" value="<?= htmlspecialchars((string) ($editCode['max_uses'] ?? '')) ?>"></label>
                <label>Muddat<br><input type="date" name="expires_at" value="<?= $editCode && $editCode['expires_at'] ? date('Y-m-d', strtotime($editCode['expires_at'])) : '' ?>"></label>
                <label>Izoh<br><input name="note" maxlength="500" value="<?= htmlspecialchars((string) ($editCode['note'] ?? '')) ?>"></label>
                <input type="hidden" name="is_active" value="<?= $editCode && !$editCode['is_active'] ? '0' : '1' ?>">
                <button class="btn btn-primary" type="submit">Saqlash</button>
                <?php if ($editCode): ?><a class="btn btn-secondary" href="promocodes.php">Bekor</a><?php endif; ?>
            </form>
        </div>
    </div>

    <div class="card mb-3">
        <div class="card-header"><h3 class="card-title">Promokodlar va statistika</h3></div>
        <div class="card-body">
            <?php if (!$codes): ?><div class="text-muted">Hali promokod yo'q.</div><?php else: ?>
            <table>
                <thead><tr><th>Kod</th><th>Bonus</th><th>Kimlar</th><th>Bloger</th><th>Ishlatdi</th><th>Buyurtma qilgan</th><th>Buyurtmalar</th><th>Limit / muddat</th><th>Holati</th><th></th></tr></thead>
                <tbody>
                <?php foreach ($codes as $c): ?>
                    <tr style="<?= $c['is_active'] ? '' : 'opacity:.55' ?>">
                        <td><b><?= htmlspecialchars($c['code']) ?></b><?= $c['note'] ? '<br><small class="text-muted">' . htmlspecialchars($c['note']) . '</small>' : '' ?></td>
                        <td><?= pcMoney($c['bonus_amount']) ?></td>
                        <td><?= $audNames[$c['audience']] ?? $c['audience'] ?></td>
                        <td><?= htmlspecialchars((string) ($c['blogger_name'] ?? '—')) ?></td>
                        <td><?= (int) $c['users'] ?><br><small class="text-muted"><?= pcMoney($c['bonus_total']) ?> so'm bonus</small></td>
                        <td><?= (int) $c['ordered'] ?></td>
                        <td><?= (int) $c['orders_cnt'] ?><br><small class="text-muted"><?= pcMoney($c['revenue']) ?> so'm</small></td>
                        <td><?= $c['max_uses'] ? (int) $c['max_uses'] : '∞' ?> / <?= $c['expires_at'] ? date('d.m.Y', strtotime($c['expires_at'])) : 'muddatsiz' ?></td>
                        <td><?= $c['is_active'] ? 'Faol' : "O'chiq" ?></td>
                        <td style="display:flex;gap:6px">
                            <a class="btn btn-sm" href="promocodes.php?edit=<?= (int) $c['id'] ?>">Tahrir</a>
                            <form method="post"><input type="hidden" name="csrf_token" value="<?= generateCsrfToken() ?>">
                                <input type="hidden" name="form" value="code_toggle"><input type="hidden" name="id" value="<?= (int) $c['id'] ?>">
                                <button class="btn btn-sm" type="submit"><?= $c['is_active'] ? "O'chirish" : 'Yoqish' ?></button></form>
                        </td>
                    </tr>
                <?php endforeach; ?>
                </tbody>
            </table>
            <?php endif; ?>
        </div>
    </div>

    <div class="card mb-3">
        <div class="card-header"><h3 class="card-title">Blogerlar</h3></div>
        <div class="card-body">
            <p class="text-muted" style="margin-top:0">Blogerga <b>bot kodini</b> bering: u <a href="https://t.me/movexgo_bot" target="_blank">@movexgo_bot</a> ga
                shu 6 xonali kodni yuboradi va faqat o'z promokodlari statistikasini ko'radi.</p>
            <?php if ($bloggers): ?>
            <table>
                <thead><tr><th>Ism</th><th>Telefon / Telegram</th><th>Bot kodi</th><th>Bot</th><th>Holati</th><th></th></tr></thead>
                <tbody>
                <?php foreach ($bloggers as $b): ?>
                    <tr style="<?= $b['is_active'] ? '' : 'opacity:.55' ?>">
                        <td><b><?= htmlspecialchars($b['name']) ?></b></td>
                        <td><?= htmlspecialchars((string) $b['phone']) ?><?= $b['telegram'] ? '<br>@' . htmlspecialchars($b['telegram']) : '' ?></td>
                        <td><code style="font-size:15px"><?= htmlspecialchars($b['access_code']) ?></code></td>
                        <td><?= $b['tg_chat_id'] ? '✅ ulangan' : '—' ?></td>
                        <td><?= $b['is_active'] ? 'Faol' : "O'chiq" ?></td>
                        <td style="display:flex;gap:6px">
                            <form method="post"><input type="hidden" name="csrf_token" value="<?= generateCsrfToken() ?>">
                                <input type="hidden" name="form" value="blogger_toggle"><input type="hidden" name="id" value="<?= (int) $b['id'] ?>">
                                <button class="btn btn-sm" type="submit"><?= $b['is_active'] ? "O'chirish" : 'Yoqish' ?></button></form>
                            <?php if ($b['tg_chat_id']): ?>
                            <form method="post"><input type="hidden" name="csrf_token" value="<?= generateCsrfToken() ?>">
                                <input type="hidden" name="form" value="blogger_unlink"><input type="hidden" name="id" value="<?= (int) $b['id'] ?>">
                                <button class="btn btn-sm" type="submit">Telegramni uzish</button></form>
                            <?php endif; ?>
                        </td>
                    </tr>
                <?php endforeach; ?>
                </tbody>
            </table>
            <?php endif; ?>
            <h4 style="margin:16px 0 8px">Yangi bloger</h4>
            <form method="post" style="display:flex;gap:8px;flex-wrap:wrap;align-items:flex-end">
                <input type="hidden" name="csrf_token" value="<?= generateCsrfToken() ?>">
                <input type="hidden" name="form" value="blogger_save">
                <label>Ism<br><input name="name" required maxlength="100" placeholder="Ali Vlog"></label>
                <label>Telefon<br><input name="phone" maxlength="20" placeholder="+998…"></label>
                <label>Telegram<br><input name="telegram" maxlength="64" placeholder="@alivlog"></label>
                <label>Izoh<br><input name="note" maxlength="500"></label>
                <button class="btn btn-primary" type="submit">Qo'shish</button>
            </form>
        </div>
    </div>

    <div class="card">
        <div class="card-header"><h3 class="card-title">Oxirgi foydalanishlar</h3></div>
        <div class="card-body">
            <?php if (!$uses): ?><div class="text-muted">Hali hech kim promokod kiritmagan.</div><?php else: ?>
            <table>
                <thead><tr><th>Sana</th><th>Kod</th><th>Foydalanuvchi</th><th>Bonus</th></tr></thead>
                <tbody>
                <?php foreach ($uses as $u): ?>
                    <tr><td><?= date('d.m.Y H:i', strtotime($u['created_at'])) ?></td><td><?= htmlspecialchars($u['code']) ?></td>
                        <td><a href="user.php?id=<?= (int) $u['user_id'] ?>"><?= htmlspecialchars((string) $u['full_name']) ?></a> <small class="text-muted"><?= htmlspecialchars((string) $u['phone']) ?></small></td>
                        <td><?= pcMoney($u['amount']) ?></td></tr>
                <?php endforeach; ?>
                </tbody>
            </table>
            <?php endif; ?>
        </div>
    </div>
</div>
<?php include 'includes/footer.php'; ?>
