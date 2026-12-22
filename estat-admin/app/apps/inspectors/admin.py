from django import forms
from django.contrib import admin
from django.db.models import Count

from apps.core.models import Sphere, Form
from apps.users.lookup import AuthUserColumnsMixin, UserLinkFormMixin, UserLookupField
from apps.users.models import UserRole
from .models import Department, Inspector, InspectorScope


class InspectorAdminForm(UserLinkFormMixin, forms.ModelForm):
    # Foydalanuvchi estat-auth da oldindan bo'lishi va roli `inspector` bo'lishi shart
    user = UserLookupField(role=UserRole.INSPECTOR)

    class Meta:
        model = Inspector
        fields = ('user', 'department', 'position', 'is_active')

    def _post_clean(self):
        super()._post_clean()
        inst = self.instance
        if inst.user_id and Inspector.objects.filter(user_id=inst.user_id).exclude(pk=inst.pk).exists():
            self.add_error('user', "Bu foydalanuvchining inspektor profili allaqachon bor")


class InspectorScopeForm(forms.ModelForm):
    class Meta:
        model = InspectorScope
        fields = '__all__'

    def clean(self):
        cleaned = super().clean()
        if not any(cleaned.get(k) for k in ('sphere_id', 'form_code', 'region_code')):
            raise forms.ValidationError("Kamida bittasi kerak: soha, forma yoki hudud")
        # sphere_id va form_code estat-core bazasida: mavjudligini tekshiramiz
        if cleaned.get('sphere_id') and not Sphere.objects.filter(pk=cleaned['sphere_id']).exists():
            self.add_error('sphere_id', "estat-core da bunday soha yo'q")
        if cleaned.get('form_code') and not Form.objects.filter(code=cleaned['form_code']).exists():
            self.add_error('form_code', "estat-core da bunday forma kodi yo'q")
        return cleaned


class InspectorScopeInline(admin.TabularInline):
    model = InspectorScope
    form = InspectorScopeForm
    extra = 0
    fields = ('sphere_id', 'form_code', 'region_code')


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ('id', 'name_uz', 'region_code', 'is_central', 'parent', 'inspectors_count', 'is_active')
    list_filter = ('is_central', 'is_active')
    search_fields = ('name_uz', 'name_cyr', 'name_ru', 'name_kr', 'name_en', 'region_code')
    autocomplete_fields = ('parent',)
    list_select_related = ('parent',)
    readonly_fields = ('created_at', 'updated_at')

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(inspector_total=Count('inspectors'))

    @admin.display(description='Inspektorlar')
    def inspectors_count(self, obj):
        return obj.inspector_total


@admin.register(Inspector)
class InspectorAdmin(AuthUserColumnsMixin, admin.ModelAdmin):
    form = InspectorAdminForm
    list_display = ('id', 'inspector', 'department', 'position', 'is_active', 'created_at')
    list_filter = ('position', 'is_active', 'department')
    # Ism / JShShIR / login bo'yicha qidiruv AuthUserColumnsMixin orqali (estat-auth bazasida)
    search_fields = ('department__name_uz',)
    autocomplete_fields = ('department',)
    list_select_related = ('department',)
    readonly_fields = ('created_at', 'updated_at')
    inlines = (InspectorScopeInline,)
    fields = ('user', 'department', 'position', 'is_active', 'created_at', 'updated_at')

    @admin.display(description='Inspektor (estat-auth)')
    def inspector(self, obj):
        return self.user_display(obj)
