"""
Hisobot to'ldirish API (frontend talablari: estat-gateway/backend-forms-api.md T4-T7). Mantiq `services.py` da.

Xato javoblari umumiy formatda: {"code": ..., "detail": ..., "errors": [...]} (ARCHITECTURE.md 8-bo'lim).
"""

import typing as t

from fastapi import APIRouter, Depends, Header, Query, Response, status

from estat_common.jwt import AccessPayload

from resources.permissions import IsAuthenticated, Permissions
from resources.throttling import Throttle
from . import schemas, services

router = APIRouter(tags=['reports'])

Authenticated = t.Annotated[AccessPayload, Depends(Permissions(IsAuthenticated))]
Service = services.ReportService.annotated('db')

ERRORS = {
    403: {'model': schemas.ErrorOut, 'description': '`permission_denied`: faqat tashkilot xodimi'},
    404: {'model': schemas.ErrorOut, 'description': '`not_found`: topilmadi yoki ko\'rishga ruxsat yo\'q'},
    409: {'model': schemas.ErrorOut, 'description': '`invalid_status`: hisobot holati yoki davr bu amalga ruxsat bermaydi'},
    422: {'model': schemas.ErrorOut, 'description': '`validation_error` / `rule_violation`: `errors` da katak darajasidagi xatolar'},
}


@router.post(
    '/organizations/{organization_id}/reports/',
    response_model=schemas.ReportOut,
    status_code=status.HTTP_201_CREATED,
    operation_id='create_report',
    responses={200: {'model': schemas.ReportOut, 'description': 'Hisobot avval yaratilgan: mavjudi qaytdi'}, **ERRORS},
    dependencies=[Depends(Throttle.per_user('60/minute'))],
)
async def create_report(organization_id: int, data: schemas.ReportCreateIn, payload: Authenticated,
                        service: Service, response: Response):
    """
    Hisobotni yaratadi (tashkilot + forma + yil + davr). Bor bo'lsa yangisini yaratmaydi, borini `200` bilan
    qaytaradi - bir xil so'rov ikki marta kelsa ham bitta hisobot bo'ladi.

    Yaratilganda barcha bo'limlar va belgilangan satrlar tayyorlanadi (satr kodi va oldindan berilgan qiymatlar
    bilan), versiya - formaning shu yil uchun e'lon qilingan versiyasi.
    """
    result, created = await service.create_report(payload, organization_id, data)
    if not created:
        response.status_code = status.HTTP_200_OK
    return result


@router.get('/reports/{report_id}/', response_model=schemas.ReportOut, operation_id='get_report', responses=ERRORS)
async def get_report(report_id: int, payload: Authenticated, service: Service):
    """Hisobot: holati, bo'limlar versiyasi, joriy foydalanuvchi bajara oladigan amallar (`allowed_actions`)."""
    return await service.get_report(payload, report_id)


@router.get(
    '/reports/{report_id}/events/',
    response_model=t.List[schemas.ReportEventOut],
    operation_id='list_report_events',
    responses=ERRORS,
)
async def list_report_events(report_id: int, payload: Authenticated, service: Service):
    """
    Hisobot tarixi (eskidan yangiga): yaratildi, saqlandi, yuborildi, qaytarib olindi, inspektor oldi, qabul /
    rad etildi, izoh. Ism-familiya estat-auth'dan. Bir xodimning bir bo'limdagi 15 daqiqa ichidagi saqlashlari
    bitta `updated` yozuvi.
    """
    return await service.get_events(payload, report_id)


@router.get(
    '/reports/{report_id}/sections/{section_code}/',
    response_model=schemas.SectionDataOut,
    operation_id='get_report_section',
    responses=ERRORS,
)
async def get_report_section(report_id: int, section_code: str, payload: Authenticated, service: Service,
                             response: Response):
    """Bo'lim satrlari va qiymatlari. `ETag` - bo'lim versiyasi: saqlashda `If-Match` ga qo'yiladi."""
    result = await service.get_section(payload, report_id, section_code)
    response.headers['ETag'] = f'"{result["version"]}"'
    response.headers['Cache-Control'] = 'no-store'
    return result


@router.put(
    '/reports/{report_id}/sections/{section_code}/',
    response_model=schemas.SectionDataOut,
    operation_id='save_report_section',
    responses={
        **ERRORS,
        412: {'model': schemas.ErrorOut, 'description': "`version_conflict`: bo'limni boshqa xodim o'zgartirgan. "
                                                        "Javobda `current` - bo'limning joriy holati, `ETag` - joriy versiya"},
        428: {'model': schemas.ErrorOut, 'description': '`precondition_required`: If-Match berilmagan'},
    },
    dependencies=[Depends(Throttle.per_user('120/minute'))],
)
async def save_report_section(
        report_id: int, section_code: str, data: schemas.SectionDataIn, payload: Authenticated, service: Service,
        response: Response,
        if_match: t.Annotated[t.Optional[str], Header(description="Bo'limning oxirgi olingan ETag qiymati")] = None,
):
    """
    Bo'limning barcha satrlarini yozadi (to'liq almashtirish).

    - Belgilangan satrlar `row_uid` bo'yicha (yuborilmagani o'zgarishsiz qoladi). Yangi `row_uid` faqat dinamik
      bo'limda yoki ichki satr (`parent_uid`) uchun qabul qilinadi; so'rovda yo'q dinamik satr o'chiriladi.
    - Qiymat ustun turi bo'yicha tekshiriladi va keltiriladi ("1 250,5" -> 1250.5). Yopiq katakka qiymat - xato,
      `readonly` katak va satr kodi ustunini server o'zi yozadi.
    - Versiya faqat qiymatlar o'zgarganda oshadi; javobda yangi `ETag`.
    """
    result = await service.save_section(payload, report_id, section_code, data.rows, if_match)
    response.headers['ETag'] = f'"{result["version"]}"'
    return result


@router.post(
    '/reports/{report_id}/submit/',
    response_model=schemas.ReportOut,
    operation_id='submit_report',
    responses={
        **ERRORS,
        412: {'model': schemas.ErrorOut, 'description': "`version_conflict`: `errors` da o'zgargan bo'limlar"},
    },
    dependencies=[Depends(Throttle.per_user('30/minute'))],
)
async def submit_report(report_id: int, data: schemas.SubmitIn, payload: Authenticated, service: Service):
    """
    Hisobotni inspektorga yuboradi (`draft` / `rejected` -> `submitted`).

    `section_versions` da yuboruvchi ko'rgan versiyalar: saqlangan har bir bo'lim bo'lishi va joriy versiyaga teng
    bo'lishi kerak, aks holda `412`. Forma qoidalari (yoki majburiy kataklar) buzilsa `422 rule_violation`.
    Ogohlantirishlar `acknowledged` da tasdiqlanmagan bo'lsa `422 warnings_not_acknowledged`.
    Har yuborishda to'liq nusxa saqlanadi (`attempts` oshadi).
    """
    return await service.submit_report(payload, report_id, data)


@router.post(
    '/reports/{report_id}/validate/',
    response_model=schemas.ValidationOut,
    operation_id='validate_report',
    responses=ERRORS,
    dependencies=[Depends(Throttle.per_user('30/minute'))],
)
async def validate_report(report_id: int, payload: Authenticated, service: Service):
    """
    Hisobotni saqlamasdan forma qoidalari bo'yicha tekshiradi ("Tekshirish" tugmasi, yuborishdan oldingi oyna).

    Avto kataklar (calc) qayta hisoblanadi (bazaga yozilmaydi). Xato va ogohlantirishlar katak darajasida:
    `section` + `row_uid` + `column`. Hisobotni ko'ra oladigan har kim (inspektor ham) chaqira oladi.
    """
    return await service.validate_report(payload, report_id)


@router.get(
    '/organizations/{organization_id}/notifications/',
    response_model=schemas.NotificationPageOut,
    operation_id='list_notifications',
    responses=ERRORS,
)
async def list_notifications(
        organization_id: int, payload: Authenticated, service: Service,
        unread: bool = False,
        page: t.Annotated[int, Query(ge=1)] = 1,
        page_size: t.Annotated[int, Query(ge=1, le=100)] = 20,
):
    """Tashkilotga kelgan xabarlar (yangisi birinchi): hisobot olindi / qabul qilindi / qaytarildi, e'lonlar."""
    return await service.list_notifications(payload, organization_id, unread, page, page_size)


@router.post(
    '/organizations/{organization_id}/notifications/read/',
    response_model=schemas.NotificationsReadOut,
    operation_id='mark_notifications_read',
    responses=ERRORS,
    dependencies=[Depends(Throttle.per_user('60/minute'))],
)
async def mark_notifications_read(organization_id: int, data: schemas.NotificationsReadIn, payload: Authenticated,
                                  service: Service):
    """O'qildi deb belgilash: `ids` berilsa shular, berilmasa hammasi."""
    return await service.mark_notifications_read(payload, organization_id, data.ids)


@router.post(
    '/reports/{report_id}/withdraw/',
    response_model=schemas.ReportOut,
    operation_id='withdraw_report',
    responses=ERRORS,
    dependencies=[Depends(Throttle.per_user('30/minute'))],
)
async def withdraw_report(report_id: int, payload: Authenticated, service: Service):
    """Yuborilgan, lekin inspektor hali olmagan hisobotni qaytarib oladi (`submitted` -> `draft`)."""
    return await service.withdraw_report(payload, report_id)
