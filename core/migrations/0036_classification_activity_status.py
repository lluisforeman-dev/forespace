from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0035_llmcall_prompt_response'),
    ]

    operations = [
        migrations.AddField(
            model_name='classification',
            name='activity_status',
            field=models.CharField(blank=True, choices=[('active', 'Active'), ('planned', 'Planned'), ('discontinued', 'Discontinued')], max_length=20, null=True),
        ),
    ]
