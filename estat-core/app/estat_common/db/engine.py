__all__ = (
    'DatabaseHelper',
    'db_helper',
    'get_db',
)

import uuid
from asyncio import current_task
from contextlib import asynccontextmanager
from typing import AsyncIterator, Optional

from sqlalchemy.ext.asyncio import (
    AsyncEngine, AsyncSession, async_scoped_session, async_sessionmaker, create_async_engine,
)
from sqlalchemy.pool import NullPool


def _pgbouncer_connect_args() -> dict:
    """
    pgbouncer `pool_mode = transaction` uchun asyncpg sozlamasi.

    Har tranzaksiya boshqa server ulanishiga tushishi mumkin, shuning uchun:
    - prepared statement keshi o'chiriladi (aks holda `prepared statement "__asyncpg_stmt_N__" does not exist`);
    - statement nomi har safar noyob: bir xil nom boshqa mijozdan qolgan server ulanishida to'qnashmaydi.
    """
    return {
        'statement_cache_size': 0,
        'prepared_statement_cache_size': 0,
        'prepared_statement_name_func': lambda: f'__asyncpg_{uuid.uuid4().hex}__',
    }


class DatabaseHelper:
    """
    Har servis ishga tushganda bir marta `configure(url)` chaqiradi (servisning `config/db/__init__.py` da).
    Repository'lar shu yagona obyektdan sessiya oladi.
    """

    def __init__(self):
        self.engine: Optional[AsyncEngine] = None
        self.session_factory: Optional[async_sessionmaker[AsyncSession]] = None

    def configure(self, url: str, echo: bool = False, pgbouncer: bool = False, **engine_kwargs) -> 'DatabaseHelper':
        if pgbouncer:
            # Ulanishlar pool'ini pgbouncer boshqaradi: ilova tomonida ikkinchi pool kerak emas
            engine_kwargs.setdefault('poolclass', NullPool)
            engine_kwargs['connect_args'] = {**_pgbouncer_connect_args(), **engine_kwargs.get('connect_args', {})}
        else:
            engine_kwargs.setdefault('pool_pre_ping', True)
        self.engine = create_async_engine(url, echo=echo, **engine_kwargs)
        self.session_factory = async_sessionmaker(
            self.engine,
            expire_on_commit=False,
            class_=AsyncSession,
            autoflush=False,
            autocommit=False,
        )
        return self

    def get_scoped_session(self):
        return async_scoped_session(session_factory=self._factory(), scopefunc=current_task)

    def _factory(self) -> async_sessionmaker[AsyncSession]:
        if self.session_factory is None:
            raise RuntimeError("db_helper.configure(url) chaqirilmagan")
        return self.session_factory

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        session = self._factory()()
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()

    async def dispose(self) -> None:
        if self.engine is not None:
            await self.engine.dispose()


db_helper = DatabaseHelper()


async def get_db() -> AsyncIterator[AsyncSession]:
    async with db_helper.session() as session:
        yield session
