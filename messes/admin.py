from django.contrib import admin
from .models import Affectation, Messe, RappelAffectation

admin.site.register(Messe)
admin.site.register(Affectation)
admin.site.register(RappelAffectation)
