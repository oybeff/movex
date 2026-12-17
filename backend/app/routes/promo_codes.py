"""Promokodlar: ilova (tekshirish, ishlatish) va admin panel (bloggers.php).

Логика — promo_code_service.py. /promo-codes/internal/* — только с
X-Admin-Secret (PHP-панель).
"""
from typing import Any, Dict, Optional

from fastapi import APIRouter, Body, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.internal_auth import require_internal_admin
from app.db.session import get_db
from app.routes.auth import get_current_user
from app.services import promo_code_service

router = APIRouter()
internal = APIRouter(dependencies=[Depends(require_internal_admin)])


class CodeIn(BaseModel):
    code: str = Field(min_length=1, max_length=40)


@router.post("/check")
def check(data: CodeIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    return promo_code_service.check(db, user, data.code)


@router.post("/redeem")
def redeem(data: CodeIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    return promo_code_service.redeem(db, user, data.code)


@internal.post("/code")
def save_code(admin_id: Optional[int] = Body(None), code_id: Optional[int] = Body(None),
              data: Dict[str, Any] = Body(...), db: Session = Depends(get_db)):
    pc = promo_code_service.save_code(db, admin_id, data, code_id)
    return {"id": pc.id, "code": pc.code}


@internal.post("/blogger")
def save_blogger(admin_id: Optional[int] = Body(None), blogger_id: Optional[int] = Body(None),
                 data: Dict[str, Any] = Body(...), db: Session = Depends(get_db)):
    b = promo_code_service.save_blogger(db, admin_id, data, blogger_id)
    return {"id": b.id, "access_code": b.access_code}
