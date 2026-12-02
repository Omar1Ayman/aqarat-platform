from django.contrib.auth.models import User
from django.test import TestCase

from core.models import SiteSettings
from crm.models import Lead


class BrandingAndSeoTests(TestCase):
    def test_login_page_renders_with_site_branding(self):
        s = SiteSettings.load()
        s.company_name_ar = "شركة الاختبار"
        s.save()
        r = self.client.get("/accounts/login/")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "شركة الاختبار")

    def test_every_public_page_has_meta_description_even_when_setting_empty(self):
        s = SiteSettings.load()
        s.meta_description = ""
        s.save()
        for path in ["/", "/projects/", "/units/", "/faq/", "/financing/", "/privacy/", "/accounts/login/"]:
            r = self.client.get(path)
            self.assertEqual(r.status_code, 200, path)
            self.assertContains(r, '<meta name="description" content="', msg_prefix=path)

    def test_footer_headings_do_not_skip_levels(self):
        html = self.client.get("/faq/").content.decode()
        self.assertNotIn("<h3>", html.split('class="site-footer"')[-1])


class HealthAndIndexTests(TestCase):
    def test_health_ok(self):
        self.assertEqual(self.client.get("/health/").status_code, 200)

    def test_lead_list_query_count_is_constant(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        mgr = User.objects.create_user("m", password="x", is_staff=True, is_superuser=True)
        self.client.force_login(mgr)
        for n in (3, 40):
            Lead.objects.bulk_create([Lead(name=f"l{i}", phone=f"05{i:08d}") for i in range(n)])
            with CaptureQueriesContext(connection) as q:
                self.assertEqual(self.client.get("/dashboard/leads/").status_code, 200)
            counts = getattr(self, "_c", [])
            counts.append(len(q))
            self._c = counts
        self.assertEqual(self._c[0], self._c[1])
