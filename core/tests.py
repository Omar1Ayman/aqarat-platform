from django.test import TestCase
from django.urls import reverse

from crm.models import Lead
from properties.models import District, Project, Unit


class PublicSiteTests(TestCase):
    def setUp(self):
        district = District.objects.create(name="حي الاختبار", slug="test-district")
        self.project = Project.objects.create(
            name="مشروع الاختبار", slug="test-project", district=district, starting_price=450000
        )
        self.unit = Unit.objects.create(
            project=self.project, unit_number="A-1", bedrooms=3, area_sqm=120, price=500000
        )

    def test_home_page(self):
        response = self.client.get(reverse("core:home"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'dir="rtl"', msg_prefix="Site must render RTL")

    def test_contact_page_renders_form(self):
        response = self.client.get(reverse("core:contact"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "تواصل معنا")
        self.assertContains(response, 'class="nav-contact"')
        self.assertContains(response, 'name="phone"')
        self.assertContains(response, 'class="container contact-container contact-layout"')
        self.assertContains(response, 'autocomplete="tel"')
        self.assertContains(response, 'name="consent"')

    def test_whatsapp_links_use_digits_only(self):
        from core.templatetags.ui import wa_digits

        self.assertEqual(wa_digits("+966 54 120-7520"), "966541207520")

    def test_customer_pages_render(self):
        routes = (
            "core:faq",
            "core:financing",
            "core:privacy",
            "properties:list",
            "properties:map",
            "finder",
            "compare",
            "calculators",
            "favorites",
            "cms:blog",
        )
        for route in routes:
            with self.subTest(route=route):
                response = self.client.get(reverse(route))
                self.assertEqual(response.status_code, 200)

    def test_navigation_marks_current_page_link(self):
        routes = (
            "core:home",
            "core:about",
            "properties:list",
            "finder",
            "core:financing",
            "core:contact",
            "compare",
            "properties:map",
            "calculators",
            "cms:blog",
            "core:faq",
        )
        for route in routes:
            with self.subTest(route=route):
                response = self.client.get(reverse(route))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, f'href="{reverse(route)}" aria-current="page"')
        self.assertContains(response, 'class="nav-more is-current"')

    def test_discovery_page_uses_optional_site_hero_image(self):
        import io
        import tempfile

        from django.core.cache import cache
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.test import override_settings
        from PIL import Image

        from core.models import SiteSettings

        image_buffer = io.BytesIO()
        Image.new("RGB", (20, 10), "navy").save(image_buffer, "PNG")
        hero_image = SimpleUploadedFile("hero.png", image_buffer.getvalue(), content_type="image/png")

        cache.clear()
        try:
            with tempfile.TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
                site = SiteSettings.load()
                site.hero_image = hero_image
                site.save()

                response = self.client.get(reverse("properties:list"))
                self.assertContains(response, 'class="page-head-image"')

                response = self.client.get(reverse("core:contact"))
                self.assertNotContains(response, 'class="page-head-image"')
        finally:
            cache.clear()

    def test_invalid_contact_form_is_rendered_with_errors(self):
        response = self.client.post(reverse("core:contact"), {})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)
        self.assertEqual(Lead.objects.count(), 0)

    def test_cloudflare_tunnel_origin_is_not_trusted_automatically(self):
        from django.conf import settings

        origin = "https://attacker.trycloudflare.com"
        self.client.get(reverse("core:home"), HTTP_ORIGIN=origin)
        self.assertNotIn(origin, settings.CSRF_TRUSTED_ORIGINS)

    def test_project_detail_lists_unit(self):
        response = self.client.get(reverse("properties:detail", args=[self.project.slug]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "A-1")

    def test_smart_finder_shows_available_only(self):
        Unit.objects.create(
            project=self.project, unit_number="A-2", bedrooms=4, area_sqm=150,
            price=700000, status=Unit.Status.SOLD,
        )
        response = self.client.get(reverse("finder") + "?budget_max=1000000")
        self.assertContains(response, "A-1")
        self.assertNotContains(response, "A-2")

    def test_booking_creates_lead(self):
        response = self.client.post(
            reverse("crm:book", args=[self.project.slug]),
            {"consent": "on", "name": "عميل تجريبي", "phone": "0551234567", "unit": self.unit.pk},
        )
        self.assertEqual(response.status_code, 302)
        lead = Lead.objects.get()
        self.assertEqual(lead.source, Lead.Source.BOOKING)
        self.assertEqual(lead.unit, self.unit)
        self.assertEqual(lead.status, Lead.Status.NEW)

    def test_dashboard_requires_staff(self):
        response = self.client.get(reverse("dashboard:index"))
        self.assertEqual(response.status_code, 302)


class SiteAppearanceTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        from django.core.cache import cache
        from core.models import SiteSettings

        cache.clear()
        self.addCleanup(cache.clear)
        self.site = SiteSettings.load()
        User = get_user_model()
        self.superuser = User.objects.create_superuser(
            "palette-admin", "palette-admin@example.test", "Palette-Test-Password-92"
        )
        self.manager = User.objects.create_user("palette-manager", is_staff=True)

    def _palette_data(self):
        from core.forms import SITE_APPEARANCE_FIELDS
        return {name: getattr(self.site, name) for name in SITE_APPEARANCE_FIELDS}

    def test_dashboard_palette_is_superuser_only(self):
        url = reverse("dashboard:appearance")
        self.client.force_login(self.manager)
        self.assertEqual(self.client.get(url).status_code, 403)

        self.client.force_login(self.superuser)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-appearance-preview="light"')
        self.assertContains(response, 'type="color"')
        self.assertContains(response, 'value="reset_defaults"')

    def test_dashboard_saves_palette_and_rejects_low_contrast(self):
        from core.models import SiteSettings

        self.client.force_login(self.superuser)
        data = self._palette_data()
        data["primary_color"] = "#18314b"
        data["light_background_color"] = "#f8f6f1"
        response = self.client.post(reverse("dashboard:appearance"), data)
        self.assertRedirects(response, reverse("dashboard:appearance"))
        site = SiteSettings.objects.get(pk=1)
        self.assertEqual(site.primary_color, "#18314b")
        self.assertEqual(site.light_background_color, "#f8f6f1")

        data["light_text_color"] = "#ffffff"
        response = self.client.post(reverse("dashboard:appearance"), data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "4.5:1")
        site.refresh_from_db()
        self.assertEqual(site.light_text_color, "#1b2430")

    def test_reset_restores_all_default_colors(self):
        from core.forms import SITE_APPEARANCE_FIELDS
        from core.models import SiteSettings

        self.client.force_login(self.superuser)
        for name in SITE_APPEARANCE_FIELDS:
            setattr(self.site, name, "#123456")
        self.site.save()

        response = self.client.post(
            reverse("dashboard:appearance"),
            {"action": "reset_defaults"},
        )

        self.assertRedirects(response, reverse("dashboard:appearance"))
        self.site.refresh_from_db()
        for name in SITE_APPEARANCE_FIELDS:
            with self.subTest(field=name):
                expected = SiteSettings._meta.get_field(name).get_default()
                self.assertEqual(getattr(self.site, name), expected)

    def test_django_admin_exposes_color_pickers(self):
        self.client.force_login(self.superuser)
        response = self.client.get(reverse("admin:core_sitesettings_change", args=[self.site.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="light_background_color"')
        self.assertContains(response, 'type="color"')
        from django.forms.models import model_to_dict
        from core.admin import SiteSettingsAdminForm

        self.assertIn("company_name_ar", response.context["adminform"].form.fields)
        data = model_to_dict(self.site)
        for field in ("logo", "hero_image", "hero_video", "story_image"):
            data.pop(field, None)
        data["light_text_color"] = "#ffffff"
        form = SiteSettingsAdminForm(data=data, instance=self.site)
        self.assertFalse(form.is_valid())
        self.assertIn("light_text_color", form.errors)
        self.assertIn("4.5:1", str(form.errors["light_text_color"]))


class Phase2Tests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        User = get_user_model()
        from django.contrib.auth.models import Group
        agent_group, _ = Group.objects.get_or_create(name="مندوب مبيعات")
        self.a1 = User.objects.create_user("agent1", is_staff=True)
        self.a2 = User.objects.create_user("agent2", is_staff=True)
        self.a1.groups.add(agent_group)
        self.a2.groups.add(agent_group)
        district = District.objects.create(name="حي جديد", slug="d2")
        self.project = Project.objects.create(name="مشروع جديد", slug="p2", district=district, starting_price=400000, is_featured=True)
        self.unit = Unit.objects.create(project=self.project, unit_number="B-1", bedrooms=3, area_sqm=130, price=550000)

    def _book(self, name, phone):
        return self.client.post(reverse("crm:book", args=[self.project.slug]), {"consent": "on", "name": name, "phone": phone})

    def test_duplicate_detection(self):
        self._book("أحمد", "0551112223")
        self._book("أحمد مرة ثانية", "+966551112223")
        lead = Lead.objects.get(name="أحمد مرة ثانية")
        self.assertIsNotNone(lead.duplicate_of, "second lead with same normalized phone must be flagged duplicate")

    def test_round_robin_balances(self):
        self._book("عميل 1", "0500000001")
        self._book("عميل 2", "0500000002")
        counts = [Lead.objects.filter(assigned_to=self.a1).count(), Lead.objects.filter(assigned_to=self.a2).count()]
        self.assertEqual(sorted(counts), [1, 1], "two leads must split across two agents")

    def test_followup_overdue(self):
        from django.utils import timezone
        import datetime
        from crm.models import FollowUp
        self._book("عميل متابعة", "0500000003")
        lead = Lead.objects.get(name="عميل متابعة")
        fu = FollowUp.objects.create(lead=lead, agent=self.a1, note="اتصال", due_at=timezone.now() - datetime.timedelta(hours=1))
        self.assertTrue(fu.is_overdue)
        fu.done = True
        self.assertFalse(fu.is_overdue)

    def test_unit_transition_rules_and_history(self):
        from django.core.exceptions import ValidationError
        from properties.models import UnitStatusHistory
        from properties.services import change_unit_status
        change_unit_status(self.unit.pk, Unit.Status.RESERVED, reason="اختبار")
        change_unit_status(self.unit.pk, Unit.Status.SOLD, reason="اختبار")
        self.unit.refresh_from_db()
        self.assertEqual(self.unit.status, Unit.Status.SOLD)
        self.assertEqual(UnitStatusHistory.objects.filter(unit=self.unit).count(), 2)
        with self.assertRaises(ValidationError, msg="sold is terminal"):
            change_unit_status(self.unit.pk, Unit.Status.AVAILABLE)

    def test_wa_capture_saves_then_redirects(self):
        from core.models import SiteSettings
        site = SiteSettings.load()
        site.whatsapp_number = "966500000000"
        site.save()
        response = self.client.post(reverse("crm:wa_capture", args=[self.project.slug]), {"consent": "on", "name": "واتساب عميل", "phone": "0556667778"})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response["Location"].startswith("https://wa.me/"), "must redirect to WhatsApp after saving")
        lead = Lead.objects.get(name="واتساب عميل")
        self.assertEqual(lead.source, Lead.Source.WHATSAPP)

    def test_wa_skip_logs_click(self):
        from crm.models import WhatsAppClick
        response = self.client.get(reverse("crm:wa_skip", args=[self.project.slug]) + "?utm_source=snapchat")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(WhatsAppClick.objects.get().utm_source, "snapchat")

    def test_campaign_cpl(self):
        from crm.models import Campaign
        self.client.post(reverse("crm:book", args=[self.project.slug]) + "?utm_source=google&utm_campaign=jeddah",
                         {"consent": "on", "name": "عميل حملة", "phone": "0501111111"})
        campaign = Campaign.objects.create(name="حملة اختبار", utm_source="google", spend=1000)
        self.assertEqual(campaign.leads_count, 1)
        self.assertEqual(campaign.cost_per_lead, 1000)

    def test_language_switch_to_english(self):
        session = self.client.session
        session["django_language"] = "en"
        session.save()
        response = self.client.get(reverse("core:home"), HTTP_COOKIE="django_language=en")
        self.assertContains(response, "Featured projects")

    def test_reports_requires_sales_manager_and_renders(self):
        # زائر: تحويل لتسجيل الدخول
        response = self.client.get(reverse("dashboard:reports"))
        self.assertEqual(response.status_code, 302)
        # مندوب مبيعات: التقارير والإنفاق للمدير فقط
        from django.contrib.auth.models import Group
        agent_group, _ = Group.objects.get_or_create(name="مندوب مبيعات")
        self.a1.groups.add(agent_group)
        self.client.force_login(self.a1)
        response = self.client.get(reverse("dashboard:reports"))
        self.assertEqual(response.status_code, 403)
        # مدير مبيعات: يعرض التقارير
        manager_group, _ = Group.objects.get_or_create(name="مدير مبيعات")
        self.a1.groups.add(manager_group)
        response = self.client.get(reverse("dashboard:reports"))
        self.assertEqual(response.status_code, 200)


class Phase3CalcTests(TestCase):
    def test_payment_plan_breakdown(self):
        from properties.calc import payment_plan_breakdown
        r = payment_plan_breakdown(500000, 20, 48)
        self.assertEqual(str(r["down_payment"]), "100000.00")
        self.assertEqual(str(r["remaining"]), "400000.00")
        self.assertEqual(str(r["monthly"]), "8333.33")

    def test_mortgage_zero_rate(self):
        from properties.calc import mortgage_monthly_payment
        self.assertEqual(str(mortgage_monthly_payment(120000, 0, 10)), "1000.00")

    def test_mortgage_positive_rate(self):
        from properties.calc import mortgage_monthly_payment
        monthly = mortgage_monthly_payment(1000000, 5, 25)
        self.assertTrue(monthly > 5000 and monthly < 7000, f"monthly={monthly}")
        self.assertTrue(monthly * 300 > 1000000)

    def test_affordability_is_inverse(self):
        from properties.calc import affordable_principal, mortgage_monthly_payment
        loan = affordable_principal(5845.90, 5, 25)
        back = mortgage_monthly_payment(loan, 5, 25)
        self.assertAlmostEqual(float(back), 5845.90, delta=1.0)


class Phase3FinderTests(TestCase):
    def setUp(self):
        district = District.objects.create(name="حي الف", slug="d-a")
        other = District.objects.create(name="حي ب", slug="d-b")
        self.p1 = Project.objects.create(name="مشروع أ", slug="p-a", district=district)
        self.p2 = Project.objects.create(name="مشروع ب", slug="p-b", district=other)
        Unit.objects.create(project=self.p1, unit_number="A-1", bedrooms=3, area_sqm=120, price=500000)
        Unit.objects.create(project=self.p2, unit_number="B-1", bedrooms=3, area_sqm=120, price=900000)

    def test_explains_matches(self):
        from properties.services import rank_units
        results = rank_units({"budget_max": 600000, "district": "d-a"})
        first = results[0]
        self.assertEqual(first[0].unit_number, "A-1")
        self.assertIn("السعر ضمن ميزانيتك", first[3])
        second = results[1]
        self.assertTrue(second[4], "expected misses for the non-matching unit")

    def test_no_match_shows_inquiry_form(self):
        response = self.client.get(reverse("finder") + "?budget_max=1")
        self.assertContains(response, "سجّل اهتمامك")

    def test_inquiry_creates_finder_lead(self):
        response = self.client.post(reverse("finder_inquiry"), {
            "consent": "on", "name": "باحث تجريبي", "phone": "0559876543", "budget_max": "400000",
        })
        self.assertEqual(response.status_code, 302)
        lead = Lead.objects.get(phone="0559876543")
        self.assertEqual(lead.source, Lead.Source.FINDER)
        self.assertEqual(lead.budget_max, 400000)


class Phase3CompareBlogSeoTests(TestCase):
    def setUp(self):
        district = District.objects.create(name="حي الاختبار", slug="test-district")
        self.p1 = Project.objects.create(name="مشروع أ", slug="cmp-a", district=district, starting_price=450000)
        self.p2 = Project.objects.create(name="مشروع ب", slug="cmp-b", district=district, starting_price=700000)
        Unit.objects.create(project=self.p1, unit_number="A-1", bedrooms=3, area_sqm=120, price=500000)

    def test_compare_two_projects(self):
        response = self.client.get(reverse("compare") + "?p=cmp-a&p=cmp-b")
        self.assertContains(response, "مشروع أ")
        self.assertContains(response, "مشروع ب")
        self.assertContains(response, "450,000")

    def test_blog_pages(self):
        from cms.models import Post
        Post.objects.create(title="مقال اختبار", slug="test-post", body="<p>محتوى</p>")
        self.assertEqual(self.client.get(reverse("cms:blog")).status_code, 200)
        response = self.client.get(reverse("cms:post_detail", args=["test-post"]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "مقال اختبار")

    def test_unpublished_post_404(self):
        from cms.models import Post
        Post.objects.create(title="مسودة", slug="draft-post", body="x", is_published=False)
        self.assertEqual(self.client.get(reverse("cms:post_detail", args=["draft-post"])).status_code, 404)

    def test_sitemap_and_robots(self):
        response = self.client.get("/sitemap.xml")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "cmp-a")
        robots = self.client.get("/robots.txt")
        self.assertEqual(robots.status_code, 200)
        self.assertContains(robots, "Sitemap:")

    def test_project_detail_seo(self):
        response = self.client.get(reverse("properties:detail", args=["cmp-a"]))
        self.assertContains(response, "application/ld+json")
        self.assertContains(response, 'rel="canonical"')
        self.assertContains(response, "BreadcrumbList")

    def test_home_has_organization_ld(self):
        response = self.client.get(reverse("core:home"))
        self.assertContains(response, '"@type": "Organization"')

    def test_calculators_mortgage(self):
        response = self.client.get(
            reverse("calculators") + "?m_price=1000000&m_down=20&m_rate=5&m_years=25"
        )
        self.assertContains(response, "القسط الشهري التقريبي")
        self.assertContains(response, "إخلاء مسؤولية")

    def test_calculators_payment_plan(self):
        from properties.models import PaymentPlan
        plan = PaymentPlan.objects.create(name="خطة اختبار", down_payment_percent=20, months=48)
        response = self.client.get(
            reverse("calculators") + f"?plan={plan.pk}&plan_price=500000"
        )
        self.assertContains(response, "100,000")
        self.assertContains(response, "8,333")




def _signed_webhook_post(client, payload, secret="test-app-secret", url="/webhooks/whatsapp/"):
    """يوقّع حمولة الويب هوك كما تفعل Meta (X-Hub-Signature-256)."""
    import hashlib
    import hmac
    import json as _json

    body = _json.dumps(payload).encode()
    signature = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return client.post(url, data=body, content_type="application/json",
                       HTTP_X_HUB_SIGNATURE_256=signature)

class Phase3WebhookTests(TestCase):
    def test_verify_ok_and_bad(self):
        from django.test import override_settings
        with override_settings(WA_VERIFY_TOKEN="tok123"):
            ok = self.client.get("/webhooks/whatsapp/", {
                "hub.mode": "subscribe", "hub.verify_token": "tok123", "hub.challenge": "42",
            })
            self.assertEqual(ok.status_code, 200)
            self.assertEqual(ok.content, b"42")
            bad = self.client.get("/webhooks/whatsapp/", {
                "hub.mode": "subscribe", "hub.verify_token": "wrong", "hub.challenge": "42",
            })
            self.assertEqual(bad.status_code, 403)

    def test_webhook_rejected_when_not_configured(self):
        from django.test import override_settings
        with override_settings(WA_VERIFY_TOKEN=""):
            response = self.client.get("/webhooks/whatsapp/", {
                "hub.mode": "subscribe", "hub.verify_token": "x", "hub.challenge": "42",
            })
            self.assertEqual(response.status_code, 403)

    def test_incoming_message_creates_lead(self):
        from django.test import override_settings
        payload = {
            "entry": [{"changes": [{"value": {
                "contacts": [{"wa_id": "966555000111", "profile": {"name": "عميل واتساب"}}],
                "messages": [{
                    "from": "966555000111", "type": "text",
                    "text": {"body": "أرغب بالاستفسار عن الشقق"},
                }],
            }}]}],
        }
        with override_settings(WA_VERIFY_TOKEN="tok", WA_APP_SECRET="test-app-secret"):
            response = _signed_webhook_post(self.client, payload)
        self.assertEqual(response.status_code, 200)
        lead = Lead.objects.get(phone="966555000111")
        self.assertEqual(lead.name, "عميل واتساب")
        self.assertEqual(lead.source, Lead.Source.WHATSAPP)
        self.assertIn("الشقق", lead.message)

    def test_incoming_duplicate_flagged(self):
        from django.test import override_settings
        Lead.objects.create(name="قديم", phone="0555000111", source=Lead.Source.CONTACT)
        payload = {
            "entry": [{"changes": [{"value": {
                "messages": [{"from": "966555000111", "type": "text", "text": {"body": "مرحباً"}}],
            }}]}],
        }
        with override_settings(WA_VERIFY_TOKEN="tok", WA_APP_SECRET="test-app-secret"):
            _signed_webhook_post(self.client, payload)
        lead = Lead.objects.get(phone="966555000111")
        self.assertIsNotNone(lead.duplicate_of)


class Phase4SecurityTests(TestCase):
    def test_sanitizer_strips_scripts_and_attrs(self):
        from core.sanitizer import sanitize_html
        out = sanitize_html('<p>مرحباً <strong>بالعالم</strong></p><script>alert(1)</script>')
        self.assertIn("<strong>", out)
        self.assertNotIn("<script>", out)
        out = sanitize_html('<a href="javascript:alert(1)" onclick="x()">رابط</a>')
        self.assertNotIn("javascript:", out)
        self.assertNotIn("onclick", out)
        out = sanitize_html('<a href="https://example.com">آمن</a>')
        self.assertIn('href="https://example.com"', out)
        out = sanitize_html('<img src=x onerror=alert(1)>نص')
        self.assertNotIn("<img", out)
        self.assertIn("نص", out)

    def test_upload_validator(self):
        import io

        from django.core.exceptions import ValidationError
        from django.core.files.uploadedfile import SimpleUploadedFile
        from core.validators import validate_image_file

        from PIL import Image
        buf = io.BytesIO()
        Image.new("RGB", (10, 10), "red").save(buf, "PNG")
        buf.seek(0)
        validate_image_file(SimpleUploadedFile("ok.png", buf.read()))  # no raise
        buf = io.BytesIO()
        Image.new("RGB", (12001, 1), "red").save(buf, "PNG")
        with self.assertRaises(ValidationError):
            validate_image_file(SimpleUploadedFile("oversized.png", buf.getvalue()))
        with self.assertRaises(ValidationError):
            validate_image_file(SimpleUploadedFile("bad.txt", b"hello", content_type="text/plain"))
        with self.assertRaises(ValidationError):
            validate_image_file(SimpleUploadedFile("fake.png", b"not an image at all"))

    def test_honeypot_blocks_spam(self):
        response = self.client.post(reverse("core:contact"), {
            "name": "روبوت", "phone": "0500000000", "website": "http://spam.example",
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Lead.objects.count(), 0)

    def test_rate_limit_kicks_in(self):
        from django.core.cache import cache
        cache.clear()
        last = None
        for i in range(21):
            last = self.client.post(reverse("core:contact"), {"consent": "on", "name": f"زائر{i}", "phone": f"05000000{i:02d}"})
        self.assertEqual(last.status_code, 429)


class Phase4InfraTests(TestCase):
    def test_health_endpoint(self):
        response = self.client.get("/health/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

    def test_setup_roles_command(self):
        from django.contrib.auth.models import Group
        from django.core.management import call_command
        call_command("setup_roles")
        agent = Group.objects.get(name="مندوب مبيعات")
        manager = Group.objects.get(name="مدير مبيعات")
        self.assertTrue(agent.permissions.filter(codename="change_lead").exists())
        self.assertFalse(agent.permissions.filter(codename="delete_lead").exists())
        self.assertTrue(manager.permissions.filter(codename="delete_lead").exists())

    def test_home_sections_toggle(self):
        from cms.models import HomeSection
        response = self.client.get(reverse("core:home"))
        self.assertContains(response, "لماذا نحن؟")
        section = HomeSection.objects.get(key="features")
        section.is_visible = False
        section.save()
        response = self.client.get(reverse("core:home"))
        self.assertNotContains(response, "لماذا نحن؟")

    def test_home_section_custom_title(self):
        from cms.models import HomeSection
        section = HomeSection.objects.get(key="features")
        section.title = "مميزاتنا الخاصة"
        section.save()
        response = self.client.get(reverse("core:home"))
        self.assertContains(response, "مميزاتنا الخاصة")


class Phase4BuildingFloorTests(TestCase):
    def setUp(self):
        district = District.objects.create(name="حي الاختبار", slug="test-district")
        self.project = Project.objects.create(name="مشروع الاختبار", slug="test-project", district=district)

    def test_building_floor_shown_on_detail(self):
        from properties.models import Building, Floor
        building = Building.objects.create(project=self.project, name="مبنى B")
        floor = Floor.objects.create(building=building, label="3")
        Unit.objects.create(project=self.project, unit_number="B-3-1", bedrooms=3,
                            area_sqm=120, price=500000, floor=floor)
        response = self.client.get(reverse("properties:detail", args=[self.project.slug]))
        self.assertContains(response, "مبنى B")
        self.assertContains(response, "B-3-1")


class Phase4AssignmentRuleTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        User = get_user_model()
        from django.contrib.auth.models import Group
        agent_group, _ = Group.objects.get_or_create(name="مندوب مبيعات")
        self.agent_a = User.objects.create_user("agent-a", is_staff=True)
        self.agent_b = User.objects.create_user("agent-b", is_staff=True)
        self.agent_a.groups.add(agent_group)
        self.agent_b.groups.add(agent_group)
        self.district = District.objects.create(name="حي القاعدة", slug="rule-district")
        self.project = Project.objects.create(name="مشروع القاعدة", slug="rule-project", district=self.district)

    def test_project_rule_wins(self):
        from crm.models import AssignmentRule
        AssignmentRule.objects.create(project=self.project, agent=self.agent_a, priority=1)
        AssignmentRule.objects.create(district=self.district, agent=self.agent_b, priority=2)
        self.client.post(reverse("crm:book", args=[self.project.slug]),
                         {"consent": "on", "name": "عميل", "phone": "0561111111"})
        lead = Lead.objects.get(phone="0561111111")
        self.assertEqual(lead.assigned_to, self.agent_a)
        self.assertEqual(lead.assignment_note, "rule:project")

    def test_district_rule_when_no_project_rule(self):
        from crm.models import AssignmentRule
        AssignmentRule.objects.create(district=self.district, agent=self.agent_b, priority=2)
        self.client.post(reverse("crm:book", args=[self.project.slug]),
                         {"consent": "on", "name": "عميل", "phone": "0562222222"})
        lead = Lead.objects.get(phone="0562222222")
        self.assertEqual(lead.assigned_to, self.agent_b)


class Phase4AppointmentConflictTests(TestCase):
    def test_conflicting_appointment_rejected(self):
        import datetime

        from django.contrib.auth import get_user_model
        from django.core.exceptions import ValidationError
        from django.utils import timezone

        from crm.models import Appointment
        agent = get_user_model().objects.create_user("agent-x", is_staff=True)
        lead1 = Lead.objects.create(name="أ", phone="0571111111", assigned_to=agent)
        lead2 = Lead.objects.create(name="ب", phone="0572222222", assigned_to=agent)
        start = timezone.now() + datetime.timedelta(days=1)
        Appointment.objects.create(lead=lead1, scheduled_at=start)
        with self.assertRaises(ValidationError):
            Appointment.objects.create(lead=lead2, scheduled_at=start + datetime.timedelta(minutes=30))
        # موعد بعيد بما يكفي ينجح
        Appointment.objects.create(lead=lead2, scheduled_at=start + datetime.timedelta(hours=3))
