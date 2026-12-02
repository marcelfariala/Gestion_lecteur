from django.urls import path

from . import views


urlpatterns = [
    path("", views.liste_conversations, name="liste_conversations"),
    path(
        "nouvelle/",
        views.nouvelle_conversation,
        name="nouvelle_conversation",
    ),
    path(
        "<int:conversation_id>/",
        views.detail_conversation,
        name="detail_conversation",
    ),
]
