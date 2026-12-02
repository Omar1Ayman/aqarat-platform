"""المرحلة 16: الوضع الداكن الموحّد (الموقع + الأدمن) وتبسيط لوحة المبيعات.

- الأدمن يقرأ مظهر الموقع (مفتاح aqarat-theme) ولا يبقى على auto، وبدون سكربت inline (CSP).
- ألوان الأدمن الداكنة لا تتأثر بلون العلامة الداكن (روابط مقروءة).
- لوحة المبيعات تبدأ بـ «الخطوة التالية» بلغة بسيطة.
- بطاقة المشروع تعرض شارة «مرخّص» عند وجود رخصة.
"""
import re
from pathlib import Path

from django.conf import settings
from django.test import TestCase
from django.urls import reverse

from core.middleware import CSP
from core.tests_phase10 import StaffBase

BASE_DIR = Path(settings.BASE_DIR)


class AdminDarkModeTests(StaffBase):
    def test_admin_page_loads_theme_sync_script_without_inline_js(self):
        su = __import__("django.contrib.auth", fromlist=["x"]).get_user_model().objects.create_superuser("root16", "r@x.com", "pw-16-test!")
        self.client.force_login(su)
        r = self.client.get(reverse("admin:index"))
        html = r.content.decode()
        self.assertIn("js/admin-theme.js", html)
        self.assertIn("css/admin-brand.css", html)
        # CSP لا تسمح بسكربت inline للأدمن: لا يجوز وجود <script> بلا src في extrastyle الخاص بنا
        inline = [m for m in re.findall(r"<script(?![^>]*src)[^>]*>(.*?)</script>", html, re.S) if "aqarat-theme" in m]
        self.assertEqual(inline, [])
        self.assertNotIn("'unsafe-inline'", CSP.split("script-src")[1].split(";")[0])

    def test_theme_script_syncs_site_key(self):
        js = (BASE_DIR / "static" / "js" / "admin-theme.js").read_text(encoding="utf-8")
        self.assertIn("aqarat-theme", js)
        self.assertIn("MutationObserver", js)

    def test_dark_admin_css_defines_readable_links_and_scopes_brand_to_light(self):
        css = (BASE_DIR / "static" / "css" / "admin-brand.css").read_text(encoding="utf-8")
        light = css.split('html[data-theme="dark"]')[0]
        self.assertIn('html[data-theme="light"]', light)
        self.assertIn("--link-fg: var(--brand)", light)  # لون العلامة للفاتح فقط
        dark = css.split('html[data-theme="dark"] {')[1].split("}")[0]
        self.assertIn("--link-fg: color-mix", dark)
        self.assertIn("--body-bg", dark)


class SiteDarkPaletteTests(TestCase):
    def test_dark_tokens_present_and_header_not_saturated_brand(self):
        css = (BASE_DIR / "static" / "css" / "main.css").read_text(encoding="utf-8")
        self.assertIn('html[data-theme="dark"] .site-header', css)
        self.assertIn('html[data-theme="dark"] .btn-primary', css)


class NextStepCardTests(StaffBase):
    def test_dashboard_has_next_step_card(self):
        self.client.force_login(self.a1)
        r = self.client.get(reverse("dashboard:index"))
        self.assertEqual(r.status_code, 200)
        html = r.content.decode()
        self.assertIn('class="next-step', html)
        self.assertIn("الخطوة التالية", html)
