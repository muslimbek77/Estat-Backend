class ServiceRouter:
    """
    Boshqa servislarning jadvallari o'sha servis bazasiga yo'naltiriladi.
    Ularning migratsiyasini servisning o'zi (alembic) qiladi, shuning uchun bu yerda migrate taqiqlanadi.
    Yangi servis qo'shilganda: settings.DATABASES ga baza va shu lug'atga app_label yoziladi.
    """

    route_app_labels = {
        'users': 'auth',
        'inspectors': 'inspector',
    }
    # 'core' app bu yerda yo'q: uning jadvallari default (estat-core) bazasida.
    # Ular managed=False, sxemani estat-core alembic'i boshqaradi.

    def db_for_read(self, model, **hints):
        return self.route_app_labels.get(model._meta.app_label)

    def db_for_write(self, model, **hints):
        return self.route_app_labels.get(model._meta.app_label)

    def allow_relation(self, obj1, obj2, **hints):
        if obj1._state.db == obj2._state.db:
            return True
        return None

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        # Django'ning o'z jadvallari faqat default (estat-core) bazasiga
        if app_label in self.route_app_labels:
            return False
        return db == 'default'
