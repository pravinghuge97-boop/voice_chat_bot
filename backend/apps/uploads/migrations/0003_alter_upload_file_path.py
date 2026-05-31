from django.db import migrations, models
import apps.uploads.models


class Migration(migrations.Migration):

    dependencies = [
        ('uploads', '0002_uploadeddocument_uploaded_by_name'),
    ]

    operations = [
        migrations.AlterField(
            model_name='uploadeddocument',
            name='file',
            field=models.FileField(upload_to=apps.uploads.models.upload_path),
        ),
    ]
