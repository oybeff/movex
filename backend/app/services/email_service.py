"""
Email — Resend (https://resend.com), 15.12.2026.

Шерзодбек: «resend gmail bepul, 3000 ta… ham sms ham gmail orqali, sal sms
ekanom bo'larmidi» — коды входа по умолчанию идут на почту (бесплатно),
SMS остаётся запасным каналом. Плюс письма админки: сброс пароля и
приглашение нового админа.

Шаблон — в стиле писем AvenirOS: серый фон, белая карточка, тёмная шапка с
логотипом, крупный код или кнопка, тихий подвал. Только таблицы и inline-
стили: Gmail и Outlook режут <style>, SVG и flex. Логотип нарисован HTML,
а не картинкой, — картинки почтовики по умолчанию прячут.

Ключ — только в backend/.env (RESEND_API_KEY). Без ключа письма не уходят
(send → False), а в OTP_TEST_MODE не уходят вовсе: код возвращается в
ответе, как и с SMS.
"""
from __future__ import annotations

import html
import logging
from typing import Optional

from app.core.config import settings

logger = logging.getLogger(__name__)

RESEND_URL = "https://api.resend.com/emails"

BRAND = "#316DC8"
ACCENT = "#F6C849"
NAVY = "#162438"


def is_configured() -> bool:
    return bool(settings.RESEND_API_KEY)


def mask_email(email: str) -> str:
    """aziz.karimov@gmail.com → az•••••@gmail.com — показать, куда ушёл код."""
    try:
        name, domain = email.split("@", 1)
    except ValueError:
        return email
    keep = name[:2] if len(name) > 2 else name[:1]
    return f"{keep}{'•' * max(3, len(name) - len(keep))}@{domain}"


def send(to: str, subject: str, html_body: str, text_body: str) -> bool:
    """Отправить письмо. Никогда не бросает исключений: False — не ушло."""
    if not settings.RESEND_API_KEY:
        logger.warning("email: RESEND_API_KEY yo'q — xat yuborilmadi (%s)", subject)
        return False
    import httpx

    try:
        r = httpx.post(
            RESEND_URL,
            headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"},
            json={"from": settings.EMAIL_FROM, "to": [to], "subject": subject,
                  "html": html_body, "text": text_body},
            timeout=15.0,
        )
    except httpx.HTTPError as e:
        logger.error("email: Resend bilan aloqa yo'q: %s", e)
        return False
    if r.status_code in (200, 201):
        logger.info("email: yuborildi → %s [%s]", mask_email(to), subject)
        return True
    logger.error("email: Resend %s %s", r.status_code, r.text[:300])
    return False


# ------------------------------------------------------------------ shablon

def layout(lang: str, title: str, lead: str, body: str = "", code: Optional[str] = None,
           button: Optional[tuple] = None, note: str = "") -> str:
    """Общий каркас письма. Все переданные строки — уже безопасный HTML,
    кроме кода и кнопки (их экранируем здесь)."""
    footer = ("Bu xat MoveX GO tomonidan avtomatik yuborildi. Iltimos, unga javob bermang."
              if lang != "ru" else
              "Это автоматическое письмо от MoveX GO. Пожалуйста, не отвечайте на него.")
    code_html = ""
    if code:
        spaced = "&nbsp;".join(html.escape(c) for c in code)
        code_html = (
            '<table role="presentation" cellpadding="0" cellspacing="0" style="margin:4px auto 24px;"><tr>'
            f'<td style="background-color:#FFF7DC;background:linear-gradient(135deg,#FFF7DC,#E8F0FC);'
            f'border:2px dashed {ACCENT};border-radius:16px;padding:18px 30px;'
            f'font-size:36px;font-weight:800;letter-spacing:8px;color:{BRAND};text-align:center;'
            f'font-family:SFMono-Regular,Menlo,Consolas,monospace;">{spaced}</td></tr></table>'
        )
    button_html = ""
    if button:
        label, url = button
        u = html.escape(url, quote=True)
        button_html = (
            '<table role="presentation" cellpadding="0" cellspacing="0" style="margin:4px auto 24px;"><tr>'
            f'<td style="background:{BRAND};border-radius:12px;text-align:center;">'
            f'<a href="{u}" style="display:inline-block;padding:14px 34px;color:#ffffff;font-size:15px;'
            f'font-weight:700;text-decoration:none;">{html.escape(label)}</a></td></tr></table>'
            '<p style="margin:0 0 8px;font-size:12px;color:#94A3B8;line-height:1.5;">'
            + ("Tugma ishlamasa, havolani nusxalang:" if lang != "ru" else "Если кнопка не работает, скопируйте ссылку:")
            + f'<br><a href="{u}" style="color:{BRAND};word-break:break-all;">{u}</a></p>'
        )
    note_html = (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
        f'<td style="background:#EEF4FD;border-left:4px solid {BRAND};border-radius:10px;padding:12px 14px;'
        f'font-size:12px;color:#3B4A63;line-height:1.55;">🔒&nbsp; {note}</td></tr></table>'
    ) if note else ""
    return (
        '<!DOCTYPE html><html><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1.0">'
        f'<title>{title}</title></head>'
        f'<body style="margin:0;padding:0;background-color:#DCE8FA;'
        'font-family:-apple-system,BlinkMacSystemFont,Segoe UI,Roboto,Helvetica Neue,Arial,sans-serif;">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        'style="background-color:#DCE8FA;background:linear-gradient(160deg,#DCE8FA 0%,#FFF4D6 100%);'
        'padding:36px 16px;"><tr><td align="center">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        'style="max-width:520px;background-color:#ffffff;border-radius:18px;overflow:hidden;'
        'box-shadow:0 10px 30px rgba(49,109,200,0.18);">'
        # Шапка: тёмный градиент и логотип HTML
        f'<tr><td style="background-color:{BRAND};background:linear-gradient(135deg,{BRAND} 0%,#1F4F9C 60%,{NAVY} 100%);'
        'padding:30px 32px 28px;text-align:center;">'
        '<table role="presentation" cellpadding="0" cellspacing="0" style="margin:0 auto;"><tr>'
        f'<td style="width:38px;height:38px;background:{ACCENT};border-radius:12px;text-align:center;'
        f'vertical-align:middle;"><span style="color:{NAVY};font-size:19px;font-weight:900;line-height:38px;">M</span></td>'
        '<td style="padding-left:10px;font-size:19px;font-weight:800;letter-spacing:-0.3px;color:#ffffff;">'
        f'MoveX <span style="color:{ACCENT};">GO</span></td></tr></table>'
        '<p style="margin:10px 0 0;font-size:12px;color:#C9DAF5;letter-spacing:0.4px;">'
        + ("Qurilish texnikasi ijarasi" if lang != "ru" else "Аренда строительной техники")
        + '</p></td></tr>'
        f'<tr><td style="height:5px;line-height:5px;font-size:0;background:{ACCENT};">&nbsp;</td></tr>'
        # Тело
        '<tr><td style="padding:32px 32px 26px;">'
        f'<p style="margin:0 0 6px;font-size:21px;font-weight:800;color:{NAVY};">{title}</p>'
        f'<p style="margin:0 0 22px;font-size:14px;color:#64748B;line-height:1.55;">{lead}</p>'
        f'{body}{code_html}{button_html}{note_html}'
        '</td></tr>'
        # Подвал
        '<tr><td style="padding:0 32px 24px;background:#F7F9FC;border-top:1px solid #E6ECF5;">'
        f'<p style="margin:16px 0 0;font-size:11px;color:#94A3B8;text-align:center;line-height:1.6;">{footer}<br>'
        f'<a href="https://movexgo.uz" style="color:#94A3B8;">movexgo.uz</a></p>'
        '</td></tr></table></td></tr></table></body></html>'
    )


# ------------------------------------------------------------------ xatlar

def otp_email(code: str, lang: str, minutes: int) -> tuple:
    """(subject, html, text) — код входа в приложение."""
    if lang == "ru":
        subject = f"{code} — код входа MoveX GO"
        title = "Код подтверждения"
        lead = "Введите этот код в приложении MoveX GO, чтобы продолжить."
        note = (f"Код действует {minutes} мин. Никому его не сообщайте — сотрудники MoveX GO "
                "никогда не спрашивают код. Если вы не запрашивали код, просто удалите письмо.")
        text = f"Код подтверждения MoveX GO: {code}. Действует {minutes} мин. Никому его не сообщайте."
    else:
        subject = f"{code} — MoveX GO kirish kodi"
        title = "Tasdiqlash kodi"
        lead = "Davom etish uchun ushbu kodni MoveX GO ilovasiga kiriting."
        note = (f"Kod {minutes} daqiqa amal qiladi. Uni hech kimga aytmang — MoveX GO xodimlari "
                "kodni hech qachon so'ramaydi. Kodni siz so'ramagan bo'lsangiz, xatni o'chirib tashlang.")
        text = f"MoveX GO tasdiqlash kodi: {code}. {minutes} daqiqa amal qiladi. Uni hech kimga aytmang."
    return subject, layout(lang, title, lead, code=code, note=note), text


def admin_code_email(code: str, minutes: int) -> tuple:
    """Код админки (сброс пароля / вход). Панель на узбекском."""
    subject = f"{code} — MoveX GO admin panel kodi"
    note = (f"Kod {minutes} daqiqa amal qiladi. Siz so'ramagan bo'lsangiz — kimdir parolingizni "
            "tiklamoqchi bo'lgan: xatni e'tiborsiz qoldiring va super adminga xabar bering.")
    text = f"MoveX GO admin panel kodi: {code}. {minutes} daqiqa amal qiladi."
    return subject, layout("uz", "Admin panel kodi", "Parolni tiklash uchun ushbu kodni kiriting.",
                           code=code, note=note), text


def admin_invite_email(url: str, full_name: str, role_label: str, inviter: str) -> tuple:
    """Приглашение нового админа (invite.php, ссылка на 48 ч)."""
    name = html.escape(full_name or "")
    subject = "MoveX GO admin paneliga taklif"
    body = (f'<p style="margin:0 0 8px;font-size:14px;color:#334155;">Assalomu alaykum, <strong>{name}</strong>!</p>'
            '<p style="margin:0 0 22px;font-size:14px;color:#334155;line-height:1.6;">'
            f'{html.escape(inviter or "Administrator")} sizni MoveX GO admin paneliga '
            f'<strong>{html.escape(role_label)}</strong> sifatida taklif qildi. '
            'Kirish uchun parol o\'rnating.</p>')
    note = "Havola 48 soat amal qiladi va faqat bir marta ishlaydi."
    text = (f"{full_name}, sizni MoveX GO admin paneliga {role_label} sifatida taklif qilishdi. "
            f"Parol o'rnatish: {url} (48 soat amal qiladi).")
    return subject, layout("uz", "Admin panelga taklif", "Hisobingiz tayyor — parol o'rnatish qoldi.",
                           body=body, button=("Parol o'rnatish", url), note=note), text
