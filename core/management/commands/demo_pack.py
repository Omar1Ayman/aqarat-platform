"""بيانات عرض غنية للتقديم: `demo_pack load` لتحميلها و`demo_pack remove` لحذفها فقط (دون المساس ببيانات حقيقية).

كل سجل منشأ يُسجَّل في ملف media/demo_pack.json فيحذف الأمر ما أنشأه بالضبط.
"""
import json
import random
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from cms.models import Post, Testimonial
from crm.models import Appointment, FollowUp, Lead
from properties.models import District, Project, Unit

REG = Path(settings.MEDIA_ROOT) / "demo_pack.json"
IMG = Path(settings.BASE_DIR) / "static" / "img" / "demo"

DISTRICTS = [("dp-hittin", "حي حطين", "Hittin", "الرياض", "Riyadh"), ("dp-narjis", "حي النرجس", "Al Narjis", "الرياض", "Riyadh"),
             ("dp-obhur", "أبحر الشمالية", "North Obhur", "جدة", "Jeddah"), ("dp-corniche", "الكورنيش", "Corniche", "الخبر", "Khobar")]
PROJECTS = [
    ("dp-hittin-residence", "ريزيدنس حطين", "Hittin Residence", 0, "ready", 100, 1250000, True, "p1.png",
     "أجنحة سكنية فاخرة بإطلالات مفتوحة، مصاعد خاصة ونادٍ صحي ومسبح علوي."),
    ("dp-narjis-gardens", "حدائق النرجس", "Narjis Gardens", 1, "under_construction", 64, 890000, True, "p2.png",
     "مجمع سكني بحدائق مشتركة وممشى ومواقف مظللة، بتسليم مرحلي."),
    ("dp-obhur-bay", "خليج أبحر", "Obhur Bay", 2, "off_plan", 22, 1480000, True, "p1.png",
     "وحدات على الواجهة البحرية مع مرسى خاص وخدمات فندقية."),
    ("dp-corniche-tower", "برج الكورنيش", "Corniche Tower", 3, "under_construction", 41, 760000, False, "p2.png",
     "برج سكني وتجاري بقلب الكورنيش مع إطلالة بانورامية."),
]
NAMES = ["عبدالله القحطاني", "سارة العتيبي", "محمد الغامدي", "نورة الشهري", "فهد الدوسري", "ريم الحربي", "خالد المطيري",
         "لمى السبيعي", "ناصر العنزي", "هند الزهراني", "تركي البقمي", "أروى الشمري"]
POSTS = [("dp-buy-offplan", "كيف تشتري على الخارطة بثقة؟", "خطوات تحميك وتضمن حقك عند شراء وحدة قيد الإنشاء."),
         ("dp-mortgage-guide", "دليلك للتمويل العقاري في السعودية", "مقارنة بين البنوك وبرنامج سكني وما تحتاجه من أوراق."),
         ("dp-investment", "أين تستثمر في العقار هذا العام؟", "الأحياء الأعلى نمواً وعوائد الإيجار المتوقعة.")]
QUOTES = [("أبو فيصل", "اخترت وحدتي من أول زيارة، والفريق كان واضحاً في كل خطوة حتى الاستلام."),
          ("أم سلطان", "التشطيب فوق التوقعات، والمتابعة بعد البيع كانت سريعة جداً."),
          ("م. ماجد العتيبي", "عرض الأسعار والخطة المالية وصلوني في نفس اليوم. تجربة احترافية.")]


def _load_reg():
    return json.loads(REG.read_text()) if REG.exists() else {}


class Command(BaseCommand):
    help = "demo_pack load | remove  (rich presentation data, removable)"

    def add_arguments(self, parser):
        parser.add_argument("action", choices=["load", "remove"])

    def handle(self, *a, **o):
        {"load": self.load, "remove": self.remove}[o["action"]]()

    def load(self):
        if REG.exists():
            raise CommandError("بيانات العرض محمّلة بالفعل. شغّل remove أولاً.")
        random.seed(7)
        call_command("setup_roles", verbosity=0)
        User = get_user_model()
        agents = list(User.objects.filter(groups__name="مندوب مبيعات")[:2]) or [None]
        reg = {"Lead": [], "FollowUp": [], "Appointment": [], "Unit": [], "Project": [], "District": [], "Post": [], "Testimonial": []}
        ds = []
        for slug, ar, en, city, cen in DISTRICTS:
            d, c = District.objects.get_or_create(slug=slug, defaults=dict(name=ar, name_en=en, city=city, city_en=cen))
            ds.append(d)
            if c: reg["District"].append(d.pk)
        projects = []
        for slug, ar, en, di, st, pct, price, feat, img, desc in PROJECTS:
            p, c = Project.objects.get_or_create(slug=slug, defaults=dict(
                name=ar, name_en=en, district=ds[di], status=st, completion_percent=pct, starting_price=price,
                is_featured=feat, is_published=True, description=desc, description_en=en + " - premium residences."))
            if c:
                reg["Project"].append(p.pk)
                f = IMG / img
                if f.exists():
                    p.cover.save(f"{slug}.png", ContentFile(f.read_bytes()), save=True)
            projects.append(p)
            kinds = [(2, 2, 96, 0), (3, 3, 128, 1), (3, 3, 142, 2), (4, 4, 188, 3), (5, 5, 246, 4)]
            for i, (bd, ba, area, k) in enumerate(kinds, start=1):
                status = ["available", "available", "reserved", "available", "sold"][(i + len(slug)) % 5]
                u = Unit.objects.create(project=p, unit_number=f"{slug[3:6].upper()}-{100 + i}", bedrooms=bd, bathrooms=ba,
                                        area_sqm=area, price=int(price * (0.62 + 0.2 * i)), status=status)
                reg["Unit"].append(u.pk)
        now = timezone.now()
        sources = [s for s, _ in Lead.Source.choices]
        statuses = [Lead.Status.NEW, Lead.Status.CONTACTED, Lead.Status.QUALIFIED, Lead.Status.VIEWING,
                    Lead.Status.NEGOTIATION, Lead.Status.WON]
        for i, nm in enumerate(NAMES):
            ag = agents[i % len(agents)]
            l = Lead.objects.create(name=nm, phone=f"05999{i:05d}", source=sources[i % len(sources)],
                                    status=statuses[i % len(statuses)], project=projects[i % len(projects)], assigned_to=ag,
                                    budget_max=900000 + 150000 * (i % 5), message="مهتم بالمشروع وأرغب بزيارة الموقع.")
            reg["Lead"].append(l.pk)
            if ag:
                fu = FollowUp.objects.create(lead=l, agent=ag, due_at=now + timedelta(hours=(i - 3) * 9), note="اتصال لمتابعة العرض")
                reg["FollowUp"].append(fu.pk)
            if i % 3 == 0:
                ap = Appointment.objects.create(lead=l, project=l.project, scheduled_at=now + timedelta(days=1 + i % 4, hours=2),
                                                location="مكتب المبيعات")
                reg["Appointment"].append(ap.pk)
        for slug, t, ex in POSTS:
            po, c = Post.objects.get_or_create(slug=slug, defaults=dict(title=t, excerpt=ex, is_published=True,
                                               body=f"<p>{ex}</p><p>محتوى عرض تقديمي. يُستبدل بمقالاتكم من لوحة الإدارة.</p>"))
            if c: reg["Post"].append(po.pk)
        for nm, tx in QUOTES:
            tt = Testimonial.objects.create(name=nm, text=tx, is_published=True)
            reg["Testimonial"].append(tt.pk)
        REG.parent.mkdir(parents=True, exist_ok=True)
        REG.write_text(json.dumps(reg))
        self.stdout.write(self.style.SUCCESS("تم تحميل بيانات العرض: " + ", ".join(f"{k} {len(v)}" for k, v in reg.items())))

    def remove(self):
        reg = _load_reg()
        if not reg:
            raise CommandError("لا توجد بيانات عرض محمّلة (ملف التسجيل غير موجود).")
        models = {"Appointment": Appointment, "FollowUp": FollowUp, "Lead": Lead, "Unit": Unit, "Project": Project,
                  "District": District, "Post": Post, "Testimonial": Testimonial}
        for name in ["Appointment", "FollowUp", "Lead", "Unit", "Project", "Post", "Testimonial", "District"]:
            M = models[name]
            qs = M.objects.filter(pk__in=reg.get(name, []))
            if name == "District":
                qs = qs.filter(projects__isnull=True)
            if name == "Project":
                for pr in qs:
                    if pr.cover:
                        pr.cover.delete(save=False)
            n = qs.count(); qs.delete()
            self.stdout.write(f"{name}: حُذف {n}")
        REG.unlink()
        self.stdout.write(self.style.SUCCESS("تم حذف بيانات العرض فقط."))
