"""المرحلة 15: إصلاحات تجربة التشغيل المحلي والأذونات.

- ملف .env يُقرأ من مجلد manage.py مهما كان مجلد العمل.
- .env.example يعمل محلياً فوراً (DEBUG=1، مضيفون محليون، بلا تحويل HTTPS).
- seed_demo ينشئ مناديب قادرين على الدخول (كلمة مرور + مجموعة «مندوب مبيعات»).
- تسجيل الدخول يوجّه حسب الدور بدل إرسال الجميع إلى لوحة قد يمنعون منها.
- صفحة 403 لا تعرض زراً يعود لنفس الصفحة الممنوعة.
- قسم الخطوات في الرئيسية لا يسبب تمريراً أفقياً (overflow) على الشاشات المتوسطة.
"""
import os
import re
import tempfile
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from core.tests_phase10 import StaffBase

BASE_DIR = Path(settings.BASE_DIR)


class DotenvLoadingTests(TestCase):
    def test_env_anchored_to_manage_py_dir(self):
        """load_dotenv يجد .env بجانب manage.py حتى عند التشغيل من مجلد آخر."""
        import manage

        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / ".env"
            env_path.write_text("AQARAT_TEST_ANCHOR=works-123\n# comment\n\n", encoding="utf-8")
            with mock.patch.object(manage, "BASE_DIR", tmp):
                with mock.patch.dict(os.environ, {}, clear=False):
                    os.environ.pop("AQARAT_TEST_ANCHOR", None)
                    manage.load_dotenv()
                    self.assertEqual(os.environ.get("AQARAT_TEST_ANCHOR"), "works-123")
            os.environ.pop("AQARAT_TEST_ANCHOR", None)

    def test_existing_environ_wins_over_dotenv(self):
        import manage

        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".env").write_text("AQARAT_TEST_PRIORITY=file\n", encoding="utf-8")
            with mock.patch.object(manage, "BASE_DIR", tmp):
                with mock.patch.dict(os.environ, {"AQARAT_TEST_PRIORITY": "system"}):
                    manage.load_dotenv()
                    self.assertEqual(os.environ["AQARAT_TEST_PRIORITY"], "system")


class EnvExampleLocalSafeTests(TestCase):
    """.env.example يجب أن يعمل محلياً فور نسخه دون تعديل (ما عدا SECRET_KEY لاحقاً)."""

    def parse(self):
        values = {}
        for line in (BASE_DIR / ".env.example").read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                values[k.strip()] = v.strip()
        return values

    def test_local_safe_defaults(self):
        values = self.parse()
        self.assertEqual(values.get("DEBUG"), "1")
        self.assertIn("127.0.0.1", values.get("ALLOWED_HOSTS", ""))
        self.assertIn("localhost", values.get("ALLOWED_HOSTS", ""))
        self.assertEqual(values.get("SECURE_SSL_REDIRECT"), "0")
        self.assertNotIn("yourdomain.com", values.get("ALLOWED_HOSTS", ""))

    def test_production_section_documented(self):
        text = (BASE_DIR / ".env.example").read_text(encoding="utf-8")
        self.assertIn("DEBUG=0", text)  # في قسم الإنتاج المعلّق
        self.assertIn("الإنتاج", text)


class SeedDemoAgentsTests(TestCase):
    def test_seed_creates_loginable_agents_in_sales_group(self):
        U = get_user_model()
        with mock.patch.dict(os.environ, {"SEED_AGENT_PASSWORD": "SeedPass123!"}):
            call_command("seed_demo", verbosity=0)
        group = Group.objects.get(name="مندوب مبيعات")
        for username in ("sales1", "sales2"):
            user = U.objects.get(username=username)
            self.assertTrue(user.has_usable_password(), username)
            self.assertIn(group, user.groups.all(), username)
            self.assertTrue(self.client.login(username=username, password="SeedPass123!"), username)
            r = self.client.get(reverse("dashboard:index"))
            self.assertEqual(r.status_code, 200, username)
            self.client.logout()

    def test_seed_repairs_existing_agent_without_password(self):
        """تشغيل seed_demo على قاعدة قديمة يصلح المندوب بلا كلمة مرور وبلا مجموعة."""
        U = get_user_model()
        broken = U.objects.create_user("sales1", is_staff=True)
        broken.set_unusable_password()
        broken.save()
        with mock.patch.dict(os.environ, {"SEED_AGENT_PASSWORD": "SeedPass123!"}):
            call_command("seed_demo", verbosity=0)
        broken.refresh_from_db()
        self.assertTrue(broken.has_usable_password())
        self.assertTrue(broken.groups.filter(name="مندوب مبيعات").exists())
        self.assertTrue(self.client.login(username="sales1", password="SeedPass123!"))


class LoginRedirectTests(TestCase):
    def setUp(self):
        U = get_user_model()
        ga, _ = Group.objects.get_or_create(name="مندوب مبيعات")
        self.agent = U.objects.create_user("la", password="Pass12345!", is_staff=True)
        self.agent.groups.add(ga)
        self.staff = U.objects.create_user("ls", password="Pass12345!", is_staff=True)
        self.plain = U.objects.create_user("lp", password="Pass12345!")

    def login(self, username):
        return self.client.post(reverse("login"), {"username": username, "password": "Pass12345!"})

    def test_sales_agent_goes_to_dashboard(self):
        r = self.login("la")
        self.assertRedirects(r, reverse("dashboard:index"), fetch_redirect_response=False)

    def test_staff_without_group_goes_to_admin_not_403(self):
        r = self.login("ls")
        self.assertRedirects(r, "/" + settings.ADMIN_URL, fetch_redirect_response=False)
        # والوجهة نفسها تعمل وليست 403
        r2 = self.client.get("/" + settings.ADMIN_URL)
        self.assertNotEqual(r2.status_code, 403)

    def test_plain_user_goes_home(self):
        r = self.login("lp")
        self.assertRedirects(r, reverse("core:home"), fetch_redirect_response=False)

    def test_next_param_still_honored(self):
        r = self.client.post(reverse("login") + "?next=/dashboard/leads/",
                             {"username": "la", "password": "Pass12345!"})
        self.assertRedirects(r, "/dashboard/leads/", fetch_redirect_response=False)


class ForbiddenPageTests(StaffBase):
    def test_outside_staff_gets_helpful_403_without_dashboard_loop(self):
        self.client.force_login(self.outsider)
        r = self.client.get(reverse("dashboard:index"))
        self.assertEqual(r.status_code, 403)
        content = r.content.decode()
        # لا رابط فعلي يعود إلى نفس صفحة لوحة التحكم الممنوعة
        self.assertNotIn('href="/dashboard/"', content)
        self.assertIn(settings.ADMIN_URL.rstrip("/"), content)  # زر لوحة الإدارة للموظف

    def test_agent_403_on_manager_pages_has_dashboard_link(self):
        self.client.force_login(self.a1)
        r = self.client.get(reverse("dashboard:control"))
        self.assertEqual(r.status_code, 403)
        self.assertIn(reverse("dashboard:index"), r.content.decode())

    def test_anonymous_redirected_to_login(self):
        r = self.client.get(reverse("dashboard:index"))
        self.assertEqual(r.status_code, 302)
        self.assertIn(reverse("login"), r["Location"])


class StepsOverflowCSSTests(TestCase):
    def test_steps_container_clips_connector(self):
        """موصّل الخطوات (.step::before) يمتد خارج حدوده؛ الحاوية تقصّه حتى لا
        يسبب تمريراً أفقياً على العروض المتوسطة."""
        css = (BASE_DIR / "static" / "css" / "main.css").read_text(encoding="utf-8")
        m = re.search(r"\.steps\s*\{([^}]*)\}", css)
        self.assertIsNotNone(m)
        self.assertIn("overflow", m.group(1))
