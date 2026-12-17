from django.apps import AppConfig


class AgentAccessConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "agent_access"
    verbose_name = "Agent access"

    def ready(self):
        # pylint: disable=import-outside-toplevel
        from django.contrib.auth.signals import user_logged_in

        from .oauth import note_login

        user_logged_in.connect(
            note_login, dispatch_uid="agent_access_note_login"
        )
