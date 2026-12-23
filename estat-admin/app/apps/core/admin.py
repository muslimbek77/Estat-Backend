from django import forms
from django.contrib import admin, messages
from django.contrib.admin.utils import unquote
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Exists, OuterRef, Q
from django.http import Http404, JsonResponse
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils import timezone
from django.utils.html import format_html

from apps.core.models.choices import LANGUAGES, RowKind, SectionKind
from apps.users.lookup import AuthUserColumnsMixin, UserLinkFormMixin, UserLookupField, user_label
from apps.users.models import AuthUser
from .models import (
    Region, Sphere, Period, CodeGroup, Code,
    Form, FormVersion, FormSchedule, FormSection, FormColumn, FormRow, FormCode, FormRule,
    Organization, OrganizationMember, OrganizationMemberLog, OrganizationCode,
    Report, ReportSection, ReportRow, ReportCellComment, ReportSubmission, ReportEvent,
    Notification, OkedChange, RegistrySyncLog,
)
from .rule_editor import RuleEditorForm
from .constructor import FormConstructorMixin


def I18N(field: str) -> tuple[str, ...]:
    """`name` -> ('name_uz', 'name_cyr', 'name_ru', 'name_kr', 'name_en') - formada tillar tartibi."""
    return tuple(f'{field}_{lang}' for lang in LANGUAGES)


class ReadOnlyAdminMixin:
    """Ma'lumotni servisning o'zi yozadi: admin faqat ko'radi."""

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


def _version_is_draft(obj) -> bool:
    """Forma tuzilmasini faqat draft versiyada o'zgartirishga ruxsat beradi."""
    if obj is None:
        return True
    if isinstance(obj, FormVersion):
        return obj.status == 'draft'
    version_id = getattr(obj, 'form_version_id', None)
    if version_id is None and getattr(obj, 'section_id', None):
        version_id = FormSection.objects.filter(pk=obj.section_id).values_list('form_version_id', flat=True).first()
    return bool(version_id and FormVersion.objects.filter(pk=version_id, status='draft').exists())


class DraftVersionAdminMixin:
    """E'lon qilingan versiya va uning tuzilmasini admin panelda tahrirdan himoya qiladi."""

    def get_readonly_fields(self, request, obj=None):
        fields = tuple(super().get_readonly_fields(request, obj))
        if obj is not None and not _version_is_draft(obj):
            fields += tuple(field.name for field in self.model._meta.fields)
        return tuple(dict.fromkeys(fields))

    def has_delete_permission(self, request, obj=None):
        return _version_is_draft(obj) and super().has_delete_permission(request, obj)

    def get_actions(self, request):
        # Tanlangan yozuvlarni ommaviy o'chirish e'lon qilingan versiya himoyasini chetlab o'tadi.
        actions = super().get_actions(request)
        actions.pop('delete_selected', None)
        return actions

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        # Autocomplete tanlovlarida ham faqat draft versiya va uning bo'limlari ko'rinsin.
        if db_field.name == 'form_version':
            kwargs['queryset'] = FormVersion.objects.filter(status='draft')
        elif db_field.name == 'section':
            kwargs['queryset'] = FormSection.objects.filter(form_version__status='draft')
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


# --------------------------------------------------------------------------- spravochniklar

@admin.register(Region)
class RegionAdmin(admin.ModelAdmin):
    list_display = ('code', 'name_uz', 'name_ru', 'level', 'parent', 'order', 'is_active')
    list_filter = ('level', 'is_active')
    search_fields = ('code', *I18N('name'))
    autocomplete_fields = ('parent',)
    list_select_related = ('parent',)
    readonly_fields = ('created_at', 'updated_at')


@admin.register(Sphere)
class SphereAdmin(admin.ModelAdmin):
    list_display = ('id', 'name_uz', 'name_ru', 'slug', 'order', 'is_active')
    list_editable = ('order', 'is_active')
    search_fields = (*I18N('name'), 'slug')
    readonly_fields = ('created_at', 'updated_at')


@admin.register(Period)
class PeriodAdmin(admin.ModelAdmin):
    list_display = ('id', 'name_uz', 'name_ru', 'period_type', 'number', 'order')
    list_filter = ('period_type',)
    search_fields = I18N('name')
    readonly_fields = ('created_at', 'updated_at')


@admin.register(CodeGroup)
class CodeGroupAdmin(admin.ModelAdmin):
    list_display = ('id', 'slug', 'name', 'is_active')
    list_filter = ('is_active',)
    search_fields = ('slug', 'name')
    readonly_fields = ('created_at', 'updated_at')


@admin.register(Code)
class CodeAdmin(admin.ModelAdmin):
    list_display = ('id', 'code', 'code_ru', 'group', 'parent', 'order', 'is_active')
    list_filter = ('is_active', 'group')
    search_fields = ('code', 'code_ru', 'parent__code')
    autocomplete_fields = ('group', 'parent')
    list_select_related = ('group', 'parent')
    readonly_fields = ('created_at', 'updated_at')
    show_full_result_count = False


# --------------------------------------------------------------------------- formalar

# Forma (barqaror) -> versiya (yil) -> bo'lim -> ustunlar / satrlar

class FormVersionInlineForm(forms.ModelForm):
    """Inline versiyada statusni qo'lda o'zgartirishni va e'lon qilinganini tahrirlashni bloklaydi."""

    class Meta:
        model = FormVersion
        fields = ('year', 'status', 'title_uz', 'published_at')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['status'].disabled = True
        self.fields['published_at'].disabled = True
        if self.instance.pk and self.instance.status != 'draft':
            for field in self.fields.values():
                field.disabled = True


class FormVersionInline(admin.TabularInline):
    model = FormVersion
    form = FormVersionInlineForm
    extra = 0
    fields = ('year', 'status', 'title_uz', 'published_at')
    ordering = ('-year',)
    show_change_link = True
    show_full_result_count = False

    def has_delete_permission(self, request, obj=None):
        # Versiyalar o'chirilmaydi; draft uchun ham arxiv/versiya tarixini saqlaymiz.
        return False


class FormScheduleInline(admin.TabularInline):
    model = FormSchedule
    extra = 0
    fields = ('year', 'period', 'opens_on', 'deadline', 'is_open')


@admin.register(Form)
class FormAdmin(admin.ModelAdmin):
    list_display = ('id', 'code', 'name_uz', 'sphere', 'period', 'order', 'is_active', 'is_open')
    list_display_links = ('id', 'code')
    list_editable = ('order',)
    # Davriylik bo'yicha filtr - davr orqali
    list_filter = ('is_active', 'is_open', 'period__period_type', 'period', 'sphere')
    search_fields = ('code', *I18N('name'))
    autocomplete_fields = ('period',)
    list_select_related = ('sphere', 'period')
    readonly_fields = ('created_at', 'updated_at')
    inlines = (FormVersionInline, FormScheduleInline)
    # Hammasi bitta "General" tabida
    fields = ('code', 'sphere', 'period', *I18N('name'), 'order', 'is_active', 'is_open',
              'created_at', 'updated_at')


class FormSectionInline(admin.TabularInline):
    model = FormSection
    extra = 0
    fields = ('order', 'code', 'kind', 'title_uz', 'title_ru', 'is_submittable')
    ordering = ('order',)
    show_change_link = True
    show_full_result_count = False

    def get_queryset(self, request):
        return super().get_queryset(request).defer('layout')

    def has_add_permission(self, request, obj=None):
        return (obj is None or obj.status == 'draft') and super().has_add_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return (obj is None or obj.status == 'draft') and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return (obj is None or obj.status == 'draft') and super().has_delete_permission(request, obj)

@admin.register(FormVersion)
class FormVersionAdmin(FormConstructorMixin, admin.ModelAdmin):
    change_form_template = 'admin/core/formversion/change_form.html'
    list_display = ('id', 'form', 'year', 'status', 'constructor_link', 'published_at')
    list_filter = ('status', 'year', 'form__sphere')
    search_fields = ('form__code', 'form__name_uz', 'title_uz')
    autocomplete_fields = ('form',)
    list_select_related = ('form',)
    readonly_fields = ('created_at', 'updated_at')
    inlines = (FormSectionInline,)
    fieldsets = (
        (None, {'fields': ('form', 'year', 'status', 'published_at')}),
        ('Shu versiyadagi rasmiy nom', {'fields': I18N('title')}),
        ('Muddat izohi', {'fields': ('deadline_note_uz', 'deadline_note_ru')}),
        ('Qoidalar', {'fields': ('rules_status', 'rule_sources', 'rules_link')}),
        ('Sanalar', {'fields': ('created_at', 'updated_at')}),
    )
    readonly_fields = ('created_at', 'updated_at', 'rules_link')
    # Versiyalar ko'p bo'lganda admin ro'yxati uchun qo'shimcha umumiy COUNT so'rovini bajarmaymiz.
    show_full_result_count = False
    list_per_page = 100
    actions = ('publish_versions', 'archive_versions')

    def has_delete_permission(self, request, obj=None):
        return (obj is None or obj.status == 'draft') and super().has_delete_permission(request, obj)

    def get_actions(self, request):
        actions = super().get_actions(request)
        actions.pop('delete_selected', None)
        return actions

    @admin.display(description="Qoidalar ro'yxati")
    def rules_link(self, obj):
        if not obj.pk:
            return '-'
        url = reverse('admin:core_formrule_changelist') + f'?form_version__id__exact={obj.pk}'
        return format_html('<a href="{}">{} ta qoida</a>', url, obj.rules.count())

    def get_readonly_fields(self, request, obj=None):
        # Status faqat quyidagi nazoratli admin amallari orqali o'zgaradi.
        fields = (*super().get_readonly_fields(request, obj), 'status', 'published_at')
        if obj is not None and obj.status != 'draft':
            fields += tuple(field.name for field in self.model._meta.fields)
        return tuple(dict.fromkeys(fields))

    @admin.action(permissions=['change'], description="Tanlangan draft versiyalarni e'lon qilish")
    def publish_versions(self, request, queryset):
        draft_ids = list(queryset.filter(status='draft').values_list('pk', flat=True))
        # EXISTS satrlar va ustunlarning ko'paytmasini hosil qilmaydi.
        ready_ids = FormSection.objects.filter(
            form_version_id__in=draft_ids,
        ).filter(
            Exists(FormColumn.objects.filter(section_id=OuterRef('pk'))),
            Exists(FormRow.objects.filter(section_id=OuterRef('pk'))),
        ).values_list('form_version_id', flat=True)
        with transaction.atomic():
            published = FormVersion.objects.filter(pk__in=ready_ids, status='draft').update(
                status='published', published_at=timezone.now(),
            )
        skipped = len(draft_ids) - published
        self.message_user(request, f"{published} ta versiya e'lon qilindi; {skipped} tasi o'tkazib yuborildi.",
                          level=messages.SUCCESS if published else messages.WARNING)

    @admin.action(permissions=['change'], description='Tanlangan e’lon qilingan versiyalarni arxivlash')
    def archive_versions(self, request, queryset):
        # E'lon qilingan shakl tahrirlanmaydi; o'zgarishlar yangi draft versiyada kiritiladi.
        updated = queryset.filter(status='published').update(status='archived')
        self.message_user(request, f"{updated} ta versiya arxivlandi.", level=messages.SUCCESS)


@admin.register(FormRule)
class FormRuleAdmin(DraftVersionAdminMixin, admin.ModelAdmin):
    form = RuleEditorForm
    list_display = ('id', 'form_version', 'section', 'order', 'no', 'kind', 'severity', 'needs_comment', 'is_active')
    list_display_links = ('id', 'no')
    list_filter = ('kind', 'severity', 'is_active', 'needs_comment')
    search_fields = ('no', 'note', 'form_version__form__code', 'section__code')
    autocomplete_fields = ('form_version', 'section')
    list_select_related = ('form_version__form', 'section')
    readonly_fields = ('created_at', 'updated_at')
    fieldsets = (
        ('Qoida qayerda ishlaydi', {'fields': ('form_version', 'section', 'kind')}),
        ('Qoida mazmuni', {'fields': ('spec',)}),
        ('Qo‘llash sozlamalari', {'fields': ('severity', 'needs_comment', 'is_active', 'order', 'no', 'note')}),
        ('Tarix', {'fields': ('created_at', 'updated_at')}),
    )
    # Qoidalar JSON spec'i og'ir bo'lishi mumkin; sahifalash va umumiy sanashni o'chirish ro'yxatni yengillashtiradi.
    show_full_result_count = False
    list_per_page = 100

    class Media:
        js = ('estat/rule-editor.js',)
        css = {'all': ('estat/form-workspace.css',)}

    def has_change_permission(self, request, obj=None):
        return _version_is_draft(obj) and super().has_change_permission(request, obj)

    def get_changelist_instance(self, request):
        changelist = super().get_changelist_instance(request)
        changelist.result_list = changelist.result_list.defer('spec', 'note')
        return changelist

    def get_form(self, request, obj=None, change=False, **kwargs):
        form = super().get_form(request, obj, change=change, **kwargs)
        if 'spec' in form.base_fields:
            form.base_fields['spec'].widget.attrs['data-cells-url'] = reverse('admin:core_formrule_cells')
        return form

    def get_urls(self):
        return [
            path('cells/', self.admin_site.admin_view(self.rule_cells), name='core_formrule_cells'),
        ] + super().get_urls()

    def rule_cells(self, request):
        if not (self.has_add_permission(request) or self.has_change_permission(request)):
            raise PermissionDenied
        version = request.GET.get('version', '')
        section = request.GET.get('section', '')
        if not all(value.isascii() and value.isdecimal() and len(value) <= 18 for value in (version, section)):
            raise Http404
        sections = FormSection.objects.filter(form_version_id=version, form_version__status='draft', pk=section)
        if not sections.exists():
            raise Http404
        rows = list(FormRow.objects.filter(section__in=sections).order_by('order', 'pk')
                    .values('code', 'title_uz', 'kind')[:501])
        columns = list(FormColumn.objects.filter(section__in=sections, scope='row').order_by('number', 'pk')
                       .values('key', 'title_uz', 'value_type'))
        return JsonResponse({'rows': rows[:500], 'columns': columns, 'more_rows': len(rows) > 500})


class FormColumnInline(admin.TabularInline):
    model = FormColumn
    extra = 0
    fields = ('scope', 'number', 'key', 'title_uz', 'role', 'value_type', 'precision', 'unit', 'code_group',
              'mode', 'is_required')
    autocomplete_fields = ('code_group',)
    ordering = ('scope', 'number')

    def has_add_permission(self, request, obj=None):
        return _version_is_draft(obj) and super().has_add_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return _version_is_draft(obj) and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return _version_is_draft(obj) and super().has_delete_permission(request, obj)


@admin.register(FormSection)
class FormSectionAdmin(DraftVersionAdminMixin, admin.ModelAdmin):
    list_display = ('id', 'form_version', 'order', 'code', 'kind', 'title_uz', 'is_submittable', 'preview_link')
    list_filter = ('kind', 'is_submittable')
    search_fields = ('code', 'title_uz', 'title_ru', 'form_version__form__code')
    autocomplete_fields = ('form_version',)
    list_select_related = ('form_version__form',)
    readonly_fields = ('workspace_link', 'created_at', 'updated_at')
    # Minglab bo'limda filtrlashda faqat sahifadagi natijani hisoblaymiz.
    show_full_result_count = False
    show_facets = admin.ShowFacets.NEVER
    list_per_page = 100
    # Satrlar ko'p bo'lishi mumkin (yuzlab), shuning uchun ular alohida sahifada: "Forma satrlari"
    inlines = (FormColumnInline,)

    def get_queryset(self, request):
        queryset = super().get_queryset(request).select_related('form_version__form')
        if request.resolver_match.url_name in ('core_formsection_changelist', 'core_formsection_preview'):
            return queryset.defer('layout')
        return queryset

    class Media:
        css = {'all': ('estat/form-workspace.css',)}

    @admin.display(description='Jadval')
    def preview_link(self, obj):
        return format_html('<a href="{}">Ko‘rish</a>', reverse('admin:core_formsection_preview', args=[obj.pk]))

    @admin.display(description="Bo‘lim bilan ishlash")
    def workspace_link(self, obj):
        if not obj or not obj.pk:
            return 'Jadvalni ko‘rish uchun bo‘limni saqlang.'
        url = reverse('admin:core_formsection_preview', args=[obj.pk])
        return format_html(
            '<a class="estat-preview-link" href="{}"><i class="fas fa-table" aria-hidden="true"></i> '
            'Jadval, satrlar va qoidalarni ko‘rish</a>', url,
        )

    def get_urls(self):
        return [
            path('<int:section_id>/preview/', self.admin_site.admin_view(self.preview),
                 name='core_formsection_preview'),
        ] + super().get_urls()

    def preview(self, request, section_id):
        section = self.get_object(request, str(section_id))
        if section is None:
            raise Http404
        if not self.has_view_or_change_permission(request, section):
            raise PermissionDenied

        rows = section.rows.only('code', 'title_uz', 'kind', 'cells').order_by('order', 'pk')
        search = request.GET.get('q', '').strip()
        if search:
            rows = rows.filter(Q(code__istartswith=search) | Q(title_uz__icontains=search))
        page = Paginator(rows, 50).get_page(request.GET.get('page'))
        columns = list(section.columns.only('scope', 'key', 'title_uz', 'mode', 'value_type')
                       .order_by('scope', 'number', 'pk'))
        row_columns = [column for column in columns if column.scope == 'row']
        mode_labels = dict(FormColumn._meta.get_field('mode').choices)
        table = []
        for row in page:
            overrides = row.cells if isinstance(row.cells, dict) else {}
            cells = []
            for column in row_columns:
                override = overrides.get(column.key)
                mode = (override.get('mode') or column.mode) if isinstance(override, dict) else column.mode
                mode = mode if isinstance(mode, str) and mode in mode_labels else column.mode
                cells.append((mode, mode_labels.get(mode, mode)))
            table.append((row, cells))

        def allowed(model, actions):
            return any(request.user.has_perm(f'core.{action}_{model}') for action in actions)

        view_links, add_links = [], []
        for model, label in [('formrow', 'Satrlar'), ('formcolumn', 'Ustunlar'), ('formrule', 'Qoidalar')]:
            if allowed(model, ('view', 'change')):
                url = reverse(f'admin:core_{model}_changelist') + f'?section__id__exact={section.pk}'
                view_links.append((label, url))
            if allowed(model, ('add',)) and section.form_version.status == 'draft':
                query = f'?section={section.pk}'
                if model == 'formrule':
                    query += f'&form_version={section.form_version_id}'
                singular = {'formrow': 'Satr', 'formcolumn': 'Ustun', 'formrule': 'Qoida'}
                if model == 'formrow' and section.kind == SectionKind.DYNAMIC:
                    query += f'&kind={RowKind.TEMPLATE}'
                    singular['formrow'] = 'Satr andozasi'
                add_links.append((f'{singular[model]} qo‘shish', reverse(f'admin:core_{model}_add') + query))

        return TemplateResponse(request, 'admin/core/formsection/preview.html', {
            **self.admin_site.each_context(request),
            'title': 'Jadval ko‘rigi',
            'opts': self.model._meta, 'section': section, 'page': page, 'columns': row_columns,
            'is_dynamic': section.kind == SectionKind.DYNAMIC,
            'search': search,
            'child_columns': [column for column in columns if column.scope == 'child'],
            'table': table, 'view_links': view_links, 'add_links': add_links,
            'constructor_url': (
                reverse('admin:core_formversion_constructor', args=[section.form_version_id])
                + f'?section={section.pk}'
            ),
        })


@admin.register(FormColumn)
class FormColumnAdmin(DraftVersionAdminMixin, admin.ModelAdmin):
    list_display = ('id', 'section', 'scope', 'number', 'key', 'title_uz', 'role', 'value_type', 'unit',
                    'code_group', 'mode')
    list_filter = ('value_type', 'role', 'scope', 'mode')
    search_fields = ('key', 'title_uz', 'title_ru', 'section__code', 'section__form_version__form__code')
    autocomplete_fields = ('section', 'code_group')
    list_select_related = ('section', 'code_group')
    readonly_fields = ('created_at', 'updated_at')
    show_full_result_count = False


@admin.register(FormRow)
class FormRowAdmin(DraftVersionAdminMixin, admin.ModelAdmin):
    list_display = ('id', 'section', 'order', 'code', 'kind', 'title_uz', 'level', 'has_children')
    list_filter = ('kind', 'has_children')
    search_fields = ('code', 'title_uz', 'title_ru', 'section__code', 'section__form_version__form__code')
    autocomplete_fields = ('section',)
    list_select_related = ('section',)
    readonly_fields = ('created_at', 'updated_at')
    show_full_result_count = False
    show_facets = admin.ShowFacets.NEVER

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        if request.resolver_match.url_name == 'core_formrow_changelist':
            return queryset.defer('cells')
        return queryset


@admin.register(FormSchedule)
class FormScheduleAdmin(admin.ModelAdmin):
    list_display = ('id', 'form', 'year', 'period', 'opens_on', 'deadline', 'is_open')
    list_filter = ('is_open', 'year', 'period__period_type')
    list_editable = ('opens_on', 'deadline', 'is_open')
    search_fields = ('form__code', 'form__name_uz')
    autocomplete_fields = ('form',)
    list_select_related = ('form', 'period')
    date_hierarchy = 'deadline'


@admin.register(FormCode)
class FormCodeAdmin(DraftVersionAdminMixin, admin.ModelAdmin):
    list_display = ('id', 'form_version', 'code')
    search_fields = ('form_version__form__code', 'code__code')
    autocomplete_fields = ('form_version', 'code')
    list_select_related = ('form_version__form', 'code')


# --------------------------------------------------------------------------- tashkilotlar

class OrganizationMemberForm(UserLinkFormMixin, forms.ModelForm):
    # JShShIR yoki login; JShShIR topilmasa estat-auth da parolsiz foydalanuvchi yaratiladi
    user = UserLookupField(create_missing=True)

    class Meta:
        model = OrganizationMember
        fields = ('user', 'position')

    def _post_clean(self):
        super()._post_clean()
        # (organization, user_id) unique: user_id formada emas, shuning uchun Django o'zi tekshirmaydi
        inst = self.instance
        if inst.user_id and inst.organization_id and OrganizationMember.objects.filter(
            organization_id=inst.organization_id, user_id=inst.user_id,
        ).exclude(pk=inst.pk).exists():
            self.add_error('user', "Bu foydalanuvchi shu tashkilotda allaqachon xodim")


class OrganizationMemberInline(ReadOnlyAdminMixin, admin.TabularInline):
    """Faqat ko'rish: xodim qo'shish / o'chirish "Tashkilot xodimlari" bo'limida (tarix logga yoziladi)."""
    model = OrganizationMember
    extra = 0
    fields = ('user_info', 'position', 'created_at')
    readonly_fields = fields

    def get_formset(self, request, obj=None, **kwargs):
        base = super().get_formset(request, obj, **kwargs)

        class MemberFormSet(base):
            def get_queryset(self):
                queryset = super().get_queryset()
                if not getattr(self, '_auth_users_loaded', False):
                    members = list(queryset)
                    users = AuthUser.objects.only('full_name', 'username', 'uuid').in_bulk(
                        {member.user_id for member in members},
                    )
                    for member in members:
                        member.auth_user = users.get(member.user_id)
                    self._auth_users_loaded = True
                return queryset

        return MemberFormSet

    @admin.display(description="Xodim (estat-auth)")
    def user_info(self, obj):
        # F.I.Sh. · foydalanuvchi uuid (JShShIR emas), bosilsa "Tashkilot xodimlari" dagi shu yozuv ochiladi
        user = obj.auth_user
        label = f'{user.full_name or user.username} · {user.uuid}' if user else f'#{obj.user_id} (estat-auth da topilmadi)'
        return format_html('<a href="{}">{}</a>', reverse('admin:core_organizationmember_change', args=(obj.pk,)), label)


class OrganizationNotificationInline(ReadOnlyAdminMixin, admin.TabularInline):
    """Tashkilotga yuborilgan bildirishnomalar (eng yangilari). To'liq ro'yxat - "Bildirishnomalar" bo'limida."""
    LIMIT = 50
    model = Notification
    extra = 0
    verbose_name_plural = f'Bildirishnomalar (oxirgi {LIMIT} ta)'
    fields = ('created_at', 'notification', 'kind', 'level', 'report', 'is_read', 'read_at')
    readonly_fields = fields
    ordering = ('-created_at',)

    def get_queryset(self, request):
        queryset = super().get_queryset(request).select_related('report')
        # Inline formset LIMIT ni bilmaydi: shu tashkilotning oxirgi LIMIT ta id'si bilan cheklaymiz
        object_id = request.resolver_match.kwargs.get('object_id') if request.resolver_match else None
        if object_id:
            object_id = unquote(object_id)
            if object_id.isascii() and object_id.isdecimal() and len(object_id) <= 19 and int(object_id) < 2**63:
                latest = (Notification.objects.filter(organization_id=int(object_id))
                          .order_by('-created_at', '-pk').values_list('pk', flat=True)[:self.LIMIT])
                queryset = queryset.filter(pk__in=latest)
        return queryset

    @admin.display(description='Bildirishnoma')
    def notification(self, obj):
        text = obj.title or (obj.message[:80] + ('...' if len(obj.message) > 80 else ''))
        return format_html('<a href="{}">{}</a>', reverse('admin:core_notification_change', args=(obj.pk,)), text)


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ('id', 'inn', 'okpo', 'name', 'soato', 'oked', 'region', 'is_active', 'is_test')
    list_display_links = ('id', 'inn')
    list_filter = ('is_active', 'is_test')
    search_fields = ('inn__startswith', 'okpo__startswith', 'name', 'soato__startswith')
    search_help_text = "STIR, OKPO yoki SOATO boshidan, tashkilot nomining istalgan qismidan qidiring."
    autocomplete_fields = ('region',)
    list_select_related = ('region',)
    readonly_fields = ('uuid', 'created_at', 'updated_at', 'synced_at')
    inlines = (OrganizationMemberInline, OrganizationNotificationInline)
    show_full_result_count = False
    fieldsets = (
        ('Asosiy', {'fields': ('inn', 'okpo', 'name', 'region', 'is_active', 'is_test')}),
        ('Aloqa', {'fields': ('address', 'phone', 'email', 'contact_verified_at')}),
        ('Klassifikatorlar', {'fields': ('soato', 'oked', 'soogu', 'skfs', 'opf', 'ptp')}),
        ('Tarix', {'fields': ('uuid', 'synced_at', 'created_at', 'updated_at')}),
    )


@admin.register(OrganizationMember)
class OrganizationMemberAdmin(AuthUserColumnsMixin, admin.ModelAdmin):
    form = OrganizationMemberForm
    list_display = ('id', 'organization', 'member', 'position', 'created_at')
    list_filter = ('position',)
    # Ism / JShShIR / login bo'yicha qidiruv AuthUserColumnsMixin orqali (estat-auth bazasida)
    search_fields = ('organization__inn', 'organization__name')
    autocomplete_fields = ('organization',)
    list_select_related = ('organization',)
    readonly_fields = ('added_by_user_id', 'created_at', 'updated_at')
    fields = ('organization', 'user', 'position', 'added_by_user_id', 'created_at', 'updated_at')

    @admin.display(description='Xodim (estat-auth)')
    def member(self, obj):
        return self.user_display(obj)


@admin.register(OrganizationMemberLog)
class OrganizationMemberLogAdmin(ReadOnlyAdminMixin, AuthUserColumnsMixin, admin.ModelAdmin):
    list_display = ('created_at', 'organization_link', 'member', 'action', 'position', 'actor')
    list_filter = ('action', 'position')
    auth_user_fields = ('user_id', 'actor_user_id')
    search_fields = ('=organization_id', '=user_id')
    date_hierarchy = 'created_at'
    show_full_result_count = False
    show_facets = admin.ShowFacets.NEVER

    def get_changelist(self, request, **kwargs):
        base = super().get_changelist(request, **kwargs)

        class MemberLogChangeList(base):
            def get_results(self, request):
                super().get_results(request)
                organizations = Organization.objects.only('inn', 'name').in_bulk(
                    {entry.organization_id for entry in self.result_list},
                )
                for entry in self.result_list:
                    entry.organization_obj = organizations.get(entry.organization_id)

        return MemberLogChangeList

    @admin.display(description='Tashkilot', ordering='organization_id')
    def organization_link(self, obj):
        return obj.organization_obj or f"#{obj.organization_id} (o'chirilgan)"

    @admin.display(description='Xodim (estat-auth)')
    def member(self, obj):
        return self.user_display(obj)

    @admin.display(description='Kim')
    def actor(self, obj):
        return self.user_display(obj, 'actor_user_id') if obj.actor_user_id else 'tizim / admin'


@admin.register(OrganizationCode)
class OrganizationCodeAdmin(admin.ModelAdmin):
    list_display = ('id', 'organization', 'code')
    search_fields = ('organization__inn', 'code__code')
    autocomplete_fields = ('organization', 'code')
    list_select_related = ('organization', 'code')


# --------------------------------------------------------------------------- hisobotlar
# Hisobot holatini faqat estat-core API o'zgartiradi (tarix `report_events` ga yoziladi).
# Admin'dan to'g'ridan-to'g'ri o'zgartirish tarixni buzadi, shuning uchun bu yerda faqat ko'rish.

class ReportSectionInline(ReadOnlyAdminMixin, admin.TabularInline):
    model = ReportSection
    extra = 0
    fields = ('form_section', 'updated_by_user_id', 'ip_address', 'updated_at')
    readonly_fields = fields
    show_change_link = True

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('form_section').defer('form_section__layout')


class ReportSubmissionInline(ReadOnlyAdminMixin, admin.TabularInline):
    # `snapshot` (butun hisobot nusxasi) ro'yxatda ko'rsatilmaydi: katta JSON
    model = ReportSubmission
    extra = 0
    fields = ('attempt', 'created_at', 'submitted_by_user_id', 'ip_address')
    readonly_fields = fields
    ordering = ('attempt',)

    def get_queryset(self, request):
        return super().get_queryset(request).defer('snapshot')


class ReportEventInline(ReadOnlyAdminMixin, admin.TabularInline):
    model = ReportEvent
    extra = 0
    fields = ('created_at', 'action', 'from_status', 'to_status', 'actor_user_id', 'actor_role', 'comment')
    readonly_fields = fields
    ordering = ('created_at',)

    def get_queryset(self, request):
        return super().get_queryset(request).defer('payload')


@admin.register(ReportSection)
class ReportSectionAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ('id', 'report_id', 'form_section', 'version', 'updated_at')
    search_fields = ('id__exact', 'report_id__exact')
    list_select_related = ('form_section',)
    show_full_result_count = False
    show_facets = admin.ShowFacets.NEVER
    fields = ('report_id', 'form_section', 'version', 'updated_by_user_id', 'ip_address', 'updated_at', 'rows_link')
    readonly_fields = fields

    def get_search_results(self, request, queryset, search_term):
        term = search_term.strip()
        if not term:
            return queryset, False
        if not (term.isascii() and term.isdecimal() and len(term) <= 19):
            return queryset.none(), False
        section_or_report_id = int(term)
        if section_or_report_id > 2**63 - 1:
            return queryset.none(), False
        return queryset.filter(Q(pk=section_or_report_id) | Q(report_id=section_or_report_id)), False

    @admin.display(description='Hisobot satrlari')
    def rows_link(self, obj):
        url = reverse('admin:core_reportrow_changelist')
        return format_html('<a href="{}?report_section__exact={}">Satrlarni ko‘rish</a>', url, obj.pk)


@admin.register(ReportRow)
class ReportRowAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ('id', 'report_section_id', 'row_code', 'row_index')
    search_fields = ('row_code__exact',)
    ordering = ('pk',)
    show_full_result_count = False
    show_facets = admin.ShowFacets.NEVER
    fields = ('report_section_id', 'row_uid', 'row_code', 'row_index', 'parent_id', 'values', 'comments_link')
    readonly_fields = fields

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        if request.resolver_match.url_name == 'core_reportrow_changelist':
            return queryset.defer('values')
        return queryset

    @admin.display(description='Katak izohlari')
    def comments_link(self, obj):
        url = reverse('admin:core_reportcellcomment_changelist')
        return format_html('<a href="{}?row__exact={}">Izohlarni ko‘rish</a>', url, obj.pk)


@admin.register(ReportCellComment)
class ReportCellCommentAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ('id', 'row_id', 'column', 'author_user_id', 'is_resolved', 'created_at')
    list_filter = ('is_resolved',)
    show_full_result_count = False
    show_facets = admin.ShowFacets.NEVER
    fields = ('row_id', 'column', 'comment', 'author_user_id', 'is_resolved', 'created_at', 'updated_at')
    readonly_fields = fields


@admin.register(Report)
class ReportAdmin(ReadOnlyAdminMixin, AuthUserColumnsMixin, admin.ModelAdmin):
    auth_user_fields = ('author_user_id', 'inspector_user_id')
    list_display = ('id', 'organization', 'form', 'year', 'period', 'soato', 'status', 'attempts', 'inspector',
                    'submitted_at', 'updated_at')
    list_filter = ('status', 'year', 'form__sphere')
    search_fields = (
        'organization__inn__startswith', 'organization__okpo__startswith',
        'organization__name', 'form__code', 'soato__startswith',
    )
    list_select_related = ('organization', 'form', 'period')
    date_hierarchy = 'created_at'
    inlines = (ReportSectionInline, ReportSubmissionInline, ReportEventInline)
    show_full_result_count = False
    show_facets = admin.ShowFacets.NEVER
    readonly_fields = ('author', 'inspector')

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        if request.resolver_match and request.resolver_match.url_name == 'core_report_changelist':
            return queryset.defer('review_comment')
        return queryset

    @admin.display(description='Muallif')
    def author(self, obj):
        return self.user_display(obj, 'author_user_id')

    @admin.display(description='Inspektor')
    def inspector(self, obj):
        return self.user_display(obj, 'inspector_user_id')


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('id', 'organization', 'report', 'kind', 'level', 'title', 'is_read', 'created_at')
    list_filter = ('kind', 'level', 'is_read')
    search_fields = ('title', 'message', 'organization__inn', 'organization__name')
    # Hisobot (eski root) - forma / yil / davr shundan; hisobot STIR, nom yoki forma kodi bo'yicha qidiriladi
    autocomplete_fields = ('organization', 'report')
    list_select_related = ('organization', 'report__form')
    readonly_fields = ('is_read', 'read_at', 'created_at', 'updated_at')
    date_hierarchy = 'created_at'


class RegistrySyncLogInline(ReadOnlyAdminMixin, admin.TabularInline):
    model = RegistrySyncLog
    extra = 0
    fields = ('created_at', 'response_code', 'duration_ms', 'request_body', 'response_body')
    readonly_fields = fields


@admin.register(OkedChange)
class OkedChangeAdmin(admin.ModelAdmin):
    list_display = ('id', 'organization', 'year', 'old_oked', 'new_oked', 'is_latest', 'sync_status',
                    'sync_attempts', 'synced_at')
    list_filter = ('sync_status', 'is_latest', 'year')
    search_fields = ('organization__inn', 'organization__name', 'old_oked', 'new_oked')
    list_select_related = ('organization',)
    readonly_fields = [f.name for f in OkedChange._meta.fields if f.name != 'sync_status']
    inlines = (RegistrySyncLogInline,)
    actions = ('retry_sync',)

    def has_add_permission(self, request):
        return False

    @admin.action(description="Registrga qayta yuborish navbatiga qo'yish")
    def retry_sync(self, request, queryset):
        updated = queryset.filter(is_latest=True).exclude(sync_status='sent').update(sync_status='pending')
        self.message_user(request, f"{updated} ta yozuv navbatga qo'yildi")
