from django.contrib import admin
from .models import InscriptionLecteur, Lecteur

admin.site.register(Lecteur)


@admin.register(InscriptionLecteur)
class InscriptionLecteurAdmin(admin.ModelAdmin):
    list_display = ("utilisateur", "statut", "lecteur", "date_inscription")
    list_filter = ("statut",)
    search_fields = (
        "utilisateur__username",
        "utilisateur__first_name",
        "utilisateur__last_name",
        "utilisateur__email",
    )
    readonly_fields = (
        "utilisateur",
        "lecteur",
        "statut",
        "date_inscription",
        "date_traitement",
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
