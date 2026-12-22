__all__ = (
    'Region',
    'Sphere',
    'Period',
    'CodeGroup',
    'Code',
)

from django.db import models

from .base import ServiceModel, I18nNameMixin
from .choices import RegionLevel, PeriodType


class Region(I18nNameMixin, ServiceModel):
    code = models.CharField('SOATO kodi', max_length=16, unique=True)
    parent = models.ForeignKey(
        'self', on_delete=models.PROTECT, null=True, blank=True, related_name='children', verbose_name='Yuqori hudud',
    )
    level = models.CharField('Daraja', max_length=16, choices=RegionLevel.choices)
    order = models.IntegerField('Tartib', default=0)
    is_active = models.BooleanField('Faol', default=True)

    class Meta(ServiceModel.Meta):
        db_table = 'regions'
        ordering = ('order', 'code')
        verbose_name = 'Hudud'
        verbose_name_plural = 'Hududlar (SOATO)'

    def __str__(self):
        return f'{self.code} {self.name_uz}'


class Sphere(I18nNameMixin, ServiceModel):
    slug = models.CharField(max_length=64, unique=True, null=True, blank=True)
    description = models.TextField('Tavsif', null=True, blank=True)
    order = models.IntegerField('Tartib', default=0)
    is_active = models.BooleanField('Faol', default=True)

    class Meta(ServiceModel.Meta):
        db_table = 'spheres'
        ordering = ('order', 'id')
        verbose_name = 'Soha'
        verbose_name_plural = 'Sohalar'


class Period(I18nNameMixin, ServiceModel):
    name_uz = models.CharField('Nomi (uz)', max_length=100)
    name_cyr = models.CharField('Nomi (cyr)', max_length=100, null=True, blank=True)
    name_ru = models.CharField('Nomi (ru)', max_length=100, null=True, blank=True)
    name_kr = models.CharField('Nomi (kr)', max_length=100, null=True, blank=True)
    name_en = models.CharField('Nomi (en)', max_length=100, null=True, blank=True)
    period_type = models.CharField('Davriylik', max_length=16, choices=PeriodType.choices)
    number = models.SmallIntegerField('Tartib raqami', default=1, help_text='Oy 1..12, chorak 1..4, yillik 1')
    order = models.SmallIntegerField('Tartib', default=0)

    class Meta(ServiceModel.Meta):
        db_table = 'periods'
        ordering = ('period_type', 'number')
        verbose_name = 'Davr'
        verbose_name_plural = 'Davrlar'
        constraints = [
            models.UniqueConstraint(fields=('period_type', 'number'), name='uq_periods_period_type_number'),
        ]


class CodeGroup(ServiceModel):
    slug = models.CharField(
        'Kalit', max_length=100, unique=True, help_text="Forma JSON'lari shu nom bilan murojaat qiladi (masalan OKED)",
    )
    name = models.CharField('Nomi', max_length=255)
    description = models.TextField('Tavsif', null=True, blank=True)
    is_active = models.BooleanField('Faol', default=True)

    class Meta(ServiceModel.Meta):
        db_table = 'code_groups'
        ordering = ('slug',)
        verbose_name = 'Klassifikator guruhi'
        verbose_name_plural = 'Klassifikator guruhlari'

    def __str__(self):
        return f'{self.slug} - {self.name}'


class Code(ServiceModel):
    group = models.ForeignKey(CodeGroup, on_delete=models.CASCADE, related_name='codes', verbose_name='Guruh')
    parent = models.ForeignKey(
        'self', on_delete=models.SET_NULL, null=True, blank=True, related_name='children', verbose_name='Bog\'langan kod',
    )
    code = models.CharField('Kod (uz)', max_length=255)
    code_ru = models.CharField('Kod (ru)', max_length=255, null=True, blank=True)
    contents = models.JSONField(
        'Matnlar', default=list, blank=True, help_text='[{"uz": "...", "ru": "..."}, ...]',
    )
    order = models.IntegerField('Tartib', default=0)
    is_active = models.BooleanField('Faol', default=True)

    class Meta(ServiceModel.Meta):
        db_table = 'codes'
        ordering = ('group_id', 'order', 'code')
        verbose_name = 'Klassifikator elementi'
        verbose_name_plural = 'Klassifikator elementlari'

    def __str__(self):
        return self.code
