from django.db import migrations

REASONS = ["السعر مرتفع", "اشترى من منافس", "التمويل أو الميزانية غير كافية", "لم يعد مهتماً",
           "لا يرد على الاتصال", "الموقع غير مناسب", "أجّل القرار", "بيانات خاطئة أو مكرر", "أخرى"]

TEMPLATES = [
    ("ترحيب بعد الطلب", "first", "السلام عليكم {name}، معك {agent} من {company}. وصلنا طلبك بخصوص {project} ويسعدني أخدمك. متى يناسبك أتصل عليك؟"),
    ("لم يرد على الاتصال", "first", "السلام عليكم {name}، حاولت أتواصل معك بخصوص {project} ولم أوفق. تفضل تكلمني في الوقت المناسب لك. {agent} - {company}"),
    ("إرسال تفاصيل الوحدة", "offer", "أهلاً {name}، هذه تفاصيل {project}، الوحدة {unit} بسعر {price}. إذا حاب أرسل لك عرض سعر مفصل أو نرتب معاينة، أنا جاهز. {agent}"),
    ("تأكيد موعد المعاينة", "viewing", "السلام عليكم {name}، أؤكد لك موعد معاينة {project}. أنا {agent} وبانتظارك، ولو احتجت تعديل الموعد تواصل معي. {company}"),
    ("تذكير بالمعاينة", "viewing", "تذكير لطيف {name}: موعد معاينة {project} قريب. نشوفك على خير بإذن الله. {agent} - {company}"),
    ("متابعة بعد المعاينة", "followup", "أهلاً {name}، شرفتنا في معاينة {project}. وش رأيك؟ وإذا عندك أي استفسار أو تحب نعدّل العرض أنا حاضر. {agent}"),
    ("متابعة العرض", "followup", "السلام عليكم {name}، حبيت أطمن هل راجعت العرض الخاص بـ {project}؟ أي سؤال عنه أنا موجود. {agent} - {company}"),
    ("شكر بعد إتمام البيع", "thanks", "مبروك {name}! شكراً لثقتك في {company}. فريقنا معك في كل خطوة بعد الشراء. {agent}"),
]


def seed(apps, schema_editor):
    LostReason = apps.get_model("crm", "LostReason")
    MessageTemplate = apps.get_model("crm", "MessageTemplate")
    for i, n in enumerate(REASONS):
        LostReason.objects.get_or_create(name=n, defaults={"order": (i + 1) * 10})
    if not MessageTemplate.objects.exists():
        for i, (t, c, b) in enumerate(TEMPLATES):
            MessageTemplate.objects.create(title=t, category=c, body=b, order=(i + 1) * 10)


class Migration(migrations.Migration):
    dependencies = [("crm", "0009_lost_reason_templates")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
