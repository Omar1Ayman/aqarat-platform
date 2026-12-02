"""إعداد أول تشغيل: الأدوار، حساب المشرف، واسم الشركة، في أمر واحد.

مثال:
  python manage.py first_run --username admin --email me@company.sa --company "شركة المثال العقارية"
كلمة المرور: من متغير FIRST_RUN_PASSWORD إن وُجد، وإلا تُولَّد عشوائياً وتُطبع مرة واحدة.
الأمر آمن للتكرار: لا يغيّر مستخدماً موجوداً.
"""
import os

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.core.management.utils import get_random_secret_key


class Command(BaseCommand):
    help = "First-run setup: roles, superuser, company name."

    def add_arguments(self, parser):
        parser.add_argument("--username", default="admin")
        parser.add_argument("--email", default="")
        parser.add_argument("--company", default="")

    def handle(self, *args, **o):
        from core.models import SiteSettings

        call_command("setup_roles", verbosity=0)
        User = get_user_model()
        if User.objects.filter(username=o["username"]).exists():
            self.stdout.write(f"المستخدم {o['username']} موجود مسبقاً، لم يُغيَّر.")
        else:
            pw = os.environ.get("FIRST_RUN_PASSWORD", "")
            generated = not pw
            if generated:
                pw = get_random_secret_key()[:20]
            if len(pw) < 8:
                raise CommandError("كلمة المرور أقصر من 8 أحرف.")
            User.objects.create_superuser(o["username"], o["email"], pw)
            self.stdout.write(self.style.SUCCESS(f"أُنشئ المشرف {o['username']}."))
            if generated:
                self.stdout.write(f"كلمة المرور المؤقتة (تظهر مرة واحدة، غيّرها بعد أول دخول): {pw}")
        site = SiteSettings.load()
        if o["company"]:
            site.company_name_ar = o["company"]
            site.save()
            self.stdout.write(f"اسم الشركة: {o['company']}")
        self.stdout.write("الخطوة التالية: python manage.py preflight")
