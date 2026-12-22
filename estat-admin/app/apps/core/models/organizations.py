__all__ = (
    'Organization',
    'OrganizationMember',
    'OrganizationCode',
    'OrganizationMemberLog',
)

import uuid

from django.core.validators import MinLengthValidator
from django.db import models

from .base import ServiceModel
from .choices import MemberAction, MemberPosition
from .references import Region, Code


class Organization(ServiceModel):
    uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    inn = models.CharField('STIR', max_length=14)
    okpo = models.CharField('OKPO', max_length=10, null=True, blank=True)
    name = models.CharField('Nomi', max_length=500, null=True, blank=True)
    region = models.ForeignKey(
        Region, on_delete=models.SET_NULL, null=True, blank=True, related_name='organizations', verbose_name='Hudud',
    )
    address = models.CharField('Manzil', max_length=500, null=True, blank=True)
    phone = models.CharField('Telefon', max_length=50, null=True, blank=True)
    email = models.EmailField(max_length=255, null=True, blank=True)
    soato = models.CharField('SOATO', max_length=14, validators=[MinLengthValidator(7)], null=True, blank=True)
    oked = models.CharField('OKED', max_length=5, null=True, blank=True)
    soogu = models.CharField('SOOGU', max_length=10, null=True, blank=True)
    skfs = models.CharField('SKFS', max_length=3, null=True, blank=True)
    opf = models.CharField('OPF', max_length=3, null=True, blank=True)
    ptp = models.CharField('PTP', max_length=1, null=True, blank=True)
    is_active = models.BooleanField('Faol', default=True)
    is_test = models.BooleanField('Test tashkilot', default=False)
    contact_verified_at = models.DateTimeField('Kontakt tasdiqlangan', null=True, blank=True)
    synced_at = models.DateTimeField('Registr bilan sinxronlangan', null=True, blank=True)

    class Meta(ServiceModel.Meta):
        db_table = 'organizations'
        ordering = ('-id',)
        verbose_name = 'Tashkilot'
        verbose_name_plural = 'Tashkilotlar'
        constraints = [
            models.UniqueConstraint(fields=('inn', 'okpo'), name='uq_organizations_inn_okpo'),
            models.CheckConstraint(
                condition=models.Q(soato__length__range=(7, 14)), name='ck_organizations_soato_length',
            ),
        ]

    def __str__(self):
        return f'{self.inn} {self.name or ""}'.strip()


class OrganizationMember(ServiceModel):
    """
    Foydalanuvchi <-> tashkilot bog'lanishi. Shaxsiy ma'lumot (F.I.Sh., JShShIR, telefon) bu yerda emas,
    estat-auth `users` jadvalida.
    """
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name='members', verbose_name='Tashkilot',
    )
    # estat-auth users.id (boshqa baza, ForeignKey emas)
    user_id = models.BigIntegerField('Foydalanuvchi ID (estat-auth)')
    position = models.CharField('Lavozim', max_length=32, choices=MemberPosition.choices,
                                default=MemberPosition.ACCOUNTANT)
    added_by_user_id = models.BigIntegerField("Kim qo'shdi (ID)", null=True, blank=True)

    class Meta(ServiceModel.Meta):
        db_table = 'organization_members'
        verbose_name = 'Tashkilot xodimi'
        verbose_name_plural = 'Tashkilot xodimlari'
        constraints = [
            models.UniqueConstraint(fields=('organization', 'user_id'), name='uq_organization_members_org_user'),
        ]

    def __str__(self):
        return f'{self.organization_id}:{self.user_id} ({self.get_position_display()})'


class OrganizationMemberLog(models.Model):
    """Xodim qo'shilgani / o'chirilgani. estat-core DB trigger'i yozadi, admin faqat ko'radi."""
    created_at = models.DateTimeField('Vaqt')
    organization_id = models.BigIntegerField('Tashkilot ID')
    user_id = models.BigIntegerField('Foydalanuvchi ID (estat-auth)')
    action = models.CharField('Amal', max_length=16, choices=MemberAction.choices)
    position = models.CharField('Lavozim', max_length=32, choices=MemberPosition.choices, null=True, blank=True)
    actor_user_id = models.BigIntegerField('Kim (ID)', null=True, blank=True)

    class Meta:
        managed = False
        db_table = 'organization_member_logs'
        ordering = ('-created_at', '-id')
        verbose_name = 'Xodim tarixi'
        verbose_name_plural = 'Xodimlar tarixi'

    def __str__(self):
        return f'{self.organization_id}:{self.user_id} {self.get_action_display()}'


class OrganizationCode(ServiceModel):
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name='allowed_codes', verbose_name='Tashkilot',
    )
    code = models.ForeignKey(Code, on_delete=models.CASCADE, related_name='organization_links', verbose_name='Kod')

    class Meta(ServiceModel.Meta):
        db_table = 'organization_codes'
        verbose_name = 'Tashkilot klassifikatori'
        verbose_name_plural = 'Tashkilot klassifikatorlari'
        constraints = [
            models.UniqueConstraint(fields=('organization', 'code'), name='uq_organization_codes_org_code'),
        ]

    def __str__(self):
        return f'{self.organization_id} - {self.code}'
