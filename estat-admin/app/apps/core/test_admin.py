from types import SimpleNamespace
from unittest.mock import patch

from django.contrib import admin
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404
from django.template import Context, RequestContext, Template
from django.test import RequestFactory, SimpleTestCase
from django.urls import resolve, reverse

from apps.users.lookup import AuthUserColumnsMixin
from .constructor import ROWS, check_layout, check_local_terms, prepare_group, revision
from .models import FormColumn, FormRow, FormSection, FormVersion, Notification, Organization, Report, ReportSection
from .rule_editor import RuleEditorForm


class FormAdminTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.sections = admin.site._registry[FormSection]

    def admin_request(self, name, args=()):
        path = reverse('admin:' + name, args=args)
        request = self.factory.get(path)
        request.resolver_match = resolve(path)
        return request

    def test_large_json_is_excluded_only_where_unused(self):
        for model, route, field in (
            (FormSection, 'core_formsection', 'layout'),
            (FormRow, 'core_formrow', 'cells'),
        ):
            with self.subTest(model=model):
                panel = admin.site._registry[model]
                listing = panel.get_queryset(self.admin_request(route + '_changelist'))
                detail = panel.get_queryset(self.admin_request(route + '_change', [7]))
                self.assertNotIn(f'"{field}"', str(listing.query))
                self.assertIn(f'"{field}"', str(detail.query))

    def test_preview_shortcut_and_view_permissions(self):
        section = FormSection(pk=7)
        request = self.admin_request('core_formsection_preview', [section.pk])
        self.assertIn(request.path, self.sections.preview_link(section))
        with patch.object(self.sections, 'get_object', return_value=section), patch.object(
            self.sections, 'has_view_or_change_permission', return_value=False
        ):
            with self.assertRaises(PermissionDenied):
                self.sections.preview(request, section.pk)
        with patch.object(self.sections, 'get_object', return_value=None):
            with self.assertRaises(Http404):
                self.sections.preview(request, section.pk)

    def test_heading_text_keeps_words_and_escapes_plain_text(self):
        template = Template('{% load form_labels %}{{ title|label_text }}')
        text = template.render(Context({'title': 'Oylik<BR />jami <b>A & B</b>'}))
        self.assertEqual(text, 'Oylik jami A &amp; B')

    def test_template_action_requires_dynamic_draft_and_add_permission(self):
        cases = (
            ('dynamic', 'draft', True, True, True),
            ('fixed', 'draft', True, True, False),
            ('dynamic', 'published', True, False, False),
            ('dynamic', 'draft', False, False, False),
        )
        for kind, status, can_add, has_link, preselect_template in cases:
            with self.subTest(kind=kind, status=status, can_add=can_add):
                section = SimpleNamespace(
                    pk=7, kind=kind, form_version_id=3, form_version=SimpleNamespace(status=status),
                    rows=FormRow.objects.none(), columns=FormColumn.objects.none(),
                )
                request = self.admin_request('core_formsection_preview', [7])
                request.user = SimpleNamespace(has_perm=lambda perm: can_add and perm == 'core.add_formrow')
                with patch.object(self.sections, 'get_object', return_value=section), patch.object(
                    self.sections, 'has_view_or_change_permission', return_value=True
                ), patch.object(self.sections.admin_site, 'each_context', return_value={}):
                    response = self.sections.preview(request, 7)
                links = response.context_data['add_links']
                self.assertEqual(bool(links), has_link)
                self.assertEqual(any('kind=template' in url for _, url in links), preselect_template)

    def test_pagination_preserves_search_and_encodes_special_characters(self):
        request = self.factory.get('/preview/', {'q': 'A&B', 'page': 1})
        template = Template('{% querystring page=2 %}')
        self.assertEqual(template.render(RequestContext(request)), '?q=A%26B&amp;page=2')

    def test_cached_missing_user_requires_no_database_query(self):
        obj = SimpleNamespace(user_id=123, user_id_obj=None)
        self.assertIn('#123', AuthUserColumnsMixin().user_display(obj))

    def test_rule_editor_rejects_array_and_accepts_object(self):
        self.assertIn('spec', RuleEditorForm(data={'spec': '[1]'}).errors)
        self.assertNotIn('spec', RuleEditorForm(data={'spec': '{"op":"filled"}'}).errors)

    def test_rule_editor_rejects_section_from_another_version(self):
        form = RuleEditorForm()
        form.cleaned_data = {'section': FormSection(form_version_id=1), 'form_version': FormVersion(pk=2)}
        form.clean()
        self.assertIn('section', form.errors)

    def test_report_section_search_accepts_only_bigint_identifiers(self):
        panel = admin.site._registry[ReportSection]
        base = ReportSection.objects.all()
        for term in ['1.2', '-4', 'abc', str(2**63), '9' * 30]:
            with self.subTest(term=term):
                rows, _ = panel.get_search_results(None, base, term)
                self.assertEqual(list(rows), [])
        rows, _ = panel.get_search_results(None, base, ' 42 ')
        sql, params = rows.query.sql_with_params()
        self.assertIn('"report_id" =', sql)
        self.assertEqual(params, (42, 42))

    def test_constructor_checks_merged_layout_references(self):
        rows = [{'code': '101', 'kind': 'fixed'}]
        columns = [{'key': 'g2', 'scope': 'row'}]
        layout = {
            'header': [[{'text_uz': 'Jami', 'colspan': 2}]],
            'body': [{'row': '101', 'cells': [{'column': 'g2'}]}],
        }
        check_layout(layout, rows, columns)
        with self.assertRaises(ValidationError):
            check_layout(layout, rows, [])

    def test_constructor_rejects_rows_from_other_sections(self):
        with self.assertRaises(ValidationError):
            prepare_group(None, FormRow, ROWS, [{'id': '99'}], [])

    def test_constructor_checks_local_rule_cells_and_preserves_external_references(self):
        rows = [{'code': '101', 'kind': 'fixed'}]
        columns = [{'key': 'g2', 'scope': 'row'}]
        check_local_terms({'target': {'r': '101', 'c': 'g2'},
                           'value': {'s': 'other_section', 'r': '102', 'c': 'g5'}}, rows, columns)
        with self.assertRaises(ValidationError):
            check_local_terms({'target': {'r': '102', 'c': 'g2'}}, rows, columns)

    def test_constructor_revision_detects_changed_canonical_data(self):
        data = {'code': 'a', 'layout': {'header': []}}
        self.assertEqual(revision(data), revision({'layout': {'header': []}, 'code': 'a'}))
        self.assertNotEqual(revision(data), revision({**data, 'code': 'b'}))

    def test_home_shortcuts_follow_admin_permissions(self):
        from django.contrib.admin.sites import AdminSite

        groups = [{'models': [{'object_name': 'FormVersion', 'admin_url': '/forms/'}]}]
        with patch.object(admin.site, 'get_app_list', return_value=groups), patch.object(
            AdminSite, 'index', return_value=None,
        ) as index:
            admin.site.index(self.factory.get('/admin/'))
        self.assertEqual([item['url'] for item in index.call_args.args[1]['estat_shortcuts']], ['/forms/'])

    def test_sidebar_keeps_all_permitted_models_including_detail_links(self):
        app_list = [{'models': [
            {'object_name': 'FormVersion', 'name': 'Forma versiyalari', 'admin_url': '/admin/core/formversion/'},
            {'object_name': 'FormRow', 'name': 'Forma satrlari', 'admin_url': '/admin/core/formrow/'},
        ]}]
        groups = admin.site.navigation_groups(app_list, '/admin/core/formversion/1/constructor/')
        self.assertEqual([group['title'] for group in groups], ['Formalar'])
        self.assertEqual([model['name'] for model in groups[0]['links']], ['Forma versiyalari', 'Forma satrlari'])
        self.assertTrue(groups[0]['links'][0]['active'])
        self.assertFalse(groups[0]['links'][1]['active'])

    def test_constructor_index_rejects_users_without_structure_access(self):
        request = self.admin_request('core_formversion_constructor_index')
        request.user = SimpleNamespace(has_perm=lambda perm: perm == 'core.view_formversion')
        panel = admin.site._registry[FormVersion]
        self.assertNotIn('constructor_link', panel.get_list_display(request))
        with self.assertRaises(PermissionDenied):
            panel.constructor_index(request)


    def test_organization_notifications_use_one_query_and_limit_records(self):
        panel = admin.site._registry[Organization]
        inline = next(cls(Organization, admin.site) for cls in panel.inlines if cls.model is Notification)
        request = self.admin_request('core_organization_change', [7])
        request.user = SimpleNamespace(has_perm=lambda perm: True)
        query = inline.get_queryset(request).query
        sql, params = query.sql_with_params()
        self.assertIn('LIMIT 50', sql)
        self.assertIn(7, params)

    def test_report_list_defers_long_review_comment(self):
        panel = admin.site._registry[Report]
        listing = panel.get_queryset(self.admin_request('core_report_changelist'))
        detail = panel.get_queryset(self.admin_request('core_report_change', [7]))
        self.assertNotIn('"review_comment"', str(listing.query))
        self.assertIn('"review_comment"', str(detail.query))
