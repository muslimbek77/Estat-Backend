# E-Stat backend arxitekturasi (frontend uchun)

Bu hujjat tizim qanday tuzilganini tushuntiradi: qaysi servis nima uchun javob beradi, foydalanuvchi qanday kiradi,
asosiy tushunchalar qanday bog'langan. Endpointlar va so'rov/javob sxemalari bu yerda yo'q: ular har servisning
Swagger sahifasida (`/auth/docs`, `/core/docs`, `/inspector/docs`).

---

## 1. Umumiy ko'rinish

```
                          Brauzer (SPA)
                               │  HTTPS
                ┌──────────────▼──────────────────────────────┐
                │ estat-gateway (nginx) - yagona kirish nuqtasi │
                │  /auth/*   /core/*   /inspector/*   /admin/  │
                └──────┬──────────────┬───────────────┬────────┘
                       │              │               │
            ┌──────────▼───┐  ┌───────▼────────┐  ┌───▼──────────────────┐
            │ estat-auth   │  │ estat-core     │  │ estat-inspector-     │
            │ foydalanuvchi│  │ formalar,      │  │ service              │
            │ login, token │  │ tashkilotlar,  │  │ boshqarmalar,        │
            │ sessiyalar   │  │ hisobotlar     │  │ inspektorlar         │
            │ Postgres     │  │ Postgres, MinIO│  │ Postgres             │
            │ Redis        │  │ Redis          │  │                      │
            └──────▲───────┘  └──┬──────────┬──┘  └──────────▲───────────┘
                   │   gRPC      │          │     gRPC        │
                   └─────────────┘          └─────────────────┘
               (servislar orasidagi ichki aloqa, frontend ko'rmaydi)

            estat-admin (Django) - xodimlar uchun boshqaruv paneli, /admin/
```

Asosiy tamoyillar:

- **Mikroservislar.** Har servisning o'z bazasi bor. Bir servis boshqasining bazasiga kirmaydi, kerak bo'lsa
  gRPC orqali so'raydi. Frontend esa faqat gateway bilan ishlaydi.
- **Gateway.** Barcha so'rovlar bitta domen/port orqali o'tadi. URL prefiksi qaysi servisga ketishini belgilaydi.
- **Stateless autentifikatsiya.** Tokenni faqat estat-auth chiqaradi. Qolgan servislar uni o'zi tekshiradi,
  har so'rovda auth'ga murojaat qilmaydi.
- **Ma'lumot bir joyda.** Shaxsga oid ma'lumot (F.I.Sh., JShShIR, telefon) faqat estat-auth'da saqlanadi.
  Boshqa servislar foydalanuvchini faqat `user_id` orqali biladi.

---

## 2. Servislar

| Servis | Prefiks | Javob beradi | Frontend uchun ahamiyati |
|---|---|---|---|
| **estat-auth** | `/auth/` | Foydalanuvchilar, login (parol; ERI va OneID rejada), access/refresh token, sessiyalar, TOTP (2FA), rollar | Login, token yangilash, profil (`me`), parol almashtirish; admin uchun foydalanuvchilarni boshqarish |
| **estat-core** | `/core/` | Spravochniklar (hudud, soha, davr, klassifikatorlar), formalar va ularning tuzilmasi, tashkilotlar va ularning xodimlari, hisobotlar, bildirishnomalar, fayllar | Ilovaning asosiy qismi: forma tanlash, jadval to'ldirish, yuborish, holatni kuzatish |
| **estat-inspector-service** | `/inspector/` | Statistika boshqarmalari, inspektor profillari, inspektor ish doirasi (scope) | Inspektor kabineti: kim, qaysi boshqarma, qaysi hudud/forma |
| **estat-admin** | `/admin/` | Django admin paneli | Frontendga aloqasi yo'q (alohida ilova) |
| **estat-monitoring** | `/grafana/` | Grafana, Prometheus | Frontendga aloqasi yo'q |

Servislar orasidagi gRPC (faqat ma'lumot uchun, frontend to'g'ridan-to'g'ri chaqirmaydi):

- core / inspector → auth: `GetUser`, `GetUsers` (ism-familiyani ko'rsatish uchun), `VerifyToken`
- core → inspector: `GetInspectorByUser` (inspektorning boshqarmasi va hududi)
- admin → auth: `RevokeSessions` (admin rolni o'zgartirsa yoki bloklasa, sessiyalar yopiladi)

Frontendga ta'siri: core javobida foydalanuvchining ismi kerak bo'lsa, uni core o'zi auth'dan olib qo'shadi.
Frontend ikki servis javobini o'zi birlashtirmasligi kerak.

---

## 3. Manzillar

| Muhit | Frontend | API | Fayllar |
|---|---|---|---|
| Local | `http://localhost:8088/` | `http://localhost:8088/{auth,core,inspector}/api/v1/...` | MinIO presigned URL |
| Prod | `https://<domen>` | `https://api.<domen>/{auth,core,inspector}/api/v1/...` | `https://files.<domen>/...` |

- Local'da frontend va API bitta origin'da. Prod'da ular har xil domenda, shuning uchun API CORS bilan ishlaydi
  (ruxsat etilgan origin servislar `.env` faylidagi `CORS_ORIGINS` da).
- Gateway SPA fallback qiladi: noma'lum yo'l `index.html` ga qaytadi, shuning uchun history-mode routing ishlaydi.
- Har servis versiyalangan: `/api/v1/`. Yo'llar `/` bilan tugaydi (`/users/me/`).
- Gateway faqat ruxsat etilgan `Host` bilan ishlaydi. Boshqa host bo'lsa `400 Invalid host header` qaytadi.
- Login, refresh va register yo'llarida nginx rate-limit bor. Juda tez takrorlansa `429` qaytadi.

---

## 4. Autentifikatsiya

### Tokenlar

| Token | Muddat | Qayerda ishlatiladi |
|---|---|---|
| `access` (JWT, EdDSA) | 15 daqiqa | Har so'rovda `Authorization: Bearer <access>` |
| `refresh` | 7 kun, **bir martalik** | Faqat `/auth/.../refresh/` ga, yangi juftlik olish uchun |

Bitta access token barcha servislarda ishlaydi (auth, core, inspector).

Access token ichidagi asosiy maydonlar: `sub` (user_id), `role`, `sid` (sessiya id), `exp`. Frontend `role` ni
menyu va sahifalarni ko'rsatish uchun o'qishi mumkin. Lekin haqiqiy ruxsatni har doim backend tekshiradi.

### Oqim

```
 login (username + parol [+ totp_code])
        │
        ▼
 body: { access, expires_in, must_change_password }   + Set-Cookie: refresh (HttpOnly, 10.4)
        │
        ├── must_change_password = true → avval "parolni almashtirish" sahifasi
        │
        ▼
 API so'rovlar: Authorization: Bearer <access>
        │
        ├── 401 → refresh (cookie avtomatik ketadi) → yangi access → so'rov qayta yuboriladi
        │          (refresh ham 401 bersa → login sahifasi)
        ▼
 logout (cookie avtomatik ketadi) → sessiya yopiladi, cookie tozalanadi
```

> Hozirgi API hali eski variantda: `refresh` login javobi body'sida keladi va refresh/logout'ga body'da
> yuboriladi. Cookie'ga o'tish 10.4 da. O'tgandan keyin body varianti faqat mobil ilova va integratsiyalar uchun qoladi.

Frontend uchun muhim qoidalar:

1. **Refresh rotatsiyasi.** Har refresh'da yangi refresh token beriladi va eskisi bekor bo'ladi. Bir nechta
   parallel so'rov bir vaqtda 401 olsa, refresh **faqat bir marta** chaqirilishi kerak (navbat/mutex).
   Tarmoq uzilib javob yo'qolishi uchun serverda qisqa grace oyna bor (10.4).
2. **TOTP.** Foydalanuvchida 2FA yoqilgan bo'lsa, login `401 {"code": "totp_required"}` qaytaradi.
   Shunda 6 xonali kod so'raladi va login qayta yuboriladi.
3. **Access stateless.** Logout yoki admin bloklagandan keyin refresh darhol ishlamay qoladi. Lekin qo'ldagi
   access token muddati tugaguncha (≤15 daqiqa) ishlashi mumkin. Shuning uchun logout'da token xotiradan o'chiriladi.
4. **"Hamma qurilmalardan chiqish"** (`logout-all`) va parol almashtirish boshqa qurilmalardagi sessiyalarni yopadi.
   Joriy sessiya qoladi.
5. **Saqlash.** Access token faqat xotirada (state) saqlanadi, `localStorage` ga yozilmaydi. Refresh token
   HttpOnly cookie'da: frontend uni ko'rmaydi va saqlamaydi. Sahifa yangilanganda frontend avval refresh'ni
   chaqiradi va cookie bo'lsa, sessiya tiklanadi.

---

## 5. Rollar va ruxsatlar

Ruxsat ikki darajada beriladi: **tizim roli** (auth'da) va **domen ichidagi lavozim** (core/inspector'da).

### Tizim roli (`role`, tokenda)

| Rol | Kim | Frontend kabineti |
|---|---|---|
| `user` | Tashkilot xodimi (rahbar, hisobchi) | Tashkilot kabineti: hisobot to'ldirish va yuborish |
| `inspector` | Statistika boshqarmasi xodimi | Inspektor kabineti: hisobotlarni tekshirish |
| `analyst` | Faqat o'qiydi | Analitika, dashboard |
| `admin` | Tizim administratori | Boshqaruv (asosan `/admin/` panelda) |
| `service` | Tashqi tizim (integratsiya) | UI yo'q |

### Tashkilot ichida (estat-core)

Bitta `user` **bir nechta tashkilotga** a'zo bo'lishi mumkin (masalan, bir hisobchi bir nechta korxonaga xizmat
qiladi). Har a'zolikda lavozim bor: `manager` (rahbar), `accountant` (hisobchi), `employee` (vakolatli xodim).
UI'da tashkilot tanlash (organization switcher) kerak bo'ladi.

### Inspektor (estat-inspector-service)

- Inspektor bitta **boshqarmaga** (Department) tegishli. Boshqarma bir hududni (SOATO prefiksi) yoki,
  markaziy apparat bo'lsa, butun respublikani qamraydi.
- Lavozimlar: `inspector` (biriktirilgan hisobotlarni tekshiradi), `senior` (boshqalarga hisobot biriktira oladi),
  `head` (boshqarmadagi hamma narsani ko'radi).
- **Scope:** inspektorga soha, forma va hudud bo'yicha cheklov qo'yilishi mumkin. Scope bo'lmasa, u boshqarmasining
  butun hududini ko'radi. Filtrlashni backend qiladi: frontend kelgan ro'yxatni ko'rsatadi.

---

## 6. Domen modeli

```
 SPRAVOCHNIKLAR (core)            FORMA TUZILMASI (core)
 ─────────────────────            ──────────────────────────────────────────────
 Region   (hudud, SOATO)          Form ("1-korxona", barqaror)  ── Period, Sphere
 Sphere   (soha)                   └─ FormVersion (yil bo'yicha tuzilma, draft/published/archived)
 Period   (davr: Yillik,               └─ FormSection (bo'lim = bitta jadval; fixed / dynamic)
           I chorak, Yanvar...)             ├─ FormColumn (ustun: g1, g2 ... turi, birligi, klassifikatori)
 CodeGroup (klassifikator)                  └─ FormRow    (satr: 101, 102 ... yoki qolip)
  └─ Code  (element: OKED, mahsulot...)  FormSchedule (yil+davr: ochilish sanasi, muddat)

 TASHKILOT (core)                  HISOBOT (core)
 ────────────────                  ────────────────────────────────────────────────
 Organization (STIR + OKPO)        Report  (tashkilot + forma + yil + davr, holati bilan)
  ├─ OrganizationMember ─ user_id   ├─ ReportSection (bo'lim ma'lumoti)
  └─ OrganizationCode               │    └─ ReportRow  (satr; kataklar values = {"g1": .., "g2": ..})
                                    ├─ ReportCellComment (inspektorning katakka izohi)
 Notification (tashkilotga,         ├─ ReportEvent       (tarix: kim, qachon, nima qildi)
   kerak bo'lsa hisobotga bog'liq)  └─ ReportSubmission  (har yuborishning to'liq nusxasi)

 INSPEKTOR (inspector-service)     FOYDALANUVCHI (auth)
 ─────────────────────────────     ────────────────────
 Department (boshqarma, hudud)      User (username, F.I.Sh., rol, til...)
  └─ Inspector ─ user_id             └─ identities (ERI / OneID bog'lanishlari)
       └─ InspectorScope
```

### Asosiy tushunchalar

- **Form va FormVersion.** `Form` yillar davomida bir xil qoladi (kod, nom, davr). Uning jadval tuzilmasi esa
  har yili o'zgarishi mumkin, shuning uchun tuzilma `FormVersion` da turadi. Hisobot qaysi versiya bilan
  to'ldirilganini eslab qoladi. Frontend jadvalni **hisobotning versiyasi** bo'yicha chizadi.
- **Davr (Period).** Har forma bitta davrga bog'langan (Yillik, I chorak, Yanvar ...). Davrning turi bor
  (oylik, choraklik, yillik ...). Hisobot = tashkilot + forma + **yil** + davr, bu to'rtlik takrorlanmaydi.
- **Bo'lim turlari.**
  - `fixed`: satrlar oldindan belgilangan (101, 102 ...). Foydalanuvchi faqat kataklarni to'ldiradi.
  - `dynamic`: foydalanuvchi satr qo'shadi. Har satr kodi klassifikatordan tanlanadi (mahsulot, mamlakat ...).
    Satr shabloni `FormRow.kind = template`.
  - `has_children`: satr ichida ichki satrlar ochiladi. Ularning ustunlari alohida (`scope = child`).
- **Ustun kalitlari.** Ustun kalitlari `g1`, `g2` ... (rasmiy formadagi "графа N"). Ustun ta'rifi
  (`value_type`: number / text / code / bool / date, `precision`, `unit`, `mode`) inputni tanlash va
  validatsiya uchun ishlatiladi.
- **Katak holati (`mode`).** Qiymatlar: `editable` (to'ldiriladi), `readonly` (faqat o'qish), `auto` (hisoblanadi),
  `closed` (yopiq, "x"). Ustun ta'rifidan farq qiladigan kataklar `FormRow.cells` da beriladi
  (masalan, aniq bir satrda g3 yopiq). Natija = ustun ta'rifi + satr ustidan yozgan farqlar.
- **Satrning barqaror ID'si (`row_uid`).** Har bir hisobot satrida UUID bo'ladi (kelishilgan, hali yozilmagan).
  - Dynamic yoki ichki satr qo'shilganda UUID'ni **frontend** yaratadi (UUIDv7) va server uni saqlaydi.
  - Belgilangan (fixed) satrlarga UUID'ni server beradi.
  - `row_index` faqat ko'rsatish tartibi. Satr o'chirilsa yoki tartibi o'zgarsa, `row_index` siljiydi,
    `row_uid` esa o'zgarmaydi.
  - Xatolar, warning tasdiqlari, inspektor izohlari va `412` dagi birlashtirish satrni **faqat `row_uid`
    bo'yicha** topadi.
  - Ichki satr ota satriga `parent_uid` orqali bog'lanadi.
  - Server klient yuborgan `row_uid` ni tekshiradi (frontendga ta'siri yo'q, bu backend ichki qoidasi):
    - UUID formatida bo'lishi kerak;
    - hisobot ichida takrorlanmasligi kerak;
    - bazada bor `row_uid` faqat o'sha hisobot va bo'limga tegishli bo'lishi kerak (satrni boshqa hisobotga
      "ko'chirib" bo'lmaydi);
    - fixed satrning `row_uid` sini klient yaratmaydi;
    - noma'lum yangi `row_uid` faqat dynamic yoki ichki satr uchun qabul qilinadi.

    Buzilsa, `422 validation_error` qaytadi.
- **Katak qiymatlari tiplangan.** `ReportRow.values` = `{"g2": 1250.5, "g3": "0101", "g7": true}`. Son JSON number
  bo'lib keladi, klassifikator kod (string), sana `YYYY-MM-DD`. Bo'sh katak kalit sifatida umuman bo'lmaydi.
  Server qiymatni ustun turi bo'yicha tekshiradi: yopiq katakka yoki noto'g'ri turdagi qiymatga xato qaytaradi.
- **Yuborish tarixi.** Hisobot har yuborilganda `attempts` oshadi va to'liq nusxa saqlanadi. Inspektor
  qayta yuborilgan hisobotda nima o'zgarganini ko'ra oladi.

---

## 7. Hisobot hayot sikli

```
                 ┌──────────── qaytarib olish ────────────┐
                 ▼                                         │
   ┌────────┐ yuborish ┌───────────┐ inspektor oldi ┌──────┴────┐ qabul ┌──────────┐
   │ draft  ├─────────►│ submitted ├───────────────►│ in_review ├──────►│ accepted │
   └────▲───┘          └─────▲─────┘                └──┬───▲────┘       └────┬─────┘
        │                    │       inspektor qaytardi │   │ qayta ochish    │
        │                    └──────────────────────────┘   └─────────────────┘
        │                                     │ rad etish     (faqat inspektor/admin)
        │  tuzatish                     ┌─────▼────┐
        └───────────────────────────────┤ rejected ├──── qayta yuborish ──► submitted
                                        └──────────┘
```

| Holat | Ma'nosi | Kim tahrirlay oladi |
|---|---|---|
| `draft` | Tashkilot to'ldiryapti | Tashkilot |
| `submitted` | Yuborildi, inspektor kutilmoqda | Hech kim (tashkilot qaytarib olishi mumkin) |
| `in_review` | Inspektor ko'rib chiqmoqda | Hech kim |
| `rejected` | Qaytarildi: katak izohlari va xulosa bor | Tashkilot (tuzatadi va qayta yuboradi) |
| `accepted` | Qabul qilindi | Hech kim |

Ruxsat etilmagan o'tishni backend rad etadi. Masalan, qabul qilingan hisobotni tashkilot tahrirlay olmaydi.
Frontend tugmalarni holatga qarab ko'rsatadi yoki yashiradi. Yakuniy tekshiruvni esa backend qiladi.

Har bir harakat (`created`, `updated`, `submitted`, `assigned`, `accepted`, `rejected`, `commented` ...) tarixga
yoziladi. Shu tarix "Hisobot tarixi" timeline'ini chizish uchun ishlatiladi.

Bildirishnomalar (`Notification`) tashkilotga yuboriladi. Ularning turi: `report_status`, `warning`, `announcement`.
Darajasi: `info`, `success`, `warning`, `danger` (UI rangi uchun).

---

## 8. Umumiy kelishuvlar

### Paginatsiya
Ro'yxatlar bir xil formatda keladi:
```json
{ "results": [...], "count": 134, "page": 1, "total_pages": 6 }
```
So'rov parametrlari: `?page=1&page_size=25` (`page_size` eng ko'pi 500).

### Xatolar
Barcha servislar xatoni bitta formatda qaytaradi (kelishilgan; har servisning `app/estat_common/` idagi umumiy handler orqali):

```json
{ "code": "rule_violation", "detail": "Hisobotda 3 ta xato bor", "errors": [ ... ], "request_id": "..." }
```

- `code` har doim bor. Frontend xatoni **faqat `code` bo'yicha** ajratadi, `detail` matnini ishlatmaydi.
- `errors` faqat ro'yxatli xatolarda bo'ladi.

| HTTP | `code` | Ma'nosi | `errors` ichida |
|---|---|---|---|
| 422 | `validation_error` | So'rov sxemasi noto'g'ri (FastAPI/Pydantic) | `{loc, msg, type}` |
| 422 | `rule_violation` | Forma qoidalari buzilgan (10.5) | Katak darajasidagi xatolar |
| 422 | `warnings_not_acknowledged` | Tasdiqlanmagan warning bor (10.5) | Tasdiqlanmagan warning'lar |
| 412 | `version_conflict` | Bo'limni boshqa xodim o'zgartirgan (10.2) | - |
| 409 | `invalid_status` | Hisobot holati bu amalga ruxsat bermaydi | - |
| 401 | `not_authenticated`, `token_expired`, `totp_required`, `totp_invalid` | Autentifikatsiya | - |
| 403 | `permission_denied` | Rol yoki lavozim yetmaydi | - |
| 404 | `not_found` | Topilmadi yoki ko'rishga ruxsat yo'q | - |
| 429 | `throttled` | Juda ko'p urinish (`Retry-After` sarlavhasi bilan) | - |

> estat-core bu formatda qaytaradi (2026-11-17). estat-auth va estat-inspector-service'da hozircha faqat
> `totp_required` kabi bir nechta joyda `code` bor, qolgan xatolar `{"detail": ...}` ko'rinishida.
> Qo'shimcha kodlar: `428 precondition_required` (saqlashda `If-Match` yo'q), `401 token_expired`.

### Tillar
- Interfeys tili foydalanuvchi profilida saqlanadi (`language`).
- Ma'lumot nomlari (forma, davr, hudud, soha, bo'lim, ustun, satr, boshqarma) **5 tilda** keladi:
  `uz` (lotin), `cyr` (o'zbek kirill), `ru`, `kr` (qoraqalpoq), `en`. Faqat `uz` majburiy.
  Tanlangan tilda nom bo'lmasa, `uz` ko'rsatiladi.
- Bu maydonlarning API'dagi aniq ko'rinishi Swagger'da beriladi.
- **`Accept-Language`.** `cyr` va `kr` standart til tegi emas, shuning uchun frontend BCP 47 teglarini yuboradi.
  Server ularni ichki kodga o'giradi:

  | Ichki kod | `Accept-Language` |
  |---|---|
  | `uz` | `uz-Latn` (yoki `uz`) |
  | `cyr` | `uz-Cyrl` |
  | `ru` | `ru` |
  | `kr` | `kaa` (qoraqalpoq, ISO 639-3) |
  | `en` | `en` |

  Noma'lum teg kelsa, `uz` ishlatiladi. Sarlavha bo'lmasa, profildagi til olinadi. Profildagi `language` ham
  shu 5 ta ichki koddan biri bo'ladi (hozir faqat `uz/ru/en`, kengaytiriladi).

### Sana va vaqt
- Vaqt ISO 8601 formatida, UTC bilan keladi (`2026-11-17T08:30:00Z`). Mahalliy vaqtga (Toshkent, UTC+5)
  frontend o'giradi.
- Sana `YYYY-MM-DD` formatida keladi.

### Fayllar
- Fayllar MinIO'da (S3) saqlanadi. Backend vaqtinchalik **presigned URL** beradi (`url`, `expires_in`, 1 soat).
  Fayl shu URL'dan to'g'ridan-to'g'ri yuklab olinadi.
- URL'ni keshda uzoq saqlamaslik kerak: muddati o'tsa, yangisi so'raladi.

### Real-time
- Gateway'da WebSocket yo'li tayyor: `/core/ws/...`. Hozircha unda endpoint yo'q. Bildirishnomalar keyinroq
  shu yerga ulanadi. Ungacha frontend ularni oddiy so'rov bilan oladi (polling).

### CORS
Prod'da frontend (`<domen>`) va API (`api.<domen>`) har xil origin. Brauzer faqat CORS ruxsat bergan
sarlavhalarni frontendga ko'rsatadi. Barcha servislar quyidagicha sozlanadi:

| Sozlama | Qiymat |
|---|---|
| `Access-Control-Allow-Origin` | Faqat `CORS_ORIGINS` dagi aniq domenlar (`*` emas) |
| `Access-Control-Allow-Credentials` | `true` (refresh cookie uchun, 10.4) |
| `Access-Control-Allow-Headers` | `Authorization, Content-Type, Accept, Accept-Language, If-Match, If-None-Match, X-Request-ID` |
| `Access-Control-Expose-Headers` | `ETag, X-Request-ID, Retry-After, Location` |

> Hozir servislarda `If-Match`, `If-None-Match`, `X-Request-ID` ruxsat etilmagan va `Expose-Headers` umuman yo'q.
> Lock (10.2) bilan birga qo'shiladi: ularsiz brauzer `ETag` ni frontendga bermaydi.

### X-Request-ID
- Gateway har so'rovga `X-Request-ID` beradi. Agar frontend o'zi yuborgan bo'lsa, o'shani ishlatadi.
- ID servisga uzatiladi, javobda qaytadi va barcha servislar loglarida (gRPC chaqiruvlarida ham) yoziladi.
- Frontend xato oynasida shu ID'ni ko'rsatadi ("Murojaat raqami: ..."). Qo'llab-quvvatlash xizmati muammoni
  loglardan shu ID bo'yicha topadi.

### Matnlardagi HTML
- Forma, bo'lim, satr va ustun sarlavhalari asosan oddiy matn. Rasmiy formalarda faqat kichik belgilash bo'ladi:
  ruxsat etilgan teglar `b, i, u, sup, sub, br`.
- Server saqlashda (admin va import) boshqa teglarni olib tashlaydi.
- Frontend ham shu ro'yxat bilan sanitize qilib chiqaradi (masalan DOMPurify bilan). Hech qachon xom
  `innerHTML` ishlatilmaydi.

---

## 9. Frontend tuzilishi bo'yicha tavsiya

```
src/
├── api/
│   ├── http.ts          # bitta axios/fetch instance: baseURL, Bearer, 401 → refresh (bitta navbat)
│   ├── auth.ts          # /auth/api/v1/...
│   ├── core.ts          # /core/api/v1/...
│   └── inspector.ts     # /inspector/api/v1/...
├── stores/
│   ├── session          # access (faqat xotirada), user (me), role; refresh cookie'da, bu yerda yo'q
│   └── organization     # tanlangan tashkilot (user bir nechta tashkilotda bo'lishi mumkin)
├── modules/
│   ├── auth             # login, TOTP, parolni almashtirish (must_change_password)
│   ├── organization     # tashkilot kabineti: formalar ro'yxati, hisobotlar, bildirishnomalar
│   ├── report-editor    # FormVersion tuzilmasi bo'yicha jadvalni chizish, kataklarni tekshirish, yuborish
│   ├── inspector        # tekshiruv navbati, katak izohlari, qabul / rad etish, tarix
│   └── analytics        # analyst roli
└── i18n/                # uz, cyr, ru, kr, en
```

- Har servis uchun base URL alohida sozlanadi (`VITE_AUTH_URL`, `VITE_CORE_URL`, `VITE_INSPECTOR_URL`).
  Local'da hammasi bitta origin bo'lgani uchun bular nisbiy yo'l bo'ladi (`/auth`, `/core`, `/inspector`).
- Kabinet tanlash tokendagi `role` bo'yicha bo'ladi: `user` → tashkilot, `inspector` → inspektor,
  `analyst` → analitika.
- **Hisobot muharriri eng katta qism.** U `FormVersion → FormSection → FormColumn/FormRow` tuzilmasini olib,
  jadvalni dinamik chizishi kerak. Bitta forma uchun alohida komponent yozilmaydi: tuzilma ma'lumot sifatida
  keladi, yangi forma qo'shish uchun frontendda kod o'zgarishi kerak bo'lmasligi kerak.

---

## 10. Kelishilgan yechimlar (hali yozilmagan)

Bu bo'limdagi narsalar frontend savollari bo'yicha kelishilgan arxitektura. Ular backendda hali amalga
oshirilmagan. Aniq maydon nomlari amalga oshirilganda Swagger'da paydo bo'ladi.

### 10.1. Forma qoidalari (FormRule)

Eski tizimda qoidalar har forma va har yil uchun alohida JS fayl edi (~5 150–5 274 ta `logic_*.js`;
`stat_backend`, `new_stat_backend` va `new_version` nusxalarida son har xil). Ular umumiy `estat_logic.js`
(EL v1.2) kutubxonasi ustida yozilgan. Server bu qoidalarni bilmasdi, shuning uchun brauzerdagi tekshiruvni
chetlab o'tish mumkin edi. Endi qoidalar **ma'lumot** bo'ladi va serverda ham bajariladi.

#### Format: EL spec, JSON Logic emas

EL v1.2 allaqachon deklarativ spec. Unda E-Stat uchun kerak bo'lgan, lekin JSON Logic'da yo'q imkoniyatlar bor:
- satr va ustun oraliqlari (`'206-211'`, `'77*'`, `'g2-g6'`);
- har satr yoki ustun bo'yicha takrorlash (`each`);
- agregat va shartli yig'indi (`agg` + `where`);
- jadvaldan qiymat olish (`lookup`);
- taqqoslashda tolerantlik (`tol`).

JSON Logic'ni bularning hammasi uchun custom operatorlar bilan kengaytirish kerak bo'lardi. Bundan tashqari
uning Python kutubxonasi 2018-yildan beri yangilanmagan. Shuning uchun **qoida formati EL spec'ning o'zi**
(JSON ko'rinishida). Yangi spec o'ylab topilmaydi va eski fayllarni o'girish mexanik ish bo'ladi.

- core'da `FormRule` jadvali `FormVersion` ga bog'lanadi. Har qatorda bitta EL spec, uning turi (`kind`),
  tartibi, `severity` va 5 tildagi matni saqlanadi. Frontend qoidalarni forma tuzilmasi bilan birga oladi.
- Bitta qoida ikki joyda bajariladi:
  - **frontendda** EL dvijoki (TypeScript) katak o'zgarganda darhol tekshiradi va hisoblaydi;
  - **backendda** shu spec'ning Python implementatsiyasi saqlash, validatsiya va yuborishda ishlaydi.
    Server natijasi yakuniy hisoblanadi.

#### Turlar (`kind`)

| `kind` | Eski EL | Vazifasi |
|---|---|---|
| `check` | `EL.check` | Shart buzilsa `error` yoki `warning` beradi |
| `calc` | `EL.calc` | Katakka hisoblangan qiymat yozadi (yig'indi, nisbat, boshqa bo'lim/davrdan ko'chirish) |
| `lock` | `EL.lock` | Katakni bloklaydi yoki ochadi (doimiy yoki shartli, tozalash bilan) |
| `oneOf` | `EL.oneOf` | Satrda faqat bitta tanlov qoldiradi, qolganlarini bloklaydi |
| `sanitize` | `EL.sanitize` | Manfiy sonni taqiqlaydi, kasr xonalarini to'g'rilaydi |
| `unique` | `EL.dedupe` | Dynamic bo'limda satr kodi takrorlanmasligi (~29 forma). Serverda bu xato, jimgina o'chirish emas |
| `sections` | `EL.sections` | Bo'lim tablarini ma'lumotga qarab ko'rsatadi yoki yashiradi |
| `required` | yangi | Shartli majburiylik: "g3 to'ldirilsa, g4 ham majburiy" |
| `visible` | yangi | Satrni shart bo'yicha ko'rsatadi yoki yashiradi |

Ro'yxat yopiq emas: o'girish paytida eski fayllarda yangi pattern topilsa, yangi `kind` qo'shiladi.

> Amalda (estat-core, `docs/form-rules.md`): server `lock` ni faqat `clear: true` bo'lganda majburlaydi (katak
> tozalanadi); oddiy bloklash faqat frontendda, chunki bunday katakni ko'pincha frontend o'zi to'ldiradi.
> `sections` / `visible` serverda ishlatilmaydi. O'girishda qo'shilgan operator: `startsWith`.

#### Murojaatlar (katak termi)

Eski EL'da boshqa bo'limga faqat `EL.load` orqali alohida manba sifatida murojaat qilinardi. Ichki satrlarga
(`sub-row`) esa umuman murojaat qilib bo'lmasdi. Yangi spec'da katak termi kengaytiriladi:

| Kalit | Ma'nosi | Standart qiymat |
|---|---|---|
| `src` | Manba: `cur`, `prev_year`, `prev_period` (10.3) | `cur` |
| `s` | Bo'lim kodi | Qoidaning o'z bo'limi |
| `r` | Satr kodi yoki oraliq (`201`, `[202, 204]`, `'206-211'`, `'77*'`, `'all'`) | `each` dagi joriy satr |
| `c` | Ustun (`g3`, `['g2','g4']`, `'g2-g6'`, `'all'`) | `each` dagi joriy ustun |
| `ch` | Ichki satrlar: `'*'` (hammasi) yoki tartib raqami (`1`, `'1-3'`) | Yo'q (ota satrning o'zi) |
| `parent` | `true` - ichki satr kontekstida ota satr katagi | - |

Misollar:
```jsonc
{ "s": "1", "r": "101", "c": "g3" }                         // boshqa bo'lim katagi
{ "src": "prev_year", "s": "2", "r": "201", "c": "g1" }      // o'tgan yilning shu davri
{ "agg": "sum", "of": { "c": "g2" }, "r": "201", "ch": "*" } // 201-satr ichki satrlari g2 yig'indisi
// each: { "rows": "201", "children": true } ichida:
{ "c": "g2" }                    // joriy ichki satr katagi
{ "parent": true, "c": "g2" }    // uning ota satri katagi
```

Agregatlarda ichki satrlar ota satr bilan birga sanalmaydi. Ular faqat `ch` ko'rsatilganda olinadi.

#### Qat'iy semantika (JS va Python bir xil natija berishi uchun)

| Masala | Qoida |
|---|---|
| Bo'sh katak | Arifmetikada `0`, `isFilled` tekshiruvlarida "bo'sh". Bo'sh katak hech qachon `null + 5 = NaN` holatiga olib kelmaydi |
| Tenglik | Faqat qat'iy: qiymatlar server tomonidan tiplangan (son - number, kod - string), `"1"` va `1` teng emas |
| Sonlar | Ikkala tomonda IEEE 754 double (JS `number`, Python `float`) |
| Taqqoslash | Absolyut va nisbiy tolerantlik birga ishlatiladi (pastda) |
| Yaxlitlash | Eski EL'dagi `roundTo` bilan aynan bir xil (pastda) |
| Aniqlanmagan qiymat (NA) | Nolga bo'lish, bo'sh `avg`/`min`/`max`, topilmagan `lookup` (pastda) |
| Hisoblash tartibi | `calc` qoidalari jadvaldagi tartibda, bog'liqlik bo'yicha. Sikl bo'lsa, qoida yuklanishda rad etiladi |

**Taqqoslash.** Eski EL'da faqat absolyut `EPS = 1e-9` bor edi. Katta sonlarda double'ning o'z xatosi bundan
katta. Masalan, `12345678901.1 + 0.2` natijasi `12345678901.3` dan ~10⁻⁶ ga farq qiladi (bu sonlarda double'ning qadami ~1.9·10⁻⁶) va to'g'ri hisobot
xato bilan qaytadi. Shuning uchun tolerantlik qiymatning kattaligiga qarab o'sadi:

```
d = max(1e-9, 1e-14 · max(|a|, |b|))                 // ABS_EPS = 1e-9, REL_EPS = 1e-14
a = b   ⇔  |a − b| ≤ tol + d        a != b  ⇔  |a − b| > tol + d
a > b   ⇔  a > b + d                a >= b  ⇔  a ≥ b − d
a < b   ⇔  a < b − d                a <= b  ⇔  a ≤ b + d
```

- `REL_EPS = 1e-14` taxminan 45 ulp. Bu ko'p qo'shiluvchili yig'indilarning yaxlitlash xatosini qoplaydi.
  Statistik qiymatlar (≤ 10¹³) uchun d ≤ 0.1 bo'ladi, ya'ni haqiqiy farqlar yashirinmaydi.
- `tol` (qoidada berilsa) faqat `=` va `!=` ga qo'shiladi, eski EL'dagi kabi.

**Yaxlitlash.** Eski qoidalar natijasi o'zgarmasligi uchun EL'dagi funksiya aynan takrorlanadi.
U half-away-from-zero emas, **half-up (+∞ tomonga)**. Manfiy sonlarda farq qiladi: `-2.5 → -2`.

```
JS:     roundTo(v, n) = Math.round((v + Number.EPSILON) · 10ⁿ) / 10ⁿ
Python: x = (v + 2.220446049250313e-16) · 10ⁿ;  r = floor(x);  if x − r ≥ 0.5: r += 1;  natija = r / 10ⁿ
```

Python'dagi `round()` (bank yaxlitlashi) va `Decimal` ishlatilmaydi. Yuqoridagi ifoda JS `Math.round` ta'rifini
(eng yaqin butun son, teng masofada +∞ tomonga) takrorlaydi. Natijalar bir xilligi test to'plamida chegaraviy
qiymatlar bilan tekshiriladi: `±x.5`, `0.49999999999999994`, `-0.5`, katta sonlar.

**Aniqlanmagan qiymat (NA).** Qiymatni hisoblab bo'lmasa, natija NA bo'ladi. NA bo'sh katakdan (`0`) farq qiladi.
Bu ham eski EL'dagi `NaN` xatti-harakatining aniq ta'rifi:

| Holat | Natija |
|---|---|
| `div` / `mod` da bo'luvchi `0` yoki NA | NA |
| `avg`, `min`, `max` - satr topilmadi | NA (`sum` va `count` esa `0`) |
| `lookup` jadvalda topilmadi va `default` yo'q | NA |
| NA bilan har qanday arifmetika | NA |
| `check`: taqqoslashning bir tomoni NA | Shart **baholanmaydi**: xato ham, o'tdi ham emas, qoida shu katak uchun o'tkazib yuboriladi |
| `when`: NA | `true` emas, qoida o'tkazib yuboriladi |
| `calc`: natija NA | Maqsad katak **bo'sh** qoladi (`emptyIfZero` dagi kabi) |

Jim o'tkazib yuborish eski xatti-harakatni saqlaydi, lekin yashirin qolmaydi: validate javobida bunday qoidalar
alohida ro'yxatda (`skipped: [{rule_id, section, row_uid, column, reason: "division_by_zero" | "empty_aggregate"
| "lookup_miss"}]`) qaytadi. Frontend uni ko'rsatmasligi mumkin, lekin inspektor va qoida yozuvchilar uchun
foydali.

Ikkala implementatsiya **umumiy test to'plami** bilan tekshiriladi. Test to'plami JSON fixture'lardan iborat:
`{spec, ma'lumot, kutilgan natija}`. JS va Python CI'da bitta to'plamni ishga tushiradi va natijalar bir xil
bo'lishi shart. Har eski formani o'girishda uning qoidalari shu to'plamga qo'shiladi.

#### Migratsiya
- Eski `logic_*.js` fayllarni o'girish bosqichma-bosqich, forma bo'yicha bo'ladi.
- Fayllar soni nusxalarda har xil (5 150 / 5 259 / 5 274). Qaysi nusxa haqiqiy manba ekani migratsiya
  boshida aniqlanadi (eng so'nggi ishlab chiqarishdagi nusxa).
- Qoidasi hali o'girilmagan forma ham ishlaydi: server faqat tur va katak tekshiruvini (`value_type`, `mode`) qiladi.
- `FormVersion.rules_status` maydoni qoidalar holatini ko'rsatadi:

  | Qiymat | Ma'nosi | Frontend |
  |---|---|---|
  | `none` | Qoidalar o'girilmagan | "Avtomatik tekshiruv yo'q" banneri |
  | `partial` | Bir qismi o'girilgan | "Avtomatik tekshiruv to'liq emas" banneri |
  | `complete` | Eski fayldagi barcha qoidalar o'girilgan va testdan o'tgan | Banner yo'q |

  Bu holatni admin belgilaydi. Inspektor ham uni ko'radi: `none` yoki `partial` formalarni qo'lda
  sinchiklab tekshiradi.

### 10.2. Bir vaqtda tahrirlash (optimistik lock)

Bitta hisobotni bir nechta xodim (rahbar, hisobchi) to'ldirishi mumkin. Ziddiyatni ushlash **bo'lim darajasida**
bo'ladi:

```
GET  bo'lim             → 200, ETag: "7"
PUT  bo'lim, If-Match: "7"
      ├─ versiya mos    → 200, ETag: "8"
      └─ versiya boshqa → 412 + bo'limning joriy ma'lumoti va versiyasi
```

- `ReportSection.version` faqat **foydalanuvchi kiritgan** kataklar o'zgarganda oshadi.
- `auto` kataklar (`calc` natijasi) versiyaga kirmaydi. Server boshqa bo'limdagi hisoblangan katakni qayta
  yozsa, o'sha bo'lim versiyasi oshmaydi va uni tahrirlayotgan xodim sababsiz `412` olmaydi. Frontend `auto`
  kataklarni o'zi hisoblaydi, server esa saqlashda baribir qayta hisoblab yozadi.
- `412` kelsa, frontend "boshqa xodim o'zgartirdi" deb ko'rsatadi. Keyin yangi ma'lumotni yuklaydi yoki farqni
  ko'rsatadi.
- Lock bo'lim darajasida bo'lgani uchun ikki xodim **turli bo'limlarni** bir vaqtda to'ldira oladi.
- `412` dagi birlashtirish satrlarni `row_uid` bo'yicha moslaydi (6-bo'lim), `row_index` bo'yicha emas.
- `ETag` va `If-Match` CORS'da ochilgan bo'lishi shart (8-bo'lim, CORS).

**Yuborish paytida boshqa xodimda saqlanmagan o'zgarish bo'lsa.** Server faqat saqlangan ma'lumotni biladi.
Boshqa xodimning brauzeridagi saqlanmagan o'zgarish yuborishga kirmaydi. Shuning uchun:

1. Yuboruvchining o'zida saqlanmagan bo'lim bo'lsa, frontend yuborishdan oldin uni saqlaydi
   (yoki yuborish tugmasi o'chiq turadi).
2. Yuborish so'rovida frontend o'zi ko'rgan bo'lim versiyalarini yuboradi: `section_versions: {"1": 7, "2": 3}`.
   Yuborish orasida biror bo'lim o'zgargan bo'lsa, server `412 version_conflict` qaytaradi. Yuboruvchi yangi
   ma'lumotni ko'rib, keyin qayta yuboradi. Shunday qilib, hech kim ko'rmagan ma'lumot yuborilib ketmaydi.
3. Hisobot yuborilgandan keyin boshqa xodim saqlamoqchi bo'lsa, `409 invalid_status` oladi. Frontend
   "hisobot yuborilgan, o'zgarishlaringiz saqlanmadi" deb ko'rsatadi.
4. Avtosaqlash (masalan 30 soniyada bir yoki bo'limdan chiqishda) saqlanmagan o'zgarishlar oynasini qisqartiradi.

### 10.3. Oldingi davr qiymatlari

Ko'p qoidalar joriy qiymatni o'tgan davr bilan solishtiradi (masalan, "o'tgan yilgi 1-ustunga teng bo'lishi kerak").
Bitta formada bir nechta manba kerak bo'lishi mumkin, shuning uchun manba **nomlangan** bo'ladi (eski `EL.load`
kabi).

| Manba | Ma'nosi |
|---|---|
| `prev_year` | O'tgan yilning shu davri (2026 I chorak → 2025 I chorak) |
| `prev_period` | Bir oldingi davr. Davr turi ichida `order` bo'yicha, yil chegarasidan o'tadi (2026 I chorak → 2025 IV chorak) |

Qoidada manba `src` bilan ko'rsatiladi: `{"src": "prev_year", "r": "201", "c": "g1"}`. Forma qaysi manbalarni
ishlatishi uning qoidalaridan aniqlanadi. Frontend faqat kerakli manbalarni so'raydi.

- **Versiya farqi.** Oldingi hisobot boshqa `FormVersion` da bo'lishi mumkin (satr yoki ustun kodlari o'zgargan).
  Moslashni **backend** qiladi: frontend har doim joriy versiya kodlarida ma'lumot oladi.
  - Kodlar bir xil bo'lsa, qiymat o'z-o'zidan mos keladi.
  - O'zgargan kodlar uchun yangi versiyada ixtiyoriy moslik jadvali (`prev_map`: eski kod → yangi kod) bo'ladi.
  - Mos kelmagan katak bo'sh qaytadi.
- **Qaysi holatdagi hisobot olinadi.** Birinchi navbatda `accepted`. U bo'lmasa, `submitted` yoki `in_review`
  olinadi. `draft` va `rejected` hech qachon olinmaydi. Javobda manba hisobotning holati (`status`) beriladi:
  qabul qilinmagan bo'lsa, frontend "oldingi hisobot hali tekshirilmagan" deb ogohlantiradi.
- Oldingi hisobot bo'lmasa (yangi tashkilot), manba bo'sh qaytadi va katak "bo'sh" qoidasi bo'yicha baholanadi.

### 10.4. Refresh token cookie'da

Brauzer uchun refresh token **HttpOnly cookie**'da beriladi. Shunda JavaScript uni o'qiy olmaydi va XSS bilan
o'g'irlab bo'lmaydi.

- Cookie: `HttpOnly; Secure; SameSite=Strict; Path=/auth/api/v1/auth/`.
- Login, refresh va logout javoblari cookie'ni o'rnatadi yoki tozalaydi. Frontend refresh tokenni umuman ko'rmaydi.
  Access token javob body'sida keladi va faqat xotirada saqlanadi.
- Prod'da `<domen>` va `api.<domen>` bitta sayt hisoblanadi, shuning uchun `SameSite=Strict` ishlaydi.
- Frontend auth so'rovlarini `credentials: 'include'` bilan yuboradi (CORS: 8-bo'lim).
- Mobil ilova va integratsiyalar uchun refresh'ni body'da yuborish varianti qoladi.
- **Grace oyna.** Tarmoq uzilsa, server refresh tokenni almashtirib bo'lgan, brauzer esa yangi cookie'ni olmagan
  bo'lishi mumkin. Shuning uchun almashtirilgan eski token **30 soniya** davomida qayta kelsa, sessiya yopilmaydi.
  Server o'sha almashtirishda chiqarilgan juftlikni qaytaradi. 30 soniyadan keyin eski token qayta kelsa, bu
  o'g'irlik belgisi hisoblanadi va sessiya yopiladi.
- **`Secure` va HTTP.** Brauzer `Secure` cookie'ni faqat HTTPS orqali saqlaydi. Istisno: `http://localhost`.
  - Prod va dev serverlar har doim HTTPS'da ishlaydi.
  - Local ishlab chiqishda `http://localhost:8088` ishlatiladi.
  - LAN IP orqali (`http://192.168...`) test qilish uchun auth `.env` da `AUTH_COOKIE_SECURE=0` qo'yiladi.
    Bu faqat `DEBUG=1` da ruxsat etiladi, prod'da servis ishga tushmaydi.

### 10.5. Validatsiya va warning'lar

- **Validate so'rovi.** Hisobot (yoki bitta bo'lim) uchun barcha qoidalarni saqlamasdan tekshiradi. "Tekshirish"
  tugmasi va yuborishdan oldingi oyna uchun ishlatiladi.
- **Xato katak darajasida.** Validate javobi ham, saqlash yoki yuborishdagi `422` ham bir xil formatda keladi:
  ```json
  { "code": "rule_violation", "detail": "...", "errors": [
      { "rule_id": 812, "severity": "error", "section": "2", "row_uid": "0193f0c2-...", "row_code": "201",
        "column": "g3", "message": "201-satr 3-ustun 200-satrdan oshmasligi kerak" }
  ] }
  ```
  Satr `row_uid` bo'yicha topiladi. `row_code` faqat ko'rsatish uchun beriladi.
  - `column` yoki `row_code` bo'lmasa, xato butun satr, bo'lim yoki hisobotga tegishli.
  - `message` foydalanuvchi tilida (`Accept-Language` yoki profildagi til).
- **Warning izoh bilan tasdiqlanadi.**
  - `error` bo'lsa, hisobot yuborilmaydi.
  - `warning` bo'lsa, yuborish mumkin, lekin har bir warning tasdiqlanishi kerak. Yuborish so'rovida
    `acknowledged: [{rule_id, section, row_uid, column, comment}]` keladi.
  - Qoidada `needs_comment: true` bo'lsa, izoh majburiy. Masalan: "o'tgan yilga nisbatan 50% dan ko'p o'sish -
    sababini yozing".
  - Tasdiqlanmagan warning bo'lsa, server `422 warnings_not_acknowledged` qaytaradi.
  - Izohlar yuborish nusxasida (`ReportSubmission`) saqlanadi va inspektor ularni ko'radi.

### 10.6. Rasmiy eksport (PDF / XLSX)

- Rasmiy hujjatni **backend** (core) yaratadi. U forma tuzilmasi va hisobot qiymatlaridan bitta shablon bilan
  quriladi. Frontend rasmiy hujjat generatsiya qilmaydi: shunda u har doim serverdagi ma'lumotga mos keladi.
- Generatsiya asinxron bo'ladi:
  ```
  POST eksport (hisobot, format)  → 202 { job_id, status: "queued" }, Location: <vazifa manzili>
  GET  <vazifa manzili>           → 200 { job_id, status, progress?, url?, url_expires_in?, error? }, Retry-After: 2
  ```
  - Vazifa manzili `POST` javobidagi `Location` sarlavhasida keladi. Frontend URL'ni o'zi yasamaydi.
    `Location` CORS `Expose-Headers` ga qo'shiladi.
  - `status`: `queued` → `running` → `done` yoki `failed`. `done` bo'lsa `url` (presigned, 1 soat) bor,
    `failed` bo'lsa `error` (`code` + matn) bor.
  - Frontend holatni `Retry-After` dagi oraliq bilan (2 soniya) so'raydi. WebSocket paydo bo'lgach, holat
    o'zi keladi va so'rash kerak bo'lmaydi.
  - `url` muddati o'tgan bo'lsa, vazifa holati qayta so'raladi: har javobda yangi presigned URL beriladi.
- Saqlash muddati:

  | Nima | Qancha saqlanadi |
  |---|---|
  | Vazifa yozuvi va fayl (qoralama yoki qabul qilinmagan hisobot) | 24 soat, keyin o'chiriladi (`GET` → `404`) |
  | Qabul qilingan hisobot eksporti | Hisobot qayta ochilmaguncha. Bir xil so'rov yangi vazifa yaratmaydi, tayyor `done` vazifani qaytaradi |
  | Presigned URL | 1 soat (qayta so'rab yangilanadi) |

- Bir foydalanuvchida bir vaqtda ko'pi bilan 3 ta faol vazifa bo'ladi. Ortig'i `429 throttled` oladi.
- Vazifani faqat uni yaratgan foydalanuvchi ko'radi. Boshqa foydalanuvchiga `404` qaytadi.
- Frontend o'zi uchun ekrandagi jadvalni oddiy CSV yoki XLSX qilib yuklashi mumkin, lekin bu rasmiy hujjat emas.

### 10.7. Klassifikatorlar bo'yicha qidiruv

- Klassifikator elementlari (OKED, TN VED, mahsulotlar, mamlakatlar ...) **serverda qidiriladi**:
  guruh (`slug`) + matn (kod prefiksi yoki nom, 5 tilda) + paginatsiya. Katta guruhlarda o'n minglab element bor.
- Kichik guruhlar (taxminan 500 tagacha element) bitta so'rovda to'liq olinadi va frontendda keshlanadi.
  Kesh `ETag` / `If-None-Match` bilan yangilanadi.
- Agar tashkilotga ruxsat etilgan elementlar cheklangan bo'lsa (`OrganizationCode`), qidiruv faqat ular ichida
  ishlaydi. Frontend buni alohida filtrlamaydi.

### 10.8. Analitika

- Analitika so'rovlari `ReportFact` jadvalidan ishlaydi: faqat qabul qilingan hisobotlar, hudud, OKED, davr va
  ko'rsatkich (bo'lim + satr + ustun) kesimida.
- Tayyor hisobot turlari bo'ladi: hududlar kesimida yig'indi, dinamika (yillar va davrlar), topshirish monitoringi
  (holatlar bo'yicha soni). Erkin SQL yoki erkin so'rov konstruktori bo'lmaydi.
- Kirish `analyst`, `admin` va inspektorlarga (o'z hududi doirasida) beriladi.
- Bosqich: hisobotlar API'sidan keyin.

### 10.9. Eski tizimdagi qo'shimcha modullar

| Modul | Eski tizimda | Yangi tizimda | Bosqich |
|---|---|---|---|
| **Yangiliklar** | Tashkilotning bildirishnomalar ro'yxati | `Notification` (`kind=announcement`) | Birinchi bosqich (model tayyor) |
| **Xarita** | 622/623-formalarda yer uchastkasi yoki nuqta belgilash | **Yo'q** (pastda) | Yangi versiyada bo'lmaydi |
| **Census** (biznesni ro'yxatga olish) | Alohida forma1/forma2, sertifikat, tashqi API | Alohida domen | Keyingi bosqich |
| **AI chat** | Faqat sahifa, backend mantig'i deyarli yo'q | Reja yo'q | Keyingi bosqich |

> **Xarita yangi versiyada yo'q.** Bu qaror qabul qilingan. Frontendda xarita sahifasi, xarita komponenti va
> MapLibre kerak emas. Backendda `geo` katak turi, tile proksi va hudud chegaralari (GeoJSON) bo'lmaydi.
> Eski `geo.Land`, `geo.OrganizationPoint` va `geo.Boundary` jadvallari yangi tizimga ko'chirilmaydi.
> 622/623-formalarning jadval qismi boshqa formalar kabi oddiy forma sifatida ishlaydi. Faqat ulardagi
> "Xaritani ochish" funksiyasi bo'lmaydi.

---

## 11. Hozirgi holat

| Qism | Holat |
|---|---|
| Gateway, auth (login, refresh, logout, me, foydalanuvchilar) | Tayyor |
| Spravochniklar (hudud, soha, davr), tashkilotlar | API bor |
| Inspektor servisi (boshqarmalar, inspektorlar) | API bor |
| Formalar: tashkilot formalari ro'yxati, forma tuzilmasi (T1, T3); eski formalarni import | API bor |
| Hisobot to'ldirish: yaratish, bo'limni saqlash, yuborish, qaytarib olish (T4–T6) | API bor (`estat-gateway/backend-forms-api.md` 9.4) |
| Hisobot tarixi (T7), klassifikator qidiruvi (T8) | API bor |
| Inspektor tekshiruvi: navbat, biriktirish, qabul / qaytarish / qayta ochish, katak izohlari, yuborishlar farqi; tashkilot bildirishnomalari; qabulda `report_facts` | API bor (estat-core `apps/review`, frontend uchun `docs/inspector-api.md`) |
| ERI (E-IMZO), OneID login | Rejada (modelda bor) |
| WebSocket | Yo'l tayyor, endpointlar keyinroq |
| Optimistik lock (bo'lim versiyasi, `If-Match`, `412`) | Tayyor (estat-core) |
| Forma qoidalari (FormRule): server dvijoki, T3'da qoidalar, saqlashda calc / sanitize, validate, yuborishda tekshiruv va warning tasdig'i | Tayyor (estat-core, `docs/form-rules.md`). O'girilgan: 602 (2025) 2-3 bo'limlar, `rules_status: partial`. Qolgan formalar - `none` |
| Oldingi davr qiymatlari (`src: prev_year / prev_period`) | Serverda bor (versiyalar orasidagi `prev_map` hali yo'q) |
| Refresh token cookie'da, grace oyna | Kelishilgan (10.4), yozilmagan. Hozircha refresh body'da yuboriladi |
| CORS (`If-Match`, `Expose-Headers`) | Tayyor (estat-core) |
| `X-Request-ID` | Kelishilgan (8-bo'lim), yozilmagan |
| Validate (`POST /reports/{id}/validate/`), warning tasdiqlash | Tayyor (estat-core) |
| Eksport (PDF / XLSX) | Kelishilgan (10.6), yozilmagan |
| Analitika | Kelishilgan (10.8), hisobotlar API'sidan keyin |
| `row_uid`, umumiy xato formati (`code`) | Tayyor (estat-core). Auth va inspector'da xato formati hali eski |
| `Accept-Language` teglari, `rules_status` | Kelishilgan (8, 10.1-bo'limlar), yozilmagan (`rules_status` hozir doim `none`) |
| Xarita | Yangi versiyada yo'q (10.9) |
| Census, AI chat | Keyingi bosqich |

API'ning hozirgi aniq holati har doim Swagger'da: `/auth/docs`, `/core/docs`, `/inspector/docs`.
