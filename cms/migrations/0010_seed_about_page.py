from django.db import migrations


def seed_about_page(apps, schema_editor):
    AboutPage = apps.get_model("cms", "AboutPage")
    SiteSettings = apps.get_model("core", "SiteSettings")
    page, _ = AboutPage.objects.get_or_create(pk=1)
    site = SiteSettings.objects.filter(pk=1).first()
    if site is None:
        return
    page.title = site.story_title
    page.title_en = site.story_title_en
    page.intro = site.tagline
    page.intro_en = site.tagline_en
    page.body = site.story_body
    page.body_en = site.story_body_en
    page.image = site.story_image.name if site.story_image else ""
    page.signature = site.story_signature
    page.meta_description = site.meta_description
    page.meta_description_en = site.meta_description_en
    page.save()


class Migration(migrations.Migration):
    dependencies = [
        ("cms", "0009_aboutpage"),
        ("core", "0009_sitesettings_dark_background_color_and_more"),
    ]

    operations = [
        migrations.RunPython(seed_about_page, migrations.RunPython.noop),
    ]
