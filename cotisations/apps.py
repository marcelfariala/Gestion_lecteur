from django.apps import AppConfig


class CotisationsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'cotisations'

    def ready(self):
        import cotisations.admin  # noqa: F401
        import cotisations.signals  # noqa: F401
