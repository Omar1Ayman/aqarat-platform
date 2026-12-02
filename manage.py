#!/usr/bin/env python3
import os
import sys

# ملف .env يُقرأ من مجلد manage.py نفسه مهما كان مجلد العمل الحالي،
# حتى لا تضيع الإعدادات عند التشغيل من مجلد آخر.
BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def load_dotenv(path=None):
    if path is None:
        path = os.path.join(BASE_DIR, ".env")
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, value = line.partition("=")
                os.environ.setdefault(key.strip(), value.strip())


if __name__ == "__main__":
    load_dotenv()
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "aqarat.settings")
    from django.core.management import execute_from_command_line

    execute_from_command_line(sys.argv)
