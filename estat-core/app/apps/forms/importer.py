"""
Eski forma JSON'larini bazaga yozish (`python cli.py import-forms ...`). Tahlil `legacy_import.py` da.

Bir chaqiruv = bitta forma, bitta versiya (yil):
- `Form` kod bo'yicha olinadi; yo'q bo'lsa meta'dagi nom, soha va davr bilan yaratiladi.
- `FormVersion (form, year)`: yo'q bo'lsa yaratiladi; bor bo'lsa uning bo'limlari o'chirilib qaytadan yoziladi.
  Hisobotlar bog'langan versiyaga tegilmaydi; `published` versiya faqat `replace=True` bilan qayta yoziladi.
- Klassifikator guruhi (`group_name`) bazada bo'lmasa, bo'sh guruh yaratiladi: kodlari keyin eski bazadan
  yuklanadi. Forma ichida berilgan kodlar (`extra.codes`) bo'sh guruhga yoziladi.
"""

__all__ = (
    'ImportOptions',
    'ImportResult',
    'FormImportError',
    'describe',
    'import_form_version',
)

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from utils.utility import utcnow
from apps.references.models import Code, CodeGroup, Period, Sphere
from apps.reports.models import Report
from .constants import FormVersionStatus
from .legacy_import import ParsedSection, load_section_file, parse_section, section_files
from .models import Form, FormColumn, FormRow, FormSection, FormVersion


@dataclass
class ImportOptions:
    forms_root: Path
    code: str
    year: int
    meta: dict = field(default_factory=dict)
    publish: bool = False
    replace: bool = False
    dry_run: bool = False


@dataclass
class ImportResult:
    form_id: Optional[int] = None
    version_id: Optional[int] = None
    source_dir: str = ''
    sections: int = 0
    rows: int = 0
    columns: int = 0
    created_code_groups: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


class FormImportError(Exception):
    """Import to'xtatildi (sabab foydalanuvchiga ko'rsatiladi)."""


def _cut(value: Optional[str], limit: int) -> Optional[str]:
    if value is None:
        return None
    return value if len(value) <= limit else value[:limit - 1] + '…'


def parse_files(options: ImportOptions) -> tuple[str, list[ParsedSection], list[str]]:
    base, files = section_files(options.forms_root, options.code, options.year)
    # Eski umumiy papkada boshqa yilga tegishli JSON fayllari qolib ketishi mumkin.
    # DB metama'lumoti bo'limlar ro'yxatini bersa, faqat shu versiyaga tegishlilarini import qilamiz.
    section_meta = options.meta.get('sections') or {}
    if section_meta:
        valid_orders = {int(order) for order in section_meta}
        files = [(order, path) for order, path in files if order in valid_orders]
    if not files:
        raise FormImportError(f'{base} da bo\'lim fayllari (1.json, 2.json ...) yo\'q')
    sections, warnings = [], []
    for order, path in files:
        try:
            data = load_section_file(path)
        except Exception as exc:   # buzilgan fayl: bo'lim bo'sh qoladi, import davom etadi
            warnings.append(f'{path.name}: o\'qib bo\'lmadi ({exc.__class__.__name__}), bo\'lim bo\'sh olindi')
            data = {}
        section = parse_section(data, order, options.code)
        # JSON ID'si boshqa yil faylidan qolib ketgan bo'lsa, DB dagi barqaror bo'lim kodini ishlatamiz.
        section_info = section_meta.get(str(order)) or section_meta.get(order) or {}
        section.code = section_info.get('json_form_id') or section.code
        sections.append(section)
        warnings.extend(f'{path.name}: {warning}' for warning in section.warnings)
    return str(base), sections, warnings


async def _get_or_create_form(session: AsyncSession, options: ImportOptions) -> Form:
    form = await session.scalar(sa.select(Form).where(Form.code == options.code))
    meta = options.meta
    if form is None:
        missing = [key for key in ('name_uz', 'sphere_id', 'period_id') if not meta.get(key)]
        if missing:
            raise FormImportError(f"'{options.code}' formasi bazada yo'q. Yaratish uchun kerak: {', '.join(missing)}")
        if await session.get(Sphere, meta['sphere_id']) is None:
            raise FormImportError(f"soha topilmadi: sphere_id={meta['sphere_id']}")
        if await session.get(Period, meta['period_id']) is None:
            raise FormImportError(f"davr topilmadi: period_id={meta['period_id']}")
        form = Form(
            code=options.code, sphere_id=meta['sphere_id'], period_id=meta['period_id'],
            name_uz=_cut(meta['name_uz'], 500), name_ru=_cut(meta.get('name_ru'), 500),
            name_cyr=_cut(meta.get('name_cyr'), 500), order=meta.get('order', 0),
        )
        session.add(form)
        await session.flush()
    return form


async def _prepare_version(session: AsyncSession, form: Form, options: ImportOptions,
                           result: ImportResult) -> FormVersion:
    version = await session.scalar(
        sa.select(FormVersion).where(FormVersion.form_id == form.id, FormVersion.year == options.year)
    )
    if version is not None:
        if await session.scalar(sa.select(sa.exists().where(Report.form_version_id == version.id))):
            raise FormImportError(
                f"{options.code} ({options.year}) versiyasiga hisobotlar bog'langan: tuzilmani qayta yozib bo'lmaydi"
            )
        if version.status != FormVersionStatus.DRAFT.value and not options.replace:
            raise FormImportError(
                f"{options.code} ({options.year}) versiyasi '{version.status}' holatida. Qayta yozish uchun --replace"
            )
        await session.execute(sa.delete(FormSection).where(FormSection.form_version_id == version.id))
        result.warnings.append(f"mavjud versiya #{version.id} bo'limlari qaytadan yozildi")
    else:
        version = FormVersion(form_id=form.id, year=options.year)
        session.add(version)
    meta = options.meta
    for lang in ('uz', 'cyr', 'ru'):
        if meta.get(f'title_{lang}'):
            setattr(version, f'title_{lang}', _cut(meta[f'title_{lang}'], 500))
    for lang in ('uz', 'ru'):
        if meta.get(f'deadline_note_{lang}'):
            setattr(version, f'deadline_note_{lang}', _cut(meta[f'deadline_note_{lang}'], 255))
    if options.publish:
        version.status = FormVersionStatus.PUBLISHED.value
        version.published_at = version.published_at or utcnow()
    await session.flush()
    return version


async def _code_groups(session: AsyncSession, sections: list[ParsedSection], result: ImportResult) -> dict[str, int]:
    slugs = {column.code_group for section in sections for column in section.columns.values() if column.code_group}
    inline: dict[str, list[dict]] = {}
    for section in sections:
        for group, items in section.inline_codes.items():
            inline.setdefault(group, items)
    slugs |= set(inline)
    if not slugs:
        return {}
    existing = {
        group.slug: group for group in (await session.scalars(sa.select(CodeGroup).where(CodeGroup.slug.in_(slugs)))).all()
    }
    for slug in sorted(slugs - set(existing)):
        group = CodeGroup(slug=slug[:100], name=slug[:255], description="Eski formadan import: kodlari hali yuklanmagan")
        session.add(group)
        existing[slug] = group
        result.created_code_groups.append(slug)
    await session.flush()
    for slug, items in inline.items():
        group = existing[slug]
        has_codes = await session.scalar(sa.select(sa.exists().where(Code.group_id == group.id)))
        if has_codes:
            continue
        for order, item in enumerate(items):
            value = item.get('code') or item.get('value') or item.get('id')
            if value in (None, ''):
                continue
            label_uz = item.get('name') or item.get('label') or item.get('title')
            label_ru = item.get('name_ru') or item.get('label_ru') or item.get('title_ru')
            contents = [{'uz': label_uz, 'ru': label_ru}] if (label_uz or label_ru) else []
            session.add(Code(group_id=group.id, code=str(value)[:255], contents=contents, order=order))
    return {slug: group.id for slug, group in existing.items()}


def _section_meta(meta: dict, order: int) -> dict:
    sections = meta.get('sections') or {}
    return sections.get(str(order)) or sections.get(order) or {}


async def import_form_version(session: AsyncSession, options: ImportOptions) -> ImportResult:
    result = ImportResult()
    result.source_dir, sections, warnings = parse_files(options)
    result.warnings.extend(warnings)
    result.sections = len(sections)
    result.rows = sum(len(section.rows) for section in sections)
    result.columns = sum(len(section.columns) for section in sections)
    if options.dry_run:
        return result

    form = await _get_or_create_form(session, options)
    version = await _prepare_version(session, form, options, result)
    groups = await _code_groups(session, sections, result)
    result.form_id, result.version_id = form.id, version.id

    last_order = max(section.order for section in sections)
    for section in sections:
        meta = _section_meta(options.meta, section.order)
        row_codes_ok = []
        for row in section.rows:
            if len(row.code) > 64:
                result.warnings.append(f'{section.code}: satr kodi juda uzun, tashlandi: {row.code[:30]}…')
            else:
                row_codes_ok.append(row)
        form_section = FormSection(
            form_version_id=version.id,
            code=section.code[:64],
            order=section.order,
            kind=section.kind,
            title_uz=_cut(meta.get('title_uz') or f"{section.order}-bo'lim", 500),
            title_cyr=_cut(meta.get('title_cyr'), 500),
            title_ru=_cut(meta.get('title_ru'), 500),
            chapter_uz=_cut(meta.get('chapter_uz'), 255),
            chapter_ru=_cut(meta.get('chapter_ru'), 255),
            paragraph_uz=_cut(meta.get('paragraph_uz'), 255),
            paragraph_ru=_cut(meta.get('paragraph_ru'), 255),
            is_submittable=bool(meta.get('is_submittable', section.order == last_order)),
            layout={'header': section.header, 'body': section.body},
        )
        session.add(form_section)
        await session.flush()
        for column in section.columns.values():
            title_uz, title_cyr, title_ru = column.title
            session.add(FormColumn(
                section_id=form_section.id,
                scope=column.scope,
                key=column.key,
                number=column.number,
                title_uz=_cut(title_uz, 500),
                title_cyr=_cut(title_cyr, 500),
                title_ru=_cut(title_ru, 500),
                role=column.role,
                value_type=column.value_type,
                mode=column.mode,
                code_group_id=groups.get(column.code_group) if column.code_group else None,
                is_required=column.is_required,
            ))
        for row in row_codes_ok:
            session.add(FormRow(
                section_id=form_section.id,
                code=row.code,
                order=row.order,
                kind=row.kind,
                title_uz=row.title_uz,
                title_cyr=row.title_cyr,
                title_ru=row.title_ru,
                level=row.level,
                has_children=row.has_children,
                cells=row.cells,
            ))
    await session.flush()
    return result


def describe(result: ImportResult) -> dict[str, Any]:
    return {
        'form_id': result.form_id, 'version_id': result.version_id, 'source': result.source_dir,
        'sections': result.sections, 'rows': result.rows, 'columns': result.columns,
        'created_code_groups': result.created_code_groups, 'warnings': len(result.warnings),
    }

