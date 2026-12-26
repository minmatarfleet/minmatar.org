from django.apps import AppConfig


class FleetsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "fleets"

    def ready(self):
        import fleets.signals  # pylint: disable=unused-import, import-outside-toplevel

        # pylint: disable=import-outside-toplevel
        from discord.forwarding.registry import register_board
        from fleets.helpers.channel_board import (
            schedule_payload,
            schedule_standing,
        )

        register_board("fleet_schedule", schedule_payload, schedule_standing)
