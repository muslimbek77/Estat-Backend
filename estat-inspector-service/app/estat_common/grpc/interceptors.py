__all__ = (
    'ApiKeyInterceptor',
    'LoggingInterceptor',
)

import hmac
import logging
import time
from typing import Awaitable, Callable, Iterable, Optional

import grpc

logger = logging.getLogger('grpc.access')

# Health check (docker / balancer) kalitsiz ishlaydi
PUBLIC_PREFIXES = ('/grpc.health.v1.Health/',)


def _abort_handler(code: grpc.StatusCode, details: str) -> grpc.RpcMethodHandler:
    async def abort(request, context: grpc.aio.ServicerContext):
        await context.abort(code, details)

    # Unary handler: so'rov tanasi o'qilmasdan rad etiladi (streaming metodlar uchun ham yetarli)
    return grpc.unary_unary_rpc_method_handler(abort)


class ApiKeyInterceptor(grpc.aio.ServerInterceptor):
    """`x-api-key` metadata'sini tekshiradi. Kalitlar `GRPC_API_KEYS` dan."""

    header = 'x-api-key'

    def __init__(self, keys: Iterable[str]):
        self._keys = [key.encode() for key in keys if key]

    def _is_valid(self, value: Optional[str]) -> bool:
        if not value:
            return False
        value = value.encode()
        # Timing hujumiga qarshi: har bir kalit bilan doimiy vaqtda solishtiriladi
        return any(hmac.compare_digest(value, key) for key in self._keys)

    async def intercept_service(
            self,
            continuation: Callable[[grpc.HandlerCallDetails], Awaitable[grpc.RpcMethodHandler]],
            handler_call_details: grpc.HandlerCallDetails,
    ) -> grpc.RpcMethodHandler:
        if handler_call_details.method.startswith(PUBLIC_PREFIXES):
            return await continuation(handler_call_details)

        metadata = dict(handler_call_details.invocation_metadata or ())
        if not self._is_valid(metadata.get(self.header)):
            logger.warning("rad etildi (API kalit noto'g'ri) %s", handler_call_details.method)
            return _abort_handler(grpc.StatusCode.UNAUTHENTICATED, "API kalit noto'g'ri yoki berilmagan")
        return await continuation(handler_call_details)


class LoggingInterceptor(grpc.aio.ServerInterceptor):
    """Har bir chaqiruvni metod, status va davomiylik bilan log qiladi. Kutilmagan xatolarni INTERNAL ga aylantiradi."""

    async def intercept_service(self, continuation, handler_call_details):
        handler = await continuation(handler_call_details)
        if handler is None or handler.unary_unary is None:
            return handler

        method = handler_call_details.method
        inner = handler.unary_unary

        async def wrapper(request, context: grpc.aio.ServicerContext):
            started = time.perf_counter()
            try:
                return await inner(request, context)
            except grpc.aio.AbortError:
                raise
            except Exception:
                # Ichki xato matni mijozga chiqarilmaydi
                logger.exception("xato %s", method)
                await context.abort(grpc.StatusCode.INTERNAL, "Ichki xatolik")
            finally:
                code = context.code() or grpc.StatusCode.OK
                logger.info(
                    "%s %s %.1fms peer=%s", method, getattr(code, 'name', code),
                    (time.perf_counter() - started) * 1000, context.peer(),
                )

        return grpc.unary_unary_rpc_method_handler(
            wrapper,
            request_deserializer=handler.request_deserializer,
            response_serializer=handler.response_serializer,
        )
