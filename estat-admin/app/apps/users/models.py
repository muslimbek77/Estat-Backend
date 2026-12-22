__all__ = (
    'AuthUser',
    'UserRole',
    'AuthProvider',
    'UserIdentity',
    'TOTPDevice',
    'LoginAttempt',
)

import uuid

from django.db import models


# estat-auth apps/users/constants.py bilan bir xil qiymatlar
class UserRole(models.TextChoices):
    ADMIN = 'admin', 'Admin'
    INSPECTOR = 'inspector', 'Inspektor'
    USER = 'user', 'Tashkilot xodimi'
    ANALYST = 'analyst', "Analitik (faqat o'qish)"
    SERVICE = 'service', 'Tashqi servis'


class AuthProvider(models.TextChoices):
    PASSWORD = 'password', 'Parol'
    ERI = 'eri', 'E-IMZO (ERI)'
    ONEID = 'oneid', 'OneID'


class AuthUser(models.Model):
    """
    estat-auth bazasidagi `users` jadvali (config.routers orqali `auth` bazaga boradi).
    Jadval sxemasi estat-auth `apps/users/models/users.py` da: ustun o'zgarsa shu model ham moslanadi.
    """

    id = models.BigAutoField(primary_key=True)
    uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    username = models.CharField(max_length=150, unique=True)
    # argon2 hash (estat-auth bilan bir xil format: $argon2id$...). NULL - faqat ERI/OneID bilan kiradi.
    password = models.CharField(max_length=255, null=True, blank=True)

    # Bitta matn: "Familiya Ism Otasining ismi" (estat-auth 5b7e2c9d4a31 migratsiyasidan keyin)
    full_name = models.CharField('F.I.Sh.', max_length=300, null=True, blank=True)

    pinfl = models.CharField('JShShIR', max_length=14, unique=True, null=True, blank=True)
    phone = models.CharField(max_length=20, unique=True, null=True, blank=True)
    email = models.EmailField(max_length=255, unique=True, null=True, blank=True)
    avatar = models.CharField(max_length=255, null=True, blank=True)
    language = models.CharField(max_length=5, default='uz')

    role = models.CharField(max_length=32, choices=UserRole.choices, default=UserRole.USER)
    # Core token ichidagi `schema_name` (tenant)
    schema_name = models.CharField(max_length=63, default='public')
    is_active = models.BooleanField(default=True)
    must_change_password = models.BooleanField("Keyingi kirishda parolni almashtirsin", default=False)
    password_changed_at = models.DateTimeField(null=True, blank=True)
    last_login_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        managed = False
        db_table = 'users'
        ordering = ('-id',)
        verbose_name = 'Foydalanuvchi'
        verbose_name_plural = 'Foydalanuvchilar'

    def __str__(self):
        return self.full_name or self.username


class UserIdentity(models.Model):
    """estat-auth `user_identities`: foydalanuvchining ERI kaliti / OneID hisobi."""

    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(AuthUser, on_delete=models.CASCADE, related_name='identities', db_column='user_id')
    provider = models.CharField(max_length=16, choices=AuthProvider.choices)
    subject = models.CharField('Identifikator', max_length=255, help_text="ERI: kalit seriya raqami, OneID: user_id")
    organization_tin = models.CharField('Tashkilot STIR', max_length=9, null=True, blank=True)
    expires_at = models.DateTimeField('Amal qilish muddati', null=True, blank=True)
    extra = models.JSONField(default=dict, blank=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        managed = False
        db_table = 'user_identities'
        verbose_name = 'Kirish usuli (ERI / OneID)'
        verbose_name_plural = 'Kirish usullari (ERI / OneID)'

    def __str__(self):
        return f'{self.get_provider_display()}: {self.subject}'


class TOTPDevice(models.Model):
    """estat-auth `totp_devices`. Sir (secret) admin'da ko'rsatilmaydi, faqat o'chirish mumkin."""

    id = models.BigAutoField(primary_key=True)
    user = models.OneToOneField(AuthUser, on_delete=models.CASCADE, related_name='totp_device', db_column='user_id')
    secret = models.CharField(max_length=255)
    is_active = models.BooleanField(default=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    last_used_step = models.BigIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        managed = False
        db_table = 'totp_devices'
        verbose_name = '2FA qurilma'
        verbose_name_plural = '2FA qurilmalar'

    def __str__(self):
        return f'2FA: {self.user_id}'


class LoginAttempt(models.Model):
    """estat-auth `login_attempts`: kirish jurnali, faqat o'qish uchun."""

    id = models.BigAutoField(primary_key=True)
    created_at = models.DateTimeField()
    user = models.ForeignKey(
        AuthUser, on_delete=models.SET_NULL, null=True, blank=True, related_name='login_attempts',
        db_column='user_id',
    )
    login = models.CharField(max_length=255, null=True, blank=True)
    provider = models.CharField(max_length=16, choices=AuthProvider.choices)
    result = models.CharField(max_length=32)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=512, null=True, blank=True)

    class Meta:
        managed = False
        db_table = 'login_attempts'
        ordering = ('-created_at',)
        verbose_name = 'Kirish urinishi'
        verbose_name_plural = 'Kirish jurnali'

    def __str__(self):
        return f'{self.login} - {self.result}'
