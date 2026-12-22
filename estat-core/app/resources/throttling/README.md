# Rate limit (Throttle)

Hamma narsa bitta `Throttle` klassida. U FastAPI dependency sifatida endpointga qo'yiladi.
Hisoblagichlar Redis'da saqlanadi (`REDIS_URL`), shuning uchun barcha gunicorn worker va serverlar uchun umumiy.
`REDIS_URL` berilmasa har worker o'z xotirasida sanaydi (faqat dev uchun).

## Ishlatish

```python
from fastapi import Depends
from resources.throttling import Throttle


@router.post('/auth/login/', dependencies=[Depends(Throttle.login())])          # 5/minute, IP bo'yicha
async def login(): ...


@router.get('/reports/', dependencies=[
    Depends(Throttle.per_user('10/second')),     # qisqa portlashga qarshi
    Depends(Throttle.per_user('5000/day')),      # kunlik limit
])
async def reports(): ...


@router.post('/reports/export/', dependencies=[Depends(Throttle.heavy('5/minute', cost=1))])
async def export(): ...


# Butun router uchun: har endpoint alohida sanaladi
router = APIRouter(prefix='/inspector', dependencies=[Depends(Throttle.per_user('300/minute'))])

# Faqat yozish metodlari uchun
router = APIRouter(dependencies=[Depends(Throttle.per_user('60/minute', methods=['POST', 'PUT', 'PATCH', 'DELETE']))])
```

## Rate formati

`"10/second"`, `"100/minute"`, `"5/15m"` (15 daqiqada 5 ta), `"1000/day"`.
Birliklar: `s/sec/second`, `m/min/minute`, `h/hour`, `d/day`.

## Parametrlar

| Parametr | Ma'nosi |
|---|---|
| `key` | `'user'` (token'dagi user, token yo'q bo'lsa IP), `'ip'`, `'global'` (hamma uchun bitta) yoki `funksiya(request, payload) -> str \| None` |
| `scope` | Hisoblagich nomi. Berilmasa har endpoint alohida. Bir xil `scope` li endpointlar bitta limitni bo'lishadi |
| `methods` | Faqat shu metodlar sanaladi |
| `cost` | Bitta so'rov nechta so'rovga teng |
| `fail_open` | Redis ishlamasa: `True` o'tkazadi, `False` 503 qaytaradi. Standart `THROTTLE_FAIL_OPEN` |
| `message` | 429 javobidagi matn |

## Tayyor shablonlar

| Metod | Kalit | Standart |
|---|---|---|
| `Throttle.per_user(rate)` | user | – |
| `Throttle.per_ip(rate)` | IP | – |
| `Throttle.global_limit(rate)` | hamma uchun bitta | – |
| `Throttle.login(rate)` | IP, scope `auth`, Redis ishlamasa yopiq | `5/minute` |
| `Throttle.upload(rate)` | user, scope `upload` | `60/hour` |
| `Throttle.heavy(rate)` | user | `10/minute` |
| `Throttle.by_header(rate, header)` | header qiymati (masalan API kalit) | – |

## O'z kalit funksiyangiz

```python
def by_organization(request, payload):
    return f"org:{request.path_params['org_id']}"

Depends(Throttle('100/hour', key=by_organization))
```

## Yangi shablon qo'shish

`throttle.py` dagi `Throttle` klassiga `@classmethod` qo'shing, yoki xatti-harakatni o'zgartirish uchun
meros olib `get_identity`, `get_scope`, `throttled` metodlarini qayta yozing.

## Javob

- Limit oshsa `429` va `Retry-After` (soniya) header.
- Muvaffaqiyatli javobda `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset`.
- `THROTTLE_ENABLED=0` hamma limitlarni o'chiradi (masalan testlarda).

IP manzil `request.client.host` dan olinadi. Nginx orqasida to'g'ri IP kelishi uchun `FORWARDED_ALLOW_IPS`
ga nginx manzili yozilgan bo'lishi kerak, aks holda hamma foydalanuvchi bitta IP bo'lib ko'rinadi.
