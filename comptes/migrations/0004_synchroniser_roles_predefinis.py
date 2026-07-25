from django.db import migrations


ROLES_PREDEFINIS = (
    "Administrateur Principal",
    "Président",
    "Vice-président",
    "Secrétaire",
    "Trésorier",
    "Responsable Formation",
    "Responsable Discipline",
    "Responsable Cotisation",
    "Responsable Réunion",
    "Responsable Messe",
    "Lecteur",
)

RENOMMAGES = {
    "Responsable de formation": "Responsable Formation",
    "Responsable de discipline": "Responsable Discipline",
    "formateur": "Responsable Formation",
}


def synchroniser_roles(apps, schema_editor):
    role_model = apps.get_model("comptes", "Role")
    utilisateur_model = apps.get_model("comptes", "Utilisateur")

    for nom_role in ROLES_PREDEFINIS:
        role_model.objects.get_or_create(nom_role=nom_role)

    for ancien_nom, nouveau_nom in RENOMMAGES.items():
        ancien_role = role_model.objects.filter(nom_role=ancien_nom).first()
        if ancien_role is None:
            continue

        nouveau_role = role_model.objects.get(nom_role=nouveau_nom)
        utilisateur_model.objects.filter(role_id=ancien_role.pk).update(
            role_id=nouveau_role.pk
        )
        ancien_role.delete()


class Migration(migrations.Migration):

    dependencies = [
        ("comptes", "0003_roles_predefinis"),
    ]

    operations = [
        migrations.RunPython(synchroniser_roles, migrations.RunPython.noop),
    ]
