import typing as t

from fastapi import APIRouter, Depends

from estat_common.jwt import AccessPayload

from resources.permissions import IsAuthenticated, Permissions
from . import schemas, services

router = APIRouter(prefix='/organizations', tags=['organizations'])

Authenticated = t.Annotated[AccessPayload, Depends(Permissions(IsAuthenticated))]


@router.get('/my/', response_model=t.List[schemas.MyOrganizationOut])
async def my_organizations(payload: Authenticated, service: services.OrganizationService.annotated('db')):
    """Joriy foydalanuvchi hisobot topshira oladigan tashkilotlar."""
    return await service.get_my_organizations(payload)


@router.get('/{organization_id}/members/', response_model=t.List[schemas.MemberOut])
async def members(organization_id: int, payload: Authenticated, service: services.OrganizationService.annotated('db')):
    """Tashkilot xodimlari. Ko'radi: shu tashkilot xodimi, hududi mos inspektor, admin. Boshqalarga 404."""
    return await service.get_members(payload, organization_id)
