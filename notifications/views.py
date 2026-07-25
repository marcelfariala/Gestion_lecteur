from django.shortcuts import render
from django.contrib.auth.decorators import login_required

from comptes.permissions import est_compte_candidat
from .models import Notification


@login_required
def liste_notifications(request):
    notifications = Notification.objects.filter(utilisateur=request.user)
    notifications.filter(lu=False).update(lu=True)
    notifications = notifications.order_by("-date_notification")
    if est_compte_candidat(request.user):
        return render(request, "notifications/candidat_liste.html", {
            "notifications": notifications,
            "candidat": request.user.candidature,
        })
    return render(request, "notifications/liste.html", {"notifications": notifications})
