"""صور تجريبية مرسومة بالكود لبعض الوحدات (للعرض فقط، ليست صور عقارات حقيقية).

يترك بعض الوحدات بلا صور عمداً لتجربة البديل الأنيق. الاستخدام: python manage.py seed_unit_photos
"""
import io
import random

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from PIL import Image, ImageDraw

from properties.models import Unit, UnitImage

PALETTES = [((22, 48, 82), (201, 162, 75)), ((40, 70, 64), (230, 200, 140)), ((70, 52, 88), (240, 180, 120)),
            ((30, 60, 100), (150, 200, 230))]


def draw_room(seed, w=1200, h=800):
    rnd = random.Random(seed)
    top, accent = rnd.choice(PALETTES)
    img = Image.new("RGB", (w, h), top)
    d = ImageDraw.Draw(img)
    for y in range(h):  # تدرج الخلفية
        t = y / h
        d.line([(0, y), (w, y)], fill=tuple(int(top[i] * (1 - t * .5) + 20 * t) for i in range(3)))
    d.rectangle([0, int(h * .72), w, h], fill=tuple(int(c * .55) for c in top))
    wx = rnd.randint(80, 300)
    d.rectangle([wx, 120, wx + 360, 420], fill=accent, outline=(255, 255, 255), width=6)
    d.line([(wx + 180, 120), (wx + 180, 420)], fill=(255, 255, 255), width=5)
    sx = rnd.randint(520, 700)
    d.rounded_rectangle([sx, 470, sx + 420, 600], 24, fill=(235, 232, 225))
    d.rounded_rectangle([sx, 430, sx + 420, 500], 18, fill=(215, 210, 200))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    return buf.getvalue()


class Command(BaseCommand):
    help = "يضيف صوراً تجريبية مرسومة لبعض الوحدات"

    def handle(self, *args, **opts):
        made = 0
        for i, unit in enumerate(Unit.objects.order_by("pk")):
            if i % 3 == 2 or unit.images.exists():  # كل ثالث وحدة بلا صور عمداً
                continue
            for n in range(1 + i % 4):
                obj = UnitImage(unit=unit, order=n, caption=f"صورة تجريبية {n + 1}")
                obj.image.save(f"demo-{unit.pk}-{n}.jpg", ContentFile(draw_room(unit.pk * 10 + n)), save=False)
                obj.save()
                made += 1
        self.stdout.write(f"تمت إضافة {made} صورة تجريبية")
