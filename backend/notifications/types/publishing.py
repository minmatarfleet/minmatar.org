"""Direct messages about member media (publishing/, docs/media/README.md).

Superusers hear about new submissions (batched) and a daily reminder while
anything waits; submitters hear when their submission fails the check, is
denied, or goes out.
"""

from __future__ import annotations

from notifications.models import NotificationChannel
from notifications.registry import NotificationType, register

QUEUE_KEY = "publishing.queue"
SUBMISSION_KEY = "publishing.submission"


def render_message(ctx: dict) -> dict:
    title = (ctx.get("title") or "").strip()
    message = (ctx.get("message") or "").strip()
    url = ctx.get("url") or ""
    discord = f"**{title}**\n{message}" if title else message
    if url:
        discord = f"{discord}\n{url}"
    return {
        "title": title,
        "body": message[:200] or title,
        "url": url,
        "discord_message": discord,
    }


QUEUE = register(
    NotificationType(
        key=QUEUE_KEY,
        feature="publishing",
        label="Media waiting for approval",
        description=(
            "Videos and screenshots waiting for a superuser's decision, or "
            "private on YouTube waiting to go public."
        ),
        channels=(NotificationChannel.DISCORD,),
        defaults={NotificationChannel.DISCORD: True},
        render=render_message,
    )
)

SUBMISSION = register(
    NotificationType(
        key=SUBMISSION_KEY,
        feature="publishing",
        label="Your media submissions",
        description=(
            "When a video or screenshot set you sent fails the check, is "
            "denied, or is posted."
        ),
        channels=(NotificationChannel.DISCORD,),
        defaults={NotificationChannel.DISCORD: True},
        render=render_message,
    )
)
