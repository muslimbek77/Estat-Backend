__all__ = (
    'ThrottleBackend',
    'RedisBackend',
    'MemoryBackend',
    'get_backend',
    'close_backend',
)

import asyncio
import logging
import time
from collections import deque
from typing import Optional
from uuid import uuid4

from config.settings import APP_SETTINGS

logger = logging.getLogger(__name__)


class ThrottleBackend:
    async def hit(self, key: str, limit: int, window: float, cost: int) -> tuple[bool, int, float]:
        """Sliding window. Qaytaradi: (ruxsat, oynadagi so'rovlar soni, oyna bo'shashigacha soniya)."""
        raise NotImplementedError

    async def close(self) -> None:
        pass


class RedisBackend(ThrottleBackend):
    # Bitta atomik amal: eski yozuvlarni tozalash, sanash, sig'sa qo'shish
    SCRIPT = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
local cost = tonumber(ARGV[4])
local member = ARGV[5]

redis.call('ZREMRANGEBYSCORE', key, '-inf', now - window)
local count = redis.call('ZCARD', key)
local allowed = 0
if count + cost <= limit then
    for i = 1, cost do
        redis.call('ZADD', key, now, member .. ':' .. i)
    end
    count = count + cost
    allowed = 1
end
redis.call('PEXPIRE', key, window)

local reset = window
local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
if oldest[2] then
    reset = tonumber(oldest[2]) + window - now
end
return {allowed, count, reset}
"""

    def __init__(self, url: str):
        import redis.asyncio as redis

        self.client = redis.from_url(url, socket_timeout=1, socket_connect_timeout=1)
        self.script = self.client.register_script(self.SCRIPT)

    async def hit(self, key, limit, window, cost):
        now_ms = int(time.time() * 1000)
        window_ms = int(window * 1000)
        allowed, count, reset_ms = await self.script(
            keys=[key], args=[now_ms, window_ms, limit, cost, uuid4().hex],
        )
        return bool(allowed), int(count), max(int(reset_ms), 0) / 1000

    async def close(self):
        await self.client.aclose()


class MemoryBackend(ThrottleBackend):
    """Faqat dev uchun: har gunicorn worker alohida sanaydi, server qayta ishga tushsa nolga tushadi."""
    MAX_KEYS = 100_000

    def __init__(self):
        self.store: dict[str, deque] = {}
        self.lock = asyncio.Lock()

    async def hit(self, key, limit, window, cost):
        now = time.monotonic()
        async with self.lock:
            if len(self.store) > self.MAX_KEYS:
                self._purge(now, window)
            hits = self.store.setdefault(key, deque())
            while hits and hits[0][0] <= now - window:
                hits.popleft()
            allowed = len(hits) + cost <= limit
            if allowed:
                hits.extend((now, window) for _ in range(cost))
            reset = hits[0][0] + window - now if hits else window
            return allowed, len(hits), max(reset, 0)

    def _purge(self, now: float, window: float):
        for key in [k for k, v in self.store.items() if not v or v[-1][0] <= now - v[-1][1]]:
            del self.store[key]


_backend: Optional[ThrottleBackend] = None


def get_backend() -> ThrottleBackend:
    global _backend
    if _backend is None:
        if APP_SETTINGS.REDIS_URL:
            _backend = RedisBackend(APP_SETTINGS.REDIS_URL)
        else:
            if not APP_SETTINGS.DEBUG:
                logger.warning("REDIS_URL berilmagan: rate limit har worker xotirasida, workerlar orasida umumiy emas")
            _backend = MemoryBackend()
    return _backend


async def close_backend() -> None:
    global _backend
    if _backend is not None:
        await _backend.close()
        _backend = None
