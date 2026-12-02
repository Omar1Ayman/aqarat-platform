import logging

from django.conf import settings
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render

audit_log = logging.getLogger("aqarat.audit")

from cms.models import AboutPage, FAQ, Feature, FinancingPartner, Page, ProcessStep, TeamMember, Testimonial, TrustStat
from core.models import SiteSettings
from core.security import rate_limit
from crm.forms import ContactForm
from properties.models import District, Project, Unit


def home(request):
    from core.models import SiteSettings

    projects = Project.public.all()
    site = SiteSettings.load()
    ld = {
        "@context": "https://schema.org",
        "@type": "Organization",
        "name": site.company_name_ar,
        "url": request.build_absolute_uri("/"),
        "telephone": site.phone,
    }
    if site.logo:
        ld["logo"] = request.build_absolute_uri(site.logo.url)
    from cms.models import HomeSection
    from properties.views import with_unit_stats
    from core.models import Offer
    from django.utils import timezone

    sections = list(HomeSection.objects.filter(is_visible=True))
    context = {
        "ld": jsonld_script(ld),
        "offer": (Offer.objects.filter(is_active=True, ends_at__gt=timezone.now())
                  .select_related("project").order_by("ends_at").first()),
        "sections": sections,
        "featured_projects": with_unit_stats(projects.filter(is_featured=True).select_related("district"))[:6],
        "latest_units": list(
            Unit.objects.filter(status=Unit.Status.AVAILABLE, project__is_published=True)
            .select_related("project", "project__district").prefetch_related("images")
            .order_by("-id")[:4]),
        "features": Feature.objects.filter(is_published=True),
        "trust_stats": TrustStat.objects.filter(is_published=True),
        "steps": ProcessStep.objects.filter(is_published=True),
        "districts": District.objects.filter(projects__is_published=True).distinct(),
        "hero_visible": any(sec.key == "hero" for sec in sections),
        "projects_count": projects.count(),
        "available_units": Unit.objects.filter(status=Unit.Status.AVAILABLE, project__is_published=True).count(),
        "faqs": FAQ.objects.filter(is_published=True)[:6],
        "testimonials": Testimonial.objects.filter(is_published=True)[:6],
        "partners": FinancingPartner.objects.filter(is_published=True)[:8],
        "contact_form": ContactForm(),
    }
    return render(request, "core/home.html", context)


def faq(request):
    return render(request, "core/faq.html", {"faqs": FAQ.objects.filter(is_published=True)})


def about(request):
    about_page = get_object_or_404(AboutPage, pk=1, is_published=True)
    from properties.views import with_unit_stats

    projects = Project.public
    return render(request, "core/about.html", {
        "about_page": about_page,
        "features": Feature.objects.filter(is_published=True),
        "trust_stats": TrustStat.objects.filter(is_published=True),
        "team_members": TeamMember.objects.filter(is_published=True),
        "featured_projects": with_unit_stats(
            projects.filter(is_featured=True).select_related("district")
        )[:3],
        "projects_count": projects.count(),
        "available_units": Unit.objects.filter(
            status=Unit.Status.AVAILABLE, project__is_published=True
        ).count(),
    })


def financing(request):
    return render(
        request,
        "core/financing.html",
        {"partners": FinancingPartner.objects.filter(is_published=True)},
    )


def page_detail(request, slug):
    return render(request, "cms/page.html", {"page": get_object_or_404(Page, slug=slug, is_published=True)})


@rate_limit("contact", limit=20, period=3600)
def contact(request):
    from core.security import honeypot_valid

    if request.method == "POST":
        if not honeypot_valid(request):
            return redirect("core:thanks")
        form = ContactForm(request.POST)
        if form.is_valid():
            form.save(request)
            return redirect("core:thanks")
    else:
        form = ContactForm()
    return render(request, "core/contact.html", {"form": form})


def thanks(request):
    return render(request, "crm/thanks.html")


def privacy(request):
    """سياسة الخصوصية: نص افتراضي واعٍ لنظام حماية البيانات الشخصية،
    ويُخصَّص لكل شركة من ملف القالب، مع نموذج طلبات أصحاب البيانات."""
    from .forms import PrivacyRequestForm
    return render(request, "core/privacy.html", {"privacy_form": PrivacyRequestForm()})


@rate_limit("privacy", limit=5, period=3600)
def privacy_request(request):
    """يستقبل طلبات التصدير/الحذف/التصحيح ويخطر الفريق بريدياً."""
    from django.contrib import messages
    from django.core.mail import send_mail
    from django.conf import settings as dj_settings

    from core.security import honeypot_valid
    from core.models import SiteSettings
    from .forms import PrivacyRequestForm

    if request.method != "POST":
        return redirect("core:privacy")
    if not honeypot_valid(request):
        return redirect("core:thanks")
    form = PrivacyRequestForm(request.POST)
    if form.is_valid():
        obj = form.save()
        recipients = []
        try:
            recipients = [e for e in [SiteSettings.load().email] if e]
        except Exception:  # pragma: no cover
            pass
        recipients = recipients or list(getattr(dj_settings, "LEAD_NOTIFY_EMAILS", []))
        if recipients:
            try:
                send_mail(
                    subject=f"طلب خصوصية جديد: {obj.get_kind_display()}",
                    message=(f"وصل طلب {obj.get_kind_display()} من {obj.name} (جوال {obj.phone}).\n"
                             f"تابعه من الأدمن قسم «طلبات الخصوصية»."),
                    from_email=getattr(dj_settings, "DEFAULT_FROM_EMAIL", None),
                    recipient_list=recipients,
                    fail_silently=True,
                )
            except Exception:  # pragma: no cover
                pass
        messages.success(request, "وصلنا طلبك وسنتواصل معك لإتمامه وفق سياسة الخصوصية.")
        return redirect("core:thanks")
    return render(request, "core/privacy.html", {"privacy_form": form}, status=422)


import json

from django.http import HttpResponse, JsonResponse


def robots_txt(request):
    lines = [
        "User-agent: *",
        "Allow: /",
        f"Disallow: /{settings.ADMIN_URL.rstrip('/')}/",
        "Disallow: /dashboard/",
        "Disallow: /accounts/",
        f"Sitemap: {request.build_absolute_uri('/sitemap.xml')}",
        "",
    ]
    return HttpResponse("\n".join(lines), content_type="text/plain; charset=utf-8")


def jsonld_script(data):
    """يرمّز بيانات منظمة بأمان داخل وسم script (كسر أي </script>)."""
    return json.dumps(data, ensure_ascii=False).replace("</", "<\\/")


def health(request):
    """فحص صحة للمراقبة: يتحقق من قاعدة البيانات."""
    from django.db import connection

    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        return JsonResponse({"status": "ok", "db": "ok"})
    except Exception as exc:  # pragma: no cover
        return JsonResponse({"status": "error", "db": str(exc)}, status=503)


@login_required
@rate_limit("mfa", limit=10, period=900)
def mfa_challenge(request):
    """صفحة إدخال رمز التحقق الثاني قبل دخول الأدمن / لوحة التحكم."""
    from django.utils.http import url_has_allowed_host_and_scheme
    from django.utils.translation import gettext as _

    from core.mfa import verify_totp
    from core.models import AdminMFA

    def _safe_next(value):
        """وجهة داخلية فقط: منع التحويل المفتوح عبر ?next=https://..."""
        if value and url_has_allowed_host_and_scheme(
                value, allowed_hosts={request.get_host()}, require_https=False):
            return value
        return "/"

    if not request.user.is_staff:
        return redirect("core:home")
    try:
        mfa = request.user.admin_mfa
    except AdminMFA.DoesNotExist:
        request.session["mfa_ok"] = True
        return redirect(_safe_next(request.GET.get("next")))
    next_url = _safe_next(request.POST.get("next") or request.GET.get("next"))
    error = None
    if request.method == "POST":
        if verify_totp(mfa.secret, request.POST.get("code", "")):
            request.session["mfa_ok"] = True
            audit_log.info("mfa_ok user=%s ip=%s", request.user.username,
                           request.META.get("REMOTE_ADDR"))
            return redirect(next_url)
        error = _("الرمز غير صحيح أو منتهي، حاول مجدداً.")
        audit_log.warning("mfa_fail user=%s ip=%s", request.user.username,
                          request.META.get("REMOTE_ADDR"))
    return render(request, "core/mfa.html", {"error": error, "next": next_url})


class _BrandMixin:
    """LoginView/LogoutView يضعان «site» (Django Sites) في السياق فيحجبان إعدادات
    الهوية القادمة من context processor. نعيدها هنا حتى تظهر هوية الشركة في الصفحة."""

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["site"] = SiteSettings.load()
        return ctx


def post_login_destination(user):
    """وجهة ما بعد تسجيل الدخول حسب الدور.

    فريق المبيعات (مجموعتا المبيعات أو superuser) إلى لوحة التحكم، وبقية
    الموظفين (staff) إلى لوحة الإدارة، وغيرهم إلى الصفحة الرئيسية — بدل
    إرسال الجميع إلى لوحة قد لا يملكون صلاحيتها فيقابلون 403.
    """
    from django.conf import settings
    from django.urls import reverse

    from crm.services import can_access_sales_dashboard

    if can_access_sales_dashboard(user):
        return reverse("dashboard:index")
    if user.is_authenticated and user.is_staff:
        return "/" + settings.ADMIN_URL
    return reverse("core:home")


class BrandedLoginView(_BrandMixin, auth_views.LoginView):
    def get_success_url(self):
        # يحترم ?next= الآمن أولاً، ثم يوجّه حسب الدور.
        redirect_url = self.get_redirect_url()
        if redirect_url:
            return redirect_url
        return post_login_destination(self.request.user)


class BrandedLogoutView(_BrandMixin, auth_views.LogoutView):
    pass
