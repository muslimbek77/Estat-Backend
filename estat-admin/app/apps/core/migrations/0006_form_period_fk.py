from django.db import migrations


class Migration(migrations.Migration):
    """
    Faqat holat (managed=False): estat-core alembic f3a7d2c8b915 `forms.period_type` ni `period_id`
    (FK periods) bilan almashtiradi. FK maydonlar managed=False modellar holatiga yozilmagan (0001),
    shuning uchun bu yerda faqat period_type olib tashlanadi.
    """

    dependencies = [
        ('core', '0005_notification_report_only'),
    ]

    operations = [
        migrations.RemoveField(
            model_name='form',
            name='period_type',
        ),
    ]
