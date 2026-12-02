"""TOTP (RFC 6238) بمكتبة بايثون القياسية فقط: hmac + hashlib + base64.

يستخدم لتفعيل التحقق الثاني الاختياري على دخول الأدمن. السرّ base32 يُولَّد
بأمر admin_2fa_setup ويُمسح ضوئياً في أي تطبيق مصادقة (otpauth URI).
"""
import base64
import hashlib
import hmac
import os
import struct
import time


def generate_secret():
    return base64.b32encode(os.urandom(20)).decode("ascii").rstrip("=")


def _key(secret):
    return base64.b32decode(secret + "=" * (-len(secret) % 8))


def hotp(secret, counter, digits=6):
    digest = hmac.new(_key(secret), struct.pack(">Q", counter), hashlib.sha1).digest()
    off = digest[-1] & 0x0F
    code = (struct.unpack(">I", digest[off:off + 4])[0] & 0x7FFFFFFF) % (10 ** digits)
    return str(code).zfill(digits)


def totp(secret, when=None, step=30, digits=6):
    return hotp(secret, int((time.time() if when is None else when) // step), digits)


def verify_totp(secret, code, window=1, when=None):
    """قبول الرمز ضمن نافذة ±window خطوات (30 ثانية) مع مقارنة بزمن ثابت."""
    code = (code or "").strip().replace(" ", "")
    if not (code.isdigit() and len(code) == 6):
        return False
    counter = int((time.time() if when is None else when) // 30)
    return any(hmac.compare_digest(hotp(secret, counter + drift), code)
               for drift in range(-window, window + 1))


def otpauth_uri(secret, username, issuer="Aqarat Admin"):
    return (f"otpauth://totp/{issuer}:{username}?secret={secret}"
            f"&issuer={issuer}&digits=6&period=30")
