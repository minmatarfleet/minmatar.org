"""How long after a loss its SRP claim can be submitted."""

from datetime import datetime, timedelta

from django.utils import timezone

CLAIM_DAYS = 7
CLAIM_WINDOW = timedelta(days=CLAIM_DAYS)


def claim_deadline(lost_at: datetime) -> datetime:
    return lost_at + CLAIM_WINDOW


def claim_expired(lost_at: datetime) -> bool:
    return claim_deadline(lost_at) < timezone.now()
