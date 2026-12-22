"""
Katakni server to'ldiradigan sozlamalar: `FormRow.cells[<ustun>]` dagi qo'shimcha kalitlar.

Qoidalar faylida (`rules/<forma>/<yil>.json`) `cells` bo'limida yoziladi, `import-rules` ularni `FormRow.cells`
ga qo'yadi. T3 javobida `rows[].cells` orqali frontendga ham boradi.

    "cells": {
      "form_602_2": {
        "10": {"g3": {"prefill": "org.region_code"}, "g2": {"prefill": "org.region_name"}},
        "20": {"g3": {"ref": "regions", "level": "region"}, "g2": {"name_of": "g3"}}
      }
    }

- `prefill: <manba>` - hisobot yaratilganda tashkilot ma'lumotidan yoziladi; katak `readonly` bo'ladi (klient
  yuborgan qiymat e'tiborsiz). Eski tizimda shablon tashkilot `soato` sidan to'ldirardi.
- `ref: "regions"` (+ `level`: region / district) - qiymat SOATO kodi: `GET /references/regions/` dan tanlanadi,
  server ma'lumotnomada borligini tekshiradi.
- `name_of: <ustun>` - shu satrdagi boshqa katak (kod) nomi: server yozadi, klient yubormaydi.
"""

__all__ = (
    'PREFILL_SOURCES',
    'MANAGED_KEYS',
    'CellConfigError',
    'validate_cell_config',
    'prefill_context',
    'prefill_value',
    'region_names',
    'ref_codes',
    'apply_name_of',
)

from typing import Any, Optional

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from apps.references.models import Region

PREFILL_SOURCES = {
    'org.inn': "STIR",
    'org.okpo': "OKPO",
    'org.name': "Tashkilot nomi",
    'org.oked': "OKED",
    'org.soato': "SOATO (to'liq)",
    'org.region_code': "Hudud (viloyat) kodi: soato'ning 4 raqami",
    'org.region_name': "Hudud nomi",
    'org.district_code': "Tuman (shahar) kodi: soato'ning 7 raqami",
    'org.district_name': "Tuman (shahar) nomi",
}
REFS = {'regions'}
REGION_LEVELS = {'country', 'region', 'district', 'mfy'}
# Fayldan boshqariladigan kalitlar: qayta yuklashda avval shular olib tashlanadi
MANAGED_KEYS = frozenset({'prefill', 'ref', 'level', 'name_of'})
ALLOWED_KEYS = MANAGED_KEYS | {'mode', 'value_type'}


class CellConfigError(ValueError):
    pass


def validate_cell_config(where: str, column_keys: set[str], config: dict) -> list[str]:
    """Bitta satr sozlamasi {ustun: {...}}. Xatolar ro'yxati qaytadi."""
    problems = []
    for key, item in config.items():
        place = f"{where} {key}"
        if key not in column_keys:
            problems.append(f"{place}: bo'limda bunday ustun yo'q")
            continue
        if not isinstance(item, dict):
            problems.append(f"{place}: obyekt bo'lishi kerak")
            continue
        unknown = set(item) - ALLOWED_KEYS
        if unknown:
            problems.append(f"{place}: noma'lum kalit {sorted(unknown)}")
        if 'prefill' in item and item['prefill'] not in PREFILL_SOURCES:
            problems.append(f"{place}: noma'lum prefill {item['prefill']!r} (bor: {', '.join(PREFILL_SOURCES)})")
        if 'ref' in item and item['ref'] not in REFS:
            problems.append(f"{place}: noma'lum ref {item['ref']!r}")
        if 'level' in item and item['level'] not in REGION_LEVELS:
            problems.append(f"{place}: noma'lum level {item['level']!r}")
        if 'name_of' in item:
            source = config.get(item['name_of']) or {}
            if item['name_of'] not in column_keys:
                problems.append(f"{place}: name_of ustuni yo'q {item['name_of']!r}")
            elif source.get('ref') not in REFS:
                problems.append(f"{place}: name_of ko'rsatgan ustunda `ref` bo'lishi kerak")
    return problems


async def prefill_context(session: AsyncSession, organization: Any) -> dict[str, Any]:
    """Tashkilot ma'lumotidan prefill manbalari qiymatlari (bo'sh bo'lsa kalit yo'q)."""
    soato = (organization.soato or '').strip()
    region_code = soato[:4] if len(soato) >= 4 else None
    district_code = soato[:7] if len(soato) >= 7 else None
    names = dict((await session.execute(
        sa.select(Region.code, Region.name_uz).where(Region.code.in_([c for c in (region_code, district_code) if c]))
    )).all()) if region_code else {}
    values = {
        'org.inn': organization.inn, 'org.okpo': organization.okpo, 'org.name': organization.name,
        'org.oked': organization.oked, 'org.soato': soato or None,
        'org.region_code': region_code, 'org.region_name': names.get(region_code),
        'org.district_code': district_code, 'org.district_name': names.get(district_code),
    }
    return {key: value for key, value in values.items() if value not in (None, '')}


async def region_names(session: AsyncSession, codes: set[str]) -> dict[str, tuple[str, str]]:
    """{kod: (nomi, level)} - faqat faol hududlar."""
    if not codes:
        return {}
    rows = (await session.execute(
        sa.select(Region.code, Region.name_uz, Region.level)
        .where(Region.code.in_(codes), Region.is_active.is_(True))
    )).all()
    return {code: (name, level) for code, name, level in rows}


def ref_codes(overrides_by_key: dict, values: dict) -> set[str]:
    return {
        str(values[key]) for key, item in overrides_by_key.items()
        if (item or {}).get('ref') == 'regions' and values.get(key) not in (None, '')
    }


def apply_name_of(overrides_by_key: dict, values: dict, names: dict) -> None:
    """`name_of` kataklarini manba kodining nomi bilan to'ldiradi (kod bo'sh yoki noma'lum - katak bo'shaydi)."""
    for key, item in overrides_by_key.items():
        source = (item or {}).get('name_of')
        if not source:
            continue
        code = values.get(source)
        name = names.get(str(code), (None,))[0] if code not in (None, '') else None
        if name:
            values[key] = name
        else:
            values.pop(key, None)


def prefill_value(item: Optional[dict], context: dict) -> Any:
    source = (item or {}).get('prefill')
    return context.get(source) if source else None
