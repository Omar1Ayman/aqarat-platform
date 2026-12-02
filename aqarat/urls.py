from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.sitemaps.views import sitemap
from django.urls import include, path

from django.contrib.auth import views as auth_views

from core.sitemaps import PostSitemap, ProjectSitemap, StaticSitemap
from core.views import BrandedLoginView, BrandedLogoutView, health, robots_txt
from core.security import rate_limit
from crm.views import whatsapp_webhook
from properties.views import calculators, compare, favorites_api, favorites_page, search_api

sitemaps = {"static": StaticSitemap, "projects": ProjectSitemap, "posts": PostSitemap}

urlpatterns = [
    path("i18n/", include("django.conf.urls.i18n")),
    # حماية دخول الأدمن: 10 محاولات / 15 دقيقة لكل IP
    path(settings.ADMIN_URL.rstrip("/") + "/login/",
         rate_limit("admin_login", limit=10, period=900)(admin.site.login)),
    path(settings.ADMIN_URL, admin.site.urls),
    # تحديد معدل محاولات الدخول: 10 محاولات / 15 دقيقة لكل IP (يُطابَق أولاً)
    path("accounts/login/", rate_limit("login", limit=10, period=900)(
        BrandedLoginView.as_view()), name="login"),
    path("accounts/logout/", BrandedLogoutView.as_view(), name="logout"),
    # استعادة/تغيير كلمة المرور: بلا حد كانت تسمح بإغراق بريد أي موظف برسائل
    # الاستعادة (email bombing) وتخميناً آلياً لكلمة المرور الحالية.
    # 5 طلبات / ساعة لكل IP للاستعادة، و10 محاولات / 15 دقيقة للتغيير.
    path("accounts/password_reset/", rate_limit("pw_reset", limit=5, period=3600)(
        auth_views.PasswordResetView.as_view()), name="password_reset"),
    path("accounts/password_change/", rate_limit("pw_change", limit=10, period=900)(
        auth_views.PasswordChangeView.as_view()), name="password_change"),
    path("accounts/", include("django.contrib.auth.urls")),
    path("", include("core.urls")),
    path("projects/", include("properties.urls")),
    path("units/", include("properties.urls_units")),
    path("api/search/", search_api, name="search_api"),
    path("compare/", compare, name="compare"),
    path("calculators/", calculators, name="calculators"),
    path("favorites/", favorites_page, name="favorites"),
    path("api/favorites/", favorites_api, name="favorites_api"),
    path("blog/", include("cms.urls")),
    path("leads/", include("crm.urls")),
    path("dashboard/", include("dashboard.urls")),
    path("webhooks/whatsapp/", whatsapp_webhook, name="wa_webhook"),
    path("sitemap.xml", sitemap, {"sitemaps": sitemaps}, name="sitemap"),
    path("robots.txt", robots_txt, name="robots"),
    path("health/", health, name="health"),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
