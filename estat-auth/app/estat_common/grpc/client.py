__all__ = (
    'GrpcChannel',
)

import logging
from typing import Optional

import grpc
import grpc.aio

logger = logging.getLogger('grpc.client')


class _ApiKeyInterceptor(grpc.aio.UnaryUnaryClientInterceptor):
    """Har bir chaqiruvga `x-api-key` metadata'sini qo'shadi."""

    def __init__(self, api_key: str):
        self._metadata = (('x-api-key', api_key),)

    async def intercept_unary_unary(self, continuation, client_call_details, request):
        metadata = tuple(client_call_details.metadata or ()) + self._metadata
        details = client_call_details._replace(metadata=metadata)
        return await continuation(details, request)


class GrpcChannel:
    """
    Boshqa servisga uzoq yashaydigan async kanal. Ilova ishga tushganda `connect()`, to'xtaganda `close()`.

        auth = GrpcChannel('estat_auth_app:50051', api_key='...')
        await auth.connect()
        stub = users_pb2_grpc.UserServiceStub(auth.channel)
        await stub.GetUser(users_pb2.GetUserRequest(id=1), timeout=auth.timeout)
    """

    def __init__(self, target: str, api_key: str = '', timeout: float = 5.0,
                 tls_ca_file: Optional[str] = None):
        self.target = target
        self.api_key = api_key
        self.timeout = timeout
        self.tls_ca_file = tls_ca_file
        self._channel: Optional[grpc.aio.Channel] = None

    async def connect(self) -> None:
        if self._channel is not None:
            return
        interceptors = [_ApiKeyInterceptor(self.api_key)] if self.api_key else []
        options = [
            ('grpc.keepalive_time_ms', 30000),
            ('grpc.keepalive_timeout_ms', 5000),
        ]
        if self.tls_ca_file:
            with open(self.tls_ca_file, 'rb') as ca:
                credentials = grpc.ssl_channel_credentials(root_certificates=ca.read())
            self._channel = grpc.aio.secure_channel(self.target, credentials, options=options,
                                                    interceptors=interceptors)
        else:
            self._channel = grpc.aio.insecure_channel(self.target, options=options, interceptors=interceptors)
        logger.info("gRPC kanal ochildi: %s", self.target)

    async def close(self) -> None:
        if self._channel is not None:
            await self._channel.close()
            self._channel = None

    @property
    def channel(self) -> grpc.aio.Channel:
        if self._channel is None:
            raise RuntimeError(f"gRPC kanal ulanmagan: {self.target}")
        return self._channel
