__all__ = (
    'GrpcServerConfig',
    'serve',
    'run',
)

import asyncio
import logging
import signal
from dataclasses import dataclass, field
from typing import Awaitable, Callable, Iterable, Optional

import grpc
from grpc_health.v1 import health, health_pb2, health_pb2_grpc

from .interceptors import ApiKeyInterceptor, LoggingInterceptor

logger = logging.getLogger('grpc.server')

MAX_MESSAGE_BYTES = 4 * 1024 * 1024
SHUTDOWN_GRACE_SECONDS = 10

# register(server) -> servis to'liq nomi (health uchun) yoki None
Register = Callable[[grpc.aio.Server], Optional[str]]


@dataclass
class GrpcServerConfig:
    port: int = 50051
    api_keys: list[str] = field(default_factory=list)
    debug: bool = False
    tls_cert_file: Optional[str] = None
    tls_key_file: Optional[str] = None


def _check(config: GrpcServerConfig) -> None:
    if config.api_keys:
        return
    if not config.debug:
        raise RuntimeError("Production'da GRPC_API_KEYS berilishi shart")
    logger.warning("GRPC_API_KEYS berilmagan: DEBUG rejimida gRPC kalitsiz ochiq")


def _add_port(server: grpc.aio.Server, config: GrpcServerConfig) -> None:
    address = f"[::]:{config.port}"
    if config.tls_cert_file and config.tls_key_file:
        with open(config.tls_key_file, 'rb') as key, open(config.tls_cert_file, 'rb') as cert:
            credentials = grpc.ssl_server_credentials([(key.read(), cert.read())])
        server.add_secure_port(address, credentials)
        logger.info("gRPC TLS bilan: %s", address)
    else:
        server.add_insecure_port(address)
        logger.info("gRPC TLS'siz: %s", address)


async def serve(config: GrpcServerConfig, registers: Iterable[Register],
                on_shutdown: Optional[Callable[[], Awaitable[None]]] = None) -> None:
    _check(config)

    interceptors = [LoggingInterceptor()]
    if config.api_keys:
        # Avval kalit tekshiriladi, keyin log/xato ushlagich
        interceptors.insert(0, ApiKeyInterceptor(config.api_keys))

    server = grpc.aio.server(
        interceptors=interceptors,
        options=[
            ('grpc.keepalive_time_ms', 10000),
            ('grpc.keepalive_timeout_ms', 5000),
            ('grpc.keepalive_permit_without_calls', 1),
            ('grpc.http2.max_pings_without_data', 0),
            ('grpc.http2.min_ping_interval_without_data_ms', 5000),
            ('grpc.max_connection_idle_ms', 600000),
            ('grpc.max_connection_age_ms', 900000),
            ('grpc.max_connection_age_grace_ms', 10000),
            ('grpc.max_receive_message_length', MAX_MESSAGE_BYTES),
            ('grpc.max_send_message_length', MAX_MESSAGE_BYTES),
        ],
    )

    health_servicer = health.aio.HealthServicer()
    health_pb2_grpc.add_HealthServicer_to_server(health_servicer, server)

    services = [register(server) for register in registers]
    for name in filter(None, services):
        await health_servicer.set(name, health_pb2.HealthCheckResponse.SERVING)
    await health_servicer.set('', health_pb2.HealthCheckResponse.SERVING)

    _add_port(server, config)
    await server.start()
    logger.info("gRPC server ishga tushdi, port %s, servislar: %s", config.port, services)

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, stop.set)
        except NotImplementedError:
            # Windows: Ctrl+C KeyboardInterrupt orqali to'xtatadi
            pass

    try:
        await stop.wait()
    finally:
        logger.info("gRPC server to'xtatilmoqda")
        await health_servicer.enter_graceful_shutdown()
        await server.stop(SHUTDOWN_GRACE_SECONDS)
        if on_shutdown is not None:
            await on_shutdown()


def run(config: GrpcServerConfig, registers: Iterable[Register],
        on_shutdown: Optional[Callable[[], Awaitable[None]]] = None) -> None:
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s: %(message)s')
    try:
        asyncio.run(serve(config, list(registers), on_shutdown))
    except KeyboardInterrupt:
        pass
