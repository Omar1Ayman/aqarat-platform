from django import forms

from crm.forms import ConsentMixin, HoneypotMixin, consent_field, website_field
from .models import PaymentPlan


class QuoteRequestForm(HoneypotMixin, ConsentMixin, forms.Form):
    """نموذج «عرض السعر الفوري»: اسم وجوال وخطة دفع، وينشئ lead عند التوليد."""

    website = website_field()
    consent = consent_field()

    name = forms.CharField(label="الاسم", max_length=160,
                           widget=forms.TextInput(attrs={"placeholder": "الاسم الكريم", "required": True}))
    phone = forms.CharField(label="الجوال", max_length=30,
                            widget=forms.TextInput(attrs={"placeholder": "05xxxxxxxx", "required": True,
                                                          "dir": "ltr"}))
    plan = forms.ModelChoiceField(label="خطة الدفع", queryset=PaymentPlan.objects.none())

    def __init__(self, *args, project=None, **kwargs):
        super().__init__(*args, **kwargs)
        plans = PaymentPlan.objects.filter(is_active=True)
        if project is not None:
            project_plans = plans.filter(project=project)
            if project_plans.exists():
                plans = project_plans
            else:
                plans = plans.filter(project__isnull=True)
        self.fields["plan"].queryset = plans
