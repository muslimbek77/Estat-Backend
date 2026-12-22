import logging

import sqlalchemy as sa

from config.db import db_helper

logger = logging.getLogger(__name__)


async def check_db() -> bool:
    try:
        async with db_helper.session() as session:
            await session.execute(sa.text('SELECT 1'))
        return True
    except Exception as e:
        logger.error("DB health xato: %s", e)
        return False
