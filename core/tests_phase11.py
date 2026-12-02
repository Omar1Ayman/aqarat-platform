"""اختبارات المرحلة 11: 403 مخصصة، نقل العميل عبر القائمة، بحث الأسئلة الشائعة، الخصوصية."""
from django.urls import reverse

from .tests_phase10 import StaffBase
from crm.models import Lead


class Phase11Tests(StaffBase):
    def test_agent_gets_friendly_403_on_reports(self):
        self.client.force_login(self.a1)
        r = self.client.get(reverse("dashboard:reports"))
        self.assertEqual(r.status_code, 403)
        self.assertContains(r, "ليس لديك صلاحية", status_code=403)

    def test_board_has_move_select_per_card(self):
        self.client.force_login(self.a1)
        r = self.client.get(reverse("dashboard:leads") + "?view=board")
        self.assertContains(r, "data-move")
        self.assertContains(r, "ليد أول")

    def test_status_change_via_fetch_header(self):
        self.client.force_login(self.a1)
        r = self.client.post(reverse("dashboard:lead_status", args=[self.l1.pk]), {"status": "qualified"}, HTTP_X_REQUESTED_WITH="fetch")
        self.assertEqual(r.status_code, 200)
        self.l1.refresh_from_db(); self.assertEqual(self.l1.status, "qualified")

    def test_agent_cannot_move_others_lead(self):
        self.client.force_login(self.a1)
        r = self.client.post(reverse("dashboard:lead_status", args=[self.l2.pk]), {"status": "won"}, HTTP_X_REQUESTED_WITH="fetch")
        self.assertEqual(r.status_code, 404)

    def test_privacy_toc_and_typo_fixed(self):
        r = self.client.get(reverse("core:privacy"))
        self.assertContains(r, 'id="p-rights"'); self.assertContains(r, "تمارس حقوقك"); self.assertNotContains(r, "تتمرّن")

    def test_faq_page_ok(self):
        self.assertEqual(self.client.get(reverse("core:faq")).status_code, 200)
