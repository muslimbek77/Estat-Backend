import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    """Faqat holat (managed=False): estat-core alembic e7b2c5f9a841 `form_rules` va form_versions maydonlarini yaratadi."""

    dependencies = [
        ('core', '0008_report_section_version_row_uid'),
    ]

    operations = [
        migrations.AddField(
            model_name='formversion',
            name='rules_status',
            field=models.CharField(
                choices=[('none', "O'girilmagan"), ('partial', 'Qisman'), ('complete', "To'liq")], default='none',
                help_text="Eski logika fayllaridan qancha qoida o'girilgan. none/partial bo'lsa frontend ogohlantiradi",
                max_length=16, verbose_name='Qoidalar holati',
            ),
        ),
        migrations.AddField(
            model_name='formversion',
            name='rule_sources',
            field=models.JSONField(blank=True, default=dict, verbose_name='Qoidalar manbalari'),
        ),
        migrations.CreateModel(
            name='FormRule',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False)),
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='Yaratilgan')),
                ('updated_at', models.DateTimeField(auto_now=True, verbose_name='Yangilangan')),
                ('order', models.IntegerField(default=0, verbose_name='Tartib')),
                ('no', models.CharField(blank=True, max_length=32, null=True, verbose_name='Raqami')),
                ('kind', models.CharField(max_length=16, verbose_name='Turi')),
                ('severity', models.CharField(default='error', max_length=8, verbose_name='Darajasi')),
                ('needs_comment', models.BooleanField(default=False, verbose_name='Izoh majburiy')),
                ('spec', models.JSONField(verbose_name='Spec (EL)')),
                ('is_active', models.BooleanField(default=True, verbose_name='Faol')),
                ('note', models.TextField(blank=True, null=True, verbose_name='Izoh')),
                ('form_version', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='rules',
                                                   to='core.formversion', verbose_name='Forma versiyasi')),
                ('section', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE,
                                              related_name='rules', to='core.formsection', verbose_name="Bo'lim")),
            ],
            options={
                'verbose_name': 'Forma qoidasi',
                'verbose_name_plural': 'Forma qoidalari',
                'db_table': 'form_rules',
                'ordering': ('form_version_id', 'order'),
                'managed': False,
            },
        ),
    ]
