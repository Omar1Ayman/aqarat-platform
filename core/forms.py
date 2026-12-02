from django import forms

from core.colors import contrast_ratio
from crm.forms import HoneypotMixin, website_field
from .models import PrivacyRequest, SiteSettings

BRAND_COLOR_FIELDS = ("primary_color", "accent_color")
LIGHT_COLOR_FIELDS = (
    "light_background_color", "light_surface_color", "light_surface_alt_color",
    "light_text_color", "light_muted_color", "light_border_color",
)
DARK_COLOR_FIELDS = (
    "dark_background_color", "dark_surface_color", "dark_surface_alt_color",
    "dark_text_color", "dark_muted_color", "dark_border_color",
)
SITE_APPEARANCE_FIELDS = BRAND_COLOR_FIELDS + LIGHT_COLOR_FIELDS + DARK_COLOR_FIELDS


class PrivacyRequestForm(HoneypotMixin, forms.ModelForm):
    """طلب صاحب بيانات: تصدير أو حذف أو تصحيح. نموذج عام في صفحة الخصوصية."""

    website = website_field()

    class Meta:
        model = PrivacyRequest
        fields = ["kind", "name", "phone", "details"]
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "الاسم", "required": True, "autocomplete": "name"}),
            "phone": forms.TextInput(attrs={"placeholder": "الجوال المسجل لدينا", "required": True, "dir": "ltr",
                                            "autocomplete": "tel", "inputmode": "tel"}),
            "details": forms.Textarea(attrs={"rows": 3, "placeholder": "تفاصيل إضافية (اختياري)"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["details"].required = False


class SiteAppearanceForm(forms.ModelForm):
    class Meta:
        model = SiteSettings
        fields = SITE_APPEARANCE_FIELDS
        widgets = {
            name: forms.TextInput(attrs={
                "type": "color",
                "class": "site-color-input",
                "data-color-field": name,
                "aria-describedby": f"id_{name}_help",
            })
            for name in SITE_APPEARANCE_FIELDS
        }

    def clean(self):
        cleaned = super().clean()
        checks = (
            ("light_text_color", ("light_background_color", "light_surface_color")),
            ("light_muted_color", ("light_background_color", "light_surface_color")),
            ("dark_text_color", ("dark_background_color", "dark_surface_color")),
            ("dark_muted_color", ("dark_background_color", "dark_surface_color")),
        )
        for foreground_name, background_names in checks:
            foreground = cleaned.get(foreground_name)
            for background_name in background_names:
                background = cleaned.get(background_name)
                if foreground and background and contrast_ratio(foreground, background) < 4.5:
                    self.add_error(
                        foreground_name,
                        f"التباين مع «{self.fields[background_name].label}» أقل من 4.5:1؛ "
                        "اختر لوناً أوضح للنص.",
                    )
        return cleaned
