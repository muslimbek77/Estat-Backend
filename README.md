# E-Stat backend ekotizimi

[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](https://docs.docker.com/compose/)
[![Repo](https://img.shields.io/badge/GitHub-Estat--Backend-181717?logo=github)](https://github.com/muslimbek77/Estat-Backend)

E-Stat — statistik hisobotlarni qabul qilish, tekshirish va ko‘rib chiqish uchun
mo‘ljallangan servislar to‘plami. Repozitoriy Docker Compose orqali lokal muhitda
servislarni birgalikda ishga tushirish va ularning hujjatlariga tez kirish uchun
tuzilgan.

> **Holat:** backend va infratuzilma komponentlari mavjud. Rasmiy forma ma’lumotlari,
> frontend oqimlari, ayrim tashqi integratsiyalar va ishlab chiqarish qabul sinovlari
> alohida tekshirilishi kerak.

## Arxitektura

```mermaid
flowchart LR
    Client[Klientlar] --> GW[Gateway / Nginx]
    GW --> Auth[Auth API]
    GW --> Core[Core API]
    GW --> Inspector[Inspector API]
    GW --> Admin[Django Admin]
    Core --> DB[(PostgreSQL)]
    Core --> Redis[(Redis)]
    Core --> MinIO[(MinIO)]
    Auth --> AuthDB[(Auth PostgreSQL)]
    Inspector --> InspectorDB[(Inspector PostgreSQL)]
    Monitoring[Prometheus / Grafana / Alertmanager] -. kuzatadi .-> GW
    Monitoring -. kuzatadi .-> Core
    Monitoring -. kuzatadi .-> Auth
    Monitoring -. kuzatadi .-> Inspector
```

## Servislar

| Papka | Vazifasi | Lokal kirish |
|---|---|---|
| [`estat-gateway`](./estat-gateway/) | Nginx gateway va umumiy stack uchun Invoke buyruqlari | `http://localhost/` |
| [`estat-core`](./estat-core/) | Asosiy API, hisobotlar, formalar va qoidalar | Gateway orqali `/core/` |
| [`estat-auth`](./estat-auth/) | Autentifikatsiya API va gRPC | Gateway orqali `/auth/` |
| [`estat-inspector-service`](./estat-inspector-service/) | Inspektor API va gRPC | Gateway orqali `/inspector/` |
| [`estat-admin`](./estat-admin/) | Django boshqaruv paneli | `http://localhost/admin/` |
| [`estat-monitoring`](./estat-monitoring/) | Prometheus, Grafana, Alertmanager va exporter'lar | `http://localhost/grafana/` |
| [`estat-protos`](./estat-protos/) | Servislar ishlatadigan gRPC proto kontraktlari | Alohida servis emas |
| [`report_check_api`](./report_check_api/) | Hisobot qiymatini tekshiruvchi mustaqil API | `http://127.0.0.1:8787/` |

Har bir komponentning o‘z README faylida muhit o‘zgaruvchilari, endpointlar va
komponentga xos ishga tushirish tartibi berilgan.

## Talablar

- Docker Engine va Docker Compose v2 (Windows/macOS uchun Docker Desktop)
- Invoke bilan butun asosiy stackni boshqarish uchun Python 3, `invoke` va
  `python-dotenv`
- Har bir servis uchun o‘z README’sida ko‘rsatilgan `.env` sozlamalari

Invoke vositalari:

```bash
python -m pip install invoke python-dotenv
```

`estat-protos` papkasi qolgan servislar bilan bir papka ichida bo‘lishi kerak,
chunki image build jarayonida undan gRPC kod generatsiya qilinadi.

## Ishga tushirish

Avval servis README’laridagi talab qilingan `.env` qiymatlarini sozlang. `.env.example`
fayllarini boshlang‘ich namuna sifatida ishlating, ammo ularga haqiqiy parol, token,
private key yoki production sirlarini yozmang.

```bash
cd estat-gateway
inv run all
inv server-status
```

Image’larni qayta yig‘ib ishga tushirish:

```bash
inv run all --build
```

Asosiy stackni to‘xtatish:

```bash
inv stop all
```

`report_check_api` alohida Compose loyihasi. Uning papkasida `.env` sozlangach:

```bash
cd report_check_api
docker compose up -d --build
docker compose ps
```

Servislar uchun qo‘shimcha buyruqlar, portlar, health URL’lari, volume va tarmoq
sozlamalari har bir servisning README faylida berilgan.

## Hujjatlar

- [Hujjatlar mundarijasi](./docs/README.md)
- [Admin panel va AI dataset bo‘yicha yakuniy hisobot va skrinshotlar](./docs/2026-12-23-estat-admin-ai-texnik-hisobot.md) · [A4 PDF](./docs/2026-12-23-estat-admin-ai-texnik-hisobot.pdf)
- [AI uchun offline bilim to‘plamini tayyorlash](./docs/ai-dataset.md)
- [Frontend uchun 1001-shakl API namunasi](./docs/frontend-contracts/examples/README.md)
- [Ekotizim bo‘yicha qo‘llanma (HTML)](./estat-ekotizimi-qollanma.html)
- [Ekotizim bo‘yicha qo‘llanma (PDF)](./estat-ekotizimi-qollanma.pdf)

## Xavfsizlik

- Haqiqiy `.env` fayllari, tokenlar, parollar, private key va DB dump’larini
  repozitoriyga qo‘shmang. `.gitignore` bularni Git’dan chetda qoldiradi.
- `.env.example` ichidagi qiymatlar namuna; ularni production’da ishlatmang.
- `report_check_api` uchun DB foydalanuvchisiga faqat zarur o‘qish huquqlarini
  bering va API token hamda IP allowlist’ni muhitga moslang.
- `docker compose down -v` doimiy volume ma’lumotlarini o‘chirishi mumkin.

## Litsenziya

Ushbu repozitoriy uchun litsenziya hali belgilanmagan. Litsenziya aniqlanmaguncha
koddan foydalanish va uni qayta tarqatish huquqi bor deb hisoblamang.
