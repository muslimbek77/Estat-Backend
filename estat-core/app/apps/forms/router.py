import typing as t

from fastapi import APIRouter, Depends, File, Query, UploadFile

from estat_common.jwt import AccessPayload

from resources.permissions import HasRole, IsAuthenticated, Permissions
from apps.reports.schemas import ErrorOut
from . import schemas, services

router = APIRouter(tags=['forms'])

Authenticated = t.Annotated[AccessPayload, Depends(Permissions(IsAuthenticated))]
Admin = t.Annotated[AccessPayload, Depends(Permissions(HasRole('admin')))]


@router.get(
    '/organizations/{organization_id}/forms/',
    response_model=t.List[schemas.OrganizationFormOut],
    operation_id='list_organization_forms',
)
async def list_organization_forms(
        organization_id: int,
        payload: Authenticated,
        service: services.FormService.annotated('db'),
        sphere: t.Annotated[t.Optional[int], Query(description="Soha id. Berilmasa - barcha sohalar")] = None,
        year: t.Annotated[t.Optional[int], Query(ge=2000, le=2100, description="Berilmasa - joriy yil")] = None,
):
    """
    Tashkilot topshiradigan formalar: davrlari (`FormSchedule`), muddati va har davr bo'yicha hisobot holati.

    Faqat faol va shu yil uchun e'lon qilingan versiyasi bor formalar qaytadi. Ko'radi: tashkilot xodimi,
    hududi mos inspektor, admin. Boshqalarga 404.
    """
    return await service.get_organization_forms(payload, organization_id, sphere, year)


@router.get(
    '/forms/{form_id}/versions/',
    response_model=t.List[schemas.FormVersionBriefOut],
    operation_id='list_form_versions',
)
async def list_form_versions(
        form_id: int,
        payload: Authenticated,
        service: services.FormService.annotated('db'),
        year: t.Annotated[t.Optional[int], Query(
            ge=2000, le=2100, description="Berilsa - shu yil hisobotlari uchun amaldagi bitta versiya (yoki bo'sh)",
        )] = None,
):
    """Forma versiyalari (yil bo'yicha). `year` bilan: o'sha yilga mos versiyani topish."""
    return await service.get_versions(payload, form_id, year)


@router.get(
    '/forms/{form_id}/versions/{version_id}/',
    response_model=schemas.FormVersionOut,
    operation_id='get_form_version',
    responses={304: {'description': "O'zgarmagan (`If-None-Match` dagi ETag mos keldi)"}},
)
async def get_form_version(
        form_id: int,
        version_id: int,
        payload: Authenticated,
        service: services.FormService.annotated('db'),
):
    """
    Forma versiyasining to'liq tuzilmasi: bo'limlar, sarlavha, ustunlar, satrlar, qoidalar.

    Javobda `ETag` bor. Keyingi so'rovda `If-None-Match` bilan yuborilsa va tuzilma o'zgarmagan bo'lsa - 304.
    """
    return await service.get_version(payload, form_id, version_id)


@router.post(
    '/forms/rules/import/',
    response_model=schemas.RulesImportOut,
    operation_id='import_form_rules',
    tags=['forms-admin'],
    responses={
        413: {'model': ErrorOut, 'description': 'Fayl 10 MB dan katta'},
        422: {'model': ErrorOut, 'description': "`invalid_json` yoki `invalid_rules_file` (errors: RulesProblemOut[])"},
    },
)
async def import_form_rules(
        payload: Admin,
        service: services.FormRulesService.annotated('db'),
        file: t.Annotated[UploadFile, File(description="Qoidalar fayli: rules/<forma>/<yil>.json (UTF-8 JSON)")],
        dry_run: t.Annotated[bool, Query(description="true (standart) - faqat tekshirish, false - qo'llash")] = True,
):
    """
    Qoidalar faylini yuklash (faqat admin). Forma va yil fayl ichidagi `form` / `year` dan olinadi.

    - `dry_run=true` (standart): fayl to'liq tekshiriladi (noma'lum operator, ustun, bo'lim, satr), bazaga yozilmaydi.
    - `dry_run=false`: versiyaning **barcha** qoidalari fayldagilar bilan almashtiriladi (fayl - yagona manba),
      `cells` sozlamalari ham. Bitta xato bo'lsa ham hech narsa yozilmaydi.

    Xato: 422 `invalid_rules_file`, `errors` - har muammo alohida (`path`, `index`, `no`, `message`).
    """
    return await service.import_rules(payload, file, dry_run)


@router.get(
    '/forms/{form_id}/versions/{version_id}/rules/export/',
    operation_id='export_form_rules',
    tags=['forms-admin'],
    responses={200: {'content': {'application/json': {}}, 'description': 'Qoidalar fayli (yuklab olish)'}},
)
async def export_form_rules(
        form_id: int,
        version_id: int,
        payload: Admin,
        service: services.FormRulesService.annotated('db'),
):
    """
    Versiyaning joriy qoidalari - import bilan bir xil fayl ko'rinishida (faqat admin, `Content-Disposition:
    attachment`). Faylni tahrirlab qayta yuklash mumkin. O'chirilgan (`is_active: false`) qoidalar ham kiradi.
    """
    return await service.export_rules(payload, form_id, version_id)
