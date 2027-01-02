"""Go bonus: приложение (/go, /gifts) и панель (/go/internal/*, X-Admin-Secret). Логика — go_service.py."""
from typing import Dict, Optional

from fastapi import APIRouter, Body, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.internal_auth import require_internal_admin
from app.db.session import get_db
from app.routes.auth import get_current_user
from app.services import go_service

router = APIRouter()
gifts_router = APIRouter()


@router.get("/balance")
def balance(db: Session = Depends(get_db), user=Depends(get_current_user)):
    return go_service.summary(db, user)


@router.get("/tasks")
def tasks(db: Session = Depends(get_db), user=Depends(get_current_user)):
    return go_service.tasks(db, user)


@router.post("/tasks/{code}/complete")
def complete(code: str, photo: Optional[UploadFile] = File(None), db: Session = Depends(get_db),
             user=Depends(get_current_user)):
    return go_service.complete_task(db, user, code, photo)


@router.get("/history")
def history(before: Optional[int] = None, db: Session = Depends(get_db), user=Depends(get_current_user)):
    return go_service.history(db, user, before=before)


@router.get("/leaderboard")
def leaderboard(month: str = "current", region: Optional[str] = None, db: Session = Depends(get_db),
                user=Depends(get_current_user)):
    return go_service.leaderboard(db, user, month, region)


@router.post("/region")
def set_region(region: str = Body(embed=True), db: Session = Depends(get_db), user=Depends(get_current_user)):
    go_service.set_region(db, user, region)
    return {"region": region}


@router.post("/telegram-link")
def telegram_link(db: Session = Depends(get_db), user=Depends(get_current_user)):
    return go_service.telegram_link(db, user)


@gifts_router.get("")
def gifts(db: Session = Depends(get_db), user=Depends(get_current_user)):
    return go_service.gifts(db, user)


@gifts_router.get("/my")
def my_gifts(db: Session = Depends(get_db), user=Depends(get_current_user)):
    return go_service.my_gifts(db, user)


@gifts_router.post("/{gift_id}/redeem")
def redeem(gift_id: int, request_key: Optional[str] = Body(None, embed=True, max_length=24),
           db: Session = Depends(get_db), user=Depends(get_current_user)):
    return go_service.redeem(db, user, gift_id, request_key)


# ------------------------------------------------------------ admin panel

class GiftIn(BaseModel):
    admin_id: Optional[int] = None
    id: Optional[int] = None
    title: str
    description: Optional[str] = None
    category: str
    price_go: int
    cost_sum: float = 0
    stock: Optional[int] = None
    audience: str
    delivery: str = Field(pattern="^(auto|manual)$")
    auto_action: Optional[str] = None
    auto_value: Optional[int] = None
    per_user_limit: Optional[int] = None
    limit_period: str = "total"
    starts_at: Optional[str] = None
    ends_at: Optional[str] = None
    sort: int = 0
    status: str = "hidden"


class DecideIn(BaseModel):
    admin_id: Optional[int] = None
    ok: bool
    note: Optional[str] = None


class TaskIn(BaseModel):
    admin_id: Optional[int] = None
    amount: int
    limit_value: int = 1
    active: bool


class AdjustIn(BaseModel):
    admin_id: int
    user_id: int
    amount: int
    reason: str


class PrizeIn(BaseModel):
    admin_id: Optional[int] = None
    prize: str = ""
    go: int = 0


internal = APIRouter(dependencies=[Depends(require_internal_admin)])


@internal.post("/gifts")
def save_gift(data: GiftIn, db: Session = Depends(get_db)):
    return {"id": go_service.save_gift(db, data.model_dump(), data.admin_id).id}


@internal.post("/gifts/{gift_id}/image")
def gift_image(gift_id: int, file: UploadFile = File(...), db: Session = Depends(get_db)):
    return {"image_url": go_service.set_gift_image(db, gift_id, file)}


@internal.post("/redemptions/{redemption_id}")
def decide_redemption(redemption_id: int, data: DecideIn, db: Session = Depends(get_db)):
    return go_service.handle_redemption(db, redemption_id, data.ok, data.note, data.admin_id)


@internal.post("/submissions/{submission_id}")
def decide_submission(submission_id: int, data: DecideIn, db: Session = Depends(get_db)):
    go_service.review(db, submission_id, data.ok, data.note, data.admin_id)
    return {"ok": True}


@internal.post("/tasks/{code}")
def save_task(code: str, data: TaskIn, db: Session = Depends(get_db)):
    go_service.save_task(db, code, data.amount, data.limit_value, data.active, data.admin_id)
    return {"ok": True}


@internal.post("/settings")
def save_settings(values: Dict = Body(embed=True), admin_id: Optional[int] = Body(None, embed=True),
                  db: Session = Depends(get_db)):
    go_service.save_settings(db, values, admin_id)
    return {"ok": True}


@internal.post("/adjust")
def adjust(data: AdjustIn, db: Session = Depends(get_db)):
    return {"balance": go_service.adjust(db, data.user_id, data.amount, data.reason, data.admin_id)}


def _month(v: str):
    from datetime import date
    try:
        return date.fromisoformat(f"{v[:7]}-01")
    except ValueError:
        raise HTTPException(400, "Oy noto'g'ri")


@internal.get("/scores")
def scores(month: str, region: Optional[str] = None, db: Session = Depends(get_db)):
    m = _month(month)
    return {"drivers": go_service.scores(db, m, region or None)[:100], "regions": go_service.region_scores(db, m)}


@internal.post("/close")
def close(month: str = Body(embed=True), admin_id: Optional[int] = Body(None, embed=True),
          db: Session = Depends(get_db)):
    return {"closed": go_service.close_month(db, _month(month))}


@internal.post("/results/{result_id}/prize")
def prize(result_id: int, data: PrizeIn, db: Session = Depends(get_db)):
    go_service.give_prize(db, result_id, data.prize, data.go, data.admin_id)
    return {"ok": True}
