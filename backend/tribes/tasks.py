"""
Celery tasks for the tribes app.

Tasks:
- create_tribe_membership_reminders: Discord reminders for pending memberships.
- remove_tribe_members_without_permission: Removes members lacking base permission.
- restore_tribe_memberships_after_leave: Give back what leave ended.
- ensure_tribe_chiefs_have_group_memberships: Active membership for each tribe chief.
- ensure_tribe_discord_roles: A Discord role for each tribe and group, held by
  every active member.
- warm_tribe_group_showcases: Rebuild cached group Activity tabs.
- refresh_tribe_group_showcase: Rebuild one group's Activity tab (cache miss).
- warm_tribe_about_pages / refresh_tribe_about_page: Rebuild tribe About pages
  and their groups' About tabs; refresh_tribe_group_about rebuilds one group.
- create/update/cancel_tribe_discord_event: Push a group event to Discord.
- sync_tribe_event_interest: Read interested counts, complete past events.
- sync_rank_role: Give or take a rank's Discord role after a rank change.
- expire_tribe_invitations: Mark invites past their 14 days as expired.
- update_tribe_invitation_dm: Edit an answered invite's DM (no buttons).
"""

import logging
from collections import defaultdict
from datetime import date
from datetime import timezone as dt_timezone

from app.celery import app
from django.contrib.auth.models import User
from django.db import transaction
from django.utils import timezone
from discord.client import DiscordClient
from discord.delivery import delivery_error
from discord.exceptions import DiscordRoleAssignmentError
from notifications.models import NotificationChannel, NotificationDelivery
from notifications.types.tribes import (
    TRIBE_CHIEF_VOLUNTEERED_KEY,
    TRIBE_INVITED_KEY,
)

from tribes.helpers.mining_goal import propose_due_goals
from tribes.helpers.mining_month import (
    MINING_GROUP_CODE,
    previous_month,
    refresh_mining_month,
)
from tribes.helpers.chief_membership import (
    ensure_tribe_chiefs_have_group_memberships as _ensure_chief_memberships,
)
from tribes.helpers.offboarding import (
    offboard_from_tribes,
    restore_memberships_after_leave,
    users_to_check,
)
from tribes.helpers.tribe_auth_groups import (
    remove_tribe_auth_groups_for_inactive_membership,
)
from tribes.helpers.ensure_roles import ensure_tribe_roles
from tribes.helpers.external_guild import (
    on_membership_became_active,
    on_membership_became_inactive,
    reconcile_external_guilds,
)
from tribes.helpers.rank_roles import sync_rank_role_for_users
from tribes.helpers.about import refresh_group_about, refresh_tribe_about
from tribes.helpers import chiefs, event_sync
from tribes.helpers.invitation_discord import answered_embed
from tribes.helpers.invitations import (
    answered_dm,
    expire_due_invitations,
    invited_delivery_key,
    members_page_url,
)
from tribes.helpers.showcase import refresh_group_showcase
from tribes.models import (
    Tribe,
    TribeChiefVolunteer,
    TribeGroup,
    TribeGroupCorporationFollow,
    TribeGroupInvitation,
    TribeGroupMembership,
)
from tribes.reports.registry import REPORT_BINDINGS

discord = DiscordClient()
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Discord reminder task
# ---------------------------------------------------------------------------


def _discord_mention(user) -> str | None:
    """Return a Discord mention string for a user, or None if unavailable."""
    try:
        return f"<@{user.discord_user.id}>"
    except Exception:  # pylint: disable=broad-except
        # expected: no Discord link
        return None


def _build_reminder_message(tribe_group, memberships: list) -> str:
    """Build the Discord reminder message for a tribe group's pending applications."""
    lines = ["**Pending Tribe Membership Applications**"]
    for m in memberships:
        mention = _discord_mention(m.user)
        if mention:
            lines.append(f"- {mention} → {tribe_group.name}")
        else:
            lines.append(f"- {m.user.username} → {tribe_group.name}")
    lines.append(
        "\nReview them on the group's members page: "
        f"{members_page_url(tribe_group)}"
    )

    mentions = []
    # Every timezone chief, else whoever stands in (tribe chief, then the
    # executor).
    for chief in chiefs.ChiefResolver().for_group(tribe_group).users:
        chief_mention = _discord_mention(chief)
        if chief_mention:
            mentions.append(chief_mention)
    if mentions:
        lines.append(" ".join(mentions))

    return "\n".join(lines)


def _send_group_reminder(tribe_group, memberships: list) -> None:
    """Send a pending-application reminder for one tribe group."""
    channel_id = (
        tribe_group.discord_channel_id or tribe_group.tribe.discord_channel_id
    )
    if not channel_id:
        logger.info(
            "TribeGroup %s has no Discord channel configured", tribe_group
        )
        return
    message = _build_reminder_message(tribe_group, memberships)
    try:
        discord.create_message(channel_id, message)
    except Exception as exc:  # pylint: disable=broad-except
        logger.error(
            "Failed to send reminder to Discord channel %s: %s",
            channel_id,
            exc,
        )


@app.task()
def create_tribe_membership_reminders():
    """
    Post Discord reminders to tribe/group channels for any pending
    TribeGroupMembership applications so chiefs can action them.
    """
    pending = TribeGroupMembership.objects.filter(
        status=TribeGroupMembership.STATUS_PENDING
    ).select_related("tribe_group__tribe", "tribe_group", "user")

    by_group: dict = defaultdict(list)
    for membership in pending:
        by_group[membership.tribe_group].append(membership)

    for tribe_group, memberships in by_group.items():
        _send_group_reminder(tribe_group, memberships)


# ---------------------------------------------------------------------------
# Permission cleanup task
# ---------------------------------------------------------------------------


@app.task()
def ensure_tribe_chiefs_have_group_memberships():
    """Hourly: ensure each tribe chief has active membership in all tribe groups."""
    _ensure_chief_memberships()


@app.task(expires=60 * 60, exclusive=60 * 60)
def ensure_tribe_discord_roles():
    """Hourly: make missing tribe and group roles and give them to members."""
    return ensure_tribe_roles()


@app.task()
def remove_tribe_members_without_permission():
    """
    Remove users from TribeGroups they no longer qualify to apply to
    (e.g. affiliation change, leave or left the alliance), and empty the chief
    seats of anyone who can no longer join what they lead.

    Also fixes stale auth.Group links for inactive memberships.
    """
    for user_id in users_to_check():
        try:
            user = User.objects.get(pk=user_id)
            offboard_from_tribes(user)
        except Exception as exc:  # pylint: disable=broad-except
            logger.error(
                "Error offboarding tribe memberships for user %s: %s",
                user_id,
                exc,
            )

    inactive_memberships = TribeGroupMembership.objects.filter(
        status=TribeGroupMembership.STATUS_INACTIVE
    ).select_related(
        "user",
        "tribe_group__tribe",
        "tribe_group__group",
        "tribe_group__tribe__group",
    )

    for membership in inactive_memberships:
        try:
            # Approved, or back from leave, since the list was read.
            if not TribeGroupMembership.objects.filter(
                pk=membership.pk, status=TribeGroupMembership.STATUS_INACTIVE
            ).exists():
                continue
            remove_tribe_auth_groups_for_inactive_membership(membership)
        except Exception as exc:  # pylint: disable=broad-except
            logger.error(
                "Error syncing auth groups for inactive membership %s: %s",
                membership.pk,
                exc,
            )


@app.task(
    ignore_result=True,
    autoretry_for=(DiscordRoleAssignmentError,),
    retry_backoff=60,
    retry_backoff_max=30 * 60,
    max_retries=6,
)
def restore_tribe_memberships_after_leave(user_id: int):
    """Give a pilot back from leave the tribe places leave ended. Queued when
    their community status changes from On Leave; tries again for about an
    hour when Discord refuses a role."""
    user = User.objects.filter(pk=user_id).first()
    if user is not None:
        restore_memberships_after_leave(user)


@app.task()
def reconcile_tribe_external_guilds():
    """Desired-state poll for tribe secondary Discord guild seats."""
    return reconcile_external_guilds()


@app.task(ignore_result=True)
def sync_external_guild_for_membership(membership_id: int):
    """Bring the membership's external Discord seat in line with its status.

    Queued by the membership post_save signal so approving or removing a
    member never waits on Discord. Reads the status when it runs, so a quick
    approve-then-remove ends in the right state.
    """
    membership = (
        TribeGroupMembership.objects.filter(pk=membership_id)
        .select_related("user", "tribe_group")
        .first()
    )
    if membership is None:
        return
    try:
        if membership.status == TribeGroupMembership.STATUS_ACTIVE:
            on_membership_became_active(membership)
        elif membership.status == TribeGroupMembership.STATUS_INACTIVE:
            on_membership_became_inactive(membership)
    except Exception:  # pylint: disable=broad-except
        logger.exception(
            "External guild sync failed for membership %s", membership_id
        )


@app.task()
def warm_tribe_group_showcases():
    """
    Rebuild every group's Activity tab cache so no page view pays for the
    all-time and best-month scans. Runs twice an hour; the cache lasts one.
    """
    groups = TribeGroup.objects.filter(
        is_active=True,
        code__in=[c for c, b in REPORT_BINDINGS.items() if not b.manual],
    )
    for group in groups:
        try:
            refresh_group_showcase(group)
        except Exception as exc:  # pylint: disable=broad-except
            logger.error(
                "Error warming showcase for tribe group %s: %s",
                group.code,
                exc,
            )


@app.task()
def refresh_tribe_group_showcase(group_id: int):
    """Rebuild one group's Activity tab cache (queued on a cache miss)."""
    group = TribeGroup.objects.filter(pk=group_id).first()
    if group:
        refresh_group_showcase(group)


@app.task()
def refresh_tribe_mining_month(group_id: int, month: str):
    """Rebuild one month of the Mining tab (queued on a cache miss)."""
    group = TribeGroup.objects.filter(
        pk=group_id, code=MINING_GROUP_CODE
    ).first()
    if group:
        refresh_mining_month(group, date.fromisoformat(f"{month}-01"))


@app.task()
def warm_tribe_mining_months():
    """Keep this month and last month cached for every Mining group."""
    current = timezone.now().date().replace(day=1)
    for group in TribeGroup.objects.filter(
        is_active=True, code=MINING_GROUP_CODE
    ):
        for month in (current, previous_month(current)):
            try:
                refresh_mining_month(group, month)
            except Exception:  # pylint: disable=broad-except
                logger.exception(
                    "Error warming mining month for tribe group %s", group.pk
                )


@app.task()
def propose_mining_goals():
    """Propose the Mining group's monthly goal and tell its chiefs."""
    propose_due_goals(timezone.now().date())


@app.task()
def refresh_tribe_about_page(tribe_id: int):
    """Rebuild one tribe's About page cache (queued on a cache miss)."""
    tribe = Tribe.objects.filter(pk=tribe_id, is_active=True).first()
    if tribe:
        refresh_tribe_about(tribe)


@app.task()
def refresh_tribe_group_about(group_id: int):
    """Rebuild one group's About tab cache (queued on a cache miss)."""
    group = TribeGroup.objects.filter(pk=group_id, is_active=True).first()
    if group:
        refresh_group_about(group)


@app.task()
def warm_tribe_about_pages():
    """
    Rebuild every tribe's About page and its groups' About tabs. They scan
    a year of killmails, fleets and group reports, so no page view ever
    computes them. The cache lasts six hours; this runs every three.
    """
    for tribe in Tribe.objects.filter(is_active=True):
        try:
            refresh_tribe_about(tribe)
        except Exception as exc:  # pylint: disable=broad-except
            logger.error(
                "Error warming about page for tribe %s: %s", tribe.slug, exc
            )


@app.task(ignore_result=True)
def create_tribe_discord_event(event_id: int):
    """Create a group event's Discord scheduled event and announce it."""
    return event_sync.create_discord_event(event_id)


@app.task(ignore_result=True)
def update_tribe_discord_event(event_id: int):
    """Push an edited group event to its Discord scheduled event."""
    return event_sync.update_discord_event(event_id)


@app.task(ignore_result=True)
def cancel_tribe_discord_event(event_id: int):
    """Cancel a group event's Discord scheduled event."""
    return event_sync.cancel_discord_event(event_id)


@app.task()
def sync_tribe_event_interest():
    """Every 15 minutes: Discord interested counts and finished events."""
    return event_sync.sync_event_interest()


@app.task()
def expire_tribe_invitations():
    """Daily: pending invites past their expiry become expired."""
    return expire_due_invitations()


@app.task(ignore_result=True)
def update_tribe_invitation_dm(invitation_id: int):
    """Edit an answered invite's DM: say what happened, remove the buttons.

    Safe to run twice: it rewrites the same message to the same text.
    """
    invitation = (
        TribeGroupInvitation.objects.select_related(
            "tribe_group__tribe", "invited_by__eveplayer__primary_character"
        )
        .filter(pk=invitation_id)
        .first()
    )
    if invitation is None:
        return
    deliveries = NotificationDelivery.objects.filter(
        notification_type=TRIBE_INVITED_KEY,
        channel=NotificationChannel.DISCORD,
        idempotency_key=(
            f"{invited_delivery_key(invitation)}:u{invitation.user_id}"
        ),
    ).exclude(discord_message_id="")
    embed = answered_embed(**answered_dm(invitation))
    for delivery in deliveries:
        try:
            discord.update_message(
                delivery.discord_channel_id,
                delivery.discord_message_id,
                payload={"embeds": [embed], "components": []},
            )
        except Exception:  # pylint: disable=broad-except
            logger.warning(
                "Could not edit tribe invite DM %s",
                invitation_id,
                exc_info=True,
            )


@app.task(ignore_result=True)
def update_chief_volunteer_dm(volunteer_id: int):
    """Edit the executor's DM once an offer is answered: say what happened,
    remove the buttons. Safe to run twice."""
    offer = (
        TribeChiefVolunteer.objects.select_related(
            "tribe", "tribe_group", "user__eveplayer__primary_character"
        )
        .filter(pk=volunteer_id)
        .first()
    )
    if offer is None or offer.status == TribeChiefVolunteer.STATUS_PENDING:
        return
    deliveries = NotificationDelivery.objects.filter(
        notification_type=TRIBE_CHIEF_VOLUNTEERED_KEY,
        channel=NotificationChannel.DISCORD,
        idempotency_key__startswith=(
            f"{chiefs.volunteered_delivery_key(offer)}:u"
        ),
    ).exclude(discord_message_id="")
    embed = answered_embed(**chiefs.answered_dm(offer))
    for delivery in deliveries:
        try:
            discord.update_message(
                delivery.discord_channel_id,
                delivery.discord_message_id,
                payload={"embeds": [embed], "components": []},
            )
        except Exception:  # pylint: disable=broad-except
            logger.warning(
                "Could not edit chief volunteer DM %s",
                volunteer_id,
                exc_info=True,
            )


@app.task(expires=60 * 60)
def post_forwarded_fleet_message(
    follow_id: int, payload: dict, context: str = ""
) -> bool:
    """Post one group fleet post in a corporation's channel.

    Rechecks the follow first, so a post queued before a chief revoked it
    (or the bot left the server) is dropped. Never raises: the result is
    recorded on the follow for the corporation's Settings tab.
    """
    follow = (
        TribeGroupCorporationFollow.objects.filter(pk=follow_id)
        .select_related("corporation__alliance", "corporation__faction")
        .first()
    )
    if follow is None or not follow.is_forwarding():
        return False
    error = ""
    try:
        DiscordClient().create_message(
            channel_id=follow.channel_id, payload=payload
        )
    except Exception as exc:  # pylint: disable=broad-exception-caught
        error = delivery_error(exc)
        logger.warning(
            "Forwarded fleet post to corporation %s failed: %s (%s)",
            follow.corporation_id,
            error,
            context or "no context",
            exc_info=True,
        )
    follow.last_delivery_at = timezone.now()
    follow.last_delivery_ok = not error
    follow.last_delivery_error = error
    follow.save(
        update_fields=[
            "last_delivery_at",
            "last_delivery_ok",
            "last_delivery_error",
            "updated_at",
        ]
    )
    return not error


@app.task(exclusive=30 * 60)
def post_group_fleet_roundups() -> int:
    """Post each group's daily fleet roundup once its EVE hour has come.

    Runs hourly. A group posts at most once per EVE day: a run missed at
    the group's hour posts at the next run that day. A day without fleets
    in the window counts as done. Returns how many roundups were sent.
    """
    # pylint: disable=import-outside-toplevel
    from fleets.helpers.group_roundup import (
        build_roundup_payload,
        roundup_fleets,
    )
    from tribes.helpers.fleet_post_destinations import send_group_post

    now = timezone.now().astimezone(dt_timezone.utc)
    today = now.date()
    groups = (
        TribeGroup.objects.filter(
            roundup_enabled=True,
            roundup_hour__lte=now.hour,
            # An archived group, or one with fleets switched off, posts none.
            is_active=True,
            tribe__is_active=True,
            fleets_enabled=True,
        )
        .exclude(roundup_last_sent_on=today)
        .select_related("tribe")
    )
    sent = 0
    for group in groups:
        try:
            # The day is marked before the post is queued (on commit), so a
            # crash between the two never posts the roundup twice.
            with transaction.atomic():
                fleets = roundup_fleets(group, today)
                payload = build_roundup_payload(group, fleets, today)
                # Corporation channels get only the fleets open to the
                # alliance; members-only ones stay in the group's channel.
                open_fleets = [f for f in fleets if f.open_to_alliance]
                group.roundup_last_sent_on = today
                group.save(update_fields=["roundup_last_sent_on"])
                context = f"group {group.id} fleet roundup"
                if payload is not None:
                    same = len(open_fleets) == len(fleets)
                    send_group_post(
                        group, "roundup", payload, context, to_follows=same
                    )
                    if not same and open_fleets:
                        send_group_post(
                            group,
                            "roundup",
                            build_roundup_payload(group, open_fleets, today),
                            context,
                            to_group=False,
                        )
                    sent += 1
        except Exception:  # pylint: disable=broad-exception-caught
            # One bad group never costs the others their roundup; it is
            # retried next hour.
            logger.exception("Fleet roundup failed for group %s", group.id)
    return sent


SYNC_RANK_ROLE_MAX_RETRIES = 6


@app.task(
    bind=True, ignore_result=True, max_retries=SYNC_RANK_ROLE_MAX_RETRIES
)
def sync_rank_role(self, group_id: int, user_ids: list[int]):
    """Queued after a rank gains or loses its Discord role (#3001).

    Pilots Discord refuses are retried on their own with backoff (1, 2, 4
    ... 32 minutes, about an hour in all). Until a removal succeeds the
    pilot keeps the auth group (fail-closed), so the retry is what takes a
    removed rank's role and permissions off them."""
    failed = sync_rank_role_for_users(group_id, user_ids)
    if not failed:
        return
    if self.request.retries >= SYNC_RANK_ROLE_MAX_RETRIES:
        logger.error(
            "Gave up syncing rank role %s for users %s", group_id, failed
        )
        return
    raise self.retry(
        args=(group_id, failed), countdown=60 * 2**self.request.retries
    )
