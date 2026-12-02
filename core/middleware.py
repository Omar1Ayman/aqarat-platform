"""ترويسات أمان إضافية تُضاف لكل استجابة: CSP وسياسة الأذونات ومنع التخمين.

CSP تسمح فقط بما يحتاجه الموقع:
- unpkg.com لخريطة Leaflet التفاعلية.
- نطاقات الجولات/الفيديو والخرائط داخل frame-src (تطابق core/embeds.py).
- بلاطات OpenStreetMap تُحمَّل كصور (img-src https: يغطيها).
"""

CSP = (
    "default-src 'self'; "
    "script-src 'self' https://unpkg.com 'sha256-u5gL6aCMUPx7YZDe56IbhEPRG4DZHW1RtDdgVdyToC4='; "  # inline theme no-flash script
    "style-src 'self' 'unsafe-inline' https://unpkg.com; "
    "font-src 'self'; "
    "media-src 'self'; "
    "img-src 'self' data: https:; "
    "connect-src 'self'; "
    "frame-src "
    "https://www.youtube.com https://youtube.com https://www.youtube-nocookie.com "
    "https://player.vimeo.com https://my.matterport.com https://matterport.com "
    "https://kuula.co https://www.kuula.co https://*.google.com; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "form-action 'self'; "
    "frame-ancestors 'none'"
)

PERMISSIONS_POLICY = "geolocation=(), microphone=(), camera=(), payment=()"


class SecurityHeadersMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.headers.setdefault("Content-Security-Policy", CSP)
        response.headers.setdefault("Permissions-Policy", PERMISSIONS_POLICY)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        return response


class AttributionMiddleware:
    """يلتقط معلمات الحملات (UTM و gclid/fbclid/ttclid) من الرابط إلى الجلسة
    حتى تصل إلى الـ Lead عند إرسال أي نموذج لاحقاً (النماذج تُرسل بـ POST
    إلى روابط بلا معلمات). يجب أن يأتي بعد SessionMiddleware."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        from .attribution import capture_attribution
        capture_attribution(request)
        return self.get_response(request)


class AdminMFAMiddleware:
    """بوابة التحقق الثاني (TOTP) للأدمن ولوحة التحكم.

    الموظف الذي فعّل التحقق الثاني (سجل AdminMFA) لا يدخل الأدمن أو لوحة
    التحكم حتى يُدخل رمزاً صحيحاً في الجلسة الحالية. من لم يفعّله يعمل
    كالمعتاد. التفعيل يتم بأمر إداري: python manage.py admin_2fa_setup
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated and user.is_staff                 and not request.session.get("mfa_ok"):
            from django.conf import settings
            from django.shortcuts import redirect
            from django.urls import reverse

            from .models import AdminMFA

            path = request.path
            challenge = reverse("core:mfa_challenge")
            protected = ("/" + settings.ADMIN_URL.rstrip("/") + "/", "/dashboard/")
            if path.startswith(protected) and not path.startswith(challenge) \
                    and AdminMFA.objects.filter(user=user, confirmed=True).exists():
                return redirect(f"{challenge}?next={path}")
        return self.get_response(request)


from django.conf import settings as _settings
from django.middleware.locale import LocaleMiddleware as _LocaleMiddleware
from django.utils import translation as _translation


class ArabicFirstLocaleMiddleware(_LocaleMiddleware):
    """العربية هي الافتراضية دائماً.

    لا نقرأ ترويسة Accept-Language للمتصفح (كانت تفتح الموقع بالإنجليزية لمن
    متصفحه إنجليزي). اللغة تأتي من كوكي اختيار الزائر فقط، وإلا العربية.
    """

    def process_request(self, request):
        lang = request.COOKIES.get(_settings.LANGUAGE_COOKIE_NAME, "")
        supported = {code for code, _ in _settings.LANGUAGES}
        if lang not in supported:
            lang = _settings.LANGUAGE_CODE
        _translation.activate(lang)
        request.LANGUAGE_CODE = _translation.get_language()

