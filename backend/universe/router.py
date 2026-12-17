"""/api/universe: structures, the global timerboard and moons.

Visibility is enforced here (universe.access). A structure the caller may
not see answers 404, never 403, so a probe cannot tell it exists.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import List, Literal, Optional

from django.db.models import (
    Case,
    Count,
    Exists,
    F,
    IntegerField,
    Max,
    OuterRef,
    Prefetch,
    Q,
    Subquery,
    Value,
    When,
)
from django.db.models.functions import Coalesce
from django.utils import timezone
from ninja import Router, Schema

from app.errors import ErrorResponse
from authentication import AuthBearer
from campaigns.services import disclosure
from campaigns.services.timers import TYPE_NAMES, timer_stage
from eveonline.helpers.characters.identity import primary_refs_for_users
from eveonline.models import EveAlliance
from groups.helpers.feature_access import can_use_feature
from intel.affiliations.resolve import bloc_for, bloc_map
from intel.services.tasks import (
    can_take,
    delivery_label,
    link_delivery,
)
from moons.metenox import METENOX_TYPE_ID
from moons.models import (
    EveMoon,
    EveMoonDistribution,
    EveMoonScan,
    MetenoxKill,
)
from moons.parser import MoonParsingResult, process_moon_paste
from moons.profit import profit_breakdown
from moons.tasks import get_prices
from structures.models import EveStructure, EveStructureTimer
from structures.reported import (
    REPORTABLE_TYPES,
    ReportDetails,
    ReportError,
    candidates,
    clear_moon_drill,
    record_report,
    solar_system_id,
)
from universe.access import (
    MOONS_FEATURE,
    can_change_visibility,
    can_see_moon_contents,
    can_see_structure,
    visible_structures,
)

router = Router(tags=["Universe"])

STRUCTURES_FEATURE = "structures.view"
TIMERS_FEATURE = "structures.timers.view"
MOONS_PAGE_SIZE = 50
MOONS_MAX_PAGE_SIZE = 200
# The rarity chips: the moons worth fighting over.
MOON_RARITY_FILTERS = (64, 32, 16)

Visibility = Literal["alliance", "corporation", "private"]


class PilotRef(Schema):
    character_id: Optional[int] = None
    name: str = ""


class UniverseStructure(Schema):
    id: int
    esi_structure_id: Optional[int] = None
    name: str
    type_id: int
    type_name: str
    system_id: int
    system_name: str
    corporation_id: Optional[int] = None
    corporation_name: str = ""
    alliance_name: str = ""
    affiliated_alliance_name: str = ""
    reinforce_hour: Optional[int] = None
    state: str
    state_timer_end: Optional[datetime] = None
    # EFT text a pilot can paste into Pyfa, when the fit is known.
    fitting: Optional[str] = None
    visibility: Visibility
    source: Literal["esi", "reported"]
    reported_by: Optional[PilotRef] = None
    reported_at: Optional[datetime] = None
    last_confirmed_by: Optional[PilotRef] = None
    last_confirmed_at: Optional[datetime] = None
    can_change_visibility: bool = False
    # The hitlist and what scouts saw: empty unless the caller works intel.
    is_target: bool = False
    target_note: str = ""
    targeted_by: Optional[PilotRef] = None
    targeted_at: Optional[datetime] = None
    condition: Literal["", "reinforced", "low_power", "abandoned"] = ""
    condition_by: Optional[PilotRef] = None
    condition_at: Optional[datetime] = None
    # Set when this row is a Metenox already linked to a moon.
    moon_id: Optional[int] = None
    moon_label: Optional[str] = None


class DeliveredStructure(UniverseStructure):
    # With a task_id: whether the task took it. A task only takes what fits it.
    task_linked: Optional[bool] = None


class UniverseStructureList(Schema):
    structures: List[UniverseStructure]
    can_report: bool


class StructureMatchRequest(Schema):
    system_name: str
    type_id: int
    name: str = ""
    # When set, only the Metenox already linked to this moon is offered.
    moon_id: Optional[int] = None


class StructureMatchResponse(Schema):
    system_found: bool
    candidates: List[UniverseStructure]


class StructureReportRequest(Schema):
    # The structure the reporter picked from the candidates, or None for a
    # new one.
    structure_id: Optional[int] = None
    system_name: str
    type_id: int
    name: str = ""
    corporation_name: str = ""
    # Optional: left empty, it comes from the corporation.
    alliance_name: str = ""
    reinforce_hour: Optional[int] = None
    fitting: str = ""
    # The moon this Metenox drill sits on, from Universe > Moons. Ignored
    # unless the structure is a Metenox Moon Drill.
    moon_id: Optional[int] = None
    # When no scan exists yet: planet Roman numeral (for example VII) and
    # moon number instead of moon_id.
    moon_planet: Optional[str] = None
    moon_number: Optional[int] = None
    # Required when the picked drill is already linked to a different moon
    # and that move is allowed. Without it, the API asks for confirmation
    # instead of moving the drill silently.
    move_confirmed: bool = False
    # The intel task this report is for, if any.
    task_id: Optional[int] = None


class StructureReportResponse(Schema):
    # The same answer whatever the report touched, so it never reveals a
    # structure the reporter cannot see.
    status: Literal["recorded"]
    # With a task_id: whether the task took the report. It is saved either way.
    task_linked: Optional[bool] = None


class VisibilityRequest(Schema):
    visibility: Visibility


class UniverseTimer(Schema):
    id: int
    name: str
    structure_type: str
    type_name: str
    type_id: Optional[int] = None
    system: str
    state: str
    stage: int
    final: bool
    at: datetime
    alliance_name: str = ""
    corporation_name: str = ""
    campaign_name: str = ""
    campaign_slug: str = ""
    done: bool = False


class UniverseTimerList(Schema):
    timers: List[UniverseTimer]
    can_add: bool


class MoonOre(Schema):
    ore: str
    yield_percent: float


class MoonScanRef(Schema):
    reported_at: datetime
    reported_by: Optional[PilotRef] = None
    revenue: Optional[int] = None


class MoonProfitLine(Schema):
    name: str
    # A month's worth.
    units: int
    price: float
    isk: int


class MoonProfit(Schema):
    """Drill output and Metenox fuel a month, priced in Jita."""

    output: List[MoonProfitLine]
    fuel: List[MoonProfitLine]
    priced_at: Optional[datetime] = None


class MoonDrill(Schema):
    """A Metenox Moon Drill a pilot reported on this moon."""

    corporation_name: str = ""
    alliance_name: str = ""
    reported_at: Optional[datetime] = None
    last_confirmed_at: Optional[datetime] = None


class MoonMetenoxKill(Schema):
    killmail_id: int
    killed_at: datetime
    owner_corporation_id: Optional[int] = None
    owner_corporation_name: str = ""
    owner_alliance_id: Optional[int] = None
    owner_alliance_name: str = ""
    # The alliance (else corporation) that did the most damage.
    killer_id: Optional[int] = None
    killer_name: str = ""
    attacker_count: int = 0


class UniverseMoon(Schema):
    id: int
    system: str
    planet: str
    moon: int
    reported_by: Optional[PilotRef] = None
    last_scanned_at: Optional[datetime] = None
    # Null unless the caller may see moon contents.
    rarity: Optional[int] = None
    monthly_revenue: Optional[int] = None
    # Output value minus Metenox fuel; null until prices are known.
    monthly_net: Optional[int] = None
    profit: Optional[MoonProfit] = None
    ores: Optional[List[MoonOre]] = None
    scans: Optional[List[MoonScanRef]] = None
    # Metenox drills killed here, newest first.
    metenox_kills: Optional[List[MoonMetenoxKill]] = None
    # The drill on this moon. Owners are contents-only; timestamps may be
    # present for everyone so the UI can show Report vs Update.
    drill: Optional[MoonDrill] = None
    has_drill: bool = False
    has_current_drill: bool = False


class MoonRarityCount(Schema):
    rarity: int
    count: int


class UniverseMoonList(Schema):
    moons: List[UniverseMoon]
    can_view_contents: bool
    can_report: bool
    # One page of the matching moons; `total` counts them all.
    total: int = 0
    page: int = 1
    page_size: int = 0
    # Matching moons per rarity (search applied, rarity filter not);
    # rarity 0 counts them all.
    # Empty unless the caller may see moon contents.
    rarity_counts: List[MoonRarityCount] = []
    # Moons left out by hide_unprofitable (search and rarity applied).
    unprofitable_hidden: int = 0


class MoonChoice(Schema):
    """One known moon a Metenox report can be tied to."""

    id: int
    system: str
    planet: str
    moon: int


class MoonChoiceList(Schema):
    moons: List[MoonChoice]


class MoonReportRequest(Schema):
    paste: str


class MoonDrillClearResponse(Schema):
    status: Literal["cleared"]


# Rarity class of each moon ore (R4 ... R64).
ORE_RARITY = {
    "Bitumens": 4,
    "Coesite": 4,
    "Sylvite": 4,
    "Zeolites": 4,
    "Cobaltite": 8,
    "Euxenite": 8,
    "Scheelite": 8,
    "Titanite": 8,
    "Chromite": 16,
    "Otavite": 16,
    "Sperrylite": 16,
    "Vanadinite": 16,
    "Carnotite": 32,
    "Cinnabar": 32,
    "Pollucite": 32,
    "Zircon": 32,
    "Loparite": 64,
    "Monazite": 64,
    "Xenotime": 64,
    "Ytterbite": 64,
}


def _pilot(refs: dict, user_id) -> Optional[PilotRef]:
    if not user_id:
        return None
    ref = refs.get(user_id)
    if not ref:
        return PilotRef()
    return PilotRef(character_id=ref[0], name=ref[1])


def _fitting(structure: EveStructure) -> Optional[str]:
    """EFT text: a report's own paste, or ESI's service list."""
    text = (structure.fitting or "").strip()
    if not text:
        return None
    if structure.source == EveStructure.SOURCE_REPORTED:
        if text.startswith("["):
            return text
        return f"[{structure.type_name}, {structure.name}]\n{text}"
    try:
        services = json.loads(text)
    except ValueError:
        return text
    names = [
        service.get("name", "")
        for service in services
        if isinstance(service, dict) and service.get("name")
    ]
    lines = [f"[{structure.type_name}, {structure.name}]", "", *names]
    return "\n".join(lines)


def _alliance_name(structure: EveStructure) -> str:
    corporation = structure.corporation
    alliance = structure.owner_alliance_name
    if not alliance and corporation and corporation.alliance:
        alliance = corporation.alliance.name
    return alliance or ""


def _affiliations(rows: list[EveStructure]) -> dict[int, str]:
    """
    Structure id -> the bloc its owner fights for, from the intel
    affiliation database (confirmed only, since every pilot sees this). A
    row we have no bloc for keeps what an older report typed in.
    """
    alliance_ids = {
        name.lower(): alliance_id
        for alliance_id, name in EveAlliance.objects.filter(
            name__in={_alliance_name(s) for s in rows} - {""}
        ).values_list("alliance_id", "name")
    }
    blocs = bloc_map()
    found = {}
    for structure in rows:
        corporation = structure.corporation
        alliance = _alliance_name(structure)
        alliance_id = alliance_ids.get(alliance.lower())
        if alliance_id is None and corporation and corporation.alliance:
            alliance_id = corporation.alliance.alliance_id
        entry = bloc_for(
            corporation_id=corporation.corporation_id if corporation else None,
            alliance_id=alliance_id,
            confirmed_only=True,
            blocs=blocs,
        )
        bloc = entry["name"] if entry else ""
        if bloc and bloc.lower() == alliance.lower():
            bloc = ""
        found[structure.id] = bloc or structure.affiliated_alliance_name
    return found


def _intel_fields(structure: EveStructure, refs) -> dict:
    return {
        "is_target": structure.is_target,
        "target_note": structure.target_note,
        "targeted_by": _pilot(refs, structure.targeted_by_id),
        "targeted_at": structure.targeted_at,
        "condition": structure.condition,
        "condition_by": _pilot(refs, structure.condition_by_id),
        "condition_at": structure.condition_at,
    }


def _structure(
    structure: EveStructure, user, refs, affiliations, show_intel: bool
) -> UniverseStructure:
    corporation = structure.corporation
    alliance = _alliance_name(structure)
    return UniverseStructure(
        id=structure.id,
        esi_structure_id=structure.esi_structure_id,
        name=structure.name,
        type_id=structure.type_id,
        type_name=structure.type_name,
        system_id=structure.system_id,
        system_name=structure.system_name,
        corporation_id=corporation.corporation_id if corporation else None,
        corporation_name=structure.owner_name,
        alliance_name=alliance,
        affiliated_alliance_name=affiliations.get(structure.id, ""),
        reinforce_hour=structure.reinforce_hour,
        state=structure.state,
        state_timer_end=structure.state_timer_end,
        fitting=_fitting(structure),
        visibility=structure.visibility,
        source=structure.source,
        reported_by=_pilot(refs, structure.reported_by_id),
        reported_at=structure.reported_at,
        last_confirmed_by=_pilot(refs, structure.last_confirmed_by_id),
        last_confirmed_at=structure.last_confirmed_at,
        can_change_visibility=can_change_visibility(user, structure),
        **(_intel_fields(structure, refs) if show_intel else {}),
        moon_id=structure.moon_id,
        moon_label=(
            f"{structure.moon.system} {structure.moon.planet}-{structure.moon.moon}"
            if structure.moon_id and structure.moon is not None
            else None
        ),
    )


def serialize_structures(structures, user) -> List[UniverseStructure]:
    """Rows the caller was already checked to see (``visible_rows``)."""
    rows = list(structures)
    show_intel = can_take(user)
    pilot_ids = {s.reported_by_id for s in rows} | {
        s.last_confirmed_by_id for s in rows
    }
    if show_intel:
        pilot_ids |= {s.targeted_by_id for s in rows}
        pilot_ids |= {s.condition_by_id for s in rows}
    refs = primary_refs_for_users(pilot_ids - {None})
    affiliations = _affiliations(rows)
    return [_structure(s, user, refs, affiliations, show_intel) for s in rows]


def delivered_structure(
    user, structure, task_id: Optional[int]
) -> DeliveredStructure:
    """Deliver the structure to the task, and answer with it."""
    delivery = link_delivery(user, task_id, structure=structure)
    return DeliveredStructure(
        **serialize_structures([structure], user)[0].dict(),
        task_linked=None if task_id is None else delivery is not None,
    )


def visible_rows(user):
    return visible_structures(
        user,
        EveStructure.objects.select_related(
            "corporation", "corporation__alliance", "moon"
        ),
    )


@router.get(
    "/structures",
    auth=AuthBearer(),
    response={200: UniverseStructureList, 403: ErrorResponse},
)
def list_structures(request):
    """Every structure the caller may see, soonest timer first."""
    if not can_use_feature(request.user, STRUCTURES_FEATURE):
        return 403, ErrorResponse(detail="You cannot view structures")
    structures = visible_rows(request.user).order_by("system_name", "name")
    return UniverseStructureList(
        structures=serialize_structures(structures, request.user),
        can_report=True,
    )


@router.post(
    "/structures/match",
    auth=AuthBearer(),
    response={200: StructureMatchResponse, 403: ErrorResponse},
)
def match_structures(request, payload: StructureMatchRequest):
    """Step one of a report: the structures in that system the reporter
    can see with the same type or a similar name."""
    if not can_use_feature(request.user, STRUCTURES_FEATURE):
        return 403, ErrorResponse(detail="You cannot report structures")
    system_id = solar_system_id(payload.system_name)
    if system_id is None:
        return StructureMatchResponse(system_found=False, candidates=[])
    rows = visible_rows(request.user).filter(system_id=system_id)
    if payload.moon_id is not None:
        rows = rows.filter(moon_id=payload.moon_id)
    picked = candidates(
        rows, payload.type_id, payload.name, payload.system_name
    )
    return StructureMatchResponse(
        system_found=True,
        candidates=serialize_structures(picked, request.user),
    )


@router.post(
    "/structures/report",
    auth=AuthBearer(),
    response={
        200: StructureReportResponse,
        400: ErrorResponse,
        403: ErrorResponse,
    },
)
def report_structure(request, payload: StructureReportRequest):
    if not can_use_feature(request.user, STRUCTURES_FEATURE):
        return 403, ErrorResponse(detail="You cannot report structures")
    visible = visible_structures(request.user)
    picked = None
    if payload.structure_id is not None:
        picked = visible.filter(id=payload.structure_id).first()
        if picked is None:
            return 400, ErrorResponse(detail="Pick a structure from the list")
    details = ReportDetails(
        system_name=payload.system_name,
        type_id=payload.type_id,
        name=payload.name,
        corporation_name=payload.corporation_name,
        alliance_name=payload.alliance_name,
        reinforce_hour=payload.reinforce_hour,
        fitting=payload.fitting,
    )
    try:
        structure = record_report(
            request.user,
            details,
            picked,
            visible,
            moon_id=payload.moon_id,
            moon_planet=payload.moon_planet,
            moon_number=payload.moon_number,
            move_confirmed=payload.move_confirmed,
        )
    except ReportError as error:
        return 400, ErrorResponse(detail=str(error))
    # The label is the reporter's own words: the row may be one they cannot
    # see, so nothing here comes from it.
    delivery = link_delivery(
        request.user,
        payload.task_id,
        structure=structure,
        label=delivery_label(
            payload.system_name,
            REPORTABLE_TYPES[payload.type_id],
            payload.name,
        ),
    )
    return StructureReportResponse(
        status="recorded",
        task_linked=(
            None if payload.task_id is None else delivery is not None
        ),
    )


@router.get(
    "/structures/{structure_id}",
    auth=AuthBearer(),
    response={200: UniverseStructure, 403: ErrorResponse, 404: ErrorResponse},
)
def get_structure(request, structure_id: int):
    if not can_use_feature(request.user, STRUCTURES_FEATURE):
        return 403, ErrorResponse(detail="You cannot view structures")
    structure = visible_rows(request.user).filter(id=structure_id).first()
    if structure is None:
        return 404, ErrorResponse(detail="Structure not found")
    return serialize_structures([structure], request.user)[0]


@router.patch(
    "/structures/{structure_id}/visibility",
    auth=AuthBearer(),
    response={200: UniverseStructure, 403: ErrorResponse, 404: ErrorResponse},
)
def set_visibility(request, structure_id: int, payload: VisibilityRequest):
    structure = visible_rows(request.user).filter(id=structure_id).first()
    if structure is None:
        return 404, ErrorResponse(detail="Structure not found")
    if not can_change_visibility(request.user, structure):
        return 403, ErrorResponse(
            detail="Only the owning corporation's directors and station "
            "managers can change who sees this structure"
        )
    structure.visibility = payload.visibility
    structure.save(update_fields=["visibility"])
    return serialize_structures([structure], request.user)[0]


@router.post(
    "/structures/{structure_id}/confirm",
    auth=AuthBearer(),
    response={200: DeliveredStructure, 403: ErrorResponse, 404: ErrorResponse},
)
def confirm_structure(
    request, structure_id: int, task_id: Optional[int] = None
):
    """A pilot saw it still standing."""
    if not can_use_feature(request.user, STRUCTURES_FEATURE):
        return 403, ErrorResponse(detail="You cannot report structures")
    structure = visible_rows(request.user).filter(id=structure_id).first()
    if structure is None or not can_see_structure(request.user, structure):
        return 404, ErrorResponse(detail="Structure not found")
    structure.last_confirmed_at = timezone.now()
    structure.last_confirmed_by = request.user
    structure.save(update_fields=["last_confirmed_at", "last_confirmed_by"])
    return delivered_structure(request.user, structure, task_id)


# How long a finished timer stays on the board.
TIMERS_DONE_WINDOW = timedelta(days=7)


@router.get(
    "/timers",
    auth=AuthBearer(),
    response={200: UniverseTimerList, 403: ErrorResponse},
)
def list_timers(request):
    """Every structure timer, across all campaigns: upcoming soonest first,
    then the last week's finished timers, newest first."""
    if not can_use_feature(request.user, TIMERS_FEATURE):
        return 403, ErrorResponse(detail="You cannot view structure timers")
    now = timezone.now()
    timers = (
        EveStructureTimer.objects.filter(timer__gte=now - TIMERS_DONE_WINDOW)
        .select_related("structure", "campaign")
        .prefetch_related(
            Prefetch(
                "campaign_structures",
                to_attr="recon_rows",
            ),
            "campaign_structures__campaign",
        )
    )
    hidden = set(
        EveStructure.objects.filter(
            id__in=[t.structure_id for t in timers if t.structure_id]
        )
        .exclude(id__in=visible_structures(request.user).values("id"))
        .values_list("id", flat=True)
    )
    rows = []
    for timer in timers:
        if timer.structure_id in hidden:
            continue
        stage, final = timer_stage(timer.type, timer.state)
        campaign = timer.campaign
        recon = timer.recon_rows[0] if timer.recon_rows else None
        if campaign is None and recon is not None:
            campaign = recon.campaign
        rows.append(
            UniverseTimer(
                id=timer.id,
                name=timer.structure.name if timer.structure else timer.name,
                structure_type=timer.type,
                type_name=TYPE_NAMES.get(timer.type, timer.type),
                type_id=(
                    timer.structure.type_id
                    if timer.structure
                    else (recon.type_id if recon else None)
                ),
                system=timer.system_name,
                state=timer.state,
                stage=stage,
                final=final,
                at=timer.timer,
                alliance_name=timer.alliance_name or "",
                corporation_name=timer.corporation_name or "",
                campaign_name=(
                    disclosure.display_name(campaign, request.user)
                    if campaign
                    else ""
                ),
                campaign_slug=(
                    disclosure.address(campaign, request.user)
                    if campaign
                    else ""
                ),
                done=timer.timer <= now,
            )
        )
    upcoming = sorted((r for r in rows if not r.done), key=lambda r: r.at)
    done = sorted(
        (r for r in rows if r.done), key=lambda r: r.at, reverse=True
    )
    return UniverseTimerList(
        timers=upcoming + done,
        can_add=can_use_feature(request.user, "structures.timers.manage"),
    )


@router.get(
    "/moons/choices",
    auth=AuthBearer(),
    response={200: MoonChoiceList, 403: ErrorResponse},
)
def moon_choices(request, system_name: str = ""):
    """Moons we have scanned in one system, for the Metenox report picker.

    Only pilots who can see moons get the list. An unknown system, or one
    with no scans, is an empty list so the report can still be saved.
    """
    if not can_use_feature(request.user, MOONS_FEATURE):
        return 403, ErrorResponse(detail="You cannot view moons")
    name = system_name.strip()
    if not name:
        return MoonChoiceList(moons=[])
    rows = EveMoon.objects.filter(system__iexact=name).order_by(
        "planet", "moon"
    )
    return MoonChoiceList(
        moons=[
            MoonChoice(
                id=row.id, system=row.system, planet=row.planet, moon=row.moon
            )
            for row in rows
        ]
    )


@router.get(
    "/moons",
    auth=AuthBearer(),
    response={200: UniverseMoonList, 403: ErrorResponse},
)
def list_moons(
    request,
    page: int = 1,
    page_size: int = MOONS_PAGE_SIZE,
    q: str = "",
    rarity: int = 0,
    hide_unprofitable: bool = False,
):
    """One page of the moons we know about, searched by system, planet,
    moon number and (for those who see contents) ore. Contents (ores,
    scans, ISK a month, Metenox kills, the reported drill) are null unless
    the caller may see them, so the shape never changes; only they can
    filter by rarity and hide moons whose fuel costs more than they earn."""
    if not can_use_feature(request.user, MOONS_FEATURE):
        return 403, ErrorResponse(detail="You cannot view moons")
    contents = can_see_moon_contents(request.user)
    page_size = max(1, min(page_size, MOONS_MAX_PAGE_SIZE))
    page = max(1, page)

    moons = EveMoon.objects.all()
    for token in q.split():
        match = Q(system__icontains=token) | Q(planet__iexact=token)
        if token.isdigit():
            match |= Q(moon=int(token))
        if contents:
            match |= Exists(
                EveMoonDistribution.objects.filter(
                    moon=OuterRef("pk"), ore__icontains=token
                )
            )
        moons = moons.filter(match)

    rarity_counts = []
    unprofitable_hidden = 0
    if contents:
        moons = moons.annotate(rarity=_moon_rarity())
        if hide_unprofitable:
            moons = moons.annotate(
                has_reported_drill=_current_drill_exists(),
            )
            losing = moons.filter(monthly_net__lte=0, has_reported_drill=False)
            if rarity:
                losing = losing.filter(rarity=rarity)
            unprofitable_hidden = losing.count()
            moons = moons.exclude(monthly_net__lte=0, has_reported_drill=False)
        counts = dict(
            moons.order_by()
            .values_list("rarity")
            .annotate(n=Count("id"))
            .values_list("rarity", "n")
        )
        rarity_counts = [
            MoonRarityCount(rarity=0, count=sum(counts.values()))
        ] + [
            MoonRarityCount(rarity=r, count=counts.get(r, 0))
            for r in MOON_RARITY_FILTERS
        ]
        if rarity:
            moons = moons.filter(rarity=rarity)
        moons = moons.order_by(
            F("monthly_net").desc(nulls_last=True), "-monthly_revenue", "id"
        )
    else:
        moons = moons.annotate(last_scan=Max("scans__reported_at")).order_by(
            F("last_scan").desc(nulls_last=True), "-id"
        )

    total = moons.count()
    offset = (page - 1) * page_size
    moons = list(
        moons[offset : offset + page_size].prefetch_related(
            *_moon_prefetches()
        )
    )
    user_ids = {m.reported_by_id for m in moons if m.reported_by_id}
    for moon in moons:
        user_ids |= {
            s.reported_by_id for s in moon.scan_rows if s.reported_by_id
        }
    refs = primary_refs_for_users(user_ids)
    # Own-scan ISK uses get_prices(); call it once for the page, and only
    # when this viewer has an own-scan row. Each call is several queries
    # and can enqueue history fetches.
    prices = None
    if not contents and any(
        moon.scan_rows and moon.scan_rows[0].reported_by_id == request.user.id
        for moon in moons
    ):
        prices = get_prices()
    # The drill owner is named only when the viewer can see that structure.
    owner_visible = (
        _visible_drill_ids(request.user, moons) if contents else set()
    )
    rows = []
    for moon in moons:
        latest = moon.scan_rows[0] if moon.scan_rows else None
        row = UniverseMoon(
            id=moon.id,
            system=moon.system,
            planet=moon.planet,
            moon=moon.moon,
            reported_by=_pilot(refs, moon.reported_by_id),
            last_scanned_at=latest.reported_at if latest else None,
        )
        _fill_list_moon_row_contents(
            row, moon, latest, contents, request.user.id, refs, prices
        )
        _fill_list_moon_drill_state(row, moon, owner_visible)
        rows.append(row)
    return UniverseMoonList(
        moons=rows,
        can_view_contents=contents,
        can_report=True,
        total=total,
        page=page,
        page_size=page_size,
        rarity_counts=rarity_counts,
        unprofitable_hidden=unprofitable_hidden,
    )


def _fill_list_moon_row_contents(
    row, moon, latest, contents, viewer_id, refs, prices=None
):
    """Ores, ISK and drill on one list row when the caller may see them."""
    if contents:
        row.rarity = moon.rarity or None
        row.monthly_revenue = moon.monthly_revenue
        row.monthly_net = moon.monthly_net
        if moon.profit.get("output"):
            row.profit = MoonProfit(**moon.profit)
        row.metenox_kills = [
            MoonMetenoxKill(
                killmail_id=k.killmail_id,
                killed_at=k.killed_at,
                owner_corporation_id=k.owner_corporation_id,
                owner_corporation_name=k.owner_corporation_name,
                owner_alliance_id=k.owner_alliance_id,
                owner_alliance_name=k.owner_alliance_name,
                killer_id=k.killer_id,
                killer_name=k.killer_name,
                attacker_count=k.attacker_count,
            )
            for k in moon.kill_rows
        ]
        row.ores = [
            MoonOre(ore=o.ore, yield_percent=float(o.yield_percent))
            for o in moon.ores
        ]
        row.scans = [
            MoonScanRef(
                reported_at=s.reported_at,
                reported_by=_pilot(refs, s.reported_by_id),
                revenue=s.revenue,
            )
            for s in moon.scan_rows
        ]
    elif latest and latest.reported_by_id == viewer_id:
        rarity = _rarity_from_ores(o.ore for o in moon.ores)
        row.rarity = rarity or None
        breakdown = profit_breakdown(moon.ores, prices) if prices else None
        if breakdown is not None:
            row.monthly_revenue = breakdown["revenue"]
            row.monthly_net = breakdown["net"]
            if breakdown["output"]:
                row.profit = MoonProfit(
                    output=[
                        MoonProfitLine(**line) for line in breakdown["output"]
                    ],
                    fuel=[
                        MoonProfitLine(**line) for line in breakdown["fuel"]
                    ],
                    priced_at=timezone.now(),
                )
        row.ores = [
            MoonOre(ore=o.ore, yield_percent=float(o.yield_percent))
            for o in moon.ores
        ]
        row.scans = [
            MoonScanRef(
                reported_at=s.reported_at,
                reported_by=_pilot(refs, s.reported_by_id),
                revenue=s.revenue,
            )
            for s in moon.scan_rows
            if s.reported_by_id == viewer_id
        ]


def _moon_prefetches():
    """Ores, scans, drills and kills for one page (kills for drill state)."""
    return [
        Prefetch(
            "evemoondistribution_set",
            queryset=EveMoonDistribution.objects.order_by("-yield_percent"),
            to_attr="ores",
        ),
        Prefetch(
            "scans",
            queryset=EveMoonScan.objects.order_by("-reported_at", "-id"),
            to_attr="scan_rows",
        ),
        Prefetch(
            "metenox_kills",
            queryset=MetenoxKill.objects.order_by(
                "-killed_at", "-killmail_id"
            ),
            to_attr="kill_rows",
        ),
        _drill_prefetch(),
    ]


def _drill_prefetch():
    """Metenox drills on a moon, most recently confirmed first."""
    return Prefetch(
        "drills",
        queryset=EveStructure.objects.filter(type_id=METENOX_TYPE_ID)
        .select_related("corporation", "corporation__alliance")
        .order_by(
            F("last_confirmed_at").desc(nulls_last=True),
            F("reported_at").desc(nulls_last=True),
            "-id",
        ),
        to_attr="drill_rows",
    )


def _drill_is_current(drill, kill_rows) -> bool:
    confirmed = drill.last_confirmed_at or drill.reported_at
    if confirmed is None:
        return True
    for kill in kill_rows:
        if kill.killed_at > confirmed:
            return False
    return True


def _visible_drill_ids(user, moons) -> set[int]:
    """Ids of the page's current drills that this viewer may see."""
    drill_ids = [m.drill_rows[0].pk for m in moons if m.drill_rows]
    if not drill_ids:
        return set()
    return set(
        visible_structures(
            user, EveStructure.objects.filter(pk__in=drill_ids)
        ).values_list("pk", flat=True)
    )


def _fill_list_moon_drill_state(row, moon, owner_visible: set[int]) -> None:
    rows = getattr(moon, "drill_rows", None) or []
    kills = getattr(moon, "kill_rows", None) or []
    if not rows:
        row.has_drill = False
        row.has_current_drill = False
        row.drill = None
        return
    drill = rows[0]
    row.has_drill = True
    row.has_current_drill = _drill_is_current(drill, kills)
    if drill.pk in owner_visible:
        row.drill = MoonDrill(
            corporation_name=drill.owner_name or "",
            alliance_name=_alliance_name(drill),
            reported_at=drill.reported_at,
            last_confirmed_at=drill.last_confirmed_at,
        )
    else:
        row.drill = MoonDrill(
            reported_at=drill.reported_at,
            last_confirmed_at=drill.last_confirmed_at,
        )


def _current_drill_exists():
    """A Metenox on the moon that no newer kill has removed."""
    kill_after_drill = MetenoxKill.objects.filter(
        moon_id=OuterRef("moon_id"),
        killed_at__gt=Coalesce(
            OuterRef("last_confirmed_at"),
            OuterRef("reported_at"),
        ),
    )
    return Exists(
        EveStructure.objects.filter(
            moon_id=OuterRef("pk"),
            type_id=METENOX_TYPE_ID,
            deleted__isnull=True,
        ).filter(~Exists(kill_after_drill))
    )


def _rarity_from_ores(ore_names) -> int:
    """Rarest ore class on a moon from ore names (0 when none match)."""
    values = [ORE_RARITY.get(name, 0) for name in ore_names]
    return max(values) if values else 0


def _moon_rarity():
    """The rarity of a moon's rarest ore (0 when it has none we know)."""
    by_rarity = {}
    for ore, value in ORE_RARITY.items():
        by_rarity.setdefault(value, []).append(ore)
    rarest = (
        EveMoonDistribution.objects.filter(moon=OuterRef("pk"))
        .annotate(
            r=Case(
                *[
                    When(ore__in=ores, then=Value(value))
                    for value, ores in by_rarity.items()
                ],
                default=Value(0),
                output_field=IntegerField(),
            )
        )
        .order_by("-r")
        .values("r")[:1]
    )
    return Coalesce(Subquery(rarest), Value(0))


@router.post(
    "/moons/{moon_id}/clear-drill",
    auth=AuthBearer(),
    response={
        200: MoonDrillClearResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
)
def clear_moon_drill_endpoint(request, moon_id: int):
    """Clear a reported drill or unlink an ESI row when nothing is on
    the moon. Only callers who may see moon contents (Strategic FCs,
    the alliance's structure managers, and superusers) can remove a
    drill; reporting and updating stay open to anyone who can report
    structures. A drill the caller cannot see counts as no drill."""
    if not can_use_feature(request.user, STRUCTURES_FEATURE):
        return 403, ErrorResponse(detail="You cannot report structures")
    if not can_see_moon_contents(request.user):
        return 403, ErrorResponse(detail="You cannot remove moon drills")
    moon = EveMoon.objects.filter(pk=moon_id).first()
    if moon is None:
        return 404, ErrorResponse(detail="Moon not found")
    if not clear_moon_drill(moon, visible_structures(request.user)):
        return 400, ErrorResponse(detail="No drill is reported on this moon")
    return MoonDrillClearResponse(status="cleared")


@router.post(
    "/moons/report",
    auth=AuthBearer(),
    response={200: MoonParsingResult, 403: ErrorResponse},
)
def report_moons(request, payload: MoonReportRequest):
    """Paste from the moon survey scanner. Any pilot who sees moons can
    report them; each moon's scan is kept."""
    if not can_use_feature(request.user, MOONS_FEATURE):
        return 403, ErrorResponse(detail="You cannot report moons")
    return process_moon_paste(payload.paste, user_id=request.user.id)


__all__ = ["router", "REPORTABLE_TYPES"]
