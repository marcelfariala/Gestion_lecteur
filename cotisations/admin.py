from django.contrib import admin
from .models import Cotisation, Depense, HistoriqueFinancier, Recette

admin.site.register(Cotisation)
admin.site.register(Recette)
admin.site.register(Depense)
admin.site.register(HistoriqueFinancier)
