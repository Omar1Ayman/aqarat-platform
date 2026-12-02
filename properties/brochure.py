"""كتيّب المشروع PDF: غلاف بصورة المشروع، ملخص، وجدول الوحدات المتاحة.

كل رقم من قاعدة البيانات، وأرقام التراخيص تُطبع فقط إن كانت مدخلة (لا تُخترع).
الخط العربي مضمّن حتى يفتح الملف سليماً على أي جهاز.
"""
import io
import os

from django.conf import settings

from .quote import FONT_BOLD, FONT_REGULAR, _sar, _shape

DISCLAIMER = "المعلومات والأسعار استرشادية وقابلة للتغيير، وتُؤكد نهائياً من فريق المبيعات. الصور توضيحية."


def _cover_reader(project, max_px=1400):
    """يفتح الغلاف ويصغّره إلى JPEG خفيف. يرجع None إن لم توجد صورة قابلة للقراءة."""
    if not project.cover:
        return None
    try:
        from PIL import Image
        from reportlab.lib.utils import ImageReader

        with Image.open(project.cover.path) as im:
            im = im.convert("RGB")
            im.thumbnail((max_px, max_px))
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=82)
            buf.seek(0)
            return ImageReader(buf)
    except Exception:
        return None


def build_brochure_pdf(site, project, units):
    from reportlab.lib.colors import HexColor, white
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas

    pdfmetrics.registerFont(TTFont("Amiri", FONT_REGULAR))
    pdfmetrics.registerFont(TTFont("AmiriBold", FONT_BOLD))
    buf = io.BytesIO()
    page = canvas.Canvas(buf, pagesize=A4)
    page.setTitle(_shape(project.name))
    W, H = A4
    L, R = 18 * mm, W - 18 * mm
    ink = HexColor("#0a1420")
    gold = HexColor(site.accent_color or "#c9a24b")

    def right(y, text, font="Amiri", size=11, color=ink):
        page.setFont(font, size); page.setFillColor(color)
        page.drawRightString(R, y, _shape(text))

    # غلاف
    page.setFillColor(ink); page.rect(0, 0, W, H, stroke=0, fill=1)
    img = _cover_reader(project)
    if img:
        page.drawImage(img, 0, H * 0.38, width=W, height=H * 0.62, preserveAspectRatio=True, anchor="c", mask=None)
        page.setFillColor(ink); page.setFillAlpha(0.35)
        page.rect(0, H * 0.38, W, H * 0.62, stroke=0, fill=1); page.setFillAlpha(1)
    page.setFillColor(gold); page.rect(0, H * 0.38 - 1.2, W, 1.2, stroke=0, fill=1)
    page.setFillColor(white); page.setFont("AmiriBold", 34)
    page.drawRightString(R, H * 0.30, _shape(project.name))
    page.setFont("Amiri", 14); page.setFillColor(gold)
    loc = project.district.name + (f" - {project.district.city}" if getattr(project.district, "city", "") else "")
    page.drawRightString(R, H * 0.30 - 12 * mm, _shape(loc))
    page.setFillColor(white); page.setFont("AmiriBold", 13)
    page.drawRightString(R, 24 * mm, _shape(site.company_name_ar))
    page.setFont("Amiri", 10)
    contact = "  |  ".join(x for x in [site.phone, site.email] if x)
    if contact:
        page.drawRightString(R, 17 * mm, contact)
    page.showPage()

    # صفحة التفاصيل
    page.setFillColor(ink); page.rect(0, H - 22 * mm, W, 22 * mm, stroke=0, fill=1)
    page.setFillColor(white); page.setFont("AmiriBold", 15)
    page.drawRightString(R, H - 14 * mm, _shape(site.company_name_ar))
    y = H - 36 * mm
    right(y, project.name, "AmiriBold", 20); y -= 9 * mm
    right(y, project.get_status_display() + (f" - الإنجاز {project.completion_percent}%" if project.status != "ready" else ""), size=11, color=HexColor("#5e6672")); y -= 10 * mm
    if project.description:
        from reportlab.lib.utils import simpleSplit
        for line in simpleSplit(_shape(project.description), "Amiri", 11, R - L)[:6]:
            page.setFont("Amiri", 11); page.setFillColor(ink); page.drawRightString(R, y, line); y -= 6 * mm
        y -= 3 * mm
    avail = [u for u in units if u.status == "available"]
    facts = []
    if project.starting_price: facts.append(("الأسعار تبدأ من", _sar(project.starting_price)))
    facts.append(("وحدات متاحة", f"{len(avail)} / {len(units)}"))
    if units:
        facts.append(("المساحات", f"{min(u.area_sqm for u in units)}-{max(u.area_sqm for u in units)} م²"))
    for label, val in facts:
        right(y, f"{label}: {val}", "AmiriBold", 12); y -= 7 * mm
    y -= 4 * mm
    page.setStrokeColor(gold); page.setLineWidth(1); page.line(L, y, R, y); y -= 9 * mm
    right(y, "الوحدات المتاحة", "AmiriBold", 14); y -= 9 * mm
    cols = [R, R - 38 * mm, R - 70 * mm, R - 100 * mm, R - 130 * mm]
    heads = ["الوحدة", "النوع", "الغرف", "المساحة", "السعر"]
    page.setFont("AmiriBold", 10); page.setFillColor(HexColor("#5e6672"))
    for x, h in zip(cols, heads):
        page.drawRightString(x, y, _shape(h))
    y -= 3 * mm; page.setLineWidth(.4); page.setStrokeColor(HexColor("#d9d2c2")); page.line(L, y, R, y); y -= 6 * mm
    for u in avail[:22]:
        if y < 40 * mm:
            break
        page.setFont("Amiri", 10.5); page.setFillColor(ink)
        for x, v in zip(cols, [u.unit_number, u.get_unit_type_display(), str(u.bedrooms), f"{u.area_sqm} م²", _sar(u.price)]):
            page.drawRightString(x, y, _shape(v) if any("\u0600" <= c <= "\u06ff" for c in v) else v)
        y -= 6.5 * mm
    if not avail:
        right(y, "لا توجد وحدات متاحة حالياً، تواصل معنا لقائمة الانتظار.", size=11)
    lic = []
    if project.rega_licence: lic.append(f"ترخيص الهيئة العامة للعقار: {project.rega_licence}")
    if project.wafi_licence: lic.append(f"ترخيص وافي: {project.wafi_licence}")
    yy = 30 * mm
    for t in lic:
        page.setFont("Amiri", 9.5); page.setFillColor(ink); page.drawRightString(R, yy, _shape(t)); yy -= 5 * mm
    page.setFont("Amiri", 8.5); page.setFillColor(HexColor("#7a8290"))
    page.drawRightString(R, 14 * mm, _shape(DISCLAIMER))
    page.showPage(); page.save()
    return buf.getvalue()
