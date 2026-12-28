"""Structure browser API: /api/structures/locations/..."""

import logging
from datetime import datetime
from typing import List, Optional

from django.db import transaction
from django.utils import timezone
from django.views.decorators.cache import never_cache
from ninja import Router, Schema
from ninja.decorators import decorate_view
from pydantic import Field

from app.errors import ErrorResponse
from app.limits import MAX_NOTE_CHARS, MAX_PASTE_CHARS
from authentication import AuthBearer, AuthOptional
from campaigns.models import Campaign
from eveonline.models import EveLocation
from industry.helpers import reported_facilities as planner

from . import capabilities as caps
from . import dock_access as dock
from . import locations as svc
from . import tax_requests
from .endpoints.tax_requests.schemas import LocationTaxRequestRow
from .models import LocationAudienceGroup, LocationChange, LocationSubmission

logger = logging.getLogger(__name__)
router = Router(tags=["Structure browser"])


class RigBonus(Schema):
    category: str
    materials: Optional[float] = None
    time: Optional[float] = None
    cost: Optional[float] = None
    yield_bonus: Optional[float] = None


class LocationModule(Schema):
    name: str
    slot: str
    size: str
    label: str
    group: str = ""
    tier: str = ""
    best_tier: str = ""
    is_best: bool = False
    use: str = ""
    bonuses: List[RigBonus] = []
    upgrade: List[RigBonus] = []


class LocationService(Schema):
    name: str
    label: str
    type_id: Optional[int]


class LocationHolding(Schema):
    clones: int
    items: int


class LocationCard(Schema):
    location_id: int
    name: str
    short_name: str
    solar_system_id: int
    solar_system_name: str
    security: Optional[float]
    is_structure: bool
    type_id: Optional[int]
    type_name: str
    staging: bool
    deployment: bool
    industry_delivery: bool = False
    fleets: bool
    freight: bool
    freight_route: bool
    market: bool
    prices: bool
    industry_orders: int
    audience: str
    audience_groups: List[str]
    good_for: List[str]
    rigs: List[LocationModule]
    services: List[str]
    service_modules: List[LocationService]
    industry: bool
    manufacturing_index: Optional[float]
    reaction_index: Optional[float]
    facility_tax: Optional[float]
    index_discount: float
    office_fee_isk: int
    fitting_scanned_at: Optional[datetime]
    reinforce_hour: Optional[int]
    route_count: int
    planner_facility: Optional[str]
    freighter_dock: bool
    you: LocationHolding


class LocationList(Schema):
    locations: List[LocationCard]
    can_manage: bool
    can_add: bool


class LocationChangeEntry(Schema):
    id: int
    kind: str
    summary: str
    details: dict
    created_at: datetime
    user_name: str
    character_id: Optional[int]


class LocationRouteHere(Schema):
    origin: str
    isk_per_m3: float
    route_type: str


class DockAccessEntry(Schema):
    kind: str
    id: int
    name: str
    ticker: str = ""


class LocationCampaign(Schema):
    id: int
    slug: str
    name: str


class LocationDetail(LocationCard):
    description: str
    # The campaign a deployment serves; None when it serves none.
    deployment_campaign: Optional[LocationCampaign] = None
    dock_access: List[DockAccessEntry] = []
    planner_systems: List[str]
    routes_here: List[LocationRouteHere]
    fitting: List[LocationModule]
    audience_tribe_group_ids: List[int]
    changes: List[LocationChangeEntry]
    can_manage: bool
    # Both are False unless can_manage is also True.
    can_manage_market: bool
    can_link_campaign: bool
    can_view_assets: bool
    # Empty when nobody has set it, like facility_tax.
    reprocessing_tax: Optional[float]
    # An industry structure: signed-in pilots may suggest its taxes.
    takes_tax_requests: bool
    # The viewer already has a tax change here waiting for approval.
    tax_request_pending: bool


class LocationPatch(Schema):
    short_name: Optional[str] = Field(default=None, max_length=64)
    description: Optional[str] = Field(default=None, max_length=MAX_NOTE_CHARS)
    reinforce_hour: Optional[int] = None
    clear_reinforce_hour: bool = False
    audience: Optional[str] = None
    audience_tribe_group_ids: Optional[List[int]] = None
    good_for: Optional[List[str]] = None
    freight_active: Optional[bool] = None
    fleets_active: Optional[bool] = None
    market_active: Optional[bool] = None
    prices_active: Optional[bool] = None
    deployment_active: Optional[bool] = None
    # The campaign this deployment serves. Set clear_deployment_campaign to
    # unlink it.
    deployment_campaign_id: Optional[int] = None
    clear_deployment_campaign: bool = False
    freight_route_active: Optional[bool] = None
    industry_delivery: Optional[bool] = None
    # Corrects the EVE structure type. Set clear_type_id to remove it.
    type_id: Optional[int] = None
    clear_type_id: bool = False
    # Corporation or alliance names or tickers that may dock. None leaves
    # it alone; an empty list means anyone in the alliance.
    dock_access_names: Optional[List[str]] = None


class LocationFittingPaste(Schema):
    text: str = Field(max_length=MAX_PASTE_CHARS)


class LocationPaste(Schema):
    text: str = Field(max_length=MAX_PASTE_CHARS)


class LocationMatch(Schema):
    status: str
    location_id: Optional[int]
    source: str
    name: str
    solar_system_name: str
    type_id: Optional[int]
    type_name: str
    found_with: str


class LocationParseResult(Schema):
    name: str
    solar_system_name: str
    type_id: Optional[int]
    reinforce_hour: Optional[int]
    parts: List[str]
    modules: List[LocationModule]
    match: LocationMatch


class LocationDocked(Schema):
    character_id: int
    character_name: str
    location_id: int
    name: str
    listed: bool


class LocationSubmissionRequest(Schema):
    paste_text: str = Field(default="", max_length=MAX_PASTE_CHARS)
    name: str = Field(max_length=255)
    location_id: Optional[int] = None
    id_source: str = ""
    type_id: Optional[int] = None
    short_name: str = Field(default="", max_length=64)
    reinforce_hour: Optional[int] = None
    audience: str = EveLocation.AUDIENCE_PUBLIC
    audience_tribe_group_ids: List[int] = []
    good_for: List[str] = []
    description: str = Field(default="", max_length=MAX_NOTE_CHARS)


class LocationSubmissionRow(Schema):
    id: int
    name: str
    location_id: Optional[int]
    solar_system_name: str
    type_id: Optional[int]
    type_name: str
    audience: str
    good_for: List[str]
    rig_count: int
    status: str
    submitted_by: str
    created_at: datetime


class LocationDecline(Schema):
    reason: str = ""


class LocationRetire(Schema):
    reason: str = ""


class LocationRetired(Schema):
    location_id: int
    name: str


class LocationAttention(Schema):
    kind: str
    title: str
    detail: str
    location_id: Optional[int]


class HoldingItem(Schema):
    type_name: str
    count: int


class HoldingPilot(Schema):
    character_id: int
    name: str
    characters: List[str]
    items: int
    top_items: List[HoldingItem]


class HoldingType(Schema):
    type_id: int
    type_name: str
    count: int
    holders: int


class LocationHoldings(Schema):
    items: int
    pilots: List[HoldingPilot]
    by_item: List[HoldingType]


class LocationUserCorporation(Schema):
    corporation_id: int
    name: str
    pilots: int


class LocationUserPilot(Schema):
    character_id: int
    name: str
    corporation_id: Optional[int]
    corporation_name: str


class LocationUsers(Schema):
    corporations: List[LocationUserCorporation]
    pilots: List[LocationUserPilot]


class LocationManageRow(Schema):
    location_id: int
    name: str
    short_name: str
    solar_system_name: str
    type_id: Optional[int]
    type_name: str
    is_structure: bool
    freight: bool
    fleets: bool
    market: bool
    prices: bool
    staging: bool
    deployment: bool
    industry_delivery: bool = False
    price_baseline: bool
    audience: str
    audience_groups: List[str]


class LocationManage(Schema):
    submissions: List[LocationSubmissionRow]
    tax_requests: List[LocationTaxRequestRow]
    attention: List[LocationAttention]
    locations: List[LocationManageRow]
    # Retiring a market hub needs it.
    can_manage_market: bool


def _type_name(type_id: Optional[int], is_structure: bool) -> str:
    if type_id in svc.STRUCTURE_TYPE_NAMES:
        return svc.STRUCTURE_TYPE_NAMES[type_id]
    return "Structure" if is_structure else "NPC station"


def _group_names(location) -> List[str]:
    names = []
    for row in location.audience_groups.all():
        if row.tribe_group_id:
            names.append(row.tribe_group.name)
        elif row.corporation_id:
            names.append(row.corporation.name)
    return names


def _security_map(system_ids) -> dict:
    # pylint: disable=import-outside-toplevel
    from eveuniverse.models import EveSolarSystem

    return dict(
        EveSolarSystem.objects.filter(id__in=set(system_ids)).values_list(
            "id", "security_status"
        )
    )


MEDIUM_STRUCTURES = {35832, 35825, 35835}  # Astrahus, Raitaru, Athanor


STATION_REFRESH_DAYS = 7


def _stations(rows) -> dict:
    """NPC stations from eveuniverse: {id: (type id, ESI service names)},
    for card art and the station's services. Stations eveuniverse doesn't
    have, or last loaded over a week ago, are (re)loaded in the background
    for the next view."""
    # pylint: disable=import-outside-toplevel
    from datetime import timedelta

    from eveuniverse.models import EveStation

    ids = [
        row.location_id
        for row in rows
        if not row.is_structure and row.location_id < 100_000_000
    ]
    if not ids:
        return {}
    stale_before = timezone.now() - timedelta(days=STATION_REFRESH_DAYS)
    out = {}
    fresh = set()
    for station in EveStation.objects.filter(id__in=ids).prefetch_related(
        "services"
    ):
        out[station.id] = (
            station.eve_type_id,
            [s.name for s in station.services.all()],
        )
        if station.last_updated and station.last_updated >= stale_before:
            fresh.add(station.id)
    load = sorted(set(ids) - fresh)
    if load:
        # pylint: disable=import-outside-toplevel
        from app.celery import app

        try:
            app.signature(
                "structures.tasks.load_station_services", args=[load]
            ).delay()
        except Exception:  # pylint: disable=broad-except
            # A refresh for the next view; never fail this one over it.
            logger.warning("Could not queue station refresh", exc_info=True)
    return out


class CardContext:
    """Everything the cards need, fetched once for a list of locations."""

    def __init__(self, user, rows):
        ids = [row.location_id for row in rows]
        self.you = svc.holdings(user, ids)
        self.orders = svc.open_order_counts(ids)
        self.security = _security_map(row.solar_system_id for row in rows)
        self.routes = svc.route_counts(ids, user=user)
        self.stations = _stations(rows)
        self.indices = caps.cost_indices(row.solar_system_id for row in rows)
        system_ids = {row.solar_system_id for row in rows}
        self.planner_keys = planner.facility_keys_for_systems(system_ids)
        self.cost_bonuses = planner.system_cost_bonuses(system_ids)
        self.station_services = {
            sid: caps.station_service_modules(services)
            for sid, (_, services) in self.stations.items()
        }
        self.service_ids = caps.service_type_ids(
            [
                m.get("name", "")
                for row in rows
                for m in (row.fitting or [])
                if m.get("slot") == "service"
            ]
            + [
                m["name"]
                for modules in self.station_services.values()
                for m in modules
            ]
        )

    def fitting(self, location) -> list:
        """The scanned fit; for a station without one, its ESI services."""
        if location.is_structure or location.fitting:
            return location.fitting or []
        return self.station_services.get(location.location_id, [])


def _rigs(fitting, sec) -> List[dict]:
    return [
        {
            **m,
            # Labels come from the rig name, so older scans pick up renames.
            "label": svc.classify_module(m.get("name", "")).label
            or m.get("label", ""),
            "group": svc.rig_group(m.get("name", "")),
            **caps.rig_details(m, sec),
        }
        for m in fitting
        if m.get("slot") == "rig"
    ]


def _services(fitting, service_ids) -> List[dict]:
    return [
        {
            "name": m.get("name", ""),
            "label": m.get("label", ""),
            "type_id": service_ids.get(m.get("name", "")),
        }
        for m in fitting
        if m.get("slot") == "service"
    ]


def _costs(location, ctx: CardContext) -> dict:
    system_id = location.solar_system_id
    manufacturing, reaction = ctx.indices.get(system_id, (None, None))
    return {
        "planner_facility": ctx.planner_keys.get(int(system_id)),
        "manufacturing_index": manufacturing,
        "reaction_index": reaction,
        **planner.location_costs(
            location, ctx.cost_bonuses.get(int(system_id), 0.0)
        ),
        "office_fee_isk": caps.OFFICE_FEE_ISK,
    }


def _card(location, ctx: CardContext) -> dict:
    fitting = ctx.fitting(location)
    type_id = (
        location.type_id
        or ctx.stations.get(location.location_id, (None, []))[0]
    )
    sec = ctx.security.get(location.solar_system_id)
    return {
        "location_id": location.location_id,
        "name": location.location_name,
        "short_name": location.short_name,
        "solar_system_id": location.solar_system_id,
        "solar_system_name": location.solar_system_name,
        "security": round(sec, 4) if sec is not None else None,
        "is_structure": location.is_structure,
        "type_id": type_id,
        "type_name": _type_name(location.type_id, location.is_structure),
        "staging": location.staging_active,
        "deployment": location.deployment_active,
        "industry_delivery": location.industry_delivery,
        "fleets": location.fleets_active,
        "freight": location.freight_active,
        "freight_route": location.freight_route_active,
        "market": location.market_active,
        "prices": location.prices_active,
        "industry_orders": ctx.orders.get(location.location_id, 0),
        "audience": location.audience,
        "audience_groups": _group_names(location),
        "good_for": location.good_for or [],
        "rigs": _rigs(fitting, sec),
        "services": [
            m.get("label", "") for m in fitting if m.get("slot") == "service"
        ],
        "service_modules": _services(fitting, ctx.service_ids),
        "industry": caps.is_industry(fitting),
        "fitting_scanned_at": location.fitting_scanned_at,
        "reinforce_hour": location.reinforce_hour,
        "route_count": ctx.routes.get(location.location_id, 0),
        "freighter_dock": location.type_id not in MEDIUM_STRUCTURES,
        "you": ctx.you.get(location.location_id, {"clones": 0, "items": 0}),
        **_costs(location, ctx),
    }


def _user(request):
    user = getattr(request, "user", None)
    return user if user is not None and user.is_authenticated else None


@router.get(
    "",
    auth=AuthOptional(),
    response={200: LocationList},
    description="Locations on the structure browser that this user may see.",
)
@decorate_view(never_cache)
def list_locations(request):
    user = _user(request)
    rows = list(
        svc.visible_locations(user)
        .prefetch_related(
            "audience_groups__tribe_group", "audience_groups__corporation"
        )
        .order_by("-staging_active", "-deployment_active", "location_name")
    )
    ctx = CardContext(user, rows)
    return {
        "locations": [_card(row, ctx) for row in rows],
        "can_manage": bool(user) and svc.can_manage(user),
        "can_add": bool(user) and svc.can_view_alliance(user),
    }


# The history entry that carries a campaign's name after these words.
CAMPAIGN_LINKED = "linked the deployment to "


def _changes(location, shows_campaign: bool) -> List[dict]:
    out = []
    for change in LocationChange.objects.filter(
        location=location
    ).select_related("user")[:100]:
        character_id = None
        user_name = "The site"
        if change.user_id:
            user_name = change.user.username
            # pylint: disable=import-outside-toplevel
            from eveonline.helpers.characters import user_primary_character

            primary = user_primary_character(change.user)
            if primary:
                user_name = primary.character_name
                character_id = primary.character_id
            elif change.kind == "taxes":
                # Anyone signed in can suggest taxes, and a public structure
                # shows its history to everyone: no Discord names there.
                user_name = "A pilot"
        summary = change.summary
        if not shows_campaign and summary.startswith(CAMPAIGN_LINKED):
            summary = f"{CAMPAIGN_LINKED}a campaign"
        out.append(
            {
                "id": change.id,
                "kind": change.kind,
                "summary": summary,
                "details": change.details,
                "created_at": change.created_at,
                "user_name": user_name,
                "character_id": character_id,
            }
        )
    return out


@router.post(
    "/parse",
    auth=AuthBearer(),
    response={200: LocationParseResult, 403: ErrorResponse},
    description="Read a paste from the EVE client and look for the structure's ID.",
)
def post_parse(request, payload: LocationPaste):
    if not svc.can_view_alliance(request.user):
        return 403, {"detail": "You can't add structures."}
    parsed = svc.parse_paste(payload.text)
    match = svc.find_structure(request.user, parsed.name, parsed.type_id)
    return {
        "name": parsed.name,
        "solar_system_name": parsed.solar_system_name,
        "type_id": parsed.type_id or match.type_id,
        "reinforce_hour": parsed.reinforce_hour,
        "parts": parsed.parts,
        "modules": svc.modules_as_json(parsed.modules),
        "match": {
            "status": match.status,
            "location_id": match.location_id,
            "source": match.source,
            "name": match.name or parsed.name,
            "solar_system_name": match.solar_system_name
            or parsed.solar_system_name,
            "type_id": match.type_id or parsed.type_id,
            "type_name": _type_name(match.type_id or parsed.type_id, True),
            "found_with": match.found_with,
        },
    }


@router.get(
    "/docked/characters",
    auth=AuthBearer(),
    response={200: List[LocationDocked], 403: ErrorResponse},
    description="Where the user's characters are docked right now.",
)
def get_docked(request):
    if not svc.can_view_alliance(request.user):
        return 403, {"detail": "You can't add structures."}
    return svc.docked_locations(request.user)


def _submission_row(row: LocationSubmission) -> dict:
    submitted_by = ""
    if row.submitted_by_id:
        # pylint: disable=import-outside-toplevel
        from eveonline.helpers.characters import user_primary_character

        primary = user_primary_character(row.submitted_by)
        submitted_by = (
            primary.character_name if primary else row.submitted_by.username
        )
    return {
        "id": row.id,
        "name": row.name,
        "location_id": row.location_id,
        "solar_system_name": row.solar_system_name,
        "type_id": row.type_id,
        "type_name": _type_name(row.type_id, True),
        "audience": row.audience,
        "good_for": row.good_for,
        "rig_count": svc.fitting_summary(row.fitting)["rig"],
        "status": row.status,
        "submitted_by": submitted_by,
        "created_at": row.created_at,
    }


@router.post(
    "/submissions",
    auth=AuthBearer(),
    response={
        201: LocationSubmissionRow,
        400: ErrorResponse,
        403: ErrorResponse,
    },
    description="Send a structure for approval.",
)
def post_submission(request, payload: LocationSubmissionRequest):
    if not svc.can_view_alliance(request.user):
        return 403, {"detail": "You can't add structures."}
    name = payload.name.strip()
    if not name:
        return 400, {"detail": "The structure needs a name."}
    if payload.audience not in dict(EveLocation.AUDIENCE_CHOICES):
        return 400, {"detail": "Unknown audience."}
    if any(v not in svc.GOOD_FOR_CHOICES for v in payload.good_for):
        return 400, {"detail": "Unknown Good for tag."}
    if (
        payload.reinforce_hour is not None
        and not 0 <= payload.reinforce_hour <= 23
    ):
        return 400, {"detail": "Reinforce hour is 0 to 23."}
    if (
        payload.location_id
        and EveLocation.objects.filter(
            location_id=payload.location_id
        ).exists()
    ):
        return 400, {"detail": "This structure is already on the list."}
    if LocationSubmission.objects.filter(
        name__iexact=name, status=LocationSubmission.STATUS_PENDING
    ).exists():
        return 400, {
            "detail": "Someone already sent this structure for approval."
        }
    parsed = svc.parse_paste(payload.paste_text)
    system, _ = svc.split_structure_name(name)
    row = LocationSubmission.objects.create(
        location_id=payload.location_id,
        id_source=payload.id_source[:16],
        name=name,
        short_name=(payload.short_name or name)[:32],
        type_id=payload.type_id or parsed.type_id,
        solar_system_name=system,
        paste_text=payload.paste_text,
        fitting=svc.modules_as_json(parsed.modules),
        reinforce_hour=(
            payload.reinforce_hour
            if payload.reinforce_hour is not None
            else parsed.reinforce_hour
        ),
        audience=payload.audience,
        audience_tribe_group_ids=payload.audience_tribe_group_ids,
        good_for=payload.good_for,
        description=payload.description,
        submitted_by=request.user,
    )
    return 201, _submission_row(row)


@router.get(
    "/manage/overview",
    auth=AuthBearer(),
    response={200: LocationManage, 403: ErrorResponse},
    description="Approval queue, things to fix and every location.",
)
def get_manage(request):
    if not svc.can_manage(request.user):
        return _forbidden()
    locations = list(
        EveLocation.objects.all()
        .prefetch_related(
            "audience_groups__tribe_group", "audience_groups__corporation"
        )
        .order_by("-staging_active", "-freight_active", "short_name")
    )
    pending = (
        LocationSubmission.objects.filter(
            status=LocationSubmission.STATUS_PENDING
        )
        .select_related("submitted_by")
        .order_by("created_at")
    )
    return {
        "can_manage_market": svc.can_manage_market(request.user),
        "submissions": [_submission_row(row) for row in pending],
        "tax_requests": tax_requests.pending(),
        "attention": svc.attention_items(locations),
        "locations": [
            {
                "location_id": row.location_id,
                "name": row.location_name,
                "short_name": row.short_name,
                "solar_system_name": row.solar_system_name,
                "type_id": row.type_id,
                "type_name": _type_name(row.type_id, row.is_structure),
                "is_structure": row.is_structure,
                "freight": row.freight_active,
                "fleets": row.fleets_active,
                "market": row.market_active,
                "prices": row.prices_active,
                "staging": row.staging_active,
                "deployment": row.deployment_active,
                "industry_delivery": row.industry_delivery,
                "price_baseline": row.price_baseline,
                "audience": row.audience,
                "audience_groups": _group_names(row),
            }
            for row in locations
        ],
    }


@router.post(
    "/submissions/{submission_id}/approve",
    auth=AuthBearer(),
    response={
        200: LocationDetail,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
)
def approve(request, submission_id: int):
    if not svc.can_manage(request.user):
        return _forbidden()
    row = LocationSubmission.objects.filter(id=submission_id).first()
    if row is None:
        return 404, {"detail": "Submission not found."}
    try:
        location = svc.approve_submission(row, request.user)
    except svc.ApprovalError as error:
        return 400, {"detail": str(error)}
    return get_location(request, location.location_id)


@router.post(
    "/submissions/{submission_id}/decline",
    auth=AuthBearer(),
    response={
        200: LocationSubmissionRow,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
)
def decline(request, submission_id: int, payload: LocationDecline):
    if not svc.can_manage(request.user):
        return _forbidden()
    row = LocationSubmission.objects.filter(id=submission_id).first()
    if row is None:
        return 404, {"detail": "Submission not found."}
    try:
        svc.decline_submission(row, request.user, payload.reason)
    except svc.ApprovalError as error:
        return 400, {"detail": str(error)}
    return _submission_row(row)


# Routes with a path parameter come last so /parse, /submissions and
# /manage/... are matched first.
@router.get(
    "/{location_id}",
    auth=AuthOptional(),
    response={200: LocationDetail, 404: ErrorResponse},
)
@decorate_view(never_cache)
def get_location(request, location_id: int):
    user = _user(request)
    location = (
        svc.visible_locations(user).filter(location_id=location_id).first()
    )
    if location is None:
        return 404, {"detail": "Location not found."}
    card = _card(location, CardContext(user, [location]))
    manages = bool(user) and svc.can_manage(user)
    shows_campaign = bool(user) and svc.can_link_campaign(user)
    links_campaign = manages and shows_campaign
    card.update(
        {
            "description": location.description,
            # The slug spells an undisclosed campaign's name.
            "deployment_campaign": (
                _deployment_campaign(location) if links_campaign else None
            ),
            "dock_access": dock.dock_entries(location),
            "planner_systems": _planner_systems(),
            "routes_here": svc.routes_here(location.location_id, user),
            "fitting": location.fitting or [],
            "audience_tribe_group_ids": [
                row.tribe_group_id
                for row in location.audience_groups.all()
                if row.tribe_group_id
            ],
            "changes": _changes(location, shows_campaign),
            "can_manage": manages,
            "can_manage_market": manages and svc.can_manage_market(user),
            "can_link_campaign": links_campaign,
            "can_view_assets": bool(user) and user.is_superuser,
            "reprocessing_tax": location.reprocessing_tax,
            "takes_tax_requests": tax_requests.takes_requests(location),
            "tax_request_pending": bool(user)
            and tax_requests.has_pending(user, location),
        }
    )
    return card


def _deployment_campaign(location) -> Optional[dict]:
    campaign = location.deployment_campaign
    if campaign is None:
        return None
    return {"id": campaign.id, "slug": campaign.slug, "name": campaign.name}


def _planner_systems() -> List[str]:
    return [name for _, name in planner.facility_systems().values()]


def _forbidden():
    return 403, {"detail": "You can't manage locations."}


def _patch_denied(location, user, sent: dict) -> Optional[str]:
    """The part of a patch that structure management alone doesn't allow.
    Runs before validation, so a refusal says nothing about which campaigns
    exist."""
    changes_market = any(
        sent.get(flag) is not None and sent[flag] != getattr(location, flag)
        for flag in svc.MARKET_FLAGS
    )
    if changes_market and not svc.can_manage_market(user):
        return "You can't change Market or Price tracking."
    sets_campaign = sent.get("deployment_campaign_id") is not None or sent.get(
        "clear_deployment_campaign"
    )
    if sets_campaign and not svc.can_link_campaign(user):
        return "You can't change the deployment campaign."
    return None


def _patch_error(location, sent: dict) -> Optional[str]:
    if "audience" in sent and sent["audience"] not in dict(
        EveLocation.AUDIENCE_CHOICES
    ):
        return "Unknown audience."
    if "good_for" in sent and any(
        v not in svc.GOOD_FOR_CHOICES for v in sent["good_for"]
    ):
        return "Unknown Good for tag."
    type_id = sent.get("type_id")
    if type_id is not None and not (
        location.is_structure and type_id in svc.STRUCTURE_TYPE_NAMES
    ):
        return "Unknown structure type."
    hour = sent.get("reinforce_hour")
    if hour is not None and not 0 <= hour <= 23:
        return "Reinforce hour is 0 to 23."
    campaign_id = sent.get("deployment_campaign_id")
    if (
        campaign_id is not None
        and not sent.get("clear_deployment_campaign")
        and not Campaign.objects.filter(id=campaign_id).exists()
    ):
        return "Unknown campaign."
    if sent.get("prices_active") and not sent.get(
        "market_active", location.market_active
    ):
        return "Price tracking needs Market."
    if sent.get("dock_access_names"):
        _, unknown = dock.resolve_dock_names(sent["dock_access_names"])
        if unknown:
            return (
                "Unknown corporation or alliance: " + ", ".join(unknown) + "."
            )
    return None


def _patch_dock_access(location, user, sent: dict):
    names = sent.get("dock_access_names")
    if names is None:
        return
    entries, _ = dock.resolve_dock_names(names)
    before = dock.dock_entries(location)
    if dock.same_entries(entries, before):
        return
    location.dock_access = entries
    svc.record_change(
        location,
        user,
        "dock_access",
        "changed who can dock",
        {
            "from": dock.dock_tickers_of(before),
            "to": dock.dock_tickers_of(entries),
        },
    )


def _patch_details(location, user, sent: dict):
    short = (sent.get("short_name") or "")[:32]
    if short and short != location.short_name:
        location.short_name = short
        svc.record_change(
            location, user, "details", "renamed it", {"short_name": short}
        )
    description = sent.get("description")
    if "description" in sent and (description or "") != location.description:
        location.description = description or ""
        svc.record_change(location, user, "details", "edited About")
    hour = sent.get("reinforce_hour")
    if (
        sent.get("clear_reinforce_hour")
        and location.reinforce_hour is not None
    ):
        location.reinforce_hour = None
        svc.record_change(
            location, user, "details", "cleared the reinforce time"
        )
    elif not sent.get("clear_reinforce_hour") and hour is not None:
        if hour != location.reinforce_hour:
            location.reinforce_hour = hour
            svc.record_change(
                location,
                user,
                "details",
                "set the reinforce time",
                {"hour": hour},
            )
    good_for = sent.get("good_for")
    if good_for is not None and sorted(good_for) != sorted(
        location.good_for or []
    ):
        location.good_for = good_for
        svc.record_change(
            location,
            user,
            "details",
            "changed Good for",
            {"good_for": good_for},
        )


def _patch_type(location, user, sent: dict):
    if sent.get("clear_type_id"):
        type_id = None
    elif sent.get("type_id") is not None:
        type_id = sent["type_id"]
    else:
        return
    if location.type_id == type_id:
        return
    before = location.type_id
    location.type_id = type_id
    svc.record_change(
        location,
        user,
        "details",
        (
            f"set the type to {svc.STRUCTURE_TYPE_NAMES[type_id]}"
            if type_id
            else "cleared the structure type"
        ),
        {"from": before, "to": type_id},
    )


def _patch_audience(location, user, sent: dict):
    if "audience" not in sent:
        return
    before = location.get_audience_display()
    old_groups = sorted(
        location.audience_groups.exclude(tribe_group__isnull=True).values_list(
            "tribe_group_id", flat=True
        )
    )
    new_groups = []
    if sent["audience"] == EveLocation.AUDIENCE_GROUPS:
        new_groups = sorted(sent.get("audience_tribe_group_ids") or [])
    if sent["audience"] == location.audience and new_groups == old_groups:
        return
    location.audience = sent["audience"]
    location.audience_groups.all().delete()
    for group_id in new_groups:
        LocationAudienceGroup.objects.create(
            location=location, tribe_group_id=group_id
        )
    svc.record_change(
        location,
        user,
        "audience",
        "changed who can see it",
        {"from": before, "to": location.get_audience_display()},
    )


SITE_FLAGS = (
    ("freight_active", "Freight"),
    ("fleets_active", "Fleet form-up"),
    ("market_active", "Market"),
    ("prices_active", "Price tracking"),
    ("deployment_active", "Deployment"),
    ("freight_route_active", "Freight route"),
    ("industry_delivery", "Industry delivery"),
)


def _patch_flags(location, user, sent: dict):
    if sent.get("freight_active") is False and location.freight_active:
        # Same meaning as the admin: turning Freight off retires its routes.
        # pylint: disable=import-outside-toplevel
        from django.db.models import Q
        from freight.models import EveFreightRoute

        EveFreightRoute.objects.filter(
            Q(origin_location=location) | Q(destination_location=location)
        ).update(active=False)
    for flag, label in SITE_FLAGS:
        value = sent.get(flag)
        if value is None or getattr(location, flag) == value:
            continue
        setattr(location, flag, value)
        svc.record_change(
            location,
            user,
            "flags",
            f"turned {'on' if value else 'off'} {label}",
        )


def _patch_campaign(location, user, sent: dict):
    if sent.get("clear_deployment_campaign"):
        campaign = None
    elif sent.get("deployment_campaign_id") is not None:
        campaign = Campaign.objects.get(id=sent["deployment_campaign_id"])
    else:
        return
    if location.deployment_campaign_id == (campaign.id if campaign else None):
        return
    location.deployment_campaign = campaign
    svc.record_change(
        location,
        user,
        "flags",
        (
            f"{CAMPAIGN_LINKED}{campaign.name}"
            if campaign
            else "unlinked the deployment from its campaign"
        ),
    )


@router.patch(
    "/{location_id}",
    auth=AuthBearer(),
    response={
        200: LocationDetail,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
        409: ErrorResponse,
    },
)
def patch_location(request, location_id: int, payload: LocationPatch):
    if not svc.can_manage(request.user):
        return _forbidden()
    location = EveLocation.objects.filter(location_id=location_id).first()
    if location is None:
        return 404, {"detail": "Location not found."}
    sent = payload.dict(exclude_unset=True)
    denied = _patch_denied(location, request.user, sent)
    if denied:
        return 403, {"detail": denied}
    error = _patch_error(location, sent)
    if error:
        return 400, {"detail": error}
    with transaction.atomic():
        if sent.get("deployment_active"):
            svc.lock_all_locations()
        # Read again under a lock: the save below writes every column, and
        # would put back a tax approved since the first read.
        location = (
            EveLocation.objects.select_for_update()
            .filter(location_id=location_id)
            .first()
        )
        if location is None:
            return 404, {"detail": "Location not found."}
        if sent.get("deployment_active") and not location.deployment_active:
            active = svc.other_active_deployment(location)
            if active is not None:
                return 409, {"detail": svc.deployment_conflict_detail(active)}
        _patch_flags(location, request.user, sent)
        _patch_details(location, request.user, sent)
        _patch_audience(location, request.user, sent)
        _patch_dock_access(location, request.user, sent)
        _patch_campaign(location, request.user, sent)
        _patch_type(location, request.user, sent)
        location.save()
    return get_location(request, location_id)


@router.get(
    "/{location_id}/holdings",
    auth=AuthBearer(),
    response={200: LocationHoldings, 403: ErrorResponse, 404: ErrorResponse},
    description=(
        "Which alliance pilots hold items in this structure, and which "
        "items. Superusers only for now: it names pilots and what they hold."
    ),
)
def get_holdings(request, location_id: int):
    if not request.user.is_superuser:
        return 403, {"detail": "Only superusers can see holdings."}
    if not EveLocation.objects.filter(location_id=location_id).exists():
        return 404, {"detail": "Location not found."}
    return svc.alliance_holdings(location_id)


@router.get(
    "/{location_id}/users",
    auth=AuthOptional(),
    response={200: LocationUsers, 404: ErrorResponse},
    description=(
        "The corporations and pilots that use this location (items, clones, "
        "blueprints or recent industry jobs). Public to anyone who can see "
        "the location, so it names who, never how."
    ),
)
def get_users(request, location_id: int):
    user = _user(request)
    if (
        not svc.visible_locations(user)
        .filter(location_id=location_id)
        .exists()
    ):
        return 404, {"detail": "Location not found."}
    return svc.location_users(location_id)


@router.post(
    "/{location_id}/retire",
    auth=AuthBearer(),
    response={
        200: LocationRetired,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    description=(
        "Retire a location: it leaves the site, but fleets, orders and "
        "history keep it. Approving the same structure again adds it back."
    ),
)
def retire(request, location_id: int, payload: LocationRetire):
    if not svc.can_manage(request.user):
        return _forbidden()
    location = EveLocation.objects.filter(location_id=location_id).first()
    if location is None:
        return 404, {"detail": "Location not found."}
    # Retiring switches these off, which removes the market hub.
    if any(
        getattr(location, flag) for flag in svc.MARKET_FLAGS
    ) and not svc.can_manage_market(request.user):
        return 403, {
            "detail": (
                "You can't retire a structure with Market or Price tracking on."
            )
        }
    try:
        svc.retire_location(location, request.user, payload.reason)
    except svc.RetireError as error:
        return 400, {"detail": str(error)}
    return {"location_id": location_id, "name": location.location_name}


@router.post(
    "/{location_id}/fitting",
    auth=AuthBearer(),
    response={
        200: LocationDetail,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    description="Paste a new ship scan for a location.",
)
def post_fitting(request, location_id: int, payload: LocationFittingPaste):
    if not svc.can_view_alliance(request.user):
        return 403, {"detail": "You can't update structures."}
    location = (
        svc.visible_locations(request.user)
        .filter(location_id=location_id)
        .first()
    )
    if location is None:
        return 404, {"detail": "Location not found."}
    parsed = svc.parse_paste(payload.text)
    if not parsed.modules:
        return 400, {"detail": "No Standup modules found in the paste."}
    # A d-scan line in the paste fills a missing structure type; a known one
    # is never changed from here.
    new_type = None
    lines = svc.dscan_structures(payload.text) if not location.type_id else []
    if lines:
        own = location.location_name.casefold()
        new_type = next(
            (kind for name, kind in lines if name.casefold() == own), None
        )
        if new_type is None:
            return 400, {
                "detail": f"That d-scan line is for {lines[0][0]}, not "
                f"{location.location_name}."
            }
    new = svc.modules_as_json(parsed.modules)
    diff = svc.fitting_diff(location.fitting or [], new)
    location.fitting = new
    location.fitting_text = payload.text

    location.fitting_scanned_at = timezone.now()
    summary = "pasted a new ship scan"
    if new_type:
        location.type_id = new_type
        summary += f" and set the type to {svc.STRUCTURE_TYPE_NAMES[new_type]}"
    # Only the scan: a full save would put back a tax approved meanwhile.
    location.save(
        update_fields=[
            "fitting",
            "fitting_text",
            "fitting_scanned_at",
            "updated_at",
            *(["type_id"] if new_type else []),
        ]
    )
    svc.record_change(location, request.user, "fitting", summary, diff)
    return get_location(request, location_id)
