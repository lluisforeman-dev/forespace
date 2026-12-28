from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0034_remove_stub_lifecycle'),
    ]

    operations = [
        migrations.AddField(
            model_name='llmcall',
            name='prompt_preview',
            field=models.CharField(blank=True, max_length=400),
        ),
        migrations.AddField(
            model_name='llmcall',
            name='prompt_text',
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name='llmcall',
            name='response_text',
            field=models.TextField(blank=True),
        ),
    ]
