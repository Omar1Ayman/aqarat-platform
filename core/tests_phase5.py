"""اختبارات المرحلة الخامسة: الميزات السبع + مراجعة OWASP الأمنية."""
import datetime
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from core.embeds import validate_map_embed_url, validate_tour_embed_url
from crm.models import Appointment, Lead, WhatsAppSession
from crm.whatsapp_bot import handle_incoming
from properties.models import District, MediaTour, PaymentPlan, Project, Unit


def make_world():
    district = District.objects.create(name="حي التجربة (تجريبي)", slug="test-district")
    project = Project.objects.create(
        name="مشروع الاختبار (تجريبي)", slug="test-project", district=district,
        status=Project.Status.UNDER_CONSTRUCTION, completion_percent=50,
        latitude=21.543333, longitude=39.172778,
        rega_licence="DEMO-REGA-000", wafi_licence="DEMO-WAFI-000",
    )
    unit = Unit.objects.create(project=project, unit_number="T-1", area_sqm=120,
                               price=500000, status=Unit.Status.AVAILABLE)
    plan = PaymentPlan.objects.create(name="خطة اختبار (تجريبي)", project=project,
                                      down_payment_percent=20, months=24)
    agent = get_user_model().objects.create_user(username="agent1", password="x",
                                                 is_staff=True)
    from django.contrib.auth.models import Group
    agent.groups.add(Group.objects.get_or_create(name="مندوب مبيعات")[0])
    return district, project, unit, plan, agent


class EmbedAllowListTests(TestCase):
    def test_tour_accepts_known_hosts(self):
        for url in ("https://www.youtube.com/embed/abc", "https://www.youtube-nocookie.com/embed/abc",
                    "https://player.vimeo.com/video/1", "https://my.matterport.com/show/?m=x",
                    "https://kuula.co/share/abc"):
            validate_tour_embed_url(url)  # لا يرمي

    def test_tour_rejects_unknown_host_and_http(self):
        for url in ("https://evil.example.com/embed", "http://www.youtube.com/embed/abc",
                    "javascript:alert(1)", "ftp://kuula.co/x", ""):
            with self.assertRaises(ValidationError):
                validate_tour_embed_url(url)

    def test_tour_model_clean_enforces_allowlist(self):
        _, project, unit, _, _ = make_world()
        tour = MediaTour(project=project, title="x", embed_url="https://evil.example.com/x")
        with self.assertRaises(ValidationError):
            tour.full_clean()
        tour.embed_url = "https://www.youtube.com/embed/abc"
        tour.full_clean()

    def test_tour_unit_must_match_project(self):
        district, project, unit, _, _ = make_world()
        other = Project.objects.create(name="آخر (تجريبي)", slug="other", district=district)
        tour = MediaTour(project=other, unit=unit, title="x",
                         embed_url="https://www.youtube.com/embed/abc")
        with self.assertRaises(ValidationError):
            tour.full_clean()

    def test_map_embed_validator(self):
        validate_map_embed_url("https://www.google.com/maps/embed?pb=x")
        for bad in ("https://maps.evil.com/x", "http://www.google.com/maps", ""):
            with self.assertRaises(ValidationError):
                validate_map_embed_url(bad)


class DetailPageFeatureTests(TestCase):
    def setUp(self):
        _, self.project, self.unit, self.plan, _ = make_world()

    def test_visit_guidance_is_shown_with_booking_form(self):
        response = self.client.get(self.project.get_absolute_url())
        self.assertContains(response, 'id="project-visit-title"')
        self.assertContains(response, 'id="project-booking-title"')
        self.assertContains(response, 'name="preferred_date"')
        self.assertContains(response, 'name="preferred_slot"')

    def test_licence_block_shown_when_filled(self):
        response = self.client.get(self.project.get_absolute_url())
        self.assertContains(response, "DEMO-REGA-000")
        self.assertContains(response, "DEMO-WAFI-000")

    def test_licence_block_hidden_when_empty(self):
        self.project.rega_licence = ""
        self.project.wafi_licence = ""
        self.project.save()
        response = self.client.get(self.project.get_absolute_url())
        self.assertNotContains(response, "تراخيص المشروع")

    def test_map_shown_with_coordinates(self):
        response = self.client.get(self.project.get_absolute_url())
        self.assertContains(response, 'id="project-map"')
        self.assertContains(response, "leaflet")

    def test_map_hidden_without_coordinates(self):
        self.project.latitude = None
        self.project.longitude = None
        self.project.save()
        response = self.client.get(self.project.get_absolute_url())
        self.assertNotContains(response, 'id="project-map"')

    def test_tours_section_renders(self):
        MediaTour.objects.create(project=self.project, title="جولة تجريبية",
                                 embed_url="https://www.youtube-nocookie.com/embed/abc")
        response = self.client.get(self.project.get_absolute_url())
        self.assertContains(response, "جولة تجريبية")
        self.assertContains(response, "youtube-nocookie")

    def test_timeline_renders_updates(self):
        from cms.models import ConstructionUpdate
        ConstructionUpdate.objects.create(project=self.project, title="تحديث تجريبي",
                                          percent=55, date=datetime.date.today())
        response = self.client.get(self.project.get_absolute_url())
        self.assertContains(response, "timeline")
        self.assertContains(response, "تحديث تجريبي")


class QuotePdfTests(TestCase):
    def setUp(self):
        _, self.project, self.unit, self.plan, _ = make_world()

    def test_quote_form_renders(self):
        response = self.client.get(reverse("unit_quote", args=[self.unit.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "عرض سعر")

    def test_quote_pdf_generated_and_lead_created(self):
        response = self.client.post(reverse("unit_quote", args=[self.unit.pk]), {
            "consent": "on", "name": "عميل اختبار", "phone": "0551112233", "plan": self.plan.pk, "website": "",
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertIn("attachment", response["Content-Disposition"])
        content = b"".join(response.streaming_content) if response.streaming else response.content
        self.assertTrue(content.startswith(b"%PDF"))
        lead = Lead.objects.get(phone="0551112233")
        self.assertEqual(lead.source, Lead.Source.QUOTE)
        self.assertEqual(lead.unit, self.unit)

    def test_quote_missing_fields_rejected(self):
        response = self.client.post(reverse("unit_quote", args=[self.unit.pk]), {"consent": "on", "name": "", "website": ""})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(Lead.objects.count(), 0)

    def test_quote_sold_unit_404(self):
        self.unit.status = Unit.Status.SOLD
        self.unit.save()
        response = self.client.get(reverse("unit_quote", args=[self.unit.pk]))
        self.assertEqual(response.status_code, 404)


class SlotsAndBookingTests(TestCase):
    def setUp(self):
        _, self.project, self.unit, _, self.agent = make_world()
        self.tomorrow = timezone.localdate() + datetime.timedelta(days=1)

    def _book_appointment(self, hour):
        lead = Lead.objects.create(name="عميل موعد", phone="0559998888",
                                   source=Lead.Source.BOOKING, assigned_to=self.agent)
        return Appointment.objects.create(
            lead=lead, project=self.project,
            scheduled_at=timezone.make_aware(
                datetime.datetime.combine(self.tomorrow, datetime.time(hour))),
        )

    def test_slots_api_returns_free_hours(self):
        response = self.client.get(reverse("crm:slots_api"),
                                   {"project": self.project.slug, "date": self.tomorrow.isoformat()})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("10:00", data["slots"])
        self.assertIn("18:00", data["slots"])

    def test_slots_api_respects_agent_conflict(self):
        self._book_appointment(14)
        response = self.client.get(reverse("crm:slots_api"),
                                   {"project": self.project.slug, "date": self.tomorrow.isoformat()})
        slots = response.json()["slots"]
        for blocked in ("13:00", "14:00", "15:00"):
            self.assertNotIn(blocked, slots)
        self.assertIn("16:00", slots)

    def test_slots_api_invalid_date_returns_empty(self):
        response = self.client.get(reverse("crm:slots_api"), {"project": "x", "date": "not-a-date"})
        self.assertEqual(response.json()["slots"], [])
        response = self.client.get(reverse("crm:slots_api"),
                                   {"project": self.project.slug, "date": "2020-01-01"})
        self.assertEqual(response.json()["slots"], [])

    def test_booking_with_slot_creates_appointment(self):
        response = self.client.post(reverse("crm:book", args=[self.project.slug]), {
            "consent": "on", "name": "حاجز تجريبي", "phone": "0551234567", "email": "", "unit": "",
            "message": "", "website": "",
            "preferred_date": self.tomorrow.isoformat(), "preferred_slot": "16:00",
        })
        self.assertEqual(response.status_code, 302)
        lead = Lead.objects.get(phone="0551234567")
        appointment = lead.appointments.get()
        self.assertEqual(timezone.localtime(appointment.scheduled_at).hour, 16)

    def test_booking_taken_slot_rejected(self):
        self._book_appointment(16)
        response = self.client.post(reverse("crm:book", args=[self.project.slug]), {
            "consent": "on", "name": "حاجز ثانٍ", "phone": "0557654321", "email": "", "unit": "",
            "message": "", "website": "",
            "preferred_date": self.tomorrow.isoformat(), "preferred_slot": "16:00",
        })
        self.assertEqual(response.status_code, 200)  # يعيد النموذج بخطأ
        self.assertFalse(Lead.objects.filter(phone="0557654321").exists())


class WhatsAppBotTests(TestCase):
    def setUp(self):
        _, self.project, self.unit, _, _ = make_world()

    def test_full_flow_to_booking(self):
        phone = "966500000001"
        replies = handle_incoming(phone, "عميل بوت", "مرحبا")
        self.assertIn("ميزانيتك", replies[0])
        replies = handle_incoming(phone, "", "600000")
        self.assertIn("أي حي", replies[0])
        replies = handle_incoming(phone, "", "حي التجربة")
        self.assertIn("T-1", replies[0])
        replies = handle_incoming(phone, "", "احجز T-1")
        self.assertIn("تم استلام", replies[0])
        lead = Lead.objects.get(phone=phone)
        self.assertEqual(lead.unit, self.unit)

    def test_budget_not_understood_asks_again(self):
        phone = "966500000002"
        handle_incoming(phone, "", "مرحبا")
        replies = handle_incoming(phone, "", "مبلغ كبير جداً")
        self.assertIn("لم أفهم", replies[0])

    def test_human_handoff_creates_lead(self):
        phone = "966500000003"
        replies = handle_incoming(phone, "", "أبغى أكلم مندوب")
        self.assertIn("تحويل", replies[0])
        lead = Lead.objects.get(phone=phone)
        self.assertIn("مندوب", lead.message)

    def test_no_matching_units_registers_interest(self):
        phone = "966500000004"
        handle_incoming(phone, "", "مرحبا")
        handle_incoming(phone, "", "10000")  # أقل من أي سعر
        replies = handle_incoming(phone, "", "حي التجربة")
        self.assertIn("لا توجد", replies[0])
        lead = Lead.objects.get(phone=phone)
        self.assertEqual(lead.budget_max, 10000)

    @override_settings(WA_VERIFY_TOKEN="v", WA_ACCESS_TOKEN="token", WA_PHONE_NUMBER_ID="123",
                       WA_APP_SECRET="test-app-secret")
    def test_webhook_runs_bot_and_sends_replies(self):
        import hashlib
        import hmac
        import json as _json

        payload = {"entry": [{"changes": [{"value": {
            "contacts": [{"wa_id": "966500000005", "profile": {"name": "عميل"}}],
            "messages": [{"from": "966500000005", "type": "text", "text": {"body": "مرحبا"}}],
        }}]}]}
        body = _json.dumps(payload).encode()
        signature = "sha256=" + hmac.new(b"test-app-secret", body, hashlib.sha256).hexdigest()
        with patch("crm.services.send_whatsapp_text", return_value=True) as sender:
            response = self.client.post(reverse("wa_webhook"), body,
                                        content_type="application/json",
                                        HTTP_X_HUB_SIGNATURE_256=signature)
        self.assertEqual(response.status_code, 200)
        sender.assert_called_once()
        self.assertIn("ميزانيتك", sender.call_args[0][1])
        self.assertTrue(WhatsAppSession.objects.filter(phone="966500000005").exists())


class SecurityReviewTests(TestCase):
    """مراجعة OWASP Top 10: كل بند مؤتمت هنا ما أمكن."""

    def setUp(self):
        _, self.project, self.unit, _, self.agent = make_world()

    def test_csrf_enforced_on_public_forms(self):
        client = Client(enforce_csrf_checks=True)
        response = client.post(reverse("crm:book", args=[self.project.slug]), {
            "name": "x", "phone": "0550000000", "website": "",
        })
        self.assertEqual(response.status_code, 403)

    def test_security_headers_present(self):
        response = self.client.get(self.project.get_absolute_url())
        csp = response.headers.get("Content-Security-Policy", "")
        self.assertIn("default-src 'self'", csp)
        self.assertIn("object-src 'none'", csp)
        self.assertIn("frame-src", csp)
        self.assertIn("youtube", csp)
        self.assertIn("frame-ancestors 'none'", csp)
        self.assertEqual(response.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(response.headers.get("X-Frame-Options"), "DENY")
        self.assertIn("geolocation=()", response.headers.get("Permissions-Policy", ""))

    def test_xss_escaped_in_templates(self):
        self.project.name = "<script>alert(1)</script>"
        self.project.save()
        response = self.client.get(self.project.get_absolute_url())
        self.assertNotContains(response, "<script>alert(1)</script>")
        self.assertContains(response, "&lt;script&gt;")

    def test_dashboard_idor_anonymous_and_nonstaff(self):
        response = self.client.get(reverse("dashboard:index"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response["Location"])
        plain = get_user_model().objects.create_user(username="plain", password="x")
        self.client.force_login(plain)
        response = self.client.get(reverse("dashboard:index"))
        # حساب بلا عضوية فريق مبيعات: ممنوع صراحة (403) ولو كان لديه حساب فقط
        self.assertEqual(response.status_code, 403)

    def test_login_rate_limited(self):
        for _ in range(10):
            self.client.post(reverse("login"), {"username": "x", "password": "y"})
        response = self.client.post(reverse("login"), {"username": "x", "password": "y"})
        self.assertEqual(response.status_code, 429)

    def test_session_cookie_settings(self):
        self.assertTrue(settings.SESSION_COOKIE_HTTPONLY)
        self.assertEqual(settings.SESSION_COOKIE_SAMESITE, "Lax")
        self.assertEqual(settings.CSRF_COOKIE_SAMESITE, "Lax")
        self.assertEqual(settings.X_FRAME_OPTIONS, "DENY")

    def test_admin_url_registered(self):
        response = self.client.get(reverse("admin:index"))
        self.assertEqual(response.status_code, 302)  # يحول لصفحة الدخول
        self.assertTrue(settings.ADMIN_URL.endswith("/"))

    def test_sql_injection_attempt_handled_by_orm(self):
        response = self.client.get(reverse("finder"), {"q": "'; DROP TABLE properties_unit;--"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(Unit.objects.exists())

    def test_slots_api_leaks_no_customer_data(self):
        self._ = None
        lead = Lead.objects.create(name="سري", phone="0556667777", assigned_to=self.agent)
        Appointment.objects.create(
            lead=lead, project=self.project,
            scheduled_at=timezone.make_aware(datetime.datetime.combine(
                timezone.localdate() + datetime.timedelta(days=1), datetime.time(12))),
        )
        response = self.client.get(reverse("crm:slots_api"), {
            "project": self.project.slug,
            "date": (timezone.localdate() + datetime.timedelta(days=1)).isoformat(),
        })
        body = response.content.decode()
        self.assertNotIn("سري", body)
        self.assertNotIn("0556667777", body)

    def test_upload_validator_still_rejects_bad_files(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from core.validators import validate_image_file
        bad = SimpleUploadedFile("shell.php", b"<?php echo 1; ?>", content_type="image/jpeg")
        with self.assertRaises(ValidationError):
            validate_image_file(bad)
        fake = SimpleUploadedFile("fake.jpg", b"not an image", content_type="image/jpeg")
        with self.assertRaises(ValidationError):
            validate_image_file(fake)

    def test_quote_rate_limited(self):
        for _ in range(10):
            self.client.post(reverse("unit_quote", args=[self.unit.pk]),
                             {"consent": "on", "name": "x", "phone": "0550", "website": ""})
        response = self.client.post(reverse("unit_quote", args=[self.unit.pk]),
                                    {"consent": "on", "name": "x", "phone": "0550", "website": ""})
        self.assertEqual(response.status_code, 429)
