"""
Inspektor tekshiruvi: navbat, biriktirish, qabul / qaytarish / qayta ochish, katak izohlari, yuborishlar farqi.

Qoidalar (ARCHITECTURE.md 5, 7):
- Kim nimani ko'radi - `access.Reviewer`. Ko'rishga ruxsat bo'lmasa 404, ko'radi-yu amalga huquqi yo'q bo'lsa 403.
- Holat o'tishlari `REPORT_TRANSITIONS` bo'yicha:
    submitted --assign--> in_review --accept--> accepted --reopen--> in_review
                          in_review --reject--> rejected (tashkilot tuzatadi, qayta yuboradi -> submitted)
                          in_review --unassign--> submitted
- Qabul / qaytarish / izoh - faqat biriktirilgan inspektor (yoki admin). Boshqa inspektorga biriktirish va undan
  olib qo'yish - senior / head (o'z boshqarmasida) va admin. Qayta ochish - head va admin.
- Har holat o'zgarishi va inspektor izohi `ReportEvent` ga yoziladi; tegishli amallarda tashkilotga `Notification` yuboriladi.
- Qabul qilinganda sonli kataklar `report_facts` ga yoziladi, qayta ochilganda o'chiriladi.
"""

import math
from typing import Any, Optional

import sqlalchemy as sa
from sqlalchemy.orm import selectinload

from estat_common.i18n import localized
from estat_common.jwt import AccessPayload

from resources.integrations.grpc.clients import inspector_client
from utils.errors import ApiError
from utils.utility import utcnow
from apps.forms.constants import ColumnScope
from apps.forms.models import Form, FormColumn, FormSchedule, FormSection
from apps.organizations.models import Organization
from apps.reports.constants import NotificationKind, NotificationLevel, ReportAction, ReportStatus
from apps.reports.models import Notification, Report, ReportCellComment, ReportRow, ReportSection, ReportSubmission
from apps.reports.services import (
    Access, ReportService, comments_condition, invalid_status, not_found, transition,
)
from .access import Reviewer, get_reviewer, reviewer_from_message
from .facts import delete_facts, write_facts
from .schemas import REVIEW_COMMENT_MIN, AcceptIn, AssignIn, CommentIn, CommentUpdateIn, RejectIn, ReopenIn

REVIEW_STATUSES = (ReportStatus.SUBMITTED, ReportStatus.IN_REVIEW, ReportStatus.REJECTED, ReportStatus.ACCEPTED)
ORDERINGS = {
    'submitted_at': (Report.submitted_at.asc().nulls_last(), Report.id.asc()),
    '-submitted_at': (Report.submitted_at.desc().nulls_last(), Report.id.desc()),
    'updated_at': (Report.updated_at.asc(), Report.id.asc()),
    '-updated_at': (Report.updated_at.desc(), Report.id.desc()),
    'deadline': (FormSchedule.deadline.asc().nulls_last(), Report.id.asc()),
}


def forbidden(detail: str) -> ApiError:
    return ApiError(403, 'permission_denied', detail)


class ReviewService(ReportService):

    # --- umumiy ---

    async def _reviewer(self, payload: AccessPayload) -> Reviewer:
        reviewer = await get_reviewer(self.request, payload)
        if reviewer is None:
            raise forbidden("Faqat faol inspektor yoki admin uchun")
        return reviewer

    async def _review_target(self, payload: AccessPayload, report_id: int) -> tuple[Report, Reviewer]:
        """Hisobot (qulflangan) va inspektor. Ko'ra olmasa - 404."""
        reviewer = await self._reviewer(payload)
        report = await self._load_report(report_id, for_update=True)
        if not reviewer.covers_report(report):
            raise not_found()
        return report, reviewer

    @staticmethod
    def _require_assignee(report: Report, reviewer: Reviewer) -> None:
        if report.status != ReportStatus.IN_REVIEW.value:
            raise invalid_status(f"Hisobot '{report.status}' holatida: avval uni o'zingizga oling")
        if report.inspector_user_id != reviewer.user_id and not reviewer.is_admin:
            raise forbidden("Hisobot boshqa inspektorga biriktirilgan")

    def _review_event(self, report: Report, action: ReportAction, payload: AccessPayload, previous: Optional[str],
                      comment: Optional[str] = None, data: Optional[dict] = None) -> None:
        self._event(report, action, payload, from_status=previous, to_status=report.status, comment=comment, data=data)

    async def _notify(self, report: Report, payload: AccessPayload, level: NotificationLevel, text: str,
                      comment: Optional[str] = None) -> None:
        name = (await self._user_ref(payload.user_id) or {}).get('full_name')
        who = f"inspektor {name}" if name and payload.role == 'inspector' else 'inspektor'
        period = report.period.name_uz if report.period else ''
        message = f"{report.form.code} ({report.year}, {period}) hisobotingiz {who} tomonidan {text}."
        if comment:
            message += f"\n{comment}"
        self.add(Notification(
            organization_id=report.organization_id, report_id=report.id, kind=NotificationKind.REPORT_STATUS.value,
            level=level.value, title=f"{report.form.code}: {text}", message=message, sender_user_id=payload.user_id,
        ))

    def _reviewer_out(self, reviewer: Reviewer) -> dict:
        return {
            'user_id': reviewer.user_id, 'is_admin': reviewer.is_admin, 'department_id': reviewer.department_id,
            'department_name': reviewer.department_name,
            'region_code': None if reviewer.is_central else reviewer.region_code,
            'is_central': reviewer.is_central, 'position': reviewer.position,
            'scopes': [scope.__dict__ for scope in reviewer.scopes],
            'can_assign_others': reviewer.can_assign_others, 'can_reopen': reviewer.can_reopen,
        }

    # --- R1: profil va hamkasblar ---

    async def get_me(self, payload: AccessPayload) -> dict:
        return self._reviewer_out(await self._reviewer(payload))

    async def list_inspectors(self, payload: AccessPayload, department_id: Optional[int]) -> list[dict]:
        reviewer = await self._reviewer(payload)
        if not reviewer.can_assign_others:
            raise forbidden("Ro'yxat faqat senior / head / admin uchun")
        if not reviewer.is_admin:
            department_id = reviewer.department_id
        if department_id is None:
            raise ApiError(422, 'validation_error', "department_id berilishi kerak", errors=[
                {'loc': ['query', 'department_id'], 'msg': 'majburiy', 'type': 'missing'},
            ])
        inspectors = await inspector_client.list_department(department_id)
        ids = [item.user_id for item in inspectors]
        names = await self._user_refs(ids)
        load = dict((await self.execute(
            sa.select(Report.inspector_user_id, sa.func.count())
            .where(Report.status == ReportStatus.IN_REVIEW.value, Report.inspector_user_id.in_(ids))
            .group_by(Report.inspector_user_id)
        )).all()) if ids else {}
        return [
            {'user_id': item.user_id, 'full_name': names.get(item.user_id, {}).get('full_name'),
             'position': item.position, 'in_review': load.get(item.user_id, 0)}
            for item in inspectors
        ]

    # --- R2: ro'yxat va hisoblagichlar ---

    @staticmethod
    def _filters(reviewer: Reviewer, *, form_id=None, sphere_id=None, year=None, period_id=None) -> list:
        conditions = [Report.status != ReportStatus.DRAFT.value, reviewer.condition()]
        if form_id is not None:
            conditions.append(Report.form_id == form_id)
        if sphere_id is not None:
            conditions.append(Form.sphere_id == sphere_id)
        if year is not None:
            conditions.append(Report.year == year)
        if period_id is not None:
            conditions.append(Report.period_id == period_id)
        return conditions

    async def get_summary(self, payload: AccessPayload, *, year=None, period_id=None, form_id=None,
                          sphere_id=None) -> dict:
        reviewer = await self._reviewer(payload)
        mine = sa.func.count().filter(
            Report.status == ReportStatus.IN_REVIEW.value, Report.inspector_user_id == reviewer.user_id,
        )
        rows = (await self.execute(
            sa.select(Form, Report.status, sa.func.count(), mine)
            .join(Form, Form.id == Report.form_id)
            .where(*self._filters(reviewer, form_id=form_id, sphere_id=sphere_id, year=year, period_id=period_id))
            .group_by(Form.id, Report.status)
        )).all()
        empty = {status.value: 0 for status in REVIEW_STATUSES} | {'mine': 0}
        total = dict(empty)
        by_form: dict[int, dict] = {}
        for form, status, count, mine_count in rows:
            item = by_form.setdefault(form.id, {
                **empty, 'form_id': form.id, 'form_code': form.code, 'form_name': localized(form, 'name', self.lang),
                '_order': (form.order, form.code),
            })
            item[status] += count
            item['mine'] += mine_count
            total[status] += count
            total['mine'] += mine_count
        forms = sorted(by_form.values(), key=lambda item: item.pop('_order'))
        return {'total': total, 'by_form': forms}

    async def list_reports(
            self, payload: AccessPayload, *, statuses: Optional[list[ReportStatus]] = None,
            assigned: Optional[str] = None, inspector_user_id: Optional[int] = None,
            form_id=None, sphere_id=None, year=None, period_id=None,
            soato: Optional[str] = None, oked: Optional[str] = None, q: Optional[str] = None,
            attempts_gt: Optional[int] = None, ordering: str = 'submitted_at', page: int = 1, page_size: int = 25,
    ) -> dict:
        reviewer = await self._reviewer(payload)
        conditions = self._filters(reviewer, form_id=form_id, sphere_id=sphere_id, year=year, period_id=period_id)
        if statuses:
            conditions.append(Report.status.in_([status.value for status in statuses]))
        if assigned == 'me':
            conditions.append(Report.inspector_user_id == reviewer.user_id)
        elif assigned == 'none':
            conditions.append(Report.inspector_user_id.is_(None))
        if inspector_user_id is not None:
            conditions.append(Report.inspector_user_id == inspector_user_id)
        if soato:
            conditions.append(Report.soato.startswith(soato.strip(), autoescape=True))
        if oked:
            conditions.append(Report.oked.startswith(oked.strip(), autoescape=True))
        if attempts_gt is not None:
            conditions.append(Report.attempts > attempts_gt)
        if q and q.strip():
            text = q.strip()
            pattern = '%' + text.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'
            conditions.append(sa.or_(
                Organization.inn.startswith(text, autoescape=True),
                Organization.okpo.startswith(text, autoescape=True),
                Organization.name.ilike(pattern, escape='\\'),
            ))

        base = (
            sa.select(Report)
            .join(Form, Form.id == Report.form_id)
            .join(Organization, Organization.id == Report.organization_id)
            .outerjoin(FormSchedule, sa.and_(
                FormSchedule.form_id == Report.form_id, FormSchedule.year == Report.year,
                FormSchedule.period_id == Report.period_id,
            ))
            .where(*conditions)
        )
        count = await self.db.scalar(sa.select(sa.func.count()).select_from(base.with_only_columns(Report.id).subquery()))
        reports = (await self.db.scalars(
            base.options(selectinload(Report.form), selectinload(Report.period), selectinload(Report.organization))
            .order_by(*ORDERINGS.get(ordering, ORDERINGS['submitted_at']))
            .offset((page - 1) * page_size).limit(page_size)
        )).all()

        ids = [report.id for report in reports]
        deadlines = {
            (form_id_, year_, period_id_): deadline
            for form_id_, year_, period_id_, deadline in (await self.execute(
                sa.select(FormSchedule.form_id, FormSchedule.year, FormSchedule.period_id, FormSchedule.deadline)
                .where(sa.tuple_(FormSchedule.form_id, FormSchedule.year, FormSchedule.period_id).in_(
                    {(report.form_id, report.year, report.period_id) for report in reports}
                ))
            )).all()
        } if reports else {}
        open_comments = dict((await self.execute(
            sa.select(ReportSection.report_id, sa.func.count(ReportCellComment.id))
            .join(ReportRow, ReportRow.report_section_id == ReportSection.id)
            .join(ReportCellComment, ReportCellComment.row_id == ReportRow.id)
            .where(ReportSection.report_id.in_(ids), ReportCellComment.is_resolved.is_(False))
            .group_by(ReportSection.report_id)
        )).all()) if ids else {}
        names = await self._user_refs(report.inspector_user_id for report in reports)

        results = []
        for report in reports:
            deadline = deadlines.get((report.form_id, report.year, report.period_id))
            results.append({
                'id': report.id, 'status': report.status, 'attempts': report.attempts, 'year': report.year,
                'period': report.period,
                'form': {'id': report.form.id, 'code': report.form.code,
                         'name': localized(report.form, 'name', self.lang), 'sphere_id': report.form.sphere_id},
                'organization': {'id': report.organization.id, 'inn': report.organization.inn,
                                 'okpo': report.organization.okpo, 'name': report.organization.name},
                'soato': report.soato, 'oked': report.oked, 'deadline': deadline,
                'is_late': bool(deadline and report.submitted_at and report.submitted_at.date() > deadline),
                'submitted_at': report.submitted_at, 'assigned_at': report.assigned_at,
                'reviewed_at': report.reviewed_at,
                'inspector': names.get(report.inspector_user_id) if report.inspector_user_id else None,
                'open_comments': open_comments.get(report.id, 0),
            })
        return {'results': results, 'count': count, 'page': page,
                'total_pages': max(1, math.ceil(count / page_size))}

    # --- R3: biriktirish ---

    async def _target_reviewer(self, reviewer: Reviewer, user_id: Optional[int]) -> Reviewer:
        if user_id is None or user_id == reviewer.user_id:
            return reviewer
        if not reviewer.can_assign_others:
            raise forbidden("Boshqa inspektorga faqat senior / head / admin biriktira oladi")
        message = await inspector_client.get_by_user(user_id)
        if message is None or not message.is_active:
            raise ApiError(422, 'validation_error', "Bunday faol inspektor yo'q", errors=[
                {'loc': ['body', 'inspector_user_id'], 'msg': "faol inspektor emas", 'type': 'value_error'},
            ])
        if not reviewer.is_admin and message.department_id != reviewer.department_id:
            raise forbidden("Faqat o'z boshqarmangiz inspektoriga biriktira olasiz")
        return reviewer_from_message(message)

    async def assign(self, payload: AccessPayload, data: AssignIn) -> dict:
        reviewer = await self._reviewer(payload)
        target = await self._target_reviewer(reviewer, data.inspector_user_id)
        assigned: list[int] = []
        failed: list[dict] = []
        # Bir xil tartibda qulflanadi: ikki inspektor bir vaqtda bir nechta hisobot olsa deadlock bo'lmasin
        for report_id in sorted(set(data.report_ids)):
            report = await self.db.scalar(
                sa.select(Report).where(Report.id == report_id)
                .options(selectinload(Report.form), selectinload(Report.period))
                .with_for_update(of=Report)
            )
            if report is None or not reviewer.covers_report(report):
                failed.append({'id': report_id, 'code': 'not_found', 'detail': 'Hisobot topilmadi'})
                continue
            if not target.covers_report(report):
                failed.append({'id': report_id, 'code': 'out_of_scope',
                               'detail': "Hisobot inspektorning ish doirasidan tashqarida"})
                continue
            if report.status == ReportStatus.IN_REVIEW.value:
                if report.inspector_user_id == target.user_id:
                    failed.append({'id': report_id, 'code': 'already_assigned', 'detail': 'Allaqachon biriktirilgan'})
                    continue
                if not reviewer.can_assign_others:
                    failed.append({'id': report_id, 'code': 'invalid_status',
                                   'detail': "Hisobotni boshqa inspektor ko'rib chiqmoqda"})
                    continue
                previous = report.status
                data_event = {
                    'inspector_user_id': target.user_id,
                    'previous_inspector_user_id': report.inspector_user_id,
                }
                notification_text = 'boshqa inspektorga qayta biriktirildi'
            elif report.status == ReportStatus.SUBMITTED.value:
                previous = transition(report, ReportStatus.IN_REVIEW)
                data_event = {'inspector_user_id': target.user_id}
                notification_text = "ko'rib chiqish uchun olindi"
            else:
                failed.append({'id': report_id, 'code': 'invalid_status',
                               'detail': f"Hisobot '{report.status}' holatida"})
                continue
            report.inspector_user_id = target.user_id
            report.assigned_at = utcnow()
            self._review_event(report, ReportAction.ASSIGNED, payload, previous, data=data_event)
            # Tashkilot birinchi biriktirish va inspektor almashishi haqida xabardor bo'ladi.
            await self._notify(report, payload, NotificationLevel.INFO, notification_text)
            assigned.append(report_id)
        await self.commit()
        return {'assigned': assigned, 'failed': failed}

    async def unassign(self, payload: AccessPayload, report_id: int) -> dict:
        report, reviewer = await self._review_target(payload, report_id)
        if report.status != ReportStatus.IN_REVIEW.value:
            raise invalid_status(f"Hisobot '{report.status}' holatida: faqat ko'rib chiqilayotganini qaytarish mumkin")
        if report.inspector_user_id != reviewer.user_id:
            if not reviewer.can_assign_others:
                raise forbidden("Hisobot boshqa inspektorga biriktirilgan")
            if not reviewer.is_admin and report.inspector_user_id:
                owner = await inspector_client.get_by_user(report.inspector_user_id)
                if owner is not None and owner.department_id != reviewer.department_id:
                    raise forbidden("Hisobot boshqa boshqarma inspektoriga biriktirilgan")
        inspector = report.inspector_user_id
        previous = transition(report, ReportStatus.SUBMITTED)
        report.inspector_user_id = None
        report.assigned_at = None
        self._review_event(report, ReportAction.UNASSIGNED, payload, previous,
                           data={'previous_inspector_user_id': inspector})
        await self._notify(report, payload, NotificationLevel.INFO, 'umumiy navbatga qaytarildi')
        await self.commit()
        return await self._respond(payload, report.id)

    # --- R4: qaror ---

    async def accept(self, payload: AccessPayload, report_id: int, data: AcceptIn) -> dict:
        report, reviewer = await self._review_target(payload, report_id)
        self._require_assignee(report, reviewer)
        result = await self._run_rules(report, persist=False)
        _, required = await self._snapshot_and_check(report)
        errors = [issue.as_dict() for issue in result.errors] + required
        if errors and not data.ignore_errors:
            raise ApiError(422, 'rule_violation',
                           f"Hisobotda {len(errors)} ta xato bor. Baribir qabul qilish uchun ignore_errors=true va izoh",
                           errors=errors)
        if errors and len((data.comment or '').strip()) < REVIEW_COMMENT_MIN:
            raise ApiError(422, 'validation_error',
                           f"Xatoli hisobotni qabul qilishda izoh majburiy (kamida {REVIEW_COMMENT_MIN} belgi)")

        previous = transition(report, ReportStatus.ACCEPTED)
        report.reviewed_at = utcnow()
        report.review_comment = data.comment
        # Qabul qilingan hisobotda ochiq izoh qolmaydi
        await self.execute(
            sa.update(ReportCellComment)
            .where(ReportCellComment.is_resolved.is_(False), ReportCellComment.row_id.in_(
                sa.select(ReportRow.id).join(ReportSection, ReportSection.id == ReportRow.report_section_id)
                .where(ReportSection.report_id == report.id)
            ))
            .values(is_resolved=True, updated_at=utcnow())
            .execution_options(synchronize_session=False)
        )
        facts = await write_facts(self.db, report)
        self._review_event(report, ReportAction.ACCEPTED, payload, previous, comment=data.comment,
                           data={'facts': facts, **({'ignored_errors': len(errors)} if errors else {})})
        await self._notify(report, payload, NotificationLevel.SUCCESS, 'qabul qilindi', data.comment)
        await self.commit()
        return await self._respond(payload, report.id)

    async def reject(self, payload: AccessPayload, report_id: int, data: RejectIn) -> dict:
        report, reviewer = await self._review_target(payload, report_id)
        self._require_assignee(report, reviewer)
        open_count = await self.db.scalar(
            sa.select(sa.func.count(ReportCellComment.id))
            .join(ReportRow, ReportRow.id == ReportCellComment.row_id)
            .join(ReportSection, ReportSection.id == ReportRow.report_section_id)
            .where(ReportSection.report_id == report.id, ReportCellComment.is_resolved.is_(False))
        ) or 0
        previous = transition(report, ReportStatus.REJECTED)
        report.reviewed_at = utcnow()
        report.review_comment = data.comment
        self._review_event(report, ReportAction.REJECTED, payload, previous, comment=data.comment,
                           data={'open_comments': open_count})
        await self._notify(report, payload, NotificationLevel.DANGER, 'qaytarildi', data.comment)
        await self.commit()
        return await self._respond(payload, report.id)

    async def reopen(self, payload: AccessPayload, report_id: int, data: ReopenIn) -> dict:
        report, reviewer = await self._review_target(payload, report_id)
        if not reviewer.can_reopen:
            raise forbidden("Qabul qilingan hisobotni faqat bo'lim rahbari (head) yoki admin qayta ochadi")
        if report.status != ReportStatus.ACCEPTED.value:
            raise invalid_status("Faqat qabul qilingan hisobotni qayta ochish mumkin")
        previous_inspector = report.inspector_user_id
        previous = transition(report, ReportStatus.IN_REVIEW)
        report.inspector_user_id = reviewer.user_id
        report.assigned_at = utcnow()
        await delete_facts(self.db, report)
        self._review_event(report, ReportAction.REOPENED, payload, previous, comment=data.comment,
                           data={'previous_inspector_user_id': previous_inspector})
        await self._notify(report, payload, NotificationLevel.WARNING, "qayta ko'rib chiqishga ochildi", data.comment)
        await self.commit()
        return await self._respond(payload, report.id)

    # --- R5: katak izohlari ---

    async def _comment_rows(self, report: Report, access: Access, *, open_only: bool,
                            comment_id: Optional[int] = None) -> list[dict]:
        query = (
            sa.select(ReportCellComment, ReportRow, FormSection.code, ReportRow.parent_id)
            .join(ReportRow, ReportRow.id == ReportCellComment.row_id)
            .join(ReportSection, ReportSection.id == ReportRow.report_section_id)
            .join(FormSection, FormSection.id == ReportSection.form_section_id)
            .where(comments_condition(report, access))
            .order_by(FormSection.order, ReportCellComment.created_at, ReportCellComment.id)
        )
        if open_only:
            query = query.where(ReportCellComment.is_resolved.is_(False))
        if comment_id is not None:
            query = query.where(ReportCellComment.id == comment_id)
        rows = (await self.execute(query)).all()
        authors = await self._user_refs(comment.author_user_id for comment, *_ in rows)
        return [
            {'id': comment.id, 'section': section, 'row_uid': row.row_uid, 'row_code': row.row_code,
             'column': comment.column, 'comment': comment.comment,
             'author': authors.get(comment.author_user_id) if comment.author_user_id else None,
             'is_resolved': comment.is_resolved, 'created_at': comment.created_at, 'updated_at': comment.updated_at}
            for comment, row, section, _parent in rows
        ]

    async def list_comments(self, payload: AccessPayload, report_id: int, open_only: bool) -> list[dict]:
        report = await self._load_report(report_id)
        access = await self._access(payload, report)
        return await self._comment_rows(report, access, open_only=open_only)

    async def add_comment(self, payload: AccessPayload, report_id: int, data: CommentIn) -> dict:
        report, reviewer = await self._review_target(payload, report_id)
        self._require_assignee(report, reviewer)
        found = (await self.execute(
            sa.select(ReportRow, FormSection.id)
            .join(ReportSection, ReportSection.id == ReportRow.report_section_id)
            .join(FormSection, FormSection.id == ReportSection.form_section_id)
            .where(ReportSection.report_id == report.id, FormSection.code == data.section,
                   ReportRow.row_uid == data.row_uid)
        )).first()
        if found is None:
            raise not_found("Bo'lim yoki satr topilmadi")
        row, form_section_id = found
        scope = ColumnScope.CHILD.value if row.parent_id else ColumnScope.ROW.value
        column_exists = await self.db.scalar(sa.select(sa.exists().where(
            FormColumn.section_id == form_section_id, FormColumn.key == data.column, FormColumn.scope == scope,
        )))
        if not column_exists:
            raise ApiError(422, 'validation_error', "Bu bo'limda bunday ustun yo'q", errors=[
                {'loc': ['body', 'column'], 'msg': "noma'lum ustun", 'type': 'value_error'},
            ])
        comment = ReportCellComment(row_id=row.id, column=data.column, comment=data.comment.strip(),
                                    author_user_id=payload.user_id)
        self.add(comment)
        await self.flush()
        self._event(report, ReportAction.COMMENTED, payload, comment=comment.comment, data={
            'comment_id': comment.id, 'section': data.section, 'row_uid': str(data.row_uid), 'column': data.column,
        })
        await self._notify(report, payload, NotificationLevel.INFO, 'katakka izoh qoldirildi', comment.comment)
        await self.commit()
        return (await self._comment_rows(report, Access(is_member=False, reviewer=reviewer), open_only=False,
                                         comment_id=comment.id))[0]

    async def _own_comment(self, report: Report, comment_id: int) -> ReportCellComment:
        comment = await self.db.scalar(
            sa.select(ReportCellComment)
            .join(ReportRow, ReportRow.id == ReportCellComment.row_id)
            .join(ReportSection, ReportSection.id == ReportRow.report_section_id)
            .where(ReportCellComment.id == comment_id, ReportSection.report_id == report.id)
        )
        if comment is None:
            raise not_found('Izoh topilmadi')
        return comment

    async def update_comment(self, payload: AccessPayload, report_id: int, comment_id: int,
                             data: CommentUpdateIn) -> dict:
        report, reviewer = await self._review_target(payload, report_id)
        self._require_assignee(report, reviewer)
        comment = await self._own_comment(report, comment_id)
        if data.comment is not None:
            if comment.author_user_id != payload.user_id and not reviewer.is_admin:
                raise forbidden("Izoh matnini faqat muallifi o'zgartiradi")
            comment.comment = data.comment.strip()
        if data.is_resolved is not None:
            comment.is_resolved = data.is_resolved
        comment.updated_at = utcnow()
        await self.commit()
        return (await self._comment_rows(report, Access(is_member=False, reviewer=reviewer), open_only=False,
                                         comment_id=comment.id))[0]

    async def delete_comment(self, payload: AccessPayload, report_id: int, comment_id: int) -> None:
        report, reviewer = await self._review_target(payload, report_id)
        self._require_assignee(report, reviewer)
        comment = await self._own_comment(report, comment_id)
        if comment.author_user_id != payload.user_id and not reviewer.is_admin:
            raise forbidden("Izohni faqat muallifi o'chiradi")
        await self.db.delete(comment)
        await self.commit()

    # --- R6: yuborishlar va farq ---

    @staticmethod
    def _acknowledgements(snapshot: dict) -> list[dict]:
        acks = {
            (item.get('rule_id'), item.get('section'), item.get('row_uid'), item.get('column')): item
            for item in snapshot.get('_acknowledged') or []
        }
        result = []
        for issue in snapshot.get('_warnings') or []:
            ack = acks.get((issue.get('rule_id'), issue.get('section'), issue.get('row_uid'), issue.get('column')))
            result.append({
                'rule_id': issue.get('rule_id'), 'no': issue.get('no'), 'section': issue.get('section'),
                'row_uid': issue.get('row_uid'), 'row_code': issue.get('row_code'), 'column': issue.get('column'),
                'message': issue.get('message') or '', 'comment': (ack or {}).get('comment'),
            })
        return result

    def _submission_out(self, item: ReportSubmission, users: dict) -> dict:
        snapshot = item.snapshot or {}
        return {
            'attempt': item.attempt, 'created_at': item.created_at,
            'submitted_by': users.get(item.submitted_by_user_id) if item.submitted_by_user_id else None,
            'comment': snapshot.get('_comment'), 'warnings': self._acknowledgements(snapshot),
        }

    async def list_submissions(self, payload: AccessPayload, report_id: int) -> list[dict]:
        report = await self._load_report(report_id)
        await self._access(payload, report)
        items = (await self.db.scalars(
            sa.select(ReportSubmission).where(ReportSubmission.report_id == report.id)
            .order_by(ReportSubmission.attempt)
        )).all()
        users = await self._user_refs(item.submitted_by_user_id for item in items)
        return [self._submission_out(item, users) for item in items]

    async def _submission(self, report: Report, attempt: int) -> ReportSubmission:
        item = await self.db.scalar(sa.select(ReportSubmission).where(
            ReportSubmission.report_id == report.id, ReportSubmission.attempt == attempt,
        ))
        if item is None:
            raise not_found(f"{attempt}-urinish topilmadi")
        return item

    async def get_submission(self, payload: AccessPayload, report_id: int, attempt: int, with_data: bool) -> dict:
        report = await self._load_report(report_id)
        await self._access(payload, report)
        item = await self._submission(report, attempt)
        users = await self._user_refs([item.submitted_by_user_id])
        snapshot = item.snapshot or {}
        return {
            **self._submission_out(item, users),
            'section_versions': snapshot.get('_section_versions') or {},
            'data': {key: value for key, value in snapshot.items() if not key.startswith('_')} if with_data else None,
        }

    async def get_diff(self, payload: AccessPayload, report_id: int, base: Optional[int],
                       target: Optional[str]) -> dict:
        """
        Ikki holat farqi. Standart: oxirgi yuborish oldingisi bilan (inspektor "nima tuzatildi" ni ko'radi).
        `target=current` - oxirgi yuborishdan keyin hozirgacha o'zgargan (tashkilot qaytarilgandan keyin).
        """
        report = await self._load_report(report_id)
        await self._access(payload, report)
        last = report.attempts
        if target in (None, ''):
            target_value: Any = last
        elif target == 'current':
            target_value = 'current'
        else:
            try:
                target_value = int(target)
            except ValueError:
                raise ApiError(422, 'validation_error', "target - urinish raqami yoki 'current'")
        if base is None:
            base = last if target_value == 'current' else (target_value - 1)
        if base < 1 or (target_value != 'current' and target_value <= base):
            raise ApiError(409, 'nothing_to_compare', "Solishtirish uchun kamida ikki holat kerak")

        base_snapshot = (await self._submission(report, base)).snapshot or {}
        if target_value == 'current':
            target_snapshot, _ = await self._snapshot_and_check(report)
        else:
            target_snapshot = (await self._submission(report, target_value)).snapshot or {}

        changed, added, removed = [], [], []
        sections = [key for key in dict.fromkeys([*base_snapshot, *target_snapshot]) if not key.startswith('_')]
        for section in sections:
            before = {row.get('uid'): row for row in base_snapshot.get(section) or []}
            after = {row.get('uid'): row for row in target_snapshot.get(section) or []}
            for uid, row in after.items():
                old = before.get(uid)
                if old is None:
                    added.append(self._row_change(section, row))
                    continue
                old_values, new_values = old.get('values') or {}, row.get('values') or {}
                for key in sorted(set(old_values) | set(new_values), key=self._column_order):
                    if old_values.get(key) != new_values.get(key):
                        changed.append({
                            'section': section, 'row_uid': uid, 'row_code': row.get('code'),
                            'parent_uid': row.get('parent'), 'column': key,
                            'before': old_values.get(key), 'after': new_values.get(key),
                        })
            removed += [self._row_change(section, row) for uid, row in before.items() if uid not in after]
        return {'base': base, 'target': target_value, 'changed': changed, 'added_rows': added,
                'removed_rows': removed}

    @staticmethod
    def _column_order(key: str):
        digits = ''.join(ch for ch in key if ch.isdigit())
        return (int(digits) if digits else 0, key)

    @staticmethod
    def _row_change(section: str, row: dict) -> dict:
        return {'section': section, 'row_uid': row.get('uid'), 'row_code': row.get('code'),
                'parent_uid': row.get('parent'), 'values': row.get('values') or {}}
