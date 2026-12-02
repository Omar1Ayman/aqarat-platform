"""اختيار النص حسب اللغة النشطة مع الرجوع للعربية.

كل حقل محتوى يُدخله الأدمن له نسخة إنجليزية اختيارية باسم <field>_en.
عند اللغة الإنجليزية يُعرض الحقل الإنجليزي إن وُجد، وإلا يُعرض العربي.
"""
from django.utils.translation import get_language


def tf(obj, field):
    """Return the active-language value of a translatable field (EN with AR fallback)."""
    if get_language() == "en":
        val = getattr(obj, field + "_en", "") or ""
        if val.strip():
            return val
    return getattr(obj, field, "") or ""
