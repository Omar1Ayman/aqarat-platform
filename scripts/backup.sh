#!/bin/sh
# نسخ احتياطي: قاعدة البيانات (pg_dump بصيغة custom) + ملفات media، مع الاحتفاظ بآخر 14 نسخة.
# وضعان:
#   compose (الافتراضي): يعمل داخل حاويات docker compose.
#   direct: BACKUP_MODE=direct مع DATABASE_URL و MEDIA_DIR (استضافة بدون docker).
# جدولة: crontab -e ثم:  0 3 * * * cd /path/to/platform && ./scripts/backup.sh
set -eu

BACKUP_DIR="${BACKUP_DIR:-$HOME/aqarat-backups}"
KEEP="${BACKUP_KEEP:-14}"
STAMP="$(date +%Y%m%d-%H%M%S)"
mode="${BACKUP_MODE:-compose}"
mkdir -p "$BACKUP_DIR"

if [ "$mode" = "direct" ]; then
    : "${DATABASE_URL:?set DATABASE_URL}"
    pg_dump -Fc --no-owner "$DATABASE_URL" > "$BACKUP_DIR/db-$STAMP.dump.tmp"
    [ -d "${MEDIA_DIR:-media}" ] && tar -czf "$BACKUP_DIR/media-$STAMP.tar.gz.tmp" -C "${MEDIA_DIR:-media}" . || true
else
    docker compose exec -T db pg_dump -Fc --no-owner -U "${POSTGRES_USER:-aqarat}" "${POSTGRES_DB:-aqarat}" \
        > "$BACKUP_DIR/db-$STAMP.dump.tmp"
    docker compose exec -T web tar -czf - -C /app/media . > "$BACKUP_DIR/media-$STAMP.tar.gz.tmp" || true
fi

# نعتبر النسخة ناجحة فقط لو الملف غير فارغ؛ التسمية النهائية بعد النجاح (لا نسخ نصف مكتوبة)
[ -s "$BACKUP_DIR/db-$STAMP.dump.tmp" ] || { echo "backup FAILED: empty dump" >&2; rm -f "$BACKUP_DIR"/*.tmp; exit 1; }
mv "$BACKUP_DIR/db-$STAMP.dump.tmp" "$BACKUP_DIR/db-$STAMP.dump"
[ -s "$BACKUP_DIR/media-$STAMP.tar.gz.tmp" ] && mv "$BACKUP_DIR/media-$STAMP.tar.gz.tmp" "$BACKUP_DIR/media-$STAMP.tar.gz" || rm -f "$BACKUP_DIR/media-$STAMP.tar.gz.tmp"

ls -1t "$BACKUP_DIR"/db-*.dump 2>/dev/null | tail -n +"$((KEEP + 1))" | xargs -r rm -f
ls -1t "$BACKUP_DIR"/media-*.tar.gz 2>/dev/null | tail -n +"$((KEEP + 1))" | xargs -r rm -f

echo "backup done: $STAMP ($BACKUP_DIR)"
