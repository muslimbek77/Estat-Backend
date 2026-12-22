__all__ = (
    'revoke_sessions',
)

import logging
from typing import Iterable

import grpc
from django.conf import settings

from estat_protos.auth.v1 import users_pb2, users_pb2_grpc

logger = logging.getLogger(__name__)


def _metadata() -> tuple:
    if settings.AUTH_GRPC_API_KEY:
        return (('x-api-key', settings.AUTH_GRPC_API_KEY),)
    return ()


def revoke_sessions(user_ids: Iterable[int]) -> list[int]:
    """
    estat-auth da foydalanuvchilarning barcha refresh sessiyalarini yopadi.
    Yopib bo'lmaganlar id sini qaytaradi: admin amali bekor qilinmaydi, faqat ogohlantiriladi.
    """
    failed = []
    with grpc.insecure_channel(settings.AUTH_GRPC_TARGET) as channel:
        stub = users_pb2_grpc.UserServiceStub(channel)
        for user_id in user_ids:
            try:
                stub.RevokeSessions(
                    users_pb2.RevokeSessionsRequest(user_id=user_id),
                    metadata=_metadata(),
                    timeout=settings.AUTH_GRPC_TIMEOUT,
                )
            except grpc.RpcError as exc:
                logger.warning("estat-auth RevokeSessions(%s) xato: %s %s", user_id, exc.code(), exc.details())
                failed.append(user_id)
    return failed
