__all__ = (
    'Report',
    'ReportSection',
    'ReportRow',
    'ReportCellComment',
    'ReportSubmission',
    'ReportEvent',
    'Notification',
    'OkedChange',
    'RegistrySyncLog',
)

import uuid

from django.db import models

from .base import ServiceModel
from .choices import ReportStatus, ReportAction, NotificationKind, NotificationLevel, SyncStatus
from .forms import Form, FormSection, FormVersion
from .organizations import Organization
from .references import Period


class Report(ServiceModel):
    uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    organization = models.ForeignKey(
        Organization, on_delete=models.PROTECT, related_name='reports', verbose_name='Tashkilot',
    )
    form = models.ForeignKey(Form, on_delete=models.PROTECT, related_name='reports', verbose_name='Forma')
    form_version = models.ForeignKey(
        FormVersion, on_delete=models.PROTECT, related_name='reports', verbose_name='Forma versiyasi',
    )
    year = models.SmallIntegerField('Yil')
    period = models.ForeignKey(Period, on_delete=models.PROTECT, verbose_name='Davr')
    soato = models.CharField('SOATO', max_length=10, null=True, blank=True,
                             help_text='Hisobot yaratilgan paytdagi hudud (tashkilotdan nusxa)')
    oked = models.CharField('OKED', max_length=10, null=True, blank=True)
    status = models.CharField('Holat', max_length=16, choices=ReportStatus.choices, default=ReportStatus.DRAFT)
    author_user_id = models.BigIntegerField('Muallif ID', null=True, blank=True)
    inspector_user_id = models.BigIntegerField('Inspektor ID', null=True, blank=True)
    review_comment = models.TextField('Inspektor xulosasi', null=True, blank=True)
    attempts = models.IntegerField('Urinishlar', default=0)
    submitted_at = models.DateTimeField('Yuborilgan', null=True, blank=True)
    assigned_at = models.DateTimeField('Biriktirilgan', null=True, blank=True)
    reviewed_at = models.DateTimeField('Tekshirilgan', null=True, blank=True)

    class Meta(ServiceModel.Meta):
        db_table = 'reports'
        ordering = ('-id',)
        verbose_name = 'Hisobot'
        verbose_name_plural = 'Hisobotlar'
        constraints = [
            models.UniqueConstraint(
                fields=('organization', 'form', 'year', 'period'), name='uq_reports_org_form_year_period',
            ),
        ]

    def __str__(self):
        return f'#{self.id} {self.form.code} {self.year}'


class ReportSection(ServiceModel):
    report = models.ForeignKey(Report, on_delete=models.CASCADE, related_name='sections', verbose_name='Hisobot')
    form_section = models.ForeignKey(FormSection, on_delete=models.PROTECT, verbose_name="Forma bo'limi")
    version = models.IntegerField('Versiya', default=0, help_text="Har saqlashda +1 (API'da ETag)")
    updated_by_user_id = models.BigIntegerField('Oxirgi saqlagan ID', null=True, blank=True)
    ip_address = models.GenericIPAddressField('IP', null=True, blank=True)

    class Meta(ServiceModel.Meta):
        db_table = 'report_sections'
        verbose_name = "Hisobot bo'limi"
        verbose_name_plural = "Hisobot bo'limlari"

    def __str__(self):
        return f'{self.report_id} / {self.form_section_id}'


class ReportRow(models.Model):
    """Eng katta jadval: vaqt ustunlari yo'q (bo'lim qachon o'zgargani `ReportSection.updated_at` da)."""
    id = models.BigAutoField(primary_key=True)
    report_section = models.ForeignKey(
        ReportSection, on_delete=models.CASCADE, related_name='rows', verbose_name="Bo'lim",
    )
    parent = models.ForeignKey(
        'self', on_delete=models.CASCADE, null=True, blank=True, related_name='children', verbose_name='Ota qator',
    )
    row_uid = models.UUIDField('Satr UUID', default=uuid.uuid4, editable=False)
    row_code = models.CharField('Satr kodi', max_length=64)
    row_index = models.IntegerField('Tartib', default=0)
    values = models.JSONField('Qiymatlar', default=dict, blank=True,
                              help_text='{"g2": 1250.5, "g3": "0101"} - kalit forma ustuni, qiymat tiplangan')

    class Meta:
        managed = False
        db_table = 'report_rows'
        ordering = ('row_index',)
        verbose_name = 'Hisobot qatori'
        verbose_name_plural = 'Hisobot qatorlari'

    def __str__(self):
        return f'{self.row_code} [{self.row_index}]'


class ReportCellComment(ServiceModel):
    row = models.ForeignKey(ReportRow, on_delete=models.CASCADE, related_name='comments', verbose_name='Qator')
    column = models.CharField('Ustun', max_length=16)
    comment = models.TextField('Izoh')
    author_user_id = models.BigIntegerField('Muallif ID', null=True, blank=True)
    is_resolved = models.BooleanField('Hal qilingan', default=False)

    class Meta(ServiceModel.Meta):
        db_table = 'report_cell_comments'
        verbose_name = 'Katak izohi'
        verbose_name_plural = 'Katak izohlari'


class ReportSubmission(models.Model):
    """Har yuborishda hisobotning to'liq nusxasi (faqat yoziladi)."""
    id = models.BigAutoField(primary_key=True)
    created_at = models.DateTimeField('Yuborilgan', auto_now_add=True)
    report = models.ForeignKey(Report, on_delete=models.CASCADE, related_name='submissions', verbose_name='Hisobot')
    attempt = models.IntegerField('Urinish')
    submitted_by_user_id = models.BigIntegerField('Kim yubordi (ID)', null=True, blank=True)
    ip_address = models.GenericIPAddressField('IP', null=True, blank=True)
    snapshot = models.JSONField('Nusxa')

    class Meta:
        managed = False
        db_table = 'report_submissions'
        ordering = ('attempt',)
        verbose_name = 'Yuborilgan nusxa'
        verbose_name_plural = 'Yuborilgan nusxalar'

    def __str__(self):
        return f'{self.report_id} / {self.attempt}-urinish'


class ReportEvent(models.Model):
    """Faqat yoziladigan jurnal (updated_at yo'q)."""
    id = models.BigAutoField(primary_key=True)
    created_at = models.DateTimeField('Vaqt', auto_now_add=True)
    report = models.ForeignKey(Report, on_delete=models.CASCADE, related_name='events', verbose_name='Hisobot')
    action = models.CharField('Hodisa', max_length=32, choices=ReportAction.choices)
    from_status = models.CharField('Oldingi holat', max_length=16, choices=ReportStatus.choices, null=True, blank=True)
    to_status = models.CharField('Yangi holat', max_length=16, choices=ReportStatus.choices, null=True, blank=True)
    actor_user_id = models.BigIntegerField('Kim (ID)', null=True, blank=True)
    actor_role = models.CharField('Rol', max_length=32, null=True, blank=True)
    comment = models.TextField('Izoh', null=True, blank=True)
    payload = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField('IP', null=True, blank=True)

    class Meta:
        managed = False
        db_table = 'report_events'
        ordering = ('created_at',)
        verbose_name = 'Hisobot tarixi'
        verbose_name_plural = 'Hisobot tarixi'

    def __str__(self):
        return f'{self.get_action_display()} ({self.created_at:%Y-%m-%d %H:%M})'


class Notification(ServiceModel):
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name='notifications', verbose_name='Tashkilot',
    )
    # Eski `root`: hisobotga oid xabar shu orqali bog'lanadi (forma / yil / davr hisobotdan)
    report = models.ForeignKey(
        Report, on_delete=models.CASCADE, null=True, blank=True, related_name='notifications', verbose_name='Hisobot',
        help_text="Hisobotga oid bo'lmagan xabar (e'lon, ogohlantirish) uchun bo'sh qoldiriladi",
    )
    kind = models.CharField('Turi', max_length=32, choices=NotificationKind.choices,
                            default=NotificationKind.REPORT_STATUS)
    level = models.CharField("Ko'rinish", max_length=16, choices=NotificationLevel.choices,
                             default=NotificationLevel.INFO)
    title = models.CharField('Sarlavha', max_length=255, null=True, blank=True)
    message = models.TextField('Xabar')
    sender_user_id = models.BigIntegerField('Yuboruvchi ID', null=True, blank=True)
    is_read = models.BooleanField("O'qilgan", default=False)
    read_at = models.DateTimeField("O'qilgan vaqt", null=True, blank=True)

    class Meta(ServiceModel.Meta):
        db_table = 'notifications'
        ordering = ('-created_at',)
        verbose_name = 'Bildirishnoma'
        verbose_name_plural = 'Bildirishnomalar'

    def __str__(self):
        return self.title or self.message[:60]


class OkedChange(ServiceModel):
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name='oked_changes', verbose_name='Tashkilot',
    )
    report = models.ForeignKey(Report, on_delete=models.CASCADE, related_name='oked_changes', verbose_name='Hisobot')
    year = models.SmallIntegerField('Yil')
    old_oked = models.CharField('Eski OKED', max_length=10, null=True, blank=True)
    new_oked = models.CharField('Yangi OKED', max_length=10, null=True, blank=True)
    employees = models.IntegerField('Xodimlar soni', null=True, blank=True)
    belongs = models.BooleanField('Tegishli', default=False)
    ptp = models.SmallIntegerField('PTP', null=True, blank=True)
    is_latest = models.BooleanField('Oxirgisi', default=True)
    report_status = models.CharField('Hisobot holati', max_length=16, choices=ReportStatus.choices,
                                     null=True, blank=True)
    sync_status = models.CharField('Registr holati', max_length=16, choices=SyncStatus.choices,
                                   default=SyncStatus.PENDING)
    sync_attempts = models.SmallIntegerField('Urinishlar', default=0)
    synced_at = models.DateTimeField('Yuborilgan', null=True, blank=True)
    response_code = models.IntegerField('Javob kodi', null=True, blank=True)
    response_message = models.TextField('Javob', null=True, blank=True)
    registry_note_id = models.BigIntegerField('Registr ID', null=True, blank=True)

    class Meta(ServiceModel.Meta):
        db_table = 'oked_changes'
        ordering = ('-created_at',)
        verbose_name = "OKED o'zgarishi"
        verbose_name_plural = "OKED o'zgarishlari"

    def __str__(self):
        return f'{self.old_oked} -> {self.new_oked}'


class RegistrySyncLog(models.Model):
    id = models.BigAutoField(primary_key=True)
    created_at = models.DateTimeField('Vaqt', auto_now_add=True)
    oked_change = models.ForeignKey(OkedChange, on_delete=models.CASCADE, related_name='logs')
    request_body = models.JSONField("So'rov", null=True, blank=True)
    response_code = models.IntegerField('Javob kodi', null=True, blank=True)
    response_body = models.TextField('Javob', null=True, blank=True)
    duration_ms = models.IntegerField('Davomiyligi (ms)', null=True, blank=True)

    class Meta:
        managed = False
        db_table = 'registry_sync_logs'
        ordering = ('-created_at',)
        verbose_name = "Registr so'rovi"
        verbose_name_plural = "Registr so'rovlari"
