"""تحسين الصور المرفوعة: نسخة WebP مضغوطة بعرض أقصى بجانب الملف الأصلي.

الصور كانت تُخدَّم كما رُفعت (حتى 5MB)؛ هنا تُولَّد نسخة `<name>.webp`
مخفّضة الأبعاد عند الحفظ أو عند أول طلب، والقوالب تقدّمها متى وُجدت مع
بقاء الأصل احتياطاً. لا تُحذف الأصول أبداً.
"""
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

MAX_WIDTH = 1600
QUALITY = 82


def webp_name(name):
    """اسم ملف الـ WebP المرافق لمسار ميديا معين."""
    return str(Path(name).with_suffix("")) + ".webp"


def generate_webp(field_file, max_width=MAX_WIDTH, quality=QUALITY):
    """يولّد نسخة WebP لملف صورة مرفوع. يرجع اسم الملف النسبي أو None.

    آمن عند الفشل: صيغة غير مدعومة أو ملف ناقص يرجع None بلا استثناء.
    """
    if not field_file:
        return None
    storage = field_file.storage
    name = field_file.name
    if not name:
        return None
    target = webp_name(name)
    if storage.exists(target):
        return target
    try:
        from PIL import Image

        with storage.open(name, "rb") as fh:
            img = Image.open(fh)
            img.load()
        if img.mode in ("RGBA", "P", "LA"):
            img = img.convert("RGBA")
            background = Image.new("RGB", img.size, (255, 255, 255))
            background.paste(img, mask=img.split()[-1] if img.mode == "RGBA" else None)
            img = background
        elif img.mode != "RGB":
            img = img.convert("RGB")
        if img.width > max_width:
            img = img.resize((max_width, int(img.height * max_width / img.width)),
                             Image.LANCZOS)
        import io

        buf = io.BytesIO()
        img.save(buf, "WEBP", quality=quality, method=4)
        from django.core.files.base import ContentFile
        storage.save(target, ContentFile(buf.getvalue()))
        return target
    except Exception:
        logger.exception("failed to generate webp for %s", name)
        return None


def optimize_instance_images(instance, field_names):
    """يولّد نسخ WebP لحقول صور كائن بعد حفظه (يُستدعى من Model.save)."""
    if isinstance(field_names, str):
        field_names = [field_names]
    for field_name in field_names:
        try:
            generate_webp(getattr(instance, field_name, None))
        except Exception:  # pragma: no cover
            logger.exception("webp generation failed on %s.%s",
                             type(instance).__name__, field_name)


def thumb_name(name, width):
    return str(Path(name).with_suffix("")) + f".w{int(width)}.webp"


def generate_thumb(field_file, width):
    """نسخة WebP مصغّرة بعرض ثابت للبطاقات (أخف بكثير من صورة 1600px). تُولَّد عند أول طلب."""
    if not field_file or not field_file.name:
        return None
    storage = field_file.storage
    target = thumb_name(field_file.name, width)
    if storage.exists(target):
        return target
    try:
        import io

        from django.core.files.base import ContentFile
        from PIL import Image

        with storage.open(field_file.name, "rb") as fh:
            img = Image.open(fh)
            img.load()
        img = img.convert("RGB")
        if img.width > width:
            img = img.resize((int(width), int(img.height * width / img.width)), Image.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, "WEBP", quality=78, method=4)
        storage.save(target, ContentFile(buf.getvalue()))
        return target
    except Exception:
        logger.exception("failed to generate thumbnail for %s", field_file.name)
        return None
