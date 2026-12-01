"""
Oferta va maxfiylik siyosati matnlari.

Matnlar app/legal/*.txt da — git ostida, oddiy deploy bilan prodga
boradi. Ilgari ular faqat app_settings da turishi kerak edi, lekin
adminkada ularni yozadigan sahifa yo'q edi va prodda ilova
"Maxfiylik siyosati hali yuklanmagan" deb ko'rsatardi — Google Play esa
siyosat ilova ichida ham bo'lishini talab qiladi.

Bitta manba — ikki ko'rinish: ilova ekrani oddiy matnni oladi
(/settings/terms|privacy/{lang}), sayt esa shu matndan yasalgan sahifani
(/terms, /privacy). Ikkita alohida nusxa bir-biridan albatta uzoqlashardi.

app_settings dagi qiymat (agar kimdir to'ldirsa) fayldan ustun turadi.
"""
import html
import os
import re
from functools import lru_cache

LEGAL_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "legal")

TITLES = {
    "privacy": "MoveX GO — Политика конфиденциальности / Maxfiylik siyosati / Privacy Policy",
    "terms": "MoveX GO — Пользовательское соглашение / Foydalanuvchi shartnomasi",
}
LANGS = {
    "privacy": (("ru", "Русский"), ("uz", "O‘zbekcha"), ("en", "English")),
    "terms": (("ru", "Русский"), ("uz", "O‘zbekcha")),
}


@lru_cache(maxsize=None)
def text(kind: str, lang: str) -> str:
    path = os.path.join(LEGAL_DIR, f"{kind}_{lang}.txt")
    with open(path, encoding="utf-8") as f:
        return f.read().strip()


_HEADING = re.compile(r"^\d+\.\s+\S")
_CLAUSE = re.compile(r"^\d+\.\d+\.\s")


def _section_html(raw: str, anchor: str) -> str:
    blocks = [b.strip() for b in raw.split("\n\n") if b.strip()]
    out = []
    for i, block in enumerate(blocks):
        lines = block.split("\n")
        if i == 0:
            out.append(f'<h1 id="{anchor}">{html.escape(lines[0])}</h1>')
            continue
        if i == 1:
            out.append(f'<p class="upd">{html.escape(block)}</p>')
            continue
        if len(lines) == 1 and _HEADING.match(lines[0]) and not _CLAUSE.match(lines[0]):
            out.append(f"<h2>{html.escape(lines[0])}</h2>")
            continue
        items = [ln for ln in lines if ln.startswith("• ")]
        rest = [ln for ln in lines if not ln.startswith("• ")]
        for ln in rest:
            out.append(f"<p>{html.escape(ln)}</p>")
        if items:
            out.append("<ul>" + "".join(f"<li>{html.escape(ln[2:])}</li>" for ln in items) + "</ul>")
    return "\n".join(out)


@lru_cache(maxsize=None)
def delete_account_page() -> str:
    """Публичная страница удаления аккаунта (требование Google Play Data Safety)."""
    return """<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>MoveX GO / MoveX GO Driver — Удаление аккаунта / Hisobni o‘chirish / Account Deletion</title>
<style>
  :root {{ color-scheme: light dark; }}
  body {{ max-width: 780px; margin: 0 auto; padding: 24px 20px 72px;
         font: 16px/1.65 -apple-system, "Segoe UI", Roboto, sans-serif; }}
  h1 {{ font-size: 1.55rem; margin: 0 0 .3em; }}
  h2 {{ font-size: 1.12rem; margin-top: 1.8em; }}
  ul {{ padding-left: 1.3em; }}
  li {{ margin: .3em 0; }}
  .nav {{ margin: 1.2em 0 2em; padding: 12px 14px; border: 1px solid #8884; border-radius: 8px; }}
  .nav a {{ margin-right: 1.2em; }}
  hr {{ margin: 3em 0; border: 0; border-top: 1px solid #8884; }}
</style>
</head>
<body>
<div class="nav"><a href="#ru">Русский</a><a href="#uz">O‘zbekcha</a><a href="#en">English</a></div>

<h1 id="ru">Удаление аккаунта MoveX GO и MoveX GO Driver</h1>
<p>Вы можете удалить свой аккаунт двумя способами:</p>
<h2>1. Внутри приложения (мгновенно)</h2>
<ul>
  <li>Откройте <b>MoveX GO</b> или <b>MoveX GO Driver</b>.</li>
  <li>Перейдите в <b>Профиль → Настройки → Удалить аккаунт</b> (в приложении водителя кнопка также есть внизу экрана <b>Профиль</b>).</li>
  <li>Подтвердите удаление.</li>
</ul>
<h2>2. По электронной почте (если нет доступа к приложению)</h2>
<p>Отправьте письмо на <a href="mailto:yakuboff25@gmail.com?subject=Delete%20account">yakuboff25@gmail.com</a> с темой <b>«Удалить аккаунт»</b> и укажите номер телефона аккаунта. Заявка обрабатывается в течение 30 дней.</p>
<h2>Какие данные удаляются и что сохраняется</h2>
<ul>
  <li>Удаляются: имя, номер телефона, фото профиля, сохранённые адреса, фотографии документов водителя, объявления и фото техники.</li>
  <li>Сохраняются в обезличенном виде: история завершённых заказов и финансовых операций (для бухгалтерского учёта и второй стороны сделки).</li>
  <li>Условие: на балансе не должно быть невыведенных средств, заморозок или активных незавершённых сделок.</li>
</ul>

<hr>

<h1 id="uz">MoveX GO va MoveX GO Driver hisobini o‘chirish</h1>
<p>Hisobingizni ikki usulda o‘chirishingiz mumkin:</p>
<h2>1. Ilova ichida (darhol)</h2>
<ul>
  <li><b>MoveX GO</b> yoki <b>MoveX GO Driver</b> ilovasini oching.</li>
  <li><b>Profil → Sozlamalar → Hisobni o‘chirish</b> bo‘limiga kiring (haydovchi ilovasida tugma <b>Profil</b> ekranining pastida ham bor).</li>
  <li>O‘chirishni tasdiqlang.</li>
</ul>
<h2>2. Elektron pochta orqali (ilovaga kira olmasangiz)</h2>
<p><a href="mailto:yakuboff25@gmail.com?subject=Hisobni%20ochirish">yakuboff25@gmail.com</a> manziliga <b>«Hisobni o‘chirish»</b> mavzusi bilan xat yozing va telefon raqamingizni ko‘rsating. So‘rov 30 kun ichida bajariladi.</p>
<h2>Qaysi ma’lumotlar o‘chiriladi va nimalar saqlanadi</h2>
<ul>
  <li>O‘chiriladi: ism, telefon raqami, profil surati, saqlangan manzillar, haydovchi hujjatlari suratlari, e’lonlar va texnika suratlari.</li>
  <li>Shaxssizlantirilgan holda saqlanadi: yakunlangan buyurtmalar va moliyaviy operatsiyalar tarixi (buxgalteriya hisobi va ikkinchi tomon uchun).</li>
  <li>Shart: balansda yechib olinmagan mablag‘, muzlatilgan summa yoki tugallanmagan bitim bo‘lmasligi kerak.</li>
</ul>

<hr>

<h1 id="en">Delete Your MoveX GO / MoveX GO Driver Account</h1>
<p>You can delete your account in two ways:</p>
<h2>1. In the app (instant)</h2>
<ul>
  <li>Open <b>MoveX GO</b> or <b>MoveX GO Driver</b>.</li>
  <li>Go to <b>Profile → Settings → Delete account</b> (in MoveX GO Driver, the button is also at the bottom of the <b>Profile</b> tab).</li>
  <li>Confirm deletion.</li>
</ul>
<h2>2. By email (if you cannot access the app)</h2>
<p>Email <a href="mailto:yakuboff25@gmail.com?subject=Delete%20account">yakuboff25@gmail.com</a> with the subject <b>"Delete account"</b> and include your registered phone number. We process requests within 30 days.</p>
<h2>Data deleted vs. retained</h2>
<ul>
  <li>Deleted: your name, phone number, profile photo, saved addresses, driver verification document photos, equipment and listing photos.</li>
  <li>Retained without personal identifiers: completed order history and financial transaction records required for accounting and the counterparty.</li>
  <li>Condition: there must be no withdrawable balance, frozen funds, or unfinished orders/listings.</li>
</ul>
</body>
</html>
"""


@lru_cache(maxsize=None)
def page(kind: str) -> str:
    langs = LANGS[kind]
    nav = "".join(f'<a href="#{code}">{name}</a>' for code, name in langs)
    sections = "\n<hr>\n".join(_section_html(text(kind, code), code) for code, _ in langs)
    return f"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(TITLES[kind])}</title>
<style>
  :root {{ color-scheme: light dark; }}
  body {{ max-width: 780px; margin: 0 auto; padding: 24px 20px 72px;
         font: 16px/1.65 -apple-system, "Segoe UI", Roboto, sans-serif; }}
  h1 {{ font-size: 1.55rem; margin: 0 0 .2em; }}
  h2 {{ font-size: 1.12rem; margin-top: 1.9em; }}
  ul {{ padding-left: 1.3em; }}
  li {{ margin: .3em 0; }}
  .upd {{ opacity: .7; font-size: .9rem; margin-top: 0; }}
  .nav {{ margin: 1.5em 0 2.5em; padding: 12px 14px; border: 1px solid #8884; border-radius: 8px; }}
  .nav a {{ margin-right: 1.2em; }}
  hr {{ margin: 3.5em 0; border: 0; border-top: 1px solid #8884; }}
</style>
</head>
<body>
<div class="nav">{nav}</div>
{sections}
</body>
</html>
"""
