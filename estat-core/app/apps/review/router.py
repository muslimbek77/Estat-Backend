"""
Inspektor tekshiruvi API (frontend uchun: estat-gateway/docs/inspector-api.md). Mantiq `services.py` da.

`/review/...` - faqat inspektor va admin. `/reports/{id}/comments|submissions|diff/` - hisobotni ko'ra oladigan
har kim (tashkilot xodimi ham: qaytarilgan hisobotdagi izohlar va o'z yuborishlari).
"""

import typing as t

from fastapi import APIRouter, Depends, Query, Response, status

from estat_common.jwt import AccessPayload

from resources.permissions import HasRole, IsAuthenticated, Permissions
from resources.throttling import Throttle
from apps.reports.constants import ReportStatus
from apps.reports.schemas import ErrorOut, ReportOut
from . import schemas, services

router = APIRouter(tags=['review'])

Authenticated = t.Annotated[AccessPayload, Depends(Permissions(IsAuthenticated))]
Reviewer = t.Annotated[AccessPayload, Depends(Permissions(HasRole('inspector', 'admin')))]
Service = services.ReviewService.annotated('db')

ERRORS = {
    403: {'model': ErrorOut, 'description': "`permission_denied`: inspektor profili yo'q / nofaol yoki lavozim yetmaydi"},
    404: {'model': ErrorOut, 'description': "`not_found`: topilmadi yoki ish doirangizdan tashqarida"},
    409: {'model': ErrorOut, 'description': "`invalid_status`: hisobot holati bu amalga ruxsat bermaydi"},
    422: {'model': ErrorOut, 'description': '`validation_error` / `rule_violation`'},
}
WRITE_LIMIT = [Depends(Throttle.per_user('120/minute'))]


# --- profil ---

@router.get('/review/me/', response_model=schemas.ReviewerOut, operation_id='review_me', responses=ERRORS)
async def review_me(payload: Reviewer, service: Service):
    """Joriy inspektorning boshqarmasi, hududi, lavozimi va ish doirasi; qaysi qo'shimcha huquqlari bor."""
    return await service.get_me(payload)


@router.get('/review/inspectors/', response_model=list[schemas.InspectorOptionOut],
            operation_id='list_review_inspectors', responses=ERRORS)
async def list_review_inspectors(
        payload: Reviewer, service: Service,
        department_id: t.Annotated[t.Optional[int], Query(description="Faqat admin uchun (boshqalarga - o'z boshqarmasi)")] = None,
):
    """Boshqarmaning faol inspektorlari va ularning hozirgi yuklamasi ("Biriktirish" oynasi). senior / head / admin."""
    return await service.list_inspectors(payload, department_id)


# --- ro'yxat ---

@router.get('/review/summary/', response_model=schemas.SummaryOut, operation_id='review_summary', responses=ERRORS)
async def review_summary(
        payload: Reviewer, service: Service,
        year: t.Optional[int] = None, period_id: t.Optional[int] = None,
        form_id: t.Optional[int] = None, sphere_id: t.Optional[int] = None,
):
    """Dashboard: ish doirasidagi hisobotlar holatlar bo'yicha (jami va har forma bo'yicha)."""
    return await service.get_summary(payload, year=year, period_id=period_id, form_id=form_id, sphere_id=sphere_id)


@router.get('/review/reports/', response_model=schemas.ReviewPageOut, operation_id='list_review_reports',
            responses=ERRORS)
async def list_review_reports(
        payload: Reviewer, service: Service,
        status_: t.Annotated[t.Optional[list[ReportStatus]], Query(
            alias='status', description="Bir nechta: ?status=submitted&status=in_review. Berilmasa - qoralamadan boshqa hammasi",
        )] = None,
        assigned: t.Annotated[t.Optional[t.Literal['me', 'none']], Query(
            description="`me` - menga biriktirilgan, `none` - hech kimga biriktirilmagan",
        )] = None,
        inspector_user_id: t.Optional[int] = None,
        form_id: t.Optional[int] = None, sphere_id: t.Optional[int] = None,
        year: t.Optional[int] = None, period_id: t.Optional[int] = None,
        soato: t.Annotated[t.Optional[str], Query(max_length=14, description="Hudud prefiksi: 1726, 1726264")] = None,
        oked: t.Annotated[t.Optional[str], Query(max_length=5, description="OKED prefiksi")] = None,
        q: t.Annotated[t.Optional[str], Query(max_length=100, description="STIR / OKPO boshi yoki tashkilot nomi")] = None,
        resubmitted: t.Annotated[t.Optional[bool], Query(description="true - qayta yuborilganlar (attempts > 1)")] = None,
        ordering: t.Literal['submitted_at', '-submitted_at', 'updated_at', '-updated_at', 'deadline'] = 'submitted_at',
        page: t.Annotated[int, Query(ge=1)] = 1,
        page_size: t.Annotated[int, Query(ge=1, le=200)] = 25,
):
    """
    Ish doirasidagi hisobotlar. Navbat: `?status=submitted` (eng eskisi birinchi). "Mening hisobotlarim":
    `?status=in_review&assigned=me`.
    """
    return await service.list_reports(
        payload, statuses=status_, assigned=assigned, inspector_user_id=inspector_user_id, form_id=form_id,
        sphere_id=sphere_id, year=year, period_id=period_id, soato=soato, oked=oked, q=q,
        attempts_gt=1 if resubmitted else None, ordering=ordering, page=page, page_size=page_size,
    )


# --- amallar ---

@router.post('/review/reports/assign/', response_model=schemas.AssignOut, operation_id='assign_reports',
             responses=ERRORS, dependencies=WRITE_LIMIT)
async def assign_reports(data: schemas.AssignIn, payload: Reviewer, service: Service):
    """
    Hisobot(lar)ni ko'rib chiqishga olish (`submitted` -> `in_review`). Bir nechtasi birdan; har biri alohida:
    olinmaganlari `failed` da (`not_found`, `out_of_scope`, `already_assigned`, `invalid_status`).
    `inspector_user_id` - boshqa inspektorga biriktirish yoki qayta biriktirish (senior / head / admin).
    """
    return await service.assign(payload, data)


@router.post('/review/reports/{report_id}/unassign/', response_model=ReportOut, operation_id='unassign_report',
             responses=ERRORS, dependencies=WRITE_LIMIT)
async def unassign_report(report_id: int, payload: Reviewer, service: Service):
    """Hisobotni umumiy navbatga qaytarish (`in_review` -> `submitted`). O'ziniki yoki senior / head / admin."""
    return await service.unassign(payload, report_id)


@router.post('/review/reports/{report_id}/accept/', response_model=ReportOut, operation_id='accept_report',
             responses=ERRORS, dependencies=WRITE_LIMIT)
async def accept_report(report_id: int, data: schemas.AcceptIn, payload: Reviewer, service: Service):
    """
    Qabul qilish (`in_review` -> `accepted`). Forma qoidalari qayta tekshiriladi: xato bo'lsa `422 rule_violation`
    (baribir qabul qilish: `ignore_errors: true` + izoh). Ochiq izohlar yopiladi, ko'rsatkichlar analitikaga yoziladi.
    """
    return await service.accept(payload, report_id, data)


@router.post('/review/reports/{report_id}/reject/', response_model=ReportOut, operation_id='reject_report',
             responses=ERRORS, dependencies=WRITE_LIMIT)
async def reject_report(report_id: int, data: schemas.RejectIn, payload: Reviewer, service: Service):
    """Tuzatishga qaytarish (`in_review` -> `rejected`). Sabab majburiy; katak izohlari tashkilotga ko'rinadi."""
    return await service.reject(payload, report_id, data)


@router.post('/review/reports/{report_id}/reopen/', response_model=ReportOut, operation_id='reopen_report',
             responses=ERRORS, dependencies=WRITE_LIMIT)
async def reopen_report(report_id: int, data: schemas.ReopenIn, payload: Reviewer, service: Service):
    """Qabul qilinganni qayta ochish (`accepted` -> `in_review`, ochgan kishiga biriktiriladi). head / admin."""
    return await service.reopen(payload, report_id, data)


# --- katak izohlari ---

@router.get('/reports/{report_id}/comments/', response_model=list[schemas.CommentOut],
            operation_id='list_report_comments', responses=ERRORS)
async def list_report_comments(
        report_id: int, payload: Authenticated, service: Service,
        open_only: t.Annotated[bool, Query(alias='open', description="true - faqat yopilmaganlari")] = False,
):
    """
    Katak izohlari (bo'lim tartibida). Tashkilot xodimi inspektor hozir yozayotganlarini ko'rmaydi: ular hisobot
    qaytarilganda ko'rinadi.
    """
    return await service.list_comments(payload, report_id, open_only)


@router.post('/review/reports/{report_id}/comments/', response_model=schemas.CommentOut,
             status_code=status.HTTP_201_CREATED, operation_id='create_report_comment', responses=ERRORS,
             dependencies=WRITE_LIMIT)
async def create_report_comment(report_id: int, data: schemas.CommentIn, payload: Reviewer, service: Service):
    """Katakka izoh (bo'lim + `row_uid` + ustun). Faqat biriktirilgan inspektor, `in_review` da."""
    return await service.add_comment(payload, report_id, data)


@router.patch('/review/reports/{report_id}/comments/{comment_id}/', response_model=schemas.CommentOut,
              operation_id='update_report_comment', responses=ERRORS, dependencies=WRITE_LIMIT)
async def update_report_comment(report_id: int, comment_id: int, data: schemas.CommentUpdateIn, payload: Reviewer,
                                service: Service):
    """Matnni o'zgartirish (muallif) yoki yopish / qayta ochish (`is_resolved`). `in_review` da."""
    return await service.update_comment(payload, report_id, comment_id, data)


@router.delete('/review/reports/{report_id}/comments/{comment_id}/', status_code=status.HTTP_204_NO_CONTENT,
               operation_id='delete_report_comment', responses=ERRORS, dependencies=WRITE_LIMIT)
async def delete_report_comment(report_id: int, comment_id: int, payload: Reviewer, service: Service):
    """Izohni o'chirish (muallif yoki admin). `in_review` da."""
    await service.delete_comment(payload, report_id, comment_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- yuborishlar ---

@router.get('/reports/{report_id}/submissions/', response_model=list[schemas.SubmissionOut],
            operation_id='list_report_submissions', responses=ERRORS)
async def list_report_submissions(report_id: int, payload: Authenticated, service: Service):
    """Har yuborish: kim, qachon, izohi, tasdiqlangan ogohlantirishlar va tashkilotning ularga izohi."""
    return await service.list_submissions(payload, report_id)


@router.get('/reports/{report_id}/submissions/{attempt}/', response_model=schemas.SubmissionDetailOut,
            operation_id='get_report_submission', responses=ERRORS)
async def get_report_submission(
        report_id: int, attempt: int, payload: Authenticated, service: Service,
        with_data: t.Annotated[bool, Query(description="Bo'limlar ma'lumoti ham (katta bo'lishi mumkin)")] = False,
):
    """Bitta yuborish nusxasi."""
    return await service.get_submission(payload, report_id, attempt, with_data)


@router.get('/reports/{report_id}/diff/', response_model=schemas.DiffOut, operation_id='get_report_diff',
            responses={**ERRORS, 409: {'model': ErrorOut, 'description': '`nothing_to_compare`: bitta yuborish bor'}})
async def get_report_diff(
        report_id: int, payload: Authenticated, service: Service,
        base: t.Annotated[t.Optional[int], Query(ge=1, description="Qaysi urinishdan (standart: target - 1)")] = None,
        target: t.Annotated[t.Optional[str], Query(description="Urinish raqami yoki `current`. Standart: oxirgi urinish")] = None,
):
    """Nima o'zgardi: katak darajasida (`changed`), qo'shilgan va o'chirilgan satrlar."""
    return await service.get_diff(payload, report_id, base, target)
