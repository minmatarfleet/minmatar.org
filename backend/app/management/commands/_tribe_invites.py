"""Invites to Capitals / Dreads (950) for the e2e tests, in three states.

Doran Kett's reached him, Stasher Pilot's DM was refused, and Keeper Pilot
declined last week. Every pilot is invented (_membership_review, _idle_assets).
"""

from datetime import timedelta

from django.contrib.auth.models import User
from django.utils import timezone

from notifications.models import (
    NotificationChannel,
    NotificationDelivery,
    NotificationDeliveryStatus,
)
from notifications.types.tribes import TRIBE_INVITED_KEY
from tribes.helpers.invitations import EXPIRY_DAYS, invited_delivery_key
from tribes.models import TribeGroupInvitation

from ._membership_review import TRIBE_GROUP_ID


def _invite(name: str, chief: User, days_ago: int, **fields):
    pilot = User.objects.get(eveplayer__primary_character__character_name=name)
    sent = timezone.now() - timedelta(days=days_ago)
    invitation = TribeGroupInvitation.objects.create(
        tribe_group_id=TRIBE_GROUP_ID,
        user=pilot,
        invited_by=chief,
        expires_at=sent + timedelta(days=EXPIRY_DAYS),
        **fields,
    )
    TribeGroupInvitation.objects.filter(pk=invitation.pk).update(
        created_at=sent
    )
    return invitation


def _dm(invitation, status, error=""):
    NotificationDelivery.objects.create(
        user=invitation.user,
        notification_type=TRIBE_INVITED_KEY,
        channel=NotificationChannel.DISCORD,
        status=status,
        error=error,
        idempotency_key=(
            f"{invited_delivery_key(invitation)}:u{invitation.user_id}"
        ),
    )


def seed_tribe_invites(chief: User):
    delivered = _invite(
        "Doran Kett", chief, 1, note="You were great last time. Come back."
    )
    _dm(delivered, NotificationDeliveryStatus.SENT)
    closed = _invite("Stasher Pilot", chief, 4)
    _dm(closed, NotificationDeliveryStatus.SKIPPED, "Discord DM forbidden")
    _invite(
        "Keeper Pilot",
        chief,
        10,
        status=TribeGroupInvitation.STATUS_DECLINED,
        responded_at=timezone.now() - timedelta(days=8),
    )
