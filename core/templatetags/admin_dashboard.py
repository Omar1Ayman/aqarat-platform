from django import template
from django.urls import reverse
from django.utils import timezone

from cms.models import Post
from core.models import PrivacyRequest
from crm.models import Appointment, FollowUp, Lead
from crm.services import can_access_sales_dashboard, is_sales_manager, visible_leads
from properties.models import Project, Unit

register = template.Library()

OPEN_STATUSES = (
    Lead.Status.NEW,
    Lead.Status.CONTACTED,
    Lead.Status.QUALIFIED,
    Lead.Status.VIEWING,
    Lead.Status.NEGOTIATION,
)


def _link(label, description, url_name, tone=""):
    return {
        "label": label,
        "description": description,
        "url": reverse(url_name),
        "tone": tone,
    }


@register.filter
def sales_manager(user):
    return is_sales_manager(user)


@register.filter
def sales_user(user):
    return can_access_sales_dashboard(user)


@register.simple_tag(takes_context=True)
def admin_dashboard_summary(context):
    request = context["request"]
    user = request.user
    manager = is_sales_manager(user)
    sales_user = can_access_sales_dashboard(user)
    metrics = []
    alerts = []
    recent_leads = []
    quick_links = []

    if sales_user:
        leads = visible_leads(user)
        metrics.extend([
            {
                "label": "عملاء مفتوحة",
                "value": leads.filter(status__in=OPEN_STATUSES).count(),
                "url": reverse("dashboard:leads"),
                "tone": "blue",
            },
            {
                "label": "عملاء جدد",
                "value": leads.filter(status=Lead.Status.NEW).count(),
                "url": reverse("dashboard:leads") + "?status=new",
                "tone": "gold",
            },
        ])

        now = timezone.now()
        followups = FollowUp.objects.filter(lead__in=leads, done=False)
        overdue = followups.filter(due_at__lt=now).count()
        appointments_today = Appointment.objects.filter(
            lead__in=leads,
            scheduled_at__date=timezone.localdate(),
            status=Appointment.Status.SCHEDULED,
        ).count()
        metrics.extend([
            {
                "label": "متابعات متأخرة",
                "value": overdue,
                "url": reverse("dashboard:followups"),
                "tone": "red" if overdue else "green",
            },
            {
                "label": "معاينات اليوم",
                "value": appointments_today,
                "url": reverse("dashboard:appointments"),
                "tone": "green",
            },
        ])

        if manager:
            unassigned = Lead.objects.filter(
                assigned_to__isnull=True,
                status__in=OPEN_STATUSES,
            ).count()
            if unassigned:
                alerts.append({
                    "label": f"{unassigned} عميل مفتوح بلا مسؤول متابعة",
                    "url": reverse("dashboard:leads") + "?who=unassigned",
                    "tone": "warning",
                })
            if overdue:
                alerts.append({
                    "label": f"{overdue} متابعة متأخرة تحتاج إجراء",
                    "url": reverse("dashboard:followups"),
                    "tone": "danger",
                })

        recent_leads = [
            {
                "lead": lead,
                "url": reverse("dashboard:lead_detail", args=(lead.pk,)),
            }
            for lead in leads.select_related("project").order_by("-created_at")[:5]
        ]

        if manager:
            quick_links.extend([
                _link("مركز الإدارة", "الأداء والتنبيهات", "dashboard:control", tone="primary"),
                _link("تقارير التسويق", "المصادر والحملات", "dashboard:reports"),
                _link("الفريق", "متابعة أداء المندوبين", "dashboard:team"),
                _link("استيراد العملاء", "رفع ملف CSV", "dashboard:leads_import"),
            ])
        if user.has_perm("crm.view_lead") or user.has_perm("crm.change_lead"):
            quick_links.append(_link("إدارة العملاء", "عرض ومتابعة العملاء", "admin:crm_lead_changelist"))
        if user.has_perm("crm.add_lead"):
            quick_links.append(_link("إضافة عميل", "تسجيل استفسار جديد", "admin:crm_lead_add", tone="accent"))
        quick_links.extend([
            _link("المتابعات", "المهام المستحقة والمتأخرة", "dashboard:followups"),
            _link("المواعيد", "إدارة المعاينات", "dashboard:appointments"),
        ])

    if user.has_perm("properties.view_project"):
        published_projects = Project.objects.filter(is_published=True).count()
        metrics.append({
            "label": "مشاريع منشورة",
            "value": published_projects,
            "url": reverse("admin:properties_project_changelist"),
            "tone": "blue",
        })
        quick_links.extend([
            _link("المشاريع", "المعلومات والتراخيص والصور", "admin:properties_project_changelist"),
            _link("إضافة مشروع", "إدراج مشروع عقاري", "admin:properties_project_add", tone="accent"),
        ])

    if user.has_perm("properties.view_unit"):
        available_units = Unit.objects.filter(status=Unit.Status.AVAILABLE).count()
        metrics.append({
            "label": "وحدات متاحة",
            "value": available_units,
            "url": reverse("admin:properties_unit_changelist"),
            "tone": "green",
        })
        quick_links.append(_link("الوحدات", "الأسعار والحالة والمخزون", "admin:properties_unit_changelist"))

    if user.has_perm("cms.view_post"):
        quick_links.append(_link("المقالات", "إدارة المدونة وSEO", "admin:cms_post_changelist"))
        draft_posts = Post.objects.filter(is_published=False).count()
        if draft_posts:
            alerts.append({
                "label": f"{draft_posts} مقال غير منشور",
                "url": reverse("admin:cms_post_changelist") + "?is_published__exact=0",
                "tone": "info",
            })

    if user.has_perm("cms.view_page"):
        quick_links.append(_link("الصفحات", "صفحات الموقع ومحتواها", "admin:cms_page_changelist"))

    if user.has_perm("cms.change_aboutpage"):
        quick_links.append(_link(
            "صفحة من نحن", "إدارة النص والصورة والظهور وبيانات SEO",
            "admin:cms_aboutpage_changelist",
        ))

    if user.is_superuser:
        pending_privacy = PrivacyRequest.objects.filter(handled=False).count()
        if pending_privacy:
            alerts.append({
                "label": f"{pending_privacy} طلب خصوصية بانتظار المعالجة",
                "url": reverse("admin:core_privacyrequest_changelist"),
                "tone": "danger",
            })
        quick_links.extend([
            _link("إعدادات الموقع", "الهوية والتواصل والألوان", "admin:core_sitesettings_changelist"),
            _link("تخصيص المظهر", "ألوان الموقع الفاتحة والداكنة", "dashboard:appearance"),
            _link("الفريق والصلاحيات", "إدارة المستخدمين والأدوار", "dashboard:roles"),
            _link("سجل التغييرات", "مراجعة أنشطة الإدارة", "admin:admin_logentry_changelist"),
        ])

    quick_links.append(_link("فتح الموقع", "معاينة الواجهة العامة", "core:home"))
    return {
        "welcome": user.get_short_name() or user.get_username(),
        "metrics": metrics,
        "alerts": alerts,
        "recent_leads": recent_leads,
        "quick_links": quick_links,
        "can_view_sales": sales_user,
        "can_manage_sales": manager,
    }
