from django.apps import AppConfig


class MessesConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'messes'

    def ready(self):
        import messes.admin  # noqa: F401
        import messes.signals  # noqa: F401
