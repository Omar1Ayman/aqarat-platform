"""المرحلة 23: حراسة مصفوفة الصلاحيات من الانحراف عن الصلاحيات الفعلية.

يفتح صفحات الأدمن الفعلية بكل دور ويقارنها بما تقوله ROLE_MATRIX في صفحة
«الأدوار والصلاحيات»، فلا يعد النص بشيء لا يملكه الدور (ولا يخفي شيئاً يملكه).
"""
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.test import TestCase

from dashboard.views_admin import ROLE_MATRIX

User = get_user_model()
COL = {"agent": 2, "manager": 3, "superuser": 4}

# بند المصفوفة (بداية النص) ← صفحات أدمن تمثّله (app/model)
CHECKS = {
    "إدارة المشاريع والمباني": ["properties/project", "properties/building", "properties/unit", "properties/paymentplan"],
    "إدارة المدونة وأقسام": ["cms/post", "cms/homesection"],
    "بقية المحتوى": ["cms/page", "cms/faq", "cms/testimonial", "core/offer", "cms/mediaasset",
                      "cms/constructionupdate", "cms/truststat", "cms/feature", "cms/processstep",
                      "cms/financingpartner"],
    "الأحياء وجولات": ["properties/district", "properties/mediatour", "properties/nearbyplace",
                       "properties/unitstatushistory"],
    "الحملات التسويقية": ["crm/campaign", "crm/assignmentrule"],
    "أسباب الخسارة": ["crm/lostreason", "crm/messagetemplate", "crm/whatsappsession", "crm/whatsappclick"],
    "معالجة طلبات الخصوصية": ["core/privacyrequest"],
    "إعدادات الموقع": ["core/sitesettings"],
    "إنشاء حسابات": ["auth/user", "auth/group"],
    "صفحة سجلّات الأدمن": ["admin/logentry"],
}


def _row(prefix):
    rows = [r for r in ROLE_MATRIX if r[0].startswith(prefix)]
    assert len(rows) == 1, prefix
    return rows[0]


class RoleMatrixDriftTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("setup_roles", verbosity=0)
        cls.users = {
            "agent": User.objects.create_user("p23-agent", is_staff=True),
            "manager": User.objects.create_user("p23-mgr", is_staff=True),
            "superuser": User.objects.create_superuser("p23-su", "s@example.com", "Pw-p23-Local-Only-77"),
        }
        cls.users["agent"].groups.add(Group.objects.get(name="مندوب مبيعات"))
        cls.users["manager"].groups.add(Group.objects.get(name="مدير مبيعات"))

    def _status(self, role, path):
        self.client.force_login(self.users[role])
        return self.client.get(f"/admin/{path}/").status_code

    def test_admin_access_matches_matrix(self):
        for prefix, models in CHECKS.items():
            row = _row(prefix)
            for role, col in COL.items():
                cell = row[col]
                for m in models:
                    code = self._status(role, m)
                    if cell == "نعم":
                        self.assertEqual(code, 200, f"{role} يجب أن يفتح {m} ({prefix})")
                    elif cell == "لا":
                        self.assertEqual(code, 403, f"{role} يجب ألا يفتح {m} ({prefix})")

    def test_agent_view_only_projects_and_units(self):
        row = _row("إدارة المشاريع والمباني")
        self.assertIn("عرض", row[2])
        for m in ("properties/project", "properties/unit"):
            self.assertEqual(self._status("agent", m), 200)
        for m in ("properties/building", "properties/paymentplan"):
            self.assertEqual(self._status("agent", m), 403)
        self.client.force_login(self.users["agent"])
        self.assertEqual(self.client.get("/admin/properties/project/add/").status_code, 403)

    def test_dashboard_pages_match_matrix(self):
        row = _row("مركز الإدارة وملخص")
        for role, col in COL.items():
            want = 200 if row[col] == "نعم" else 403
            for url in ("/dashboard/control/", "/dashboard/executive/", "/dashboard/reports/"):
                self.client.force_login(self.users[role])
                self.assertEqual(self.client.get(url).status_code, want, f"{role} {url}")

    def test_every_matrix_row_has_five_cells(self):
        for r in ROLE_MATRIX:
            self.assertEqual(len(r), 5, r[0])
