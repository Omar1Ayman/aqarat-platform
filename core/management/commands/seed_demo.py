"""يملأ قاعدة البيانات ببيانات تجريبية واضحة (للعرض والتطوير فقط).

كل البيانات بأسماء «تجريبي» لتجنّب الخلط مع بيانات حقيقية.
"""
import os

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.core.management.utils import get_random_secret_key

from cms.models import FAQ, FinancingPartner, Testimonial
from core.models import SiteSettings
from crm.models import Lead
from properties.models import District, Project, Unit

# ملاحظات تُطبع في نهاية التهيئة (مثل كلمات مرور المناديب المولّدة).
NOTES = []


def ensure_demo_agent(User, username, first_name):
    """ينشئ مندوباً تجريبياً قادراً فعلاً على الدخول:
    كلمة مرور معروفة (SEED_AGENT_PASSWORD أو مولّدة تُطبع مرة) وعضوية
    مجموعة «مندوب مبيعات» حتى تفتح له لوحة التحكم بدل 403.
    آمن للتكرار: لا يغيّر كلمة مرور حساب قائم صالح.
    """
    user, created = User.objects.get_or_create(
        username=username, defaults={"is_staff": True, "first_name": first_name}
    )
    changed = False
    if not user.is_staff:
        user.is_staff = True
        changed = True
    if created or not user.has_usable_password():
        pw = os.environ.get("SEED_AGENT_PASSWORD", "") or get_random_secret_key()[:16]
        user.set_password(pw)
        changed = True
        NOTES.append(
            f"كلمة مرور المندوب التجريبي {username} (تظهر مرة واحدة): {pw}"
            if not os.environ.get("SEED_AGENT_PASSWORD")
            else f"كلمة مرور المندوب التجريبي {username}: من SEED_AGENT_PASSWORD"
        )
    if changed:
        user.save()
    group = Group.objects.filter(name="مندوب مبيعات").first()
    if group and not user.groups.filter(pk=group.pk).exists():
        user.groups.add(group)
    return user


class Command(BaseCommand):
    help = "Seed demo data (projects, units, leads, CMS content)."

    def handle(self, *args, **options):
        call_command("setup_roles", verbosity=0)
        User = get_user_model()
        agent = ensure_demo_agent(User, "sales1", "مندوب مبيعات تجريبي")

        site = SiteSettings.load()
        self.stdout.write(f"Site identity: {site.company_name_ar} (edit from admin)")

        districts = {}
        en_districts = {"demo-yasmin": ("Al Yasmin District (demo)", "Jeddah"),
                        "demo-rawdah": ("Al Rawdah District (demo)", "Jeddah"),
                        "demo-narjis": ("Al Narjis District (demo)", "Jeddah")}
        for name, slug in [("حي الياسمين (تجريبي)", "demo-yasmin"), ("حي الروضة (تجريبي)", "demo-rawdah"),
                           ("حي النرجس (تجريبي)", "demo-narjis")]:
            districts[slug], _ = District.objects.get_or_create(name=name, slug=slug)
            districts[slug].name_en, districts[slug].city_en = en_districts[slug]
            districts[slug].save(update_fields=["name_en", "city_en"])

        projects = [
            dict(name="مشروع الواجهة (تجريبي)", slug="demo-wajha", district=districts["demo-yasmin"],
                 status=Project.Status.UNDER_CONSTRUCTION, completion_percent=62, starting_price=485000,
                 is_featured=True,
                 description="مشروع سكني تجريبي بواجهات حديثة وتشطيبات قابلة للتخصيص."),
            dict(name="مشروع النخبة (تجريبي)", slug="demo-nokhba", district=districts["demo-rawdah"],
                 status=Project.Status.READY, completion_percent=100, starting_price=720000, is_featured=True,
                 description="شقق جاهزة للسكن الفوري (بيانات تجريبية)."),
            dict(name="مشروع الندى (تجريبي)", slug="demo-nada", district=districts["demo-narjis"],
                 status=Project.Status.OFF_PLAN, completion_percent=18, starting_price=390000, is_featured=False,
                 description="مشروع على الخارطة بخطط دفع مرنة (بيانات تجريبية)."),
        ]
        made_projects = []
        en_projects = {
            "demo-wajha": ("Al Wajha Project (demo)", "Demo residential project with modern facades and customizable finishes."),
            "demo-nokhba": ("Al Nokhba Project (demo)", "Move-in ready apartments (demo data)."),
            "demo-nada": ("Al Nada Project (demo)", "Off-plan project with flexible payment plans (demo data)."),
        }
        for data in projects:
            project, _ = Project.objects.get_or_create(slug=data["slug"], defaults=data)
            project.name_en, project.description_en = en_projects[data["slug"]]
            project.save(update_fields=["name_en", "description_en"])
            made_projects.append(project)

        if not Unit.objects.exists():
            from properties.models import Building, Floor
            layouts = [(3, 118, 470000), (3, 132, 512000), (4, 158, 640000), (4, 176, 705000), (5, 210, 860000)]
            statuses = [Unit.Status.AVAILABLE, Unit.Status.AVAILABLE, Unit.Status.RESERVED,
                        Unit.Status.AVAILABLE, Unit.Status.SOLD]
            for project in made_projects:
                building, _ = Building.objects.get_or_create(project=project, name="مبنى A (تجريبي)")
                for i, (beds, area, price) in enumerate(layouts, start=1):
                    floor, _ = Floor.objects.get_or_create(building=building, label=str(i), defaults={"order": i})
                    Unit.objects.create(
                        project=project, unit_number=f"{project.slug.split('-')[1].upper()}-{i}",
                        bedrooms=beds, area_sqm=area, price=price + (i * 9000),
                        status=statuses[i - 1], finish_choice=(project.slug == "demo-wajha"),
                        floor=floor,
                    )

        if not Lead.objects.exists():
            samples = [
                ("عميل تجريبي أول", "0550000001", Lead.Source.BOOKING, Lead.Status.NEW),
                ("عميل تجريبي ثاني", "0550000002", Lead.Source.CONTACT, Lead.Status.CONTACTED),
                ("عميل تجريبي ثالث", "0550000003", Lead.Source.WHATSAPP, Lead.Status.VIEWING),
                ("عميل تجريبي رابع", "0550000004", Lead.Source.BOOKING, Lead.Status.WON),
            ]
            for name, phone, source, status in samples:
                Lead.objects.create(
                    name=name, phone=phone, source=source, status=status,
                    project=made_projects[0], assigned_to=agent,
                    message="بيانات تجريبية لاستعراض الـ CRM.",
                )

        faqs = [
            ("هل يمكن اختيار التشطيبات؟", "نعم، في الوحدات المحددة يختار المشتري الدهانات والديكورات قبل التسليم. (نص تجريبي)"),
            ("ما هي خيارات التمويل المتاحة؟", "نتعاون مع عدة بنوك وبرنامج سكني، ويساعدك فريقنا في اختيار الأنسب. (نص تجريبي)"),
            ("كيف أحجز معاينة؟", "من صفحة المشروع اضغط «احجز معاينة» واترك بياناتك وسيتواصل معك فريق المبيعات. (نص تجريبي)"),
        ]
        for i, (q, a) in enumerate(faqs):
            FAQ.objects.get_or_create(question=q, defaults={"answer": a, "order": i})

        for i, name in enumerate(["بنك تجريبي أول", "بنك تجريبي ثاني", "برنامج سكني (تجريبي)"]):
            FinancingPartner.objects.get_or_create(name=name, defaults={"description": "تفاصيل العرض تُضاف من لوحة الإدارة.", "order": i})

        Testimonial.objects.get_or_create(name="عميل تجريبي", defaults={"text": "تجربة شراء سلسة وواضحة من الحجز حتى التسليم. (نص تجريبي)"})

        self.stdout.write(self.style.SUCCESS("Demo data ready. Login: admin / (the password you set with createsuperuser)"))
        seed_phase2()
        seed_phase3()
        seed_phase5()
        self.stdout.write("دخول المناديب التجريبيين: sales1 أو sales2 من صفحة /accounts/login/ ثم لوحة التحكم /dashboard/")
        for note in NOTES:
            self.stdout.write(self.style.WARNING(note))
        NOTES.clear()

# ---- بيانات تجريبية للمرحلة الثالثة ----
def seed_phase3():
    from cms.models import Post
    from properties.models import PaymentPlan, Project

    wajha = Project.objects.filter(slug="demo-wajha").first()
    if wajha:
        PaymentPlan.objects.get_or_create(
            name="خطة 20% / 48 شهر (تجريبي)", project=wajha,
            defaults={"down_payment_percent": 20, "months": 48,
                      "notes": "أقساط شهرية متساوية حتى التسليم. (بيانات تجريبية)"},
        )
    PaymentPlan.objects.get_or_create(
        name="خطة عامة 10% / 24 شهر (تجريبي)", project=None,
        defaults={"down_payment_percent": 10, "months": 24,
                  "notes": "خطة عامة تظهر لكل مشروع بدون خطة خاصة. (بيانات تجريبية)"},
    )

    Post.objects.get_or_create(
        slug="demo-offplan-guide",
        defaults={
            "title": "دليل الشراء على الخارطة (مقال تجريبي)",
            "excerpt": "خطوات ونصائح عامة عند شراء وحدة على الخارطة. (محتوى تجريبي)",
            "body": "<p>هذا مقال تجريبي لاستعراض المدونة. المحتوى الفعلي يُضاف من لوحة الإدارة.</p>",
            "meta_description": "دليل تجريبي لشراء الوحدات على الخارطة.",
        },
    )
    Post.objects.get_or_create(
        slug="demo-financing-steps",
        defaults={
            "title": "خطوات التمويل العقاري (مقال تجريبي)",
            "excerpt": "مراحل طلب التمويل من الاستعلام حتى التوقيع. (محتوى تجريبي)",
            "body": "<p>مقال تجريبي ثانٍ لاستعراض قائمة المقالات.</p>",
        },
    )

# ---- بيانات تجريبية للمرحلة الثانية ----
def seed_phase2():
    from django.contrib.auth import get_user_model
    from django.utils import timezone
    import datetime

    from crm.models import Appointment, Campaign, FollowUp, Lead

    User = get_user_model()
    agent2 = ensure_demo_agent(User, "sales2", "مندوب تجريبي ثاني")
    agent = User.objects.filter(username="sales1").first()
    lead = Lead.objects.first()
    if lead and agent:
        # نسب عميل تجريبي لحملة قوقل ليظهر CPL في التقارير
        if not lead.utm_source:
            lead.utm_source = "google"
            lead.utm_medium = "cpc"
            lead.utm_campaign = "jeddah-apt"
            lead.save(update_fields=["utm_source", "utm_medium", "utm_campaign"])
        now = timezone.now()
        FollowUp.objects.get_or_create(
            lead=lead, agent=agent, note="مكالمة تأكيد اهتمام (تجريبي)",
            defaults={"due_at": now + datetime.timedelta(hours=3)},
        )
        FollowUp.objects.get_or_create(
            lead=lead, agent=agent, note="إرسال عرض سعر (تجريبي - متأخرة)",
            defaults={"due_at": now - datetime.timedelta(days=1)},
        )
        Appointment.objects.get_or_create(
            lead=lead, project=lead.project,
            defaults={
                "scheduled_at": now + datetime.timedelta(hours=5),
                "location": "مكتب المبيعات (تجريبي)",
            },
        )
        Campaign.objects.get_or_create(
            name="حملة سناب شات (تجريبي)",
            defaults={"utm_source": "snapchat", "utm_medium": "paid", "spend": 3000},
        )
        Campaign.objects.get_or_create(
            name="حملة قوقل - شقق تمليك جدة (تجريبي)",
            defaults={"utm_source": "google", "utm_medium": "cpc", "utm_campaign": "jeddah-apt", "spend": 7500},
        )
        # المرحلة 9: أرقام ثقة وقصة تجريبية (تُستبدل بأرقام الشركة الحقيقية من الأدمن)
        from cms.models import TrustStat
        if not TrustStat.objects.exists():
            for v, l in (("12", "مشروع منجز (تجريبي)"), ("850+", "وحدة مسلّمة (تجريبي)"), ("15", "سنة خبرة (تجريبي)")):
                TrustStat.objects.create(value=v, label=l)
        site = SiteSettings.load()
        if not site.story_title:
            site.story_title = "قصتنا (تجريبي)"
            site.story_body = "نص تجريبي عن الشركة ورؤيتها. استبدله من لوحة التحكم بقصة المطوّر الحقيقية.\n\nفقرة ثانية تجريبية."
            site.save()
        # تغيير حالة وحدة تجريبي ليظهر في سجل الحالات
        from properties.models import Unit, UnitStatusHistory
        from properties.services import change_unit_status
        unit = Unit.objects.filter(status=Unit.Status.AVAILABLE).first()
        if unit and not UnitStatusHistory.objects.filter(unit=unit).exists():
            change_unit_status(unit.pk, Unit.Status.RESERVED, user=agent, reason="حجز تجريبي من المعرض")


# ---- بيانات تجريبية للمرحلة الخامسة ----
def seed_phase5():
    """إحداثيات الخريطة، أماكن قريبة، جولة 360، تراخيص، وتحديثات إنشاء (كلها تجريبية)."""
    import datetime

    from cms.models import ConstructionUpdate
    from properties.models import MediaTour, NearbyPlace, Project

    wajha = Project.objects.filter(slug="demo-wajha").first()
    if not wajha:
        return
    # إحداثيات جدة العامة (نقاط تجريبية) - تُعدَّل من الأدمن لموقع كل مشروع فعلياً
    wajha.latitude = wajha.latitude or 21.543333
    wajha.longitude = wajha.longitude or 39.172778
    for _slug, _lat, _lon in [("demo-nokhba", 21.5711, 39.1556), ("demo-nada", 21.6125, 39.1875)]:
        _p = Project.objects.filter(slug=_slug).first()
        if _p:
            _p.latitude = _p.latitude or _lat
            _p.longitude = _p.longitude or _lon
            _p.save()
    # أرقام تراخيص تجريبية واضحة (DEMO-*) حتى تعمل قاعدة «لا نشر بلا ترخيص»
    # في بيانات العرض؛ تُستبدل بالأرقام الحقيقية قبل أي نشر فعلي.
    _demo_expiry = datetime.date.today() + datetime.timedelta(days=365)
    for _slug in ("demo-wajha", "demo-nokhba", "demo-nada"):
        _p = Project.objects.filter(slug=_slug).first()
        if _p:
            _p.rega_licence = _p.rega_licence or f"DEMO-REGA-{_slug.upper()}"
            _p.licence_expiry = _p.licence_expiry or _demo_expiry
            _p.save()
    wajha.rega_licence = wajha.rega_licence or "DEMO-REGA-000"
    wajha.wafi_licence = wajha.wafi_licence or "DEMO-WAFI-000"
    wajha.save()

    for name, category, dlat, dlon in [
        ("مسجد تجريبي قريب", "mosque", 0.002, 0.001),
        ("مدرسة تجريبية", "school", -0.002, 0.002),
        ("مركز تجاري تجريبي", "mall", 0.003, -0.002),
    ]:
        NearbyPlace.objects.get_or_create(
            project=wajha, name=name,
            defaults={"category": category,
                      "latitude": wajha.latitude + dlat,
                      "longitude": wajha.longitude + dlon},
        )

    MediaTour.objects.get_or_create(
        project=wajha, title="جولة تعريفية (فيديو تجريبي)",
        defaults={
            "kind": MediaTour.Kind.VIDEO,
            # فيديو اختباري معروف ومستقر (Big Buck Bunny) - يُستبدل من الأدمن
            "embed_url": "https://www.youtube-nocookie.com/embed/aqz-KE-bpKQ",
        },
    )

    if not ConstructionUpdate.objects.filter(project=wajha).exists():
        today = datetime.date.today()
        updates = [
            ("بدء أعمال الأساسات (تجريبي)", 18, 120, "اكتملت أعمال الحفر وبدأ صب الأساسات."),
            ("صب الهيكل الخرساني (تجريبي)", 40, 80, "تم صب أعمدة الدورين الأول والثاني."),
            ("أعمال البناء والتشطيبات الأولية (تجريبي)", 62, 20, "تقدم أعمال المباني وبدأت التشطيبات الأولية."),
        ]
        for title, percent, days_ago, body in updates:
            ConstructionUpdate.objects.create(
                project=wajha, title=title, percent=percent,
                date=today - datetime.timedelta(days=days_ago), body=body,
            )

    # عرض تجريبي لفترة محدودة (يظهر في أعلى الرئيسية) - يُعدَّل أو يُحذف من الأدمن
    from django.utils import timezone as _tz
    from core.models import Offer

    Offer.objects.get_or_create(
        title="عرض الإطلاق: مزايا حجز لفترة محدودة (تجريبي)",
        defaults={
            "title_en": "Launch offer: limited-time booking benefits (DEMO)",
            "body": "خصومات مؤقتة على وحدات مختارة حتى نهاية العرض.",
            "body_en": "Limited-time discounts on selected units.",
            "project": wajha,
            "ends_at": _tz.now() + datetime.timedelta(days=14),
        },
    )
