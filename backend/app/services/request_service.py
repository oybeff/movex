"""
Zayavkalar bo'yicha mantiq.

Katalogdan farqi shundaki, bu yerda mijoz aniq mashinani emas, TURNI
so'raydi, va zayavkani radiusdagi hamma mos egalar ko'radi.

Pul haqida bitta qoida bor va u buziladigan emas: ZAYAVKA VA TAKLIF PULNI
QIMIRLATMAYDI. Byudjet — mijozning mo'ljali, taklifdagi narx — egasining
so'ragani. Haqiqiy summa faqat taklif tanlangan paytda, odatdagi
create_order ichida, pricing_service hisobi bo'yicha aniqlanadi. Shu tufayli
eskrou, komissiya va muzlatish qoidalari o'zgarishsiz qoladi.

ISTISNO — TEZ BUYURTMA (mode='quick'). Mijoz butun buyurtmaning narxini
o'zi qo'yadi va u zayavka yaratilganda DARHOL muzlatiladi
(equipment_requests.frozen_amount). Mos egalarga "yangi buyurtma" ekrani
chiqadi, birinchi bo'lib olgan ega buyurtmani oladi: buyurtma darhol
'confirmed', muzlatilgan pul unga o'tadi (qayta muzlatilmaydi), komissiya
olish paytida qayd etiladi. Bekor qilinsa yoki muddat tugasa — muzlatish
qaytariladi. Narxni server hisoblamaydi — e'lonlardagi byudjet kabi, uni
tomonlar kelishgan summa deb qabul qilamiz.
"""
from app.core.messages import insufficient_funds
import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import List, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.account_state import assert_not_frozen
from app.core.equipment_types import (
    is_valid_type,
    type_name,
)
from app.core import service_area
from app.core.messages import normalize_language
from app.models.equipment import Equipment
from app.models.balance import Balance
from app.models.equipment_request import (
    REQUEST_TTL_HOURS,
    EquipmentRequest,
    QuickRequestDecline,
    RequestOffer,
)
from app.models.order import Order
from app.models.user import User
from app.schemas.order import OrderCreate
from app.services import (
    card_service,
    notification_service,
    order_service,
    pricing_service,
    push_service,
    tariff_service,
)

logger = logging.getLogger(__name__)

#: Bitta mijozda bir vaqtda ochiq tura oladigan zayavkalar soni.
#: Cheklovsiz bo'lsa, bitta hisob yuzlab zayavka yaratib, hamma egalarga
#: xabar yog'dirishi mumkin edi.
MAX_OPEN_REQUESTS_PER_CLIENT = 10


# --------------------------------------------------------------- yordamchi

def _now() -> datetime:
    return datetime.now(timezone.utc)


def _as_float(value) -> Optional[float]:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _within_radius(user: User, lat: Optional[float], lon: Optional[float]) -> bool:
    """
    Nuqta foydalanuvchining radiusiga tushadimi.

    Foydalanuvchi nuqtasini sozlamagan bo'lsa — True. Sozlamagan odam
    hech narsa ko'rmay qolmasligi kerak; radius bu filtr, taqiq emas.
    """
    u_lat = _as_float(user.search_latitude)
    u_lon = _as_float(user.search_longitude)
    if None in (u_lat, u_lon, lat, lon):
        return True

    radius = user.search_radius_km or 100
    return pricing_service.distance_km(u_lat, u_lon, lat, lon) <= Decimal(radius)


def expire_stale(db: Session) -> int:
    """Muddati o'tgan zayavkalarni yopadi. Ro'yxat so'ralganda chaqiriladi."""
    stale = (
        db.query(EquipmentRequest)
        .filter(
            EquipmentRequest.status.in_(("open", "awaiting_payment")),
            EquipmentRequest.expires_at.isnot(None),
            EquipmentRequest.expires_at < _now(),
        )
        .all()
    )
    for request in stale:
        request.status = "expired"
        _release_quick(db, request)
    if stale:
        db.commit()
    return len(stale)


def _release_quick(db: Session, request: EquipmentRequest) -> None:
    """Tez buyurtmaning muzlatilgan summasini mijozga qaytaradi (commit'siz)."""
    if request.payment_method == "card":
        # Холд на карте снимается в Multicard — деньги вернутся на карту
        card_service.cancel_hold(_card_payment(db, request))
        return
    amount = Decimal(str(request.frozen_amount or 0))
    if amount <= 0:
        return
    balance = (
        db.query(Balance).filter(Balance.user_id == request.client_id).with_for_update().first()
    )
    if balance is not None:
        frozen = Decimal(str(balance.frozen_balance or 0)) - amount
        balance.frozen_balance = frozen if frozen > 0 else Decimal("0")
    request.frozen_amount = Decimal("0")


#: Залог клиента за наличный тарифный заказ: 0 — без залога (наличный заказ
#: доступен сразу без предоплаты и блокировки средств).
CASH_DEPOSIT_KEY = "cash_deposit_amount"
CASH_DEPOSIT_DEFAULT = Decimal("0")


def cash_deposit_amount(db: Session, equipment_type: Optional[str] = None) -> Decimal:
    """Garov: tur uchun admin qo'ygan summa (equipment_catalog.cash_deposit,
    17.12.2026 — «maxsus texnika hammasiga depozit shart»), bo'lmasa umumiy."""
    from app.models.app_settings import AppSettings

    if equipment_type:
        from app.models.catalog import EquipmentCatalogType
        per_type = db.query(EquipmentCatalogType.cash_deposit).filter(
            EquipmentCatalogType.code == equipment_type).scalar()
        if per_type is not None:
            return Decimal(str(per_type)) if Decimal(str(per_type)) > 0 else Decimal("0")
    row = db.query(AppSettings).filter(AppSettings.key == CASH_DEPOSIT_KEY).first()
    try:
        value = Decimal(str(row.value)) if row is not None and row.value is not None else CASH_DEPOSIT_DEFAULT
    except Exception:
        value = CASH_DEPOSIT_DEFAULT
    return value if value > 0 else Decimal("0")


def release_cash_deposit(db: Session, order_id: int) -> None:
    """
    Залог за наличный заказ возвращается, когда заказ завершён (владелец
    получил деньги), отменён или удалён. Залог лежит в заявке
    (equipment_requests.frozen_amount): у заказа за наличные frozen_amount
    обязан быть 0 (CHECK check_order_cash_no_escrow). Без commit.
    """
    req = (
        db.query(EquipmentRequest)
        .filter(EquipmentRequest.order_id == order_id, EquipmentRequest.payment_method == "cash")
        .first()
    )
    if req is not None:
        _release_quick(db, req)


# ------------------------------------------------------------- zayavkalar

def create_request(db: Session, client: User, data) -> EquipmentRequest:
    """Mijoz zayavka beradi va radiusdagi egalarga xabar ketadi."""
    assert_not_frozen(client)
    # Zayavkada tur QAT'IY tekshiriladi va normalize_type ishlatilmaydi.
    #
    # normalize_type notanish matnni jimgina 'other' ga aylantiradi. Katalog
    # uchun bu to'g'ri — u yerda eski erkin matnli yozuvlar bor. Zayavkada
    # esa turdan kimga xabar borishi kelib chiqadi: xato yozilgan tur
    # "Boshqa texnika" bo'lib qolsa, kerakli egalar zayavkani umuman
    # ko'rmaydi va mijoz nega javob yo'qligini tushunmaydi.
    #
    # Ilova turni ma'lumotnomadagi ro'yxatdan tanlaydi, shuning uchun
    # qat'iylik hech narsani buzmaydi.
    equipment_type = (data.equipment_type or "").strip()
    if not is_valid_type(equipment_type):
        raise HTTPException(
            400,
            f"Texnika turi noto'g'ri: {data.equipment_type!r}. "
            "Ro'yxatni /equipment/types dan oling.",
        )

    mode = getattr(data, "mode", "tender") or "tender"
    budget = data.budget
    end_date = data.end_date
    # Тарифный заказ «как такси»: цену считает сервер по тарифу админа,
    # budget из тела игнорируется. Заказ на
    # один день: часы — это часы, а не сутки.
    payment_method = getattr(data, "payment_method", None) or "balance"
    tariff = getattr(data, "tariff", None)
    tariff_quote = None
    attachment_price = None
    if tariff is not None:
        tariff_quote = tariff_service.quote(
            db, equipment_type, tariff, data.hours, getattr(data, "attachment_id", None),
            data.delivery_latitude, data.delivery_longitude,
        )
        mode = "quick"
        budget = tariff_quote.total
        surge = int(getattr(data, "surge_percent", 0) or 0)
        if surge:
            # Округление вверх до 1 000 — суммы на экране «круглые»
            raw = budget * (100 + surge) / 100
            budget = ((raw + 999) // 1000) * 1000
        from app.services import zone_service

        if not zone_service.served(db, data.delivery_latitude, data.delivery_longitude)[0]:
            raise HTTPException(400, "Bu manzilga hozircha xizmat yo'q")
        end_date = data.start_date
        if getattr(data, "attachment_id", None) is not None:
            attachment_price = tariff_quote.attachment_per_hour
    elif payment_method in ("cash", "card"):
        # Наличные и карта — только в тарифном заказе. В тендере и каталоге деньги
        # идут через эскроу, и «наличными» там некому было бы удержать
        # комиссию.
        raise HTTPException(400, "Naqd yoki karta bilan to'lov faqat tarifli buyurtmada mumkin")
    card = None
    if payment_method == "card":
        if not getattr(data, "card_id", None):
            raise HTTPException(400, "Kartani tanlang")
        card = card_service.own_card(db, client, data.card_id)

    days = pricing_service.rental_days(data.start_date, end_date)
    if days <= 0:
        raise HTTPException(400, "Tugash sanasi boshlanish sanasidan oldin bo'lmasin")
    if days > pricing_service.MAX_RENTAL_DAYS:
        raise HTTPException(
            400, f"Ijara muddati {pricing_service.MAX_RENTAL_DAYS} kundan oshmasligi kerak"
        )

    open_count = (
        db.query(EquipmentRequest)
        .filter(
            EquipmentRequest.client_id == client.id,
            EquipmentRequest.status == "open",
        )
        .count()
    )
    if open_count >= MAX_OPEN_REQUESTS_PER_CLIENT:
        raise HTTPException(
            400,
            f"Ochiq zayavkalar soni {MAX_OPEN_REQUESTS_PER_CLIENT} tadan oshmasligi kerak. "
            "Avvalgilarini yoping.",
        )

    if mode == "quick":
        if budget is None or Decimal(str(budget)) <= 0:
            raise HTTPException(400, "Tez buyurtmada narxni ko'rsating")
        if data.start_time is None:
            raise HTTPException(400, "Tez buyurtmada boshlanish vaqtini ko'rsating")

    request = EquipmentRequest(
        client_id=client.id,
        equipment_type=equipment_type,
        start_date=data.start_date,
        end_date=end_date,
        delivery_latitude=str(data.delivery_latitude),
        delivery_longitude=str(data.delivery_longitude),
        delivery_address=data.delivery_address,
        budget=budget,
        comment=data.comment,
        mode=mode,
        start_time=getattr(data, "start_time", None),
        status="open",
        expires_at=_now() + timedelta(hours=REQUEST_TTL_HOURS),
        tariff=tariff,
        hours=tariff_quote.hours if tariff_quote else None,
        attachment_id=getattr(data, "attachment_id", None) if tariff_quote else None,
        attachment_price=attachment_price,
        price_zone_id=tariff_quote.zone_id if tariff_quote else None,
        payment_method=payment_method,
        origin_latitude=(
            str(data.origin_latitude) if getattr(data, "origin_latitude", None) is not None else None
        ),
        origin_longitude=(
            str(data.origin_longitude) if getattr(data, "origin_longitude", None) is not None else None
        ),
        origin_address=getattr(data, "origin_address", None),
        card_id=card.id if card else None,
    )
    db.add(request)

    # Карта: сумма замораживается на самой карте (холд в Multicard), баланс
    # не трогаем. Без SMS-кода не прошло — заявка ждёт кода и владельцам
    # не видна (awaiting_payment).
    if card is not None:
        db.flush()
        cp = card_service.create_hold(db, client, card, Decimal(str(budget)), request.id)
        if cp.status == "failed":
            db.rollback()
            raise HTTPException(402, "Kartadan to'lov o'tmadi. Boshqa karta yoki naqd pulni tanlang")
        if cp.status != "active":
            request.status = "awaiting_payment"

    # Наличный заказ: сам заказ клиент оплачивает владельцу в руки, а на
    # балансе замораживается только залог (cash_deposit_amount). Комиссию
    # заморозят у владельца, когда тот возьмёт заказ.
    deposit = cash_deposit_amount(db, equipment_type) if payment_method == "cash" else Decimal("0")
    if mode == "quick" and (payment_method == "balance" or deposit > 0):
        # Narx darhol muzlatiladi: ega "olaman" deganda pul allaqachon
        # turgan bo'lishi kerak, aks holda u bekorga yo'lga chiqardi.
        amount = Decimal(str(budget)) if payment_method == "balance" else deposit
        balance = (
            db.query(Balance).filter(Balance.user_id == client.id).with_for_update().first()
        )
        available = (
            Decimal(str(balance.balance)) - Decimal(str(balance.frozen_balance))
            if balance is not None else Decimal("0")
        )
        if available < amount:
            db.rollback()
            raise HTTPException(
                400,
                insufficient_funds(db, client.id, available, amount),
            )
        balance.frozen_balance = Decimal(str(balance.frozen_balance)) + amount
        request.frozen_amount = amount

    db.commit()
    db.refresh(request)

    if request.status == "open":
        _notify_owners_nearby(db, request)
    return request


def _card_payment(db: Session, request: EquipmentRequest):
    from app.models.card import CardPayment

    return (
        db.query(CardPayment)
        .filter(CardPayment.request_id == request.id)
        .order_by(CardPayment.id.desc())
        .first()
    )


def confirm_card_otp(db: Session, request_id: int, user: User, otp: str) -> EquipmentRequest:
    """Код из SMS для холда на карте: заявка открывается владельцам."""
    request = db.query(EquipmentRequest).filter(EquipmentRequest.id == request_id).with_for_update().first()
    if request is None or request.client_id != user.id:
        raise HTTPException(404, "Zayavka topilmadi")
    if request.status != "awaiting_payment":
        raise HTTPException(409, "To'lov tasdiqlash kutilmayapti")
    cp = _card_payment(db, request)
    if cp is None or not card_service.confirm_hold_otp(cp, otp.strip()):
        db.commit()
        raise HTTPException(400, "Kod noto'g'ri yoki muddati o'tgan")
    request.status = "open"
    db.commit()
    db.refresh(request)
    _notify_owners_nearby(db, request)
    return request


def _notify_owners_nearby(db: Session, request: EquipmentRequest, only: Optional[set] = None) -> None:
    """
    Mos texnikasi bor va radiusi yetadigan egalarga xabar.

    Xabar yuborilmasa ham zayavka qoladi — shuning uchun hamma xato
    yutiladi.
    """
    try:
        lat = _as_float(request.delivery_latitude)
        lon = _as_float(request.delivery_longitude)

        owners_query = db.query(Equipment.owner_id).filter(
            Equipment.deleted_at.is_(None),
            Equipment.type == request.equipment_type,
        )
        owner_ids = {row[0] for row in owners_query.distinct()}
        if not owner_ids:
            return

        owners = db.query(User).filter(User.id.in_(owner_ids)).all()
        created = []
        owners = [o for o in owners if o.id != request.client_id and _within_radius(o, lat, lon)]
        if only is not None:
            if request.status != "open":
                return
            owners = [o for o in owners if o.id in only]
        elif request.mode == "quick":
            # Go bonus: «buyurtma birinchi sizga» — avval ustuvor haydovchilarga
            from app.services import go_service
            rid = request.id
            send_to = go_service.head_start(
                db, push_service.ring_ref("quick", rid), [o.id for o in owners],
                lambda s, rest: _notify_owners_nearby(s, s.get(EquipmentRequest, rid), only=rest))
            owners = [o for o in owners if o.id in send_to]
        for owner in owners:
            lang = normalize_language(owner.language)
            if request.mode == "quick":
                n = notification_service.create_localized(
                    db, owner.id, "quick_request",
                    "quick_request.title", "quick_request.body",
                    None, request.equipment_type, None,
                    commit=False, language=lang,
                    what=type_name(request.equipment_type, lang),
                    price=f"{int(request.budget):,}".replace(",", " "),
                    start=request.start_date,
                    end=request.end_date,
                )
                if n is not None:
                    n.ring_ref = push_service.ring_ref("quick", request.id)
                created.append(n)
                continue
            created.append(notification_service.create_localized(
                db, owner.id, "request_created",
                "request_created.title",
                "request_created.body_with_address"
                if request.delivery_address else "request_created.body",
                None, request.equipment_type, None,
                commit=False, language=lang,
                what=type_name(request.equipment_type, lang),
                start=request.start_date,
                end=request.end_date,
                address=request.delivery_address or "",
            ))
        db.commit()
        # Push commit'dan KEYIN: aks holda hali saqlanmagan xabarnoma
        # haqida bildirishnoma ketardi.
        notification_service.send_pending(db, created)
    except Exception:
        logger.exception("Zayavka xabarnomalari yuborilmadi: request=%s", request.id)
        db.rollback()


def list_client_requests(db: Session, client_id: int, skip=0, limit=50):
    expire_stale(db)
    return (
        db.query(EquipmentRequest)
        .filter(EquipmentRequest.client_id == client_id)
        .order_by(EquipmentRequest.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


def list_open_for_owner(db: Session, owner: User, skip=0, limit=50):
    """
    Egaga ko'rsatiladigan ochiq zayavkalar: uning texnikasi turiga mos va
    radiusiga tushadiganlari.
    """
    expire_stale(db)

    own_types = {
        row[0]
        for row in db.query(Equipment.type)
        .filter(Equipment.owner_id == owner.id, Equipment.deleted_at.is_(None))
        .distinct()
    }
    if not own_types:
        return []

    candidates = (
        db.query(EquipmentRequest)
        .filter(
            EquipmentRequest.status == "open",
            EquipmentRequest.equipment_type.in_(own_types),
        )
        .order_by(EquipmentRequest.created_at.desc())
        .limit(limit * 4 + skip)  # radius filtridan keyin yetarli qolishi uchun
        .all()
    )

    declined = _declined_ids(db, owner.id)
    visible = [
        r
        for r in candidates
        if r.id not in declined
        and r.client_id != owner.id
        and _within_radius(
            owner, _as_float(r.delivery_latitude), _as_float(r.delivery_longitude)
        )
    ]
    return visible[skip : skip + limit]


def _declined_ids(db: Session, owner_id: int) -> set:
    return {
        row[0]
        for row in db.query(QuickRequestDecline.request_id).filter(
            QuickRequestDecline.owner_id == owner_id
        )
    }


CANCEL_REASONS = ("plans", "long_wait", "wrong_address", "other")


def cancel_request(
    db: Session, request: EquipmentRequest, user: User, reason: Optional[str] = None
) -> EquipmentRequest:
    if request.client_id != user.id and user.role != "admin":
        raise HTTPException(403, "Bu zayavka sizniki emas")
    if request.status not in ("open", "awaiting_payment"):
        raise HTTPException(400, "Faqat ochiq zayavkani bekor qilish mumkin")

    request.status = "cancelled"
    if reason in CANCEL_REASONS:
        request.cancel_reason = reason
    _release_quick(db, request)
    # Kutayotgan takliflarni ham yopamiz, aks holda ular osilib qoladi
    offers = (
        db.query(RequestOffer)
        .filter(RequestOffer.request_id == request.id, RequestOffer.status == "pending")
        .all()
    )
    for offer in offers:
        offer.status = "rejected"
    db.commit()
    db.refresh(request)

    created = [
        notification_service.create_localized(
            db, offer.owner_id, "request_cancelled",
            "request_cancelled.title", "request_cancelled.body",
            None, request.equipment_type, None, commit=False,
            request_id=request.id,
        )
        for offer in offers
    ]
    db.commit()
    notification_service.send_pending(db, created)
    return request


# --------------------------------------------------------------- takliflar

def create_offer(db: Session, request_id: int, owner: User, data) -> RequestOffer:
    """Egasi zayavkaga o'z narxi bilan javob beradi."""
    assert_not_frozen(owner)

    request = db.query(EquipmentRequest).filter(EquipmentRequest.id == request_id).first()
    if request is None:
        raise HTTPException(404, "Zayavka topilmadi")
    if request.status != "open":
        raise HTTPException(400, "Zayavka yopilgan")
    if request.mode == "quick":
        raise HTTPException(400, "Bu tez buyurtma: narx tayyor, uni faqat olish mumkin")

    equipment = (
        db.query(Equipment)
        .filter(Equipment.id == data.equipment_id, Equipment.deleted_at.is_(None))
        .first()
    )
    if equipment is None:
        raise HTTPException(404, "Texnika topilmadi")
    if equipment.owner_id != owner.id:
        raise HTTPException(403, "Bu texnika sizniki emas")
    if equipment.type != request.equipment_type:
        raise HTTPException(400, "Texnika turi zayavkaga mos emas")

    exists = (
        db.query(RequestOffer)
        .filter(
            RequestOffer.request_id == request_id,
            RequestOffer.equipment_id == data.equipment_id,
            RequestOffer.status != "withdrawn",
        )
        .first()
    )
    if exists:
        raise HTTPException(400, "Bu texnika uchun taklif allaqachon yuborilgan")

    offer = RequestOffer(
        request_id=request_id,
        owner_id=owner.id,
        equipment_id=data.equipment_id,
        price_per_day=data.price_per_day,
        comment=data.comment,
        status="pending",
    )
    db.add(offer)
    db.commit()
    db.refresh(offer)

    notification_service.create_localized(
        db, request.client_id, "request_offer",
        "request_offer.title", "request_offer.body",
        None, request.equipment_type, equipment.model,
        model=equipment.model,
        price=f"{int(offer.price_per_day):,}".replace(",", " "),
    )
    return offer


def list_offers(db: Session, request: EquipmentRequest, user: User) -> List[RequestOffer]:
    """
    Takliflar ro'yxati.

    Mijoz o'z zayavkasidagi HAMMA taklifni ko'radi — u shundan tanlaydi.
    Egasi esa faqat O'ZINING taklifini: raqobatchilarning narxini ko'rish
    kerak emas.
    """
    query = db.query(RequestOffer).filter(RequestOffer.request_id == request.id)

    if user.role == "admin" or request.client_id == user.id:
        pass
    else:
        query = query.filter(RequestOffer.owner_id == user.id)

    return query.order_by(RequestOffer.created_at.asc()).all()


def withdraw_offer(db: Session, offer: RequestOffer, owner: User) -> RequestOffer:
    if offer.owner_id != owner.id and owner.role != "admin":
        raise HTTPException(403, "Bu taklif sizniki emas")
    if offer.status != "pending":
        raise HTTPException(400, "Faqat kutilayotgan taklifni olib tashlash mumkin")

    offer.status = "withdrawn"
    db.commit()
    db.refresh(offer)
    return offer


def accept_offer(db: Session, request_id: int, offer_id: int, client: User):
    """
    Mijoz taklifni tanlaydi — va shu yerda ODATDAGI BUYURTMA tug'iladi.

    Narx taklifdagi kunlik stavkadan olinadi, lekin umumiy summani baribir
    pricing_service hisoblaydi: komissiya va yetkazib berish har doim bir xil
    qoidada. Pul ham odatdagidek create_order ichida muzlatiladi.
    """
    request = (
        db.query(EquipmentRequest)
        .filter(EquipmentRequest.id == request_id)
        .with_for_update()
        .first()
    )
    if request is None:
        raise HTTPException(404, "Zayavka topilmadi")
    if request.client_id != client.id:
        raise HTTPException(403, "Bu zayavka sizniki emas")
    if request.status != "open":
        raise HTTPException(400, "Zayavka yopilgan")

    offer = (
        db.query(RequestOffer)
        .filter(RequestOffer.id == offer_id, RequestOffer.request_id == request_id)
        .first()
    )
    if offer is None:
        raise HTTPException(404, "Taklif topilmadi")
    if offer.status != "pending":
        raise HTTPException(400, "Taklif allaqachon yopilgan")

    order_in = OrderCreate(
        equipment_id=offer.equipment_id,
        start_date=request.start_date,
        end_date=request.end_date,
        delivery_latitude=request.delivery_latitude,
        delivery_longitude=request.delivery_longitude,
        delivery_address=request.delivery_address,
    )

    # Narx bazadagi taklifdan olinadi, so'rov tanasidan emas.
    order = order_service.create_order(
        db, order_in, client.id, price_per_day_override=Decimal(str(offer.price_per_day))
    )

    offer.status = "accepted"
    request.status = "assigned"
    request.selected_offer_id = offer.id
    request.order_id = order.id

    others = (
        db.query(RequestOffer)
        .filter(
            RequestOffer.request_id == request_id,
            RequestOffer.id != offer.id,
            RequestOffer.status == "pending",
        )
        .all()
    )
    for other in others:
        other.status = "rejected"
    db.commit()

    accepted_equipment = (
        db.query(Equipment).filter(Equipment.id == offer.equipment_id).first()
    )
    created = [notification_service.create_localized(
        db, offer.owner_id, "request_offer_accepted",
        "request_offer_accepted.title", "request_offer_accepted.body",
        order.id, request.equipment_type,
        accepted_equipment.model if accepted_equipment else None,
        commit=False,
    )]
    for other in others:
        created.append(notification_service.create_localized(
            db, other.owner_id, "request_offer_rejected",
            "request_offer_rejected.title", "request_offer_rejected.body",
            None, request.equipment_type, None, commit=False,
            request_id=request.id,
        ))
    db.commit()
    notification_service.send_pending(db, created)

    return request, order


# ------------------------------------------------------------ tez buyurtma

def _owner_point_and_equipment(db: Session, owner: User, request: EquipmentRequest):
    """
    Egasining shu turdagi, zayavka nuqtasiga eng yaqin mashinasi va masofa.

    Mashinaning nuqtasi bo'lmasa — egasining qidiruv nuqtasidan masofa.
    """
    lat = _as_float(request.delivery_latitude)
    lon = _as_float(request.delivery_longitude)
    machines_query = db.query(Equipment).filter(
        Equipment.owner_id == owner.id,
        Equipment.deleted_at.is_(None),
        Equipment.type == request.equipment_type,
    )
    machines = machines_query.all()
    best, best_km = None, None
    for eq in machines:
        e_lat, e_lon = _as_float(eq.latitude), _as_float(eq.longitude)
        km = (
            float(pricing_service.distance_km(e_lat, e_lon, lat, lon))
            if None not in (e_lat, e_lon, lat, lon) else None
        )
        if best is None or (km is not None and (best_km is None or km < best_km)):
            best, best_km = eq, km
    if best_km is None:
        u_lat, u_lon = _as_float(owner.search_latitude), _as_float(owner.search_longitude)
        if None not in (u_lat, u_lon, lat, lon):
            best_km = float(pricing_service.distance_km(u_lat, u_lon, lat, lon))
    return best, best_km


def _initials(name: Optional[str]) -> Optional[str]:
    parts = [p for p in (name or "").split() if p]
    if not parts:
        return None
    return "".join(p[0] for p in parts[:2]).upper()


def _client_rating(db: Session, client_id: int) -> Optional[float]:
    from app.services.order_flow_service import client_rating_summary

    return client_rating_summary(db, client_id)["rating"]


def quick_card(db: Session, request: EquipmentRequest, owner: User) -> dict:
    price = Decimal(str(request.budget))
    commission = pricing_service.calculate_commission(db, price, price, driver_id=owner.id)
    _, km = _owner_point_and_equipment(db, owner, request)
    client = db.query(User).filter(User.id == request.client_id).first()
    return dict(
        id=request.id,
        equipment_type=request.equipment_type,
        start_date=request.start_date,
        end_date=request.end_date,
        start_time=request.start_time,
        days=pricing_service.rental_days(request.start_date, request.end_date),
        price=price,
        you_receive=price - commission,
        delivery_latitude=request.delivery_latitude,
        delivery_longitude=request.delivery_longitude,
        delivery_address=request.delivery_address,
        comment=request.comment,
        distance_km=round(km, 1) if km is not None else None,
        client_initials=_initials(client.full_name if client else None),
        # D6: средняя оценка клиента водителями — видна до принятия заказа
        client_rating=_client_rating(db, request.client_id),
        created_at=request.created_at,
        payment_method=request.payment_method or "balance",
        tariff=request.tariff,
        hours=request.hours,
    )


def quick_incoming(db: Session, owner: User, limit: int = 20) -> List[dict]:
    """Egaga ko'rsatiladigan ochiq tez buyurtmalar (yangisi birinchi)."""
    from app.services import go_service

    hidden = go_service.hidden_refs(db, owner.id)
    return [
        quick_card(db, r, owner)
        for r in list_open_for_owner(db, owner, limit=limit * 3)
        if r.mode == "quick" and push_service.ring_ref("quick", r.id) not in hidden
    ][:limit]


DECLINE_REASONS = ("far", "low_price", "busy", "not_my_job", "other")


def quick_decline(db: Session, request_id: int, owner: User, reason: Optional[str] = None) -> None:
    """
    Ega "Rad etish"ni bosdi — bu zayavka unga boshqa ko'rsatilmaydi.
    reason — sababi (ilova, maket H4); noma'lumi saqlanmaydi.
    """
    if reason not in DECLINE_REASONS:
        reason = None
    exists = (
        db.query(QuickRequestDecline)
        .filter(QuickRequestDecline.request_id == request_id,
                QuickRequestDecline.owner_id == owner.id)
        .first()
    )
    if exists is None:
        db.add(QuickRequestDecline(request_id=request_id, owner_id=owner.id, reason=reason))
        db.commit()
    elif reason and not exists.reason:
        exists.reason = reason
        db.commit()


def quick_accept(db: Session, request_id: int, owner: User, equipment_id: Optional[int] = None) -> Order:
    """
    Ega tez buyurtmani oladi. Birinchi bo'lib olgan yutadi.

    Zayavka qatori FOR UPDATE bilan qulflanadi: ikki ega bir vaqtda bossa,
    ikkinchisi birinchisi tugashini kutadi va "allaqachon olindi" oladi.
    Buyurtma darhol 'confirmed' — ega roziligi shu bosishning o'zi. Pul
    zayavka yaratilganda muzlatilgan, u buyurtmaga o'tadi va qayta
    muzlatilmaydi. Keyingi hayot — odatdagi buyurtma: yakunlanganda
    yechiladi va egaga o'tadi, bekor qilinsa qaytariladi.
    """
    assert_not_frozen(owner)
    from app.services import driver_service

    driver_service.assert_docs_valid(db, owner)
    if owner.role != "owner":
        raise HTTPException(403, "Buyurtmani faqat texnika egasi oladi")

    request = (
        db.query(EquipmentRequest)
        .filter(EquipmentRequest.id == request_id)
        .with_for_update()
        .first()
    )
    if request is None or request.mode != "quick":
        raise HTTPException(404, "Tez buyurtma topilmadi")
    if request.status == "assigned":
        raise HTTPException(409, "Bu buyurtmani boshqa ega allaqachon oldi")
    if request.status != "open":
        raise HTTPException(409, "Buyurtma yopilgan")
    if request.expires_at is not None and request.expires_at < _now():
        request.status = "expired"
        _release_quick(db, request)
        db.commit()
        raise HTTPException(409, "Buyurtma muddati o'tgan")
    if request.client_id == owner.id:
        raise HTTPException(400, "O'z buyurtmangizni ola olmaysiz")

    if equipment_id is not None:
        equipment = (
            db.query(Equipment)
            .filter(Equipment.id == equipment_id, Equipment.deleted_at.is_(None))
            .first()
        )
        if equipment is None or equipment.owner_id != owner.id:
            raise HTTPException(403, "Bu texnika sizniki emas")
        if equipment.type != request.equipment_type:
            raise HTTPException(400, "Texnika turi buyurtmaga mos emas")
    else:
        equipment, _ = _owner_point_and_equipment(db, owner, request)
        if equipment is None:
            raise HTTPException(400, "Sizda bu turdagi texnika yo'q")

    if not _within_radius(owner, _as_float(request.delivery_latitude),
                          _as_float(request.delivery_longitude)):
        raise HTTPException(403, "Buyurtma sizning hududingizdan tashqarida")

    price = Decimal(str(request.budget))
    commission = pricing_service.calculate_commission(db, price, price, driver_id=owner.id)
    is_cash = (request.payment_method or "balance") == "cash"
    is_card = request.payment_method == "card"

    owner_frozen = Decimal("0")
    if is_cash and commission > 0:
        # Наличные: деньги клиента идут владельцу в руки, а комиссию
        # платформа возьмёт с баланса владельца. Замораживаем её СЕЙЧАС:
        # иначе к завершению он успел бы вывести деньги, и брать было бы
        # не с чего. Не хватает на балансе — заказ за наличные взять нельзя.
        owner_balance = (
            db.query(Balance).filter(Balance.user_id == owner.id).with_for_update().first()
        )
        available = (
            Decimal(str(owner_balance.balance)) - Decimal(str(owner_balance.frozen_balance))
            if owner_balance is not None else Decimal("0")
        )
        if available < commission:
            db.rollback()
            raise HTTPException(
                402,
                "Naqd buyurtmani olish uchun hisobingizda komissiya miqdori "
                f"bo'lishi kerak: {int(commission):,} so'm".replace(",", " "),
            )
        owner_balance.frozen_balance = Decimal(str(owner_balance.frozen_balance)) + commission
        owner_frozen = commission

    order = Order(
        user_id=request.client_id,
        equipment_id=equipment.id,
        start_date=request.start_date,
        end_date=request.end_date,
        start_time=request.start_time,
        status="confirmed",
        total_amount=price,
        commission=commission,
        # Карта: деньги в холде на карте, на балансе ничего не заморожено
        frozen_amount=Decimal("0") if (is_cash or is_card) else price,
        delivery_latitude=request.delivery_latitude,
        delivery_longitude=request.delivery_longitude,
        delivery_address=request.delivery_address,
        payment_method="cash" if is_cash else ("card" if is_card else "balance"),
        owner_frozen=owner_frozen,
        tariff=request.tariff,
        hours=request.hours,
    )
    db.add(order)
    db.flush()

    request.status = "assigned"
    request.order_id = order.id
    if is_card:
        cp = _card_payment(db, request)
        if cp is not None:
            cp.order_id = order.id
    # Pul endi buyurtmaniki: mijoz balansidagi muzlatish o'z joyida qoladi.
    # Naqd buyurtmaning garovi esa zayavkada qoladi — buyurtma tugaganda
    # release_cash_deposit uni qaytaradi.
    if not is_cash:
        request.frozen_amount = Decimal("0")
    db.commit()
    db.refresh(order)

    # Mijozga "buyurtma tasdiqlandi" — odatdagi buyurtmadagi kabi
    notification_service.notify_order_event(db, order, "confirmed")
    # Остальным водителям — отбой звонка по этому заказу
    push_service.cancel_ring(db, "quick_request", push_service.ring_ref("quick", request.id), owner.id)
    return order
