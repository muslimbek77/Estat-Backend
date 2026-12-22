# Permissionlar

Bu papkada barcha app'lar uchun umumiy permissionlar turadi. Faqat bitta app'ga tegishli
permission shu app ichida `apps/<app>/permissions.py` faylida yoziladi va `BasePermission` dan meros oladi.

## Yangi permission yozish

```python
from resources.permissions import BasePermission


class IsInspector(BasePermission):
    message = "Faqat inspektor uchun"

    # Endpointga kirishdan oldin: token, header, URL bo'yicha
    def has_permission(self, request, payload):
        return payload is not None and payload.role == 'inspector'

    # Obyekt bazadan olingandan keyin: shu foydalanuvchiga tegishlimi
    async def has_object_permission(self, request, payload, obj):
        return obj.inspector_id == payload.user_id
```

Metodlar oddiy yoki `async` bo'lishi mumkin. Faqat aniq `True` ruxsat beradi, `None` ham rad etiladi.
Token yo'q bo'lsa `401`, token bor-u ruxsat yo'q bo'lsa `403` qaytadi.

## Endpointda ishlatish

```python
from typing import Annotated
from fastapi import Depends
from resources.permissions import Permissions, IsAuthenticated, check_object_permissions
from utils.jwt import Payload


@router.get('/reports/', dependencies=[Depends(Permissions(IsAuthenticated))])
async def reports(): ...


@router.get('/reports/{report_id}/')
async def report(request: Request, report_id: int,
                 payload: Annotated[Payload, Depends(Permissions(IsAuthenticated, IsInspector))]):
    report = await get_report(report_id)
    await check_object_permissions(request, payload, report, IsInspector)
    return report
```

## Birlashtirish

```python
Permissions(IsAuthenticated() & (IsInspector() | IsAdmin()))
Permissions(~IsBlocked())
```

Service metodlari uchun `resources.services.permission` dekoratori ham bor, u servis ichidagi tekshiruv uchun.
