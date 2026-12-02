"""تغيير حالة الوحدة بأمان: قفل الصف داخل معاملة + تحقق من الانتقالات."""
from django.core.exceptions import ValidationError
from django.db import transaction

from .models import Unit, UnitStatusHistory, public_project_q

# الانتقالات المسموحة: sold حالة نهائية، والتحرير منها يدوي فقط عبر الأدمن المباشر.
ALLOWED_TRANSITIONS = {
    Unit.Status.AVAILABLE: {Unit.Status.RESERVED, Unit.Status.SOLD},
    Unit.Status.RESERVED: {Unit.Status.AVAILABLE, Unit.Status.SOLD},
    Unit.Status.SOLD: set(),
}


def change_unit_status(unit_id, new_status, user=None, reason=""):
    """يغيّر حالة الوحدة مع select_for_update لمنع حجزين متزامنين لنفس الوحدة.

    يرفع ValidationError إذا كان الانتقال غير مسموح (مثلاً حجز وحدة مباعة).
    """
    with transaction.atomic():
        unit = Unit.objects.select_for_update().get(pk=unit_id)
        old = unit.status
        if new_status == old:
            return unit
        if new_status not in ALLOWED_TRANSITIONS.get(old, set()):
            raise ValidationError(
                f"لا يمكن نقل الوحدة من «{unit.get_status_display()}» إلى «{dict(Unit.Status.choices)[new_status]}»."
            )
        unit.status = new_status
        fields = ["status"]
        if new_status == Unit.Status.AVAILABLE:
            from django.utils import timezone
            unit.listed_at = timezone.now()
            fields.append("listed_at")
        unit.save(update_fields=fields)
        UnitStatusHistory.objects.create(
            unit=unit, old_status=old, new_status=new_status,
            changed_by=user if getattr(user, "is_authenticated", False) else None,
            reason=reason,
        )
        return unit


def rank_units(criteria):
    """محرك بحث قواعدي: الوحدات المتاحة فقط، مع سبب واضح لكل نتيجة.

    criteria مفاتيح محتملة: budget_max, district (slug), unit_type,
    bedrooms, min_area, delivery (حالة المشروع).
    يرجع قائمة (unit, score, total, reasons, misses) مرتبة بالنقاط ثم السعر.
    """
    from .models import Unit

    units = (
        Unit.objects.filter(public_project_q("project__"), status=Unit.Status.AVAILABLE)
        .select_related("project", "project__district").prefetch_related("images")
    )
    active = {key: value for key, value in criteria.items() if value not in (None, "")}
    total = len(active)
    results = []
    for unit in units:
        score, reasons, misses = 0, [], []
        if "budget_max" in active:
            budget = active["budget_max"]
            if unit.price <= budget:
                score += 1
                reasons.append("السعر ضمن ميزانيتك")
            else:
                misses.append(f"السعر أعلى من ميزانيتك بـ {unit.price - budget:,} ر.س")
        if "district" in active:
            if unit.project.district.slug == active["district"]:
                score += 1
                reasons.append("في الحي الذي اخترته")
            else:
                misses.append(f"في حي آخر ({unit.project.district.name})")
        if "unit_type" in active:
            if unit.unit_type == active["unit_type"]:
                score += 1
                reasons.append("نوع الوحدة مطابق")
            else:
                misses.append(f"النوع {unit.get_unit_type_display()}")
        if "bedrooms" in active:
            if unit.bedrooms == active["bedrooms"]:
                score += 1
                reasons.append("عدد الغرف مطابق")
            else:
                misses.append(f"عدد الغرف {unit.bedrooms}")
        if "min_area" in active:
            if unit.area_sqm >= active["min_area"]:
                score += 1
                reasons.append("المساحة مناسبة")
            else:
                misses.append(f"المساحة أصغر ({unit.area_sqm} م²)")
        if "delivery" in active:
            if unit.project.status == active["delivery"]:
                score += 1
                reasons.append("حالة التسليم مطابقة")
            else:
                misses.append(f"حالة المشروع: {unit.project.get_status_display()}")
        results.append((unit, score, total, reasons, misses))
    results.sort(key=lambda row: (-row[1], row[0].price))
    return results
