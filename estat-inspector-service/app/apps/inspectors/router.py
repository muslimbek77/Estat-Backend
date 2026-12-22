from typing import Annotated, Optional

import sqlalchemy as sa
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi_pagination.ext.sqlalchemy import apaginate
from pydantic import BaseModel, ConfigDict
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from estat_common.jwt import AccessPayload
from estat_common.pagination import Page

from config.db import get_db
from resources.permissions import HasRole, Permissions
from .models import Department, Inspector
from .services import get_by_user

router = APIRouter(prefix='/inspectors', tags=['inspectors'])

DB = Annotated[AsyncSession, Depends(get_db)]
InspectorOrAdmin = Annotated[AccessPayload, Depends(Permissions(HasRole('inspector', 'admin')))]
Admin = Annotated[AccessPayload, Depends(Permissions(HasRole('admin')))]


class DepartmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    parent_id: Optional[int]
    name_uz: str
    name_cyr: Optional[str]
    name_ru: Optional[str]
    name_kr: Optional[str]
    name_en: Optional[str]
    region_code: Optional[str]
    is_central: bool
    is_active: bool


class ScopeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    sphere_id: Optional[int]
    form_code: Optional[str]
    region_code: Optional[str]


class InspectorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    position: str
    is_active: bool
    department: DepartmentOut
    scopes: list[ScopeOut]


@router.get('/me/', response_model=InspectorOut)
async def me(payload: InspectorOrAdmin, session: DB):
    """Joriy foydalanuvchining inspektor profili, boshqarmasi va ish doirasi."""
    inspector = await get_by_user(session, payload.user_id)
    if inspector is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Inspektor profili topilmadi')
    return inspector


@router.get('/', response_model=Page[InspectorOut])
async def list_inspectors(
        _: Admin,
        session: DB,
        department_id: Optional[int] = None,
        is_active: Optional[bool] = None,
):
    query = (
        sa.select(Inspector)
        .options(selectinload(Inspector.department), selectinload(Inspector.scopes))
        .order_by(Inspector.id)
    )
    if department_id is not None:
        query = query.where(Inspector.department_id == department_id)
    if is_active is not None:
        query = query.where(Inspector.is_active.is_(is_active))
    return await apaginate(session, query)


@router.get('/departments/', response_model=list[DepartmentOut])
async def departments(
        _: InspectorOrAdmin,
        session: DB,
        parent_id: Annotated[Optional[int], Query(description="Berilmasa - yuqori darajadagilar")] = None,
):
    query = (
        sa.select(Department)
        .where(Department.is_active.is_(True))
        .where(Department.parent_id == parent_id if parent_id is not None else Department.parent_id.is_(None))
        .order_by(Department.name_uz)
    )
    return (await session.scalars(query)).all()
