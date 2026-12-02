"""يطبّق مظهر العرض الفاخر على بيانات الموقع: صور واجهة وقصة وأغلفة مشاريع.

الصور في static/img/demo صور توضيحية مولّدة بالذكاء الاصطناعي، للعرض فقط.
استبدلها بصور الشركة الحقيقية من لوحة التحكم قبل أي نشر.

  python manage.py luxe_demo            # يملأ الحقول الفارغة فقط (لا يمسح شيئاً)
  python manage.py luxe_demo --force    # يستبدل الصور الحالية بالتجريبية
"""
from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand

from core.models import SiteSettings
from properties.models import Project

DEMO = Path(settings.BASE_DIR) / "static" / "img" / "demo"


def _attach(instance, field, filename, force):
    current = getattr(instance, field)
    if current and not force:
        return False
    with open(DEMO / filename, "rb") as fh:
        getattr(instance, field).save(f"demo-{filename}", File(fh), save=False)
    return True


class Command(BaseCommand):
    help = "يطبّق صور وعناوين العرض الفاخر (تجريبية) على الموقع"

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true")

    def handle(self, *args, **opts):
        force = opts["force"]
        site = SiteSettings.load()
        changed = []
        if _attach(site, "hero_image", "hero.png", force): changed.append("hero_image")
        if _attach(site, "story_image", "story.png", force): changed.append("story_image")
        if force or not site.hero_eyebrow:
            site.hero_eyebrow = "تطوير عقاري فاخر"
            site.hero_eyebrow_en = "Luxury real estate development"
        if force or site.hero_title.strip() in ("", "امتلك شقتك في جدة"):
            site.hero_title = "حيث تبدأ حياة الفخامة"
            site.hero_title_en = "Where a life of luxury begins"
        if force or not site.hero_subtitle or site.hero_subtitle.startswith("مشاريع سكنية بمواقع"):
            site.hero_subtitle = "مشاريع سكنية مختارة بعناية في أرقى أحياء جدة، بتصميم راقٍ وخيارات تمويل مرنة."
            site.hero_subtitle_en = "Hand-picked residences in Jeddah's finest districts, with refined design and flexible financing."
        if not site.story_title or force:
            site.story_title = "نبني ما يليق بك (نص تجريبي)"
            site.story_title_en = "We build what suits you (demo text)"
            site.story_body = "نص تجريبي للعرض فقط. استبدله من لوحة التحكم بقصة الشركة الحقيقية.\n\nنؤمن أن البيت الراقي يبدأ من التفاصيل: الموقع، والتصميم، والمواد، وخدمة ما بعد التسليم."
            site.story_body_en = "Demo text for preview only. Replace it from the admin with the real company story."
        site.save()
        covers = ["p1.png", "p2.png"]
        n = 0
        for i, p in enumerate(Project.objects.order_by("id")):
            if _attach(p, "cover", covers[i % 2], force):
                p.save(); n += 1
        self.stdout.write(self.style.SUCCESS(
            f"تم. الموقع: {', '.join(changed) or 'لا تغيير'}؛ أغلفة مشاريع: {n}. الصور توضيحية، استبدلها بصور الشركة."))
