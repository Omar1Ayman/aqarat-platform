from django import template

register = template.Library()


@register.filter
def sar(value):
    """يفرّق الآلاف بفواصل لاتينية ثابتة بغض النظر عن لغة الواجهة."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return value
    if number == int(number):
        return f"{int(number):,}"
    return f"{number:,.2f}"


from django.utils.safestring import mark_safe

from core.sanitizer import sanitize_html


@register.filter
def safe_html(value):
    """يمرّر محتوى الـ CMS عبر القائمة البيضاء فقط."""
    # CMS markup has already passed through the strict allowlist sanitizer.
    return mark_safe(sanitize_html(value or ""))  # nosec


@register.filter
def ppsqm(unit):
    """سعر المتر المربع لوحدة (رقم مفرّق بفواصل) أو فارغ."""
    try:
        value = unit.price_per_sqm
    except AttributeError:
        return ""
    return f"{value:,}" if value else ""


@register.filter
def num0(value):
    """رقم مقرّب لأقرب عدد صحيح بفواصل الآلاف."""
    try:
        return f"{round(float(value)):,}"
    except (TypeError, ValueError):
        return ""
