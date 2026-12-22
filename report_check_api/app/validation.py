"""So'rov tanasini tekshirish (TY 7.2–7.4) va solishtirish (TY 7.5)."""
import operator
import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

CODE_LEVELS = 7
TWO_PLACES = Decimal('0.01')

# TY 7.4: condition → (operator, value kerakmi)
CONDITIONS = {
    'katta': (operator.gt, True),
    'katta yoki teng': (operator.ge, True),
    'teng': (operator.eq, True),
    'teng emas': (operator.ne, True),
    'kichik': (operator.lt, True),
    'kichik yoki teng': (operator.le, True),
    'katta nol': (operator.gt, False),
}

# TY 7.3: 01–12 oy, 21–24 chorak, 31–32 yarim yillik, 41 yillik
PERIODS = frozenset(['{:02d}'.format(i) for i in range(1, 13)] + ['21', '22', '23', '24', '31', '32', '41'])

_CODE_RE =re.compile(r'^[0-9A-Za-z._\-]+$')
_NUMBER_RE = re.compile(r'^[+-]?\d{1,16}([.,]\d+)?$')


class BadRequest(Exception):
    def __init__(self, message):
        super().__init__(message)
        self.message = message


@dataclass(frozen=True)
class CheckRequest:
    inn: str
    form_id: str
    yil: int
    period: str
    section: str
    codes: tuple  # (code_1, code_2, …) — faqat to'ldirilganlari
    column: str
    value: Decimal
    condition: str


def _code(body, name, max_len, required):
    raw = body.get(name)
    if raw is None or raw == '':
        if required:
            raise BadRequest('{} maydoni majburiy'.format(name))
        return None
    if isinstance(raw, bool) or not isinstance(raw, (str, int)):
        raise BadRequest('{} maydoni qator (string) bo\'lishi kerak'.format(name))
    value = str(raw).strip()
    if not value or len(value) > max_len or not _CODE_RE.match(value):
        raise BadRequest('{} maydoni notogri qiymatga ega'.format(name))
    return value


def to_decimal(raw):
    """Hisobot katagi yoki so'rovdagi qiymatni Decimal ga o'tkazadi. Bo'sh/None → 0. Son bo'lmasa — None."""
    if raw is None:
        return Decimal(0)
    if isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        raw = repr(raw) if isinstance(raw, float) else str(raw)
    text = str(raw).strip().replace('\xa0', '').replace(' ', '')
    if text == '':
        return Decimal(0)
    if not _NUMBER_RE.match(text):
        return None
    try:
        return Decimal(text.replace(',', '.')).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    except InvalidOperation:
        return None


def parse_request(body):
    if not isinstance(body, dict):
        raise BadRequest('So\'rov tanasi JSON obyekt bo\'lishi kerak')

    inn = _code(body, 'inn', 9, True)
    if not re.fullmatch(r'\d{9}', inn):
        raise BadRequest('inn maydoni 9 xonali raqam bo\'lishi kerak')

    form_id = _code(body, 'form_id', 20, True)

    yil = body.get('yil')
    if isinstance(yil, str) and yil.strip().isdigit():
        yil = int(yil.strip())
    if isinstance(yil, bool) or not isinstance(yil, int) or not 2000 <= yil <= 2100:
        raise BadRequest('yil maydoni notogri qiymatga ega')

    period = _code(body, 'period', 2, True)
    if period not in PERIODS:
        raise BadRequest('period maydoni notogri qiymatga ega')
    section = _code(body, 'section', 20, True)

    codes = []
    gap = None
    for level in range(1, CODE_LEVELS + 1):
        name = 'code_{}'.format(level)
        value = _code(body, name, 20, level == 1)
        if value is None:
            gap = gap or name
            continue
        if gap:
            raise BadRequest('{} to\'ldirilgan, lekin {} bo\'sh'.format(name, gap))
        codes.append(value)

    column = _code(body, 'column', 10, True)

    raw_condition = body.get('condition')
    if not isinstance(raw_condition, str):
        raise BadRequest('condition maydoni majburiy')
    condition = ' '.join(raw_condition.lower().split())
    if condition not in CONDITIONS:
        raise BadRequest('condition maydoni notogri qiymatga ega')

    _, needs_value = CONDITIONS[condition]
    if needs_value:
        raw_value = body.get('value')
        if raw_value is None or raw_value == '':
            raise BadRequest('value maydoni majburiy')
        value = to_decimal(raw_value)
        if value is None:
            raise BadRequest('value maydoni notogri qiymatga ega')
    else:
        value = Decimal(0)

    return CheckRequest(inn=inn, form_id=form_id, yil=yil, period=period, section=section,
                        codes=tuple(codes), column=column, value=value, condition=condition)


def compare(cell_value, condition, value):
    op, _ = CONDITIONS[condition]
    return op(cell_value, value)
