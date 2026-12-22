FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY mapping.json .

RUN useradd --system --uid 10001 api && mkdir -p /app/logs && chown api /app/logs
USER api

EXPOSE 8000
# X-Forwarded-For ni servis o'zi TRUSTED_PROXIES bo'yicha tekshiradi (uvicorn proxy-headers o'chiq).
# Bir nechta worker bo'lsa rate limit to'g'ri ishlashi uchun REDIS_URL majburiy
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "4", "--no-proxy-headers", "--no-server-header"]
