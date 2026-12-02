from django import template
from django.urls import reverse
from django.utils.html import format_html, format_html_join

register = template.Library()

ITEMS = [
    ("index", "dashboard:index", "نظرة عامة", False),
    ("leads", "dashboard:leads", "العملاء", False),
    ("followups", "dashboard:followups", "المتابعات", False),
    ("appointments", "dashboard:appointments", "المواعيد", False),
    ("control", "dashboard:control", "مركز الإدارة", True),
    ("executive", "dashboard:executive", "ملخص الإدارة", True),
    ("team", "dashboard:team", "الفريق", True),
    ("roles", "dashboard:roles", "الأدوار والصلاحيات", True),
    ("reports", "dashboard:reports", "تقارير التسويق", True),
]


@register.simple_tag
def staff_nav(request):
    from crm.services import is_sales_manager
    manager = is_sales_manager(request.user)
    current = request.resolver_match.url_name if request.resolver_match else ""
    if current in ("lead_detail", "lead_create"):
        current = "leads"
    rows = []
    for key, name, label, manager_only in ITEMS:
        if manager_only and not manager:
            continue
        rows.append((reverse(name), ' aria-current="page"' if key == current else "", label))
    if request.user.is_superuser:
        rows.append((
            reverse("dashboard:appearance"),
            ' aria-current="page"' if current == "appearance" else "",
            "ألوان الموقع",
        ))
    return format_html_join("", '<a href="{}"{}>{}</a>', ((u, __import__("django.utils.safestring", fromlist=["mark_safe"]).mark_safe(a), l) for u, a, l in rows))
