"""
URL configuration for Gestion_lecteurs project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.conf import settings
from django.conf.urls.static import static
from django.urls import path, include

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('comptes.urls')),
    path('candidats/', include('candidats.urls')),
    path('formations/', include('formations.urls')),
    path('evaluations/', include('evaluation.urls')),
    path('lecteurs/', include('lecteurs.urls')),
    path('reunions/', include('reunions.urls')),
    path('messes/', include('messes.urls')),
    path('cotisations/', include('cotisations.urls')),
    path('notifications/', include('notifications.urls')),
    path('messagerie/', include('messagerie.urls')),
    path('discipline/', include('discipline.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
