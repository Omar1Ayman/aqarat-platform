"""تحققات رفع الملفات: نوع وحجم."""
import os
import re
import warnings

from django.core.exceptions import ValidationError

_HEX_COLOR = re.compile(r"#[0-9a-fA-F]{6}\Z")


def validate_hex_color(value):
    if not isinstance(value, str) or not _HEX_COLOR.fullmatch(value):
        raise ValidationError("استخدم رمز لون HEX سداسي الخانات، مثل #0d2440.")


MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5MB
MAX_IMAGE_PIXELS = 40_000_000
MAX_IMAGE_DIMENSION = 12_000
ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def validate_image_file(file):
    ext = os.path.splitext(file.name or "")[1].lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise ValidationError("صيغة الصورة غير مسموحة. المسموح: jpg, png, webp.")
    if file.size > MAX_IMAGE_BYTES:
        raise ValidationError("حجم الصورة أكبر من 5 ميجابايت.")
    # التحقق من المحتوى الفعلي، لا الاسم فقط
    from PIL import Image

    pos = file.tell()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            img = Image.open(file)
            width, height = img.size
            if (width > MAX_IMAGE_DIMENSION or height > MAX_IMAGE_DIMENSION
                    or width * height > MAX_IMAGE_PIXELS):
                raise ValidationError("أبعاد الصورة أكبر من الحد المسموح.")
            img.verify()
    except ValidationError:
        raise
    except Exception:
        raise ValidationError("الملف ليس صورة صالحة.")
    finally:
        file.seek(pos)


MAX_VIDEO_BYTES = 20 * 1024 * 1024  # 20MB: فيديو الواجهة قصير ومضغوط، لا فيلماً كاملاً
ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".webm"}


def validate_video_file(file):
    """فيديو الواجهة: mp4/webm بحجم أقصى 20MB، والتوقيع الفعلي للملف يُفحص."""
    ext = os.path.splitext(file.name or "")[1].lower()
    if ext not in ALLOWED_VIDEO_EXTENSIONS:
        raise ValidationError("صيغة الفيديو غير مسموحة. المسموح: mp4 أو webm.")
    if file.size > MAX_VIDEO_BYTES:
        raise ValidationError("حجم الفيديو أكبر من 20 ميجابايت. اضغطه أو قصّره (10 ثوانٍ تكفي).")
    pos = file.tell()
    head = file.read(16)
    file.seek(pos)
    is_mp4 = len(head) >= 12 and head[4:8] == b"ftyp"
    is_webm = head[:4] == b"\x1a\x45\xdf\xa3"
    if not (is_mp4 or is_webm):
        raise ValidationError("الملف ليس فيديو mp4/webm صالحاً.")
