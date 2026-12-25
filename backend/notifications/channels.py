"""Channel adapters: web push, Discord DM, Eve mail."""

from __future__ import annotations

import json
import logging
from typing import Any

import requests
from django.conf import settings
from ratelimit import RateLimitException

from discord.client import DiscordClient
from discord.models import DiscordUser
from eveonline.client import (
    ERROR_CALLING_ESI,
    EsiClient,
)
from eveonline.helpers.characters import user_primary_character
from notifications.discord_buttons import (
    form_components,
    mark_as_read_components,
    with_helpful_button,
    with_link_button,
    yes_no_components,
)
from notifications.discord_format import discord_embed_from_payload
from notifications.models import NotificationChannel
from notifications.rate_limit import (
    DISCORD_DM_TOKENS,
    EVE_MAIL_TOKENS,
    acquire,
)
from subscriptions.models import UserSubscription
from subscriptions.validation import parse_subscription

try:
    from pywebpush import WebPushException, webpush
except ImportError:  # pragma: no cover - optional until Pipfile install
    WebPushException = Exception  # type: ignore[misc, assignment]
    webpush = None

logger = logging.getLogger(__name__)

DISCORD_DM_LOCAL_BUCKET = "Discord DM rate limited (local bucket)"
EVE_MAIL_LOCAL_BUCKET = "Eve mail rate limited (local bucket)"
LOCAL_BUCKET_ERRORS = frozenset(
    {DISCORD_DM_LOCAL_BUCKET, EVE_MAIL_LOCAL_BUCKET}
)
# A burst may outlast the 8 failure retries. Keep waiting out the bucket,
# then give up so a stuck Redis key cannot retry forever.
LOCAL_BUCKET_DEADLINE_SECONDS = 15 * 60


class ChannelSendError(Exception):
    """Transient or permanent channel failure."""

    def __init__(
        self,
        message: str,
        *,
        retryable: bool = True,
        retry_after: float | None = None,
    ):
        super().__init__(message)
        self.retryable = retryable
        self.retry_after = retry_after


class EveMailRefused(ChannelSendError):
    """ESI refused the Eve mail because the recipient charges for mail from
    strangers (CSPA). Never retried; the caller may try another channel."""

    def __init__(self, message: str):
        super().__init__(message, retryable=False)


class ChannelSkip(Exception):
    """Prerequisite missing; mark delivery skipped (not failed)."""


def send_channel(
    channel: str,
    user,
    payload: dict[str, Any],
    *,
    delivery_id: int | None = None,
) -> dict[str, Any] | None:
    """
    Send on the given channel.

    For Discord, returns {"discord_channel_id", "discord_message_id"} when known.
    """
    if channel == NotificationChannel.WEB:
        _send_web(user, payload)
        return None
    if channel == NotificationChannel.DISCORD:
        return _send_discord(user, payload, delivery_id=delivery_id)
    if channel == NotificationChannel.EVE_MAIL:
        _send_eve_mail(user, payload)
        return None
    raise ChannelSendError(f"Unknown channel: {channel}", retryable=False)


def _send_web(user, payload: dict[str, Any]) -> None:
    if webpush is None:
        raise ChannelSendError("pywebpush is not installed", retryable=False)

    vapid_private = getattr(settings, "VAPID_PRIVATE_KEY", "") or ""
    vapid_claims = {
        "sub": getattr(settings, "VAPID_CONTACT", "")
        or "mailto:admin@minmatar.org"
    }
    if not vapid_private:
        raise ChannelSkip("VAPID_PRIVATE_KEY not configured")

    subs = list(UserSubscription.objects.filter(user=user))
    if not subs:
        raise ChannelSkip("No web push subscription")

    body = {
        "title": payload.get("title") or "Minmatar Fleet",
        "body": payload.get("body") or "",
        "icon": payload.get("icon") or "",
        "url": payload.get("url") or "",
    }
    data = json.dumps(body)
    last_error = None
    sent_any = False
    for sub in subs:
        subscription_info = parse_subscription(sub.subscription)
        if subscription_info is None:
            logger.warning("Unusable push subscription id=%s", sub.id)
            sub.delete()
            continue
        try:
            webpush(
                subscription_info=subscription_info,
                data=data,
                vapid_private_key=vapid_private,
                vapid_claims=vapid_claims,
            )
            sent_any = True
        except WebPushException as exc:
            status = getattr(
                getattr(exc, "response", None), "status_code", None
            )
            if status == 410:
                sub.delete()
                continue
            last_error = exc
            logger.warning(
                "Web push failed for subscription %s: %s", sub.id, exc
            )
    if not sent_any:
        if last_error:
            raise ChannelSendError(
                str(last_error), retryable=True
            ) from last_error
        raise ChannelSkip("No valid web push subscriptions")


def _discord_components(
    payload: dict[str, Any], delivery_id: int | None
) -> list | None:
    """The DM's buttons, or None for none."""
    # A type with its own buttons (e.g. a tribe invite's Open invite and
    # Decline) sends them instead of Mark as read.
    if payload.get("discord_components") is not None:
        components = payload["discord_components"]
    elif delivery_id is None:
        return None
    elif payload.get("ask_yes_no"):
        # The message is a question: Yes and No replace Mark as read, which
        # would delete it unanswered.
        components = yes_no_components(
            delivery_id, *payload.get("yes_no_labels", ())
        )
        # A third answer that needs a page, e.g. "I'll sell it".
        link = payload.get("discord_link")
        if link and link.get("url"):
            components = with_link_button(
                components, link["label"], link["url"]
            )
    elif payload.get("ask_form"):
        # Mark as read would delete the form unanswered.
        components = form_components(delivery_id)
    else:
        components = mark_as_read_components(delivery_id)
        # A link to open with it, e.g. "Open Dreads", before Mark as read.
        link = payload.get("discord_link")
        if link and link.get("url"):
            components = with_link_button(
                components, link["label"], link["url"]
            )
    if payload.get("ask_helpful") and delivery_id is not None:
        components = with_helpful_button(components or [], delivery_id)
    return components


def _send_discord(
    user, payload: dict[str, Any], *, delivery_id: int | None = None
) -> dict[str, Any]:
    discord_user = DiscordUser.objects.filter(user_id=user.id).first()
    if not discord_user:
        raise ChannelSkip("No Discord link")

    rate = float(
        getattr(settings, "NOTIFICATIONS_DISCORD_DM_RATE_PER_SECOND", 2.0)
    )
    allowed, retry_after = acquire(
        "discord_dm",
        rate_per_second=rate,
        capacity=max(rate * 2, 2),
        tokens=DISCORD_DM_TOKENS,  # open DM channel + send
    )
    if not allowed:
        raise ChannelSendError(
            DISCORD_DM_LOCAL_BUCKET,
            retryable=True,
            retry_after=max(retry_after, 1.0),
        )

    message = payload.get("discord_message") or payload.get("body") or ""
    if not message and not payload.get("discord_embed"):
        raise ChannelSendError("Empty Discord message", retryable=False)

    # Prefer an explicit embed; otherwise brand with feature author + body.
    embed = payload.get("discord_embed") or discord_embed_from_payload(payload)
    discord_payload: dict[str, Any] = {"embeds": [embed]}
    components = _discord_components(payload, delivery_id)
    if components is not None:
        discord_payload["components"] = components

    try:
        response = DiscordClient().send_dm(
            str(discord_user.id), payload=discord_payload
        )
        data = response.json() if hasattr(response, "json") else response
    except RateLimitException as exc:
        raise ChannelSendError(
            "Discord API rate limited",
            retryable=True,
            retry_after=5.0,
        ) from exc
    except requests.HTTPError as exc:
        status = getattr(getattr(exc, "response", None), "status_code", None)
        if status == 403:
            # Typically "Cannot send messages to this user" (DMs closed).
            raise ChannelSkip(f"Discord DM forbidden ({status})") from exc
        if status is not None and 400 <= status < 500:
            raise ChannelSendError(
                f"Discord HTTP {status}",
                retryable=False,
            ) from exc
        raise ChannelSendError(str(exc), retryable=True) from exc
    except Exception as exc:
        raise ChannelSendError(str(exc), retryable=True) from exc

    channel_id = str(data.get("channel_id") or "")
    message_id = str(data.get("id") or "")
    return {
        "discord_channel_id": channel_id,
        "discord_message_id": message_id,
    }


# ESI's refusal when the recipient charges for mail from strangers (CSPA).
# Not retried: the same mail is refused every time.
CSPA_REFUSAL_MARKERS = ("ContactCostNotApproved", "CSPA")


def _send_eve_mail(user, payload: dict[str, Any]) -> None:
    primary = user_primary_character(user)
    if not primary:
        raise ChannelSkip("No primary character")
    subject = (
        payload.get("subject") or payload.get("title") or "Minmatar Fleet"
    )
    body = payload.get("eve_mail_body") or payload.get("body") or ""
    send_eve_mail_to_character(primary.character_id, subject, body)


def send_eve_mail_to_character(
    character_id: int, subject: str, body: str
) -> None:
    """Eve mail from the notifications mail character to any character,
    registered or not (#3198). Same rate bucket and error mapping as every
    other Eve mail; a CSPA refusal raises ``EveMailRefused``."""
    rate = float(
        getattr(settings, "NOTIFICATIONS_EVE_MAIL_RATE_PER_SECOND", 0.5)
    )
    allowed, retry_after = acquire(
        "eve_mail",
        rate_per_second=rate,
        capacity=max(rate * 2, 1),
        tokens=EVE_MAIL_TOKENS,
    )
    if not allowed:
        raise ChannelSendError(
            EVE_MAIL_LOCAL_BUCKET,
            retryable=True,
            retry_after=max(retry_after, 2.0),
        )
    if not body:
        raise ChannelSendError("Empty Eve mail body", retryable=False)

    mail_character_id = int(
        getattr(settings, "NOTIFICATIONS_EVE_MAIL_CHARACTER_ID", 634915984)
    )
    mail = {
        "subject": subject,
        "body": body,
        "recipients": [
            {
                "recipient_id": int(character_id),
                "recipient_type": "character",
            }
        ],
    }
    response = EsiClient(mail_character_id).send_evemail(mail)
    if not response.success():
        code = int(response.response_code)
        error = str(response.error_text() or "")
        if any(marker in error for marker in CSPA_REFUSAL_MARKERS):
            raise EveMailRefused(f"Eve mail refused (CSPA charge): {code}")
        # Auth / client / 4xx are permanent; 5xx and transport (906) retry.
        retryable = code >= 500 or code == ERROR_CALLING_ESI or code == 429
        raise ChannelSendError(
            f"Eve mail ESI error {code}",
            retryable=retryable,
        )
    try:
        response.results()
    except Exception as exc:
        raise ChannelSendError(str(exc), retryable=True) from exc
