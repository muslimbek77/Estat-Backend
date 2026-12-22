__all__ = (
    'get_by_user',
    'list_department_inspectors',
)

from typing import Optional

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import contains_eager, selectinload

from .models import Department, Inspector


async def get_by_user(session: AsyncSession, user_id: int) -> Optional[Inspector]:
    """Inspektor profili boshqarmasi va ish doirasi bilan (bitta so'rovda, lazy-load'siz)."""
    return await session.scalar(
        sa.select(Inspector)
        .where(Inspector.user_id == user_id)
        .options(selectinload(Inspector.department), selectinload(Inspector.scopes))
    )


async def list_department_inspectors(session: AsyncSession, department_id: int) -> list[Inspector]:
    """Boshqarmaning faol inspektorlari (boshqarma o'zi nofaol bo'lsa - bo'sh ro'yxat)."""
    return list((await session.scalars(
        sa.select(Inspector)
        .join(Inspector.department)
        .where(Inspector.department_id == department_id, Inspector.is_active.is_(True),
               Department.is_active.is_(True))
        .options(contains_eager(Inspector.department), selectinload(Inspector.scopes))
        .order_by(Inspector.id)
    )).all())
