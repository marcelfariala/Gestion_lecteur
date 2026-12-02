import unicodedata

from django.db import migrations, models


def normaliser(numero):
    texte = unicodedata.normalize("NFKD", str(numero or ""))
    return "".join(caractere for caractere in texte.upper() if caractere.isalnum())


def initialiser_numeros(apps, schema_editor):
    Candidat = apps.get_model("candidats", "Candidat")
    numeros_reserves = set()
    for candidat in Candidat.objects.order_by("pk"):
        numero = normaliser(candidat.numero_bapteme)
        # Un doublon historique reste explicitement non validé jusqu'à correction.
        if not numero or numero in numeros_reserves:
            numero = None
        else:
            numeros_reserves.add(numero)
        Candidat.objects.filter(pk=candidat.pk).update(
            numero_bapteme_normalise=numero,
        )


class Migration(migrations.Migration):

    dependencies = [
        ("candidats", "0004_candidat_utilisateur"),
    ]

    operations = [
        migrations.AddField(
            model_name="candidat",
            name="empreinte_carte_bapteme",
            field=models.CharField(
                blank=True,
                editable=False,
                max_length=64,
                null=True,
                unique=True,
            ),
        ),
        migrations.AddField(
            model_name="candidat",
            name="numero_bapteme_normalise",
            field=models.CharField(
                blank=True,
                editable=False,
                max_length=50,
                null=True,
            ),
        ),
        migrations.RunPython(
            initialiser_numeros,
            migrations.RunPython.noop,
        ),
        migrations.AlterField(
            model_name="candidat",
            name="numero_bapteme_normalise",
            field=models.CharField(
                blank=True,
                editable=False,
                max_length=50,
                null=True,
                unique=True,
            ),
        ),
    ]
