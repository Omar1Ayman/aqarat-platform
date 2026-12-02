from urllib.parse import urlencode

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render

from core.models import SiteSettings
from core.security import honeypot_valid, rate_limit
from properties.models import Project, Unit
from .forms import BookingForm, WhatsAppCaptureForm
from .models import WhatsAppClick


@rate_limit("lead", limit=20, period=3600)
def book_viewing(request, slug):
    project = get_object_or_404(Project.public, slug=slug)
    if request.method == "POST":
        if not honeypot_valid(request):
            return redirect("core:thanks")
        form = BookingForm(request.POST, project=project)
        if form.is_valid():
            form.save(request)
            if form.cleaned_data.get("preferred_date"):
                messages.success(request, "تم حجز موعد معاينتك، وسنؤكده معك قريباً.")
            else:
                messages.success(request, "استلمنا طلبك، وبيتواصل معك فريق المبيعات قريباً.")
            return redirect("core:thanks")
    else:
        form = BookingForm(project=project)
    return render(request, "crm/booking.html", {"project": project, "form": form})


def slots_api(request):
    """خانات المعاينة الحرة (GET فقط): يوم + مشروع → ساعات متاحة للمندوب المعني.

    لا يكشف إلا متاح/محجوز، بدون أي بيانات عن العملاء أو المواعيد.
    """
    import datetime

    from django.http import JsonResponse
    from django.utils import timezone

    from .services import free_slots_for_agent, pick_agent_for

    project = Project.public.filter(
        slug=request.GET.get("project", "")).first()
    try:
        day = datetime.date.fromisoformat(request.GET.get("date", ""))
    except ValueError:
        return JsonResponse({"slots": []})
    site = SiteSettings.load()
    today = timezone.localdate()
    if day < today or day > today + datetime.timedelta(days=site.viewing_days_ahead):
        return JsonResponse({"slots": []})
    agent = pick_agent_for(project)
    free = free_slots_for_agent(agent, day, site.viewing_slot_start, site.viewing_slot_end)
    return JsonResponse({"slots": [f"{hour:02d}:00" for hour in free]})


def _wa_url(number, text):
    return f"https://wa.me/{number}?{urlencode({'text': text})}"


@rate_limit("wa", limit=30, period=3600)
def wa_capture(request, slug):
    """يحفظ الـ lead أولاً ثم يحوّل إلى واتساب برسالة معبأة مسبقاً."""
    project = get_object_or_404(Project.public, slug=slug)
    unit = None
    unit_id = request.GET.get("unit")
    if unit_id and unit_id.isdigit():
        unit = Unit.objects.filter(pk=int(unit_id), project=project).first()
    site = SiteSettings.load()

    if request.method == "POST":
        if not site.whatsapp_number:
            return redirect("crm:book", slug=project.slug)
        if not honeypot_valid(request):
            site = SiteSettings.load()
            return redirect(_wa_url(site.whatsapp_number, f"أهلاً، أرغب بالاستفسار عن {project.name}"))
        form = WhatsAppCaptureForm(request.POST)
        if form.is_valid():
            lead = form.save(project=project, unit=unit, request=request)
            text = f"أهلاً، أنا {lead.name}. أرغب بالاستفسار عن {project.name}"
            if unit:
                text += f" - وحدة {unit.unit_number}"
            return redirect(_wa_url(site.whatsapp_number, text))
    else:
        if not site.whatsapp_number:
            return redirect("crm:book", slug=project.slug)
        form = WhatsAppCaptureForm()
    return render(request, "crm/wa_capture.html", {"project": project, "unit": unit, "form": form})


def wa_skip(request, slug):
    """تحويل مباشر لواتساب مع تسجيل نقرة مجهولة للقياس."""
    project = get_object_or_404(Project.public, slug=slug)
    unit = None
    unit_id = request.GET.get("unit")
    if unit_id and unit_id.isdigit():
        unit = Unit.objects.filter(pk=int(unit_id), project=project).first()
    WhatsAppClick.objects.create(
        project=project, unit=unit,
        utm_source=request.GET.get("utm_source", ""),
        utm_medium=request.GET.get("utm_medium", ""),
        utm_campaign=request.GET.get("utm_campaign", ""),
    )
    site = SiteSettings.load()
    if not site.whatsapp_number:
        return redirect("crm:book", slug=project.slug)
    return redirect(_wa_url(site.whatsapp_number, f"أهلاً، أرغب بالاستفسار عن {project.name}"))


import json

from django.conf import settings
from django.http import HttpResponse, HttpResponseBadRequest, HttpResponseForbidden, JsonResponse
from django.views.decorators.csrf import csrf_exempt

from .services import ingest_whatsapp_payload


def _valid_meta_signature(request):
    """يتحقق من توقيع Meta للويب هوك (X-Hub-Signature-256 = HMAC-SHA256
    لجسم الطلب الخام بمفتاح WA_APP_SECRET). بدون السر المضبوط تُرفض الطلبات."""
    import hashlib
    import hmac

    app_secret = getattr(settings, "WA_APP_SECRET", "")
    if not app_secret:
        return False
    header = request.headers.get("X-Hub-Signature-256", "")
    if not header.startswith("sha256="):
        return False
    expected = hmac.new(app_secret.encode(), request.body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(header[7:], expected)


@csrf_exempt
def whatsapp_webhook(request):
    """ويب هوك WhatsApp Business Platform (Cloud API).

    التحقق (GET) والتوكن يُضبطان من متغيرات البيئة WA_VERIFY_TOKEN وما يليه،
    ولا تُحفظ أي بيانات اعتماد في الكود. طلبات POST تُقبل فقط بتوقيع Meta
    الصحيح (WA_APP_SECRET) — حمولة بلا توقيع كانت تنشئ leads مزوّرة.
    زر «استفسر واتساب» (wa.me) يبقى هو البديل الاحتياطي الدائم.
    """
    verify_token = getattr(settings, "WA_VERIFY_TOKEN", "")
    if request.method == "GET":
        if (verify_token
                and request.GET.get("hub.mode") == "subscribe"
                and request.GET.get("hub.verify_token") == verify_token):
            return HttpResponse(request.GET.get("hub.challenge", ""))
        return HttpResponseForbidden("Invalid verify token")
    if request.method == "POST":
        if not _valid_meta_signature(request):
            return HttpResponseForbidden("Invalid or missing signature")
        try:
            payload = json.loads(request.body.decode("utf-8") or "{}")
        except (json.JSONDecodeError, UnicodeDecodeError):
            return HttpResponseBadRequest("Invalid JSON")
        created = ingest_whatsapp_payload(payload)
        return JsonResponse({"ok": True, "created": created})
    return HttpResponseBadRequest("Unsupported method")
