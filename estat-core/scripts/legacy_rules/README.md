# Eski logic_*.js -> qoidalar fayli (avtomatik o'giruvchi)

`stat_backend/static/js/<forma>/<yil>/logic_<forma>_<bo'lim>.js` dagi tekshiruvlarni
`app/rules/<forma>/<yil>.json` (FormRule, `docs/form-rules.md`) ga o'giradi va natijani eski JS bilan solishtiradi.

```powershell
$env:ESTAT_USER='...'; $env:ESTAT_PASSWORD='...'      # forma versiyasini o'qiy oladigan akkaunt
.\run.ps1 -Form 602 -Year 2025 -FormId 12 -VersionId 12 -Skip '0,2,3' -Keep 'form_602_2,form_602_3'
# natijalarni ko'rib chiqqach:
.\run.ps1 ... -Import
```

- `-Skip` - o'girilmaydigan fayl raqamlari (qo'lda o'girilganlar, nusxa fayllar).
- `-Keep` - repodagi fayldan saqlanadigan qo'lda o'girilgan bo'limlar.
- Natijalar `.work/<forma>-<yil>/` da (gitda emas): `merged.json`, `report.txt` (o'girilmaganlar va sababi),
  `diff_*.txt` (solishtirish), `empty_sources.txt`.

Talablar: python 3.10+ (`esprima` - `.venv` ga o'zi o'rnatiladi), node, ishlab turgan `estat_app` konteyneri
(T3 va `import-rules --dry-run`), forma avval `import-forms` bilan yuklangan bo'lishi kerak.

## Qanday ishlaydi

1. **Tahlil.** Fayl `esprima` bilan AST ga aylanadi. `errorChiqar(...)` - `error`, `errorChiqarDop(...)` - `warning`
   (`needs_comment`). Argument o'zgaruvchi bo'lsa (`let dl03 = f(...)`), uning chaqiruvi olinadi. `focusout`
   dagi boshqa chaqiruvlar - `calc`, `doAsDisabledByRow` - `lock`, manfiy/`toFixed` - `sanitize`.
2. **Simvolik bajarish** (`convert.py`, `Interp`). Funksiya chaqiruvdagi argumentlar bilan bajariladi, katak qiymati
   o'rnida EL termi bo'ladi:
   - `children[N]` -> bo'lim `body` idagi `cells[N-1]` ustuni (`children[0]` - satr raqami katagi);
   - `querySelectorAll('[data-column_id="g1"]').forEach` - bo'limning haqiqiy satrlari ustida yoyiladi, shuning
     uchun `elem.value == R`, oraliqlar, `rows.forEach(...)` va `||` shartlari o'z-o'zidan to'g'ri ishlaydi;
   - `reportFetcher('form_X_N', yil, davr)` / `newreportFetcher` + `form_json_id` -> `s` (shu hisobot bo'limi),
     `src: prev_year` yoki `sources` dagi boshqa forma (davr - eski `app_period.id` jadvali bo'yicha);
   - `$('#organization_oked').val()` -> `{"org": "oked"}`, `startsWith` -> `in ["01*"]`.
3. **Qoida.** `return SHART ? xabar : ''` dan xato sharti olinadi: oxirgi taqqoslash inkori - tasdiq
   (`left op right`), qolganlari - `when`; `a < min || a > max` -> `between`; bo'lmasa `op: fail`.
   Har satr uchun bir xil shart chiqsa - `each: {rows: [...]}`. Xabardagi `${v1}` - `{left}` / `{right}` /
   `{row}`, boshqa qiymatlar qavsi bilan olib tashlanadi.
4. **Tashqi manba.** `src` li (boshqa forma, o'tgan yil) tekshiruvga `when: {"left": <katak>, "op": "filled"}`
   qo'shiladi: manba hisobot tizimda bo'lmasa qoida ishlamaydi (aks holda qiymatlar 0 va har tashkilotda bekorga
   xato / izoh talab qiluvchi warning). Farq: manba bor, lekin aynan shu katak bo'sh bo'lsa ham tekshirilmaydi.
   O'chirish: `convert.py ... --no-guard-external`. Testda tashqi kataklar bo'sh qoldirilmaydi (0).
5. **Calc.** Sikl ichida har qadamda yozilsa - oxirgi qiymat; bir katakka ikki funksiya yozsa - `focusout` dagi
   oxirgisi (eski tizimda u yutadi); yig'indidagi oraliq yaxlitlashlar (`sanitize` aniqligida) soddalashtiriladi.

Tanimagan narsada qoida **chiqmaydi** va `report.txt` ga sababi yoziladi (taxmin qilinmaydi). Alohida toifalar:
- `shart doim yolg'on` / `qoida aynigan` - murojaat qilingan satr bo'limda yo'q: eski JS fayl boshqa yil
  tuzilishiga yozilgan, eski tizimda ham ishlamagan;
- `undefined bilan solishtirish`, `aniqlanmagan global` - fayl darajasidagi noma'lum ma'lumot (masalan
  `eval(last_year_report)` integratsiyasi);
- dinamik bo'limlar (template satrlar) - hali qo'llab-quvvatlanmaydi.

## Tekshiruv (differensial test)

`harness.py gen` tasodifiy ma'lumot yaratadi (bo'limlar tuzilishi va qoidadagi o'zgarmaslar asosida),
`legacy_runner.js` eski funksiyani soxta DOM bilan Node'da bajaradi, `harness.py cmp` xuddi shu ma'lumotda
`apps/forms/rules/engine.py` ni ishlatadi va natijani (xato bor/yo'q, calc - katak qiymati) solishtiradi.
Hech marta xato bermagan qoidalar keng qiymatlar (manfiy, katta sonlar) bilan qayta sinaladi.

Kelishilgan farqlar (`classify.py`): eski JS `parseFloat(x)` dan keyin `|| 0` yo'q joyda bo'sh katak `NaN` bo'lib
xato beradi - bizda bo'sh katak 0; 0 ga bo'lish bizda NA (`skipped`).

`empty_sources.py` - boshqa forma / o'tgan yil manbasi bo'sh bo'lsa (bizda hali yo'q) bekorga chiqadigan qoidalar.

## 602 / 2025 natijasi

1528 check (556 tasi tashqi manba sharti bilan), 304 calc, 19 lock, 11 sanitize; 323 chaqiruv o'girilmadi
(118 tasi eski tizimda ham ishlamagan, 82 - dinamik bo'limlar). Solishtirish (tashqi manba bor holatda):
1528 check va 304 calc - barcha holatda bir xil. Tashqi manba bo'sh bo'lsa - birorta qoida xato bermaydi.
Shartdan oldin 32 check eski `NaN` xatosi (bo'sh 4-fx katagi) sababli farq qilardi. `logic_602_0.js` ("barcha mantiqlarni tekshirish" tugmasi) -
`logic_602_33.js` ning nusxasi, o'tkazib yuborilgan.
