"""Shared response/request schemas for corporation endpoints."""

from datetime import datetime
from enum import Enum
from typing import List, Literal, Optional

from ninja import Field, Schema

from discord.schemas import DiscordBotAccess
from dual_citizens.leaders import DualCitizenSummary
from eveonline.models import EveCorporation

from timezones.schemas import TimezoneTag


class CorporationType(str, Enum):
    ALLIANCE = "alliance"
    ASSOCIATE = "associate"
    MILITIA = "militia"
    PUBLIC = "public"


class CorporationMemberResponse(Schema):
    character_id: int
    character_name: str
    primary_character_id: Optional[int] = None
    primary_character_name: Optional[str] = None
    registered: bool = False
    exempt: bool = False


class CorporationRoleCharacterResponse(Schema):
    character_id: int
    character_name: str


class CorporationLeadershipResponse(Schema):
    character_id: int
    character_name: str
    role: str
    timezone: TimezoneTag = Field(default_factory=TimezoneTag)
    on_leave: bool = False


class WeekdayCount(Schema):
    day: int
    members: int = 0
    kills: int = 0


class CorporationMediaResponse(Schema):
    id: int
    sort_order: int
    kind: str
    url: Optional[str] = None
    post_id: Optional[int] = None
    caption: str = ""
    youtube_id: Optional[str] = None


class CorporationCeoResponse(Schema):
    character_id: int
    character_name: str


class CorporationResponse(Schema):
    corporation_id: int
    corporation_name: str
    alliance_id: Optional[int] = None
    alliance_name: Optional[str] = None
    faction_id: Optional[int] = None
    faction_name: Optional[str] = None
    type: CorporationType
    # A few words under the name on the Our corporations slides.
    tagline: str = ""
    introduction: Optional[str] = None
    biography: Optional[str] = None
    executor_notes: Optional[str] = None
    timezones: Optional[List[str]] = None
    # The regions named in timezones (US, EU, AU), most pilots first.
    prime_timezones: List[str] = []
    requirements: Optional[List[str]] = None
    members: List[CorporationMemberResponse] = []
    directors: List[CorporationRoleCharacterResponse] = []
    recruiters: List[CorporationRoleCharacterResponse] = []
    stewards: List[CorporationRoleCharacterResponse] = []
    active: bool
    trial: bool = False
    ticker: Optional[str] = None
    member_count: Optional[int] = None
    # When the site first saw it; the associates page filters on it.
    created_at: Optional[datetime] = None
    human_count: Optional[int] = None
    ceo: Optional[CorporationCeoResponse] = None
    leadership: List[CorporationLeadershipResponse] = []
    weekday_distribution: List[WeekdayCount] = []
    highlights: Optional[str] = None
    activity_summary: Optional[str] = None
    media: List[CorporationMediaResponse] = []
    discord_invite_url: Optional[str] = None


class CorporationSummarySlice(Schema):
    key: str
    count: int


class CorporationCommunitySummary(Schema):
    humans: int = 0
    slices: List[CorporationSummarySlice] = []


class CorporationFleetParticipationSummary(Schema):
    fleet_instances: int = 0
    humans: int = 0
    slices: List[CorporationSummarySlice] = []


class CorporationFleetShipSummary(Schema):
    # People (alts folded in) who flew at least one role on a fleet. A
    # pilot who flew several roles counts in each, so slices can sum past it.
    pilots: int = 0
    slices: List[CorporationSummarySlice] = []


class CorporationKillSummary(Schema):
    killmails: int = 0
    slices: List[CorporationSummarySlice] = []


class CorporationPublicSummary(Schema):
    window_days: int = 90
    community: CorporationCommunitySummary
    fleet_participation: CorporationFleetParticipationSummary
    fleet_ships: CorporationFleetShipSummary
    kills: CorporationKillSummary


class CorporationPrimeWindow(Schema):
    zone: str
    start_hour: int
    end_hour: int
    pilots: int = 0


class CorporationTenureBand(Schema):
    key: str
    count: int


class CorporationTenure(Schema):
    mains: int = 0
    average_days: Optional[int] = None
    bands: List[CorporationTenureBand] = []


class CorporationHomeSystem(Schema):
    name: str
    share: float


class CorporationHull(Schema):
    type_id: int
    name: str
    pilots: int


class CorporationLeader(Schema):
    character_id: int
    character_name: str
    value: int


class CorporationLeaderboards(Schema):
    fleets: List[CorporationLeader] = []
    kills: List[CorporationLeader] = []
    fleets_led: List[CorporationLeader] = []


class CorporationMonth(Schema):
    # "2026-11", an EVE month.
    month: str
    fleets: int
    kills: int


class CorporationTypicalMonth(Schema):
    """The median active pilot, averaged over the last full months."""

    fleets: int
    kills: int
    months: List[CorporationMonth]


class CorporationAbout(Schema):
    """Cached About-tab rollups; mains only, never alts."""

    founded: Optional[str] = None
    home_system: Optional[CorporationHomeSystem] = None
    # 7 rows (Monday first) x 24 EVE-time hours of kills in 90 days.
    heatmap: List[List[int]] = []
    prime_windows: List[CorporationPrimeWindow] = []
    tenure: Optional[CorporationTenure] = None
    hulls: List[CorporationHull] = []
    # None with too few pilots to say.
    typical_month: Optional[CorporationTypicalMonth] = None
    leaderboards: Optional[CorporationLeaderboards] = None


class CorporationSlugResponse(Schema):
    corporation_id: int
    slug: str


class CorporationInfoResponse(Schema):
    corporation_id: int
    corporation_name: str
    alliance_id: Optional[int] = None
    alliance_name: Optional[str] = None
    faction_id: Optional[int] = None
    faction_name: Optional[str] = None
    type: CorporationType
    # A few words under the name on the Our corporations slides.
    tagline: str = ""
    introduction: Optional[str] = None
    biography: Optional[str] = None
    timezones: Optional[List[str]] = None
    # The regions named in timezones (US, EU, AU), most pilots first.
    prime_timezones: List[str] = []
    requirements: Optional[List[str]] = None
    active: bool
    trial: bool = False
    ticker: Optional[str] = None
    member_count: Optional[int] = None
    human_count: Optional[int] = None
    ceo: Optional[CorporationCeoResponse] = None
    leadership: List[CorporationLeadershipResponse] = []
    weekday_distribution: List[WeekdayCount] = []
    highlights: Optional[str] = None
    activity_summary: Optional[str] = None
    media: List[CorporationMediaResponse] = []
    discord_invite_url: Optional[str] = None
    public_summary: Optional[CorporationPublicSummary] = None
    application_process: Optional["CorporationApplicationProcess"] = None
    about: Optional[CorporationAbout] = None


class CorporationApplicationProcess(Schema):
    outstanding: int = 0
    applications_per_month: Optional[float] = None
    acceptance_days: Optional[float] = None
    average_skill_points: Optional[int] = None


class CorporationOpenApplication(Schema):
    application_id: int
    character_id: Optional[int] = None
    character_name: str
    created_at: datetime


class CorporationMemberDetails(Schema):
    character_id: int
    character_name: str
    user_name: Optional[str] = None
    primary_character_id: Optional[int] = None
    primary_character_name: Optional[str] = None
    registered: bool = False
    exempt: bool = False
    esi_suspended: bool = False
    # The owner has to log in again: the token stopped working or is gone.
    needs_readd: bool = False
    token_count: int = 0
    token_level: str = None
    # Toward the Minmatar Republic; null until the character's standings
    # were read (needs esi-characters.read_standings.v1) (#3191).
    minmatar_standing: Optional[float] = None
    fleets_90d: int = 0
    kills_90d: int = 0
    voice_hours_90d: float = 0
    timezone: TimezoneTag = Field(default_factory=TimezoneTag)
    community_status: Optional[str] = None
    corp_joined_at: Optional[str] = None
    last_fleet_at: Optional[str] = None
    # Per person (alts folded, each fleet once), repeated on each character.
    person_fleets_90d: Optional[int] = None
    # Distinct fleets per week for the person, oldest first, ending now.
    weekly_fleets: List[int] = []
    top_hull_id: Optional[int] = None
    top_hull_name: Optional[str] = None
    # Mining and buyback (#3266) are per-pilot ISK and ore: null for anyone
    # but the CEO, directors and superusers (can_view_member_economics).
    # Mining: from the personal mining ledger, per person (alts folded),
    # repeated on each character. m³ at raw ore volume.
    last_mined_at: Optional[str] = None
    mined_m3_90d: Optional[float] = None
    # m³ per week, oldest first, like weekly_fleets.
    weekly_mined_m3: Optional[List[float]] = None
    mining_days_90d: Optional[int] = None
    # Fleets that tracked mining.
    mining_fleets_90d: Optional[int] = None
    last_mining_fleet_at: Optional[str] = None
    # False when no character's token can read the mining ledger: show
    # "No mining access", not zero.
    mining_scope: bool = False
    # Buyback (#3266): finished contracts to M-EXC the person issued.
    buyback_contracts_90d: Optional[int] = None
    # What M-EXC paid.
    buyback_isk_90d: Optional[int] = None
    buyback_m3_90d: Optional[float] = None
    weekly_buyback_isk: Optional[List[int]] = None
    last_buyback_at: Optional[str] = None
    # The latest of a fleet, a mining day or a buyback contract.
    last_active_at: Optional[str] = None
    tribe_groups: List[str] = []
    # Flagged as a dual citizen: the person, repeated on each character.
    dual_citizen: Optional[DualCitizenSummary] = None
    status_history: List["CorporationMemberStatusChange"] = []
    # From the latest alliance health snapshot's trial review.
    trial_ready: bool = False
    trial_reason: Optional[str] = None
    # On trial, and the bulk promote endpoint would let this viewer do it.
    # Only the members list fills it; the top members list leaves it false.
    can_promote: bool = False
    # CEO and directors: the member has alliance history (#3198).
    has_alliance_history: bool = False
    # Set when the viewer may not see which characters belong to this person:
    # the row stands for the person and the rest are only counted.
    characters_hidden: bool = False
    hidden_character_count: int = 0


class CorporationMemberStatusChange(Schema):
    to_status: str
    changed_at: str


CorporationMemberDetails.model_rebuild()


class CorporationMemberAccess(Schema):
    can_view_members: bool
    can_view_characters: bool
    # Members tab status buttons: promote trials, put on leave, take off.
    can_promote_trials: bool = False
    can_put_on_leave: bool = False
    can_restore_members: bool = False
    # CEO and directors: the corporation page's Settings tab.
    can_edit_settings: bool = False
    # Departures tab: the CEO of a tracked corporation (#3198).
    can_view_departures: bool = False
    # Graduation tab: the Academy only, for whoever sees its Members tab.
    can_view_graduation: bool = False
    # Members tab mining and buyback figures: CEO, directors, superusers.
    can_view_economics: bool = False
    # What the Members tab measures (#3266).
    activity_focus: EveCorporation.ActivityFocus = (
        EveCorporation.ActivityFocus.PVP
    )
    # Whether the corporation takes applications (Settings > Applications).
    recruitment_active: bool = True


class CorporationTakesApplications(Schema):
    recruitment_active: bool


class CorporationTakesApplicationsUpdate(Schema):
    recruitment_active: bool


class CorporationActivityFocusUpdate(Schema):
    activity_focus: EveCorporation.ActivityFocus


class CorporationActivityFocus(Schema):
    activity_focus: EveCorporation.ActivityFocus


class CorporationDiscordBot(Schema):
    # False when the site isn't set up for bot installs; hide "Add our bot".
    available: bool = False
    connected: bool = False
    # pending (setting up), ok (making invites), no_permission (can't create
    # invites in any channel it can see) or removed (not in the server).
    status: Optional[str] = None
    guild_name: Optional[str] = None
    icon_url: Optional[str] = None
    channel_name: Optional[str] = None
    # The invite visitors get, while it works.
    invite_url: Optional[str] = None
    invite_expires_at: Optional[datetime] = None
    checked_at: Optional[datetime] = None


class DiscordRoleChoice(Schema):
    id: str
    name: str


class DiscordRoleMappingRow(Schema):
    state: str
    role_id: Optional[str] = None
    problem: Optional[str] = None


class DiscordMemberHold(Schema):
    since: datetime
    count: int
    approved: bool = False


class DiscordRoleStripPending(Schema):
    discord_id: str
    username: Optional[str] = None
    display_name: Optional[str] = None
    flagged_at: datetime
    strip_after: datetime


class DiscordStrippedRole(Schema):
    id: str
    name: str = ""


class DiscordRoleStripDone(Schema):
    discord_id: str
    username: Optional[str] = None
    display_name: Optional[str] = None
    stripped_at: datetime
    roles: List[DiscordStrippedRole] = []


class DiscordRoleSync(Schema):
    can_manage_roles: bool = False
    checked: bool = False
    checked_at: Optional[datetime] = None
    roles: List[DiscordRoleChoice] = []
    mappings: List[DiscordRoleMappingRow] = []
    # Take every role off linked people who left the corporation and the
    # alliance, not only the mapped ones.
    strip_on_leave: bool = False
    # Set when one strip pass would affect too many people at once.
    strip_held: Optional[DiscordMemberHold] = None
    strip_checked_at: Optional[datetime] = None
    strip_last_count: int = 0
    # Who left and loses their roles after the grace period (up to 50).
    strip_pending: List[DiscordRoleStripPending] = []
    strip_pending_total: int = 0
    # Whose roles were removed, newest first (up to 50), so a director can
    # give them back.
    strip_recent: List[DiscordRoleStripDone] = []


class DiscordAddedCorporationUpdate(Schema):
    corporation_id: int
    role_id: Optional[str] = None
    # Take the corporation off this server's setup.
    remove: bool = False


class DiscordRoleMappingUpdate(Schema):
    mappings: List[DiscordRoleMappingRow]
    # One left out is kept as it is.
    corporations: List[DiscordAddedCorporationUpdate] = []
    # Left out (an older page), the current setting is kept.
    strip_on_leave: Optional[bool] = None


class DiscordMemberExemption(Schema):
    username: str
    # The bot has matched the name to an account (it then follows renames).
    seen: bool = False


class DiscordPendingRemoval(Schema):
    discord_id: str
    username: Optional[str] = None
    display_name: Optional[str] = None
    # unlinked, not_corporation or not_alliance
    reason: str
    flagged_at: datetime
    # When they are removed, or (action "notify") when the CEO is told.
    remove_after: datetime
    notified_at: Optional[datetime] = None


class DiscordMemberAccess(Schema):
    # corporation, alliance, or None (anyone may stay).
    policy: Optional[str] = None
    # What happens to people the policy doesn't allow: notify (tell the
    # CEO), remove, or None (nothing; the policy only shapes the roles).
    action: Optional[str] = None
    grace_hours: int = 24
    grace_choices: List[int] = []
    can_kick_members: bool = False
    checked_at: Optional[datetime] = None
    last_removed: int = 0
    held: Optional[DiscordMemberHold] = None
    exemptions: List[DiscordMemberExemption] = []
    pending: List[DiscordPendingRemoval] = []
    pending_total: int = 0


class DiscordMemberAccessUpdate(Schema):
    policy: Optional[str] = None
    # notify, remove or None. Left out, a policy means remove.
    action: Optional[str] = None
    grace_hours: int = 24
    exemptions: List[str] = []


class DiscordMemberExemptRequest(Schema):
    discord_id: str


class DiscordParty(Schema):
    corporation_id: int
    name: str
    ticker: str = ""


class DiscordAddableCorporation(DiscordParty):
    # The person asking leads it too, so adding it needs no answer.
    leads: bool = False


class DiscordAddedCorporation(DiscordParty):
    role_id: Optional[str] = None
    problem: Optional[str] = None
    # False while its leaders haven't answered: nothing counts yet.
    accepted: bool = False
    # Accepted, and still in the alliance or Associates.
    counts: bool = False


class DiscordServerOffer(Schema):
    id: int
    guild_name: str
    role_name: Optional[str] = None
    from_corporation: DiscordParty


class DiscordCorporationAdd(Schema):
    corporation_id: int
    role_id: Optional[str] = None


class DiscordOfferAnswer(Schema):
    accept: bool


class CorporationDiscordSettings(Schema):
    corporation_id: int
    name: str = ""
    # Members are named `[ticker] Pilot` there.
    ticker: str = ""
    # These describe the pasted invite link.
    exists: bool
    invite_url: Optional[str] = None
    # ok, dead (expired or deleted: hidden from visitors), or unchecked
    # (Discord couldn't be asked yet). None when no server is set.
    status: Optional[str] = None
    guild_name: Optional[str] = None
    icon_url: Optional[str] = None
    checked_at: Optional[datetime] = None
    bot: CorporationDiscordBot = CorporationDiscordBot()
    # What the bot can do on the server, or what to pick before adding it.
    bot_access: DiscordBotAccess
    # Which link the corporation page shows: "bot", "link" or None.
    page_source: Optional[str] = None
    role_sync: DiscordRoleSync = DiscordRoleSync()
    # Other corporations in this server's setup.
    added_corporations: List[DiscordAddedCorporation] = []
    # Servers this corporation was added to and hasn't answered.
    offers: List[DiscordServerOffer] = []
    member_access: DiscordMemberAccess = DiscordMemberAccess()


class CorporationDiscordInviteRequest(Schema):
    invite_url: str


class CorporationDiscordInvitePreview(Schema):
    invite_url: str
    # False when Discord couldn't be asked; the link still saves.
    checked: bool
    guild_name: Optional[str] = None
    icon_url: Optional[str] = None


class CorporationMembersTopResponse(Schema):
    metric: str
    members: List[CorporationMemberDetails]


class CorporationAdminResponse(Schema):
    corporation_id: int
    executor_notes: Optional[str] = None
    discord_bot_present: bool = False
    discord_guild_name: Optional[str] = None
    discord_invite_url: Optional[str] = None
    bot_invite_url: Optional[str] = None
    humans: Optional[int] = None
    active_90d: Optional[int] = None
    active_90d_pct: Optional[float] = None
    growth_90d_pct: Optional[float] = None
    stewards: List[CorporationRoleCharacterResponse] = []


class CorporationPageText(Schema):
    """The words on the corporation page, as the CEO and directors edit
    them. Markdown except the tagline and headline."""

    corporation_id: int
    # A few words under the name on the Our corporations slides.
    tagline: str
    # A few words for new pilots, on the corporation quiz's result.
    new_pilots_line: str
    # The headline under the corp name; also its card and search snippet.
    introduction: str
    # About us.
    biography: str
    # Notable participation.
    highlights: str
    # How we fly (the Activity tab).
    activity_summary: str
    tagline_max: int
    new_pilots_line_max: int
    introduction_max: int
    text_max: int


class CorporationPageTextUpdate(Schema):
    # Fields left out stay as they are; "" clears one.
    tagline: Optional[str] = None
    new_pilots_line: Optional[str] = None
    introduction: Optional[str] = None
    biography: Optional[str] = None
    highlights: Optional[str] = None
    activity_summary: Optional[str] = None


class CorporationPageTextError(Schema):
    # too_long | profanity | not_allowed | not_found
    detail: str
    field: Optional[str] = None
    # The words that tripped the profanity check.
    words: List[str] = []


class AcademyGraduationBar(Schema):
    """The bar a pilot meets to be ready to graduate: past review_after_days
    in the Academy and any one of these over the last 90 days."""

    review_after_days: int
    fleets: int
    kills: int
    voice_hours: int
    voice_kills: int


class AcademyGraduationCorporation(Schema):
    corporation_id: int
    name: str
    ticker: str


class AcademyGraduationSuggestion(Schema):
    corporation_id: int
    ticker: str
    # eu_skirmish, killboard, large_gang, fleet_regular, building or
    # all_timezones: why the routing rules picked this corporation.
    reason: str


class AcademyGraduationReviewOut(Schema):
    decision: Literal["graduate", "keep", "release"]
    corporation_ids: list[int]
    note: str
    reviewed_by: Optional[str] = None
    created_at: datetime


class AcademyGraduationPilot(Schema):
    user_id: int
    character_id: int
    character_name: str
    prime_time: Optional[str] = None
    # When the main joined the Academy; join_estimated when the corporation
    # history doesn't have it and this is when they registered instead.
    joined_at: Optional[datetime] = None
    join_estimated: bool
    days_in_academy: int
    skill_points: Optional[int] = None
    fleets_90d: int
    fleets_30d: int
    kills_90d: int
    kills_30d: int
    small_gang_kills: int
    medium_gang_kills: int
    large_gang_kills: int
    voice_hours_90d: int
    ready: bool
    # No fleets and no kills in the last 30 days.
    inactive: bool
    stage: Literal["training", "due", "kept", "graduating", "released"]
    suggestions: list[AcademyGraduationSuggestion]
    last_review: Optional[AcademyGraduationReviewOut] = None


class AcademyGraduate(Schema):
    character_id: int
    character_name: str
    corporation_id: int
    ticker: str
    graduated_at: datetime
    days_in_academy: int


class AcademyGraduationPipeline(Schema):
    bar: AcademyGraduationBar
    can_review: bool
    # The review queue first (due, ready first), then everyone else.
    pilots: list[AcademyGraduationPilot]
    graduates: list[AcademyGraduate]
    corporations: list[AcademyGraduationCorporation]


class AcademyGraduationReviewRequest(Schema):
    character_id: int
    decision: Literal["graduate", "keep", "release"]
    corporation_ids: list[int] = []
    note: str = ""


class CorporationAffiliationTypeOut(Schema):
    affiliation_id: int
    name: str
    description: Optional[str] = None
    priority: int
    # The corporation is on this type's own corporation list: the only
    # part the site changes (#3004).
    listed: bool
    # Why the corporation's pilots match this type: "corporation" (listed),
    # "alliance", "faction" or "default"; None when they don't.
    via: Optional[Literal["corporation", "alliance", "faction", "default"]]


class CorporationGroupOut(Schema):
    name: str
    group_type: Optional[str] = None


class CorporationAffiliationChangeOut(Schema):
    affiliation_name: str
    action: Literal["added", "removed"]
    changed_by: Optional[str] = None
    changed_at: datetime


class CorporationAffiliations(Schema):
    corporation_id: int
    name: str
    ticker: Optional[str] = None
    # From the corporation's in-game alliance or faction.
    type: CorporationType
    # The type its pilots get (highest priority match), or None.
    effective_affiliation: Optional[str] = None
    # Highest priority first.
    affiliations: list[CorporationAffiliationTypeOut]
    # Generated by the site when generate_corporation_groups is on.
    generate_corporation_groups: bool
    corporation_groups: list[CorporationGroupOut]
    # Newest first, last 20.
    history: list[CorporationAffiliationChangeOut]


class FleetFollowChannel(Schema):
    # Discord ids are strings: they don't fit a JavaScript number.
    id: str
    name: str


class FleetFollowableGroup(Schema):
    tribe_group_id: int
    name: str
    tribe_name: str


class CorporationFleetFollow(Schema):
    """A tribe group whose fleet posts this corporation's Discord gets."""

    tribe_group_id: int
    group_name: str
    tribe_name: str
    channel_id: str
    channel_name: str
    # requested (waiting for a group chief), approved or revoked.
    status: str
    # channel_missing, or what the bot lacks there: cant_post, no_embeds,
    # no_here.
    warnings: List[str]
    last_delivery_ok: Optional[bool] = None
    # unknown_channel, missing_access, missing_permissions or error.
    last_delivery_error: str = ""
    last_delivery_at: Optional[datetime] = None


class CorporationFleetFollows(Schema):
    # False until the bot is in the corporation's server.
    bot_ready: bool
    channels: List[FleetFollowChannel]
    followable_groups: List[FleetFollowableGroup]
    follows: List[CorporationFleetFollow]


class CorporationFleetFollowUpdate(Schema):
    channel_id: str


class CorporationChannelViewer(Schema):
    username: str
    # not_linked or not_alliance.
    reason: str


class CorporationForwardingRule(Schema):
    """A channel registered for the fleet schedule or fleet pings."""

    # fleet_schedule or fleet_ping.
    event: str
    channel_id: str
    channel_name: str
    own_fleets_only: bool
    # channel_missing, or what the bot lacks there: cant_post, no_embeds,
    # no_here.
    warnings: List[str]
    last_posted_at: Optional[datetime] = None
    last_error: str = ""
    # People who can see the channel and shouldn't.
    exposed: List[CorporationChannelViewer]
    # Why posting is paused; empty when it isn't.
    paused_reason: str = ""


class CorporationForwardingRules(Schema):
    # False until the bot is in the corporation's server.
    bot_ready: bool
    channels: List[FleetFollowChannel]
    rules: List[CorporationForwardingRule]
    pause_exposed: bool = False
    # When the hourly check last read the server; null before the first.
    exposure_checked_at: Optional[datetime] = None
    exposure_check_failed: bool = False


class CorporationForwardingPauseUpdate(Schema):
    pause_exposed: bool


class CorporationForwardingRuleUpdate(Schema):
    channel_id: str
    # Only fleets whose FC's main character is in the corporation.
    own_fleets_only: bool = False


class CorporationRefreshStatusResponse(Schema):
    """When the corporation was last read from ESI (null before the first
    read)."""

    esi_refreshed_at: Optional[datetime] = None


class CorporationRefreshResponse(Schema):
    """A refresh from ESI: whether one was queued (false while the last read
    is still inside the cooldown), and when the corporation was last read
    from ESI (null before the first read)."""

    queued: bool
    esi_refreshed_at: Optional[datetime] = None


class AffiliationTypeSummary(Schema):
    affiliation_id: int
    name: str
    description: Optional[str] = None
    priority: int
    # Every pilot who matches no higher type gets a default type.
    default: bool
    requires_trial: bool
    corporation_count: int


class AffiliationListedCorporation(Schema):
    corporation_id: int
    name: Optional[str] = None
    ticker: Optional[str] = None
    registered_pilots: int


class AffiliationTypeChangeOut(Schema):
    corporation_name: Optional[str] = None
    action: Literal["added", "removed"]
    changed_by: Optional[str] = None
    changed_at: datetime


class AffiliationTypeDetail(Schema):
    affiliation_id: int
    name: str
    default: bool
    requires_trial: bool
    corporations: List[AffiliationListedCorporation]
    # What else is on the type's lists (managed in the admin).
    alliance_count: int
    faction_count: int
    pilot_count: int
    history: List[AffiliationTypeChangeOut]


class AffiliationCorporationMatch(Schema):
    corporation_id: int
    name: str
    ticker: Optional[str] = None


class AffiliationImpactMove(Schema):
    # None: no affiliation.
    from_type: Optional[str] = None
    to_type: Optional[str] = None
    count: int


class AffiliationImpactKeep(Schema):
    affiliation: Optional[str] = None
    via: Optional[
        Literal["character", "corporation", "alliance", "faction", "default"]
    ] = None
    count: int


class AffiliationImpact(Schema):
    # Registered pilots this corporation places: their main is in it.
    pilots: int
    moves: List[AffiliationImpactMove]
    keeps: List[AffiliationImpactKeep]
    trials_starting: int
    trials_ending: int
    leave_ending: int


class CorporationDiscordInvitePerson(Schema):
    """One person with a character in the corporation (#3639)."""

    user_id: int
    name: str
    has_discord: bool
    on_server: bool
    switched_off: bool
    last_invited_at: Optional[datetime] = None
    # waiting, sending, delivered, failed or joined
    last_status: Optional[str] = None
    can_resend_at: Optional[datetime] = None
    # Why this person can't be invited now, or null when they can.
    skip_reason: Optional[str] = None


class CorporationDiscordInvites(Schema):
    """Settings › Discord server › Invite missing members."""

    # not_connected, unavailable or ready
    state: str
    server_name: Optional[str] = None
    # The DM's title names the corporation; its text names the sender:
    # "Name, CEO" or "Name, director", as the person viewing.
    corporation_name: str
    sender: str
    members: int = 0
    on_server: int = 0
    unregistered: int = 0
    list_read_at: Optional[datetime] = None
    note_max_length: int
    invite_every_days: int
    max_per_send: int
    # Missing with Discord linked, then those without Discord linked.
    missing: List[CorporationDiscordInvitePerson] = []
    without_discord: List[CorporationDiscordInvitePerson] = []


class CorporationDiscordInvitesRequest(Schema):
    user_ids: List[int]
    note: str = ""


class CorporationDiscordInviteSkip(Schema):
    user_id: int
    reason: str


class CorporationDiscordInvitesSent(Schema):
    sent: List[int]
    skipped: List[CorporationDiscordInviteSkip]
    minutes: int


class CorporationDiscordInvitesRefresh(Schema):
    queued: bool
