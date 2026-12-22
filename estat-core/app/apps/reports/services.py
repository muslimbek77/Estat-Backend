"""
Hisobot to'ldirish: yaratish (T4), bo'limni o'qish / saqlash (T5), yuborish va qaytarib olish (T6), tarix (T7).

Qoidalar (ARCHITECTURE.md 6, 7, 10.2, 10.5):
- Hisobotni faqat tashkilot xodimi yaratadi, saqlaydi, yuboradi va qaytarib oladi. Hududi mos inspektor va
  admin faqat o'qiydi. Ko'rishga ruxsati yo'qqa - 404.
- Hisobot = tashkilot + forma + yil + davr (unique). Yaratish idempotent: bor bo'lsa borini qaytaradi.
- Yaratilganda har bir bo'lim va har bir belgilangan satr darhol yoziladi: belgilangan satr `row_uid` ni server
  beradi, satr kodi va oldindan berilgan qiymatlar (`FormRow.cells[*].default`) shu yerda qo'yiladi.
- Bo'lim darajasidagi optimistik lock: `ReportSection.version` (ETag / If-Match). Versiya faqat foydalanuvchi
  kiritadigan kataklar o'zgarganda oshadi (`auto` kataklar hisobga olinmaydi).
- Holatlar `REPORT_TRANSITIONS` bo'yicha. Tahrirlash faqat `draft` va `rejected` da.
"""

import json
import logging
import uuid
from dataclasses import dataclass
from typing import Any, Optional

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from estat_common.jwt import AccessPayload

from resources.integrations.grpc.clients import auth_client
from resources.services import BaseHTTPService
from utils.errors import ApiError
from utils.utility import now, utcnow
from apps.forms.cells import apply_name_of, prefill_context, prefill_value, ref_codes, region_names
from apps.forms.constants import CellMode, ColumnRole, ColumnScope, FormVersionStatus, RowKind, SectionKind
from apps.forms.models import Form, FormColumn, FormRow, FormSchedule, FormSection, FormVersion
from apps.forms.rules.engine import Row
from apps.forms.rules.runner import RuleRunner, ValidationResult
from apps.organizations.models import OrganizationMember
from apps.organizations.services import get_visible_organization
from apps.references.models import Code
from apps.review.access import Reviewer, get_reviewer
from .constants import NotificationKind, NotificationLevel, REPORT_TRANSITIONS, ReportAction, ReportStatus
from .models import (
    Notification, Report, ReportCellComment, ReportEvent, ReportRow, ReportSection, ReportSubmission,
)
from .schemas import ReportCreateIn, ReportRowIn, SubmitIn
from .values import EMPTY, CellError, coerce_value, column_mode

logger = logging.getLogger(__name__)

EDITABLE_STATUSES = frozenset({ReportStatus.DRAFT.value, ReportStatus.REJECTED.value})
# Avtosaqlash har 30 soniyada: tarixga har birini yozmaslik uchun bir xodimning bir bo'limdagi saqlashlari
# shu oraliqda bitta "updated" hodisasiga birlashadi
UPDATED_EVENT_WINDOW_SECONDS = 15 * 60
# Izoh talab qiladigan warning tasdig'ida eng kam belgi (eski tizimda ham 10 belgili izoh talab qilinardi)
ACK_COMMENT_MIN = 10


def not_found(detail: str = 'Hisobot topilmadi') -> ApiError:
    return ApiError(404, 'not_found', detail)


def invalid_status(detail: str) -> ApiError:
    return ApiError(409, 'invalid_status', detail)


# ---------------------------------------------------------------------------------------------------------------
# Bazaga bog'liq bo'lmagan yordamchilar
# ---------------------------------------------------------------------------------------------------------------

@dataclass
class Access:
    is_member: bool
    # Hududi / ish doirasi mos inspektor yoki admin (tashkilot xodimi bo'lsa - None)
    reviewer: Optional[Reviewer] = None


def require_member(access: Access) -> None:
    if not access.is_member:
        raise ApiError(403, 'permission_denied', "Hisobotni faqat tashkilot xodimi o'zgartira oladi")


def is_accepting(form: Form, schedule: Optional[FormSchedule]) -> bool:
    return bool(form.is_active and form.is_open and schedule is not None and schedule.is_accepting(now().date()))


def allowed_actions(report: Report, access: Access, accepting: bool) -> list[str]:
    if access.is_member:
        if report.status in EDITABLE_STATUSES:
            return ['save', 'submit'] if accepting else ['save']
        if report.status == ReportStatus.SUBMITTED.value:
            return ['withdraw']
        return []
    reviewer = access.reviewer
    if reviewer is None:
        return []
    # Inspektor amallari (apps/review). Yakuniy tekshiruv servisda: bu faqat tugmalarni ko'rsatish uchun
    mine = report.inspector_user_id == reviewer.user_id
    actions: list[str] = []
    if report.status == ReportStatus.SUBMITTED.value:
        actions.append('assign')
        if reviewer.can_assign_others:
            actions.append('assign_other')
    elif report.status == ReportStatus.IN_REVIEW.value:
        if mine or reviewer.is_admin:
            actions += ['accept', 'reject', 'comment']
        if mine or reviewer.can_assign_others:
            actions.append('unassign')
        if reviewer.can_assign_others:
            actions.append('assign_other')
    elif report.status == ReportStatus.ACCEPTED.value and reviewer.can_reopen:
        actions.append('reopen')
    return actions


def comments_condition(report: Report, access: Access):
    """
    Hisobotning katak izohlari (ReportCellComment JOIN ReportRow JOIN ReportSection). Tashkilot inspektor hozir
    yozayotgan izohlarni ko'rmaydi: `in_review` da faqat shu ko'rib chiqishdan oldingilari (qaytarilganda hammasi).
    """
    condition = [ReportSection.report_id == report.id]
    if access.is_member and report.status == ReportStatus.IN_REVIEW.value and report.assigned_at is not None:
        condition.append(ReportCellComment.created_at <= report.assigned_at)
    return sa.and_(*condition)


def transition(report: Report, target: ReportStatus) -> str:
    current = ReportStatus(report.status)
    if target not in REPORT_TRANSITIONS[current]:
        raise invalid_status(f"Hisobot '{current.value}' holatida, bu amalni bajarib bo'lmaydi")
    previous = report.status
    report.status = target.value
    return previous


def parse_etag(value: Optional[str]) -> Optional[int]:
    if value is None:
        return None
    value = value.strip().removeprefix('W/').strip('"')
    try:
        return int(value)
    except ValueError:
        raise ApiError(400, 'bad_request', "If-Match noto'g'ri: bo'lim versiyasi (ETag) kutilgan")


@dataclass
class SectionSchema:
    """Bo'limning ma'nosi: ustunlar (scope bo'yicha), satr kodi ustuni, satrlar ta'rifi."""
    section: FormSection
    columns: dict[tuple[str, str], FormColumn]
    row_code_key: Optional[str]
    fixed_rows: dict[str, FormRow]
    template: Optional[FormRow]

    @classmethod
    def build(cls, section: FormSection) -> 'SectionSchema':
        columns = {(column.scope, column.key): column for column in section.columns}
        row_code_key = next(
            (column.key for column in section.columns
             if column.role == ColumnRole.ROW_CODE.value and column.scope == ColumnScope.ROW.value), None,
        )
        fixed = {row.code: row for row in section.rows if row.kind == RowKind.FIXED.value}
        template = next((row for row in section.rows if row.kind == RowKind.TEMPLATE.value), None)
        return cls(section, columns, row_code_key, fixed, template)

    def row_spec(self, row_code: str, is_child: bool) -> Optional[FormRow]:
        if is_child:
            return None
        return self.fixed_rows.get(row_code) or self.template

    def default_values(self, form_row: FormRow, prefill: Optional[dict] = None) -> dict[str, Any]:
        values: dict[str, Any] = {}
        if self.row_code_key:
            values[self.row_code_key] = form_row.code
        for key, override in (form_row.cells or {}).items():
            column = self.columns.get((ColumnScope.ROW.value, key))
            if column is None or key == self.row_code_key:
                continue
            value = prefill_value(override, prefill or {})
            if value is not None:
                # Tashkilot ma'lumotidan (apps/forms/cells.py): matn sifatida
                values[key] = str(value)
                continue
            if 'default' not in override:
                continue
            value_type = override.get('value_type') or column.value_type
            try:
                value = coerce_value(override['default'], value_type, column.precision)
            except CellError:
                value = str(override['default'])
            if value is not EMPTY:
                values[key] = value
        return values

    def user_values(self, values: dict, scope: str) -> dict:
        """Versiya solishtirish uchun: auto kataklarsiz."""
        return {
            key: value for key, value in values.items()
            if (column := self.columns.get((scope, key))) is None or column.mode != CellMode.AUTO.value
        }


def section_out(report: Report, report_section: ReportSection, schema: SectionSchema, rows: list[ReportRow],
                editable: bool) -> dict:
    uid_by_id = {row.id: row.row_uid for row in rows}
    row_by_id = {row.id: row for row in rows}
    fixed_order = {code: form_row.order for code, form_row in schema.fixed_rows.items()}

    def sort_key(row: ReportRow):
        # Belgilangan satrlar forma tartibida, keyin dinamik satrlar row_index bo'yicha; ichki satr otasidan keyin
        parent = row_by_id.get(row.parent_id) if row.parent_id else None
        anchor = parent or row
        base = (0, fixed_order[anchor.row_code], 0) if anchor.parent_id is None and anchor.row_code in fixed_order \
            and anchor.row_index == 0 else (1, 0, anchor.row_index)
        return base + ((1, row.row_index) if parent else (0, 0))

    return {
        'report_id': report.id,
        'section': schema.section.code,
        'version': report_section.version,
        'editable': editable,
        'rows': [
            {
                'row_uid': row.row_uid, 'row_code': row.row_code,
                'parent_uid': uid_by_id.get(row.parent_id) if row.parent_id else None,
                'row_index': row.row_index, 'values': row.values or {},
            }
            for row in sorted(rows, key=sort_key)
        ],
    }


# ---------------------------------------------------------------------------------------------------------------
# Servis
# ---------------------------------------------------------------------------------------------------------------

class ReportService(BaseHTTPService):

    @property
    def ip(self) -> Optional[str]:
        # Gateway ortida: gunicorn forwarded_allow_ips orqali X-Forwarded-For dan to'g'ri IP beradi
        return self.request.client.host if self.request.client else None

    # --- ruxsat va yuklash ---

    async def _is_member(self, user_id: int, organization_id: int) -> bool:
        return bool(await self.db.scalar(sa.select(sa.exists().where(
            OrganizationMember.organization_id == organization_id,
            OrganizationMember.user_id == user_id,
        ))))

    async def _access(self, payload: AccessPayload, report: Report) -> Access:
        """
        Ko'rishga ruxsat bo'lmasa 404 (hisobot borligi ham bilinmasin). Tashkilot xodimi - o'z hisobotlari;
        inspektor - hududi va ish doirasi (scope) mos, qoralama bo'lmagan hisobotlar; admin - hammasi.
        """
        if await self._is_member(payload.user_id, report.organization_id):
            return Access(is_member=True)
        reviewer = await get_reviewer(self.request, payload)
        if reviewer is not None and reviewer.covers_report(report):
            return Access(is_member=False, reviewer=reviewer)
        raise not_found()

    async def _load_report(self, report_id: int, *, for_update: bool = False) -> Report:
        query = sa.select(Report).where(Report.id == report_id).options(
            selectinload(Report.form), selectinload(Report.period), selectinload(Report.organization),
        )
        if for_update:
            query = query.with_for_update(of=Report)
        report = await self.db.scalar(query)
        if report is None:
            raise not_found()
        return report

    async def _schedule(self, form_id: int, year: int, period_id: int) -> Optional[FormSchedule]:
        return await self.db.scalar(sa.select(FormSchedule).where(
            FormSchedule.form_id == form_id, FormSchedule.year == year, FormSchedule.period_id == period_id,
        ))

    async def _section_schemas(self, form_version_id: int) -> list[SectionSchema]:
        sections = (await self.db.scalars(
            sa.select(FormSection)
            .where(FormSection.form_version_id == form_version_id)
            .options(selectinload(FormSection.columns), selectinload(FormSection.rows))
            .order_by(FormSection.order)
        )).all()
        return [SectionSchema.build(section) for section in sections]

    async def _report_section(self, report: Report, section_code: str) -> tuple[ReportSection, SectionSchema]:
        report_section = await self.db.scalar(
            sa.select(ReportSection)
            .join(FormSection, FormSection.id == ReportSection.form_section_id)
            .where(ReportSection.report_id == report.id, FormSection.code == section_code)
            .options(
                selectinload(ReportSection.form_section).selectinload(FormSection.columns),
                selectinload(ReportSection.form_section).selectinload(FormSection.rows),
            )
        )
        if report_section is None:
            raise not_found("Bo'lim topilmadi")
        return report_section, SectionSchema.build(report_section.form_section)

    async def _rows(self, report_section: ReportSection) -> list[ReportRow]:
        return list((await self.db.scalars(
            sa.select(ReportRow).where(ReportRow.report_section_id == report_section.id)
        )).all())

    def _event(self, report: Report, action: ReportAction, payload: AccessPayload, *,
               from_status: Optional[str] = None, to_status: Optional[str] = None,
               comment: Optional[str] = None, data: Optional[dict] = None) -> None:
        self.add(ReportEvent(
            report_id=report.id, action=action.value, from_status=from_status, to_status=to_status,
            actor_user_id=payload.user_id, actor_role=payload.role, comment=comment, payload=data or {},
            ip_address=self.ip,
        ))

    def _notify_organization(self, report: Report, payload: AccessPayload, text: str) -> None:
        # Holat o'zgarganda tashkilot kabinetiga shu hisobot bilan bog'liq xabar yozamiz.
        period = report.period.name_uz if report.period else ''
        message = f"{report.form.code} ({report.year}, {period}) hisoboti {text}."
        self.add(Notification(
            organization_id=report.organization_id,
            report_id=report.id,
            kind=NotificationKind.REPORT_STATUS.value,
            level=NotificationLevel.INFO.value,
            title=f"{report.form.code}: {text}",
            message=message,
            sender_user_id=payload.user_id,
        ))

    async def _report_out(self, report: Report, access: Access) -> dict:
        schedule = await self._schedule(report.form_id, report.year, report.period_id)
        accepting = is_accepting(report.form, schedule)
        states = (await self.execute(
            sa.select(FormSection.code, FormSection.order, ReportSection.version, ReportSection.updated_at)
            .join(ReportSection, ReportSection.form_section_id == FormSection.id)
            .where(ReportSection.report_id == report.id)
            .order_by(FormSection.order)
        )).all()
        return {
            'id': report.id,
            'organization_id': report.organization_id,
            'organization': {
                'id': report.organization.id, 'inn': report.organization.inn,
                'okpo': report.organization.okpo, 'name': report.organization.name,
            },
            'form_id': report.form_id,
            'form_code': report.form.code,
            'form_version_id': report.form_version_id,
            'year': report.year,
            'period': report.period,
            'status': report.status,
            'attempts': report.attempts,
            'deadline': schedule.deadline if schedule else None,
            'is_open': accepting,
            'submitted_at': report.submitted_at,
            'review_comment': report.review_comment,
            'sections': [
                {'code': code, 'order': order, 'version': version, 'filled': version > 0,
                 'updated_at': updated_at if version > 0 else None}
                for code, order, version, updated_at in states
            ],
            'allowed_actions': allowed_actions(report, access, accepting),
            'inspector': await self._user_ref(report.inspector_user_id),
            'assigned_at': report.assigned_at,
            'reviewed_at': report.reviewed_at,
            'open_comments': await self.db.scalar(
                sa.select(sa.func.count(ReportCellComment.id))
                .join(ReportRow, ReportRow.id == ReportCellComment.row_id)
                .join(ReportSection, ReportSection.id == ReportRow.report_section_id)
                .where(comments_condition(report, access), ReportCellComment.is_resolved.is_(False))
            ) or 0,
            'created_at': report.created_at,
            'updated_at': report.updated_at,
        }

    async def _user_ref(self, user_id: Optional[int]) -> Optional[dict]:
        if not user_id:
            return None
        return (await self._user_refs([user_id]))[user_id]

    async def _user_refs(self, user_ids) -> dict[int, dict]:
        """{user_id: {user_id, full_name}}. estat-auth ishlamasa ham javob qaytadi (ismsiz)."""
        ids = {user_id for user_id in user_ids if user_id}
        users: dict = {}
        if ids:
            try:
                users = await auth_client.get_users(ids)
            except Exception:
                logger.warning("estat-auth'dan ismlar olinmadi", exc_info=True)
        return {
            user_id: {'user_id': user_id, 'full_name': (users[user_id].full_name or None) if user_id in users else None}
            for user_id in ids
        }

    async def _respond(self, payload: AccessPayload, report_id: int) -> dict:
        report = await self._load_report(report_id)
        return await self._report_out(report, await self._access(payload, report))

    # --- T4 ---

    async def create_report(self, payload: AccessPayload, organization_id: int,
                            data: ReportCreateIn) -> tuple[dict, bool]:
        organization = await get_visible_organization(self.db, payload, organization_id)
        if not await self._is_member(payload.user_id, organization.id):
            raise ApiError(403, 'permission_denied', "Hisobotni faqat tashkilot xodimi yarata oladi")

        # id oldindan olinadi: rollback'dan keyin obyekt atributlari eskiradi
        organization_id = organization.id

        def find_existing():
            return self.db.scalar(sa.select(Report.id).where(
                Report.organization_id == organization_id, Report.form_id == data.form_id,
                Report.year == data.year, Report.period_id == data.period_id,
            ))

        existing = await find_existing()
        if existing is not None:
            return await self._respond(payload, existing), False

        form = await self.db.scalar(
            sa.select(Form).where(Form.id == data.form_id, Form.is_active.is_(True)).options(selectinload(Form.versions))
        )
        if form is None:
            raise not_found('Forma topilmadi')
        schedule = await self._schedule(data.form_id, data.year, data.period_id)
        if schedule is None:
            raise ApiError(422, 'validation_error', "Bu forma uchun shu yil va davrda topshirish jadvali yo'q")
        if not is_accepting(form, schedule):
            raise invalid_status("Bu davr uchun topshirish hozir yopiq")
        version = form.version_for(data.year)
        if version is None or version.status == FormVersionStatus.DRAFT.value:
            raise invalid_status("Bu yil uchun formaning e'lon qilingan versiyasi yo'q")

        report = Report(
            organization_id=organization.id, form_id=form.id, form_version_id=version.id, year=data.year,
            period_id=data.period_id, soato=organization.soato, oked=organization.oked,
            status=ReportStatus.DRAFT.value, author_user_id=payload.user_id,
        )
        self.add(report)
        try:
            await self.flush()
        except IntegrityError:
            # Parallel so'rov bir vaqtda yaratdi: unique (tashkilot, forma, yil, davr) - mavjudini qaytaramiz
            await self.rollback()
            existing = await find_existing()
            if existing is None:
                raise
            return await self._respond(payload, existing), False

        prefill = await prefill_context(self.db, organization)
        for schema in await self._section_schemas(version.id):
            report_section = ReportSection(report_id=report.id, form_section_id=schema.section.id, version=0)
            self.add(report_section)
            await self.flush()
            self.add_all([
                ReportRow(
                    report_section_id=report_section.id, row_uid=uuid.uuid4(), row_code=form_row.code,
                    row_index=0, values=schema.default_values(form_row, prefill),
                )
                for form_row in sorted(schema.fixed_rows.values(), key=lambda row: row.order)
            ])
        self._event(report, ReportAction.CREATED, payload, to_status=ReportStatus.DRAFT.value)
        await self.commit()
        return await self._respond(payload, report.id), True

    async def get_report(self, payload: AccessPayload, report_id: int) -> dict:
        return await self._respond(payload, report_id)

    # --- T5 ---

    async def get_section(self, payload: AccessPayload, report_id: int, section_code: str) -> dict:
        report = await self._load_report(report_id)
        access = await self._access(payload, report)
        report_section, schema = await self._report_section(report, section_code)
        rows = await self._rows(report_section)
        editable = access.is_member and report.status in EDITABLE_STATUSES
        return section_out(report, report_section, schema, rows, editable=editable)

    async def _known_codes(self, schema: SectionSchema, codes: set[str]) -> dict[int, set[str]]:
        """Klassifikator ustunlari uchun: guruhda kodlar bo'lsa, faqat shular qabul qilinadi."""
        group_ids = {column.code_group_id for column in schema.columns.values() if column.code_group_id}
        if not group_ids or not codes:
            return {}
        filled_groups = set((await self.db.scalars(
            sa.select(Code.group_id).where(Code.group_id.in_(group_ids)).distinct()
        )).all())
        if not filled_groups:
            return {}
        rows = (await self.execute(
            sa.select(Code.group_id, Code.code).where(Code.group_id.in_(filled_groups), Code.code.in_(codes))
        )).all()
        known: dict[int, set[str]] = {group_id: set() for group_id in filled_groups}
        for group_id, code in rows:
            known[group_id].add(code)
        return known

    async def save_section(self, payload: AccessPayload, report_id: int, section_code: str,
                           rows_in: list[ReportRowIn], if_match: Optional[str]) -> dict:
        # Hisobot qatori qulflanadi: shu vaqtda yuborish (submit) yoki boshqa bo'limni saqlash kutib turadi
        report = await self._load_report(report_id, for_update=True)
        require_member(await self._access(payload, report))
        if report.status not in EDITABLE_STATUSES:
            raise invalid_status(f"Hisobot '{report.status}' holatida: o'zgarishlar saqlanmadi")
        report_section, schema = await self._report_section(report, section_code)
        existing = await self._rows(report_section)

        expected = parse_etag(if_match)
        if expected is None:
            raise ApiError(428, 'precondition_required', "If-Match sarlavhasi kerak (bo'limning ETag qiymati)")
        if expected != report_section.version:
            current = section_out(report, report_section, schema, existing, editable=True)
            raise ApiError(
                412, 'version_conflict', "Bo'limni boshqa xodim o'zgartirgan. Yangi ma'lumotni yuklang",
                headers={'ETag': f'"{report_section.version}"'}, current=current,
            )

        errors: list[dict] = []

        def error(index: int, message: str, row: Optional[ReportRowIn] = None, column: Optional[str] = None):
            errors.append({
                'loc': ['rows', index] + (['values', column] if column else []),
                'msg': message, 'type': 'value_error',
                'row_uid': str(row.row_uid) if row else None,
                'row_code': (row.row_code if row else None), 'column': column,
            })

        existing_by_uid = {row.row_uid: row for row in existing}
        fixed_uids = {
            row.row_uid for row in existing
            if row.parent_id is None and row.row_code in schema.fixed_rows and row.row_index == 0
        }
        # row_uid: payload ichida takrorlanmasin, boshqa bo'lim / hisobotdagi satrga tegmasin
        seen: set[uuid.UUID] = set()
        for index, row in enumerate(rows_in):
            if row.row_uid in seen:
                error(index, "row_uid takrorlangan", row)
            seen.add(row.row_uid)
        new_uids = seen - set(existing_by_uid)
        foreign = set((await self.db.scalars(
            sa.select(ReportRow.row_uid).where(
                ReportRow.row_uid.in_(new_uids), ReportRow.report_section_id != report_section.id,
            )
        )).all()) if new_uids else set()

        payload_uids = {row.row_uid: row for row in rows_in}
        is_dynamic = schema.section.kind == SectionKind.DYNAMIC.value
        selected_codes = set()
        for row in rows_in:
            for value in row.values.values():
                if isinstance(value, str):
                    selected_codes.add(value.strip())
            if row.row_code:
                selected_codes.add(row.row_code.strip())
        known_codes = await self._known_codes(schema, selected_codes)

        prepared: list[tuple[ReportRowIn, str, dict, Optional[uuid.UUID]]] = []
        prefill: Optional[dict] = None
        for index, row in enumerate(rows_in):
            is_child = row.parent_uid is not None
            old = existing_by_uid.get(row.row_uid)
            if row.row_uid in foreign:
                error(index, "row_uid boshqa bo'limga tegishli", row)
                continue
            if is_child:
                parent = payload_uids.get(row.parent_uid)
                if parent is None or parent.parent_uid is not None:
                    error(index, "parent_uid shu so'rovdagi asosiy satrga ishora qilishi kerak", row)
                    continue
                parent_code = parent.row_code or \
                    (existing_by_uid[parent.row_uid].row_code if parent.row_uid in existing_by_uid else None)
                parent_spec = schema.row_spec(parent_code or '', is_child=False)
                if parent_spec is None or not parent_spec.has_children:
                    error(index, "bu satrda ichki satrlar yo'q", row)
                    continue
            if old is not None and row.row_uid in fixed_uids:
                # Belgilangan satr: kodi va o'rni o'zgarmaydi
                if row.row_code not in (None, old.row_code) or is_child:
                    error(index, "belgilangan satr kodini o'zgartirib bo'lmaydi", row)
                    continue
                row_code = old.row_code
            elif old is None and not is_child and not is_dynamic:
                error(index, "belgilangan bo'limga yangi satr qo'shib bo'lmaydi (row_uid noma'lum)", row)
                continue
            else:
                # Dinamik yoki ichki satr: kod satr kodi ustunidan yoki row_code dan
                code_value = row.values.get(schema.row_code_key) if (schema.row_code_key and not is_child) else None
                row_code = str(code_value if code_value not in (None, '') else (row.row_code or '')).strip()
                if is_child:
                    parent = payload_uids[row.parent_uid]
                    row_code = parent.row_code or row_code or ''
                    if not row_code and parent.row_uid in existing_by_uid:
                        row_code = existing_by_uid[parent.row_uid].row_code
                    if not row_code and schema.row_code_key:
                        row_code = str(parent.values.get(schema.row_code_key) or '').strip()
                if not row_code:
                    error(index, "satr kodi tanlanmagan", row, schema.row_code_key)
                    continue
                if len(row_code) > 64:
                    error(index, "satr kodi juda uzun", row)
                    continue
                if not is_child and row_code in schema.fixed_rows:
                    error(index, "bu kod belgilangan satrda bor, uni dinamik satr sifatida qo'shib bo'lmaydi",
                          row, schema.row_code_key)
                    continue

            scope = ColumnScope.CHILD.value if is_child else ColumnScope.ROW.value
            spec = schema.row_spec(row_code, is_child)
            overrides_all = (spec.cells or {}) if spec is not None else {}
            old_values = (old.values or {}) if old is not None else {}
            values: dict[str, Any] = {}
            row_ok = True
            for key, raw in row.values.items():
                column = schema.columns.get((scope, key))
                if column is None:
                    error(index, "bu bo'limda bunday ustun yo'q", row, key)
                    row_ok = False
                    continue
                overrides = overrides_all.get(key) or {}
                mode = column_mode(column, overrides)
                if key == schema.row_code_key and not is_child:
                    continue
                if mode == CellMode.CLOSED.value:
                    if raw not in (None, ''):
                        error(index, "yopiq katakka qiymat kiritib bo'lmaydi", row, key)
                        row_ok = False
                    continue
                if mode == CellMode.READONLY.value:
                    continue
                value_type = overrides.get('value_type') or column.value_type
                try:
                    value = coerce_value(raw, value_type, column.precision)
                except CellError as exc:
                    error(index, str(exc), row, key)
                    row_ok = False
                    continue
                if value is EMPTY:
                    continue
                if value_type == 'code' and column.code_group_id in known_codes \
                        and value not in known_codes[column.code_group_id]:
                    error(index, "klassifikatorda bunday kod yo'q", row, key)
                    row_ok = False
                    continue
                values[key] = value
            # Server beradigan kataklar: satr kodi va o'zgartirib bo'lmaydigan (readonly) qiymatlar
            for key, value in old_values.items():
                column = schema.columns.get((scope, key))
                if column is not None and column_mode(column, overrides_all.get(key)) == CellMode.READONLY.value:
                    values[key] = value
            # Tashkilot ma'lumotidan to'ldiriladigan katak bo'sh qolgan bo'lsa (sozlama hisobot yaratilgandan keyin
            # qo'shilgan) - hozir to'ldiriladi
            for key, override in overrides_all.items():
                if key not in values and (override or {}).get('prefill'):
                    if prefill is None:
                        prefill = await prefill_context(self.db, report.organization)
                    value = prefill_value(override, prefill)
                    if value is not None:
                        values[key] = str(value)
            # SOATO kodi ma'lumotnomada bormi va nomi (`ref` / `name_of`)
            codes = ref_codes(overrides_all, values)
            if codes or any((item or {}).get('name_of') for item in overrides_all.values()):
                names = await region_names(self.db, codes)
                for key, override in overrides_all.items():
                    if (override or {}).get('ref') != 'regions' or values.get(key) in (None, ''):
                        continue
                    found = names.get(str(values[key]))
                    level = (override or {}).get('level')
                    if found is None or (level and found[1] != level):
                        error(index, "hududlar ma'lumotnomasida bunday kod yo'q"
                              + (f" ({'viloyat' if level == 'region' else 'tuman'} kodi kutilgan)" if level else ''),
                              row, key)
                        row_ok = False
                apply_name_of(overrides_all, values, names)
            if schema.row_code_key and not is_child:
                rc_column = schema.columns[(ColumnScope.ROW.value, schema.row_code_key)]
                if rc_column.code_group_id in known_codes and row.row_uid not in fixed_uids \
                        and row_code not in known_codes[rc_column.code_group_id]:
                    error(index, "klassifikatorda bunday kod yo'q", row, schema.row_code_key)
                    row_ok = False
                values[schema.row_code_key] = row_code
            if row_ok:
                prepared.append((row, row_code, values, row.parent_uid))

        # Bazadagi unique (kod, row_index, ota) bilan bir xil shart: bitta kodli ikki satr bitta o'rinda bo'lmaydi
        positions: set[tuple] = set()
        for row, row_code, _values, parent_uid in prepared:
            key = (row_code, 0 if row.row_uid in fixed_uids else row.row_index, parent_uid)
            if key in positions:
                error(rows_in.index(row), f"'{row_code}' kodli satr shu tartib raqami (row_index) bilan takrorlangan", row)
            positions.add(key)

        # Yuborilmagan belgilangan satrlar ham qoidalarda qatnashadi (calc ularga yozishi mumkin): bazadagi qiymati bilan
        for item in existing:
            if item.row_uid in fixed_uids and item.row_uid not in payload_uids:
                implicit = ReportRowIn(row_uid=item.row_uid, row_code=item.row_code, row_index=0, values={})
                prepared.append((implicit, item.row_code, dict(item.values or {}), None))
                payload_uids[item.row_uid] = implicit

        # Forma qoidalari: sanitize (xato), lock (bloklangan katak), calc (avto qiymat serverda)
        server_cells: set[tuple[str, str]] = set()
        runner = await RuleRunner(self.db, report, self.lang).load()
        if runner.has_rules:
            runner.replace_section(section_code, [
                Row(key=row_code, values=values, uid=str(row.row_uid),
                    number_cols=frozenset(runner.number_cols.get(section_code, [])))
                for row, row_code, values, parent_uid in prepared if parent_uid is None
            ])
            issues, server_cells = runner.apply_on_save(
                section_code, {str(item.row_uid): dict(item.values or {}) for item in existing},
            )
            for issue in issues:
                errors.append({
                    'loc': ['rows'], 'msg': issue.message, 'type': 'rule', 'rule_id': issue.rule_id,
                    'row_uid': issue.row_uid, 'row_code': issue.row_code, 'column': issue.column,
                })

        if errors:
            raise ApiError(422, 'validation_error', f"Bo'limda {len(errors)} ta xato bor", errors=errors)

        changed = self._changed(schema, existing, fixed_uids, payload_uids, prepared, server_cells)
        await self._write_rows(report_section, existing, fixed_uids, prepared)

        if changed:
            report_section.version += 1
            report_section.updated_by_user_id = payload.user_id
            report_section.ip_address = self.ip
            report_section.updated_at = utcnow()
            report.updated_at = utcnow()
            await self._log_update(payload, report, section_code, report_section.version)
        await self.commit()
        rows = await self._rows(report_section)
        return section_out(report, report_section, schema, rows, editable=True)

    @staticmethod
    def _changed(schema: SectionSchema, existing: list[ReportRow], fixed_uids: set, payload_uids: dict,
                 prepared: list, server_cells: set) -> bool:
        """
        Foydalanuvchi kiritgan narsa o'zgarganmi - versiya shunga qarab oshadi. `auto` ustunlar va qoidalar server
        tomonida yozgan kataklar (calc, lock) hisobga olinmaydi (ARCHITECTURE.md 10.2).
        """
        uid_by_id = {item.id: item.row_uid for item in existing}

        def scope(has_parent) -> str:
            return ColumnScope.CHILD.value if has_parent else ColumnScope.ROW.value

        def user(uid, values: dict, has_parent) -> str:
            kept = {k: v for k, v in schema.user_values(values, scope(has_parent)).items()
                    if (str(uid), k) not in server_cells}
            return json.dumps(kept, sort_keys=True)

        old = {
            item.row_uid: (item.row_code, item.row_index, uid_by_id.get(item.parent_id),
                           user(item.row_uid, item.values or {}, item.parent_id))
            for item in existing
            # yuborilmagan belgilangan satr o'zgarishsiz qoladi
            if not (item.row_uid in fixed_uids and item.row_uid not in payload_uids)
        }
        new = {
            row.row_uid: (row_code, 0 if row.row_uid in fixed_uids else row.row_index, parent_uid,
                          user(row.row_uid, values, parent_uid))
            for row, row_code, values, parent_uid in prepared
        }
        return old != new

    async def _write_rows(self, report_section: ReportSection, existing: list[ReportRow], fixed_uids: set,
                          prepared: list) -> None:
        """
        Kataklar izohi (ReportCellComment) row.id ga bog'langan, shuning uchun mavjud satr joyida yangilanadi,
        o'chirilmaydi. Tartib almashganda unique (kod, row_index, ota) vaqtincha to'qnashmasligi uchun dinamik
        satrlar avval manfiy indeksga suriladi.
        """
        keep = {row.row_uid for row, *_ in prepared} | fixed_uids
        removed = [item for item in existing if item.row_uid not in keep]
        removed_ids = {item.id for item in removed}
        removed += [item for item in existing if item.parent_id in removed_ids and item.id not in removed_ids]
        if removed:
            # Ichki satrlar ota bilan birga bazadagi ON DELETE CASCADE orqali o'chadi
            await self.execute(
                sa.delete(ReportRow).where(ReportRow.id.in_([item.id for item in removed]))
                .execution_options(synchronize_session=False)
            )
            for item in removed:
                self.db.expunge(item)
        movable = [item for item in existing if item.row_uid not in fixed_uids and item.row_uid in keep]
        if movable:
            await self.execute(
                sa.update(ReportRow)
                .where(ReportRow.id.in_([item.id for item in movable]))
                .values(row_index=-ReportRow.row_index - 1 - 100000)
                .execution_options(synchronize_session=False)
            )
            # Keyingi o'zlashtirish UPDATE sifatida yozilishi uchun eski (keshdagi) qiymat unutiladi
            for item in movable:
                self.db.expire(item, ['row_index'])

        by_uid: dict[uuid.UUID, ReportRow] = {item.row_uid: item for item in existing if item.row_uid in keep}

        def apply(row: ReportRowIn, row_code: str, values: dict, parent_uid: Optional[uuid.UUID]) -> None:
            target = by_uid.get(row.row_uid)
            if target is None:
                target = ReportRow(report_section_id=report_section.id, row_uid=row.row_uid)
                self.add(target)
                by_uid[row.row_uid] = target
            target.row_code = row_code
            target.row_index = 0 if row.row_uid in fixed_uids else row.row_index
            target.parent_id = by_uid[parent_uid].id if parent_uid is not None else None
            target.values = values

        for item in prepared:
            if item[3] is None:
                apply(*item)
        await self.flush()   # yangi ota satrlar id oladi
        for item in prepared:
            if item[3] is not None:
                apply(*item)
        await self.flush()

    async def _log_update(self, payload: AccessPayload, report: Report, section_code: str, version: int) -> None:
        last = await self.db.scalar(
            sa.select(ReportEvent).where(ReportEvent.report_id == report.id)
            .order_by(ReportEvent.created_at.desc(), ReportEvent.id.desc()).limit(1)
        )
        recent = (
            last is not None and last.action == ReportAction.UPDATED.value and last.actor_user_id == payload.user_id
            and (last.payload or {}).get('section') == section_code
            and (utcnow() - last.created_at).total_seconds() < UPDATED_EVENT_WINDOW_SECONDS
        )
        if recent:
            last.payload = {**(last.payload or {}), 'version': version}
        else:
            self._event(report, ReportAction.UPDATED, payload, data={'section': section_code, 'version': version})

    # --- T7 ---

    async def get_events(self, payload: AccessPayload, report_id: int) -> list[dict]:
        report = await self._load_report(report_id)
        await self._access(payload, report)
        events = (await self.db.scalars(
            sa.select(ReportEvent).where(ReportEvent.report_id == report.id)
            .order_by(ReportEvent.created_at, ReportEvent.id)
        )).all()
        users: dict = {}
        try:
            users = await auth_client.get_users(event.actor_user_id for event in events if event.actor_user_id)
        except Exception:   # auth ishlamasa ham tarix ko'rinsin, faqat ismlarsiz
            logger.warning("Hisobot tarixi: estat-auth'dan ismlar olinmadi", exc_info=True)
        return [
            {
                'id': event.id, 'created_at': event.created_at, 'action': event.action,
                'from_status': event.from_status, 'to_status': event.to_status,
                'user_id': event.actor_user_id,
                'full_name': (users[event.actor_user_id].full_name or None) if event.actor_user_id in users else None,
                'actor_role': event.actor_role, 'comment': event.comment, 'payload': event.payload or {},
            }
            for event in events
        ]

    # --- T6 ---

    async def _snapshot_and_check(self, report: Report) -> tuple[dict, list[dict]]:
        """Yuborish nusxasi va majburiy kataklar tekshiruvi (forma qoidalari - FormRule - hali yo'q)."""
        schemas = {schema.section.id: schema for schema in await self._section_schemas(report.form_version_id)}
        report_sections = (await self.db.scalars(
            sa.select(ReportSection).where(ReportSection.report_id == report.id)
        )).all()
        rows = (await self.db.scalars(
            sa.select(ReportRow).where(ReportRow.report_section_id.in_([item.id for item in report_sections]))
            .order_by(ReportRow.row_index, ReportRow.id)
        )).all() if report_sections else []
        rows_by_section: dict[int, list[ReportRow]] = {}
        for row in rows:
            rows_by_section.setdefault(row.report_section_id, []).append(row)

        snapshot: dict[str, Any] = {}
        errors: list[dict] = []
        for report_section in report_sections:
            schema = schemas.get(report_section.form_section_id)
            if schema is None:
                continue
            section_rows = rows_by_section.get(report_section.id, [])
            uid_by_id = {row.id: row.row_uid for row in section_rows}
            snapshot[schema.section.code] = [
                {'uid': str(row.row_uid), 'code': row.row_code, 'index': row.row_index,
                 'parent': str(uid_by_id[row.parent_id]) if row.parent_id else None, 'values': row.values or {}}
                for row in section_rows
            ]
            required = [
                column for column in schema.columns.values()
                if column.is_required and column.scope == ColumnScope.ROW.value and column.role == ColumnRole.VALUE.value
            ]
            for row in section_rows if required else []:
                if row.parent_id is not None:
                    continue
                spec = schema.row_spec(row.row_code, is_child=False)
                for column in required:
                    overrides = ((spec.cells or {}) if spec else {}).get(column.key) or {}
                    if column_mode(column, overrides) != CellMode.EDITABLE.value:
                        continue
                    if (row.values or {}).get(column.key) in (None, ''):
                        errors.append({
                            'rule_id': None, 'no': None, 'kind': 'required', 'severity': 'error',
                            'needs_comment': False, 'section': schema.section.code,
                            'row_uid': str(row.row_uid), 'row_code': row.row_code, 'column': column.key,
                            'message': f"{row.row_code}-satr {column.number}-ustun to'ldirilishi shart",
                        })
        return snapshot, errors

    async def submit_report(self, payload: AccessPayload, report_id: int, data: SubmitIn) -> dict:
        report = await self._load_report(report_id, for_update=True)
        require_member(await self._access(payload, report))
        if report.status not in EDITABLE_STATUSES:
            raise invalid_status(f"Hisobot '{report.status}' holatida, yuborib bo'lmaydi")
        schedule = await self._schedule(report.form_id, report.year, report.period_id)
        if not is_accepting(report.form, schedule):
            raise invalid_status("Bu davr uchun topshirish yopiq")

        versions = dict((await self.execute(
            sa.select(FormSection.code, ReportSection.version)
            .join(ReportSection, ReportSection.form_section_id == FormSection.id)
            .where(ReportSection.report_id == report.id)
        )).all())
        unknown = sorted(set(data.section_versions) - set(versions))
        if unknown:
            raise ApiError(422, 'validation_error', "Noma'lum bo'lim kodi", errors=[
                {'loc': ['section_versions', code], 'msg': "bunday bo'lim yo'q", 'type': 'value_error'}
                for code in unknown
            ])
        conflicts = [
            {'section': code, 'version': version, 'sent': data.section_versions.get(code)}
            for code, version in versions.items()
            if (version > 0 or code in data.section_versions) and data.section_versions.get(code) != version
        ]
        if conflicts:
            raise ApiError(
                412, 'version_conflict',
                "Ba'zi bo'limlar siz ko'rgandan keyin o'zgargan. Yangi ma'lumotni ko'rib, qayta yuboring",
                errors=conflicts,
            )

        result = await self._run_rules(report, persist=True)
        snapshot, required = await self._snapshot_and_check(report)
        errors = [issue.as_dict() for issue in result.errors] + required
        if errors:
            raise ApiError(422, 'rule_violation', f"Hisobotda {len(errors)} ta xato bor", errors=errors)
        missing = self._unacknowledged(result.warnings, data)
        if missing:
            raise ApiError(
                422, 'warnings_not_acknowledged',
                f"{len(missing)} ta ogohlantirish tasdiqlanmagan (izoh talab qilinadiganlarida kamida "
                f"{ACK_COMMENT_MIN} belgi)", errors=missing,
            )

        previous = transition(report, ReportStatus.SUBMITTED)
        report.attempts += 1
        report.submitted_at = utcnow()
        # Qayta yuborilgan hisobot umumiy navbatga tushadi (eski tizimdagi kabi). Oldingi inspektor tarixda qoladi
        previous_inspector = report.inspector_user_id
        report.inspector_user_id = None
        report.assigned_at = None
        snapshot['_warnings'] = [issue.as_dict() for issue in result.warnings]
        snapshot['_acknowledged'] = [item.model_dump(mode='json') for item in data.acknowledged]
        if data.comment:
            snapshot['_comment'] = data.comment
        snapshot['_section_versions'] = versions
        self.add(ReportSubmission(
            report_id=report.id, attempt=report.attempts, submitted_by_user_id=payload.user_id,
            ip_address=self.ip, snapshot=snapshot,
        ))
        self._event(report, ReportAction.SUBMITTED, payload, from_status=previous, to_status=report.status,
                    comment=data.comment, data={'attempt': report.attempts,
                                                **({'previous_inspector_user_id': previous_inspector}
                                                   if previous_inspector else {})})
        self._notify_organization(report, payload, 'yuborildi')
        await self.commit()
        return await self._respond(payload, report.id)

    # --- qoidalar (T9: validate) ---

    @property
    def lang(self) -> str:
        return 'ru' if self.request.headers.get('accept-language', '').lower().startswith('ru') else 'uz'

    async def _run_rules(self, report: Report, *, persist: bool) -> ValidationResult:
        """Forma qoidalarini butun hisobot bo'yicha bajaradi. `persist` - qayta hisoblangan avto kataklar bazaga yoziladi."""
        runner = await RuleRunner(self.db, report, self.lang).load()
        if not runner.has_rules:
            return ValidationResult()
        result = runner.validate()
        if persist:
            rows = (await self.db.scalars(
                sa.select(ReportRow).join(ReportSection, ReportSection.id == ReportRow.report_section_id)
                .where(ReportSection.report_id == report.id, ReportRow.parent_id.is_(None))
            )).all()
            by_uid = {str(row.row_uid): row for row in rows}
            for code in set(runner.section_codes.values()):
                for uid, values in runner.section_values(code).items():
                    row = by_uid.get(uid)
                    if row is not None and (row.values or {}) != values:
                        row.values = dict(values)
            await self.flush()
        return result

    @staticmethod
    def _unacknowledged(warnings: list, data: SubmitIn) -> list[dict]:
        acks = {
            (item.rule_id, item.section, str(item.row_uid) if item.row_uid else None, item.column): item
            for item in data.acknowledged
        }
        missing = []
        for issue in warnings:
            ack = acks.get(issue.key())
            if ack is None or (issue.needs_comment and len((ack.comment or '').strip()) < ACK_COMMENT_MIN):
                missing.append(issue.as_dict())
        return missing

    async def validate_report(self, payload: AccessPayload, report_id: int) -> dict:
        """Saqlamasdan tekshiradi: "Tekshirish" tugmasi va yuborishdan oldingi oyna (ARCHITECTURE.md 10.5)."""
        report = await self._load_report(report_id)
        await self._access(payload, report)
        result = await self._run_rules(report, persist=False)
        _, required = await self._snapshot_and_check(report)
        version = await self.db.get(FormVersion, report.form_version_id)
        return {
            'rules_status': version.rules_status if version else 'none',
            'errors': [issue.as_dict() for issue in result.errors] + required,
            'warnings': [issue.as_dict() for issue in result.warnings],
            'skipped': result.skipped,
        }

    # --- bildirishnomalar (tashkilot kabineti) ---

    async def _require_org_member(self, payload: AccessPayload, organization_id: int) -> None:
        await get_visible_organization(self.db, payload, organization_id)
        if not await self._is_member(payload.user_id, organization_id):
            raise ApiError(403, 'permission_denied', "Faqat tashkilot xodimi uchun")

    async def list_notifications(self, payload: AccessPayload, organization_id: int, unread: bool,
                                 page: int, page_size: int) -> dict:
        await self._require_org_member(payload, organization_id)
        condition = [Notification.organization_id == organization_id]
        if unread:
            condition.append(Notification.is_read.is_(False))
        count = await self.db.scalar(sa.select(sa.func.count(Notification.id)).where(*condition)) or 0
        unread_count = await self.db.scalar(sa.select(sa.func.count(Notification.id)).where(
            Notification.organization_id == organization_id, Notification.is_read.is_(False),
        )) or 0
        items = (await self.db.scalars(
            sa.select(Notification).where(*condition)
            .order_by(Notification.created_at.desc(), Notification.id.desc())
            .offset((page - 1) * page_size).limit(page_size)
        )).all()
        return {
            'results': items, 'count': count, 'unread': unread_count, 'page': page,
            'total_pages': max(1, -(-count // page_size)),
        }

    async def mark_notifications_read(self, payload: AccessPayload, organization_id: int,
                                      ids: Optional[list[int]]) -> dict:
        await self._require_org_member(payload, organization_id)
        query = sa.update(Notification).where(
            Notification.organization_id == organization_id, Notification.is_read.is_(False),
        )
        if ids is not None:
            query = query.where(Notification.id.in_(ids))
        result = await self.execute(
            query.values(is_read=True, read_at=utcnow()).execution_options(synchronize_session=False)
        )
        await self.commit()
        return {'updated': result.rowcount or 0}

    async def withdraw_report(self, payload: AccessPayload, report_id: int) -> dict:
        report = await self._load_report(report_id, for_update=True)
        require_member(await self._access(payload, report))
        if report.status != ReportStatus.SUBMITTED.value:
            raise invalid_status("Faqat yuborilgan va hali inspektor olmagan hisobotni qaytarib olish mumkin")
        previous = transition(report, ReportStatus.DRAFT)
        self._event(report, ReportAction.WITHDRAWN, payload, from_status=previous, to_status=report.status)
        self._notify_organization(report, payload, 'tashkilot tomonidan qaytarib olindi')
        await self.commit()
        return await self._respond(payload, report.id)
