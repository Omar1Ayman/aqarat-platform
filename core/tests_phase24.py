from django.core.cache import cache
from django.test import TestCase

from properties.models import District, Project


class LuxeFeatureTests(TestCase):
    def setUp(self):
        cache.clear()
        d = District.objects.create(slug="p24-d", name="حي 24")
        Project.objects.create(name="مشروع فاخر", slug="p24", district=d, is_published=True, starting_price=500000)
        Project.objects.create(name="مسودة", slug="p24-draft", district=d, is_published=False)

    def test_brochure_pdf(self):
        r = self.client.get("/projects/p24/brochure.pdf")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.assertTrue(b"".join(r.streaming_content if r.streaming else [r.content]).startswith(b"%PDF"))

    def test_brochure_unknown_and_unpublished_404(self):
        self.assertEqual(self.client.get("/projects/nope/brochure.pdf").status_code, 404)
        self.assertEqual(self.client.get("/projects/p24-draft/brochure.pdf").status_code, 404)

    def test_search_api_hides_unpublished(self):
        r = self.client.get("/api/search/", {"q": "مشروع"})
        self.assertEqual(r.status_code, 200)
        names = [x["name"] for x in r.json()["projects"]]
        self.assertEqual(names, ["مشروع فاخر"])

    def test_arabic_is_default_language(self):
        r = self.client.get("/", HTTP_ACCEPT_LANGUAGE="en-US,en;q=0.9")
        self.assertIn('lang="ar"', r.content.decode())


class DemoPackTests(TestCase):
    def test_load_then_remove_roundtrip_leaves_real_data(self):
        from django.core.management import call_command
        from crm.models import Lead
        d = District.objects.create(slug="real-d", name="حي حقيقي")
        Project.objects.create(name="مشروع حقيقي", slug="real-p", district=d, is_published=True)
        Lead.objects.create(name="عميل حقيقي", phone="0501112223")
        call_command("demo_pack", "load", verbosity=0)
        self.assertGreater(Project.objects.count(), 1)
        self.assertGreater(Lead.objects.count(), 5)
        call_command("demo_pack", "remove", verbosity=0)
        self.assertEqual(list(Project.objects.values_list("slug", flat=True)), ["real-p"])
        self.assertEqual(Lead.objects.count(), 1)
        self.assertTrue(District.objects.filter(slug="real-d").exists())
