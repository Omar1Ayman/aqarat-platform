from django.conf import settings
from django.db import models


class LostReason(models.Model):
    """سبب خسارة العميل: قائمة قابلة للتعديل من الإدارة (لكل شركة أسبابها)."""

    name = models.CharField("السبب", max_length=80, unique=True)
    order = models.PositiveSmallIntegerField("الترتيب", default=10)
    is_active = models.BooleanField("نشط", default=True)

    class Meta:
        verbose_name = "سبب خسارة"
        verbose_name_plural = "أسباب خسارة العملاء"
        ordering = ["order", "id"]

    def __str__(self):
        return self.name


class Lead(models.Model):
    class Source(models.TextChoices):
        BOOKING = "booking", "حجز معاينة"
        CONTACT = "contact", "نموذج التواصل"
        WHATSAPP = "whatsapp", "واتساب"
        FINDER = "finder", "محرك البحث الذكي"
        QUOTE = "quote", "عرض سعر PDF"
        PHONE = "phone", "اتصال هاتفي"
        OTHER = "other", "أخرى"

    class Status(models.TextChoices):
        NEW = "new", "جديد"
        CONTACTED = "contacted", "تم التواصل"
        QUALIFIED = "qualified", "مؤهل"
        VIEWING = "viewing", "معاينة مجدولة"
        NEGOTIATION = "negotiation", "تفاوض"
        WON = "won", "تم البيع"
        LOST = "lost", "مرفوض / مفقود"

    name = models.CharField("الاسم", max_length=160)
    phone = models.CharField("الجوال", max_length=30)
    email = models.EmailField("البريد الإلكتروني", blank=True)
    project = models.ForeignKey("properties.Project", on_delete=models.SET_NULL, null=True, blank=True,
                                related_name="leads", verbose_name="المشروع")
    unit = models.ForeignKey("properties.Unit", on_delete=models.SET_NULL, null=True, blank=True,
                             related_name="leads", verbose_name="الوحدة")
    source = models.CharField("المصدر", max_length=12, choices=Source.choices, default=Source.CONTACT)
    status = models.CharField("الحالة", max_length=12, choices=Status.choices, default=Status.NEW)
    preferred_datetime = models.CharField("الموعد المفضل للمعاينة", max_length=120, blank=True)
    message = models.TextField("رسالة العميل", blank=True)
    budget_max = models.PositiveIntegerField("الميزانية القصوى (ر.س)", null=True, blank=True)

    utm_source = models.CharField(max_length=120, blank=True)
    utm_medium = models.CharField(max_length=120, blank=True)
    utm_campaign = models.CharField(max_length=120, blank=True)
    gclid = models.CharField("معرّف نقرة Google Ads", max_length=120, blank=True)
    fbclid = models.CharField("معرّف نقرة Meta", max_length=120, blank=True)
    ttclid = models.CharField("معرّف نقرة TikTok", max_length=120, blank=True)
    consent_at = models.DateTimeField("وقت موافقة العميل على سياسة الخصوصية", null=True, blank=True)

    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name="leads", verbose_name="مسؤول المتابعة",
                                    limit_choices_to={"is_staff": True})
    created_at = models.DateTimeField("أُنشئ", auto_now_add=True)
    updated_at = models.DateTimeField("آخر تحديث", auto_now=True)


    duplicate_of = models.ForeignKey("self", on_delete=models.SET_NULL, null=True, blank=True,
                                     related_name="duplicates", verbose_name="نسخة مكررة من")
    assignment_note = models.CharField("طريقة الإسناد", max_length=60, blank=True)
    first_contact_at = models.DateTimeField("وقت أول تواصل", null=True, blank=True,
                                            help_text="يُسجَّل تلقائياً عند أول تغيير للحالة أو أول ملاحظة؛ يقيس سرعة الاستجابة.")

    lost_reason = models.ForeignKey("LostReason", on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name="leads", verbose_name="سبب الخسارة")
    lost_note = models.CharField("ملاحظة الخسارة", max_length=300, blank=True)
    lost_at = models.DateTimeField("وقت الخسارة", null=True, blank=True)

    class Meta:
        verbose_name = "عميل محتمل"
        verbose_name_plural = "العملاء المحتملون (CRM)"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status"], name="lead_status_idx"),
            models.Index(fields=["phone"], name="lead_phone_idx"),
            models.Index(fields=["assigned_to", "status"], name="lead_agent_status_idx"),
            models.Index(fields=["-updated_at"], name="lead_updated_idx"),
            models.Index(fields=["-created_at"], name="lead_created_idx"),
        ]

    def __str__(self):
        return f"{self.name} - {self.phone}"

    TEMP_LABELS = {"hot": "ساخن", "warm": "دافئ", "cold": "بارد"}

    def temperature_info(self):
        """تصنيف حرارة العميل (ساخن/دافئ/بارد) من إشارات موجودة أصلاً، بدون حقول جديدة.

        يرجع (المفتاح، التسمية، قائمة الأسباب) أو (None, "", []) للعميل المغلق
        (تم البيع / مرفوض). القاعدة بسيطة وشفافة ليفهمها المندوب: كل سبب له نقاط.
        """
        from django.utils import timezone as _tz

        if self.status in ("won", "lost"):
            return None, "", []
        score, why = 0, []
        by_status = {"new": 1, "contacted": 1, "qualified": 2, "viewing": 3, "negotiation": 4}
        score += by_status.get(self.status, 1)
        if self.status in ("viewing", "negotiation"):
            why.append("وصل لمرحلة " + self.get_status_display())
        elif self.status == "qualified":
            why.append("عميل مؤهل")
        by_source = {"booking": 2, "quote": 2, "whatsapp": 1, "finder": 1}
        if self.source in by_source:
            score += by_source[self.source]
            why.append({"booking": "طلب حجز معاينة بنفسه", "quote": "طلب عرض سعر",
                        "whatsapp": "تواصل عبر واتساب", "finder": "استخدم محرك البحث"}[self.source])
        if self.unit_id:
            score += 1
            why.append("مهتم بوحدة محددة")
        if self.budget_max:
            score += 1
            why.append("ذكر ميزانيته")
        if self.preferred_datetime:
            score += 1
            why.append("حدد موعد معاينة")
        ref = self.updated_at or self.created_at
        if ref:
            age = (_tz.now() - ref).days
            if age <= 2:
                score += 1
                why.append("نشاط حديث")
            elif age > 21:
                score -= 2
                why.append("بدون نشاط من أكثر من 3 أسابيع")
            elif age > 7:
                score -= 1
                why.append("بدون نشاط من أكثر من أسبوع")
        key = "hot" if score >= 5 else "warm" if score >= 3 else "cold"
        return key, self.TEMP_LABELS[key], why

    @property
    def temperature(self):
        return self.temperature_info()[0]

    @property
    def temperature_label(self):
        return self.temperature_info()[1]

    @property
    def temperature_why(self):
        return "، ".join(self.temperature_info()[2])

    def save(self, *args, **kwargs):
        old_status = None
        if self.pk:
            old_status = Lead.objects.filter(pk=self.pk).values_list("status", flat=True).first()
        if old_status == "new" and self.status != "new" and self.first_contact_at is None:
            from django.utils import timezone as _tz
            self.first_contact_at = _tz.now()
            uf = kwargs.get("update_fields")
            if uf is not None:
                kwargs["update_fields"] = list(uf) + ["first_contact_at"]
        if old_status != self.status and self.pk:
            from django.utils import timezone as _tz
            uf = kwargs.get("update_fields")
            if self.status == "lost":
                self.lost_at = _tz.now()
                extra = ["lost_at"]
            elif old_status == "lost":
                self.lost_reason, self.lost_note, self.lost_at = None, "", None
                extra = ["lost_reason", "lost_note", "lost_at"]
            else:
                extra = []
            if uf is not None and extra:
                kwargs["update_fields"] = list(uf) + extra
        super().save(*args, **kwargs)
        if old_status is None:
            Activity.objects.create(lead=self, text=f"وُلّد العميل من مصدر: {self.get_source_display()}")
        elif old_status != self.status:
            text = f"تغيّرت الحالة من «{dict(Lead.Status.choices).get(old_status, old_status)}» إلى «{self.get_status_display()}»"
            if self.status == "lost" and self.lost_reason_id:
                text += f" (السبب: {self.lost_reason.name})"
            Activity.objects.create(lead=self, text=text[:300])


class WhatsAppMessageLog(models.Model):
    """معرّفات رسائل واتساب الواردة المعالجة: يمنع تكرار الـ leads عند إعادة
    تسليم الويب هوك للرسالة نفسها (Meta تعيد الإرسال عند أي تأخير)."""

    message_id = models.CharField("معرّف الرسالة (wamid)", max_length=120, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "رسالة واتساب معالجة"
        verbose_name_plural = "سجل رسائل واتساب الواردة"

    def __str__(self):
        return self.message_id


class LeadNote(models.Model):
    lead = models.ForeignKey(Lead, on_delete=models.CASCADE, related_name="notes", verbose_name="العميل")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, verbose_name="الكاتب")
    text = models.TextField("الملاحظة")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "ملاحظة"
        verbose_name_plural = "الملاحظات"
        ordering = ["-created_at"]

    def __str__(self):
        return f"ملاحظة على {self.lead}"


class Activity(models.Model):
    lead = models.ForeignKey(Lead, on_delete=models.CASCADE, related_name="activities", verbose_name="العميل")
    text = models.CharField("النشاط", max_length=300)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "نشاط"
        verbose_name_plural = "سجل الأنشطة"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["lead", "-created_at"], name="activity_lead_created_idx"),
        ]


class FollowUp(models.Model):
    """مهمة متابعة لمندوب مبيعات مرتبطة بعميل، مع كشف التأخير."""

    lead = models.ForeignKey(Lead, on_delete=models.CASCADE, related_name="followups", verbose_name="العميل")
    agent = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                              related_name="followups", verbose_name="المندوب",
                              limit_choices_to={"is_staff": True})
    due_at = models.DateTimeField("موعد المتابعة")
    note = models.CharField("المطلوب", max_length=300)
    done = models.BooleanField("تمت", default=False)
    done_at = models.DateTimeField("وقت الإنجاز", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "متابعة"
        verbose_name_plural = "متابعات المندوبين"
        ordering = ["done", "due_at"]
        indexes = [
            models.Index(fields=["done", "due_at"], name="followup_done_due_idx"),
            models.Index(fields=["agent", "done"], name="followup_agent_done_idx"),
        ]

    def __str__(self):
        return f"{self.note} - {self.lead.name}"

    @property
    def is_overdue(self):
        from django.utils import timezone
        return not self.done and self.due_at < timezone.now()


class Appointment(models.Model):
    """موعد معاينة مرتبط بعميل."""

    class Status(models.TextChoices):
        SCHEDULED = "scheduled", "مجدول"
        COMPLETED = "completed", "تمت المعاينة"
        NO_SHOW = "no_show", "لم يحضر"
        CANCELLED = "cancelled", "ملغي"

    lead = models.ForeignKey(Lead, on_delete=models.CASCADE, related_name="appointments", verbose_name="العميل")
    project = models.ForeignKey("properties.Project", on_delete=models.SET_NULL, null=True, blank=True,
                                related_name="appointments", verbose_name="المشروع")
    unit = models.ForeignKey("properties.Unit", on_delete=models.SET_NULL, null=True, blank=True,
                             related_name="appointments", verbose_name="الوحدة")
    scheduled_at = models.DateTimeField("الموعد")
    location = models.CharField("المكان", max_length=200, blank=True)
    status = models.CharField("الحالة", max_length=12, choices=Status.choices, default=Status.SCHEDULED)
    notes = models.TextField("ملاحظات", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "موعد"
        verbose_name_plural = "المواعيد"
        ordering = ["scheduled_at"]
        indexes = [
            models.Index(fields=["scheduled_at"], name="appt_scheduled_idx"),
        ]

    def __str__(self):
        return f"{self.lead.name} - {self.scheduled_at:%Y-%m-%d %H:%M}"

    def clean(self):
        """يمنع تعارض مواعيد المندوب الواحد (نافذة ±60 دقيقة للمواعيد المجدولة)."""
        import datetime

        from django.core.exceptions import ValidationError

        super().clean()
        agent = self.lead.assigned_to if self.lead_id else None
        if agent is None or self.status != self.Status.SCHEDULED or self.scheduled_at is None:
            return
        window = datetime.timedelta(minutes=60)
        conflict = (
            Appointment.objects.filter(
                lead__assigned_to=agent,
                status=self.Status.SCHEDULED,
                scheduled_at__gte=self.scheduled_at - window,
                scheduled_at__lte=self.scheduled_at + window,
            )
            .exclude(pk=self.pk)
            .exists()
        )
        if conflict:
            raise ValidationError("يوجد موعد آخر مجدول لنفس المندوب في هذا الوقت (±60 دقيقة).")

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)


class Campaign(models.Model):
    """حملة تسويقية بمصدر UTM وإنفاق، لحساب تكلفة العميل (CPL)."""

    name = models.CharField("اسم الحملة", max_length=160)
    utm_source = models.CharField("utm_source", max_length=120, blank=True)
    utm_medium = models.CharField("utm_medium", max_length=120, blank=True)
    utm_campaign = models.CharField("utm_campaign", max_length=120, blank=True)
    spend = models.DecimalField("الإنفاق (ر.س)", max_digits=12, decimal_places=2, default=0)
    is_active = models.BooleanField("نشطة", default=True)

    class Meta:
        verbose_name = "حملة"
        verbose_name_plural = "الحملات والإنفاق"
        ordering = ["-is_active", "name"]

    def __str__(self):
        return self.name

    def matching_leads(self):
        qs = Lead.objects.all()
        if self.utm_source:
            qs = qs.filter(utm_source=self.utm_source)
        if self.utm_medium:
            qs = qs.filter(utm_medium=self.utm_medium)
        if self.utm_campaign:
            qs = qs.filter(utm_campaign=self.utm_campaign)
        if not (self.utm_source or self.utm_medium or self.utm_campaign):
            return Lead.objects.none()
        return qs

    @property
    def leads_count(self):
        return self.matching_leads().count()

    @property
    def cost_per_lead(self):
        count = self.leads_count
        return (self.spend / count) if count else None


class WhatsAppClick(models.Model):
    """نقرة واتساب (بدون بيانات تواصل) لقياس مصدر الزيارات."""

    project = models.ForeignKey("properties.Project", on_delete=models.SET_NULL, null=True, blank=True,
                                verbose_name="المشروع")
    unit = models.ForeignKey("properties.Unit", on_delete=models.SET_NULL, null=True, blank=True,
                             verbose_name="الوحدة")
    utm_source = models.CharField(max_length=120, blank=True)
    utm_medium = models.CharField(max_length=120, blank=True)
    utm_campaign = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "نقرة واتساب"
        verbose_name_plural = "نقرات واتساب"
        ordering = ["-created_at"]


class WhatsAppSession(models.Model):
    """حالة محادثة المساعد الآلي على واتساب لكل رقم مرسل.

    تُستخدم فقط عند ضبط بيانات Cloud API في البيئة؛ بدونها لا يعمل المساعد.
    """

    phone = models.CharField("الرقم", max_length=30, unique=True)
    state = models.CharField("الحالة", max_length=20, default="start")
    data = models.JSONField("بيانات المحادثة", default=dict, blank=True)
    updated_at = models.DateTimeField("آخر تحديث", auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "جلسة واتساب"
        verbose_name_plural = "جلسات مساعد واتساب"
        ordering = ["-updated_at"]

    def __str__(self):
        return f"{self.phone} - {self.state}"


class AssignmentRule(models.Model):
    """قاعدة إسناد: عميل مشروع أو حي معين يذهب لمندوب محدد (تسبق round-robin)."""

    project = models.ForeignKey("properties.Project", on_delete=models.CASCADE, null=True, blank=True,
                                related_name="assignment_rules", verbose_name="المشروع")
    district = models.ForeignKey("properties.District", on_delete=models.CASCADE, null=True, blank=True,
                                 related_name="assignment_rules", verbose_name="الحي")
    agent = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                              related_name="assignment_rules", verbose_name="المندوب",
                              limit_choices_to={"is_staff": True})
    priority = models.PositiveSmallIntegerField("الأولوية", default=10,
                                                help_text="الأقل رقماً يُطبق أولاً")

    class Meta:
        verbose_name = "قاعدة إسناد"
        verbose_name_plural = "قواعد الإسناد"
        ordering = ["priority", "id"]

    def __str__(self):
        target = self.project or self.district
        return f"{target} → {self.agent}"


class MessageTemplate(models.Model):
    """قالب رسالة جاهز للمندوب (واتساب/SMS) بمتغيرات تُملأ من بيانات العميل."""

    class Category(models.TextChoices):
        FIRST = "first", "أول تواصل"
        FOLLOWUP = "followup", "متابعة"
        VIEWING = "viewing", "معاينة"
        OFFER = "offer", "عرض / سعر"
        THANKS = "thanks", "شكر / ما بعد البيع"
        OTHER = "other", "أخرى"

    VARIABLES = {
        "name": "اسم العميل الأول",
        "full_name": "اسم العميل كاملاً",
        "agent": "اسم المندوب",
        "company": "اسم الشركة",
        "project": "اسم المشروع",
        "unit": "رقم الوحدة",
        "price": "سعر الوحدة",
        "phone": "جوال العميل",
    }

    title = models.CharField("العنوان", max_length=80)
    category = models.CharField("التصنيف", max_length=10, choices=Category.choices, default=Category.OTHER)
    body = models.TextField("نص الرسالة", max_length=1000,
                            help_text="المتغيرات المتاحة: {name} {full_name} {agent} {company} {project} {unit} {price} {phone}")
    order = models.PositiveSmallIntegerField("الترتيب", default=10)
    is_active = models.BooleanField("نشط", default=True)

    class Meta:
        verbose_name = "قالب رسالة"
        verbose_name_plural = "قوالب الرسائل"
        ordering = ["order", "id"]

    def __str__(self):
        return self.title

    def clean(self):
        import re

        from django.core.exceptions import ValidationError

        unknown = sorted(set(re.findall(r"\{(\w+)\}", self.body or "")) - set(self.VARIABLES))
        if unknown:
            raise ValidationError({"body": "متغيرات غير معروفة: " + ", ".join("{%s}" % u for u in unknown)})
