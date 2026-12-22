__all__ = (
    'ServiceModel',
    'I18nNameMixin',
)

from django.db import models


class ServiceModel(models.Model):
    """
    estat-core jadvallari uchun asos. Jadvallarni estat-core alembic'i yaratadi (managed=False),
    shu sababli ustun nomi/turi u yerdagi SQLAlchemy model bilan bir xil bo'lishi shart.
    Har bir modelda `class Meta(ServiceModel.Meta)` - shunda managed=False meros bo'ladi.
    """
    id = models.BigAutoField(primary_key=True)
    created_at = models.DateTimeField('Yaratilgan', auto_now_add=True)
    updated_at = models.DateTimeField("O'zgartirilgan", auto_now=True)

    class Meta:
        abstract = True
        managed = False


class I18nNameMixin(models.Model):
    # uz (lotin, majburiy), cyr (o'zbek kirill), ru, kr (qoraqalpoq), en. Bo'sh tilda uz ko'rsatiladi
    name_uz = models.CharField('Nomi (uz)', max_length=150)
    name_cyr = models.CharField('Nomi (cyr)', max_length=150, null=True, blank=True)
    name_ru = models.CharField('Nomi (ru)', max_length=150, null=True, blank=True)
    name_kr = models.CharField('Nomi (kr)', max_length=150, null=True, blank=True)
    name_en = models.CharField('Nomi (en)', max_length=150, null=True, blank=True)

    class Meta:
        abstract = True

    def __str__(self):
        return self.name_uz
