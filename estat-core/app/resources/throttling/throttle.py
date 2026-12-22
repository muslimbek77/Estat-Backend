__all__ = (
    'Throttle',
)

import hashlib
import logging
import math
import re
from typing import Callable, Iterable, Optional, Union

from fastapi import HTTPException, Request, Response, status

from config.settings import APP_SETTINGS
from estat_common.jwt import AccessPayload as Payload
from estat_common.security import payload_or_none
from .backends import ThrottleBackend, get_backend

logger = logging.getLogger(__name__)

KeyFunc = Callable[[Request, Optional[Payload]], Optional[str]]

UNITS = {
    's': 1, 'sec': 1, 'second': 1, 'seconds': 1,
    'm': 60, 'min': 60, 'minute': 60, 'minutes': 60,
    'h': 3600, 'hour': 3600, 'hours': 3600,
    'd': 86400, 'day': 86400, 'days': 86400,
}
RATE_PATTERN = re.compile(r'^\s*(\d+)\s*/\s*(\d*)\s*([a-z]+)\s*$')


class Throttle:
    """
    Endpoint uchun rate limit (FastAPI dependency). Bir endpointga bir nechtasini qo'yish mumkin.

        @router.post('/login/', dependencies=[Depends(Throttle.login())])
        @router.get('/reports/', dependencies=[
            Depends(Throttle.per_user('10/second')),      # qisqa portlash
            Depends(Throttle.per_user('2000/day')),       # kunlik limit
        ])

    rate:   "10/second", "100/minute", "5/15m", "1000/day"
    key:    'user' - token'dagi user (token yo'q bo'lsa IP), 'ip', 'global' - hamma uchun bitta,
            yoki funksiya (request, payload) -> str | None (None qaytsa limit qo'llanmaydi)
    scope:  hisoblagich nomi. Berilmasa endpoint (METHOD + yo'l) bo'yicha alohida sanaladi;
            bir xil scope berilgan endpointlar bitta limitni bo'lishadi
    methods: faqat shu HTTP metodlar sanaladi (router darajasida qo'yilganda qulay)
    cost:   bitta so'rov necha so'rovga teng (og'ir endpointlar uchun)
    """

    def __init__(
            self,
            rate: str,
            *,
            key: Union[str, KeyFunc] = 'user',
            scope: Optional[str] = None,
            methods: Optional[Iterable[str]] = None,
            cost: int = 1,
            fail_open: Optional[bool] = None,
            message: str = "So'rovlar soni chegaradan oshdi. Birozdan keyin qayta urinib ko'ring",
    ):
        self.rate = rate
        self.limit, self.window = self.parse_rate(rate)
        if isinstance(key, str) and key not in ('user', 'ip', 'global'):
            raise ValueError(f"Noma'lum key: {key!r} (user, ip, global yoki funksiya)")
        if cost < 1 or cost > self.limit:
            raise ValueError(f"cost 1 va {self.limit} oralig'ida bo'lishi kerak")
        self.key = key
        self.scope = scope
        self.methods = {m.upper() for m in methods} if methods else None
        self.cost = cost
        self.fail_open = APP_SETTINGS.THROTTLE_FAIL_OPEN if fail_open is None else fail_open
        self.message = message

    # ---------------- Tayyor shablonlar ----------------

    @classmethod
    def per_user(cls, rate: str, **kwargs) -> 'Throttle':
        """Har foydalanuvchiga alohida (token yo'q bo'lsa IP bo'yicha)."""
        return cls(rate, key='user', **kwargs)

    @classmethod
    def per_ip(cls, rate: str, **kwargs) -> 'Throttle':
        """Har IP manzilga alohida."""
        return cls(rate, key='ip', **kwargs)

    @classmethod
    def global_limit(cls, rate: str, **kwargs) -> 'Throttle':
        """Hamma foydalanuvchilar uchun bitta umumiy limit (tashqi servisni himoyalash uchun)."""
        return cls(rate, key='global', **kwargs)

    @classmethod
    def login(cls, rate: str = '5/minute', **kwargs) -> 'Throttle':
        """Login, parol tiklash, OTP: parol tanlashga qarshi. Redis ishlamasa ham o'tkazmaydi."""
        kwargs.setdefault('scope', 'auth')
        kwargs.setdefault('fail_open', False)
        kwargs.setdefault('message', "Juda ko'p urinish. Bir necha daqiqadan keyin qayta urinib ko'ring")
        return cls(rate, key='ip', **kwargs)

    @classmethod
    def upload(cls, rate: str = '60/hour', **kwargs) -> 'Throttle':
        """Fayl yuklash."""
        kwargs.setdefault('scope', 'upload')
        return cls(rate, key='user', **kwargs)

    @classmethod
    def heavy(cls, rate: str = '10/minute', **kwargs) -> 'Throttle':
        """Og'ir so'rovlar: eksport, hisobot generatsiyasi, katta qidiruv."""
        return cls(rate, key='user', **kwargs)

    @classmethod
    def by_header(cls, rate: str, header: str, **kwargs) -> 'Throttle':
        """Header qiymati bo'yicha (masalan tashqi servis API kaliti). Header yo'q bo'lsa IP bo'yicha."""

        def key_func(request: Request, payload: Optional[Payload]) -> Optional[str]:
            value = request.headers.get(header)
            if not value:
                return f'ip:{cls.get_client_ip(request)}'
            return 'h:' + hashlib.sha256(value.encode()).hexdigest()[:32]

        return cls(rate, key=key_func, **kwargs)

    # ---------------- Yordamchi metodlar ----------------

    @staticmethod
    def parse_rate(rate: str) -> tuple[int, int]:
        match = RATE_PATTERN.match(rate.lower())
        if not match or match.group(3) not in UNITS:
            raise ValueError(f"Noto'g'ri rate: {rate!r}. Misol: '10/second', '100/minute', '5/15m', '1000/day'")
        limit = int(match.group(1))
        window = int(match.group(2) or 1) * UNITS[match.group(3)]
        if limit < 1:
            raise ValueError(f"Limit 1 dan kichik bo'lmasligi kerak: {rate!r}")
        return limit, window

    @staticmethod
    def get_client_ip(request: Request) -> str:
        # X-Forwarded-For ni o'zimiz o'qimaymiz: uni gunicorn/uvicorn faqat ishonchli proxy'dan
        # (FORWARDED_ALLOW_IPS) qabul qilib request.client ga yozadi, aks holda IP ni soxtalashtirish mumkin
        return request.client.host if request.client else 'unknown'

    def get_identity(self, request: Request, payload: Optional[Payload]) -> Optional[str]:
        if callable(self.key):
            return self.key(request, payload)
        if self.key == 'global':
            return 'all'
        if self.key == 'user' and payload is not None:
            return f'user:{payload.user_id}'
        return f'ip:{self.get_client_ip(request)}'

    def get_scope(self, request: Request) -> str:
        if self.scope:
            return self.scope
        route = request.scope.get('route')
        path = getattr(route, 'path', None) or request.url.path
        return f'{request.method}:{path}'

    def get_cache_key(self, scope: str, identity: str) -> str:
        return f'throttle:{scope}:{self.rate}:{identity}'

    def should_skip(self, request: Request) -> bool:
        if not APP_SETTINGS.THROTTLE_ENABLED:
            return True
        return self.methods is not None and request.method not in self.methods

    @staticmethod
    def get_backend() -> ThrottleBackend:
        return get_backend()

    async def hit(self, key: str) -> tuple[bool, int, float]:
        return await self.get_backend().hit(key, self.limit, self.window, self.cost)

    def set_headers(self, response: Response, count: int, reset: float) -> None:
        # Bir nechta throttle bo'lsa eng qattig'i (eng kam qolgani) ko'rsatiladi
        remaining = max(self.limit - count, 0)
        previous = response.headers.get('X-RateLimit-Remaining')
        if previous is not None and int(previous) <= remaining:
            return
        response.headers['X-RateLimit-Limit'] = str(self.limit)
        response.headers['X-RateLimit-Remaining'] = str(remaining)
        response.headers['X-RateLimit-Reset'] = str(math.ceil(reset))

    def throttled(self, retry_after: float) -> HTTPException:
        seconds = max(math.ceil(retry_after), 1)
        return HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=self.message,
            headers={
                'Retry-After': str(seconds),
                'X-RateLimit-Limit': str(self.limit),
                'X-RateLimit-Remaining': '0',
            },
        )

    def unavailable(self) -> HTTPException:
        return HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                             detail="Xizmat vaqtincha ishlamayapti", headers={'Retry-After': '5'})

    # ---------------- FastAPI dependency ----------------

    async def __call__(self, request: Request, response: Response, payload: payload_or_none) -> None:
        if self.should_skip(request):
            return
        identity = self.get_identity(request, payload)
        if identity is None:
            return

        try:
            allowed, count, reset = await self.hit(self.get_cache_key(self.get_scope(request), identity))
        except Exception as e:
            logger.error("Rate limit tekshirilmadi (%s): %s", self.rate, e)
            if self.fail_open:
                return
            raise self.unavailable()

        if not allowed:
            raise self.throttled(reset)
        self.set_headers(response, count, reset)

    def __repr__(self):
        return f'Throttle({self.rate!r}, key={self.key!r}, scope={self.scope!r})'
