from django.db import migrations


def initialiser_roles(apps, schema_editor):
    role_model = apps.get_model("comptes", "Role")
    roles = [
        "Président",
        "Vice-président",
        "Secrétaire",
        "Trésorier",
        "Responsable de formation",
        "Responsable de discipline",
        "Lecteur",
    ]
    for nom_role in roles:
        role_model.objects.get_or_create(nom_role=nom_role)


class Migration(migrations.Migration):
    dependencies = [("comptes", "0001_initial")]
    operations = [migrations.RunPython(initialiser_roles, migrations.RunPython.noop)]
