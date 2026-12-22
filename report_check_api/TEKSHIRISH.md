# API ni haqiqiy ma'lumot bilan tekshirish

Maqsad: bazadan qabul qilingan bitta hisobotni tanlash, undagi katakning qiymatini SQL bilan ko'rish, so'ng shu katakni
API orqali so'rab, javob kutilgan natijaga mos kelishini tekshirish.

Barcha SQL so'rovlar faqat o'qiydi. Ularni estat bazasida (pgAdmin, DBeaver, psql) bajaring.

## 0. API qaysi kataklarni o'qiydi

| So'rov maydoni | Bazada | Izoh |
|---|---|---|
| `inn` | `app_organization.inn` | Ochiq INN (9 raqam). Bazada shifrlangan bo'lishi mumkin, quyida 2-qadamga qarang |
| `form_id` | `app_formtype.form_id` | `"820"` |
| `yil` | `app_reportroot.year` | |
| `period` | `app_reportroot.period` | `41` → 17 (yillik), `01`–`12` → oylar, `21`–`24` → choraklar (13–16) |
| `section` | `app_reporttype.json_form_id` | `mapping.json` orqali: `01` → `form_820_2` (1-bob), `02` → `form_820_3` (2-bob) … |
| `code_1` | `data_report_cells."row"` | Satr kodi, masalan `201` |
| `column` | `data_report_cells.g*` | `01` → `g2`, `02` → `g3` … (N-ustun = g(N+1)) |

API faqat `ACCEPTED_STATUSES` (sukut bo'yicha `2`, ya'ni qabul qilingan) holatidagi hisobotlarni ko'radi. Bir xil
hisobotlar bir nechta bo'lsa, eng oxirgisini oladi.

## 1. Qabul qilingan hisobotni topish

```sql
SELECT rr.id AS root_id, rr.organization_id, o.okpo, rr.year, rr.period, rr.status
  FROM app_reportroot rr
  JOIN app_formtype ft    ON ft.id = rr.form_type_id
  JOIN app_organization o ON o.id = rr.organization_id
 WHERE ft.form_id = '820' AND rr.year = 2025 AND rr.period = 17 AND rr.status = 2
 ORDER BY rr.id DESC
 LIMIT 10;
```

Bitta qatorni tanlang va undagi `root_id` hamda `okpo` ni yozib qo'ying.

## 2. INN ni olish

Bazadagi `inn` shifrlangan bo'lishi mumkin. Odatda shifrlangan qiymat uzun va `=` bilan tugaydi. Ochiq INN ni quyidagi
yo'llardan biri bilan oling:

- estat inspektor paneli yoki admin panelida tashkilotni OKPO bo'yicha qidiring. U yerda INN ochiq ko'rinadi.
- staff-creator dagi deshifr vositasi.

INN shaxsiy ma'lumot hisoblanadi. Uni faylga, chatga yoki Postman environment'ning umumiy (shared) qiymatiga yozmang.
Postman'da faqat *Current value* ga kiriting.

## 3. Bo'limlarni ko'rish

```sql
SELECT rt."order", rt.json_form_id, rt.title
  FROM app_reporttype rt
  JOIN app_formtype ft ON ft.id = rt.form_type_id
 WHERE ft.form_id = '820' AND ft.year = 2025
 ORDER BY rt."order";
```

`mapping.json` 2025-yil tuzilishiga mos: `form_820_2` = 1-bob, `form_820_3` = 2-bob, … `form_820_12` = 11-bob.

## 4. Katak qiymatini ko'rish

```sql
SELECT c."row", c.g2, c.g3, c.g4, c.g5, c.g6
  FROM data_report_cells c
  JOIN data_report r     ON r.id = c.data_report
  JOIN app_reporttype rt ON rt.id = r.report_type
 WHERE r.root_id = <root_id>            -- 1-qadamdagi
   AND rt.json_form_id = 'form_820_3'   -- 2-bob → section "02"
   AND c.parent_id IS NULL
 ORDER BY c.row_index;
```

Qiymati to'ldirilgan katakni tanlang. Masalan, `row = 201` va `g3 = 47` bo'lsin. U holda so'rovda `code_1 = "201"`,
`column = "02"` bo'ladi (g3 = 2-ustun). Bo'sh katak API da 0 deb hisoblanadi.

## 5. API ga so'rov

Postman: `Report check API` collection → `1 Shartlar`. Yoki `report_check.http`.

```json
{
  "inn": "<2-qadamdagi INN>",
  "form_id": "820", "yil": 2025, "period": "41", "section": "02",
  "code_1": "201", "column": "02",
  "value": 40, "condition": "katta"
}
```

Katak qiymati 47 bo'lsa, quyidagi natijalar kutiladi:

| `condition` | `value` | Kutilgan `result` |
|---|---|---|
| `katta` | 40 | `true` (47 > 40) |
| `katta` | 47 | `false` |
| `katta yoki teng` | 47 | `true` |
| `teng` | 47 | `true` |
| `teng emas` | 47 | `false` |
| `kichik` | 50 | `true` |
| `kichik yoki teng` | 46 | `false` |
| `katta nol` | (kerak emas) | `true` |

Topilmaydigan holatlar `not_found: true, code: 404` qaytarishi kerak:

- `code_1` bazada yo'q, masalan `"299"`;
- `yil` yoki `period` bo'yicha qabul qilingan hisobot yo'q;
- boshqa INN.

## 6. Natija mos kelmasa

- `logs/requests.jsonl` faylida har bir so'rov va uning sababi (`reason`) yoziladi. Katakning o'zi u yerga yozilmaydi.
- `403 IP-manzilga ruxsat yoq`: `.env` dagi `ALLOWED_IPS` ga o'z IP manzilingizni qo'shing va API ni qayta ishga tushiring.
- `401`: tokenni tekshiring. U `.env` dagi `API_TOKENS` qiymati bilan bir xil bo'lishi kerak.
- `404`, lekin SQL hisobotni topyapti: hisobot holatini (`status` 2 bo'lishi kerak), `PII_ENCRYPTION_KEY` (estat
  dagi kalit bilan bir xilmi) va `section`/`column` ning `mapping.json` bo'yicha qaysi bo'lim va ustunga to'g'ri
  kelishini tekshiring.

## Ma'lum cheklov: 2026-yil

2026-yilda 820 formasiga "Korxona rekvizitlari" bo'limi qo'shilgan, shuning uchun bo'limlar bittaga surilgan:
`form_820_3` = 1-bob, `form_820_4` = 2-bob. `mapping.json` hozir faqat 2025 tuzilishiga mos. 2026 hisobotlari uchun
`section` noto'g'ri bobni ko'rsatadi. Buni tuzatish uchun `mapping.json` da bo'limlarni yilga qarab ajratish kerak.
