#!/usr/bin/env bash
# تجهيز نشرة مستقلة لعميل جديد (white-label).
# الاستخدام:  ./scripts/new_client.sh <client-slug> <domain>
# مثال:      ./scripts/new_client.sh alawali alawali.sa
#
# ينشئ لكل عميل: ملف بيئة مستقل (.env.<slug>) بمفتاح سري جديد، قاعدة بيانات
# ومجلد وسائط خاصين به، ثم يشغّل الهجرات والأدوار وفحص الجاهزية.
# الهوية (الاسم/الشعار/الألوان/الأرقام) تُدار من الأدمن — لا يوجد اسم شركة داخل الكود.

set -euo pipefail

SLUG="${1:?usage: new_client.sh <client-slug> <domain>}"
DOMAIN="${2:?usage: new_client.sh <client-slug> <domain>}"

ENV_FILE=".env.${SLUG}"
DB_NAME="aqarat_${SLUG}"
MEDIA_DIR="media_${SLUG}"

if [[ -f "${ENV_FILE}" ]]; then
    echo "موجود مسبقاً: ${ENV_FILE} — لن يُستبدل." >&2
    exit 1
fi

SECRET_KEY="$(python -c 'from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())')"

cp .env.example "${ENV_FILE}"
sed -i \
    -e "s|^SECRET_KEY=.*|SECRET_KEY=${SECRET_KEY}|" \
    -e "s|^DEBUG=.*|DEBUG=0|" \
    -e "s|^ALLOWED_HOSTS=.*|ALLOWED_HOSTS=${DOMAIN},www.${DOMAIN}|" \
    -e "s|^POSTGRES_DB=.*|POSTGRES_DB=${DB_NAME}|" \
    -e "s|^#MEDIA_ROOT=.*|MEDIA_ROOT=${MEDIA_DIR}|" \
    "${ENV_FILE}"

mkdir -p "${MEDIA_DIR}"

export $(grep -v '^#' "${ENV_FILE}" | xargs)

python manage.py migrate
python manage.py setup_roles
python manage.py collectstatic --noinput

echo "== فحص الجاهزية =="
python manage.py preflight || true

cat <<EOF

تم تجهيز نشرة العميل «${SLUG}»:
  - ملف البيئة:  ${ENV_FILE}   (احفظه بأمان، لا ترفعه لأي مستودع)
  - قاعدة البيانات: ${DB_NAME}  (أنشئها في PostgreSQL إن لم تكن موجودة)
  - مجلد الوسائط: ${MEDIA_DIR}  (اربطه برفع دائم)

الخطوات التالية:
  1. أنشئ قاعدة البيانات في PostgreSQL وأعد تشغيل migrate إن لزم.
  2. أنشئ مديراً:  python manage.py createsuperuser
  3. من /admin افتح «إعدادات الموقع (الهوية)» وعبّئ هوية العميل:
     الاسم، الشعار، اللونان، الرقم الموحد، واتساب، تراخيص REGA/وافي وتواريخها.
  4. اضبط nginx/systemd لخدمة هذه النشرة بملف البيئة هذا.
  5. لا تشغّل seed_demo في نشرة عميل حقيقي.
EOF
