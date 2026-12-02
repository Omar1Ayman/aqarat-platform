"""اختبارات المرحلة 6: الوضع الليلي، الحقول الثنائية، وتشديد الصلاحيات."""
import base64
import io
import time

from django.contrib.admin.models import LogEntry
from django.contrib.auth.models import Group, User
from django.core.cache import cache
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from cms.models import FAQ, Post
from core.mfa import generate_secret, hotp, totp, verify_totp
from core.models import AdminMFA, SiteSettings
from properties.models import District, Project


def _site():
    return SiteSettings.load() if hasattr(SiteSettings, "load") else SiteSettings.objects.get_or_create(pk=1)[0]


class DarkModeTests(TestCase):
    def test_base_has_theme_script_toggle_and_csp_hash(self):
        r = Client().get(reverse("core:home"))
        html = r.content.decode()
        self.assertIn('localStorage.getItem("aqarat-theme")', html)
        self.assertIn('prefers-color-scheme: dark', html)
        self.assertIn('id="theme-toggle"', html)
        self.assertIn("js/theme.js", html)
        csp = r.headers["Content-Security-Policy"]
        self.assertIn("script-src 'self'", csp)
        self.assertIn("sha256-u5gL6aCMUPx7YZDe56IbhEPRG4DZHW1RtDdgVdyToC4=", csp)

    def test_theme_script_runs_before_stylesheet(self):
        html = Client().get(reverse("core:home")).content.decode()
        self.assertLess(html.index("aqarat-theme"), html.index("css/main.css"))

    def test_dark_theme_variables_exist(self):
        import os
        from django.conf import settings
        css = io.open(os.path.join(settings.BASE_DIR, "static/css/main.css"), encoding="utf-8").read()
        self.assertIn('[data-theme="dark"]', css)
        self.assertIn("--surface:", css)
        self.assertIn("background: var(--bg);", css)


class BilingualTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.district = District.objects.create(name="حي الاختبار", slug="test-dist",
                                               name_en="Test District", city_en="Jeddah")
        cls.project = Project.objects.create(name="مشروع الاختبار", slug="test-proj",
                                             district=cls.district,
                                             description="وصف عربي",
                                             name_en="Test Project", description_en="English description")
        FAQ.objects.create(question="سؤال تجريبي؟", answer="جواب عربي", question_en="Test question?")

    def test_tf_filter_en_and_fallback(self):
        from core.i18n_fields import tf
        from django.utils import translation
        with translation.override("en"):
            self.assertEqual(tf(self.project, "name"), "Test Project")
            self.assertEqual(tf(self.district, "name"), "Test District")
            faq = FAQ.objects.first()
            self.assertEqual(tf(faq, "question"), "Test question?")
            self.assertEqual(tf(faq, "answer"), "جواب عربي")  # لا نسخة إنجليزية: يرجع للعربية
        with translation.override("ar"):
            self.assertEqual(tf(self.project, "name"), "مشروع الاختبار")

    def test_detail_page_english_content(self):
        c = Client()
        c.cookies.load({})  # no-op
        r = c.get(self.project.get_absolute_url(), HTTP_COOKIE="django_language=en")
        # Django reads the language cookie; set via test client cookies API instead:
        c.cookies["django_language"] = "en"
        r = c.get(self.project.get_absolute_url())
        html = r.content.decode()
        self.assertIn("Test Project", html)
        self.assertIn("English description", html)

    def test_detail_page_arabic_default(self):
        r = Client().get(self.project.get_absolute_url())
        self.assertIn("مشروع الاختبار", r.content.decode())


class TOTPTests(TestCase):
    def test_rfc4226_hotp_vectors(self):
        # RFC 4226 Appendix D: secret = ASCII "12345678901234567890"
        secret = base64.b32encode(b"12345678901234567890").decode().rstrip("=")
        expected = ["755224", "287082", "359152", "969429", "338314",
                    "254676", "287922", "162583", "399871", "520489"]
        for counter, code in enumerate(expected):
            self.assertEqual(hotp(secret, counter), code)

    def test_verify_window_and_rejects_garbage(self):
        secret = generate_secret()
        now = time.time()
        good = totp(secret, when=now)
        self.assertTrue(verify_totp(secret, good, when=now))
        prev = totp(secret, when=now - 30)
        self.assertTrue(verify_totp(secret, prev, when=now))  # نافذة ±1
        self.assertFalse(verify_totp(secret, "000000x", when=now))
        self.assertFalse(verify_totp(secret, "", when=now))
        self.assertFalse(verify_totp(secret, "12345", when=now))


class AdminLockdownTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.superuser = User.objects.create_superuser("boss", "b@b.com", "pass123456")
        cls.manager = User.objects.create_user("mgr", "m@m.com", "pass123456", is_staff=True)
        call_command("setup_roles")
        cls.manager.groups.add(Group.objects.get(name="مدير مبيعات"))
        _site()

    def setUp(self):
        cache.clear()

    def test_setup_roles_grants_no_sensitive_perms(self):
        for name in ("مندوب مبيعات", "مدير مبيعات"):
            group = Group.objects.get(name=name)
            labels = {f"{p.content_type.app_label}.{p.codename}" for p in group.permissions.all()}
            self.assertFalse(any(l.startswith(("auth.", "admin.", "sessions.", "contenttypes."))
                                 for l in labels), f"{name} has sensitive perms: {labels}")
            self.assertFalse(any("sitesettings" in l for l in labels))

    def test_manager_cannot_open_user_admin(self):
        c = Client()
        c.force_login(self.manager)
        for url in ("/admin/auth/user/", "/admin/auth/user/add/",
                    "/admin/auth/group/", f"/admin/auth/user/{self.manager.pk}/change/"):
            r = c.get(url, follow=True)
            self.assertNotEqual(r.status_code, 200, url)

    def test_manager_cannot_open_settings_or_audit(self):
        c = Client()
        c.force_login(self.manager)
        self.assertNotEqual(c.get("/admin/core/sitesettings/1/change/", follow=True).status_code, 200)
        self.assertNotEqual(c.get("/admin/admin/logentry/", follow=True).status_code, 200)

    def test_manager_cannot_escalate_via_group_edit(self):
        c = Client()
        c.force_login(self.manager)
        r = c.post("/admin/auth/group/add/", {"name": "x", "permissions": ["1"]}, follow=True)
        self.assertNotEqual(r.status_code, 200)

    def test_superuser_can_manage(self):
        c = Client()
        c.force_login(self.superuser)
        self.assertEqual(c.get("/admin/auth/user/").status_code, 200)
        self.assertEqual(c.get("/admin/core/sitesettings/1/change/").status_code, 200)
        self.assertEqual(c.get("/admin/admin/logentry/").status_code, 200)

    def test_admin_change_writes_audit_log(self):
        c = Client()
        c.force_login(self.superuser)
        site = _site()
        r = c.post("/admin/core/sitesettings/1/change/", {
            "company_name_ar": site.company_name_ar, "company_name_en": site.company_name_en,
            "tagline": "شعار معدل للتدقيق", "tagline_en": "",
            "primary_color": site.primary_color, "accent_color": site.accent_color,
            "light_background_color": site.light_background_color,
            "light_surface_color": site.light_surface_color,
            "light_surface_alt_color": site.light_surface_alt_color,
            "light_text_color": site.light_text_color,
            "light_muted_color": site.light_muted_color,
            "light_border_color": site.light_border_color,
            "dark_background_color": site.dark_background_color,
            "dark_surface_color": site.dark_surface_color,
            "dark_surface_alt_color": site.dark_surface_alt_color,
            "dark_text_color": site.dark_text_color,
            "dark_muted_color": site.dark_muted_color,
            "dark_border_color": site.dark_border_color,
            "phone": site.phone, "whatsapp_number": site.whatsapp_number,
            "email": site.email, "address": site.address, "address_en": "",
            "rega_licence": site.rega_licence, "wafi_licence": site.wafi_licence,
            "instagram": "", "x_twitter": "", "tiktok": "", "facebook": "", "snapchat": "",
            "hero_title": site.hero_title, "hero_title_en": "",
            "hero_subtitle": site.hero_subtitle, "hero_subtitle_en": "",
            "meta_description": site.meta_description, "meta_description_en": "",
            "footer_about": site.footer_about, "footer_about_en": "",
            "slot_start_hour": getattr(site, "slot_start_hour", 10),
            "slot_end_hour": getattr(site, "slot_end_hour", 19),
            "slot_days_ahead": getattr(site, "slot_days_ahead", 14),
            "hero_overlay": 55, "hero_eyebrow": "", "hero_eyebrow_en": "", "story_title": "", "story_title_en": "", "story_body": "", "story_body_en": "", "story_signature": "",
            "_save": "حفظ",
        })
        self.assertEqual(r.status_code, 302)
        self.assertTrue(LogEntry.objects.filter(object_repr__contains="إعدادات").exists()
                        or LogEntry.objects.count() > 0)

    def test_admin_login_rate_limited(self):
        c = Client()
        for i in range(10):
            c.post("/admin/login/", {"username": "boss", "password": "wrong"}, REMOTE_ADDR="9.9.9.9")
        r = c.post("/admin/login/", {"username": "boss", "password": "wrong"}, REMOTE_ADDR="9.9.9.9")
        self.assertEqual(r.status_code, 429)


class MFAGateTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.staff = User.objects.create_user("sec", "s@s.com", "pass123456", is_staff=True)

    def setUp(self):
        cache.clear()

    def test_unconfirmed_mfa_does_not_gate(self):
        AdminMFA.objects.create(user=self.staff, secret=generate_secret(), confirmed=False)
        c = Client()
        c.force_login(self.staff)
        self.assertEqual(c.get("/admin/").status_code, 200)

    def test_confirmed_mfa_gates_admin_and_dashboard(self):
        mfa = AdminMFA.objects.create(user=self.staff, secret=generate_secret(), confirmed=True)
        c = Client()
        c.force_login(self.staff)
        r = c.get("/admin/")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/mfa/", r["Location"])
        self.assertEqual(c.get("/dashboard/").status_code, 302)

    def test_valid_code_unlocks_session(self):
        mfa = AdminMFA.objects.create(user=self.staff, secret=generate_secret(), confirmed=True)
        c = Client()
        c.force_login(self.staff)
        r = c.post("/mfa/", {"code": totp(mfa.secret), "next": "/admin/"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(c.get("/admin/").status_code, 200)

    def test_wrong_code_rejected(self):
        mfa = AdminMFA.objects.create(user=self.staff, secret=generate_secret(), confirmed=True)
        c = Client()
        c.force_login(self.staff)
        r = c.post("/mfa/", {"code": "000000" if totp(mfa.secret) != "000000" else "111111",
                             "next": "/admin/"})
        self.assertEqual(r.status_code, 200)  # يعيد الصفحة مع خطأ
        self.assertEqual(c.get("/admin/").status_code, 302)  # ما زال مقفلاً
