"""المرحلة 17: صفحة المشروع والوحدة، سعر المتر، وحرارة العميل (ساخن/دافئ/بارد)."""
import datetime

from django.urls import reverse
from django.utils import timezone

from core.tests_phase10 import StaffBase
from crm.models import Lead
from properties.models import Unit


class UnitPriceTests(StaffBase):
    def setUp(self):
        super().setUp()
        self.unit = Unit.objects.filter(project=self.project).first()
        if self.unit is None:
            self.unit = Unit.objects.create(project=self.project, unit_number="T-1", area_sqm=100, price=500000)

    def test_price_per_sqm_rounds_and_handles_zero_area(self):
        u = Unit(area_sqm=120, price=600000)
        self.assertEqual(u.price_per_sqm, 5000)
        self.assertIsNone(Unit(area_sqm=0, price=1).price_per_sqm)

    def test_project_page_shows_cards_with_price_per_sqm_and_unit_link(self):
        r = self.client.get(self.project.get_absolute_url())
        self.assertContains(r, "data-unit-card")
        self.assertContains(r, "ر.س / م²")
        self.assertContains(r, reverse("unit_detail", args=[self.unit.pk]))

    def test_unit_detail_page_renders_and_prefills_booking(self):
        self.unit.status = Unit.Status.AVAILABLE
        self.unit.save()
        r = self.client.get(reverse("unit_detail", args=[self.unit.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "ر.س / م²")
        self.assertEqual(r.context["booking_form"].initial.get("unit"), self.unit.pk)

    def test_unit_of_unpublished_project_is_404(self):
        self.project.is_published = False
        self.project.save()
        r = self.client.get(reverse("unit_detail", args=[self.unit.pk]))
        self.assertEqual(r.status_code, 404)

    def test_project_page_unit_query_preselects_only_available_units(self):
        self.unit.status = Unit.Status.SOLD
        self.unit.save()
        r = self.client.get(self.project.get_absolute_url(), {"unit": self.unit.pk})
        self.assertEqual(r.context["booking_form"].initial, {})


class LeadTemperatureTests(StaffBase):
    def _lead(self, **kw):
        kw.setdefault("name", "ح"); kw.setdefault("phone", "0552000000")
        return Lead.objects.create(**kw)

    def test_closed_leads_have_no_temperature(self):
        self.assertIsNone(self._lead(status="won").temperature)
        self.assertIsNone(self._lead(status="lost").temperature)

    def test_booking_with_budget_and_unit_is_hot(self):
        unit = Unit.objects.create(project=self.project, unit_number="H-1", area_sqm=100, price=500000)
        lead = self._lead(source="booking", status="viewing", unit=unit, budget_max=600000)
        self.assertEqual(lead.temperature, "hot")
        self.assertIn("طلب حجز معاينة بنفسه", lead.temperature_why)

    def test_fresh_plain_contact_is_cold_and_stale_open_lead_cools_down(self):
        self.assertEqual(self._lead(source="contact").temperature, "cold")
        lead = self._lead(source="booking", status="qualified")
        Lead.objects.filter(pk=lead.pk).update(updated_at=timezone.now() - datetime.timedelta(days=30))
        lead.refresh_from_db()
        self.assertEqual(lead.temperature, "cold")
        self.assertIn("3 أسابيع", lead.temperature_why)

    def test_leads_page_shows_badge_and_filters_by_temperature(self):
        hot = self._lead(name="ساخن جداً", source="booking", status="negotiation", budget_max=1)
        cold = self._lead(name="بارد جداً", source="contact")
        self.client.force_login(self.mgr)
        r = self.client.get(reverse("dashboard:leads"))
        self.assertContains(r, "badge-temp-hot")
        r = self.client.get(reverse("dashboard:leads"), {"temp": "hot"})
        self.assertContains(r, "ساخن جداً"); self.assertNotContains(r, "بارد جداً")
        r = self.client.get(reverse("dashboard:leads"), {"temp": "hot", "view": "board"})
        self.assertEqual(r.status_code, 200)

    def test_lead_detail_shows_reasons(self):
        lead = self._lead(source="whatsapp", status="qualified", budget_max=900000, assigned_to=self.a1)
        self.client.force_login(self.a1)
        r = self.client.get(reverse("dashboard:lead_detail", args=[lead.pk]))
        self.assertContains(r, "temp-why")
        self.assertContains(r, "ذكر ميزانيته")
