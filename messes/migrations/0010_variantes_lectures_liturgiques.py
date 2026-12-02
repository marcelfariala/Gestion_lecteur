from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("messes", "0009_rappelaffectation"),
    ]

    operations = [
        migrations.AddField(
            model_name="celebrationliturgique",
            name="source_url",
            field=models.URLField(
                blank=True,
                max_length=500,
                verbose_name="lien vers le texte officiel",
            ),
        ),
        migrations.AddField(
            model_name="lectureliturgique",
            name="titre",
            field=models.CharField(blank=True, max_length=300),
        ),
        migrations.AddField(
            model_name="lectureliturgique",
            name="variante",
            field=models.CharField(
                choices=[
                    ("STANDARD", "Standard"),
                    ("LONGUE", "Forme longue"),
                    ("BREVE", "Forme brève"),
                ],
                default="STANDARD",
                max_length=10,
            ),
        ),
        migrations.RemoveConstraint(
            model_name="lectureliturgique",
            name="unique_type_lecture_par_celebration",
        ),
        migrations.AddConstraint(
            model_name="lectureliturgique",
            constraint=models.UniqueConstraint(
                fields=("celebration", "type_lecture", "variante"),
                name="unique_variante_lecture_par_celebration",
            ),
        ),
    ]
