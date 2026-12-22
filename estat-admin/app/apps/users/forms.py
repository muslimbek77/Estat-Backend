import re

import argon2
from django import forms
from django.utils import timezone

from .models import AuthUser

# estat-auth (utils/validators) bilan bir xil qoidalar
USERNAME_RE = re.compile(r'^[a-zA-Z0-9_.-]{3,150}$')
PHONE_RE = re.compile(r'^\+998\d{9}$')
SCHEMA_RE = re.compile(r'^[a-z_][a-z0-9_]{0,62}$')
PINFL_RE = re.compile(r'^\d{14}$')
PASSWORD_MIN = 8
PASSWORD_MAX = 128

_password_hasher = argon2.PasswordHasher()


def make_pass(password: str) -> str:
    # estat-auth ham argon2-cffi standart parametrlari bilan tekshiradi
    return _password_hasher.hash(password)


def password_field(**kwargs) -> forms.CharField:
    return forms.CharField(
        widget=forms.PasswordInput(render_value=False, attrs={'autocomplete': 'new-password'}),
        min_length=PASSWORD_MIN,
        max_length=PASSWORD_MAX,
        strip=False,
        **kwargs,
    )


class AuthUserBaseForm(forms.ModelForm):
    class Meta:
        model = AuthUser
        fields = (
            'username', 'full_name', 'pinfl',
            'phone', 'email', 'language', 'role', 'schema_name', 'is_active', 'must_change_password',
        )

    def clean_username(self):
        value = self.cleaned_data['username'].strip().lower()
        if not USERNAME_RE.match(value):
            raise forms.ValidationError("3-150 belgi: lotin harflari, raqamlar va . _ -")
        return value

    def clean_full_name(self):
        # Ortiqcha bo'shliqlar bittaga, bo'sh satr - NULL
        return ' '.join((self.cleaned_data.get('full_name') or '').split()) or None

    def clean_pinfl(self):
        # Bo'sh satr emas NULL (unique cheklov)
        value = (self.cleaned_data.get('pinfl') or '').strip() or None
        if value and not PINFL_RE.match(value):
            raise forms.ValidationError("JShShIR 14 ta raqamdan iborat")
        return value

    @staticmethod
    def set_password(user, raw_password: str) -> None:
        user.password = make_pass(raw_password)
        # Shu vaqtdan oldin berilgan tokenlar estat-auth da yaroqsiz hisoblanadi
        user.password_changed_at = timezone.now()

    def clean_phone(self):
        # Bo'sh satr emas NULL: aks holda unique cheklov ikkinchi bo'sh telefonda buziladi
        value = (self.cleaned_data.get('phone') or '').strip() or None
        if value and not PHONE_RE.match(value):
            raise forms.ValidationError("Format: +998XXXXXXXXX")
        return value

    def clean_email(self):
        return (self.cleaned_data.get('email') or '').strip().lower() or None

    def clean_schema_name(self):
        value = self.cleaned_data['schema_name'].strip()
        if not SCHEMA_RE.match(value):
            raise forms.ValidationError("Kichik lotin harflari, raqamlar va _ (harf bilan boshlanadi)")
        return value


class AuthUserCreationForm(AuthUserBaseForm):
    password1 = password_field(
        label='Parol', required=False,
        help_text="Bo'sh qoldirilsa foydalanuvchi faqat ERI / OneID bilan kiradi (JShShIR majburiy).",
    )
    password2 = password_field(label='Parol (takror)', required=False)

    def clean(self):
        cleaned = super().clean()
        if cleaned.get('password1') != cleaned.get('password2'):
            self.add_error('password2', "Parollar mos emas")
        if not cleaned.get('password1') and not cleaned.get('pinfl'):
            self.add_error('pinfl', "Parol berilmasa JShShIR kerak: aks holda foydalanuvchi kira olmaydi")
        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        if self.cleaned_data.get('password1'):
            self.set_password(user, self.cleaned_data['password1'])
        else:
            user.password = None
        if commit:
            user.save()
        return user


class AuthUserChangeForm(AuthUserBaseForm):
    new_password = password_field(
        label='Yangi parol',
        required=False,
        help_text="Bo'sh qoldirilsa parol o'zgarmaydi. O'zgarsa foydalanuvchining barcha sessiyalari yopiladi.",
    )

    def revokes_sessions(self) -> bool:
        """Saqlangandan keyin foydalanuvchi sessiyalarini yopish kerakmi."""
        changed = set(self.changed_data)
        blocked = 'is_active' in changed and not self.cleaned_data['is_active']
        return bool(self.cleaned_data.get('new_password')) or blocked or bool(changed & {'role', 'schema_name'})

    def save(self, commit=True):
        user = super().save(commit=False)
        if self.cleaned_data.get('new_password'):
            self.set_password(user, self.cleaned_data['new_password'])
        if commit:
            user.save()
        return user
