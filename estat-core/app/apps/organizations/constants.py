__all__ = (
    'MemberPosition',
    'MemberAction',
)

import enum


class MemberPosition(str, enum.Enum):
    """
    Tashkilot xodimining lavozimi (hisobot topshirish huquqi bilan). Eski `Staff.USER_TYPES`.
    Eski `inspector` qiymati bu yerdan olib tashlandi: inspektorlar estat-inspector-service da.
    """
    MANAGER = 'manager'          # rahbar
    ACCOUNTANT = 'accountant'    # bosh hisobchi / hisobchi
    EMPLOYEE = 'employee'        # rahbar vakolat bergan boshqa xodim


class MemberAction(str, enum.Enum):
    """`OrganizationMemberLog.action` (qiymatlarni DB trigger yozadi)."""
    ADDED = 'added'
    REMOVED = 'removed'
