"""المرحلة 21: تشديد الأمان والصلاحيات.

- الإسناد (التلقائي round-robin واليدوي) يقتصر على فريق المبيعات.
- استعادة/تغيير كلمة المرور محدودة المعدل.
- سياسة كلمات مرور أقوى (شائعة/رقمية/مشابهة للاسم).
- صفحة الأدوار والصلاحيات للمدير فقط.
- ترويسة Cross-Origin-Opener-Policy، وrobots.txt يتبع ADMIN_URL.
"""
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from crm.models import Lead
from crm.services import assign_round_robin, sales_assignable_users
from dashboard.views_admin import _csv_cell

User = get_user_model()


def _group(name):
    return Group.objects.get_or_create(name=name)[0]


class AssignmentPoolTests(TestCase):
    """لا يُسند عميل لحساب خارج فريق المبيعات مهما كان staff."""

    def setUp(self):
        self.agent = User.objects.create_user("p21-agent", is_staff=True)
        self.agent.groups.add(_group("مندوب مبيعات"))
        self.plain_staff = User.objects.create_user("p21-plain", is_staff=True)

    def test_round_robin_skips_plain_staff(self):
        lead = Lead.objects.create(name="عميل", phone="0500000099")
        assign_round_robin(lead)
        self.assertEqual(lead.assigned_to, self.agent)

    def test_assignable_users_excludes_plain_staff(self):
        pool = sales_assignable_users()
        self.assertIn(self.agent, pool)
        self.assertNotIn(self.plain_staff, pool)

    def test_manual_assign_to_outsider_rejected(self):
        mgr = User.objects.create_user("p21-mgr", is_staff=True)
        mgr.groups.add(_group("مدير مبيعات"))
        lead = Lead.objects.create(name="عميل", phone="0500000098", assigned_to=self.agent)
        self.client.force_login(mgr)
        response = self.client.post(
            reverse("dashboard:lead_detail", args=[lead.pk]),
            {"action": "assign", "agent": str(self.plain_staff.pk)})
        self.assertEqual(response.status_code, 302)
        lead.refresh_from_db()
        self.assertEqual(lead.assigned_to, self.agent,
                         "رفض الإسناد لحساب خارج الفريق يجب ألا يُقرأ كإلغاء إسناد")

    def test_manual_unassign_still_works(self):
        mgr = User.objects.create_user("p21-mgr2", is_staff=True)
        mgr.groups.add(_group("مدير مبيعات"))
        lead = Lead.objects.create(name="عميل", phone="0500000097", assigned_to=self.agent)
        self.client.force_login(mgr)
        self.client.post(reverse("dashboard:lead_detail", args=[lead.pk]),
                         {"action": "assign", "agent": ""})
        lead.refresh_from_db()
        self.assertIsNone(lead.assigned_to)


class PasswordPolicyTests(TestCase):
    def test_common_password_rejected(self):
        from django.core.exceptions import ValidationError
        from django.contrib.auth.password_validation import validate_password
        with self.assertRaises(ValidationError):
            validate_password("password")
        with self.assertRaises(ValidationError):
            validate_password("12345678")  # رقمية بالكامل

    def test_strong_password_accepted(self):
        from django.contrib.auth.password_validation import validate_password
        validate_password("R3al-Estate!2026")  # لا استثناء

    def test_password_reset_rate_limited(self):
        cache.clear()
        url = reverse("password_reset")
        last = None
        for _ in range(6):  # الحد 5/ساعة
            last = self.client.post(url, {"email": "a@b.com"})
        self.assertEqual(last.status_code, 429)
        cache.clear()

    def test_password_change_rate_limited(self):
        cache.clear()
        u = User.objects.create_user("p21-pw", password="OldPass!2026", is_staff=True)
        self.client.force_login(u)
        url = reverse("password_change")
        last = None
        for _ in range(11):  # الحد 10/ربع ساعة
            last = self.client.post(url, {
                "old_password": "wrong", "new_password1": "XyZ!987654", "new_password2": "XyZ!987654"})
        self.assertEqual(last.status_code, 429)
        cache.clear()


class RolesGuideTests(TestCase):
    def setUp(self):
        self.agent = User.objects.create_user("p21-r-agent", is_staff=True)
        self.agent.groups.add(_group("مندوب مبيعات"))
        self.mgr = User.objects.create_user("p21-r-mgr", is_staff=True)
        self.mgr.groups.add(_group("مدير مبيعات"))

    def test_anonymous_redirected(self):
        response = self.client.get(reverse("dashboard:roles"))
        self.assertEqual(response.status_code, 302)

    def test_agent_forbidden(self):
        self.client.force_login(self.agent)
        self.assertEqual(self.client.get(reverse("dashboard:roles")).status_code, 403)

    def test_manager_sees_matrix(self):
        self.client.force_login(self.mgr)
        response = self.client.get(reverse("dashboard:roles"))
        self.assertContains(response, "مصفوفة الصلاحيات")
        self.assertContains(response, "مندوب مبيعات")
        self.assertContains(response, "مشرف أعلى")

    def test_nav_shows_roles_for_manager_only(self):
        self.client.force_login(self.mgr)
        self.assertContains(self.client.get(reverse("dashboard:index")), "الأدوار والصلاحيات")
        self.client.force_login(self.agent)
        self.assertNotContains(self.client.get(reverse("dashboard:index")), "الأدوار والصلاحيات")


class SecurityHeadersTests(TestCase):
    def test_coop_header_present(self):
        response = self.client.get(reverse("core:home"))
        self.assertEqual(response.headers.get("Cross-Origin-Opener-Policy"), "same-origin")

    def test_csp_still_present(self):
        response = self.client.get(reverse("core:home"))
        self.assertIn("default-src 'self'", response.headers.get("Content-Security-Policy", ""))

    def test_robots_follows_admin_url(self):
        response = self.client.get("/robots.txt")
        from django.conf import settings
        self.assertEqual(response.status_code, 200)
        self.assertIn(f"Disallow: /{settings.ADMIN_URL.rstrip('/')}/", response.content.decode())


class CsvInjectionTests(TestCase):
    def test_formula_cells_escaped(self):
        for bad in ("=cmd", "+2+3", "-10", "@sum", "\tTAB"):
            self.assertTrue(_csv_cell(bad).startswith("'"))
        self.assertEqual(_csv_cell("نص عادي"), "نص عادي")
        self.assertEqual(_csv_cell(None), "")


@override_settings(ADMIN_URL="manage-secret-9x/")
class AdminUrlRobotsTests(TestCase):
    def test_custom_admin_url_in_robots(self):
        response = self.client.get("/robots.txt")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Disallow: /manage-secret-9x/", response.content.decode())


class AdminScopingTests(TestCase):
    """أدمن المتابعات/المواعيد كان يكشف كل العملاء للمندوب؛ الآن عملاءه فقط."""

    def setUp(self):
        import datetime

        from django.utils import timezone

        from crm.models import FollowUp
        self.agent = User.objects.create_user("p21-a1", is_staff=True)
        self.agent.groups.add(_group("مندوب مبيعات"))
        self.other = User.objects.create_user("p21-a2", is_staff=True)
        self.other.groups.add(_group("مندوب مبيعات"))
        from core.management.commands.setup_roles import AGENT_PERMS
        from django.contrib.auth.models import Permission
        perms = Permission.objects.filter(
            content_type__app_label="crm",
            codename__in=[c.split(".")[1] for c in AGENT_PERMS if c.startswith("crm.")])
        for u in (self.agent, self.other):
            u.user_permissions.add(*perms)
        mine = Lead.objects.create(name="عميلي", phone="0501111111", assigned_to=self.agent)
        theirs = Lead.objects.create(name="عميل زميلي", phone="0502222222", assigned_to=self.other)
        FollowUp.objects.create(lead=mine, agent=self.agent, note="متابعتي",
                                due_at=timezone.now() + datetime.timedelta(days=1))
        FollowUp.objects.create(lead=theirs, agent=self.other, note="متابعة الزميل",
                                due_at=timezone.now() + datetime.timedelta(days=1))

    def test_followup_admin_scoped_for_agent(self):
        self.client.force_login(self.agent)
        response = self.client.get("/admin/crm/followup/")
        self.assertContains(response, "متابعتي")
        self.assertNotContains(response, "متابعة الزميل")

    def test_appointment_admin_hides_other_leads(self):
        import datetime

        from django.utils import timezone

        from crm.models import Appointment
        Appointment.objects.create(lead=Lead.objects.get(phone="0502222222"),
                                   scheduled_at=timezone.now() + datetime.timedelta(days=2))
        self.client.force_login(self.agent)
        response = self.client.get("/admin/crm/appointment/")
        self.assertNotContains(response, "عميل زميلي")
