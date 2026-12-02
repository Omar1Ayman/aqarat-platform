from django.contrib import admin

from .models import AboutPage, FAQ, ConstructionUpdate, Feature, ProcessStep, TrustStat, FinancingPartner, HomeSection, MediaAsset, Page, Post, TeamMember, Testimonial


@admin.register(Page)
class PageAdmin(admin.ModelAdmin):
    list_display = ("title", "slug", "is_published", "order")
    prepopulated_fields = {"slug": ("title",)}


@admin.register(AboutPage)
class AboutPageAdmin(admin.ModelAdmin):
    list_display = ("title", "is_published", "updated_at")
    fields = (
        ("title", "title_en"),
        ("intro", "intro_en"),
        ("body", "body_en"),
        "image",
        "signature",
        ("meta_description", "meta_description_en"),
        "is_published",
        "updated_at",
    )
    readonly_fields = ("updated_at",)

    def has_add_permission(self, request):
        return super().has_add_permission(request) and not AboutPage.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


for model in (FAQ, FinancingPartner, Testimonial, Feature, TrustStat, ProcessStep):
    admin.site.register(model, type("PubAdmin", (admin.ModelAdmin,), {
        "list_display": ("__str__", "is_published", "order"),
        "list_editable": ("is_published", "order"),
    }))


@admin.register(ConstructionUpdate)
class ConstructionUpdateAdmin(admin.ModelAdmin):
    list_display = ("title", "project", "percent", "date")
    list_filter = ("project",)


@admin.register(Post)
class PostAdmin(admin.ModelAdmin):
    list_display = ("title", "slug", "is_published", "published_at")
    list_filter = ("is_published",)
    search_fields = ("title", "body")


@admin.register(MediaAsset)
class MediaAssetAdmin(admin.ModelAdmin):
    list_display = ("title", "alt_text", "uploaded_at")
    search_fields = ("title", "alt_text")


@admin.register(HomeSection)
class HomeSectionAdmin(admin.ModelAdmin):
    list_display = ("key", "title", "background_thumb", "is_visible", "order")
    list_editable = ("title", "is_visible", "order")
    fields = ("key", "title", "background_image", "is_visible", "order")

    @admin.display(description="معاينة الخلفية")
    def background_thumb(self, obj):
        from django.utils.html import format_html
        if not obj.background_image:
            return "-"
        return format_html(
            '<img src="{}" alt="" style="height:38px;width:64px;object-fit:cover;border-radius:6px">',
            obj.background_image.url,
        )


@admin.register(TeamMember)
class TeamMemberAdmin(admin.ModelAdmin):
    list_display = ("name", "role", "is_published", "order")
    list_filter = ("is_published",)
    list_editable = ("is_published", "order")
    search_fields = ("name", "name_en", "role", "role_en")
