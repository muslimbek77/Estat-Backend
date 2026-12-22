"""Permission tizimi estat-common'da (barcha servislar uchun bir xil). Bu yerda core'ga xos permissionlar."""

__all__ = (
    'BasePermission',
    'Permissions',
    'check_object_permissions',
    'AllowAny',
    'IsAuthenticated',
    'HasRole',
    'IsAdmin',
)

from estat_common.security import (
    AllowAny, BasePermission, HasRole, IsAuthenticated, Permissions, check_object_permissions,
)

IsAdmin = HasRole('admin')
