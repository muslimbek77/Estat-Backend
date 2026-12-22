# Formalar va hisobotlar API: frontend talablari

Bu hujjat backend jamoasi (estat-core) uchun. Unda tashkilot kabinetida formalarni ko'rsatish va hisobot
to'ldirish uchun frontendga nima kerakligi yozilgan.

**Qanday javob berish kerak.** Har bir talab (T1, T2 ...) uchun:

- **Endpoint allaqachon bor bo'lsa:** uning yo'li, so'rov va javob sxemasi, misol javob va bu hujjatdagi
  taklifdan farqlarini yozing. Frontend sizning variantingizga moslashadi, taklifdagi nomlar majburiy emas.
- **Endpoint yo'q bo'lsa:** shu taklif bo'yicha yozing yoki qanday qilishni rejalashtirganingizni va qachon
  tayyor bo'lishini yozing.
- **Qaror talab qiladigan savollar** 2-bo'limda. Ularga alohida javob kerak.

Javobni hujjat oxiridagi jadvalga (8-bo'lim) yozish mumkin.

Bog'liq hujjatlar: [ARCHITECTURE.md](../ARCHITECTURE.md) (backend kontrakti: domen modeli 6-bo'lim, hayot sikli
7-bo'lim, umumiy kelishuvlar 8-bo'lim, kelishilgan yechimlar 10-bo'lim) va
[FRONTEND_ARCHITECTURE.md](../FRONTEND_ARCHITECTURE.md).

---






## 1. Hozirgi holat

Frontenddagi Swagger nusxasi (`packages/api/openapi/core.json`, 2026-11-17) bo'yicha estat-core'da faqat
quyidagilar bor:

| Endpoint | Frontendda ishlatilishi |
|---|---|
| `GET /core/api/v1/references/spheres/` | Sidebar: har bir soha alohida menyu bandi |
| `GET /core/api/v1/references/periods/` | Hali ishlatilmaydi |
| `GET /core/api/v1/references/regions/` | Hali ishlatilmaydi |
| `GET /core/api/v1/organizations/my/` | Tashkilot tanlash, tashkilot ma'lumotlari |
| `GET /core/api/v1/organizations/{organization_id}/members/` | Xodimlar ro'yxati |
| `POST /core/api/v1/common/files/`, `GET .../files/url/` | Hali ishlatilmaydi |

Formalar, forma tuzilmasi, hisobotlar va muddatlar uchun endpoint yo'q. Shuning uchun hozir frontendda:

- soha sahifasida "Formalar" bo'limi bo'sh holatda turibdi;
- bosh sahifadagi "Hisobotlar" va "Formalar" ustunlarida "—" turibdi;
- hisobot to'ldirish sahifasi yo'q.

Dev serverdagi (`172.16.4.69:8088`) `references/spheres/` faqat 3 ta soha qaytaradi: Sanoat, Investitsiyalar,
Savdo (id 9, 10, 11). Bu sinov ma'lumotiga o'xshaydi. Eski e-Stat'dagi 10 ta soha hali kiritilmagan
(4-bo'lim).

---

## 2. Qaror kerak bo'lgan savollar

### S1. Qaysi tashkilot qaysi formani topshiradi

Eski tizimda (`new_stat_backend-master`) bu ma'lumot bor edi, lekin deyarli ishlatilmagan:

- `OrganizationAndFormType` (tashkilot ↔ forma turi) va `OrganizationAndSphere` (tashkilot ↔ soha) jadvallari
  mavjud edi.
- Sidebar esa barcha sohalarni ko'rsatardi (`global_context.py`: `FormType.objects.all()` bo'yicha). Soha
  sahifasi ham shu sohaning barcha amaldagi formalarini tashkilotga qaramasdan ko'rsatardi
  (`FormTypeListView`: `sphere_id` + `actual_version_of_the_form=True`).

Yangi modelda ([ARCHITECTURE.md](../ARCHITECTURE.md) 6-bo'lim) bunday bog'lanish yozilmagan. Qaysi variant
tanlanganini yozing:

| Variant | Ma'nosi | Frontendga ta'siri |
|---|---|---|
| A. Eski xatti-harakat | Har tashkilot barcha formalarni ko'radi | T1 tashkilot bo'yicha filtrlamaydi |
| B. Tayinlash jadvali | Forma tashkilotga admin yoki import orqali biriktiriladi (`OrganizationForm`) | T1 faqat biriktirilgan formalarni qaytaradi |
| C. Qoida bo'yicha | OKED, hudud yoki boshqa belgi bo'yicha avtomatik aniqlanadi | T1 filtrni o'zi hisoblaydi |

Frontend uchun B yoki C qulayroq: tashkilot faqat o'ziga tegishli formalarni ko'radi va sidebarda faqat
shunday formasi bor sohalar chiqadi (T1 va T2). Qaror biznes tomoniga bog'liq.

### S2. Hisobot qachon yaratiladi

| Variant | Ma'nosi |
|---|---|
| A. Birinchi ochilganda | Foydalanuvchi formani ochganda `POST` bilan yaratiladi (T4). Ro'yxatda hisoboti yo'q forma `report: null` bilan keladi |
| B. Oldindan | Davr ochilganda (`FormSchedule.opens_at`) server biriktirilgan barcha tashkilotlar uchun `draft` yaratadi |

Frontend ikkalasi bilan ishlay oladi. Faqat qaysi biri ekanini bilishi kerak.

### S3. Qaysi FormVersion ishlatiladi

[ARCHITECTURE.md](../ARCHITECTURE.md) da hisobot o'z versiyasini eslab qolishi yozilgan. Yangi hisobot qaysi
versiya bilan yaratilishini tasdiqlang. Taklif: hisobot yiliga mos `published` versiya. U bo'lmasa, oxirgi
`published` versiya.

---

## 3. Talablar (endpointlar)

Barcha yo'llar gateway prefiksi bilan yozilgan (`/core/api/v1/...`), Swagger'da ular `/api/v1/...` bo'lib
ko'rinadi. Nomlar va maydonlar taklif, ma'nosi muhim. Umumiy kelishuvlar 5-bo'limda.

Muhimlik darajasi: **A** — formalar ro'yxati va formani ko'rish uchun birinchi kerak. **B** — hisobot to'ldirish
va yuborish uchun. **C** — keyinroq.

### T1. Tashkilot formalari ro'yxati, soha bo'yicha (A)

Soha sahifasidagi "Formalar" ro'yxati va bosh sahifadagi sonlar uchun.

```
GET /core/api/v1/organizations/{organization_id}/forms/?sphere={sphere_id}&year={yil}
```

- `sphere` ixtiyoriy. Berilmasa, tashkilotning barcha formalari keladi.
- `year` ixtiyoriy. Berilmasa, joriy yil.
- Ruxsat: tashkilot a'zosi (`organizations/my` dagi kabi). A'zo bo'lmasa `404`.
- Filtr S1 qaroriga ko'ra.

Javob (paginatsiyasiz ham bo'lishi mumkin, bitta tashkilotda formalar soni kichik):

```json
[
  {
    "id": 41,
    "code": "1-korxona",
    "name_uz": "Korxona faoliyatining asosiy ko'rsatkichlari",
    "name_cyr": null, "name_ru": "Основные показатели деятельности предприятия", "name_kr": null, "name_en": null,
    "sphere_id": 9,
    "period_type": "quarterly",
    "rules_status": "partial",
    "schedules": [
      {
        "year": 2026,
        "period": { "id": 3, "period_type": "quarterly", "number": 4, "name_uz": "IV chorak" },
        "opens_at": "2026-10-01",
        "deadline": "2027-01-25",
        "is_open": true,
        "report": { "id": 9187, "status": "draft", "updated_at": "2026-11-16T09:12:00Z" }
      }
    ]
  }
]
```

- `schedules` — shu yildagi barcha davrlar (oylik formada 12 tagacha). `report` hisobot hali yo'q bo'lsa `null`.
- `rules_status` — [ARCHITECTURE.md](../ARCHITECTURE.md) 10.1. Hali yo'q bo'lsa, maydonni qoldirmasa ham bo'ladi.
- `period` maydonlari `PeriodOut` bilan bir xil bo'lsa yaxshi.

### T2. Tashkilot sohalari (A)

Sidebar faqat tashkilotga tegishli formasi bor sohalarni ko'rsatishi uchun. Ikki yo'ldan biri:

```
GET /core/api/v1/organizations/{organization_id}/spheres/
```

yoki mavjud endpointga parametr:

```
GET /core/api/v1/references/spheres/?organization={organization_id}
```

Javob `SphereOut[]` bilan bir xil. Qo'shimcha `forms_count` va `pending_count` (hali yuborilmagan hisobotlar
soni) bo'lsa, bosh sahifadagi jadvalni ham to'ldiramiz. S1 da A varianti tanlansa, bu talab kerak emas.

### T3. Forma versiyasi tuzilmasi (A)

Jadvalni chizish uchun. Frontend jadvalni hisobotning versiyasi bo'yicha chizadi (S3).

```
GET /core/api/v1/forms/{form_id}/versions/{version_id}/
GET /core/api/v1/forms/{form_id}/versions/?year=2026      ← yil bo'yicha topish uchun
```

- Javob katta bo'lishi mumkin. `ETag` qo'yilsa, frontend uni keshlaydi va `If-None-Match` bilan so'raydi
  (`304`). Published versiya o'zgarmaydi, shuning uchun uzoq keshlanadi.
- Ruxsat: formani ko'rishi mumkin bo'lgan har qanday foydalanuvchi.

Javob ([ARCHITECTURE.md](../ARCHITECTURE.md) 6-bo'lim modelining JSON ko'rinishi):

```json
{
  "id": 301, "form_id": 41, "year": 2026, "status": "published", "rules_status": "partial",
  "title_uz": "...", "title_ru": "...",
  "sections": [
    {
      "code": "1", "order": 1, "kind": "fixed",
      "title_uz": "1-bo'lim. Asosiy ko'rsatkichlar", "title_ru": "...",
      "header": [
        [ { "text_uz": "Ko'rsatkichlar nomi", "rowspan": 2 }, { "text_uz": "Satr kodi", "rowspan": 2 },
          { "text_uz": "Hisobot davrida", "colspan": 2 } ],
        [ { "text_uz": "jami", "column": "g1" }, { "text_uz": "shu jumladan eksport", "column": "g2" } ]
      ],
      "columns": [
        { "key": "g1", "order": 1, "value_type": "number", "precision": 1, "unit": "ming so'm",
          "mode": "editable", "code_group": null, "scope": "row" },
        { "key": "g2", "order": 2, "value_type": "number", "precision": 1, "unit": "ming so'm",
          "mode": "editable", "code_group": null, "scope": "row" }
      ],
      "rows": [
        { "code": "101", "order": 1, "kind": "fixed", "title_uz": "Mahsulot ishlab chiqarish", "title_ru": "...",
          "indent": 0, "cells": {} },
        { "code": "102", "order": 2, "kind": "fixed", "title_uz": "shu jumladan: ...", "indent": 1,
          "cells": { "g2": { "mode": "closed" } } }
      ],
      "rules": []
    }
  ]
}
```

Bu yerda muhim narsalar:

- **`header` (ko'p qatorli sarlavha).** Rasmiy formalarda ustun sarlavhasi bir necha qatordan iborat va
  `colspan` / `rowspan` bilan birlashtirilgan. Eski JSON'larda bu `static-row` qatorlari sifatida saqlangan
  (masalan `forms/1001/2025/1.json`). Sarlavhani shu ko'rinishda (qatorlar → kataklar, `colspan`, `rowspan`,
  pastki qatordagi katakda `column` kaliti) yoki boshqa ko'rinishda bering, lekin uni tuzilmada saqlash shart.
  Frontend uni ustunlardan o'zi yasay olmaydi.
- **Matnlar 5 tilda** (`*_uz`, `*_cyr`, `*_ru`, `*_kr`, `*_en`), faqat `uz` majburiy. Ruxsat etilgan HTML:
  `b, i, u, sup, sub, br` ([ARCHITECTURE.md](../ARCHITECTURE.md) 8-bo'lim). Eski JSON'lardagi
  `<p style='font-size:17px'>` kabi uslublar importda olib tashlanadi.
- **`kind` bo'lim uchun:** `fixed`, `dynamic`, `has_children`. Dynamic bo'limda satr shabloni
  `rows[].kind = "template"` bo'ladi va kod tanlanadigan klassifikator guruhi (`code_group`) ko'rsatiladi.
- **`cells`** — faqat ustun ta'rifidan farq qiladigan kataklar (`mode`, kerak bo'lsa `value_type`).
  Bo'sh obyekt bo'lsa, satrdagi barcha kataklar ustun ta'rifiga ko'ra ishlaydi.
- **`indent`** (yoki `level`) — "shu jumladan" satrlarining chekinishi. Ko'rsatish uchun kerak.
- **`rules`** — `FormRule` lar ([ARCHITECTURE.md](../ARCHITECTURE.md) 10.1). Hali yo'q bo'lsa, bo'sh massiv.
  Frontend qoidasiz ham jadvalni chiza oladi.

### T4. Hisobotni yaratish va olish (B)

```
POST /core/api/v1/organizations/{organization_id}/reports/
     { "form_id": 41, "year": 2026, "period_id": 3 }
```

- Hisobot bo'lmasa, yaratadi: `201`. Bor bo'lsa, borini qaytaradi: `200`. Bir xil so'rov ikki marta kelsa ham
  ikkinchi hisobot yaratilmasligi kerak (tashkilot + forma + yil + davr takrorlanmaydi).
- Davr yopiq bo'lsa yoki forma tashkilotga tegishli bo'lmasa: `409 invalid_status` yoki `403 permission_denied`.
- S2 da B varianti tanlansa, bu `POST` shart emas, faqat `GET` yetadi.

```
GET /core/api/v1/reports/{report_id}/
```

```json
{
  "id": 9187, "organization_id": 7, "form_id": 41, "form_version_id": 301,
  "year": 2026, "period": { "id": 3, "number": 4, "period_type": "quarterly", "name_uz": "IV chorak" },
  "status": "draft", "attempts": 0, "deadline": "2027-01-25",
  "sections": [ { "code": "1", "version": 7, "filled": true }, { "code": "2", "version": 0, "filled": false } ],
  "allowed_actions": ["save", "submit"],
  "created_at": "2026-11-10T08:00:00Z", "updated_at": "2026-11-16T09:12:00Z"
}
```

- `allowed_actions` — joriy foydalanuvchi shu holatda nima qila olishi (`save`, `submit`, `withdraw` ...).
  Frontend tugmalarni shu ro'yxat bo'yicha ko'rsatadi, holat jadvalini o'zi takrorlamaydi. Yakuniy tekshiruv
  baribir serverda ([ARCHITECTURE.md](../ARCHITECTURE.md) 7-bo'lim).

### T5. Bo'lim ma'lumotini o'qish va saqlash (B)

```
GET /core/api/v1/reports/{report_id}/sections/{section_code}/     → 200, ETag: "7"
PUT /core/api/v1/reports/{report_id}/sections/{section_code}/     If-Match: "7"
```

```json
{
  "version": 7,
  "rows": [
    { "row_uid": "0193f0c2-6b1e-7c3a-9d2f-1a2b3c4d5e6f", "row_code": "101", "parent_uid": null,
      "row_index": 0, "values": { "g1": 1250.5, "g2": 300 } }
  ]
}
```

- `PUT` bo'limning barcha satrlarini yuboradi (to'liq almashtirish). Bo'lim kichik, shuning uchun bu yetarli.
- Optimistik lock, `412 version_conflict`, `row_uid` qoidalari va qiymat turlari
  [ARCHITECTURE.md](../ARCHITECTURE.md) 6-bo'lim va 10.2 da kelishilgan.
- Saqlashda server qiymat turini va katak holatini (`closed`, `readonly`) tekshiradi, `auto` kataklarni o'zi
  hisoblaydi. Xato: `422 validation_error` yoki `422 rule_violation`, katak darajasida (10.5).
- `ETag` va `If-Match` CORS'da ochilgan bo'lishi kerak (8-bo'lim, CORS).

### T6. Yuborish va qaytarib olish (B)

```
POST /core/api/v1/reports/{report_id}/submit/
     { "section_versions": { "1": 7, "2": 3 }, "acknowledged": [] }
POST /core/api/v1/reports/{report_id}/withdraw/
```

- Javob — yangilangan hisobot (T4 dagi `GET` javobi).
- Xatolar: `412 version_conflict`, `409 invalid_status`, `422 rule_violation`, `422 warnings_not_acknowledged`
  ([ARCHITECTURE.md](../ARCHITECTURE.md) 10.2, 10.5).
- Qoidalar hali yo'q bo'lsa, `acknowledged` bo'sh keladi va server faqat tur hamda katak holatini tekshiradi.

### T7. Hisobot tarixi (C)

```
GET /core/api/v1/reports/{report_id}/events/
```

`ReportEvent` ro'yxati: `kind` (`created`, `updated`, `submitted`, `accepted`, `rejected`, `commented` ...),
`user_id`, `full_name`, `created_at`, `comment`. Ism-familiyani core auth'dan olib qo'shadi
([ARCHITECTURE.md](../ARCHITECTURE.md) 2-bo'lim).

### T8. Klassifikator qidiruvi (C, dynamic bo'limlar uchun)

Dynamic bo'limda satr kodi klassifikatordan tanlanadi. Kelishuv [ARCHITECTURE.md](../ARCHITECTURE.md) 10.7 da:

```
GET /core/api/v1/references/codes/?group={slug}&q={matn}&page=1&page_size=25
```

Kichik guruhlar (~500 tagacha) bitta so'rovda, `ETag` bilan.

### T9. Validate, oldingi davr qiymatlari, eksport (C)

> **Holat (2026-11-18):** forma qoidalari va validate tayyor.
> - T3 javobida: `rules_status`, `sections[].rules`, `submit_rules` (yakuniy), `rule_sources`. Har qoida:
>   `{id, no, kind, severity, needs_comment, spec}`, `spec` - EL v1.2 (kengaytmalar: `s`, `src`, `startsWith`).
> - `POST /core/api/v1/reports/{id}/validate/` (`validate_report`): `{rules_status, errors, warnings, skipped}`,
>   har xato `{rule_id, no, kind, severity, needs_comment, section, row_uid, row_code, column, message}`.
>   `message` `Accept-Language` bo'yicha (ru / uz).
> - Saqlash (T5): `calc` kataklarini server qayta hisoblaydi (versiyani oshirmaydi), manfiy son (`sanitize`) - `422`.
> - Yuborish (T6): qoida xatosi - `422 rule_violation`; har warning `acknowledged` da `{rule_id, section, row_uid,
>   column, comment}` bilan tasdiqlanishi kerak (`needs_comment` - izoh kamida 10 belgi), aks holda
>   `422 warnings_not_acknowledged`.
> - Qoidalari o'girilgan forma: faqat 602 (2025), qisman (`partial`). Qolganlari `none`.
> - Admin: qoidalar faylini yuklash `POST /core/api/v1/forms/rules/import/?dry_run=true|false` (multipart `file`)
>   va yuklab olish `GET /core/api/v1/forms/{form_id}/versions/{version_id}/rules/export/`.
>   Frontend uchun to'liq qo'llanma: [docs/form-rules-frontend.md](docs/form-rules-frontend.md).
> - Hisobot eksporti (Excel) - hali yo'q.

[ARCHITECTURE.md](../ARCHITECTURE.md) 10.3, 10.5, 10.6 da kelishilgan. Ular hisobotlar API'sidan keyin kerak
bo'ladi. Bu hujjatda takrorlanmaydi.

---

## 4. Ma'lumot: formalar bazaga qanday kiritiladi

Endpointning o'zi yetmaydi, frontendni sinash uchun bazada haqiqiy formalar bo'lishi kerak. Javobda quyidagilarni
yozing:

1. **Kiritish usuli.** Formalar qanday kiritiladi:
   - estat-admin (`/admin/`) orqali qo'lda: Form → FormVersion → bo'limlar → ustunlar → satrlar. Admin'da bu
     modellar ochiqmi?
   - eski JSON'lardan import qilib: `forms/<kod>/<yil>/<bo'lim>.json`, 210 ta forma, 6 046 ta fayl. Import
     buyrug'i (management command) bormi yoki rejadami?
2. **Sohalar.** Eski e-Stat'dagi 10 ta soha kiritilishi kerak:
   Kichik biznes va tadbirkorlik; Xizmatlar; Narxlar; Investitsiya va qurilish; Tashqi iqtisodiy faoliyat va
   savdo; Sanoat; Qishloq xo'jaligi va ekologiya; Demografiya va mehnat; Ijtimoiy soha va barqaror rivojlanish;
   Ma'muriy ma'lumotlar.
   Ruscha nomlar ham bo'lsin: frontend soha ikonkasini nomdagi so'z bo'yicha tanlaydi.
3. **Sinov uchun minimal to'plam** dev serverda (`172.16.4.69:8088`), "Namuna savdo uyi" tashkiloti (id 7) uchun:
   - kamida 3 ta forma, har turdagi bo'lim bilan: `fixed`, `dynamic`, `has_children`;
   - har birida joriy yil uchun `published` versiya va ochiq davr (`FormSchedule`);
   - har xil holatdagi bir nechta hisobot: `draft`, `submitted`, `rejected`, `accepted`.

---

## 5. Umumiy talablar

- [ARCHITECTURE.md](../ARCHITECTURE.md) 8-bo'limdagi kelishuvlar (paginatsiya, xato formati `code` bilan,
  5 tildagi nomlar, ISO sana, CORS, `X-Request-ID`) yangi endpointlarga ham taalluqli.
- **Swagger'da aniq sxema.** Frontend klientlari Swagger'dan avtomatik generatsiya qilinadi (`pnpm api:sync`,
  orval). Shuning uchun:
  - har endpointning javob modeli (`response_model`) aniq yozilsin, `dict` yoki `Any` emas;
  - enum maydonlar (`status`, `kind`, `mode`, `value_type`, `period_type`) Swagger'da enum sifatida chiqsin;
  - `operation_id` lar barqaror va tushunarli bo'lsin (`list_organization_forms`, `get_form_version` ...).
    Frontend funksiya nomlari shulardan olinadi. Ular o'zgarsa, frontend kodi buziladi.
- Yo'llar `/` bilan tugaydi, mavjud endpointlardagi kabi.
- Ro'yxatga ruxsati yo'q obyekt `403` emas, `404` qaytarsin (mavjud `members` endpointi kabi).

---

## 6. Frontend nima qiladi

Talablar tayyor bo'lgach, frontend `pnpm api:sync` bilan klientlarni yangilaydi va:

| Talab | Frontendda |
|---|---|
| T1, T2 | Soha sahifasida formalar ro'yxati (davr, muddat, holat). Sidebarda faqat tashkilot sohalari. Bosh sahifadagi sonlar |
| T3 | Forma jadvalini chizish (`form-engine` paketi), avval faqat o'qish rejimida |
| T4–T6 | Hisobot muharriri: to'ldirish, avtosaqlash, yuborish, qaytarib olish |
| T7 | Hisobot tarixi |
| T8 | Dynamic bo'limlarda kod tanlash |

`form-engine` va qoidalar dvigateli backenddan mustaqil, ular hozirdan eski JSON'lar asosidagi namunalar bilan
yozilyapti. Shuning uchun T3 ning javob ko'rinishi iloji boricha ertaroq kelishilsa yaxshi: frontend namunalarni
shu ko'rinishda tayyorlaydi.

---

## 7. Taklif qilinadigan tartib

1. **1-qadam:** S1–S3 savollariga javob, T3 javobining ko'rinishi (hatto endpoint tayyor bo'lmasa ham), 10 ta
   soha va 3 ta sinov formasi bazada.
2. **2-qadam:** T1, T2, T3. Frontend formalar ro'yxatini va jadvalni (o'qish rejimida) ulaydi.
3. **3-qadam:** T4, T5, T6. Hisobot to'ldirish va yuborish ishlaydi.
4. **4-qadam:** T7, T8, keyin T9.

---

## 8. Javob jadvali (backend to'ldiradi)

Holat estat-core kodi va local baza bo'yicha (2026-11-17). Tafsilotlar 9-bo'limda.

| # | Talab | Holat (bor / yozilmoqda / rejada / kerak emas) | Endpoint va sxema (Swagger) | Taklifdan farqi, izoh | Taxminiy muddat |
|---|---|---|---|---|---|
| S1 | Tashkilot ↔ forma bog'lanishi | Qaror: **A** | — | Biriktirish jadvali (`organization_forms`) olib tashlangan (migratsiya `d7a3f0c9e215`). Har tashkilot barcha faol formalarni ko'radi (`Form.is_active`) | — |
| S2 | Hisobot qachon yaratiladi | Qaror: **A** | T4 `POST` | Birinchi ochilganda. S1=A bo'lgani uchun B mumkin emas: har davrda barcha tashkilot × barcha forma uchun `draft` yaratish kerak bo'lardi | — |
| S3 | Qaysi FormVersion | Bor (modelda) | — | `Form.version_for(year)`: yili ≤ hisobot yili bo'lgan, `draft` bo'lmagan eng oxirgi versiya. Versiya keyingi versiya chiqquncha amal qiladi (2023 va 2026 bo'lsa, 2024–2025 hisobotlari 2023 versiyasida). Hisobot `form_version_id` ni yaratilganda eslab qoladi | — |
| T1 | Tashkilot formalari ro'yxati | **Bor** | `GET /core/api/v1/organizations/{id}/forms/?sphere=&year=` — `list_organization_forms`, `OrganizationFormOut[]` | Tashkilot bo'yicha filtr yo'q (S1). Faqat shu yilga e'lon qilingan versiyasi bor faol formalar. `opens_on` (`opens_at` emas). Qo'shimcha `version_id`, `version_year` (T3 uchun). `period_type` qiymatlari: `monthly`, `quarter`, `threetimes`, `twice`, `annual`, `intwoyears`. `schedules[].is_open` — forma va davr ochiq hamda `opens_on` kelgan. `rules_status` hozircha har doim `none`. Xodim, hududi mos inspektor, admin ko'radi, boshqalarga 404 | — |
| T2 | Tashkilot sohalari | Kerak emas | `GET /core/api/v1/references/spheres/` | S1=A. Bosh sahifadagi sonlarni T1 dan (`sphere` bermasdan) hisoblang | — |
| T3 | Forma versiyasi tuzilmasi | **Bor** | `GET /core/api/v1/forms/{form_id}/versions/?year=` — `list_form_versions`; `GET /core/api/v1/forms/{form_id}/versions/{version_id}/` — `get_form_version`, `FormVersionOut` | 9.1 ga qarang. `ETag` + `If-None-Match` → `304`, `Cache-Control: private, no-cache`. `draft` versiya faqat adminga ko'rinadi. Matnlardagi HTML serverda tozalanadi (`b, i, u, sup, sub, br` qoladi) | — |
| T4 | Hisobot yaratish / olish | **Bor** | `POST /core/api/v1/organizations/{id}/reports/` — `create_report`; `GET /core/api/v1/reports/{id}/` — `get_report`, `ReportOut` | Taklifdagidek, 9.4 ga qarang | — |
| T5 | Bo'lim o'qish / saqlash | **Bor** | `GET` / `PUT /core/api/v1/reports/{id}/sections/{section_code}/` — `get_report_section`, `save_report_section`, `SectionDataOut` | `section_code` = `FormSection.code` (`form_602_3`). 9.4 ga qarang | — |
| T6 | Yuborish / qaytarib olish | **Bor** | `POST /core/api/v1/reports/{id}/submit/` — `submit_report`; `POST .../withdraw/` — `withdraw_report` | 9.4 ga qarang | — |
| T7 | Hisobot tarixi | **Bor** | `GET /core/api/v1/reports/{id}/events/` — `list_report_events`, `ReportEventOut[]` | Maydon `action` (`kind` emas): `created`, `updated`, `submitted`, `withdrawn`, `assigned`, `unassigned`, `accepted`, `rejected`, `reopened`, `commented`. Qo'shimcha `from_status`, `to_status`, `actor_role`, `payload`. Foydalanuvchi `user_id` + `full_name` (auth ishlamasa `null`, tarix baribir keladi). Eskidan yangiga, paginatsiyasiz. Ko'radi: hisobotni ko'ra oladigan har kim | — |
| T8 | Klassifikator qidiruvi | **Bor** | `GET /core/api/v1/references/codes/?group=&q=&organization=&parent_id=&page=&page_size=` — `list_codes`, `CodePageOut` | Javob `{results, count, page, total_pages, group, restricted}`. `q` - kod boshi yoki nom (uz/ru). `organization` berilsa va tashkilotga shu guruhdan kodlar biriktirilgan bo'lsa, faqat ular (`restricted: true`). `page_size` 500 gacha: kichik guruh bitta so'rovda, `ETag` / `304` bilan. Kod matni faqat uz/ru: `code`, `code_ru`, `name_uz`, `name_ru`, `contents: [{uz, ru}]` | — |
| — | Formalarni kiritish usuli (4-bo'lim) | Admin: bor. **Import: bor** | `python cli.py import-forms` ([estat-core/docs/legacy-forms-import.md](../estat-core/docs/legacy-forms-import.md)) | Eski `forms/<kod>/<yil>/*.json` dan. Barcha 5 252 faylda sinalgan. Local bazada 602 (2025) import qilingan: 33 bo'lim, 480 satr. Bo'lim nomlari eski bazadan meta fayl orqali olinadi | — |
| — | 10 ta soha va sinov ma'lumoti | Yo'q | — | Hozir 3 ta sinov sohasi, 3 ta forma (`1-korxona` 2023 archived va 2026 published; `4-invest` 2025 published), 4 ta bo'lim. Hisobotlar: `draft`, `submitted`, `accepted`. `rejected` va `has_children` satrli bo'lim yo'q | |

---

## 9. Backend javobi: tafsilotlar

### 9.1 T3: taklifdan farqlar

Tuzilma modellari bor (`FormVersion → FormSection → FormColumn / FormRow`). Endpoint shu modellarning JSON
ko'rinishi bo'ladi. Taklifdan farqlar:

| Taklifda | estat-core'da | Qaror |
|---|---|---|
| Bo'lim `kind`: `fixed`, `dynamic`, `has_children` | Bo'lim `kind` faqat `fixed` yoki `dynamic`. `has_children` satr belgisi: `FormRow.has_children = true`. Ichki satr ustunlari alohida, `scope: "child"` | Frontend `rows[].has_children` va `columns[].scope` bo'yicha ishlaydi |
| `header` (colspan/rowspan) | `FormSection.layout.header` JSONB. Katak oddiy matn yoki `{text_uz, ..., colspan, rowspan, column}` obyekt bo'lishi mumkin | Javobda `header` alohida maydon, har doim obyektlar ko'rinishida (oddiy matn `{text_uz}` ga aylanadi). `layout` ning qolgan kalitlari `layout` maydonida |
| Jadval tanasi `rows` × `columns` dan yasaladi | Eski formalarda tana ham erkin: oraliq sarlavha qatorlari, bir nechta satrga cho'zilgan nom (602 rekvizitlari), satr ichida birlik kataklari | Javobda **`body`**: satrlar aynan qog'oz formadagi tartibda, har biri `{row \| template, cells: [...]}`. Katakda `column` bo'lsa kiritish katagi (`rows[row].cells` va `columns` bo'yicha), aks holda statik matn. `body` bo'sh bo'lsa frontend `rows` × `columns` dan yasaydi |
| Katakdagi bo'sh maydonlar | Javobni kichraytirish uchun `header` va `body` kataklarida `null`, `colspan: 1`, `rowspan: 1`, `text_uz: ""` yuborilmaydi | Yo'q maydon = sxemadagi standart qiymat |
| `indent` | `level` (0–10), migratsiya `c1e5a9d3f702` | Qo'shildi, admin'da "Chekinish" maydoni |
| `code_group: null` | `code_group_id` (son) | Javobda `code_group` slug (`"country"`) bo'ladi, T8 dagi `group` bilan bir xil |
| — | Qo'shimcha ustun maydonlari: `number` (`g3` uchun 3), `role` (`value` / `row_code`), `is_required`, `title_*` | Javobga kiritiladi. `role: "row_code"` dynamic bo'limda satr kodi turadigan ustun |
| — | Qo'shimcha bo'lim maydonlari: `chapter_*`, `paragraph_*`, `instruction_file_*` (MinIO kaliti), `is_submittable`, `layout.add_row_label` | Javobga kiritiladi. Fayl uchun `files/url/` dan foydalaniladi |
| `rules`, `rules_status` | `FormRule` modeli hali yo'q | Hozircha `rules: []`, `rules_status: "none"` |
| Bo'lim `code`: `"1"` | Eski `json_form_id`: `"form_1korxona_1"` | Bo'lim faqat `code` orqali aniqlanadi (T5 yo'lida ham shu) |

Versiya: `status` `draft` / `published` / `archived`. `draft` versiya tashkilotlarga ko'rsatilmaydi. Muddat matni
`deadline_note_uz`, `deadline_note_ru`, sanasi esa `FormSchedule.deadline`.

### 9.2 T4–T6 uchun migratsiyalar

Qo'shildi (estat-core alembic `d2f6b8a4c913`): `report_sections.version`, `report_rows.row_uid`
(bo'lim ichida unique).
### 9.3 Boshqa izohlar

- **Ruxsat yo'q bo'lsa 404.** `members` endpointi ham endi `403` emas, `404` qaytaradi (T1 bilan bir xil).
- **CORS.** estat-core'da ochildi: so'rovda `If-Match`, `If-None-Match`, `X-Request-ID`; javobda `ETag`,
  `X-Request-ID`, `Retry-After`, `Location`.
- **Xato formati.** estat-core endi barcha xatolarni `{"code", "detail", "errors"?}` ko'rinishida qaytaradi
  ([ARCHITECTURE.md](../ARCHITECTURE.md) 8-bo'lim). So'rov sxemasi xatosi (`validation_error`) `errors` da
  `{loc, msg, type}`. Muddati o'tgan token: `401 token_expired`. estat-auth va estat-inspector'da hali eski format.
- **Server to'ldiradigan kataklar** (T3 `rows[].cells[<ustun>]`, masalan 602 rekvizitlari):
  - `prefill` - katakni server tashkilot ma'lumotidan to'ldiradi (yuridik manzil: hudud va tuman, kodi va nomi).
    `mode: readonly`: qiymat T5 da keladi, input o'chiq.
  - `ref: "regions"` + `level` - SOATO kodi tanlanadi: `GET /references/regions/?level=region`, tuman uchun
    `?level=district&code_prefix=<tanlangan hudud kodi>`. Serverda ma'lumotnomada yo'q kod `422`.
  - `name_of: "g3"` - nomni server yozadi. Frontend tanlangan kodning nomini darhol ko'rsatishi mumkin, lekin
    yubormasa ham bo'ladi: saqlash javobida server yozgan nom keladi.

### 9.4 T4–T6: ishlash tartibi va taklifdan farqlar

**Kim nima qiladi.** Yaratish, saqlash, yuborish, qaytarib olish - faqat tashkilot xodimi (`403 permission_denied`
boshqalarga). Hududi mos inspektor va admin hisobotni o'qiydi (`allowed_actions: []`). Ko'rishga ruxsati yo'qqa -
`404`.

**T4 yaratish.**
- Shu yil va davr uchun `FormSchedule` bo'lmasa - `422 validation_error`; davr yopiq (forma yoki jadval yopiq,
  `opens_on` kelmagan) - `409 invalid_status`; e'lon qilingan versiya yo'q - `409`.
- Yaratilganda barcha bo'limlar va belgilangan satrlar darhol yoziladi: belgilangan satrning `row_uid` si,
  satr kodi ustuni (`g1: "101"`) va formadagi oldindan yozilgan qiymatlar shu yerda qo'yiladi. Frontend bo'limni
  ochganda belgilangan satrlar allaqachon bor.
- `ReportOut` da taklifga qo'shimcha: `form_code`, `is_open`, `review_comment`, `submitted_at`,
  `sections[].order`, `sections[].updated_at`. `allowed_actions`: `save`, `submit`, `withdraw`
  (davr yopilgan bo'lsa `submit` chiqmaydi).

**T5 bo'lim.**
- `GET` javobida `ETag: "7"` (bo'lim versiyasi, 0 - hali saqlanmagan) va `editable` (shu foydalanuvchi hozir
  saqlay oladimi).
- `PUT` da `If-Match` majburiy: berilmasa `428 precondition_required`; eski bo'lsa `412 version_conflict`,
  javobda `current` - bo'limning joriy holati (`GET` javobi bilan bir xil) va `ETag`.
- Satrlar:
  - belgilangan satr `row_uid` bo'yicha yangilanadi, kodi o'zgarmaydi; so'rovda yuborilmagan belgilangan satr
    o'zgarishsiz qoladi;
  - yangi `row_uid` faqat dinamik bo'limda yoki ichki satr (`parent_uid`) uchun; belgilangan bo'limga yangi satr -
    `422`;
  - so'rovda yo'q dinamik (va ichki) satr o'chiriladi;
  - dinamik satrning kodi satr kodi ustunidagi qiymatdan olinadi (`values.g2: "210"`), yoki `row_code` dan;
    belgilangan satr kodini dinamik satrga berib bo'lmaydi;
  - `(kod, row_index, ota)` takrorlanmasligi kerak.
- Kataklar:
  - qiymat ustun turiga keltiriladi: `"1 250,5"` -> `1250.5`, `precision` dan ortiq kasr - xato;
  - bo'sh qiymat (`""`, `null`) saqlanmaydi;
  - yopiq katakka qiymat - xato; `readonly` katak va satr kodi ustunini server o'zi yozadi (klient yuborgani e'tiborsiz);
  - klassifikator guruhida kodlar bo'lsa, faqat ulardan biri qabul qilinadi (import yaratgan bo'sh guruhlarda
    tekshiruv yo'q).
- Xatolar `422 validation_error`, har biri: `{loc, msg, type, row_uid, row_code, column}`. Bitta xato bo'lsa ham
  bo'lim saqlanmaydi.
- Versiya faqat qiymat, satr tartibi yoki tarkibi o'zgarganda oshadi (`auto` kataklar hisobga olinmaydi). Bir xil
  ma'lumotni qayta saqlash versiyani oshirmaydi - avtosaqlash uchun xavfsiz.
- Hisobot tarixida bir xodimning bir bo'limdagi 15 daqiqa ichidagi saqlashlari bitta `updated` hodisasi bo'ladi.

**T6.**
- `submit`: `section_versions` da hech bo'lmasa bir marta saqlangan **har bir** bo'lim joriy versiyasi bilan
  bo'lishi kerak, aks holda `412 version_conflict` (`errors`: `{section, version, sent}`).
- Majburiy (`is_required`) va to'ldiriladigan katak bo'sh bo'lsa - `422 rule_violation`, `errors` 10.5
  formatida (`rule_id: null`). Forma qoidalari (`FormRule`) hali yo'q, `acknowledged` qabul qilinadi va nusxaga
  yoziladi.
- Har yuborishda `attempts` +1, to'liq nusxa `ReportSubmission` ga (`comment` va `acknowledged` bilan).
- `withdraw` faqat `submitted` holatda (inspektor hali olmagan). Tarixda `withdrawn` hodisasi.
- Yuborilgandan keyin saqlash - `409 invalid_status`.

**Hali sinalmagan:** ichki satrlar (`has_children`) - local bazadagi formalarda yo'q (eski formalardan faqat 215 da bor).
- **Hisobot nusxasi.** Hisobot yaratilganda tashkilotning `soato` va `oked` qiymatlari nusxalanadi. Tashkilot
  keyin boshqa hududga ko'chsa ham eski hisobot o'z hududida qoladi.
- **Klassifikatordan tashkilotga ruxsat.** Ayrim formalarda (515, 521) tashkilot faqat o'ziga ruxsat etilgan
  kodlarni tanlaydi (`OrganizationCode`). T8 ga `organization` parametri qo'shiladi.
