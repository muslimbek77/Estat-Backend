__all__ = (
    'load_models',
    'get_routers',
    'get_grpc_servicers',
)

import importlib
from importlib.util import find_spec

from fastapi import APIRouter

from apps import INSTALLED_APPS


def _import_optional(module_name: str):
    if find_spec(module_name) is None:
        return None
    return importlib.import_module(module_name)


def load_models() -> None:
    """Barcha app'larning modellarini import qiladi (alembic metadata uchun)."""
    for app in INSTALLED_APPS:
        importlib.import_module(f'apps.{app}.models')


def get_routers(attr: str = 'router') -> list[APIRouter]:
    """Har bir app'ning router.py faylidagi `router` (yoki `ws_router`) obyektini yig'adi."""
    # Avval barcha modellar: relationship('Form') kabi satr havolalar boshqa app'dagi sinfni topa olsin
    load_models()
    routers = []
    for app in INSTALLED_APPS:
        module = _import_optional(f'apps.{app}.router')
        if module is not None and hasattr(module, attr):
            routers.append(getattr(module, attr))
    return routers


def get_grpc_servicers() -> list:
    """Har bir app'ning grpc.py faylidagi `register(server)` funksiyalarini yig'adi."""
    load_models()
    registers = []
    for app in INSTALLED_APPS:
        module = _import_optional(f'apps.{app}.grpc')
        if module is not None and hasattr(module, 'register'):
            registers.append(module.register)
    return registers
