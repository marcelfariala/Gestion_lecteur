from django.contrib import admin

from .models import EvenementSanction, ReglementInterieur, Sanction


@admin.register(ReglementInterieur)
class ReglementInterieurAdmin(admin.ModelAdmin):
    list_display = ("titre", "version", "statut", "cree_par", "date_publication")
    list_filter = ("statut",)
    search_fields = ("titre", "contenu")
    readonly_fields = ("created_at", "updated_at")


class EvenementSanctionInline(admin.TabularInline):
    model = EvenementSanction
    extra = 0
    readonly_fields = ("action", "acteur", "commentaire", "date_evenement")
    can_delete = False


@admin.register(Sanction)
class SanctionAdmin(admin.ModelAdmin):
    list_display = (
        "lecteur",
        "type_sanction",
        "statut",
        "date_decision",
        "decidee_par",
        "validee_par",
    )
    list_filter = ("type_sanction", "statut")
    search_fields = (
        "lecteur__numero_lecteur",
        "lecteur__candidat__nom",
        "lecteur__candidat__post_nom",
        "lecteur__candidat__prenom",
        "motif",
    )
    readonly_fields = ("created_at", "updated_at")
    inlines = (EvenementSanctionInline,)
