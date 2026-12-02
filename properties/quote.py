"""توليد «عرض سعر فوري» PDF بهوية الشركة لوحدة وخطة دفع مختارة.

كل الأرقام من قاعدة البيانات (سعر الوحدة وخطة الدفع المضبوطة من الأدمن)،
والعرض استرشادي كما ينص إخلاء المسؤولية داخله. الخط Arabic مضمّن في الملف
حتى يفتح بشكل صحيح على أي جهاز.
"""
import io
import os

from django.conf import settings

FONT_DIR = os.path.join(settings.BASE_DIR, "static", "fonts")
FONT_REGULAR = os.path.join(FONT_DIR, "Amiri-Regular.ttf")
FONT_BOLD = os.path.join(FONT_DIR, "Amiri-Bold.ttf")

DISCLAIMER = (
    "هذا العرض استرشادي ولا يُعد عقداً أو التزاماً نهائياً؛ الأسعار والتوفر "
    "وخطط الدفع قابلة للتغيير وتُؤكد نهائياً من فريق المبيعات."
)


def _shape(text):
    """يشكّل العربية ويعكس اتجاهها لعرض صحيح في reportlab."""
    import arabic_reshaper
    from bidi.algorithm import get_display

    return get_display(arabic_reshaper.reshape(str(text)))


def _sar(value):
    """تنسيق مبلغ بالريال مع فواصل الآلاف."""
    return f"{int(round(float(value))):,} ر.س"


def build_quote_pdf(site, unit, plan, customer_name, customer_phone, quote_ref):
    """يرجع بايتات PDF لعرض سعر الوحدة مع خطة الدفع."""
    from reportlab.lib.colors import HexColor, white
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas

    pdfmetrics.registerFont(TTFont("Amiri", FONT_REGULAR))
    pdfmetrics.registerFont(TTFont("AmiriBold", FONT_BOLD))

    buffer = io.BytesIO()
    page = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4
    right = width - 20 * mm
    left = 20 * mm

    primary = HexColor(site.primary_color or "#0d2440")
    accent = HexColor(site.accent_color or "#c9a24b")

    def rtl(y, text, font="Amiri", size=11, color=None):
        page.setFont(font, size)
        page.setFillColor(color or primary)
        page.drawRightString(right, y, _shape(text))

    # شريط علوي بهوية الشركة
    page.setFillColor(primary)
    page.rect(0, height - 30 * mm, width, 30 * mm, stroke=0, fill=1)
    page.setFillColor(white)
    page.setFont("AmiriBold", 18)
    page.drawRightString(right, height - 18 * mm, _shape(site.company_name_ar))
    if site.tagline:
        page.setFont("Amiri", 10)
        page.drawRightString(right, height - 24 * mm, _shape(site.tagline))
    page.setFont("AmiriBold", 14)
    page.drawString(left, height - 18 * mm, _shape("عرض سعر"))

    y = height - 42 * mm
    from django.utils import timezone
    rtl(y, f"رقم العرض: {quote_ref}    التاريخ: {timezone.localdate().isoformat()}", size=10)
    y -= 9 * mm
    rtl(y, f"العميل: {customer_name}", size=12, font="AmiriBold")
    y -= 6 * mm
    rtl(y, f"الجوال: {customer_phone}", size=10)
    y -= 11 * mm

    # تفاصيل الوحدة
    page.setStrokeColor(accent)
    page.setLineWidth(1)
    page.line(left, y, right, y)
    y -= 7 * mm
    rtl(y, "تفاصيل الوحدة", font="AmiriBold", size=13, color=accent)
    y -= 7 * mm
    rows = [
        ("المشروع", unit.project.name),
        ("الحي", f"{unit.project.district.name} - {unit.project.district.city}"),
        ("رقم الوحدة", unit.unit_number),
        ("النوع", unit.get_unit_type_display()),
        ("غرف النوم", str(unit.bedrooms)),
        ("المساحة", f"{unit.area_sqm} م²"),
        ("السعر", _sar(unit.price)),
    ]
    for label, value in rows:
        rtl(y, f"{label}: {value}", size=11)
        y -= 6.5 * mm
    y -= 5 * mm

    # خطة الدفع
    page.line(left, y, right, y)
    y -= 7 * mm
    rtl(y, f"خطة الدفع: {plan.name}", font="AmiriBold", size=13, color=accent)
    y -= 7 * mm
    breakdown = plan.breakdown(unit.price)
    down = breakdown["down_payment"]
    remaining = breakdown["remaining"]
    monthly = breakdown["monthly"]
    for label, value in [
        ("الدفعة الأولى", f"{_sar(down)} ({float(plan.down_payment_percent):g}٪)"),
        ("المبلغ المتبقي", _sar(remaining)),
        ("القسط الشهري", f"{_sar(monthly)} × {plan.months} شهر"),
    ]:
        rtl(y, f"{label}: {value}", size=11)
        y -= 6.5 * mm
    if plan.notes:
        y -= 2 * mm
        rtl(y, f"ملاحظات الخطة: {plan.notes}", size=10)
        y -= 6 * mm

    # إخلاء المسؤولية وبيانات التواصل
    y = 40 * mm
    page.line(left, y + 8 * mm, right, y + 8 * mm)
    rtl(y, DISCLAIMER, size=9)
    y -= 8 * mm
    contact = f"الرقم الموحد: {site.phone}"
    if site.email:
        contact += f"    البريد: {site.email}"
    rtl(y, contact, size=10)

    page.showPage()
    page.save()
    buffer.seek(0)
    return buffer.getvalue()
