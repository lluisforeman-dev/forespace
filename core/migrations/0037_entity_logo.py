"""Entity logo — downloaded bytes stored on the entity (never hotlinked)."""
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('core', '0036_classification_activity_status'),
    ]

    operations = [
        migrations.AddField(
            model_name='entity',
            name='logo',
            field=models.BinaryField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='entity',
            name='logo_content_type',
            field=models.CharField(blank=True, max_length=50, null=True),
        ),
        migrations.AddField(
            model_name='entity',
            name='logo_source',
            field=models.CharField(blank=True, max_length=20, null=True),
        ),
    ]
