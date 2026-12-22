"""estat-core `apps/*/constants.py` dagi qiymatlar bilan bir xil (bazada string saqlanadi)."""

from django.db import models

# Ko'p tilli maydonlar `<maydon>_<til>` (estat_common.i18n.LANGUAGES bilan bir xil, tartibi formada ham shu):
# uz (lotin, majburiy), cyr (o'zbek kirill), ru, kr (qoraqalpoq), en
LANGUAGES = ('uz', 'cyr', 'ru', 'kr', 'en')


class RegionLevel(models.TextChoices):
    COUNTRY = 'country', 'Respublika'
    REGION = 'region', 'Viloyat'
    DISTRICT = 'district', 'Tuman / shahar'
    MAHALLA = 'mahalla', 'Mahalla'


class PeriodType(models.TextChoices):
    MONTHLY = 'monthly', 'Oylik'
    QUARTER = 'quarter', 'Choraklik'
    THREETIMES = 'threetimes', 'Yiliga 3 marta'
    TWICE = 'twice', 'Yarim yillik'
    ANNUAL = 'annual', 'Yillik'
    INTWOYEARS = 'intwoyears', '2 yilda bir'


class MemberPosition(models.TextChoices):
    MANAGER = 'manager', 'Rahbar'
    ACCOUNTANT = 'accountant', 'Hisobchi'
    EMPLOYEE = 'employee', 'Vakolatli xodim'


class MemberAction(models.TextChoices):
    ADDED = 'added', "Qo'shildi"
    REMOVED = 'removed', "O'chirildi"


class ReportStatus(models.TextChoices):
    DRAFT = 'draft', 'Qoralama'
    SUBMITTED = 'submitted', 'Yuborilgan'
    IN_REVIEW = 'in_review', "Ko'rib chiqilmoqda"
    REJECTED = 'rejected', 'Qaytarilgan'
    ACCEPTED = 'accepted', 'Qabul qilingan'


class ReportAction(models.TextChoices):
    CREATED = 'created', 'Yaratildi'
    UPDATED = 'updated', 'Saqlandi'
    SUBMITTED = 'submitted', 'Yuborildi'
    WITHDRAWN = 'withdrawn', 'Qaytarib olindi'
    ASSIGNED = 'assigned', 'Inspektor biriktirildi'
    UNASSIGNED = 'unassigned', 'Inspektor qaytardi'
    ACCEPTED = 'accepted', 'Qabul qilindi'
    REJECTED = 'rejected', 'Qaytarildi'
    REOPENED = 'reopened', 'Qayta ochildi'
    COMMENTED = 'commented', 'Izoh'


class NotificationKind(models.TextChoices):
    REPORT_STATUS = 'report_status', 'Hisobot holati'
    WARNING = 'warning', 'Ogohlantirish'
    ANNOUNCEMENT = 'announcement', "E'lon"


class NotificationLevel(models.TextChoices):
    INFO = 'info', 'Info'
    SUCCESS = 'success', 'Muvaffaqiyat'
    WARNING = 'warning', 'Ogohlantirish'
    DANGER = 'danger', 'Xavf'


class SyncStatus(models.TextChoices):
    PENDING = 'pending', 'Navbatda'
    SENT = 'sent', 'Yuborildi'
    FAILED = 'failed', 'Xato'
    SKIPPED = 'skipped', "O'tkazib yuborildi"


class FormVersionStatus(models.TextChoices):
    DRAFT = 'draft', 'Qoralama'
    PUBLISHED = 'published', "E'lon qilingan"
    ARCHIVED = 'archived', 'Arxiv'


class SectionKind(models.TextChoices):
    FIXED = 'fixed', 'Belgilangan satrlar'
    DYNAMIC = 'dynamic', "Satrlar qo'shiladi"


class RowKind(models.TextChoices):
    FIXED = 'fixed', 'Aniq satr'
    TEMPLATE = 'template', 'Qolip'


class ColumnScope(models.TextChoices):
    ROW = 'row', 'Satr'
    CHILD = 'child', 'Ichki satr'


class ColumnRole(models.TextChoices):
    VALUE = 'value', "Ma'lumot"
    ROW_CODE = 'row_code', 'Satr kodi'


class ValueType(models.TextChoices):
    NUMBER = 'number', 'Son'
    TEXT = 'text', 'Matn'
    CODE = 'code', 'Klassifikator'
    BOOL = 'bool', 'Belgi (ha/yo\'q)'
    DATE = 'date', 'Sana'


class CellMode(models.TextChoices):
    EDITABLE = 'editable', "To'ldiriladi"
    READONLY = 'readonly', "Faqat o'qish"
    AUTO = 'auto', 'Avtomatik'
    CLOSED = 'closed', 'Yopiq (x)'


class RuleKind(models.TextChoices):
    CHECK = 'check', 'Tekshiruv'
    CALC = 'calc', 'Hisoblash'
    LOCK = 'lock', 'Bloklash'
    ONE_OF = 'oneOf', 'Bitta tanlov'
    SANITIZE = 'sanitize', 'Son tozalash'
    UNIQUE = 'unique', 'Takrorlanmas kod'
    SECTIONS = 'sections', "Bo'limlarni ko'rsatish"
    REQUIRED = 'required', 'Majburiylik'
    VISIBLE = 'visible', "Satrni ko'rsatish"


class RuleSeverity(models.TextChoices):
    ERROR = 'error', 'Xato'
    WARNING = 'warning', 'Ogohlantirish'


class RulesStatus(models.TextChoices):
    NONE = 'none', "O'girilmagan"
    PARTIAL = 'partial', 'Qisman'
    COMPLETE = 'complete', "To'liq"
