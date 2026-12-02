import unicodedata

from django.db import migrations, models


def normaliser(numero):
    texte = unicodedata.normalize("NFKD", str(numero or ""))
    return "".join(caractere for caractere in texte.upper() if caractere.isalnum())


def initialiser_numeros(apps, schema_editor):
    InscriptionLecteur = apps.get_model("lecteurs", "InscriptionLecteur")
    numeros_reserves = set()
    for inscription in InscriptionLecteur.objects.order_by("pk"):
        numero = normaliser(inscription.numero_bapteme)
        if not numero or numero in numeros_reserves:
            numero = None
        else:
            numeros_reserves.add(numero)
        InscriptionLecteur.objects.filter(pk=inscription.pk).update(
            numero_bapteme_normalise=numero,
        )


class Migration(migrations.Migration):

    dependencies = [
        ("candidats", "0005_securiser_carte_bapteme"),
        ("lecteurs", "0005_alter_inscriptionlecteur_statut"),
    ]

    operations = [
        migrations.AddField(
            model_name="inscriptionlecteur",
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
            model_name="inscriptionlecteur",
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
            model_name="inscriptionlecteur",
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
