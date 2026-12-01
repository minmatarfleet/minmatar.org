"""Direct messages agents send through the Discord MCP (agent_access).

The agent writes the message; these types only frame it, so the delivery,
pacing, retries and preferences are the notification framework's. A pilot
can turn either off in their notification settings.
"""

from __future__ import annotations

from notifications.models import NotificationChannel
from notifications.registry import NotificationType, register

DIRECT_MESSAGE_KEY = "agent.direct_message"
RECRUITMENT_LEAD_KEY = "recruitment.lead"


def render_agent_message(ctx: dict) -> dict:
    content = (ctx.get("content") or "").strip()
    footer = (ctx.get("footer") or "").strip()
    message = f"{content}\n\n-# {footer}" if footer else content
    title = (ctx.get("title") or "").strip()
    return {
        "title": title,
        "body": title or content[:200],
        "url": ctx.get("url") or "",
        "discord_message": message,
        # Which agent key sent it: the key's daily DM limit counts these.
        "agent_key_id": ctx.get("agent_key_id"),
    }


DIRECT_MESSAGE = register(
    NotificationType(
        key=DIRECT_MESSAGE_KEY,
        feature="agent",
        label="Messages from the alliance assistant",
        description=(
            "A direct message an officer sends you through the alliance's AI "
            "assistant."
        ),
        channels=(NotificationChannel.DISCORD,),
        defaults={NotificationChannel.DISCORD: True},
        render=render_agent_message,
    )
)

RECRUITMENT_LEAD = register(
    NotificationType(
        key=RECRUITMENT_LEAD_KEY,
        feature="recruitment",
        label="Recruitment leads for my corporation",
        description=(
            "A pilot looking for a corporation that the recruitment scout "
            "routed to yours, with a reply you can paste."
        ),
        channels=(NotificationChannel.DISCORD,),
        defaults={NotificationChannel.DISCORD: True},
        render=render_agent_message,
        ask_helpful=True,
    )
)
