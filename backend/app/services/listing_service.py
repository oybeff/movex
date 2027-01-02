"""
E'lonlar: kimdir yozadi, boshqasi oladi, muallif tasdiqlaydi.

E'lon IKKI TOMONLAMA va rolga bog'liq emas. Mijoz "yuk ortish uchun 3 kishi
kerak" deb yozadi; ega "ertaga ekskavator bo'sh, arzonroq" deb yozadi.
Shuning uchun bu faylda "mijoz"/"ega" emas, MUALLIF va IJROCHI deyiladi:
bitta odam bir e'londa muallif, boshqasida ijrochi bo'lishi mumkin.

Holatlar zanjiri:

    open  --(kimdir "olaman" dedi)---->  taken
    taken --(muallif tasdiqladi)------>  confirmed
    taken --(muallif rad etdi)-------->  open   (yana hammaga ko'rinadi)
    confirmed --(ish tugadi)---------->  done
    open/taken --(muallif bekor qildi)-> cancelled

PUL buyurtmalardagi bilan BIR XIL ishlaydi:

    tasdiqlash  -> muallifning balansida kelishilgan summa MUZLAYDI
    yakunlash   -> summa muallifdan yechiladi, ijrochiga ulush ayirilib o'tadi
    rad etish / bekor qilish -> faqat muzlatish olib tashlanadi

Ulush IJROCHIDAN ushlanadi — buyurtmada ham pulni oladigan tomon to'laydi.
Stavka bitta: adminkadagi commission_mode / commission_fixed / commission_percent,
buyurtmalar bilan umumiy. Ikkinchi stavka kiritilsa, ular ertami-kechmi
ajralib ketardi.

Kelishilgan summa: "olaman" yo'lida — e'lon byudjeti, taklif yo'lida —
qabul qilingan taklif narxi. U tasdiqlash paytida listings.agreed_price ga
yoziladi, chunki stavka keyin o'zgarishi mumkin.

Telefon raqami e'londa hammaga ko'rinmaydi: uni faqat muallif va TASDIQLANGAN
ijrochi ko'radi. Aks holda taxta raqamlarni yig'ish uchun ochiq manba bo'lib
qolardi.
"""
from app.core.messages import format_sum, insufficient_funds
import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import List, Optional

from fastapi import HTTPException
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, selectinload

from app.core import media
from app.core.messages import t
from app.core.account_state import assert_not_frozen
from app.core.equipment_types import is_valid_type
from app.models.listing import (
    LISTING_TTL_DAYS,
    MAX_LISTING_PHOTOS,
    MAX_OPEN_LISTINGS_PER_CLIENT,
    Listing,
    ListingMessage,
    ListingOffer,
    ListingPhoto,
    ListingReaction,
)
from app.models.balance import Balance, BalanceTransaction
from app.models.budget_reserve import BudgetReserve
from app.models.user import User
from app.services import listing_fee_service, notification_service, pricing_service

logger = logging.getLogger(__name__)

OPEN_STATUSES = ("open", "taken", "confirmed")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def expire_stale(db: Session) -> int:
    stale = (
        db.query(Listing)
        .filter(
            Listing.status == "open",
            Listing.expires_at.isnot(None),
            Listing.expires_at < _now(),
        )
        .all()
    )
    for listing in stale:
        # Byudjet joylashda muzlatilgan — muddat tugaganda uni QAYTARAMIZ,
        # aks holda pul abadiy band bo'lib qolardi. _unfreeze_listing
        # muzlatilmagan (agreed_price = None) e'lonlar uchun hech narsa
        # qilmaydi, shuning uchun eski e'lonlar ham xavfsiz.
        _unfreeze_listing(db, listing)
        listing.status = "expired"
    if stale:
        db.commit()
    return len(stale)


# ------------------------------------------------------------------ yozish

def create_listing(db: Session, client: User, data) -> Listing:
    assert_not_frozen(client)

    title = (data.title or "").strip()
    if not title:
        raise HTTPException(400, "Sarlavha bo'sh bo'lishi mumkin emas")

    equipment_type = (data.equipment_type or "").strip() or None
    if equipment_type and not is_valid_type(equipment_type):
        raise HTTPException(400, f"Texnika turi noto'g'ri: {equipment_type!r}")

    if data.needed_from and data.needed_to and data.needed_to < data.needed_from:
        raise HTTPException(400, "Tugash sanasi boshlanish sanasidan oldin bo'lmasin")

    open_count = (
        db.query(Listing)
        .filter(Listing.client_id == client.id, Listing.status.in_(("open", "taken")))
        .count()
    )
    if open_count >= MAX_OPEN_LISTINGS_PER_CLIENT:
        raise HTTPException(
            400,
            f"Ochiq e'lonlar soni {MAX_OPEN_LISTINGS_PER_CLIENT} tadan oshmasligi kerak",
        )

    photos = list(data.photos or [])
    if len(photos) > MAX_LISTING_PHOTOS:
        raise HTTPException(400, f"Rasmlar soni {MAX_LISTING_PHOTOS} tadan oshmasin")

    # Rasm manzili faqat SHU serverdan bo'lishi mumkin: ro'yxat oddiy satrlar
    # bo'lgani uchun u yerga istalgan havolani yozib yuborsa bo'lardi. Ikki
    # oqibati bor edi — begona saytdagi rasm e'londa ko'rsatilardi (uni
    # istalgan payt boshqasiga almashtirish mumkin), va manzil orqali
    # o'chirish katalogdan tashqariga chiqib ketishi mumkin edi.
    for url in photos:
        if not media.is_own_media(url):
            raise HTTPException(400, f"Rasm manzili noto'g'ri: {url[:80]!r}")

    listing = Listing(
        client_id=client.id,
        title=title[:120],
        description=(data.description or None),
        equipment_type=equipment_type,
        budget=data.budget,
        address=(data.address or None),
        latitude=data.latitude,
        longitude=data.longitude,
        needed_from=data.needed_from,
        needed_to=data.needed_to,
        # Telefon ko'rsatilmasa — profildagisi
        contact_phone=(data.contact_phone or client.phone),
        contact_telegram=(getattr(data, "contact_telegram", None) or None),
        allow_chat=bool(getattr(data, "allow_chat", True)),
        status="open",
        expires_at=_now() + timedelta(days=LISTING_TTL_DAYS),
    )
    db.add(listing)
    db.flush()

    # E'lon joylash narxi — adminkada (sukut 0 = bepul, egasining qarori
    # "elon berish bepul bo'lsin"). Byudjet joylashda muzlatilmaydi:
    # zalog faqat tasdiqlashda.
    listing_fee_service.charge(db, client, listing)

    for url in photos:
        db.add(ListingPhoto(listing_id=listing.id, url=url))

    db.commit()
    db.refresh(listing)
    return listing



# ----------------------------------------------------------------- pul
#
# Buyurtmalardagi bilan bir xil tartib. Farqi faqat shundaki, e'londa
# texnika bo'lmasligi mumkin, shuning uchun summa byudjetdan yoki qabul
# qilingan taklif narxidan olinadi.


def _language(db: Session, user_id: int) -> Optional[str]:
    user = db.query(User).filter(User.id == user_id).first()
    return user.language if user else None


def _lock_balance(db: Session, user_id: int) -> Balance:
    """Balansni QATOR BLOKI bilan oladi — bo'lmasa yaratadi.

    Blok shart: muallif ikki e'lonni bir vaqtda tasdiqlasa, bloksiz ikkalasi
    ham bitta pulni muzlatib qo'yardi.
    """
    balance = (
        db.query(Balance).filter(Balance.user_id == user_id).with_for_update().first()
    )
    if balance is None:
        balance = Balance(user_id=user_id, balance=Decimal("0"), frozen_balance=Decimal("0"))
        db.add(balance)
        db.flush()
        balance = (
            db.query(Balance).filter(Balance.user_id == user_id).with_for_update().one()
        )
    return balance


def _reserve_for_listing(db: Session, listing: Listing, amount) -> None:
    """
    Muallifning balansida summani muzlatadi va uni `agreed_price` ga yozadi.

    `agreed_price` — "shu e'lon uchun hozir muzlatilgan summa". E'lon
    joylanganda u byudjetga teng, taklif tanlanganda esa taklif narxiga
    o'zgaradi (`_adjust_reservation`). Yakunlashda shu summa balansdan
    yechiladi, bekor/muddat tugashida qaytariladi.

    Pul yetmasa — 400. Komissiya BU YERDA hisoblanmaydi: u faqat tasdiqlash
    paytida yoziladi (adminkada stavka keyin o'zgarsa, e'lon eski shart
    bo'yicha yopilishi kerak).
    """
    if amount is None or Decimal(str(amount)) <= 0:
        raise HTTPException(
            400,
            "E'londa byudjet ko'rsatilmagan. Ijrochi narx taklif qilsin, "
            "keyin taklifni tanlang",
        )

    amount = Decimal(str(amount))
    balance = _lock_balance(db, listing.client_id)
    available = Decimal(str(balance.balance)) - Decimal(str(balance.frozen_balance))
    if available < amount:
        raise HTTPException(
            400,
            insufficient_funds(db, listing.client_id, available, amount),
        )

    balance.frozen_balance = Decimal(str(balance.frozen_balance)) + amount
    listing.agreed_price = amount


def _adjust_reservation(db: Session, listing: Listing, new_amount) -> None:
    """
    Muzlatilgan summani `new_amount` ga keltiradi (taklif tanlanganda).

    E'lon joylanganda byudjet muzlatilgan bo'ladi, lekin qabul qilingan
    taklif narxi byudjetdan farq qilishi mumkin — ana o'sha farqni tuzatadi.
    Byudjetsiz e'londa muzlatilgan summa yo'q edi, shuning uchun to'liq
    narx muzlatiladi. Yetishmasa — 400.
    """
    new_amount = Decimal(str(new_amount))
    if new_amount <= 0:
        raise HTTPException(400, "Taklif narxi noto'g'ri")

    already = Decimal(str(listing.agreed_price or 0))
    delta = new_amount - already
    balance = _lock_balance(db, listing.client_id)

    if delta > 0:
        available = Decimal(str(balance.balance)) - Decimal(str(balance.frozen_balance))
        if available < delta:
            raise HTTPException(
                400,
                insufficient_funds(db, listing.client_id, available, delta),
            )

    new_frozen = Decimal(str(balance.frozen_balance)) + delta
    balance.frozen_balance = new_frozen if new_frozen > 0 else Decimal("0")
    listing.agreed_price = new_amount


def _fix_commission(db: Session, listing: Listing) -> None:
    """
    Ulushni tasdiqlash paytida hisoblab yozadi.

    Alohida: muzlatish e'lon joylanganda bo'ladi, ulush esa faqat
    tasdiqlashda — keyin adminkada stavka o'zgarsa, bu e'lon o'zgarmaydi.
    """
    amount = Decimal(str(listing.agreed_price or 0))
    listing.commission = pricing_service.calculate_commission(db, amount, amount, driver_id=listing.taken_by)


LISTING_DEPOSIT_AMOUNT = Decimal("100000")


def _frozen_for(listing: Listing) -> Decimal:
    """
    Сколько заморожено под ЭТО объявление.

    Сейчас — залог `deposit_amount` (ставится при подтверждении). Старые
    объявления, подтверждённые до залоговой схемы, замораживали бюджет
    (`agreed_price`) уже при размещении — для них прежнее правило. Нет ни
    того, ни другого — не заморожено ничего, и снимать нечего.
    """
    if listing.deposit_amount is not None:
        return Decimal(str(listing.deposit_amount))
    if listing.agreed_price is not None:
        return Decimal(str(listing.agreed_price))
    return Decimal("0")


def _release_deposit(db: Session, listing: Listing) -> None:
    """Снимает заморозку под объявление (если была). Суммы не трогает."""
    amount = _frozen_for(listing)
    if amount > 0:
        balance = _lock_balance(db, listing.client_id)
        current = Decimal(str(balance.frozen_balance))
        balance.frozen_balance = current - amount if current >= amount else Decimal("0")
    listing.deposit_amount = None


def _unfreeze_listing(db: Session, listing: Listing) -> None:
    """Muzlatilgan kafolat garovini muallifga qaytaradi (faqat bor bo'lsa)."""
    _release_deposit(db, listing)
    listing.agreed_price = None
    listing.commission = None


def _settle_listing(db: Session, listing: Listing) -> None:
    """
    Ish yakunlandi.
    Mijozning 100 000 so'm garovi yechiladi (unfreeze).
    Platforma komissiyasi bo'lsa, ijrochining (haydovchining) balansidan yechiladi.
    """
    if not listing.taken_by:
        return

    # Комиссию читать ДО снятия: _unfreeze_listing обнуляет её, и раньше
    # платформа не получала с объявлений ничего. Сумма и ставка остаются
    # в объявлении — это история.
    commission = Decimal(str(listing.commission or 0))
    _release_deposit(db, listing)

    if commission > 0:
        taker_balance = _lock_balance(db, listing.taken_by)
        if taker_balance.balance >= commission:
            taker_balance.balance = Decimal(str(taker_balance.balance)) - commission
            db.add(BalanceTransaction(
                user_id=listing.taken_by,
                amount=commission,
                type="payment",
                status="completed",
                description=t("tx.listing_commission", _language(db, listing.taken_by),
                              listing_id=listing.id, title=listing.title),
            ))
            db.add(BudgetReserve(
                listing_id=listing.id,
                amount=commission,
                description=t("tx.listing_commission", None,
                              listing_id=listing.id, title=listing.title),
            ))

def take_listing(db: Session, listing_id: int, taker: User) -> Listing:
    """
    E'lonni olish. Rol muhim emas — mijoz ham, ega ham javob bera oladi.

    Qator BLOKLANADI: ikki kishi bir vaqtda "olaman" bosishi mumkin, va
    blokirovkasiz ikkalasi ham muvaffaqiyat javobini olardi.
    """
    assert_not_frozen(taker)

    # Haydovchi balansi faol (aktiv) bo'lishi shart
    taker_balance = _lock_balance(db, taker.id)
    if Decimal(str(taker_balance.balance)) <= Decimal("0"):
        raise HTTPException(
            400,
            "E'lonni qabul qilish uchun balansingiz faol (kamida 1 so'm) bo'lishi kerak. Iltimos, hisobingizni to'ldiring."
            if taker.language != "ru" else
            "Для принятия объявления ваш баланс должен быть активным. Пожалуйста, пополните баланс.",
        )

    listing = (
        db.query(Listing).filter(Listing.id == listing_id).with_for_update().first()
    )
    if listing is None:
        raise HTTPException(404, "E'lon topilmadi")
    if listing.client_id == taker.id:
        raise HTTPException(400, "O'z e'loningizni ola olmaysiz")
    if listing.status != "open":
        raise HTTPException(400, "E'lon allaqachon olingan yoki yopilgan")

    listing.status = "taken"
    listing.taken_by = taker.id
    listing.taken_at = _now()
    db.commit()
    db.refresh(listing)

    notification_service.create_localized(
        db, listing.client_id, "listing_taken",
        "listing_taken.title", "listing_taken.body",
        None, listing.equipment_type, None,
        title=listing.title, who=taker.full_name,
    )
    return listing


def confirm_listing(db: Session, listing_id: int, client: User) -> Listing:
    """Mijoz egasini tasdiqlaydi — shundan keyin ikkalasi telefonni ko'radi."""
    assert_not_frozen(client)

    listing = db.query(Listing).filter(Listing.id == listing_id).first()
    if listing is None:
        raise HTTPException(404, "E'lon topilmadi")
    if listing.client_id != client.id:
        raise HTTPException(403, "Bu e'lon sizniki emas")
    if listing.status != "taken":
        raise HTTPException(400, "Tasdiqlash uchun avval kimdir e'lonni olishi kerak")

    # Mijoz haydovchi taklifini qabul qilishi uchun balansida kamida 100 000 so'm bo'lsin
    MIN_CLIENT_BALANCE_TO_ACCEPT = Decimal("100000")
    client_balance = _lock_balance(db, client.id)
    available = Decimal(str(client_balance.balance)) - Decimal(str(client_balance.frozen_balance))
    if available < MIN_CLIENT_BALANCE_TO_ACCEPT:
        raise HTTPException(
            400,
            f"Haydovchi taklifini qabul qilish uchun balansingizda kamida 100 000 so'm bo'lishi kerak. Mavjud: {format_sum(available)} so'm."
            if client.language != "ru" else
            f"Для принятия предложения на вашем балансе должно быть не менее 100 000 сум. Доступно: {format_sum(available)} сум.",
        )

    listing.agreed_price = listing.budget or Decimal("0")
    _fix_commission(db, listing)

    # 100 000 so'm kafolat sifatida muzlatiladi
    deposit = min(available, MIN_CLIENT_BALANCE_TO_ACCEPT)
    client_balance.frozen_balance = Decimal(str(client_balance.frozen_balance)) + deposit
    listing.deposit_amount = deposit

    listing.status = "confirmed"
    listing.confirmed_at = _now()
    db.commit()
    db.refresh(listing)

    if listing.taken_by:
        notification_service.create_localized(
            db, listing.taken_by, "listing_confirmed",
            "listing_confirmed.title", "listing_confirmed.body",
            None, listing.equipment_type, None,
            title=listing.title,
        )
    return listing


def reject_taker(db: Session, listing_id: int, client: User) -> Listing:
    """Mijozga ega yoqmadi — e'lon yana ochiq bo'ladi."""
    assert_not_frozen(client)

    listing = db.query(Listing).filter(Listing.id == listing_id).first()
    if listing is None:
        raise HTTPException(404, "E'lon topilmadi")
    if listing.client_id != client.id:
        raise HTTPException(403, "Bu e'lon sizniki emas")
    if listing.status != "taken":
        raise HTTPException(400, "E'lon hozir olinmagan")

    rejected_owner = listing.taken_by
    # Pul MUZLATILGANICHA qoladi: e'lon yana ochiq bo'ladi va byudjet o'sha
    # e'lon uchun band turishi kerak — boshqa ijrochi olishi mumkin. Ilgari
    # bu yerda muzlatish olib tashlanardi, chunki pul faqat tasdiqlashda
    # muzlatilardi; endi u joylashdayoq muzlatiladi.
    listing.status = "open"
    listing.taken_by = None
    listing.taken_at = None
    db.commit()
    db.refresh(listing)

    if rejected_owner:
        notification_service.create_localized(
            db, rejected_owner, "listing_cancelled",
            "listing_rejected.title", "listing_rejected.body",
            None, listing.equipment_type, None,
            title=listing.title,
        )
    return listing


def finish_listing(db: Session, listing_id: int, user: User) -> Listing:
    """Ish yakunlandi. Ikkala tomon ham belgilay oladi."""
    listing = db.query(Listing).filter(Listing.id == listing_id).first()
    if listing is None:
        raise HTTPException(404, "E'lon topilmadi")
    if user.id not in (listing.client_id, listing.taken_by) and user.role != "admin":
        raise HTTPException(403, "Bu e'longa ruxsat yo'q")
    if listing.status != "confirmed":
        raise HTTPException(400, "Faqat tasdiqlangan e'lonni yakunlash mumkin")

    _settle_listing(db, listing)

    listing.status = "done"
    listing.finished_at = _now()
    db.commit()
    db.refresh(listing)

    other = listing.taken_by if user.id == listing.client_id else listing.client_id
    if other:
        notification_service.create_localized(
            db, other, "listing_done",
            "listing_done.title", "listing_done.body",
            None, listing.equipment_type, None,
            title=listing.title,
        )
    return listing


def cancel_listing(db: Session, listing_id: int, user: User) -> Listing:
    listing = db.query(Listing).filter(Listing.id == listing_id).first()
    if listing is None:
        raise HTTPException(404, "E'lon topilmadi")
    if listing.client_id != user.id and user.role != "admin":
        raise HTTPException(403, "Bu e'lon sizniki emas")
    if listing.status in ("done", "cancelled"):
        raise HTTPException(400, "E'lon allaqachon yopilgan")

    taker = listing.taken_by
    # Bekor qilishda pul MUALLIFDA qoladi — faqat muzlatish olib tashlanadi.
    _unfreeze_listing(db, listing)
    listing.status = "cancelled"
    db.commit()
    db.refresh(listing)

    if taker:
        notification_service.create_localized(
            db, taker, "listing_cancelled",
            "listing_cancelled.title", "listing_cancelled.body",
            None, listing.equipment_type, None,
            title=listing.title,
        )
    return listing


# ------------------------------------------------------- takliflar (narx)

def make_offer(db: Session, listing_id: int, user: User, price, comment=None) -> ListingOffer:
    """
    O'z narxini aytish.

    "Olaman" dan farqi: u muallifning byudjetiga rozilik bildiradi, taklif
    esa boshqa summani taklif qiladi. Muallif kelganlardan birini tanlaydi.

    Faqat OCHIQ e'longa taklif berish mumkin. Kimdir e'lonni olib bo'lgan
    bo'lsa, muallif avval u bilan ish ko'rsin: aks holda "olingan" e'londa
    parallel savdo ketardi va muallif ikki tomonga va'da bergan bo'lardi.
    """
    assert_not_frozen(user)

    # Haydovchi balansi faol (aktiv) bo'lishi shart
    driver_balance = _lock_balance(db, user.id)
    if Decimal(str(driver_balance.balance)) <= Decimal("0"):
        raise HTTPException(
            400,
            "Taklif yuborish uchun balansingiz faol (kamida 1 so'm) bo'lishi kerak. Iltimos, hisobingizni to'ldiring."
            if user.language != "ru" else
            "Для отправки предложения ваш баланс должен быть активным. Пожалуйста, пополните баланс.",
        )

    listing = db.query(Listing).filter(Listing.id == listing_id).first()
    if listing is None:
        raise HTTPException(404, "E'lon topilmadi")
    if listing.client_id == user.id:
        raise HTTPException(400, "O'z e'loningizga taklif bera olmaysiz")
    if listing.status != "open":
        raise HTTPException(400, "E'lon ochiq emas")

    try:
        amount = Decimal(str(price)).quantize(Decimal("0.01"))
    except (ArithmeticError, TypeError, ValueError):
        raise HTTPException(400, "Narx noto'g'ri")
    if amount <= 0:
        raise HTTPException(400, "Narx noldan katta bo'lishi kerak")

    # Bir odamdan bitta taklif. Fikrini o'zgartirsa — o'sha qator
    # yangilanadi, aks holda bitta odam ro'yxatni to'ldirib tashlardi.
    offer = (
        db.query(ListingOffer)
        .filter(ListingOffer.listing_id == listing_id, ListingOffer.user_id == user.id)
        .first()
    )
    if offer is None:
        offer = ListingOffer(listing_id=listing_id, user_id=user.id)
        db.add(offer)

    offer.price = amount
    offer.comment = (comment or None)
    offer.status = "pending"

    db.commit()
    db.refresh(offer)

    notification_service.create_localized(
        db, listing.client_id, "listing_offer",
        "listing_offer.title", "listing_offer.body",
        None, listing.equipment_type, None,
        title=listing.title, who=user.full_name, price=f"{int(amount):,}".replace(",", " "),
    )
    return offer


def withdraw_offer(db: Session, listing_id: int, user: User) -> None:
    """Ijrochi taklifini qaytarib oladi."""
    offer = (
        db.query(ListingOffer)
        .filter(ListingOffer.listing_id == listing_id, ListingOffer.user_id == user.id)
        .first()
    )
    if offer is None:
        raise HTTPException(404, "Taklif topilmadi")
    if offer.status == "accepted":
        raise HTTPException(400, "Qabul qilingan taklifni qaytarib bo'lmaydi")

    db.delete(offer)
    db.commit()


def accept_offer(db: Session, listing_id: int, offer_id: int, author: User) -> Listing:
    """
    Muallif taklifni tanladi.

    Natija "olaman"dagi bilan bir xil: e'lon TASDIQLANGAN holatga o'tadi va
    ikkala tomon telefonni ko'radi. Oraliq "taken" holati kerak emas —
    tanlashning o'zi muallifning tasdig'i.

    Qator BLOKLANADI: muallif ikki taklifni bir vaqtda bosib yuborishi
    mumkin, blokirovkasiz ikkalasi ham "qabul qilindi" javobini olardi.
    """
    assert_not_frozen(author)

    listing = (
        db.query(Listing).filter(Listing.id == listing_id).with_for_update().first()
    )
    if listing is None:
        raise HTTPException(404, "E'lon topilmadi")
    if listing.client_id != author.id:
        raise HTTPException(403, "Bu e'lon sizniki emas")
    if listing.status != "open":
        raise HTTPException(400, "E'lon ochiq emas")

    offer = (
        db.query(ListingOffer)
        .filter(ListingOffer.id == offer_id, ListingOffer.listing_id == listing_id)
        .first()
    )
    if offer is None:
        raise HTTPException(404, "Taklif topilmadi")
    if offer.status != "pending":
        raise HTTPException(400, "Taklif allaqachon ko'rib chiqilgan")

    # Mijoz haydovchi taklifini qabul qilishi uchun balansida kamida 100 000 so'm bo'lsin
    MIN_CLIENT_BALANCE_TO_ACCEPT = Decimal("100000")
    client_balance = _lock_balance(db, author.id)
    available = Decimal(str(client_balance.balance)) - Decimal(str(client_balance.frozen_balance))
    if available < MIN_CLIENT_BALANCE_TO_ACCEPT:
        raise HTTPException(
            400,
            f"Haydovchi taklifini qabul qilish uchun balansingizda kamida 100 000 so'm bo'lishi kerak. Mavjud: {format_sum(available)} so'm."
            if author.language != "ru" else
            f"Для принятия предложения на вашем балансе должно быть не менее 100 000 сум. Доступно: {format_sum(available)} сум.",
        )

    offer.status = "accepted"

    # Qolganlari rad etilgan deb belgilanadi — ijrochilar javobni kutib
    # o'tirmasin.
    (
        db.query(ListingOffer)
        .filter(
            ListingOffer.listing_id == listing_id,
            ListingOffer.id != offer.id,
            ListingOffer.status == "pending",
        )
        .update({ListingOffer.status: "declined"}, synchronize_session=False)
    )

    listing.taken_by = offer.user_id
    listing.agreed_price = offer.price
    _fix_commission(db, listing)

    # 100 000 so'm kafolat sifatida muzlatiladi
    deposit = min(available, MIN_CLIENT_BALANCE_TO_ACCEPT)
    client_balance.frozen_balance = Decimal(str(client_balance.frozen_balance)) + deposit
    listing.deposit_amount = deposit

    listing.status = "confirmed"
    listing.taken_at = _now()
    listing.confirmed_at = _now()

    db.commit()
    db.refresh(listing)

    notification_service.create_localized(
        db, offer.user_id, "listing_confirmed",
        "listing_offer_accepted.title", "listing_offer_accepted.body",
        None, listing.equipment_type, None,
        title=listing.title,
    )
    return listing


def list_offers(db: Session, listing_id: int, viewer: User) -> List[ListingOffer]:
    """
    Takliflar ro'yxati.

    Hammasini faqat MUALLIF (va admin) ko'radi: aks holda ijrochilar
    bir-birining narxini ko'rib, bir-birini arzonlatishga tushardi.
    Ijrochiga faqat o'zinikisi qaytadi.
    """
    listing = db.query(Listing).filter(Listing.id == listing_id).first()
    if listing is None:
        raise HTTPException(404, "E'lon topilmadi")

    query = db.query(ListingOffer).filter(ListingOffer.listing_id == listing_id)
    if viewer.role != "admin" and viewer.id != listing.client_id:
        query = query.filter(ListingOffer.user_id == viewer.id)

    return query.order_by(ListingOffer.price.asc(), ListingOffer.created_at.asc()).all()


# --------------------------------------------- yoqtirish va saqlash

def set_reaction(db: Session, listing_id: int, user: User, kind: str, on: bool) -> None:
    """Yoqtirish yoki saqlashni qo'yish/olib tashlash."""
    if kind not in (ListingReaction.LIKE, ListingReaction.SAVE):
        raise HTTPException(400, f"Noma'lum turi: {kind!r}")

    listing = db.query(Listing).filter(Listing.id == listing_id).first()
    if listing is None:
        raise HTTPException(404, "E'lon topilmadi")

    existing = (
        db.query(ListingReaction)
        .filter(
            ListingReaction.listing_id == listing_id,
            ListingReaction.user_id == user.id,
            ListingReaction.kind == kind,
        )
        .first()
    )

    if on and existing is None:
        db.add(ListingReaction(listing_id=listing_id, user_id=user.id, kind=kind))
    elif not on and existing is not None:
        db.delete(existing)
    else:
        return  # allaqachon shu holatda — bekorga yozmaymiz

    db.commit()


def reaction_counts(db: Session, listing_ids: List[int]) -> dict:
    """
    {listing_id: {"likes": n, "saves": n, "offers": n}} — BITTA so'rovda.

    Har bir e'lon uchun alohida sanash 20 ta kartochkada 60 ta so'rov
    berardi. Shuning uchun sahifadagi hamma id bo'yicha guruhlab olinadi.
    """
    result = {i: {"likes": 0, "saves": 0, "offers": 0} for i in listing_ids}
    if not listing_ids:
        return result

    rows = (
        db.query(
            ListingReaction.listing_id,
            ListingReaction.kind,
            func.count(ListingReaction.id),
        )
        .filter(ListingReaction.listing_id.in_(listing_ids))
        .group_by(ListingReaction.listing_id, ListingReaction.kind)
        .all()
    )
    for listing_id, kind, count in rows:
        key = "likes" if kind == ListingReaction.LIKE else "saves"
        result[listing_id][key] = count

    offer_rows = (
        db.query(ListingOffer.listing_id, func.count(ListingOffer.id))
        .filter(
            ListingOffer.listing_id.in_(listing_ids),
            ListingOffer.status.in_(("pending", "accepted")),
        )
        .group_by(ListingOffer.listing_id)
        .all()
    )
    for listing_id, count in offer_rows:
        result[listing_id]["offers"] = count

    return result


def viewer_marks(db: Session, user_id: int, listing_ids: List[int]) -> dict:
    """{listing_id: {"liked": bool, "saved": bool, "offered": bool}} — ko'ruvchi uchun."""
    marks = {
        i: {"liked": False, "saved": False, "offered": False} for i in listing_ids
    }
    if not listing_ids:
        return marks

    for listing_id, kind in (
        db.query(ListingReaction.listing_id, ListingReaction.kind)
        .filter(
            ListingReaction.listing_id.in_(listing_ids),
            ListingReaction.user_id == user_id,
        )
        .all()
    ):
        marks[listing_id]["liked" if kind == ListingReaction.LIKE else "saved"] = True

    for (listing_id,) in (
        db.query(ListingOffer.listing_id)
        .filter(
            ListingOffer.listing_id.in_(listing_ids),
            ListingOffer.user_id == user_id,
            ListingOffer.status.in_(("pending", "accepted")),
        )
        .all()
    ):
        marks[listing_id]["offered"] = True

    return marks


def list_saved(db: Session, user: User, skip: int = 0, limit: int = 50) -> List[Listing]:
    """Saqlanganlar — ijrochi keyin qaytib kelishi uchun."""
    expire_stale(db)
    return (
        _with_photos(db.query(Listing))
        .join(ListingReaction, ListingReaction.listing_id == Listing.id)
        .filter(
            ListingReaction.user_id == user.id,
            ListingReaction.kind == ListingReaction.SAVE,
        )
        .order_by(ListingReaction.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


# ------------------------------------------------------------------ o'qish

def _with_photos(query):
    return query.options(selectinload(Listing.photos))


def list_feed(
    db: Session,
    viewer: User,
    equipment_type: Optional[str] = None,
    skip: int = 0,
    limit: int = 50,
) -> List[Listing]:
    """
    Taxta: begona ochiq e'lonlar va ko'ruvchi olgan, hali TUGAMAGAN e'lonlar.

    Rolga bog'liq emas — mijoz ham, ega ham bir xil taxtani ko'radi va
    bir-birining e'loniga javob bera oladi.

    O'z e'lonlari taxtaga tushmaydi — ularni "Mening e'lonlarim" da ko'radi.

    Tugagan va bekor qilinganlar ham chiqmaydi. Avval "u olgan hamma e'lon"
    qaytardi va taxta bajarilgan ishlar bilan to'lib borardi: brauzerda
    tekshirganda ekranning yuqorisi butunlay "Yakunlangan" kartochkalar edi,
    yangi e'lonni ko'rish uchun pastga aylantirish kerak bo'lardi.
    """
    expire_stale(db)

    # Taxtada — faqat begonalarning OCHIQ e'lonlari.
    #
    # Ilgari bu yerga o'zi olgan e'lonlar ham tushardi, va ijrochining javob
    # bergan ishlari begonalarning e'lonlari orasida yo'qolib ketardi: ularni
    # ro'yxat bo'lib ko'radigan joy umuman yo'q edi. Endi ular "Mening"
    # ichida, shuning uchun taxtadan olib tashlandi — aks holda ikki joyda
    # takrorlanardi.
    query = _with_photos(db.query(Listing)).filter(
        Listing.status == "open",
        Listing.client_id != viewer.id,
    )
    if equipment_type:
        query = query.filter(Listing.equipment_type == equipment_type)

    return (
        query.order_by(Listing.created_at.desc()).offset(skip).limit(limit).all()
    )


def list_mine(db: Session, user: User, skip: int = 0, limit: int = 50) -> List[Listing]:
    """
    "Mening" — odamning O'Z ishlari: joylashtirgani ham, javob bergani ham.

    E'lon ikki tomonlama, shuning uchun bitta odam bir e'londa muallif,
    boshqasida ijrochi bo'ladi. Ilgari bu yerda faqat muallifligi qaytardi,
    va javob berganini ro'yxat bo'lib ko'rish mumkin emas edi.
    """
    expire_stale(db)
    return (
        _with_photos(db.query(Listing))
        .filter(or_(Listing.client_id == user.id, Listing.taken_by == user.id))
        .order_by(Listing.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


def get_listing(db: Session, listing_id: int, viewer: User) -> Listing:
    listing = (
        _with_photos(db.query(Listing)).filter(Listing.id == listing_id).first()
    )
    if listing is None:
        raise HTTPException(404, "E'lon topilmadi")

    # Ko'rishlar soni — faqat begona odam ochganda va faqat ochiq e'londa
    if listing.client_id != viewer.id and listing.status in OPEN_STATUSES:
        listing.views_count = (listing.views_count or 0) + 1
        db.commit()
        db.refresh(listing)

    return listing


def can_see_phone(listing: Listing, viewer: User) -> bool:
    """
    Telefon faqat ishtirokchilarga ko'rinadi.

    Aks holda taxta telefon raqamlarini yig'ish uchun ochiq manba bo'lib
    qolardi: ro'yxatdan o'tib, hamma e'lonni ochib chiqish yetarli.
    """
    if viewer.role == "admin":
        return True
    if viewer.id == listing.client_id:
        return True
    # DIQQAT: "taken" holati ro'yxatda YO'Q.
    #
    # Egasi e'lonni olgani — bu hali kelishuv emas, mijoz uni tasdiqlashi
    # kerak. Agar telefon "olaman" bosilishi bilanoq ochilsa, tasdiqlashning
    # ma'nosi qolmaydi: raqamni olish uchun tugmani bosish yetarli bo'lardi.
    return listing.taken_by == viewer.id and listing.status in ("confirmed", "done")


def send_listing_message(
    db: Session,
    listing_id: int,
    sender: User,
    text: str,
    receiver_id: Optional[int] = None,
) -> ListingMessage:
    """E'lon ichida xabar yuborish."""
    assert_not_frozen(sender)

    listing = db.query(Listing).filter(Listing.id == listing_id).first()
    if not listing:
        raise HTTPException(404, "E'lon topilmadi")
    if not listing.allow_chat:
        raise HTTPException(400, "Bu e'londa chat o'chirilgan")

    content = text.strip()
    if not content:
        raise HTTPException(400, "Xabar matni bo'sh bo'lishi mumkin emas")

    if sender.id == listing.client_id:
        rec_id = receiver_id or listing.taken_by
        if not rec_id:
            last_msg = (
                db.query(ListingMessage)
                .filter(
                    ListingMessage.listing_id == listing_id,
                    ListingMessage.receiver_id == sender.id,
                )
                .order_by(ListingMessage.id.desc())
                .first()
            )
            if last_msg:
                rec_id = last_msg.sender_id
            else:
                raise HTTPException(400, "Qabul qiluvchi ko'rsatilmadi")
    else:
        rec_id = listing.client_id

    msg = ListingMessage(
        listing_id=listing_id,
        sender_id=sender.id,
        receiver_id=rec_id,
        message_text=content[:2000],
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)

    notification_service.create_localized(
        db,
        rec_id,
        "system",
        "chat.new_message_title",
        "chat.new_message_body",
        None,
        listing.equipment_type,
        None,
        title=listing.title,
        who=sender.full_name,
    )
    return msg


def get_listing_messages(
    db: Session, listing_id: int, user: User
) -> List[ListingMessage]:
    """E'lon ichidagi xabarlar ro'yxati."""
    listing = db.query(Listing).filter(Listing.id == listing_id).first()
    if not listing:
        raise HTTPException(404, "E'lon topilmadi")

    if user.role != "admin" and user.id != listing.client_id:
        # Foydalanuvchi faqat o'zi qatnashgan xabarlarni ko'radi
        return (
            db.query(ListingMessage)
            .filter(
                ListingMessage.listing_id == listing_id,
                (ListingMessage.sender_id == user.id)
                | (ListingMessage.receiver_id == user.id),
            )
            .order_by(ListingMessage.created_at.asc())
            .all()
        )

    return (
        db.query(ListingMessage)
        .filter(ListingMessage.listing_id == listing_id)
        .order_by(ListingMessage.created_at.asc())
        .all()
    )

