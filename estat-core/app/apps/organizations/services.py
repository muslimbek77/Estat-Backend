import sqlalchemy as sa
from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from estat_common.jwt import AccessPayload

from resources.integrations.grpc.clients import auth_client, inspector_client
from resources.services import BaseHTTPService
from .models import Organization, OrganizationMember
from .schemas import MemberOut, MyOrganizationOut, OrganizationOut


# ---------------------------------------------------------------------------------------------------------------
# Boshqa app'lar ham ishlatadigan yordamchilar (forms, reports, references)
# ---------------------------------------------------------------------------------------------------------------

async def set_actor(session: AsyncSession, user_id: int | None) -> None:
    await session.execute(
        sa.select(sa.func.set_config('estat.actor_user_id', '' if user_id is None else str(user_id), True))
    )


async def can_view_organization(session: AsyncSession, payload: AccessPayload, organization: Organization) -> bool:
    """Tashkilot ma'lumotini kim ko'radi: shu tashkilot xodimi, hududi mos inspektor, admin."""
    if payload.role == 'admin':
        return True
    if payload.role == 'inspector':
        # Inspektor faqat o'z boshqarmasi hududidagi tashkilotlarni ko'radi (estat-inspector-service gRPC)
        inspector = await inspector_client.get_by_user(payload.user_id)
        if inspector is None or not inspector.is_active:
            return False
        if inspector.department_is_central:
            return True
        region = inspector.department_region_code
        return bool(region and organization.soato and organization.soato.startswith(region))
    return bool(await session.scalar(sa.select(sa.exists().where(
        OrganizationMember.organization_id == organization.id,
        OrganizationMember.user_id == payload.user_id,
    ))))


async def get_visible_organization(
        session: AsyncSession, payload: AccessPayload, organization_id: int,
) -> Organization:
    """
    Tashkilotni oladi. Topilmasa yoki ko'rishga ruxsat bo'lmasa - ikkalasida ham 404:
    begona foydalanuvchi id'larni sanab, qaysi tashkilot mavjudligini bila olmasligi uchun.
    """
    organization = await session.get(Organization, organization_id)
    if organization is None or not await can_view_organization(session, payload, organization):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Tashkilot topilmadi')
    return organization


# ---------------------------------------------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------------------------------------------

class OrganizationService(BaseHTTPService):

    async def get_my_organizations(self, payload: AccessPayload) -> list[MyOrganizationOut]:
        rows = (await self.execute(
            sa.select(Organization, OrganizationMember.position)
            .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
            .where(OrganizationMember.user_id == payload.user_id)
            .order_by(Organization.name)
        )).all()
        return [
            MyOrganizationOut.model_validate({**OrganizationOut.model_validate(org).model_dump(), 'position': position})
            for org, position in rows
        ]

    async def get_members(self, payload: AccessPayload, organization_id: int) -> list[MemberOut]:
        await get_visible_organization(self.db, payload, organization_id)
        rows = (await self.db.scalars(
            sa.select(OrganizationMember)
            .where(OrganizationMember.organization_id == organization_id)
            .order_by(OrganizationMember.id)
        )).all()
        users = await auth_client.get_users(row.user_id for row in rows)
        return [
            MemberOut(
                user_id=row.user_id,
                position=row.position,
                full_name=users[row.user_id].full_name or None if row.user_id in users else None,
                username=users[row.user_id].username if row.user_id in users else None,
            )
            for row in rows
        ]
