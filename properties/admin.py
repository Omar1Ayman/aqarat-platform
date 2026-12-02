from django.contrib import admin

from .models import (Building, District, Floor, FloorPlan, MediaTour, NearbyPlace,
                     PaymentPlan, Project, ProjectImage, Unit, UnitImage, UnitStatusHistory)
from .services import change_unit_status


class ProjectImageInline(admin.TabularInline):
    model = ProjectImage
    extra = 1


class UnitImageInline(admin.TabularInline):
    model = UnitImage
    extra = 3
    fields = ("image", "caption", "order")


class FloorPlanInline(admin.TabularInline):
    model = FloorPlan
    extra = 1


class UnitInline(admin.TabularInline):
    model = Unit
    extra = 0
    fields = ("unit_number", "unit_type", "floor", "bedrooms", "area_sqm", "price", "status")


class FloorInline(admin.TabularInline):
    model = Floor
    extra = 1


@admin.register(Building)
class BuildingAdmin(admin.ModelAdmin):
    list_display = ("name", "project", "order")
    list_filter = ("project",)
    inlines = [FloorInline]


class MediaTourInline(admin.TabularInline):
    model = MediaTour
    extra = 0
    fields = ("title", "kind", "embed_url", "unit", "order", "is_published")


class NearbyPlaceInline(admin.TabularInline):
    model = NearbyPlace
    extra = 0


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ("name", "district", "status", "completion_percent", "starting_price", "is_featured", "is_published", "licence_state")
    list_filter = ("status", "district", "is_featured", "is_published")
    search_fields = ("name", "district__name")
    prepopulated_fields = {"slug": ("name_en_hint",)} if False else {}
    inlines = [ProjectImageInline, FloorPlanInline, UnitInline, MediaTourInline, NearbyPlaceInline]

    @admin.display(description="الترخيص")
    def licence_state(self, obj):
        if not (obj.rega_licence or obj.wafi_licence):
            return "بلا ترخيص - لن يُنشر"
        if obj.licence_expired:
            return f"منتهٍ في {obj.licence_expiry} - مخفي تلقائياً"
        if obj.licence_expiry:
            return f"ساري حتى {obj.licence_expiry}"
        return "مسجّل"


@admin.register(MediaTour)
class MediaTourAdmin(admin.ModelAdmin):
    list_display = ("title", "kind", "project", "unit", "is_published", "order")
    list_filter = ("kind", "is_published", "project")
    search_fields = ("title", "embed_url")


@admin.register(NearbyPlace)
class NearbyPlaceAdmin(admin.ModelAdmin):
    list_display = ("name", "project", "category")
    list_filter = ("category", "project")
    search_fields = ("name",)


@admin.register(Unit)
class UnitAdmin(admin.ModelAdmin):
    list_display = ("unit_number", "project", "unit_type", "bedrooms", "area_sqm", "price", "status")
    list_filter = ("status", "unit_type", "project")
    search_fields = ("unit_number", "project__name")
    # الحالة ليست list_editable: تعديلها من القائمة كان يتخطى change_unit_status
    # فيضيع سجل التدقيق (UnitStatusHistory) وقواعد الانتقال المسموحة.
    list_editable = ("price",)
    actions = ["mark_available", "mark_reserved", "mark_sold"]
    inlines = [UnitImageInline]

    def save_model(self, request, obj, form, change):
        """أي تغيير حالة من نموذج الأدمن يمر بالخدمة حتى يبقى سجل التدقيق مكتملاً."""
        from django.contrib import messages
        from django.core.exceptions import ValidationError as DjangoValidationError

        from .services import change_unit_status

        new_status = form.cleaned_data.get("status") if change else None
        if change and "status" in (form.changed_data or []):
            old_status = Unit.objects.filter(pk=obj.pk).values_list("status", flat=True).first()
            if old_status is not None and old_status != new_status:
                # احفظ باقي الحقول بالحالة القديمة، ثم نفّذ الانتقال المدقق.
                obj.status = old_status
                super().save_model(request, obj, form, change)
                try:
                    change_unit_status(obj.pk, new_status, user=request.user,
                                       reason="تعديل من نموذج الأدمن")
                    self.message_user(request, "تم تغيير حالة الوحدة وتوثيقها في سجل الحالات.")
                except DjangoValidationError as exc:
                    self.message_user(request,
                                      f"حُفظت الوحدة لكن تعذر تغيير الحالة: {'; '.join(exc.messages)}",
                                      level=messages.ERROR)
                return
        super().save_model(request, obj, form, change)

    def _transition(self, request, queryset, status, label):
        from django.core.exceptions import ValidationError
        done, failed = 0, 0
        for unit in queryset:
            try:
                change_unit_status(unit.pk, status, user=request.user, reason=f"إجراء أدمن: {label}")
                done += 1
            except ValidationError:
                failed += 1
        self.message_user(request, f"{label}: نجح {done}" + (f"، تعذّر {failed} (انتقال غير مسموح)" if failed else ""))

    @admin.action(description="تحديد كمتاحة")
    def mark_available(self, request, queryset):
        self._transition(request, queryset, Unit.Status.AVAILABLE, "متاحة")

    @admin.action(description="تحديد كمحجوزة")
    def mark_reserved(self, request, queryset):
        self._transition(request, queryset, Unit.Status.RESERVED, "محجوزة")

    @admin.action(description="تحديد كمباعة")
    def mark_sold(self, request, queryset):
        self._transition(request, queryset, Unit.Status.SOLD, "مباعة")


@admin.register(District)
class DistrictAdmin(admin.ModelAdmin):
    list_display = ("name", "city", "slug")
    prepopulated_fields = {"slug": ("name",)}


class UnitStatusHistoryAdmin(admin.ModelAdmin):
    list_display = ("unit", "old_status", "new_status", "changed_by", "reason", "created_at")
    list_filter = ("new_status", "created_at")
    readonly_fields = [f.name for f in UnitStatusHistory._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


admin.site.register(UnitStatusHistory, UnitStatusHistoryAdmin)


@admin.register(PaymentPlan)
class PaymentPlanAdmin(admin.ModelAdmin):
    list_display = ("name", "project", "down_payment_percent", "months", "is_active", "order")
    list_filter = ("is_active", "project")
