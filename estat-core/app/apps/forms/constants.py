"""
Forms app konstantalari. Bazada oddiy string saqlanadi (PG ENUM emas): yangi qiymat migratsiyasiz qo'shiladi.
"""

__all__ = (
    'FormVersionStatus',
    'SectionKind',
    'RowKind',
    'ColumnScope',
    'ColumnRole',
    'ValueType',
    'CellMode',
    'RuleKind',
    'RuleSeverity',
    'RulesStatus',
    'LEGACY_INPUT_TYPES',
    'LEGACY_CELL_MODES',
    'CLOSED_CELL_MARKS',
)

import enum


class FormVersionStatus(str, enum.Enum):
    DRAFT = 'draft'            # tuzilmoqda: tashkilotlarga ko'rinmaydi
    PUBLISHED = 'published'    # amalda: tuzilmasi endi o'zgartirilmaydi (hisobotlar shunga bog'langan)
    ARCHIVED = 'archived'      # eski yillar: faqat o'qish


class SectionKind(str, enum.Enum):
    """Eski forma JSON'idagi `type` (12 xil yozilishi bor edi: dynamic-vertical, diynamic_vertical ...)."""
    FIXED = 'fixed'        # satrlari oldindan berilgan jadval          (eski vertical_horizontal)
    DYNAMIC = 'dynamic'    # satrlarni tashkilot o'zi qo'shadi          (eski dynamic_vertical)


class RowKind(str, enum.Enum):
    FIXED = 'fixed'          # aniq satr: kodi formada yozilgan ('101')
    TEMPLATE = 'template'    # qolip: tashkilot undan istalgancha satr qo'shadi, satr kodini klassifikatordan tanlaydi


class ColumnScope(str, enum.Enum):
    ROW = 'row'        # oddiy satr ustuni (g1)
    CHILD = 'child'    # satr ichidagi ichki satr ustuni (eski `nested` / `sub_g1`)


class ColumnRole(str, enum.Enum):
    VALUE = 'value'          # ma'lumot
    ROW_CODE = 'row_code'    # satr kodi turadigan ustun (eski `store_type: unique_id`)


class ValueType(str, enum.Enum):
    """Katak qiymatining turi. `ReportRow.values` ichida qanday JSON turi bo'lishini belgilaydi."""
    NUMBER = 'number'    # JSON number (butun yoki kasr: `FormColumn.precision`)
    TEXT = 'text'        # JSON string
    CODE = 'code'        # JSON string: klassifikator elementi kodi (`FormColumn.code_group_id`)
    BOOL = 'bool'        # JSON true / false
    DATE = 'date'        # JSON string 'YYYY-MM-DD'


class CellMode(str, enum.Enum):
    EDITABLE = 'editable'    # tashkilot to'ldiradi
    READONLY = 'readonly'    # forma o'zi beradi (satr kodi kabi), o'zgartirilmaydi
    AUTO = 'auto'            # boshqa kataklardan hisoblanadi yoki klassifikatordan tanlanadi (eski autocomplete)
    CLOSED = 'closed'        # to'ldirilmaydigan katak (qog'oz formadagi "x")


class RuleKind(str, enum.Enum):
    """`FormRule.kind` - eski estat_logic.js (EL v1.2) funksiyalari (ARCHITECTURE.md 10.1)."""
    CHECK = 'check'          # EL.check: shart buzilsa xato / ogohlantirish
    CALC = 'calc'            # EL.calc: katakka hisoblangan qiymat (server saqlashda qayta hisoblaydi)
    LOCK = 'lock'            # EL.lock: katakni bloklash (shartli, tozalash bilan)
    ONE_OF = 'oneOf'         # EL.oneOf: satrda faqat bitta tanlov
    SANITIZE = 'sanitize'    # EL.sanitize: manfiy son taqiqlanadi, kasr xonalari
    UNIQUE = 'unique'        # EL.dedupe: dinamik bo'limda kod takrorlanmasin (serverda - xato)
    SECTIONS = 'sections'    # EL.sections: bo'lim tablarini ko'rsatish / yashirish (faqat frontend)
    REQUIRED = 'required'    # yangi: shartli majburiylik
    VISIBLE = 'visible'      # yangi: satrni ko'rsatish / yashirish (faqat frontend)


class RuleSeverity(str, enum.Enum):
    ERROR = 'error'          # hisobot yuborilmaydi
    WARNING = 'warning'      # yuborish mumkin, lekin tasdiqlanadi (kerak bo'lsa izoh bilan)


class RulesStatus(str, enum.Enum):
    """`FormVersion.rules_status` - eski logika fayllaridan qancha qoida o'girilgan."""
    NONE = 'none'            # o'girilmagan: frontend "avtomatik tekshiruv yo'q" deb ko'rsatadi
    PARTIAL = 'partial'      # bir qismi
    COMPLETE = 'complete'    # hammasi o'girilgan va testdan o'tgan


# Eski forma JSON'idagi `input_type` -> ValueType (importda ishlatiladi). Berilmagan bo'lsa TEXT.
LEGACY_INPUT_TYPES = {
    'number': ValueType.NUMBER,
    'select': ValueType.CODE,
    'checkbox': ValueType.BOOL,
    'date': ValueType.DATE,
    'text': ValueType.TEXT,
    'textarea': ValueType.TEXT,
    'hidden': ValueType.TEXT,
}

# Eski `mode` (xato yozilganlari bilan) -> CellMode
LEGACY_CELL_MODES = {
    'editable': CellMode.EDITABLE,
    'editeble': CellMode.EDITABLE,
    'editable`': CellMode.EDITABLE,
    'readonly': CellMode.READONLY,
    'disabled': CellMode.READONLY,
    'autocomplete': CellMode.AUTO,
    'autocomplate': CellMode.AUTO,
    'auto_complete': CellMode.AUTO,
}

# Eski JSON'da yopiq katak `data` qiymati (lotin va kirill "x")
CLOSED_CELL_MARKS = frozenset({'x', 'X', 'х', 'Х'})
