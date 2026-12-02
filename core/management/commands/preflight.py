"""فحص جاهزية النشر: يفشل بصوت عالٍ قبل ما يظهر موقع ناقص الإعداد للزوار.

الاستخدام: python manage.py preflight
يرجع exit code 1 عند أي فشل إلزامي، ويصلح خطوةً في CI أو سكربت عميل جديد.
"""
from django.conf import settings
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Deployment readiness check: secrets, branding, licences, email."

    def handle(self, *args, **options):
        failures, warnings = [], []

        def check(ok, label, warn=False):
            (warnings if warn else failures).append(label) if not ok else None
            self.stdout.write(("WARN  " if (not ok and warn) else "FAIL  " if not ok else "PASS  ") + label)

        check(not settings.DEBUG, "DEBUG مطفأ")
        check(settings.SECRET_KEY != "django-insecure-dev-key-change-in-production",
              "SECRET_KEY مضبوط وليس مفتاح التطوير")
        check(any(h not in ("127.0.0.1", "localhost") for h in settings.ALLOWED_HOSTS),
              "ALLOWED_HOSTS فيه نطاق فعلي")

        check(len(settings.SECRET_KEY) >= 50, "SECRET_KEY طويل (50 حرفاً على الأقل)")
        check(settings.ADMIN_URL.strip("/") != "admin", "مسار الأدمن غير الافتراضي (ADMIN_URL)", warn=True)
        check(getattr(settings, "SECURE_SSL_REDIRECT", False), "تحويل HTTPS مفعّل (SECURE_SSL_REDIRECT)", warn=True)
        check(bool(getattr(settings, "CSRF_TRUSTED_ORIGINS", [])), "CSRF_TRUSTED_ORIGINS مضبوط بنطاق https", warn=True)
        check(settings.DATABASES["default"]["ENGINE"].endswith("postgresql"), "قاعدة البيانات PostgreSQL (وليس SQLite)", warn=True)
        check(bool(getattr(settings, "REDIS_URL", "")),
              "REDIS_URL مضبوط لكاش مشترك بين عمال التطبيق", warn=True)
        check(bool(getattr(settings, "LEAD_NOTIFY_EMAILS", [])), "LEAD_NOTIFY_EMAILS مضبوط (بريد يستلم العملاء غير المسندين)", warn=True)
        import os
        media = str(settings.MEDIA_ROOT)
        os.makedirs(media, exist_ok=True)
        check(os.access(media, os.W_OK), "مجلد media قابل للكتابة")

        from core.models import SiteSettings
        site = SiteSettings.load()
        check(bool(site.phone) and site.phone != "920018782",
              "الرقم الموحد مضبوط في إعدادات الموقع")
        check(bool(site.whatsapp_number), "رقم واتساب مضبوط", warn=True)
        check(bool(site.email), "بريد الموقع مضبوط (يستلم طلبات الخصوصية والإشعارات)", warn=True)

        from properties.models import Project
        unlicensed = Project.objects.filter(is_published=True).filter(
            rega_licence="", wafi_licence="").count()
        check(unlicensed == 0, f"كل مشروع منشور له رقم ترخيص (الآن {unlicensed} بلا ترخيص)")
        expired = sum(1 for p in Project.objects.filter(is_published=True) if p.licence_expired)
        check(expired == 0, f"لا تراخيص منتهية على مشاريع منشورة (الآن {expired})", warn=True)

        check("console" not in settings.EMAIL_BACKEND, "بريد SMTP مضبوط (ليس console)", warn=True)
        check(bool(getattr(settings, "WA_VERIFY_TOKEN", "")),
              "ويب هوك واتساب مضبوط", warn=True)
        if getattr(settings, "WA_VERIFY_TOKEN", ""):
            check(bool(getattr(settings, "WA_APP_SECRET", "")),
                  "WA_APP_SECRET مضبوط ما دام الويب هوك مفعّلاً")

        from django.db import connection
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
            check(True, "قاعدة البيانات تعمل")
        except Exception:
            check(False, "قاعدة البيانات تعمل")

        if failures:
            self.stdout.write(self.style.ERROR(f"\n{len(failures)} فشل إلزامي - لا تنشر قبل إصلاحها."))
            raise SystemExit(1)
        if warnings:
            self.stdout.write(self.style.WARNING(f"\nجاهز مع {len(warnings)} تحذير."))
        else:
            self.stdout.write(self.style.SUCCESS("\nجاهز للنشر."))
