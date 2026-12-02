"""تتبّع مصدر الزائر: معلمات الحملات (UTM) ومعرّفات النقر الإعلانية.

المشكلة التي يحلّها هذا الملف: نماذج العملاء تُرسَل بـ POST إلى رابط بلا
معلمات، فتضيع قيم ?utm_source=... التي دخل بها الزائر. الحل: أول ظهور
لأي معلمة تتبّع يُخزَّن في الجلسة، وتقرأه النماذج عند إنشاء العميل.
"""

# المفاتيح المقبولة: UTM القياسية + معرّفات النقر لمنصات الإعلانات.
ATTRIBUTION_KEYS = (
    "utm_source", "utm_medium", "utm_campaign",
    "gclid",      # Google Ads
    "fbclid",     # Meta (فيسبوك/إنستجرام)
    "ttclid",     # TikTok
)

SESSION_KEY = "attribution"
_MAX_LEN = 120


def capture_attribution(request):
    """يخزّن معلمات التتبّع الموجودة في رابط الطلب داخل الجلسة.

    يُستدعى من AttributionMiddleware لكل طلب. القيم الجديدة لا تمسح
    قيماً مخزنة سابقاً إلا إذا وردت فعلاً في الطلب الحالي.
    """
    found = {}
    for key in ATTRIBUTION_KEYS:
        value = (request.GET.get(key) or "").strip()
        if value:
            found[key] = value[:_MAX_LEN]
    if not found:
        return
    stored = dict(request.session.get(SESSION_KEY) or {})
    stored.update(found)
    request.session[SESSION_KEY] = stored
    request.session.modified = True


def get_attribution(request):
    """يرجع قاموس التتبّع الحالي: الجلسة أولاً ثم معلمات الطلب الحالي."""
    data = dict(request.session.get(SESSION_KEY) or {}) if hasattr(request, "session") else {}
    for key in ATTRIBUTION_KEYS:
        value = (request.GET.get(key) or "").strip()
        if value:
            data[key] = value[:_MAX_LEN]
    return data


def apply_attribution(lead, request):
    """يكتب حقول التتبّع على كائن العميل من الجلسة/الطلب."""
    if request is None:
        return lead
    data = get_attribution(request)
    for key in ATTRIBUTION_KEYS:
        setattr(lead, key, data.get(key, "") or getattr(lead, key, "") or "")
    return lead
