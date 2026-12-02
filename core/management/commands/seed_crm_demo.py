"""بيانات CRM تجريبية غنية لعرض لوحة المبيعات (عملاء بحالات ومصادر ومتابعات ومواعيد).

كل الأسماء تجريبية. آمن للتشغيل أكثر من مرة (لا يكرر إن وُجدت بيانات).
"""
import datetime

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from crm.models import Appointment, FollowUp, Lead, LeadNote
from properties.models import Project, Unit


class Command(BaseCommand):
    help = "Seed a richer demo CRM pipeline (demo data only)."

    def handle(self, *args, **options):
        if Lead.objects.filter(name__startswith="عميل تجريبي (").exists():
            self.stdout.write("CRM demo data already present.")
            return
        User = get_user_model()
        agents = list(User.objects.filter(is_staff=True, is_active=True).exclude(is_superuser=True)[:2])
        if not agents:
            self.stdout.write("No staff agents; run seed_demo first.")
            return
        projects = list(Project.objects.all()[:3])
        units = list(Unit.objects.all()[:6])
        now = timezone.now()
        S, St = Lead.Source, Lead.Status
        rows = [
            ("نورة", "0551110001", S.BOOKING, St.NEW, 0), ("خالد", "0551110002", S.WHATSAPP, St.NEW, 0),
            ("سارة", "0551110003", S.FINDER, St.NEW, 1), ("فهد", "0551110004", S.CONTACT, St.CONTACTED, 2),
            ("ريم", "0551110005", S.QUOTE, St.CONTACTED, 3), ("ماجد", "0551110006", S.BOOKING, St.QUALIFIED, 4),
            ("هدى", "0551110007", S.PHONE, St.QUALIFIED, 5), ("عبدالله", "0551110008", S.BOOKING, St.VIEWING, 6),
            ("لمى", "0551110009", S.WHATSAPP, St.VIEWING, 7), ("سلطان", "0551110010", S.FINDER, St.NEGOTIATION, 9),
            ("منى", "0551110011", S.BOOKING, St.NEGOTIATION, 11), ("طلال", "0551110012", S.CONTACT, St.WON, 14),
            ("أمل", "0551110013", S.BOOKING, St.WON, 18), ("بدر", "0551110014", S.OTHER, St.LOST, 12),
        ]
        for i, (name, phone, source, status, days_ago) in enumerate(rows):
            lead = Lead.objects.create(
                name=f"عميل تجريبي ({name})", phone=phone, source=source, status=status,
                project=projects[i % len(projects)] if projects else None,
                unit=units[i % len(units)] if units else None,
                assigned_to=agents[i % len(agents)] if i % 5 else None,
                budget_max=450000 + (i % 6) * 60000, message="رسالة تجريبية من العميل لعرض الـ CRM.",
                utm_source=["google", "snapchat", "", "instagram"][i % 4],
            )
            Lead.objects.filter(pk=lead.pk).update(created_at=now - datetime.timedelta(days=days_ago, hours=i))
            if lead.assigned_to and status not in (St.WON, St.LOST):
                FollowUp.objects.create(
                    lead=lead, agent=lead.assigned_to, note="اتصال لتأكيد الاهتمام (تجريبي)",
                    due_at=now + datetime.timedelta(hours=(i % 7) * 5 - 12))
            if status in (St.VIEWING, St.NEGOTIATION) and lead.assigned_to:
                try:
                    Appointment.objects.create(
                        lead=lead, project=lead.project, unit=lead.unit, location="مكتب المبيعات (تجريبي)",
                        scheduled_at=now + datetime.timedelta(hours=2 + i * 3))
                except Exception:
                    pass
            if status != St.NEW:
                LeadNote.objects.create(lead=lead, author=lead.assigned_to or agents[0],
                                        text="تواصلنا مع العميل وهو مهتم بالمعاينة. (ملاحظة تجريبية)")
        self.stdout.write(self.style.SUCCESS("Rich CRM demo data ready."))
