from django.db import migrations


def retirer_roles_lecteur_prematures(apps, schema_editor):
    Candidat = apps.get_model("candidats", "Candidat")
    InscriptionLecteur = apps.get_model("lecteurs", "InscriptionLecteur")
    Lecteur = apps.get_model("lecteurs", "Lecteur")
    Role = apps.get_model("comptes", "Role")
    Utilisateur = apps.get_model("comptes", "Utilisateur")

    role_lecteur = Role.objects.filter(nom_role="Lecteur").first()
    if role_lecteur is None:
        return

    vrais_lecteurs = Lecteur.objects.exclude(
        utilisateur_id__isnull=True,
    ).values_list("utilisateur_id", flat=True)
    candidats_non_admis = Candidat.objects.filter(
        utilisateur_id__isnull=False,
        lecteur__isnull=True,
    ).values_list("utilisateur_id", flat=True)
    inscriptions_non_validees = InscriptionLecteur.objects.exclude(
        statut="VALIDEE",
    ).values_list("utilisateur_id", flat=True)

    comptes_a_corriger = set(candidats_non_admis).union(
        inscriptions_non_validees,
    )
    Utilisateur.objects.filter(
        pk__in=comptes_a_corriger,
        role_id=role_lecteur.pk,
    ).exclude(pk__in=vrais_lecteurs).update(role=None)


class Migration(migrations.Migration):

    dependencies = [
        ("comptes", "0010_utilisateur_fonction_alter_utilisateur_role"),
        ("candidats", "0006_alter_candidat_statut"),
        ("lecteurs", "0006_securiser_carte_bapteme"),
    ]

    operations = [
        migrations.RunPython(
            retirer_roles_lecteur_prematures,
            migrations.RunPython.noop,
        ),
    ]
