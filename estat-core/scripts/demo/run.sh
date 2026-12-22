#!/usr/bin/env bash
# Namuna ma'lumotni uchala bazaga yozadi (yoki `./run.sh clean` - o'chiradi).
# Konteynerlar ishlab turgan bo'lishi kerak. Desktop'dagi servis papkalari yonma-yon turadi.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
DESKTOP="$(cd "$HERE/../../.." && pwd)"

env_of() { grep -E "^$2=" "$DESKTOP/$1/.env" | head -1 | cut -d= -f2- | tr -d '\r'; }

psql_in() {  # psql_in <servis papkasi> <sql fayl> [psql argumentlari...]
    local svc=$1 file=$2; shift 2
    docker exec -i "$(env_of "$svc" PROJECT_NAME)_db" \
        psql -X -q -v ON_ERROR_STOP=1 -At -U "$(env_of "$svc" DB_USER)" -d "$(env_of "$svc" DB_NAME)" "$@" < "$file"
}

if [ "${1:-}" = "clean" ]; then
    psql_in estat-core "$HERE/04_cleanup.sql" -v db=core
    psql_in estat-inspector-service "$HERE/04_cleanup.sql" -v db=inspector
    psql_in estat-auth "$HERE/04_cleanup.sql" -v db=auth
    echo "Namuna ma'lumot o'chirildi"
    exit 0
fi

# Parol hash'i auth servisining o'z funksiyasi bilan (argon2)
PASS_HASH=$(docker exec "$(env_of estat-auth PROJECT_NAME)_app" python -c \
    "from utils.security import make_pass; print(make_pass('Demo12345!'))")

ids=$(psql_in estat-auth "$HERE/01_auth.sql" -v pass="$PASS_HASH")
id_of() { echo "$ids" | grep "^$1=" | cut -d= -f2; }

core_out=$(psql_in estat-core "$HERE/03_core.sql" \
    -v insp1="$(id_of demo_inspektor1)" -v insp2="$(id_of demo_inspektor2)" \
    -v bux="$(id_of demo_buxgalter1)" -v rahbar="$(id_of demo_rahbar1)")
sphere=$(echo "$core_out" | grep '^sphere_sanoat=' | cut -d= -f2)

psql_in estat-inspector-service "$HERE/02_inspector.sql" \
    -v insp1="$(id_of demo_inspektor1)" -v insp2="$(id_of demo_inspektor2)" -v sphere_sanoat="$sphere"

echo "Tayyor. Foydalanuvchilar (parol Demo12345!):"
echo "$ids"
