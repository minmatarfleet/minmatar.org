"""Small shared helpers: campaign days, weeks and character/user resolution.

Campaign days and weeks are their own calendar (days roll over at 11:00
UTC, weeks open on Thursday). Plain EVE-time days and months live in
``app.eve_time``.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from datetime import timezone as datetime_timezone

from django.db.models import Q
from django.utils import timezone

from app.errors import ErrorResponse
from campaigns.models import (
    COUNTING_STATUSES,
    DAY_BOUNDARY_HOUR,
    Campaign,
    CampaignStatus,
    CampaignSystemArc,
    SystemGoal,
)
from eveonline.models import EveCharacter
from feed.models import FeedMonitoredSystem
from groups.helpers.feature_access import pilots_given_feature

# Who counts in campaigns, and may report from one. The code predates
# counting everyone: pilots used to enlist per campaign.
TAKE_PART_FEATURE = "campaigns.enlist"


def campaign_day(moment: datetime | None = None) -> date:
    """The campaign day a moment falls in. Days roll over at 11:00 UTC."""
    moment = moment or timezone.now()
    moment = moment.astimezone(datetime_timezone.utc)
    if moment.hour < DAY_BOUNDARY_HOUR:
        return (moment - timedelta(days=1)).date()
    return moment.date()


def week_start_for(day: date) -> date:
    """The Thursday that opened the campaign week containing ``day``."""
    # Monday is 0, Thursday is 3.
    return day - timedelta(days=(day.weekday() - 3) % 7)


def campaign_week_start(moment: datetime | None = None) -> date:
    """The Thursday that opened the campaign week containing ``moment``."""
    return week_start_for(campaign_day(moment))


def campaign_has_ended(
    campaign: Campaign, moment: datetime | None = None
) -> bool:
    """Completed or archived, or past its end even before the lifecycle
    task has caught up."""
    moment = moment or timezone.now()
    return (
        campaign.status in (CampaignStatus.COMPLETED, CampaignStatus.ARCHIVED)
        or campaign.end_at <= moment
    )


def campaign_clock(campaign: Campaign, moment: datetime | None = None):
    """The moment the campaign's numbers are read at: now while it runs,
    the moment it ended once it is over, so a finished campaign keeps
    showing its final state instead of an empty current week."""
    moment = moment or timezone.now()
    return min(moment, campaign.end_at)


def campaign_first_week(campaign: Campaign) -> date:
    """The Thursday that opened the week the campaign started in."""
    return week_start_for(campaign_day(campaign.start_at))


def campaign_last_week(campaign: Campaign) -> date:
    """The Thursday that opened the campaign's last week.

    An end exactly on the 11:00 Thursday rollover closes the week before;
    it does not open a new week with nothing in it.
    """
    return week_start_for(
        campaign_day(campaign.end_at - timedelta(microseconds=1))
    )


def campaign_week(campaign: Campaign, moment: datetime | None = None) -> date:
    """The campaign week to report on: this week while it runs, its last
    week once it is over, its first before it starts."""
    current = campaign_week_start(moment)
    last = max(campaign_first_week(campaign), campaign_last_week(campaign))
    return min(last, max(campaign_first_week(campaign), current))


def day_bounds(day: date) -> tuple[datetime, datetime]:
    """UTC datetimes that open and close a campaign day."""
    start = datetime(
        day.year,
        day.month,
        day.day,
        DAY_BOUNDARY_HOUR,
        tzinfo=datetime_timezone.utc,
    )
    return start, start + timedelta(days=1)


def week_bounds(week_start: date) -> tuple[datetime, datetime]:
    start, _ = day_bounds(week_start)
    return start, start + timedelta(days=7)


def counting_campaigns(
    solar_system_id: int, moment: datetime, kill_scope: bool = False
):
    """Campaigns that should count activity in a system at a moment.

    Scheduled campaigns count too: a campaign is created before it starts so
    the ingest hook is already live, and the plan forbids backfilling.

    A campaign matches when the system is listed as an FW objective, or when
    a structure under recon sits in that system (ops theaters alone do not
    score ship kills; citadel grids still match via structures).

    ``kill_scope`` is for killmails: a campaign with the Destruction feature
    also matches in any of its systems and anywhere inside its areas
    (services/kill_scope.py).
    """
    # pylint: disable=import-outside-toplevel
    from campaigns.services.kill_scope import in_area

    counting = Campaign.objects.filter(
        status__in=COUNTING_STATUSES,
        start_at__lte=moment,
        end_at__gte=moment,
    )
    match = Q(
        systems__solar_system_id=solar_system_id,
        systems__retired_at__isnull=True,
        systems__is_fw_objective=True,
    ) | Q(structures__solar_system_id=solar_system_id)
    if kill_scope:
        match |= Q(
            destruction_enabled=True,
            systems__solar_system_id=solar_system_id,
            systems__retired_at__isnull=True,
        )
    matched = counting.filter(match).distinct()
    if not kill_scope:
        return matched
    ids = set(matched.values_list("id", flat=True))
    for campaign in (
        counting.filter(destruction_enabled=True)
        .exclude(id__in=ids)
        .prefetch_related("areas")
    ):
        if in_area(campaign, solar_system_id):
            ids.add(campaign.id)
    return Campaign.objects.filter(id__in=ids)


class CampaignPilots:
    """Whose activity counts: every character of every pilot who may take
    part in campaigns (``campaigns.enlist``, the Alliance). Nobody signs up.

    Attribution runs per killmail, so a sweep loads this once and asks it in
    memory. For one mail, pass its ``character_ids`` and only those load.
    """

    def __init__(self, character_ids=None):
        characters = EveCharacter.objects.filter(
            user__isnull=False, esi_deleted=False
        )
        among = None
        if character_ids is not None:
            characters = characters.filter(
                character_id__in=[pk for pk in character_ids if pk]
            )
            among = set(characters.values_list("user_id", flat=True))
            if not among:
                self._users: dict[int, int] = {}
                return
        self._users = dict(
            characters.filter(
                user_id__in=pilots_given_feature(TAKE_PART_FEATURE, among)
            ).values_list("character_id", "user_id")
        )

    def user_for(self, character_id: int | None) -> int | None:
        """The id of the pilot this character counts for, or None."""
        return self._users.get(character_id)

    def resolve(self, character_ids) -> dict[int, int]:
        """``{character_id: user_id}`` for the characters on one killmail."""
        return {
            character_id: self._users[character_id]
            for character_id in character_ids
            if character_id in self._users
        }

    def __bool__(self) -> bool:
        return bool(self._users)


def resolve_attachable_campaign(campaign_id, user=None):
    """Resolve an optional campaign id for fleets, orders, posts, timers.

    An undisclosed campaign takes attachments only from people who may see
    it; to anyone else it does not exist. Errors never spell its slug.

    Returns the campaign, ``None`` when no id was given, or a Ninja
    ``(status, ErrorResponse)`` tuple when the id is unknown or the campaign
    is not open for attachment (scheduled or active only).
    """
    if not campaign_id:
        return None

    campaign = Campaign.objects.filter(id=campaign_id).first()
    if not campaign:
        return 400, ErrorResponse.new(f"No campaign with id {campaign_id}")
    if campaign.undisclosed and not _sees_details(user, campaign):
        return 400, ErrorResponse.new(f"No campaign with id {campaign_id}")
    if campaign.status not in (
        CampaignStatus.SCHEDULED,
        CampaignStatus.ACTIVE,
    ):
        return 400, ErrorResponse.new(
            f"Campaign {campaign_id} is {campaign.status}"
        )
    return campaign


def _sees_details(user, campaign) -> bool:
    # pylint: disable-next=import-outside-toplevel
    from campaigns.services.disclosure import sees_details

    return user is not None and sees_details(user, campaign)


def fill_system_name_from_feed(campaign_system) -> bool:
    """Fill blank names from FeedMonitoredSystem when the id is known."""
    if campaign_system.name and campaign_system.name.strip():
        return False
    if not campaign_system.solar_system_id:
        return False

    known = (
        FeedMonitoredSystem.objects.filter(
            solar_system_id=campaign_system.solar_system_id
        )
        .values_list("name", flat=True)
        .first()
    )
    if not known:
        return False
    campaign_system.name = known
    return True


def ensure_default_arc(campaign_system) -> bool:
    """Create a one-shot arc when an FW objective system has a goal but no arc.

    Operators set goal/role on the campaign change page; arcs live one click
    deeper. Without an arc, advantage week targets never appear. This fills
    the gap with the same defaults seed commands use.
    """
    if not campaign_system.is_fw_objective:
        return False
    if campaign_system.goal in (SystemGoal.NONE, SystemGoal.RECON, ""):
        return False
    if CampaignSystemArc.objects.filter(
        campaign_system_id=campaign_system.pk
    ).exists():
        return False

    target_state = (
        "hold" if campaign_system.goal == SystemGoal.HOLD else "flip"
    )
    CampaignSystemArc.objects.create(
        campaign_system=campaign_system,
        target_state=target_state,
        due_at=campaign_system.campaign.end_at,
        contest_ceiling=25.0,
        advantage_floor=10.0,
    )
    return True
