#!/bin/sh
# Alertmanager config'da env o'zgaruvchilar ishlamaydi, shuning uchun u ishga tushishda yoziladi.
# TELEGRAM_BOT_TOKEN va TELEGRAM_CHAT_ID bo'sh bo'lsa, ogohlantirishlar faqat Alertmanager sahifasida ko'rinadi.
set -e

CONFIG=/tmp/alertmanager.yml

cat > "$CONFIG" <<'EOF'
route:
  receiver: default
  group_by: [alertname, service]
  group_wait: 30s
  group_interval: 5m
  repeat_interval: 4h

inhibit_rules:
  # Servis o'chgan bo'lsa, uning sekinligi haqida xabar kerak emas
  - source_matchers: [alertname="ServiceDown"]
    target_matchers: [alertname="ServiceSlow"]
    equal: [service]

receivers:
  - name: default
EOF

if [ -n "$TELEGRAM_BOT_TOKEN" ] && [ -n "$TELEGRAM_CHAT_ID" ]; then
  cat >> "$CONFIG" <<EOF
    telegram_configs:
      - bot_token: '$TELEGRAM_BOT_TOKEN'
        chat_id: $TELEGRAM_CHAT_ID
        parse_mode: HTML
        send_resolved: true
EOF
fi

exec /bin/alertmanager --config.file="$CONFIG" --storage.path=/alertmanager
