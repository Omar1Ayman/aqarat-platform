"""اختبارات المرحلة 9: واجهة المستخدم، الهيرو، قسم القصة والثقة، والخطوط."""
import re
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import Client, TestCase
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from cms.models import AboutPage, Feature, HomeSection, ProcessStep, TeamMember, TrustStat
from core.models import SiteSettings
from core.templatetags.media import thumb_url
from core.validators import validate_video_file
from properties.models import District, Project, Unit
from properties.views import with_unit_stats


def _project(slug="p9"):
    d, _ = District.objects.get_or_create(slug="p9-d", defaults={"name": "حي 9"})
    return Project.objects.create(name="مشروع 9", slug=slug, district=d, is_published=True, starting_price=400000)


class SmokeTests(TestCase):
    def test_every_public_page_renders(self):
        p = _project()
        urls = ["/", "/about/", "/faq/", "/financing/", "/privacy/", "/projects/", "/projects/map/", "/units/",
                "/compare/", "/calculators/", "/favorites/", "/blog/", f"/projects/{p.slug}/"]
        for u in urls:
            r = Client().get(u, follow=True)
            self.assertEqual(r.status_code, 200, u)

    def test_english_pages_render(self):
        c = Client()
        c.cookies[settings.LANGUAGE_COOKIE_NAME] = "en"
        for u in ["/", "/faq/", "/projects/"]:
            self.assertEqual(c.get(u).status_code, 200, u)


class CspTests(TestCase):
    def test_inline_script_hash_matches_template(self):
        import base64
        import hashlib
        src = (Path(settings.BASE_DIR) / "templates" / "base.html").read_text(encoding="utf-8")
        m = re.search(r"<script>(.*?)</script>", src, re.S)
        digest = base64.b64encode(hashlib.sha256(m.group(1).encode()).digest()).decode()
        csp = Client().get("/")["Content-Security-Policy"]
        self.assertIn(f"sha256-{digest}", csp)
        self.assertNotIn("googleapis", csp)


class HeroTests(TestCase):
    def test_video_validator(self):
        ok = SimpleUploadedFile("a.mp4", b"\x00\x00\x00\x18ftypmp42" + b"\0" * 20)
        validate_video_file(ok)
        for bad in (SimpleUploadedFile("a.exe", b"\x00\x00\x00\x18ftypmp42"),
                    SimpleUploadedFile("a.mp4", b"not a video at all....")):
            with self.assertRaises(ValidationError):
                validate_video_file(bad)

    def test_hero_without_media_renders(self):
        html = Client().get("/").content.decode()
        self.assertIn('class="hero"', html)
        self.assertNotIn("<video", html)

    def test_overlay_and_contrast(self):
        s = SiteSettings.load()
        s.accent_color = "#ffffff"
        s.primary_color = "#000000"
        self.assertNotEqual(s.on_accent, s.on_primary)
        self.assertEqual(s.on_primary.lower(), "#ffffff")


class TrustStoryTests(TestCase):
    def test_hidden_when_empty_shown_when_set(self):
        html = Client().get("/").content.decode()
        self.assertNotIn("trust-strip", html)
        self.assertNotIn("story-grid", html)
        TrustStat.objects.create(value="12", label="مشروع منجز", label_en="Projects")
        s = SiteSettings.load()
        s.story_title = "قصتنا"
        s.story_body = "فقرة أولى\n\nفقرة ثانية"
        s.save()
        html = Client().get("/").content.decode()
        self.assertIn("مشروع منجز", html)
        self.assertIn("قصتنا", html)
        self.assertEqual(len(SiteSettings.load().story_paragraphs), 2)

    def test_home_section_background_image_renders(self):
        from io import BytesIO
        import tempfile
        from PIL import Image

        image_buffer = BytesIO()
        Image.new("RGB", (4, 4), color="#123456").save(image_buffer, format="PNG")
        with tempfile.TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            section = HomeSection.objects.get(key="features")
            section.background_image = SimpleUploadedFile(
                "section-background.png", image_buffer.getvalue(), content_type="image/png"
            )
            section.save()

            response = Client().get("/")

            self.assertContains(response, 'class="home-section-background"')
            self.assertContains(response, "home-sections/section-background")

    def test_about_page_uses_published_company_content(self):
        about_page = AboutPage.objects.get(pk=1)
        about_page.title = "قصتنا التجريبية"
        about_page.body = "نص تعريفي للاختبار."
        about_page.save()
        TeamMember.objects.create(name="عضو تجريبي", role="مدير المشروع")

        response = Client().get("/about/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "قصتنا التجريبية")
        self.assertContains(response, "عضو تجريبي")

    def test_features_and_steps_are_data_driven(self):
        Feature.objects.all().delete()
        ProcessStep.objects.all().delete()
        Feature.objects.create(icon="star", title="ميزة فريدة", body="وصف")
        ProcessStep.objects.create(title="خطوة فريدة", body="وصف")
        html = Client().get("/").content.decode()
        self.assertIn("ميزة فريدة", html)
        self.assertIn("خطوة فريدة", html)
        self.assertNotIn("شفافية كاملة", html)


class PerformanceTests(TestCase):
    def test_unit_stats_is_single_query(self):
        for i in range(4):
            p = _project(f"pq{i}")
            Unit.objects.create(project=p, unit_number=f"U{i}", price=500000, area_sqm=100, bedrooms=3)
        with CaptureQueriesContext(connection) as ctx:
            rows = list(with_unit_stats(Project.objects.all()))
            for r in rows:
                _ = (r.avail_count, r.min_area)
        self.assertEqual(len(ctx), 1)

    def test_thumb_url_empty_is_safe(self):
        self.assertEqual(thumb_url(None), "")

    def test_fonts_self_hosted(self):
        css = (Path(settings.BASE_DIR) / "static" / "css" / "main.css").read_text(encoding="utf-8")
        self.assertNotIn("fonts.googleapis", css)
        self.assertTrue((Path(settings.BASE_DIR) / "static" / "fonts").exists())
