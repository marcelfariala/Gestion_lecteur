from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Utilisateur, Role


class UtilisateurAdmin(UserAdmin):
    list_display = ('username', 'email', 'first_name', 'last_name', 'is_staff', 'is_active')
    search_fields = ('username', 'email', 'first_name', 'last_name')
    ordering = ('username',)


class RoleAdmin(admin.ModelAdmin):
    list_display = ('nom_role',)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.register(Utilisateur, UtilisateurAdmin)
admin.site.register(Role, RoleAdmin)


