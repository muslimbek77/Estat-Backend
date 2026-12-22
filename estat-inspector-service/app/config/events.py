import logging

from estat_common.jwt import TokenVerifier
from estat_common.security import configure_verifier

from config.db import db_helper
from config.settings import JWT_SETTINGS

logger = logging.getLogger(__name__)


def init_security() -> None:
    """Access token estat-auth public key'i bilan tekshiriladi."""
    configure_verifier(TokenVerifier(JWT_SETTINGS.public_pems))


async def on_startup():
    init_security()


async def on_shutdown():
    await db_helper.dispose()
