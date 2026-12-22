__all__ = (
    'Form',
    'FormVersion',
    'FormSchedule',
    'FormSection',
    'FormColumn',
    'FormRow',
    'FormCode',
    'FormRule',
)

from django.db import models

from .base import ServiceModel
from .choices import (
    FormVersionStatus, SectionKind, RowKind, ColumnScope, ColumnRole, ValueType, CellMode,
    RuleKind, RuleSeverity, RulesStatus,
)
from .references import Sphere, Period, Code, CodeGroup


class Form(ServiceModel):
    """Barqaror forma (1-korxona ...). Tuzilmasi yil versiyalarida: `FormVersion`."""
    code = models.CharField('Forma kodi', max_length=32, unique=True)
    sphere = models.ForeignKey(Sphere, on_delete=models.PROTECT, related_name='forms', verbose_name='Soha')
    # Davriylik - shu davrdan (period.period_type)
    period = models.ForeignKey(Period, on_delete=models.PROTECT, related_name='forms', verbose_name='Davr')
    name_uz = models.CharField('Nomi (uz)', max_length=500)
    name_cyr = models.CharField('Nomi (cyr)', max_length=500, null=True, blank=True)
    name_ru = models.CharField('Nomi (ru)', max_length=500, null=True, blank=True)
    name_kr = models.CharField('Nomi (kr)', max_length=500, null=True, blank=True)
    name_en = models.CharField('Nomi (en)', max_length=500, null=True, blank=True)
    order = models.IntegerField('Tartib', default=0)
    is_active = models.BooleanField('Faol', default=True)
    is_open = models.BooleanField('Topshirish ochiq', default=True)

    class Meta(ServiceModel.Meta):
        db_table = 'forms'
        ordering = ('sphere_id', 'order', 'code')
        verbose_name = 'Forma'
        verbose_name_plural = 'Formalar'

    def __str__(self):
        return f'{self.code} {self.name_uz}'


class FormVersion(ServiceModel):
    """`year` dan boshlab, keyingi versiya chiqquncha amal qiladi."""
    form = models.ForeignKey(Form, on_delete=models.CASCADE, related_name='versions', verbose_name='Forma')
    year = models.SmallIntegerField('Qaysi yildan', help_text='Keyingi versiya chiqquncha amal qiladi')
    status = models.CharField('Holat', max_length=16, choices=FormVersionStatus.choices,
                              default=FormVersionStatus.DRAFT)
    title_uz = models.CharField('Rasmiy nom (uz)', max_length=500, null=True, blank=True,
                                help_text="Bo'sh bo'lsa forma nomi ishlatiladi")
    title_cyr = models.CharField('Rasmiy nom (cyr)', max_length=500, null=True, blank=True)
    title_ru = models.CharField('Rasmiy nom (ru)', max_length=500, null=True, blank=True)
    title_kr = models.CharField('Rasmiy nom (kr)', max_length=500, null=True, blank=True)
    title_en = models.CharField('Rasmiy nom (en)', max_length=500, null=True, blank=True)
    deadline_note_uz = models.CharField('Muddat izohi (uz)', max_length=255, null=True, blank=True)
    deadline_note_ru = models.CharField('Muddat izohi (ru)', max_length=255, null=True, blank=True)
    published_at = models.DateTimeField("E'lon qilingan", null=True, blank=True)
    rules_status = models.CharField(
        'Qoidalar holati', max_length=16, choices=RulesStatus.choices, default=RulesStatus.NONE,
        help_text="Eski logika fayllaridan qancha qoida o'girilgan. none/partial bo'lsa frontend ogohlantiradi",
    )
    rule_sources = models.JSONField(
        'Qoidalar manbalari', default=dict, blank=True,
        help_text='Boshqa forma hisobotlari: {"fx4": {"form": "622", "section": "form_622_4", "year": 0, '
                  '"period": {"type": "quarter", "number": 4}}}',
    )

    class Meta(ServiceModel.Meta):
        db_table = 'form_versions'
        ordering = ('form_id', '-year')
        verbose_name = 'Forma versiyasi'
        verbose_name_plural = 'Forma versiyalari'
        constraints = [models.UniqueConstraint(fields=('form', 'year'), name='uq_form_versions_form_id_year')]

    def __str__(self):
        return f'{self.form.code} ({self.year})'


class FormSchedule(ServiceModel):
    form = models.ForeignKey(Form, on_delete=models.CASCADE, related_name='schedules', verbose_name='Forma')
    year = models.SmallIntegerField('Hisobot yili')
    period = models.ForeignKey(Period, on_delete=models.PROTECT, verbose_name='Davr')
    opens_on = models.DateField('Ochiladi', null=True, blank=True)
    deadline = models.DateField('Oxirgi muddat', null=True, blank=True)
    is_open = models.BooleanField('Ochiq', default=True)

    class Meta(ServiceModel.Meta):
        db_table = 'form_schedules'
        ordering = ('-year', 'period__number')
        verbose_name = 'Topshirish jadvali'
        verbose_name_plural = 'Topshirish jadvallari'
        constraints = [
            models.UniqueConstraint(fields=('form', 'year', 'period'), name='uq_form_schedules_form_year_period'),
        ]

    def __str__(self):
        return f'{self.form.code} {self.year} / {self.period}'


class FormSection(ServiceModel):
    form_version = models.ForeignKey(
        FormVersion, on_delete=models.CASCADE, related_name='sections', verbose_name='Forma versiyasi',
    )
    code = models.CharField('Bo\'lim kodi', max_length=64, help_text='Eski json_form_id')
    order = models.IntegerField('Tartib', default=0)
    kind = models.CharField('Turi', max_length=16, choices=SectionKind.choices, default=SectionKind.FIXED)
    title_uz = models.CharField('Sarlavha (uz)', max_length=500, default='', blank=True)
    title_cyr = models.CharField('Sarlavha (cyr)', max_length=500, null=True, blank=True)
    title_ru = models.CharField('Sarlavha (ru)', max_length=500, null=True, blank=True)
    title_kr = models.CharField('Sarlavha (kr)', max_length=500, null=True, blank=True)
    title_en = models.CharField('Sarlavha (en)', max_length=500, null=True, blank=True)
    chapter_uz = models.CharField('Bob (uz)', max_length=255, null=True, blank=True)
    chapter_ru = models.CharField('Bob (ru)', max_length=255, null=True, blank=True)
    paragraph_uz = models.CharField('Paragraf (uz)', max_length=255, null=True, blank=True)
    paragraph_ru = models.CharField('Paragraf (ru)', max_length=255, null=True, blank=True)
    instruction_file_uz = models.CharField('Yo\'riqnoma fayli (uz)', max_length=255, null=True, blank=True,
                                           help_text='MinIO obyekt kaliti')
    instruction_file_ru = models.CharField('Yo\'riqnoma fayli (ru)', max_length=255, null=True, blank=True)
    is_submittable = models.BooleanField('Topshirish bo\'limi', default=False)
    layout = models.JSONField("Ko'rinish", default=dict, blank=True,
                              help_text="Faqat frontend uchun (statik matnlar, birlashtirilgan kataklar). "
                                        "Qiymat turlari - ustunlarda")

    class Meta(ServiceModel.Meta):
        db_table = 'form_sections'
        ordering = ('form_version_id', 'order')
        verbose_name = 'Forma bo\'limi'
        verbose_name_plural = 'Forma bo\'limlari'
        constraints = [
            models.UniqueConstraint(fields=('form_version', 'code'), name='uq_form_sections_version_code'),
        ]

    def __str__(self):
        return f'{self.code}: {self.title_uz}'


class FormColumn(ServiceModel):
    """Bo'lim ustuni: `g1`, `g2` ... nimani bildirishi."""
    section = models.ForeignKey(FormSection, on_delete=models.CASCADE, related_name='columns', verbose_name="Bo'lim")
    scope = models.CharField('Qayerda', max_length=8, choices=ColumnScope.choices, default=ColumnScope.ROW)
    key = models.CharField('Kalit', max_length=16, help_text="g3 - rasmiy formadagi 3-ustun")
    number = models.PositiveSmallIntegerField('Ustun raqami')
    title_uz = models.CharField('Nomi (uz)', max_length=500, null=True, blank=True)
    title_cyr = models.CharField('Nomi (cyr)', max_length=500, null=True, blank=True)
    title_ru = models.CharField('Nomi (ru)', max_length=500, null=True, blank=True)
    title_kr = models.CharField('Nomi (kr)', max_length=500, null=True, blank=True)
    title_en = models.CharField('Nomi (en)', max_length=500, null=True, blank=True)
    role = models.CharField('Vazifasi', max_length=16, choices=ColumnRole.choices, default=ColumnRole.VALUE)
    value_type = models.CharField('Qiymat turi', max_length=16, choices=ValueType.choices, default=ValueType.NUMBER)
    precision = models.SmallIntegerField('Kasr xonalari', null=True, blank=True,
                                         help_text="0 - butun son, bo'sh - cheklanmagan")
    unit = models.CharField("O'lchov birligi", max_length=64, null=True, blank=True)
    code_group = models.ForeignKey(
        CodeGroup, on_delete=models.PROTECT, null=True, blank=True, verbose_name='Klassifikator',
        help_text="Qiymat turi 'Klassifikator' bo'lsa",
    )
    mode = models.CharField('Rejim', max_length=16, choices=CellMode.choices, default=CellMode.EDITABLE)
    is_required = models.BooleanField('Majburiy', default=False)

    class Meta(ServiceModel.Meta):
        db_table = 'form_columns'
        ordering = ('section_id', 'scope', 'number')
        verbose_name = 'Forma ustuni'
        verbose_name_plural = 'Forma ustunlari'
        constraints = [
            models.UniqueConstraint(fields=('section', 'scope', 'key'), name='uq_form_columns_section_scope_key'),
        ]

    def __str__(self):
        return f'{self.key}: {self.title_uz}' if self.title_uz else self.key


class FormRow(ServiceModel):
    """Bo'lim satri: `101`, `102` ... satr kodlari."""
    section = models.ForeignKey(FormSection, on_delete=models.CASCADE, related_name='rows', verbose_name="Bo'lim")
    code = models.CharField('Satr kodi', max_length=64)
    order = models.IntegerField('Tartib', default=0)
    kind = models.CharField('Turi', max_length=16, choices=RowKind.choices, default=RowKind.FIXED)
    title_uz = models.TextField('Nomi (uz)', null=True, blank=True)
    title_cyr = models.TextField('Nomi (cyr)', null=True, blank=True)
    title_ru = models.TextField('Nomi (ru)', null=True, blank=True)
    title_kr = models.TextField('Nomi (kr)', null=True, blank=True)
    title_en = models.TextField('Nomi (en)', null=True, blank=True)
    level = models.PositiveSmallIntegerField('Chekinish', default=0,
                                             help_text='0 - asosiy satr, 1 - "shu jumladan" ... (0-10)')
    has_children = models.BooleanField('Ichki satrlar', default=False)
    cells = models.JSONField('Katak farqlari', default=dict, blank=True,
                             help_text='Ustun ta\'rifidan farq qiladigan kataklar: {"g3": {"mode": "closed"}}')

    class Meta(ServiceModel.Meta):
        db_table = 'form_rows'
        ordering = ('section_id', 'order')
        verbose_name = 'Forma satri'
        verbose_name_plural = 'Forma satrlari'
        constraints = [models.UniqueConstraint(fields=('section', 'code'), name='uq_form_rows_section_code')]

    def __str__(self):
        return self.code


class FormCode(ServiceModel):
    form_version = models.ForeignKey(
        FormVersion, on_delete=models.CASCADE, related_name='form_codes', verbose_name='Forma versiyasi',
    )
    code = models.ForeignKey(Code, on_delete=models.CASCADE, related_name='form_links', verbose_name='Kod')

    class Meta(ServiceModel.Meta):
        db_table = 'form_codes'
        verbose_name = 'Forma klassifikatori'
        verbose_name_plural = 'Forma klassifikatorlari'
        constraints = [
            models.UniqueConstraint(fields=('form_version', 'code'), name='uq_form_codes_version_code'),
        ]

    def __str__(self):
        return f'{self.form_version_id} - {self.code}'


class FormRule(ServiceModel):
    """
    Forma qoidasi: `spec` - eski estat_logic.js (EL v1.2) spec'i JSON ko'rinishida. Frontend va server bir xil bajaradi.
    Odatda `rules/<forma>/<yil>.json` fayldan `cli.py import-rules` bilan yuklanadi (fayl - asosiy manba).
    """
    form_version = models.ForeignKey(
        FormVersion, on_delete=models.CASCADE, related_name='rules', verbose_name='Forma versiyasi',
    )
    section = models.ForeignKey(
        FormSection, on_delete=models.CASCADE, null=True, blank=True, related_name='rules', verbose_name="Bo'lim",
        help_text="Bo'sh - yakuniy qoida (faqat yuborishda, butun hisobot bo'yicha)",
    )
    order = models.IntegerField('Tartib', default=0)
    no = models.CharField('Raqami', max_length=32, null=True, blank=True, help_text='Hujjatdagi raqam: "3.6"')
    kind = models.CharField('Turi', max_length=16, choices=RuleKind.choices)
    severity = models.CharField('Darajasi', max_length=8, choices=RuleSeverity.choices, default=RuleSeverity.ERROR)
    needs_comment = models.BooleanField('Izoh majburiy', default=False,
                                        help_text='Ogohlantirish tasdiqlanganda izoh (kamida 10 belgi)')
    spec = models.JSONField('Spec (EL)')
    is_active = models.BooleanField('Faol', default=True)
    note = models.TextField('Izoh', null=True, blank=True, help_text="Qayerdan o'girilgan (eski fayl va funksiya)")

    class Meta(ServiceModel.Meta):
        db_table = 'form_rules'
        ordering = ('form_version_id', 'order')
        verbose_name = 'Forma qoidasi'
        verbose_name_plural = 'Forma qoidalari'

    def __str__(self):
        return f'{self.kind} {self.no or self.pk}'
