__all__ = (
    'Server',
)

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi_pagination import add_pagination
from fastapi_pagination.utils import disable_installed_extensions_check
from prometheus_fastapi_instrumentator import Instrumentator
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.staticfiles import StaticFiles

from config import APP_SETTINGS
from utils.errors import register_error_handlers
from utils.routes import Routes
from .apps import get_routers
from .events import on_startup, on_shutdown
from estat_common.middlewares import ForwardedPrefixMiddleware, SecurityHeadersMiddleware

logger = logging.getLogger(__name__)


class Server:
    __app: FastAPI

    def __init__(self, app: FastAPI):
        self.__app = app
        self.__check_production_settings()
        self.__register_routes(app)
        self.__register_ws_routes(app)
        self.__register_middlewares(app)
        self.__register_media_files(app)
        self.__register_static_files(app)
        self.__register_pagination(app)
        self.__register_exception_handlers(app)
        self.__register_metrics(app)

    def get_app(self):
        return self.__app

    @staticmethod
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        await on_startup()
        yield
        await on_shutdown()

    @staticmethod
    def __register_routes(app):
        Routes(get_routers('router')).register_routes(app, prefix=APP_SETTINGS.API_V1_PREFIX)

    @staticmethod
    def __register_ws_routes(app):
        Routes(get_routers('ws_router')).register_routes(app, prefix=APP_SETTINGS.WS_PREFIX)

    @staticmethod
    def __check_production_settings():
        if APP_SETTINGS.DEBUG:
            return
        if '*' in APP_SETTINGS.CORS_ORIGINS:
            raise RuntimeError("Production'da CORS_ORIGINS='*' bo'lishi mumkin emas, aniq domenlarni yozing")
        if '*' in APP_SETTINGS.ALLOWED_HOSTS:
            logger.warning("ALLOWED_HOSTS='*': Host header tekshirilmayapti, domenlarni yozish tavsiya etiladi")

    @staticmethod
    def __register_middlewares(app: FastAPI):
        origins = APP_SETTINGS.CORS_ORIGINS or (['*'] if APP_SETTINGS.DEBUG else [])

        app.add_middleware(SecurityHeadersMiddleware, hsts=not APP_SETTINGS.DEBUG)
        app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_credentials='*' not in origins,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            # ARCHITECTURE.md 8-bo'lim (CORS): optimistik lock (If-Match / ETag) va X-Request-ID
            allow_headers=["Authorization", "Content-Type", "Accept", "Accept-Language",
                           "If-Match", "If-None-Match", "X-Request-ID"],
            expose_headers=["ETag", "X-Request-ID", "Retry-After", "Location"],
        )
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=APP_SETTINGS.ALLOWED_HOSTS)
        # Eng tashqi qatlam: root_path qolgan barcha middleware va routing'dan oldin o'rnatiladi
        app.add_middleware(ForwardedPrefixMiddleware)

    @staticmethod
    def __register_media_files(app: FastAPI):
        app.mount(
            f'/{APP_SETTINGS.MEDIA_URL}',
            StaticFiles(directory=f"{APP_SETTINGS.MEDIA_DIR}", check_dir=False),
            name="media",
        )

    @staticmethod
    def __register_static_files(app: FastAPI):
        app.mount(
            f'/{APP_SETTINGS.STATIC_URL}',
            StaticFiles(directory=f"{APP_SETTINGS.STATIC_DIR}", check_dir=False),
            name="static",
        )

    @staticmethod
    def __register_pagination(app: FastAPI):
        add_pagination(app)
        disable_installed_extensions_check()

    @staticmethod
    def __register_exception_handlers(app: FastAPI):
        register_error_handlers(app)

        @app.exception_handler(Exception)
        async def unhandled_exception(request: Request, exc: Exception):
            logger.exception('Unhandled error on %s %s', request.method, request.url.path)
            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content={'code': 'internal_error', 'detail': 'Internal server error'},
            )

    @staticmethod
    def __register_metrics(app: FastAPI):
        Instrumentator(
            should_group_status_codes=False,
            excluded_handlers=['/metrics', '/docs', '/redoc', '/openapi.json'],
        ).instrument(app)



