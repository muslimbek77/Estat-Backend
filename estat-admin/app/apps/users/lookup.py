"""
Boshqa servis bazalaridagi jadvallar (core, inspector) foydalanuvchiga faqat `user_id` raqami bilan bog'lanadi:
ism-familiya, JShShIR, telefon faqat estat-auth `users` jadvalida. Bu modul admin'da shu bog'lanishni
qulay qiladi:

- `UserLookupField`  - forma maydoni: qidiruvli ro'yxat (select2) - login, F.I.Sh. yoki JShShIR bo'yicha
  qidiriladi (`AuthUserAdmin.lookup_view`), tanlangani `AuthUser` ga aylantiriladi.
- `AuthUserColumnsMixin` - ModelAdmin uchun: ro'yxatdagi barcha `*_user_id` lar bitta so'rov bilan
  yuklanadi (N+1 yo'q) va qidiruv auth'dagi ism / JShShIR / login bo'yicha ham ishlaydi.
"""

__all__ = (
    'find_user',
    'user_label',
    'UserSelect',
    'UserLookupField',
    'UserLinkFormMixin',
    'AuthUserColumnsMixin',
)

import json
import re
from typing import Optional
from urllib.parse import urlencode

from django import forms
from django.contrib.admin.widgets import AutocompleteMixin, get_select2_language
from django.db.models import Q
from django.urls import reverse

from .models import AuthUser, UserRole

PINFL_RE = re.compile(r'^\d{14}$')


def find_user(value: str) -> Optional[AuthUser]:
    value = (value or '').strip()
    if not value:
        return None
    if PINFL_RE.match(value):
        return AuthUser.objects.filter(pinfl=value).first()
    return AuthUser.objects.filter(username=value.lower()).first()


def user_label(user: Optional[AuthUser], user_id=None) -> str:
    if user is None:
        return f'#{user_id} (estat-auth da topilmadi)' if user_id else '-'
    parts = [user.full_name or user.username]
    if user.pinfl:
        parts.append(user.pinfl)
    return ' · '.join(parts)


def user_option_label(user: AuthUser) -> str:
    """Ro'yxatda ko'rinadigan matn: F.I.Sh. · login · JShShIR."""
    parts = [user.full_name, user.username, user.pinfl if user.pinfl != user.username else None]
    return ' · '.join(p for p in parts if p)


def _is_user_pk(value: str) -> bool:
    # Ro'yxatdan tanlanganda qiymat - users.id (7-8 raqam); JShShIR har doim 14 raqam
    return value.isdigit() and len(value) <= 12


def name_query(term: str) -> Q:
    """
    Qidiruv sharti: JShShIR / login / telefon, yoki F.I.Sh.
    "Aliyev Vali" - har bir so'z F.I.Sh. ichida (istalgan tartibda) bo'lishi kerak.
    """
    by_name = Q()
    for word in term.split():
        by_name &= Q(full_name__icontains=word)
    return by_name | Q(pinfl=term) | Q(username__icontains=term) | Q(phone=term)


class UserSelect(forms.Select):
    """
    Django admin'ning o'z select2 autocomplete'i (admin/js/autocomplete.js), lekin ma'lumot manbai -
    `AuthUserAdmin.lookup_view` (`users` boshqa bazada, ForeignKey yo'q, shuning uchun standart
    `autocomplete_fields` ishlamaydi).

    `allow_new=True` - ro'yxatda yo'q JShShIR ni yozib tanlash mumkin (select2 `tags`).
    """
    media = AutocompleteMixin.media

    def __init__(self, *, role: Optional[str] = None, allow_new: bool = False, attrs=None):
        super().__init__(attrs)
        self.role = role
        self.allow_new = allow_new
        self.i18n_name = get_select2_language()

    def build_attrs(self, base_attrs, extra_attrs=None):
        attrs = super().build_attrs(base_attrs, extra_attrs)
        url = reverse('admin:users_authuser_lookup')
        if self.role:
            url += '?' + urlencode({'role': self.role})
        attrs.update({
            'class': (attrs.get('class', '') + ' admin-autocomplete').strip(),
            'data-ajax--cache': 'true',
            'data-ajax--delay': 250,
            'data-ajax--type': 'GET',
            'data-ajax--url': url,
            'data-theme': 'admin-autocomplete',
            'data-allow-clear': json.dumps(not self.is_required),
            'data-placeholder': 'Login, F.I.Sh. yoki JShShIR',
            'data-minimum-input-length': 3,
            'data-width': '100%',
            'lang': self.i18n_name,
        })
        if self.allow_new:
            attrs['data-tags'] = 'true'
        return attrs

    def optgroups(self, name, value, attrs=None):
        # Faqat tanlangan qiymat chiqariladi, qolganini select2 qidiruv orqali oladi
        options = []
        for v in value:
            v = str(v or '').strip()
            if not v:
                continue
            label = v
            if _is_user_pk(v):
                user = AuthUser.objects.filter(pk=int(v)).first()
                label = user_option_label(user) if user else f'#{v}'
            options.append(self.create_option(name, v, label, True, len(options)))
        if not self.is_required:
            options.insert(0, self.create_option(name, '', '', not options, 0))
        return [(None, options, 0)]


class UserLookupField(forms.CharField):
    """
    estat-auth foydalanuvchisini tanlash: qidiruvli ro'yxat (login, F.I.Sh., JShShIR bo'yicha).

    `create_missing=True` bo'lsa va JShShIR bo'yicha foydalanuvchi topilmasa, uni yozib tanlash mumkin:
    estat-auth da parolsiz foydalanuvchi yaratiladi (username = JShShIR). U birinchi marta ERI / OneID
    bilan kirganda ism-familiyasi o'sha yerda to'ldiriladi. Eski tizimdagi "xodimni PINFL bo'yicha
    oldindan qo'shish" shu.
    """

    def __init__(self, *, role: Optional[str] = None, create_missing: bool = False, **kwargs):
        self.role = role
        self.create_missing = create_missing
        kwargs.setdefault('label', 'Foydalanuvchi')
        kwargs.setdefault('max_length', 150)
        kwargs.setdefault('widget', UserSelect(role=role, allow_new=create_missing))
        kwargs.setdefault('help_text', (
            "Login, F.I.Sh. yoki JShShIR bo'yicha qidiring (kamida 3 belgi). "
            + ("Ro'yxatda yo'q bo'lsa JShShIR ni to'liq yozib tanlang - yangi foydalanuvchi yaratiladi."
               if create_missing else '')
        ).strip())
        super().__init__(**kwargs)

    def clean(self, value):
        value = super().clean(value)
        if not value:
            return None
        value = value.strip()
        if _is_user_pk(value):
            user = AuthUser.objects.filter(pk=int(value)).first()
        else:
            user = find_user(value)
        if user is None:
            if self.create_missing and PINFL_RE.match(value.strip()):
                # Saqlashni forma save() da qilamiz: forma xato bo'lsa auth'da ortiqcha yozuv qolmasin
                return AuthUser(username=value.strip(), pinfl=value.strip(), password=None, role=UserRole.USER)
            raise forms.ValidationError("estat-auth da bunday foydalanuvchi topilmadi")
        if not user.is_active:
            raise forms.ValidationError(f"{user_label(user)} bloklangan")
        if self.role and user.role != self.role:
            raise forms.ValidationError(
                f"{user_label(user)}: roli '{user.get_role_display()}'. "
                f"Avval Foydalanuvchilar bo'limida rolini '{UserRole(self.role).label}' qiling."
            )
        return user


class UserLinkFormMixin:
    """
    ModelForm uchun: `user` (UserLookupField) maydonini modeldagi `user_id` ga bog'laydi.
    Tahrirlashda ro'yxatda joriy foydalanuvchi tanlangan bo'ladi.
    """
    user_field = 'user'

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk and self.instance.user_id:
            self.initial[self.user_field] = str(self.instance.user_id)

    def _post_clean(self):
        user = self.cleaned_data.get(self.user_field)
        if user is not None and user.pk:
            self.instance.user_id = user.pk
        super()._post_clean()

    def save(self, commit=True):
        user = self.cleaned_data.get(self.user_field)
        if user is not None and user.pk is None:
            user.save()  # create_missing: yangi parolsiz foydalanuvchi
        if user is not None:
            self.instance.user_id = user.pk
        return super().save(commit)


class AuthUserColumnsMixin:
    """
    ModelAdmin uchun. `auth_user_fields` - modeldagi user id ustunlari, masalan ('user_id',).
    Ro'yxat sahifasida har bir obyektga `<ustun>_obj` (AuthUser yoki None) biriktiriladi.
    """
    auth_user_fields: tuple[str, ...] = ('user_id',)

    def get_changelist(self, request, **kwargs):
        base = super().get_changelist(request, **kwargs)
        fields = self.auth_user_fields

        class ChangeList(base):
            def get_results(self, request):
                super().get_results(request)
                ids = {getattr(obj, f) for obj in self.result_list for f in fields} - {None}
                users = AuthUser.objects.in_bulk(ids) if ids else {}
                for obj in self.result_list:
                    for f in fields:
                        setattr(obj, f'{f}_obj', users.get(getattr(obj, f)))

        return ChangeList

    def get_search_results(self, request, queryset, search_term):
        base_queryset = queryset  # list_filter'lar qo'llangan, qidiruvsiz
        queryset, may_have_duplicates = super().get_search_results(request, queryset, search_term)
        term = search_term.strip()
        if term:
            # Boshqa bazaga JOIN qilib bo'lmaydi: avval auth'dan mos id'larni olamiz
            user_ids = list(
                AuthUser.objects.filter(name_query(term)).values_list('id', flat=True)[:500]
            )
            if user_ids:
                cond = Q()
                for f in self.auth_user_fields:
                    cond |= Q(**{f'{f}__in': user_ids})
                queryset = queryset | base_queryset.filter(cond)
        return queryset, may_have_duplicates

    def user_display(self, obj, field: str = 'user_id') -> str:
        user_id = getattr(obj, field, None)
        cached = f'{field}_obj'
        if hasattr(obj, cached):
            return user_label(getattr(obj, cached), user_id)
        user = AuthUser.objects.filter(pk=user_id).first() if user_id else None
        return user_label(user, user_id)
