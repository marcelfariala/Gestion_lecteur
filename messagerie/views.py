"""Vues de la messagerie privée entre lecteurs et Commission."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Prefetch, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .forms import NouveauMessageForm, RepondreMessageForm
from .models import Conversation, Message
from .services import est_membre_commission, peut_utiliser_messagerie


def _verifier_acces(utilisateur):
    """Refuse la messagerie aux comptes qui ne sont ni lecteur ni Commission."""
    if not peut_utiliser_messagerie(utilisateur):
        raise PermissionDenied("Votre compte n’a pas accès à la messagerie.")


def _conversations_de(utilisateur):
    """Limite strictement les conversations à leurs deux participants."""
    messages_recents = Message.objects.select_related("expediteur").order_by(
        "-envoye_le"
    )
    return (
        Conversation.objects.filter(
            Q(lecteur=utilisateur) | Q(membre_commission=utilisateur)
        )
        .select_related("lecteur", "membre_commission")
        .annotate(
            nombre_non_lus=Count(
                "messages",
                filter=Q(messages__lu=False)
                & ~Q(messages__expediteur=utilisateur),
            )
        )
        .prefetch_related(
            Prefetch("messages", queryset=messages_recents, to_attr="messages_recents")
        )
    )


def _preparer_conversation(conversation, utilisateur):
    conversation.interlocuteur = (
        conversation.membre_commission
        if conversation.lecteur_id == utilisateur.pk
        else conversation.lecteur
    )
    conversation.dernier_message = (
        conversation.messages_recents[0] if conversation.messages_recents else None
    )
    return conversation


@login_required
def liste_conversations(request):
    _verifier_acces(request.user)
    conversations = [
        _preparer_conversation(conversation, request.user)
        for conversation in _conversations_de(request.user)
    ]
    return render(
        request,
        "messagerie/liste_conversations.html",
        {
            "conversations": conversations,
            "total_non_lus": sum(
                conversation.nombre_non_lus for conversation in conversations
            ),
        },
    )


@login_required
def nouvelle_conversation(request):
    _verifier_acces(request.user)
    form = NouveauMessageForm(request.user, request.POST or None)

    if request.method == "POST" and form.is_valid():
        destinataire = form.destinataire()
        if est_membre_commission(request.user):
            lecteur = destinataire
            membre_commission = request.user
        else:
            lecteur = request.user
            membre_commission = destinataire

        with transaction.atomic():
            conversation = Conversation(
                lecteur=lecteur,
                membre_commission=membre_commission,
                sujet=form.cleaned_data["sujet"],
            )
            conversation.full_clean()
            conversation.save()
            premier_message = Message(
                conversation=conversation,
                expediteur=request.user,
                contenu=form.cleaned_data["contenu"],
            )
            premier_message.full_clean()
            premier_message.save()

        messages.success(request, "Votre message a été envoyé.")
        return redirect("detail_conversation", conversation_id=conversation.pk)

    return render(
        request,
        "messagerie/nouvelle_conversation.html",
        {
            "form": form,
            "destinataires": (
                form.fields[
                    "membre_commission"
                    if form.choix_destinataire == "commission"
                    else "lecteur"
                ].queryset
                if form.choix_destinataire else []
            ),
        },
    )


@login_required
def detail_conversation(request, conversation_id):
    _verifier_acces(request.user)
    conversation = get_object_or_404(
        _conversations_de(request.user),
        pk=conversation_id,
    )
    _preparer_conversation(conversation, request.user)

    maintenant = timezone.now()
    conversation.messages.filter(lu=False).exclude(
        expediteur=request.user
    ).update(lu=True, lu_le=maintenant)

    form = RepondreMessageForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            reponse = Message(
                conversation=conversation,
                expediteur=request.user,
                contenu=form.cleaned_data["contenu"],
            )
            reponse.full_clean()
            reponse.save()
            conversation.save(update_fields=["modifie_le"])

        messages.success(request, "Votre réponse a été envoyée.")
        return redirect("detail_conversation", conversation_id=conversation.pk)

    messages_conversation = conversation.messages.select_related(
        "expediteur"
    ).order_by("envoye_le")
    return render(
        request,
        "messagerie/detail_conversation.html",
        {
            "conversation": conversation,
            "messages_conversation": messages_conversation,
            "form": form,
        },
    )
