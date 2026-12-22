# AuthUser managed=False: bu migratsiya faqat Django holatini yangilaydi, bazaga SQL yubormaydi
# (jadvalni estat-auth alembic 5b7e2c9d4a31 o'zgartiradi: last/first/middle_name -> full_name).
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0002_loginattempt_totpdevice_useridentity'),
    ]

    operations = [
        migrations.AlterField(
            model_name='authuser',
            name='full_name',
            field=models.CharField(blank=True, max_length=300, null=True, verbose_name='F.I.Sh.'),
        ),
    ]
