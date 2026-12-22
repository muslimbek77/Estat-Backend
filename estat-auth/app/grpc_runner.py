from estat_common.grpc import GrpcServerConfig, run

from config.apps import get_grpc_servicers
from config.db import db_helper
from config.events import init_security
from config.settings import APP_SETTINGS
from utils.redis import redis_client


async def on_shutdown():
    await redis_client.aclose()
    await db_helper.dispose()


if __name__ == "__main__":
    init_security()
    run(
        GrpcServerConfig(
            port=APP_SETTINGS.GRPC_PORT,
            api_keys=APP_SETTINGS.GRPC_API_KEYS,
            debug=APP_SETTINGS.DEBUG,
            tls_cert_file=APP_SETTINGS.GRPC_TLS_CERT_FILE,
            tls_key_file=APP_SETTINGS.GRPC_TLS_KEY_FILE,
        ),
        # Har bir app o'zining apps/<app>/grpc.py faylidagi register(server) orqali servicer qo'shadi
        get_grpc_servicers(),
        on_shutdown=on_shutdown,
    )
