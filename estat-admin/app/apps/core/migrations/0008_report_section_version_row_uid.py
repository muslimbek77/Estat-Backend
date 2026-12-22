import uuid

from django.db import migrations, models


class Migration(migrations.Migration):
    """
    Faqat holat (managed=False): estat-core alembic d2f6b8a4c913 `report_sections.version`,
    `report_rows.row_uid` ni qo'shadi; `ReportAction.WITHDRAWN` choices'ga qo'shildi.
    """

    dependencies = [
        ('core', '0007_form_row_level'),
    ]

    operations = [
        migrations.AddField(
            model_name='reportsection',
            name='version',
            field=models.IntegerField(default=0, help_text="Har saqlashda +1 (API'da ETag)", verbose_name='Versiya'),
        ),
        migrations.AddField(
            model_name='reportrow',
            name='row_uid',
            field=models.UUIDField(default=uuid.uuid4, editable=False, verbose_name='Satr UUID'),
        ),
    ]
