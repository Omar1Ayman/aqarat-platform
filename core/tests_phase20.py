"""المرحلة 20: ملخص الإدارة — أداء الفريق وسرعة أول تواصل والعملاء الساخنون بلا متابعة."""
import datetime

from django.urls import reverse
from django.utils import timezone

from core.tests_phase10 import StaffBase
from crm.models import FollowUp, Lead
from crm.services import hot_leads_without_followup


def make_hot(agent, name="ساخن تجريبي", project=None, **kw):
    """عميل ساخن مؤكد: معاينة (3) + حجز بنفسه (2) = 5 نقاط، ونشاطه الآن."""
    return Lead.objects.create(name=name, phone="0557770000", assigned_to=agent,
                               project=project, status="viewing", source="booking", **kw)


class HotNoFollowupServiceTests(StaffBase):
    def test_hot_without_pending_followup_listed(self):
        hot = make_hot(self.a1, project=self.project)
        got = hot_leads_without_followup()
        self.assertEqual([h["lead"].pk for h in got], [hot.pk])
        self.assertTrue(got[0]["why"])

    def test_pending_followup_or_done_excluded(self):
        hot = make_hot(self.a1, project=self.project)
        fu = FollowUp.objects.create(lead=hot, agent=self.a1,
                                     due_at=timezone.now() + datetime.timedelta(days=1), note="اتصل")
        self.assertEqual(hot_leads_without_followup(), [])
        fu.done = True
        fu.save()
        self.assertEqual([h["lead"].pk for h in hot_leads_without_followup()], [hot.pk])

    def test_overdue_still_counts_as_scheduled(self):
        # متابعة متأخرة مشكلة أخرى (تظهر في تنبيهات التأخر) لكنها ليست «بلا متابعة».
        hot = make_hot(self.a1, project=self.project)
        FollowUp.objects.create(lead=hot, agent=self.a1,
                                due_at=timezone.now() - datetime.timedelta(days=1), note="متأخرة")
        self.assertEqual(hot_leads_without_followup(), [])

    def test_warm_cold_and_closed_not_listed(self):
        warm = Lead.objects.create(name="دافئ", phone="0557770001", assigned_to=self.a1,
                                   status="contacted", source="whatsapp")  # 1+1+1 = 3 نقاط
        won = make_hot(self.a2, name="فائز")
        won.status = "won"
        won.save()
        self.assertEqual(hot_leads_without_followup(), [])
        warm.status = "viewing"
        warm.source = "booking"
        warm.save()
        self.assertEqual([h["lead"].pk for h in hot_leads_without_followup()], [warm.pk])

    def test_stalest_first(self):
        older = make_hot(self.a1, name="أقدم", project=self.project)
        newer = make_hot(self.a2, name="أحدث", project=self.project)
        Lead.objects.filter(pk=older.pk).update(updated_at=timezone.now() - datetime.timedelta(days=5))
        Lead.objects.filter(pk=newer.pk).update(updated_at=timezone.now() - datetime.timedelta(days=1))
        got = [h["lead"].name for h in hot_leads_without_followup()]
        self.assertEqual(got, ["أقدم", "أحدث"])


class ExecutivePageTests(StaffBase):
    def setUp(self):
        super().setUp()
        self.hot = make_hot(self.a1, name="عميل ساخن ظاهر", project=self.project, budget_max=800000)

    def test_manager_only(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse("dashboard:executive")).status_code, 302)
        self.client.force_login(self.a1)
        self.assertEqual(self.client.get(reverse("dashboard:executive")).status_code, 403)
        self.client.force_login(self.mgr)
        self.assertEqual(self.client.get(reverse("dashboard:executive")).status_code, 200)

    def test_kpis_and_team_and_hot_list(self):
        self.client.force_login(self.mgr)
        r = self.client.get(reverse("dashboard:executive"))
        self.assertContains(r, "ملخص الإدارة")
        self.assertContains(r, "عميل ساخن ظاهر")
        self.assertContains(r, "عملاء ساخنون بلا متابعة مجدولة (1)")
        self.assertContains(r, "t1")  # المندوب في جدول الفريق
        self.assertContains(r, reverse("dashboard:lead_detail", args=[self.hot.pk]))

    def test_response_time_shown_per_agent(self):
        self.l1.status = "qualified"  # يضبط first_contact_at تلقائياً
        self.l1.save()
        self.client.force_login(self.mgr)
        r = self.client.get(reverse("dashboard:executive"))
        self.assertContains(r, "دقيقة")  # أول تواصل حُسب وصيغ بالدقائق

    def test_empty_state_when_all_hot_have_followups(self):
        FollowUp.objects.create(lead=self.hot, agent=self.a1,
                                due_at=timezone.now() + datetime.timedelta(days=1), note="تابع")
        self.client.force_login(self.mgr)
        r = self.client.get(reverse("dashboard:executive"))
        self.assertContains(r, "كل عميل ساخن لديه متابعة مجدولة")

    def test_period_switch(self):
        self.client.force_login(self.mgr)
        r = self.client.get(reverse("dashboard:executive"), {"p": "7"})
        self.assertContains(r, "آخر 7 يوماً")


class ExecutiveAlertAndNavTests(StaffBase):
    def test_control_center_alert_appears_and_clears(self):
        self.client.force_login(self.mgr)
        r = self.client.get(reverse("dashboard:control"))
        self.assertNotContains(r, "عميل ساخن بلا متابعة مجدولة")
        make_hot(self.a1, project=self.project)
        r = self.client.get(reverse("dashboard:control"))
        self.assertContains(r, "1 عميل ساخن بلا متابعة مجدولة")
        self.assertContains(r, reverse("dashboard:executive"))

    def test_nav_link_manager_only(self):
        self.client.force_login(self.mgr)
        r = self.client.get(reverse("dashboard:executive"))
        self.assertContains(r, "ملخص الإدارة")
        self.client.force_login(self.a1)
        r = self.client.get(reverse("dashboard:index"))
        self.assertNotContains(r, reverse("dashboard:executive"))
