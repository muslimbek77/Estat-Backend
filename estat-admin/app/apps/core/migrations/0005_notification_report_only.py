from django.db import migrations


class Migration(migrations.Migration):
    """
    Faqat holat (managed=False): ustunlarni estat-core alembic e5b9c3a1f708 o'chiradi.
    Bildirishnoma hisobotga (eski root) bog'lanadi, forma / yil hisobotdan olinadi.
    `form` FK bu yerda yo'q: managed=False modellarning FK maydonlari migratsiya holatiga yozilmagan (0001).
    """

    dependencies = [
        ('core', '0004_drop_organization_form'),
    ]

    operations = [
        migrations.RemoveField(
            model_name='notification',
            name='year',
        ),
    ]
