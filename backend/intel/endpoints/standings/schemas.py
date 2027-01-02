"""Requests and responses of /api/intel/standings."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from ninja import Schema
from pydantic import Field

from app.limits import MAX_PASTE_CHARS

# A broken up coalition leaves its agreement with each of its alliances.
MAX_GROUPS = 80
# A coalition is one of ours: its id isn't EVE's.
GroupKind = Literal["alliance", "corporation", "coalition"]
Standing = Literal["friend", "frenemy", "developing", "enemy", "neutral"]
RecordAudience = Literal["alliance", "fleet_commanders", "diplomats"]
# An agreement has its own, each including the ones after it.
AgreementAudience = Literal["alliance", "members", "leaders", "strategic"]
Audience = RecordAudience | AgreementAudience
RecordKind = Literal[
    "structure", "staging", "ship_cache", "agreement", "contact", "note"
]
Target = Literal[
    "everything",
    "xl_structures",
    "l_structures",
    "m_structures",
    "drills",
    "pocos",
    "miners",
    "capitals",
]
Purpose = Literal["main", "capitals", "militia", "other"]

Verdict = Literal["confirmed", "rejected"]
RecommendationReason = Literal[
    "drill_lost",
    "drill_destroyed",
    "skyhook_lost",
    "offices_destroyed",
    "deaths",
    "new_ship",
    "timer_owner",
    "timer_defended",
    "scan",
    "holds",
]


class StandingGroupRef(Schema):
    kind: GroupKind
    id: int
    name: str
    logo_id: int | None = Field(
        default=None,
        description="A coalition's only: the alliance whose logo it has.",
    )


class PromisedRegion(Schema):
    id: int
    name: str


class Promises(Schema):
    """What one side promised the other."""

    no_shooting: list[Target] = Field(
        description="What they don't shoot; everything stands alone."
    )
    regions: list[PromisedRegion] = Field(
        description="Where they stay out of the other's fights."
    )
    no_warmongering: bool


class StandingGroup(StandingGroupRef):
    standing: Standing | None = Field(
        description="None when only something is saved about it."
    )
    talking_about: str = Field(description="Only while developing.")
    we_promised: Promises = Field(
        description="What we have to keep to, over every agreement that "
        "holds now."
    )
    stagings: list[str]
    structures: int
    alliances: list[StandingGroupRef] = Field(
        description="A coalition's only: the first five in it."
    )
    alliance_count: int


class StartingGroup(StandingGroupRef):
    standing: Standing


class StartingCampaign(Schema):
    id: int
    name: str
    groups: list[StartingGroup]


class StandingsResponse(Schema):
    groups: list[StandingGroup]
    can_edit: bool
    campaign: StartingCampaign | None = Field(
        description="Before anyone added a group: whose sides to start from."
    )


class StandingAgreement(Schema):
    id: int
    groups: list[StandingGroupRef]
    we_promised: Promises
    they_promised: Promises
    until: date | None = Field(description="The last day it holds.")
    audience: AgreementAudience


class StandingAgreementsResponse(Schema):
    agreements: list[StandingAgreement] = Field(
        description="Those that hold and this pilot may see, the one that "
        "ends first on top."
    )


class StandingSearchResult(StandingGroupRef):
    standing: Standing | None
    coalition: str = Field(
        default="", description="The coalition this alliance is in."
    )


class StandingSearchResponse(Schema):
    results: list[StandingSearchResult]


class ShipCount(Schema):
    type_id: int
    name: str
    count: int


class RecordOut(Schema):
    id: int
    kind: RecordKind
    audience: Audience
    system_id: int | None
    system_name: str
    place: str
    type_id: int | None
    purpose: str
    ships: list[ShipCount]
    text: str
    we_promised: Promises | None = Field(description="Agreements only.")
    they_promised: Promises | None = Field(description="Agreements only.")
    blue: bool = Field(description="We agreed to be blue in EVE.")
    until: date | None = Field(description="The last day it holds.")
    ended_on: date | None = Field(description="None while it holds.")
    agreed_with: str
    about: str = Field(
        description="The group it was saved on: on a coalition's page also "
        "one of its alliances."
    )
    groups: list[StandingGroupRef] = Field(
        description="Every group in the agreement."
    )
    character_id: int | None
    character_name: str
    role: str
    discord_name: str
    discord_id: str | None
    our_character_id: int | None
    our_character_name: str
    writer_id: int | None
    writer_name: str
    created_at: datetime
    updated_at: datetime
    can_change: bool = Field(
        description="This pilot can change and remove it."
    )


class KnownStructure(Schema):
    record_id: int | None = Field(
        description="Set when it was saved here; null when it was reported."
    )
    type_id: int
    type_name: str
    system_name: str
    place: str
    state: str
    timer: datetime | None
    last_seen: datetime | None
    audience: RecordAudience
    owner: str


class FliesWith(Schema):
    kind: str
    id: int
    name: str
    relation: str
    likely: bool
    affiliation_id: int | None
    share: float | None
    since: date | None


class FightSystem(Schema):
    system_id: int
    name: str
    kills: int


class FightsIn(Schema):
    days: int = Field(description="How many days the counts cover.")
    systems: list[FightSystem]


class RecommendationProof(Schema):
    at: datetime
    type_id: int
    type_name: str
    place: str
    killmail_id: int | None
    other_kind: str
    other_id: int | None
    other_name: str


class Recommendation(Schema):
    key: str
    kind: Literal["structure", "staging", "ship_cache"]
    reason: RecommendationReason
    type_id: int | None
    type_name: str
    system_name: str
    places: list[str]
    count: int
    pilots: int
    days: int
    name: str
    who: str
    proof: list[RecommendationProof]


class DecidedRecommendation(Recommendation):
    id: int
    verdict: Verdict


class Recommendations(Schema):
    ready: bool = Field(description="Their kills were read at least once.")
    items: list[Recommendation] = Field(description="Surest first.")
    decided: list[DecidedRecommendation] = Field(
        description="Decided in the last day, which can be undone."
    )


class RecommendationRequest(Schema):
    key: str = Field(max_length=200)
    verdict: Verdict


class BlueWarning(Schema):
    state: Literal["not_blue", "still_blue"]
    ended_on: date | None
    alliances: list[str] = Field(
        description="On a coalition's page: those that differ."
    )


class GroupPageResponse(StandingGroupRef):
    standing: Standing | None
    talking_about: str = Field(description="Only while developing.")
    coalition: StandingGroupRef | None = Field(
        description="The one this alliance is in. Its standing and "
        "agreements count."
    )
    alliances: list[StandingGroupRef] = Field(
        description="Every alliance in it, when this is a coalition."
    )
    can_edit: bool
    adds: list[RecordKind] = Field(
        description="What this pilot can add here; empty for who only reads."
    )
    saves_for: list[RecordAudience] = Field(
        description="Who this pilot can save it for, agreements aside."
    )
    saves_agreements_for: list[AgreementAudience] = Field(
        description="Who this pilot can save an agreement for."
    )
    reading: bool = Field(description="Its kills are being read for now.")
    main_alliance: str
    blue_warning: BlueWarning | None = Field(
        description="Our contacts in EVE disagree with an agreement. "
        "None for pilots who can't change it."
    )
    records: list[RecordOut]
    structures: list[KnownStructure]
    flies_with: list[FliesWith]
    fights_in: FightsIn | None
    recommendations: Recommendations | None = Field(
        description="None for pilots who can't decide on them."
    )


class StandingRequest(Schema):
    standing: Standing
    main_alliance: str | None = Field(
        default=None,
        max_length=128,
        description="Exact name; empty for none, left out to keep it.",
    )
    talking_about: str | None = Field(
        default=None,
        max_length=80,
        description="What we talk about with a developing group. Everyone "
        "in the alliance reads it. Left out to keep it; any other standing "
        "clears it.",
    )


class GroupRef(Schema):
    kind: GroupKind
    id: int


class PromisesRequest(Schema):
    no_shooting: list[Target] = Field(default=[], max_length=8)
    region_ids: list[int] = Field(default=[], max_length=30)
    no_warmongering: bool = False


class RecordFields(Schema):
    audience: Audience
    system_id: int | None = None
    place: str = Field(default="", max_length=100)
    type_id: int | None = None
    purpose: Purpose | None = None
    ships: str = Field(default="", max_length=MAX_PASTE_CHARS)
    text: str = Field(default="", max_length=4000)
    we_promised: PromisesRequest = PromisesRequest()
    they_promised: PromisesRequest = PromisesRequest()
    blue: bool | None = None
    until: date | None = None
    agreed_with: str = Field(default="", max_length=100)
    groups: list[GroupRef] | None = Field(
        default=None,
        max_length=MAX_GROUPS,
        description="Every group in the agreement; left out to keep them.",
    )
    pilot: str = Field(default="", max_length=64)
    role: str = Field(default="", max_length=100)
    discord_name: str = Field(default="", max_length=100)
    our_pilot: str = Field(default="", max_length=64)


class RecordRequest(RecordFields):
    kind: RecordKind


class DoneResponse(Schema):
    ok: bool = True


class CampaignStandingsRequest(Schema):
    campaign_id: int


class CampaignStandingsResponse(Schema):
    added: int


class CoalitionRequest(Schema):
    name: str = Field(max_length=60)
    standing: Standing
    alliance_ids: list[int] = Field(
        max_length=60,
        description="In order: the first one's logo is the coalition's.",
    )
    talking_about: str | None = Field(default=None, max_length=80)


class CoalitionChangeRequest(CoalitionRequest):
    was_alliance_ids: list[int] = Field(
        description="Its alliances when the form was opened, in any order. "
        "Refused when they changed since, so that nobody takes one out "
        "without knowing it was there.",
    )


class CoalitionResponse(Schema):
    id: int


class CoalitionMemberRequest(Schema):
    alliance_id: int


class OfferedAlliance(Schema):
    id: int
    name: str
    share: float | None


class CoalitionOptionsResponse(Schema):
    flies_with: str = Field(description="The first alliance picked.")
    offered: list[OfferedAlliance] = Field(
        description="Who flies with it and isn't in a coalition, surest first."
    )
    agreements: list[str] = Field(
        description="The alliances picked whose agreement will cover them "
        "all, as far as this pilot can see."
    )
