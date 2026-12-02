"""حماية النماذج العامة: مصيدة سبام (honeypot) وتحديد معدل الطلبات."""
import functools
import hashlib
import time

from django.core.cache import cache
from django.http import HttpResponse, JsonResponse


def honeypot_valid(request, field="website"):
    """حقل مخفي يجب أن يبقى فارغاً؛ امتلاؤه يعني روبوت."""
    return not (request.POST.get(field) or "").strip()


def client_ip(request):
    """IP العميل الحقيقي خلف البروكسي.

    nginx يضبط X-Real-IP من عنوان الاتصال الفعلي (app.conf) ولا يمكن للزائر
    تزويره من الخارج، بينما X-Forwarded-For يقبل أي قيمة يكتبها الطرف الأول
    في السلسلة — لذلك لا يُعتمد عليه هنا أبداً. عند غياب X-Real-IP (تشغيل
    محلي مباشر بلا nginx) نستخدم REMOTE_ADDR.
    """
    return (request.META.get("HTTP_X_REAL_IP", "").strip()
            or request.META.get("REMOTE_ADDR", "unknown"))


def rate_limit(key_prefix, limit=10, period=3600):
    """محدد معدل ذري بالكاش لكل IP. يرجع 429 عند التجاوز.

    مفاتيح الكاش لا تحتوي عنوان IP الخام. استخدم كاشاً مشتركاً في الإنتاج
    متعدد العمال حتى يطبق الحد نفسه على كل الطلبات.
    """
    def decorator(view):
        @functools.wraps(view)
        def wrapper(request, *args, **kwargs):
            if request.method == "POST":
                ip = client_ip(request)
                window = int(time.time() // period)
                ip_digest = hashlib.sha256(ip.encode("utf-8")).hexdigest()[:32]
                key = f"rl:{key_prefix}:{ip_digest}:{window}"
                if cache.add(key, 1, timeout=period):
                    count = 1
                else:
                    try:
                        count = cache.incr(key)
                    except ValueError:
                        # The key may expire between add() and incr().
                        if cache.add(key, 1, timeout=period):
                            count = 1
                        else:
                            count = cache.incr(key)
                if count > limit:
                    return HttpResponse("عدد الطلبات كثير، حاول لاحقاً.", status=429)
            return view(request, *args, **kwargs)
        return wrapper
    return decorator
