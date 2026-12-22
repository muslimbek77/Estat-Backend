# estat-admin

E-Stat servislari uchun yagona admin panel (Django + jazzmin). Gateway orqali `/admin/` da ochiladi.

```
estat-gateway ──/admin/──► estat-admin (Django :8000, o'z bazasi yo'q)
                               ├─► estat_pgbouncer:6432   estat-core bazasi (default): `core` app
                               │       spravochniklar, formalar, tashkilotlar, hisobotlar (managed=False)
                               │       + Django ichki jadvallari: admin foydalanuvchilari, sessiyalar, admin log
                               ├─► estat_auth_db          `users` app: users, user_identities, totp_devices, login_attempts
                               ├─► estat_inspector_db     `inspectors` app: departments, inspectors, inspector_scopes
                               └─► estat_auth_app:50051   gRPC RevokeSessions
```

Admin'ning o'z Postgres'i yo'q: uchala servis bazasiga `estat_shared_net` orqali ulanadi.
Django'ning ichki jadvallari estat-core bazasida (eski core admin ham ularni shu yerda yaratgan).
estat-core alembic `env.py` dagi `EXCLUDED_TABLES` bu jadvallarga tegmaydi.

- Admin panelga kirish uchun Django superuser ishlatiladi (`DJANGO_SUPERUSER_*`): bu estat-auth foydalanuvchilaridan alohida.
- **Foydalanuvchilar** bo'limi estat-auth `users` jadvalini boshqaradi: qo'shish, tahrirlash, parol o'rnatish, bloklash.
  Parol estat-auth bilan bir xil argon2 formatida saqlanadi.
- Foydalanuvchi bloklansa, roli / `schema_name` i yoki paroli o'zgarsa estat-auth gRPC `RevokeSessions` chaqiriladi
  va uning barcha refresh sessiyalari yopiladi. gRPC ishlamasa saqlash bekor qilinmaydi, ogohlantirish chiqadi.
  Kontrakt: `../estat-protos/estat_protos/auth/v1/users.proto` (build paytida generatsiya qilinadi).
  `AUTH_GRPC_API_KEY` estat-auth `.env` dagi `GRPC_API_KEYS` ro'yxatida bo'lishi shart.
- O'chirish yo'q, bloklash ishlatiladi: boshqa servislarda `user_id` ga bog'langan yozuvlar bo'lishi mumkin.
- `users` jadvalining sxemasini estat-auth (alembic) boshqaradi. U yerda ustun o'zgarsa `apps/users/models.py` ham moslanadi.
- Bu qoida hamma app uchun: `apps/core/models/` estat-core, `apps/inspectors/models.py` estat-inspector-service
  SQLAlchemy modellari bilan bir xil bo'lishi kerak (admin'da barcha modellar `managed = False`).
- Hisobotlar, kirish jurnali va registr so'rovlari admin'da faqat ko'riladi: holatni servis API o'zgartiradi
  (aks holda `report_events` tarixi buziladi). OKED o'zgarishini registrga qayta yuborish uchun action bor.
- Inspektor profili qo'shilganda `user_id` estat-auth da borligi va roli `inspector` ekani tekshiriladi.
  Bo'sh qoldirilgan F.I.Sh. / JShShIR / telefon auth'dagi ma'lumotdan olinadi.

## Ishga tushirish

estat-gateway, estat-core, estat-auth va estat-inspector-service ishlab turgan bo'lishi kerak (umumiy tarmoq, uchala baza va auth gRPC).

```bash
cp .env.example .env
# SECRET_KEY, DJANGO_SUPERUSER_PASSWORD ni to'ldiring
# CORE_DB_* / AUTH_DB_* / INSPECTOR_DB_* = har bir servis .env idagi DB_NAME / DB_USER / DB_PASSWORD
# AUTH_GRPC_API_KEY = estat-auth/.env dagi GRPC_API_KEYS dan biri
docker compose up -d --build
```

- Gateway orqali: `http://localhost/admin/` (standart `NGINX_PORT=80`; port o'zgargan bo'lsa moslang), `https://admin.<domen>/admin/` (prod)
- To'g'ridan-to'g'ri: `http://127.0.0.1:8081/admin/`, health: `/health/`
- Lokal http da `SECURE_COOKIES=0`, aks holda login cookie saqlanmaydi. Prod da `1`.
- `CSRF_TRUSTED_ORIGINS` ga brauzerda ochiladigan to'liq origin, port bilan, yoziladi
  (standart lokal misol: `http://localhost`; port o'zgarganda `http://localhost:8080`).

## Windows / PowerShell

Avval gateway, core, auth va inspector konteynerlari sog'lom holatda ishlayotganini
tekshiring. `.env` faylini faqat hali yo'q bo'lsa yarating:

```powershell
Set-Location D:\loyihalar\estat-admin
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

`.env` da uchala servis DB ulanishlari, `AUTH_GRPC_API_KEY`, Django `SECRET_KEY` va
birinchi superuser parolini sozlang. Lokal HTTP uchun `SECURE_COOKIES=0` va
`CSRF_TRUSTED_ORIGINS=http://localhost` (yoki o'zgartirilgan port) qo'ying. Keyin:

```powershell
docker compose up -d --build
docker compose ps
docker compose logs --tail=100 app
```

Health: `http://127.0.0.1:8081/health/`. Gateway orqali kirish:
`http://localhost/admin/` (yoki gateway `.env` dagi `NGINX_PORT` bilan).

## Django admin hisobini boshqarish

`DJANGO_SUPERUSER_USERNAME` va `DJANGO_SUPERUSER_PASSWORD` konteyner birinchi marta
ishga tushganda yangi superuser yaratish uchun ishlatiladi. Shu username bazada
allaqachon bo'lsa, entrypoint uni topib o'tkazib yuboradi; `.env` dagi yangi parol
mavjud hisob parolini o'zgartirmaydi.

Mavjud hisob parolini yangilash uchun haqiqiy username'ni ko'rsating. Masalan, hisob
rostdan ham `admin` bo'lsa:

```powershell
docker compose exec app python manage.py changepassword admin
```

`USERNAME_FROM_ENV` kabi matnni aynan yozmang: bu faqat izohli placeholder bo'lishi
mumkin. `.env` dagi username'ni ishlatishdan oldin, aynan shu nomdagi Django
superuser bazada borligini tekshiring. Django admin hisoblari estat-auth API
foydalanuvchilaridan alohida.

## Yangi servis jadvalini qo'shish

Uchala baza (`default` = core, `auth`, `inspector`) allaqachon ulangan.

1. Yangi Django app (`apps/<nom>`), modellar `managed = False`, `db_table` servisdagi jadval nomi.
2. `config/routers.py` → `route_app_labels` ga `'<app_label>': '<baza>'` (core jadvallari uchun `'default'`).
3. Yangi servis bo'lsa: `DATABASES` ga `service_db(...)` va uning bazasini `shared` tarmoqqa ulang.

## Proto

`app/integrations/auth/protos/users.proto` — estat-auth `apps/users/protos/users.proto` ning nusxasi.
Auth da proto o'zgarsa shu fayl ham yangilanadi. Python kodi docker image yig'ilganda generatsiya qilinadi.

## Muammolarni aniqlash

- Login sahifasi ochilmasa: `estat-gateway` va `estat-admin` holatini, shuningdek
  `docker compose logs app` ni tekshiring.
- Login CSRF/cookie xatosi bersa: `SECURE_COOKIES=0` va
  `CSRF_TRUSTED_ORIGINS` qiymati ochilgan URL bilan mosligini tekshirib,
  admin konteynerini qayta yarating.
- Django hisobiga kira olmasangiz: `.env` dagi username/parolni avtomatik yangilaydi
  deb kutmang; yuqoridagi `changepassword` buyrug'ida mavjud haqiqiy username'ni bering.
- Auth/inspector/core ma'lumotlari ko'rinmasa: `.env` dagi DB host/port/nomi va
  foydalanuvchining ruxsatlarini tegishli servis `.env` qiymatlari bilan solishtiring.
- `AUTH_GRPC_API_KEY` xatosi: admin'dagi kalit `estat-auth/.env` dagi
  `GRPC_API_KEYS` ro'yxatida bo'lishi kerak.
