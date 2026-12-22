# estat-inspector-service

E-Stat inspektorlar mikroservisi. Tuzilma estat-core / estat-auth bilan bir xil
(FastAPI + SQLAlchemy async + Alembic + gRPC + supervisord), o'z Postgres bazasi bilan.
Bu servis inspektor profili va ruxsat doirasini beradi; hisobotni ko'rib chiqish
workflow'i `estat-core` review API'sida, to'liq inspektor frontend'i esa ushbu repo'da yo'q.

- HTTP: `/api/v1/...`, gateway orqali `http://localhost/inspector/...` (Swagger:
  `/inspector/docs`, faqat `DOCS_ENABLED=1`)
- gRPC: `estat.inspector.v1.InspectorService` (`estat-protos/estat_protos/inspector/v1/inspector.proto`):
  `GetInspectorByUser`. Docker ichida `estat_inspector_app:50051`, hostda `127.0.0.1:15054`.
  Mijoz (estat-core) `x-api-key` yuboradi (`GRPC_API_KEYS`).
- Autentifikatsiya: estat-auth bergan access token (EdDSA) shu servisda estat-auth **public key**i bilan
  tekshiriladi (`JWT_PUBLIC_KEY`). Bu servis token yasay olmaydi.
- Umumiy kod `app/estat_common/` da (servisning o'zida), gRPC kontraktlari `../estat-protos` dan (compose `additional_contexts`).

## API (`/api/v1`, gateway orqali `/inspector/api/v1`)

| Metod | Yo'l                       | Kim                  |
|-------|----------------------------|----------------------|
| GET   | `/inspectors/me/`          | inspector, admin     |
| GET   | `/inspectors/`             | admin                |
| GET   | `/inspectors/departments/` | inspector, admin     |
| GET   | `/common/health/`          | hamma                |

## Ishga tushirish

Avval `estat-gateway` (umumiy tarmoqni yaratadi), keyin:

```bash
cp .env.example .env     # DB_PASSWORD, JWT_PUBLIC_KEY (estat-auth: inv jwt-keys), GRPC_API_KEYS
docker compose up -d --build
```

### Windows / PowerShell

```powershell
Set-Location D:\loyihalar\estat-inspector-service
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

`.env` da kamida `DB_PASSWORD`, auth servisidan olingan `JWT_PUBLIC_KEY` va
`GRPC_API_KEYS` ni sozlang. Inspector `GRPC_API_KEYS` ro'yxatidagi core kaliti
`estat-core\.env` dagi `INSPECTOR_GRPC_API_KEY` bilan aynan mos bo'lishi kerak.
Kalitlarni README'ga yoki repoga qo'shmang. Gateway oldindan ishga tushgach:

```powershell
docker compose up -d --build
docker compose ps
docker compose logs --tail=100 app
```

## Health va hujjatlar

- Gateway orqali: `http://localhost/inspector/api/v1/common/health/`.
- Bevosita: `http://127.0.0.1:8071/api/v1/common/health/`.
- Swagger: `http://localhost/inspector/docs` faqat `DOCS_ENABLED=1` bo'lganda.
  Sozlamani o'zgartirgach `docker compose up -d --force-recreate app` bajaring.
- `docker compose down` konteynerlarni to'xtatadi va volume'larni qoldiradi. Ma'lumotni
  o'chiruvchi `docker compose down -v` buyrug'ini odatiy to'xtatishda ishlatmang.

## Yangi funksiya qo'shish

1. Model: `apps/inspectors/models/<nom>.py`, `models/__init__.py` da import → `inv makemigrations inspectors -m "..."`
2. HTTP: `apps/inspectors/router.py` (`router` avtomatik ulanadi), `schemas.py`, `services.py`
3. gRPC: `../estat-protos/estat_protos/inspector/v1/inspector.proto` ga rpc → `inv protoc` →
   `apps/inspectors/grpc.py` dagi `InspectorServicer` ga metod (mijozlarni ham qayta yig'ing)

## Testlar

```bash
pip install -r requirements/dev.txt
pytest tests            # servis ishlab turgan bo'lsa (127.0.0.1:8071)
```

Smoke testlar uchun servisning local porti ochiq va `.env` dagi DB sozlamalari to'g'ri
bo'lishi kerak. Gateway `502` qaytarsa, `docker compose ps`, ilova loglari va
`estat_shared_net` tarmog'ini tekshiring.
