from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('ai_calling', '0002_conversation_models'),
    ]

    operations = [
        migrations.AddField(
            model_name='calllog',
            name='follow_up_status',
            field=models.CharField(blank=True, max_length=64),
        ),
        migrations.AddField(
            model_name='calllog',
            name='whatsapp_failure_reason',
            field=models.CharField(blank=True, max_length=255),
        ),
    ]
