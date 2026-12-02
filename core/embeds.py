"""قوائم بيضاء لروابط التضمين (iframe): جولات 360/فيديو وخرائط.

لا يُسمح إلا بنطاقات معروفة وبروتوكول https، وأي رابط آخر يُرفض عند الحفظ من الأدمن.
هذا يمنع تضمين صفحات تصيّد أو محتوى ضار داخل الموقع.
"""
from urllib.parse import urlparse

from django.core.exceptions import ValidationError

TOUR_ALLOWED_HOSTS = {
    "www.youtube.com",
    "youtube.com",
    "www.youtube-nocookie.com",
    "youtube-nocookie.com",
    "player.vimeo.com",
    "my.matterport.com",
    "matterport.com",
    "kuula.co",
    "www.kuula.co",
}

MAP_ALLOWED_HOSTS_EXACT = {"google.com", "www.google.com", "maps.google.com"}
MAP_ALLOWED_HOST_SUFFIXES = (".google.com", ".google.com.sa")


def _host_ok(url, exact, suffixes=()):
    try:
        parsed = urlparse((url or "").strip())
    except ValueError:
        return False
    if parsed.scheme != "https":
        return False
    host = (parsed.hostname or "").lower()
    if not host:
        return False
    if host in exact:
        return True
    return any(host.endswith(sfx) for sfx in suffixes)


def validate_tour_embed_url(url):
    if not _host_ok(url, TOUR_ALLOWED_HOSTS):
        raise ValidationError(
            "رابط الجولة/الفيديو غير مسموح. المسموح: YouTube أو Vimeo أو Matterport أو Kuula (https فقط)."
        )


def validate_map_embed_url(url):
    if not _host_ok(url, MAP_ALLOWED_HOSTS_EXACT, MAP_ALLOWED_HOST_SUFFIXES):
        raise ValidationError("رابط الخريطة غير مسموح. استخدم رابط تضمين خرائط Google (https) فقط.")
