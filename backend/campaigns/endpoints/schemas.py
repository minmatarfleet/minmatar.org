"""Response and request shapes for the campaigns API."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal, Optional

from ninja import Schema
from pydantic import Field

from timezones.schemas import TimezoneTag


class CampaignSystemSummary(Schema):
    id: int
    name: str
    solar_system_id: int
    role: str
    goal: str
    priority: str = "medium"
    is_fw_objective: bool = True
    contested_percent: float | None = None
    contested_change_24h: float | None = None
    victory_points: int | None = None
    victory_points_threshold: int | None = None
    operational_state: str = "unknown"
    contested_updated_at: datetime | None = None
    advantage_updated_at: datetime | None = None
    occupier_faction_id: int | None = None
    owner_faction_id: int | None = None
    advantage_basis: str = "unknown"
    advantage_source: str = "pilot"
    advantage_our_pct: float | None = None
    advantage_enemy_pct: float | None = None
    advantage_net_pct: float | None = None
    advantage_age_minutes: int | None = None
    advantage_is_stale: bool = True
    kills_24h: int = 0
    losses_24h: int = 0
    kills_change_24h: int = 0
    trend: list[dict] = []
    status_chip: str = "holding"


class CampaignAreaOut(Schema):
    id: int
    scope: str
    name: str
    constellation_id: int | None = None
    region_id: int | None = None
    goal: str = "recon"
    priority: str = "medium"


class CampaignPartyOut(Schema):
    id: int
    name: str
    ticker: str = ""
    kind: str = "alliance"
    side: str = "enemy"
    character_id: int | None = None
    corporation_id: int | None = None
    alliance_id: int | None = None
    faction_id: int | None = None


class CampaignPhaseOut(Schema):
    """One step of the Overview's timeline. The last one is the campaign
    itself (campaign_dates), on the campaign's own start and end."""

    title: str
    description: str = ""
    start_at: datetime
    end_at: datetime
    campaign_dates: bool = False


class CampaignPhaseIn(Schema):
    """A phase that led up to the campaign, as Settings saves it."""

    title: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=300)
    start_at: datetime
    end_at: datetime


class CampaignFittingOut(Schema):
    id: int
    fitting_id: int
    name: str
    ship_name: str = ""
    role_label: str = ""
    srp_eligible: bool = True
    enabled: bool = True
    ship_id: int | None = None
    doctrine_id: int | None = None
    doctrine_name: str = ""
    order: int = 0


class CampaignStructureOut(Schema):
    id: int
    name: str
    structure_type: str
    type_id: int | None = None
    solar_system_id: int
    system_name: str
    corporation_id: int | None = None
    corporation_name: str = ""
    alliance_id: int | None = None
    alliance_name: str = ""
    related_alliance_id: int | None = None
    related_alliance_name: str = ""
    owner_alliance_id: int | None = None
    owner_alliance_ticker: str = ""
    affiliation: str = "neutral"
    status: str
    source: str
    fitting: str = ""
    reinforce_hour: int | None = None
    timer_id: int | None = None
    timer_at: datetime | None = None
    destroyed_at: datetime | None = None
    killmail_id: int | None = None


class CampaignListItem(Schema):
    id: int
    slug: str
    name: str
    # Managers and coordinators only; everyone else gets an Upcoming
    # Campaign with only its start time (slug is then the public key).
    undisclosed: bool = False
    short_code: str
    tagline: str = ""
    kind: str = "faction_warfare"
    status: str
    start_at: datetime
    end_at: datetime
    cover_image_url: str = ""
    systems: list[CampaignSystemSummary] = []
    areas: list[CampaignAreaOut] = []
    parties: list[CampaignPartyOut] = []
    structures_remaining: int = 0
    structures_destroyed: int = 0
    next_timer_at: datetime | None = None
    enlisted: int = 0
    kills: int = 0
    isk_destroyed: int = 0
    is_enlisted: bool = False


class CampaignTotals(Schema):
    enlisted: int = 0
    kills: int = 0
    losses: int = 0
    isk_destroyed: int = 0
    isk_lost: int = 0
    complexes: int = 0
    advantage_sites: int = 0
    advantage_generated: float = 0
    structure_kills: int = 0
    capital_kills: int = 0
    structures_destroyed: int = 0
    structures_remaining: int = 0
    active_today: int = 0


class CampaignFeatures(Schema):
    """Which parts of the campaign page show. See models.CAMPAIGN_FEATURES."""

    weekly_progress: bool = True
    structures: bool = False
    timers: bool = False
    theater: bool = True
    fleets: bool = True
    destruction: bool = False
    pilots: bool = True
    projects: bool = True


class CampaignFeaturesPatch(Schema):
    weekly_progress: bool | None = None
    structures: bool | None = None
    timers: bool | None = None
    theater: bool | None = None
    fleets: bool | None = None
    destruction: bool | None = None
    pilots: bool | None = None
    projects: bool | None = None


class CampaignDetail(Schema):
    id: int
    slug: str
    name: str
    undisclosed: bool = False
    # True when this viewer gets only the Upcoming Campaign view.
    redacted: bool = False
    # manager, coordinator or member.
    viewer_role: str = "member"
    # Managers only: a timers or fleet pings channel is picked.
    coordination_ready: bool = False
    # Coordinators only: the parts of the campaign shared with them.
    coordinator_scopes: list[str] = []
    # The post pinned first in the Overview's news, if any.
    pinned_post_id: int | None = None
    # Managers and the campaigns.content feature (Thinkspeak): attach,
    # detach and pin the campaign's posts.
    can_manage_content: bool = False
    # The campaign roles this viewer holds: coordinator, fc, diplomat, recon.
    viewer_roles: list[str] = []
    # True when this viewer reads the campaign because their alliance,
    # corporation or character is on its Ally side.
    viewer_ally: bool = False
    # What this viewer may change: sides, structures, timers, roles (all of
    # them for managers).
    can_edit: list[str] = []
    # Anyone taking part in the campaign adds timers to it on the website
    # (disclosure.may_add_timer); no campaign role needed.
    can_add_timer: bool = False
    # The Overview's timeline, oldest first; empty when none is set.
    phases: list[CampaignPhaseOut] = []
    # The notice the Overview shows each visitor once (empty: none).
    notice_title: str = ""
    notice_md: str = ""
    short_code: str
    tagline: str = ""
    description_md: str = ""
    cover_image_url: str = ""
    kind: str = "faction_warfare"
    status: str
    start_at: datetime
    end_at: datetime
    commander_order_text: str = ""
    commander_order_is_draft: bool = True
    systems: list[CampaignSystemSummary] = []
    areas: list[CampaignAreaOut] = []
    parties: list[CampaignPartyOut] = []
    structures: list[CampaignStructureOut] = []
    fittings: list[CampaignFittingOut] = []
    totals: CampaignTotals
    is_enlisted: bool = False
    characters_included: int = 0
    characters_tracked: int = 0
    standing_fleet_up: bool = False
    standing_fleet_members: int = 0
    standing_fleet_boss: str | None = None
    features: CampaignFeatures = CampaignFeatures()
    paused_at: datetime | None = None


class CampaignTimerOut(Schema):
    """One row of the campaign timerboard."""

    id: int
    name: str
    structure_type: str
    type_name: str
    type_id: int | None = None
    system: str
    state: str
    # Chevrons filled (1-3: shield, armor, hull) and whether it is the kill.
    stage: int
    final: bool
    at: datetime
    alliance_id: int | None = None
    alliance_ticker: str = ""
    done: bool = False
    outcome: Literal["destroyed", "survived", "passed"]
    # The party that sent it with a timer API token; empty for our own.
    submitted_by: str = ""


class CampaignDestructionRow(Schema):
    killmail_id: int
    killmail_time: datetime
    type_id: int | None = None
    # The structure's name when the kill was a campaign structure, else
    # the ship type.
    name: str = ""
    type_name: str = ""
    alliance_id: int | None = None
    alliance_ticker: str = ""
    isk_value: int = 0
    is_structure: bool = False


class CampaignDestructionOut(Schema):
    isk_destroyed_week: int = 0
    structures_destroyed: int = 0
    biggest_kill_isk: int = 0
    rows: list[CampaignDestructionRow] = []


class CoordinationServerOut(Schema):
    # Discord snowflakes are strings: they do not fit a JavaScript number.
    id: str
    name: str
    is_primary: bool = False
    # The bot holds Administrator there, as of the last role snapshot.
    is_administrator: bool = False


class CoordinationChannelOut(Schema):
    id: str
    name: str


class CampaignDiscordLinkOut(Schema):
    """Another server a coordinator forwards the campaign's pings to."""

    id: int
    guild_id: str
    guild_name: str = ""
    timers_channel_id: str | None = None
    fleets_channel_id: str | None = None
    intel_channel_id: str | None = None
    schedule_channel_id: str | None = None
    linked_by: str = ""
    channels: list[CoordinationChannelOut] = []
    channels_unavailable: bool = False
    # The newest post in any of its channels, and whether one didn't arrive.
    last_posted_at: datetime | None = None
    post_failed: bool = False


class CampaignCoordinationOut(Schema):
    """The campaign's coordination Discord (admins only)."""

    guild_id: str | None = None
    guild_name: str = ""
    # No server stored: the campaign runs from ours.
    is_default: bool = True
    timers_channel_id: str | None = None
    fleets_channel_id: str | None = None
    intel_channel_id: str | None = None
    schedule_channel_id: str | None = None
    servers: list[CoordinationServerOut] = []
    channels: list[CoordinationChannelOut] = []
    channels_unavailable: bool = False
    # API path that adds the bot to a server (the page adds ?token=).
    invite_url: str = ""
    link_url: str = ""
    links: list[CampaignDiscordLinkOut] = []


class CampaignCoordinationRequest(Schema):
    guild_id: str | None = None
    # timers: the timerboard message; fleets: @everyone fleet pings;
    # intel: new structures and timers; schedule: the fleet schedule.
    timers_channel_id: str | None = None
    fleets_channel_id: str | None = None
    intel_channel_id: str | None = None
    schedule_channel_id: str | None = None


class CampaignDiscordLinkRequest(Schema):
    timers_channel_id: str | None = None
    fleets_channel_id: str | None = None
    intel_channel_id: str | None = None
    schedule_channel_id: str | None = None


class CampaignCoordinatorOut(Schema):
    id: int
    character_id: int
    character_name: str
    corporation_name: str = ""
    alliance_name: str = ""
    # The character belongs to someone on the site.
    signed_in: bool = False
    discord_servers: list[str] = []


class CampaignRoleMemberOut(Schema):
    id: int
    # discord: from the coordination server. site: added by character,
    # waiting for its owner to link Discord.
    source: str
    discord_user_id: Optional[str] = None
    discord_name: str = ""
    character_id: Optional[int] = None
    character_name: str = ""
    corporation_name: str = ""
    alliance_name: str = ""
    # A Discord account linked to someone on the site.
    signed_in: bool = False
    # Known to be on the coordination server (holds the role there, or is
    # in the cached member list). False when we can't tell.
    on_server: bool = False
    # Someone on the site owns the character, so the invite DM can go out.
    can_invite: bool = False
    # When the invite DM last went out.
    invited_at: Optional[datetime] = None
    # Why Discord refused to give this pending holder the role (the bot's
    # role is below it, no Manage Roles). Empty while nothing failed.
    grant_error: Optional[str] = None


class CampaignRoleOut(Schema):
    kind: str
    label: str
    discord_role_id: Optional[str] = None
    discord_role_name: str = ""
    synced_at: Optional[datetime] = None
    sync_error: str = ""
    reads: list[str] = []
    edits: list[str] = []
    members: list[CampaignRoleMemberOut] = []


class DiscordRoleOption(Schema):
    id: str
    name: str


class CampaignRolesOut(Schema):
    roles: list[CampaignRoleOut]
    # Managers and Coordinators: add and remove role holders, sync now.
    can_change: bool = False
    # Managers: point a role at another Discord role.
    can_map: bool = False
    # Managers only: the coordination server's roles, for the picker.
    discord_roles: list[DiscordRoleOption] = []
    # From "Re-invite" only: whether the holder was given the Discord role
    # there and then. Null from every other endpoint.
    granted: Optional[bool] = None


class CampaignRoleAdd(Schema):
    # The character to add. With ``discord_user_id``, overrides the
    # character suggested for that server member; may be left out then.
    character_name: str = Field(default="", max_length=255)
    # A member of the coordination server, from the suggestions.
    discord_user_id: Optional[str] = None


class CampaignRoleSuggestionOut(Schema):
    discord_user_id: str
    discord_name: str = ""
    # The guessed character, if any.
    character_id: Optional[int] = None
    character_name: str = ""
    corporation_name: str = ""
    alliance_name: str = ""
    # How the character was found: linked (their Discord is linked on the
    # site), site (a name matches a character on the site), esi (a name is
    # an EVE character), or empty (no guess).
    match: str = ""
    # The ticker in their server name ("[FRONT] Aiel" -> "FRONT"), and
    # whether the guessed character's corporation or alliance has it:
    # match, mismatch (likely a name twin: name the character to invite),
    # or empty.
    tag: str = ""
    tag_check: str = ""
    avatar_url: str = ""
    # Roles they already hold on this campaign.
    roles: list[str] = []


class CampaignRoleSuggestionsOut(Schema):
    # False when the campaign has no coordination server of its own or
    # Discord would not list its members.
    available: bool
    own_server: bool = False
    members: list[CampaignRoleSuggestionOut] = []


class CampaignRoleMap(Schema):
    discord_role_id: Optional[str] = None


class CampaignCoordinatorInvite(Schema):
    character_name: str = Field(min_length=3, max_length=255)


class CampaignDoctrineOut(Schema):
    id: int
    doctrine_id: int
    name: str


class CampaignDoctrineAttach(Schema):
    doctrine_id: int


class CampaignFittingToggle(Schema):
    enabled: bool


class CampaignDoctrinesOut(Schema):
    doctrines: list[CampaignDoctrineOut] = []
    fittings: list[CampaignFittingOut] = []


class RightNow(Schema):
    active_pilots: int = 0
    system_heat: int = 0
    hostile_gangs: list[dict] = []
    standing_fleet_up: bool = False
    standing_fleet_members: int = 0
    standing_fleet_boss: str | None = None
    gangs_forming: list[dict] = []
    my_orders_done: int = 0
    my_orders_total: int = 0
    ticker: list[dict] = []


class WeekTargetOut(Schema):
    id: int
    system: str
    system_id: int
    goal: str
    metric: str
    target: float
    progress: float
    pace_expected: float
    baseline: float = 0
    pace: str
    proposed: bool
    last_week_actual: float = 0
    days_under_line: int = 0
    projected_arc_date: date | None = None
    # The viewer's own contribution to this target this week.
    my_complexes: int = 0
    my_advantage_sites: int = 0
    my_readings: int = 0
    my_structures_reported: int = 0


class WeekSystemProgressOut(Schema):
    """Contested percent and victory points at week open and right now."""

    system: str
    system_id: int
    contested_start: float | None = None
    contested_now: float | None = None
    victory_points_start: int | None = None
    victory_points_now: int | None = None
    # Our advantage at week open and now, so a push can show whether ours rose.
    advantage_our_start: float | None = None
    advantage_our_now: float | None = None
    # "captured" or "lost" when the system changed hands this week.
    flipped: Literal["captured", "lost"] | None = None


class WeekObjectiveRowOut(Schema):
    """One row of the week's objectives, as the website table and the
    desktop window draw it (campaigns/services/objectives.py).

    Progress reads higher-is-better on 0-100. ``change_week`` is the move
    since the week opened (None when the system changed hands: ``flipped``
    says which way); ``change_24h`` is the last day's.
    """

    target_id: int | None = None
    system_id: int
    name: str
    solar_system_id: int
    priority: str = "medium"
    holder: Literal["minmatar", "amarr"] | None = None
    objective: Literal[
        "capture_complexes",
        "defend_complexes",
        "gain_advantage",
        "hold_advantage",
        "destroy_advantage",
        "report_structures",
    ]
    pace: Literal["behind", "on_pace", "ahead"] | None = None
    proposed: bool = False
    progress_percent: float | None = None
    change_week: float | None = None
    change_24h: float | None = None
    flipped: Literal["captured", "lost"] | None = None
    # The figures behind the bar, for its caption.
    contested_percent: float | None = None
    victory_points: int | None = None
    victory_points_threshold: int | None = None
    advantage_level: float | None = None
    structures_reported: float | None = None
    structures_target: float | None = None


class WeekPlan(Schema):
    week_start: date
    week_end: date | None = None
    week_index: int = 1
    week_count: int = 1
    day_index: int = 1
    # The campaign is over: the week is its last one, read as it ended.
    ended: bool = False
    targets: list[WeekTargetOut] = []
    progress: list[WeekSystemProgressOut] = []
    objective_rows: list[WeekObjectiveRowOut] = []
    commander_order_text: str = ""
    summary: dict = {}


class CampaignFleetOut(Schema):
    """One fleet attributed to the campaign and what it did."""

    id: int
    type: str
    description: str = ""
    objective: str = ""
    start_time: datetime | None = None
    status: str = "unknown"
    fleet_commander: str | None = None
    fleet_commander_id: int | None = None
    doctrine: str | None = None
    aar_link: str | None = None
    is_live: bool = False
    pilots: int = 0
    kills: int = 0
    losses: int = 0
    isk_destroyed: int = 0


class OrderOut(Schema):
    id: int
    kind: str
    label: str
    params: dict = {}
    system: str | None = None
    gap_share_pct: float = 0
    progress: float = 0
    completed: bool = False


class LeaderboardRow(Schema):
    rank: int
    user_id: int
    character_id: int | None = None
    character_name: str = ""
    value: float


class CorporationLeaderboardRow(Schema):
    rank: int
    corporation_id: int | None = None
    corporation_name: str = ""
    pilots: int = 0
    value: float


class KillmailOut(Schema):
    killmail_id: int
    killmail_time: datetime
    outcome: str
    solar_system_id: int
    victim_character_name: str = ""
    victim_character_id: int | None = None
    victim_corporation_id: int | None = None
    victim_alliance_id: int | None = None
    victim_faction_id: int | None = None
    victim_ship_type_id: int | None = None
    killer_character_id: int | None = None
    killer_character_name: str = ""
    killer_faction_id: int | None = None
    isk_value: int = 0
    enlisted_attacker_count: int = 0
    is_solo: bool = False
    is_structure: bool = False
    is_capital: bool = False
    structure_id: int | None = None


class SiteOut(Schema):
    id: int
    occurred_at: datetime
    site_kind: str
    amount_lp: int
    system: str
    character_id: int | None = None
    character_name: str = ""
    plex_class: str = ""
    # Scout / Small / Medium / Large / Open, without the NVY-5 variant noise.
    plex_size: str = ""
    confidence: str = ""


class AwardOut(Schema):
    code: str
    label: str
    scope: str
    week_start: date | None = None
    awarded_at: datetime
    character_id: int | None = None
    character_name: str = ""
    value: float | None = None
    metric: str = ""


class TimelineEvent(Schema):
    id: int
    kind: str
    occurred_at: datetime
    title: str
    body: str = ""
    side: str = "neutral"
    source: str = "campaign"
    system: str | None = None
    is_active: bool = False


class RosterRow(Schema):
    user_id: int
    primary_character: str = ""
    character_id: int | None = None
    corporation_id: int | None = None
    corporation_name: str = ""
    timezone: TimezoneTag = Field(default_factory=TimezoneTag)
    last_active_day: date | None = None
    characters_included: int = 0
    characters_tracked: int = 0
    kills: int = 0
    losses: int = 0
    isk_destroyed: int = 0
    complexes: int = 0
    advantage_sites: int = 0
    fleets_attended: int = 0


class RosterCorporation(Schema):
    corporation_id: int | None = None
    corporation_name: str = ""
    pilots: int = 0
    active_pilots: int = 0
    characters_included: int = 0
    kills: int = 0
    losses: int = 0
    isk_destroyed: int = 0
    complexes: int = 0
    advantage_sites: int = 0
    fleets_attended: int = 0
    last_active_day: date | None = None


class RosterTimezoneCount(Schema):
    # A timezone bracket (USTZ, EUTZ+, ...); None counts pilots with none.
    bracket: str | None = None
    pilots: int = 0


class Roster(Schema):
    pilots: list[RosterRow] = []
    corporations: list[RosterCorporation] = []
    coverage: list[dict] = []
    by_timezone: list[RosterTimezoneCount] = []


class CharacterReadiness(Schema):
    character_id: int
    character_name: str
    corporation_id: int | None = None
    # Empty when the corporation isn't in our database yet.
    corporation_name: str = ""
    is_primary: bool = False
    token_type: str = ""
    counts_for: str = ""
    state: str = "missing"
    included: bool = True
    action_url: str = ""
    # Same test as the account page's "Needs refresh": scopes a new login
    # would add, whether or not campaigns need them. Empty when up to date.
    refresh_labels: list[str] = []
    refresh_url: str = ""


class ReadinessOut(Schema):
    characters: list[CharacterReadiness] = []
    tracked: int = 0
    total: int = 0


class EnlistRequest(Schema):
    # The notify_* flags this used to accept are ignored: no campaign
    # notification reads them yet. Stored values stay on the enlistment.
    source: Literal["fleet_prompt", "gang_ping", "web", "admin"] = "web"
    digest_hour: int = Field(default=18, ge=0, le=23)


class EnlistResponse(Schema):
    enlisted: bool
    characters_included: int = 0
    characters_missing_scopes: list[str] = []
    token_chain_url: str = ""


class AdvantageRequest(Schema):
    our_pct: float = Field(ge=0, le=100)
    enemy_pct: float = Field(ge=0, le=100)


class AdvantageResponse(Schema):
    accepted: bool
    status: str
    our_pct: float | None = None
    enemy_pct: float | None = None
    net_pct: float | None = None


class GangRequest(Schema):
    # These land in a CampaignEvent title and body, both of which are bounded
    # columns, so they are bounded here rather than at the database.
    ships: str = Field(min_length=1, max_length=120)
    solar_system_id: int | None = None
    note: str = Field(default="", max_length=280)
    voice_channel_id: int | None = None


class CampaignCreateRequest(Schema):
    name: str = Field(min_length=1, max_length=128)
    slug: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=64)
    # Blank: derived from the name (initials), unique.
    short_code: str = Field(default="", pattern=r"^(?:[A-Za-z0-9]{2,12})?$")
    kind: Literal["faction_warfare", "strategic"] = "faction_warfare"
    tagline: str = Field(default="", max_length=200)
    description_md: str = ""
    start_at: datetime
    end_at: datetime
    system_ids: list[int] = []


class CampaignSystemPatch(Schema):
    is_fw_objective: bool | None = None
    goal: str | None = None
    role: str | None = None
    priority: str | None = None


class CampaignAreaCreateRequest(Schema):
    scope: Literal["constellation", "region"]
    name: str = Field(min_length=1, max_length=128)
    constellation_id: int | None = None
    region_id: int | None = None
    goal: str | None = None
    priority: str | None = None


class CampaignCreated(Schema):
    slug: str
    short_code: str
    name: str
    kind: str
    status: str
    systems: list[str] = []


class StructureAttachRequest(Schema):
    name: str = Field(min_length=1, max_length=255)
    structure_type: str = Field(min_length=1, max_length=64)
    system_name: str = Field(min_length=1, max_length=128)
    solar_system_id: int | None = None
    corporation_name: str = Field(default="", max_length=255)
    corporation_id: int | None = None
    alliance_name: str = Field(default="", max_length=255)
    alliance_id: int | None = None
    related_alliance_name: str = Field(default="", max_length=255)
    related_alliance_id: int | None = None
    selected_item_window: str = ""
    fitting: str = ""
    reinforce_hour: int | None = None
    # Optional live timer created alongside the recon row.
    timer_at: datetime | None = None
    timer_state: str | None = None
    # Set once the reporter saw that the owner is not one of the enemies
    # and still wants it on the campaign.
    confirm_not_enemy: bool = False


class StructureOwnerCheckRequest(Schema):
    system_name: str = Field(default="", max_length=128)
    solar_system_id: int | None = None
    corporation_name: str = Field(default="", max_length=255)
    corporation_id: int | None = None
    alliance_name: str = Field(default="", max_length=255)
    alliance_id: int | None = None


class StructureOwnerCheckOut(Schema):
    # hostile, friendly, neutral, or unknown (owner left out, or the
    # campaign has no enemies yet).
    side: str
    campaign_name: str
    owner_name: str
    ticker: str
    in_theater: bool
    needs_confirm: bool


class UniverseEntityMatch(Schema):
    id: int
    name: str
    ticker: str = ""
    kind: str


class PartyAttachRequest(Schema):
    name: str = Field(min_length=1, max_length=255)
    ticker: str = Field(default="", max_length=16)
    kind: str = "alliance"
    side: str = "enemy"
    character_id: int | None = None
    alliance_id: int | None = None
    corporation_id: int | None = None
    faction_id: int | None = None


class TimerAttachRequest(Schema):
    timer_id: int


class CommanderOrderRequest(Schema):
    text: str = Field(max_length=280)
    # Keep it for the managers until it is published.
    draft: bool = False


class WeekTargetPatch(Schema):
    target: float
    accept: bool = True


class CampaignOverlaySystem(Schema):
    system_id: int
    name: str
    solar_system_id: int
    priority: str = "medium"
    holder: Literal["minmatar", "amarr"] | None = None
    objective: str
    objective_label: str
    progress_percent: float | None = None
    # The bar's move since the week opened, and over the last day. A complex
    # row that changed hands this week has no week move: ``flipped`` says
    # "captured" or "lost" instead.
    change_week: float | None = None
    change_24h: float | None = None
    flipped: Literal["captured", "lost"] | None = None
    detail: str = ""


class CampaignOverlayPilot(Schema):
    character_id: int
    character_name: str
    system: str | None = None
    last_at: datetime
    kills: int = 0
    losses: int = 0
    complexes: int = 0
    advantage_sites: int = 0
    in_fleet: bool = False


class CampaignOverlayCampaign(Schema):
    slug: str
    name: str
    week_index: int
    week_count: int
    systems: list[CampaignOverlaySystem]
    active_window_minutes: int
    active_pilots: list[CampaignOverlayPilot]


class CampaignOverlayTotals(Schema):
    structures_destroyed: int = 0
    isk_destroyed: int = 0
    ships_killed: int = 0


class CampaignOverlayTimer(Schema):
    name: str
    type_name: str
    system: str
    # Chevrons filled (1-3: shield, armor, hull); final is the kill timer.
    stage: int
    final: bool
    at: datetime


class CampaignOverlaySummary(Schema):
    """One live campaign in the window's switcher."""

    id: int
    slug: str
    name: str
    kind: str
    status: str
    features: CampaignFeatures
    totals: CampaignOverlayTotals
    next_timers: list[CampaignOverlayTimer] = []


class CampaignOverlay(Schema):
    """The desktop app's Campaigns window.

    ``campaign`` is the shape every installed version reads: the pilot's
    live campaign. ``campaigns`` (added later) lists every live campaign.
    """

    campaign: CampaignOverlayCampaign | None = None
    campaigns: list[CampaignOverlaySummary] = []


# --- Settings (operator screens that used to live in Django admin) ---------


class CampaignPatchRequest(Schema):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    tagline: str | None = Field(default=None, max_length=200)
    description_md: str | None = None
    status: str | None = None
    start_at: datetime | None = None
    end_at: datetime | None = None
    features: CampaignFeaturesPatch | None = None
    undisclosed: bool | None = None
    coordinator_scopes: list[str] | None = None
    # Allied FCs' fleets (docs/campaigns/ally-fleets.md): the alliance
    # audience they are scheduled in and ping (0 clears it), and whether
    # SRP covers them.
    ally_fleet_audience_id: int | None = None
    ally_fleet_srp: bool | None = None
    # The phases before the campaign (replaces the whole list) and the
    # campaign's own phase, which runs on its start and end.
    phases: list[CampaignPhaseIn] | None = Field(default=None, max_length=12)
    phase_title: str | None = Field(default=None, max_length=120)
    phase_description: str | None = Field(default=None, max_length=300)
    notice_title: str | None = Field(default=None, max_length=120)
    notice_md: str | None = Field(default=None, max_length=2000)


class SystemAddRequest(Schema):
    solar_system_id: int
    goal: str | None = None
    role: str | None = None
    priority: str | None = None


class FittingAddRequest(Schema):
    fitting_id: int
    role_label: str = Field(default="", max_length=64)
    srp_eligible: bool = True


class SettingsSystemOut(Schema):
    id: int
    solar_system_id: int
    name: str
    goal: str
    role: str
    priority: str
    is_fw_objective: bool
    retired: bool


class SettingsWeekTargetOut(Schema):
    id: int
    system: str
    metric: str
    target: float
    progress: float
    proposed: bool


class SettingsStructureOut(Schema):
    id: int
    name: str
    structure_type: str
    system_name: str


class SettingsOrderOut(Schema):
    id: int
    kind: str
    points: int
    system: str = ""


class CampaignSettingsOut(Schema):
    slug: str
    name: str
    tagline: str
    description_md: str
    status: str
    kind: str
    start_at: datetime
    end_at: datetime
    commander_order_text: str
    commander_order_is_draft: bool
    systems: list[SettingsSystemOut]
    areas: list[CampaignAreaOut]
    parties: list[CampaignPartyOut]
    structures: list[SettingsStructureOut]
    fittings: list[CampaignFittingOut]
    week_targets: list[SettingsWeekTargetOut]
    daily_orders: list[SettingsOrderOut]
    features: CampaignFeatures = CampaignFeatures()
    undisclosed: bool = False
    public_key: str = ""
    coordinator_scopes: list[str] = []
    coordinators: list[CampaignCoordinatorOut] = []
    doctrines: list[CampaignDoctrineOut] = []
    ally_fleet_audience_id: int | None = None
    ally_fleet_srp: bool = False
    phases: list[CampaignPhaseOut] = []
    phase_title: str = ""
    phase_description: str = ""
    notice_title: str = ""
    notice_md: str = ""


class PayoutCodeOut(Schema):
    event_code: int
    site_kind: str
    label: str
    confirmed: bool
    confirmed_by: str = ""
    seen_30d: int = 0


class UnmappedPayoutCodeOut(Schema):
    event_code: int
    seen: int
    last_seen: datetime
    sample_amount_lp: int


class PayoutCodesOut(Schema):
    codes: list[PayoutCodeOut]
    unmapped: list[UnmappedPayoutCodeOut]
    site_kinds: list[str]


class PayoutCodeRequest(Schema):
    site_kind: str
    label: str = Field(default="", max_length=64)
    confirmed: bool = False


class ChoiceOut(Schema):
    value: str
    label: str


class CampaignChoicesOut(Schema):
    status: list[ChoiceOut]
    kind: list[ChoiceOut]
    goal: list[ChoiceOut]
    role: list[ChoiceOut]
    priority: list[ChoiceOut]
    party_kind: list[ChoiceOut]
    party_side: list[ChoiceOut]
    site_kind: list[ChoiceOut]
    metric: list[ChoiceOut]


class DiscordReportCampaign(Schema):
    slug: str
    name: str


class DiscordReportRequest(Schema):
    guild_id: int
    discord_user_id: int
    campaign: str = Field(default="", max_length=64)
    kind: str = Field(pattern="^(timer|structure)$")
    structure_type: str = Field(max_length=64)
    timer_state: str = Field(default="", max_length=32)
    selected_item_window: str = Field(max_length=2000)
    corporation_name: str = Field(default="", max_length=255)
    alliance_name: str = Field(default="", max_length=255)
    reinforce_hour: int | None = None
    # The ship scan of the structure, as the website's report form takes it.
    fitting: str = Field(default="", max_length=4000)


class DiscordReportResponse(Schema):
    message: str
    campaign: str
    url: str


class CampaignContentPost(Schema):
    post_id: int
    title: str
    state: str
    date_posted: datetime


class CampaignContentOut(Schema):
    """A campaign's posts and what can still be attached, for curators."""

    pinned_post_id: int | None = None
    attached: list[CampaignContentPost] = []
    # Recent published posts not attached to any campaign.
    candidates: list[CampaignContentPost] = []


class CampaignContentRequest(Schema):
    post_id: int


class CampaignPinRequest(Schema):
    # None unpins.
    post_id: int | None = None


class CampaignPerson(Schema):
    character_id: int | None = None
    character_name: str
    corporation_name: str = ""
    alliance_name: str = ""


class CampaignPeopleGroup(Schema):
    kind: str
    label: str
    people: list[CampaignPerson] = []


class CampaignPeopleOut(Schema):
    """Who runs the campaign. Diplomats are listed for anyone who can read
    the campaign; coordinators and FCs only for its members."""

    is_member: bool = False
    groups: list[CampaignPeopleGroup] = []


# Battles ----------------------------------------------------------------


class CampaignSideAllianceOut(Schema):
    alliance_id: int
    name: str
    ticker: str = ""


class CampaignWarOut(Schema):
    """The war's totals by side, counted from the killfeed and battle
    reports: every kill in the campaign's scope, enlisted pilot or not."""

    isk_destroyed: int = 0
    isk_lost: int = 0
    kills: int = 0
    losses: int = 0
    # Percent of ISK that died on the other side; null before any kill.
    efficiency: int | None = None
    battles: int = 0
    allies: list[CampaignSideAllianceOut] = []
    enemies: list[CampaignSideAllianceOut] = []
    # Managers, Coordinators and FCs add battle reports.
    can_add_report: bool = False


class CampaignStructureLossOut(Schema):
    """A structure a Hostile lost in the campaign's scope."""

    killmail_id: int
    killmail_time: datetime
    solar_system_id: int
    solar_system_name: str = ""
    type_id: int | None = None
    type_name: str = ""
    alliance_id: int | None = None
    alliance_name: str = ""
    alliance_ticker: str = ""
    isk_value: int = 0
    # "us": a pilot on our side was on the killmail. "third_party": nobody
    # on our side was, so it doesn't count toward ISK destroyed.
    killed_by: Literal["us", "third_party"]
    zkillboard_url: str


class CampaignActivePilotsSidesOut(Schema):
    enemy: int = 0
    ally: int = 0
    third_party: int = 0


class CampaignActivePilotPartyOut(Schema):
    party_id: int
    pilots: int


class CampaignActivePilotsOut(Schema):
    """Distinct pilots on a killmail in the campaign's scope in the last
    ``days`` days, killer or victim. Each pilot counts once per side and
    for the party they flew for on the mail. ``ready`` is false while the
    first count is still being made."""

    ready: bool = False
    days: int = 30
    sides: CampaignActivePilotsSidesOut = CampaignActivePilotsSidesOut()
    # Parties with nobody active are left out.
    parties: list[CampaignActivePilotPartyOut] = []


class CampaignBattleBrtoolsLinkOut(Schema):
    solar_system_id: int
    solar_system_name: str
    url: str


class CampaignBattleHourLinkOut(Schema):
    """br.evetools' related page for one system around one hour."""

    hour: datetime
    url: str


class CampaignBattleSystemOut(Schema):
    """One system of a battle: a row of its own on the Battles tab."""

    solar_system_id: int
    solar_system_name: str
    # The first and last kill in this system.
    started_at: datetime | None = None
    ended_at: datetime | None = None
    # Everything that died here, both sides.
    isk_destroyed: int = 0
    # The ships our side killed here.
    isk_ours: int = 0
    # Our alliances on this system's mails: ours first, then most mails.
    allies: list[CampaignSideAllianceOut] = []
    # br.evetools related page for this system at the hour its fighting
    # started (the first of ``links``).
    brtools_url: str = ""
    # One link per hour the fighting here reached, from the first.
    links: list[CampaignBattleHourLinkOut] = []


class CampaignNearBattleOut(Schema):
    """Our battle beside a third party's: same system, same time."""

    id: int
    started_at: datetime | None = None
    allies: list[CampaignSideAllianceOut] = []


class CampaignBattleOut(Schema):
    id: int
    source: Literal["feed", "report"]
    # "" for a feed battle; pending, imported, needs_link, unavailable
    # (zKillboard didn't answer) or failed (no kills found).
    report_status: str = ""
    report_url: str = ""
    # Its /brs report once a pilot opened it ("" before): link straight to
    # /brs/<slug>, else to POST .../battles/{id}/report, which makes it.
    battle_report_slug: str = ""
    started_at: datetime | None = None
    ended_at: datetime | None = None
    solar_system_id: int | None = None
    solar_system_name: str = ""
    # The other systems, by ISK destroyed.
    other_system_names: list[str] = []
    killmail_count: int = 0
    pilot_count: int = 0
    # Everything that died, both sides.
    isk_destroyed: int = 0
    # The ships our side killed: what the Battles tab shows.
    isk_ours: int = 0
    # By ``isk_ours`` (``constants.BATTLE_SIZE_TIERS``); "large" and up
    # are major battles.
    size: Literal["small", "medium", "large", "huge"] = "small"
    # "battle": BATTLE_MIN_SIDE pilots on each side; "kills": smaller.
    kind: Literal["battle", "kills"] = "battle"
    # Our side was an NPSI fleet with a few of our allies in it.
    npsi: bool = False
    # No ally on any of its mails: never counted toward the war.
    third_party: bool = False
    # Not a clean two-sided fight: a campaign third party was on its mails,
    # an enemy pilot flew on our side, or allies shot allies.
    mixed_sides: bool = False
    # Pilots on our side from the campaign's ally parties.
    allied_count: int = 0
    # On a third party's battle: our battle beside it, else null.
    near_battle: CampaignNearBattleOut | None = None
    # It started before the campaign's start: it counts, but readers
    # should know the war was not public yet.
    undisclosed_phase: bool = False
    # Every mail says who stood where; false leaves the pilot counts out.
    sides_known: bool = True
    # Pilots on our side (in a third party's fight, the bigger side) and
    # on the side they fought.
    our_pilot_count: int = 0
    their_pilot_count: int = 0
    # Friendly alliances on it: ours first, then most killmails.
    allies: list[CampaignSideAllianceOut] = []
    # br.evetools related page for the first system fought in, at the hour
    # the fighting started there (the first of ``brtools_links``).
    brtools_url: str = ""
    # One br.evetools related page per system, in the order the fighting
    # reached them, each at the hour it started there.
    brtools_links: list[CampaignBattleBrtoolsLinkOut] = []
    # The battle per system, in the order the fighting reached them.
    systems: list[CampaignBattleSystemOut] = []
    can_remove: bool = False


class CampaignBattleDayOut(Schema):
    """ISK destroyed on one EVE day, for the Battles tab's day strip."""

    day: date
    isk_ours: int = 0
    # Everything that died in third parties' battles that day.
    isk_third_party: int = 0
    battles: int = 0
    third_party_battles: int = 0


class CampaignBattleFacetAllianceOut(CampaignSideAllianceOut):
    count: int = 0


class CampaignBattleFacetSystemOut(Schema):
    solar_system_id: int
    solar_system_name: str
    count: int = 0


class CampaignBattleFacetsOut(Schema):
    """How many battles each filter value would show, every other filter
    applied."""

    show: dict[str, int] = {}
    size: dict[str, int] = {}
    alliances: list[CampaignBattleFacetAllianceOut] = []
    systems: list[CampaignBattleFacetSystemOut] = []
    npsi: int = 0
    report: int = 0
    multi_system: int = 0


class CampaignBattleStatsOut(Schema):
    """The Battles tab's header for the battles the filters show."""

    # Our battles shown, and third parties' battles shown.
    battles: int = 0
    third_party_battles: int = 0
    # ISK our side destroyed in our battles, and everything that died in
    # every battle shown, both sides and third parties.
    isk_ours: int = 0
    isk_all: int = 0
    # Of our battles shown, those before the campaign's start (the
    # Undisclosed phase), and the ISK we destroyed in them.
    undisclosed_battles: int = 0
    undisclosed_isk_ours: int = 0
    # Our largest battles by ISK we destroyed, up to four.
    largest: list[CampaignBattleOut] = []
    days: list[CampaignBattleDayOut] = []
    facets: CampaignBattleFacetsOut


class CampaignBattleReportRequest(Schema):
    url: str = Field(max_length=500)


class CampaignBattleReportLinkOut(Schema):
    """A campaign battle's /brs report: its slug and build status
    (pending while the killmails are pulled, then ready or failed)."""

    slug: str
    status: str


class CampaignTimerTokenOut(Schema):
    """One timer API token in Settings. The token itself is never sent
    again after it is minted; ``prefix`` tells them apart."""

    id: int
    party_id: int | None = None
    party_name: str
    party_ticker: str = ""
    label: str = ""
    prefix: str
    created_at: datetime
    created_by: str = ""
    last_used_at: datetime | None = None
    revoked_at: datetime | None = None
    # Timers sent with it.
    timers: int = 0
    # False once revoked or its party was removed from the campaign.
    active: bool


class CampaignTimerTokenRequest(Schema):
    party_id: int
    label: str = Field(default="", max_length=64)


class CampaignTimerTokenCreated(Schema):
    """A new token: ``token`` is shown this once and never stored."""

    token: str
    row: CampaignTimerTokenOut


class CampaignTimerSubmitRequest(Schema):
    """A timer from a third party's tool. Times are EVE time (UTC)."""

    structure_name: str = Field(min_length=1, max_length=255)
    system_name: str = Field(min_length=1, max_length=255)
    type: Literal[
        "astrahus",
        "fortizar",
        "keepstar",
        "raitaru",
        "azbel",
        "sotiyo",
        "athanor",
        "tatara",
        "tenebrex_cyno_jammer",
        "pharolux_cyno_beacon",
        "ansiblex_jump_gate",
        "orbital_skyhook",
        "metenox_moon_drill",
        "player_owned_customs_office",
        "player_owned_starbase",
        "mercenary_den",
    ]
    state: Literal["anchoring", "armor", "hull", "unanchoring"]
    timer: datetime
    corporation_name: str = Field(min_length=1, max_length=255)
    alliance_name: str | None = Field(default=None, max_length=255)
    fitting: str | None = Field(default=None, max_length=10000)


class CampaignTimerSubmitted(Schema):
    id: int
    campaign: str
    name: str
    type: str
    state: str
    system_name: str
    timer: datetime
    submitted_by: str


class CampaignTimerSubmitConflict(Schema):
    """409: the timer is already on the board. ``timer_id`` is set only
    when it is on this campaign's board."""

    detail: str
    timer_id: int | None = None
