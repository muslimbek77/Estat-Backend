from datetime import date, datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from apps.references.constants import PeriodType
from apps.references.schemas import PeriodOut
from apps.reports.constants import ReportStatus
from .constants import (
    CellMode, ColumnRole, ColumnScope, FormVersionStatus, RowKind, RuleKind, RuleSeverity, SectionKind, ValueType,
)

RulesStatus = Literal['none', 'partial', 'complete']


# ---------------------------------------------------------------------------------------------------------------
# T1. Tashkilot formalari
# ---------------------------------------------------------------------------------------------------------------

class ReportBriefOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: ReportStatus
    updated_at: datetime


class ScheduleOut(BaseModel):
    year: int
    period: PeriodOut
    opens_on: Optional[date]
    deadline: Optional[date]
    is_open: bool = Field(description="Hozir topshirish mumkinmi: forma va davr ochiq, ochilish sanasi kelgan")
    report: Optional[ReportBriefOut] = Field(description="Hisobot hali yaratilmagan bo'lsa null")


class OrganizationFormOut(BaseModel):
    id: int
    code: str
    name_uz: str
    name_cyr: Optional[str]
    name_ru: Optional[str]
    name_kr: Optional[str]
    name_en: Optional[str]
    sphere_id: int
    period_type: PeriodType
    version_id: int = Field(description="Shu yil hisobotlari to'ldiriladigan versiya (T3)")
    version_year: int
    rules_status: RulesStatus = 'none'
    schedules: list[ScheduleOut] = Field(description="Shu yilning davrlari, davr tartibida")


# ---------------------------------------------------------------------------------------------------------------
# T3. Forma versiyasi tuzilmasi
# ---------------------------------------------------------------------------------------------------------------

class FormVersionBriefOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    form_id: int
    year: int = Field(description="Shu yildan boshlab amal qiladi (keyingi versiyagacha)")
    status: FormVersionStatus
    published_at: Optional[datetime]


class TableCellOut(BaseModel):
    text_uz: str = ''
    text_cyr: Optional[str] = None
    text_ru: Optional[str] = None
    text_kr: Optional[str] = None
    text_en: Optional[str] = None
    colspan: int = 1
    rowspan: int = 1
    column: Optional[str] = Field(None, description="Pastki qatordagi katak qaysi ustun (`g1`) ustida turadi")


class BodyRowOut(BaseModel):
    row: Optional[str] = Field(None, description="Satr kodi (`rows[].code`): shu satrdagi `column` kataklari unga tegishli")
    template: Optional[str] = Field(
        None, description="Qolip satr kodi (`rows[].code`, kind=template): dinamik bo'limda tashkilot shundan satr qo'shadi",
    )
    children: bool = Field(False, description="Satr ichida ichki satrlar ochiladi (ustunlari `scope=child`)")
    cells: list[TableCellOut] = Field(
        description="Kataklar tartib bilan. `column` bo'lsa - kiritish katagi, aks holda statik matn",
    )


class ColumnOut(BaseModel):
    key: str
    number: int
    scope: ColumnScope
    role: ColumnRole
    value_type: ValueType
    precision: Optional[int]
    unit: Optional[str]
    code_group: Optional[str] = Field(description="Klassifikator guruhi slug'i (`value_type=code` uchun)")
    mode: CellMode
    is_required: bool
    title_uz: Optional[str]
    title_cyr: Optional[str]
    title_ru: Optional[str]
    title_kr: Optional[str]
    title_en: Optional[str]


class RowOut(BaseModel):
    code: str
    order: int
    kind: RowKind
    level: int = Field(description='Chekinish: 0 - asosiy satr, 1 - "shu jumladan" ...')
    has_children: bool = Field(description="Satr ichida ichki satrlar ochiladi (ustunlari `scope=child`)")
    title_uz: Optional[str]
    title_cyr: Optional[str]
    title_ru: Optional[str]
    title_kr: Optional[str]
    title_en: Optional[str]
    cells: dict[str, dict[str, Any]] = Field(
        description='Faqat ustun ta\'rifidan farq qiladigan kataklar: {"g3": {"mode": "closed"}}',
    )


class RuleOut(BaseModel):
    id: int
    no: Optional[str] = Field(description="Qoidaning hujjatdagi raqami (\"3.6\")")
    kind: RuleKind
    severity: RuleSeverity
    needs_comment: bool
    spec: dict[str, Any] = Field(
        description="EL v1.2 spec (estat_logic.js bilan bir xil). Kengaytmalar: termda `s` - boshqa bo'lim kodi, "
                    "`src` - prev_year / prev_period / rule_sources dagi nom; op `startsWith`",
    )


class SectionOut(BaseModel):
    id: int
    code: str
    order: int
    kind: SectionKind
    title_uz: str
    title_cyr: Optional[str]
    title_ru: Optional[str]
    title_kr: Optional[str]
    title_en: Optional[str]
    chapter_uz: Optional[str]
    chapter_ru: Optional[str]
    paragraph_uz: Optional[str]
    paragraph_ru: Optional[str]
    instruction_file_uz: Optional[str] = Field(description="MinIO kaliti: `common/files/url/` orqali ochiladi")
    instruction_file_ru: Optional[str]
    is_submittable: bool
    header: list[list[TableCellOut]] = Field(description="Ko'p qatorli ustun sarlavhasi (colspan / rowspan)")
    body: list[BodyRowOut] = Field(
        description="Jadval tanasi aynan qog'oz formadagidek: satrlar va kataklar tartibi, oraliq sarlavhalar, "
                    "birlashtirilgan kataklar. Bo'sh bo'lsa frontend jadvalni `rows` x `columns` dan yasaydi",
    )
    layout: dict[str, Any] = Field(description="Ko'rinish uchun qo'shimcha sozlamalar (`add_row_label` ...)")
    columns: list[ColumnOut]
    rows: list[RowOut]
    rules: list[RuleOut] = Field(description="Shu bo'limda ishlaydigan qoidalar, bajarilish tartibida (ARCHITECTURE.md 10.1)")


class FormVersionOut(FormVersionBriefOut):
    form_code: str
    period_type: PeriodType
    rules_status: RulesStatus = Field(
        description="none - qoidalar o'girilmagan, partial - qisman, complete - hammasi. none/partial da banner",
    )
    submit_rules: list[RuleOut] = Field(description="Yakuniy qoidalar: faqat yuborishda / validate'da, butun hisobot bo'yicha")
    rule_sources: dict[str, dict[str, Any]] = Field(
        description="Qoidalardagi boshqa forma manbalari (`src` nomi -> {form, section, year, period})",
    )
    title_uz: str
    title_cyr: Optional[str]
    title_ru: Optional[str]
    title_kr: Optional[str]
    title_en: Optional[str]
    deadline_note_uz: Optional[str]
    deadline_note_ru: Optional[str]
    sections: list[SectionOut]


# ---------------------------------------------------------------------------------------------------------------
# Qoidalar faylini yuklash (admin)
# ---------------------------------------------------------------------------------------------------------------

class RulesImportOut(BaseModel):
    form: str
    year: int
    version_id: int
    rules: int = Field(description="Fayldagi qoidalar soni")
    by_kind: dict[str, int] = Field(description="Tur bo'yicha: {\"check\": 1540, \"calc\": 305, ...}")
    rules_status: RulesStatus
    sources: list[str] = Field(description="Boshqa forma manbalari nomlari (`sources`)")
    cells: int = Field(description="Server to'ldiradigan kataklar soni (`cells`)")
    dry_run: bool = Field(description="true - faqat tekshirildi, bazaga yozilmadi")


class RulesProblemOut(BaseModel):
    path: Optional[str] = Field(description="Fayldagi joy: \"rules[12]\", \"cells.form_602_2.10\"; null - umumiy xato")
    index: Optional[int] = Field(description="rules massividagi indeks (0 dan)")
    no: Optional[str] = Field(description="Qoida raqami (\"4.1\")")
    message: str
