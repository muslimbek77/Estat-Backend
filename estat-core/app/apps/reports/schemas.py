from datetime import date, datetime
from typing import Any, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field

from apps.references.schemas import PeriodOut
from .constants import ReportAction, ReportStatus

ReportActionName = Literal[
    # tashkilot xodimi
    'save', 'submit', 'withdraw',
    # inspektor / admin (apps/review)
    'assign', 'assign_other', 'unassign', 'accept', 'reject', 'comment', 'reopen',
]


class UserRefOut(BaseModel):
    user_id: int
    full_name: Optional[str] = Field(description="estat-auth'dan. Auth vaqtincha ishlamasa null")


class OrganizationBriefOut(BaseModel):
    id: int
    inn: str
    okpo: Optional[str]
    name: Optional[str]


class ReportCreateIn(BaseModel):
    form_id: int
    year: int = Field(ge=2000, le=2100)
    period_id: int


class ReportSectionStateOut(BaseModel):
    code: str = Field(description="Bo'lim kodi (`FormSection.code`): T5 yo'lida shu ishlatiladi")
    order: int
    version: int = Field(description="Bo'lim versiyasi (T5 dagi ETag). 0 - hali saqlanmagan")
    filled: bool = Field(description="Bo'lim kamida bir marta saqlangan")
    updated_at: Optional[datetime]


class ReportOut(BaseModel):
    id: int
    organization_id: int
    organization: OrganizationBriefOut = Field(description="Qaysi tashkilot hisoboti (inspektor sahifasi sarlavhasi uchun)")
    form_id: int
    form_code: str
    form_version_id: int = Field(description="Jadval shu versiya bo'yicha chiziladi (T3)")
    year: int
    period: PeriodOut
    status: ReportStatus
    attempts: int = Field(description="Necha marta yuborilgan")
    deadline: Optional[date]
    is_open: bool = Field(description="Forma va davr hozir topshirish uchun ochiqmi")
    submitted_at: Optional[datetime]
    review_comment: Optional[str] = Field(description="Inspektorning oxirgi xulosasi (qaytarilganda)")
    sections: list[ReportSectionStateOut]
    allowed_actions: list[ReportActionName] = Field(
        description="Joriy foydalanuvchi hozir nima qila oladi. Tugmalar shu bo'yicha ko'rsatiladi",
    )
    inspector: Optional[UserRefOut] = Field(description="Biriktirilgan inspektor (in_review / rejected / accepted)")
    assigned_at: Optional[datetime] = Field(description="Inspektor olgan vaqt")
    reviewed_at: Optional[datetime] = Field(description="Qabul qilingan yoki qaytarilgan vaqt")
    open_comments: int = Field(description="Yopilmagan katak izohlari (tashkilotga - faqat unga ko'rinadiganlari)")
    created_at: datetime
    updated_at: datetime


class ReportRowIn(BaseModel):
    row_uid: UUID = Field(description="Belgilangan satrda - serverdagi qiymat; yangi dinamik / ichki satrda frontend beradi (UUIDv7)")
    row_code: Optional[str] = Field(
        None, max_length=64,
        description="Dinamik satrda satr kodi ustunidagi qiymat bilan bir xil (berilmasa o'sha ustundan olinadi)",
    )
    parent_uid: Optional[UUID] = Field(None, description="Ichki satr: ota satrning `row_uid` si")
    row_index: int = Field(0, ge=0, le=100000, description="Ko'rsatish tartibi")
    values: dict[str, Any] = Field(default_factory=dict, description='{"g2": 1250.5, "g3": "0101"}')


class SectionDataIn(BaseModel):
    rows: list[ReportRowIn] = Field(max_length=20000)


class ReportRowOut(BaseModel):
    row_uid: UUID
    row_code: str
    parent_uid: Optional[UUID]
    row_index: int
    values: dict[str, Any]


class SectionDataOut(BaseModel):
    report_id: int
    section: str
    version: int
    editable: bool = Field(description="Joriy foydalanuvchi shu bo'limni hozir saqlay oladimi")
    rows: list[ReportRowOut]


class AcknowledgedIn(BaseModel):
    rule_id: Optional[int] = None
    section: Optional[str] = None
    row_uid: Optional[UUID] = None
    column: Optional[str] = None
    comment: Optional[str] = Field(None, max_length=2000)


class SubmitIn(BaseModel):
    section_versions: dict[str, int] = Field(
        default_factory=dict,
        description="Yuboruvchi ko'rgan bo'lim versiyalari {kod: versiya}. Saqlangan har bir bo'lim bo'lishi shart",
    )
    acknowledged: list[AcknowledgedIn] = Field(default_factory=list, description="Tasdiqlangan warning'lar (10.5)")
    comment: Optional[str] = Field(None, max_length=2000, description="Yuboruvchining izohi (inspektor ko'radi)")


class ReportEventOut(BaseModel):
    id: int
    created_at: datetime
    action: ReportAction
    from_status: Optional[ReportStatus]
    to_status: Optional[ReportStatus]
    user_id: Optional[int] = Field(description="Kim bajardi (estat-auth users.id). null - tizim (avtomatik)")
    full_name: Optional[str] = Field(description="estat-auth'dan. Auth vaqtincha ishlamasa null")
    actor_role: Optional[str]
    comment: Optional[str]
    payload: dict[str, Any] = Field(
        description="Qo'shimcha: `updated` - {section, version}, `submitted` - {attempt}",
    )


class RuleIssueOut(BaseModel):
    rule_id: Optional[int] = Field(description="FormRule id (null - ustundagi majburiylik, qoida emas)")
    no: Optional[str] = Field(description="Qoidaning hujjatdagi raqami (\"3.6\")")
    kind: str
    severity: Literal['error', 'warning']
    needs_comment: bool = Field(description="Warning tasdiqlanganda izoh majburiy (kamida 10 belgi)")
    section: Optional[str] = Field(description="Bo'lim kodi; null - butun hisobot (yakuniy qoida)")
    row_uid: Optional[str]
    row_code: Optional[str]
    column: Optional[str]
    message: str = Field(description="Foydalanuvchi tilida (Accept-Language: ru -> ruscha, aks holda o'zbekcha)")


class RuleSkippedOut(BaseModel):
    rule_id: Optional[int]
    no: Optional[str]
    section: Optional[str]
    row_uid: Optional[str]
    column: Optional[str]
    reason: str = Field(description="not_evaluable (nolga bo'lish, bo'sh agregat ...), not_applicable, config_error: ...")


class ValidationOut(BaseModel):
    rules_status: Literal['none', 'partial', 'complete'] = Field(
        description="Formaning qoidalari qanchalik o'girilgan: none / partial bo'lsa frontend ogohlantiradi",
    )
    errors: list[RuleIssueOut] = Field(description="Bo'lsa hisobot yuborilmaydi")
    warnings: list[RuleIssueOut] = Field(description="Yuborishda har biri `acknowledged` da tasdiqlanishi kerak")
    skipped: list[RuleSkippedOut] = Field(description="Baholab bo'lmagan qoidalar (ma'lumot uchun)")


class NotificationOut(BaseModel):
    model_config = {'from_attributes': True}

    id: int
    report_id: Optional[int] = Field(description="Qaysi hisobot haqida (bosilganda shu hisobot ochiladi)")
    kind: str = Field(description="report_status / warning / announcement")
    level: Literal['info', 'success', 'warning', 'danger'] = Field(description="UI rangi")
    title: Optional[str]
    message: str
    is_read: bool
    read_at: Optional[datetime]
    created_at: datetime


class NotificationPageOut(BaseModel):
    results: list[NotificationOut]
    count: int
    unread: int = Field(description="Jami o'qilmaganlar (qo'ng'iroqcha belgisi uchun)")
    page: int
    total_pages: int


class NotificationsReadIn(BaseModel):
    ids: Optional[list[int]] = Field(None, max_length=500, description="Berilmasa - hammasi o'qildi")


class NotificationsReadOut(BaseModel):
    updated: int


class ErrorOut(BaseModel):
    code: str
    detail: str
    errors: Optional[list[dict[str, Any]]] = None
