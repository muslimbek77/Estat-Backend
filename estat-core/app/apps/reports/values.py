"""
Katak qiymatini ustun ta'rifi bo'yicha tekshirish va tiplangan JSON qiymatga keltirish.

`ReportRow.values` da qiymat har doim tiplangan (ARCHITECTURE.md 6-bo'lim):
    number -> JSON number, code / text -> string, bool -> true/false, date -> 'YYYY-MM-DD'.
Bo'sh qiymat (None, "") saqlanmaydi: kalit umuman bo'lmaydi.
"""

__all__ = (
    'CellError',
    'EMPTY',
    'coerce_value',
    'column_mode',
)

import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, Optional

from apps.forms.constants import ValueType


class CellError(ValueError):
    pass


EMPTY = object()
TEXT_MAX = 2000
CODE_MAX = 255
NUMBER_MAX_ABS = Decimal('1e15')
_NUMBER_TEXT = re.compile(r'^[+-]?\d+(?:[.,]\d+)?$')


def column_mode(column: Any, overrides: Optional[dict]) -> str:
    """Katakning yakuniy rejimi: ustun ta'rifi + satrdagi farq (`FormRow.cells`)."""
    return (overrides or {}).get('mode') or column.mode


def _number(value: Any, precision: Optional[int]) -> int | float:
    if isinstance(value, bool):
        raise CellError("son kutilgan")
    if isinstance(value, (int, float)):
        number = Decimal(str(value))
    elif isinstance(value, str):
        text = value.replace('\xa0', '').replace(' ', '')
        if not _NUMBER_TEXT.match(text):
            raise CellError("son kutilgan")
        number = Decimal(text.replace(',', '.'))
    else:
        raise CellError("son kutilgan")
    try:
        if not number.is_finite() or abs(number) >= NUMBER_MAX_ABS:
            raise CellError("son juda katta")
    except InvalidOperation:
        raise CellError("son kutilgan")
    if precision is not None:
        exponent = number.normalize().as_tuple().exponent
        decimals = -exponent if isinstance(exponent, int) and exponent < 0 else 0
        if decimals > precision:
            raise CellError(f"verguldan keyin ko'pi bilan {precision} ta raqam" if precision else "butun son kutilgan")
    if number == number.to_integral_value():
        return int(number)
    return float(number)


def _bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if value in (1, '1', 'true', 'True'):
        return True
    if value in (0, '0', 'false', 'False'):
        return False
    raise CellError("ha/yo'q (true/false) kutilgan")


def _date(value: Any) -> str:
    if not isinstance(value, str):
        raise CellError("sana YYYY-MM-DD ko'rinishida kutilgan")
    try:
        return date.fromisoformat(value.strip()).isoformat()
    except ValueError:
        raise CellError("sana YYYY-MM-DD ko'rinishida kutilgan")


def coerce_value(value: Any, value_type: str, precision: Optional[int] = None) -> Any:
    """Qiymatni turga keltiradi. Bo'sh bo'lsa `EMPTY`. Noto'g'ri bo'lsa `CellError`."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return EMPTY
    if value_type == ValueType.NUMBER.value:
        return _number(value, precision)
    if value_type == ValueType.BOOL.value:
        return _bool(value)
    if value_type == ValueType.DATE.value:
        return _date(value)
    if isinstance(value, (dict, list)):
        raise CellError("matn kutilgan")
    text = str(value).strip() if not isinstance(value, bool) else ('1' if value else '0')
    if value_type == ValueType.CODE.value:
        if len(text) > CODE_MAX:
            raise CellError("kod juda uzun")
        return text
    if len(text) > TEXT_MAX:
        raise CellError(f"matn {TEXT_MAX} belgidan oshmasligi kerak")
    return text
