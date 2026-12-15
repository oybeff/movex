"""
PHP admin panel → AI yordamchi (ai.php). Faqat X-Admin-Secret bilan.
chat — o'qiydi va taklif qaytaradi; apply — admin tasdiqlagan taklifni yozadi.
"""
from typing import Any, Dict, List

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.internal_auth import require_internal_admin
from app.db.session import get_db
from app.services import admin_ai_service

router = APIRouter(dependencies=[Depends(require_internal_admin)])


class _ChatIn(BaseModel):
    admin_id: int
    history: List[Dict[str, str]] = Field(max_length=40)


class _ApplyIn(BaseModel):
    admin_id: int
    proposals: List[Dict[str, Any]] = Field(max_length=50)


@router.post("/internal/chat")
def chat(data: _ChatIn, db: Session = Depends(get_db)):
    return admin_ai_service.chat(db, data.history)


@router.post("/internal/apply")
def apply(data: _ApplyIn, db: Session = Depends(get_db)):
    return admin_ai_service.apply(db, data.admin_id, data.proposals)
