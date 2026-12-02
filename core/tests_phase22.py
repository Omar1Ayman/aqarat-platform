"""المرحلة 22: تلميع تجربة الاستخدام ومزايا البيع.

- فلترة سريعة بالفترة في قائمة العملاء (اليوم / آخر 7 أيام / آخر 30 يوماً)
  وتمريرها لتصدير CSV.
- نسخة طباعة نظيفة لملخص الإدارة: ترويسة باسم الشركة والتاريخ تظهر على الورق
  فقط، وزر «طباعة الملخص»، وقواعد @media print تجبر لوحة فاتحة وتخفي عناصر
  الشاشة.
- مواعيد متابعة جاهزة في ملف العميل (غداً/بعد 3 أيام/بعد أسبوع 9 صباحاً)
  تُعبّأ بضغطة واحدة (JavaScript تدريجي، بلا inline حفاظاً على CSP).
"""
import datetime

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from crm.models import Lead
from .tests_phase10 import StaffBase


def _age(lead, days):
    """أرجع تاريخ إنشاء العميل إلى الوراء (auto_now_add يمنع التمرير عند الإنشاء)."""
    Lead.objects.filter(pk=lead.pk).update(
        created_at=timezone.now() - datetime.timedelta(days=days))


class LeadsWhenFilterTests(StaffBase):
    def setUp(self):
        super().setUp()
        self.old = Lead.objects.create(name="عميل قديم", phone="0551000099", assigned_to=self.a1)
        _age(self.old, 10)
        self.client.force_login(self.a1)

    def test_today_only(self):
        r = self.client.get(reverse("dashboard:leads") + "?when=today")
        self.assertContains(r, "ليد أول")
        self.assertNotContains(r, "عميل قديم")

    def test_last_7_days_excludes_older(self):
        r = self.client.get(reverse("dashboard:leads") + "?when=7d")
        self.assertContains(r, "ليد أول")
        self.assertNotContains(r, "عميل قديم")

    def test_last_30_days_includes_older(self):
        r = self.client.get(reverse("dashboard:leads") + "?when=30d")
        self.assertContains(r, "عميل قديم")

    def test_invalid_when_ignored(self):
        r = self.client.get(reverse("dashboard:leads") + "?when=xyz")
        self.assertContains(r, "عميل قديم")
        self.assertContains(r, "ليد أول")

    def test_period_chips_render_and_keep_state(self):
        r = self.client.get(reverse("dashboard:leads") + "?when=7d&status=new")
        self.assertContains(r, "آخر 7 أيام")
        self.assertContains(r, 'name="when" value="7d"')
        # شريحة الحالة تحمل الفترة المختارة حتى لا تضيع عند التنقل
        self.assertContains(r, "when=7d")


class ExportWhenFilterTests(StaffBase):
    def test_export_respects_period(self):
        old = Lead.objects.create(name="عميل التصدير القديم", phone="0551000098")
        _age(old, 40)
        self.client.force_login(self.mgr)
        r = self.client.get(reverse("dashboard:leads_export") + "?when=today")
        self.assertEqual(r.status_code, 200)
        body = b"".join(r.streaming_content if hasattr(r, "streaming_content") else [r.content]).decode("utf-8")
        self.assertIn("ليد أول", body)
        self.assertNotIn("عميل التصدير القديم", body)


class FollowupPresetTests(StaffBase):
    def test_presets_render_on_lead_page(self):
        self.client.force_login(self.a1)
        r = self.client.get(reverse("dashboard:lead_detail", args=[self.l1.pk]))
        self.assertContains(r, 'data-fu-preset="1"')
        self.assertContains(r, 'data-fu-preset="3"')
        self.assertContains(r, 'data-fu-preset="7"')
        # حقل الموعد الذي تعبّئه الأزرار موجود بنفس المعرّف الذي يستهدفه JS
        self.assertContains(r, 'id="id_fu-due_at"')


class ExecutivePrintTests(StaffBase):
    def test_print_header_and_button(self):
        self.client.force_login(self.mgr)
        r = self.client.get(reverse("dashboard:executive"))
        # ترويسة الورق: اسم الشركة والفترة، مخفية على الشاشة
        self.assertContains(r, 'class="print-only print-head"')
        self.assertContains(r, "ملخص الإدارة عن آخر")
        # زر الطباعة
        self.assertContains(r, "data-print")
        self.assertContains(r, "طباعة الملخص")

    def test_print_stylesheet_rules_exist(self):
        from django.conf import settings
        css = (settings.BASE_DIR / "static" / "css" / "main.css").read_text(encoding="utf-8")
        self.assertIn("@media print", css)
        # ترويسة الورق مخفية على الشاشة وتظهر عند الطباعة
        self.assertIn(".print-only { display: none !important; }", css)
        self.assertIn(".print-only { display: block !important; }", css)
        # إخفاء عناصر الشاشة عند الطباعة
        self.assertIn(".staff-head-actions", css)
        self.assertIn(".staff-nav", css)
        # لوحة فاتحة مفروضة في الورق حتى مع الوضع الداكن
        self.assertIn("--bg: #ffffff", css)
