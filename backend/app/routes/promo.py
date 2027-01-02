"""Sovrinli o'yin: ilova, admin panel va ochiq havola (movexgo.uz/r/KOD).

Логика — promo_service.py. Внутренние адреса /promo/internal/* зовёт
только admin/promo.php с X-Admin-Secret.
"""
import html
from typing import Optional

from fastapi import APIRouter, Body, Depends, File, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.internal_auth import require_internal_admin
from app.db.session import get_db
from app.routes.auth import get_current_user
from app.services import promo_service

router = APIRouter()
public_router = APIRouter()


# ------------------------------------------------------------------ ilova

class SmsInviteIn(BaseModel):
    phone: str = Field(min_length=9, max_length=20)


@router.get("/me")
def my_promo(db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Код, ссылка, приглашённые, билеты, текущая акция с призами."""
    return promo_service.me(db, user)


@router.get("/winners")
def winners(db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Прошлые победители СВОЕЙ группы: имя и скрытый номер."""
    aud = promo_service.audience_of(user) or "client"
    return promo_service.public_winners(db, aud)


@router.post("/invite-sms")
def invite_sms(data: SmsInviteIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    return promo_service.send_sms_invite(db, user, data.phone)


@router.get("/check-code/{code}")
def check_code(code: str, db: Session = Depends(get_db)):
    """Экран регистрации: код существует? Имя не отдаём — только да/нет."""
    inviter = promo_service.inviter_by_code(db, code)
    return {"valid": inviter is not None, "audience": promo_service.audience_of(inviter)}


# ------------------------------------------------------------ admin panel

class CampaignIn(BaseModel):
    admin_id: Optional[int] = None
    id: Optional[int] = None
    audience: str
    title: str
    description: Optional[str] = None
    starts_at: str
    ends_at: str
    condition: str
    tickets_per_referral: int = 1
    winners_count: int = 1
    mode: str = "draw"  # draw | leaderboard (eng ko'p ball)


class PrizeIn(BaseModel):
    admin_id: Optional[int] = None
    id: Optional[int] = None
    title: str
    quantity: int = 1
    position: int = 0


@router.post("/internal/campaigns")
def save_campaign(data: CampaignIn, db: Session = Depends(get_db), _a=Depends(require_internal_admin)):
    c = promo_service.save_campaign(db, data.model_dump(), data.admin_id)
    return promo_service.campaign_dict(db, c)


@router.post("/internal/campaigns/{campaign_id}/prizes")
def save_prize(campaign_id: int, data: PrizeIn, db: Session = Depends(get_db),
               _a=Depends(require_internal_admin)):
    p = promo_service.save_prize(db, campaign_id, data.model_dump(), data.admin_id)
    return {"id": p.id}


@router.post("/internal/prizes/{prize_id}/delete")
def delete_prize(prize_id: int, admin_id: Optional[int] = Body(None, embed=True),
                 db: Session = Depends(get_db), _a=Depends(require_internal_admin)):
    promo_service.delete_prize(db, prize_id, admin_id)
    return {"ok": True}


@router.post("/internal/prizes/{prize_id}/image")
def prize_image(prize_id: int, file: UploadFile = File(...), db: Session = Depends(get_db),
                _a=Depends(require_internal_admin)):
    return {"image_url": promo_service.set_prize_image(db, prize_id, file)}


@router.get("/internal/campaigns/{campaign_id}/preview")
def preview(campaign_id: int, db: Session = Depends(get_db), _a=Depends(require_internal_admin)):
    return promo_service.preview(db, campaign_id)


@router.post("/internal/campaigns/{campaign_id}/draw")
def run_draw(campaign_id: int, admin_id: Optional[int] = Body(None, embed=True),
             db: Session = Depends(get_db), _a=Depends(require_internal_admin)):
    d = promo_service.draw(db, campaign_id, admin_id)
    return {"draw_id": d.id, "draw_uid": d.uid, "winners": d.winners_count,
            "participants": d.participants_count, "tickets": d.tickets_count}


@router.get("/internal/draws/{draw_id}/verify")
def verify(draw_id: int, db: Session = Depends(get_db), _a=Depends(require_internal_admin)):
    return promo_service.verify(db, draw_id)


@router.post("/internal/winners/{winner_id}/delivered")
def delivered(winner_id: int, admin_id: Optional[int] = Body(None, embed=True),
              delivered: bool = Body(True, embed=True),
              db: Session = Depends(get_db), _a=Depends(require_internal_admin)):
    w = promo_service.mark_delivered(db, winner_id, admin_id, delivered)
    return {"id": w.id, "delivered_at": w.delivered_at.isoformat() if w.delivered_at else None}


# ----------------------------------------------------- movexgo.uz/r/KOD

_PAGE = """<!DOCTYPE html><html lang="uz"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>MoveX GO — taklif</title>
<style>body{{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;margin:0;background:#F3F6FB;color:#14213D}}
main{{max-width:420px;margin:0 auto;padding:40px 20px;text-align:center}}h1{{font-size:24px;margin:0 0 8px}}
p{{color:#4A5568;line-height:1.5}}.code{{font-size:28px;font-weight:700;letter-spacing:3px;background:#fff;
border-radius:14px;padding:16px;margin:20px 0}}a.btn{{display:block;background:#316DC8;color:#fff;text-decoration:none;
padding:16px;border-radius:14px;font-weight:600}}</style></head><body><main>
<h1>{title}</h1><p>Ro'yxatdan o'tishda taklif kodini kiriting:</p>
<div class="code">{code}</div><a class="btn" href="{store}">Ilovani yuklab olish</a>
<p style="margin-top:24px;font-size:14px">Привет! Вас пригласили в MoveX GO. При регистрации введите этот код.</p>
</main></body></html>"""


@public_router.get("/r/{code}", include_in_schema=False)
def invite_redirect(code: str, request: Request, c: Optional[str] = None, db: Session = Depends(get_db)):
    """
    Ссылка приглашения. Android — сразу в Google Play нужного приложения
    с кодом в referrer (приложение прочитает его при первом запуске).
    Остальные — страница с кодом: его вводят при регистрации.
    """
    inviter = promo_service.inviter_by_code(db, code)
    if inviter is None:
        return RedirectResponse("/", status_code=302)
    aud = promo_service.audience_of(inviter) or "client"
    store = promo_service.play_url(aud, inviter.referral_code, c)
    ua = (request.headers.get("user-agent") or "").lower()
    if "android" in ua:
        return RedirectResponse(store, status_code=302)
    title = "MoveX GO Driver" if aud == "driver" else "MoveX GO"
    return HTMLResponse(_PAGE.format(title=html.escape(title), code=html.escape(inviter.referral_code),
                                     store=html.escape(store)))

