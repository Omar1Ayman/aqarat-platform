from django.contrib import admin
from django.utils.html import format_html

from .models import (Activity, Appointment, AssignmentRule, Campaign, FollowUp, Lead, LeadNote,
                    WhatsAppClick, WhatsAppSession, LostReason, MessageTemplate)


class LeadNoteInline(admin.TabularInline):
    model = LeadNote
    extra = 1


class ActivityInline(admin.TabularInline):
    model = Activity
    extra = 0
    readonly_fields = ("text", "created_at")
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Lead)
class LeadAdmin(admin.ModelAdmin):
    list_display = ("name", "phone", "project", "colored_status", "source", "assigned_to", "duplicate_of", "created_at")
    list_filter = ("status", "source", "project", "assigned_to", "created_at", "duplicate_of")
    search_fields = ("name", "phone", "email", "message")
    # لا list_editable هنا: جعل assigned_to قابلاً للتحرير من القائمة كان يسمح
    # للمندوب بنقل عملائه لأي مستخدم. الإسناد للمدير فقط: من نموذج العميل
    # في الأدمن أو من صفحة العميل في لوحة التحكم.
    date_hierarchy = "created_at"
    inlines = [LeadNoteInline, ActivityInline]
    readonly_fields = ("utm_source", "utm_medium", "utm_campaign", "gclid", "fbclid", "ttclid",
                       "consent_at", "created_at", "updated_at", "assignment_note")
    actions = ["mark_contacted", "mark_qualified", "mark_viewing", "mark_won", "mark_lost"]

    def get_queryset(self, request):
        """المندوب لا يرى إلا عملاءه؛ المدير والمشرف يرون الكل."""
        from .services import is_sales_manager

        qs = super().get_queryset(request)
        if is_sales_manager(request.user):
            return qs
        if request.user.groups.filter(name="مندوب مبيعات").exists():
            return qs.filter(assigned_to=request.user)
        return qs

    def get_readonly_fields(self, request, obj=None):
        """المندوب لا يغيّر المسؤول عن العميل؛ الإسناد قرار المدير."""
        from .services import is_sales_manager
        ro = list(super().get_readonly_fields(request, obj))
        if not is_sales_manager(request.user) and "assigned_to" not in ro:
            ro.append("assigned_to")
        return ro

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        """قائمة الإسناد في الأدمن تقتصر على فريق المبيعات."""
        from .services import sales_assignable_users
        if db_field.name == "assigned_to":
            kwargs["queryset"] = sales_assignable_users()
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def get_list_filter(self, request):
        from .services import is_sales_manager

        filters = list(super().get_list_filter(request))
        if not is_sales_manager(request.user) and "assigned_to" in filters:
            filters.remove("assigned_to")
        return filters

    @admin.display(description="الحالة")
    def colored_status(self, obj):
        colors = {
            "new": "#2563eb", "contacted": "#7c3aed", "qualified": "#0891b2",
            "viewing": "#d97706", "negotiation": "#ea580c", "won": "#16a34a", "lost": "#dc2626",
        }
        return format_html(
            '<span style="background:{};color:#fff;padding:2px 10px;border-radius:10px;white-space:nowrap">{}</span>',
            colors.get(obj.status, "#6b7280"),
            obj.get_status_display(),
        )

    def _set_status(self, request, queryset, status):
        for lead in queryset:
            lead.status = status
            lead.save()

    @admin.action(description="نقل إلى «تم التواصل»")
    def mark_contacted(self, request, queryset):
        self._set_status(request, queryset, Lead.Status.CONTACTED)

    @admin.action(description="نقل إلى «مؤهل»")
    def mark_qualified(self, request, queryset):
        self._set_status(request, queryset, Lead.Status.QUALIFIED)

    @admin.action(description="نقل إلى «معاينة مجدولة»")
    def mark_viewing(self, request, queryset):
        self._set_status(request, queryset, Lead.Status.VIEWING)

    @admin.action(description="نقل إلى «تم البيع»")
    def mark_won(self, request, queryset):
        self._set_status(request, queryset, Lead.Status.WON)

    @admin.action(description="نقل إلى «مفقود»")
    def mark_lost(self, request, queryset):
        self._set_status(request, queryset, Lead.Status.LOST)

    def save_formset(self, request, form, formset, change):
        instances = formset.save(commit=False)
        for instance in instances:
            if isinstance(instance, LeadNote) and not instance.author_id:
                instance.author = request.user
            instance.save()
        formset.save_m2m()


class _ScopedToVisibleLeadsMixin:
    """يقصر سجلات الأدمن على العملاء الظاهرين للمستخدم.

    المندوب يرى في لوحة التحكم عملاءه فقط؛ بلا هذا التقييد كان يستطيع عبر
    أدمن المتابعات/المواعيد الاطلاع على متابعات ومواعيد كل العملاء وأسمائهم
    وأرقامهم — التفاف حول قاعدة «المندوب يرى عملاءه فقط».
    """

    def get_queryset(self, request):
        from .services import visible_leads
        return super().get_queryset(request).filter(lead__in=visible_leads(request.user))

    def get_list_filter(self, request):
        from .services import is_sales_manager
        filters = list(super().get_list_filter(request))
        if not is_sales_manager(request.user) and "agent" in filters:
            filters.remove("agent")
        return filters

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        from .services import visible_leads
        if db_field.name == "lead":
            kwargs["queryset"] = visible_leads(request.user)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


class FollowUpAdmin(_ScopedToVisibleLeadsMixin, admin.ModelAdmin):
    list_display = ("note", "lead", "agent", "due_at", "done", "overdue_flag")
    list_filter = ("done", "agent", "due_at")
    search_fields = ("note", "lead__name", "lead__phone")
    actions = ["mark_done"]

    @admin.display(description="متأخرة؟", boolean=True)
    def overdue_flag(self, obj):
        return obj.is_overdue

    @admin.action(description="تحديد كمكتملة")
    def mark_done(self, request, queryset):
        from django.utils import timezone
        queryset.filter(done=False).update(done=True, done_at=timezone.now())


class AppointmentAdmin(_ScopedToVisibleLeadsMixin, admin.ModelAdmin):
    list_display = ("lead", "project", "unit", "scheduled_at", "status")
    list_filter = ("status", "project", "scheduled_at")
    search_fields = ("lead__name", "lead__phone")


class CampaignAdmin(admin.ModelAdmin):
    list_display = ("name", "utm_source", "utm_medium", "utm_campaign", "spend", "leads_count", "cpl", "is_active")
    list_editable = ("spend", "is_active")

    @admin.display(description="تكلفة العميل (ر.س)")
    def cpl(self, obj):
        value = obj.cost_per_lead
        return f"{value:.0f}" if value is not None else "—"


class WhatsAppClickAdmin(admin.ModelAdmin):
    list_display = ("project", "unit", "utm_source", "utm_campaign", "created_at")
    readonly_fields = [f.name for f in WhatsAppClick._meta.fields]

    def has_add_permission(self, request):
        return False


admin.site.register(FollowUp, FollowUpAdmin)
admin.site.register(Appointment, AppointmentAdmin)
admin.site.register(Campaign, CampaignAdmin)
admin.site.register(WhatsAppClick, WhatsAppClickAdmin)


@admin.register(AssignmentRule)
class AssignmentRuleAdmin(admin.ModelAdmin):
    list_display = ("project", "district", "agent", "priority")
    list_filter = ("project", "district", "agent")


@admin.register(WhatsAppSession)
class WhatsAppSessionAdmin(admin.ModelAdmin):
    """جلسات المساعد الآلي: للاطلاع فقط، تُدار من المحادثة نفسها."""

    list_display = ("phone", "state", "updated_at")
    readonly_fields = ("phone", "state", "data", "updated_at", "created_at")
    search_fields = ("phone",)

    def has_add_permission(self, request):
        return False


@admin.register(LostReason)
class LostReasonAdmin(admin.ModelAdmin):
    list_display = ("name", "order", "is_active", "leads_count")
    list_editable = ("order", "is_active")

    @admin.display(description="عدد العملاء")
    def leads_count(self, obj):
        return obj.leads.count()


@admin.register(MessageTemplate)
class MessageTemplateAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "order", "is_active")
    list_editable = ("order", "is_active")
    list_filter = ("category", "is_active")
    search_fields = ("title", "body")
