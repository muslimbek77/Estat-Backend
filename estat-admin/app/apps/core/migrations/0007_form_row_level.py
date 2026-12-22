from django.db import migrations, models


class Migration(migrations.Migration):
    """Faqat holat (managed=False): `form_rows.level` ni estat-core alembic c1e5a9d3f702 qo'shadi."""

    dependencies = [
        ('core', '0006_form_period_fk'),
    ]

    operations = [
        migrations.AddField(
            model_name='formrow',
            name='level',
            field=models.PositiveSmallIntegerField(
                default=0, help_text='0 - asosiy satr, 1 - "shu jumladan" ... (0-10)', verbose_name='Chekinish',
            ),
        ),
    ]
