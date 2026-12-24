"""Answers to "Was this helpful?" on Discord notification deliveries.

Types registered with ask_helpful get the button (notifications/
discord_buttons.py); the bot opens the form and saves the answer here.
"""

from __future__ import annotations

from django.contrib.auth.models import AbstractBaseUser

from notifications.ack import owned_delivery
from notifications.models import NotificationFeedback
from notifications.registry import get_type

MAX_COMMENT = 500


def save_feedback(
    delivery_id: int,
    *,
    requester: AbstractBaseUser,
    discord_user_id: int,
    helpful: bool,
    comment: str = "",
) -> tuple[NotificationFeedback, str]:
    """Save the recipient's answer; answering again replaces it. Also returns
    what to tell them, when the type has something to say.

    Raises AckError when the delivery isn't theirs (same rules as Mark as
    read)."""
    delivery = owned_delivery(
        delivery_id, requester=requester, discord_user_id=discord_user_id
    )
    feedback, _ = NotificationFeedback.objects.update_or_create(
        delivery=delivery,
        defaults={
            "user_id": delivery.user_id,
            "notification_type": delivery.notification_type,
            "helpful": bool(helpful),
            "comment": (comment or "").strip()[:MAX_COMMENT],
        },
    )
    try:
        on_answer = get_type(delivery.notification_type).on_answer
    except KeyError:
        on_answer = None
    return feedback, on_answer(delivery, bool(helpful)) if on_answer else ""
