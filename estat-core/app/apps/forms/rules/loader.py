"""
Qoidalar faylini (rules/<forma>/<yil>.json) bazaga yuklash: `python cli.py import-rules --file rules/602/2025.json`.

Qoidalar repoda JSON fayl sifatida saqlanadi: o'zgarishlar git'da ko'rinadi, review qilinadi, test to'plami bilan
tekshiriladi. Yuklash versiyaning barcha qoidalarini almashtiradi (fayl - yagona manba).

Fayl ko'rinishi:
    {
      "form": "602", "year": 2025, "rules_status": "partial",
      "sources": {"fx4": {"form": "622", "section": "form_622_4", "year": 0, "period": {"type": "quarter", "number": 4}}},
      "rules": [
        {"section": "form_602_3", "no": "1.1", "kind": "check", "severity": "error",
         "spec": {"left": {"r": 102, "c": "g2"}, "op": ">=", "right": {"r": 103, "c": "g2"}, "msg": {"uz": "...", "ru": "..."}},
         "note": "logic_602_3.js greaterOrEqualByRows(102, 103)"}
      ]
    }
`section: null` - yakuniy qoida (faqat yuborishda).

Admin panel ham xuddi shu faylni yuklaydi (`POST /forms/rules/import/`, `load_rules_data`) va joriy qoidalarni
shu ko'rinishda qaytarib oladi (`dump_rules`): fayl -> baza -> fayl o'zgarmaydi (faqat `about`, `*_note` kabi
izoh maydonlari bazada saqlanmaydi).
"""

__all__ = (
    'RulesFileError',
    'dump_rules',
    'load_rules_data',
    'load_rules_file',
)

import json
from pathlib import Path
from typing import Optional

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from apps.forms.cells import MANAGED_KEYS, validate_cell_config
from apps.forms.constants import RuleKind, RuleSeverity, RulesStatus
from apps.forms.models import Form, FormRow, FormRule, FormSection, FormVersion
from . import engine


class RulesFileError(ValueError):
    pass


_KINDS = {kind.value for kind in RuleKind}
_SEVERITIES = {item.value for item in RuleSeverity}
_STATUSES = {item.value for item in RulesStatus}


def _dry_run(spec: dict, kind: str) -> None:
    """Spec'ni bo'sh ma'lumotda bir marta bajaradi: noma'lum operator, noto'g'ri ustun va h.k. yuklashda ushlanadi."""
    ctx = engine.Context(resolve=lambda name, section: engine.Source(rows=[], cols=['g2']), section='x')
    if kind in ('check', 'required'):
        engine.run_check(spec, ctx)
    elif kind == 'calc':
        engine.run_calc(spec, ctx)
    elif kind == 'lock':
        engine.locked_cells(spec, ctx)
    elif kind == 'unique':
        engine.run_unique(spec, ctx)
    elif kind == 'oneOf':
        engine.run_one_of(spec, ctx)
    elif kind == 'sanitize':
        engine.sanitize_violations(spec, ctx)


async def _cell_config(session: AsyncSession, version_id: int, cells: dict) -> tuple[list, list[str]]:
    """Fayldagi `cells` bo'limi: [(FormRow, {ustun: sozlama})] va xatolar."""
    if not cells:
        return [], []
    sections = {
        section.code: section for section in (await session.scalars(
            sa.select(FormSection).where(FormSection.form_version_id == version_id)
            .options(selectinload(FormSection.rows), selectinload(FormSection.columns))
        )).all()
    }
    result, problems = [], []
    for section_code, rows in cells.items():
        section = sections.get(section_code)
        if section is None:
            problems.append(f"cells.{section_code}: bo'lim topilmadi")
            continue
        by_code = {row.code: row for row in section.rows}
        column_keys = {column.key for column in section.columns}
        for row_code, config in (rows or {}).items():
            row = by_code.get(str(row_code))
            if row is None:
                problems.append(f"cells.{section_code}.{row_code}: satr topilmadi")
                continue
            found = validate_cell_config(f"cells.{section_code}.{row_code}", column_keys, config or {})
            problems += found
            if not found:
                result.append((row, config))
    return result, problems


async def _apply_cell_config(session: AsyncSession, version_id: int, cell_rows: list) -> None:
    """Fayl - yagona manba: avval versiyadagi barcha boshqariladigan kalitlar olib tashlanadi, keyin yoziladi."""
    rows = (await session.scalars(
        sa.select(FormRow).join(FormSection, FormSection.id == FormRow.section_id)
        .where(FormSection.form_version_id == version_id)
    )).all()
    configured = {row.id: config for row, config in cell_rows}
    for row in rows:
        cells = {key: {k: v for k, v in (item or {}).items() if k not in MANAGED_KEYS}
                 for key, item in (row.cells or {}).items()}
        for key, item in (configured.get(row.id) or {}).items():
            cells[key] = {**cells.get(key, {}), **item}
            if 'prefill' in item:
                cells[key]['mode'] = 'readonly'
        cells = {key: item for key, item in cells.items() if item}
        if cells != (row.cells or {}):
            row.cells = cells


async def load_rules_file(session: AsyncSession, path: Path, *, dry_run: bool = False) -> dict:
    return await load_rules_data(session, json.loads(path.read_text(encoding='utf-8-sig')), dry_run=dry_run)


async def load_rules_data(session: AsyncSession, data: dict, *, dry_run: bool = False) -> dict:
    """Qoidalar fayli (obyekt). Xato bo'lsa - RulesFileError (barcha muammolar, har biri alohida qatorda)."""
    if not isinstance(data, dict):
        raise RulesFileError("Fayl JSON obyekt bo'lishi kerak: {\"form\": ..., \"year\": ..., \"rules\": [...]}")
    if not isinstance(data.get('rules', []), list):
        raise RulesFileError("rules ro'yxat bo'lishi kerak")
    if not isinstance(data.get('sources') or {}, dict) or not isinstance(data.get('cells') or {}, dict):
        raise RulesFileError("sources va cells obyekt bo'lishi kerak")
    try:
        year = int(data.get('year'))
    except (TypeError, ValueError):
        raise RulesFileError(f"year noto'g'ri: {data.get('year')!r}") from None
    form = await session.scalar(sa.select(Form).where(Form.code == str(data.get('form'))))
    if form is None:
        raise RulesFileError(f"forma topilmadi: {data.get('form')!r}")
    version = await session.scalar(
        sa.select(FormVersion).where(FormVersion.form_id == form.id, FormVersion.year == year)
    )
    if version is None:
        raise RulesFileError(f"{form.code} formasining {year} versiyasi yo'q (avval import-forms)")
    status = data.get('rules_status', RulesStatus.PARTIAL.value)
    if status not in _STATUSES:
        raise RulesFileError(f"rules_status noto'g'ri: {status!r}")
    sections = dict((await session.execute(
        sa.select(FormSection.code, FormSection.id).where(FormSection.form_version_id == version.id)
    )).all())

    problems, rules = [], []
    for index, item in enumerate(data.get('rules') or []):
        if not isinstance(item, dict):
            problems.append(f"rules[{index}]: obyekt bo'lishi kerak")
            continue
        where = f"rules[{index}]" + (f" ({item.get('no')})" if item.get('no') else '')
        kind, severity = item.get('kind'), item.get('severity', RuleSeverity.ERROR.value)
        section_code: Optional[str] = item.get('section')
        if kind not in _KINDS:
            problems.append(f"{where}: noma'lum kind {kind!r}")
            continue
        if severity not in _SEVERITIES:
            problems.append(f"{where}: noma'lum severity {severity!r}")
            continue
        if section_code is not None and section_code not in sections:
            problems.append(f"{where}: bo'lim topilmadi {section_code!r}")
            continue
        if not isinstance(item.get('spec'), dict):
            problems.append(f"{where}: spec obyekt bo'lishi kerak")
            continue
        try:
            _dry_run(item['spec'], kind)
        except (engine.RuleConfigError, KeyError, TypeError, ValueError) as exc:
            problems.append(f"{where}: spec xato: {exc}")
            continue
        rules.append(FormRule(
            form_version_id=version.id, section_id=sections.get(section_code) if section_code else None,
            order=index, no=item.get('no'), kind=kind, severity=severity,
            needs_comment=bool(item.get('needs_comment')), spec=item['spec'], is_active=item.get('is_active', True),
            note=item.get('note'),
        ))
    cell_rows, cell_problems = await _cell_config(session, version.id, data.get('cells') or {})
    problems += cell_problems
    if problems:
        raise RulesFileError('\n'.join(problems))

    summary = {
        'form': form.code, 'year': version.year, 'version_id': version.id, 'rules': len(rules),
        'by_kind': {kind: sum(1 for rule in rules if rule.kind == kind) for kind in sorted({r.kind for r in rules})},
        'rules_status': status, 'sources': sorted((data.get('sources') or {}).keys()),
        'cells': sum(len(config) for _row, config in cell_rows),
    }
    if dry_run:
        return summary
    await _apply_cell_config(session, version.id, cell_rows)
    await session.execute(sa.delete(FormRule).where(FormRule.form_version_id == version.id))
    session.add_all(rules)
    version.rules_status = status
    version.rule_sources = data.get('sources') or {}
    await session.flush()
    return summary


async def dump_rules(session: AsyncSession, version: FormVersion) -> dict:
    """Versiyaning joriy qoidalari qoidalar fayli ko'rinishida (load_rules_data bilan qayta yuklasa bo'ladi)."""
    sections = (await session.scalars(
        sa.select(FormSection).where(FormSection.form_version_id == version.id)
        .options(selectinload(FormSection.rows)).order_by(FormSection.order)
    )).all()
    codes = {section.id: section.code for section in sections}
    rules = (await session.scalars(
        sa.select(FormRule).where(FormRule.form_version_id == version.id).order_by(FormRule.order, FormRule.id)
    )).all()
    items = []
    for rule in rules:
        item = {'section': codes.get(rule.section_id) if rule.section_id else None, 'no': rule.no, 'kind': rule.kind}
        if rule.kind in ('check', 'required', 'unique', 'oneOf'):
            item['severity'] = rule.severity
        if rule.needs_comment:
            item['needs_comment'] = True
        if not rule.is_active:
            item['is_active'] = False
        item['spec'] = rule.spec
        if rule.note:
            item['note'] = rule.note
        items.append(item)
    cells: dict = {}
    for section in sections:
        for row in section.rows:
            managed = {key: {k: v for k, v in (cfg or {}).items() if k in MANAGED_KEYS}
                       for key, cfg in (row.cells or {}).items()}
            managed = {key: cfg for key, cfg in managed.items() if cfg}
            if managed:
                cells.setdefault(section.code, {})[row.code] = managed
    form = await session.get(Form, version.form_id)
    data = {'form': form.code, 'year': version.year, 'rules_status': version.rules_status,
            'sources': version.rule_sources or {}}
    if cells:
        data['cells'] = cells
    data['rules'] = items
    return data
