"""Community status notices: tell a pilot when an officer promotes them off
trial, puts them on leave, or takes them off leave.

Sent from ``alliance.helpers.status_notice``; alumni keep their own DM with
the CEO's write-up (``alliance.helpers.status_change.notify_alumni``).
"""

from __future__ import annotations

from notifications.models import NotificationChannel
from notifications.registry import NotificationType, register

STATUS_CHANGED_KEY = "community.status_changed"

PROMOTED = "promoted"
ON_LEAVE = "on_leave"
BACK_ACTIVE = "back_active"
BACK_ON_TRIAL = "back_on_trial"


def _message(ctx: dict) -> tuple[str, str]:
    ticker = ctx.get("ticker") or "your corporation"
    kind = ctx.get("kind")
    if kind == PROMOTED:
        return (
            "You're a full member",
            f"Your {ticker} trial is over: you're now a full member of "
            "Minmatar Fleet. See you in fleet. o7",
        )
    if kind == ON_LEAVE:
        ceo = ctx.get("ceo") or "your CEO"
        body = (
            f"You're on leave in {ticker}, so alliance pings are paused. "
            f"When you're ready to fly again, message {ceo}."
        )
        if ctx.get("from_trial"):
            body += " Your trial is paused until you're back."
        return "You're on leave", body
    if kind == BACK_ON_TRIAL:
        return (
            "Welcome back",
            f"You're off leave in {ticker}. Your trial picks up where it "
            "left off.",
        )
    return (
        "Welcome back",
        f"You're off leave in {ticker} and alliance pings are back on. "
        "See you in fleet.",
    )


def render_status_changed(ctx: dict) -> dict:
    title, body = _message(ctx)
    return {
        "title": title,
        "body": body,
        "url": ctx.get("url") or "",
        "discord_message": body,
    }


STATUS_CHANGED = register(
    NotificationType(
        key=STATUS_CHANGED_KEY,
        feature="community",
        label="Your community status changed",
        description=(
            "When an officer promotes you off trial, puts you on leave, or "
            "takes you off leave."
        ),
        channels=(NotificationChannel.DISCORD,),
        defaults={NotificationChannel.DISCORD: True},
        render=render_status_changed,
        supports_topic_subscription=False,
    )
)
