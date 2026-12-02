"""يملأ أقسام الصفحة الرئيسية الافتراضية (قابلة للإخفاء والترتيب من الأدمن)."""
from django.db import migrations

SECTIONS = [
    ("hero", 0), ("featured", 10), ("features", 20), ("partners", 30),
    ("faqs", 40), ("testimonials", 50), ("cta", 60),
]


def seed(apps, schema_editor):
    HomeSection = apps.get_model("cms", "HomeSection")
    for key, order in SECTIONS:
        HomeSection.objects.get_or_create(key=key, defaults={"order": order})


class Migration(migrations.Migration):
    dependencies = [("cms", "0003_homesection_mediaasset_and_more")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
