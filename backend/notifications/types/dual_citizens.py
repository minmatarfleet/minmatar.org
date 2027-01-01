"""Dual citizen DMs, sent from ``dual_citizens.notices``."""

from __future__ import annotations

from notifications.discord_format import escape_markdown
from notifications.models import NotificationChannel
from notifications.registry import NotificationType, register

FLAGGED_KEY = "dual_citizens.flagged"
NOT_ONE_KEY = "dual_citizens.not_one"


def render_flagged(ctx: dict) -> dict:
    title = "Link your dual citizen character"
    body = (
        "Log in with the character you fly in your other group. Public "
        "scopes only. Your main here stays the same."
    )
    if ctx.get("linked"):
        linked = escape_markdown(ctx["linked"])
        title = f"{linked} is now your dual citizen character"
        body = (
            "It's the character you fly in your other group. Your main here "
            "stays the same. If it's another character, change it on your "
            "account page. If you aren't a dual citizen, tell your CEO."
        )
    url = ctx.get("url") or ""
    return {
        "title": title,
        "body": body,
        "url": url,
        "discord_message": body,
        "discord_link": {"label": "Open my account", "url": url},
    }


def render_not_one(ctx: dict) -> dict:
    pilot = escape_markdown(ctx.get("pilot") or "A pilot")
    url = ctx.get("url") or ""
    # Every line quoted, so the answer can't pass as the bot's own text.
    quoted = "\n".join(
        f"> {escape_markdown(line)}".rstrip()
        for line in (ctx.get("answer") or "").splitlines()
    )
    body = "If they're right, open them and press Not a dual citizen."
    return {
        "title": f"{pilot} says they aren't a dual citizen",
        "body": body,
        "url": url,
        "discord_message": f"{quoted}\n{body}".strip(),
        "discord_link": {"label": "Open", "url": url},
    }


FLAGGED = register(
    NotificationType(
        key=FLAGGED_KEY,
        feature="community",
        label="Link your dual citizen character",
        description=(
            "When we link the character you fly in your other group, or your "
            "account asks for it."
        ),
        channels=(NotificationChannel.DISCORD,),
        defaults={NotificationChannel.DISCORD: True},
        render=render_flagged,
        supports_topic_subscription=False,
    )
)

NOT_ONE = register(
    NotificationType(
        key=NOT_ONE_KEY,
        feature="corporations",
        label="A pilot says they aren’t a dual citizen",
        description="When a pilot in your corporation answers their flag.",
        channels=(NotificationChannel.DISCORD,),
        defaults={NotificationChannel.DISCORD: True},
        render=render_not_one,
        supports_topic_subscription=False,
    )
)
