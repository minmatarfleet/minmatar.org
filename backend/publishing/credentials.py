"""The stored YouTube and Instagram sign-ins, encrypted at rest."""

from __future__ import annotations

from datetime import datetime

from django.utils import timezone

from publishing import crypto
from publishing.models import Platform, PublishingCredential


class NotLinked(Exception):
    """The platform isn't linked, or its sign-in no longer works."""


def get(platform: str) -> PublishingCredential:
    credential = PublishingCredential.objects.filter(platform=platform).first()
    if credential is None:
        raise NotLinked(f"{Platform(platform).label} isn't linked yet")
    return credential


def save(
    platform: str,
    *,
    account_id: str,
    account_name: str,
    access: str,
    refresh: str = "",
    expires_at: datetime | None,
    scopes: list[str],
    user,
) -> PublishingCredential:
    credential, _ = PublishingCredential.objects.update_or_create(
        platform=platform,
        defaults={
            "account_id": account_id,
            "account_name": account_name,
            "access_token_encrypted": crypto.encrypt(access),
            "refresh_token_encrypted": crypto.encrypt(refresh),
            "token_expires_at": expires_at,
            "scopes": scopes,
            "linked_by": user,
            "linked_at": timezone.now(),
            "last_ok_at": timezone.now(),
            "last_error": "",
            "last_error_at": None,
            "stats_error": "",
            "insights_granted": None,
        },
    )
    return credential


def store_access(
    credential: PublishingCredential,
    access: str,
    expires_at: datetime | None,
) -> None:
    credential.access_token_encrypted = crypto.encrypt(access)
    credential.token_expires_at = expires_at
    credential.save(
        update_fields=["access_token_encrypted", "token_expires_at"]
    )


def access_token(credential: PublishingCredential) -> str:
    return crypto.decrypt(credential.access_token_encrypted)


def refresh_token(credential: PublishingCredential) -> str:
    return crypto.decrypt(credential.refresh_token_encrypted)


def mark_ok(credential: PublishingCredential) -> None:
    PublishingCredential.objects.filter(pk=credential.pk).update(
        last_ok_at=timezone.now(), last_error="", last_error_at=None
    )


def mark_error(credential: PublishingCredential, error: str) -> None:
    PublishingCredential.objects.filter(pk=credential.pk).update(
        last_error=error[:500], last_error_at=timezone.now()
    )


def mark_stats_read(platform: str) -> None:
    PublishingCredential.objects.filter(platform=platform).update(
        stats_read_at=timezone.now(), stats_error=""
    )


def mark_stats_error(platform: str, error: str) -> None:
    PublishingCredential.objects.filter(platform=platform).update(
        stats_error=error[:500]
    )


def mark_insights(platform: str, granted: bool) -> None:
    PublishingCredential.objects.filter(platform=platform).update(
        insights_granted=granted
    )
