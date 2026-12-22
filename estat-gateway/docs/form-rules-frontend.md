# Forma qoidalari (mantiq): frontend uchun

Eski tizimda har forma va yil uchun alohida `logic_*.js` bor edi va u faqat brauzerda ishlardi. Endi qoidalar
**ma'lumot**: JSON faylda saqlanadi, bazaga yuklanadi, T3 javobi bilan frontendga keladi va **serverda ham**
bajariladi. Server natijasi yakuniy hisoblanadi.

Frontendning ikkita vazifasi bor:

1. **Hisobot sahifasi.** Qoidalarni T3 dan oladi va katak o'zgarganda darhol tekshiradi, hisoblaydi, bloklaydi.
   Bu foydalanuvchiga qulaylik uchun. Saqlash va yuborishda server o'zi hammasini qayta tekshiradi.
2. **Admin sahifasi.** Qoidalar faylini yuklash (avval tekshirish, keyin qo'llash) va joriy qoidalarni yuklab
   olish.

Spec formati va semantikasi [ARCHITECTURE.md](ARCHITECTURE.md) 10.1 da (EL v1.2, eski `estat_logic.js`).
Backend tomoni `estat-core/docs/form-rules.md` da.

---

## 1. Qoidalar qayerdan keladi (T3)

`GET /core/api/v1/forms/{form_id}/versions/{version_id}/` (ETag bilan) javobida:

| Maydon | Nima |
|---|---|
| `rules_status` | `none` / `partial` / `complete`. `none` va `partial` da "qoidalar to'liq emas" banneri |
| `sections[].rules` | Shu bo'limda ishlaydigan qoidalar, bajarilish tartibida |
| `submit_rules` | Yakuniy qoidalar: butun hisobot bo'yicha, faqat yuborishda / validate'da |
| `rule_sources` | Boshqa forma manbalari: `src` nomi -> `{form, section, year, period}` |
| `sections[].rows[].cells` | Server to'ldiradigan kataklar: `prefill`, `ref`, `name_of` (backend-forms-api.md 9.3) |

Har qoida:

```json
{"id": 971, "no": "22.11", "kind": "check", "severity": "error", "needs_comment": false,
 "spec": {"left": {"r": [1401, 1428], "c": "g2"}, "op": "!=", "right": 0,
          "msg": {"uz": "1401-satr yoki 1428-satr 1-ustun to'ldirilishi shart", "ru": "..."}}}
```

Qoidalar yangi fayl yuklanganda o'zgaradi va T3 ning `ETag` i ham o'zgaradi. Forma ochilganda T3 ni
`If-None-Match` bilan so'rang (304 bo'lsa keshdagisi).

---

## 2. Turlar: kim nima qiladi

| `kind` | Frontend | Server |
|---|---|---|
| `check` | Katak o'zgarganda tekshiradi, xabarni katak yonida ko'rsatadi. `error` - qizil, `warning` - sariq | `validate` va yuborishda. `error` bo'lsa yuborilmaydi (`422 rule_violation`). Har `warning` `acknowledged` da tasdiqlanadi (`needs_comment` - izoh kamida 10 belgi) |
| `calc` | Darhol hisoblab katakka yozadi (katak `readonly`) | Saqlashda qayta hisoblab yozadi, klient yuborgan qiymat e'tiborsiz qilinadi |
| `lock` | `target` kataklarini o'chirib qo'yadi | Faqat `clear: true` ni majburlaydi |
| `sanitize` | Manfiy sonni o'chiradi, `precision` gacha yaxlitlaydi | Manfiy son - `422`, qiymat yaxlitlanadi |

`unique`, `oneOf`, `required`, `sections`, `visible` ARCHITECTURE.md 10.1 da bor, 602 da hali uchramaydi.

### Hozir 602 / 2025 da nima ishlatiladi

Dvijokda avval shularni qo'llab-quvvatlang (1878 qoida bo'yicha sanalgan):

| Turi | Ishlatiladi |
|---|---|
| Spec kalitlari | `left`, `op`, `right`, `when`, `msg`, `each: {rows: [...]}` (41), calc: `target`, `value`, `round`; sanitize: `precision`, `noNegative` |
| `op` | `>` `=` `>=` `<=` `!=` `<`, `between` (`right: [min, max]`), `in` (`org` bilan, `"01*"` - prefiks), `fail` (doim buziladi, shart `when` da), `filled`, `startsWith` |
| Term | `r` (son, `"0161101"` kabi matn, ro'yxat), `c`, `s` (boshqa bo'lim, 1418 marta), `src` (744), `round`, `sub` / `mul` / `div` / `abs`, massiv = yig'indi, `{"org": "oked"}` |
| `when` | Bitta shart, massiv = VA, `{"any": [...]}` = YOKI |
| Xabar | `{left}`, `{right}`, `{row}` (each da joriy satr kodi). Xabar oldiga `no` qo'shiladi: `"22.11 \| ..."` |

Semantika (ikkala tomonda bir xil bo'lishi shart, ARCHITECTURE.md 10.1):
- bo'sh katak arifmetikada 0;
- 0 ga bo'lish NA, NA li shart baholanmaydi (xato chiqmaydi);
- taqqoslash nisbiy tolerantlik bilan;
- yaxlitlash half-up (`roundTo`).

Test to'plami: `estat-core/tests/rules/fixtures.json`. Shu spec + ma'lumot dvijokda kutilgan natijani berishi kerak.

### Qaysi qoidani frontend bajaradi

| Qoida | Frontendda |
|---|---|
| Termlarida faqat joriy bo'lim (`s` yo'q) | Ha, darhol |
| `s` bor (shu hisobotning boshqa bo'limi, 380 ta) | Ha, o'sha bo'limlar ma'lumoti yuklangan bo'lsa (T5 GET). Yuklanmagan bo'lsa - o'tkazib yuboring |
| `src` bor (`prev_year` yoki `rule_sources` dagi boshqa forma, 557 ta) | **Yo'q.** Bu ma'lumot frontendda yo'q, faqat server tekshiradi |
| `submit_rules` (692 ta) | Shart emas. Yuborishdan oldin `POST /reports/{id}/validate/` chaqiring |

Tavsiya etilgan oqim:
- **katak o'zgarganda:** joriy bo'limning `calc` -> `check` -> `lock` qoidalari;
- **"Tekshirish" tugmasi va yuborishdan oldin:** `POST /core/api/v1/reports/{id}/validate/` (to'liq natija:
  `errors`, `warnings`, `skipped`);
- **yuborish:** `POST /reports/{id}/submit/`, `acknowledged` da har warning `{rule_id, section, row_uid, column,
  comment}`.

---

## 3. Admin: qoidalar faylini yuklash

Faqat `admin` roli. Boshqalarga `403`, tokensiz `401`.

### Sahifa

```
Forma qoidalari
  [Fayl tanlash: 602-2025.json]   [Tekshirish]
  -> natija: 602 / 2025, 1878 qoida (check 1540, calc 305, lock 21, sanitize 12), manbalar 34
     yoki xatolar jadvali: # | joy | qoida | xabar
  [Qo'llash]  (faqat tekshiruv o'tgandan keyin, tasdiqlash oynasi bilan)

  Forma versiyasi tanlanganda: [Joriy qoidalarni yuklab olish]
```

### Yuklash

`POST /core/api/v1/forms/rules/import/?dry_run=true`, `multipart/form-data`, maydon `file`.

- `dry_run=true` (standart): fayl to'liq tekshiriladi, bazaga **yozilmaydi**.
- `dry_run=false`: versiyaning **barcha** qoidalari fayldagilar bilan almashtiriladi (shu jumladan `cells`
  sozlamalari). Bitta xato bo'lsa ham hech narsa yozilmaydi.
- Forma va yil fayl ichidagi `form` / `year` dan olinadi. URL'da forma ko'rsatilmaydi.

```js
const fd = new FormData();
fd.append('file', fileInput.files[0]);
const r = await fetch('/core/api/v1/forms/rules/import/?dry_run=true', {
  method: 'POST', headers: { Authorization: `Bearer ${token}` }, body: fd,
});
```

Javob `200`:

```json
{"form": "602", "year": 2025, "version_id": 12, "rules": 1878,
 "by_kind": {"calc": 305, "check": 1540, "lock": 21, "sanitize": 12},
 "rules_status": "partial", "sources": ["f622_3_p16", "fx4", "..."], "cells": 8, "dry_run": true}
```

Xatolar:

| Status | `code` | Qachon |
|---|---|---|
| 413 | `payload_too_large` | Fayl 10 MB dan katta (602 - 1,3 MB) |
| 422 | `invalid_json` | JSON emas yoki UTF-8 emas |
| 422 | `invalid_rules_file` | Mazmunida xato. `errors` - har muammo alohida |
| 403 | `permission_denied` | Admin emas |

```json
{"code": "invalid_rules_file", "detail": "Qoidalar faylida 3 ta xato, hech narsa yozilmadi",
 "errors": [
   {"path": "rules[100]", "index": 100, "no": "4.85", "message": "spec xato: Noma'lum operator: '=>'"},
   {"path": "rules[200]", "index": 200, "no": null, "message": "bo'lim topilmadi 'form_602_99'"},
   {"path": "cells.form_602_2.10", "index": null, "no": null, "message": "..."}
 ]}
```

`index` - fayldagi `rules` massivi indeksi (0 dan). Muharrirda shu qatorni ko'rsatish uchun ishlatiladi.
`path: null` - umumiy xato, masalan forma yoki versiya topilmadi.

### Yuklab olish

`GET /core/api/v1/forms/{form_id}/versions/{version_id}/rules/export/` qaytaradi:
- yuklash bilan **aynan bir xil formatdagi** JSON;
- `Content-Disposition: attachment; filename="602-2025.json"`.

Faylni tahrirlab qayta yuklash mumkin. Fayl -> baza -> fayl o'zgarmaydi. Istisnolar:
- `about`, `cells_note` kabi izoh maydonlari bazada saqlanmaydi va yo'qoladi;
- o'chirilgan qoidalar `"is_active": false` bilan keladi.

Fayl nomini `Content-Disposition` dan o'qish shart emas: `${form}-${year}.json`.

---

## 4. Qoidalar fayli (qisqa)

```jsonc
{
  "form": "602", "year": 2025, "rules_status": "partial",
  "sources": {"fx4": {"form": "622", "section": "form_622_4", "year": 0,
                      "period": {"type": "quarter", "number": 4}}},
  "cells": {"form_602_2": {"10": {"g3": {"prefill": "org.region_code"}}}},
  "rules": [
    {"section": "form_602_3", "no": "3.1", "kind": "check", "severity": "error",
     "spec": {"left": {"r": 102, "c": "g2"}, "op": ">=", "right": {"r": 103, "c": "g2"},
              "msg": {"uz": "102-satr 1-ustun ({left}) ≥ 103-satr 1-ustun ({right})", "ru": "..."}},
     "note": "logic_602_3.js greaterOrEqualByRows(102, 103)"},
    {"section": null, "no": "Y33.5", "kind": "check", "severity": "warning", "needs_comment": true, "spec": {...}}
  ]
}
```

- `section: null` - yakuniy qoida (T3 da `submit_rules`).
- `is_active: false` - qoida saqlanadi, lekin ishlamaydi.
- `note` - qayerdan o'girilgani (eski fayl va funksiya). T3 da yo'q, faqat eksportda.

Asosiy manba hozircha repodagi `estat-core/app/rules/<forma>/<yil>.json`. U git'da turadi va review qilinadi.
Admin paneldan yuklangan o'zgarishni saqlab qolish uchun eksport qilib backendga bering, u repoga yoziladi.
Aks holda keyingi `import-rules` uni ustidan yozadi.

---

## 5. Hozirgi holat (2026-11-19)

- **602 / 2025, `partial`.**
  - 2- va 3-bo'lim qo'lda o'girilgan.
  - Qolgan bo'limlar eski `logic_602_*.js` dan avtomatik o'girilgan (`estat-core/scripts/legacy_rules`), eski
    JS bilan differensial test qilingan.
  - Jami: 1540 check (692 tasi yakuniy), 305 calc, 21 lock, 12 sanitize.
  - Dinamik bo'limlar (26, 28, 30, 31) qoidalari hali yo'q.
- **Qolgan formalar** - `rules_status: none`.
- **Tashqi manbali qoidalar** (557 ta: 4-fx / forma 622, 698, 215, 601, 815 va o'tgan yil) shartli:
  `when: {"left": <tashqi katak>, "op": "filled"}`. Bu ma'lumotlar tizimda hali yo'q. Shu sabab ular hozir
  tekshirilmaydi va yuborishda ogohlantirish chiqarmaydi. Manba paydo bo'lgach o'zi ishlay boshlaydi.
  Frontend bu qoidalarni baribir bajarmaydi (2-bo'lim).
