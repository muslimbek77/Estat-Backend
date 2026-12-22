from datetime import date, datetime
from typing import Any, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field

from apps.references.schemas import PeriodOut
from apps.reports.constants import ReportStatus
from apps.reports.schemas import OrganizationBriefOut, UserRefOut

REVIEW_COMMENT_MIN = 10


class ReviewerScopeOut(BaseModel):
    sphere_id: Optional[int]
    form_code: Optional[str]
    region_code: Optional[str]


class ReviewerOut(BaseModel):
    user_id: int
    is_admin: bool
    department_id: Optional[int]
    department_name: Optional[str]
    region_code: Optional[str] = Field(description="Boshqarma hududi (SOATO prefiksi). null - butun respublika")
    is_central: bool
    position: Literal['inspector', 'senior', 'head']
    scopes: list[ReviewerScopeOut] = Field(description="Bo'sh - boshqarmaning butun hududi")
    can_assign_others: bool = Field(description="Hisobotni boshqa inspektorga biriktira oladi (senior, head, admin)")
    can_reopen: bool = Field(description="Qabul qilingan hisobotni qayta ochadi (head, admin)")


class InspectorOptionOut(BaseModel):
    user_id: int
    full_name: Optional[str]
    position: str
    in_review: int = Field(description="Hozir ko'rib chiqayotgan hisobotlari soni (yuklamani ko'rsatish uchun)")


# --- ro'yxat ---

class FormBriefOut(BaseModel):
    id: int
    code: str
    name: str = Field(description="Foydalanuvchi tilida")
    sphere_id: int


class ReviewItemOut(BaseModel):
    id: int
    status: ReportStatus
    attempts: int = Field(description="Necha marta yuborilgan (>1 - qayta yuborilgan)")
    year: int
    period: PeriodOut
    form: FormBriefOut
    organization: OrganizationBriefOut
    soato: Optional[str]
    oked: Optional[str]
    deadline: Optional[date]
    is_late: bool = Field(description="Muddatdan keyin yuborilgan")
    submitted_at: Optional[datetime]
    assigned_at: Optional[datetime]
    reviewed_at: Optional[datetime]
    inspector: Optional[UserRefOut] = Field(description="Biriktirilgan inspektor (submitted da - null)")
    open_comments: int = Field(description="Yopilmagan katak izohlari soni")


class ReviewPageOut(BaseModel):
    results: list[ReviewItemOut]
    count: int
    page: int
    total_pages: int


class StatusCountsOut(BaseModel):
    submitted: int = Field(description="Navbat: inspektor kutilmoqda")
    in_review: int
    rejected: int
    accepted: int
    mine: int = Field(description="Menga biriktirilgan va ko'rib chiqilayotgan")


class FormCountsOut(StatusCountsOut):
    form_id: int
    form_code: str
    form_name: str


class SummaryOut(BaseModel):
    total: StatusCountsOut
    by_form: list[FormCountsOut]


# --- amallar ---

class AssignIn(BaseModel):
    report_ids: list[int] = Field(min_length=1, max_length=200)
    inspector_user_id: Optional[int] = Field(
        None, description="Kimga biriktiriladi. Berilmasa - o'zimga. Boshqaga faqat senior / head / admin",
    )


class BulkFailureOut(BaseModel):
    id: int
    code: str
    detail: str


class AssignOut(BaseModel):
    assigned: list[int]
    failed: list[BulkFailureOut]


class DecisionIn(BaseModel):
    comment: Optional[str] = Field(None, max_length=4000, description="Xulosa (tashkilot ko'radi)")


class RejectIn(BaseModel):
    comment: str = Field(min_length=REVIEW_COMMENT_MIN, max_length=4000,
                         description=f"Qaytarish sababi, kamida {REVIEW_COMMENT_MIN} belgi (tashkilot ko'radi)")


class ReopenIn(BaseModel):
    comment: str = Field(min_length=REVIEW_COMMENT_MIN, max_length=4000, description="Nima uchun qayta ochilmoqda")


class AcceptIn(DecisionIn):
    ignore_errors: bool = Field(
        False, description="Forma qoidalari xato ko'rsatsa ham qabul qilish (qoidalar keyin o'zgargan bo'lsa)",
    )


# --- katak izohlari ---

class CommentIn(BaseModel):
    section: str = Field(description="Bo'lim kodi")
    row_uid: UUID
    column: str = Field(max_length=16, description="Ustun kaliti: g5")
    comment: str = Field(min_length=1, max_length=4000)


class CommentUpdateIn(BaseModel):
    comment: Optional[str] = Field(None, min_length=1, max_length=4000, description="Matnni o'zgartirish (faqat muallif)")
    is_resolved: Optional[bool] = Field(None, description="Izohni yopish / qayta ochish")


class CommentOut(BaseModel):
    id: int
    section: str
    row_uid: UUID
    row_code: str
    column: str
    comment: str
    author: Optional[UserRefOut]
    is_resolved: bool
    created_at: datetime
    updated_at: datetime


# --- yuborish nusxalari va farq ---

class AcknowledgementOut(BaseModel):
    rule_id: Optional[int]
    no: Optional[str]
    section: Optional[str]
    row_uid: Optional[str]
    row_code: Optional[str]
    column: Optional[str]
    message: str
    comment: Optional[str] = Field(description="Tashkilot izohi (tasdiqlashda yozilgan)")


class SubmissionOut(BaseModel):
    attempt: int
    created_at: datetime
    submitted_by: Optional[UserRefOut]
    comment: Optional[str] = Field(description="Yuboruvchining izohi")
    warnings: list[AcknowledgementOut] = Field(description="Tasdiqlab yuborilgan ogohlantirishlar va izohlari")


class SubmissionDetailOut(SubmissionOut):
    section_versions: dict[str, int]
    data: Optional[dict[str, list[dict[str, Any]]]] = Field(
        None, description="`with_data=true` bo'lsa: bo'limlar bo'yicha satrlar (o'sha paytdagi holat)",
    )


class CellChangeOut(BaseModel):
    section: str
    row_uid: str
    row_code: str
    parent_uid: Optional[str]
    column: str
    before: Any = Field(description="null - bo'sh edi")
    after: Any = Field(description="null - bo'shatildi")


class RowChangeOut(BaseModel):
    section: str
    row_uid: str
    row_code: str
    parent_uid: Optional[str]
    values: dict[str, Any]


class DiffOut(BaseModel):
    base: int = Field(description="Qaysi urinish bilan solishtirildi")
    target: int | Literal['current'] = Field(description="Urinish raqami yoki `current` (hozirgi ma'lumot)")
    changed: list[CellChangeOut]
    added_rows: list[RowChangeOut]
    removed_rows: list[RowChangeOut]
