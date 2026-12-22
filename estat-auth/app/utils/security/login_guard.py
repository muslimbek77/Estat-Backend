"""
Login'ni parol tanlashdan (brute force) himoya qiladi.
Noto'g'ri urinishlar username+IP va alohida IP bo'yicha Redis'da sanaladi.
"""

__all__ = (
    'LoginGuard',
)

from fastapi import HTTPException, status

from config.settings import SECURITY_SETTINGS
from utils.redis import redis_client

PREFIX = 'auth:login_fail'
# Bitta IP dan ko'p foydalanuvchiga urinish (password spraying) uchun kengroq chegara
IP_MULTIPLIER = 4


class LoginGuard:
    def __init__(self, username: str, ip: str):
        # Katta-kichik harf farqi hisoblagichni chetlab o'tishga imkon bermasin
        self.user_key = f'{PREFIX}:user:{username.strip().lower()}:{ip}'
        self.ip_key = f'{PREFIX}:ip:{ip}'

    async def check(self) -> None:
        user_fails, ip_fails = await redis_client.mget(self.user_key, self.ip_key)
        limit = SECURITY_SETTINGS.LOGIN_MAX_ATTEMPTS
        if int(user_fails or 0) >= limit or int(ip_fails or 0) >= limit * IP_MULTIPLIER:
            ttl = max(await redis_client.ttl(self.user_key), await redis_client.ttl(self.ip_key), 1)
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Juda ko'p noto'g'ri urinish. Keyinroq qayta urinib ko'ring",
                headers={'Retry-After': str(ttl)},
            )

    async def fail(self) -> None:
        async with redis_client.pipeline(transaction=True) as pipe:
            for key in (self.user_key, self.ip_key):
                pipe.incr(key)
                pipe.expire(key, SECURITY_SETTINGS.LOGIN_BLOCK_SECONDS)
            await pipe.execute()

    async def success(self) -> None:
        await redis_client.delete(self.user_key)
