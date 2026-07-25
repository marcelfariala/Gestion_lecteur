from django.apps import AppConfig


class ReunionsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'reunions'

    def ready(self):
        import reunions.admin  # noqa: F401
