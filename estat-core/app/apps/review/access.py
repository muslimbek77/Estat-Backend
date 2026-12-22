"""
Inspektor (va admin) qaysi hisobotlarni ko'radi va nima qila oladi (ARCHITECTURE.md 5-bo'lim "Inspektor").

Profil estat-inspector-service'da (gRPC `GetInspectorByUser`), so'rov ichida bir marta olinadi va
`request.state` da saqlanadi.

Ko'rish doirasi:
- admin va markaziy apparat inspektori - butun respublika;
- boshqa inspektor - boshqarmasi hududi (`reports.soato` boshqarma `region_code` bilan boshlanadi);
- oddiy inspektor (`position=inspector`) uchun scope'lar ham qo'llanadi: kamida bittasi mos kelishi kerak
  (scope ichida berilgan maydonlar VA bilan: soha, forma kodi, hudud prefiksi). Scope bo'lmasa - butun hudud;
- `senior` va `head` scope'larga qaramaydi: ular boshqarmadagi hammasini ko'radi (boshqalarga biriktiradi).
Qoralama (`draft`) hisobotni inspektor ko'rmaydi (tashkilot hali topshirmagan), admin ko'radi.
"""

__all__ = (
    'Reviewer',
    'ReviewerScope',
    'get_reviewer',
    'reviewer_from_message',
    'POSITION_INSPECTOR',
    'POSITION_SENIOR',
    'POSITION_HEAD',
)

from dataclasses import dataclass, field
from typing import Optional

import sqlalchemy as sa
from fastapi import Request

from estat_common.jwt import AccessPayload

from resources.integrations.grpc.clients import inspector_client
from apps.forms.models import Form
from apps.reports.constants import ReportStatus
from apps.reports.models import Report

POSITION_INSPECTOR = 'inspector'
POSITION_SENIOR = 'senior'
POSITION_HEAD = 'head'
_STATE_KEY = 'estat_reviewer'


@dataclass(frozen=True)
class ReviewerScope:
    sphere_id: Optional[int] = None
    form_code: Optional[str] = None
    region_code: Optional[str] = None

    def matches(self, soato: Optional[str], sphere_id: int, form_code: str) -> bool:
        if self.sphere_id is not None and self.sphere_id != sphere_id:
            return False
        if self.form_code is not None and self.form_code != form_code:
            return False
        if self.region_code is not None and not (soato or '').startswith(self.region_code):
            return False
        return True

    def condition(self):
        parts = []
        if self.sphere_id is not None:
            parts.append(Form.sphere_id == self.sphere_id)
        if self.form_code is not None:
            parts.append(Form.code == self.form_code)
        if self.region_code is not None:
            parts.append(Report.soato.startswith(self.region_code, autoescape=True))
        return sa.and_(*parts) if parts else sa.true()


@dataclass(frozen=True)
class Reviewer:
    user_id: int
    is_admin: bool = False
    department_id: Optional[int] = None
    department_name: Optional[str] = None
    region_code: Optional[str] = None
    is_central: bool = False
    position: str = POSITION_INSPECTOR
    scopes: tuple[ReviewerScope, ...] = field(default_factory=tuple)

    # --- lavozim bo'yicha huquqlar ---

    @property
    def sees_whole_department(self) -> bool:
        return self.is_admin or self.position in (POSITION_SENIOR, POSITION_HEAD)

    @property
    def can_assign_others(self) -> bool:
        """Hisobotni boshqa inspektorga biriktirish / undan olib qo'yish."""
        return self.is_admin or self.position in (POSITION_SENIOR, POSITION_HEAD)

    @property
    def can_reopen(self) -> bool:
        """Qabul qilingan hisobotni qayta ochish."""
        return self.is_admin or self.position == POSITION_HEAD

    # --- ko'rish doirasi ---

    def _in_region(self, soato: Optional[str]) -> bool:
        if self.is_admin or self.is_central:
            return True
        return bool(self.region_code and soato and soato.startswith(self.region_code))

    def covers(self, soato: Optional[str], sphere_id: int, form_code: str, status: Optional[str] = None) -> bool:
        if status == ReportStatus.DRAFT.value and not self.is_admin:
            return False
        if not self._in_region(soato):
            return False
        if self.sees_whole_department or not self.scopes:
            return True
        return any(scope.matches(soato, sphere_id, form_code) for scope in self.scopes)

    def covers_report(self, report: Report) -> bool:
        return self.covers(report.soato, report.form.sphere_id, report.form.code, report.status)

    def condition(self):
        """SQL shart (so'rovda `forms` JOIN qilingan bo'lishi kerak). Qoralamalar alohida chiqarib tashlanadi."""
        parts = []
        if not (self.is_admin or self.is_central):
            if not self.region_code:
                return sa.false()
            parts.append(Report.soato.startswith(self.region_code, autoescape=True))
        if not self.sees_whole_department and self.scopes:
            parts.append(sa.or_(*(scope.condition() for scope in self.scopes)))
        return sa.and_(*parts) if parts else sa.true()


def reviewer_from_message(message, *, is_admin: bool = False) -> Reviewer:
    return Reviewer(
        user_id=message.user_id,
        is_admin=is_admin,
        department_id=message.department_id,
        department_name=message.department_name,
        region_code=message.department_region_code or None,
        is_central=message.department_is_central,
        position=message.position,
        scopes=tuple(
            ReviewerScope(
                sphere_id=scope.sphere_id if scope.HasField('sphere_id') else None,
                form_code=scope.form_code if scope.HasField('form_code') else None,
                region_code=scope.region_code if scope.HasField('region_code') else None,
            )
            for scope in message.scopes
        ),
    )


async def get_reviewer(request: Request, payload: AccessPayload) -> Optional[Reviewer]:
    """Admin yoki faol inspektor bo'lsa - `Reviewer`, aks holda None. So'rov ichida keshlanadi."""
    cached = getattr(request.state, _STATE_KEY, False)
    if cached is not False:
        return cached
    reviewer: Optional[Reviewer] = None
    if payload.role == 'admin':
        # Admin - butun respublika, inspektor servisiga murojaat qilinmaydi
        reviewer = Reviewer(user_id=payload.user_id, is_admin=True, is_central=True, position=POSITION_HEAD)
    elif payload.role == 'inspector':
        message = await inspector_client.get_by_user(payload.user_id)
        if message is not None and message.is_active:
            reviewer = reviewer_from_message(message)
    setattr(request.state, _STATE_KEY, reviewer)
    return reviewer
