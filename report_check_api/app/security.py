"""IP white list (403), avtorizatsiya (401) va so'rovlar cheklovi (429) — TY 5-bo'lim."""
import base64
import binascii
import hashlib
import hmac
import ipaddress
import threading
import time


def client_ip(remote, forwarded_for, trusted_proxies):
    """Haqiqiy mijoz IP si. X-Forwarded-For faqat ishonchli proksidan (nginx) kelganda hisobga olinadi."""
    try:
        ip = ipaddress.ip_address(remote)
    except ValueError:
        return None
    if forwarded_for and any(ip in net for net in trusted_proxies):
        # o'ngdan chapga: birinchi ishonchsiz manzil — mijoz
        for part in reversed([p.strip() for p in forwarded_for.split(',') if p.strip()]):
            try:
                ip = ipaddress.ip_address(part)
            except ValueError:
                return None
            if not any(ip in net for net in trusted_proxies):
                break
    return ip


def ip_allowed(ip, allowed):
    if allowed is None:  # ALLOWED_IPS=*
        return True
    return ip is not None and any(ip in net for net in allowed)


def authenticate(authorization, api_key, tokens):
    """Bearer <token>, Basic base64(nom:token) yoki X-API-Key. Mijoz nomini qaytaradi yoki None."""
    token = None
    name = None
    if authorization:
        scheme, _, cred = authorization.strip().partition(' ')
        scheme = scheme.lower()
        if scheme == 'bearer':
            token = cred.strip()
        elif scheme == 'basic':
            try:
                name, _, token = base64.b64decode(cred.strip(), validate=True).decode('utf-8').partition(':')
            except (binascii.Error, UnicodeDecodeError):
                return None
    elif api_key:
        token = api_key.strip()
    if not token:
        return None
    for known, client in tokens.items():
        if hmac.compare_digest(token.encode(), known.encode()):
            if name is not None and not hmac.compare_digest(name.encode(), client.encode()):
                return None
            return client
    return None


def indicator_key(client, req):
    """Bitta ko'rsatkich (value va condition dan tashqari) — qiymatni ikkiga bo'lib topishga qarshi cheklov uchun."""
    raw = '|'.join([client, req.inn, req.form_id, str(req.yil), req.period, req.section, req.column] + list(req.codes))
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()


class MemoryLimiter:
    """Bitta jarayon ichidagi qat'iy oynali hisoblagich. Bir nechta worker bo'lsa — REDIS_URL bering."""

    def __init__(self):
        self._data = {}
        self._lock = threading.Lock()
        self._last_cleanup = time.monotonic()

    def hit(self, key, window_seconds):
        now = time.time()
        bucket = int(now // window_seconds)
        with self._lock:
            if time.monotonic() - self._last_cleanup > 60:
                self._data = {k: v for k, v in self._data.items() if v[2] > now}
                self._last_cleanup = time.monotonic()
            old_bucket, count, _ = self._data.get(key, (None, 0, 0))
            count = count + 1 if old_bucket == bucket else 1
            self._data[key] = (bucket, count, (bucket + 1) * window_seconds)
            return count


class RedisLimiter:
    def __init__(self, url):
        import redis
        self.redis = redis.Redis.from_url(url, socket_timeout=0.5, socket_connect_timeout=0.5)

    def hit(self, key, window_seconds):
        bucket = int(time.time() // window_seconds)
        name = 'rc:{}:{}'.format(key, bucket)
        pipe = self.redis.pipeline()
        pipe.incr(name)
        pipe.expire(name, window_seconds + 5)
        return pipe.execute()[0]


def make_limiter(redis_url):
    return RedisLimiter(redis_url) if redis_url else MemoryLimiter()
