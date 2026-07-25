from django.apps import AppConfig


class FormationsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'formations'

    def ready(self):
        import formations.admin  # noqa: F401
