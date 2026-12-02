from django import template

register = template.Library()


@register.filter
def webp_url(field_file):
    """رابط نسخة WebP المحسّنة لصورة مرفوعة، مع الرجوع للأصل عند غيابها.

    يولّد النسخة عند أول طلب إن لم تكن مولّدة عند الحفظ (صور قديمة).
    الاستخدام: {{ project.cover|webp_url }}
    """
    if not field_file:
        return ""
    try:
        from core.images import generate_webp, webp_name

        name = field_file.name
        if not name:
            return ""
        storage = field_file.storage
        target = webp_name(name)
        if not storage.exists(target):
            target = generate_webp(field_file) or name
        return storage.url(target)
    except Exception:
        try:
            return field_file.url
        except Exception:
            return ""


@register.filter
def thumb_url(field_file, width=640):
    """رابط نسخة WebP مصغّرة (افتراضياً 640px) للبطاقات؛ يرجع لـ webp_url عند الفشل."""
    if not field_file:
        return ""
    try:
        from core.images import generate_thumb

        target = generate_thumb(field_file, int(width))
        if target:
            return field_file.storage.url(target)
    except Exception:
        pass
    return webp_url(field_file)
