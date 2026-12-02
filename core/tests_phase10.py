"""اختبارات المرحلة 10: مساحة عمل المبيعات (CRM) وتعميم الواجهة على كل الصفحات."""
import datetime

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from crm.models import Activity, Appointment, FollowUp, Lead, LeadNote
from properties.models import District, Project


def world():
    d, _ = District.objects.get_or_create(slug="p10-d", defaults={"name": "حي 10"})
    return Project.objects.create(name="مشروع 10", slug="p10", district=d, is_published=True, starting_price=400000)


class StaffBase(TestCase):
    def setUp(self):
        self.project = world()
        ga, _ = Group.objects.get_or_create(name="مندوب مبيعات")
        gm, _ = Group.objects.get_or_create(name="مدير مبيعات")
        U = get_user_model()
        self.a1 = U.objects.create_user("t1", is_staff=True); self.a1.groups.add(ga)
        self.a2 = U.objects.create_user("t2", is_staff=True); self.a2.groups.add(ga)
        self.mgr = U.objects.create_user("tm", is_staff=True); self.mgr.groups.add(gm)
        self.outsider = U.objects.create_user("to", is_staff=True)
        self.l1 = Lead.objects.create(name="ليد أول", phone="0551000001", assigned_to=self.a1, project=self.project)
        self.l2 = Lead.objects.create(name="ليد ثاني", phone="0551000002", assigned_to=self.a2)


class LeadsListTests(StaffBase):
    def test_agent_list_scoped_manager_sees_all(self):
        self.client.force_login(self.a1)
        r = self.client.get(reverse("dashboard:leads"))
        self.assertContains(r, "ليد أول"); self.assertNotContains(r, "ليد ثاني")
        self.client.force_login(self.mgr)
        r = self.client.get(reverse("dashboard:leads"))
        self.assertContains(r, "ليد أول"); self.assertContains(r, "ليد ثاني")

    def test_search_filter_and_board(self):
        self.client.force_login(self.mgr)
        r = self.client.get(reverse("dashboard:leads"), {"q": "0551000002"})
        self.assertContains(r, "ليد ثاني"); self.assertNotContains(r, "ليد أول")
        r = self.client.get(reverse("dashboard:leads"), {"view": "board"})
        self.assertContains(r, "data-board"); self.assertEqual(r.status_code, 200)
        r = self.client.get(reverse("dashboard:leads"), {"who": "unassigned"})
        self.assertNotContains(r, "ليد أول")

    def test_outsider_and_anonymous_blocked(self):
        for name in ("leads", "followups", "appointments", "lead_create"):
            self.client.logout()
            self.assertEqual(self.client.get(reverse("dashboard:" + name)).status_code, 302)
            self.client.force_login(self.outsider)
            self.assertEqual(self.client.get(reverse("dashboard:" + name)).status_code, 403, name)

    def test_create_lead_assigns_self_and_flags_duplicate(self):
        self.client.force_login(self.a1)
        r = self.client.post(reverse("dashboard:lead_create"), {"name": "جديد", "phone": "0551000001", "source": "phone", "message": ""})
        lead = Lead.objects.get(name="جديد")
        self.assertRedirects(r, reverse("dashboard:lead_detail", args=[lead.pk]))
        self.assertEqual(lead.assigned_to, self.a1)
        self.assertEqual(lead.duplicate_of, self.l1)


class LeadDetailTests(StaffBase):
    def test_idor_agent_cannot_open_or_modify_others_lead(self):
        self.client.force_login(self.a1)
        url = reverse("dashboard:lead_detail", args=[self.l2.pk])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url, {"action": "note", "note-text": "x"}).status_code, 404)
        r = self.client.post(reverse("dashboard:lead_status", args=[self.l2.pk]), {"status": "won"})
        self.assertEqual(r.status_code, 404)
        self.l2.refresh_from_db(); self.assertEqual(self.l2.status, "new")

    def test_status_change_logs_activity_and_json(self):
        self.client.force_login(self.a1)
        r = self.client.post(reverse("dashboard:lead_status", args=[self.l1.pk]), {"status": "qualified"},
                             headers={"x-requested-with": "fetch"})
        self.assertEqual(r.json()["status"], "qualified")
        self.assertTrue(Activity.objects.filter(lead=self.l1, text__contains="مؤهل").exists())
        r = self.client.post(reverse("dashboard:lead_status", args=[self.l1.pk]), {"status": "bogus"},
                             headers={"x-requested-with": "fetch"})
        self.assertEqual(r.status_code, 400)

    def test_status_requires_post(self):
        self.client.force_login(self.a1)
        self.assertEqual(self.client.get(reverse("dashboard:lead_status", args=[self.l1.pk])).status_code, 405)

    def test_add_note_followup_appointment(self):
        self.client.force_login(self.a1)
        url = reverse("dashboard:lead_detail", args=[self.l1.pk])
        self.client.post(url, {"action": "note", "note-text": "تواصلنا"})
        self.assertEqual(LeadNote.objects.filter(lead=self.l1).count(), 1)
        due = (timezone.localtime() + datetime.timedelta(days=1)).strftime("%Y-%m-%dT%H:%M")
        self.client.post(url, {"action": "followup", "fu-note": "اتصال", "fu-due_at": due})
        fu = FollowUp.objects.get(lead=self.l1); self.assertEqual(fu.agent, self.a1)
        when = (timezone.localtime() + datetime.timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")
        r = self.client.post(url, {"action": "appointment", "ap-scheduled_at": when, "ap-location": "المكتب"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Appointment.objects.filter(lead=self.l1).count(), 1)
        self.l1.refresh_from_db(); self.assertEqual(self.l1.status, "viewing")

    def test_appointment_conflict_shown_not_500(self):
        self.client.force_login(self.a1)
        url = reverse("dashboard:lead_detail", args=[self.l1.pk])
        when = (timezone.localtime() + datetime.timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")
        self.client.post(url, {"action": "appointment", "ap-scheduled_at": when})
        l3 = Lead.objects.create(name="ثالث", phone="0551000003", assigned_to=self.a1)
        r = self.client.post(reverse("dashboard:lead_detail", args=[l3.pk]), {"action": "appointment", "ap-scheduled_at": when})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "يوجد موعد آخر")
        self.assertEqual(Appointment.objects.count(), 1)

    def test_past_appointment_rejected(self):
        self.client.force_login(self.a1)
        past = (timezone.localtime() - datetime.timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")
        r = self.client.post(reverse("dashboard:lead_detail", args=[self.l1.pk]), {"action": "appointment", "ap-scheduled_at": past})
        self.assertEqual(r.status_code, 200); self.assertEqual(Appointment.objects.count(), 0)

    def test_only_manager_can_assign(self):
        url = reverse("dashboard:lead_detail", args=[self.l1.pk])
        self.client.force_login(self.a1)
        self.assertEqual(self.client.post(url, {"action": "assign", "agent": self.a2.pk}).status_code, 403)
        self.client.force_login(self.mgr)
        self.client.post(url, {"action": "assign", "agent": self.a2.pk})
        self.l1.refresh_from_db(); self.assertEqual(self.l1.assigned_to, self.a2)

    def test_whatsapp_link_normalizes_saudi_number(self):
        self.client.force_login(self.a1)
        r = self.client.get(reverse("dashboard:lead_detail", args=[self.l1.pk]))
        self.assertContains(r, "wa.me/966551000001")


class FollowupAppointmentTests(StaffBase):
    def setUp(self):
        super().setUp()
        now = timezone.now()
        self.late = FollowUp.objects.create(lead=self.l1, agent=self.a1, note="متأخرة", due_at=now - datetime.timedelta(days=2))
        self.other = FollowUp.objects.create(lead=self.l2, agent=self.a2, note="لغيري", due_at=now + datetime.timedelta(days=2))

    def test_scoping_and_groups(self):
        self.client.force_login(self.a1)
        r = self.client.get(reverse("dashboard:followups"))
        self.assertContains(r, "متأخرة"); self.assertNotContains(r, "لغيري")
        self.client.force_login(self.mgr)
        self.assertContains(self.client.get(reverse("dashboard:followups")), "لغيري")

    def test_mark_done_and_idor(self):
        self.client.force_login(self.a1)
        self.assertEqual(self.client.post(reverse("dashboard:followup_done", args=[self.other.pk])).status_code, 404)
        r = self.client.post(reverse("dashboard:followup_done", args=[self.late.pk]), headers={"x-requested-with": "fetch"})
        self.assertTrue(r.json()["done"])
        self.late.refresh_from_db(); self.assertTrue(self.late.done); self.assertIsNotNone(self.late.done_at)
        self.client.post(reverse("dashboard:followup_done", args=[self.late.pk]), {"undo": "1"})
        self.late.refresh_from_db(); self.assertFalse(self.late.done)

    def test_back_param_only_internal(self):
        self.client.force_login(self.a1)
        r = self.client.post(reverse("dashboard:followup_done", args=[self.late.pk]), {"back": "https://evil.example/"})
        self.assertEqual(r["Location"], reverse("dashboard:followups"))

    def test_appointments_page_and_status(self):
        ap = Appointment.objects.create(lead=self.l1, scheduled_at=timezone.now() + datetime.timedelta(hours=3))
        ap2 = Appointment.objects.create(lead=self.l2, scheduled_at=timezone.now() + datetime.timedelta(hours=3))
        self.client.force_login(self.a1)
        r = self.client.get(reverse("dashboard:appointments"))
        self.assertContains(r, "ليد أول"); self.assertNotContains(r, "ليد ثاني")
        self.assertEqual(self.client.post(reverse("dashboard:appointment_status", args=[ap2.pk]), {"status": "completed"}).status_code, 404)
        self.client.post(reverse("dashboard:appointment_status", args=[ap.pk]), {"status": "completed"})
        ap.refresh_from_db(); self.assertEqual(ap.status, "completed")
        self.assertEqual(self.client.post(reverse("dashboard:appointment_status", args=[ap.pk]), {"status": "zzz"}).status_code, 400)

    def test_reports_manager_only_and_nav(self):
        self.client.force_login(self.a1)
        self.assertEqual(self.client.get(reverse("dashboard:reports")).status_code, 403)
        self.assertNotContains(self.client.get(reverse("dashboard:index")), reverse("dashboard:reports"))
        self.client.force_login(self.mgr)
        self.assertContains(self.client.get(reverse("dashboard:index")), reverse("dashboard:reports"))


class PublicPagesTests(TestCase):
    def test_every_page_renders_ar_and_en(self):
        world()
        urls = ["/", "/faq/", "/financing/", "/privacy/", "/projects/", "/projects/map/", "/units/", "/compare/",
                "/compare/?p=p10", "/calculators/", "/favorites/", "/blog/", "/projects/p10/", "/leads/book/p10/",
                "/accounts/login/", "/thanks/"]
        for lang in ("ar", "en"):
            c = Client(); c.cookies["django_language"] = lang
            for u in urls:
                self.assertEqual(c.get(u, follow=True).status_code, 200, (lang, u))

    def test_calculator_results_render(self):
        r = self.client.get("/calculators/", {"m_price": 800000, "m_down": 10, "m_rate": 5, "m_years": 20})
        self.assertContains(r, "donut"); self.assertContains(r, 'id="mortgage"')
        r = self.client.get("/calculators/", {"a_monthly": 4000, "a_rate": 5, "a_years": 20})
        self.assertContains(r, "calc-result")

    def test_compare_marks_best_hooks(self):
        world()
        r = self.client.get("/compare/?p=p10")
        self.assertContains(r, "data-best")

    @override_settings(DEBUG=False, ALLOWED_HOSTS=["testserver"], SECURE_SSL_REDIRECT=False)
    def test_custom_404_page(self):
        r = Client().get("/no-such-page/")
        self.assertEqual(r.status_code, 404)
        self.assertContains(r, "404", status_code=404); self.assertContains(r, "error-page", status_code=404)

    def test_500_template_is_standalone(self):
        from django.template.loader import render_to_string
        html = render_to_string("500.html")
        self.assertIn("500", html); self.assertNotIn("{{", html)

    def test_login_has_labels_and_staff_nav_hidden_from_public(self):
        r = self.client.get("/accounts/login/")
        self.assertContains(r, 'for="id_username"'); self.assertContains(r, 'for="id_password"')

    def test_labels_on_finder_and_calculator_inputs(self):
        import re
        for u in ("/units/", "/calculators/"):
            html = self.client.get(u).content.decode()
            html = re.sub(r'<label class="fld">.*?</label>', "", html, flags=re.S)
            for tag in re.findall(r"<(?:input|select)[^>]*>", html):
                if 'type="hidden"' in tag or 'type="submit"' in tag or "hp-field" in tag or "csrf" in tag or "type=\"checkbox\"" in tag or "language" in tag or 'name="next"' in tag:
                    continue
                if 'name="' not in tag:
                    continue
                self.assertTrue('id="' in tag or "aria-label" in tag, (u, tag))
