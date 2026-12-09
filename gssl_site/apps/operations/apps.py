from django.apps import AppConfig


class OperationsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.operations"
    verbose_name = "Operations"

    def ready(self):
        # A sale moves its product's stock: see stock.py.
        from . import stock  # noqa: F401
        # And a deploy says so when uploads have nowhere to land.
        from . import checks  # noqa: F401
