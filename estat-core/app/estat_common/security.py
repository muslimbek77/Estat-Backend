"""
FastAPI uchun access token dependency'lari va permission tizimi.

Servis ishga tushganda bir marta: `configure_verifier(TokenVerifier([...public_pem]))`.

    @router.get('/', dependencies=[Depends(Permissions(IsAuthenticated))])
    async def view(payload: Annotated[AccessPayload, Depends(Permissions(HasRole('admin')))]): ...
"""

__all__ = (
    'AUTH_HEADERS',
    'configure_verifier',
    'get_verifier',
    'get_token_payload_or_none',
    'get_token_payload',
    'payload_or_none',
    'token_payload',
    'BasePermission',
    'Permissions',
    'check_object_permissions',
    'AllowAny',
    'IsAuthenticated',
    'HasRole',
)

import inspect
from typing import Annotated, Any, Optional, Union

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .jwt import AccessPayload, TokenVerifier

AUTH_HEADERS = {"WWW-Authenticate": "Bearer"}

# auto_error=False: token yo'q bo'lsa `*_or_none` dependency None qaytarishi uchun
http_bearer = HTTPBearer(auto_error=False)

_verifier: Optional[TokenVerifier] = None


def configure_verifier(verifier: TokenVerifier) -> None:
    global _verifier
    _verifier = verifier


def get_verifier() -> TokenVerifier:
    if _verifier is None:
        raise RuntimeError("configure_verifier() chaqirilmagan")
    return _verifier


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail, headers=AUTH_HEADERS)


def get_token_payload_or_none(
        credentials: Optional[HTTPAuthorizationCredentials] = Depends(http_bearer),
) -> Optional[AccessPayload]:
    if not credentials:
        return None
    try:
        return get_verifier().decode(credentials.credentials)
    except jwt.ExpiredSignatureError:
        raise _unauthorized("Token expired")
    except jwt.InvalidTokenError:
        raise _unauthorized("Could not validate credentials")


def get_token_payload(
        payload: Optional[AccessPayload] = Depends(get_token_payload_or_none),
) -> AccessPayload:
    if payload is None:
        raise _unauthorized("Not authenticated")
    return payload


payload_or_none = Annotated[Optional[AccessPayload], Depends(get_token_payload_or_none)]
token_payload = Annotated[AccessPayload, Depends(get_token_payload)]


# ============================ Permissions ============================

PermissionLike = Union['BasePermission', type['BasePermission']]


async def _is_true(value) -> bool:
    if inspect.isawaitable(value):
        value = await value
    return value is True


class BasePermission:
    """
    Har bir permission shu klassdan meros oladi va kerakli metodni qayta yozadi.
    Faqat aniq True ruxsat beradi. Birlashtirish: `A() & B()`, `A() | B()`, `~A()`.
    """
    message: str = "Bu amalni bajarishga ruxsatingiz yo'q"
    # True bo'lsa va token yo'q bo'lsa 403 o'rniga 401 qaytadi
    requires_auth: bool = True

    def has_permission(self, request: Request, payload: Optional[AccessPayload]) -> bool:
        return True

    def has_object_permission(self, request: Request, payload: Optional[AccessPayload], obj: Any) -> bool:
        return True

    # Rad etgan permissionni qaytaradi (xabar va status shundan olinadi), ruxsat bo'lsa None
    async def denied_by(self, request, payload) -> Optional['BasePermission']:
        return None if await _is_true(self.has_permission(request, payload)) else self

    async def object_denied_by(self, request, payload, obj) -> Optional['BasePermission']:
        return None if await _is_true(self.has_object_permission(request, payload, obj)) else self

    def __and__(self, other: 'BasePermission') -> 'BasePermission':
        return _And(self, other)

    def __or__(self, other: 'BasePermission') -> 'BasePermission':
        return _Or(self, other)

    def __invert__(self) -> 'BasePermission':
        return _Not(self)


class _And(BasePermission):
    def __init__(self, left: BasePermission, right: BasePermission):
        self.left, self.right = left, right

    async def denied_by(self, request, payload):
        return await self.left.denied_by(request, payload) or await self.right.denied_by(request, payload)

    async def object_denied_by(self, request, payload, obj):
        return (await self.left.object_denied_by(request, payload, obj)
                or await self.right.object_denied_by(request, payload, obj))


class _Or(BasePermission):
    def __init__(self, left: BasePermission, right: BasePermission):
        self.left, self.right = left, right

    async def denied_by(self, request, payload):
        if await self.left.denied_by(request, payload) is None:
            return None
        return await self.right.denied_by(request, payload)

    async def object_denied_by(self, request, payload, obj):
        if await self.left.object_denied_by(request, payload, obj) is None:
            return None
        return await self.right.object_denied_by(request, payload, obj)


class _Not(BasePermission):
    requires_auth = False

    def __init__(self, permission: BasePermission):
        self.permission = permission

    async def denied_by(self, request, payload):
        return self if await self.permission.denied_by(request, payload) is None else None

    async def object_denied_by(self, request, payload, obj):
        return self if await self.permission.object_denied_by(request, payload, obj) is None else None


def _instances(permissions: tuple[PermissionLike, ...]) -> list[BasePermission]:
    return [perm() if isinstance(perm, type) else perm for perm in permissions]


def _deny(permission: BasePermission, payload: Optional[AccessPayload]) -> HTTPException:
    if payload is None and permission.requires_auth:
        return _unauthorized("Not authenticated")
    return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=permission.message)


class Permissions:
    """Endpoint uchun dependency. Barcha permissionlar bajarilishi kerak, payload qaytaradi."""

    def __init__(self, *permissions: PermissionLike):
        self.permissions = _instances(permissions)

    async def __call__(self, request: Request, payload: payload_or_none) -> Optional[AccessPayload]:
        for perm in self.permissions:
            if denied := await perm.denied_by(request, payload):
                raise _deny(denied, payload)
        return payload


async def check_object_permissions(request: Request, payload: Optional[AccessPayload], obj: Any,
                                   *permissions: PermissionLike) -> None:
    """Obyekt bazadan olingandan keyin chaqiriladi (masalan hisobot shu tashkilotnikimi)."""
    for perm in _instances(permissions):
        if denied := await perm.object_denied_by(request, payload, obj):
            raise _deny(denied, payload)


class AllowAny(BasePermission):
    requires_auth = False


class IsAuthenticated(BasePermission):
    message = "Not authenticated"

    def has_permission(self, request, payload):
        return payload is not None


class HasRole(BasePermission):
    """Token'dagi rol ko'rsatilganlardan biri bo'lishi kerak: `HasRole('admin', 'inspector')`."""
    message = "Bu amal sizning rolingiz uchun ruxsat etilmagan"

    def __init__(self, *roles: str):
        if not roles:
            raise ValueError("Kamida bitta rol berilishi kerak")
        self.roles = frozenset(roles)

    def has_permission(self, request, payload):
        return payload is not None and payload.role in self.roles
