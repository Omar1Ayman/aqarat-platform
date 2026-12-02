from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.test import TestCase
from django.urls import reverse

from crm.models import Lead


class AdminDashboardTests(TestCase):
    def test_superuser_sees_operational_summary_and_shortcuts(self):
        user = get_user_model().objects.create_superuser(
            "dashboard_admin", "admin@example.com", "dashboard-test-password"
        )
        Lead.objects.create(name="Dashboard Test Lead", phone="0551112233")
        self.client.force_login(user)

        response = self.client.get(reverse("admin:index"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "عملاء مفتوحة")
        self.assertContains(response, "Dashboard Test Lead")
        self.assertContains(response, "مركز الإدارة")
        self.assertContains(response, "إعدادات الموقع")
        self.assertContains(response, 'class="admin-dashboard-more-links"')

    def test_all_admin_apps_are_in_a_compact_catalog(self):
        user = get_user_model().objects.create_superuser(
            "catalog_admin", "catalog@example.com", "catalog-test-password"
        )
        self.client.force_login(user)

        response = self.client.get(reverse("admin:index"))

        self.assertContains(response, 'class="admin-dashboard-catalog"')
        self.assertContains(response, reverse("admin:cms_teammember_changelist"))
        self.assertContains(response, 'class="theme-toggle"')
        self.assertContains(response, "static/js/admin-theme.js")

    def test_sales_agent_dashboard_only_shows_their_own_leads(self):
        user_model = get_user_model()
        agent = user_model.objects.create_user(
            "dashboard_agent", password="dashboard-test-password", is_staff=True
        )
        other_agent = user_model.objects.create_user(
            "other_agent", password="dashboard-test-password", is_staff=True
        )
        sales_group = Group.objects.create(name="مندوب مبيعات")
        sales_group.permissions.add(
            Permission.objects.get(content_type__app_label="crm", codename="view_lead")
        )
        agent.groups.add(sales_group)
        Lead.objects.create(name="My Dashboard Lead", phone="0551112233", assigned_to=agent)
        Lead.objects.create(name="Private Other Lead", phone="0551112244", assigned_to=other_agent)
        self.client.force_login(agent)

        response = self.client.get(reverse("admin:index"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "My Dashboard Lead")
        self.assertNotContains(response, "Private Other Lead")
