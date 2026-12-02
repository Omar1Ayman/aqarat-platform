#!/usr/bin/env bash
# تحديث نشرة بدون Docker: خذ نسخة احتياطية أولاً (scripts/backup.sh).
# الاستخدام (من مجلد الكود الجديد):  sudo ./deploy/update.sh
set -euo pipefail
ROOT=/srv/aqarat; APP_DIR=$ROOT/app
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
[[ $EUID -eq 0 ]] || { echo "شغّله بـ sudo" >&2; exit 1; }
if ! "$ROOT/venv/bin/python" -c 'import sys; raise SystemExit(sys.version_info < (3, 11))'; then
    echo "يتطلب التحديث Python 3.11+؛ أنشئ البيئة الافتراضية بإصدار مدعوم قبل التحديث." >&2
    exit 1
fi
if ! command -v redis-server >/dev/null 2>&1; then
    apt-get update
    apt-get install -y redis-server
fi
systemctl enable --now redis-server
if ! grep -q '^REDIS_URL=' "$ROOT/.env"; then
    printf '\nREDIS_URL=redis://127.0.0.1:6379/1\n' >> "$ROOT/.env"
fi
rsync -a --exclude '.git' --exclude 'db.sqlite3' --exclude '.env*' --exclude 'media' --exclude 'logs' --exclude 'staticfiles' "$SRC/" "$APP_DIR/"
"$ROOT/venv/bin/pip" install -r "$APP_DIR/requirements.lock"
chown -R aqarat:www-data "$APP_DIR"
systemctl restart aqarat   # الهجرات وcollectstatic تعمل في ExecStartPre
sleep 3; systemctl is-active aqarat
curl -fsS -H "Host: $(grep -oP '^ALLOWED_HOSTS=\K[^,]*' $ROOT/.env)" http://127.0.0.1/health/ >/dev/null && echo "health OK" || echo "تحذير: فحص /health/ فشل، راجع journalctl -u aqarat"
