"""Discord notification type definitions and renderers."""

from __future__ import annotations

from notifications.models import NotificationChannel
from notifications.registry import NotificationType, register

CHANNEL_EXPOSURE_KEY = "discord.channel_exposure"

_MAX_PEOPLE = 15
_REASONS = {
    "not_linked": "Discord not linked on the site",
    "not_alliance": "not an alliance member",
}


def _lines(people: list) -> list[str]:
    lines = []
    for person in people[:_MAX_PEOPLE]:
        name = person.get("username")
        reason = _REASONS.get(person.get("reason"), "flagged")
        lines.append(f"- @{name}: {reason}")
    if len(people) > _MAX_PEOPLE:
        lines.append(f"And {len(people) - _MAX_PEOPLE} more.")
    return lines


def render_channel_exposure(ctx: dict) -> dict:
    """People who can read a channel that receives alliance fleets."""
    people = ctx.get("people") or []
    resolved = ctx.get("resolved") or []
    channel, server = ctx.get("channel"), ctx.get("server")
    where = f"#{channel} on {server}"
    title = (
        f"{len(people)} shouldn’t see {where}"
        if people
        else f"Resolved: {where}"
    )
    message = _lines(people)
    if resolved:
        message += ["", "No longer a problem:"] + _lines(resolved)
    return {
        "title": title,
        "body": f"{where} receives alliance fleets. Nobody was removed.",
        "url": "",
        "discord_message": "\n".join(message).strip(),
    }


CHANNEL_EXPOSURE = register(
    NotificationType(
        key=CHANNEL_EXPOSURE_KEY,
        feature="corporations",
        label="People who can read alliance fleet channels",
        description=(
            "When someone outside the alliance can read a corporation "
            "channel that receives alliance fleets (superusers)."
        ),
        channels=(
            NotificationChannel.DISCORD,
            NotificationChannel.WEB,
        ),
        defaults={
            NotificationChannel.DISCORD: True,
            NotificationChannel.WEB: True,
        },
        render=render_channel_exposure,
        supports_topic_subscription=False,
    )
)
