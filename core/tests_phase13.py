"""المرحلة 13: مركز الإدارة، تصدير/استيراد، إجراءات جماعية، أول تواصل."""
import datetime

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone

from crm.models import Lead, LeadNote, LostReason
from core.tests_phase10 import StaffBase


class ControlCenterTests(StaffBase):
    def test_only_managers(self):
        for u in (self.a1, self.outsider):
            self.client.force_login(u)
            for name in ("control", "team", "leads_export", "leads_import"):
                self.assertEqual(self.client.get(reverse(f"dashboard:{name}")).status_code, 403, (u, name))
        self.client.logout()
        self.assertEqual(self.client.get(reverse("dashboard:control")).status_code, 302)

    def test_control_renders_and_periods(self):
        self.client.force_login(self.mgr)
        for p in ("7", "30", "90", "zzz"):
            r = self.client.get(reverse("dashboard:control") + f"?p={p}")
            self.assertEqual(r.status_code, 200)
        self.assertContains(r, "أداء الفريق")
        self.assertContains(r, "t1")

    def test_alert_uncontacted(self):
        Lead.objects.filter(pk=self.l1.pk).update(created_at=timezone.now() - datetime.timedelta(hours=3))
        self.client.force_login(self.mgr)
        self.assertContains(self.client.get(reverse("dashboard:control")), "لم يُتواصل معه")

    def test_first_contact_set_on_status_and_note(self):
        self.assertIsNone(self.l1.first_contact_at)
        self.l1.status = "contacted"; self.l1.save()
        self.l1.refresh_from_db()
        self.assertIsNotNone(self.l1.first_contact_at)
        self.client.force_login(self.a2)
        self.client.post(reverse("dashboard:lead_detail", args=[self.l2.pk]), {"action": "note", "note-text": "اتصلت"})
        self.l2.refresh_from_db()
        self.assertIsNotNone(self.l2.first_contact_at)

    def test_first_contact_with_update_fields(self):
        self.l1.status = "qualified"; self.l1.save(update_fields=["status"])
        self.l1.refresh_from_db()
        self.assertIsNotNone(self.l1.first_contact_at)


class ExportImportBulkTests(StaffBase):
    def test_export_csv_and_formula_escape(self):
        Lead.objects.create(name="=HYPERLINK(1)", phone="0552000000")
        self.client.force_login(self.mgr)
        r = self.client.get(reverse("dashboard:leads_export"))
        self.assertEqual(r["Content-Type"], "text/csv; charset=utf-8")
        body = r.content.decode("utf-8-sig")
        self.assertIn("ليد أول", body)
        self.assertIn("'=HYPERLINK(1)", body)
        r = self.client.get(reverse("dashboard:leads_export") + "?status=won")
        self.assertNotIn("ليد أول", r.content.decode("utf-8-sig"))

    def test_import_creates_flags_dupes_rejects_bad(self):
        csv_text = "name,phone,email,source,budget_max\nسعد,0553000001,,phone,500000\nمكرر,0551000001,,other,\n,123,,,\n"
        f = SimpleUploadedFile("x.csv", csv_text.encode("utf-8-sig"), content_type="text/csv")
        self.client.force_login(self.mgr)
        r = self.client.post(reverse("dashboard:leads_import"), {"file": f})
        self.assertContains(r, "نتيجة الاستيراد")
        self.assertTrue(Lead.objects.filter(name="سعد", source="phone", budget_max=500000).exists())
        self.assertTrue(Lead.objects.get(name="مكرر").duplicate_of_id)
        self.assertEqual(r.context["result"]["bad"], 1)

    def test_import_template_download(self):
        self.client.force_login(self.mgr)
        r = self.client.get(reverse("dashboard:leads_import") + "?template=1")
        self.assertIn(b"name,phone", r.content)

    def test_bulk_assign_and_status(self):
        self.client.force_login(self.mgr)
        r = self.client.post(reverse("dashboard:leads_bulk"), {"ids": [self.l1.pk, self.l2.pk], "bulk_action": f"assign:{self.a2.pk}"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Lead.objects.filter(assigned_to=self.a2).count(), 2)
        self.client.post(reverse("dashboard:leads_bulk"), {"ids": [self.l1.pk], "bulk_action": "status:lost", "lost_reason": LostReason.objects.first().pk})
        self.l1.refresh_from_db(); self.assertEqual(self.l1.status, "lost")
        self.client.post(reverse("dashboard:leads_bulk"), {"ids": [self.l1.pk], "bulk_action": "assign:none"})
        self.l1.refresh_from_db(); self.assertIsNone(self.l1.assigned_to)

    def test_bulk_forbidden_for_agent_and_csrf_post_only(self):
        self.client.force_login(self.a1)
        r = self.client.post(reverse("dashboard:leads_bulk"), {"ids": [self.l2.pk], "bulk_action": "status:won"})
        self.assertEqual(r.status_code, 403)
        self.l2.refresh_from_db(); self.assertNotEqual(self.l2.status, "won")
        self.client.force_login(self.mgr)
        self.assertEqual(self.client.get(reverse("dashboard:leads_bulk")).status_code, 405)

    def test_leads_list_shows_bulk_only_to_manager(self):
        self.client.force_login(self.mgr)
        self.assertContains(self.client.get(reverse("dashboard:leads")), "data-bulk")
        self.client.force_login(self.a1)
        self.assertNotContains(self.client.get(reverse("dashboard:leads")), "data-bulk")

    def test_admin_branding_renders(self):
        from django.contrib.auth import get_user_model
        su = get_user_model().objects.create_superuser("su", "s@x.co", "pw")
        self.client.force_login(su)
        from django.conf import settings
        r = self.client.get("/" + settings.ADMIN_URL)
        self.assertContains(r, "مركز الإدارة")
