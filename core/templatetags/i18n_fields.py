"""فلتر القالب tf: {{ object|tf:"name" }} يعرض name_en عند الإنجليزية وإلا name."""
from django import template

from core.i18n_fields import tf as _tf

register = template.Library()


@register.filter
def tf(obj, field):
    return _tf(obj, field)
