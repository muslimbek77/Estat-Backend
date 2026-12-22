#!/bin/bash
# Birinchi marta SSL sertifikat olish (Let's Encrypt). Loyiha ildizidan ishga tushiriladi:
#   ./docker/development/init-letsencrypt.sh
# .env dagi barcha domenlar (DOMAIN, API_DOMAIN, ADMIN_DOMAIN, MINIO_*_DOMAIN) DNS da shu serverga qaragan bo'lishi kerak.
set -e

COMPOSE="docker compose -f docker-compose.dev.yml"

if [ ! -f .env ]; then
    echo "❌ .env topilmadi"
    exit 1
fi
set -a
. ./.env
set +a

domains=("$DOMAIN" "$API_DOMAIN" "$ADMIN_DOMAIN" "$MINIO_API_DOMAIN" "$MINIO_CONSOLE_DOMAIN")
email="${DOMAIN_EMAIL}"
staging="${CERTBOT_STAGING:-0}"
rsa_key_size=4096
data_path="./data/certbot"
live_path="$data_path/conf/live/$DOMAIN"

mkdir -p "$live_path" "$data_path/www"

# nginx sertifikatsiz ishga tushmaydi: avval 1 kunlik vaqtinchalik sertifikat qo'yamiz
if [ ! -e "$live_path/fullchain.pem" ]; then
    echo "📝 $DOMAIN uchun vaqtinchalik sertifikat yaratilmoqda..."
    openssl req -x509 -nodes -newkey rsa:2048 -days 1 \
        -keyout "$live_path/privkey.pem" \
        -out "$live_path/fullchain.pem" \
        -subj "/CN=localhost"
fi

echo "🚀 nginx ishga tushirilmoqda..."
$COMPOSE up -d --build --force-recreate nginx
sleep 5

echo "🗑️  Vaqtinchalik sertifikat o'chirilmoqda..."
rm -rf "$live_path" "$data_path/conf/archive/$DOMAIN" "$data_path/conf/renewal/$DOMAIN.conf"

domain_args=""
for domain in "${domains[@]}"; do
    [ -n "$domain" ] && domain_args="$domain_args -d $domain"
done

case "$email" in
    "") email_arg="--register-unsafely-without-email" ;;
    *) email_arg="--email $email" ;;
esac

staging_arg=""
[ "$staging" != "0" ] && staging_arg="--staging"

echo "📜 Sertifikat so'ralmoqda:$domain_args"
$COMPOSE run --rm --entrypoint "\
  certbot certonly --webroot -w /var/www/certbot \
    $staging_arg \
    $email_arg \
    $domain_args \
    --cert-name $DOMAIN \
    --rsa-key-size $rsa_key_size \
    --agree-tos \
    --non-interactive \
    --force-renewal" certbot

echo "🔄 nginx qayta yuklanmoqda..."
$COMPOSE exec nginx nginx -s reload

echo "🎉 Tayyor! SSL o'rnatildi:${domain_args//-d /}"
