"""المرحلة 19: تنبيهات الوحدات المناسبة للمندوب (بلا إرسال تلقائي)."""
import datetime
from urllib.parse import unquote

from django.core import mail
from django.urls import reverse
from django.utils import timezone

from core.tests_phase10 import StaffBase
from crm import matching
from crm.models import Activity, Lead
from properties.models import District, Project, Unit
from properties.services import change_unit_status


class MatchBase(StaffBase):
    def setUp(self):
        super().setUp()
        self.ref = Unit.objects.create(project=self.project, unit_number="R1", unit_type="apartment", bedrooms=3,
                                       area_sqm=150, price=800000, status="sold")
        self.lead = Lead.objects.create(name="سارة الأحمد", phone="0551234567", assigned_to=self.a1,
                                        project=self.project, unit=self.ref, budget_max=900000,
                                        consent_at=timezone.now(), source="booking")
        self.good = Unit.objects.create(project=self.project, unit_number="G1", unit_type="apartment", bedrooms=3,
                                        area_sqm=155, price=850000, status="available")

    def matches(self, lead=None):
        return matching.match_for_lead(lead or self.lead, matching.available_units())


class MatchingRules(MatchBase):
    def test_matches_budget_type_beds(self):
        Unit.objects.create(project=self.project, unit_number="X-pricey", bedrooms=3, area_sqm=150, price=950000)
        Unit.objects.create(project=self.project, unit_number="X-villa", unit_type="villa", bedrooms=3, area_sqm=150, price=700000)
        Unit.objects.create(project=self.project, unit_number="X-beds", bedrooms=5, area_sqm=150, price=700000)
        Unit.objects.create(project=self.project, unit_number="X-sold", bedrooms=3, area_sqm=150, price=700000, status="sold")
        got = [m["unit"].unit_number for m in self.matches()]
        self.assertEqual(got, ["G1"])

    def test_unpublished_project_and_own_unit_excluded(self):
        p2 = Project.objects.create(name="مخفي", slug="hid", district=self.project.district, is_published=False)
        Unit.objects.create(project=p2, unit_number="H1", bedrooms=3, area_sqm=150, price=700000)
        self.ref.status = "available"; self.ref.save()
        self.assertEqual([m["unit"].unit_number for m in self.matches()], ["G1"])

    def test_closed_or_no_criteria_lead_gets_nothing(self):
        self.lead.status = "lost"; self.lead.save()
        self.assertEqual(self.matches(), [])
        bare = Lead.objects.create(name="بلا معايير", phone="0550000000", assigned_to=self.a1)
        self.assertEqual(self.matches(bare), [])

    def test_district_only_lead_matches_same_district(self):
        d2 = District.objects.create(name="حي آخر", slug="other-d")
        p2 = Project.objects.create(name="بعيد", slug="far", district=d2, is_published=True)
        Unit.objects.create(project=p2, unit_number="F1", bedrooms=3, area_sqm=150, price=700000)
        lead = Lead.objects.create(name="حي فقط", phone="0550000001", assigned_to=self.a1, project=self.project)
        got = [m["unit"].unit_number for m in self.matches(lead)]
        self.assertIn("G1", got); self.assertNotIn("F1", got)

    def test_new_flag_and_status_change_sets_listed_at(self):
        self.assertTrue(self.matches()[0]["is_new"])
        Unit.objects.filter(pk=self.good.pk).update(listed_at=timezone.now() - datetime.timedelta(days=30))
        self.assertFalse(self.matches()[0]["is_new"])
        u = Unit.objects.create(project=self.project, unit_number="RS", area_sqm=100, price=1, status="reserved")
        self.assertIsNotNone(u.listed_at)
        Unit.objects.filter(pk=u.pk).update(listed_at=timezone.now() - datetime.timedelta(days=30))
        change_unit_status(u.pk, "available")
        u.refresh_from_db()
        self.assertGreater(u.listed_at, timezone.now() - datetime.timedelta(minutes=1))

    def test_phone_normalization(self):
        self.assertEqual(matching.lead_wa_phone("0551234567"), "966551234567")
        self.assertEqual(matching.lead_wa_phone("+966 55 123 4567"), "966551234567")
        self.assertEqual(matching.lead_wa_phone("551234567"), "966551234567")


class MatchDashboard(MatchBase):
    def test_lead_page_shows_match_with_prefilled_wa_link(self):
        self.client.force_login(self.a1)
        r = self.client.get(reverse("dashboard:lead_detail", args=[self.lead.pk]))
        self.assertContains(r, "وحدات مناسبة"); self.assertContains(r, "G1")
        link = r.context["unit_matches"][0]["wa"]
        self.assertTrue(link.startswith("https://wa.me/966551234567?text="))
        text = unquote(link)
        self.assertIn("سارة", text); self.assertIn(reverse("unit_detail", args=[self.good.pk]), text)
        self.assertIn("850,000", text); self.assertIn("شقة", text)

    def test_no_consent_means_no_wa_link(self):
        Lead.objects.filter(pk=self.lead.pk).update(consent_at=None)
        self.client.force_login(self.a1)
        r = self.client.get(reverse("dashboard:lead_detail", args=[self.lead.pk]))
        self.assertEqual(r.context["unit_matches"][0]["wa"], "")
        self.assertContains(r, "لا توجد موافقة مسجلة")

    def test_nothing_is_sent_automatically(self):
        self.client.force_login(self.a1)
        self.client.get(reverse("dashboard:lead_detail", args=[self.lead.pk]))
        self.client.get(reverse("dashboard:index"))
        Unit.objects.create(project=self.project, unit_number="G2", bedrooms=3, area_sqm=150, price=800000)
        self.assertEqual(len(mail.outbox), 0)
        self.assertFalse(Activity.objects.filter(text__contains="[وحدة#").exists())

    def test_log_send_hides_unit_next_time(self):
        self.client.force_login(self.a1)
        r = self.client.post(reverse("dashboard:lead_unit_sent", args=[self.lead.pk]),
                             {"unit": self.good.pk, "channel": "whatsapp"}, headers={"x-requested-with": "fetch"})
        self.assertEqual(r.json(), {"ok": True})
        self.assertTrue(Activity.objects.filter(lead=self.lead, text__contains=f"[وحدة#{self.good.pk}]").exists())
        self.lead.refresh_from_db(); self.assertIsNotNone(self.lead.first_contact_at)
        r = self.client.get(reverse("dashboard:lead_detail", args=[self.lead.pk]))
        self.assertEqual(r.context["unit_matches"], [])

    def test_log_send_idor_and_bad_unit(self):
        self.client.force_login(self.a2)
        self.assertEqual(self.client.post(reverse("dashboard:lead_unit_sent", args=[self.lead.pk]), {"unit": self.good.pk}).status_code, 404)
        self.client.force_login(self.a1)
        self.assertEqual(self.client.post(reverse("dashboard:lead_unit_sent", args=[self.lead.pk]), {"unit": 99999}).status_code, 400)
        self.assertEqual(self.client.get(reverse("dashboard:lead_unit_sent", args=[self.lead.pk])).status_code, 405)

    def test_dashboard_alert_card_scoped_to_agent(self):
        self.client.force_login(self.a1)
        r = self.client.get(reverse("dashboard:index"))
        self.assertContains(r, "وحدات جديدة تناسب عملاءك")
        self.assertEqual(r.context["match_alerts_total"], 2)  # سارة + ليد أول (نفس الحي)
        self.assertContains(r, "سارة الأحمد")
        self.client.force_login(self.a2)
        r = self.client.get(reverse("dashboard:index"))
        self.assertEqual(r.context["match_alerts_total"], 0)
        self.assertNotContains(r, "سارة الأحمد")

    def test_old_unit_not_in_dashboard_alerts(self):
        Unit.objects.filter(pk=self.good.pk).update(listed_at=timezone.now() - datetime.timedelta(days=20))
        self.client.force_login(self.a1)
        self.assertEqual(self.client.get(reverse("dashboard:index")).context["match_alerts_total"], 0)

    def test_lead_page_query_count_bounded(self):
        for i in range(8):
            Unit.objects.create(project=self.project, unit_number=f"Q{i}", bedrooms=3, area_sqm=150, price=800000)
        self.client.force_login(self.a1)
        with self.assertNumQueries(self._count()):
            self.client.get(reverse("dashboard:lead_detail", args=[self.lead.pk]))

    def _count(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        with CaptureQueriesContext(connection) as c:
            self.client.get(reverse("dashboard:lead_detail", args=[self.lead.pk]))
        return len(c)
