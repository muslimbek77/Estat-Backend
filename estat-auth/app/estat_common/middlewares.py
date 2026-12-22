__all__ = (
    'SecurityHeadersMiddleware',
    'ForwardedPrefixMiddleware',
)

import re

from starlette.types import ASGIApp, Message, Receive, Scope, Send

# Swagger/ReDoc CDN dan skript yuklaydi, shuning uchun ularga qattiq CSP qo'yilmaydi
DOCS_PATHS = ('/docs', '/redoc', '/openapi.json')

# Qiymat Swagger HTML ichiga tushadi, shuning uchun faqat oddiy yo'l qabul qilinadi
PREFIX_PATTERN = re.compile(r'^(/[A-Za-z0-9_-]+)+$')


class ForwardedPrefixMiddleware:
    """Gateway (nginx) `/<servis>/...` prefiksini kesib yuboradi va `X-Forwarded-Prefix: /<servis>` qo'shadi.

    Shu prefiks root_path ga yoziladi: Swagger va openapi havolalari gateway orqali ham,
    to'g'ridan-to'g'ri port orqali ham to'g'ri ishlaydi.
    """

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope['type'] in ('http', 'websocket') and not scope.get('root_path'):
            for name, value in scope.get('headers', ()):
                if name == b'x-forwarded-prefix':
                    prefix = value.decode('latin-1').rstrip('/')
                    if PREFIX_PATTERN.match(prefix):
                        scope = {**scope, 'root_path': prefix}
                    break
        await self.app(scope, receive, send)


class SecurityHeadersMiddleware:
    """
    Xavfsizlik headerlari. `no_store=True` - javoblar brauzer/proxy keshida qolmaydi
    (token qaytaradigan estat-auth uchun).
    """

    def __init__(self, app: ASGIApp, hsts: bool = True, no_store: bool = False):
        self.app = app
        self.headers = [
            (b'x-content-type-options', b'nosniff'),
            (b'x-frame-options', b'DENY'),
            (b'referrer-policy', b'strict-origin-when-cross-origin'),
            (b'permissions-policy', b'camera=(), microphone=(), geolocation=()'),
            (b'cross-origin-opener-policy', b'same-origin'),
        ]
        if no_store:
            self.headers.append((b'cache-control', b'no-store'))
        if hsts:
            self.headers.append((b'strict-transport-security', b'max-age=31536000; includeSubDomains'))

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)

        path, root_path = scope['path'], scope.get('root_path', '')
        if root_path and path.startswith(root_path):
            path = path[len(root_path):]
        is_docs = path.startswith(DOCS_PATHS)

        async def send_wrapper(message: Message):
            if message['type'] == 'http.response.start':
                headers = list(message.get('headers', []))
                existing = {name.lower() for name, _ in headers}
                headers.extend(h for h in self.headers if h[0] not in existing)
                if not is_docs and b'content-security-policy' not in existing:
                    headers.append((b'content-security-policy', b"default-src 'none'; frame-ancestors 'none'"))
                message['headers'] = headers
            await send(message)

        await self.app(scope, receive, send_wrapper)
