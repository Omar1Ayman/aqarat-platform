"""المرحلة 14: سبب الخسارة، قوالب الرسائل."""
from django.core.exceptions import ValidationError
from django.urls import reverse

from crm.models import Activity, Lead, LostReason, MessageTemplate
from crm.services import render_template_text, template_context
from core.tests_phase10 import StaffBase


class LostReasonTests(StaffBase):
    def setUp(self):
        super().setUp()
        self.reason = LostReason.objects.filter(is_active=True).first()

    def post_status(self, lead, **extra):
        return self.client.post(reverse("dashboard:lead_status", args=[lead.pk]), {"status": "lost", **extra},
                                HTTP_X_REQUESTED_WITH="fetch")

    def test_seeded(self):
        self.assertGreaterEqual(LostReason.objects.count(), 8)
        self.assertGreaterEqual(MessageTemplate.objects.count(), 6)

    def test_lost_requires_reason(self):
        self.client.force_login(self.a1)
        r = self.post_status(self.l1)
        self.assertEqual(r.status_code, 400)
        self.l1.refresh_from_db(); self.assertNotEqual(self.l1.status, "lost")
        r = self.post_status(self.l1, lost_reason=99999)
        self.assertEqual(r.status_code, 400)

    def test_inactive_reason_rejected(self):
        LostReason.objects.filter(pk=self.reason.pk).update(is_active=False)
        self.client.force_login(self.a1)
        self.assertEqual(self.post_status(self.l1, lost_reason=self.reason.pk).status_code, 400)

    def test_lost_saves_reason_note_activity(self):
        self.client.force_login(self.a1)
        r = self.post_status(self.l1, lost_reason=self.reason.pk, lost_note="  قرر الانتظار  ")
        self.assertEqual(r.status_code, 200)
        self.l1.refresh_from_db()
        self.assertEqual(self.l1.status, "lost")
        self.assertEqual(self.l1.lost_reason, self.reason)
        self.assertEqual(self.l1.lost_note, "قرر الانتظار")
        self.assertIsNotNone(self.l1.lost_at)
        self.assertTrue(Activity.objects.filter(lead=self.l1, text__contains=self.reason.name).exists())

    def test_reopen_clears_reason(self):
        self.client.force_login(self.a1)
        self.post_status(self.l1, lost_reason=self.reason.pk)
        self.client.post(reverse("dashboard:lead_status", args=[self.l1.pk]), {"status": "contacted"})
        self.l1.refresh_from_db()
        self.assertEqual(self.l1.status, "contacted")
        self.assertIsNone(self.l1.lost_reason)
        self.assertIsNone(self.l1.lost_at)
        self.assertEqual(self.l1.lost_note, "")

    def test_agent_cannot_mark_others_lead(self):
        self.client.force_login(self.a1)
        self.assertEqual(self.post_status(self.l2, lost_reason=self.reason.pk).status_code, 404)

    def test_bulk_lost_requires_reason(self):
        self.client.force_login(self.mgr)
        self.client.post(reverse("dashboard:leads_bulk"), {"ids": [self.l1.pk], "bulk_action": "status:lost"})
        self.l1.refresh_from_db(); self.assertNotEqual(self.l1.status, "lost")
        self.client.post(reverse("dashboard:leads_bulk"), {"ids": [self.l1.pk], "bulk_action": "status:lost", "lost_reason": self.reason.pk})
        self.l1.refresh_from_db()
        self.assertEqual((self.l1.status, self.l1.lost_reason), ("lost", self.reason))

    def test_control_center_report_and_filter(self):
        self.l1.status = "lost"; self.l1.lost_reason = self.reason; self.l1.save()
        self.l2.status = "lost"; self.l2.save()  # بلا سبب (مثلاً من الأدمن)
        self.client.force_login(self.mgr)
        r = self.client.get(reverse("dashboard:control") + "?p=90")
        self.assertContains(r, "أسباب خسارة العملاء")
        self.assertContains(r, self.reason.name)
        self.assertContains(r, "غير محدد")
        r = self.client.get(reverse("dashboard:leads") + f"?status=lost&reason={self.reason.pk}")
        self.assertContains(r, self.l1.name)
        self.assertNotContains(r, self.l2.name)
        r = self.client.get(reverse("dashboard:leads") + "?status=lost&reason=none")
        self.assertContains(r, self.l2.name)

    def test_detail_shows_banner_and_export_column(self):
        self.l1.status = "lost"; self.l1.lost_reason = self.reason; self.l1.lost_note = "ملاحظة"; self.l1.save()
        self.client.force_login(self.mgr)
        self.assertContains(self.client.get(reverse("dashboard:lead_detail", args=[self.l1.pk])), "سبب الخسارة:")
        csv_text = self.client.get(reverse("dashboard:leads_export")).content.decode("utf-8")
        self.assertIn("سبب الخسارة", csv_text)
        self.assertIn(self.reason.name, csv_text)

    def test_board_and_detail_render_dialog(self):
        self.client.force_login(self.mgr)
        self.assertContains(self.client.get(reverse("dashboard:leads") + "?view=board"), 'id="lost-dialog"')
        self.assertContains(self.client.get(reverse("dashboard:lead_detail", args=[self.l1.pk])), 'id="lost-dialog"')


class TemplateTests(StaffBase):
    def test_render_variables_and_fallbacks(self):
        ctx = template_context(self.l1, agent=self.a1)
        out = render_template_text("أهلاً {name} من {company} - {project} - {price} - {nope}", ctx)
        self.assertNotIn("{name}", out)
        self.assertNotIn("{company}", out)
        self.assertIn("{nope}", out)  # غير معروف يبقى كما هو
        self.assertNotIn("{price}", out)

    def test_clean_rejects_unknown_variable(self):
        t = MessageTemplate(title="x", body="مرحبا {nmae}")
        with self.assertRaises(ValidationError):
            t.full_clean()
        MessageTemplate(title="x", body="مرحبا {name}").full_clean()

    def test_detail_lists_active_templates_only(self):
        MessageTemplate.objects.create(title="قالب مخفي فقط", body="x", is_active=False)
        MessageTemplate.objects.create(title="قالب ظاهر فقط", body="مرحبا {name}")
        self.client.force_login(self.a1)
        r = self.client.get(reverse("dashboard:lead_detail", args=[self.l1.pk]))
        self.assertContains(r, "قالب ظاهر فقط")
        self.assertNotContains(r, "قالب مخفي فقط")

    def test_html_escaped_in_template_text(self):
        MessageTemplate.objects.create(title="xss", body="<script>alert(1)</script> {name}")
        self.client.force_login(self.a1)
        r = self.client.get(reverse("dashboard:lead_detail", args=[self.l1.pk]))
        self.assertNotContains(r, "<script>alert(1)</script>")

    def test_template_used_logs_and_sets_first_contact(self):
        t = MessageTemplate.objects.first()
        self.client.force_login(self.a1)
        self.assertIsNone(self.l1.first_contact_at)
        r = self.client.post(reverse("dashboard:lead_template_used", args=[self.l1.pk]),
                             {"template": t.pk, "channel": "whatsapp"})
        self.assertEqual(r.status_code, 200)
        self.l1.refresh_from_db(); self.assertIsNotNone(self.l1.first_contact_at)
        self.assertTrue(Activity.objects.filter(lead=self.l1, text__contains=t.title).exists())

    def test_template_used_permissions(self):
        t = MessageTemplate.objects.first()
        url = reverse("dashboard:lead_template_used", args=[self.l2.pk])
        self.client.force_login(self.a1)
        self.assertEqual(self.client.post(url, {"template": t.pk}).status_code, 404)
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.post(url, {"template": t.pk}).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.post(url, {"template": t.pk}).status_code, 302)


class UnassignedLeadDetailTests(StaffBase):
    def test_detail_of_unassigned_lead_renders(self):
        """انحدار: صفحة عميل غير مسند كانت ترجع 500 (default على قيمة None)."""
        Lead.objects.filter(pk=self.l1.pk).update(assigned_to=None)
        self.client.force_login(self.mgr)
        r = self.client.get(reverse("dashboard:lead_detail", args=[self.l1.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "غير مسند")

    def test_detail_with_note_by_deleted_author(self):
        from crm.models import LeadNote
        LeadNote.objects.create(lead=self.l1, author=None, text="ملاحظة قديمة")
        self.client.force_login(self.mgr)
        r = self.client.get(reverse("dashboard:lead_detail", args=[self.l1.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "ملاحظة قديمة")


class FirstRunTests(StaffBase):
    def test_first_run_creates_admin_idempotent(self):
        import os
        from io import StringIO
        from django.contrib.auth import get_user_model
        from django.core.management import call_command
        from core.models import SiteSettings
        os.environ["FIRST_RUN_PASSWORD"] = "a-long-password-1"
        try:
            call_command("first_run", username="boss1", email="b@x.sa", company="شركة اختبار", stdout=StringIO())
            call_command("first_run", username="boss1", stdout=StringIO())
        finally:
            del os.environ["FIRST_RUN_PASSWORD"]
        u = get_user_model().objects.get(username="boss1")
        self.assertTrue(u.is_superuser and u.check_password("a-long-password-1"))
        self.assertEqual(SiteSettings.load().company_name_ar, "شركة اختبار")
