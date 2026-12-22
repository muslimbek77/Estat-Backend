# report_check_api

Statistik hisobot ko'rsatkichini tekshirish (validatsiya) veb-xizmati. Asos: TY "Statistik hisobot validatsiya"
(`TY_Statistik_hisobot_validatsiya (2) (1).docx`).

`POST /api/v1/report/check` so'rov parametrlari bo'yicha estat bazasidan ko'rsatkichni topadi va faqat
`not_found` / `result` qaytaradi. Hisobotdagi qiymatning o'zi javobga ham, jurnalga ham chiqmaydi.

estat'dan alohida servis: FastAPI, estat bazasiga **faqat o'qish** uchun ulanadi, estat kodiga bog'liq emas.

## Ishga tushirish

```bash
cp .env.example .env          # DATABASE_URL, PII_ENCRYPTION_KEY, API_TOKENS, ALLOWED_IPS
docker compose up -d --build  # 127.0.0.1:8787 → oldiga nginx (deploy/nginx.conf)
```

Lokal (Docker'siz):

```bash
python -m venv venv && venv/Scripts/pip install -r requirements-dev.txt
venv/Scripts/python -m pytest -q
venv/Scripts/python -m uvicorn app.main:app --host 127.0.0.1 --port 8787
```

`requirements.txt` — Python 3.10+. Python 3.9 da `pip install -r requirements-py39.txt`
(fastapi 0.129+ 3.9 ni qo'llamaydi; versiyalar 32-bit Python uchun ham wheel bilan). 3.8 va undan eskisi qo'llanmaydi.

`DOCS_ENABLED=true` bo'lsa Swagger: `http://127.0.0.1:8787/docs`. Namuna so'rovlar: `report_check.http`.

## So'rov / javob

```json
POST /api/v1/report/check
Authorization: Bearer <token>

{"inn": "301234567", "form_id": "820", "yil": 2025, "period": "41", "section": "02",
 "code_1": "201", "code_2": "", "code_3": "", "code_4": "", "code_5": "", "code_6": "", "code_7": "",
 "column": "01", "value": 100.00, "condition": "katta yoki teng"}
```

| Holat | HTTP | Javob |
|---|---|---|
| Topildi, shart bajarildi | 200 | `{"not_found": false, "result": true, "code": 200, "message": "OK"}` |
| Topildi, bajarilmadi | 200 | `{"not_found": false, "result": false, "code": 200, "message": "OK"}` |
| Topilmadi | 200 | `{"not_found": true, "result": false, "code": 404, "message": "Korsatkich topilmadi"}` |
| Katakda son emas (matn) | 200 | `{"not_found": false, "result": false, "code": 200, "message": "Korsatkich qiymati sonli emas"}` |
| Noto'g'ri so'rov | 400 | `message` da qaysi maydon |
| Token yo'q / noto'g'ri | 401 | |
| IP white list da emas | 403 | |
| Noma'lum URL / usul | 404 / 405 | |
| Limitdan oshdi | 429 | |
| Texnik ishlar / baza ishlamayapti | 503 | |
| Ichki xatolik | 500 | |

Barcha xatolarda ham tana bir xil: `{not_found, result, code, message}`.

## Qidiruv algoritmi (TY 7.5)

1. `form_id` + `yil` → `app_formtype` (mapping orqali, masalan `1-TM` → `820`).
2. `section` → `app_reporttype`: `mapping.json` dagi aniq moslik → `json_form_id` → varaq tartibi
   (Titul = `"00"`, keyingi varaq `"01"` …). To'liq ro'yxat: `docs/bolimlar_malumotnomasi.csv`.
3. `inn` → shifrlanadi (estat bilan bir xil AES kalit) → `app_organization` → shu forma/yil/davr bo'yicha
   **tasdiqlangan** (`ACCEPTED_STATUSES`, standart `2` — Qabul qilindi) `app_reportroot` lardan eng so'nggisi
   (`checked_at`, `last_updated`, `id` bo'yicha).
4. `data_report` (shu bo'lim) → `data_report_cells.row = code_1`. `code_1` boshidagi nollarsiz ham qidiriladi
   (`"0201"` → `"201"`), aniq moslik ustun.
5. `code_2 … code_7` — har biri oldingi satrning pastki satrlari (`parent_id`) ichidan, B ustuni (yoki mapping'dagi
   `levels`) bo'yicha (dinamik jadvallar, masalan OKED bo'yicha qatorlar). Pastki satrlar odatda `"101.1"`
   ("ulardan") satriga ilingan — `code_1` `"101.1"` ham, `"101"` ham bo'lishi mumkin.
6. `column` → `g` ustun: avval satrda satr kodi (B ustun) turgan `g` aniqlanadi (820 da `g1`, 215/207 da `g2`,
   chunki `g1` da nomi), `column` N = B dan keyingi N-ustun, `"B"` = B ustunning o'zi. Qiymat son sifatida o'qiladi (`"1 234,5"` → `1234.50`), bo'sh → `0`,
   ikkala tomon 2 xonagacha yaxlitlanadi va `condition` bo'yicha solishtiriladi.

## mapping.json

TY kodlari estat'dagidan farq qiladi, moslik shu faylda. Servisni qayta ishga tushirish kerak.

```json
{
  "periods": {"01": 1, "…": 0, "21": 13, "41": 17},
  "columns": {"offset": 1, "letters": {"B": "g1"}},
  "match_without_leading_zeros": true,
  "forms": {
    "1-TM": {
      "estat_form_id": "1003",
      "sections": {"01": "form_1003_2"},
      "columns": {"03": "g5"},
      "levels": {"form_1003_3": ["g2", "g3"]}
    }
  }
}
```

- `periods` — TY davr kodi → `app_period.id`. Yarim yillik `31/32` hozircha `18/19` ("2 martalik") ga bog'langan.
- `columns.offset` — B ustunini satrdan aniqlab bo'lmasa: raqamli ustun → `g(N + offset)`.
- `forms.<form_id>` — forma bo'yicha istisnolar; formani yozmasa ham bo'ladi (unda `form_id` estat'dagidek
  `"820"` deb yuboriladi, `section` = `json_form_id` yoki varaq tartibi, Titul = `"00"`).
- `levels.<json_form_id>` — `code_2`, `code_3` … qaysi ustundan qidiriladi. Yozilmasa — B ustunidan.

Bo'limlar ma'lumotnomasi (Raqamli hukumat uchun, `section` kodlari): `python tools/export_sections.py`
→ `docs/bolimlar_malumotnomasi.csv` (form_id; yil; section; estat varag'i; bob; nomi).

## Xavfsizlik

- **IP white list** — `ALLOWED_IPS` (CIDR) va nginx `allow/deny`. `X-Forwarded-For` faqat `TRUSTED_PROXIES`
  dan kelganda hisobga olinadi.
- **Avtorizatsiya** — `API_TOKENS=nom:token`. `Bearer <token>`, `X-API-Key` yoki `Basic base64(nom:token)`
  (TY'da tur hali tanlanmagan — uchalasi ishlaydi). Taqqoslash `hmac.compare_digest`.
- **Rate limit** — `RATE_LIMIT_PER_MINUTE` (mijoz bo'yicha). Bir nechta worker'da Redis orqali.
- **Qiymatni "ikkiga bo'lib" topishga qarshi** — `INDICATOR_LIMIT_PER_DAY`: bitta ko'rsatkichga
  (inn+forma+yil+davr+bo'lim+kodlar+ustun) kuniga N tadan ko'p so'rov → 429. Busiz `value` ni o'zgartirib
  ~30 so'rovda aniq qiymatni topish mumkin.
- **Baza** — `default_transaction_read_only=on`, `statement_timeout`; prod'da alohida read-only foydalanuvchi
  (`sql/002_readonly_user.sql`), SQL'da faqat parametrlar, ustun nomlari `g1…g45` ro'yxatidan.
- **Jurnal** — `logs/requests.jsonl` (kunlik, `LOG_RETENTION_DAYS=400`), ixtiyoriy `report_check_log` jadvali.
  INN shifrlangan holda yoziladi (`inn_enc`, estat bilan bir xil — kerak bo'lsa qidirish mumkin).

## Kelishilishi kerak (TY'dagi bo'sh joylar)

- Avtorizatsiya turi va IIP/RMP IP manzili (white list uchun).
- Rate limit soni (TY 5: "bir daqiqada ___ ta").
- `form_id` ma'lumotnomasi: TY namunasidagi `1-TM` kabi kodlar ishlatilsa → `mapping.json.forms.<kod>.estat_form_id`.
  Hozir estat raqami (`820`, `215` …) yuboriladi.
- `docs/bolimlar_malumotnomasi.csv` ni Raqamli hukumatga berish (`section` kodlari).
- TY ga qo'shish: bitta ko'rsatkichga kunlik limit (`INDICATOR_LIMIT_PER_DAY`, 429) va `period` faqat 7.3 dagi
  qiymatlar (boshqasi → 400).
- "Tasdiqlangan" = faqat "Qabul qilindi" (2) mi yoki "Yuborildi" (4) ham.
- Test muhiti manzili.

## Windows / PowerShell

Avval `.env.example` ni ko'rib chiqing va `.env` ni faqat hali mavjud bo'lmasa yarating:

```powershell
Set-Location D:\loyihalar\report_check_api
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

`.env` da haqiqiy `DATABASE_URL`, 32 baytli `PII_ENCRYPTION_KEY`, tasodifiy va
yetarlicha uzun `API_TOKENS`, hamda zarur mijozlar uchun `ALLOWED_IPS` sozlang.
Ma'lumotlar bazasi uchun alohida, faqat o'qish huquqli hisob ishlating; admin
credential'larini qo'llamang. Shifrlash kaliti E-Stat bazasidagi INN qiymatlarini
ochish uchun mos bo'lishi kerak. Kalit/token/parolni README'ga, chatga yoki git'ga
qo'shmang.

Docker orqali ishga tushirish:

```powershell
docker compose up -d --build
docker compose ps
docker compose logs --tail=100 api
```

Servis hostda faqat `127.0.0.1:8787` da tinglaydi. Swagger kerak bo'lsa, faqat lokal
sinovda `.env` dagi `DOCS_ENABLED=true` qilib API'ni qayta yarating; production'da
o'chirilgan holda qoldiring. `ALLOWED_IPS` sabab health va API so'rovlari ham ruxsat
berilgan client/proxy manzilidan kelishi shart.

## Health va muammolarni aniqlash

- Health: `http://127.0.0.1:8787/api/v1/health`. Javob `403` bo'lsa, so'rov manzili
  `ALLOWED_IPS` va `TRUSTED_PROXIES` qoidalariga mosligini tekshiring.
- `503` yoki DB xatosi: konteyner ichidan `DATABASE_URL` host/port'iga yetib borishini,
  read-only foydalanuvchining kerakli jadval va ustunlarni o'qiy olishini tekshiring.
  Windows hostidagi DB uchun `host.docker.internal` ishlatilishi mumkin; DB porti
  host firewall va PostgreSQL listen/authorization sozlamalarida ham ruxsatli bo'lishi kerak.
- `not_found=true`: `form_id`, davr, bo'lim mapping'i va tasdiqlangan submission statusini
  tekshiring; `mapping.json` o'zgargan bo'lsa servisni qayta yarating.
- Yangi log ko'rinmasa: `logs/requests.jsonl` volume yo'li va konteynerdagi yozish
  ruxsatlarini tekshiring. Jurnalga hisobot qiymatlari yozilmaydi.
- Servisni to'xtatish: `docker compose down`. Oddiy to'xtatishda `-v` ishlatmang.
