"""
Formalar (frontend talablari: estat-gateway/backend-forms-api.md):

- T1 tashkilot formalari ro'yxati: davrlari va hisobot holati bilan. Har tashkilot barcha faol formalarni ko'radi
  (tashkilot <-> forma biriktirish yo'q).
- T3 forma tuzilmasi: jadvalni chizish uchun. ETag bilan: o'zgarmagan bo'lsa 304.
"""

import json
import logging
import re
from typing import Any, Optional

import sqlalchemy as sa
from fastapi import HTTPException, Response, UploadFile, status
from sqlalchemy.orm import selectinload

from estat_common.jwt import AccessPayload

from resources.services import BaseHTTPService
from utils.errors import ApiError
from utils.html import clean_html
from utils.http import etag_response
from utils.utility import now
from apps.organizations.services import get_visible_organization
from apps.references.models import Period
from apps.references.schemas import PeriodOut
from apps.reports.models import Report
from .constants import ColumnScope, FormVersionStatus
from .models import Form, FormColumn, FormRow, FormRule, FormSchedule, FormSection, FormVersion
from .schemas import (
    BodyRowOut, ColumnOut, FormVersionOut, OrganizationFormOut, ReportBriefOut, RowOut, RuleOut, ScheduleOut,
    SectionOut, TableCellOut,
)

LANGS = ('uz', 'cyr', 'ru', 'kr', 'en')

logger = logging.getLogger(__name__)

MAX_RULES_FILE = 10 * 1024 * 1024        # 602/2025 - 1,3 MB
_PROBLEM = re.compile(r'^(?P<path>rules\[(?P<index>\d+)\](?: \((?P<no>[^)]*)\))?|cells\.[^:]+?): (?P<message>.*)$')


def _texts(obj: Any, field: str, out: str | None = None, fallback: Any = None,
           fallback_field: str | None = None) -> dict[str, Optional[str]]:
    """`title_uz` ... `title_en` ni HTML tozalab oladi. `fallback` - qiymat bo'sh bo'lsa o'rniga olinadigan obyekt."""
    out = out or field
    result = {}
    for lang in LANGS:
        value = getattr(obj, f'{field}_{lang}', None)
        if not value and fallback is not None:
            value = getattr(fallback, f'{fallback_field or field}_{lang}', None)
        result[f'{out}_{lang}'] = clean_html(value)
    return result


def _table_cell(cell: Any) -> TableCellOut:
    """`layout` katagi: oddiy matn ("Ko'rsatkich") yoki obyekt ({"text_uz": ..., "colspan": 2})."""
    if isinstance(cell, dict):
        data = {key: cell.get(key) for key in TableCellOut.model_fields if key in cell}
        if 'text_uz' not in data and 'text' in cell:
            data['text_uz'] = cell['text']
        for lang in LANGS:
            if isinstance(data.get(f'text_{lang}'), str):
                data[f'text_{lang}'] = clean_html(data[f'text_{lang}'])
        data['text_uz'] = data.get('text_uz') or ''
        data['colspan'] = max(1, int(data.get('colspan') or 1))
        data['rowspan'] = max(1, int(data.get('rowspan') or 1))
        return TableCellOut(**data)
    return TableCellOut(text_uz=clean_html(str(cell or '')) or '')


def _compact_cell(cell: dict) -> dict:
    """
    Katakdan bo'sh qiymatlarni olib tashlaydi: 602 kabi katta formada minglab katak bor va har birida
    `text_kr: null, colspan: 1 ...` takrorlanib javob bir necha barobar kattalashadi. Sxemada bu maydonlarning
    standart qiymati bor (null, 1), frontend yo'q maydonni shu qiymat deb oladi.
    """
    return {
        key: value for key, value in cell.items()
        if value is not None and not (key in ('colspan', 'rowspan') and value == 1)
        and not (key == 'text_uz' and value == '')
    }


def _column_out(column: FormColumn) -> ColumnOut:
    return ColumnOut(
        key=column.key,
        number=column.number,
        scope=column.scope,
        role=column.role,
        value_type=column.value_type,
        precision=column.precision,
        unit=column.unit,
        code_group=column.code_group.slug if column.code_group else None,
        mode=column.mode,
        is_required=column.is_required,
        **_texts(column, 'title'),
    )


def _row_out(row: FormRow) -> RowOut:
    return RowOut(
        code=row.code,
        order=row.order,
        kind=row.kind,
        level=row.level,
        has_children=row.has_children,
        **_texts(row, 'title'),
        cells=row.cells or {},
    )


def _rule_out(rule: FormRule) -> RuleOut:
    return RuleOut(id=rule.id, no=rule.no, kind=rule.kind, severity=rule.severity,
                   needs_comment=rule.needs_comment, spec=rule.spec)


def _section_out(section: FormSection, rules: list[FormRule]) -> SectionOut:
    layout = dict(section.layout or {})
    header = [[_table_cell(cell) for cell in row] for row in layout.pop('header', []) if isinstance(row, list)]
    body = [
        BodyRowOut(
            row=str(row['row']) if row.get('row') is not None else None,
            template=str(row['template']) if row.get('template') is not None else None,
            children=bool(row.get('children')),
            cells=[_table_cell(cell) for cell in row.get('cells') or []],
        )
        for row in layout.pop('body', []) if isinstance(row, dict)
    ]
    columns = sorted(section.columns, key=lambda column: (column.scope != ColumnScope.ROW.value, column.number))
    return SectionOut(
        id=section.id,
        code=section.code,
        order=section.order,
        kind=section.kind,
        **_texts(section, 'title'),
        chapter_uz=clean_html(section.chapter_uz),
        chapter_ru=clean_html(section.chapter_ru),
        paragraph_uz=clean_html(section.paragraph_uz),
        paragraph_ru=clean_html(section.paragraph_ru),
        instruction_file_uz=section.instruction_file_uz,
        instruction_file_ru=section.instruction_file_ru,
        is_submittable=section.is_submittable,
        header=header,
        body=body,
        layout=layout,
        columns=[_column_out(column) for column in columns],
        rows=[_row_out(row) for row in section.rows],
        rules=[_rule_out(rule) for rule in rules],
    )


def _visible_statuses(payload: AccessPayload) -> tuple[str, ...]:
    """`draft` versiya (tuzilmoqda) faqat adminga ko'rinadi."""
    statuses = [FormVersionStatus.PUBLISHED.value, FormVersionStatus.ARCHIVED.value]
    if payload.role == 'admin':
        statuses.append(FormVersionStatus.DRAFT.value)
    return tuple(statuses)


class FormService(BaseHTTPService):

    async def get_organization_forms(self, payload: AccessPayload, organization_id: int, sphere: Optional[int],
                                     year: Optional[int]) -> list[OrganizationFormOut]:
        organization = await get_visible_organization(self.db, payload, organization_id)
        today = now().date()
        year = year or today.year

        query = (
            sa.select(Form)
            .where(Form.is_active.is_(True))
            .options(selectinload(Form.period), selectinload(Form.versions))
            .order_by(Form.sphere_id, Form.order, Form.code)
        )
        if sphere is not None:
            query = query.where(Form.sphere_id == sphere)
        # Faqat shu yil uchun e'lon qilingan versiyasi bor formalar
        forms = [
            (form, version)
            for form in (await self.db.scalars(query)).all()
            if (version := form.version_for(year)) is not None
        ]
        if not forms:
            return []
        form_ids = [form.id for form, _ in forms]

        schedules = (await self.db.scalars(
            sa.select(FormSchedule)
            .join(Period, Period.id == FormSchedule.period_id)
            .where(FormSchedule.form_id.in_(form_ids), FormSchedule.year == year)
            .options(selectinload(FormSchedule.period))
            .order_by(Period.order, Period.number)
        )).all()
        reports = (await self.db.scalars(
            sa.select(Report).where(
                Report.organization_id == organization.id,
                Report.year == year,
                Report.form_id.in_(form_ids),
            )
        )).all()
        report_by_key = {(report.form_id, report.period_id): report for report in reports}
        schedules_by_form: dict[int, list[FormSchedule]] = {}
        for schedule in schedules:
            schedules_by_form.setdefault(schedule.form_id, []).append(schedule)

        return [
            OrganizationFormOut(
                id=form.id,
                code=form.code,
                **_texts(form, 'name'),
                sphere_id=form.sphere_id,
                period_type=form.period_type,
                version_id=version.id,
                version_year=version.year,
                rules_status=version.rules_status,
                schedules=[
                    ScheduleOut(
                        year=schedule.year,
                        period=PeriodOut.model_validate(schedule.period),
                        opens_on=schedule.opens_on,
                        deadline=schedule.deadline,
                        is_open=form.is_open and schedule.is_accepting(today),
                        report=(
                            ReportBriefOut.model_validate(report)
                            if (report := report_by_key.get((form.id, schedule.period_id))) else None
                        ),
                    )
                    for schedule in schedules_by_form.get(form.id, [])
                ],
            )
            for form, version in forms
        ]

    async def get_versions(self, payload: AccessPayload, form_id: int, year: Optional[int]) -> list[FormVersion]:
        form = await self.db.scalar(
            sa.select(Form).where(Form.id == form_id).options(selectinload(Form.versions))
        )
        if form is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Forma topilmadi')
        if year is not None:
            version = form.version_for(year)
            return [version] if version is not None else []
        visible = _visible_statuses(payload)
        return [version for version in form.versions if version.status in visible]

    async def get_version(self, payload: AccessPayload, form_id: int, version_id: int) -> Response:
        version = await self.db.scalar(
            sa.select(FormVersion)
            .where(
                FormVersion.id == version_id,
                FormVersion.form_id == form_id,
                FormVersion.status.in_(_visible_statuses(payload)),
            )
            .options(
                selectinload(FormVersion.form).selectinload(Form.period),
                selectinload(FormVersion.sections).selectinload(FormSection.columns).selectinload(FormColumn.code_group),
                selectinload(FormVersion.sections).selectinload(FormSection.rows),
                selectinload(FormVersion.rules),
            )
        )
        if version is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Forma versiyasi topilmadi')

        rules_by_section: dict[Optional[int], list[FormRule]] = {}
        for rule in version.rules:
            if rule.is_active:
                rules_by_section.setdefault(rule.section_id, []).append(rule)
        data = FormVersionOut(
            id=version.id,
            form_id=version.form_id,
            form_code=version.form.code,
            year=version.year,
            status=version.status,
            published_at=version.published_at,
            period_type=version.form.period_type,
            **_texts(version, 'title', fallback=version.form, fallback_field='name'),
            deadline_note_uz=version.deadline_note_uz,
            deadline_note_ru=version.deadline_note_ru,
            rules_status=version.rules_status,
            submit_rules=[_rule_out(rule) for rule in rules_by_section.get(None, [])],
            rule_sources=version.rule_sources or {},
            sections=[_section_out(section, rules_by_section.get(section.id, [])) for section in version.sections],
        )
        result = data.model_dump(mode='json')
        for section in result['sections']:
            for row in section['header']:
                row[:] = [_compact_cell(cell) for cell in row]
            for row in section['body']:
                row['cells'] = [_compact_cell(cell) for cell in row['cells']]
        body = json.dumps(result, ensure_ascii=False, separators=(',', ':')).encode()
        return etag_response(self.request, body)


def _problems(text: str) -> list[dict]:
    """RulesFileError matni (har muammo alohida qatorda) -> [{path, index, no, message}]."""
    out = []
    for line in str(text).splitlines():
        if not line.strip():
            continue
        m = _PROBLEM.match(line)
        if m:
            out.append({'path': m['path'].split(' ')[0], 'index': int(m['index']) if m['index'] else None,
                        'no': m['no'], 'message': m['message']})
        else:
            out.append({'path': None, 'index': None, 'no': None, 'message': line})
    return out


class FormRulesService(BaseHTTPService):
    """Qoidalar faylini (rules/<forma>/<yil>.json) admin paneldan yuklash va joriy qoidalarni olish."""

    async def import_rules(self, payload: AccessPayload, file: UploadFile, dry_run: bool) -> dict:
        from apps.forms.rules.loader import RulesFileError, load_rules_data

        raw = await file.read(MAX_RULES_FILE + 1)
        if len(raw) > MAX_RULES_FILE:
            raise ApiError(413, 'payload_too_large', f"Fayl {MAX_RULES_FILE // (1024 * 1024)} MB dan katta")
        try:
            data = json.loads(raw.decode('utf-8-sig'))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ApiError(422, 'invalid_json', f"Fayl JSON emas yoki UTF-8 da emas: {exc}") from None
        try:
            summary = await load_rules_data(self.db, data, dry_run=dry_run)
        except RulesFileError as exc:
            await self.rollback()
            problems = _problems(str(exc))
            raise ApiError(422, 'invalid_rules_file', f"Qoidalar faylida {len(problems)} ta xato, hech narsa yozilmadi",
                           errors=problems) from None
        if dry_run:
            await self.rollback()
        else:
            await self.commit()
            logger.info('rules import: user=%s form=%s year=%s rules=%s file=%s', payload.user_id,
                        summary['form'], summary['year'], summary['rules'], file.filename)
        return {**summary, 'dry_run': dry_run}

    async def export_rules(self, payload: AccessPayload, form_id: int, version_id: int) -> Response:
        from apps.forms.rules.loader import dump_rules

        version = await self.db.scalar(
            sa.select(FormVersion).where(FormVersion.id == version_id, FormVersion.form_id == form_id)
            .options(selectinload(FormVersion.form))
        )
        if version is None:
            raise ApiError(404, 'not_found', 'Forma versiyasi topilmadi')
        data = await dump_rules(self.db, version)
        body = json.dumps(data, ensure_ascii=False, indent=1).encode()
        filename = f'{version.form.code}-{version.year}.json'
        return Response(content=body, media_type='application/json',
                        headers={'Content-Disposition': f'attachment; filename="{filename}"'})
