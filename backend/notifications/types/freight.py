"""Ship hauling notification types (the Freight page's Ships tab).

The texts are written where the thing happens (``freight.ships.messages``)
and passed as ``title``, ``body``, ``url`` and ``button``.
"""

from __future__ import annotations

from notifications.discord_buttons import link_button_components
from notifications.models import NotificationChannel
from notifications.registry import NotificationType, register


def render_ship_haul(ctx: dict) -> dict:
    return {
        "title": ctx["title"],
        "body": ctx["body"].replace("**", ""),
        "url": ctx["url"],
        "discord_message": ctx["body"],
        "discord_components": link_button_components(
            ctx["button"], ctx["url"]
        ),
    }


def _type(key: str, label: str, description: str) -> NotificationType:
    return register(
        NotificationType(
            key=key,
            feature="freight",
            label=label,
            description=description,
            channels=(
                NotificationChannel.WEB,
                NotificationChannel.DISCORD,
            ),
            defaults={
                NotificationChannel.WEB: True,
                NotificationChannel.DISCORD: True,
            },
            render=render_ship_haul,
        )
    )


SHIPS_MOVING = _type(
    "freight.ships.moving",
    "When my ships move",
    "Tell me when my ships arrive, when a run changes and when a hauler or "
    "room I waited for is there.",
)
SHIPS_RUN = _type(
    "freight.ships.run",
    "When pilots book my run",
    "Tell me when someone books my run, and when my offer is checked.",
)
SHIPS_WANTED = _type(
    "freight.ships.wanted",
    "When ships need a hauler",
    "Tell me when pilots wait for a capital on a route.",
)
SHIPS_CHECK = _type(
    "freight.ships.check",
    "Hauler offers to check",
    "Tell me when a new hauler offers to carry ships.",
)
