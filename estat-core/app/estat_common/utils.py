__all__ = (
    'utcnow',
    'now',
)

from datetime import datetime, timezone
from zoneinfo import ZoneInfo


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def now(tz: str = 'Asia/Tashkent') -> datetime:
    return datetime.now(ZoneInfo(tz))
