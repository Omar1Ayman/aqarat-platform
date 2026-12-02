"""حذف حقل الدور النصي القديم وإعادة تسمية العلاقة الجديدة إلى floor."""
from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("properties", "0005_backfill_buildings_floors")]
    operations = [
        migrations.RemoveField(model_name="unit", name="floor"),
        migrations.RenameField(model_name="unit", old_name="floor_ref", new_name="floor"),
    ]
