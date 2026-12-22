from django.contrib import admin, messages
from django.db import router, transaction
from django.db.models import Q
from django.http import JsonResponse
from django.urls import path
from django.utils import timezone

from integrations.auth.client import revoke_sessions
from .forms import AuthUserChangeForm, AuthUserCreationForm
from .lookup import user_option_label
from .models import AuthUser, LoginAttempt, UserIdentity


class UserIdentityInline(admin.TabularInline):
    model = UserIdentity
    extra = 0
    fields = ('provider', 'subject', 'organization_tin', 'expires_at', 'last_used_at')
    readonly_fields = ('last_used_at',)


@admin.register(AuthUser)
class AuthUserAdmin(admin.ModelAdmin):
    form = AuthUserChangeForm
    add_form = AuthUserCreationForm

    list_display = ('id', 'username', 'full_name', 'pinfl', 'phone', 'role', 'is_active', 'last_login_at', 'created_at')
    list_display_links = ('id', 'username')
    list_filter = ('role', 'is_active', 'must_change_password')
    # Matnli ustunlarda `icontains` -> estat-auth dagi pg_trgm indekslar (ix_users_<col>_trgm) ishlaydi.
    # JShShIR / telefon / ID raqam bo'yicha aniq moslik get_search_results da (btree indeks).
    search_fields = ('username', 'full_name', 'email')
    search_help_text = "Login, F.I.Sh. yoki email qismi; JShShIR, telefon yoki ID to'liq"
    readonly_fields = ('uuid', 'password_changed_at', 'last_login_at', 'created_at', 'updated_at')
    inlines = (UserIdentityInline,)
    list_per_page = 50
    show_full_result_count = False  # 4 mln+ qatorda qo'shimcha COUNT(*) kerak emas
    actions = ('deactivate', 'activate')

    # Bitta "General" tab: login, shaxsiy ma'lumot, huquqlar va sanalar birga; alohida tab - faqat ERI / OneID.
    # Har bir maydon alohida qatorda: juftlab qo'yilganda yorliqlar tekis turmaydi
    _personal = ('full_name', 'pinfl', 'phone', 'email', 'language')
    _rights = ('role', 'schema_name', 'is_active', 'must_change_password')

    fieldsets = (
        (None, {'fields': (
            'uuid', 'username', 'new_password',
            *_personal,
            *_rights,
            'password_changed_at', 'last_login_at', 'created_at', 'updated_at',
        )}),
    )
    add_fieldsets = (
        (None, {'fields': ('username', 'password1', 'password2', *_personal, *_rights)}),
    )

    def get_search_results(self, request, queryset, search_term):
        term = search_term.strip()
        digits = term.lstrip('+')
        if digits.isdigit():
            # Raqam: LIKE '%...%' o'rniga indeksli aniq qidiruv (JShShIR, telefon, ID, raqamli login)
            cond = Q(pinfl=digits) | Q(phone=term) | Q(phone=digits) | Q(username=term)
            if len(digits) <= 18:
                cond |= Q(pk=int(digits))
            return queryset.filter(cond), False
        return super().get_search_results(request, queryset, search_term)

    # Boshqa bo'limlardagi foydalanuvchi tanlash ro'yxati uchun (lookup.UserSelect)
    LOOKUP_PAGE_SIZE = 20
    # Ro'yxatni ko'ra oladiganlar: foydalanuvchilarni ko'rish yoki foydalanuvchi biriktiriladigan
    # bo'limlarni tahrirlash huquqi borlar
    LOOKUP_PERMS = (
        'core.add_organizationmember', 'core.change_organizationmember',
        'inspectors.add_inspector', 'inspectors.change_inspector',
    )

    def get_urls(self):
        return [
            path('lookup/', self.admin_site.admin_view(self.lookup_view), name='users_authuser_lookup'),
        ] + super().get_urls()

    def lookup_view(self, request):
        if not (self.has_view_permission(request) or any(request.user.has_perm(p) for p in self.LOOKUP_PERMS)):
            return JsonResponse({'error': 'forbidden'}, status=403)
        term = request.GET.get('term', '').strip()
        if len(term) < 3:
            return JsonResponse({'results': [], 'pagination': {'more': False}})
        try:
            page = max(int(request.GET.get('page') or 1), 1)
        except ValueError:
            page = 1
        queryset = AuthUser.objects.filter(is_active=True)
        if request.GET.get('role'):
            queryset = queryset.filter(role=request.GET['role'])
        queryset, _ = self.get_search_results(request, queryset, term)
        size = self.LOOKUP_PAGE_SIZE
        users = list(queryset.only('id', 'username', 'full_name', 'pinfl')[(page - 1) * size: page * size + 1])
        return JsonResponse({
            'results': [{'id': str(u.pk), 'text': user_option_label(u)} for u in users[:size]],
            'pagination': {'more': len(users) > size},
        })

    def get_fieldsets(self, request, obj=None):
        return self.fieldsets if obj else self.add_fieldsets

    def get_readonly_fields(self, request, obj=None):
        return self.readonly_fields if obj else ()

    def get_inlines(self, request, obj):
        return self.inlines if obj else ()

    def get_form(self, request, obj=None, **kwargs):
        if obj is None:
            kwargs['form'] = self.add_form
        return super().get_form(request, obj, **kwargs)

    def has_delete_permission(self, request, obj=None):
        # O'chirish o'rniga bloklanadi: boshqa servislarda user_id ga bog'langan yozuvlar bo'lishi mumkin
        return False

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if change and form.revokes_sessions():
            self._revoke_on_commit(request, [obj.pk])

    def _revoke_on_commit(self, request, user_ids: list[int]) -> None:
        def revoke():
            failed = revoke_sessions(user_ids)
            if failed:
                self.message_user(
                    request,
                    f"Saqlandi, lekin estat-auth gRPC ishlamadi: {failed} sessiyalari yopilmadi. "
                    f"Ular access token muddati tugaguncha tizimda qolishi mumkin.",
                    messages.WARNING,
                )

        transaction.on_commit(revoke, using=router.db_for_write(AuthUser))

    @admin.action(description="Tanlanganlarni bloklash (sessiyalari yopiladi)")
    def deactivate(self, request, queryset):
        ids = list(queryset.filter(is_active=True).values_list('id', flat=True))
        AuthUser.objects.filter(id__in=ids).update(is_active=False, updated_at=timezone.now())
        self._revoke_on_commit(request, ids)
        self.message_user(request, f"{len(ids)} ta foydalanuvchi bloklandi", messages.SUCCESS)

    @admin.action(description="Tanlanganlarni faollashtirish")
    def activate(self, request, queryset):
        updated = queryset.filter(is_active=False).update(is_active=True, updated_at=timezone.now())
        self.message_user(request, f"{updated} ta foydalanuvchi faollashtirildi", messages.SUCCESS)


@admin.register(UserIdentity)
class UserIdentityAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'provider', 'subject', 'organization_tin', 'expires_at', 'last_used_at')
    list_filter = ('provider',)
    search_fields = ('subject', 'organization_tin', 'user__username', 'user__pinfl')
    raw_id_fields = ('user',)
    list_select_related = ('user',)
    readonly_fields = ('last_used_at', 'created_at', 'updated_at')


@admin.register(LoginAttempt)
class LoginAttemptAdmin(admin.ModelAdmin):
    """Faqat o'qish: jurnalni estat-auth yozadi."""
    list_display = ('created_at', 'login', 'user', 'provider', 'result', 'ip_address')
    list_filter = ('result', 'provider')
    search_fields = ('login', 'ip_address', 'user__username')
    date_hierarchy = 'created_at'
    list_select_related = ('user',)
    show_full_result_count = False  # katta jadvalda COUNT(*) sekin

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
