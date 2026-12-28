"""
Push водителю, который зарегистрировался и не загрузил документы
(Шерзодбек 28.12.2026): без них «Ishga chiqish» закрыта, и человек молча
уходит. Первое напоминание — через сутки после регистрации, второе —
через три дня, больше не беспокоим.

Кому: владелец с установленным MoveX GO Driver (есть его push-токен), не
заблокирован, загружены не все обязательные документы. Загрузил всё, но
отказали — не сюда: причину отказа ему уже прислали
(driver_service._notify_review).

Ночью (22:00–08:00 Ташкент) не шлём — уйдёт утром. Запускает фоновый цикл
в main.py раз в минуту. Воркеров два: человека сначала «забирает»
UPDATE … RETURNING и только потом шлётся push, поэтому дважды не уйдёт.
"""
import logging
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from sqlalchemy import bindparam, text
from sqlalchemy.orm import Session

from app.services import notification_service
from app.services.driver_service import LEGACY_REQUIRED, REQUIRED
from app.services.push_campaign_service import QUIET_FROM, QUIET_TO, TASHKENT

logger = logging.getLogger(__name__)

FIRST_AFTER = timedelta(days=1)
SECOND_AFTER = timedelta(days=3)
#: Второе — не раньше чем через двое суток после первого: у того, кто
#: поставил приложение позже регистрации, оба срока могли уже пройти.
GAP = SECOND_AFTER - FIRST_AFTER
BATCH = 200

_CLAIM = text("""
    UPDATE users SET doc_reminders = doc_reminders + 1, doc_reminded_at = :now
    WHERE id IN (
        SELECT u.id FROM users u
        WHERE u.role = 'owner' AND NOT u.is_blocked
          AND ((u.doc_reminders = 0 AND u.created_at <= :first)
            OR (u.doc_reminders = 1 AND u.created_at <= :second AND u.doc_reminded_at <= :gap))
          AND EXISTS (SELECT 1 FROM device_tokens t WHERE t.user_id = u.id AND t.app_flavor = 'driver')
          AND (SELECT count(DISTINCT d.kind) FROM driver_documents d
               WHERE d.user_id = u.id AND d.kind IN :required) < :required_n
          AND (SELECT count(DISTINCT d.kind) FROM driver_documents d
               WHERE d.user_id = u.id AND d.kind IN :legacy AND d.status = 'approved') < :legacy_n
          AND (:all_users OR u.id IN :only)
        ORDER BY u.id LIMIT :batch
        FOR UPDATE OF u SKIP LOCKED
    )
    RETURNING id, (SELECT count(DISTINCT d.kind) FROM driver_documents d
                   WHERE d.user_id = users.id AND d.kind IN :required
                     AND d.status <> 'rejected') AS uploaded
""").bindparams(
    bindparam("required", expanding=True), bindparam("legacy", expanding=True), bindparam("only", expanding=True)
)


def run_due(db: Session, now: Optional[datetime] = None, only: Optional[List[int]] = None) -> int:
    """Отправить созревшие напоминания; `now` и `only` — для тестов."""
    now = now or datetime.now(timezone.utc)
    hour = now.astimezone(TASHKENT).hour
    if hour >= QUIET_FROM or hour < QUIET_TO:
        return 0
    rows = db.execute(_CLAIM, {
        "now": now, "first": now - FIRST_AFTER, "second": now - SECOND_AFTER, "gap": now - GAP,
        "required": list(REQUIRED), "required_n": len(REQUIRED),
        "legacy": list(LEGACY_REQUIRED), "legacy_n": len(LEGACY_REQUIRED),
        "all_users": only is None, "only": only or [0], "batch": BATCH,
    }).fetchall()
    db.commit()
    for user_id, uploaded in rows:
        # create_localized ошибок не бросает: один сбой не остановит остальных
        notification_service.create_localized(
            db, user_id, "system", "driver_docs_reminder.title",
            "driver_docs_reminder.partial" if uploaded else "driver_docs_reminder.none",
            screen="documents", left=len(REQUIRED) - uploaded, total=len(REQUIRED),
        )
    if rows:
        logger.info("doc reminders sent: %s", len(rows))
    return len(rows)
