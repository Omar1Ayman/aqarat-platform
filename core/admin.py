from django.contrib import admin
from django.contrib.admin.models import LogEntry
from django.contrib.auth.admin import GroupAdmin, UserAdmin
from django.contrib.auth.models import Group, User
from django import forms

from .forms import SITE_APPEARANCE_FIELDS, SiteAppearanceForm
from .models import Offer, PrivacyRequest, SiteSettings


class SiteSettingsAdminForm(SiteAppearanceForm):
    class Meta(SiteAppearanceForm.Meta):
        fields = "__all__"


class SuperuserOnlyMixin:
    """يقصر الوصول على المشرف الأعلى (superuser) مهما مُنحت صلاحيات أخرى.

    سياسة الموقع: إعدادات الموقع والمستخدمين والمجموعات لا يديرها إلا
    المشرف الأعلى وحده؛ مجموعتا المبيعات لا تملكان أي وصول إليها.
    """

    def _allow(self, request):
        return bool(request.user and request.user.is_active and request.user.is_superuser)

    def has_module_permission(self, request):
        return self._allow(request)

    def has_view_permission(self, request, obj=None):
        return self._allow(request)

    def has_add_permission(self, request):
        return self._allow(request)

    def has_change_permission(self, request, obj=None):
        return self._allow(request)

    def has_delete_permission(self, request, obj=None):
        return self._allow(request)


@admin.register(SiteSettings)
class SiteSettingsAdmin(SuperuserOnlyMixin, admin.ModelAdmin):
    form = SiteSettingsAdminForm

    fieldsets = (
        ("الهوية", {"fields": ("company_name_ar", "company_name_en", "tagline", "tagline_en", "logo")}),
        ("ألوان الهوية", {"fields": ("primary_color", "accent_color")}),
        ("ألوان المظهر الفاتح", {"fields": (
            "light_background_color", "light_surface_color", "light_surface_alt_color",
            "light_text_color", "light_muted_color", "light_border_color",
        )}),
        ("ألوان المظهر الداكن", {"fields": (
            "dark_background_color", "dark_surface_color", "dark_surface_alt_color",
            "dark_text_color", "dark_muted_color", "dark_border_color",
        )}),
        ("التواصل", {"fields": ("phone", "whatsapp_number", "email", "address", "address_en")}),
        ("التراخيص", {"fields": ("rega_licence", "rega_licence_expiry", "wafi_licence", "wafi_licence_expiry")}),
        ("التواصل الاجتماعي", {"fields": ("instagram", "x_twitter", "tiktok", "facebook", "snapchat")}),
        ("الواجهة الرئيسية (Hero)", {"fields": ("hero_eyebrow", "hero_eyebrow_en", "hero_title", "hero_title_en",
                                               "hero_subtitle", "hero_subtitle_en",
                                               "hero_image", "hero_video", "hero_overlay")}),
        ("قصة المطوّر (قسم الرئيسية)", {"fields": ("story_title", "story_title_en", "story_body", "story_body_en",
                                                    "story_image", "story_signature")}),
        ("الصفحة الرئيسية: بيانات عامة", {"fields": ("meta_description", "meta_description_en",
                                                     "footer_about", "footer_about_en")}),
    )

    def has_add_permission(self, request):
        return super().has_add_permission(request) and not SiteSettings.objects.exists()

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if db_field.name in SITE_APPEARANCE_FIELDS:
            kwargs["widget"] = forms.TextInput(attrs={"type": "color", "class": "site-color-input"})
        return super().formfield_for_dbfield(db_field, request, **kwargs)


@admin.register(PrivacyRequest)
class PrivacyRequestAdmin(admin.ModelAdmin):
    """طلبات الخصوصية: يتابعها مديرو المبيعات والمشرف (بيانات عملاء)."""

    list_display = ("kind", "name", "phone", "handled", "created_at")
    list_filter = ("kind", "handled")
    search_fields = ("name", "phone")
    readonly_fields = ("created_at",)

    def save_model(self, request, obj, form, change):
        from django.utils import timezone
        if obj.handled and obj.handled_at is None:
            obj.handled_at = timezone.now()
        super().save_model(request, obj, form, change)


# المستخدمون والمجموعات: للمشرف الأعلى فقط — لا إنشاء حسابات موظفين خارج هذا المسار.
admin.site.unregister(User)
admin.site.unregister(Group)


@admin.register(User)
class LockedUserAdmin(SuperuserOnlyMixin, UserAdmin):
    pass


@admin.register(Group)
class LockedGroupAdmin(SuperuserOnlyMixin, GroupAdmin):
    pass


@admin.register(LogEntry)
class AuditLogAdmin(SuperuserOnlyMixin, admin.ModelAdmin):
    """سجل تدقيق لتغييرات الأدمن: من غيّر ماذا ومتى. قراءة فقط، للمشرف الأعلى."""

    list_display = ("action_time", "user", "content_type", "object_repr", "action_flag")
    list_filter = ("action_flag", "content_type")
    search_fields = ("object_repr", "change_message", "user__username")
    date_hierarchy = "action_time"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Offer)
class OfferAdmin(admin.ModelAdmin):
    list_display = ("title", "project", "ends_at", "is_active", "live")
    list_filter = ("is_active",)
    autocomplete_fields = ("project",)

    @admin.display(boolean=True, description="ظاهر الآن")
    def live(self, obj):
        return obj.is_live()
