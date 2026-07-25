from .models import Lecteur


def generer_numero_lecteur():
    """Retourne le premier numéro automatique encore disponible."""
    numero = 1
    while Lecteur.objects.filter(numero_lecteur=f"LECT-{numero:04d}").exists():
        numero += 1
    return f"LECT-{numero:04d}"
