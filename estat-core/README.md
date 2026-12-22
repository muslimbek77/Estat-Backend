# estat-core

E-Stat'ning asosiy FastAPI servisi. Formalar, tashkilotlar, hisobotlar va inspektor
ko'rib chiqish jarayoni shu API orqali boshqariladi. Bu alohida frontend emas; foydalanuvchi
interfeysi gateway'dagi `data/www` sahifasi bilan cheklanadi.

## Tarkibi

- `app/apps/forms` — forma katalogi, versiyalar, qoidalar va import/eksport API'lari.
- `app/apps/organizations` — tashkilotlar va a'zolik ma'lumotlari.
- `app/apps/reports` — hisobotni yaratish, saqlash, tekshirish, yuborish va tarix.
- `app/apps/review` — inspektor navbati, biriktirish, izoh, qabul/rad etish va qayta ochish.
- `app/apps/references` — hudud, davr va boshqa ma'lumotnomalar.
- `app/apps/common` — health, fayl yuklash/havolalari va umumiy endpointlar.

Servis PostgreSQL, PgBouncer, Redis va MinIO bilan ishlaydi. Auth hamda inspector bilan
gRPC orqali bog'lanadi. gRPC `.proto` manbalari yonma-yon joylashgan `estat-protos`
repo'dan image build vaqtida olinadi.

## Bog'liqliklar va Docker orqali ishga tushirish

Kerak bo'ladi: Docker Desktop, `estat-gateway` va `estat-protos` kataloglari. Gateway
servislar foydalanadigan `estat_shared_net` tarmog'ini yaratadi; shu sababli uni birinchi
ishga tushiring. To'liq ekotizim uchun auth va inspector servislarini ham ishga tushiring.

PowerShell:

```powershell
Set-Location D:\loyihalar\estat-core
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

`.env` ichida kamida quyidagilarni tekshirib, haqiqiy development qiymatlari bilan
to'ldiring: `DB_PASSWORD`, `REDIS_PASSWORD`, `MINIO_ROOT_PASSWORD`,
`MINIO_ACCESS_KEY`, `MINIO_SECRET_KEY`, `JWT_PUBLIC_KEY`,
`AUTH_GRPC_API_KEY` va `INSPECTOR_GRPC_API_KEY`. Kalit/parollarni README'ga yoki
versiya nazoratiga qo'shmang. `JWT_PUBLIC_KEY` auth servisining public kaliti bo'lishi
kerak; core token imzolamaydi.

Gateway avval ishga tushirilganidan so'ng:

```powershell
docker compose up -d --build
docker compose ps
docker compose logs --tail=100 app
```

Yoki gateway repo'sidan faqat core'ni boshqaring:

```powershell
Set-Location D:\loyihalar\estat-gateway
inv run core --build
inv server-status
```

## Manzillar

| Xizmat | Manzil |
|---|---|
| Gateway orqali health | `http://localhost/core/api/v1/common/health/` |
| Bevosita health | `http://127.0.0.1:8051/api/v1/common/health/` |
| Swagger | `http://localhost/core/docs` — faqat `DOCS_ENABLED=1` bo'lsa |
| MinIO Console | `http://127.0.0.1:9001/` |
| MinIO API | `http://127.0.0.1:9000/` |

Swagger default holatda o'chirilgan. Mahalliy tekshiruv uchun core `.env` faylida
`DOCS_ENABLED=1` qilib, ilovani qayta yarating:

```powershell
docker compose up -d --force-recreate app
```

Core PostgreSQL host portiga chiqarilmagan; ilova PgBouncer orqali ulanadi.
Docker Compose health tekshiruvlaridan o'tish funksional forma ma'lumotlari yuklanganini
yoki biznes jarayoni qabul sinovidan o'tganini anglatmaydi.

## Ma'lumotlar, migratsiyalar va saqlash

- Konteyner startida `alembic upgrade heads` bajariladi.
- `dump.sql` faqat PostgreSQL volume ilk bor yaratilganda qo'llanadi. Mavjud volume'ga
  qayta yuklanmaydi; bazani qayta yaratish yoki `docker compose down -v` ma'lumotlarni
  yo'qotishi mumkin.
- Asosiy ma'lumotlar Docker volume'larida saqlanadi. Compose'dan to'xtatish uchun
  `docker compose down` ishlating; `-v` ni faqat ma'lumotlarni o'chirish aniq maqsad
  bo'lganda va tasdiqlangan backup mavjudligida ishlating.
- MinIO'da saqlanadigan fayllar va presigned URL'lar uchun `MINIO_PUBLIC_URL` brauzer
  ko'ra oladigan manzil bo'lishi kerak.

## Ishlab chiqish va test

Development bog'liqliklarini o'rnatish:

```powershell
Set-Location D:\loyihalar\estat-core
py -m pip install -r requirements\dev.txt
```

Foydali Invoke vazifalari:

```powershell
inv protoc
inv migrate
inv makemigrations common -m "add field"
```

`inv protoc` gRPC modullarini `estat-protos` dan generatsiya qiladi. Generatsiya qilingan
fayllarni repo'ga qo'shishdan oldin `.gitignore` qoidalarini tekshiring.

Testlar:

```powershell
pytest tests
```

Testlar tarkibida servisga bog'liq smoke testlar bo'lishi mumkin. Kerakli Docker servislar
ishlab turganini va `.env` sozlamalarini tekshiring; test natijasi lokal development
konfiguratsiyasiga tegishli, production qabul sinovi o'rnini bosmaydi.

## Nosozliklarni aniqlash

- `network ... not found`: avval `estat-gateway` ni ishga tushiring va
  `estat_shared_net` mavjudligini `docker network ls` bilan tekshiring.
- DB yoki Redis health holati `unhealthy`: `.env` qiymatlari bilan Compose konteyner
  loglarini solishtiring (`docker compose logs db redis`).
- MinIO init xatosi: root va ilova foydalanuvchi sozlamalarini `.env` da tekshiring;
  app user uchun bucket permission berilishi kerak.
- `401`/`403`: `JWT_PUBLIC_KEY` auth servisiga tegishli ekanini, shuningdek auth va
  inspector gRPC API kalitlari mosligini tekshiring.
- `/docs` yoki `/openapi.json` `404`: `DOCS_ENABLED=1` qilib servisni qayta yarating.
- Gateway'da `502`: `docker compose ps`, core loglari va umumiy Docker tarmog'ini tekshiring.
