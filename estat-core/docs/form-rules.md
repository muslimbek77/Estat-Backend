# Forma qoidalari (FormRule)

Kelishuv: `estat-gateway/docs/ARCHITECTURE.md` 10.1. Bu hujjat - amalda qanday yoziladi va eski logikadan qanday
o'giriladi.

## Qisqacha

- Qoida = eski `estat_logic.js` (EL v1.2) spec'i JSON ko'rinishida. Yangi til o'ylab topilmagan.
- Qoidalar repoda: `app/rules/<forma>/<yil>.json`. Bazaga yuklash:
  ```bash
  docker exec -w /app estat_app python cli.py import-rules --file rules/602/2025.json [--dry-run]
  ```
  Yuklash versiyaning barcha qoidalarini almashtiradi (fayl - yagona manba). Har spec yuklashda bir marta
  "quruq" bajariladi: noma'lum operator, ustunsiz term, noto'g'ri ustun nomi, yo'q bo'lim - fayl rad etiladi.
- Server: `apps/forms/rules/engine.py` (EL'ning Python nusxasi), `runner.py` (hisobot ma'lumoti bilan).
- Frontend: qoidalar T3 javobida (`sections[].rules`, `submit_rules`, `rule_sources`, `rules_status`).

## Qayerda nima ishlaydi

| `kind` | Frontend | Server |
|---|---|---|
| `check`, `required` | Katak o'zgarganda darhol | `validate` va `submit` da. `error` - yuborilmaydi, `warning` - tasdiq (`needs_comment` bo'lsa izoh, kamida 10 belgi) |
| `calc` | Darhol hisoblaydi | Saqlashda qayta hisoblab yozadi (klient yuborgan qiymat e'tiborsiz), yuborishda ham. Bo'lim versiyasini oshirmaydi |
| `sanitize` | Manfiy sonni o'chiradi, kasrni to'g'rilaydi | Manfiy son - saqlashda `422`; qiymat `precision` gacha yaxlitlanadi |
| `lock` | Katakni o'chirib qo'yadi | Faqat `clear: true` lar: shart bajarilsa katak tozalanadi. Oddiy bloklash serverda majburlanmaydi (bunday katakni ko'pincha frontend o'zi to'ldiradi) |
| `unique`, `oneOf` | Takrorni / ikkinchi tanlovni oldini oladi | Xato (jimgina o'chirilmaydi) |
| `sections`, `visible` | Tab / satrni yashiradi | Ishlatilmaydi |

`section: null` - yakuniy qoida (eski `EL.submit`): faqat yuborishda, termlarda `s` bilan bo'lim ko'rsatiladi.

## Spec

Eski EL hujjati (`estat_logic.js` boshidagi izohlar) to'liq amal qiladi. Qisqa eslatma:

```jsonc
{"left": {"r": 101, "c": "g2"}, "op": ">=", "right": {"r": [102, 104], "c": "g2", "round": 1},
 "msg": {"uz": "101-satr 1-ustun ({left}) ≥ 102 + 104 ({right})", "ru": "Стр.101 гр.1 ({left}) ≥ ..."}}
```

- Satr `r`: `101`, `[102, 104]`, `"206-211"`, `"77*"`, `"all"`. Ustun `c`: `"g2"`, `["g2","g4"]`, `"g2-g6"`, `"all"`.
- Ifodalar: massiv (yig'indi), `sub`, `mul`, `div` (0 ga bo'lish - NA), `mod`, `abs`, `min`, `max`, `agg` (+`where`),
  `lookup`, `len`, `org`, `year`, `period`, `k` (ko'paytuvchi), `round`.
- Shartlar: `= != > >= < <=` (+`tol`), `between`, `filled`, `empty`, `in`, `notIn`, `contains`, `containsAny`,
  `match`, `int`, `fail`; massiv - VA, `{"any": [...]}` - YOKI, `{"not": ...}`.
- `each: {"rows": "301-312", "cols": "g2-g8"}` - har satr / ustun uchun; `when` - qachon tekshiriladi.
- Xabar: `{row}`, `{col}`, `{left}`, `{right}`. `msg` berilmasa avtomatik matn. `col_offset: -1` - `{col}` da
  `g3` o'rniga `2` (eski `EL.colLabel`).

**Kengaytmalar** (eski EL'da yo'q):

| | Ma'nosi |
|---|---|
| `"s": "form_602_2"` | Shu hisobotning boshqa bo'limi (eski `EL.load({b1: {form: 'form_602_2'}})` o'rniga) |
| `"src": "prev_year" \| "prev_period"` | O'tgan davr hisoboti (accepted, bo'lmasa in_review/submitted) |
| `"src": "fx4"` | Boshqa forma: fayldagi `sources` da ta'riflanadi (`form`, `section`, `year`, `period`) |
| `"op": "startsWith"` | Chap qiymat o'ng qiymat bilan boshlanadi (tuman SOATO kodi - hudud kodi bilan) |
| `kind: "required"` | `{"target": {...}, "when": ...}` - shartli majburiylik |

## Server to'ldiradigan kataklar (`cells`)

Qoidalar faylidagi `cells` bo'limi: tashkilot ma'lumotidan to'ladigan va klassifikator kodining nomi yoziladigan
kataklar (`apps/forms/cells.py`). `import-rules` ularni `FormRow.cells` ga qo'yadi (fayl - yagona manba), T3 da
`rows[].cells` orqali frontendga ham boradi.

```jsonc
"cells": {
  "form_602_2": {
    "10": {"g3": {"prefill": "org.region_code"}, "g2": {"prefill": "org.region_name"}},
    "20": {"g3": {"ref": "regions", "level": "region"}, "g2": {"name_of": "g3"}}
  }
}
```

| Kalit | Server nima qiladi |
|---|---|
| `prefill` | Hisobot yaratilganda yozadi (eski hisobotda bo'sh bo'lsa, birinchi saqlashda). Katak `readonly` bo'ladi. Manbalar: `org.inn`, `org.okpo`, `org.name`, `org.oked`, `org.soato`, `org.region_code` / `org.region_name` (soato'ning 4 raqami), `org.district_code` / `org.district_name` (7 raqam) |
| `ref: "regions"` (+`level`) | Qiymat SOATO kodi, `regions` ma'lumotnomasida bo'lishi (va darajasi mos kelishi) kerak, aks holda saqlashda `422` |
| `name_of: "g3"` | Shu satrdagi `ref` katak kodining nomini yozadi. Klient yuborgan qiymat e'tiborsiz, kod o'chirilsa nom ham o'chadi |

Semantika farqlari (ARCHITECTURE.md 10.1): taqqoslashda nisbiy tolerantlik, NA'li shart baholanmaydi
(`validate` javobida `skipped`), `check` hamma buzilishni qaytaradi (birinchisini emas).

## Eski logic_*.js ni o'girish

Avval avtomatik o'giruvchi: `scripts/legacy_rules/run.ps1` (README.md). U tanimagan chaqiruvlar
(`report.txt`) quyidagi qo'lda o'girish qoidalari bo'yicha o'giriladi.

1. **Ustunni topish.** Eski kod katakka ekrandagi o'rni bilan murojaat qiladi:
   `elem.parentElement.parentElement.children[N]`. `children[0]` - satr raqami katagi, keyin satrdagi kataklar
   aynan forma JSON'idagi tartibda. Import qilingan bo'limning `layout.body` (T3 javobida `body`) shu tartibni
   saqlaydi: N-katak `{"column": "g3"}` bo'lsa, ustun `g3`. Diqqat: yuqoridagi satrdan `rowspan` bilan cho'zilgan
   katak bo'lsa, keyingi satrlarda indeks bittaga suriladi (602 rekvizitlari: 20-satrda `children[5]`, 21-satrda
   `children[4]` - ikkalasi `g3`).
   `data-index="R:C"` - R-satr (0 dan, dinamik qismda), C - shu `children` indeksi.
2. **Funksiyani turga ajratish.** `errorChiqar(...)` ichidagilar - `check` (`error`), `errorChiqarDop(...)` -
   `check` (`warning`, `needs_comment: true`: eski tizim ogohlantirishli yuborishda izoh so'rardi). Qiymat
   yozadiganlar (`.value = sum.toFixed(1)`) - `calc`. `disabled = true` - `lock`. `focusout` dagi manfiy va
   `toFixed` - `sanitize`. `reportFetcher('form_X_N', ...)` - boshqa bo'lim (`s`) yoki boshqa forma (`sources`).
3. **Xabar matni.** Eski matnni saqlang, raqamlar o'rniga `{left}` / `{right}`. Ruscha matn yo'q yoki o'zbekcha
   bilan bir xil bo'lsa - tarjima qiling va `note` ga yozing.
4. **Jimgina o'zgartirishlar.** Eski kod ba'zan noto'g'ri qiymatni o'chirib qo'yardi (9 xonali bo'lmagan
   telefon). Serverda bu - xato (`check`), qiymat o'zgartirilmaydi.
5. **`note`** - qaysi fayl va funksiyadan o'girilgani. Tekshiruvchi shu bo'yicha solishtiradi.
6. **Test.** Murakkab yoki shubhali qoidani `tests/rules/fixtures.json` ga misol sifatida qo'shing va ikkala
   tomonda ishga tushiring:
   ```bash
   python tests/rules/test_engine_fixtures.py
   node tests/rules/el_parity.js <stat_backend>/static/js/estat_logic.js
   ```
7. Fayldagi `rules_status`: hammasi o'girilib tekshirilgach - `complete`.

## Holat

| Forma | Yil | O'girilgan | Holat |
|---|---|---|---|
| 602 (1-fx) | 2025 | 2-, 3-bo'lim qo'lda (16 qoida); qolganlari `scripts/legacy_rules` bilan avtomatik: 1528 check (692 tasi yakuniy), 304 calc, 19 lock, 11 sanitize - eski JS bilan differensial test o'tgan. Tashqi manbali (4-fx, o'tgan yil va b.) 557 check - `when: filled`: manba tizimda paydo bo'lguncha ishlamaydi. O'girilmagan 323 chaqiruv (dinamik bo'limlar 26/28/30/31, murakkab kod) - `report.txt` | `partial` |

Umumiy test to'plami: Python 42/42; eski `estat_logic.js` 41/41 + 1 kelishilgan farq (katta sonlar tolerantligi).
