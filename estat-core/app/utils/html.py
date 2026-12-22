"""
Forma matnlaridagi HTML ni tozalash. Ruxsat etilgan teglar (ARCHITECTURE.md 8-bo'lim): b, i, u, sup, sub, br.
Qolgan teglar olib tashlanadi (ichidagi matn qoladi), ruxsat etilganlardan esa atributlar olib tashlanadi
(`<b onclick=...>` -> `<b>`). Frontend matnni `v-html` bilan chiqarsa ham XSS bo'lmasligi uchun.
"""

__all__ = (
    'ALLOWED_TAGS',
    'clean_html',
)

import re
from typing import Optional

ALLOWED_TAGS = frozenset({'b', 'i', 'u', 'sup', 'sub', 'br'})

_TAG = re.compile(r'<\s*(/?)\s*([a-zA-Z][a-zA-Z0-9]*)[^>]*>')
_COMMENT = re.compile(r'<!--.*?-->', re.DOTALL)


def _replace(match: re.Match) -> str:
    closing, tag = match.group(1), match.group(2).lower()
    if tag not in ALLOWED_TAGS:
        return ''
    if tag == 'br':
        return '<br>'
    return f'<{closing}{tag}>'


def clean_html(value: Optional[str]) -> Optional[str]:
    if not value or '<' not in value:
        return value
    previous = None
    # Ichma-ich yozilgan teglar (`<scr<b>ipt>`) olib tashlangach yangi teg paydo bo'lmasligi uchun takrorlanadi
    while previous != value:
        previous = value
        value = _TAG.sub(_replace, _COMMENT.sub('', value))
    return value
