"""منطق الإسناد التلقائي وكشف التكرار."""
from django.contrib.auth import get_user_model
from django.db.models import Count, Q


def find_duplicate(lead):
    """يبحث عن عميل سابق بنفس رقم الجوال (بعد التطبيع)."""
    from .models import Lead

    phone = "".join(ch for ch in (lead.phone or "") if ch.isdigit())
    if len(phone) < 7:
        return None
    candidates = Lead.objects.exclude(pk=lead.pk)
    for other in candidates.only("pk", "phone"):
        other_phone = "".join(ch for ch in (other.phone or "") if ch.isdigit())
        if other_phone and (other_phone.endswith(phone[-9:]) or phone.endswith(other_phone[-9:])):
            return other
    return None


def assign_round_robin(lead):
    """يسند العميل لأقل مندوب نشط لديه عملاء مفتوحون (round-robin عادل)."""
    from .models import Lead

    agents = sales_assignable_users()
    if not agents.exists():
        return None
    open_statuses = [Lead.Status.NEW, Lead.Status.CONTACTED, Lead.Status.QUALIFIED,
                     Lead.Status.VIEWING, Lead.Status.NEGOTIATION]
    agents = agents.annotate(
        open_leads=Count("leads", filter=Q(leads__status__in=open_statuses))
    ).order_by("open_leads", "id")
    chosen = agents.first()
    lead.assigned_to = chosen
    lead.assignment_note = "round-robin"
    return chosen


def sales_assignable_users():
    """المستخدمون المؤهلون لإسناد العملاء إليهم.

    أعضاء مجموعتي المبيعات النشطون (is_staff) أو المشرف الأعلى فقط.
    قبل هذه القاعدة كان الإسناد التلقائي وقائمة الإسناد اليدوي يشملان أي
    حساب staff نشط — فيُسند عميل لمحرر محتوى لا يدخل لوحة التحكم أصلاً
    ويضيع بلا متابعة.
    """
    from django.db.models import Q

    User = get_user_model()
    return User.objects.filter(
        Q(is_superuser=True) | Q(groups__name__in=["مندوب مبيعات", "مدير مبيعات"]),
        is_staff=True, is_active=True,
    ).distinct()


def visible_leads(user):
    """العملاء الذين يحق للمستخدم رؤيتهم.

    المدير (مجموعة «مدير مبيعات» أو superuser) يرى الكل، والمندوب يرى
    المسندين إليه فقط، ومن ليس في أي مجموعة مبيعات لا يرى شيئاً حتى لو كان
    staff — فحساب staff بلا صلاحيات لا يجب أن يكشف أسماء وأرقام العملاء.
    """
    from django.db.models import Q

    from .models import Lead

    if not user.is_authenticated:
        return Lead.objects.none()
    if user.is_superuser or user.groups.filter(name="مدير مبيعات").exists():
        return Lead.objects.all()
    if user.groups.filter(name="مندوب مبيعات").exists():
        return Lead.objects.filter(assigned_to=user)
    return Lead.objects.none()


def can_access_sales_dashboard(user):
    """دخول لوحة التحكم: عضوية إحدى مجموعتي المبيعات أو superuser."""
    return user.is_authenticated and (
        user.is_superuser
        or user.groups.filter(name__in=["مندوب مبيعات", "مدير مبيعات"]).exists())


def is_sales_manager(user):
    return user.is_authenticated and (
        user.is_superuser or user.groups.filter(name="مدير مبيعات").exists())


def notify_new_lead(lead):
    """إشعار بريدي فوري عند وصول عميل جديد.

    يذهب إلى المندوب المسند إن وُجد بريده، وإلا إلى LEAD_NOTIFY_EMAILS،
    وإلا إلى بريد الموقع في الإعدادات. أي فشل في الإرسال يُسجَّل ولا يوقف
    إنشاء العميل. سرعة الرد على الـ lead هي أول مؤشر تنافسي للمبيعات.
    """
    import logging

    from django.conf import settings
    from django.core.mail import send_mail

    logger = logging.getLogger(__name__)
    recipients = []
    agent = lead.assigned_to
    if agent is not None and agent.email:
        recipients = [agent.email]
    if not recipients:
        recipients = list(getattr(settings, "LEAD_NOTIFY_EMAILS", []))
    if not recipients:
        try:
            from core.models import SiteSettings
            site_email = SiteSettings.load().email
            if site_email:
                recipients = [site_email]
        except Exception:  # pragma: no cover
            pass
    if not recipients:
        logger.warning("lead %s created with no notification recipient configured", lead.pk)
        return False
    project_line = f"\nالمشروع: {lead.project.name}" if lead.project_id else ""
    unit_line = f"\nالوحدة: {lead.unit.unit_number}" if lead.unit_id else ""
    body = (
        f"عميل جديد ({lead.get_source_display()})\n"
        f"الاسم: {lead.name}\nالجوال: {lead.phone}{project_line}{unit_line}\n"
        f"الرسالة: {lead.message[:300]}\n\nتابعه من لوحة التحكم / الأدمن."
    )
    try:
        send_mail(
            subject=f"عميل جديد: {lead.name} ({lead.get_source_display()})",
            message=body,
            from_email=getattr(settings, "DEFAULT_FROM_EMAIL", None),
            recipient_list=recipients,
            fail_silently=False,
        )
        return True
    except Exception:
        logger.exception("failed to send lead notification for lead %s", lead.pk)
        return False


def process_new_lead(lead):
    """بعد إنشاء العميل من نموذج عام: كشف التكرار ثم الإسناد التلقائي ثم الإشعار."""
    from .models import Activity

    updates = []
    duplicate = find_duplicate(lead)
    if duplicate is not None:
        lead.duplicate_of = duplicate
        updates.append("duplicate_of")
        Activity.objects.create(lead=lead, text=f"يُحتمل أنه مكرر من العميل رقم {duplicate.pk} ({duplicate.name})")
    if lead.assigned_to_id is None:
        rule_agent = assign_by_rule(lead)
        if rule_agent is not None:
            updates += ["assigned_to", "assignment_note"]
            Activity.objects.create(lead=lead, text=f"أُسند تلقائياً إلى {rule_agent.get_full_name() or rule_agent.username} (قاعدة إسناد)")
        elif assign_round_robin(lead) is not None:
            updates += ["assigned_to", "assignment_note"]
            Activity.objects.create(lead=lead, text=f"أُسند تلقائياً إلى {lead.assigned_to.get_full_name() or lead.assigned_to.username} (round-robin)")
    if updates:
        lead.save(update_fields=updates)
    notify_new_lead(lead)


def send_whatsapp_text(to_phone, body):
    """يرسل رداً نصياً عبر WhatsApp Cloud API. يرجع True عند النجاح.

    لا يعمل إلا عند ضبط WA_ACCESS_TOKEN وWA_PHONE_NUMBER_ID في البيئة؛
    عدا ذلك يرجع False بصمت ويبقى زر wa.me هو المسار الاحتياطي.
    """
    import json
    import logging
    import urllib.request

    from django.conf import settings

    token = getattr(settings, "WA_ACCESS_TOKEN", "")
    number_id = getattr(settings, "WA_PHONE_NUMBER_ID", "")
    if not token or not number_id:
        return False
    url = f"https://graph.facebook.com/v21.0/{number_id}/messages"
    payload = json.dumps({
        "messaging_product": "whatsapp",
        "to": to_phone,
        "type": "text",
        "text": {"body": body[:4000]},
    }).encode("utf-8")
    request = urllib.request.Request(
        url, data=payload,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    try:
        # URL is fixed to Meta's HTTPS API; no user-controlled URL is accepted.
        with urllib.request.urlopen(request, timeout=10) as response:  # nosec B310
            return 200 <= response.status < 300
    except Exception:  # الشبكة أو ميتا: نسجل ولا نوقف الويب هوك
        logging.getLogger("crm.whatsapp").exception("WhatsApp send failed")
        return False


def whatsapp_bot_enabled():
    from django.conf import settings

    return bool(getattr(settings, "WA_ACCESS_TOKEN", "") and getattr(settings, "WA_PHONE_NUMBER_ID", ""))


def ingest_whatsapp_payload(payload):
    """يعالج حمولة ويب هوك WhatsApp Business Platform (Cloud API).

    عند ضبط بيانات Cloud API يعمل المساعد الآلي (whatsapp_bot): يسأل عن
    الميزانية والحي ويقترح وحدات ويحجز معاينات، ولا يُنشأ lead إلا عند
    نقاط القرار (طلب مندوب / لا توجد نتائج / حجز). بدون البيانات يبقى
    السلوك الاحتياطي: lead لكل رسالة نصية. يرجع عدد الـ leads المنشأة.
    """
    from django.db import IntegrityError, transaction

    from .models import Lead, WhatsAppMessageLog
    from .whatsapp_bot import handle_incoming

    bot = whatsapp_bot_enabled()
    created = 0
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            contacts = {c.get("wa_id"): c.get("profile", {}).get("name", "")
                        for c in value.get("contacts", [])}
            for message in value.get("messages", []):
                if message.get("type") != "text":
                    continue
                phone = message.get("from", "")
                if not phone:
                    continue
                # منع التكرار: Meta تعيد تسليم الرسالة نفسها عند أي تأخير،
                # وكل إعادة كانت تنشئ lead جديداً وتعيد ردود البوت.
                message_id = (message.get("id") or "")[:120]
                if message_id:
                    try:
                        with transaction.atomic():
                            WhatsAppMessageLog.objects.create(message_id=message_id)
                    except IntegrityError:
                        continue
                body = message.get("text", {}).get("body", "")[:500]
                if bot:
                    from .models import Lead as _Lead
                    before = _Lead.objects.count()
                    replies = handle_incoming(phone, contacts.get(phone) or "", body)
                    for reply in replies:
                        send_whatsapp_text(phone, reply)
                    created += _Lead.objects.count() - before
                else:
                    lead = Lead.objects.create(
                        name=contacts.get(phone) or f"واتساب {phone}",
                        phone=phone,
                        source=Lead.Source.WHATSAPP,
                        message=body,
                        utm_source="whatsapp_cloud_api",
                    )
                    process_new_lead(lead)
                    created += 1
    return created


def hot_leads_without_followup(qs=None, cap=600):
    """عملاء ساخنون (temperature == "hot") بلا متابعة غير منجزة مجدولة.

    هؤلاء أخطر تسرّب في المبيعات: عميل أظهر إشارات شراء قوية ولا يوجد
    موعد متابعة قادم له عند أي مندوب. يرجع قائمة قواميس
    {"lead": lead, "why": [أسباب السخونة]} مرتبة من الأقدم تحديثاً
    (الأخطر أولاً). الحساب بايثون لأن الحرارة مشتقة وليست حقلاً، لذا
    يُفحص أحدث `cap` عميلاً مفتوحاً فقط.
    """
    from .models import FollowUp, Lead

    qs = qs if qs is not None else Lead.objects.all()
    open_leads = list(
        qs.exclude(status__in=(Lead.Status.WON, Lead.Status.LOST))
        .select_related("assigned_to", "project", "unit")
        .order_by("-updated_at")[:cap]
    )
    if not open_leads:
        return []
    pending = set(
        FollowUp.objects.filter(done=False, lead_id__in=[l.pk for l in open_leads])
        .values_list("lead_id", flat=True)
    )
    hot = []
    for lead in open_leads:
        if lead.pk in pending:
            continue
        key, _label, why = lead.temperature_info()
        if key == "hot":
            hot.append({"lead": lead, "why": why})
    hot.sort(key=lambda h: h["lead"].updated_at or h["lead"].created_at)
    return hot


def pick_agent_for(project=None):
    """يحدد المندوب الذي سيُسند له عميل هذا المشروع (قراءة فقط، بدون حفظ):
    قاعدة إسناد المشروع ثم الحي، ثم الأقل عبئاً (round-robin)."""
    from .models import AssignmentRule, Lead

    agents = sales_assignable_users()
    if not agents.exists():
        return None
    if project is not None:
        rules = AssignmentRule.objects.select_related("agent").filter(agent__is_active=True)
        rule = rules.filter(project=project).order_by("priority", "id").first()
        if rule:
            return rule.agent
        rule = rules.filter(district=project.district).order_by("priority", "id").first()
        if rule:
            return rule.agent
    open_statuses = [Lead.Status.NEW, Lead.Status.CONTACTED, Lead.Status.QUALIFIED,
                     Lead.Status.VIEWING, Lead.Status.NEGOTIATION]
    return agents.annotate(
        open_leads=Count("leads", filter=Q(leads__status__in=open_statuses))
    ).order_by("open_leads", "id").first()


def free_slots_for_agent(agent, day, start_hour, end_hour):
    """الساعات المتاحة لحجز معاينة في يوم معين، وفق قاعدة تعارض المندوب (±60 دقيقة).

    يرجع قائمة ساعات صحيحة (مثل [10, 11, 14]). agent=None يعني لا مواعيد مقيدة.
    """
    import datetime

    from django.utils import timezone

    from .models import Appointment

    busy = []
    if agent is not None:
        busy = list(Appointment.objects.filter(
            lead__assigned_to=agent,
            status=Appointment.Status.SCHEDULED,
            scheduled_at__date=day,
        ).values_list("scheduled_at", flat=True))
    now = timezone.localtime()
    free = []
    for hour in range(start_hour, end_hour):
        slot = timezone.make_aware(datetime.datetime.combine(day, datetime.time(hour)))
        if slot <= now:
            continue
        if any(abs((slot - taken).total_seconds()) <= 3600 for taken in busy):
            continue
        free.append(hour)
    return free


def assign_by_rule(lead):
    """يطبق قواعد الإسناد (مشروع ثم حي). يرجع المندوب أو None."""
    from .models import AssignmentRule

    rules = AssignmentRule.objects.select_related("agent").filter(agent__is_active=True)
    if lead.project_id:
        rule = rules.filter(project_id=lead.project_id).first()
        if rule:
            lead.assigned_to = rule.agent
            lead.assignment_note = "rule:project"
            return rule.agent
        rule = rules.filter(district_id=lead.project.district_id).first()
        if rule:
            lead.assigned_to = rule.agent
            lead.assignment_note = "rule:district"
            return rule.agent
    return None


def template_context(lead, agent=None):
    """قيم متغيرات القوالب لعميل معين؛ القيم الناقصة لها بدائل مقروءة."""
    from core.models import SiteSettings
    from django.utils.formats import number_format

    site = SiteSettings.objects.first()
    full = (lead.name or "").strip()
    price = ""
    if lead.unit_id and lead.unit.price:
        price = number_format(int(lead.unit.price), use_l10n=False, force_grouping=True) + " ر.س"
    who = agent or lead.assigned_to
    return {
        "name": full.split(" ")[0] if full else "",
        "full_name": full,
        "agent": (who.get_full_name() or who.username) if who else "",
        "company": site.company_name_ar if site else "",
        "project": str(lead.project) if lead.project_id else "مشاريعنا",
        "unit": lead.unit.unit_number if lead.unit_id else "الوحدة",
        "price": price or "السعر المتفق عليه",
        "phone": lead.phone,
    }


def render_template_text(body, ctx):
    import re

    return re.sub(r"\{(\w+)\}", lambda m: ctx.get(m.group(1), m.group(0)), body)
