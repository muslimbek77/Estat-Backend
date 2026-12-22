"""Statistik hisobot ko'rsatkichini tekshirish (validatsiya) veb-xizmati.

POST /api/v1/report/check — TY "Statistik hisobot validatsiya" hujjati asosida.
Javobda faqat not_found / result qaytariladi, hisobotdagi qiymatning o'zi hech qachon qaytarilmaydi.
"""
import json
import logging
import time
from contextlib import asynccontextmanager

import psycopg2
from fastapi import BackgroundTasks, FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import crypto, security
from .config import settings as default_settings
from .validation import BadRequest, parse_request

logger = logging.getLogger('report_check')

MAX_BODY_BYTES = 8 * 1024
LOGGED_FIELDS = ('form_id', 'yil', 'period', 'section', 'code_1', 'code_2', 'code_3', 'code_4', 'code_5',
                 'code_6', 'code_7', 'column', 'value', 'condition')

MESSAGES = {
    401: 'Avtorizatsiyadan otilmagan',
    403: 'IP-manzilga ruxsat yoq',
    404: 'Resurs topilmadi',
    405: 'Usulga ruxsat yoq',
    429: 'Sorovlar soni chegaradan oshdi',
    500: 'Serverning ichki xatoligi',
    503: 'Xizmat vaqtincha mavjud emas',
}


def error(status, message=None):
    return JSONResponse(status_code=status, content={
        'not_found': False, 'result': False, 'code': status, 'message': message or MESSAGES.get(status, 'Xatolik')})


def create_app(settings=None, service=None, audit=None, limiter=None):
    settings = settings or default_settings
    state = {'service': service, 'audit': audit, 'limiter': limiter, 'repo': None}

    @asynccontextmanager
    async def lifespan(_app):
        if state['service'] is None:
            from .mapping import Mapping
            from .repository import Repository
            from .service import CheckService
            state['repo'] = Repository(settings.database_url, settings.statement_timeout_ms,
                                       settings.db_pool_max, settings.cache_ttl)
            state['service'] = CheckService(state['repo'], Mapping.load(settings.mapping_file),
                                            settings.pii_key, settings.accepted_statuses)
        if state['audit'] is None:
            from .audit import AuditLog
            state['audit'] = AuditLog(settings.log_dir, settings.log_retention_days, settings.log_database_url)
        if state['limiter'] is None:
            state['limiter'] = security.make_limiter(settings.redis_url)
        yield
        if state['repo']:
            state['repo'].close()
        state['audit'].close()

    app = FastAPI(title='Report check API', version='1.0.0', lifespan=lifespan,
                  docs_url='/docs' if settings.docs_enabled else None, redoc_url=None,
                  openapi_url='/openapi.json' if settings.docs_enabled else None)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_request, exc):
        return error(exc.status_code)

    @app.exception_handler(Exception)
    async def unhandled(_request, exc):
        logger.exception('Kutilmagan xatolik')
        return error(500)

    def get_ip(request):
        remote = request.client.host if request.client else ''
        return security.client_ip(remote, request.headers.get('x-forwarded-for'), settings.trusted_proxies)

    def log_request(body):
        if not isinstance(body, dict):
            return {'_invalid': True}
        out = {k: body.get(k) for k in LOGGED_FIELDS if k in body}
        inn = body.get('inn')
        if isinstance(inn, str) and inn.isdigit() and len(inn) == 9:
            out['inn_enc'] = crypto.encrypt(state['service'].key, inn)
        elif inn is not None:
            out['inn_invalid'] = True
        return out

    @app.post('/api/v1/report/check')
    async def report_check(request: Request, background: BackgroundTasks):
        started = time.perf_counter()
        ip = get_ip(request)
        client = None
        body = None

        def finish(response, why=''):
            ms = int((time.perf_counter() - started) * 1000)
            background.add_task(state['audit'].write, client, str(ip) if ip else None, response.status_code, ms,
                                log_request(body), json.loads(response.body), why)
            response.background = background
            return response

        if settings.maintenance:
            return finish(error(503), 'maintenance')
        if not security.ip_allowed(ip, settings.allowed_ips):
            return finish(error(403), 'ip')

        client = security.authenticate(request.headers.get('authorization'), request.headers.get('x-api-key'),
                                       settings.tokens)
        if not client:
            resp = error(401)
            resp.headers['WWW-Authenticate'] = 'Bearer'
            return finish(resp, 'auth')

        if settings.rate_limit_per_minute and \
                state['limiter'].hit('m:' + client, 60) > settings.rate_limit_per_minute:
            return finish(error(429), 'rate_limit_minute')

        raw = await request.body()
        if len(raw) > MAX_BODY_BYTES:
            return finish(error(400, 'Sorov hajmi juda katta'), 'body_size')
        try:
            body = json.loads(raw.decode('utf-8'))
        except (UnicodeDecodeError, ValueError):
            return finish(error(400, 'Sorov formati buzilgan (JSON)'), 'json')

        try:
            req = parse_request(body)
        except BadRequest as exc:
            return finish(error(400, exc.message), 'validation')

        if settings.indicator_limit_per_day and \
                state['limiter'].hit('d:' + security.indicator_key(client, req), 86400) > settings.indicator_limit_per_day:
            return finish(error(429, 'Bitta korsatkich boyicha kunlik sorovlar soni chegaradan oshdi'),
                          'rate_limit_indicator')

        try:
            result = await run_in_threadpool(state['service'].check, req)
        except psycopg2.OperationalError:
            logger.exception('Baza bilan ulanishda xatolik')
            return finish(error(503), 'db')
        except Exception:
            logger.exception('Tekshirishda kutilmagan xatolik')
            return finish(error(500), 'exception')

        return finish(JSONResponse(status_code=200, content=result.body()), result.reason)

    @app.get('/api/v1/health')
    async def health(request: Request):
        if not security.ip_allowed(get_ip(request), settings.allowed_ips):
            return error(403)
        repo = getattr(state['service'], 'repo', None)
        try:
            ok = await run_in_threadpool(repo.ping) if repo else True
        except Exception:
            ok = False
        return JSONResponse(status_code=200 if ok else 503, content={'status': 'ok' if ok else 'db_unavailable'})

    return app


app = create_app()
