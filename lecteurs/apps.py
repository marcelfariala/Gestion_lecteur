from django.apps import AppConfig


class LecteursConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'lecteurs'

    def ready(self):
        import lecteurs.admin  # noqa: F401
