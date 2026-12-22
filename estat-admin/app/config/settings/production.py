from .base import *  # noqa

# Gateway (nginx) HTTPS ni o'zi tugatadi va X-Forwarded-Proto yuboradi
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

# Lokal (http://localhost:8088) da cookie ishlashi uchun .env da SECURE_COOKIES=0
CSRF_COOKIE_SECURE = env.bool('SECURE_COOKIES', default=True)  # noqa: F405
SESSION_COOKIE_SECURE = env.bool('SECURE_COOKIES', default=True)  # noqa: F405
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_AGE = 60 * 60 * 8

SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = 'strict-origin-when-cross-origin'
X_FRAME_OPTIONS = 'DENY'
