"""مركز الإدارة: لوحة المدير (أداء الفريق، سرعة الاستجابة، التنبيهات، التدقيق)
واستيراد/تصدير العملاء والإجراءات الجماعية. كلها للمدير و superuser فقط."""
import csv
import datetime as dt
import io

from django.conf import settings
from django.contrib import messages
from django.contrib.admin.models import LogEntry
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import connection
from django.db.models import Avg, Count, DurationField, ExpressionWrapper, F, Q, Sum
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from crm.models import Activity, FollowUp, Lead, LostReason
from crm.services import (find_duplicate, hot_leads_without_followup,
                          is_sales_manager, visible_leads)
from core.forms import DARK_COLOR_FIELDS, LIGHT_COLOR_FIELDS, BRAND_COLOR_FIELDS, SiteAppearanceForm
from core.models import PrivacyRequest, SiteSettings
from properties.models import Project, Unit

OPEN = ["new", "contacted", "qualified", "viewing", "negotiation"]
PERIODS = {"7": 7, "30": 30, "90": 90}


def _manager(request):
    if not is_sales_manager(request.user):
        raise PermissionDenied


def _agents():
    """فريق المبيعات فقط: يُستخدم في الإسناد وإحصاءات الأداء."""
    from crm.services import sales_assignable_users
    return sales_assignable_users().order_by("first_name", "username")


def _delta(cur, prev):
    if not prev:
        return None
    return round((cur - prev) * 100 / prev)


def _fmt_hours(td):
    if td is None:
        return None
    mins = td.total_seconds() / 60
    if mins < 90:
        return f"{round(mins)} دقيقة"
    hours = mins / 60
    if hours < 48:
        return f"{hours:.1f} ساعة"
    return f"{hours / 24:.1f} يوم"


def _avg_response(qs):
    """متوسط زمن أول تواصل (يحسب في بايثون لتوافق SQLite وPostgreSQL)."""
    rows = qs.filter(first_contact_at__isnull=False).values_list("created_at", "first_contact_at")[:5000]
    deltas = [(b - a).total_seconds() for a, b in rows if b >= a]
    if not deltas:
        return None
    return dt.timedelta(seconds=sum(deltas) / len(deltas))


@login_required
def control_center(request):
    _manager(request)
    key = request.GET.get("p", "30")
    days = PERIODS.get(key, 30)
    key = str(days)
    now = timezone.now()
    start = now - dt.timedelta(days=days)
    prev_start = start - dt.timedelta(days=days)
    leads = Lead.objects.all()
    cur = leads.filter(created_at__gte=start)
    prev = leads.filter(created_at__gte=prev_start, created_at__lt=start)

    n_cur, n_prev = cur.count(), prev.count()
    won_cur = cur.filter(status="won").count()
    won_prev = prev.filter(status="won").count()
    conv = round(won_cur * 100 / n_cur, 1) if n_cur else 0
    conv_prev = round(won_prev * 100 / n_prev, 1) if n_prev else 0
    revenue = cur.filter(status="won").aggregate(v=Sum("unit__price"))["v"] or 0
    response = _avg_response(cur)
    response_prev = _avg_response(prev)

    # قمع التحويل: كم عميل وصل لكل مرحلة (مرحلة أو أبعد) من عملاء الفترة
    order = ["new", "contacted", "qualified", "viewing", "negotiation", "won"]
    labels = dict(Lead.Status.choices)
    counts = {r["status"]: r["n"] for r in cur.values("status").annotate(n=Count("id"))}
    funnel, running = [], 0
    for st in reversed(order):
        running += counts.get(st, 0)
        funnel.append({"status": st, "label": labels[st], "n": running})
    funnel.reverse()
    top = funnel[0]["n"] or 1
    for f in funnel:
        f["pct"] = round(f["n"] * 100 / top)
    lost = counts.get("lost", 0)

    # أداء المندوبين
    overdue_by_agent = dict(
        FollowUp.objects.filter(done=False, due_at__lt=now).values_list("agent_id").annotate(n=Count("id")))
    team = []
    for u in _agents():
        mine = leads.filter(assigned_to=u)
        cur_u = mine.filter(created_at__gte=start)
        won_u = cur_u.filter(status="won").count()
        n_u = cur_u.count()
        team.append({
            "user": u, "open": mine.filter(status__in=OPEN).count(), "new": n_u, "won": won_u,
            "conv": round(won_u * 100 / n_u) if n_u else None,
            "overdue": overdue_by_agent.get(u.pk, 0),
            "response": _fmt_hours(_avg_response(cur_u)),
        })
    team.sort(key=lambda r: (-r["won"], -r["new"]))
    max_won = max([t["won"] for t in team] + [1])

    # أداء المصادر
    sources = []
    for row in cur.values("source").annotate(n=Count("id"), w=Count("id", filter=Q(status="won"))).order_by("-n"):
        sources.append({"label": dict(Lead.Source.choices).get(row["source"], row["source"]), "source": row["source"],
                        "n": row["n"], "won": row["w"], "conv": round(row["w"] * 100 / row["n"]) if row["n"] else 0})

    lost_rows = list(cur.filter(status="lost").values("lost_reason__name", "lost_reason_id")
                     .annotate(n=Count("id")).order_by("-n"))
    lost_total = sum(r["n"] for r in lost_rows) or 1
    lost_reasons = [{"id": r["lost_reason_id"], "name": r["lost_reason__name"] or "غير محدد", "n": r["n"],
                     "pct": round(r["n"] * 100 / lost_total)} for r in lost_rows]

    # تنبيهات تحتاج تصرفاً
    today = timezone.localdate()
    alerts = []
    uncontacted = leads.filter(status="new", first_contact_at__isnull=True,
                               created_at__lt=now - dt.timedelta(hours=1)).count()
    if uncontacted:
        alerts.append(("danger", f"{uncontacted} عميل جديد لم يُتواصل معه منذ أكثر من ساعة",
                       "dashboard:leads", "?status=new"))
    unassigned = leads.filter(assigned_to__isnull=True, status__in=OPEN).count()
    if unassigned:
        alerts.append(("warn", f"{unassigned} عميل مفتوح بلا مسؤول", "dashboard:leads", "?who=unassigned"))
    overdue = FollowUp.objects.filter(done=False, due_at__lt=now).count()
    if overdue:
        alerts.append(("warn", f"{overdue} متابعة متأخرة عبر الفريق", "dashboard:followups", ""))
    pending_priv = PrivacyRequest.objects.filter(handled=False).count()
    if pending_priv:
        alerts.append(("danger", f"{pending_priv} طلب خصوصية بانتظار المعالجة (مهلة نظامية)",
                       "admin:core_privacyrequest_changelist", ""))
    s = SiteSettings.objects.first()
    if s:
        for label, d in (("REGA", s.rega_licence_expiry), ("وافي", s.wafi_licence_expiry)):
            if d is not None:
                left = (d - today).days
                if left < 0:
                    alerts.append(("danger", f"ترخيص {label} منتهٍ منذ {-left} يوماً", "admin:core_sitesettings_changelist", ""))
                elif left <= 60:
                    alerts.append(("warn", f"ترخيص {label} ينتهي بعد {left} يوماً", "admin:core_sitesettings_changelist", ""))
    no_cover = Project.objects.filter(is_published=True, cover="").count()
    if no_cover:
        alerts.append(("info", f"{no_cover} مشروع منشور بلا صورة رئيسية", "admin:properties_project_changelist", ""))
    dup = leads.filter(duplicate_of__isnull=False, status__in=OPEN).count()
    if dup:
        alerts.append(("info", f"{dup} عميل مفتوح يُحتمل أنه مكرر", "dashboard:leads", ""))
    hot_nofu = hot_leads_without_followup(leads)
    if hot_nofu:
        alerts.append(("danger", f"{len(hot_nofu)} عميل ساخن بلا متابعة مجدولة — فرص شراء قد تضيع",
                       "dashboard:executive", "#hot-open"))

    audit = LogEntry.objects.select_related("user", "content_type").order_by("-action_time")[:10]
    recent_activity = Activity.objects.select_related("lead").order_by("-created_at")[:8]
    system = {
        "db": connection.vendor, "debug": settings.DEBUG,
        "leads": Lead.objects.count(), "projects": Project.objects.count(),
        "units": Unit.objects.count(), "users": _agents().count(),
        "admin_url": "/" + settings.ADMIN_URL,
    }
    return render(request, "dashboard/control.html", {
        "period": key, "days": days, "n_cur": n_cur, "n_delta": _delta(n_cur, n_prev),
        "won_cur": won_cur, "won_delta": _delta(won_cur, won_prev), "conv": conv, "conv_prev": conv_prev,
        "revenue": revenue, "response": _fmt_hours(response), "response_prev": _fmt_hours(response_prev),
        "funnel": funnel, "lost": lost, "team": team, "max_won": max_won, "sources": sources,
        "alerts": alerts, "audit": audit, "recent_activity": recent_activity, "system": system,
        "uncontacted": uncontacted, "lost_reasons": lost_reasons,
    })


@login_required
def executive_summary(request):
    """ملخص الإدارة: صفحة واحدة نظيفة تعرض أداء المبيعات بشكل صالح للعرض
    على إدارة أي شركة — مؤشرات الفترة، جدول المندوبين (عملاء / سرعة أول
    تواصل / تحويل)، والعملاء الساخنون بلا متابعة مجدولة مع قيمتهم."""
    _manager(request)
    key = request.GET.get("p", "30")
    days = PERIODS.get(key, 30)
    key = str(days)
    now = timezone.now()
    start = now - dt.timedelta(days=days)
    leads = Lead.objects.all()
    cur = leads.filter(created_at__gte=start)

    n_cur = cur.count()
    won_cur = cur.filter(status="won").count()
    conv = round(won_cur * 100 / n_cur, 1) if n_cur else 0
    revenue = cur.filter(status="won").aggregate(v=Sum("unit__price"))["v"] or 0
    pipeline = leads.filter(status__in=OPEN).aggregate(v=Sum("unit__price"))["v"] or 0

    hot = hot_leads_without_followup(leads)
    hot_value = 0
    hot_by_agent = {}
    status_labels = dict(Lead.Status.choices)
    today = timezone.localdate()
    for h in hot:
        lead = h["lead"]
        if lead.unit_id and lead.unit.price:
            hot_value += lead.unit.price
        if lead.assigned_to_id:
            hot_by_agent[lead.assigned_to_id] = hot_by_agent.get(lead.assigned_to_id, 0) + 1
        ref = lead.updated_at or lead.created_at
        h["days_idle"] = (today - timezone.localtime(ref).date()).days if ref else None
        h["status_label"] = status_labels.get(lead.status, lead.status)
    unassigned_hot = sum(1 for h in hot if h["lead"].assigned_to_id is None)

    overdue_by_agent = dict(
        FollowUp.objects.filter(done=False, due_at__lt=now).values_list("agent_id").annotate(n=Count("id")))
    team = []
    for u in _agents():
        mine = leads.filter(assigned_to=u)
        cur_u = mine.filter(created_at__gte=start)
        n_u = cur_u.count()
        won_u = cur_u.filter(status="won").count()
        team.append({
            "user": u, "new": n_u, "open": mine.filter(status__in=OPEN).count(),
            "won": won_u, "conv": round(won_u * 100 / n_u) if n_u else None,
            "response": _fmt_hours(_avg_response(cur_u)),
            "overdue": overdue_by_agent.get(u.pk, 0),
            "hot_open": hot_by_agent.get(u.pk, 0),
        })
    team.sort(key=lambda r: (-r["won"], -r["new"]))

    return render(request, "dashboard/executive.html", {
        "period": key, "days": days, "n_cur": n_cur, "won_cur": won_cur, "conv": conv,
        "revenue": revenue, "pipeline": pipeline,
        "response": _fmt_hours(_avg_response(cur)),
        "team": team, "hot": hot, "hot_shown": hot[:12],
        "hot_value": hot_value, "unassigned_hot": unassigned_hot,
    })


# صفوف المصفوفة: (القدرة، زائر، مندوب، مدير، مشرف أعلى). يجب أن تطابق setup_roles فعلاً؛
# يحرسها اختبار core/tests_phase23.py. القيم: "نعم" / "لا" / نص قصير للتقييد.
ROLE_MATRIX = [
    ("تصفح المشاريع والوحدات والمدونة", "نعم", "نعم", "نعم", "نعم"),
    ("إرسال طلب معاينة / تواصل (بموافقة الخصوصية)", "نعم", "—", "—", "—"),
    ("حفظ مفضلة ومقارنة وحدات (متصفحه فقط)", "نعم", "—", "—", "—"),
    ("تقديم طلب حقوق بيانات (تصدير/حذف PDPL)", "نعم", "—", "—", "—"),
    ("دخول لوحة التحكم", "لا", "نعم", "نعم", "نعم"),
    ("رؤية العملاء", "لا", "المسندون إليه فقط", "الكل", "الكل"),
    ("إضافة عميل يدوياً", "لا", "نعم (يُسند لنفسه)", "نعم", "نعم"),
    ("إضافة ملاحظة / متابعة / موعد", "لا", "لعملائه فقط", "نعم", "نعم"),
    ("تغيير حالة عميل", "لا", "لعملائه فقط", "نعم", "نعم"),
    ("إرسال وحدة مناسبة عبر واتساب (بموافقة العميل)", "لا", "لعملائه فقط", "نعم", "نعم"),
    ("إسناد عميل لمندوب آخر", "لا", "لا", "نعم", "نعم"),
    ("حذف عميل", "لا", "لا", "نعم", "نعم"),
    ("استيراد / تصدير العملاء CSV", "لا", "لا", "نعم", "نعم"),
    ("إجراءات جماعية على العملاء", "لا", "لا", "نعم", "نعم"),
    ("مركز الإدارة وملخص الإدارة وتقارير التسويق", "لا", "لا", "نعم", "نعم"),
    ("إدارة المشاريع والمباني والوحدات وخطط الدفع (الأدمن)", "لا", "عرض المشاريع والوحدات فقط", "نعم", "نعم"),
    ("إدارة المدونة وأقسام الصفحة الرئيسية (الأدمن)", "لا", "لا", "نعم", "نعم"),
    ("بقية المحتوى: صفحات، أسئلة شائعة، آراء، عروض مؤقتة، وسائط، تحديثات إنشاءات، أرقام الثقة", "لا", "لا", "لا", "نعم"),
    ("الأحياء وجولات 360 والأماكن القريبة وسجل حالات الوحدات", "لا", "لا", "لا", "نعم"),
    ("الحملات التسويقية وقواعد الإسناد (الأدمن)", "لا", "لا", "نعم", "نعم"),
    ("أسباب الخسارة وقوالب الرسائل وجلسات ونقرات واتساب (الأدمن)", "لا", "لا", "لا", "نعم"),
    ("معالجة طلبات الخصوصية PDPL", "لا", "لا", "نعم", "نعم"),
    ("إعدادات الموقع والهوية والألوان", "لا", "لا", "لا", "نعم"),
    ("إنشاء حسابات الموظفين والمجموعات", "لا", "لا", "لا", "نعم"),
    ("سجل التدقيق داخل مركز الإدارة (آخر التغييرات)", "لا", "لا", "نعم", "نعم"),
    ("صفحة سجلّات الأدمن الكاملة (من غيّر ماذا)", "لا", "لا", "لا", "نعم"),
]


@login_required
def roles_guide(request):
    """صفحة «الأدوار والصلاحيات»: من يستطيع ماذا في المنصة، للمدير فقط.

    مصفوفة موثقة تُعرض للإدارة وتُستخدم كمرجع عند إنشاء حسابات الموظفين،
    مع عدد الحسابات الفعلي في كل دور من قاعدة البيانات لحظة العرض.
    """
    _manager(request)
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Group

    User = get_user_model()
    agent_group = Group.objects.filter(name="مندوب مبيعات").first()
    manager_group = Group.objects.filter(name="مدير مبيعات").first()
    counts = {
        "agents": User.objects.filter(groups=agent_group, is_active=True).count() if agent_group else 0,
        "managers": User.objects.filter(groups=manager_group, is_active=True).count() if manager_group else 0,
        "superusers": User.objects.filter(is_superuser=True, is_active=True).count(),
    }
    matrix = ROLE_MATRIX
    def _cell(v):
        cls = {"نعم": "yes", "لا": "no"}.get(v, "part")
        return {"text": v, "cls": cls}
    matrix = [[cap] + [_cell(c) for c in row] for cap, *row in matrix]
    return render(request, "dashboard/roles.html", {"matrix": matrix, "counts": counts})


@login_required
def site_appearance(request):
    if not request.user.is_superuser:
        raise PermissionDenied

    site = SiteSettings.load()
    if request.method == "POST" and request.POST.get("action") == "reset_defaults":
        appearance_fields = BRAND_COLOR_FIELDS + LIGHT_COLOR_FIELDS + DARK_COLOR_FIELDS
        for name in appearance_fields:
            field = SiteSettings._meta.get_field(name)
            setattr(site, name, field.get_default())
        site.save(update_fields=appearance_fields)
        messages.success(request, "أُعيدت ألوان الموقع إلى الإعدادات الافتراضية.")
        return redirect("dashboard:appearance")

    form = SiteAppearanceForm(
        request.POST if request.method == "POST" else None,
        instance=site,
    )
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "تم حفظ ألوان الموقع بنجاح.")
        return redirect("dashboard:appearance")

    return render(request, "dashboard/appearance.html", {
        "form": form,
        "brand_fields": [form[name] for name in BRAND_COLOR_FIELDS],
        "light_fields": [form[name] for name in LIGHT_COLOR_FIELDS],
        "dark_fields": [form[name] for name in DARK_COLOR_FIELDS],
    })


@login_required
def team(request):
    _manager(request)
    now = timezone.now()
    overdue = dict(FollowUp.objects.filter(done=False, due_at__lt=now).values_list("agent_id").annotate(n=Count("id")))
    rows = []
    for u in _agents():
        mine = Lead.objects.filter(assigned_to=u)
        groups = ", ".join(u.groups.values_list("name", flat=True)) or ("مشرف" if u.is_superuser else "بلا مجموعة")
        rows.append({"user": u, "groups": groups, "open": mine.filter(status__in=OPEN).count(),
                     "won": mine.filter(status="won").count(), "overdue": overdue.get(u.pk, 0),
                     "last_login": u.last_login})
    return render(request, "dashboard/team.html", {"rows": rows})


def _csv_cell(v):
    """يمنع حقن الصيغ في Excel (CSV injection)."""
    v = "" if v is None else str(v)
    return "'" + v if v[:1] in ("=", "+", "-", "@", "\t", "\r") else v


@login_required
def leads_export(request):
    _manager(request)
    qs = Lead.objects.select_related("project", "unit", "assigned_to", "lost_reason")
    status = request.GET.get("status", "")
    source = request.GET.get("source", "")
    if status in dict(Lead.Status.choices):
        qs = qs.filter(status=status)
    if source in dict(Lead.Source.choices):
        qs = qs.filter(source=source)
    when = request.GET.get("when", "")
    now_local = timezone.localtime()
    if when == "today":
        qs = qs.filter(created_at__date=now_local.date())
    elif when == "7d":
        qs = qs.filter(created_at__gte=now_local - timezone.timedelta(days=7))
    elif when == "30d":
        qs = qs.filter(created_at__gte=now_local - timezone.timedelta(days=30))
    resp = HttpResponse(content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="leads-{timezone.localdate()}.csv"'
    resp.write("\ufeff")  # BOM ليفتح Excel العربي بشكل صحيح
    w = csv.writer(resp)
    w.writerow(["الاسم", "الجوال", "البريد", "المشروع", "المصدر", "الحالة", "سبب الخسارة", "المسؤول", "الميزانية",
                "utm_source", "utm_campaign", "تاريخ الإنشاء", "أول تواصل"])
    for l in qs.order_by("-created_at").iterator(chunk_size=2000):
        w.writerow([_csv_cell(x) for x in [
            l.name, l.phone, l.email, l.project or "", l.get_source_display(), l.get_status_display(),
            (l.lost_reason.name if l.lost_reason_id else "") if l.status == "lost" else "",
            (l.assigned_to.get_full_name() or l.assigned_to.username) if l.assigned_to else "",
            l.budget_max or "", l.utm_source, l.utm_campaign,
            timezone.localtime(l.created_at).strftime("%Y-%m-%d %H:%M"),
            timezone.localtime(l.first_contact_at).strftime("%Y-%m-%d %H:%M") if l.first_contact_at else ""]])
    return resp


@login_required
def leads_import(request):
    _manager(request)
    result = None
    if request.GET.get("template"):
        resp = HttpResponse("name,phone,email,source,budget_max\nمحمد العتيبي,0551234567,m@example.com,phone,900000\n",
                            content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = 'attachment; filename="leads-template.csv"'
        resp.content = b"\xef\xbb\xbf" + resp.content
        return resp
    if request.method == "POST":
        f = request.FILES.get("file")
        if not f or f.size > 2 * 1024 * 1024:
            messages.error(request, "اختر ملف CSV بحجم أقل من 2 ميجابايت.")
            return redirect("dashboard:leads_import")
        try:
            text = f.read().decode("utf-8-sig")
        except UnicodeDecodeError:
            messages.error(request, "الملف يجب أن يكون بترميز UTF-8.")
            return redirect("dashboard:leads_import")
        reader = csv.DictReader(io.StringIO(text))
        created = dup = bad = 0
        errors = []
        sources = dict((l, v) for v, l in Lead.Source.choices) | {v: v for v, _ in Lead.Source.choices}
        for i, row in enumerate(reader, start=2):
            if i > 1001:
                errors.append("تم الاكتفاء بأول 1000 صف.")
                break
            name = (row.get("name") or row.get("الاسم") or "").strip()[:160]
            phone = "".join(ch for ch in (row.get("phone") or row.get("الجوال") or "") if ch.isdigit() or ch == "+")[:30]
            if not name or len("".join(c for c in phone if c.isdigit())) < 7:
                bad += 1
                if len(errors) < 5:
                    errors.append(f"السطر {i}: الاسم أو الجوال غير صالح")
                continue
            budget = (row.get("budget_max") or row.get("الميزانية") or "").strip()
            lead = Lead(name=name, phone=phone, email=(row.get("email") or "").strip()[:254],
                        source=sources.get((row.get("source") or "").strip(), "other"),
                        budget_max=int(budget) if budget.isdigit() else None,
                        assignment_note="استيراد CSV")
            lead.save()
            d = find_duplicate(lead)
            if d is not None:
                lead.duplicate_of = d
                lead.save(update_fields=["duplicate_of"])
                Activity.objects.create(lead=lead, text=f"يُحتمل أنه مكرر من العميل رقم {d.pk} ({d.name})")
                dup += 1
            created += 1
        result = {"created": created, "dup": dup, "bad": bad, "errors": errors}
    return render(request, "dashboard/import.html", {"result": result})


@login_required
@require_POST
def leads_bulk(request):
    _manager(request)
    ids = [int(x) for x in request.POST.getlist("ids") if x.isdigit()][:500]
    qs = Lead.objects.filter(pk__in=ids)
    action = request.POST.get("bulk_action", "")
    n = 0
    if action.startswith("status:") and action[7:] in dict(Lead.Status.choices):
        reason = None
        if action[7:] == "lost":
            reason = LostReason.objects.filter(pk=request.POST.get("lost_reason") or 0, is_active=True).first()
            if reason is None:
                messages.error(request, "اختر سبب الخسارة أولاً.")
                back = request.POST.get("back", "")
                return redirect(back if back.startswith("/dashboard/leads/") else "dashboard:leads")
        for lead in qs:
            lead.status = action[7:]
            if reason:
                lead.lost_reason = reason
            lead.save()
            n += 1
        messages.success(request, f"تم تغيير حالة {n} عميل.")
    elif action.startswith("assign:"):
        agent = _agents().filter(pk=action[7:] if action[7:].isdigit() else 0).first()
        if action == "assign:none" or agent:
            for lead in qs:
                lead.assigned_to = agent
                lead.assignment_note = "إسناد جماعي"
                lead.save()
                Activity.objects.create(lead=lead, text=("أُسند جماعياً إلى " + (agent.get_full_name() or agent.username)) if agent else "أُلغي الإسناد (جماعي)")
                n += 1
            messages.success(request, f"تم تحديث المسؤول لـ {n} عميل.")
        else:
            messages.error(request, "مندوب غير صالح.")
    else:
        messages.error(request, "اختر إجراءً وحدد عملاء أولاً.")
    back = request.POST.get("back", "")
    return redirect(back if back.startswith("/dashboard/leads/") else "dashboard:leads")
