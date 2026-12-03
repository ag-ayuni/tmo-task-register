from django.apps import AppConfig


class IntegrationsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.integrations"
    verbose_name = "API access"

    def ready(self):
        from . import schema  # noqa: F401  (registers the Bearer token in the API description)
