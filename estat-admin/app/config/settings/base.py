"""
estat-admin: barcha servislar uchun yagona Django admin panel.

O'z bazasi yo'q, uchala servisning Postgres'iga ulanadi:
  default   - estat-core bazasi (Django ichki jadvallari: admin foydalanuvchilari, sessiyalar, admin log)
  auth      - estat-auth bazasi (`users` jadvali, managed=False: migratsiyani estat-auth o'zi qiladi)
  inspector - estat-inspector-service bazasi
"""
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()
# Lokal ishga tushirish uchun; docker'da qiymatlar env_file dan keladi va ustun turadi
environ.Env.read_env(BASE_DIR.parent / '.env')

SECRET_KEY = env.str('SECRET_KEY')

DEBUG = env.bool('DEBUG', default=False)

ALLOWED_HOSTS = env.list('ALLOWED_HOSTS', default=['localhost', '127.0.0.1'])
# Gateway ortida POST (login) uchun: masalan http://localhost:8088,https://admin.e-stat.uz
CSRF_TRUSTED_ORIGINS = env.list('CSRF_TRUSTED_ORIGINS', default=[])

DJANGO_APPS = [
    'jazzmin',
    # django.contrib.admin, lekin sayt klassi config.admin.EstatAdminSite (menyu guruhlari)
    'config.admin.EstatAdminConfig',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
]

CUSTOM_APPS = [
    'apps.users',
    'apps.core',
    'apps.inspectors',
]

INSTALLED_APPS = DJANGO_APPS + CUSTOM_APPS

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

def service_db(prefix: str, host: str, port: int, **extra) -> dict:
    return {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': env.str(f'{prefix}_DB_NAME'),
        'USER': env.str(f'{prefix}_DB_USER'),
        'PASSWORD': env.str(f'{prefix}_DB_PASSWORD'),
        'HOST': env.str(f'{prefix}_DB_HOST', default=host),
        'PORT': env.int(f'{prefix}_DB_PORT', default=port),
        'CONN_HEALTH_CHECKS': True,
        # Servis bazasi ishlamasa sahifa uzoq osilib qolmasligi uchun
        'OPTIONS': {'connect_timeout': 5},
        **extra,
    }


# Admin'ning o'z bazasi yo'q: uchala servisning Postgres'iga ulanadi.
DATABASES = {
    # estat-core (pgbouncer orqali). Django'ning ichki jadvallari (auth_user, django_session,
    # django_admin_log) shu yerda: eski core admin ham ularni shu bazada yaratgan
    'default': service_db(
        'CORE', 'estat_pgbouncer', 6432,
        ATOMIC_REQUESTS=True,
        # pgbouncer transaction rejimida: doimiy ulanish va server-side cursor ishlamaydi
        CONN_MAX_AGE=0,
        DISABLE_SERVER_SIDE_CURSORS=True,
    ),
    # estat-auth: users jadvali (managed=False, migratsiyani estat-auth o'zi qiladi).
    # ATOMIC_REQUESTS yo'q: admin yozishni o'zi tranzaksiyaga oladi, on_commit (sessiyalarni yopish)
    # esa javobdan oldin ishlashi kerak
    'auth': service_db('AUTH', 'estat_auth_db', 5432, CONN_MAX_AGE=60),
    # estat-inspector-service: jadvallari paydo bo'lganda shu bazaga yo'naltiriladi
    'inspector': service_db('INSPECTOR', 'estat_inspector_db', 5432, CONN_MAX_AGE=60),
}

DATABASE_ROUTERS = ['config.routers.ServiceRouter']

# estat-auth gRPC: foydalanuvchi bloklanganda / roli yoki paroli o'zgarganda sessiyalarini yopish uchun
AUTH_GRPC_TARGET = env.str('AUTH_GRPC_TARGET', default='estat_auth_app:50051')
AUTH_GRPC_API_KEY = env.str('AUTH_GRPC_API_KEY', default='')
AUTH_GRPC_TIMEOUT = env.float('AUTH_GRPC_TIMEOUT', default=5.0)

PASSWORD_HASHERS = [
    'django.contrib.auth.hashers.Argon2PasswordHasher',
    'django.contrib.auth.hashers.PBKDF2PasswordHasher',
]

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'uz'
TIME_ZONE = 'Asia/Tashkent'
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'static'
STORAGES = {
    'default': {
        'BACKEND': 'django.core.files.storage.FileSystemStorage',
    },
    'staticfiles': {
        # DEBUG=False da ham admin CSS/JS ni gunicorn (whitenoise) beradi.
        # Manifest versiyasi emas: jazzmin shablonlari {% static 'vendor/bootswatch' %} papka yo'lini so'raydi
        'BACKEND': 'whitenoise.storage.CompressedStaticFilesStorage',
    },
}

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

JAZZMIN_SETTINGS = {
    'site_title': 'E-Stat Admin',
    'site_header': 'E-Stat',
    'site_brand': 'E-Stat Admin',
    'welcome_sign': 'E-Stat boshqaruv paneli',
    'copyright': 'E-Stat',
    'search_model': ['users.AuthUser', 'core.Organization'],
    'order_with_respect_to': ['users', 'core', 'inspectors', 'auth'],
    'show_ui_builder': False,
    'custom_css': 'estat/admin.css',
    'use_google_fonts_cdn': False,
    'changeform_format_overrides': {'core.formrule': 'single'},
    'icons': {
        'auth.user': 'fas fa-user-shield',
        'auth.Group': 'fas fa-users-cog',
        'users.AuthUser': 'fas fa-users',
        'users.UserIdentity': 'fas fa-key',
        'users.LoginAttempt': 'fas fa-history',
        # Menyuda users bo'limida ko'rsatiladi (config.admin.MOVED_MODELS)
        'users.OrganizationMember': 'fas fa-user-tie',
        'users.OrganizationMemberLog': 'fas fa-history',
        'core.Region': 'fas fa-map-marker-alt',
        'core.Sphere': 'fas fa-layer-group',
        'core.Period': 'fas fa-calendar-alt',
        'core.CodeGroup': 'fas fa-folder',
        'core.Code': 'fas fa-list-ol',
        'core.Form': 'fas fa-file-alt',
        'core.FormVersion': 'fas fa-code-branch',
        'core.FormSection': 'fas fa-table',
        'core.FormColumn': 'fas fa-columns',
        'core.FormRow': 'fas fa-grip-lines',
        'core.FormSchedule': 'fas fa-clock',
        'core.FormCode': 'fas fa-link',
        'core.FormRule': 'fas fa-check-double',
        'core.Organization': 'fas fa-building',
        'core.OrganizationMember': 'fas fa-user-tie',
        'core.OrganizationMemberLog': 'fas fa-history',
        'core.OrganizationCode': 'fas fa-tags',
        'core.Report': 'fas fa-file-invoice',
        'core.Notification': 'fas fa-bell',
        'core.OkedChange': 'fas fa-exchange-alt',
        'inspectors.Department': 'fas fa-sitemap',
        'inspectors.Inspector': 'fas fa-user-check',
    },
}

JAZZMIN_UI_TWEAKS = {
    'sidebar_fixed': True,
}

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {'console': {'class': 'logging.StreamHandler'}},
    'root': {'handlers': ['console'], 'level': 'INFO'},
}
