"""
Refresh sessiyalari Redis'da.

    auth:sess:{sid}           hash {user_id, jti, created_at, ip, ua}   TTL = refresh muddati
    auth:user_sess:{user_id}  zset sid -> created_at                    (logout-all, sessiyalar chegarasi)

Refresh token bir martalik: har refresh'da sessiyaning `jti` si yangilanadi. Eski (ishlatilgan) token
qayta kelsa - token o'g'irlangan bo'lishi mumkin, foydalanuvchining barcha sessiyalari yopiladi.
"""

__all__ = (
    'RotateResult',
    'SessionStore',
    'sessions',
)

import enum
import time
import uuid
from typing import Optional

from config import JWT_SETTINGS, SECURITY_SETTINGS
from utils.redis import redis_client

SESSION_KEY = 'auth:sess:{sid}'
USER_KEY = 'auth:user_sess:{user_id}'

# KEYS[1]=sessiya; ARGV: user_id, eski jti, yangi jti, ttl
# 1 - almashtirildi, 0 - sessiya yo'q (yopilgan/muddati o'tgan), -1 - jti mos emas (qayta ishlatish)
_ROTATE = """
local data = redis.call('HMGET', KEYS[1], 'user_id', 'jti')
if not data[1] then
    return 0
end
if data[1] ~= ARGV[1] or data[2] ~= ARGV[2] then
    return -1
end
redis.call('HSET', KEYS[1], 'jti', ARGV[3])
redis.call('EXPIRE', KEYS[1], tonumber(ARGV[4]))
return 1
"""


class RotateResult(enum.IntEnum):
    ROTATED = 1
    MISSING = 0
    REUSED = -1


class SessionStore:
    def __init__(self, redis):
        self.redis = redis
        self._rotate = redis.register_script(_ROTATE)

    @property
    def ttl(self) -> int:
        return int(JWT_SETTINGS.REFRESH_TOKEN_EXPIRE.total_seconds())

    @staticmethod
    def new_sid() -> str:
        return uuid.uuid4().hex

    async def create(self, user_id: int, sid: str, jti: str,
                     ip: Optional[str] = None, user_agent: Optional[str] = None) -> None:
        now = int(time.time())
        user_key = USER_KEY.format(user_id=user_id)
        async with self.redis.pipeline(transaction=True) as pipe:
            pipe.hset(SESSION_KEY.format(sid=sid), mapping={
                'user_id': str(user_id),
                'jti': jti,
                'created_at': str(now),
                'ip': ip or '',
                'ua': (user_agent or '')[:255],
            })
            pipe.expire(SESSION_KEY.format(sid=sid), self.ttl)
            pipe.zadd(user_key, {sid: now})
            # Muddati o'tgan sessiyalar ro'yxatdan tozalanadi
            pipe.zremrangebyscore(user_key, 0, now - self.ttl)
            pipe.expire(user_key, self.ttl)
            await pipe.execute()
        await self._enforce_limit(user_id)

    async def _enforce_limit(self, user_id: int) -> None:
        user_key = USER_KEY.format(user_id=user_id)
        extra = await self.redis.zcard(user_key) - SECURITY_SETTINGS.MAX_SESSIONS_PER_USER
        if extra > 0:
            oldest = await self.redis.zrange(user_key, 0, extra - 1)
            await self._delete(user_id, oldest)

    async def rotate(self, user_id: int, sid: str, old_jti: str, new_jti: str) -> RotateResult:
        result = await self._rotate(
            keys=[SESSION_KEY.format(sid=sid)],
            args=[str(user_id), old_jti, new_jti, self.ttl],
        )
        return RotateResult(int(result))

    async def is_active(self, user_id: int, sid: str) -> bool:
        owner = await self.redis.hget(SESSION_KEY.format(sid=sid), 'user_id')
        return owner == str(user_id)

    async def revoke(self, user_id: int, sid: str) -> None:
        await self._delete(user_id, [sid])

    async def revoke_all(self, user_id: int, except_sid: Optional[str] = None) -> int:
        sids = [s for s in await self.redis.zrange(USER_KEY.format(user_id=user_id), 0, -1) if s != except_sid]
        await self._delete(user_id, sids)
        return len(sids)

    async def _delete(self, user_id: int, sids: list[str]) -> None:
        if not sids:
            return
        async with self.redis.pipeline(transaction=True) as pipe:
            pipe.delete(*(SESSION_KEY.format(sid=sid) for sid in sids))
            pipe.zrem(USER_KEY.format(user_id=user_id), *sids)
            await pipe.execute()


sessions = SessionStore(redis_client)
