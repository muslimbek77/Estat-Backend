from typing import Optional

import sqlalchemy as sa
from fastapi import HTTPException, Response, status

from estat_common.jwt import AccessPayload

from resources.services import BaseHTTPService
from utils.http import etag_response
from apps.organizations.models import OrganizationCode
from apps.organizations.services import get_visible_organization
from .models import Code, CodeGroup, Period, Region, Sphere
from .schemas import CodeOut, CodePageOut


def _code_out(code: Code) -> CodeOut:
    contents = [
        {'uz': item.get('uz'), 'ru': item.get('ru')} for item in (code.contents or []) if isinstance(item, dict)
    ]
    first = contents[0] if contents else {}
    return CodeOut(
        id=code.id, code=code.code, code_ru=code.code_ru, name_uz=first.get('uz'), name_ru=first.get('ru'),
        contents=contents, parent_id=code.parent_id,
    )


class ReferenceService(BaseHTTPService):

    async def get_regions(self, parent_id: Optional[int], level: Optional[str], code_prefix: Optional[str]):
        query = sa.select(Region).where(Region.is_active.is_(True)).order_by(Region.order, Region.code)
        if code_prefix:
            query = query.where(Region.code.startswith(code_prefix))
        elif level is None:
            query = query.where(Region.parent_id == parent_id if parent_id is not None else Region.parent_id.is_(None))
        if level:
            query = query.where(Region.level == level)
        return (await self.db.scalars(query.limit(2000))).all()

    async def get_spheres(self):
        query = sa.select(Sphere).where(Sphere.is_active.is_(True)).order_by(Sphere.order, Sphere.id)
        return (await self.db.scalars(query)).all()

    async def get_periods(self, period_type: Optional[str]):
        query = sa.select(Period).order_by(Period.order, Period.period_type, Period.number)
        if period_type:
            query = query.where(Period.period_type == period_type)
        return (await self.db.scalars(query)).all()

    async def get_codes(self, payload: AccessPayload, group: str, q: Optional[str], organization: Optional[int],
                        parent_id: Optional[int], page: int, page_size: int) -> Response:
        code_group = await self.db.scalar(
            sa.select(CodeGroup).where(CodeGroup.slug == group, CodeGroup.is_active.is_(True))
        )
        if code_group is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Klassifikator guruhi topilmadi')

        query = sa.select(Code).where(Code.group_id == code_group.id, Code.is_active.is_(True))
        restricted = False
        if organization is not None:
            await get_visible_organization(self.db, payload, organization)
            allowed = sa.select(OrganizationCode.code_id).join(Code, Code.id == OrganizationCode.code_id).where(
                OrganizationCode.organization_id == organization, Code.group_id == code_group.id,
            )
            # Tashkilotga shu guruhdan kod biriktirilgan bo'lsa - faqat ular ichida
            if await self.db.scalar(sa.select(sa.exists(allowed))):
                restricted = True
                query = query.where(Code.id.in_(allowed))
        if parent_id is not None:
            query = query.where(Code.parent_id == parent_id)
        if q and q.strip():
            escaped = q.strip().replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
            query = query.where(sa.or_(
                Code.code.ilike(f'{escaped}%', escape='\\'),
                Code.code_ru.ilike(f'%{escaped}%', escape='\\'),
                sa.cast(Code.contents, sa.Text).ilike(f'%{escaped}%', escape='\\'),
            ))

        count = await self.db.scalar(sa.select(sa.func.count()).select_from(query.subquery())) or 0
        codes = (await self.db.scalars(
            query.order_by(Code.order, Code.code, Code.id).offset((page - 1) * page_size).limit(page_size)
        )).all()
        data = CodePageOut(
            results=[_code_out(code) for code in codes], count=count, page=page,
            total_pages=max(1, -(-count // page_size)), group=code_group.slug, restricted=restricted,
        )
        return etag_response(self.request, data.model_dump_json().encode())
