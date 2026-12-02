"""اختبارات المرحلة 7: العروض المؤقتة، المفضلة، خريطة المشاريع، وحاسبات إضافية."""
import datetime
import json

from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from core.models import Offer
from properties.calc import amortization_schedule, rent_vs_own
from properties.models import District, Project, Unit


def _project(slug="p7-proj", published=True, coords=True, price=450000):
    district, _ = District.objects.get_or_create(
        slug="p7-dist", defaults={"name": "حي المرحلة 7", "name_en": "Phase 7 District"})
    return Project.objects.create(
        name="مشروع المرحلة 7", slug=slug, district=district, is_published=published,
        starting_price=price,
        latitude=21.543333 if coords else None,
        longitude=39.172778 if coords else None)


class OfferTests(TestCase):
    def test_live_offer_shows_on_home(self):
        _project()
        Offer.objects.create(title="عرض تجريبي", ends_at=timezone.now() + datetime.timedelta(days=3))
        html = Client().get(reverse("core:home")).content.decode()
        self.assertIn("offer-pill", html)
        self.assertIn("عرض تجريبي", html)
        self.assertIn("data-offer-ends", html)
        self.assertIn("js/offer_countdown.js", html)

    def test_expired_and_inactive_offers_hidden(self):
        Offer.objects.create(title="منتهي", ends_at=timezone.now() - datetime.timedelta(days=1))
        Offer.objects.create(title="غير مفعّل", is_active=False,
                             ends_at=timezone.now() + datetime.timedelta(days=1))
        html = Client().get(reverse("core:home")).content.decode()
        self.assertNotIn("offer-pill", html)
        self.assertNotIn("منتهي", html)
        self.assertNotIn("غير مفعّل", html)

    def test_offer_is_live_logic(self):
        live = Offer(title="أ", ends_at=timezone.now() + datetime.timedelta(hours=1))
        expired = Offer(title="ب", ends_at=timezone.now() - datetime.timedelta(hours=1))
        off = Offer(title="ج", is_active=False, ends_at=timezone.now() + datetime.timedelta(hours=1))
        self.assertTrue(live.is_live())
        self.assertFalse(expired.is_live())
        self.assertFalse(off.is_live())


class FavoritesApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.project = _project()
        cls.hidden = _project(slug="p7-hidden", published=False)
        cls.unit = Unit.objects.create(project=cls.project, unit_number="A-1",
                                       area_sqm=100, price=500000)

    def test_page_renders(self):
        r = Client().get(reverse("favorites"))
        self.assertEqual(r.status_code, 200)
        self.assertIn("favorites-app", r.content.decode())

    def test_api_returns_only_published_public_data(self):
        r = Client().get(reverse("favorites_api"),
                         {"projects": "p7-proj,p7-hidden,nope", "units": str(self.unit.pk) + ",99999"})
        self.assertEqual(r.status_code, 200)
        data = json.loads(r.content)
        self.assertEqual([p["slug"] for p in data["projects"]], ["p7-proj"])
        self.assertEqual([u["id"] for u in data["units"]], [self.unit.pk])
        self.assertEqual(data["projects"][0]["starting_price"], 450000)
        self.assertIn("/projects/p7-proj/", data["projects"][0]["url"])
        # لا حقول داخلية: المجموعة المسموحة فقط
        allowed = {"slug", "name", "url", "district", "city", "status", "status_code",
                   "starting_price", "cover"}
        self.assertEqual(set(data["projects"][0].keys()), allowed)

    def test_api_empty_params_ok(self):
        data = json.loads(Client().get(reverse("favorites_api")).content)
        self.assertEqual(data, {"projects": [], "units": []})

    def test_fav_buttons_and_nav_present(self):
        self.assertIn('data-fav-type="project"', Client().get(reverse("properties:list")).content.decode())
        self.assertIn('data-fav-type="unit"', Client().get(self.project.get_absolute_url()).content.decode())
        self.assertIn(reverse("favorites"), Client().get(reverse("core:home")).content.decode())


class ProjectsMapTests(TestCase):
    def test_map_lists_only_published_projects_with_coords(self):
        _project()
        _project(slug="p7-nocoords", coords=False)
        _project(slug="p7-unpub", published=False)
        r = Client().get(reverse("properties:map"))
        self.assertEqual(r.status_code, 200)
        html = r.content.decode()
        self.assertIn("projects-map-data", html)
        markers = json.loads(html.split('id="projects-map-data" type="application/json">')[1].split("</script>")[0])
        self.assertEqual(len(markers), 1)
        self.assertEqual(markers[0]["url"], "/projects/p7-proj/")
        self.assertIn("leaflet@1.9.4", html)

    def test_map_empty_state(self):
        _project(coords=False)
        html = Client().get(reverse("properties:map")).content.decode()
        self.assertNotIn("projects-map-data", html)
        self.assertIn("empty-state", html)


class CalculatorPhase7Tests(TestCase):
    def test_amortization_schedule_closes_balance(self):
        rows = amortization_schedule(400000, 5, 25)
        self.assertEqual(len(rows), 300)
        self.assertEqual(rows[-1]["balance"], 0)
        from decimal import Decimal
        total_principal = sum(r["principal"] for r in rows)
        self.assertEqual(total_principal, Decimal("400000.00"))

    def test_amortization_zero_rate(self):
        rows = amortization_schedule(12000, 0, 1)
        self.assertEqual(len(rows), 12)
        self.assertEqual(rows[0]["payment"], 1000)
        self.assertEqual(rows[-1]["balance"], 0)

    def test_amortization_rejects_bad_input(self):
        self.assertEqual(amortization_schedule(0, 5, 10), [])
        self.assertEqual(amortization_schedule(100000, 5, 0), [])

    def test_rent_vs_own_math(self):
        r = rent_vs_own(36000, 500000, 20, 5, 25)
        self.assertEqual(r["months"], 300)
        self.assertEqual(r["monthly_rent"], 3000)
        self.assertEqual(r["total_rent"], 900000)
        self.assertEqual(r["total_paid"], r["monthly_mortgage"] * 300 + r["down"])
        self.assertEqual(r["equity"], r["down"] + r["loan"] - r["remaining_balance"])
        self.assertEqual(r["remaining_balance"], 0)

    def test_calculators_page_rent_vs_own(self):
        r = Client().get(reverse("calculators"),
                         {"r_rent": 36000, "r_price": 500000, "r_down": 20,
                          "r_rate": 5, "r_years": 25})
        html = r.content.decode()
        self.assertEqual(r.status_code, 200)
        self.assertIn("2,338.36", html)  # القسط الشهري
        self.assertIn("900,000", html)   # إجمالي الإيجار

    def test_calculators_page_schedule(self):
        r = Client().get(reverse("calculators"),
                         {"m_price": 500000, "m_down": 20, "m_rate": 5,
                          "m_years": 1, "schedule": "1"})
        html = r.content.decode()
        self.assertIn("schedule-wrap", html)
        self.assertIn(">12<", html)  # آخر شهر في الجدول

    def test_calculators_page_schedule_off_by_default(self):
        r = Client().get(reverse("calculators"),
                         {"m_price": 500000, "m_down": 20, "m_rate": 5, "m_years": 1})
        self.assertNotIn("schedule-wrap", r.content.decode())
