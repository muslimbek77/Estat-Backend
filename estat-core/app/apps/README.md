# Apps

Har bir app o'z papkasida, o'z modellari va migratsiyalari bilan yashaydi:

```
apps/<app>/
├── models/        # SQLAlchemy modellari (har biri alohida fayl, __init__.py da import)
├── migrations/    # Faqat shu app'ning alembic migratsiyalari (alohida branch)
├── router.py      # `router` (va kerak bo'lsa `ws_router`) - avtomatik ulanadi
├── schemas.py     # Pydantic sxemalar
├── services.py    # Biznes logika (BaseHTTPService)
└── grpc.py        # (ixtiyoriy) `register(server)` - gRPC servicer'larni ulash
```

## Yangi app qo'shish

1. `apps/common` ni nusxalab `apps/<app>` yarating (`migrations/` ichida faqat `__init__.py` qolsin).
2. `apps/__init__.py` dagi `INSTALLED_APPS` ga `'<app>'` qo'shing.
3. `alembic.ini` dagi `version_locations` ga yangi qator qo'shing: `%(here)s/apps/<app>/migrations`.

## Migratsiyalar (loyiha ildizidan)

```
inv makemigrations common -m "add region"   # faqat common jadvallari uchun migratsiya
inv migrate                                 # barcha app'lar: alembic upgrade heads
```

Bir app'ning jadvali boshqa app jadvaliga ForeignKey qilsa, migratsiya fayliga
`depends_on = "<boshqa_app>@head"` (yoki aniq revision) yozib qo'ying.
