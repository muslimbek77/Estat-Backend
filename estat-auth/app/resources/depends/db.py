__all__ = (
    'DB',
)

from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from config.db import get_db

DB = Annotated[AsyncSession, Depends(get_db)]
