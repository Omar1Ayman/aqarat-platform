from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Sum
from django.db.models.functions import TruncDate
from django.shortcuts import render
from django.utils import timezone

from crm.models import Appointment, Campaign, FollowUp, Lead, WhatsAppClick
from crm.services import can_access_sales_dashboard, is_sales_manager, visible_leads
from properties.models import Project, Unit, UnitStatusHistory


def _require_dashboard(request):
    """لوحة التحكم لأعضاء فريق المبيعات فقط، وليس لأي حساب staff."""
    if not can_access_sales_dashboard(request.user):
        raise PermissionDenied


def _match_alerts(request, leads, days=7, max_leads=200):
    """أزواج (عميل، وحدة جديدة مناسبة) لعملاء هذا المندوب، من وحدات ظهرت متاحة آخر أسبوع."""
    from django.urls import reverse as _rev

    from crm import matching

    since = timezone.now() - timezone.timedelta(days=days)
    units = list(matching.available_units(since)[:60])
    if not units:
        return []
    active = list(leads.exclude(status__in=matching.CLOSED).select_related("unit", "project", "assigned_to")[:max_leads])
    sent = matching.sent_unit_ids([l.pk for l in active])
    out = []
    for lead in active:
        for m in matching.match_for_lead(lead, units, sent.get(lead.pk, set()), limit=1):
            url = request.build_absolute_uri(_rev("unit_detail", args=[m["unit"].pk]))
            text = matching.unit_message(lead, m["unit"], lead.assigned_to or request.user, url)
            out.append({"lead": lead, "wa": matching.wa_link(lead, text) if lead.consent_at else "", **m})
    out.sort(key=lambda r: -r["score"])
    return out


@login_required
def index(request):
    _require_dashboard(request)
    today = timezone.localdate()
    now = timezone.now()
    leads = visible_leads(request.user)
    followups = FollowUp.objects.filter(done=False).select_related("lead", "agent")
    if not is_sales_manager(request.user):
        followups = followups.filter(agent=request.user)

    by_status = list(leads.values("status").annotate(total=Count("id")).order_by("status"))
    status_labels = dict(Lead.Status.choices)
    for row in by_status:
        row["label"] = status_labels.get(row["status"], row["status"])

    by_source = list(leads.values("source").annotate(total=Count("id")).order_by("-total"))
    source_labels = dict(Lead.Source.choices)
    for row in by_source:
        row["label"] = source_labels.get(row["source"], row["source"])

    funnel_total = leads.count() or 1
    for row in by_status:
        row["percent"] = round(row["total"] * 100 / funnel_total)

    since = today - timezone.timedelta(days=13)
    daily = (
        leads.filter(created_at__date__gte=since)
        .annotate(day=TruncDate("created_at"))
        .values("day")
        .annotate(total=Count("id"))
        .order_by("day")
    )
    daily_map = {row["day"]: row["total"] for row in daily}
    daily_series = [
        {"day": (since + timezone.timedelta(days=i)).strftime("%m-%d"),
         "total": daily_map.get(since + timezone.timedelta(days=i), 0)}
        for i in range(14)
    ]
    daily_max = max([d["total"] for d in daily_series] + [1])

    appointments_today = Appointment.objects.filter(
        scheduled_at__date=today, status=Appointment.Status.SCHEDULED
    ).select_related("lead", "project")
    if not is_sales_manager(request.user):
        appointments_today = appointments_today.filter(lead__assigned_to=request.user)

    alerts = _match_alerts(request, leads)
    return render(
        request,
        "dashboard/index.html",
        {
            "match_alerts": alerts[:4], "match_alerts_total": len(alerts),
            "total_leads": leads.count(),
            "new_leads": leads.filter(status=Lead.Status.NEW).count(),
            "won_leads": leads.filter(status=Lead.Status.WON).count(),
            "today_leads": leads.filter(created_at__date=today).count(),
            "unassigned": leads.filter(assigned_to__isnull=True).exclude(
                status__in=[Lead.Status.WON, Lead.Status.LOST]).count(),
            "by_status": by_status,
            "by_source": by_source,
            "daily_series": daily_series,
            "daily_max": daily_max,
            "projects_count": Project.objects.filter(is_published=True).count(),
            "available_units": Unit.objects.filter(status=Unit.Status.AVAILABLE).count(),
            "sold_units": Unit.objects.filter(status=Unit.Status.SOLD).count(),
            "pipeline_value": leads.exclude(status__in=[Lead.Status.WON, Lead.Status.LOST])
            .aggregate(v=Sum("unit__price"))["v"] or 0,
            "recent_leads": leads.select_related("project", "assigned_to")[:10],
            "overdue_followups": followups.filter(due_at__lt=now).count(),
            "today_followups": followups.filter(due_at__date=today).order_by("due_at")[:8],
            "today_appointments": appointments_today[:8],
            "duplicate_leads": leads.filter(duplicate_of__isnull=False).count(),
            "recent_unit_changes": UnitStatusHistory.objects.select_related("unit", "unit__project", "changed_by")[:8],
        },
    )


@login_required
def reports(request):
    _require_dashboard(request)
    if not is_sales_manager(request.user):
        # تقارير الحملات والإنفاق للمدير فقط.
        raise PermissionDenied
    leads = Lead.objects.all()
    campaigns = []
    for campaign in Campaign.objects.all():
        matching = campaign.matching_leads()
        won = matching.filter(status=Lead.Status.WON).count()
        count = matching.count()
        campaigns.append({
            "obj": campaign,
            "leads": count,
            "won": won,
            "cpl": (campaign.spend / count) if count else None,
            "cpw": (campaign.spend / won) if won else None,
        })

    by_utm_source = list(
        leads.values("utm_source").annotate(total=Count("id")).order_by("-total")
    )
    for row in by_utm_source:
        row["label"] = row["utm_source"] or "(بدون مصدر / مباشر)"

    total_spend = sum(c["obj"].spend for c in campaigns)
    attributed = sum(c["leads"] for c in campaigns)

    return render(
        request,
        "dashboard/reports.html",
        {
            "campaigns": campaigns,
            "by_utm_source": by_utm_source,
            "total_spend": total_spend,
            "attributed": attributed,
            "overall_cpl": (total_spend / attributed) if attributed else None,
            "wa_clicks": WhatsAppClick.objects.count(),
            "wa_clicks_by_source": list(
                WhatsAppClick.objects.values("utm_source").annotate(total=Count("id")).order_by("-total")
            ),
            "duplicates": leads.filter(duplicate_of__isnull=False).count(),
        },
    )


# ======================================================================
# مساحة عمل المبيعات (CRM): قائمة العملاء، تفاصيل العميل، المتابعات، المواعيد
# كل العمليات مقيّدة بـ visible_leads: المندوب لا يرى ولا يعدّل إلا عملاءه.
# ======================================================================
import datetime as _dt

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views.decorators.http import require_POST

from crm.models import Activity, LeadNote, LostReason, MessageTemplate

from .forms import AppointmentForm, FollowUpForm, LeadCreateForm, NoteForm

OPEN_STATUSES = [Lead.Status.NEW, Lead.Status.CONTACTED, Lead.Status.QUALIFIED,
                 Lead.Status.VIEWING, Lead.Status.NEGOTIATION]
BOARD_ORDER = [Lead.Status.NEW, Lead.Status.CONTACTED, Lead.Status.QUALIFIED,
               Lead.Status.VIEWING, Lead.Status.NEGOTIATION, Lead.Status.WON, Lead.Status.LOST]


def _scoped_followups(user):
    qs = FollowUp.objects.select_related("lead", "agent")
    if not is_sales_manager(user):
        qs = qs.filter(agent=user, lead__in=visible_leads(user))
    return qs


def _scoped_appointments(user):
    qs = Appointment.objects.select_related("lead", "project", "unit", "lead__assigned_to")
    return qs.filter(lead__in=visible_leads(user))


def _agents():
    """المعروضون للإسناد: فريق المبيعات فقط (لا يُسند عميل لمن لا يراه)."""
    from crm.services import sales_assignable_users
    return sales_assignable_users().order_by("first_name", "username")


@login_required
def leads_list(request):
    _require_dashboard(request)
    manager = is_sales_manager(request.user)
    base = visible_leads(request.user).select_related("project", "unit", "assigned_to")
    q = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")
    source = request.GET.get("source", "")
    who = request.GET.get("who", "")
    view = request.GET.get("view", "list")
    qs = base
    if q:
        digits = "".join(ch for ch in q if ch.isdigit())
        cond = Q(name__icontains=q) | Q(email__icontains=q) | Q(project__name__icontains=q)
        if len(digits) >= 3:
            cond |= Q(phone__contains=digits)
        qs = qs.filter(cond)
    if source in dict(Lead.Source.choices):
        qs = qs.filter(source=source)
    if who == "unassigned" and manager:
        qs = qs.filter(assigned_to__isnull=True)
    elif who == "mine":
        qs = qs.filter(assigned_to=request.user)
    reason = request.GET.get("reason", "")
    if reason.isdigit():
        qs = qs.filter(status="lost", lost_reason_id=int(reason))
    elif reason == "none":
        qs = qs.filter(status="lost", lost_reason__isnull=True)
    # فلترة سريعة بالفترة (اليوم / آخر 7 أيام / آخر 30 يوماً) على تاريخ وصول العميل
    when = request.GET.get("when", "")
    now_local = timezone.localtime()
    if when == "today":
        qs = qs.filter(created_at__date=now_local.date())
    elif when == "7d":
        qs = qs.filter(created_at__gte=now_local - timezone.timedelta(days=7))
    elif when == "30d":
        qs = qs.filter(created_at__gte=now_local - timezone.timedelta(days=30))
    else:
        when = ""
    counts = {row["status"]: row["n"] for row in qs.values("status").annotate(n=Count("id"))}
    chips = [{"value": "", "label": "الكل", "n": sum(counts.values())}]
    chips += [{"value": v, "label": l, "n": counts.get(v, 0)} for v, l in Lead.Status.choices]
    if status == "open":
        qs = qs.filter(status__in=OPEN_STATUSES)
    elif status in dict(Lead.Status.choices):
        qs = qs.filter(status=status)

    # حرارة العميل تُحسب بالبايثون (لا حقل في القاعدة)؛ نعدّ فوق الأحدث 600 عميل مفتوح ونفلتر بالمعرّفات.
    temp = request.GET.get("temp", "")
    tcount = {"hot": 0, "warm": 0, "cold": 0}
    tids = {"hot": [], "warm": [], "cold": []}
    for lead in qs.exclude(status__in=("won", "lost")).order_by("-updated_at")[:600]:
        k = lead.temperature
        if k:
            tcount[k] += 1
            tids[k].append(lead.pk)
    temps = [{"key": k, "label": Lead.TEMP_LABELS[k], "n": tcount[k]} for k in ("hot", "warm", "cold")]
    if temp in tids:
        qs = qs.filter(pk__in=tids[temp])
    ctx = {"temp": temp, "temps": temps, "q": q, "status": status, "source": source, "who": who, "view": view, "manager": manager, "when": when,
           "chips": chips, "sources": Lead.Source.choices, "now": timezone.now(),
           "agents": _agents() if manager else [], "statuses": Lead.Status.choices,
           "lost_reasons": LostReason.objects.filter(is_active=True), "reason": reason}
    if view == "board":
        cols = []
        by_status = {}
        for lead in qs.order_by("-updated_at")[:300]:
            by_status.setdefault(lead.status, []).append(lead)
        labels = dict(Lead.Status.choices)
        for s in BOARD_ORDER:
            items = by_status.get(s, [])
            cols.append({"status": s, "label": labels[s], "leads": items, "n": counts.get(s, 0)})
        ctx["columns"] = cols
    else:
        page = Paginator(qs, 20).get_page(request.GET.get("page"))
        params = request.GET.copy()
        params.pop("page", None)
        ctx.update({"page": page, "qs": params.urlencode()})
    return render(request, "dashboard/leads.html", ctx)


@login_required
def lead_create(request):
    _require_dashboard(request)
    manager = is_sales_manager(request.user)
    form = LeadCreateForm(request.POST or None, manager=manager)
    if request.method == "POST" and form.is_valid():
        from crm.services import find_duplicate
        lead = form.save(commit=False)
        if not manager:
            lead.assigned_to = request.user
        lead.assignment_note = "يدوي"
        lead.save()
        dup = find_duplicate(lead)
        if dup is not None:
            lead.duplicate_of = dup
            lead.save(update_fields=["duplicate_of"])
            Activity.objects.create(lead=lead, text=f"يُحتمل أنه مكرر من العميل رقم {dup.pk} ({dup.name})")
        messages.success(request, "تمت إضافة العميل.")
        return redirect("dashboard:lead_detail", pk=lead.pk)
    return render(request, "dashboard/lead_form.html", {"form": form})


def _get_lead(request, pk):
    lead = visible_leads(request.user).select_related("project", "unit", "assigned_to", "duplicate_of").filter(pk=pk).first()
    if lead is None:
        raise Http404
    return lead


@login_required
def lead_detail(request, pk):
    _require_dashboard(request)
    lead = _get_lead(request, pk)
    manager = is_sales_manager(request.user)
    now = timezone.now()
    tab_forms = {
        "note": NoteForm(prefix="note"),
        "followup": FollowUpForm(prefix="fu", initial={"due_at": (now + _dt.timedelta(days=1)).replace(
            hour=10, minute=0, second=0, microsecond=0).astimezone(timezone.get_current_timezone()).strftime("%Y-%m-%dT%H:%M")}),
        "appointment": AppointmentForm(prefix="ap", lead=lead, initial={"project": lead.project_id, "unit": lead.unit_id}),
    }
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "note":
            f = NoteForm(request.POST, prefix="note")
            if f.is_valid():
                LeadNote.objects.create(lead=lead, author=request.user, text=f.cleaned_data["text"])
                if lead.first_contact_at is None:
                    lead.first_contact_at = timezone.now()
                    lead.save(update_fields=["first_contact_at"])
                Activity.objects.create(lead=lead, text=f"ملاحظة من {request.user.get_full_name() or request.user.username}")
                messages.success(request, "حُفظت الملاحظة.")
                return redirect("dashboard:lead_detail", pk=lead.pk)
            tab_forms["note"] = f
        elif action == "followup":
            f = FollowUpForm(request.POST, prefix="fu")
            if f.is_valid():
                fu = f.save(commit=False)
                fu.lead = lead
                fu.agent = lead.assigned_to or request.user
                fu.save()
                Activity.objects.create(lead=lead, text=f"متابعة جديدة: {fu.note}")
                messages.success(request, "أُضيفت المتابعة.")
                return redirect("dashboard:lead_detail", pk=lead.pk)
            tab_forms["followup"] = f
        elif action == "appointment":
            f = AppointmentForm(request.POST, prefix="ap", lead=lead)
            if f.is_valid():
                ap = f.save(commit=False)
                ap.lead = lead
                try:
                    ap.save()
                except ValidationError as exc:
                    f.add_error(None, exc.messages[0] if exc.messages else "تعذر حفظ الموعد")
                else:
                    if lead.status in (Lead.Status.NEW, Lead.Status.CONTACTED, Lead.Status.QUALIFIED):
                        lead.status = Lead.Status.VIEWING
                        lead.save()
                    Activity.objects.create(lead=lead, text=f"موعد معاينة: {ap.scheduled_at:%Y-%m-%d %H:%M}")
                    messages.success(request, "حُجز الموعد.")
                    return redirect("dashboard:lead_detail", pk=lead.pk)
            tab_forms["appointment"] = f
        elif action == "assign" and manager:
            posted = request.POST.get("agent") or ""
            agent = _agents().filter(pk=posted if posted.isdigit() else 0).first()
            if posted and agent is None:
                # محاولة إسناد لحساب خارج فريق المبيعات: تُرفض بدل أن تُقرأ كإلغاء إسناد.
                messages.error(request, "لا يمكن إسناد العميل لهذا الحساب؛ الإسناد لأعضاء فريق المبيعات فقط.")
                return redirect("dashboard:lead_detail", pk=lead.pk)
            lead.assigned_to = agent
            lead.assignment_note = "يدوي"
            lead.save()
            Activity.objects.create(lead=lead, text=f"أُسند يدوياً إلى {agent.get_full_name() or agent.username}" if agent else "أُلغي الإسناد")
            messages.success(request, "تم تحديث المسؤول.")
            return redirect("dashboard:lead_detail", pk=lead.pk)
        else:
            raise PermissionDenied
    from core.models import SiteSettings
    from crm.matching import lead_wa_phone
    wa_phone = lead_wa_phone(lead.phone)
    return render(request, "dashboard/lead_detail.html", {
        "unit_matches": _unit_matches(request, lead),
        "lead": lead, "manager": manager, "forms": tab_forms, "wa_phone": wa_phone,
        "notes": lead.notes.select_related("author")[:30],
        "activities": lead.activities.all()[:40],
        "followups": lead.followups.select_related("agent").all()[:20],
        "appointments": lead.appointments.select_related("project", "unit").all()[:20],
        "statuses": Lead.Status.choices, "agents": _agents() if manager else [],
        "pipeline": [(v, l) for v, l in Lead.Status.choices if v != Lead.Status.LOST],
        "now": now, "duplicates": lead.duplicates.all()[:5],
        "lost_reasons": LostReason.objects.filter(is_active=True),
        "msg_templates": _rendered_templates(lead, request.user),
    })


def _unit_matches(request, lead, limit=4):
    """وحدات مناسبة للعميل مع نص واتساب جاهز؛ زر الواتساب فقط لمن وافق على الخصوصية."""
    from crm import matching

    agent = lead.assigned_to or request.user
    rows = matching.match_for_lead(
        lead, matching.available_units(), matching.sent_unit_ids([lead.pk]).get(lead.pk, set()), limit)
    for r in rows:
        url = request.build_absolute_uri(reverse("unit_detail", args=[r["unit"].pk]))
        r["url"] = url
        r["text"] = matching.unit_message(lead, r["unit"], agent, url)
        r["wa"] = matching.wa_link(lead, r["text"]) if lead.consent_at else ""
    return rows


@login_required
@require_POST
def lead_unit_sent(request, pk):
    """يسجل في السجل الزمني أن المندوب أرسل/نسخ وحدة مقترحة، فلا تُقترح مرة ثانية."""
    _require_dashboard(request)
    lead = _get_lead(request, pk)
    unit = Unit.objects.filter(pk=request.POST.get("unit") or 0).select_related("project").first()
    if unit is None:
        return JsonResponse({"ok": False}, status=400)
    channel = "واتساب" if request.POST.get("channel") == "whatsapp" else "نسخ الرابط"
    if lead.first_contact_at is None:
        lead.first_contact_at = timezone.now()
        lead.save(update_fields=["first_contact_at"])
    who = request.user.get_full_name() or request.user.username
    Activity.objects.create(
        lead=lead, text=f"اقتراح وحدة {unit.project.name} - {unit.unit_number} ({channel}) بواسطة {who} [وحدة#{unit.pk}]"[:300])
    return JsonResponse({"ok": True})


def _rendered_templates(lead, user):
    from crm.services import render_template_text, template_context

    ctx = template_context(lead, agent=lead.assigned_to or user)
    return [{"id": t.pk, "title": t.title, "category": t.get_category_display(),
             "text": render_template_text(t.body, ctx)}
            for t in MessageTemplate.objects.filter(is_active=True)]


@login_required
@require_POST
def lead_template_used(request, pk):
    """يسجل في السجل الزمني أن المندوب استخدم قالباً ويعد ذلك أول تواصل."""
    _require_dashboard(request)
    lead = _get_lead(request, pk)
    tpl = MessageTemplate.objects.filter(pk=request.POST.get("template") or 0).first()
    channel = "واتساب" if request.POST.get("channel") == "whatsapp" else "نسخ"
    if tpl is None:
        return JsonResponse({"ok": False}, status=400)
    if lead.first_contact_at is None:
        lead.first_contact_at = timezone.now()
        lead.save(update_fields=["first_contact_at"])
    who = request.user.get_full_name() or request.user.username
    Activity.objects.create(lead=lead, text=f"رسالة من قالب «{tpl.title}» ({channel}) بواسطة {who}"[:300])
    return JsonResponse({"ok": True})


@login_required
@require_POST
def lead_status(request, pk):
    """تغيير الحالة (من اللوحة أو التفاصيل). يرد JSON لطلبات fetch وإلا يعيد التوجيه."""
    _require_dashboard(request)
    lead = _get_lead(request, pk)
    new = request.POST.get("status", "")
    wants_json = request.headers.get("x-requested-with") == "fetch"
    if new not in dict(Lead.Status.choices):
        if wants_json:
            return JsonResponse({"ok": False}, status=400)
        messages.error(request, "حالة غير صالحة.")
        return redirect("dashboard:lead_detail", pk=lead.pk)
    if new == Lead.Status.LOST:
        reason = LostReason.objects.filter(pk=request.POST.get("lost_reason") or 0, is_active=True).first()
        if reason is None:
            if wants_json:
                return JsonResponse({"ok": False, "error": "reason_required"}, status=400)
            messages.error(request, "اختر سبب الخسارة أولاً.")
            return redirect("dashboard:lead_detail", pk=lead.pk)
        lead.lost_reason = reason
        lead.lost_note = request.POST.get("lost_note", "").strip()[:300]
    lead.status = new
    lead.save()
    if wants_json:
        return JsonResponse({"ok": True, "status": new, "label": lead.get_status_display()})
    messages.success(request, f"الحالة الآن: {lead.get_status_display()}")
    return redirect("dashboard:lead_detail", pk=lead.pk)


@login_required
def followups(request):
    _require_dashboard(request)
    now = timezone.now()
    today = timezone.localdate()
    open_qs = _scoped_followups(request.user).filter(done=False).order_by("due_at")
    overdue, today_list, upcoming = [], [], []
    for f in open_qs[:200]:
        if f.due_at < now and timezone.localtime(f.due_at).date() != today:
            overdue.append(f)
        elif timezone.localtime(f.due_at).date() == today:
            today_list.append(f)
        else:
            upcoming.append(f)
    done = _scoped_followups(request.user).filter(done=True).order_by("-done_at")[:8]
    return render(request, "dashboard/followups.html", {
        "overdue": overdue, "today_list": today_list, "upcoming": upcoming, "done": done, "now": now,
        "total_open": len(overdue) + len(today_list) + len(upcoming),
    })


@login_required
@require_POST
def followup_done(request, pk):
    _require_dashboard(request)
    fu = get_object_or_404(_scoped_followups(request.user), pk=pk)
    fu.done = not fu.done if request.POST.get("undo") else True
    fu.done_at = timezone.now() if fu.done else None
    fu.save()
    if fu.done:
        Activity.objects.create(lead=fu.lead, text=f"أُنجزت المتابعة: {fu.note}")
    if request.headers.get("x-requested-with") == "fetch":
        return JsonResponse({"ok": True, "done": fu.done})
    messages.success(request, "تم تحديث المتابعة.")
    return redirect(request.POST.get("back") if (request.POST.get("back") or "").startswith("/dashboard/") else "dashboard:followups")


@login_required
def appointments(request):
    _require_dashboard(request)
    now = timezone.now()
    start = timezone.localtime(now).replace(hour=0, minute=0, second=0, microsecond=0)
    qs = _scoped_appointments(request.user).filter(scheduled_at__gte=start).exclude(
        status=Appointment.Status.CANCELLED).order_by("scheduled_at")[:120]
    days = []
    for a in qs:
        d = timezone.localtime(a.scheduled_at).date()
        if not days or days[-1]["date"] != d:
            days.append({"date": d, "items": [], "is_today": d == timezone.localdate()})
        days[-1]["items"].append(a)
    past = _scoped_appointments(request.user).filter(scheduled_at__lt=start).order_by("-scheduled_at")[:8]
    return render(request, "dashboard/appointments.html", {
        "days": days, "past": past, "now": now, "statuses": Appointment.Status.choices,
        "scheduled_status": Appointment.Status.SCHEDULED,
    })


@login_required
@require_POST
def appointment_status(request, pk):
    _require_dashboard(request)
    ap = get_object_or_404(_scoped_appointments(request.user), pk=pk)
    new = request.POST.get("status", "")
    if new not in dict(Appointment.Status.choices):
        return HttpResponseBadRequest("invalid status")
    ap.status = new
    ap.save()
    Activity.objects.create(lead=ap.lead, text=f"حالة الموعد: {ap.get_status_display()}")
    messages.success(request, "تم تحديث الموعد.")
    return redirect("dashboard:appointments")
