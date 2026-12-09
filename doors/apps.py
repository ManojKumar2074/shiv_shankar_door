from django.apps import AppConfig


class DoorsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'doors'

    def ready(self):
        from . import signals  # noqa: F401  (registers file-cleanup handlers)
