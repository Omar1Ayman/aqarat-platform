"""مساعد واتساب الآلي: يسأل عن الميزانية والحي، يقترح وحدات متاحة،
يعرض حجز معاينة، ويحوّل لمندوب بشري عند الطلب.

يُستدعى من الويب هوك فقط عند ضبط بيانات Cloud API في البيئة
(WA_ACCESS_TOKEN + WA_PHONE_NUMBER_ID). المنطق هنا نقي: يرجع قائمة ردود
نصية ولا يرسل شيئاً بنفسه، ليسهل اختباره.
"""
import re

AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩٬٬", "0123456789,,")

STATE_START = "start"
STATE_BUDGET = "budget"
STATE_DISTRICT = "district"
STATE_SUGGEST = "suggest"

GREETINGS = {"اهلا", "مرحبا", "السلام عليكم", "هاي", "hi", "hello", "ابدا", "أبدا", "ابدأ"}
HUMAN_WORDS = ("مندوب", "موظف", "بشري", "اكلم حد", "أكلم حد", "خدمة العملاء")


def _parse_budget(text):
    """يستخرج مبلغاً بالريال من نص حر (يدعم الأرقام العربية والفواصل)."""
    text = (text or "").translate(AR_DIGITS)
    match = re.search(r"\d[\d,\s]*\d|\d", text)
    if not match:
        return None
    digits = re.sub(r"\D", "", match.group(0))
    try:
        value = int(digits)
    except ValueError:
        return None
    return value if value >= 1000 else None


def _find_district(text):
    """يطابق اسم حي من القاعدة مع نص العميل (يتجاهل وسم «تجريبي»)."""
    from properties.models import District, public_project_q

    text = (text or "").strip()
    if not text:
        return None
    for district in District.objects.all():
        name = district.name.replace("(تجريبي)", "").strip()
        if name and (name in text or text in name):
            return district
    return None


def _create_lead(phone, name, message, budget=None, unit=None):
    from crm.models import Lead
    from crm.services import process_new_lead

    lead = Lead.objects.create(
        name=name or f"واتساب {phone}",
        phone=phone,
        source=Lead.Source.WHATSAPP,
        budget_max=budget,
        project=unit.project if unit else None,
        unit=unit,
        message=message[:500],
        utm_source="whatsapp_cloud_api",
    )
    process_new_lead(lead)
    return lead


def handle_incoming(phone, name, text):
    """يعالج رسالة واردة ويرجع قائمة ردود نصية (قد تكون فارغة نظرياً)."""
    from crm.models import WhatsAppSession
    from properties.models import District, Unit, public_project_q

    session, _ = WhatsAppSession.objects.get_or_create(phone=phone)
    text = (text or "").strip()
    lowered = text.lower()

    if any(word in text for word in HUMAN_WORDS):
        _create_lead(phone, name, f"طلب تحويل لمندوب بشري. آخر رسالة: {text}")
        session.state = STATE_START
        session.data = {}
        session.save()
        return ["تم تحويل طلبك لفريق المبيعات، وسيتواصل معك مندوبنا في أقرب وقت."]

    if session.state == STATE_START or lowered in GREETINGS:
        session.state = STATE_BUDGET
        session.data = {}
        session.save()
        return [
            "أهلاً بك! أنا المساعد العقاري الآلي.\n"
            "لأقترح لك الأنسب: ما ميزانيتك التقريبية بالريال؟ (اكتب المبلغ، مثال: 600000)\n"
            "ويمكنك في أي وقت كتابة «مندوب» للتحدث مع فريقنا."
        ]

    if session.state == STATE_BUDGET:
        budget = _parse_budget(text)
        if budget is None:
            return ["لم أفهم المبلغ. اكتب ميزانيتك بالأرقام فقط، مثال: 600000"]
        session.data["budget"] = budget
        session.state = STATE_DISTRICT
        session.save()
        districts = list(
            District.objects.filter(public_project_q("projects__")).distinct().order_by("name")[:12]
        )
        names = "، ".join(d.name for d in districts) or "..."
        return [f"ممتاز. في أي حي تفضل؟\nالأحياء المتاحة: {names}"]

    if session.state == STATE_DISTRICT:
        district = _find_district(text)
        if district is None:
            return ["لم أتعرف على هذا الحي. اكتب اسم الحي كما ورد في القائمة، أو «مندوب» للمساعدة."]
        budget = session.data.get("budget")
        units = Unit.objects.filter(
            public_project_q("project__"), status=Unit.Status.AVAILABLE, project__district=district
        ).select_related("project")
        if budget:
            units = units.filter(price__lte=budget)
        units = list(units.order_by("price")[:3])
        if not units:
            _create_lead(phone, name,
                         f"لم تناسبه وحدة متاحة في {district.name} ضمن ميزانيته ({budget or 'غير محددة'}).",
                         budget=budget)
            session.state = STATE_START
            session.data = {}
            session.save()
            return [
                "لا توجد حالياً وحدات متاحة تطابق طلبك في هذا الحي.\n"
                "سجّلت اهتمامك وسيتواصل معك فريقنا فور توفر ما يناسبك."
            ]
        session.data["district"] = district.pk
        session.data["suggested"] = [u.unit_number for u in units]
        session.state = STATE_SUGGEST
        session.save()
        lines = ["وجدت لك هذه الوحدات المتاحة:"]
        for unit in units:
            lines.append(
                f"• {unit.project.name} - وحدة {unit.unit_number}: "
                f"{unit.bedrooms} غرف، {unit.area_sqm} م²، {unit.price:,} ر.س"
            )
        lines.append(
            "لحجز معاينة اكتب: «احجز» متبوعاً برقم الوحدة، أو «مندوب» للتحدث مع فريقنا."
        )
        return ["\n".join(lines)]

    if session.state == STATE_SUGGEST:
        if "احجز" in text:
            match = re.search(r"احجز\s+(\S+)", text)
            number = match.group(1) if match else ""
            unit = None
            if number:
                unit = Unit.objects.filter(
                    public_project_q("project__"), unit_number=number, status=Unit.Status.AVAILABLE
                ).select_related("project").first()
            if unit is None:
                suggested = session.data.get("suggested") or []
                if len(suggested) == 1:
                    unit = Unit.objects.filter(unit_number=suggested[0]).select_related("project").first()
            if unit is None:
                return ["لم أتعرف على رقم الوحدة. اكتب: «احجز» متبوعاً برقم الوحدة من القائمة."]
            _create_lead(phone, name,
                         f"طلب حجز معاينة عبر مساعد واتساب للوحدة {unit.unit_number} ({unit.project.name}).",
                         budget=session.data.get("budget"), unit=unit)
            session.state = STATE_START
            session.data = {}
            session.save()
            return [
                f"تم استلام طلب معاينة الوحدة {unit.unit_number} في {unit.project.name}.\n"
                "سيتواصل معك فريقنا لتأكيد الموعد المناسب."
            ]
        return [
            "لحجز معاينة اكتب «احجز» متبوعاً برقم الوحدة، أو «مندوب» للتحدث مع فريقنا."
        ]

    session.state = STATE_START
    session.data = {}
    session.save()
    return handle_incoming(phone, name, text)
