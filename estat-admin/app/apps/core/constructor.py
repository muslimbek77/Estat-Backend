import hashlib
import json
import re

from django.contrib import admin
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Case, Q, Value, When
from django.http import Http404, HttpResponseNotAllowed, JsonResponse
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils.html import format_html

from .models import CodeGroup, FormColumn, FormRow, FormRule, FormSection, FormVersion
from .models.choices import LANGUAGES


TITLES = tuple(f'title_{lang}' for lang in LANGUAGES)
SECTION = ('code', 'order', 'kind', *TITLES, 'chapter_uz', 'chapter_ru', 'paragraph_uz', 'paragraph_ru',
           'is_submittable', 'layout')
ROWS = ('code', 'order', 'kind', *TITLES, 'level', 'has_children', 'cells')
COLUMNS = ('scope', 'key', 'number', *TITLES, 'role', 'value_type', 'precision', 'unit',
           'code_group', 'mode', 'is_required')
RULES = ('order', 'no', 'kind', 'severity', 'needs_comment', 'spec', 'is_active', 'note')
GROUPS = {'rows': (FormRow, ROWS), 'columns': (FormColumn, COLUMNS), 'rules': (FormRule, RULES)}
IMMUTABLE = {FormSection: ('code',), FormRow: ('code', 'kind'), FormColumn: ('scope', 'key')}


def fields_for(model, names):
    return [model._meta.get_field(name) for name in names]


def serialize(obj, names):
    data = {field.name: getattr(obj, field.attname) for field in fields_for(type(obj), names)}
    if data.get('code_group') is not None:
        data['code_group'] = str(data['code_group'])
    return {'id': str(obj.pk), **data}


def section_data(version, section, include_rules):
    rules = version.rules.filter(section=section).order_by('order', 'pk')
    return {
        'section': serialize(section, SECTION) if section else None,
        'rows': [serialize(row, ROWS) for row in section.rows.order_by('order', 'pk')] if section else [],
        'columns': [serialize(col, COLUMNS) for col in section.columns.order_by('scope', 'number', 'pk')]
        if section else [],
        'rules': [serialize(rule, RULES) for rule in rules] if include_rules else [],
    }


def revision(data):
    content = json.dumps(data, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(content.encode()).hexdigest()


def permissions(request, model, actions):
    return {action: request.user.has_perm(f'core.{action}_{model._meta.model_name}') for action in actions}


def require(request, model, action):
    if not permissions(request, model, [action])[action]:
        raise PermissionDenied


def clean_fields(model, names, item, old=None):
    if not isinstance(item, dict):
        raise ValidationError('Yozuv obyekt bo\'lishi kerak.')
    result = {}
    obj = model()
    for field in fields_for(model, names):
        key = field.name
        value = item.get(key, field.get_default())
        if old and key in IMMUTABLE.get(model, ()) and value != old[key]:
            raise ValidationError(f'{field.verbose_name}: saqlangan identifikatorni o\'zgartirib bo\'lmaydi.')
        try:
            if key == 'code_group':
                if value not in ('', None):
                    field.clean(value, obj)
                value = int(value) if value else None
            else:
                value = field.clean(value, obj)
        except ValidationError as error:
            raise ValidationError(f'{field.verbose_name}: {error.messages[0]}') from error
        result[field.attname] = value
    return result


def check_unique(items, fields, label):
    keys = [tuple(item[field] for field in fields) for item in items]
    if len(keys) != len(set(keys)):
        raise ValidationError(f'{label}: takroriy qiymat bor.')


def check_layout(layout, rows, columns):
    if not isinstance(layout, dict):
        raise ValidationError("Jadval maketi JSON obyekt bo'lishi kerak.")
    row_kinds = {row['code']: row['kind'] for row in rows}
    row_columns = {column['key'] for column in columns if column['scope'] == 'row'}
    header, body = layout.get('header', []), layout.get('body', [])
    if not isinstance(header, list) or not isinstance(body, list):
        raise ValidationError("Jadval maketidagi sarlavha va tana ro'yxat bo'lishi kerak.")
    bands = [*header]
    for row in body:
        if not isinstance(row, dict):
            raise ValidationError("Jadval maketida noto'g'ri satr.")
        for key, kind in (('row', 'fixed'), ('template', 'template')):
            if row.get(key) is not None and row_kinds.get(str(row[key])) != kind:
                raise ValidationError(f"Jadval maketidagi satr topilmadi: {row[key]}.")
        bands.append(row.get('cells', []))
    for cells in bands:
        if not isinstance(cells, list) or any(not isinstance(cell, dict) for cell in cells):
            raise ValidationError("Jadval maketida noto'g'ri katak.")
        for cell in cells:
            key = cell.get('column')
            if key is not None and (not isinstance(key, str) or key not in row_columns):
                raise ValidationError(f"Jadval maketidagi ustun topilmadi: {key}.")
            for span in ('colspan', 'rowspan'):
                if span in cell and (type(cell[span]) is not int or not 1 <= cell[span] <= 1000):
                    raise ValidationError(f'{span}: 1 dan 1000 gacha butun son kiriting.')
            if any(not isinstance(cell.get(f'text_{lang}'), (str, type(None))) for lang in LANGUAGES):
                raise ValidationError("Jadval katagi matni satr bo'lishi kerak.")


def check_structure(section, groups):
    rows, columns = groups['rows'], groups['columns']
    check_unique(rows, ('code',), 'Satr kodi')
    check_unique(columns, ('scope', 'key'), 'Ustun kaliti')
    keys = {col['key'] for col in columns}
    for col in columns:
        if not re.fullmatch(r'g[1-9][0-9]*', col['key']) or col['number'] < 1:
            raise ValidationError(f"{col['key']}: g1 kabi ustun kaliti va musbat ustun raqami kiriting.")
    for row in rows:
        cells = row['cells']
        if not isinstance(cells, dict) or any(
            key not in keys or not isinstance(value, dict) for key, value in cells.items()
        ):
            raise ValidationError(f"{row['code']}: katak sozlamasida mavjud ustun kalitlarini tanlang.")
        if not 0 <= row['level'] <= 10:
            raise ValidationError(f"{row['code']}: satr chekinishi 0 dan 10 gacha bo'lishi kerak.")
    check_layout(section['layout'], rows, columns)


def check_rule(item):
    spec = item['spec']
    if not isinstance(spec, dict) or not spec:
        raise ValidationError("Qoida mazmuni bo'sh bo'lmagan EL JSON obyekt bo'lishi kerak.")
    required = {'check': ('left', 'op'), 'calc': ('target', 'value'), 'required': ('target',),
                'unique': ('by',)}
    # Existing EL rules can use additional operators, selector ranges and cross-section sources.
    if item['kind'] == 'check' and spec.get('target') and 'op' not in spec:
        return
    if any(key not in spec for key in required.get(item['kind'], ())):
        raise ValidationError(f"Qoida uchun kerakli EL maydonlari: {', '.join(required[item['kind']])}.")


def check_local_terms(spec, rows, columns):
    row_codes = {row['code'] for row in rows if row['kind'] == 'fixed'}
    column_keys = {column['key'] for column in columns if column['scope'] == 'row'}
    pending = [spec]
    while pending:
        value = pending.pop()
        if isinstance(value, list):
            pending.extend(value)
        elif isinstance(value, dict):
            row, column = value.get('r'), value.get('c')
            if not any(key in value for key in ('s', 'src')) and isinstance(column, str):
                if re.fullmatch(r'g[1-9][0-9]*', column) and column not in column_keys:
                    raise ValidationError(f"Qoidadagi ustun topilmadi: {column}.")
                if (type(row) is int or isinstance(row, str) and re.fullmatch(r'[0-9]+', row)) and (
                    str(row) not in row_codes
                ):
                    raise ValidationError(f"Qoidadagi satr topilmadi: {row}.")
            pending.extend(value.values())


def prepare_group(request, model, names, posted, current):
    if not isinstance(posted, list) or len(posted) > 10000:
        raise ValidationError("Ro'yxat hajmi yoki shakli noto'g'ri.")
    existing = {item['id']: item for item in current}
    seen = set()
    updates, cleaned = [], []
    for item in posted:
        if not isinstance(item, dict):
            raise ValidationError("Ro'yxat yozuvi noto'g'ri.")
        pk = item.get('id')
        if pk is not None:
            if not isinstance(pk, str) or pk not in existing or pk in seen:
                raise ValidationError("Yozuv tanlangan bo'limga tegishli emas yoki takrorlangan.")
            seen.add(pk)
        old = existing.get(pk)
        if old == item:
            values = {field.attname: old[field.name] for field in fields_for(model, names)}
        else:
            require(request, model, 'change' if old else 'add')
            values = clean_fields(model, names, item, old)
            if model is FormRule:
                check_rule(values)
            updates.append((pk, values))
        cleaned.append(values)
    deleted = set(existing) - seen
    if deleted:
        require(request, model, 'delete')
    return cleaned, updates, deleted


class FormConstructorMixin:
    def can_open_constructor(self, request):
        return self.has_view_or_change_permission(request) and all(
            any(permissions(request, model, ('view', 'change')).values())
            for model in (FormSection, FormRow, FormColumn)
        )

    @admin.display(description='Konstruktor')
    def constructor_link(self, obj):
        if not obj or not obj.pk:
            return 'Avval forma versiyasini saqlang.'
        return format_html(
            '<a class="estat-constructor-button estat-constructor-button--small" href="{}">'
            '<i class="fas fa-table" aria-hidden="true"></i> Konstruktorni ochish</a>',
            reverse('admin:core_formversion_constructor', args=[obj.pk]),
        )

    def get_list_display(self, request):
        columns = super().get_list_display(request)
        if not self.can_open_constructor(request):
            return tuple(column for column in columns if column != 'constructor_link')
        return columns

    def render_change_form(self, request, context, add=False, change=False, form_url='', obj=None):
        if obj and self.can_open_constructor(request):
            context['estat_constructor_button'] = self.constructor_link(obj)
        return super().render_change_form(request, context, add, change, form_url, obj)

    def get_urls(self):
        return [
            path('constructor/', self.admin_site.admin_view(self.constructor_index),
                 name='core_formversion_constructor_index'),
            path('<int:version_id>/constructor/', self.admin_site.admin_view(self.constructor),
                 name='core_formversion_constructor'),
            path('<int:version_id>/constructor/data/', self.admin_site.admin_view(self.constructor_data),
                 name='core_formversion_constructor_data'),
        ] + super().get_urls()

    def constructor_index(self, request):
        if request.method != 'GET':
            return HttpResponseNotAllowed(['GET'])
        if not self.can_open_constructor(request):
            raise PermissionDenied

        versions = self.get_queryset(request).select_related('form')
        search = request.GET.get('q', '').strip()[:150]
        status = request.GET.get('status', '')
        status_choices = FormVersion._meta.get_field('status').choices
        if status in dict(status_choices):
            versions = versions.filter(status=status)
        else:
            status = ''
        if search:
            match = Q(form__code__icontains=search) | Q(form__name_uz__icontains=search) | Q(title_uz__icontains=search)
            if re.fullmatch(r'[0-9]{4}', search):
                match |= Q(year=int(search))
            versions = versions.filter(match)
        versions = versions.order_by(Case(When(status='draft', then=Value(0)), default=Value(1)),
                                     '-year', 'form__code', 'pk')
        return TemplateResponse(request, 'admin/core/formversion/constructor_index.html', {
            **self.admin_site.each_context(request),
            'title': 'Forma konstruktori',
            'page': Paginator(versions, 24).get_page(request.GET.get('page')),
            'search': search,
            'status': status,
            'status_choices': status_choices,
            'can_add_version': self.has_add_permission(request),
        })

    def constructor_version(self, request, version_id, *, lock=False):
        if not self.can_open_constructor(request):
            raise PermissionDenied
        versions = self.get_queryset(request).select_related(None)
        if lock:
            versions = versions.select_for_update()
        try:
            version = versions.get(pk=version_id)
        except FormVersion.DoesNotExist as error:
            raise Http404 from error
        if not self.has_view_or_change_permission(request, version):
            raise PermissionDenied
        return version

    def constructor_access(self, request, version):
        editable = version.status == 'draft' and self.has_change_permission(request, version)
        access = {}
        for name, model in [('section', FormSection), *[(key, pair[0]) for key, pair in GROUPS.items()]]:
            allowed = permissions(request, model, ('view', 'add', 'change', 'delete'))
            allowed['view'] |= allowed['change']
            access[name] = {key: value if key == 'view' else value and editable
                            for key, value in allowed.items()}
        return editable, access

    def constructor(self, request, version_id):
        if request.method != 'GET':
            return HttpResponseNotAllowed(['GET'])
        version = self.constructor_version(request, version_id)
        editable, access = self.constructor_access(request, version)
        choices = {
            field.name: list(field.choices)
            for model, names in [(FormSection, SECTION), *GROUPS.values()]
            for field in fields_for(model, names) if field.choices and field.name != 'kind'
        }
        for name, model in [('section', FormSection), ('rows', FormRow), ('rules', FormRule)]:
            choices[f'{name}_kind'] = list(model._meta.get_field('kind').choices)
        return TemplateResponse(request, 'admin/core/formversion/constructor.html', {
            **self.admin_site.each_context(request),
            'opts': self.model._meta,
            'title': 'Forma konstruktori',
            'version': version,
            'builder': {
                'editable': editable,
                'access': access,
                'choices': choices,
                'sections': [
                    {'id': str(pk), 'code': code, 'title_uz': title, 'order': order}
                    for pk, code, title, order in version.sections.order_by('order', 'pk')
                    .values_list('pk', 'code', 'title_uz', 'order')
                ],
                'url': reverse('admin:core_formversion_constructor_data', args=[version_id]),
                'codeGroups': [(str(pk), f'{slug} · {name}')
                               for pk, slug, name in CodeGroup.objects.values_list('pk', 'slug', 'name')],
            },
        })

    def constructor_data(self, request, version_id):
        if request.method not in ('GET', 'POST'):
            return HttpResponseNotAllowed(['GET', 'POST'])
        if request.method == 'GET':
            return self._constructor_data(request, version_id)
        try:
            with transaction.atomic():
                return self._constructor_data(request, version_id, save=True)
        except ValidationError as error:
            return JsonResponse({'error': ' '.join(error.messages)}, status=400)
        except (ValueError, RecursionError):
            return JsonResponse({'error': 'So\'rovdagi JSON noto\'g\'ri.'}, status=400)
        except IntegrityError:
            return JsonResponse({'error': "Yozuvlarni saqlab bo'lmadi. Takroriy kodlarni tekshiring."}, status=409)

    def _constructor_data(self, request, version_id, *, save=False):
        version = self.constructor_version(request, version_id, lock=save)
        editable, access = self.constructor_access(request, version)
        mode = request.GET.get('section')
        section = None
        if mode not in ('new', 'submit'):
            if not mode or not re.fullmatch(r'[0-9]{1,19}', mode) or int(mode) >= 2**63:
                raise Http404
            try:
                section = version.sections.get(pk=mode)
            except FormSection.DoesNotExist as error:
                raise Http404 from error
        if mode == 'new' and not access['section']['add']:
            raise PermissionDenied
        if mode == 'submit' and not (access['rules']['view'] or access['rules']['add']):
            raise PermissionDenied
        if save and not editable:
            raise PermissionDenied
        include_rules = access['rules']['view'] and mode != 'new'
        data = section_data(version, section, include_rules) if mode != 'new' else {
            'section': None, 'rows': [], 'columns': [], 'rules': [],
        }
        stamp = revision(data)
        if save:
            payload = json.loads(request.body)
            if not isinstance(payload, dict):
                raise ValidationError("JSON obyektini yuboring.")
            if payload.get('revision') != stamp:
                return JsonResponse({'error': "Ma'lumot yangilangan. Bo'limni qayta oching va takrorlang."}, status=409)
            section = self.save_constructor(request, version, section, mode, data, payload, access)
            data = section_data(version, section, access['rules']['view'])
            stamp = revision(data)
        return JsonResponse({'data': data, 'revision': stamp})

    def save_constructor(self, request, version, section, mode, data, payload, access):
        values = payload.get('section')
        section_values = None
        changes = {}
        groups = {}
        for name, (model, fields) in GROUPS.items():
            posted = payload.get(name)
            if (name == 'rules' and not (access['rules']['view'] or access['rules']['add'])) or (
                mode == 'submit' and name != 'rules'
            ):
                if posted != []:
                    raise PermissionDenied
                continue
            groups[name], updates, deleted = prepare_group(request, model, fields, posted, data[name])
            changes[name] = (updates, deleted)

        if mode != 'submit':
            if values != data['section'] or section is None:
                require(request, FormSection, 'change' if section else 'add')
                section_values = clean_fields(FormSection, SECTION, values, data['section'])
            structure_changed = section is None or (
                section_values is not None and section_values['layout'] != data['section']['layout']
            ) or any(any(changes[key]) for key in ('rows', 'columns'))
            if structure_changed:
                check_structure(section_values if section_values is not None else data['section'], groups)
            for _, rule in changes.get('rules', ([], set()))[0]:
                check_local_terms(rule['spec'], groups['rows'], groups['columns'])
            if section and any(changes[key][1] for key in ('rows', 'columns')):
                local_rules = version.rules.filter(section=section).exclude(
                    pk__in=changes.get('rules', ([], set()))[1],
                )
                external = version.rules.exclude(section=section).filter(spec__icontains=section.code)
                if groups.get('rules') or local_rules.exists() or external.exists():
                    raise ValidationError("Satr yoki ustunni o'chirishdan avval bo'limga bog'liq qoidalarni ko'rib chiqing.")
            if section_values is not None:
                if section is None:
                    section = version.sections.create(**section_values)
                else:
                    for key, value in section_values.items():
                        setattr(section, key, value)
                    section.save(update_fields=[*section_values, 'updated_at'])
        for name, (updates, deleted) in changes.items():
            model = GROUPS[name][0]
            owner = {'section': section}
            if name == 'rules':
                owner['form_version'] = version
            queryset = model.objects.filter(**owner)
            if deleted:
                queryset.filter(pk__in=deleted).delete()
            for pk, values in updates:
                if pk is None:
                    queryset.create(**owner, **values)
                else:
                    obj = queryset.get(pk=pk)
                    for key, value in values.items():
                        setattr(obj, key, value)
                    obj.save(update_fields=[*values, 'updated_at'])
        if section_values is not None or any(any(change) for change in changes.values()):
            self.log_change(request, version, 'Forma konstruktori orqali saqlandi.')
        return section
