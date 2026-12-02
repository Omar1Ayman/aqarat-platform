"""اختبارات المرحلة 8: معالجة مراجعة الكود الخارجية.

كل اختبار هنا يقابل بنداً تحققنا منه في المراجعة ثم أصلحناه؛ يمنع رجوع العطل.
"""
import datetime
import hashlib
import hmac
import json
import tempfile

from django.contrib.admin.sites import AdminSite
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.cache import cache
from django.test import Client, RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from core.tests_phase5 import make_world
from crm.models import Lead
from properties.models import Project, Unit, UnitStatusHistory


def _sign(body, secret=b"test-app-secret"):
    return "sha256=" + hmac.new(secret, body, hashlib.sha256).hexdigest()


class MobileMenuTests(TestCase):
    """زر القائمة كان onclick inline يحجبه CSP — الآن معالج خارجي."""

    def setUp(self):
        make_world()

    def test_nav_toggle_has_no_inline_handler(self):
        response = self.client.get(reverse("core:home"))
        self.assertContains(response, 'id="nav-toggle"')
        content = response.content.decode()
        self.assertNotIn("onclick", content)


class AttributionTests(TestCase):
    """UTM ومعرّفات النقر كانت تضيع لأن النماذج تُرسل لروابط بلا معلمات."""

    def setUp(self):
        cache.clear()
        _, self.project, self.unit, _, _ = make_world()

    def test_utm_and_click_ids_reach_lead_from_session(self):
        self.client.get(self.project.get_absolute_url() +
                        "?utm_source=google&utm_medium=cpc&utm_campaign=launch"
                        "&gclid=g-1&fbclid=f-1&ttclid=t-1")
        self.client.post(reverse("crm:book", args=[self.project.slug]),
                         {"consent": "on", "name": "عميل إعلان", "phone": "0559990001"})
        lead = Lead.objects.get(phone="0559990001")
        self.assertEqual(
            (lead.utm_source, lead.utm_medium, lead.utm_campaign,
             lead.gclid, lead.fbclid, lead.ttclid),
            ("google", "cpc", "launch", "g-1", "f-1", "t-1"))

    def test_query_params_on_post_still_work(self):
        self.client.post(reverse("crm:book", args=[self.project.slug]) + "?utm_source=sn",
                         {"consent": "on", "name": "مباشر", "phone": "0559990002"})
        self.assertEqual(Lead.objects.get(phone="0559990002").utm_source, "sn")


class RateLimitIpTests(TestCase):
    """المعدل كان يصدّق X-Forwarded-For القابل للتزوير؛ الآن X-Real-IP."""

    def setUp(self):
        cache.clear()
        make_world()

    def test_rotating_xff_still_blocked(self):
        last = None
        for i in range(22):
            last = self.client.post(reverse("core:contact"),
                                    {"consent": "on", "name": f"م{i}", "phone": f"0501000{i:03d}"},
                                    HTTP_X_FORWARDED_FOR=f"9.9.9.{i}",
                                    HTTP_X_REAL_IP="203.0.113.7")
        self.assertEqual(last.status_code, 429)

    def test_distinct_real_ips_not_blocked_together(self):
        cache.clear()
        codes = set()
        for i in range(3):
            codes.add(self.client.post(reverse("core:contact"),
                                       {"consent": "on", "name": "زائر", "phone": "0501000099"},
                                       HTTP_X_REAL_IP=f"198.51.100.{i}").status_code)
        self.assertNotIn(429, codes)


@override_settings(WA_VERIFY_TOKEN="v", WA_APP_SECRET="test-app-secret")
class WebhookSecurityTests(TestCase):
    """الويب هوك كان يقبل POST بلا توقيع Meta، وبلا حماية من إعادة التسليم."""

    def _payload(self, msg_id="wamid.phase8-1", phone="966555123123"):
        return {"entry": [{"changes": [{"value": {
            "contacts": [{"wa_id": phone, "profile": {"name": "زائر واتساب"}}],
            "messages": [{"id": msg_id, "from": phone, "type": "text",
                          "text": {"body": "أبحث عن شقة"}}],
        }}]}]}

    def test_unsigned_post_rejected(self):
        response = self.client.post(reverse("wa_webhook"), self._payload(),
                                    content_type="application/json")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Lead.objects.count(), 0)

    def test_wrong_signature_rejected(self):
        body = json.dumps(self._payload()).encode()
        response = self.client.post(reverse("wa_webhook"), body,
                                    content_type="application/json",
                                    HTTP_X_HUB_SIGNATURE_256=_sign(body, b"wrong"))
        self.assertEqual(response.status_code, 403)

    def test_valid_signature_creates_lead_once(self):
        body = json.dumps(self._payload()).encode()
        for _ in range(2):  # إعادة تسليم Meta للرسالة نفسها
            response = self.client.post(reverse("wa_webhook"), body,
                                        content_type="application/json",
                                        HTTP_X_HUB_SIGNATURE_256=_sign(body))
            self.assertEqual(response.status_code, 200)
        self.assertEqual(Lead.objects.filter(phone="966555123123").count(), 1)

    @override_settings(WA_APP_SECRET="")
    def test_post_rejected_without_app_secret_configured(self):
        body = json.dumps(self._payload()).encode()
        response = self.client.post(reverse("wa_webhook"), body,
                                    content_type="application/json",
                                    HTTP_X_HUB_SIGNATURE_256=_sign(body))
        self.assertEqual(response.status_code, 403)


class MfaRedirectTests(TestCase):
    """كان ?next= يسمح بتحويل مفتوح لأي موقع خارجي."""

    def test_external_next_redirects_home(self):
        user = get_user_model().objects.create_user("mfa-staff", password="p", is_staff=True)
        client = Client()
        client.force_login(user)
        response = client.get("/mfa/?next=https://evil.example.com/")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], "/")

    def test_internal_next_allowed(self):
        user = get_user_model().objects.create_user("mfa-staff2", password="p", is_staff=True)
        client = Client()
        client.force_login(user)
        response = client.get("/mfa/?next=/dashboard/")
        self.assertEqual(response["Location"], "/dashboard/")


class CalculatorRobustnessTests(TestCase):
    """الحاسبة كانت ترمي 500 مع الكسور، وجدول السداد بلا سقف."""

    def test_decimal_price_and_years_ok(self):
        response = self.client.get(reverse("calculators"),
                                   {"m_price": "485000.5", "m_down": "20",
                                    "m_rate": "5", "m_years": "25.5"})
        self.assertEqual(response.status_code, 200)

    def test_junk_input_no_500(self):
        for junk in ("abc", "-5", "1e99", "", "999999999999999999999"):
            response = self.client.get(reverse("calculators"),
                                       {"m_price": junk, "m_down": junk,
                                        "m_rate": junk, "m_years": junk})
            self.assertEqual(response.status_code, 200, junk)

    def test_schedule_capped(self):
        response = self.client.get(reverse("calculators"),
                                   {"m_price": "485000", "m_down": "20",
                                    "m_rate": "5", "m_years": "2000", "schedule": "1"})
        self.assertEqual(response.status_code, 200)
        self.assertLess(response.content.count(b"<tr"), 700)

    def test_reasonable_schedule_renders(self):
        response = self.client.get(reverse("calculators"),
                                   {"m_price": "485000", "m_down": "20",
                                    "m_rate": "5", "m_years": "5", "schedule": "1"})
        self.assertEqual(response.status_code, 200)
        self.assertGreater(response.content.count(b"<tr"), 50)


class DashboardScopingTests(TestCase):
    """الداشبورد كان يعرض كل العملاء لأي staff؛ الآن كل مندوب يرى عملاءه."""

    def setUp(self):
        _, self.project, _, _, _ = make_world()
        self.agent_group, _ = Group.objects.get_or_create(name="مندوب مبيعات")
        self.manager_group, _ = Group.objects.get_or_create(name="مدير مبيعات")
        User = get_user_model()
        self.a1 = User.objects.create_user("da1", is_staff=True)
        self.a2 = User.objects.create_user("da2", is_staff=True)
        self.a1.groups.add(self.agent_group)
        self.a2.groups.add(self.agent_group)
        self.mgr = User.objects.create_user("mgr", is_staff=True)
        self.mgr.groups.add(self.manager_group)
        Lead.objects.create(name="عميل الأول", phone="0500000001", assigned_to=self.a1)
        Lead.objects.create(name="عميل الثاني", phone="0500000002", assigned_to=self.a2)

    def test_agent_sees_only_own_leads(self):
        self.client.force_login(self.a1)
        response = self.client.get(reverse("dashboard:index"))
        self.assertContains(response, "عميل الأول")
        self.assertNotContains(response, "عميل الثاني")

    def test_manager_sees_all(self):
        self.client.force_login(self.mgr)
        response = self.client.get(reverse("dashboard:index"))
        self.assertContains(response, "عميل الأول")
        self.assertContains(response, "عميل الثاني")

    def test_staff_without_sales_group_forbidden(self):
        outsider = get_user_model().objects.create_user("outsider", is_staff=True)
        self.client.force_login(outsider)
        self.assertEqual(self.client.get(reverse("dashboard:index")).status_code, 403)

    def test_lead_admin_queryset_scoped(self):
        from crm.admin import LeadAdmin

        request = RequestFactory().get("/admin/crm/lead/")
        request.user = self.a1
        qs = LeadAdmin(Lead, AdminSite()).get_queryset(request)
        self.assertEqual([l.name for l in qs], ["عميل الأول"])


class UnitStatusAuditTests(TestCase):
    """تغيير حالة الوحدة من الأدمن كان يتخطى سجل التدقيق."""

    def setUp(self):
        _, self.project, self.unit, _, _ = make_world()
        self.admin_user = get_user_model().objects.create_superuser("rooty")

    def test_status_not_list_editable(self):
        from properties.admin import UnitAdmin

        self.assertNotIn("status", UnitAdmin(Unit, AdminSite()).list_editable)

    def test_admin_form_status_change_is_audited(self):
        from properties.admin import UnitAdmin

        ma = UnitAdmin(Unit, AdminSite())
        request = RequestFactory().post(f"/admin/properties/unit/{self.unit.pk}/change/")
        request.user = self.admin_user
        request.session = {}
        request._messages = __import__("django.contrib.messages.storage.fallback",
                                       fromlist=["FallbackStorage"]).FallbackStorage(request)
        form_class = ma.get_form(request, self.unit)
        data = {f.name: getattr(self.unit, f.name) for f in Unit._meta.fields
                if f.name not in ("id",) and getattr(self.unit, f.name) is not None}
        data["project"] = self.project.pk
        data["status"] = Unit.Status.RESERVED
        form = form_class(data=data, instance=self.unit)
        self.assertTrue(form.is_valid(), form.errors)
        ma.save_model(request, self.unit, form, change=True)
        self.unit.refresh_from_db()
        self.assertEqual(self.unit.status, Unit.Status.RESERVED)
        history = UnitStatusHistory.objects.get(unit=self.unit)
        self.assertEqual(history.new_status, Unit.Status.RESERVED)
        self.assertEqual(history.changed_by, self.admin_user)


class PresentationFixTests(TestCase):
    """فواصل الآلاف، أعمدة الفوتر، og:image والأيقونة."""

    def setUp(self):
        _, self.project, self.unit, _, _ = make_world()

    def test_prices_have_thousands_separator(self):
        response = self.client.get(self.project.get_absolute_url())
        self.assertContains(response, "500,000")

    def test_footer_hides_empty_social_column(self):
        response = self.client.get(reverse("core:home"))
        self.assertNotContains(response, "تابعنا")

    def test_og_image_and_favicon_present(self):
        response = self.client.get(reverse("core:home"))
        self.assertContains(response, 'property="og:image"')
        self.assertContains(response, 'rel="icon"')


class LicenceComplianceTests(TestCase):
    """لا نشر بلا رقم ترخيص، وإخفاء تلقائي عند انتهائه."""

    def setUp(self):
        self.district, self.project, self.unit, _, _ = make_world()

    def test_publish_without_licence_rejected(self):
        p = Project(name="بلا ترخيص", slug="no-lic", district=self.district,
                    rega_licence="", wafi_licence="", is_published=True)
        from django.core.exceptions import ValidationError
        with self.assertRaises(ValidationError):
            p.full_clean()

    def test_expired_licence_project_hidden(self):
        self.project.licence_expiry = timezone.localdate() - datetime.timedelta(days=1)
        self.project.save()
        self.assertEqual(self.client.get(self.project.get_absolute_url()).status_code, 404)
        response = self.client.get(reverse("properties:list"))
        self.assertNotContains(response, self.project.name)

    def test_valid_project_still_visible(self):
        self.assertEqual(self.client.get(self.project.get_absolute_url()).status_code, 200)


class PrivacyAndConsentTests(TestCase):
    """صفحة خصوصية، موافقة إجبارية على النماذج، ومسار طلبات أصحاب البيانات."""

    def setUp(self):
        cache.clear()
        _, self.project, _, _, _ = make_world()

    def test_privacy_page_renders(self):
        self.assertEqual(self.client.get(reverse("core:privacy")).status_code, 200)

    def test_booking_requires_consent(self):
        self.client.post(reverse("crm:book", args=[self.project.slug]),
                         {"name": "بلا موافقة", "phone": "0551234000"})
        self.assertFalse(Lead.objects.filter(phone="0551234000").exists())

    def test_consent_timestamp_stored(self):
        self.client.post(reverse("crm:book", args=[self.project.slug]),
                         {"consent": "on", "name": "موافق", "phone": "0551234001"})
        self.assertIsNotNone(Lead.objects.get(phone="0551234001").consent_at)

    def test_privacy_request_creates_record(self):
        from core.models import PrivacyRequest

        response = self.client.post(reverse("core:privacy_request"), {
            "kind": "export", "name": "صاحب بيانات", "phone": "0551234002", "details": "",
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(PrivacyRequest.objects.filter(phone="0551234002").exists())


class LeadNotificationTests(TestCase):
    """لم يصل أي إشعار للمندوب عند عميل جديد؛ الآن بريد فوري."""

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_agent_notified_by_email(self):
        from django.core import mail

        _, self.project, self.unit, _, agent = make_world()
        agent.email = "agent@example.com"
        agent.save()
        self.client.post(reverse("crm:book", args=[self.project.slug]),
                         {"consent": "on", "name": "عميل مهم", "phone": "0557778889"})
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["agent@example.com"])
        self.assertIn("عميل مهم", mail.outbox[0].body)


class ImageOptimizationTests(TestCase):
    """الصور كانت تُخدَّم أصلية حتى 5MB؛ الآن نسخة WebP مضغوطة."""

    def test_webp_variant_generated_on_save(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image as PILImage
        import io

        from properties.models import ProjectImage

        _, self.project, _, _, _ = make_world()
        buf = io.BytesIO()
        PILImage.new("RGB", (2400, 1200), "#0d2440").save(buf, "PNG")
        with tempfile.TemporaryDirectory() as tmp, override_settings(MEDIA_ROOT=tmp):
            img = ProjectImage.objects.create(
                project=self.project,
                image=SimpleUploadedFile("shot.png", buf.getvalue(), content_type="image/png"))
            stored = img.image.storage
            from core.images import webp_name
            self.assertTrue(stored.exists(webp_name(img.image.name)))
