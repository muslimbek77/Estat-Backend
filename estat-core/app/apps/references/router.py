import typing as t

from fastapi import APIRouter, Depends, Query

from estat_common.jwt import AccessPayload

from resources.permissions import IsAuthenticated, Permissions
from . import schemas, services

router = APIRouter(
    prefix='/references',
    tags=['references'],
    dependencies=[Depends(Permissions(IsAuthenticated))],
)

Authenticated = t.Annotated[AccessPayload, Depends(Permissions(IsAuthenticated))]


@router.get(
    '/codes/',
    response_model=schemas.CodePageOut,
    operation_id='list_codes',
    responses={304: {'description': "O'zgarmagan (`If-None-Match`)"}, 404: {'description': '`not_found`: guruh yoki tashkilot'}},
)
async def list_codes(
        service: services.ReferenceService.annotated('db'),
        payload: Authenticated,
        group: t.Annotated[str, Query(max_length=100, description="Guruh slug'i (`columns[].code_group`)")],
        q: t.Annotated[t.Optional[str], Query(max_length=100, description="Kod boshi yoki nomdagi so'z (uz / ru)")] = None,
        organization: t.Annotated[t.Optional[int], Query(
            description="Tashkilot id: unga ruxsat etilgan kodlar bo'lsa, faqat ular ichida qidiriladi",
        )] = None,
        parent_id: t.Annotated[t.Optional[int], Query(description="Faqat shu elementning ichidagilar")] = None,
        page: t.Annotated[int, Query(ge=1)] = 1,
        page_size: t.Annotated[int, Query(ge=1, le=500)] = 25,
):
    """
    Klassifikator elementlari: guruh + qidiruv + paginatsiya (ARCHITECTURE.md 10.7).

    Kichik guruhni (500 tagacha) `page_size=500` bilan bitta so'rovda olib keshlash mumkin: javobda `ETag`,
    keyingi safar `If-None-Match` bilan so'ralsa va o'zgarmagan bo'lsa - `304`.
    """
    return await service.get_codes(payload, group, q, organization, parent_id, page, page_size)


@router.get('/regions/', response_model=t.List[schemas.RegionOut])
async def regions(
        service: services.ReferenceService.annotated('db'),
        parent_id: t.Annotated[t.Optional[int], Query(description="Berilmasa - yuqori darajadagi hududlar")] = None,
        level: t.Optional[str] = None,
        code_prefix: t.Annotated[t.Optional[str], Query(pattern=r'^\d{1,16}$')] = None,
):
    """SOATO hududlari. Daraxt bo'yicha: avval `parent_id` siz, keyin tanlangan hududning `id` si bilan."""
    return await service.get_regions(parent_id, level, code_prefix)


@router.get('/spheres/', response_model=t.List[schemas.SphereOut])
async def spheres(service: services.ReferenceService.annotated('db')):
    return await service.get_spheres()


@router.get('/periods/', response_model=t.List[schemas.PeriodOut])
async def periods(service: services.ReferenceService.annotated('db'), period_type: t.Optional[str] = None):
    return await service.get_periods(period_type)
