"""Public notify API: resolve prefs, create deliveries, enqueue workers."""

from __future__ import annotations

import logging
from collections.abc import Iterable

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction

from notifications.discord_format import feature_label
from notifications.models import (
    NotificationChannel,
    NotificationDelivery,
    NotificationDeliveryStatus,
    NotificationPreference,
)
from notifications.rate_limit import (
    DISCORD_DM_TOKENS,
    EVE_MAIL_TOKENS,
    paced_spacing,
)
from notifications.registry import NotificationType, all_types, get_type
from notifications.tasks import deliver_notification

logger = logging.getLogger(__name__)
User = get_user_model()


def effective_preferences(user) -> dict[str, dict[str, bool]]:
    """Map type_key -> channel -> enabled for all registered types."""
    stored = {
        (p.notification_type, p.channel): p.enabled
        for p in NotificationPreference.objects.filter(user=user)
    }
    out: dict[str, dict[str, bool]] = {}
    for ntype in all_types():
        channels = {}
        for channel in ntype.allowed_channels():
            key = (ntype.key, channel)
            if key in stored:
                channels[channel] = stored[key]
            else:
                channels[channel] = ntype.default_enabled(channel)
        out[ntype.key] = channels
    return out


def notify_user(
    user,
    type_key: str,
    context: dict | None = None,
    *,
    idempotency_key: str | None = None,
    skip_channels: Iterable[str] = (),
) -> list[NotificationDelivery]:
    return notify_users(
        [user],
        type_key,
        context or {},
        idempotency_key=idempotency_key,
        skip_channels=skip_channels,
    )


def notify_users(
    users: Iterable,
    type_key: str,
    context: dict | None = None,
    *,
    idempotency_key: str | None = None,
    stagger_rate_limited_channels: bool = False,
    user_contexts: dict | None = None,
    skip_channels: Iterable[str] = (),
) -> list[NotificationDelivery]:
    """
    Create pending deliveries for each user × enabled channel and enqueue send.

    When idempotency_key is set, duplicate (key, channel) rows are skipped
    (unique constraint). Per-user keys should include user id if fan-out.

    When stagger_rate_limited_channels is True, Discord and Eve mail deliveries
    are enqueued with increasing countdown so fan-out stays under configured
    per-second budgets (with headroom for retries).

    user_contexts maps a user id to extra context merged over context for
    that recipient only (e.g. their own list in a one-time DM).

    skip_channels are left out whatever the preferences say, e.g. Eve mail
    for someone already mailed the same news another way.
    """
    ntype = get_type(type_key)
    context = context or {}
    payload_base = _render_payload(ntype, context)
    created: list[NotificationDelivery] = []

    # Materialize users (may be QuerySet)
    user_list = [u for u in list(users) if u is not None]
    if not user_list:
        return created

    pref_map = {
        (p.user_id, p.channel): p.enabled
        for p in NotificationPreference.objects.filter(
            user_id__in=[u.id for u in user_list],
            notification_type=type_key,
        )
    }

    stagger_indexes = {
        NotificationChannel.DISCORD: 0,
        NotificationChannel.EVE_MAIL: 0,
    }

    for user in user_list:
        payload = payload_base
        if user_contexts and user.id in user_contexts:
            payload = _render_payload(
                ntype, {**context, **user_contexts[user.id]}
            )
        for channel in _channels(ntype, skip_channels):
            key = (user.id, channel)
            if key in pref_map:
                enabled = pref_map[key]
            else:
                enabled = ntype.default_enabled(channel)
            if not enabled:
                continue
            if (
                channel == NotificationChannel.WEB
                and not _web_push_configured()
            ):
                continue
            if idempotency_key:
                # Fan-out: include user so each recipient can be notified once.
                store_key = f"{idempotency_key}:u{user.id}"
            else:
                store_key = None

            if (
                store_key
                and NotificationDelivery.objects.filter(
                    idempotency_key=store_key, channel=channel
                ).exists()
            ):
                continue

            countdown = 0.0
            if stagger_rate_limited_channels:
                countdown = _stagger_countdown(channel, stagger_indexes)

            try:
                with transaction.atomic():
                    delivery = NotificationDelivery.objects.create(
                        user=user,
                        notification_type=type_key,
                        channel=channel,
                        payload=payload,
                        status=NotificationDeliveryStatus.PENDING,
                        idempotency_key=store_key,
                    )
                    delivery_id = delivery.id
                    transaction.on_commit(
                        lambda did=delivery_id, cd=countdown: _enqueue_delivery(
                            did, cd
                        )
                    )
            except IntegrityError:
                logger.info(
                    "Skipping duplicate delivery %s %s",
                    store_key,
                    channel,
                )
                continue

            created.append(delivery)

    return created


def _channels(ntype, skip: Iterable[str]) -> list[str]:
    return [c for c in ntype.allowed_channels() if c not in skip]


def _web_push_configured() -> bool:
    return bool(getattr(settings, "VAPID_PRIVATE_KEY", ""))


def _stagger_countdown(channel: str, indexes: dict[str, int]) -> float:
    """Seconds to delay enqueue; paces Discord / Eve mail under rate budgets."""
    if channel == NotificationChannel.DISCORD:
        rate = float(
            getattr(settings, "NOTIFICATIONS_DISCORD_DM_RATE_PER_SECOND", 2.0)
        )
        spacing = paced_spacing(rate, DISCORD_DM_TOKENS)
        idx = indexes[NotificationChannel.DISCORD]
        indexes[NotificationChannel.DISCORD] = idx + 1
        return idx * spacing
    if channel == NotificationChannel.EVE_MAIL:
        rate = float(
            getattr(settings, "NOTIFICATIONS_EVE_MAIL_RATE_PER_SECOND", 0.5)
        )
        spacing = paced_spacing(rate, EVE_MAIL_TOKENS)
        idx = indexes[NotificationChannel.EVE_MAIL]
        indexes[NotificationChannel.EVE_MAIL] = idx + 1
        return idx * spacing
    return 0.0


def _enqueue_delivery(delivery_id: int, countdown: float) -> None:
    if countdown and countdown > 0:
        deliver_notification.apply_async(
            args=[delivery_id], countdown=countdown
        )
    else:
        deliver_notification.delay(delivery_id)


def _render_payload(ntype: NotificationType, context: dict) -> dict:
    if ntype.render is None:
        rendered = dict(context)
    else:
        rendered = ntype.render(context)
        if not isinstance(rendered, dict):
            raise TypeError(
                f"Renderer for {ntype.key} must return a dict, "
                f"got {type(rendered)}"
            )
    # Always stamp feature branding so Discord embeds show the product area.
    rendered.setdefault("feature", ntype.feature)
    rendered.setdefault("feature_label", feature_label(ntype.feature))
    if ntype.ask_helpful:
        rendered["ask_helpful"] = True
    if ntype.ask_yes_no:
        rendered["ask_yes_no"] = True
        rendered["yes_no_labels"] = list(ntype.yes_no_labels)
    if ntype.ask_form:
        rendered["ask_form"] = True
    return rendered
