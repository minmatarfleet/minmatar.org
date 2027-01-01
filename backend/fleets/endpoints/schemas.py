"""Request/response models and enums for fleet API endpoints."""

from datetime import datetime
from enum import Enum
from typing import Annotated, Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator

from app.links import is_safe_link
from fittings.capital_order import CapitalClass, CapitalOrder
from fittings.fleet_role import FleetRole
from fittings.variant import DoctrineVariant

from fleets.helpers.viewer_fit import ViewerFit

from timezones.schemas import TimezoneTag
from tribes.schemas import HostGroupRef


class EveFleetType(str, Enum):
    STRATEGIC = "strategic"
    NON_STRATEGIC = "non_strategic"
    TRAINING = "training"
    NPSI = "npsi"
    # Campaign fleets. Valid on a response, but deliberately absent from
    # GET /types so the fleet form cannot create one.
    STANDING = "standing"
    GANG = "gang"


class EveFleetChannelResponse(BaseModel):
    id: int
    display_name: str
    display_channel_name: Optional[str] = None
    image_url: Optional[str] = None


class EveFleetTrackingResponse(BaseModel):
    id: int
    start_time: datetime
    end_time: Optional[datetime] = None
    is_registered: bool
    is_free_move: bool = False
    has_motd: bool = False

    class Config:
        from_attributes = True


class EveFleetResponse(BaseModel):
    """Response model for fleet objects."""

    id: int
    type: EveFleetType
    audience: Optional[str] = None
    description: str
    objective: Optional[str] = None
    start_time: Optional[datetime] = None
    fleet_commander: int
    # The FC's primary character and the doctrine's name, so a schedule
    # needs no profile or doctrine lookups. None when the FC has no primary
    # character or the fleet has no doctrine.
    fleet_commander_character_id: Optional[int] = None
    fleet_commander_name: Optional[str] = None
    # The FC's other character, when they run the fleet in game on it (the
    # boss). None on the main. Public pages show only this character.
    fleet_commander_alt_character_id: Optional[int] = None
    fleet_commander_alt_name: Optional[str] = None
    doctrine_id: Optional[int] = None
    doctrine_name: Optional[str] = None
    # Navy or Open; None when its doctrine has no Navy variant.
    doctrine_variant: Optional[DoctrineVariant] = None
    location: str
    disable_motd: bool = False
    hide_volunteers: bool = False
    track_mining: bool = False
    status: Optional[str] = None
    # When it was cancelled; None once it is restored.
    cancelled_at: Optional[datetime] = None
    aar_link: Optional[str] = None
    campaign_id: Optional[int] = None
    campaign_slug: Optional[str] = None
    roam_report_url: Optional[str] = None
    # The #aars forum, where the FC writes the AAR (fleet detail only).
    aar_forum_url: Optional[str] = None
    # Tribe group fleets (docs/tribes/tribe-publishing.md).
    host_group: Optional[HostGroupRef] = None
    open_to_alliance: bool = False
    on_schedule: bool = False
    # Scheduled by an allied FC for its campaign (docs/campaigns/ally-fleets.md).
    ally_fleet: bool = False
    # Where the fleet talks (FleetVoiceOption); see /fleets/voice-options.
    voice_option_id: Optional[int] = None
    uses_mumble: bool = False
    # A Discord option's voice channel (a string: snowflakes overflow a
    # JavaScript number); null: the server's invite link.
    voice_channel_id: Optional[str] = None
    voice_channel_name: Optional[str] = None
    # Mumble: Fleet 1, open to every community member.
    mumble_open: bool = False

    tracking: Optional[EveFleetTrackingResponse] = None


class EveFleetDetailResponse(EveFleetResponse):
    """One fleet, with what the viewer may do with it."""

    location_id: Optional[int] = None
    # The viewer may copy this fleet to a new date (POST /{id}/copy).
    can_copy: bool = False
    # The viewer may edit and cancel it (PATCH, DELETE): its FC, a Strategic
    # FC, a group fleet's managers, an allied fleet's campaign managers.
    can_manage: bool = False
    # False for an allied FC's fleet its campaign doesn't cover for SRP.
    srp_covered: bool = True
    # A private fleet (docs/fleets/private-fleets.md).
    invite_only: bool = False
    declassified_at: Optional[datetime] = None
    # The viewer's own invite: "pending", "in" or "out"; null if not invited.
    my_invite_answer: Optional[str] = None
    my_invite_wave: Optional[int] = None
    # Why the viewer was invited (first_week, more_fleets, pilot, ...).
    my_invite_source: Optional[str] = None
    # The FC (and, on a private fleet, Strategic FCs) manage invites.
    can_manage_invites: bool = False
    # The private coordination thread, for pilots who are in and managers.
    discord_thread_url: Optional[str] = None


class EveFleetCopyResponse(EveFleetResponse):
    """The new fleet, plus what could not be copied onto its date."""

    copied_from: int
    # "campaign" (ended by then), "location" (no longer a fleet staging,
    # the default staging is used) or "open_to_alliance" (the group no
    # longer opens fleets).
    not_copied: List[str] = []


class EveFleetMemberResponse(BaseModel):
    character_id: int
    character_name: str
    ship_type_id: int
    ship_type_name: str
    solar_system_id: int
    solar_system_name: str


class EveFleetLocationResponse(BaseModel):
    location_id: int
    location_name: str
    solar_system_id: int
    solar_system_name: str
    short_name: str
    staging_active: bool
    deployment_active: bool = False


class EveFleetLocationDefaultResponse(BaseModel):
    """Where a flash form forms up unless the FC picks another location."""

    location_id: Optional[int] = None


class EveFleetUsersResponse(BaseModel):
    fleet_id: int
    user_ids: List[int]


class CreateEveFleetRequest(BaseModel):
    type: EveFleetType
    description: str
    objective: Optional[str] = Field(default=None, max_length=200)
    start_time: datetime
    doctrine_id: Optional[int] = None
    # Left out (null): the default of the fleet's location. Ignored when the
    # doctrine has no Navy variant.
    doctrine_variant: Optional[DoctrineVariant] = None
    audience_id: int
    location_id: Optional[int] = None
    disable_motd: bool = False
    hide_volunteers: bool = True
    # Left out (null): a group fleet takes its group's
    # track_mining_by_default; an alliance fleet is off.
    track_mining: Optional[bool] = None
    immediate_ping: bool = False
    status: Optional[str] = None
    campaign_id: Optional[int] = None
    # A tribe group fleet: audience_id and immediate_ping are ignored.
    host_group_id: Optional[int] = None
    # An allied FC's fleet for this campaign (campaign FC role, no
    # fleets.create): audience_id, campaign_id and immediate_ping are
    # ignored. docs/campaigns/ally-fleets.md.
    host_campaign_id: Optional[int] = None
    open_to_alliance: bool = False
    on_schedule: bool = False
    # A private fleet: off the schedule and every list; Strategic FCs only.
    # docs/fleets/private-fleets.md.
    invite_only: bool = False
    # Empty: the default voice option (the alliance Discord).
    voice_option_id: Optional[int] = None
    # One of the option's channels (GET /voice-options); empty: none.
    voice_channel_id: Optional[str] = None
    # Mumble only: talk in Fleet 1, open to every community member.
    mumble_open: bool = False


class CopyEveFleetRequest(BaseModel):
    """The copy's start time; every other setting comes from the fleet."""

    start_time: datetime


class UpdateEveFleetRequest(BaseModel):
    type: Optional[EveFleetType] = None
    description: Optional[str] = None
    objective: Optional[str] = Field(default=None, max_length=200)
    start_time: Optional[datetime] = None
    doctrine_id: Optional[int] = None
    # Left out (null): unchanged, or the default when the doctrine changes.
    doctrine_variant: Optional[DoctrineVariant] = None
    audience_id: Optional[int] = None
    location_id: Optional[int] = None
    disable_motd: Optional[bool] = False
    hide_volunteers: Optional[bool] = None
    track_mining: Optional[bool] = None
    status: Optional[str] = None
    aar_link: Optional[str] = None
    campaign_id: Optional[int] = None
    # Left out: unchanged. host_group_id null moves a group fleet back to
    # an alliance audience (audience_id required).
    host_group_id: Optional[int] = None
    open_to_alliance: Optional[bool] = None
    on_schedule: Optional[bool] = None
    # Left out: unchanged. Null: the default voice option.
    voice_option_id: Optional[int] = None
    # Left out: unchanged, unless the voice option changes (then none).
    voice_channel_id: Optional[str] = None
    mumble_open: Optional[bool] = None

    @field_validator("aar_link")
    @classmethod
    def aar_link_is_http(cls, value: Optional[str]) -> Optional[str]:
        # Shown as a link on the fleet page: a javascript: URL would run as
        # whoever clicks it (FLT-19).
        if value and not is_safe_link(value, site_paths=False):
            raise ValueError("aar_link must be an http(s) link")
        return value


class FleetPingPreviewRequest(BaseModel):
    """The fleet form's fields that shape the start ping."""

    type: EveFleetType
    description: str = ""
    objective: Optional[str] = None
    doctrine_id: Optional[int] = None
    doctrine_variant: Optional[DoctrineVariant] = None
    location_id: Optional[int] = None
    audience_id: Optional[int] = None
    host_group_id: Optional[int] = None
    # An allied fleet: the campaign's ally_fleet_audience, not audience_id.
    host_campaign_id: Optional[int] = None
    # The campaign the fleet counts towards: its forwarding rules get the
    # ping too.
    campaign_id: Optional[int] = None
    voice_option_id: Optional[int] = None
    voice_channel_id: Optional[str] = None
    mumble_open: bool = False
    # A group fleet open to the alliance is also posted to the corporation
    # channels that follow the group; a members-only one is not.
    open_to_alliance: bool = False


class FleetPingPreviewResponse(BaseModel):
    """The start ping exactly as the bot would post it."""

    channel_name: Optional[str] = None
    # True when the ping has a channel to post in. A group channel's name
    # can be unknown (Discord unreachable, channel not cached yet) while
    # the ping still goes out, so warn on this, not on channel_name.
    has_channel: bool = False
    payload: Dict[str, Any]
    # Corporations whose own Discord also gets this ping (with @here).
    also_posted_to: List[str] = []


class EveFleetMetric(BaseModel):
    fleet_id: int
    # Member rows across every tracked instance: a character tracked twice
    # counts twice. Kept for older readers; characters is the fleet's size.
    members: int
    # Distinct characters tracked in the fleet, across every instance.
    characters: int = 0
    time_region: str
    location_name: str
    status: str
    fc_corp_name: str
    corporation_id: Optional[int] = None
    corporation_name: Optional[str] = None
    audience_name: str


class EveFleetCommanderMetric(BaseModel):
    user_id: int
    primary_character_id: Optional[int] = None
    primary_character_name: Optional[str] = None
    corporation_id: Optional[int] = None
    corporation_name: Optional[str] = None
    fleet_count: int


class EveFleetCommander(BaseModel):
    """One member of the Fleet Commanders tribe group."""

    user_id: int
    primary_character_id: Optional[int] = None
    primary_character_name: Optional[str] = None
    corporation_id: Optional[int] = None
    corporation_name: Optional[str] = None
    rank_name: Optional[str] = None
    rank_order: Optional[int] = None
    timezone: TimezoneTag = TimezoneTag()
    fleets_total: int = 0
    fleets_this_month: int = 0
    last_led: Optional[datetime] = None


class UserActiveFleetResponse(BaseModel):
    character_id: int
    eve_fleet_id: int
    fleet_boss_id: int
    fleet_role: str


class StartFleetRequest(BaseModel):
    """Additional data for starting to track a fleet."""

    fc_character_id: Optional[int] = None


class StartFleetNowRequest(BaseModel):
    """Optional body for quick-start fleet (which character is in the fleet)."""

    fc_character_id: Optional[int] = None
    objective: Optional[str] = Field(default=None, max_length=200)
    # A fleet form-up location; the staging when left out.
    location_id: Optional[int] = None


class EveFleetRoleVolunteerResponse(BaseModel):
    id: int
    character_id: int
    character_name: str
    role: str
    subtype: Optional[str] = None
    quantity: Optional[int] = None
    # FC-assigned cyno system; only serialized for the FC and the pilot.
    solar_system_id: Optional[int] = None
    solar_system_name: Optional[str] = None

    class Config:
        from_attributes = True


class CreateEveFleetRoleVolunteerRequest(BaseModel):
    character_id: int
    role: str
    subtype: Optional[str] = None
    quantity: Optional[int] = None


class EveFleetFilter(str, Enum):
    ACTIVE = "active"
    UPCOMING = "upcoming"
    RECENT = "recent"


class AssignRoleVolunteerSystemRequest(BaseModel):
    """FC assigns (or clears) the system for a cyno volunteer."""

    solar_system_id: Optional[int] = None
    solar_system_name: Optional[str] = Field(default=None, max_length=255)


class EveFleetFitRolesResponse(BaseModel):
    """Roles a composition fit fills. Burst counts are keyed by kind."""

    links: bool = False
    burst_slots: int = 0
    bursts_online: Dict[str, int] = {}
    bursts_fitted: Dict[str, int] = {}
    cyno: bool = False
    logi: bool = False
    # A bubble or Micro Jump Field Generator fitted.
    interdiction: bool = False
    # Any ECM jammer or ECM burst fitted.
    ecm: bool = False
    # Two or more energy neutralizers fitted.
    neuts: bool = False


class EveFleetShipVolunteerResponse(BaseModel):
    id: int
    character_id: int
    character_name: str
    fitting_id: Optional[int] = None
    fleet_fitting_id: Optional[int] = None
    # The fit's name; for an off-doctrine hull, the hull's name.
    fitting_name: str
    ship_id: int
    # Set when the pilot brings a hull outside the composition.
    ship_type_id: Optional[int] = None
    off_doctrine: bool = False
    # The fleet's variant leaves this ship out: the pilot picks another.
    pick_again: bool = False
    # Command bursts the pilot will run online (kinds, canonical order).
    bursts: List[str] = []
    # FC-assigned cyno system; only serialized for the FC and the pilot.
    solar_system_id: Optional[int] = None
    solar_system_name: Optional[str] = None


class EveFleetFittingRefitOption(BaseModel):
    id: int
    name: str


class EveFleetCompositionEntryResponse(BaseModel):
    """One ship in the fleet's effective composition."""

    key: str
    fitting_id: Optional[int] = None
    fleet_fitting_id: Optional[int] = None
    name: str
    ship_id: int
    ship_name: str
    ship_group: str = ""
    role: str
    source: str
    eft_format: str
    refits: List[EveFleetFittingRefitOption]
    module_slots: Dict[str, str] = {}
    fit_roles: EveFleetFitRolesResponse = EveFleetFitRolesResponse()
    # The Fleet Roles guide it is listed under; None for Capitals and Alts.
    doctrine_role: Optional[FleetRole] = None
    # What every pilot who can should bring.
    main_ship: bool = False
    # Dread, carrier or FAX. None for every other hull.
    capital_class: Optional[CapitalClass] = None
    # The one of its class to bring first, or next. None: no order.
    capital_order: Optional[CapitalOrder] = None
    # What SRP pays for the hull. 0: not covered, or the viewer can't see SRP.
    srp_amount: int = 0
    # Whether it is one for the viewer to bring.
    viewer_fit: ViewerFit = "open"


class CreateEveFleetFittingRequest(BaseModel):
    """Add a catalog fitting (fitting_id) or a manual EFT fit (eft_format)."""

    fitting_id: Optional[int] = None
    eft_format: Optional[str] = None
    role: str = "primary"


class EveFleetFittingRefitModule(BaseModel):
    name: str
    quantity: int
    type_id: Optional[int] = None


class EveFleetFittingRefitResponse(BaseModel):
    id: int
    fitting_id: Optional[int] = None
    fleet_fitting_id: Optional[int] = None
    fitting_name: str
    ship_id: int
    refit_id: Optional[int] = None
    name: str
    cargo_modules: str
    modules: List[EveFleetFittingRefitModule]
    notes: str
    eft_format: str = ""
    esi_fitting_id: Optional[int] = None


class EveFleetRefitSwap(BaseModel):
    """One slot swap: the fitted module and the cargo module replacing it."""

    module_out: str = Field(max_length=255)
    module_in: str = Field(max_length=255)


class CreateEveFleetFittingRefitRequest(BaseModel):
    fitting_id: Optional[int] = None
    fleet_fitting_id: Optional[int] = None
    refit_id: Optional[int] = None
    name: Optional[str] = Field(default=None, max_length=255)
    cargo_modules: Optional[str] = None
    notes: Optional[str] = Field(default=None, max_length=200)
    # Custom refit built from slot swaps; cargo_modules/notes derive from
    # it when omitted and the refit EFT is saved in-game under the FC.
    swaps: Optional[List[EveFleetRefitSwap]] = None


class EveFleetFittingAccessResponse(BaseModel):
    """Whether the FC can save refits / custom fits in-game (ESI scope)."""

    can_publish: bool
    scope: str
    token_type: str
    character_id: Optional[int] = None
    character_name: Optional[str] = None


class EveFleetSupplyEntryResponse(BaseModel):
    """Availability of one composition entry at the fleet's staging location."""

    key: str
    fitting_id: Optional[int] = None
    fleet_fitting_id: Optional[int] = None
    contracts: Optional[int] = None
    market_fits: Optional[int] = None
    market_missing: List[str] = []


class EveFleetSupplyResponse(BaseModel):
    entries: List[EveFleetSupplyEntryResponse]


class ShipSelection(BaseModel):
    """
    Which composition entry a character brings, or ``ship_type_id``: a hull
    outside the composition. All three null = not flying.
    """

    character_id: int
    fitting_id: Optional[int] = None
    fleet_fitting_id: Optional[int] = None
    ship_type_id: Optional[int] = None
    # Command bursts to run online. Omitted: the fit's online bursts.
    bursts: Optional[List[str]] = None


class ShipSuggestionResponse(BaseModel):
    """The hull a character usually flies, as a composition entry."""

    fitting_id: Optional[int] = None
    fleet_fitting_id: Optional[int] = None
    ship_name: str
    fleets: int


class MyFleetPilotResponse(BaseModel):
    character_id: int
    character_name: str
    recent_fleets: bool
    # Main in the Minmatar Fleet Academy: may bring the fleet's Academy fits.
    can_fly_academy: bool = False
    selection: Optional[ShipSelection] = None
    # Pre-pick until the caller has saved a ship on this fleet. Not saved.
    suggestion: Optional[ShipSuggestionResponse] = None


class FleetComingPick(BaseModel):
    """A character in the ship one press of "I'm coming" puts it in."""

    character_id: int
    character_name: str
    # The composition entry's key.
    key: str


class FleetComingCharacter(BaseModel):
    character_id: int
    character_name: str
    # What it is bringing: a composition key, ``s:<type id>`` for a hull off
    # the list, or null.
    key: Optional[str] = None
    ship_id: Optional[int] = None
    ship_name: Optional[str] = None
    # The composition entries it flew in past fleets, the latest first.
    flown: List[str] = []


class FleetWaitingPilot(BaseModel):
    character_id: int
    character_name: str


class FleetComingResponse(BaseModel):
    """Who is coming, and what the caller is or would be bringing."""

    # The caller has a ship, or said they're coming before there were any.
    coming: bool
    plan: List[FleetComingPick]
    # The plan is the caller's last fleet on this fleet's doctrine.
    plan_same_doctrine: bool
    can_fly_academy: bool
    characters: List[FleetComingCharacter]
    # Characters coming per composition key; ``s:<type id>`` off the list.
    # Always every sign-up, also when the FC hides names.
    counts: Dict[str, int]
    # Pilots coming with no ship yet. Names only for who may see names.
    waiting_count: int
    waiting: List[FleetWaitingPilot]


class FleetComingDiscordRequest(BaseModel):
    discord_user_id: int


class FleetComingDiscordReply(BaseModel):
    """What the bot answers, privately, to a press on the fleet's ping."""

    message: str
    link_label: Optional[str] = None
    link_url: Optional[str] = None


class ScoutDiscordClaimRequest(BaseModel):
    discord_user_id: int
    # False hands it back.
    take: bool


class ScoutDiscordClaimReply(BaseModel):
    """What the bot answers, privately, to a press on the scouting post."""

    message: str
    link_label: Optional[str] = None
    link_url: Optional[str] = None
    # The presser holds the request: the answer gets a Hand back button.
    held: bool = False


class SetMyShipVolunteersRequest(BaseModel):
    selections: List[ShipSelection]


class MyFleetFittingResponse(BaseModel):
    """A custom EFT fit the caller has used on a previous fleet."""

    name: str
    ship_id: int
    ship_name: str
    eft_format: str


class EveFleetKillmailResponse(BaseModel):
    killmail_id: int
    killmail_time: datetime
    outcome: str
    solar_system_id: int
    solar_system_name: str
    victim_ship_type_id: int | None = None
    victim_ship_name: str
    victim_character_id: int | None = None
    victim_character_name: str
    isk_value: int
    fleet_pilots: int
    is_capsule: bool


class EveFleetKillsResponse(BaseModel):
    fleet_id: int
    tracked: bool
    isk_destroyed: int
    isk_lost: int
    ships_destroyed: int
    pods_destroyed: int
    ships_lost: int
    pods_lost: int
    killmails: List[EveFleetKillmailResponse]


class EveFleetRolePilot(BaseModel):
    """A pilot filling a role, from a ship volunteer or their ship in fleet."""

    character_id: int
    character_name: str
    ship_id: int
    ship_name: str
    fitting_name: str = ""
    source: str  # volunteer | in_fleet
    in_fleet: bool = False
    # Bursts of the row's kind this pilot runs (links rows only).
    count: int = 0
    # Set for a volunteered ship; the FC assigns cyno systems through it.
    ship_volunteer_id: Optional[int] = None
    solar_system_id: Optional[int] = None
    solar_system_name: Optional[str] = None


class EveFleetLinkCoverage(BaseModel):
    kind: str
    label: str
    pilots: List[EveFleetRolePilot]


class EveFleetRoleWanted(BaseModel):
    """Pilots a fleet wants per role; 0 is no target (list only)."""

    interdiction: int = 0
    neuts: int = 0
    ecm: int = 0


class EveFleetRoleCoverageResponse(BaseModel):
    """Who fills each fleet role, worked out from ships."""

    logi_fc: List[EveFleetRoleVolunteerResponse]
    links: List[EveFleetLinkCoverage]
    cynos: List[EveFleetRolePilot]
    logi: List[EveFleetRolePilot]
    interdiction: List[EveFleetRolePilot] = []
    ecm: List[EveFleetRolePilot] = []
    neuts: List[EveFleetRolePilot] = []
    wanted: EveFleetRoleWanted = EveFleetRoleWanted()


class FleetWindowFleet(BaseModel):
    id: int
    type: str
    type_label: str
    title: str
    description: str = ""
    doctrine_name: Optional[str] = None
    location_name: Optional[str] = None
    location_system_id: Optional[int] = None
    location_system_name: Optional[str] = None
    start_time: Optional[datetime] = None
    status: Optional[str] = None
    live: bool
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None
    fc_character_id: Optional[int] = None
    fc_name: Optional[str] = None
    # The FC's other character, when they run the fleet on it in game.
    fc_alt_character_id: Optional[int] = None
    fc_alt_name: Optional[str] = None
    fc_system_id: Optional[int] = None
    fc_system_name: Optional[str] = None


class FleetWindowShip(BaseModel):
    """One doctrine fit with live and signed-up counts."""

    key: str
    name: str
    ship_type_id: int
    ship_name: str
    role: str
    role_label: str
    flying: int
    signed_up: int
    # Changes when the fit is edited in place; empty for a hull with no fit.
    fit_rev: str = ""


class FleetWindowRole(BaseModel):
    role: str  # links | cyno | logi
    covered: bool


class FleetWindowNeed(BaseModel):
    kind: str  # ship | role
    count: int
    label: str
    ship_type_id: Optional[int] = None


class FleetWindowPilot(BaseModel):
    character_id: int
    character_name: str
    ship_type_id: int
    ship_name: str
    solar_system_id: int
    solar_system_name: str
    docked: bool
    doctrine: bool
    capsule: bool


class FleetWindowAttention(BaseModel):
    # capsule | off_doctrine | docked | away | not_in_fleet (signed up)
    reason: str
    names: List[str]


class FleetWindowLoss(BaseModel):
    killmail_id: int
    killmail_time: datetime
    ship_type_id: Optional[int] = None
    ship_name: str
    isk_value: int
    solar_system_name: str
    srp_filed: bool
    # False when SRP has no program for the hull: no File SRP button.
    srp_covered: bool = True


class FleetWindowFeedRow(BaseModel):
    """One killmail in the FC's kill feed."""

    killmail_id: int
    killmail_time: datetime
    outcome: str  # kill | loss
    ship_type_id: Optional[int] = None
    ship_name: str = ""
    victim_name: str = ""
    isk_value: int = 0
    solar_system_name: str = ""
    fleet_pilots: int = 0
    capsule: bool = False


class FleetWindowMe(BaseModel):
    character_ids: List[int]
    characters: List[FleetWindowPilot]
    ship_volunteers: Dict[int, str]  # character id -> composition key
    last_loss: Optional[FleetWindowLoss] = None


class FleetWindowCounts(BaseModel):
    in_fleet: int
    with_fc: int
    kills: int
    losses: int
    isk_destroyed: int
    isk_lost: int


class FleetWindowAfterAction(BaseModel):
    pilots: int
    duration_seconds: int
    losses: int
    srp_filed: int
    aar_link: Optional[str] = None


class FleetWindowFightHostile(BaseModel):
    name: str
    pilots: int


class FleetWindowRound(BaseModel):
    kind: str  # round | skirmish
    number: Optional[int] = None
    start: datetime
    end: datetime
    minutes: int
    kills: int
    losses: int
    isk_destroyed: int
    isk_lost: int
    efficiency: Optional[int] = None
    fighting: bool
    systems: List[str]
    hostiles: List[FleetWindowFightHostile]


class FleetWindowLatestRound(FleetWindowRound):
    # Ships killed and lost per bar, oldest first.
    bins: List[List[int]]


class FleetWindowFights(BaseModel):
    round_count: int
    skirmish_count: int
    latest: FleetWindowLatestRound
    earlier: List[FleetWindowRound]  # newest first


class FleetWindowCharge(BaseModel):
    """One ammo the doctrine weapon can load, from the fit or its cargo."""

    type_id: int
    name: str
    # A missile: optimal_km is its flight range and falloff_km is 0.
    optimal_km: float
    falloff_km: float
    # The one or two it does most of, largest first: "em", "thermal",
    # "kinetic", "explosive".
    damage_types: List[str]


class FleetWindowWeaponResponse(BaseModel):
    """One fit's weapon, with every skill at V."""

    # The fit, as in FleetWindowShip: its key, hull and doctrine role. The
    # role is empty for a catalog fitting read outside a fleet
    # (/window/weapon-fittings/{fitting_id}).
    key: str
    ship_name: str
    ship_type_id: int
    role: str
    type_id: int
    name: str
    cycle_s: float
    reload_s: float
    charges: List[FleetWindowCharge]
    # How many of the weapon the fit has online (the desktop draws one gun
    # slot each). Added later: older desktop versions ignore it.
    count: int = 1


class FleetWindowWeaponsResponse(BaseModel):
    """The FC Weapon Timer's fits for one fleet (/{fleet_id}/window/weapons)."""

    # Every fit in the fleet's composition that has a weapon, mainline
    # fits first.
    weapons: List[FleetWindowWeaponResponse]


class WeaponFittingRow(BaseModel):
    """One catalog fitting that has a weapon."""

    # "f:<fitting id>", the key the same fitting has in a fleet window.
    key: str
    fitting_id: int
    name: str
    ship_type_id: int
    ship_name: str
    # The hull class (the ship's group), e.g. "Battleship"; may be empty.
    ship_group: str
    weapon_type_id: int
    weapon_name: str


class WeaponFittingsResponse(BaseModel):
    """The catalog fittings with a weapon, by hull class then name."""

    fittings: List[WeaponFittingRow]


class FleetWindowResponse(BaseModel):
    """Everything the desktop fleet window shows, for one viewer."""

    mode: str  # fc | member | viewer
    fleet: FleetWindowFleet
    counts: FleetWindowCounts
    ships: List[FleetWindowShip]
    roles: List[FleetWindowRole]
    needs: List[FleetWindowNeed]
    me: FleetWindowMe
    # FC only: everyone else gets empty lists.
    pilots: List[FleetWindowPilot] = []
    attention: List[FleetWindowAttention] = []
    after_action: Optional[FleetWindowAfterAction] = None
    feed: List[FleetWindowFeedRow] = []
    # FC and pilots in fleet only; None before the first fight.
    fights: Optional[FleetWindowFights] = None


class MyFleetLoss(BaseModel):
    killmail_id: int
    killmail_time: datetime
    ship_type_id: Optional[int] = None
    ship_name: str = ""
    isk_value: int = 0
    solar_system_name: str = ""
    srp_status: str  # none | pending | approved | rejected
    srp_amount: int = 0
    # False when SRP has no program for the hull: not owed, no File SRP button.
    srp_covered: bool = True


class MyRecentFleet(BaseModel):
    fleet_id: int
    title: str
    type: str = ""
    type_label: str
    fc_character_id: Optional[int] = None
    fc_name: Optional[str] = None
    started_at: datetime
    ended_at: Optional[datetime] = None
    live: bool
    was_fc: bool
    kills: int
    losses: int
    isk_destroyed: int
    isk_lost: int
    aar_link: Optional[str] = None
    my_losses: List[MyFleetLoss] = []


class MyFleetSignup(BaseModel):
    fleet_id: int
    character_id: int
    character_name: str
    fit_name: str = ""
    ship_type_id: Optional[int] = None


class MyFleetsResponse(BaseModel):
    """The desktop window's Recent tab and the user's ship sign-ups."""

    fleets: List[MyRecentFleet] = []
    srp_owed: int = 0
    signups: List[MyFleetSignup] = []


class CurrentFleetWindowResponse(BaseModel):
    window: Optional[FleetWindowResponse] = None


class EveFleetResultOre(BaseModel):
    type_id: int
    name: str


class EveFleetResultMining(BaseModel):
    """A fleet's mining totals, and its largest ores by volume."""

    volume_m3: float
    isk_estimate: float
    ores: List[EveFleetResultOre]


class EveFleetResultResponse(BaseModel):
    """
    One fleet's stored kill totals (pods count towards ISK, not ships), its
    distinct characters and its mining totals (null with no ore).
    """

    fleet_id: int
    isk_destroyed: int
    isk_lost: int
    ships_destroyed: int
    pods_destroyed: int
    ships_lost: int
    pods_lost: int
    characters: int
    mining: Optional[EveFleetResultMining]


class EveFleetSrpLossResponse(BaseModel):
    """A ship the caller lost in a fleet, and where its SRP claim stands."""

    killmail_id: int
    # Null on a claim from before December 2026 the feed has no killmail for.
    killmail_time: datetime | None
    character_id: int
    character_name: str
    ship_type_id: int
    ship_name: str
    # What was claimed, or what SRP pays now; 0 when the hull isn't covered.
    amount: int
    filed: bool
    # available, pending, approved, rejected, expired or not_covered.
    status: str
    # Why it was rejected; empty otherwise.
    reason: str = ""
    decided_at: datetime | None = None
    expires_at: datetime | None = None
    solar_system_name: str = ""


class FleetFightSystem(BaseModel):
    id: int
    name: str
    mails: int


class FleetFightHull(BaseModel):
    type_id: int | None = None
    name: str
    count: int
    isk: int


class FleetFightHostile(BaseModel):
    group_id: int | None = None
    # "alliance" or "corporation", for the logo; older payloads lack it.
    kind: str | None = None
    name: str
    pilots: int
    ships_killed: int
    isk_killed: int


class FleetFightKillmail(BaseModel):
    killmail_id: int
    time: datetime
    outcome: str
    system_id: int
    system_name: str
    ship_type_id: int | None = None
    ship_name: str
    victim_name: str
    group_name: str
    isk: int
    pending: bool
    pod: bool
    pilots: int


class FleetFightLinks(BaseModel):
    zkillboard: str
    brtools: str
    evekill: str | None = None


class FleetFightSplitGap(BaseModel):
    at: datetime
    after: datetime
    seconds: int
    before_kills: int
    before_losses: int
    after_kills: int
    after_losses: int


class FleetFightTotals(BaseModel):
    ships_destroyed: int
    pods_destroyed: int
    ships_lost: int
    pods_lost: int
    isk_destroyed: int
    isk_lost: int
    isk_pending: int
    efficiency: int | None = None


class FleetFightRound(FleetFightTotals):
    kind: str
    number: int | None = None
    start: datetime
    end: datetime
    minutes: int
    systems: List[FleetFightSystem]
    mails: int
    our_pilots: int
    hostile_pilots: int
    hostiles: List[FleetFightHostile]
    hulls_killed: List[FleetFightHull]
    hulls_lost: List[FleetFightHull]
    biggest: List[FleetFightKillmail]
    killmails: List[FleetFightKillmail]
    links: FleetFightLinks
    split_gaps: List[FleetFightSplitGap]
    fighting: bool
    merge_edit_ids: List[int]
    split_edit_ids: List[int]


class FleetFightEventShip(BaseModel):
    name: str
    count: int


class FleetFightEvent(BaseModel):
    kind: str
    at: datetime
    count: int
    ships: List[FleetFightEventShip]


class FleetFightChart(BaseModel):
    start: datetime
    end: datetime
    bin_minutes: int
    bins: List[List[int]]


class FleetFightEdit(BaseModel):
    id: int
    kind: str
    start: datetime
    end: datetime | None = None
    created_by: str | None = None
    created_at: datetime


class EveFleetFightsResponse(BaseModel):
    """A fleet's killmails cut into rounds. ``status`` is building (not
    ready yet, ask again shortly), live, settling (ended, still filling in
    late killmails) or settled."""

    fleet_id: int
    status: str
    live: bool = False
    can_edit: bool = False
    computed_at: datetime | None = None
    settled_at: datetime | None = None
    feed_behind_since: datetime | None = None
    start: datetime | None = None
    end: datetime | None = None
    totals: FleetFightTotals | None = None
    round_count: int = 0
    skirmish_count: int = 0
    rounds: List[FleetFightRound] = []
    # The whole fleet's battle report links; missing on older payloads.
    links: FleetFightLinks | None = None
    events: List[FleetFightEvent] = []
    chart: FleetFightChart | None = None
    edits: List[FleetFightEdit] = []
    # Distinct characters tracked in the fleet (not one per account), and
    # hostile characters seen on its killmails. Capital and cyno pilots are
    # left out for viewers who are not Strategic FCs.
    our_pilots: int | None = None
    hostile_pilots: int | None = None


class FleetFightMergeRequest(BaseModel):
    start: datetime
    end: datetime


class FleetFightSplitRequest(BaseModel):
    at: datetime


class FleetBattleSegmentRequest(BaseModel):
    # Blank saves the window's times as its name.
    name: str = ""
    start: datetime
    end: datetime


class FleetBattleSegment(BaseModel):
    id: int
    name: str
    start: datetime
    end: datetime


class FleetAarMoment(BaseModel):
    # The engagement's start, for a moment the site filled in; else empty.
    at: str = ""
    time: str
    # What the site knows: "Siseide, 38 killed, 12 lost".
    label: str = ""
    text: str = ""
    auto: bool = False


class FleetAarGroup(BaseModel):
    id: int
    name: str
    kind: Optional[str] = None


class FleetAarBattleReport(BaseModel):
    slug: str
    title: str
    systems: List[str]
    groups: List[FleetAarGroup]


class FleetAarImage(BaseModel):
    id: int
    # Signed, for ten minutes.
    url: str


class FleetAarTotals(BaseModel):
    ships_destroyed: int
    isk_destroyed: int
    ships_lost: int
    isk_lost: int


class FleetAarPilot(BaseModel):
    character_id: int
    character_name: str


class FleetAarResponse(BaseModel):
    """A fleet's after action report. ``posted_at`` is null for a draft."""

    fleet_id: int
    title: str
    prologue: str
    moments: List[FleetAarMoment]
    went_well: List[str]
    next_time: List[str]
    closing: str
    battle_report: Optional[FleetAarBattleReport] = None
    images: List[FleetAarImage]
    # Pilots the text names with @.
    mentions: List[str]
    totals: Optional[FleetAarTotals] = None
    posted_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    can_edit: bool
    # The editor that saved last; an editor sends it back as ``loaded``.
    saved_in: str
    # "private", "group" or "campaign": the report stays out of #aars.
    site_only: str
    # Empty, "posting", "posted", "failed", "gone" or "site" (published while
    # it couldn't go to #aars; saving again posts it).
    discord: str
    # Who the writer can name; empty for readers.
    pilots: List[FleetAarPilot]
    can_add_screenshots: bool


class FleetAarMomentRequest(BaseModel):
    at: str = Field(default="", max_length=40)
    time: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    text: str = Field(default="", max_length=2000)
    auto: bool = False


class FleetAarRequest(BaseModel):
    # A Discord thread's name holds 100 characters.
    title: str = Field(default="", max_length=100)
    prologue: str = Field(default="", max_length=6000)
    moments: List[FleetAarMomentRequest] = Field(
        default_factory=list, max_length=60
    )
    went_well: List[Annotated[str, Field(max_length=500)]] = Field(
        default_factory=list, max_length=30
    )
    next_time: List[Annotated[str, Field(max_length=500)]] = Field(
        default_factory=list, max_length=30
    )
    closing: str = Field(default="", max_length=6000)
    # False takes the battle report off the AAR.
    battle_report: bool = True
    # In order; a screenshot left out is taken off.
    image_ids: List[int] = Field(default_factory=list, max_length=40)
    # False saves a draft only the fleet's managers see.
    post: bool = False
    # This editor's own random id, and the ``saved_in`` it started from: a
    # save over anyone else's is refused. Without them it isn't checked.
    editor: str = Field(default="", max_length=40)
    loaded: str = Field(default="", max_length=40)


class FleetAarImageRequest(BaseModel):
    size: int


class FleetAarImageUpload(BaseModel):
    id: int
    # Signed: the browser PUTs the file here with this content type.
    url: str
    content_type: str


class FleetAarBattleReportRequest(BaseModel):
    # The start of each fight that goes in, as /fights sends it.
    starts: List[datetime]
    # Made from the report's editor: it takes the place of the one there.
    replace: bool = False
