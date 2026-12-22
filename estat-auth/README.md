# estat-auth

E-Stat autentifikatsiya mikroservisi: foydalanuvchilar, login, JWT (access/refresh), gRPC.
Tuzilma estat-core bilan bir xil (FastAPI + SQLAlchemy async + Alembic + gRPC + supervisord).
Umumiy kod `app/estat_common/` da (servisning o'zida), gRPC kontraktlari `../estat-protos` dan (compose `additional_contexts`).

## Token

| Token   | Imzo                                  | Payload                                                     | Muddat    |
|---------|---------------------------------------|-------------------------------------------------------------|-----------|
| access  | EdDSA (Ed25519), `JWT_PRIVATE_KEY`    | `iss, aud, sub, user_id, role, sid, jti, type=access, iat, exp` | 15 daqiqa |
| refresh | HS256, `JWT_REFRESH_SECRET_KEY`       | `sub, sid, jti, type=refresh, iat, exp`                     | 7 kun     |

- Private key faqat shu servisda. estat-core va estat-inspector-service faqat **public key** (`JWT_PUBLIC_KEY`)
  bilan tekshiradi: ular token yasay olmaydi, bitta servis buzilsa ham boshqa foydalanuvchi nomidan token chiqmaydi.
- Kalit juftligi: `inv jwt-keys`. Kalit almashtirishda eski public key `JWT_PREVIOUS_PUBLIC_KEYS` ga yoziladi
  (token header'idagi `kid` bo'yicha tanlanadi), eski tokenlar muddati tugaguncha ishlaydi.
- Refresh token bir martalik (rotation). Ishlatilgan token qayta kelsa (o'g'irlik belgisi) foydalanuvchining
  barcha sessiyalari yopiladi. Ikki tab bir vaqtda bitta refresh bilan yangilasa ham shunday bo'ladi:
  frontend refresh'ni bitta joyda (bitta so'rov) bajarsin.
- Sessiyalar Redis'da (`auth:sess:{sid}`): logout, logout-all, parol/rol o'zgarishi va admin bloklashi
  (gRPC `RevokeSessions`) refresh tokenlarni darhol bekor qiladi. Access token muddati tugaguncha (15 daqiqa)
  ishlaydi; muhim amallarda servislar gRPC `VerifyToken` bilan sessiya ochiqligini tekshirishi mumkin.
- Login: noto'g'ri urinishlar username+IP va IP bo'yicha sanaladi (`LOGIN_MAX_ATTEMPTS`, `LOGIN_BLOCK_SECONDS`),
  har urinish `login_attempts` jadvaliga yoziladi. TOTP yoqilgan foydalanuvchidan `totp_code` talab qilinadi
  (sir `TOTP_ENCRYPTION_KEY` bilan shifrlangan). Eski Django pbkdf2 parollari login paytida argon2 ga o'tkaziladi.

## API (`/api/v1`, gateway orqali `/auth/api/v1`)

| Metod | Yo'l                              | Kim         |
|-------|-----------------------------------|-------------|
| POST  | `/auth/login/`                    | hamma       |
| POST  | `/auth/refresh/`                  | hamma       |
| POST  | `/auth/logout/`                   | hamma       |
| POST  | `/auth/logout-all/`               | token bilan |
| POST  | `/auth/register/`                 | `REGISTRATION_ENABLED=1` bo'lsa |
| GET/PATCH | `/users/me/`                  | token bilan |
| POST  | `/users/me/change-password/`      | token bilan (boshqa sessiyalar yopiladi) |
| GET/POST | `/users/`                      | admin (`?search=` username / F.I.Sh. / email / JShShIR) |
| GET/PATCH | `/users/{id}/`                | admin (rol yoki faollik o'zgarsa sessiyalar yopiladi) |
| POST  | `/users/{id}/set-password/`       | admin       |
| GET   | `/common/health/`                 | hamma       |

## gRPC (`../estat-protos/estat_protos/auth/v1/users.proto`)

`estat.auth.v1.UserService`: `GetUser`, `GetUsers` (500 tagacha), `VerifyToken`, `RevokeSessions`.
Mijoz `x-api-key` metadata'sini yuboradi (`GRPC_API_KEYS`, har mijozga alohida kalit).
Docker ichida: `estat_auth_app:50051`, hostda `127.0.0.1:15053`.

## Ishga tushirish

Avval `estat-gateway` (umumiy tarmoqni yaratadi), keyin:

```bash
cp .env.example .env
# .env: JWT_PRIVATE_KEY (inv jwt-keys), JWT_REFRESH_SECRET_KEY, DB_PASSWORD, REDIS_PASSWORD, ADMIN_PASSWORD, GRPC_API_KEYS
docker compose up -d --build
```

Konteyner ishga tushganda: `alembic upgrade heads` → `python cli.py create-admin` (`ADMIN_USERNAME`/`ADMIN_PASSWORD`,
mavjud bo'lsa tegilmaydi) → gunicorn + gRPC.

- Swagger: `http://localhost/auth/docs` yoki `http://127.0.0.1:8061/docs`; faqat
  `DOCS_ENABLED=1` bo'lganda (standart holatda o'chirilgan).

## Lokal ishlab chiqish (docker'siz)

```bash
docker compose up -d db redis
pip install -r requirements/dev.txt
inv protoc            # ../estat-protos dan app/estat_protos/ ga
inv migrate
cd app && uvicorn "main:app" --factory --reload --port 8061
```

Yangi migratsiya: `inv makemigrations users -m "add field"`.

## Testlar

```bash
pytest tests                     # TOTP unit testlari + ishlab turgan servisga smoke (127.0.0.1:8061)
cd ../estat-gateway && pytest tests   # gateway orqali auth -> core / inspector to'liq oqim
```

## Windows / PowerShell

Avval `estat-gateway` ishga tushgan bo'lishi kerak. `.env` faylini faqat hali mavjud
bo'lmaganda yarating; mavjud fayl ustidan nusxa ko'chirmang:

```powershell
Set-Location D:\loyihalar\estat-auth
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
py -m pip install invoke python-dotenv
inv jwt-keys
```

`inv jwt-keys` private/public key juftligini terminalga chiqaradi. Private key'ni faqat
`estat-auth\.env` ga, public key'ni `estat-core\.env` va
`estat-inspector-service\.env` ga kiriting. Kalitlarni chatga, README'ga yoki repoga
yubormang. Kerakli `.env` qiymatlarini to'ldirgach:

```powershell
docker compose up -d --build
docker compose ps
docker compose logs --tail=100 app
```

## Health va muammolarni aniqlash

- Gateway orqali health: `http://localhost/auth/api/v1/common/health/`.
- Bevosita health: `http://127.0.0.1:8061/api/v1/common/health/`.
- Swagger: `http://localhost/auth/docs` faqat `DOCS_ENABLED=1` bo'lganda; standart
  `.env.example` da o'chirilgan. Sozlamani o'zgartirgach
  `docker compose up -d --force-recreate app` bajaring.
- `ADMIN_USERNAME` va `ADMIN_PASSWORD` faqat yangi admin yaratilganda qo'llanadi.
  Shu username bazada avvaldan bo'lsa, konteyner uni yaratmaydi va parolini
  o'zgartirmaydi. Parolni yangilash uchun servisning tasdiqlangan admin/account-recovery
  tartibidan foydalaning; `.env` ni o'zgartirishning o'zi mavjud parolni yangilamaydi.
- Refresh/login muammosida `docker compose logs app redis` ni, `401` muammosida
  `JWT_PUBLIC_KEY` va issuer konfiguratsiyasini tekshiring.
- Gateway'dan `502` bo'lsa, auth health holati va `estat_shared_net` tarmog'ini tekshiring.
