"""
Serverda yoziladigan matnlarning tarjimasi.

Nega bu kerak. Xabarnoma sarlavhasi va matni serverda yoziladi va bazada
tayyor satr bo'lib yotadi. Ilova ularni shundayligicha ko'rsatadi, ya'ni
ruscha interfeysda o'zbekcha matn chiqadi.

Ilovada sarlavhani qayta yig'ish mumkin (notification_model.displayTitle
shuni qiladi), lekin PUSH uchun bu ishlamaydi: push matnini server yozadi
va telefon ekranida u o'zgarmaydi. Shuning uchun til serverga ham kerak.

Foydalanuvchining tili users.language da saqlanadi. Ilova uni til
almashtirilganda yuboradi (PUT /users/me). Til noma'lum bo'lsa —
o'zbekcha, chunki ilovada sukut bo'yicha o'sha.
"""
from typing import Dict, Optional

DEFAULT_LANGUAGE = "uz"
SUPPORTED_LANGUAGES = ("uz", "ru")

#: kalit -> {til: shablon}. Shablonda {} o'rniga format() argumentlari.
MESSAGES: Dict[str, Dict[str, str]] = {
    # --- hisobni o'chirish (account_deletion_service) ---
    "account_delete.has_money": {
        "uz": "Balansingizda pul bor — avval uni kartaga yechib oling.",
        "ru": "На балансе есть деньги — сначала выведите их на карту.",
    },
    "account_delete.frozen": {
        "uz": "Muzlatilgan summa bor (buyurtma yoki pul yechish arizasi) — u yakunlanishini kuting.",
        "ru": "Есть замороженная сумма (заказ или заявка на вывод) — дождитесь её завершения.",
    },
    "account_delete.active_deals": {
        "uz": "Tugallanmagan buyurtma yoki e'lon bor — avval uni yakunlang yoki bekor qiling.",
        "ru": "Есть незавершённый заказ или объявление — сначала завершите или отмените его.",
    },
    "account_delete.admin": {
        "uz": "Administrator hisobini ilovadan o'chirib bo'lmaydi.",
        "ru": "Аккаунт администратора нельзя удалить из приложения.",
    },
    "account_delete.deleted_name": {
        "uz": "O'chirilgan foydalanuvchi",
        "ru": "Удалённый пользователь",
    },
    "account_delete.blocked_reason": {
        "uz": "Hisob o'chirilgan.",
        "ru": "Аккаунт удалён.",
    },
    "account_delete.done": {
        "uz": "Hisob o'chirildi.",
        "ru": "Аккаунт удалён.",
    },
    # --- buyurtmalar: sarlavha ---
    "order_created.title": {
        "uz": "Yangi buyurtma: {what}",
        "ru": "Новый заказ: {what}",
    },
    "order_confirmed.title": {
        "uz": "Buyurtma tasdiqlandi: {what}",
        "ru": "Заказ подтверждён: {what}",
    },
    "order_rejected.title": {
        "uz": "Buyurtma rad etildi: {what}",
        "ru": "Заказ отклонён: {what}",
    },
    "order_cancelled.title": {
        "uz": "Buyurtma bekor qilindi: {what}",
        "ru": "Заказ отменён: {what}",
    },
    "order_completed.title": {
        "uz": "Buyurtma yakunlandi: {what}",
        "ru": "Заказ завершён: {what}",
    },
    # --- buyurtma bosqichlari (maket M5, B2–B4) ---
    "order_departed.title": {
        "uz": "Texnika yo'lda: {what}",
        "ru": "Техника в пути: {what}",
    },
    "order_departed.body": {
        "uz": "{owner} yo'lga chiqdi. Xaritada kuzating.",
        "ru": "{owner} выехал. Следите на карте.",
    },
    "driver_approved.title": {
        "uz": "Hujjatlaringiz tasdiqlandi",
        "ru": "Документы одобрены",
    },
    "driver_approved.body": {
        "uz": "Endi ishga chiqib, buyurtmalar olishingiz mumkin.",
        "ru": "Можно выходить на линию и брать заказы.",
    },
    "driver_document_rejected.title": {
        "uz": "Hujjatni qayta yuklang: {doc}",
        "ru": "Загрузите документ заново: {doc}",
    },
    "driver_document_rejected.body": {
        "uz": "Sabab: {reason}",
        "ru": "Причина: {reason}",
    },
    # Напоминание через сутки и через три дня (doc_reminder_service)
    "driver_docs_reminder.title": {
        "uz": "Hujjatlaringizni yuklang",
        "ru": "Загрузите документы",
    },
    "driver_docs_reminder.none": {
        "uz": "Buyurtma olish uchun ID-karta, guvohnoma, texpasport va mashina suratini yuklang.",
        "ru": "Чтобы получать заказы, загрузите ID-карту, права, техпаспорт и фото машины.",
    },
    "driver_docs_reminder.partial": {
        "uz": "Yana {left} ta surat qoldi ({total} tadan). Yuklang — tekshiruvdan so'ng buyurtma olasiz.",
        "ru": "Осталось загрузить фото: {left} из {total}. После проверки вы сможете брать заказы.",
    },
    "driver_doc.passport": {"uz": "Pasport", "ru": "Паспорт"},
    "driver_doc.driver_license": {"uz": "Haydovchilik guvohnomasi", "ru": "Водительское удостоверение"},
    "driver_doc.tech_passport": {"uz": "Texnika texpasporti", "ru": "Техпаспорт"},
    "driver_doc.equipment_photo": {"uz": "Texnika surati", "ru": "Фото техники"},
    "driver_doc.insurance": {"uz": "Sug'urta polisi", "ru": "Страховой полис"},
    "order_arrived.title": {
        "uz": "Texnika yetib keldi: {what}",
        "ru": "Техника на месте: {what}",
    },
    "order_arrived.body": {
        "uz": "{owner} manzilda kutmoqda. 10 daqiqa bepul kutish.",
        "ru": "{owner} ждёт на месте. 10 минут ожидания бесплатно.",
    },
    "order_started.title": {
        "uz": "Ish boshlandi: {what}",
        "ru": "Работа началась: {what}",
    },
    "order_started.body": {
        "uz": "Buyurtma #{order_id} — vaqt hisoblanmoqda",
        "ru": "Заказ #{order_id} — время пошло",
    },
    "order_finished.title": {
        "uz": "Ish yakunlandi — tasdiqlang",
        "ru": "Работа закончена — подтвердите",
    },
    "order_finished.body": {
        "uz": "{owner} ishni yakunladi. 10 daqiqada javob bermasangiz, avtomatik tasdiqlanadi.",
        "ru": "{owner} закончил работу. Без ответа за 10 минут заказ подтвердится сам.",
    },
    "order_delayed.title": {
        "uz": "Texnika kechikmoqda",
        "ru": "Техника задерживается",
    },
    "order_delayed.body": {
        "uz": "{owner} taxminan {minutes} daqiqaga kechikadi",
        "ru": "{owner} задержится примерно на {minutes} мин",
    },
    "order_extend_requested.title": {
        "uz": "Ish vaqtini uzaytirish so'rovi",
        "ru": "Запрос на продление",
    },
    "order_extend_requested.body": {
        "uz": "Mijoz yana {hours} soat so'radi — buyurtma #{order_id}",
        "ru": "Клиент просит ещё {hours} ч — заказ #{order_id}",
    },
    "order_extend_approved.title": {
        "uz": "Uzaytirish tasdiqlandi",
        "ru": "Продление подтверждено",
    },
    "order_extend_approved.body": {
        "uz": "Ish vaqti {hours} soatga uzaytirildi",
        "ru": "Время работы продлено на {hours} ч",
    },
    "order_extend_declined.title": {
        "uz": "Uzaytirish rad etildi",
        "ru": "Продление отклонено",
    },
    "order_extend_declined.body": {
        "uz": "Texnika egasi uzaytirishga rozi bo'lmadi",
        "ru": "Владелец не согласился продлить",
    },
    # --- buyurtmalar: matn ---
    "order_created.body": {
        "uz": "Buyurtma #{order_id}, {start} — {end}",
        "ru": "Заказ #{order_id}, {start} — {end}",
    },
    "order_confirmed.body": {
        "uz": "Buyurtma #{order_id} egasi tomonidan tasdiqlandi",
        "ru": "Заказ #{order_id} подтверждён владельцем",
    },
    "order_rejected.body": {
        "uz": "Buyurtma #{order_id} rad etildi, pul hisobingizga qaytarildi",
        "ru": "Заказ #{order_id} отклонён, деньги вернулись на счёт",
    },
    "order_cancelled.body": {
        "uz": "Buyurtma #{order_id} bekor qilindi",
        "ru": "Заказ #{order_id} отменён",
    },
    "order_completed.body": {
        "uz": "Buyurtma #{order_id} muvaffaqiyatli yakunlandi",
        "ru": "Заказ #{order_id} успешно завершён",
    },
    # --- zayavkalar: sarlavha ---
    "request_created.title": {
        "uz": "Yangi zayavka: {what}",
        "ru": "Новая заявка: {what}",
    },
    "quick_request.title": {
        "uz": "Tez buyurtma: {what} — {price} so'm",
        "ru": "Быстрый заказ: {what} — {price} сум",
    },
    "quick_request.body": {
        "uz": "{start} dan {end} gacha. Kim birinchi olsa — o'shaniki. Pul mijoz balansida muzlatilgan.",
        "ru": "С {start} по {end}. Кто первый возьмёт — тому и заказ. Деньги заморожены на балансе клиента.",
    },
    "request_offer.title": {
        "uz": "Zayavkangizga taklif keldi",
        "ru": "На вашу заявку прислали предложение",
    },
    "request_offer_accepted.title": {
        "uz": "Taklifingiz qabul qilindi",
        "ru": "Ваше предложение принято",
    },
    "request_offer_rejected.title": {
        "uz": "Taklifingiz tanlanmadi",
        "ru": "Ваше предложение не выбрали",
    },
    "request_cancelled.title": {
        "uz": "Zayavka bekor qilindi",
        "ru": "Заявка отменена",
    },
    # --- zayavkalar: matn ---
    "request_created.body": {
        "uz": "{start} — {end}",
        "ru": "{start} — {end}",
    },
    "request_created.body_with_address": {
        "uz": "{start} — {end}, {address}",
        "ru": "{start} — {end}, {address}",
    },
    "request_offer.body": {
        "uz": "{model} — {price} so'm/kun",
        "ru": "{model} — {price} сум/день",
    },
    "request_offer_accepted.body": {
        "uz": "Buyurtma #{order_id} yaratildi",
        "ru": "Создан заказ #{order_id}",
    },
    "request_offer_rejected.body": {
        "uz": "Zayavka #{request_id} bo'yicha boshqa taklif tanlandi",
        "ru": "По заявке #{request_id} выбрали другое предложение",
    },
    "request_cancelled.body": {
        "uz": "Zayavka #{request_id} mijoz tomonidan bekor qilindi",
        "ru": "Заявка #{request_id} отменена клиентом",
    },
    # --- e'lonlar ---
    "listing_taken.title": {
        "uz": "E'loningizni oldilar",
        "ru": "На ваше объявление откликнулись",
    },
    "listing_taken.body": {
        "uz": "{who} «{title}» e'loningizni olmoqchi. Tasdiqlaysizmi?",
        "ru": "{who} готов взяться за «{title}». Подтвердите исполнителя.",
    },
    "listing_confirmed.title": {
        "uz": "Sizni tasdiqladilar",
        "ru": "Клиент подтвердил вас",
    },
    "listing_confirmed.body": {
        "uz": "«{title}» bo'yicha ishni boshlashingiz mumkin. Telefon endi ochiq.",
        "ru": "Можно приступать к «{title}». Телефон клиента теперь открыт.",
    },
    "listing_offer.title": {
        "uz": "E'loningizga narx taklif qilindi",
        "ru": "На ваше объявление предложили цену",
    },
    "listing_offer.body": {
        "uz": "{who}: «{title}» uchun {price} so'm",
        "ru": "{who}: {price} сум за «{title}»",
    },
    "listing_offer_accepted.title": {
        "uz": "Taklifingiz qabul qilindi",
        "ru": "Ваше предложение приняли",
    },
    "listing_offer_accepted.body": {
        "uz": "«{title}» bo'yicha ishni boshlashingiz mumkin. Telefon endi ochiq.",
        "ru": "Можно приступать к «{title}». Телефон теперь открыт.",
    },
    "listing_rejected.title": {
        "uz": "Mijoz boshqasini tanladi",
        "ru": "Клиент выбрал другого",
    },
    "listing_rejected.body": {
        "uz": "«{title}» e'loni yana ochiq",
        "ru": "Объявление «{title}» снова открыто",
    },
    "listing_cancelled.title": {
        "uz": "E'lon bekor qilindi",
        "ru": "Объявление отменено",
    },
    "listing_cancelled.body": {
        "uz": "«{title}» e'loni mijoz tomonidan bekor qilindi",
        "ru": "Клиент отменил объявление «{title}»",
    },
    "listing_done.title": {
        "uz": "Ish yakunlandi",
        "ru": "Работа завершена",
    },
    "listing_done.body": {
        "uz": "«{title}» yakunlangan deb belgilandi",
        "ru": "«{title}» отмечено как выполненное",
    },
    # --- pul harakati izohlari ---
    #
    # Bu satrlar bazaga tayyor matn bo'lib yoziladi va ilovada "Amallar
    # tarixi"da shundayligicha ko'rinadi. Shuning uchun ular OLUVCHINING
    # tilida yoziladi: mijozning izohi — mijoz tilida, eganiki — ega tilida.
    #
    # Daromad izohida foiz YO'Q. Ilgari "(90%)" deb yozilardi, komissiya esa
    # allaqachon qat'iy 5 000 so'm: 1 907 400 dan 1 902 400 qoldi, bu 90% emas.
    # Foizni umuman yozmaymiz — u sozlamadan o'zgaradi, matn esa bazada qotib
    # qoladi va yana yolg'on bo'lib qoladi.
    "tx.order_completed": {
        "uz": "Buyurtma #{order_id} yakunlandi — {what}",
        "ru": "Заказ #{order_id} завершён — {what}",
    },
    "tx.order_income": {
        "uz": "Buyurtma #{order_id} dan daromad — {what}",
        "ru": "Доход с заказа #{order_id} — {what}",
    },
    "tx.order_commission": {
        "uz": "Buyurtma #{order_id} dan komissiya — {what}",
        "ru": "Комиссия с заказа #{order_id} — {what}",
    },
    # Naqd buyurtma: mijoz egaga qo'lda to'ladi, platforma komissiyasi
    # egasining balansidan yechiladi.
    "tx.order_cash_commission": {
        "uz": "Buyurtma #{order_id} komissiyasi (naqd to'lov) — {what}",
        "ru": "Комиссия за заказ #{order_id} (оплата наличными) — {what}",
    },
    "tx.order_rejected": {
        "uz": "Buyurtma #{order_id} rad etildi — {what}",
        "ru": "Заказ #{order_id} отклонён — {what}",
    },
    "tx.order_cancelled": {
        "uz": "Buyurtma #{order_id} bekor qilindi — {what}",
        "ru": "Заказ #{order_id} отменён — {what}",
    },
    "tx.compensation_paid": {
        "uz": "Buyurtma #{order_id}: texnika egasiga kompensatsiya",
        "ru": "Заказ #{order_id}: компенсация владельцу техники",
    },
    "tx.compensation_received": {
        "uz": "Buyurtma #{order_id}: bekor qilingani uchun kompensatsiya",
        "ru": "Заказ #{order_id}: компенсация за отмену",
    },
    "tx.order_cancelled_returned": {
        "uz": "Buyurtma #{order_id} bekor qilindi, pul qaytarildi — {what}",
        "ru": "Заказ #{order_id} отменён, деньги возвращены — {what}",
    },
    # --- qurilish materiallari ---
    "material_approved.title": {
        "uz": "Tovar tasdiqlandi",
        "ru": "Товар одобрен",
    },
    "material_approved.body": {
        "uz": "«{title}» endi katalogda ko'rinadi",
        "ru": "«{title}» теперь виден в каталоге",
    },
    "material_rejected.title": {
        "uz": "Tovar rad etildi",
        "ru": "Товар отклонён",
    },
    "material_rejected.body": {
        "uz": "«{title}» katalogga qo'yilmadi. {reason}",
        "ru": "«{title}» не попал в каталог. {reason}",
    },
    "material_order.title": {
        "uz": "Yangi material buyurtmasi",
        "ru": "Новый заказ материала",
    },
    "material_order.body": {
        "uz": "«{title}» — {quantity} birlik. Tasdiqlaysizmi?",
        "ru": "«{title}» — {quantity} ед. Подтвердите заказ",
    },
    "material_confirmed.title": {
        "uz": "Buyurtma tasdiqlandi",
        "ru": "Заказ подтверждён",
    },
    "material_confirmed.body": {
        "uz": "Buyurtma #{order_number} yo'lga tayyor",
        "ru": "Заказ #{order_number} принят продавцом",
    },
    "material_delivered.title": {
        "uz": "Yetkazildi, pul o'tdi",
        "ru": "Доставлено, деньги перечислены",
    },
    "material_delivered.body": {
        "uz": "Buyurtma #{order_number} bo'yicha pul hisobingizga tushdi",
        "ru": "Деньги по заказу #{order_number} зачислены на баланс",
    },
    "material_cancelled.title": {
        "uz": "Material buyurtmasi bekor qilindi",
        "ru": "Заказ материала отменён",
    },
    "material_cancelled.body": {
        "uz": "Buyurtma #{order_number} yopildi",
        "ru": "Заказ #{order_number} закрыт",
    },
    "delivery_job.title": {
        "uz": "Yangi yetkazish: {fee} so'm",
        "ru": "Новая доставка: {fee} сум",
    },
    "delivery_job.body": {
        "uz": "{title}, {quantity} {unit}. Kim birinchi olsa — o'shaniki.",
        "ru": "{title}, {quantity} {unit}. Кто первый возьмёт — тому и заказ.",
    },
    "freight_job.title": {
        "uz": "Yangi yuk: {fee} so'm",
        "ru": "Новый груз: {fee} сум",
    },
    "freight_job.body": {
        "uz": "{route}. Kim birinchi olsa — o'shaniki.",
        "ru": "{route}. Кто первый возьмёт — тому и заказ.",
    },
    "go_award.title": {"uz": "+{amount} Go!", "ru": "+{amount} Go!"},
    "go_award.body": {"uz": "«{task}» uchun Go balansingizga qo'shildi.", "ru": "Начислено за «{task}»."},
    "go_adjust.title": {"uz": "Go balansi: {amount}", "ru": "Баланс Go: {amount}"},
    "go_adjust.body": {"uz": "{reason}", "ru": "{reason}"},
    "go_task_rejected.title": {"uz": "Vazifa tasdiqlanmadi", "ru": "Задание не подтверждено"},
    "go_task_rejected.body": {"uz": "«{task}»: {reason}. Qaytadan yuborishingiz mumkin.",
                              "ru": "«{task}»: {reason}. Можно отправить ещё раз."},
    "go_gift_new.title": {"uz": "Ariza yuborildi", "ru": "Заявка отправлена"},
    "go_gift_new.body": {"uz": "«{gift}»: admin ko'rib chiqadi va sovg'ani beradi.",
                         "ru": "«{gift}»: админ рассмотрит заявку и выдаст подарок."},
    "go_gift_done.title": {"uz": "Sovg'a sizniki!", "ru": "Подарок ваш!"},
    "go_gift_done.body": {"uz": "«{gift}» berildi.", "ru": "«{gift}» — выдано."},
    "go_gift_rejected.title": {"uz": "Sovg'a arizasi rad etildi", "ru": "Заявка на подарок отклонена"},
    "go_gift_rejected.body": {"uz": "«{gift}»: {reason}. {go} Go balansingizga qaytarildi.",
                              "ru": "«{gift}»: {reason}. {go} Go вернулись на баланс."},
    "promo_ticket.title": {
        "uz": "Sizga {count} ta o'yin chiptasi berildi!",
        "ru": "Вам начислено билетов: {count}!",
    },
    "promo_ticket.body": {
        "uz": "Taklif qilgan tanishingiz shartni bajardi. Chiptalar «{campaign}» qur'asida qatnashadi.",
        "ru": "Приглашённый вами знакомый выполнил условие. Билеты участвуют в розыгрыше «{campaign}».",
    },
    "promo_ticket.body_next": {
        "uz": "Taklif qilgan tanishingiz shartni bajardi. Chiptalar keyingi qur'ada qatnashadi.",
        "ru": "Приглашённый вами знакомый выполнил условие. Билеты участвуют в следующем розыгрыше.",
    },
    "promo_won.title": {
        "uz": "Tabriklaymiz! Siz g'olib bo'ldingiz 🎉",
        "ru": "Поздравляем! Вы выиграли 🎉",
    },
    "promo_won.body": {
        "uz": "«{campaign}» qur'asida sovg'a: {prize}. Chipta {ticket}. Tez orada siz bilan bog'lanamiz.",
        "ru": "Розыгрыш «{campaign}», приз: {prize}. Билет {ticket}. Мы скоро свяжемся с вами.",
    },
    "material_driver_found.title": {
        "uz": "Haydovchi topildi",
        "ru": "Водитель найден",
    },
    "material_driver_found.body": {
        "uz": "Buyurtma #{order_number}: haydovchi tovarni olishga yo'l oldi",
        "ru": "Заказ #{order_number}: водитель едет за товаром",
    },
    "material_picked_up.title": {
        "uz": "Tovar yo'lda",
        "ru": "Товар в пути",
    },
    "material_picked_up.body": {
        "uz": "Buyurtma #{order_number}: haydovchi tovarni oldi va sizga kelmoqda",
        "ru": "Заказ #{order_number}: водитель забрал товар и едет к вам",
    },
    "material_driver_arrived.title": {
        "uz": "Haydovchi yetib keldi",
        "ru": "Водитель на месте",
    },
    "material_driver_arrived.body": {
        "uz": "Buyurtma #{order_number}: tovarni qabul qiling va «Yetkazildi» ni bosing",
        "ru": "Заказ #{order_number}: примите товар и нажмите «Доставлено»",
    },
    "freight_driver_found.title": {"uz": "Yuk mashinasi topildi", "ru": "Грузовик найден"},
    "freight_driver_found.body": {
        "uz": "Buyurtma #{order_number}: haydovchi yuk olish joyiga yo'l oldi",
        "ru": "Заказ #{order_number}: водитель едет к месту погрузки",
    },
    "freight_loaded.title": {"uz": "Yuk ortildi", "ru": "Груз погружен"},
    "freight_loaded.body": {
        "uz": "Buyurtma #{order_number}: yuk yo'lda",
        "ru": "Заказ #{order_number}: груз в пути",
    },
    "freight_arrived.title": {"uz": "Yuk yetib keldi", "ru": "Груз доставлен"},
    "freight_arrived.body": {
        "uz": "Buyurtma #{order_number}: yukni qabul qiling va «Yakunlash» ni bosing",
        "ru": "Заказ #{order_number}: примите груз и нажмите «Завершить»",
    },
    "freight_cancelled.title": {"uz": "Yuk tashish bekor qilindi", "ru": "Перевозка отменена"},
    "freight_cancelled.body": {
        "uz": "Buyurtma #{order_number} mijoz tomonidan bekor qilindi",
        "ru": "Заказ #{order_number} отменён клиентом",
    },
    # Admin panel (Figma O3/O4): bekor qilish va ijrochini almashtirish
    "admin_cancelled.title": {"uz": "Buyurtma bekor qilindi", "ru": "Заказ отменён"},
    "admin_cancelled.body": {
        "uz": "Buyurtma #{order_number} MoveX GO qo'llab-quvvatlash xizmati tomonidan bekor qilindi",
        "ru": "Заказ #{order_number} отменён службой поддержки MoveX GO",
    },
    "admin_unassigned.title": {"uz": "Buyurtma sizdan olindi", "ru": "Заказ снят с вас"},
    "admin_unassigned.body": {
        "uz": "Buyurtma #{order_number} boshqa ijrochiga berildi",
        "ru": "Заказ #{order_number} передан другому исполнителю",
    },
    "dispute_message.title": {"uz": "Nizo bo'yicha yangi xabar", "ru": "Новое сообщение по спору"},
    "dispute_message.body": {
        "uz": "Buyurtma #{order_number}: MoveX GO qo'llab-quvvatlash xizmati yozdi",
        "ru": "Заказ #{order_number}: вам написала поддержка MoveX GO",
    },
    "dispute_resolved.title": {"uz": "Nizo bo'yicha qaror chiqdi", "ru": "По спору принято решение"},
    "dispute_resolved.body": {
        "uz": "Buyurtma #{order_number}: qarorni ilovada ko'ring",
        "ru": "Заказ #{order_number}: решение — в приложении",
    },
    "support_reply.title": {"uz": "Yordam xizmati javob berdi", "ru": "Ответ поддержки"},
    "support_reply.body": {"uz": "{text}", "ru": "{text}"},
    "review_hidden.title": {"uz": "Sharhingiz yashirildi", "ru": "Ваш отзыв скрыт"},
    "review_hidden.body": {
        "uz": "Sharhingiz qoidalarga mos kelmadi va boshqalarga ko'rsatilmaydi",
        "ru": "Отзыв не соответствует правилам и не показывается другим",
    },
    "order_assigned.title": {"uz": "Sizga buyurtma tayinlandi", "ru": "Вам назначен заказ"},
    "order_assigned.body": {
        "uz": "Buyurtma #{order_number} sizga berildi — ilovada oching",
        "ru": "Заказ #{order_number} назначен вам — откройте приложение",
    },
    "tx.topup": {
        "uz": "Hisobni to'ldirish — {method}",
        "ru": "Пополнение счёта — {method}",
    },
    # To'lov tizimi pulni kartaga qaytardi (revert). Balansga tushgan
    # summa olib tashlanadi — odam nega kamayganini ko'rishi kerak.
    "tx.topup_reverted": {
        "uz": "To'lov qaytarildi — tranzaksiya #{transaction_id}",
        "ru": "Платёж возвращён — транзакция #{transaction_id}",
    },
    "tx.payout": {
        "uz": "Pul yechish #{request_id} — karta {card}",
        "ru": "Вывод средств #{request_id} — карта {card}",
    },
    # Komissiya ushlangan holat. Alohida matn kerak: aks holda egasi
    # tarixda 100 000 yechilganini ko'radi, kartasiga esa 95 000 tushadi
    # va farq qayerga ketganini hech qayerdan bilolmaydi.
    "tx.payout_with_commission": {
        "uz": "Pul yechish #{request_id} — karta {card}. "
              "Kartaga {net} so'm, komissiya {commission} so'm",
        "ru": "Вывод средств #{request_id} — карта {card}. "
              "На карту {net} сум, комиссия {commission} сум",
    },
    # E'lon bo'yicha pul harakati. Buyurtmadagidek, lekin e'lon raqami bilan.
    "tx.listing_payment": {
        "uz": "E'lon #{listing_id} uchun to'lov — {title}",
        "ru": "Оплата по объявлению #{listing_id} — {title}",
    },
    "tx.listing_income": {
        "uz": "E'lon #{listing_id} bo'yicha daromad — {title}",
        "ru": "Доход по объявлению #{listing_id} — {title}",
    },
    "tx.listing_commission": {
        "uz": "E'lon #{listing_id} ulushi — {title}",
        "ru": "Комиссия по объявлению #{listing_id} — {title}",
    },
    # Ro'yxatdan o'tgan texnika egasiga beriladigan sovg'a.
    "tx.signup_bonus": {
        "uz": "Ro'yxatdan o'tganlik uchun bonus",
        "ru": "Бонус за регистрацию",
    },
    "tx.admin_bonus": {
        "uz": "Ma'muriyatdan bonus: {comment}",
        "ru": "Бонус от администрации: {comment}",
    },
    "tx.cash_topup": {
        "uz": "Naqd pul qabul qilindi: {comment}",
        "ru": "Принято наличными: {comment}",
    },
    "tx.cash_topup_plain": {
        "uz": "Naqd pul qabul qilindi",
        "ru": "Принято наличными",
    },
    "tx.admin_bonus_plain": {
        "uz": "Ma'muriyatdan bonus",
        "ru": "Бонус от администрации",
    },
    "tx.listing_fee": {
        "uz": "E'lon joylash: {title}",
        "ru": "Размещение объявления: {title}",
    },
    # Eskirgan matn: "Mavjud: 150000.0 so'm" — float va doim o'zbekcha edi
    "balance.insufficient": {
        "uz": "Hisobingizda yetarli mablag' yo'q. Mavjud: {available} so'm, kerak: {need} so'm",
        "ru": "На балансе недостаточно средств. Доступно: {available} сум, нужно: {need} сум",
    },
    "listing_fee.insufficient": {
        "uz": "E'lon joylash narxi {fee} so'm. Balansingizda yetarli mablag' yo'q — hisobni to'ldiring.",
        "ru": "Размещение объявления стоит {fee} сум. На балансе недостаточно средств — пополните баланс.",
    },
    # Faqat OTP_TEST_MODE da ko'rinadi, prodda hech qachon chiqmaydi.
    "test_mode.code": {
        "uz": "TEST REJIMI: tasdiqlash kodi {code}",
        "ru": "ТЕСТОВЫЙ РЕЖИМ: код подтверждения {code}",
    },
}


def normalize_language(value: Optional[str]) -> str:
    if not value:
        return DEFAULT_LANGUAGE
    code = str(value).strip().lower()[:2]
    return code if code in SUPPORTED_LANGUAGES else DEFAULT_LANGUAGE


def _format_dates(params: dict) -> dict:
    """
    Sana obyektlarini 16.08.2040 ko'rinishiga keltiradi.

    format() ularni ISO ko'rinishida chiqarardi ("2040-08-16") — bu
    interfeysdagi barcha boshqa sanalardan farq qilardi.
    """
    out = {}
    for key, value in params.items():
        if hasattr(value, "strftime"):
            out[key] = value.strftime("%d.%m.%Y")
        else:
            out[key] = value
    return out


def t(key: str, language: Optional[str] = None, **params) -> str:
    """
    Kalit bo'yicha matn.

    Kalit topilmasa kalitning o'zi qaytadi — bu ko'rinadigan xato bo'ladi
    va tez tuzatiladi, jimgina bo'sh satr qaytarishdan yaxshiroq.
    """
    lang = normalize_language(language)
    template = MESSAGES.get(key, {}).get(lang)
    if template is None:
        template = MESSAGES.get(key, {}).get(DEFAULT_LANGUAGE)
    if template is None:
        return key
    try:
        return template.format(**_format_dates(params))
    except (KeyError, IndexError):
        # Shablonga argument yetmasa ham xabarnoma yozilishi kerak
        return template


def format_sum(value) -> str:
    """1500000 -> "1 500 000": тот же вид, что и в приложении."""
    try:
        return f"{float(value):,.0f}".replace(",", " ")
    except (TypeError, ValueError):
        return str(value)


def insufficient_funds(db, user_id, available, need) -> str:
    """Текст 400 «не хватает денег» на языке пользователя, суммы без «.0»."""
    from app.models.user import User

    user = db.get(User, user_id) if user_id is not None else None
    return t(
        "balance.insufficient",
        getattr(user, "language", None),
        available=format_sum(available),
        need=format_sum(need),
    )
