#!/bin/sh
set -e

# Faqat ro'yxatdagi o'zgaruvchilar almashtiriladi: nginx'ning $host, $uri va h.k. tegilmaydi
VARS='
  ${DOMAIN}
  ${API_DOMAIN}
  ${ADMIN_DOMAIN}
  ${MINIO_API_DOMAIN}
  ${MINIO_CONSOLE_DOMAIN}
  ${AUTH_SERVICE_HOST}
  ${AUTH_SERVICE_PORT}
  ${CORE_SERVICE_HOST}
  ${CORE_SERVICE_PORT}
  ${ADMIN_SERVICE_HOST}
  ${ADMIN_SERVICE_PORT}
  ${INSPECTOR_SERVICE_HOST}
  ${INSPECTOR_SERVICE_PORT}
  ${MINIO_APP_HOST}
  ${MINIO_API_PORT}
  ${MINIO_CONSOLE_PORT}
'

envsubst "$VARS" < /etc/nginx/templates-estat/nginx.conf.template   > /etc/nginx/nginx.conf
envsubst "$VARS" < /etc/nginx/templates-estat/backend.conf.template  > /etc/nginx/conf.d/backend.conf
envsubst "$VARS" < /etc/nginx/templates-estat/front.conf.template    > /etc/nginx/conf.d/front.conf
envsubst "$VARS" < /etc/nginx/templates-estat/minio.conf.template    > /etc/nginx/conf.d/minio.conf

CERT="/etc/letsencrypt/live/${DOMAIN}/fullchain.pem"
if [ ! -f "$CERT" ]; then
    echo "SSL sertifikat topilmadi: $CERT"
    echo "Avval loyiha ildizidan init-letsencrypt.sh ni ishga tushiring (README ga qarang)"
    exit 1
fi

# certbot har 12 soatda yangilaydi; nginx yangi sertifikatni reload'da oladi
(while :; do sleep 6h; nginx -s reload; done) &

nginx -t
exec nginx -g 'daemon off;'
