FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.lock requirements.txt ./
RUN pip install --no-cache-dir -r requirements.lock

COPY . .
# مفتاح مؤقت لوقت البناء فقط (collectstatic لا يحتاج سراً حقيقياً). المفتاح الحقيقي يأتي من .env وقت التشغيل.
RUN SECRET_KEY=build-time-only python manage.py collectstatic --noinput \
    && useradd --system --no-create-home app \
    && mkdir -p /app/media /app/logs && chown -R app /app/media /app/logs /app/staticfiles
USER app

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
  CMD python -c "import os,urllib.request as u;h=os.environ.get('ALLOWED_HOSTS','localhost').split(',')[0];u.urlopen(u.Request('http://127.0.0.1:8000/health/',headers={'Host':h}),timeout=4)"
CMD ["gunicorn", "aqarat.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--timeout", "60", "--access-logfile", "-"]
