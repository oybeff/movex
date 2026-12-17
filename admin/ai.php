<?php
/**
 * AI yordamchi (Sherzodbek, 13.12.2026: «AI ham qo'shib qo'ying admin
 * panelga» — kategoriya qo'shish, narx qo'yish va h.k.).
 *
 * Admin oddiy tilda yozadi («Labo uchun km narxi 3000 qo'y», «ALI50
 * promokod yarat», «haydovchilarga push yubor»). Backend
 * (admin_ai_service.py) Claude Haiku 5.5 orqali (17.12.2026 dan) katalog,
 * promokod va statistikani o'qiydi va o'zgarishni TAKLIF qiladi. Bazaga faqat admin «Tasdiqlash» bosganda yoziladi —
 * har bir amal admin_actions (Audit jurnali)ga tushadi.
 *
 * Suhbat sessiyada saqlanadi (faqat matn), takliflar ham — tasdiqlashda
 * backend ularni QAYTA tekshiradi, sessiyaga ishonmaydi.
 */
require_once 'config.php';
requireAdmin();
requirePagePerm('settings');
requireCsrfToken();

$pageTitle = 'AI yordamchi';
$currentPage = 'ai';

$message = null;
$error = null;
$history = $_SESSION['ai_history'] ?? [];
$pending = $_SESSION['ai_pending'] ?? [];

if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    $form = $_POST['form'] ?? '';
    $adminId = (int) ($_SESSION['admin_user_id'] ?? 0);

    if ($form === 'send') {
        $text = trim((string) ($_POST['text'] ?? ''));
        if ($text === '' || mb_strlen($text) > 2000) {
            $error = 'Xabar 1–2000 belgi bo\'lsin';
        } else {
            $history[] = ['role' => 'user', 'text' => $text];
            $r = internalApiPost('/admin-ai/internal/chat', [
                'admin_id' => $adminId,
                'history' => array_slice($history, -20),
            ], 120);
            if ($r['ok']) {
                $history[] = ['role' => 'assistant', 'text' => (string) ($r['data']['reply'] ?? '')];
                foreach (($r['data']['proposals'] ?? []) as $p) {
                    $pending[] = $p;
                }
            } else {
                array_pop($history);
                $error = 'AI: ' . $r['error'];
            }
        }
    } elseif ($form === 'apply') {
        $pick = array_map('intval', (array) ($_POST['pick'] ?? []));
        $chosen = [];
        foreach ($pick as $i) {
            if (isset($pending[$i])) $chosen[] = ['kind' => $pending[$i]['kind'], 'data' => $pending[$i]['data']];
        }
        if (!$chosen) {
            $error = 'Hech narsa tanlanmagan';
        } else {
            $r = internalApiPost('/admin-ai/internal/apply', ['admin_id' => $adminId, 'proposals' => $chosen]);
            if ($r['ok']) {
                $message = 'Saqlandi: ' . implode('; ', $r['data']['applied'] ?? []);
                $pending = [];
                $history[] = ['role' => 'assistant', 'text' => '✅ Admin tasdiqladi va saqlandi: ' . implode('; ', $r['data']['applied'] ?? [])];
            } else {
                $error = 'Saqlanmadi: ' . $r['error'];
            }
        }
    } elseif ($form === 'discard') {
        $pending = [];
        $history[] = ['role' => 'assistant', 'text' => 'Takliflar bekor qilindi.'];
    } elseif ($form === 'reset') {
        $history = [];
        $pending = [];
    }
    $_SESSION['ai_history'] = array_slice($history, -40);
    $_SESSION['ai_pending'] = array_slice($pending, -50);
}

include 'includes/header.php';
?>
<div class="content">
    <div class="page-head">
        <div><h2>AI yordamchi</h2>
            <div class="sub">Katalog, narxlar, garov, qo'shimcha xizmatlar, promokod va blogerlar, push va SMS — oddiy tilda, tasdiqlash bilan</div></div>
        <div class="page-actions"><a class="btn btn-secondary" href="audit.php"><i data-lucide="history"></i> Audit jurnali</a></div>
    </div>
    <?php if ($message): ?><div class="alert alert-success"><?= htmlspecialchars($message) ?></div><?php endif; ?>
    <?php if ($error): ?><div class="alert alert-danger"><?= htmlspecialchars($error) ?></div><?php endif; ?>

    <div class="card mb-3">
        <div class="card-header" style="display:flex;justify-content:space-between;align-items:center">
            <h3 class="card-title"><i data-lucide="sparkles"></i> AI yordamchi</h3>
            <form method="post" style="margin:0">
                <input type="hidden" name="csrf_token" value="<?= generateCsrfToken() ?>">
                <input type="hidden" name="form" value="reset">
                <button class="btn btn-secondary btn-sm" type="submit">Yangi suhbat</button>
            </form>
        </div>
        <div class="card-body">
            <p class="text-muted" style="margin-top:0">
                Oddiy tilda yozing, masalan: «Yangi kategoriya qo'sh: assenizator, guruh — boshqa»,
                «Assenizatorga xizmat: shlanka 3 metr standart, har ortiq metr 15 000»,
                «Barcha maxsus texnikaga naqd garov 100 000, Labo ga kerak emas»,
                «Ali Vlog blogerini qo'sh va ALI50 promokod yarat, 50 000 bonus»,
                «Haydovchilarga ertaga 9:00 da push yubor: …», «Statistikani ko'rsat».
                AI faqat TAKLIF qiladi — <b>siz «Tasdiqlash»ni bosmaguningizcha hech narsa saqlanmaydi va yuborilmaydi</b>.
                Foydalanuvchi balansi, buyurtmalar va to'lovlarga tegmaydi. SMS pullik va Eskizda tasdiqlangan shablonga mos bo'lishi kerak.
            </p>

            <div class="ai-chat" style="display:flex;flex-direction:column;gap:10px;max-height:55vh;overflow:auto;padding:4px 0" id="aiChat">
                <?php if (!$history): ?>
                    <div class="text-muted">Suhbat bo'sh.</div>
                <?php endif; ?>
                <?php foreach ($history as $h): $me = $h['role'] === 'user'; ?>
                    <div style="align-self:<?= $me ? 'flex-end' : 'flex-start' ?>;max-width:80%;white-space:pre-wrap;padding:10px 14px;border-radius:14px;background:<?= $me ? '#2563eb' : '#f1f5f9' ?>;color:<?= $me ? '#fff' : '#0f172a' ?>"><?= htmlspecialchars($h['text']) ?></div>
                <?php endforeach; ?>
            </div>

            <form method="post" style="display:flex;gap:8px;margin-top:14px" id="aiForm">
                <input type="hidden" name="csrf_token" value="<?= generateCsrfToken() ?>">
                <input type="hidden" name="form" value="send">
                <textarea name="text" rows="2" class="form-control" style="flex:1" maxlength="2000" required
                          placeholder="Masalan: ALI50 promokod yarat, mijozlar uchun 50 000 bonus, limit 500"></textarea>
                <button class="btn btn-primary" type="submit" id="aiSend">Yuborish</button>
            </form>
        </div>
    </div>

    <?php if ($pending): ?>
    <div class="card">
        <div class="card-header"><h3 class="card-title">Tasdiqlashni kutayotgan o'zgarishlar</h3></div>
        <div class="card-body">
            <form method="post">
                <input type="hidden" name="csrf_token" value="<?= generateCsrfToken() ?>">
                <input type="hidden" name="form" value="apply">
                <?php foreach ($pending as $i => $p): ?>
                    <label style="display:flex;gap:8px;align-items:flex-start;margin-bottom:8px">
                        <input type="checkbox" name="pick[]" value="<?= (int) $i ?>" checked>
                        <span><?= htmlspecialchars($p['summary'] ?? '') ?></span>
                    </label>
                <?php endforeach; ?>
                <div style="display:flex;gap:8px;margin-top:10px">
                    <button class="btn btn-primary" type="submit">Tasdiqlash</button>
                </div>
            </form>
            <form method="post" style="margin-top:8px">
                <input type="hidden" name="csrf_token" value="<?= generateCsrfToken() ?>">
                <input type="hidden" name="form" value="discard">
                <button class="btn btn-secondary btn-sm" type="submit">Bekor qilish</button>
            </form>
        </div>
    </div>
    <?php endif; ?>
</div>
<script>
(function () {
    var c = document.getElementById('aiChat');
    if (c) c.scrollTop = c.scrollHeight;
    var f = document.getElementById('aiForm');
    if (f) f.addEventListener('submit', function () {
        var b = document.getElementById('aiSend');
        b.disabled = true; b.textContent = 'AI o\'ylayapti…';
    });
})();
</script>
<?php include 'includes/footer.php'; ?>
