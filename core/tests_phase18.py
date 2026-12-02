"""المرحلة 18: صور الوحدات، وبطاقات الوحدة في الرئيسية والبحث الذكي."""
import io

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from core.tests_phase10 import StaffBase
from properties.models import Unit, UnitImage


def _jpeg(color=(10, 80, 160)):
    buf = io.BytesIO()
    Image.new("RGB", (400, 300), color).save(buf, "JPEG")
    return SimpleUploadedFile("t.jpg", buf.getvalue(), content_type="image/jpeg")


class UnitPhotoTests(StaffBase):
    def setUp(self):
        super().setUp()
        self.unit = Unit.objects.create(project=self.project, unit_number="P18-1", area_sqm=100,
                                        price=500000, status=Unit.Status.AVAILABLE)

    def test_cover_image_none_then_first_by_order(self):
        self.assertIsNone(Unit.objects.get(pk=self.unit.pk).cover_image)
        UnitImage.objects.create(unit=self.unit, image=_jpeg(), order=5)
        first = UnitImage.objects.create(unit=self.unit, image=_jpeg((200, 0, 0)), order=1)
        self.assertEqual(Unit.objects.get(pk=self.unit.pk).cover_image.pk, first.pk)

    def test_non_image_upload_rejected(self):
        from django.core.exceptions import ValidationError
        bad = UnitImage(unit=self.unit, image=SimpleUploadedFile("x.jpg", b"not an image"))
        with self.assertRaises(ValidationError):
            bad.full_clean()

    def test_unit_page_placeholder_without_photos(self):
        r = self.client.get(reverse("unit_detail", args=[self.unit.pk]))
        self.assertContains(r, "unit-gallery-empty")

    def test_unit_page_gallery_with_photos(self):
        UnitImage.objects.create(unit=self.unit, image=_jpeg())
        r = self.client.get(reverse("unit_detail", args=[self.unit.pk]))
        self.assertContains(r, 'class="unit-gallery"')
        self.assertNotContains(r, "unit-gallery-empty")

    def test_project_page_card_shows_photo_and_placeholder(self):
        UnitImage.objects.create(unit=self.unit, image=_jpeg())
        Unit.objects.create(project=self.project, unit_number="P18-2", area_sqm=90, price=400000)
        r = self.client.get(self.project.get_absolute_url())
        self.assertContains(r, "uc-img")
        self.assertContains(r, "uc-placeholder")  # باقي الوحدات بلا صور

    def test_finder_results_have_thumb_and_link(self):
        r = self.client.get(reverse("finder"), {"budget_max": 99999999})
        self.assertContains(r, "match-thumb")
        self.assertContains(r, reverse("unit_detail", args=[self.unit.pk]))

    def test_home_shows_latest_units_when_featured_section_visible(self):
        self.project.is_featured = True
        self.project.save()
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "unit-grid-home")

    def test_unit_admin_has_image_inline(self):
        from django.contrib import admin
        from properties.admin import UnitImageInline
        self.assertIn(UnitImageInline, admin.site._registry[Unit].inlines)

    def test_project_page_query_count_does_not_grow_with_photos(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        def count():
            with CaptureQueriesContext(connection) as ctx:
                self.client.get(self.project.get_absolute_url())
            return len(ctx)
        for i in range(2):
            u = Unit.objects.create(project=self.project, unit_number=f"Q{i}", area_sqm=90, price=400000)
            UnitImage.objects.create(unit=u, image=_jpeg())
        before = count()
        for i in range(2, 8):
            u = Unit.objects.create(project=self.project, unit_number=f"Q{i}", area_sqm=90, price=400000)
            UnitImage.objects.create(unit=u, image=_jpeg())
            UnitImage.objects.create(unit=u, image=_jpeg())
        self.assertEqual(count(), before)
