from django import forms
from django.utils import timezone

from crm.models import Appointment, FollowUp, Lead
from properties.models import Project, Unit


class NoteForm(forms.Form):
    text = forms.CharField(label="ملاحظة", max_length=2000,
                           widget=forms.Textarea(attrs={"rows": 3, "placeholder": "ماذا دار مع العميل؟"}))


class FollowUpForm(forms.ModelForm):
    due_at = forms.DateTimeField(label="الموعد", input_formats=["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M"],
                                 widget=forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"))

    class Meta:
        model = FollowUp
        fields = ["note", "due_at"]
        widgets = {"note": forms.TextInput(attrs={"placeholder": "مثال: اتصال لإرسال عرض السعر"})}


class AppointmentForm(forms.ModelForm):
    scheduled_at = forms.DateTimeField(label="موعد المعاينة", input_formats=["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M"],
                                       widget=forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"))

    class Meta:
        model = Appointment
        fields = ["scheduled_at", "project", "unit", "location", "notes"]
        widgets = {"notes": forms.Textarea(attrs={"rows": 2}),
                   "location": forms.TextInput(attrs={"placeholder": "مكتب المبيعات / موقع المشروع"})}

    def __init__(self, *args, lead=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.lead = lead
        self.fields["project"].queryset = Project.objects.all()
        self.fields["unit"].queryset = Unit.objects.select_related("project")

    def clean_scheduled_at(self):
        value = self.cleaned_data["scheduled_at"]
        if value < timezone.now() - timezone.timedelta(minutes=5):
            raise forms.ValidationError("اختر موعداً في المستقبل.")
        return value


class LeadCreateForm(forms.ModelForm):
    class Meta:
        model = Lead
        fields = ["name", "phone", "email", "source", "project", "budget_max", "message", "assigned_to"]
        widgets = {"phone": forms.TextInput(attrs={"dir": "ltr", "placeholder": "05xxxxxxxx"}),
                   "message": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, manager=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["source"].initial = Lead.Source.PHONE
        if not manager:
            del self.fields["assigned_to"]
        else:
            self.fields["assigned_to"].required = False
