"""Delete an account after a recovery window (#3225).

A pilot who deletes their account gets ``DELETION_DAYS`` to change their
mind: logging in during the window shows it on the account page, where they
can keep the account. ``delete_due`` (a daily task) deletes the rest.
"""

from __future__ import annotations

import logging
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone

from audit.models import AuditEntry
from discord.models import DiscordRole, DiscordUser
from eveonline.models import EveCharacter
from srp.models import EveFleetShipReimbursement
from users.helpers import offboard_user
from users.models import AccountDeletion

logger = logging.getLogger(__name__)

DELETION_DAYS = 7


def pending(user) -> AccountDeletion | None:
    return AccountDeletion.objects.filter(user=user).first()


def schedule(user) -> AccountDeletion:
    """Schedule the account's deletion; asking again keeps the first date."""
    try:
        deletion, created = AccountDeletion.objects.get_or_create(
            user=user,
            defaults={
                "delete_after": timezone.now() + timedelta(days=DELETION_DAYS)
            },
        )
    except IntegrityError:
        # A double submit: the other request created it first.
        return AccountDeletion.objects.get(user=user)
    if created:
        AuditEntry.objects.create(
            user=user,
            category="other",
            summary=(
                f"Account deletion scheduled for {deletion.delete_after:%Y-%m-%d}: "
                f"{user.username}"
            )[:255],
        )
    return deletion


def cancel(user) -> bool:
    """Keep the account. Returns whether a deletion was pending."""
    deleted, _ = AccountDeletion.objects.filter(user=user).delete()
    if deleted:
        AuditEntry.objects.create(
            user=user,
            category="other",
            summary=f"Account deletion cancelled: {user.username}"[:255],
        )
    return bool(deleted)


def summary(user) -> dict:
    """What deleting the account removes, for the confirmation."""
    discord = DiscordUser.objects.filter(user=user).first()
    return {
        "characters": EveCharacter.objects.filter(user=user).count(),
        "srp_requests": EveFleetShipReimbursement.objects.filter(
            user=user
        ).count(),
        "discord_tag": discord.discord_tag if discord else None,
        "discord_roles": (
            DiscordRole.objects.filter(members=discord).count()
            if discord
            else 0
        ),
    }


def due_deletions(now) -> list[AccountDeletion]:
    return list(
        AccountDeletion.objects.filter(delete_after__lte=now).select_related(
            "user"
        )
    )


def delete_due(now=None) -> int:
    """Delete every account whose window has passed. Returns how many."""
    now = now or timezone.now()
    count = 0
    for deletion in due_deletions(now):
        user = deletion.user
        try:
            with transaction.atomic():
                # Re-check under a lock: a pilot who pressed "Keep my
                # account" after the list was read is not deleted.
                if not (
                    AccountDeletion.objects.select_for_update()
                    .filter(pk=deletion.pk, delete_after__lte=now)
                    .exists()
                ):
                    continue
                AuditEntry.objects.create(
                    category="user_deleted",
                    summary=f"User self-deleted: {user.username}"[:255],
                )
                # offboard_user skips the per-group Discord role sync the
                # cascade would fire and drops legacy Mumble access, like
                # every other account removal. The DiscordUser pre_delete
                # signal still strips the pilot's Discord roles inside this
                # transaction: if a later cascade fails, the rows roll back
                # but the roles stay removed. Accepted: the pilot asked to go.
                offboard_user(user.pk)
            count += 1
        except Exception:  # pylint: disable=broad-except
            # One account failing (a Discord sync refusing, say) mustn't stop
            # the rest; it is retried tomorrow.
            logger.exception("Scheduled account deletion failed: %s", user.pk)
    return count


def payload(user) -> dict:
    """The deletion endpoints' response."""
    scheduled = pending(user)
    return {
        "pending": scheduled is not None,
        "delete_after": scheduled.delete_after if scheduled else None,
        "days": DELETION_DAYS,
        "summary": summary(user),
    }
