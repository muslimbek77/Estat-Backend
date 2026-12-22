"""Servis sozlamalari — barchasi muhit o'zgaruvchilaridan (.env) o'qiladi."""
import ipaddress
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / '.env')


def _list(name, default=''):
    raw = os.getenv(name, default)
    return [x.strip() for x in raw.replace(';', ',').split(',') if x.strip()]


def _bool(name, default=False):
    return os.getenv(name, str(default)).strip().lower() in ('1', 'true', 'yes', 'on')


def _tokens():
    """API_TOKENS=client1:token1,client2:token2 → {token: client}."""
    out = {}
    for item in _list('API_TOKENS'):
        name, sep, token = item.partition(':')
        if not sep or not name or len(token) < 16:
            raise RuntimeError("API_TOKENS formati: nom:token (token kamida 16 belgi)")
        out[token] = name
    return out


def _networks(name):
    items = _list(name)
    if items == ['*']:
        return None  # hammaga ruxsat (faqat lokal sinov uchun)
    return [ipaddress.ip_network(x, strict=False) for x in items]


@dataclass
class Settings:
    database_url: str = field(default_factory=lambda: os.getenv('DATABASE_URL', ''))
    log_database_url: str = field(default_factory=lambda: os.getenv('LOG_DATABASE_URL', ''))
    log_dir: Path = field(default_factory=lambda: Path(os.getenv('LOG_DIR', str(BASE_DIR / 'logs'))))
    log_retention_days: int = field(default_factory=lambda: int(os.getenv('LOG_RETENTION_DAYS', '400')))
    pii_key: str = field(default_factory=lambda: os.getenv('PII_ENCRYPTION_KEY', ''))
    tokens: dict = field(default_factory=_tokens)
    allowed_ips: list = field(default_factory=lambda: _networks('ALLOWED_IPS'))
    trusted_proxies: list = field(default_factory=lambda: _networks('TRUSTED_PROXIES') or [])
    rate_limit_per_minute: int = field(default_factory=lambda: int(os.getenv('RATE_LIMIT_PER_MINUTE', '600')))
    indicator_limit_per_day: int = field(default_factory=lambda: int(os.getenv('INDICATOR_LIMIT_PER_DAY', '20')))
    redis_url: str = field(default_factory=lambda: os.getenv('REDIS_URL', ''))
    accepted_statuses: list = field(default_factory=lambda: [int(x) for x in _list('ACCEPTED_STATUSES', '2')])
    mapping_file: Path = field(default_factory=lambda: Path(os.getenv('MAPPING_FILE', str(BASE_DIR / 'mapping.json'))))
    statement_timeout_ms: int = field(default_factory=lambda: int(os.getenv('DB_STATEMENT_TIMEOUT_MS', '4000')))
    db_pool_max: int = field(default_factory=lambda: int(os.getenv('DB_POOL_MAX', '20')))
    maintenance: bool = field(default_factory=lambda: _bool('MAINTENANCE'))
    docs_enabled: bool = field(default_factory=lambda: _bool('DOCS_ENABLED'))
    cache_ttl: int = field(default_factory=lambda: int(os.getenv('REFERENCE_CACHE_TTL', '600')))


settings = Settings()
