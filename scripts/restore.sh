#!/bin/sh
# استرجاع نسخة: ./scripts/restore.sh <db-YYYYMMDD-HHMMSS.dump> [media-....tar.gz]
# تحذير: يستبدل محتوى قاعدة البيانات الحالية. جرّبه أولاً على بيئة تجريبية.
# وضع direct: BACKUP_MODE=direct مع DATABASE_URL و MEDIA_DIR.
set -eu
DUMP="${1:?usage: restore.sh <db.dump> [media.tar.gz]}"
MEDIA="${2:-}"
mode="${BACKUP_MODE:-compose}"
[ -f "$DUMP" ] || { echo "not found: $DUMP" >&2; exit 1; }

if [ "$mode" = "direct" ]; then
    : "${DATABASE_URL:?set DATABASE_URL}"
    pg_restore --clean --if-exists --no-owner -d "$DATABASE_URL" "$DUMP"
    if [ -n "$MEDIA" ]; then mkdir -p "${MEDIA_DIR:-media}"; tar -xzf "$MEDIA" -C "${MEDIA_DIR:-media}"; fi
else
    docker compose exec -T db pg_restore --clean --if-exists --no-owner \
        -U "${POSTGRES_USER:-aqarat}" -d "${POSTGRES_DB:-aqarat}" < "$DUMP"
    if [ -n "$MEDIA" ]; then docker compose exec -T web tar -xzf - -C /app/media < "$MEDIA"; fi
fi
echo "restore done"
