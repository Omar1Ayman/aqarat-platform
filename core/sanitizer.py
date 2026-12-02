"""تنقية HTML لمحتوى الـ CMS: قائمة بيضاء فقط، بدون أي HTML عشوائي.

الوسوم المسموحة: p, br, strong, b, em, i, ul, ol, li, h3, h4, blockquote, a (href آمن فقط).
أي وسم آخر يُزال مع الإبقاء على نصه. السمات كلها تُزال عدا href الآمن في a.
"""
from html import escape
from html.parser import HTMLParser

ALLOWED_TAGS = {"p", "br", "strong", "b", "em", "i", "ul", "ol", "li", "h3", "h4", "blockquote", "a"}
VOID_TAGS = {"br"}


def _safe_href(value):
    value = (value or "").strip()
    lowered = value.lower()
    if lowered.startswith(("http://", "https://", "mailto:", "tel:", "/", "#")) and "javascript:" not in lowered:
        return value
    return None


class _Sanitizer(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out = []

    def handle_starttag(self, tag, attrs):
        if tag not in ALLOWED_TAGS:
            return
        if tag == "a":
            href = _safe_href(dict(attrs).get("href"))
            if href:
                self.out.append(f'<a href="{escape(href, quote=True)}" rel="noopener">')
            else:
                self.out.append("<a>")
        else:
            self.out.append(f"<{tag}>")

    def handle_startendtag(self, tag, attrs):
        if tag in ALLOWED_TAGS:
            self.out.append(f"<{tag}>" if tag in VOID_TAGS else "")

    def handle_endtag(self, tag):
        if tag in ALLOWED_TAGS and tag not in VOID_TAGS:
            self.out.append(f"</{tag}>")

    def handle_data(self, data):
        self.out.append(escape(data))

    def handle_entityref(self, name):
        self.out.append(f"&{name};")

    def handle_charref(self, name):
        self.out.append(f"&#{name};")


def sanitize_html(raw):
    parser = _Sanitizer()
    parser.feed(raw or "")
    parser.close()
    return "".join(parser.out)
