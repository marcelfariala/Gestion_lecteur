from django.contrib import admin

from .models import Conversation, Message


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = ("sujet", "lecteur", "membre_commission", "modifie_le")
    search_fields = ("sujet", "lecteur__username", "membre_commission__username")
    list_select_related = ("lecteur", "membre_commission")


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ("conversation", "expediteur", "envoye_le", "lu")
    search_fields = ("contenu", "expediteur__username", "conversation__sujet")
    list_select_related = ("conversation", "expediteur")
