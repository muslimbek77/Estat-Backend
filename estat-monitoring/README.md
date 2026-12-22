# estat-monitoring

E-Stat servislarining umumiy kuzatuvi: Prometheus, Grafana, Alertmanager va exporter'lar.
Eng oxirida ishga tushiriladi: gateway, core, auth, inspector va admin tarmoqlariga ulanadi.

```powershell
Set-Location D:\loyihalar\estat-monitoring
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

`.env` da `GRAFANA_ADMIN_PASSWORD` va core/auth/inspector DB hamda Redis parollarini
to'ldiring. `GRAFANA_ROOT_URL` ni gateway `.env` dagi haqiqiy `NGINX_PORT` bilan
moslang (`80` — standart; masalan `8088` ishlatilsa, URL ham `http://localhost:8088/grafana/`
bo'lishi kerak).

Monitoring faqat gateway, core, auth, inspector va admin servislar ishga tushgach
qo'shiladi. Compose tashqi Prometheus va Grafana volume'larini talab qiladi. Avval
ularni tekshiring:

```powershell
docker volume inspect e-stat-new-backend_grafana_data
docker volume inspect e-stat-new-backend_prometheus_data
```

Tarixiy monitoring ma'lumoti kerak bo'lsa, mavjud backup'ni shu nomli volume'larga
tiklang. Backup yo'q va volume mavjud bo'lmasa, bo'sh volume yarating:

```powershell
docker volume create e-stat-new-backend_grafana_data
docker volume create e-stat-new-backend_prometheus_data
```

Keyin:

```powershell
docker compose up -d
docker compose ps
docker compose logs --tail=100
```

## Manzillar

| Nima | Manzil | Kirish |
|---|---|---|
| Grafana | `http://localhost:<NGINX_PORT>/grafana/` (odatda port 80) | `.env`: `GRAFANA_ADMIN_USER` / `GRAFANA_ADMIN_PASSWORD` |
| Prometheus | http://localhost:9090 | faqat shu kompyuterdan |
| Alertmanager | http://localhost:9093 | faqat shu kompyuterdan |

Grafana'dagi asosiy sahifa: **e-stat / E-Stat umumiy holat**.

## Nima kuzatiladi

| Manba | Qanday |
|---|---|
| gateway, auth, core, inspector, admin | blackbox: gateway orqali haqiqiy HTTP so'rov |
| gRPC portlari, pgbouncer | blackbox: TCP ulanish |
| auth, core, inspector metrikalari | `:9100/metrics` |
| Postgres (3 ta) | postgres-exporter |
| Redis (2 ta) | redis-exporter |
| MinIO | `/minio/v2/metrics/cluster` |
| Nginx | nginx-exporter, gateway'ning ichki `:8089/stub_status` |
| Barcha konteynerlar | cAdvisor: CPU, xotira, to'xtash |

## Telegram

`.env` ga `TELEGRAM_BOT_TOKEN` va `TELEGRAM_CHAT_ID` yozib, `docker compose up -d alertmanager` qiling.
Bo'sh bo'lsa, ogohlantirishlar faqat Alertmanager sahifasida ko'rinadi.

## Eslatmalar

- `core_backend` va `auth_internal` tarmoqlari `external`: core va auth oldin ishga tushgan bo'lishi kerak.
- Core Postgres va ikkala Redis umumiy tarmoqqa chiqarilmagan. Exporter'lar ularning ichki tarmog'iga ulanadi.
  Redis'larni umumiy tarmoqqa qo'shmang: ikkalasining ham `redis` alias'i bor.
- cAdvisor kamida 0.55 bo'lishi kerak: eski versiyalar Docker Desktop'dagi containerd saqlash usulida
  konteynerlarni tanimaydi.
- MinIO manzili `minio:9000`: `estat_minio` dagi `_` tufayli MinIO 400 qaytaradi.
- Prometheus va Grafana ma'lumoti `e-stat-new-backend_*` volume'larida, ular core'dan meros qolgan.

## Health va muammolarni aniqlash

- Gateway orqali Grafana: `http://localhost/grafana/`; port o'zgargan bo'lsa,
  gateway `.env` dagi portni ishlating.
- Prometheus health: `http://127.0.0.1:9090/-/healthy`; Alertmanager:
  `http://127.0.0.1:9093/`.
- `external network not found`: gateway, core va auth servislar ishga tushganini
  (`docker network ls`) tekshiring. Compose fayli `estat_shared_net`,
  `estat-core_backend` va `estat-auth_internal` tarmoqlarini kutadi.
- Grafana container start bo'lmasa: required parollar va tashqi volume nomlarini
  tekshiring. Tashqi volume bor bo'lsa, `docker volume create` unga ma'lumot qo'shmaydi.
- PostgreSQL/Redis exporter ma'lumot bermasa: monitoring `.env` dagi DB/Redis
  credential'lari tegishli servis `.env` bilan mosligini tekshiring; password'larni
  log yoki README'ga joylamang.
