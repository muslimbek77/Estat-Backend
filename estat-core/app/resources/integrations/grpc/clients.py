"""
Boshqa servislarga gRPC mijozlari. Kanallar ilova ishga tushganda ochiladi (config/events.py).

    users = await auth_client.get_users([1, 2, 3])     # {id: users_pb2.User}
    inspector = await inspector_client.get_by_user(5)  # inspector_pb2.Inspector | None
"""

__all__ = (
    'ServiceUnavailable',
    'auth_client',
    'inspector_client',
    'connect_all',
    'close_all',
)

import logging
from typing import Iterable, Optional

import grpc
from fastapi import HTTPException, status

from estat_common.grpc import GrpcChannel
from estat_protos.auth.v1 import users_pb2, users_pb2_grpc
from estat_protos.inspector.v1 import inspector_pb2, inspector_pb2_grpc

from config.settings import APP_SETTINGS

logger = logging.getLogger(__name__)

# GetUsers bir chaqiruvda ko'pi bilan shuncha id qabul qiladi
USERS_BATCH = 500


class ServiceUnavailable(HTTPException):
    def __init__(self, service: str):
        super().__init__(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                         detail=f"{service} servisi vaqtincha mavjud emas")


class AuthClient:
    def __init__(self, channel: GrpcChannel):
        self.channel = channel

    @property
    def stub(self) -> users_pb2_grpc.UserServiceStub:
        return users_pb2_grpc.UserServiceStub(self.channel.channel)

    async def get_users(self, ids: Iterable[int]) -> dict[int, users_pb2.User]:
        unique = list(dict.fromkeys(i for i in ids if i))
        result: dict[int, users_pb2.User] = {}
        try:
            for start in range(0, len(unique), USERS_BATCH):
                response = await self.stub.GetUsers(
                    users_pb2.GetUsersRequest(ids=unique[start:start + USERS_BATCH]),
                    timeout=self.channel.timeout,
                )
                result.update({user.id: user for user in response.users})
        except grpc.aio.AioRpcError as exc:
            logger.error("estat-auth GetUsers xato: %s %s", exc.code(), exc.details())
            raise ServiceUnavailable('estat-auth') from exc
        return result


class InspectorClient:
    def __init__(self, channel: GrpcChannel):
        self.channel = channel

    @property
    def stub(self) -> inspector_pb2_grpc.InspectorServiceStub:
        return inspector_pb2_grpc.InspectorServiceStub(self.channel.channel)

    async def get_by_user(self, user_id: int) -> Optional[inspector_pb2.Inspector]:
        try:
            return await self.stub.GetInspectorByUser(
                inspector_pb2.GetInspectorByUserRequest(user_id=user_id), timeout=self.channel.timeout,
            )
        except grpc.aio.AioRpcError as exc:
            if exc.code() == grpc.StatusCode.NOT_FOUND:
                return None
            logger.error("estat-inspector GetInspectorByUser xato: %s %s", exc.code(), exc.details())
            raise ServiceUnavailable('estat-inspector') from exc

    async def list_department(self, department_id: int) -> list[inspector_pb2.Inspector]:
        try:
            response = await self.stub.ListDepartmentInspectors(
                inspector_pb2.ListDepartmentInspectorsRequest(department_id=department_id),
                timeout=self.channel.timeout,
            )
        except grpc.aio.AioRpcError as exc:
            logger.error("estat-inspector ListDepartmentInspectors xato: %s %s", exc.code(), exc.details())
            raise ServiceUnavailable('estat-inspector') from exc
        return list(response.inspectors)


auth_client = AuthClient(GrpcChannel(
    APP_SETTINGS.AUTH_GRPC_TARGET, APP_SETTINGS.AUTH_GRPC_API_KEY, APP_SETTINGS.GRPC_CLIENT_TIMEOUT,
))
inspector_client = InspectorClient(GrpcChannel(
    APP_SETTINGS.INSPECTOR_GRPC_TARGET, APP_SETTINGS.INSPECTOR_GRPC_API_KEY, APP_SETTINGS.GRPC_CLIENT_TIMEOUT,
))


async def connect_all() -> None:
    # Kanal "lazy": bu yerda faqat obyekt yaratiladi, ulanish birinchi chaqiruvda. Servis o'chiq bo'lsa ham core ishga tushadi
    for client in (auth_client, inspector_client):
        await client.channel.connect()


async def close_all() -> None:
    for client in (auth_client, inspector_client):
        await client.channel.close()
