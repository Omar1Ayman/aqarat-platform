# دليل التثبيت والنشر والتخصيص (White-Label)

## 1) التشغيل المحلي
```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.lock
DEBUG=1 python manage.py migrate
DEBUG=1 python manage.py setup_roles
DEBUG=1 python manage.py createsuperuser
DEBUG=1 python manage.py seed_demo      # اختياري: بيانات عرض
DEBUG=1 python manage.py runserver
```
الاختبارات: `python manage.py test` (220+ اختبار، تعمل على SQLite وعلى PostgreSQL).

## 2) النشر على سيرفر (Docker Compose، الأسهل)
المتطلبات: VPS فيه Docker، ودومين موجّه للسيرفر.
```bash
cp .env.example .env
# عدّل: SECRET_KEY (طويل وعشوائي)، ALLOWED_HOSTS، POSTGRES_PASSWORD، CSRF_TRUSTED_ORIGINS=https://yourdomain.com
docker compose up -d --build
docker compose exec web python manage.py createsuperuser
docker compose exec web python manage.py preflight   # لا تنشر قبل زوال أي FAIL
```
- ضع شهادات TLS في `nginx/certs/` (fullchain.pem و privkey.pem) وفعّل كتلة HTTPS في `nginx/conf.d/app.conf`.
  أو ضع Cloudflare/Caddy قبل nginx واضبط `SECURE_SSL_REDIRECT=0` فقط إن كان البروكسي يُنهي TLS ويرسل `X-Forwarded-Proto`.
- الملفات الثابتة تُخدم بـ WhiteNoise (مضغوطة ومبصومة) حتى بدون nginx. ملفات `media/` تحتاج nginx أو تخزين خارجي.
- `HEALTHCHECK` في الحاوية يستدعي `/health/`؛ استخدم نفس الرابط في UptimeRobot أو مراقب آخر.
- بعد أول دخول: فعّل التحقق الثنائي لحسابات الإدارة (`python manage.py admin_2fa_setup`)، وغيّر مسار الأدمن بـ `ADMIN_URL=مسار-سري/`.

## 2ب) النشر بدون Docker (Ubuntu + systemd + nginx + gunicorn)
`sudo ./deploy/install_ubuntu.sh example.com "اسم الشركة" admin@example.com` ثم اتبع `docs/DEPLOY_CHECKLIST.md`.
التحديث: `sudo ./deploy/update.sh` من مجلد الكود الجديد (بعد النسخ الاحتياطي).
الأمر `python manage.py first_run --username admin --email x@y.sa --company "الاسم"` ينشئ الأدوار والمشرف واسم الشركة (آمن للتكرار).

## 3) التحديث
```bash
git pull && docker compose up -d --build   # الهجرات وcollectstatic تعمل تلقائياً عند الإقلاع
```
خذ نسخة احتياطية قبل أي تحديث (القسم 5).

## 4) تسليم النظام لشركة جديدة (White-Label)
1. نشرة مستقلة لكل عميل (قاعدة بيانات + `.env` + media خاصة به): `./scripts/new_client.sh <slug> <domain>`.
2. من `/admin` ← «إعدادات الموقع»: الاسم، الشعار، اللونان، الرقم الموحد، واتساب، تراخيص REGA/وافي، النصوص، الصور.
3. أضف الأحياء والمشاريع والوحدات. احذف أي بيانات موسومة «(تجريبي)». لا تشغّل `seed_demo` عند عميل حقيقي.
4. أنشئ المندوبين (مستخدمين staff) وضعهم في مجموعة «مندوب مبيعات» والمديرين في «مدير مبيعات».
5. `python manage.py preflight` يجب أن يخلو من FAIL قبل التسليم.
لا يوجد اسم شركة داخل الكود: كل الهوية من الإعدادات.

## 5) النسخ الاحتياطي والاسترجاع
```bash
./scripts/backup.sh                       # db + media، يحتفظ بآخر 14 (BACKUP_KEEP للتغيير)
./scripts/restore.sh ~/aqarat-backups/db-XXXX.dump ~/aqarat-backups/media-XXXX.tar.gz
```
- جدولة يومية: `0 3 * * * cd /path && ./scripts/backup.sh`.
- بدون Docker: `BACKUP_MODE=direct DATABASE_URL=... MEDIA_DIR=media ./scripts/backup.sh`.
- انسخ النسخ خارج السيرفر (rclone/S3). **جرّب الاسترجاع على بيئة تجريبية دورياً**؛ نسخة لم تُجرَّب ليست نسخة.

## 6) الأداء والأمان (ملخص)
- فهارس على حقول العملاء/المتابعات/المواعيد الأكثر استعلاماً (`crm/migrations/0007_perf_indexes.py`).
- CI يشغّل: اختبارات على PostgreSQL، `check --deploy`، فحص الهجرات، bandit، pip-audit، بناء Docker.
- حدّث `requirements.lock` دورياً (انظر نتائج pip-audit).

## 7) سبب الخسارة وقوالب الرسائل
- عند نقل عميل إلى «مرفوض/مفقود» (من صفحته أو اللوحة أو الإجراء الجماعي) يُطلب سبب إلزامي. الأسباب قابلة للتعديل من الأدمن ← «أسباب خسارة العملاء»، والتقرير في مركز الإدارة.
- قوالب الرسائل: الأدمن ← «قوالب الرسائل». المتغيرات: `{name} {full_name} {agent} {company} {project} {unit} {price} {phone}`. المندوب يختار القالب من تبويب «رسالة جاهزة» في صفحة العميل، يعدّله، ويفتحه في واتساب أو ينسخه؛ يُسجَّل في السجل الزمني ويُحسب أول تواصل.
