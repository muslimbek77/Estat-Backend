from django.apps import apps
from django.contrib import admin
from django.contrib.admin.apps import AdminConfig
from django.urls import reverse


class EstatAdminSite(admin.AdminSite):
    """
    Menyu va bosh sahifada ayrim modellar boshqa bo'limda ko'rsatiladi.
    Faqat ko'rinish: model, jadval, URL (admin:core_organizationmember_*) va huquqlar (core.*) o'zgarmaydi.
    """

    # (app_label, model nomi) -> qaysi bo'limda ko'rsatiladi
    MOVED_MODELS = {
        # Xodim = estat-auth foydalanuvchisi, shuning uchun foydalanuvchilar yonida
        ('core', 'OrganizationMember'): 'users',
        ('core', 'OrganizationMemberLog'): 'users',
    }

    index_template = 'admin/estat_index.html'
    SHORTCUTS = (
        ('FormVersion', 'Forma versiyalari', 'Konstruktor va qoralamalar', 'fas fa-table'),
        ('Report', 'Hisobotlar', "Holat va topshirish tarixini ko'rish", 'fas fa-file-invoice'),
        ('Organization', 'Tashkilotlar', 'STIR, aloqa va xodimlar', 'fas fa-building'),
        ('AuthUser', 'Foydalanuvchilar', 'Hisoblar va kirish huquqlari', 'fas fa-users'),
    )
    NAVIGATION = (
        ('Formalar', 'fas fa-table', ('Form', 'FormVersion', 'FormSchedule', 'FormSection',
                                     'FormRow', 'FormColumn', 'FormRule', 'FormCode')),
        ('Hisobotlar', 'fas fa-file-invoice', ('Report', 'ReportSection', 'ReportRow',
                                              'ReportCellComment', 'Notification')),
        ('Tashkilotlar', 'fas fa-building', ('Organization', 'OrganizationMember',
                                            'OrganizationMemberLog', 'OrganizationCode', 'OkedChange')),
        ('Inspektorlar', 'fas fa-user-check', ('Inspector', 'Department')),
        ("Ma'lumotnomalar", 'fas fa-book', ('Region', 'Sphere', 'Period', 'CodeGroup', 'Code')),
        ('Kirish va huquqlar', 'fas fa-user-shield', ('AuthUser', 'LoginAttempt', 'UserIdentity',
                                                      'TotpDevice', 'User', 'Group')),
    )
    NAVIGATION_LABELS = {'FormVersion': 'Forma versiyalari', 'User': 'Admin hisoblari', 'Group': 'Ruxsat guruhlari'}

    def navigation_groups(self, app_list, request_path):
        models = {
            model['object_name']: {
                **model,
                'name': self.NAVIGATION_LABELS.get(model['object_name'], model['name']),
                'active': bool(model.get('admin_url') and request_path.startswith(model['admin_url'])),
            }
            for app in app_list for model in app['models']
        }
        groups = []
        for title, icon, names in self.NAVIGATION:
            links = [models.pop(name) for name in names if name in models]
            if links:
                groups.append({'title': title, 'icon': icon, 'links': links})
        if models:
            groups.append({'title': "Boshqa bo'limlar", 'icon': 'fas fa-folder', 'links': list(models.values())})
        return groups

    def each_context(self, request):
        context = super().each_context(request)
        from apps.core.models import FormVersion

        form_versions = self._registry.get(FormVersion)
        if form_versions and form_versions.can_open_constructor(request):
            context['estat_constructor_url'] = reverse('admin:core_formversion_constructor_index')
            match = request.resolver_match
            context['estat_constructor_active'] = bool(
                match and match.url_name in ('core_formversion_constructor', 'core_formversion_constructor_index')
            )
        active_path = '' if context.get('estat_constructor_active') else request.path
        context['estat_navigation'] = self.navigation_groups(context['available_apps'], active_path)
        return context

    def index(self, request, extra_context=None):
        groups = self.get_app_list(request)
        models = {model['object_name']: model for app in groups for model in app['models']}
        shortcuts = [
            {'url': models[key]['admin_url'], 'title': title, 'description': description, 'icon': icon}
            for key, title, description, icon in self.SHORTCUTS
            if key in models and models[key].get('admin_url')
        ]
        return super().index(request, {'estat_shortcuts': shortcuts, **(extra_context or {})})

    def get_app_list(self, request, app_label=None):
        app_dict = {app['app_label']: app for app in super().get_app_list(request)}

        for (source, object_name), target in self.MOVED_MODELS.items():
            source_app = app_dict.get(source)
            model = next(
                (m for m in source_app['models'] if m['object_name'] == object_name), None,
            ) if source_app else None
            if model is None:
                # Foydalanuvchida bu modelga huquq yo'q
                continue
            source_app['models'].remove(model)
            if not source_app['models']:
                del app_dict[source]
            if target not in app_dict:
                # Maqsad bo'limning o'z modellariga huquq yo'q, lekin ko'chirilgan modelga bor
                app_dict[target] = {
                    'name': apps.get_app_config(target).verbose_name,
                    'app_label': target,
                    'app_url': reverse('admin:app_list', kwargs={'app_label': target}, current_app=self.name),
                    'has_module_perms': True,
                    'models': [],
                }
            app_dict[target]['models'].append(model)

        app_list = sorted(app_dict.values(), key=lambda app: app['name'].lower())
        if app_label:
            app_list = [app for app in app_list if app['app_label'] == app_label]
        return app_list


class EstatAdminConfig(AdminConfig):
    default_site = 'config.admin.EstatAdminSite'
