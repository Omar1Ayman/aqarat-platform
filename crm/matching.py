"""تنبيهات الوحدات المناسبة: مطابقة وحدات متاحة مع طلب العميل.

لا يُرسل شيء تلقائياً للعميل أبداً. هذه الوحدة تقترح فقط، والمندوب هو من
يضغط «واتساب» ويراجع النص قبل الإرسال. معايير العميل تُستنتج من بياناته
الموجودة أصلاً (الميزانية، الوحدة التي اهتم بها، مشروعها وحيّها) بلا حقول جديدة.
"""
import datetime
import re
from urllib.parse import quote

from django.utils import timezone

from properties.models import Unit, public_project_q

NEW_DAYS = 7
SENT_RE = re.compile(r"\[وحدة#(\d+)\]")
CLOSED = ("won", "lost")


def lead_wa_phone(phone):
    """رقم واتساب بالصيغة الدولية (السعودية افتراضياً) من رقم محلي."""
    digits = "".join(ch for ch in (phone or "") if ch.isdigit())
    if digits.startswith("00"):
        digits = digits[2:]
    if digits.startswith("05"):
        digits = "966" + digits[1:]
    elif digits.startswith("5") and len(digits) == 9:
        digits = "966" + digits
    return digits


def lead_criteria(lead):
    """المعايير المستنتجة من العميل، أو None لو لا يوجد ما يكفي للمطابقة."""
    ref = lead.unit if lead.unit_id else None
    project = lead.project if lead.project_id else (ref.project if ref else None)
    budget = lead.budget_max or (int(ref.price * 1.10) if ref else None)
    district_id = project.district_id if project else None
    if not (budget or ref or district_id):
        return None
    return {"ref": ref, "project_id": project.pk if project else None, "district_id": district_id,
            "budget": budget, "budget_explicit": bool(lead.budget_max)}


def sent_unit_ids(lead_ids):
    """وحدات سبق للمندوب إرسالها (مسجّلة في السجل الزمني) لكل عميل."""
    from .models import Activity

    out = {}
    for lead_id, text in Activity.objects.filter(lead_id__in=lead_ids, text__contains="[وحدة#").values_list("lead_id", "text"):
        for m in SENT_RE.finditer(text):
            out.setdefault(lead_id, set()).add(int(m.group(1)))
    return out


def available_units(since=None):
    qs = (Unit.objects.filter(public_project_q("project__"), status=Unit.Status.AVAILABLE)
          .select_related("project", "project__district").prefetch_related("images"))
    if since is not None:
        qs = qs.filter(listed_at__gte=since)
    return qs


def match_for_lead(lead, units, sent=frozenset(), limit=4):
    """يرجع [{unit, reasons, score, is_new}] مرتبة بالأنسب. units: قائمة وحدات متاحة."""
    crit = lead_criteria(lead)
    if crit is None or lead.status in CLOSED:
        return []
    ref = crit["ref"]
    new_since = timezone.now() - datetime.timedelta(days=NEW_DAYS)
    out = []
    for u in units:
        if u.pk in sent or (ref and u.pk == ref.pk):
            continue
        if crit["budget"] and u.price > crit["budget"]:
            continue
        if ref and (u.unit_type != ref.unit_type or u.bedrooms != ref.bedrooms):
            continue
        if not (crit["budget"] or ref) and u.project.district_id != crit["district_id"]:
            continue
        score, why = 0, []
        if crit["budget"]:
            why.append("ضمن ميزانيته" if crit["budget_explicit"] else "قريبة من سعر وحدته")
        if ref:
            why.append(f"نفس النوع ({u.get_unit_type_display()}) وعدد الغرف ({u.bedrooms})")
            score += 1
            if ref.area_sqm and abs(u.area_sqm - ref.area_sqm) <= ref.area_sqm * 0.2:
                score += 1
                why.append("مساحة قريبة")
        if crit["district_id"] and u.project.district_id == crit["district_id"]:
            score += 2
            why.append("في الحي نفسه")
        if crit["project_id"] and u.project_id == crit["project_id"]:
            score += 1
            why.append("نفس المشروع")
        is_new = bool(u.listed_at and u.listed_at >= new_since)
        if is_new:
            score += 1
            why.append("وحدة جديدة")
        out.append({"unit": u, "reasons": why, "score": score, "is_new": is_new})
    out.sort(key=lambda r: (-r["score"], r["unit"].price))
    return out[:limit]


def unit_message(lead, unit, agent, unit_url):
    """نص واتساب جاهز؛ المندوب يراجعه ويعدّله قبل الإرسال."""
    from django.utils import translation

    from crm.services import template_context

    ctx = template_context(lead, agent=agent)
    price = f"{int(unit.price):,}"
    ppm = f" ({unit.price_per_sqm:,} ر.س/م²)" if unit.price_per_sqm else ""
    with translation.override("ar"):  # الرسالة للعميل بالعربية دائماً مهما كانت لغة واجهة المندوب
        type_label = str(unit.get_unit_type_display())
    who = f"معك {ctx['agent']} من {ctx['company']}" if ctx["agent"] and ctx["company"] else "معك فريق المبيعات"
    return (f"السلام عليكم {ctx['name']}، {who}.\n"
            f"نزلت وحدة تناسب طلبك: {type_label} {unit.bedrooms} غرف، {unit.area_sqm} م²، "
            f"في {unit.project.name} (وحدة {unit.unit_number}) بسعر {price} ر.س{ppm}.\n"
            f"التفاصيل والصور: {unit_url}\n"
            f"إذا يناسبك أرتب لك معاينة.").strip()


def wa_link(lead, text):
    return f"https://wa.me/{lead_wa_phone(lead.phone)}?text={quote(text)}"
