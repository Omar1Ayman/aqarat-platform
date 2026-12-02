#!/usr/bin/env bash
# تثبيت بدون Docker على Ubuntu 24.04+ مع Python 3.11+ (يحتاج sudo). لم يُجرَّب على سيرفر حقيقي بعد: راجع docs/DEPLOY_CHECKLIST.md.
# الاستخدام:  sudo ./deploy/install_ubuntu.sh example.com "اسم الشركة" admin@example.com
set -euo pipefail

DOMAIN="${1:?usage: install_ubuntu.sh <domain> <company-name> <admin-email>}"
COMPANY="${2:?company name}"
EMAIL="${3:?admin email}"
APP_DIR=/srv/aqarat/app
ROOT=/srv/aqarat
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [[ $EUID -ne 0 ]]; then echo "شغّله بـ sudo" >&2; exit 1; fi
if [[ -f "$ROOT/.env" ]]; then echo "$ROOT/.env موجود: التثبيت تم مسبقاً. للتحديث استخدم deploy/update.sh" >&2; exit 1; fi
if ! python3 -c 'import sys; raise SystemExit(sys.version_info < (3, 11))'; then
    echo "يتطلب التطبيق Python 3.11+؛ استخدم Ubuntu 24.04 أو أحدث." >&2
    exit 1
fi

apt-get update
apt-get install -y python3 python3-venv python3-dev build-essential libpq-dev postgresql redis-server nginx certbot python3-certbot-nginx rsync

id aqarat >/dev/null 2>&1 || useradd --system --home "$ROOT" --shell /usr/sbin/nologin --groups www-data aqarat
mkdir -p "$ROOT"
rsync -a --exclude '.git' --exclude 'db.sqlite3' --exclude '.env*' --exclude 'media' --exclude 'logs' "$SRC/" "$APP_DIR/"
mkdir -p "$APP_DIR/media" "$APP_DIR/logs"

python3 -m venv "$ROOT/venv"
"$ROOT/venv/bin/pip" install --upgrade pip
"$ROOT/venv/bin/pip" install -r "$APP_DIR/requirements.lock"

DB_PASS="$(openssl rand -hex 16)"
SECRET="$(openssl rand -hex 40)"
ADMIN_PATH="manage-$(openssl rand -hex 4)/"
sudo -u postgres psql -v ON_ERROR_STOP=1 <<SQL
CREATE USER aqarat WITH PASSWORD '${DB_PASS}';
CREATE DATABASE aqarat OWNER aqarat;
SQL

cat > "$ROOT/.env" <<ENV
SECRET_KEY=${SECRET}
DEBUG=0
ALLOWED_HOSTS=${DOMAIN},www.${DOMAIN}
CSRF_TRUSTED_ORIGINS=https://${DOMAIN},https://www.${DOMAIN}
DATABASE_URL=postgres://aqarat:${DB_PASS}@127.0.0.1:5432/aqarat
REDIS_URL=redis://127.0.0.1:6379/1
ADMIN_URL=${ADMIN_PATH}
SECURE_SSL_REDIRECT=1
DEFAULT_FROM_EMAIL=no-reply@${DOMAIN}
LEAD_NOTIFY_EMAILS=${EMAIL}
ENV
chmod 600 "$ROOT/.env"
chown -R aqarat:www-data "$ROOT"
chmod 750 "$ROOT"

cp "$APP_DIR/deploy/systemd/aqarat.service" /etc/systemd/system/aqarat.service
sed "s/example\.com/${DOMAIN}/g" "$APP_DIR/deploy/nginx/aqarat.conf" > /etc/nginx/sites-available/aqarat
ln -sf /etc/nginx/sites-available/aqarat /etc/nginx/sites-enabled/aqarat
rm -f /etc/nginx/sites-enabled/default
nginx -t

set -a; . "$ROOT/.env"; set +a
cd "$APP_DIR"
sudo -E -u aqarat "$ROOT/venv/bin/python" manage.py migrate --noinput
sudo -E -u aqarat "$ROOT/venv/bin/python" manage.py collectstatic --noinput
sudo -E -u aqarat "$ROOT/venv/bin/python" manage.py first_run --username admin --email "$EMAIL" --company "$COMPANY"

systemctl daemon-reload
systemctl enable --now aqarat
systemctl reload nginx

echo
echo "تم. الخطوات المتبقية يدوياً:"
echo " 1) وجّه سجل DNS للنطاق ${DOMAIN} إلى هذا السيرفر، ثم: certbot --nginx -d ${DOMAIN} -d www.${DOMAIN}"
echo " 2) رابط الأدمن: https://${DOMAIN}/${ADMIN_PATH}  (احفظه، غيّر كلمة مرور admin، ثم: manage.py admin_2fa_setup)"
echo " 3) املأ SMTP في $ROOT/.env ثم: systemctl restart aqarat"
echo " 4) sudo -E -u aqarat $ROOT/venv/bin/python $APP_DIR/manage.py preflight   (لا تنشر قبل زوال أي FAIL)"
echo " 5) جدولة النسخ الاحتياطي: انظر docs/DEPLOY.md القسم 5"
