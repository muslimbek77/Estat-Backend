__all__ = (
    'redis_client',
)

from redis.asyncio import Redis

from config.settings import APP_SETTINGS

# Ulanish birinchi buyruqda ochiladi, import paytida emas
redis_client: Redis = Redis.from_url(
    APP_SETTINGS.REDIS_URL,
    decode_responses=True,
    socket_connect_timeout=3,
    socket_timeout=3,
    health_check_interval=30,
)
