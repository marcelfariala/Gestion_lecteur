from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("reunions", "0001_initial"),
    ]

    operations = [
        migrations.AddConstraint(
            model_name="presence",
            constraint=models.UniqueConstraint(
                fields=("reunion", "lecteur"),
                name="unique_presence_par_reunion",
            ),
        ),
    ]
