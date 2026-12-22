# Inspektor kabineti: frontend uchun API

Bu hujjat inspektor kabinetini qurish uchun yetarli bo'lishi kerak: qaysi ekran, qaysi endpoint, qanday javob,
qaysi tugma qachon ko'rinadi. Umumiy kelishuvlar (token, xato formati, paginatsiya) `ARCHITECTURE.md` da.
Hisobot jadvalini chizish (T3, T5) `backend-forms-api.md` da: inspektor ham aynan o'sha endpointlardan o'qiydi.

Base URL: `{VITE_CORE_URL}/api/v1` (local: `http://localhost:8088/core/api/v1`). Hamma endpoint token talab qiladi.
Swagger: `/core/docs`, `review` tegi.

---

## 1. Asosiy tushunchalar

### Kim inspektor

Tokendagi `role = inspector` yoki `admin`. Lekin rolning o'zi yetmaydi: inspektorning estat-inspector-service'da
**faol profili** bo'lishi kerak (boshqarma, lavozim). Profil yo'q yoki nofaol bo'lsa `/review/...` endpointlari
`403 permission_denied` qaytaradi. Frontend kabinetga kirganda birinchi bo'lib `GET /review/me/` ni chaqiradi.

### Kim nimani ko'radi (backend filtrlaydi)

| Kim | Ko'radi |
|---|---|
| admin | Hammasi |
| Markaziy apparat inspektori | Butun respublika |
| Boshqa inspektor | Boshqarmasi hududi: hisobot `soato` si boshqarma `region_code` bilan boshlanadi |
| `position = inspector` | Bundan tashqari **scope**: soha / forma / hudud bo'yicha cheklov (bo'lmasa - butun hudud) |
| `position = senior`, `head` | Scope'ga qaramaydi: boshqarmadagi hammasini ko'radi |

- Qoralama (`draft`) hisobotni inspektor umuman ko'rmaydi (tashkilot hali topshirmagan).
- Ko'rish doirasidan tashqaridagi hisobot `404 not_found` qaytaradi, ya'ni "bor-u, ruxsat yo'q" emas.
  Frontend ro'yxatda kelganini ko'rsatadi, o'zi filtrlamaydi.

### Lavozim va huquqlar

| Amal | inspector | senior | head | admin |
|---|:---:|:---:|:---:|:---:|
| O'ziga olish (assign) | ✓ | ✓ | ✓ | ✓ |
| Boshqa inspektorga biriktirish / qayta biriktirish | | ✓ | ✓ | ✓ |
| Navbatga qaytarish (unassign) - o'zinikini | ✓ | ✓ | ✓ | ✓ |
| Navbatga qaytarish - boshqanikini (o'z boshqarmasida) | | ✓ | ✓ | ✓ |
| Qabul / qaytarish / katak izohi | faqat biriktirilgan inspektor | ← | ← | ✓ (har qanday) |
| Qabul qilinganni qayta ochish | | | ✓ | ✓ |

**Tugmalarni `allowed_actions` bo'yicha ko'rsating.** Jadvalni frontendda qayta hisoblamang: `GET /reports/{id}/`
javobidagi `allowed_actions` aynan joriy foydalanuvchi uchun hisoblangan.

| `allowed_actions` | Tugma | Endpoint |
|---|---|---|
| `assign` | "Ko'rib chiqishga olish" | `POST /review/reports/assign/` |
| `assign_other` | "Inspektorga biriktirish" | `POST /review/reports/assign/` + `inspector_user_id` |
| `unassign` | "Navbatga qaytarish" | `POST /review/reports/{id}/unassign/` |
| `comment` | Katakka izoh qo'yish rejimi | `POST /review/reports/{id}/comments/` |
| `accept` | "Qabul qilish" | `POST /review/reports/{id}/accept/` |
| `reject` | "Tuzatishga qaytarish" | `POST /review/reports/{id}/reject/` |
| `reopen` | "Qayta ochish" | `POST /review/reports/{id}/reopen/` |

### Hisobot holatlari (inspektor nuqtai nazaridan)

```
 submitted ──assign──► in_review ──accept──► accepted
     ▲                  │   │                   │
     └────unassign──────┘   └──reject──► rejected        reopen (head/admin)
                                            │       accepted ──────► in_review
       tashkilot tuzatib qayta yuboradi ◄───┘
       (yana submitted, umumiy navbatga)
```

| Holat | Inspektor uchun ma'nosi | Rang (tavsiya) |
|---|---|---|
| `submitted` | Navbatda, hech kim olmagan | ko'k |
| `in_review` | Kimdir ko'rib chiqyapti (`inspector` maydonida kim) | sariq |
| `rejected` | Tashkilotga qaytarilgan, tuzatishini kutyapmiz | qizil |
| `accepted` | Qabul qilingan | yashil |

Qayta yuborilgan hisobot **umumiy navbatga** tushadi (`inspector = null`), oldingi inspektor avtomatik
biriktirilmaydi. Uni `attempts > 1` (yoki `?resubmitted=true` filtri) bo'yicha ajratib ko'rsating:
"2-urinish" belgisi.

---

## 2. Ekranlar va endpointlar

| Ekran | Endpointlar |
|---|---|
| Kabinetga kirish | `GET /review/me/` |
| Dashboard | `GET /review/summary/` |
| Navbat (yangi kelganlar) | `GET /review/reports/?status=submitted` |
| Mening hisobotlarim | `GET /review/reports/?status=in_review&assigned=me` |
| Barcha hisobotlar | `GET /review/reports/` + filtrlar |
| Hisobotni ko'rish | `GET /reports/{id}/`, `GET /forms/{form_id}/versions/{version_id}/` (T3), `GET /reports/{id}/sections/{code}/` (T5), `GET /reports/{id}/comments/`, `POST /reports/{id}/validate/` |
| "Nima o'zgardi" (qayta yuborilgan) | `GET /reports/{id}/diff/` |
| Yuborishlar tarixi, tasdiqlangan ogohlantirishlar | `GET /reports/{id}/submissions/` |
| Hisobot tarixi (timeline) | `GET /reports/{id}/events/` (T7) |
| Biriktirish oynasi | `GET /review/inspectors/` |

---

## 3. Endpointlar

### 3.1 `GET /review/me/` - inspektor profili

```json
{
  "user_id": 4128044,
  "is_admin": false,
  "department_id": 9,
  "department_name": "Andijon viloyati statistika boshqarmasi",
  "region_code": "1703",
  "is_central": false,
  "position": "inspector",
  "scopes": [
    {"sphere_id": null, "form_code": "1-korxona", "region_code": null},
    {"sphere_id": 12, "form_code": null, "region_code": "170340"}
  ],
  "can_assign_others": false,
  "can_reopen": false
}
```

- `region_code: null` - butun respublika (markaziy apparat yoki admin).
- `scopes` bo'sh - boshqarmaning butun hududi. Scope ichidagi maydonlar VA bilan, scope'lar o'zaro YOKI bilan
  ishlaydi. Faqat ma'lumot uchun ("Sizning ish doirangiz: ..."), frontend ular bo'yicha filtrlamaydi.
- `can_assign_others` - "Inspektorga biriktirish" tugmasi va inspektor tanlash oynasi kerakmi.
- `403 permission_denied` - inspektor profili yo'q yoki nofaol. "Administratorga murojaat qiling" sahifasi.
- **Admin** uchun profil shart emas: har doim `200`, `is_admin: true`, `is_central: true`, `position: "head"`,
  `department_id: null`.

**Boshqarmalar** (inspektor servisi, admin uchun "Biriktirish" oynasida boshqarma tanlash):
`GET {VITE_INSPECTOR_URL}/api/v1/inspectors/departments/?parent_id=...`, rollar `inspector` va `admin`.
`parent_id` berilmasa yuqori daraja keladi. Tuzilma daraxt: yuqorida markaziy apparat (`is_central: true`), uning
ostida viloyat / shahar boshqarmalari (`parent_id` = markaziy apparat id), kerak bo'lsa ularning ostida tuman
bo'limlari. Faqat faol boshqarmalar, nom bo'yicha tartiblangan.

Inspektorning ism-familiyasi bu yerda yo'q: u auth'da (`GET /auth/api/v1/users/me/`).

### 3.2 `GET /review/summary/` - dashboard

Query (hammasi ixtiyoriy): `year`, `period_id`, `form_id`, `sphere_id`.

```json
{
  "total": {"submitted": 14, "in_review": 3, "rejected": 2, "accepted": 120, "mine": 2},
  "by_form": [
    {"form_id": 12, "form_code": "602", "form_name": "Fermer xo'jaligi ...",
     "submitted": 5, "in_review": 1, "rejected": 0, "accepted": 40, "mine": 1}
  ]
}
```

- `mine` - menga biriktirilgan va hali ko'rib chiqilayotgan hisobotlar (`in_review`).
- Kartochka bosilganda ro'yxatga mos filtr bilan o'ting: `submitted` → `?status=submitted`,
  `mine` → `?status=in_review&assigned=me`, forma qatori → `&form_id=12`.

### 3.3 `GET /review/reports/` - hisobotlar ro'yxati

| Query | Ma'nosi |
|---|---|
| `status` | Takrorlanadi: `?status=submitted&status=in_review`. Berilmasa - qoralamadan boshqa hammasi |
| `assigned` | `me` - menga biriktirilgan, `none` - hech kimga |
| `inspector_user_id` | Aniq inspektorniki (senior/head uchun: "kimda nima bor") |
| `form_id`, `sphere_id`, `year`, `period_id` | Forma, soha, yil, davr |
| `soato` | Hudud prefiksi: `1703`, `1703401` |
| `oked` | Faoliyat turi prefiksi |
| `q` | STIR yoki OKPO boshi, yoki tashkilot nomidan bo'lak |
| `resubmitted` | `true` - qayta yuborilganlar (`attempts > 1`) |
| `ordering` | `submitted_at` (standart, eng eskisi birinchi - navbat tartibi), `-submitted_at`, `updated_at`, `-updated_at`, `deadline` |
| `page`, `page_size` | Standart 1 va 25, ko'pi bilan 200 |

```json
{
  "results": [
    {
      "id": 18,
      "status": "submitted",
      "attempts": 2,
      "year": 2025,
      "period": {"id": 9, "period_type": "annual", "number": 1, "name_uz": "Yillik", "name_ru": "Годовой", "...": "..."},
      "form": {"id": 12, "code": "602", "name": "Fermer xo'jaligi ...", "sphere_id": 12},
      "organization": {"id": 12, "inn": "309999003", "okpo": "99900003", "name": "Namuna savdo uyi"},
      "soato": "1703401",
      "oked": "47190",
      "deadline": "2026-02-15",
      "is_late": false,
      "submitted_at": "2026-11-18T05:22:45Z",
      "assigned_at": null,
      "reviewed_at": null,
      "inspector": null,
      "open_comments": 0
    }
  ],
  "count": 14, "page": 1, "total_pages": 1
}
```

- `inspector` - `{user_id, full_name}` yoki `null`. `full_name` auth vaqtincha ishlamasa `null` bo'lishi mumkin:
  unda "Inspektor #4128044" deb ko'rsating.
- `is_late` - muddatdan keyin yuborilgan (qizil belgi).
- `form.name` foydalanuvchi tilida keladi: so'rovga `Accept-Language: ru` qo'ysangiz ruscha.
- Ro'yxatda checkbox bilan bir nechtasini tanlab, birdan "Olish" qilish mumkin (3.5).

### 3.4 `GET /review/inspectors/` - biriktirish uchun inspektorlar

Faqat `can_assign_others = true` bo'lganlar uchun (aks holda `403`). senior/head - o'z boshqarmasi; admin -
`?department_id=9` majburiy.

```json
[
  {"user_id": 4128044, "full_name": "Yusupova Dilnoza Rustamovna", "position": "inspector", "in_review": 3},
  {"user_id": 4128050, "full_name": "...", "position": "senior", "in_review": 0}
]
```

`in_review` - hozir qo'lidagi hisobotlar soni: tanlash oynasida yuklamani ko'rsatish uchun.

### 3.5 `POST /review/reports/assign/` - olish / biriktirish

```json
{"report_ids": [18, 19, 20]}                                  // o'zimga olish
{"report_ids": [18], "inspector_user_id": 4128044}           // boshqaga (senior/head/admin)
```

Javob **har doim `200`** (bir nechtasi birdan bo'lgani uchun), har hisobot alohida:

```json
{
  "assigned": [18, 20],
  "failed": [
    {"id": 19, "code": "invalid_status", "detail": "Hisobotni boshqa inspektor ko'rib chiqmoqda"}
  ]
}
```

| `failed[].code` | Ma'nosi | UI |
|---|---|---|
| `not_found` | Yo'q yoki ish doirangizdan tashqarida | Ro'yxatni yangilang |
| `invalid_status` | Kimdir allaqachon olgan yoki holat mos emas | "Boshqa inspektor oldi" |
| `already_assigned` | Shu inspektorda turibdi | E'tiborsiz qoldiring |
| `out_of_scope` | Tanlangan inspektorning ish doirasiga kirmaydi | "Bu inspektor bu formani tekshirmaydi" |

So'rov darajasidagi xatolar: `403` (boshqaga biriktirishga huquq yo'q yoki boshqa boshqarma inspektori),
`422` (`inspector_user_id` faol inspektor emas).

- `submitted` hisobotni olish → `in_review`, tashkilotga "ko'rib chiqish uchun olindi" bildirishnomasi ketadi.
- `in_review` hisobotni boshqa inspektorga o'tkazish (faqat senior/head/admin) - holat o'zgarmaydi.
- Ikki inspektor bir vaqtda bitta hisobotni olsa: biri `assigned`, ikkinchisi `failed: invalid_status`.

### 3.6 `POST /review/reports/{id}/unassign/` - navbatga qaytarish

Body yo'q. `in_review` → `submitted`, `inspector = null`. O'zinikini har kim; boshqanikini senior/head (o'z
boshqarmasi) va admin. Javob - `ReportOut` (4-bo'lim).

### 3.7 `POST /review/reports/{id}/accept/` - qabul qilish

```json
{"comment": "Qabul qilindi"}                                  // izoh ixtiyoriy
{"comment": "Qoidadagi xato eskirgan, tekshirildi", "ignore_errors": true}
```

- Server forma qoidalarini **qayta tekshiradi**. Odatda xato bo'lmaydi (xatoli hisobot yuborilmaydi), lekin
  yuborilgandan keyin qoidalar o'zgargan bo'lishi mumkin. Xato bo'lsa
  `422 rule_violation` va `errors` (validate bilan bir xil format, 3.11). Inspektorga xatolarni ko'rsating va
  "Baribir qabul qilish" tugmasini bering: `ignore_errors: true` + kamida 10 belgili izoh.
- Qabul qilinganda: barcha ochiq katak izohlari yopiladi, ko'rsatkichlar analitikaga yoziladi, tashkilotga
  "qabul qilindi" bildirishnomasi ketadi.
- Javob - `ReportOut`, `status: accepted`.

### 3.8 `POST /review/reports/{id}/reject/` - tuzatishga qaytarish

```json
{"comment": "104-satrni tuzating, izohlarga qarang"}
```

- `comment` majburiy, kamida 10 belgi (aks holda `422 validation_error`). Tashkilot uni `review_comment` da
  ko'radi.
- Katak izohlarini (3.9) **qaytarishdan oldin** yozing: tashkilot ularni qaytarilgan zahoti ko'radi.
- Holat `rejected`, tashkilotga "qaytarildi" bildirishnomasi (qizil) ketadi.

### 3.9 Katak izohlari

Izoh aniq katakka bog'lanadi: bo'lim kodi + satr `row_uid` + ustun kaliti. `row_uid` va ustun T5 javobidan
olinadi, ya'ni jadvaldagi katak bosilganda frontend shu uchlikni biladi.

**Yozish** - `POST /review/reports/{id}/comments/` (`allowed_actions` da `comment` bo'lsa):

```json
{"section": "form_602_3", "row_uid": "87f5c10b-6e3e-4e10-a4f9-39027156b474", "column": "g2",
 "comment": "104-satr qiymati 105-satrga mos emas"}
```

Javob `201`:

```json
{
  "id": 10, "section": "form_602_3", "row_uid": "87f5c10b-...", "row_code": "104", "column": "g2",
  "comment": "104-satr qiymati 105-satrga mos emas",
  "author": {"user_id": 4128044, "full_name": "Yusupova Dilnoza Rustamovna"},
  "is_resolved": false,
  "created_at": "2026-11-18T05:22:44Z", "updated_at": "2026-11-18T05:22:44Z"
}
```

Xatolar: `404` - bo'lim yoki satr yo'q; `422` - bu bo'limda bunday ustun yo'q; `409` - hisobot `in_review` emas;
`403` - hisobot sizga biriktirilmagan.

**O'zgartirish** - `PATCH /review/reports/{id}/comments/{comment_id}/`:
`{"comment": "yangi matn"}` (faqat muallif) yoki `{"is_resolved": true}` (biriktirilgan inspektor: "tuzatilgan").

**O'chirish** - `DELETE /review/reports/{id}/comments/{comment_id}/` → `204` (muallif yoki admin).

Uchalasi ham faqat `in_review` holatida ishlaydi.

**O'qish** - `GET /reports/{id}/comments/?open=true` (hisobotni ko'ra oladigan har kim):

- Javob - `CommentOut` massivi, bo'lim tartibida.
- `open=true` bo'lsa faqat yopilmaganlari keladi.
- Tashkilot xodimi inspektor **hozir yozayotgan** izohlarni ko'rmaydi. Ular hisobot qaytarilganda ko'rinadi, shu
  sababli izohni yozib, keyin tahrirlash xavfsiz.

**Jadvalda ko'rsatish.** Izohlarni `(section, row_uid, column)` bo'yicha guruhlang. Izohi bor katakni belgi bilan
ajrating (masalan, burchakda qizil uchburchak), bosilganda izohlar chiqsin. Yon panelda "Izohlar (3)" ro'yxati
bo'lsin, bosilganda shu katakka o'tsin. `row_code` faqat ko'rsatish uchun: katakni har doim `row_uid` bo'yicha
toping (dinamik satrlar tartibi o'zgarishi mumkin).

### 3.10 `POST /review/reports/{id}/reopen/` - qayta ochish

```json
{"comment": "Qayta tekshirish kerak: viloyat ma'lumoti bilan farq"}
```

- Faqat head va admin (`allowed_actions` da `reopen`).
- `accepted` → `in_review`. Hisobot ochgan kishiga biriktiriladi, analitikadagi ko'rsatkichlari olib tashlanadi.
- Keyin odatdagidek qabul qilinadi yoki qaytariladi, yoki boshqa inspektorga biriktiriladi.

### 3.11 Hisobotni ko'rish (mavjud endpointlar)

Inspektor hisobotni tashkilot ko'radigan endpointlar bilan, faqat o'qish rejimida ochadi:

1. `GET /reports/{id}/` - holat, bo'limlar, `allowed_actions`, `inspector`, `review_comment`, `open_comments`.
2. `GET /forms/{form_id}/versions/{form_version_id}/` (T3) - jadval tuzilmasi va qoidalar.
3. `GET /reports/{id}/sections/{code}/` (T5) - ma'lumot. Inspektorga `editable: false`: inputlarni o'chirib
   qo'ying va `PUT` qilmang.
4. `POST /reports/{id}/validate/` - "Tekshirish" tugmasi: forma qoidalari bo'yicha xato va ogohlantirishlar,
   katak darajasida (`section` + `row_uid` + `column`). Natija bazaga yozilmaydi.
5. `GET /reports/{id}/events/` (T7) - timeline.

`rules_status` (`none` / `partial`) bo'lsa ogohlantiring: "Bu formaning avtomatik tekshiruvi to'liq emas,
qo'lda tekshiring".

### 3.12 `GET /reports/{id}/submissions/` - yuborishlar

```json
[
  {
    "attempt": 1,
    "created_at": "2026-11-17T13:00:53Z",
    "submitted_by": {"user_id": 4128047, "full_name": "Toshtonov Avazbek"},
    "comment": "Yuborildi",
    "warnings": [
      {"rule_id": 16, "no": "3.8", "section": "form_602_3", "row_uid": "ef6e...", "row_code": "2510",
       "column": "g2", "message": "3.8 | 2510-satr 1-ustun (5), 4-fx ... teng bo'lishi shart",
       "comment": "4-fx hisoboti hali topshirilmagan"}
    ]
  }
]
```

`warnings` - tashkilot **tasdiqlab** yuborgan ogohlantirishlar va ularga yozgan izohi (`comment`). Inspektor uchun
muhim: "nima uchun bu qiymat mos emas" degan savolga tashkilotning javobi shu yerda. Hisobot sahifasida alohida
blok qilib, oxirgi urinishnikini ko'rsating.

`GET /reports/{id}/submissions/{attempt}/?with_data=true` - bitta urinish: `section_versions` va (`with_data`
bo'lsa) o'sha paytdagi bo'limlar ma'lumoti. Ma'lumot katta bo'lishi mumkin, faqat kerak bo'lganda so'rang.

### 3.13 `GET /reports/{id}/diff/` - nima o'zgardi

Qayta yuborilgan hisobotda (`attempts > 1`) inspektor faqat o'zgargan joyni tekshiradi.

| Query | Standart | Ma'nosi |
|---|---|---|
| `target` | oxirgi urinish | Urinish raqami yoki `current` (hozirgi ma'lumot) |
| `base` | `target - 1` (`current` da oxirgi urinish) | Qaysi urinish bilan solishtiriladi |

```json
{
  "base": 1,
  "target": 2,
  "changed": [
    {"section": "form_602_3", "row_uid": "87f5...", "row_code": "101", "parent_uid": null,
     "column": "g2", "before": 42.5, "after": 43.5}
  ],
  "added_rows": [
    {"section": "form_602_26", "row_uid": "...", "row_code": "210", "parent_uid": null, "values": {"g6": 12650}}
  ],
  "removed_rows": []
}
```

- `before: null` - katak bo'sh edi, `after: null` - bo'shatildi.
- Bitta yuborish bo'lsa `409 nothing_to_compare`: "O'zgarishlar" tabini ko'rsatmang (`attempts < 2`).
- UI tavsiyasi: jadvalda o'zgargan kataklarni sariq bilan belgilang, eski qiymat tooltip'da tursin. Yon
  panelda o'zgarishlar ro'yxati bo'lsin, bosilganda shu katakka o'tsin.
- Tashkilot ham chaqira oladi: `?target=current` - "qaytarilgandan keyin nimani tuzatdim".

---

## 4. `ReportOut` dagi yangi maydonlar

`GET /reports/{id}/` va inspektor amallarining javobi:

```json
{
  "id": 18, "status": "in_review", "attempts": 2,
  "organization_id": 12,
  "organization": {"id": 12, "inn": "309999003", "okpo": "99990003", "name": "Namuna savdo uyi"},
  "...": "...",
  "review_comment": null,
  "allowed_actions": ["accept", "reject", "comment", "unassign"],
  "inspector": {"user_id": 4128044, "full_name": "Yusupova Dilnoza Rustamovna"},
  "assigned_at": "2026-11-18T05:22:44Z",
  "reviewed_at": null,
  "open_comments": 0
}
```

| Maydon | Ma'nosi |
|---|---|
| `organization` | Qaysi tashkilot hisoboti (ro'yxatdagi bilan bir xil): sahifa sarlavhasi uchun |
| `inspector` | Biriktirilgan inspektor yoki `null` (`submitted` da doim `null`) |
| `assigned_at` | Inspektor olgan vaqt |
| `reviewed_at` | Oxirgi qabul / qaytarish vaqti |
| `review_comment` | Oxirgi xulosa (qabul yoki qaytarishdagi izoh) |
| `open_comments` | Yopilmagan katak izohlari. Tashkilot xodimiga faqat unga ko'rinadiganlari sanaladi |

`allowed_actions` ning to'liq ro'yxati: `save`, `submit`, `withdraw` (tashkilot), `assign`, `assign_other`,
`unassign`, `accept`, `reject`, `comment`, `reopen` (inspektor).

---

## 5. Tashkilot kabinetidagi o'zgarishlar

Inspektor amallari tashkilot tomonida ham ko'rinadi.

### 5.1 Qaytarilgan hisobot

- `status: rejected`, `review_comment` - sabab (sahifa tepasida qizil blok), `allowed_actions: ["save", "submit"]`.
- `GET /reports/{id}/comments/?open=true` - jadvalda izohli kataklarni belgilang (inspektor ekranidagi kabi).
- Tuzatib, odatdagidek yuboradi (T6). Izohni tashkilot yopmaydi: keyingi tekshiruvda inspektor yopadi.

### 5.2 Bildirishnomalar (qo'ng'iroqcha)

`GET /organizations/{organization_id}/notifications/?unread=true&page=1&page_size=20` (faqat tashkilot xodimi):

```json
{
  "results": [
    {"id": 31, "report_id": 18, "kind": "report_status", "level": "danger",
     "title": "602: qaytarildi",
     "message": "602 (2025, Yillik) hisobotingiz inspektor Yusupova Dilnoza Rustamovna tomonidan qaytarildi.\n104-satrni tuzating",
     "is_read": false, "read_at": null, "created_at": "2026-11-18T05:22:44Z"}
  ],
  "count": 3, "unread": 3, "page": 1, "total_pages": 1
}
```

- `unread` - qo'ng'iroqcha ustidagi raqam (filtrdan qat'i nazar, jami o'qilmaganlar).
- `level` → rang: `info` ko'k, `success` yashil, `warning` sariq, `danger` qizil.
- `report_id` bo'lsa, bosilganda shu hisobot ochiladi. `message` da yangi qator (`\n`) bo'lishi mumkin.
- `POST /organizations/{organization_id}/notifications/read/` - `{"ids": [31, 32]}` yoki `{}` (hammasi).
  Javob: `{"updated": 2}`.

Qachon keladi: inspektor oldi (`info`), qabul qildi (`success`), qaytardi (`danger`), qayta ochdi (`warning`).

---

## 6. Xatolar

Format umumiy: `{"code": "...", "detail": "...", "errors": [...]}`. Frontend faqat `code` bo'yicha ajratadi.

| HTTP | `code` | Qachon | UI |
|---|---|---|---|
| 403 | `permission_denied` | Inspektor profili yo'q, lavozim yetmaydi, hisobot boshqaga biriktirilgan | `detail` ni ko'rsating |
| 404 | `not_found` | Yo'q yoki ish doirasidan tashqarida | "Topilmadi", ro'yxatga qaytish |
| 409 | `invalid_status` | Holat o'zgarib qolgan (masalan, kimdir oldi) | Hisobotni qayta yuklang |
| 409 | `nothing_to_compare` | diff: bitta yuborish | Tabni yashiring |
| 422 | `validation_error` | Izoh qisqa, noma'lum ustun, noto'g'ri query | Maydon yonida |
| 422 | `rule_violation` | accept: qoidalar xato ko'rsatdi | Xatolar ro'yxati + "Baribir qabul qilish" |
| 429 | `throttled` | Juda ko'p so'rov (yozish: 120/daqiqa) | Biroz kutish |
| 503 | `service_unavailable` | Inspektor servisi ishlamayapti | "Keyinroq urinib ko'ring" |

409 ni oddiy holat deb hisoblang: inspektorlar ko'p, holat tez o'zgaradi. Har amaldan keyin javobdagi
`ReportOut` bilan sahifani yangilang. Agar 409 kelsa, `GET /reports/{id}/` ni qayta yuklang.

---

## 7. Tipik oqimlar

**Navbatdan olib, qaytarish:**
1. `GET /review/reports/?status=submitted`, keyin "Olish" → `POST /review/reports/assign/ {"report_ids":[18]}`.
2. `GET /reports/18/`, T3 va T5 (jadval), `POST /reports/18/validate/`, `GET /reports/18/submissions/`
   (tasdiqlangan ogohlantirishlar).
3. Katakni bosib izoh yozish → `POST /review/reports/18/comments/` (bir nechta).
4. "Tuzatishga qaytarish" → `POST /review/reports/18/reject/ {"comment": "..."}`.

**Qayta yuborilganini tekshirish:**
1. Ro'yxatda "2-urinish" belgisi. Olish (assign).
2. `GET /reports/18/diff/` - faqat o'zgarganlar; `GET /reports/18/comments/` - oldingi izohlar.
3. Tuzatilgan izohlarni yopish: `PATCH .../comments/{id}/ {"is_resolved": true}`.
4. Qabul → `POST /review/reports/18/accept/` (qolgan ochiq izohlar o'zi yopiladi).

**Rahbar (head) ishni taqsimlaydi:**
1. `GET /review/reports/?status=submitted&assigned=none`, keyin `GET /review/inspectors/` (yuklama bilan).
2. Bir nechtasini tanlab → `POST /review/reports/assign/ {"report_ids":[...], "inspector_user_id": 4128044}`.
3. Kimda nima bor: `GET /review/reports/?status=in_review&inspector_user_id=4128044`.

---

## 8. Hali yo'q (keyingi bosqich)

- Excel eksport (eski "Excel" tugmasi) va hudud kesimida monitoring ("kim topshirmadi").
- Inspektorga real vaqt bildirishnomasi (yangi hisobot keldi). Hozircha dashboard'ni davriy yangilang
  (masalan, har 60 soniyada `summary`).
- Tashkilotga e-mail / SMS xabar.
