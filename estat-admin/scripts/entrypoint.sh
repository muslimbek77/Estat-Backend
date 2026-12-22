#!/bin/sh
set -e

# Faqat admin'ning o'z bazasi migratsiya qilinadi (auth jadvallarini estat-auth o'zi boshqaradi)
python manage.py migrate --noinput
python manage.py collectstatic --noinput --verbosity 0

# Superuser faqat .env da DJANGO_SUPERUSER_USERNAME / DJANGO_SUPERUSER_PASSWORD berilsa yaratiladi
if [ -n "$DJANGO_SUPERUSER_USERNAME" ] && [ -n "$DJANGO_SUPERUSER_PASSWORD" ]; then
    python manage.py createsuperuser --noinput --email "${DJANGO_SUPERUSER_EMAIL:-admin@example.com}" 2>/dev/null \
        || echo "Superuser '$DJANGO_SUPERUSER_USERNAME' allaqachon mavjud"
fi

exec gunicorn config.wsgi:application \
    --bind 0.0.0.0:8000 \
    --workers "${GUNICORN_WORKERS:-2}" \
    --timeout 60 \
    --forwarded-allow-ips "${FORWARDED_ALLOW_IPS:-127.0.0.1}" \
    --access-logfile - \
    --error-logfile -
