"""Keep the feed watching every campaign system.

The activity feed only stores killmails for systems on its monitored list, so
a campaign system that is not on that list would silently produce no kills.
Adding a system to a campaign adds it to the feed; retiring the last live
campaign for a system turns campaign-sourced rows back off.

Also fills a default arc when an FW objective has a goal but no arc yet, so
operators configuring from the campaign change page still get week targets.

And keeps the campaign's Discord current (``services.discord_posts``): fleet
and timer changes refresh the boards, a campaign fleet starting pings, and a
coordinator or role holder who signs in late gets their invite DM, and
linking Discord queues a role sync for the campaigns waiting on them.

And keeps the campaign's deployment theater in the feed current
(``services.deployments``) when its status, systems or areas change.

And cancels an allied FC's pending fleets once they can't host them: their
FC role is removed (the Discord sync included) or the campaign is over
(``fleets.helpers.ally_fleets.cancel_orphaned_ally_fleets``), and refreshes
the alliance #schedule when a campaign's status or disclosure changes, since
allied fleets without an audience are listed there only while it runs.

And keeps the titles of the campaign's battle reports matched to its
disclosure (``services.battle_report_link.retitle_reports``).
"""

from __future__ import annotations

import logging

from django.db import transaction
from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver
from django.utils import timezone

from campaigns.helpers import ensure_default_arc, fill_system_name_from_feed
from campaigns.models import (
    Campaign,
    CampaignArea,
    CampaignRole,
    CampaignRoleMember,
    CampaignStructure,
    CampaignSystem,
    CampaignDiscordLink,
)
from campaigns.services import (
    battle_report_link,
    coordinators,
    deployments,
    discord_posts,
    forwarding_rules,
    roles,
)
from campaigns.services import structures as structure_service
from discord.forwarding.queue import TIMERBOARD, queue_boards
from discord.models import DiscordUser
from eveonline.models import EveCharacter
from fleets.helpers.ally_fleets import (
    OPEN_STATUSES,
    cancel_orphaned_ally_fleets,
)
from fleets.models import EveFleet
from structures.models import EveStructureTimer

logger = logging.getLogger(__name__)


@receiver(
    post_save,
    sender=CampaignSystem,
    dispatch_uid="campaigns_monitor_system",
)
def monitor_campaign_system(sender, instance: CampaignSystem, **kwargs):
    if instance.retired_at is not None:
        structure_service.deactivate_unused_campaign_monitors(
            instance.solar_system_id
        )
        return

    structure_service.ensure_feed_monitoring(
        instance.solar_system_id, instance.name
    )


@receiver(
    post_save,
    sender=CampaignSystem,
    dispatch_uid="campaigns_default_arc",
)
def default_arc_for_fw_system(sender, instance: CampaignSystem, **kwargs):
    updated_fields = []
    if fill_system_name_from_feed(instance):
        updated_fields.append("name")
    if updated_fields:
        # Avoid recursion: update_fields-only save still fires post_save, but
        # fill_system_name_from_feed is a no-op once the name is set.
        CampaignSystem.objects.filter(pk=instance.pk).update(
            name=instance.name
        )
    ensure_default_arc(instance)


# --- Campaign Discord (services.discord_posts) ---------------------------


def _refresh_boards(campaign_ids, kind: str) -> None:
    for campaign in Campaign.objects.filter(
        id__in=[cid for cid in campaign_ids if cid]
    ):
        if discord_posts.has_board(campaign, kind):
            discord_posts.queue_board_refresh(campaign.id, kind)


@receiver(pre_save, sender=EveFleet, dispatch_uid="campaigns_fleet_before")
def remember_fleet_before(sender, instance: EveFleet, **kwargs):
    old = (
        EveFleet.objects.filter(pk=instance.pk)
        .values("campaign_id", "status")
        .first()
        if instance.pk
        else None
    )
    instance.campaign_before = old or {}


@receiver(post_save, sender=EveFleet, dispatch_uid="campaigns_fleet_discord")
def campaign_fleet_discord(sender, instance: EveFleet, created, **kwargs):
    """Refresh the fleet schedules the fleet is on (or just left), and ping
    when a campaign fleet starts forming."""
    before = getattr(instance, "campaign_before", {}) or {}
    campaign_ids = {instance.campaign_id, before.get("campaign_id")}
    if not any(campaign_ids):
        return
    _refresh_boards(campaign_ids, discord_posts.SCHEDULE)
    started = instance.status == "active" and before.get("status") != "active"
    if started and instance.campaign_id:
        # pylint: disable-next=import-outside-toplevel
        from fleets.helpers.start_ping_router import route_start_ping

        route_start_ping(instance, campaign_only=True)


@receiver(post_delete, sender=EveFleet, dispatch_uid="campaigns_fleet_deleted")
def campaign_fleet_deleted(sender, instance: EveFleet, **kwargs):
    if instance.campaign_id:
        _refresh_boards({instance.campaign_id}, discord_posts.SCHEDULE)


@receiver(
    post_save, sender=EveStructureTimer, dispatch_uid="campaigns_timer_board"
)
@receiver(
    post_delete,
    sender=EveStructureTimer,
    dispatch_uid="campaigns_timer_board_deleted",
)
def timer_changed(sender, instance, **kwargs):
    """An alliance board shows every timer, so a campaign isn't needed."""
    queue_boards(TIMERBOARD)


@receiver(
    post_save, sender=EveCharacter, dispatch_uid="campaigns_coordinator_dm"
)
def notify_new_coordinator_owner(sender, instance: EveCharacter, **kwargs):
    """Someone signed in with a character invited as a coordinator, or
    given a campaign role, before they were on the site: send them the
    invite DM now."""
    if not instance.user_id:
        return
    coordinators.notify_pending(instance)
    roles.notify_pending(instance)


@receiver(
    post_save, sender=DiscordUser, dispatch_uid="campaigns_role_link_sync"
)
def sync_roles_on_discord_link(
    sender, instance: DiscordUser, created, **kwargs
):
    """Someone linked Discord: sync the campaigns where they hold a role
    added on the site, so they get the Discord role now rather than at the
    next 15-minute sync. Never breaks the link."""
    if not created:
        return
    try:
        roles.queue_syncs_for(instance.user)
    except Exception:  # pylint: disable=broad-except
        logger.warning(
            "Could not queue role syncs for Discord %s", instance.id
        )


# --- Allied fleets (docs/campaigns/ally-fleets.md) -------------------------


def _cancel_orphaned_after_commit(campaign_id: int) -> None:
    """After the transaction (a role sync rewrites members in one), so only
    FCs who are really gone lose their fleets."""

    def run():
        campaign = Campaign.objects.filter(id=campaign_id).first()
        if campaign is not None:
            cancel_orphaned_ally_fleets(campaign)

    transaction.on_commit(run)


@receiver(
    post_delete,
    sender=CampaignRoleMember,
    dispatch_uid="campaigns_role_member_ally_fleets",
)
def role_member_removed(sender, instance: CampaignRoleMember, **kwargs):
    campaign_id = (
        CampaignRole.objects.filter(pk=instance.role_id)
        .values_list("campaign_id", flat=True)
        .first()
    )
    if campaign_id is not None:
        _cancel_orphaned_after_commit(campaign_id)


@receiver(
    pre_save, sender=Campaign, dispatch_uid="campaigns_schedule_fields_before"
)
def remember_schedule_fields(sender, instance: Campaign, **kwargs):
    instance.schedule_fields_before = (
        Campaign.objects.filter(pk=instance.pk)
        .values_list("status", "undisclosed")
        .first()
        if instance.pk
        else None
    )


@receiver(
    post_save, sender=Campaign, dispatch_uid="campaigns_alliance_schedule"
)
def campaign_alliance_schedule(sender, instance: Campaign, created, **kwargs):
    """Allied fleets without an audience are on the alliance #schedule only
    while their campaign runs and is disclosed
    (``fleets.helpers.ally_fleets.on_schedule_without_audience``): refresh
    it when the status or disclosure changes."""
    before = getattr(instance, "schedule_fields_before", None)
    if created or before is None:
        return
    if tuple(before) == (instance.status, instance.undisclosed):
        return
    if instance.ally_fleet_audience_id is not None:
        return
    if not EveFleet.objects.filter(
        campaign=instance, ally_fleet=True, start_time__gte=timezone.now()
    ).exists():
        return
    # pylint: disable-next=import-outside-toplevel
    from fleets.tasks import queue_fleet_schedule_refresh

    queue_fleet_schedule_refresh()


@receiver(
    post_save, sender=Campaign, dispatch_uid="campaigns_battle_report_titles"
)
def campaign_battle_report_titles(
    sender, instance: Campaign, created, **kwargs
):
    before = getattr(instance, "schedule_fields_before", None)
    if created or before is None or before[1] == instance.undisclosed:
        return
    battle_report_link.retitle_reports(instance)


@receiver(
    post_save, sender=Campaign, dispatch_uid="campaigns_closed_ally_fleets"
)
def campaign_closed(sender, instance: Campaign, created, **kwargs):
    if not created and instance.status not in OPEN_STATUSES:
        _cancel_orphaned_after_commit(instance.id)


def _sync_deployment_after_commit(campaign_id: int) -> None:
    def run():
        campaign = Campaign.objects.filter(id=campaign_id).first()
        if campaign is not None:
            deployments.sync_deployment(campaign)

    # robust: a failed sync must not fail the save; the 10-minute sweep
    # retries it.
    transaction.on_commit(run, robust=True)


@receiver(post_save, sender=Campaign, dispatch_uid="campaigns_deployment")
def campaign_deployment(sender, instance: Campaign, **kwargs):
    _sync_deployment_after_commit(instance.id)


@receiver(
    post_save, sender=CampaignArea, dispatch_uid="campaigns_area_deployment"
)
@receiver(
    post_delete,
    sender=CampaignArea,
    dispatch_uid="campaigns_area_deployment_deleted",
)
@receiver(
    post_save,
    sender=CampaignSystem,
    dispatch_uid="campaigns_system_deployment",
)
@receiver(
    post_save,
    sender=CampaignStructure,
    dispatch_uid="campaigns_structure_deployment",
)
@receiver(
    post_delete,
    sender=CampaignStructure,
    dispatch_uid="campaigns_structure_deployment_deleted",
)
def theater_changed(sender, instance, **kwargs):
    _sync_deployment_after_commit(instance.campaign_id)


@receiver(
    post_save, sender=Campaign, dispatch_uid="campaigns_forwarding_rules"
)
def campaign_forwarding_rules(
    sender, instance: Campaign, update_fields=None, **kwargs
):
    # A save of other fields may come from an instance read before the
    # channels were last picked.
    if forwarding_rules.saves_channels(
        update_fields, forwarding_rules.CAMPAIGN_FIELDS
    ):
        forwarding_rules.sync_campaign(instance)


@receiver(
    post_save,
    sender=CampaignDiscordLink,
    dispatch_uid="campaigns_link_forwarding_rules",
)
def link_forwarding_rules(
    sender, instance: CampaignDiscordLink, update_fields=None, **kwargs
):
    if forwarding_rules.saves_channels(
        update_fields, forwarding_rules.LINK_FIELDS
    ):
        forwarding_rules.sync_link(instance)
