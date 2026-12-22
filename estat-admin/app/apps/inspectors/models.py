"""
estat-inspector-service bazasidagi jadvallar (config.routers orqali `inspector` bazaga boradi).
Sxemani estat-inspector-service alembic'i boshqaradi: `apps/inspectors/models/` bilan bir xil bo'lsin.
"""

__all__ = (
    'InspectorPosition',
    'Department',
    'Inspector',
    'InspectorScope',
)

from django.db import models


class InspectorPosition(models.TextChoices):
    INSPECTOR = 'inspector', 'Inspektor'
    SENIOR = 'senior', 'Bosh mutaxassis'
    HEAD = 'head', 'Rahbar'


class TimestampedModel(models.Model):
    id = models.BigAutoField(primary_key=True)
    created_at = models.DateTimeField('Yaratilgan', auto_now_add=True)
    updated_at = models.DateTimeField("O'zgartirilgan", auto_now=True)

    class Meta:
        abstract = True
        managed = False


class Department(TimestampedModel):
    parent = models.ForeignKey(
        'self', on_delete=models.PROTECT, null=True, blank=True, related_name='children',
        verbose_name='Yuqori boshqarma',
    )
    name_uz = models.CharField('Nomi (uz)', max_length=255)
    name_cyr = models.CharField('Nomi (cyr)', max_length=255, null=True, blank=True)
    name_ru = models.CharField('Nomi (ru)', max_length=255, null=True, blank=True)
    name_kr = models.CharField('Nomi (kr)', max_length=255, null=True, blank=True)
    name_en = models.CharField('Nomi (en)', max_length=255, null=True, blank=True)
    region_code = models.CharField(
        'Hudud (SOATO prefiksi)', max_length=16, null=True, blank=True,
        help_text="Masalan 1726 - Toshkent sh. Inspektor soato'si shu bilan boshlanadigan tashkilotlarni ko'radi",
    )
    is_central = models.BooleanField('Markaziy apparat', default=False,
                                     help_text="Butun respublikani ko'radi (hudud hisobga olinmaydi)")
    organization_id = models.BigIntegerField('estat-core tashkilot ID', null=True, blank=True, unique=True)
    is_active = models.BooleanField('Faol', default=True)

    class Meta(TimestampedModel.Meta):
        db_table = 'departments'
        ordering = ('region_code', 'name_uz')
        verbose_name = 'Statistika boshqarmasi'
        verbose_name_plural = 'Statistika boshqarmalari'

    def __str__(self):
        return self.name_uz


class Inspector(TimestampedModel):
    # estat-auth users.id (role=inspector), boshqa baza - ForeignKey emas
    user_id = models.BigIntegerField('Foydalanuvchi ID (estat-auth)', unique=True)
    department = models.ForeignKey(
        Department, on_delete=models.PROTECT, related_name='inspectors', verbose_name='Boshqarma',
    )
    position = models.CharField('Lavozim', max_length=32, choices=InspectorPosition.choices,
                                default=InspectorPosition.INSPECTOR)
    is_active = models.BooleanField('Faol', default=True)

    class Meta(TimestampedModel.Meta):
        db_table = 'inspectors'
        ordering = ('-id',)
        verbose_name = 'Inspektor'
        verbose_name_plural = 'Inspektorlar'

    def __str__(self):
        return f'Inspektor #{self.user_id}'


class InspectorScope(TimestampedModel):
    inspector = models.ForeignKey(Inspector, on_delete=models.CASCADE, related_name='scopes',
                                  verbose_name='Inspektor')
    sphere_id = models.BigIntegerField('Soha ID (estat-core)', null=True, blank=True)
    form_code = models.CharField('Forma kodi', max_length=32, null=True, blank=True)
    region_code = models.CharField('Hudud (SOATO prefiksi)', max_length=16, null=True, blank=True)

    class Meta(TimestampedModel.Meta):
        db_table = 'inspector_scopes'
        verbose_name = 'Ish doirasi'
        verbose_name_plural = 'Ish doiralari'

    def __str__(self):
        parts = [
            f'soha={self.sphere_id}' if self.sphere_id else None,
            f'forma={self.form_code}' if self.form_code else None,
            f'hudud={self.region_code}' if self.region_code else None,
        ]
        return ', '.join(p for p in parts if p) or '-'
