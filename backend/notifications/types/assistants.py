"""Changes a pilot asked for through an assistant, waiting and answered."""

from __future__ import annotations

from notifications.discord_buttons import link_button_components
from notifications.models import NotificationChannel
from notifications.registry import NotificationType, register

ASSISTANT_REQUEST_WAITS = "assistants.request_waits"
ASSISTANT_REQUEST_ANSWERED = "assistants.request_answered"
ASSISTANT_ACTION_STOPPED = "assistants.action_stopped"
# How many left-out changes a message names.
NAMED = 5


def _payload(title: str, body: str, url: str, button: str) -> dict:
    return {
        "title": title,
        "body": body,
        "url": url,
        "discord_message": body,
        "discord_components": link_button_components(button, url),
    }


def render_request_waits(ctx: dict) -> dict:
    body = (
        f"{ctx['asker']} asks for {ctx['count']} to {ctx['area']} "
        f"with {ctx['assistant']}: {ctx['first']}"
        f"{'' if ctx['count'].startswith('1 ') else ' and more'}."
    )
    return _payload(
        f"{ctx['area']}: changes to approve", body, ctx["url"], "Review"
    )


def render_request_answered(ctx: dict) -> dict:
    area, by, left_out = ctx["area"], ctx["by"], ctx["left_out"]
    if ctx["state"] == "expired":
        body = f"Nobody answered your {area} changes in 7 days. Ask again."
    elif ctx["state"] == "turned_down":
        body = f"{by} turned down your {area} changes."
    elif left_out:
        names = ", ".join(left_out[:NAMED])
        more = len(left_out) - NAMED
        body = (
            f"{by} approved your {area} changes, but left out {names}"
            f"{f' and {more} more' if more > 0 else ''}."
        )
    else:
        body = f"{by} approved your {area} changes."
    return _payload(f"Your {area} changes", body, ctx["url"], "See them")


def render_action_stopped(ctx: dict) -> dict:
    body = (
        f"{ctx['count']} changes assistants made were undone in a day, so "
        f"this needs approval from now on: {ctx['action']}."
    )
    return _payload(
        "An assistant action was stopped", body, ctx["url"], "See the switches"
    )


def _type(key, label, description, render) -> NotificationType:
    return register(
        NotificationType(
            key=key,
            feature="tasks",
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
            render=render,
        )
    )


_type(
    ASSISTANT_REQUEST_WAITS,
    "When changes wait for me to approve",
    "Tell me when a pilot asks an assistant for changes I decide on.",
    render_request_waits,
)
_type(
    ASSISTANT_REQUEST_ANSWERED,
    "When my assistant's changes are answered",
    "Tell me when changes I asked an assistant for are approved, turned "
    "down or expire.",
    render_request_answered,
)
_type(
    ASSISTANT_ACTION_STOPPED,
    "When an assistant action is stopped",
    "Tell superusers when changes assistants made keep being undone, and the "
    "action was set to need approval.",
    render_action_stopped,
)
