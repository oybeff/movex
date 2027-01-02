"""
Xabarnomalar.

Xabarnoma yaratish HECH QACHON asosiy amalni buzmasligi kerak: buyurtma
tasdiqlandi, lekin xabarnoma yozilmadi — bu buyurtmani bekor qilish uchun
sabab emas. Shuning uchun create_* funksiyalari xatolarni yutadi.
"""
import logging
from typing import List, Optional

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.equipment_types import type_name
from app.core.messages import normalize_language, t
from app.models.user import User
from app.models.equipment import Equipment
from app.models.notification import DeviceToken, Notification
from app.models.order import Order
from app.services import push_service

logger = logging.getLogger(__name__)


def _equipment_label(equipment: Optional[Equipment]) -> str:
    """
    Zaxira sarlavha uchun nom. Ilova sarlavhani equipment_type va
    equipment_model dan o'zi yig'adi, bu esa faqat eski ilovalar va push
    uchun qoladi.

    equipment.type — bu KOD ('backhoe_loader'). Uni to'g'ridan-to'g'ri
    matnga qo'yish mumkin emas: foydalanuvchi "backhoe_loader JCB 3CX"
    ko'rardi. type_name kodni o'qiladigan nomga aylantiradi.
    """
    if equipment is None:
        return "Texnika"
    parts = [p for p in (type_name(equipment.type), equipment.model) if p]
    return " ".join(parts) if parts else "Texnika"


def user_language(db: Session, user_id: int) -> str:
    """
    Foydalanuvchining interfeys tili. Topilmasa — sukut bo'yicha o'zbekcha.

    Har bir xabarnoma uchun bitta so'rov ketadi. Bu qimmat emas: xabarnoma
    bittalab yoziladi, ro'yxat bo'yicha yozilganda esa til
    notify_many_localized ichida bir marta olinadi.
    """
    row = db.query(User.language).filter(User.id == user_id).first()
    return normalize_language(row[0] if row else None)


def create_localized(
    db: Session,
    user_id: int,
    type_: str,
    title_key: str,
    body_key: Optional[str] = None,
    order_id: Optional[int] = None,
    equipment_type: Optional[str] = None,
    equipment_model: Optional[str] = None,
    commit: bool = True,
    language: Optional[str] = None,
    screen: Optional[str] = None,
    **params,
):
    """
    Xabarnoma OLUVCHINING tilida.

    Matn serverda yozilishi shart, chunki push shu matnni oladi va uni
    telefon ekranida qayta tarjima qilib bo'lmaydi.
    """
    # order_id ustun sifatida ham, shablon argumenti sifatida ham kerak.
    # Ilgari chaqiruvchi uni ikki marta uzatardi va Python
    # "multiple values for argument" deb yiqilardi — xabarnoma yozilmasdi,
    # lekin buyurtma yaratilaverardi va xato ko'rinmasdi.
    params.setdefault("order_id", order_id)

    lang = language or user_language(db, user_id)
    return create(
        db,
        user_id,
        type_,
        t(title_key, lang, **params),
        t(body_key, lang, **params) if body_key else None,
        order_id,
        equipment_type,
        equipment_model,
        commit=commit,
        screen=screen,
    )


def _push(db: Session, notification: Notification) -> None:
    """
    Xabarnoma uchun push. Xatolar yutiladi — push yuborilmagani
    xabarnomani bekor qilish uchun sabab emas.
    """
    try:
        push_service.send_to_user(
            db,
            notification.user_id,
            notification.title,
            notification.body,
            {
                "notification_id": notification.id,
                "type": notification.type,
                "order_id": notification.order_id,
                "equipment_type": notification.equipment_type,
                # Метка заказа для звонка водителю: по ней телефон глушит
                # звонок, когда заказ взял другой (push_service.cancel_ring).
                # Атрибут не колонка — живёт только до отправки.
                "ref": getattr(notification, "ring_ref", None),
                # Какой экран открыть по нажатию (driver 1.0.31+): documents
                "screen": getattr(notification, "push_screen", None),
            },
        )
    except Exception:
        logger.exception("Push yuborilmadi: notification=%s", notification.id)


def send_pending(db: Session, notifications) -> None:
    """
    commit=False bilan yaratilgan xabarnomalar uchun push.

    Ro'yxatga bir nechta xabarnoma yozib, keyin bitta commit qilinadigan
    joylar bor (zayavka bo'yicha egalar ro'yxati). Ular uchun push shu
    funksiya orqali, commit'dan KEYIN yuboriladi.
    """
    for notification in notifications:
        if notification is not None:
            _push(db, notification)


def create(
    db: Session,
    user_id: int,
    type_: str,
    title: str,
    body: Optional[str] = None,
    order_id: Optional[int] = None,
    equipment_type: Optional[str] = None,
    equipment_model: Optional[str] = None,
    commit: bool = True,
    screen: Optional[str] = None,
) -> Optional[Notification]:
    """Bitta xabarnoma. Xato bo'lsa — jurnalga yozamiz va davom etamiz."""
    try:
        notification = Notification(
            user_id=user_id,
            type=type_,
            title=title,
            body=body,
            order_id=order_id,
            equipment_type=equipment_type,
            equipment_model=equipment_model,
        )
        notification.push_screen = screen  # не колонка, живёт до отправки
        db.add(notification)
        if commit:
            db.commit()
            db.refresh(notification)

            # Push — faqat commit'dan keyin: yozuv bazada turibdi, endi
            # qurilmaga xabar berish mumkin. commit=False bo'lgan holatda
            # chaqiruvchi o'zi commit qiladi va push'ni ham o'zi yuboradi
            # (send_pending), aks holda hali saqlanmagan xabarnoma haqida
            # push ketib qolardi.
            _push(db, notification)
        return notification
    except Exception:
        logger.exception("Xabarnoma yaratilmadi: user=%s type=%s", user_id, type_)
        if commit:
            db.rollback()
        return None


def notify_order_event(db: Session, order: Order, event: str, commit: bool = True) -> None:
    """
    Buyurtma bo'yicha hodisa haqida kerakli tomonlarni xabardor qiladi.

    event: created | confirmed | rejected | cancelled | completed

    Matn har bir oluvchining tilida yoziladi — shuning uchun bitta hodisa
    ikki tomonga ikki xil tilda ketishi mumkin.
    """
    try:
        equipment = db.query(Equipment).filter(Equipment.id == order.equipment_id).first()
        eq_type = equipment.type if equipment else None
        eq_model = equipment.model if equipment else None
        owner_id = equipment.owner_id if equipment else None
        client_id = order.user_id

        def send(user_id: int, type_: str):
            if user_id is None:
                return
            lang = user_language(db, user_id)
            what = " ".join(
                p for p in (type_name(eq_type, lang) if eq_type else None, eq_model) if p
            ) or t("order_created.title", lang, what="").strip(": ")
            create_localized(
                db, user_id, type_,
                f"{type_}.title", f"{type_}.body",
                order.id, eq_type, eq_model,
                commit=commit, language=lang,
                what=what,
                start=order.start_date,
                end=order.end_date,
            )

        if event == "created":
            send(owner_id, "order_created")
        elif event == "confirmed":
            send(client_id, "order_confirmed")
        elif event == "rejected":
            send(client_id, "order_rejected")
        elif event == "cancelled":
            for uid in {client_id, owner_id} - {None}:
                send(uid, "order_cancelled")
        elif event == "completed":
            for uid in {client_id, owner_id} - {None}:
                send(uid, "order_completed")

    except Exception:
        logger.exception("Buyurtma xabarnomalari yuborilmadi: order=%s event=%s", order.id, event)


def list_for_user(
    db: Session,
    user_id: int,
    only_unread: bool = False,
    skip: int = 0,
    limit: int = 50,
) -> List[Notification]:
    query = db.query(Notification).filter(Notification.user_id == user_id)
    if only_unread:
        query = query.filter(Notification.is_read.is_(False))
    return query.order_by(Notification.created_at.desc()).offset(skip).limit(limit).all()


def unread_count(db: Session, user_id: int) -> int:
    return (
        db.query(Notification)
        .filter(Notification.user_id == user_id, Notification.is_read.is_(False))
        .count()
    )


def mark_read(db: Session, user_id: int, notification_id: int) -> Optional[Notification]:
    notification = (
        db.query(Notification)
        .filter(Notification.id == notification_id, Notification.user_id == user_id)
        .first()
    )
    if notification is None:
        return None
    notification.is_read = True
    db.commit()
    db.refresh(notification)
    return notification


def mark_all_read(db: Session, user_id: int) -> int:
    count = (
        db.query(Notification)
        .filter(Notification.user_id == user_id, Notification.is_read.is_(False))
        .update({Notification.is_read: True}, synchronize_session=False)
    )
    db.commit()
    return count


def delete(db: Session, user_id: int, notification_id: int) -> bool:
    notification = (
        db.query(Notification)
        .filter(Notification.id == notification_id, Notification.user_id == user_id)
        .first()
    )
    if notification is None:
        return False
    db.delete(notification)
    db.commit()
    return True


# ------------------------------------------------------------ push tokenlari

def register_device(
    db: Session,
    user_id: int,
    token: str,
    platform: str,
    app_flavor: Optional[str] = None,
    app_version: Optional[str] = None,
) -> DeviceToken:
    """
    Qurilma tokenini saqlash.

    Bitta token boshqa foydalanuvchida ro'yxatdan o'tgan bo'lishi mumkin
    (bitta telefonda ikki kishi kirgan) — bunday holda token yangi egasiga
    o'tkaziladi, aks holda push noto'g'ri odamga borardi.
    """
    # Одним запросом, а не «нет — вставим»: приложение шлёт токен дважды
    # почти одновременно (вход и обновление токена), и вторая вставка
    # падала с 500 на ix_device_tokens_token.
    values = dict(user_id=user_id, platform=platform,
                  # Обновилось приложение — версия у токена тоже новая (с ней
                  # push входящего заказа начинает звонить)
                  app_flavor=app_flavor, app_version=app_version)
    db.execute(
        pg_insert(DeviceToken)
        .values(token=token, **values)
        .on_conflict_do_update(index_elements=[DeviceToken.token], set_=values)
    )
    db.commit()
    return db.query(DeviceToken).filter(DeviceToken.token == token).first()


def unregister_device(db: Session, token: str) -> bool:
    """Chiqishda chaqiriladi, aks holda push eski egasiga borib turadi."""
    device = db.query(DeviceToken).filter(DeviceToken.token == token).first()
    if device is None:
        return False
    db.delete(device)
    db.commit()
    return True
