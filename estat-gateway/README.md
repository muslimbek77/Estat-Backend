# estat-gateway

E-Stat mikroservislari uchun yagona kirish nuqtasi (nginx). Barcha servislar `estat_shared_net`
docker tarmog'iga ulanadi, gateway ularga container nomi orqali murojaat qiladi.

```
                              Brauzer / Frontend / Mobil
                                        │
                    ┌───────────────────▼───────────────────┐
                    │  estat-gateway (nginx)                │  local: http://localhost:${NGINX_PORT}
                    │  /auth  /core  /inspector  /admin  /  │  prod : api.<domen>, admin.<domen>, files.<domen>
                    └──┬───────────┬──────────────┬──────┬──┘
       estat_shared_net│           │              │      │
     ┌─────────────────▼┐  ┌───────▼───────────┐  ┌▼──────┴───────────────┐
     │ estat-auth       │  │ estat-core        │  │ estat-inspector-service│
     │ FastAPI  :8000   │  │ FastAPI :8000     │  │ FastAPI :8000          │
     │ gRPC     :50051  │◄─┤ gRPC    :50051    │─►│ gRPC    :50051         │
     │ Postgres, Redis  │  │ MinIO, Redis,     │  │ Postgres               │
     └───▲──────────▲───┘  │ Postgres+pgbouncer│  └────────────────────────┘
         │ users    │ gRPC └───────────────────┘
         │ jadvali  │ Revoke
     ┌───┴──────────┴───┐
     │ estat-admin      │  /admin/ (Django + jazzmin), o'z bazasi yo'q:
     │ Django   :8000   │  core, auth, inspector Postgres'lariga ulanadi
     └──────────────────┘
  JWT (EdDSA): auth private key bilan chiqaradi, core va inspector faqat public key bilan tekshiradi
  gRPC kontraktlari: ../estat-protos (servislar uni build paytida oladi); umumiy kod har servisning app/estat_common/ ida
```

## Yo'llar (local)

| URL                              | Servis                          |
|----------------------------------|---------------------------------|
| `http://localhost/auth/docs`     | estat-auth Swagger (faqat `DOCS_ENABLED=1`) |
| `http://localhost/auth/api/v1/…` | estat-auth API                  |
| `http://localhost/core/docs`     | estat-core Swagger (faqat `DOCS_ENABLED=1`) |
| `http://localhost/core/api/v1/…` | estat-core API                  |
| `ws://localhost/core/ws/…`       | estat-core WebSocket            |
| `http://localhost/inspector/docs`| estat-inspector Swagger (faqat `DOCS_ENABLED=1`) |
| `http://localhost/inspector/api/v1/…` | estat-inspector-service API |
| `http://localhost/admin/`        | estat-admin (Django admin)      |
| `http://localhost/grafana/`      | estat-monitoring (Grafana)      |
| `http://localhost/`              | `data/www` (frontend)           |

Nginx `/auth` va `/core` prefiksini kesib, servisga `X-Forwarded-Prefix` sarlavhasi bilan uzatadi.
`NGINX_PORT` odatda `80`; agar `.env` da boshqa port belgilangan bo'lsa, barcha `localhost`
manzillarida shu portdan foydalaning. Auth, core va inspector Swagger hujjatlari xavfsizlik
uchun sukut bo'yicha o'chirilgan; tegishli servis `.env` faylida `DOCS_ENABLED=1` qilib,
konteynerni qayta yarating.

## Ishga tushirish tartibi

> Tartib muhim: umumiy tarmoqni gateway yaratadi, qolganlar unga `external` bo'lib ulanadi.

```bash
# 1. Gateway (tarmoq yaratiladi)
cd estat-gateway
cp .env.example .env          # local uchun o'zgartirish shart emas
docker compose -f docker-compose.local.yml up -d --build

# 2. Core
cd ../estat-core
docker compose up -d --build

# 3. Auth  (.env: JWT_PRIVATE_KEY; `inv jwt-keys` chiqargan JWT_PUBLIC_KEY -> core va inspector .env)
cd ../estat-auth
docker compose up -d --build

# 4. Inspector (JWT_PUBLIC_KEY o'sha public key)
cd ../estat-inspector-service
docker compose up -d --build

# Tekshirish
curl http://localhost/health
curl http://localhost/auth/api/v1/common/health/
curl http://localhost/core/api/v1/common/health/
curl http://localhost/inspector/api/v1/common/health/

# 5. Admin panel (uchala servis bazasiga va auth gRPC ga ulanadi, shuning uchun eng oxirida)
cd ../estat-admin
docker compose up -d --build
curl http://localhost/admin/login/
```

2–4-qadamlar orasidagi tartib muhim emas (ular bir-biriga ishga tushishda bog'liq emas), faqat gateway birinchi bo'lsin.
Agar 80-port band bo'lsa, `.env` da `NGINX_PORT=8088` qiling va manzillarni `http://localhost:8088/...` deb oching.

Nginx upstream'larni so'rov paytida aniqlaydi: servis hali ko'tarilmagan bo'lsa ham gateway ishga tushadi,
faqat o'sha yo'l servis tayyor bo'lguncha `502` qaytaradi.

To'xtatish teskari tartibda: inspector → auth → core → gateway.

## Windows'da barcha servislarni ishga tushirish

Quyidagi buyruqlarni PowerShell'da bajaring. Har bir servis katalogida `.env` fayli
bo'lishi va undagi sozlamalar to'g'ri bo'lishi kerak. Birinchi marta `estat-protos`
hamda servis image'larini build qilish uchun `--build` parametrini qo'shing.

```powershell
Set-Location D:\loyihalar\estat-gateway
py -m pip install invoke python-dotenv
# Faqat .env hali yaratilmagan bo'lsa:
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
# Faqat eski monitoring ma'lumotlari backup'i bo'lmasa, bo'sh volume yarating:
docker volume create e-stat-new-backend_grafana_data
docker volume create e-stat-new-backend_prometheus_data
inv run all
inv server-status
```

`inv run all --build` barcha image'larni qayta build qiladi. `inv stop all` servislarni
teskari tartibda to'xtatadi; volume'lardagi ma'lumotlar saqlanadi. Gateway odatda
`http://localhost/` manzilida ochiladi. 80-port band bo'lsa, `estat-gateway\.env`
ichidagi `NGINX_PORT` qiymatini masalan `8080` qilib, `http://localhost:8080/` dan
foydalaning. Monitoring volume'lari tashqi volume hisoblanadi: eski ma'lumotlar kerak
bo'lsa, yuqoridagi buyruqlar o'rniga ularning backup'ini tiklang. Bo'sh volume bilan
Grafana va Prometheus tarixi bo'sh holatdan boshlanadi.

## Dev / Production (SSL)

1. `.env`: `DOCKER_COMPOSE_FILE=docker-compose.prod.yml`, domenlarni (`DOMAIN`, `API_DOMAIN`, `ADMIN_DOMAIN`,
   `MINIO_API_DOMAIN`, `MINIO_CONSOLE_DOMAIN`) va `DOMAIN_EMAIL` ni yozing. Barcha domenlar DNS da serverga qarasin.
2. Birinchi marta sertifikat olish (bitta sertifikat barcha domenlarga):
   ```bash
   ./docker/production/init-letsencrypt.sh      # dev uchun: ./docker/development/init-letsencrypt.sh
   ```
3. Keyingi safar: `docker compose -f docker-compose.prod.yml up -d` (certbot 12 soatda yangilaydi, nginx 6 soatda reload qiladi).
4. Servislar `.env` ida domenlarni qo'shing:
   - estat-core: `ALLOWED_HOSTS=api.<domen>,...`, `MINIO_PUBLIC_URL=https://files.<domen>`
   - estat-admin: `ALLOWED_HOSTS=admin.<domen>`, `CSRF_TRUSTED_ORIGINS=https://admin.<domen>`, `SECURE_COOKIES=1`
   - estat-auth va estat-inspector-service: `ALLOWED_HOSTS=api.<domen>,...`, `CORS_ORIGINS=https://<domen>`

Sertifikatlar certbot tomonidan avtomatik yangilanadi. Sertifikatni qayta chiqarish yoki
tiklashdan oldin amaldagi certbot konfiguratsiyasi va zaxira nusxasini tekshiring.
`data/certbot/conf` ichidagi fayllarni qo'lda yoki ommaviy o'chirmang: bu ishlayotgan
TLS konfiguratsiyasini buzishi mumkin.

## Tekshirish va muammolarni aniqlash

PowerShell'da gateway repo ichidan:

```powershell
inv server-status
docker compose logs --tail=100
inv network
```

- Gateway `502` qaytarsa, `inv server-status` bilan tegishli servis holatini va
  `docker compose logs` bilan uning loglarini tekshiring. Servislar gateway'dan keyin
  ishga tushayotgan bo'lsa, health tekshiruvi tayyor bo'lishini kuting.
- Gateway `400 Invalid host header` qaytarsa, so'rovdagi hostname'ni
  `estat-gateway\.env` dagi `ALLOWED_HOSTS` ro'yxatiga qo'shing.
- Gateway `404` qaytarsa, manzil/prefix'ni tekshiring; `/auth/docs`, `/core/docs` va
  `/inspector/docs` faqat tegishli `DOCS_ENABLED=1` bo'lganda mavjud.
- `inv run all` paytida umumiy tarmoq xatosi chiqsa, gateway Compose faylini tekshirib,
  avval `inv run gateway` ni bajaring.
- Monitoring external volume topilmasa, avval mavjud volume nomini `docker volume ls`
  bilan tekshiring. Eski ma'lumot kerak bo'lmasa va volume hali yo'q bo'lsa, yuqoridagi
  yaratish buyrug'ini bajaring.

## invoke buyruqlari

```bash
pip install invoke python-dotenv
inv build && inv up      # .env dagi DOCKER_COMPOSE_FILE bo'yicha
inv reload               # nginx -t va konfiguratsiyani to'xtatmasdan qayta yuklash
inv logs                 # loglar
inv network              # umumiy tarmoqdagi konteynerlar
inv server-status        # barcha servislar: UP / QISMAN / DOWN (inv server-status -t core,auth --verbose)
inv down
```
