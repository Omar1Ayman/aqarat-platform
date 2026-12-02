from django import forms
from django.utils import timezone
from django.utils.html import format_html

from core.attribution import apply_attribution
from .models import Lead
from .services import process_new_lead


class HoneypotMixin:
    """حقل مصيدة مخفي: امتلاؤه يعني روبوت (يفحصه الـ view).

    ملاحظة: حقول Django لا تُورَّث من mixins عادية، لذلك يُضاف الحقل
    صراحةً في كل نموذج بـ website_field() — والميكسن يبقى للتوثيق."""


class ConsentMixin:
    """موافقة صريحة على سياسة الخصوصية (PDPL): يُضاف الحقل بـ consent_field()."""


def website_field():
    return forms.CharField(required=False, label="", widget=forms.TextInput(
        attrs={"class": "hp-field", "tabindex": "-1", "autocomplete": "off"}))


def consent_field():
    return forms.BooleanField(
        required=True,
        label=format_html('أوافق على <a href="/privacy/" target="_blank" rel="noopener">سياسة الخصوصية</a> '
                          'وعلى التواصل معي بخصوص طلبي.'),
    )


def _stamp_consent_and_attribution(lead, request, cleaned):
    if cleaned.get("consent"):
        lead.consent_at = timezone.now()
    if request is not None:
        apply_attribution(lead, request)
    return lead


class BookingForm(HoneypotMixin, ConsentMixin, forms.ModelForm):
    """نموذج «احجز معاينة»: ينشئ Lead في الـ CRM ويحجز موعداً بخانة زمنية حرة.

    الزائر يختار اليوم ثم الساعة من الخانات المتاحة فعلياً للمندوب
    (قاعدة التعارض ±60 دقيقة تُطبق مرة أخرى عند الحفظ في Appointment).
    """

    website = website_field()
    consent = consent_field()

    preferred_date = forms.DateField(
        label="يوم المعاينة", required=False,
        widget=forms.DateInput(attrs={"type": "date", "class": "slot-date"}),
    )
    preferred_slot = forms.ChoiceField(
        label="الساعة المتاحة", required=False,
        widget=forms.Select(attrs={"class": "slot-time"}),
    )

    class Meta:
        model = Lead
        fields = ["name", "phone", "email", "unit", "message"]
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "الاسم الكريم", "required": True, "autocomplete": "name"}),
            "phone": forms.TextInput(attrs={"placeholder": "05xxxxxxxx", "required": True, "dir": "ltr",
                                            "autocomplete": "tel", "inputmode": "tel"}),
            "email": forms.EmailInput(attrs={"placeholder": "البريد الإلكتروني (اختياري)", "dir": "ltr",
                                             "autocomplete": "email"}),
            "message": forms.Textarea(attrs={"placeholder": "أي تفاصيل إضافية", "rows": 4}),
        }

    def __init__(self, *args, project=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.project = project
        from properties.models import Unit

        qs = Unit.objects.filter(status=Unit.Status.AVAILABLE).select_related("project")
        if project is not None:
            qs = qs.filter(project=project)
        self.fields["unit"].queryset = qs
        self.fields["unit"].required = False
        self.fields["unit"].label = "الوحدة (اختياري)"
        self.fields["email"].required = False
        self.fields["message"].required = False
        slot_choices = [("", "اختر اليوم أولاً")]
        posted_slot = self.data.get("preferred_slot") if self.is_bound else None
        if posted_slot:
            slot_choices.append((posted_slot, posted_slot))
        self.fields["preferred_slot"].choices = slot_choices

    def clean(self):
        """يتحقق أن الخانة المختارة ما زالت حرة فعلاً قبل إنشاء الموعد."""
        import datetime

        from django.utils import timezone

        from core.models import SiteSettings
        from .services import free_slots_for_agent, pick_agent_for

        cleaned = super().clean()
        day = cleaned.get("preferred_date")
        slot = cleaned.get("preferred_slot")
        if not day and not slot:
            return cleaned
        if not day or not slot:
            raise forms.ValidationError("اختر اليوم والساعة معاً، أو اتركهما فارغين.")
        site = SiteSettings.load()
        today = timezone.localdate()
        if day < today or day > today + datetime.timedelta(days=site.viewing_days_ahead):
            raise forms.ValidationError(
                f"اختر يوماً خلال {site.viewing_days_ahead} أيام القادمة.")
        try:
            hour = int(slot.split(":")[0])
        except (ValueError, IndexError):
            raise forms.ValidationError("الساعة المختارة غير صالحة.")
        agent = pick_agent_for(self.project or getattr(cleaned.get("unit"), "project", None))
        free = free_slots_for_agent(agent, day, site.viewing_slot_start, site.viewing_slot_end)
        if hour not in free:
            raise forms.ValidationError("هذه الخانة محجوزة، اختر ساعة أخرى من القائمة.")
        cleaned["_slot_hour"] = hour
        return cleaned

    def save(self, request=None, commit=True):
        import datetime

        from django.utils import timezone

        from .models import Appointment

        lead = super().save(commit=False)
        lead.source = Lead.Source.BOOKING
        if self.project is not None:
            lead.project = self.project
        elif lead.unit is not None:
            lead.project = lead.unit.project
        _stamp_consent_and_attribution(lead, request, self.cleaned_data)
        if commit:
            lead.save()
            process_new_lead(lead)
            day = self.cleaned_data.get("preferred_date")
            hour = self.cleaned_data.get("_slot_hour")
            if day is not None and hour is not None:
                scheduled = timezone.make_aware(
                    datetime.datetime.combine(day, datetime.time(hour)))
                appointment = Appointment(
                    lead=lead, project=lead.project, unit=lead.unit,
                    scheduled_at=scheduled,
                    location=lead.project.name if lead.project else "",
                )
                from django.core.exceptions import ValidationError

                from .models import Activity

                try:
                    appointment.save()  # full_clean داخله يعيد فحص التعارض
                except ValidationError:
                    # حُجزت الخانة بين الفحص والحفظ (سباق نادر): العميل محفوظ
                    # ويُسجل نشاط حتى يتابع المندوب التنسيق يدوياً.
                    Activity.objects.create(
                        lead=lead,
                        text=f"تعذر تثبيت موعد {scheduled:%Y-%m-%d %H:%M} تلقائياً (تعارض متزامن) - نسّق يدوياً.",
                    )
        return lead


class ContactForm(HoneypotMixin, ConsentMixin, forms.ModelForm):
    website = website_field()
    consent = consent_field()

    class Meta:
        model = Lead
        fields = ["name", "phone", "email", "message"]
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "الاسم", "required": True, "autocomplete": "name"}),
            "phone": forms.TextInput(attrs={"placeholder": "05xxxxxxxx", "required": True, "dir": "ltr",
                                            "autocomplete": "tel", "inputmode": "tel"}),
            "email": forms.EmailInput(attrs={"placeholder": "name@example.com", "dir": "ltr",
                                             "autocomplete": "email"}),
            "message": forms.Textarea(attrs={"placeholder": "كيف نقدر نخدمك؟", "rows": 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"].required = False
        self.fields["message"].required = False

    def save(self, request=None, commit=True):
        lead = super().save(commit=False)
        lead.source = Lead.Source.CONTACT
        _stamp_consent_and_attribution(lead, request, self.cleaned_data)
        if commit:
            lead.save()
            process_new_lead(lead)
        return lead


class WhatsAppCaptureForm(HoneypotMixin, ConsentMixin, forms.ModelForm):
    """نموذج سريع قبل تحويل العميل إلى واتساب: نحفظ الـ lead أولاً."""

    website = website_field()
    consent = consent_field()

    class Meta:
        model = Lead
        fields = ["name", "phone"]
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "الاسم", "required": True, "autocomplete": "name"}),
            "phone": forms.TextInput(attrs={"placeholder": "05xxxxxxxx", "required": True, "dir": "ltr",
                                            "autocomplete": "tel", "inputmode": "tel"}),
        }

    def save(self, project=None, unit=None, request=None, commit=True):
        lead = super().save(commit=False)
        lead.source = Lead.Source.WHATSAPP
        lead.project = project or (unit.project if unit else None)
        lead.unit = unit
        _stamp_consent_and_attribution(lead, request, self.cleaned_data)
        if commit:
            lead.save()
            process_new_lead(lead)
        return lead


class FinderInquiryForm(HoneypotMixin, ConsentMixin, forms.ModelForm):
    """عندما لا تناسب الزائر أي وحدة: يُسجَّل اهتمامه كـ lead بمعايير البحث."""

    website = website_field()
    consent = consent_field()

    class Meta:
        model = Lead
        fields = ["name", "phone", "email", "budget_max", "message"]
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "الاسم", "required": True, "autocomplete": "name"}),
            "phone": forms.TextInput(attrs={"placeholder": "05xxxxxxxx", "required": True, "dir": "ltr",
                                            "autocomplete": "tel", "inputmode": "tel"}),
            "email": forms.EmailInput(attrs={"placeholder": "البريد (اختياري)", "dir": "ltr",
                                             "autocomplete": "email"}),
            "budget_max": forms.NumberInput(attrs={"placeholder": "ميزانيتك القصوى (ر.س)", "min": "0", "dir": "ltr"}),
            "message": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"].required = False
        self.fields["budget_max"].required = False
        self.fields["message"].required = False

    def save(self, request=None, commit=True):
        lead = super().save(commit=False)
        lead.source = Lead.Source.FINDER
        _stamp_consent_and_attribution(lead, request, self.cleaned_data)
        if commit:
            lead.save()
            process_new_lead(lead)
        return lead
