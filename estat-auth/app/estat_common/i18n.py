"""
Ko'p tilli maydonlar: `<maydon>_uz`, `_cyr`, `_ru`, `_kr`, `_en`.

- uz  - o'zbek (lotin), asosiy til: har doim to'ldiriladi, boshqa til bo'sh bo'lsa shu ko'rsatiladi
- cyr - o'zbek (kirill)
- ru  - rus
- kr  - qoraqalpoq
- en  - ingliz
"""
__all__ = (
    'LANGUAGES',
    'DEFAULT_LANGUAGE',
    'localized',
)

from typing import Any, Optional

LANGUAGES: tuple[str, ...] = ('uz', 'cyr', 'ru', 'kr', 'en')
DEFAULT_LANGUAGE = 'uz'


def localized(obj: Any, field: str, lang: Optional[str] = DEFAULT_LANGUAGE) -> Optional[str]:
    """`obj.<field>_<lang>`; noma'lum til yoki bo'sh qiymat bo'lsa - `obj.<field>_uz`."""
    if lang in LANGUAGES and lang != DEFAULT_LANGUAGE:
        value = getattr(obj, f'{field}_{lang}', None)
        if value:
            return value
    return getattr(obj, f'{field}_{DEFAULT_LANGUAGE}', None)
