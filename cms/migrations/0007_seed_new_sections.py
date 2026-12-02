"""أقسام الرئيسية الجديدة + محتوى افتراضي عام (بلا أي بيانات شركة بعينها).

المزايا وخطوات الرحلة نصوص عامة تصلح لأي مطوّر وتُعدَّل من الأدمن.
أرقام الثقة وقصة المطوّر تُترك فارغة عمداً: لا نخترع أرقاماً لعميل.
"""
from django.db import migrations

ORDER = {"hero": 0, "trust": 10, "featured": 20, "story": 30, "features": 40, "process": 50,
         "partners": 60, "testimonials": 70, "faqs": 80, "cta": 90}

FEATURES = [
    ("pin", "مواقع مختارة", "Chosen locations", "مشاريع في أحياء مميزة قريبة من الخدمات والطرق الرئيسية.",
     "Projects in sought-after districts, close to services and main roads."),
    ("palette", "اختر تشطيباتك", "Choose your finishes", "يختار المشتري الدهانات والديكورات قبل التسليم في الوحدات المحددة.",
     "Pick paints and finishes before handover, on selected units."),
    ("wallet", "تمويل ميسّر", "Flexible financing", "حلول تمويل بالتعاون مع البنوك وبرنامج سكني.",
     "Financing options with partner banks and the Sakani programme."),
    ("eye", "شفافية كاملة", "Full transparency", "حالة كل وحدة ومتابعة الإنشاءات أولاً بأول.",
     "Live status for every unit and regular construction updates."),
]
STEPS = [
    ("استفسر", "Enquire", "اختر المشروع وتواصل معنا عبر الموقع أو واتساب.", "Pick a project and reach us on the site or WhatsApp."),
    ("عاين", "Visit", "احجز موعد معاينة وشاهد الوحدة والموقع على الطبيعة.", "Book a viewing and see the unit and location in person."),
    ("اختر خطة الدفع", "Choose a plan", "قارن خطط الدفع والتمويل واحسب قسطك قبل أي التزام.", "Compare payment and financing plans and work out your instalment first."),
    ("وقّع واستلم", "Sign and move in", "نوثّق العقد ونتابع معك حتى تسلّم مفتاحك.", "We document the contract and stay with you until handover."),
]


def seed(apps, schema_editor):
    HomeSection = apps.get_model("cms", "HomeSection")
    Feature = apps.get_model("cms", "Feature")
    ProcessStep = apps.get_model("cms", "ProcessStep")
    for key, order in ORDER.items():
        obj, created = HomeSection.objects.get_or_create(key=key, defaults={"order": order})
        if not created:
            obj.order = order
            obj.save(update_fields=["order"])
    if not Feature.objects.exists():
        for i, (icon, t, te, b, be) in enumerate(FEATURES):
            Feature.objects.create(icon=icon, title=t, title_en=te, body=b, body_en=be, order=i)
    if not ProcessStep.objects.exists():
        for i, (t, te, b, be) in enumerate(STEPS):
            ProcessStep.objects.create(title=t, title_en=te, body=b, body_en=be, order=i)


class Migration(migrations.Migration):
    dependencies = [("cms", "0006_feature_processstep_truststat_alter_homesection_key")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
