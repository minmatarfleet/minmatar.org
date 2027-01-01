"""Code-defined notification type registry."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from notifications.models import NotificationChannel, NotificationDelivery

ChannelName = str
RenderFn = Callable[[dict], dict]


@dataclass(frozen=True)
class NotificationType:
    key: str
    feature: str
    label: str
    description: str = ""
    channels: tuple[ChannelName, ...] = (
        NotificationChannel.WEB,
        NotificationChannel.DISCORD,
        NotificationChannel.EVE_MAIL,
    )
    defaults: dict[ChannelName, bool] = field(default_factory=dict)
    # Returns channel-specific payload fragments; see ChannelPayload below.
    render: RenderFn | None = None
    # If True, audience may include topic subscribers (broadcast types).
    supports_topic_subscription: bool = False
    # If True, Discord deliveries carry a "Was this helpful?" button; the
    # answers are NotificationFeedback rows (docs/notifications/README.md).
    ask_helpful: bool = False
    # If True, Discord deliveries ask the message as a question: Yes and No
    # buttons replace Mark as read, and the answer is a NotificationFeedback
    # row whose `helpful` holds yes or no (docs/notifications/README.md).
    ask_yes_no: bool = False
    # What the two buttons say, when Yes and No don't.
    yes_no_labels: tuple[str, str] = ("Yes", "No")
    # Called with (delivery, answer) when the recipient answers, each time
    # they do. Returns what the bot tells them privately.
    on_answer: Callable[[NotificationDelivery, bool], str] | None = None
    # If True, Discord deliveries carry a form: an Answer button replaces
    # Mark as read and opens the questions in the payload's `form`; the
    # answers are a NotificationFormResponse row (docs/notifications/README.md).
    ask_form: bool = False
    # For EVE mail to characters nobody on the site owns
    # (``notifications.eve_mail``): called with (character_id, context) as
    # the mail is sent, returns what ``render`` gets, or None when the mail
    # is no longer wanted. Without it ``render`` gets the stored context.
    mail_context: Callable[[int, dict], dict | None] | None = None
    # A pilot feature: the settings page lists the type only for who has it.
    needs_feature: str = ""

    def allowed_channels(self) -> tuple[ChannelName, ...]:
        return self.channels

    def default_enabled(self, channel: ChannelName) -> bool:
        if channel in self.defaults:
            return bool(self.defaults[channel])
        # Sensible fallback: web on, others off.
        return channel == NotificationChannel.WEB


_REGISTRY: dict[str, NotificationType] = {}


def register(notification_type: NotificationType) -> NotificationType:
    if notification_type.key in _REGISTRY:
        raise ValueError(
            f"Notification type already registered: {notification_type.key}"
        )
    for channel in notification_type.channels:
        if channel not in NotificationChannel.values:
            raise ValueError(
                f"Unknown channel {channel!r} on {notification_type.key}"
            )
    _REGISTRY[notification_type.key] = notification_type
    return notification_type


def get_type(key: str) -> NotificationType:
    try:
        return _REGISTRY[key]
    except KeyError as exc:
        raise KeyError(f"Unknown notification type: {key}") from exc


def all_types() -> list[NotificationType]:
    return sorted(_REGISTRY.values(), key=lambda t: (t.feature, t.key))
