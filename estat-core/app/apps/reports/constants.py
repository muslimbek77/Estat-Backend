__all__ = (
    'ReportStatus',
    'LEGACY_REPORT_STATUS',
    'REPORT_TRANSITIONS',
    'ReportAction',
    'NotificationKind',
    'NotificationLevel',
    'SyncStatus',
)

import enum


class ReportStatus(str, enum.Enum):
    """
    Hisobot holati. Eski tizimda butun son edi (0..4) va `ReportRoot`, `Report`, `Notification`
    uchalasida bir xil `STATUSES` qayta yozilgan edi.
    """
    DRAFT = 'draft'            # tashkilot to'ldiryapti, hali yubormagan       (eski 0 PENDING)
    SUBMITTED = 'submitted'    # yuborildi, inspektor kutilmoqda              (eski 4 SUBMITTED)
    IN_REVIEW = 'in_review'    # inspektor biriktirildi, ko'rib chiqilmoqda   (eski 1 IN_PROCESS)
    REJECTED = 'rejected'      # qaytarildi, tashkilot tuzatishi kerak        (eski 3 REJECTED)
    ACCEPTED = 'accepted'      # qabul qilindi                                (eski 2 ACCEPTED)


# Eski bazadagi butun son -> yangi holat (ma'lumot ko'chirishda ishlatiladi)
LEGACY_REPORT_STATUS = {
    0: ReportStatus.DRAFT,
    1: ReportStatus.IN_REVIEW,
    2: ReportStatus.ACCEPTED,
    3: ReportStatus.REJECTED,
    4: ReportStatus.SUBMITTED,
}

# Ruxsat etilgan o'tishlar. Servis qatlamida tekshiriladi: masalan qabul qilingan hisobotni
# tashkilot qayta tahrirlay olmaydi (eski tizimda update har qanday holatda PENDING ga qaytarardi).
REPORT_TRANSITIONS: dict[ReportStatus, frozenset[ReportStatus]] = {
    ReportStatus.DRAFT: frozenset({ReportStatus.SUBMITTED}),
    ReportStatus.SUBMITTED: frozenset({ReportStatus.IN_REVIEW, ReportStatus.DRAFT}),
    ReportStatus.IN_REVIEW: frozenset({ReportStatus.ACCEPTED, ReportStatus.REJECTED, ReportStatus.SUBMITTED}),
    ReportStatus.REJECTED: frozenset({ReportStatus.DRAFT, ReportStatus.SUBMITTED}),
    ReportStatus.ACCEPTED: frozenset({ReportStatus.IN_REVIEW}),  # faqat admin/inspektor qayta ochadi
}


class ReportAction(str, enum.Enum):
    """`ReportEvent.action` - hisobot tarixidagi hodisa turi."""
    CREATED = 'created'
    UPDATED = 'updated'            # bo'lim ma'lumotlari saqlandi
    SUBMITTED = 'submitted'
    WITHDRAWN = 'withdrawn'        # tashkilot yuborilgan hisobotni qaytarib oldi (inspektor olmasidan oldin)
    ASSIGNED = 'assigned'          # inspektor o'ziga oldi (eski InspectorAssignView)
    UNASSIGNED = 'unassigned'      # inspektor qaytardi (eski InspectorDisconnectView)
    ACCEPTED = 'accepted'
    REJECTED = 'rejected'
    REOPENED = 'reopened'
    COMMENTED = 'commented'        # izoh (eski ReportReview)


class NotificationKind(str, enum.Enum):
    REPORT_STATUS = 'report_status'  # hisobot holati o'zgardi (eski Notification)
    WARNING = 'warning'              # forma bo'yicha ogohlantirish (eski app.Warning)
    ANNOUNCEMENT = 'announcement'    # e'lon / yangilik


class NotificationLevel(str, enum.Enum):
    """Eski `alert-info` / `alert-success` ... (CSS klass nomlari bazada saqlanardi)."""
    INFO = 'info'
    SUCCESS = 'success'
    WARNING = 'warning'
    DANGER = 'danger'


class SyncStatus(str, enum.Enum):
    """Tashqi registrga yuborish holati (eski SkfSaveSentToRegister.is_sent / response_status o'rniga)."""
    PENDING = 'pending'
    SENT = 'sent'
    FAILED = 'failed'
    SKIPPED = 'skipped'    # yangiroq o'zgarish keldi, bunisi endi yuborilmaydi (eski is_updated=False)
