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
