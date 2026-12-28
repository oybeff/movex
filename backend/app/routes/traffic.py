"""Счётчики сайта и установок — открытые адреса, правила в traffic_service."""
import time
from collections import defaultdict
from typing import Optional

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.app_info import app_build_from_headers
from app.db.session import get_db
from app.services import traffic_service as svc

router = APIRouter()

#: С одного адреса не больше 120 событий в час: мобильный интернет сажает на
#: один IP многих, но скрипт накрутки так не проходит. IP не сохраняется.
LIMIT, WINDOW = 120, 3600
_hits: dict = defaultdict(list)


def _allowed(request: Request) -> bool:
    ip = request.headers.get("x-real-ip") or (request.client.host if request.client else "-")
    now = time.monotonic()
    if len(_hits) > 5000:
        for k in [k for k, v in _hits.items() if now - v[-1] > WINDOW]:
            del _hits[k]
    recent = [x for x in _hits[ip] if now - x < WINDOW]
    ok = len(recent) < LIMIT
    if ok:
        recent.append(now)
    _hits[ip] = recent
    return ok


class SiteIn(BaseModel):
    v: str = Field(max_length=40)
    q: str = Field("", max_length=2000)
    r: str = Field("", max_length=1000)
    app: str = Field("", max_length=10)


class InstallIn(BaseModel):
    install_id: str = Field(max_length=40)
    referrer: Optional[str] = Field(None, max_length=2000)
    installer: Optional[str] = Field(None, max_length=100)
    installed_at: Optional[int] = None


@router.post("/visit", status_code=204)
def visit(d: SiteIn, request: Request, db: Session = Depends(get_db)):
    if _allowed(request):
        svc.record(db, "visit", d.v, "", svc.tags(d.q, d.r))
    return Response(status_code=204)


@router.post("/click", status_code=204)
def click(d: SiteIn, request: Request, db: Session = Depends(get_db)):
    if _allowed(request):
        svc.record(db, "click", d.v, d.app, svc.tags(d.q, d.r))
    return Response(status_code=204)


@router.post("/install", status_code=204)
def install(d: InstallIn, request: Request, db: Session = Depends(get_db)):
    if _allowed(request):
        flavor, version = app_build_from_headers(request.headers)
        svc.install(db, d.install_id, flavor or "", version, d.referrer, d.installer, d.installed_at)
    return Response(status_code=204)
