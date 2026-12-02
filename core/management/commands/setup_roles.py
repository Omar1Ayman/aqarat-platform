"""ينشئ مجموعتي الصلاحيات: مندوب مبيعات ومدير مبيعات.

مندوب المبيعات: يدير العملاء والملاحظات والمتابعات والمواعيد فقط.
مدير المبيعات: كل صلاحيات CRM + إدارة المشاريع والوحدات + عرض CMS.
أضف مستخدماً لمجموعة من الأدمن بعد تشغيل الأمر.
"""
from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand

AGENT_PERMS = [
    "crm.view_lead", "crm.change_lead",
    "crm.add_leadnote", "crm.change_leadnote", "crm.view_leadnote",
    "crm.add_followup", "crm.change_followup", "crm.view_followup",
    "crm.add_appointment", "crm.change_appointment", "crm.view_appointment",
    "crm.view_activity",
    "properties.view_project", "properties.view_unit",
]
MANAGER_EXTRA = [
    "crm.add_lead", "crm.delete_lead",
    "crm.view_campaign", "crm.add_campaign", "crm.change_campaign",
    "crm.view_assignmentrule", "crm.add_assignmentrule", "crm.change_assignmentrule",
    "properties.add_project", "properties.change_project",
    "properties.add_unit", "properties.change_unit",
    "properties.view_building", "properties.add_building", "properties.change_building",
    "properties.view_floor", "properties.add_floor", "properties.change_floor",
    "properties.view_paymentplan", "properties.add_paymentplan", "properties.change_paymentplan",
    "cms.view_post", "cms.add_post", "cms.change_post",
    "core.view_privacyrequest", "core.change_privacyrequest",
    "cms.view_homesection", "cms.change_homesection",
]


class Command(BaseCommand):
    help = "Create sales agent / sales manager permission groups."

    def handle(self, *args, **options):
        def perms(codenames):
            found = []
            for label in codenames:
                app, code = label.split(".")
                perm = Permission.objects.filter(content_type__app_label=app, codename=code).first()
                if perm:
                    found.append(perm)
            return found

        agent, _ = Group.objects.get_or_create(name="مندوب مبيعات")
        agent.permissions.set(perms(AGENT_PERMS))
        manager, _ = Group.objects.get_or_create(name="مدير مبيعات")
        manager.permissions.set(perms(AGENT_PERMS + MANAGER_EXTRA))

        # دفاع إضافي: إزالة أي صلاحية حساسة تسرّبت للمجموعتين مهما كان مصدرها.
        # لا يحق لهما: المستخدمون، المجموعات، السجلّات، إعدادات الموقع، الجلسات.
        locked = Permission.objects.filter(
            content_type__app_label__in=["auth", "admin", "contenttypes", "sessions"],
        ) | Permission.objects.filter(
            content_type__app_label="core", codename__contains="sitesettings",
        )
        for group in (agent, manager):
            leaked = list(group.permissions.filter(pk__in=locked.values("pk")))
            if leaked:
                group.permissions.remove(*leaked)
                self.stdout.write(self.style.WARNING(
                    f"Removed {len(leaked)} sensitive perms from {group.name}"))
        self.stdout.write(self.style.SUCCESS(
            f"Groups ready: مندوب مبيعات ({agent.permissions.count()} perms), "
            f"مدير مبيعات ({manager.permissions.count()} perms)"
        ))
