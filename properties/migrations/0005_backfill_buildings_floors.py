"""ترحيل بيانات: تحويل حقل الدور النصي إلى هيكل مبنى ← دور حقيقي."""
from django.db import migrations


def backfill(apps, schema_editor):
    Project = apps.get_model("properties", "Project")
    Building = apps.get_model("properties", "Building")
    Floor = apps.get_model("properties", "Floor")
    Unit = apps.get_model("properties", "Unit")

    for project in Project.objects.all():
        building, _ = Building.objects.get_or_create(project=project, name="المبنى الرئيسي")
        floors = {}
        for unit in Unit.objects.filter(project=project, floor_ref__isnull=True):
            label = (unit.floor or "").strip()
            if not label:
                continue
            if label not in floors:
                order = int(label) if label.isdigit() else 0
                floors[label], _ = Floor.objects.get_or_create(
                    building=building, label=label, defaults={"order": order}
                )
            unit.floor_ref = floors[label]
            unit.save(update_fields=["floor_ref"])


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [("properties", "0004_building_floor_unit_floor_ref")]
    operations = [migrations.RunPython(backfill, noop)]
