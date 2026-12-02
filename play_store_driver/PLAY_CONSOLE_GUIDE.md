# MoveX GO Driver — Гайд по публикации в Google Play Console

Все готовые файлы для загрузки собраны в папке `play_store_driver/`:

| Что | Файл | Параметры |
|---|---|---|
| Релизный бандл | `play_store_driver/app-driver-release.aab` | `uz.movexgo.driver`, `1.0.15+21`, `minSdk 26`, `targetSdk 36`, 16 KB aligned, подписан `movexgodriver` |
| Иконка 512×512 | `play_store_driver/icon_512x512.png` | 512×512 PNG |
| Feature Graphic (UZ) | `play_store_driver/feature_graphic_1024x500.png` | 1024×500 RGB PNG (без альфа-канала) |
| Feature Graphic (RU) | `play_store_driver/feature_graphic_1024x500_ru.png` | 1024×500 RGB PNG (без альфа-канала) |
| Скриншоты (UZ, 6 шт.) | `play_store_driver/screenshots/uz/01..06.png` | 1080×1920 RGB PNG (9:16) |
| Скриншоты (RU, 6 шт.) | `play_store_driver/screenshots/ru/01..06.png` | 1080×1920 RGB PNG (9:16) |

---

## 1. Ключи подписи (НЕ коммитятся в git — сохранить бэкап!)

| Приложение | Package ID | Keystore | Properties |
|---|---|---|---|
| **MoveX GO Driver** | `uz.movexgo.driver` | `mobile/android/app/movexgodriver.jks` | `mobile/android/key.driver.properties` |
| **MoveXgo (Client)** | `uz.movexgo.app` | `mobile/android/app/upload-keystore.jks` | `mobile/android/key.properties` |

- Отпечатки и данные ключа водителя: `mobile/android/driver-key-info.txt` и `mobile/android/driver-upload-certificate.pem`.
- **Обязательно скопируйте** `.jks` и `key*.properties` в надёжное место (менеджер паролей / флешка). При потере ключа обновить приложение в Google Play без сброса upload key через поддержку будет невозможно.

---

## 2. Обязательные шаги на сервере ДО отправки на проверку

1. **Задеплойте обновлённый `backend/` на `movexgo.uz`:**
   - В `backend/app/main.py` и `backend/app/core/legal.py` добавлена публичная страница `https://movexgo.uz/delete-account` (требование Google Play Data Safety).
   - В `backend/app/legal/privacy_*.txt` и `terms_*.txt` добавлены `MoveX GO Driver (uz.movexgo.driver)`, Firebase Cloud Messaging и ссылка на `/delete-account`.
   - После деплоя проверьте, что открываются со статусом `200 OK`:
     - `https://movexgo.uz/privacy`
     - `https://movexgo.uz/terms`
     - `https://movexgo.uz/delete-account`
     - И запустите `API=https://movexgo.uz python backend/tests/verify_legal.py`.

2. **Тестовые аккаунты для ревьюера Google Play (уже настроены на проде `movexgo.uz`):**
   - В `backend/.env` на проде включены:
     ```env
     OTP_TEST_PHONES=998900000001,998900000002,998901112233
     OTP_DEMO_CODE=1234
     ```
   - **MoveX GO Driver (`uz.movexgo.driver`):** `+998 90 111 22 33` (код `1234`) или `+998 90 000 00 02` (код `1234`) — роль `owner`, документы одобрены (`approved`), демо-техника добавлена.
   - **MoveXgo (`uz.movexgo.app`, Client):** `+998 90 000 00 01` (код `1234`) — роль `client`.
   - При первом входе приложение попросит задать локальный 4-значный PIN-код устройства (можно ввести любые 4 цифры, например `1234`).

---

## 3. Тексты для карточки в Play Console (Store Listing)

### O‘zbekcha (`uz` — основной язык)
- **Название (до 30 симв.):** `MoveX GO Driver`
- **Краткое описание (до 80 симв.):**
  `Maxsus texnika va yuk tashish buyurtmalarini qabul qiling, daromadni boshqaring`
- **Полное описание:**
  ```text
  MoveX GO Driver — maxsus texnika egalari, haydovchilar va yuk tashuvchilar uchun rasmiy hamkor ilova.

  Ilova imkoniyatlari:
  • Tezkor buyurtmalar: yaqin atrofdagi ekskavator, avtokran, samosval, beton aralashtirgich, frontal yuklagich va yuk tashish buyurtmalarini xaritada ko‘ring va bir surish bilan qabul qiling.
  • Aniq shartlar: buyurtma summasi, komissiya, mijoz manzili, masofa va to‘lov turi (naqd yoki ilova orqali) oldindan ko‘rinadi.
  • Qulay boshqaruv: Yandex Navigator orqali yo‘nalish, mijoz bilan qo‘ng‘iroq va ichki chat bitta ekranda.
  • Shaffof daromad: kunlik, haftalik va oylik statistika, balans hamda Uzcard/Humo kartalariga pul yechish.
  • Texnika va hujjatlar: maxsus texnika va yuk mashinalarini qo‘shish, hujjatlarni tasdiqlash va ish hududini sozlash.

  Qo‘llab-quvvatlash: @movex_support (Telegram) · yakuboff25@gmail.com
  ```

### Русский (`ru`)
- **Название (до 30 симв.):** `MoveX GO Driver`
- **Краткое описание (до 80 симв.):**
  `Заказы на спецтехнику и грузоперевозки, навигация и вывод дохода на карту`
- **Полное описание:**
  ```text
  MoveX GO Driver — официальное приложение для владельцев спецтехники, водителей и грузоперевозчиков в Узбекистане.

  Возможности приложения:
  • Мгновенные заказы: получайте заявки на экскаваторы, автокраны, самосвалы, автобетоносмесители, погрузчики и грузоперевозки прямо на карте и принимайте их одним свайпом.
  • Прозрачные условия: стоимость заказа, комиссия, адрес клиента, расстояние и способ оплаты (наличные или через приложение) видны заранее.
  • Удобное ведение заказа: построение маршрута в навигаторе, звонок и чат с клиентом на одном экране.
  • Доход и выплаты: статистика заработка по дням, неделям и месяцам, история операций и вывод средств на карту.
  • Управление парком: добавление спецтехники и грузового транспорта, загрузка документов и настройка зоны работы.

  Поддержка: @movex_support (Telegram) · yakuboff25@gmail.com
  ```

---

## 4. Заполнение раздела «App content» (Политики Google Play)

1. **Privacy policy:** `https://movexgo.uz/privacy`
2. **Account deletion URL (в Data safety):** `https://movexgo.uz/delete-account`
3. **App access:**
   - Выберите *All or some functionality in my app is restricted*.
   - Добавьте инструкцию: телефон `+998 90 111 22 33`, SMS-код `1234` (SMS не отправляется, код фиксированный). После подтверждения кода приложение попросит задать локальный PIN-код из 4 цифр (например, `1234`).
4. **Ads:** `No, my app does not contain ads`
5. **Target audience and content:** `18 and over`
6. **Content rating:** пройти опросник IARC (категория *Utility / Productivity / Business*, без сцен насилия и т.п. → рейтинг 3+ / Everyone).
7. **Data safety (Безопасность данных):**
   - Собираются ли данные: **Да**
   - Шифруются при передаче (HTTPS): **Да**
   - Можно ли удалить данные/аккаунт: **Да** (внутри приложения и на `https://movexgo.uz/delete-account`)
   - Типы собираемых данных:
     - **Personal info:** Name, Phone number (регистрация, профиль, связь с клиентом по заказу)
     - **Location:** Approximate & Precise location (*только во время работы приложения*, фоновая геолокация и Foreground Service Location не используются)
     - **Photos and videos:** Фото техники и документов водителя для верификации
     - **Financial info:** User payment info / Purchase history (история заказов и выплат; данные карт обрабатываются через сертифицированный шлюз Multicard/Rahmat)
     - **App activity / Device or other IDs:** Firebase Cloud Messaging push-токен для уведомлений о заказах и выплатах.
8. **Foreground service permissions:** В релизном бандле `app-driver-release.aab` неиспользуемые объявления `FOREGROUND_SERVICE` и `GeolocatorLocationService` `foregroundServiceType="location"` удалены из итогового манифеста, поэтому форма и видео-демонстрация фоновой службы локации не потребуются.
