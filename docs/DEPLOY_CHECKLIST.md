# قائمة جاهزية النشر (ما يجب تشغيله على سيرفر حقيقي)

كل بند تحته: **تم اختباره** في بيئة التطوير (✔) أو **لا يمكن التحقق منه إلا على السيرفر** (☐).

## قبل البدء
- ☐ سيرفر Ubuntu 24.04+ (Python 3.11+؛ 1 vCPU و2GB RAM تكفي للبداية) وصلاحية sudo.
- ☐ دومين، وسجل DNS من نوع A يشير للسيرفر (قبل certbot).
- ☐ بيانات SMTP لإشعارات العملاء الجدد (أي مزود بريد).

## المسار أ: بدون Docker (الأسرع للتجربة على VPS عادي)
```bash
unzip aqarat-platform.zip -d aqarat && cd aqarat
sudo ./deploy/install_ubuntu.sh example.com "اسم الشركة" admin@example.com
```
السكربت: يثبّت الحزم وRedis، ينشئ مستخدم نظام وقاعدة PostgreSQL، يولّد SECRET_KEY وكلمة مرور القاعدة ومسار أدمن سري في `/srv/aqarat/.env`، يشغّل الهجرات وcollectstatic وأمر `first_run`، ويفعّل خدمة systemd وnginx.
- ✔ نفس التسلسل (الهجرات، collectstatic، first_run، preflight، gunicorn على unix socket وDEBUG=0 على PostgreSQL 16) جُرّب محاكاةً بدون صلاحيات root.
- ☐ السكربت نفسه (apt، useradd، systemd، nginx، certbot) **لم يُشغَّل على سيرفر**: فحصنا صياغته (`bash -n`) فقط.

بعده يدوياً:
1. `sudo certbot --nginx -d example.com -d www.example.com` ☐
2. افتح رابط الأدمن الذي طبعه السكربت، وغيّر كلمة مرور admin المؤقتة، ثم `manage.py admin_2fa_setup`.
3. ضع SMTP في `/srv/aqarat/.env` ثم `sudo systemctl restart aqarat`.
4. من الأدمن ← إعدادات الموقع: الاسم والشعار والألوان والرقم الموحد وواتساب وتراخيص REGA/وافي.
5. `sudo -E -u aqarat /srv/aqarat/venv/bin/python /srv/aqarat/app/manage.py preflight` ولا تنشر قبل زوال أي FAIL.

## المسار ب: Docker Compose
`cp .env.example .env` ثم عدّل القيم، ثم `docker compose up -d --build`، ثم `docker compose exec web python manage.py first_run --username admin --email you@x.sa --company "الاسم"` ثم `preflight`.
- ☐ **لم يُبنَ ولم يُشغَّل Docker قط** في بيئة التطوير. أول `docker compose up` على جهاز حقيقي هو أول اختبار فعلي للـ Dockerfile وcompose.

## ملفات البيئة (.env): أسرار وقيم إلزامية
| المتغير | ملاحظة |
|---|---|
| SECRET_KEY | عشوائي 50+ حرفاً. لا يُرفع لأي مستودع. تغييره يُلغي الجلسات |
| DEBUG | 0 دائماً في الإنتاج |
| ALLOWED_HOSTS | النطاقات الفعلية |
| CSRF_TRUSTED_ORIGINS | `https://النطاق` (بدونها تفشل النماذج على HTTPS) |
| DATABASE_URL | `postgres://user:pass@host:5432/db` |
| REDIS_URL | `redis://127.0.0.1:6379/1`؛ يجهزه Compose ومسار Ubuntu تلقائياً، ومهم لمشاركة حدود المعدل بين عمال التطبيق |
| ADMIN_URL | مسار سري ينتهي بـ `/` |
| EMAIL_* و LEAD_NOTIFY_EMAILS | تنبيه العملاء الجدد |
| WA_VERIFY_TOKEN / WA_ACCESS_TOKEN / WA_PHONE_NUMBER_ID / WA_APP_SECRET | فقط إن فعّلت مساعد واتساب |
| SECURE_SSL_REDIRECT | 1 إلا خلف بروكسي ينهي TLS |

## اختبارات ما بعد النشر (5 دقائق)
- ☐ `curl -I https://النطاق/` يرجع 200، و`http://` يحوّل إلى https.
- ☐ `https://النطاق/health/` يرجع 200.
- ☐ الأدمن القديم `/admin/` يرجع 404 والمسار السري يعمل.
- ☐ أرسل نموذج تواصل تجريبي: يظهر عميل في لوحة المبيعات ويصل بريد الإشعار.
- ☐ ارفع صورة مشروع من الأدمن وتأكد أنها تظهر (media عبر nginx).
- ☐ `./scripts/backup.sh` ثم **جرّب** `restore.sh` على قاعدة تجريبية.
- ☐ جدولة النسخ اليومي (cron) ونسخه خارج السيرفر.
- ☐ مراقب خارجي (UptimeRobot) على `/health/`.
- ☐ افتح الموقع على iPhone/Safari حقيقي (لم يُختبر Safari/WebKit حقيقي).

## تحديثات الاعتماديات
- فحص `pip-audit` الحالي وجد ثغرات على Pillow 12.3.0؛ رُقّي القفل إلى الإصدار الذي يصلحها (`pillow==13.0.0`). تحقق من نجاح CI و`pip-audit` قبل النشر.
