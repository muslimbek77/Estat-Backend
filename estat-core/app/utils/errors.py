"""
Umumiy xato formati (ARCHITECTURE.md 8-bo'lim "Xatolar"):

    {"code": "version_conflict", "detail": "...", "errors": [...]}

- `code` har doim bor: frontend xatoni faqat shu bo'yicha ajratadi, `detail` - odam o'qishi uchun.
- `errors` - ro'yxatli xatolarda (validatsiya, qoidalar).
- Qo'shimcha maydonlar (masalan 412 da bo'limning joriy holati `current`) ham shu obyektga qo'shiladi.

`ApiError` ni servis yoki router ko'taradi. Oddiy `HTTPException` va FastAPI'ning so'rov validatsiyasi xatosi
ham shu formatga o'giriladi (`register_error_handlers`), shuning uchun eski endpointlar ham `code` qaytaradi.
"""

__all__ = (
    'ApiError',
    'register_error_handlers',
)

from typing import Any, Optional

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

# Holat kodi -> `code` (HTTPException code bermagan bo'lsa)
DEFAULT_CODES = {
    400: 'bad_request',
    401: 'not_authenticated',
    403: 'permission_denied',
    404: 'not_found',
    405: 'method_not_allowed',
    409: 'conflict',
    412: 'precondition_failed',
    413: 'payload_too_large',
    422: 'validation_error',
    428: 'precondition_required',
    429: 'throttled',
    503: 'service_unavailable',
}


class ApiError(Exception):
    def __init__(self, status_code: int, code: str, detail: str, *, errors: Optional[list] = None,
                 headers: Optional[dict] = None, **extra: Any):
        super().__init__(detail)
        self.status_code = status_code
        self.code = code
        self.detail = detail
        self.errors = errors
        self.headers = headers
        self.extra = extra

    def body(self) -> dict:
        data: dict[str, Any] = {'code': self.code, 'detail': self.detail}
        if self.errors is not None:
            data['errors'] = self.errors
        data.update(self.extra)
        return data


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def api_error(request: Request, exc: ApiError):
        return JSONResponse(status_code=exc.status_code, content=jsonable_encoder(exc.body()), headers=exc.headers)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        detail = exc.detail
        code = DEFAULT_CODES.get(exc.status_code, 'error')
        # estat-common permission'lari detail'da {"code": ..., "detail": ...} berishi mumkin
        if isinstance(detail, dict):
            code = detail.get('code', code)
            detail = detail.get('detail', '')
        elif exc.status_code == 401 and detail == 'Token expired':
            # estat-common token tekshiruvi (frontend shu code bo'yicha refresh qiladi)
            code = 'token_expired'
        return JSONResponse(
            status_code=exc.status_code,
            content={'code': code, 'detail': detail if isinstance(detail, str) else str(detail)},
            headers=getattr(exc, 'headers', None),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        errors = [
            {'loc': list(error.get('loc', ())), 'msg': error.get('msg', ''), 'type': error.get('type', '')}
            for error in exc.errors()
        ]
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=jsonable_encoder({'code': 'validation_error', 'detail': "So'rov ma'lumoti noto'g'ri", 'errors': errors}),
        )
