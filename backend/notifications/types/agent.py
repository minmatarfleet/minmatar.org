"""Direct messages agents send through the Discord MCP (agent_access).

The agent writes the message; these types only frame it, so the delivery,
pacing, retries and preferences are the notification framework's. A pilot
can turn any of them off in their notification settings.
"""

from __future__ import annotations

from notifications.models import NotificationChannel
from notifications.registry import NotificationType, register

DIRECT_MESSAGE_KEY = "agent.direct_message"
SIGN_IN_KEY = "agent.sign_in"
RECRUITMENT_LEAD_KEY = "recruitment.lead"
PERMISSION_REQUEST_KEY = "agent.permission_request"
FEEDBACK_FORM_KEY = "agent.feedback_form"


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
        label="Recruitment leads for your corporation",
        description=(
            "Pilots the scout routes to your corp, with a reply to paste."
        ),
        channels=(NotificationChannel.DISCORD,),
        defaults={NotificationChannel.DISCORD: True},
        render=render_agent_message,
        ask_helpful=True,
    )
)

PERMISSION_REQUEST = register(
    NotificationType(
        key=PERMISSION_REQUEST_KEY,
        feature="agent",
        label="Questions from the alliance assistant",
        description=(
            "A yes or no question an officer asks you through the alliance's "
            "AI assistant, such as whether we may share something you made."
        ),
        channels=(NotificationChannel.DISCORD,),
        defaults={NotificationChannel.DISCORD: True},
        render=render_agent_message,
        ask_yes_no=True,
    )
)


def render_feedback_form(ctx: dict) -> dict:
    return {**render_agent_message(ctx), "form": ctx.get("form") or []}


FEEDBACK_FORM = register(
    NotificationType(
        key=FEEDBACK_FORM_KEY,
        feature="agent",
        label="Feedback forms from the alliance assistant",
        description=(
            "A few questions an officer asks you through the alliance's AI "
            "assistant, answered in a Discord form."
        ),
        channels=(NotificationChannel.DISCORD,),
        defaults={NotificationChannel.DISCORD: True},
        render=render_feedback_form,
        ask_form=True,
    )
)


def render_sign_in(ctx: dict) -> dict:
    client = ctx.get("client") or "An AI assistant"
    kind = "with admin tools " if ctx.get("admin") else ""
    message = (
        f"{client} was connected to your Minmatar Fleet account {kind}"
        f"from {ctx.get('ip') or 'an unknown address'} at "
        f"{ctx.get('when') or 'just now'}.\n"
        "Not you? Ask the Technology Team to revoke it straight away."
    )
    return {
        "title": "AI assistant connected",
        "body": message,
        "url": "",
        "discord_message": message,
    }


SIGN_IN = register(
    NotificationType(
        key=SIGN_IN_KEY,
        feature="agent",
        label="An AI assistant was connected to your account",
        description=(
            "Sent every time an AI assistant signs in as you, so a sign-in "
            "you didn't start is seen at once."
        ),
        channels=(NotificationChannel.DISCORD,),
        defaults={NotificationChannel.DISCORD: True},
        render=render_sign_in,
    )
)
