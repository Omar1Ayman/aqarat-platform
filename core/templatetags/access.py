"""وسوم قوالب مرتبطة بصلاحيات الوصول."""
from django import template
from django.conf import settings

register = template.Library()


@register.simple_tag
def can_access_dashboard(user):
    """هل يحق للمستخدم دخول لوحة تحكم المبيعات؟ (نفس شرط لوحة التحكم)."""
    from crm.services import can_access_sales_dashboard

    return can_access_sales_dashboard(user)


@register.simple_tag
def admin_url():
    """مسار لوحة الإدارة الحالي (يتغيّر من البيئة في الإنتاج)."""
    return settings.ADMIN_URL
