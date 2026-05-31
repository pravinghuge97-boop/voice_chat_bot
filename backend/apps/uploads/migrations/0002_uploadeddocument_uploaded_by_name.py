from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('uploads', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='uploadeddocument',
            name='uploaded_by_name',
            field=models.CharField(blank=True, max_length=255),
        ),
    ]
