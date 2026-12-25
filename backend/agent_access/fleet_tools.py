"""Tools for whoever runs a fleet (#3850, step 4): schedule or change one,
the ships it wants, and who shares its command channel.

Each saves through the website's own endpoint, for whoever may do it there.
None of them pings anyone, cancels a fleet or starts one, and none knows
private fleets (docs/fleets/private-fleets.md).
"""

from __future__ import annotations

import hashlib
from collections import Counter
from datetime import datetime, timezone as dt_timezone

from django.utils import timezone
from eveuniverse.models import EveGroup, EveType

from app.links import fleet_url
from campaigns.models import Campaign, CampaignStatus
from eveonline.models import EveCharacter, EveLocation
from fittings.models import EveDoctrine, EveFitting
from fleets.endpoints.catalog.post_create_fleet import create_fleet
from fleets.endpoints.fleet.delete_fleet_fitting import delete_fleet_fitting
from fleets.endpoints.fleet.delete_fleet_refit import delete_fleet_refit
from fleets.endpoints.fleet.fleet_coming import CLOSED
from fleets.endpoints.fleet.patch_fleet import _payload_for, update_fleet
from fleets.endpoints.fleet.post_fleet_copy import copy_fleet_to_date
from fleets.endpoints.fleet.post_fleet_fitting import create_fleet_fitting
from fleets.endpoints.fleet.post_fleet_refit import create_fleet_refit
from fleets.endpoints.helpers import (
    _fleet_authorized,
    _fleet_manager,
    is_strategic_fc,
)
from fleets.endpoints.private.schemas import ShipTargetLine, ShipTargetsRequest
from fleets.endpoints.private.targets import put_fleet_targets
from fleets.endpoints.schemas import (
    CopyEveFleetRequest,
    CreateEveFleetFittingRefitRequest,
    CreateEveFleetFittingRequest,
    CreateEveFleetRequest,
    EveFleetRefitSwap,
    UpdateEveFleetRequest,
)
from fleets.helpers.composition import fleet_composition
from fleets.helpers.copy_fleet import can_schedule_for_host, copy_denied
from fleets.helpers.eft_items import refit_eft_from_swaps
from fleets.helpers.esi_fittings import fitting_publisher, missing_scope_detail
from fleets.helpers.fleet_form_access import (
    can_create_alliance_fleets,
    can_host_group_fleets,
)
from fleets.helpers.fleet_location import default_staging_location
from fleets.helpers.schedule_fleet import group_fleet_error, past_start_error
from fleets.models import (
    EveFleet,
    EveFleetAudience,
    EveFleetFitting,
    EveFleetFittingRefit,
    EveFleetShipTarget,
)
from groups.helpers.feature_access import can_use_feature
from tribes.helpers.publishing import KIND_FLEET, publishable_groups
from voice.endpoints.delete_fleet_co_fc import delete_fleet_co_fc
from voice.endpoints.get_fleet_voice import get_fleet_voice
from voice.endpoints.post_fleet_co_fc import post_fleet_co_fc
from voice.endpoints.schemas import VoiceCharacterRequest
from voice.permissions import is_voice_admin

from . import site_calls
from .arguments import choice_of, misfit, need, text, whole_id
from .fitting_tools import SpecError, _checked_fit
from .models import AgentArea
from .rules import RIGHT_AWAY, Action, ChangeTool, Plan, one_match
from .site_calls import NOT_FOUND, SiteRefused

TYPES = ("non_strategic", "strategic", "training", "npsi")
ON_OFF = {"on": True, "off": False}
MOST_TARGET_LINES = 20
MOST_MATCHES = 20
NOT_YET = "not scheduled"
NOT_THE_FC = "Only this fleet's FC may change it."


def _right_away(*questions: str) -> Action:
    return Action(questions, RIGHT_AWAY)


# Who runs fleets ----------------------------------------------------------


def schedules_fleets(user) -> bool:
    """May schedule or edit a fleet on the site, for the alliance or for a
    tribe group."""
    return (
        can_create_alliance_fleets(user)
        or can_host_group_fleets(user)
        or is_strategic_fc(user)
    )


def commands_fleets(user) -> bool:
    """Runs fleets: may schedule one, or is the FC of one."""
    return (
        schedules_fleets(user)
        or EveFleet.objects.filter(created_by=user).exists()
    )


def seen_fleet(user, fleet_id: int) -> EveFleet:
    """A fleet this pilot sees on the site. Private ones aren't there."""
    fleet = EveFleet.objects.filter(pk=fleet_id).first()
    if (
        fleet is None
        or site_calls.private_fleet(fleet_id)
        or not _fleet_authorized(site_calls.site_request(user), fleet)
    ):
        raise SiteRefused(NOT_FOUND)
    return fleet


def led_fleet(user, fleet_id: int) -> EveFleet:
    """A fleet this pilot runs, by the site's rule for its FC settings."""
    fleet = seen_fleet(user, fleet_id)
    if not _fleet_manager(site_calls.site_request(user), fleet):
        raise SiteRefused(NOT_THE_FC)
    return fleet


def _not_over(fleet: EveFleet) -> None:
    if fleet.status in CLOSED:
        raise SiteRefused("This fleet is over")


def _passes(error) -> None:
    """Raise the (status, body) a website check answered, if it did."""
    if isinstance(error, tuple):
        body = error[1]
        raise SiteRefused(
            body["detail"] if isinstance(body, dict) else body.detail
        )


# Words --------------------------------------------------------------------


def eve_time(value: str, name: str) -> datetime:
    """An argument with an EVE time in it."""
    try:
        moment = datetime.fromisoformat(value.strip())
    except ValueError as e:
        raise misfit(
            f"{name} takes a date and time in EVE time, such as "
            f"2027-01-15 19:30, not “{value[:40]}”."
        ) from e
    if moment.tzinfo is None:
        return moment.replace(tzinfo=dt_timezone.utc)
    return moment.astimezone(dt_timezone.utc)


def at(moment: datetime, seconds: bool = False) -> str:
    form = "%Y-%m-%d %H:%M:%S" if seconds else "%Y-%m-%d %H:%M"
    return f"{moment.astimezone(dt_timezone.utc):{form}}"


def said(words: str, own: bool) -> str:
    """Text a person wrote, in a value an assistant reads: the pilot's own
    as it is, and someone else's only by its length and a mark that moves
    when it does. The reading tools have it, marked as written by a person."""
    words = (words or "").strip()
    if not words:
        return "none"
    if own and len(words) <= 600:
        return f"“{words}”"
    mark = hashlib.sha256(words.encode()).hexdigest()[:8]
    return f"{len(words)} characters ({mark})"


def _on_off(value) -> str:
    return "on" if value else "off"


def _listed(parts) -> str:
    return ", ".join(parts) or "none"


# Scheduling ---------------------------------------------------------------

SCHEDULE = {
    "create": _right_away(
        "Did the pilot give this start time, and is it in EVE time?",
        "Is this the audience or tribe group the pilot named?",
        "Has the pilot read the objective and briefing other pilots will see?",
    ),
    "edit": _right_away(
        "Is this the fleet the pilot means?",
        "If the time or place moved, does the pilot know that pilots who "
        "signed up aren't told?",
    ),
    "copy": _right_away(
        "Is this the fleet the pilot means?",
        "Did the pilot give the new start time, and is it in EVE time?",
    ),
}

# The arguments an edit can change, and what each is called in a preview.
WORDS = {
    "type": "type",
    "start": "starts",
    "objective": "objective",
    "briefing": "briefing",
    "audience": "for",
    "location": "form-up",
    "doctrine": "doctrine",
    "campaign": "campaign",
    "hide_names": "hide who signed up",
    "track_mining": "track mining",
    "open_to_alliance": "open to the alliance",
    "on_schedule": "on the schedule",
}


def _described(fleet: EveFleet, own: bool, only=tuple(WORDS)) -> str:
    """The fleet's settings, as a preview and the change log have them."""
    campaign = fleet.campaign
    group = fleet.host_group
    who = group or fleet.audience
    values = {
        "type": fleet.get_type_display(),
        "start": f"{at(fleet.start_time)} EVE",
        "objective": said(fleet.objective, own),
        "briefing": said(fleet.description, own),
        "audience": who.name if who else "none",
        "location": (
            fleet.location.location_name if fleet.location else "none"
        ),
        "doctrine": fleet.doctrine.name if fleet.doctrine else "none",
        "campaign": (
            (site_calls.UNNAMED if campaign.undisclosed else campaign.name)
            if campaign
            else "none"
        ),
        "hide_names": _on_off(fleet.hide_volunteers),
        "track_mining": _on_off(fleet.track_mining),
    }
    if group:
        values["open_to_alliance"] = _on_off(fleet.open_to_alliance)
        values["on_schedule"] = _on_off(fleet.on_schedule)
    return "; ".join(
        f"{WORDS[name]}: {value}"
        for name, value in values.items()
        if name in only
    )


def _named(rows, name="name") -> dict:
    return {str(row.pk): (getattr(row, name), row) for row in rows}


def _none_or(kind: str, wanted: str, rows):
    if wanted.strip().casefold() == "none":
        return None
    return one_match(kind, wanted, _named(rows))


def _location(wanted: str) -> EveLocation:
    places = EveLocation.objects.filter(fleets_active=True)
    return one_match(
        "location",
        wanted,
        {
            str(place.location_id): (place.location_name, place)
            for place in places
        },
    )


def _doctrine(wanted: str) -> EveDoctrine | None:
    return _none_or("doctrine", wanted, EveDoctrine.objects.order_by("name"))


def _campaign(wanted: str) -> Campaign | None:
    return _none_or(
        "campaign",
        wanted,
        Campaign.objects.filter(
            undisclosed=False,
            status__in=(
                CampaignStatus.SCHEDULED,
                CampaignStatus.ACTIVE,
                CampaignStatus.PAUSED,
            ),
        ).order_by("name"),
    )


def _quiet_audience(wanted: str) -> EveFleetAudience:
    audience = one_match(
        "audience",
        wanted,
        _named(EveFleetAudience.objects.filter(hidden=False).order_by("name")),
    )
    _never_pings(audience)
    return audience


def _never_pings(audience: EveFleetAudience | None) -> None:
    """The site pings an audience that isn't on the schedule as soon as a
    fleet is saved, and scheduling with an assistant never pings."""
    if audience is not None and not audience.add_to_schedule:
        raise SiteRefused(
            f"The site pings {audience.name} as soon as a fleet is "
            "scheduled for it, so the pilot schedules that one on the site."
        )


def _starts(args: dict, verb: str) -> datetime:
    start = eve_time(need(args, "start", verb), "start")
    _passes(past_start_error(start))
    return start


def _set_fields(fleet: EveFleet, args: dict) -> dict:
    """Put the arguments on this unsaved copy of the fleet. Answers the
    website's body for them."""
    body = {}
    if args.get("type"):
        fleet.type = body["type"] = args["type"]
    if "start" in args:
        fleet.start_time = body["start_time"] = _starts(args, "start")
    if "objective" in args:
        fleet.objective = body["objective"] = args["objective"].strip()
    if "briefing" in args:
        fleet.description = body["description"] = need(
            args, "briefing", "A fleet"
        ).strip()
    if "location" in args:
        fleet.location = _location(args["location"])
        body["location_id"] = fleet.location.location_id
    if "doctrine" in args:
        fleet.doctrine = _doctrine(args["doctrine"])
        body["doctrine_id"] = fleet.doctrine.pk if fleet.doctrine else None
    if "campaign" in args:
        fleet.campaign = _campaign(args["campaign"])
        body["campaign_id"] = fleet.campaign.pk if fleet.campaign else None
    for name, attribute in (
        ("hide_names", "hide_volunteers"),
        ("track_mining", "track_mining"),
    ):
        if name in args:
            body[attribute] = ON_OFF[args[name]]
            setattr(fleet, attribute, body[attribute])
    return body


def _set_group_flags(fleet: EveFleet, args: dict, body: dict) -> None:
    """Who else sees a tribe group's fleet, as the site settles it."""
    flags = [n for n in ("open_to_alliance", "on_schedule") if n in args]
    if not fleet.host_group_id:
        if flags:
            raise misfit(f"{flags[0]} is for a tribe group's fleet only.")
        return
    for name in flags:
        body[name] = ON_OFF[args[name]]
        setattr(fleet, name, body[name])
    _passes(
        group_fleet_error(
            fleet.host_group,
            fleet.type,
            "open_to_alliance" in flags and fleet.open_to_alliance,
        )
    )
    if fleet.on_schedule and not fleet.open_to_alliance:
        if "on_schedule" in flags:
            raise misfit("on_schedule needs open_to_alliance on.")
        fleet.on_schedule = False


def _public_words(args: dict) -> str:
    return "\n".join(args.get(name, "") for name in ("objective", "briefing"))


def _made(fleet_ids: list[int]) -> dict:
    return {"fleet_id": fleet_ids[0], "url": fleet_url(fleet_ids[0])}


def _new_fleet_plan(target: str, after: str, save, **more) -> Plan:
    """A plan that makes a fleet. ``save`` answers the site's new fleet."""
    made: list[int] = []

    def now() -> str:
        if not made:
            return NOT_YET
        return _described(EveFleet.objects.get(pk=made[0]), True)

    return Plan(
        target=target,
        before=NOT_YET,
        after=after,
        save=lambda: made.append(save()["id"]),
        now=now,
        made=lambda: _made(made),
        **more,
    )


def _plan_create(user, args: dict) -> Plan:
    if "fleet_id" in args:
        raise misfit("create takes no fleet_id. To change that fleet: edit.")
    fleet = EveFleet(
        type=args.get("type") or "non_strategic",
        created_by=user,
        hide_volunteers=True,
        status="pending",
    )
    need(args, "briefing", "create")
    need(args, "start", "create")
    if bool(args.get("audience")) == bool(args.get("host_group")):
        raise misfit(
            "create needs one of audience, for an alliance fleet, and "
            "host_group, for a tribe group's fleet."
        )
    if args.get("host_group"):
        groups = {
            str(group.pk): (f"{group.tribe.name} / {group.name}", group)
            for group in publishable_groups(user, KIND_FLEET)
        }
        fleet.host_group = one_match("tribe group", args["host_group"], groups)
        fleet.track_mining = fleet.host_group.track_mining_by_default
    else:
        if not can_create_alliance_fleets(user):
            raise SiteRefused(
                "This pilot schedules fleets for a tribe group only: send "
                "host_group instead of audience."
            )
        fleet.audience = _quiet_audience(args["audience"])
    body = _set_fields(fleet, args)
    _set_group_flags(fleet, args, body)
    if fleet.location is None:
        fleet.location = default_staging_location()
    payload = CreateEveFleetRequest(
        **{
            **body,
            "type": fleet.type,
            "audience_id": fleet.audience_id or 0,
            "host_group_id": fleet.host_group_id,
            "track_mining": fleet.track_mining,
            "immediate_ping": False,
        }
    )
    return _new_fleet_plan(
        "A new fleet",
        _described(fleet, True),
        lambda: site_calls.call(user, create_fleet, payload=payload),
        text=_public_words(args),
        about={
            "pings": "Nobody is pinged. The pilot sends pings on the site."
        },
    )


def _plan_copy(user, args: dict) -> Plan:
    extra = sorted(set(args) & (set(WORDS) | {"host_group"}) - {"start"})
    if extra:
        raise misfit(
            f"copy takes fleet_id and start only, not {_listed(extra)}. "
            "Copy the fleet, then edit the copy."
        )
    source = seen_fleet(user, _fleet_id(args, "copy"))
    start = _starts(args, "copy")
    _passes(copy_denied(user, source))
    if not can_schedule_for_host(user, source):
        raise SiteRefused("This pilot can't schedule fleets for its host.")
    if start <= timezone.now():
        raise SiteRefused("Pick a start time after now")
    if not source.host_group_id and not source.ally_fleet:
        _never_pings(source.audience)
    after = f"a copy of fleet {source.pk}, starts: {at(start)} EVE"
    made: list[int] = []

    def now() -> str:
        if not made:
            return NOT_YET
        copy = EveFleet.objects.get(pk=made[0])
        return (
            f"a copy of fleet {source.pk}, starts: {at(copy.start_time)} EVE"
        )

    answer = {}

    def save():
        answer.update(
            site_calls.call(
                user,
                copy_fleet_to_date,
                fleet_id=source.pk,
                payload=CopyEveFleetRequest(start_time=start),
            )
        )
        made.append(answer["id"])

    return Plan(
        target="A new fleet",
        before=NOT_YET,
        after=after,
        save=save,
        now=now,
        made=lambda: {**_made(made), "not_copied": answer["not_copied"]},
        about={
            "copies": _described(source, source.created_by_id == user.pk),
            "pings": "Nobody is pinged, and sign-ups start empty.",
        },
    )


def _fleet_id(args: dict, verb: str) -> int:
    if "fleet_id" not in args:
        raise misfit(f"{verb} needs fleet_id.")
    return args["fleet_id"]


def _plan_edit(user, args: dict) -> Plan:
    fleet = seen_fleet(user, _fleet_id(args, "edit"))
    request = site_calls.site_request(user, "PATCH")
    _passes(_payload_for(request, fleet, UpdateEveFleetRequest()))
    _not_over(fleet)
    if "host_group" in args:
        raise misfit("A fleet moves to another tribe group on the site only.")
    asked = [name for name in WORDS if name in args]
    if not asked:
        raise misfit(f"edit needs something to change: {_listed(WORDS)}.")
    own = fleet.created_by_id == user.pk

    def now() -> str:
        return _described(EveFleet.objects.get(pk=fleet.pk), own, shown)

    draft = EveFleet.objects.get(pk=fleet.pk)
    body = _set_fields(draft, args)
    if draft.location is None:
        raise misfit("This fleet has no form-up yet: send location too.")
    if "audience" in args:
        if fleet.host_group_id or fleet.ally_fleet:
            raise misfit("This fleet has a host, and no audience of its own.")
        draft.audience = _quiet_audience(args["audience"])
        body["audience_id"] = draft.audience.pk
    _set_group_flags(draft, args, body)
    # Closing a group's fleet to the alliance also takes it off the schedule.
    shown = {*asked}
    if draft.on_schedule != fleet.on_schedule:
        shown.add("on_schedule")
    payload = UpdateEveFleetRequest(**body)
    _passes(_payload_for(request, fleet, payload))
    return Plan(
        target=f"Fleet {fleet.pk}",
        before=_described(fleet, own, shown),
        after=_described(draft, own, shown),
        save=lambda: site_calls.call(
            user, update_fleet, fleet_id=fleet.pk, payload=payload
        ),
        now=now,
        text=_public_words(args),
        old={
            "type": fleet.type,
            "start_time": fleet.start_time.isoformat(),
            "objective": fleet.objective,
            "description": fleet.description,
            "audience_id": fleet.audience_id,
            "location_id": fleet.location_id,
            "doctrine_id": fleet.doctrine_id,
            "campaign_id": fleet.campaign_id,
            "hide_volunteers": fleet.hide_volunteers,
            "track_mining": fleet.track_mining,
            "open_to_alliance": fleet.open_to_alliance,
            "on_schedule": fleet.on_schedule,
        },
    )


SCHEDULE_PLANS = {
    "create": _plan_create,
    "copy": _plan_copy,
    "edit": _plan_edit,
}


def _plan_schedule(user, args: dict) -> Plan:
    return SCHEDULE_PLANS[args["action"]](user, args)


# Ships --------------------------------------------------------------------

_FC_FITS = (
    "A fit or refit that isn't in the catalog is also saved in the pilot's "
    "own EVE fittings. Is that fine?"
)
SHIPS = {
    "add_ship": _right_away(
        "Is this the fit and role the pilot asked for?", _FC_FITS
    ),
    "remove_ship": _right_away(
        "Does the pilot know that sign-ups and refits for their own fit go "
        "with it?"
    ),
    "add_refit": _right_away(
        "Is this the refit the pilot asked for, on the right ship?", _FC_FITS
    ),
    "remove_refit": _right_away("Is this the refit the pilot named?"),
    "set_wanted": _right_away("Did the pilot give this number of ships?"),
}


def _fit_label(name: str, hull: str, catalog: bool) -> str:
    """A pasted fit goes by its hull: its name is someone's own words."""
    return name if catalog else f"{hull} (pasted fit)"


def _numbered(rows: list[tuple[int, str]], kind: str) -> dict:
    """Rows to pick from. Two alike show which is which."""
    seen = Counter(label for _, label in rows)
    return {
        str(pk): (f"{label}, {kind} {pk}" if seen[label] > 1 else label, pk)
        for pk, label in rows
    }


def _hulls(type_ids) -> dict[int, str]:
    return dict(
        EveType.objects.filter(id__in=set(type_ids)).values_list("id", "name")
    )


def _added_ships(fleet: EveFleet) -> list[tuple[int, str, str]]:
    """(id, label, role) of the ships the FC added to the doctrine's."""
    rows = list(
        EveFleetFitting.objects.filter(eve_fleet=fleet)
        .select_related("fitting")
        .order_by("order", "id")
    )
    hulls = _hulls(row.ship_id for row in rows)
    return [
        (
            row.pk,
            _fit_label(
                row.fitting.name if row.fitting else "",
                hulls.get(row.ship_id, "Ship"),
                bool(row.fitting),
            ),
            row.role,
        )
        for row in rows
    ]


def _ships_text(rows) -> str:
    return "ships added: " + _listed(
        sorted(f"{label} as {role}" for label, role in rows)
    )


def _must_save_in_game(user) -> None:
    if not fitting_publisher(user):
        raise SiteRefused(missing_scope_detail())


def _checked(eft: str) -> None:
    try:
        _checked_fit(eft)
    except SpecError as e:
        raise misfit(str(e)) from e


def _plan_add_ship(user, fleet: EveFleet, args: dict) -> Plan:
    role = need(args, "role", "add_ship")
    if bool(args.get("ship")) == bool(args.get("eft")):
        raise misfit(
            "add_ship needs one of ship, for a fit in the catalog, and eft, "
            "for a pasted one."
        )
    words = ""
    if args.get("ship"):
        fit = one_match(
            "fit",
            args["ship"],
            _named(EveFitting.objects.only("name").order_by("name")),
        )
        if fit.pk in {e.fitting_id for e in fleet_composition(fleet)}:
            raise SiteRefused("That fitting is already in the fleet")
        payload = CreateEveFleetFittingRequest(fitting_id=fit.pk, role=role)
        label = fit.name
    else:
        eft = args["eft"].strip()
        _checked(eft)
        _must_save_in_game(user)
        payload = CreateEveFleetFittingRequest(eft_format=eft, role=role)
        words = EveFitting.fitting_name_from_eft(eft) or ""
        hull = EveType.objects.filter(
            name__iexact=EveFitting.ship_name_from_eft(eft)
        ).first()
        label = _fit_label("", hull.name if hull else "Ship", False)

    def rows():
        return [(name, r) for _, name, r in _added_ships(fleet)]

    before = rows()
    return Plan(
        target=f"Ships of fleet {fleet.pk}",
        before=_ships_text(before),
        after=_ships_text([*before, (label, role)]),
        save=lambda: site_calls.call(
            user, create_fleet_fitting, fleet_id=fleet.pk, payload=payload
        ),
        now=lambda: _ships_text(rows()),
        text=words,
    )


def _plan_remove_ship(user, fleet: EveFleet, args: dict) -> Plan:
    rows = _added_ships(fleet)
    if not rows:
        raise SiteRefused(
            "The FC added no ships to this fleet. A doctrine's ships change "
            "with the doctrine."
        )
    gone = one_match(
        "added ship",
        need(args, "ship", "remove_ship"),
        _numbered([(pk, label) for pk, label, _ in rows], "ship"),
    )
    row = EveFleetFitting.objects.get(pk=gone)
    return Plan(
        target=f"Ships of fleet {fleet.pk}",
        before=_ships_text([(name, r) for _, name, r in rows]),
        after=_ships_text([(name, r) for pk, name, r in rows if pk != gone]),
        save=lambda: site_calls.call(
            user,
            delete_fleet_fitting,
            fleet_id=fleet.pk,
            fleet_fitting_id=gone,
        ),
        now=lambda: _ships_text(
            [(name, r) for _, name, r in _added_ships(fleet)]
        ),
        old={
            "fitting_id": row.fitting_id,
            "name": row.name,
            "eft_format": row.eft_format,
            "role": row.role,
        },
    )


def _refit_rows(fleet: EveFleet) -> list[tuple[int, str]]:
    rows = list(
        EveFleetFittingRefit.objects.filter(eve_fleet=fleet)
        .select_related("fitting", "fleet_fitting", "refit")
        .order_by("id")
    )
    hulls = _hulls(r.fleet_fitting.ship_id for r in rows if r.fleet_fitting)
    return [
        (
            row.pk,
            _refit_label(
                _fit_label(
                    row.fitting.name if row.fitting else "",
                    (
                        hulls.get(row.fleet_fitting.ship_id, "Ship")
                        if row.fleet_fitting
                        else "Ship"
                    ),
                    bool(row.fitting),
                ),
                row.refit,
            ),
        )
        for row in rows
    ]


def _refit_label(ship: str, refit) -> str:
    return f"{ship}: {refit.name if refit else 'the FC’s own refit'}"


def _refits_text(labels) -> str:
    return "refits: " + _listed(sorted(labels))


def _swaps(value: str) -> list[EveFleetRefitSwap]:
    pairs = []
    for part in value.split(","):
        out, arrow, into = (bit.strip() for bit in part.partition(">"))
        if not (out and arrow and into):
            raise misfit(
                "swaps takes the module to take off, >, and the one to put "
                "on, with commas between, such as Warp Scrambler II > Stasis "
                "Webifier II."
            )
        pairs.append(EveFleetRefitSwap(module_out=out, module_in=into))
    return pairs


def _refit_payload(user, entry, args: dict):
    """(the site's body, the curated refit or None)"""
    given = [n for n in ("refit", "swaps", "cargo") if args.get(n)]
    if len(given) != 1:
        raise misfit("add_refit needs one of refit, swaps and cargo.")
    target = (
        {"fitting_id": entry.fitting_id}
        if entry.fitting_id
        else {"fleet_fitting_id": entry.fleet_fitting_id}
    )
    if given == ["refit"]:
        fit = EveFitting.objects.filter(pk=entry.fitting_id).first()
        refit = one_match(
            "refit",
            args["refit"],
            _named(fit.refits.all()) if fit else {},
        )
        _must_save_in_game(user)
        return (
            CreateEveFleetFittingRefitRequest(refit_id=refit.pk, **target),
            refit,
        )
    name = need(args, "name", "A refit of the FC's own")
    if given == ["swaps"]:
        swaps = _swaps(args["swaps"])
        eft, error = refit_eft_from_swaps(
            entry.eft_format,
            [(s.module_out, s.module_in) for s in swaps],
            name,
        )
        if error:
            raise misfit(error)
        _checked(eft)
        _must_save_in_game(user)
        return (
            CreateEveFleetFittingRefitRequest(
                name=name, swaps=swaps, **target
            ),
            None,
        )
    return (
        CreateEveFleetFittingRefitRequest(
            name=name, cargo_modules=args["cargo"], **target
        ),
        None,
    )


def _composition(fleet: EveFleet) -> dict:
    entries = fleet_composition(fleet)
    labels = {
        entry.key: _fit_label(
            entry.name, entry.ship_name or "Ship", bool(entry.fitting_id)
        )
        for entry in entries
    }
    seen = Counter(labels.values())
    return {
        entry.key: (
            (
                f"{labels[entry.key]} ({entry.key})"
                if seen[labels[entry.key]] > 1
                else labels[entry.key]
            ),
            entry,
        )
        for entry in entries
    }


def _plan_add_refit(user, fleet: EveFleet, args: dict) -> Plan:
    entry = one_match(
        "ship", need(args, "ship", "add_refit"), _composition(fleet)
    )
    payload, refit = _refit_payload(user, entry, args)
    ship = _fit_label(
        entry.name, entry.ship_name or "Ship", bool(entry.fitting_id)
    )
    before = [label for _, label in _refit_rows(fleet)]
    return Plan(
        target=f"Refits of fleet {fleet.pk}",
        before=_refits_text(before),
        after=_refits_text([*before, _refit_label(ship, refit)]),
        save=lambda: site_calls.call(
            user, create_fleet_refit, fleet_id=fleet.pk, payload=payload
        ),
        now=lambda: _refits_text([label for _, label in _refit_rows(fleet)]),
        text="\n".join((payload.name or "", payload.cargo_modules or "")),
    )


def _plan_remove_refit(user, fleet: EveFleet, args: dict) -> Plan:
    rows = _refit_rows(fleet)
    gone = one_match(
        "refit",
        need(args, "refit", "remove_refit"),
        _numbered(rows, "refit"),
    )
    row = EveFleetFittingRefit.objects.get(pk=gone)
    return Plan(
        target=f"Refits of fleet {fleet.pk}",
        before=_refits_text(label for _, label in rows),
        after=_refits_text(label for pk, label in rows if pk != gone),
        save=lambda: site_calls.call(
            user, delete_fleet_refit, fleet_id=fleet.pk, refit_id=gone
        ),
        now=lambda: _refits_text(label for _, label in _refit_rows(fleet)),
        old={
            "fitting_id": row.fitting_id,
            "fleet_fitting_id": row.fleet_fitting_id,
            "refit_id": row.refit_id,
            "name": row.name,
            "cargo_modules": row.cargo_modules,
            "notes": row.notes,
            "eft_format": row.eft_format,
        },
    )


def _target_lines(fleet: EveFleet) -> list[ShipTargetLine]:
    return [
        ShipTargetLine(
            name=row.name,
            target=row.target,
            ship_type_ids=list(row.ship_type_ids or []),
            group_ids=list(row.group_ids or []),
        )
        for row in EveFleetShipTarget.objects.filter(eve_fleet=fleet)
    ]


def _targets_text(lines: list[ShipTargetLine]) -> str:
    """A line goes by its hulls: its name is the FC's own words."""
    hulls = _hulls(i for line in lines for i in line.ship_type_ids)
    groups = dict(
        EveGroup.objects.filter(
            id__in={i for line in lines for i in line.group_ids}
        ).values_list("id", "name")
    )
    return "wanted: " + (
        "; ".join(
            " or ".join(
                [hulls.get(i, f"ship {i}") for i in line.ship_type_ids]
                + [f"any {groups.get(i, i)}" for i in line.group_ids]
            )
            + f": {line.target}"
            for line in lines
        )
        or "no numbers set"
    )


def _plan_set_wanted(user, fleet: EveFleet, args: dict) -> Plan:
    if "count" not in args:
        raise misfit("set_wanted needs count.")
    count = args["count"]
    hulls = {
        str(entry.ship_id): (entry.ship_name or entry.name, entry.ship_id)
        for entry in fleet_composition(fleet)
        if entry.ship_id
    }
    ship_id = one_match("hull", need(args, "ship", "set_wanted"), hulls)
    lines = _target_lines(fleet)
    before = _targets_text(lines)
    after = [line.model_copy() for line in lines]
    line = next((x for x in after if ship_id in x.ship_type_ids), None)
    if line is None and count:
        after.append(
            ShipTargetLine(
                name=hulls[str(ship_id)][0][:64],
                target=count,
                ship_type_ids=[ship_id],
            )
        )
    elif line is not None and count:
        line.target = count
    elif line is not None:
        after.remove(line)
    if len(after) > MOST_TARGET_LINES:
        raise misfit(f"A fleet has {MOST_TARGET_LINES} numbers at most.")
    return Plan(
        target=f"How many ships fleet {fleet.pk} wants",
        before=before,
        after=_targets_text(after),
        save=lambda: site_calls.call(
            user,
            put_fleet_targets,
            fleet_id=fleet.pk,
            payload=ShipTargetsRequest(lines=after),
        ),
        now=lambda: _targets_text(_target_lines(fleet)),
        old={"lines": [line.model_dump() for line in lines]},
    )


SHIP_PLANS = {
    "add_ship": _plan_add_ship,
    "remove_ship": _plan_remove_ship,
    "add_refit": _plan_add_refit,
    "remove_refit": _plan_remove_refit,
    "set_wanted": _plan_set_wanted,
}


def _plan_ships(user, args: dict) -> Plan:
    fleet = led_fleet(user, args["fleet_id"])
    _not_over(fleet)
    return SHIP_PLANS[args["action"]](user, fleet, args)


# Who shares command -------------------------------------------------------

COMMANDERS = {
    "add": _right_away(
        "Did the pilot name this character to share command?",
        "Does the pilot know they will hear and speak in this fleet's "
        "command channel?",
    ),
    "remove": _right_away("Did the pilot say this character steps down?"),
}


def _command_fleet(user, fleet_id: int) -> EveFleet:
    fleet = seen_fleet(user, fleet_id)
    if not (
        _fleet_manager(site_calls.site_request(user), fleet)
        or is_voice_admin(user)
    ):
        raise SiteRefused(NOT_THE_FC)
    _not_over(fleet)
    if not fleet.uses_mumble:
        raise SiteRefused(
            "This fleet doesn't talk on Mumble, so it has no co-FCs in voice."
        )
    return fleet


def _new_co_fc(fleet: EveFleet, wanted: str) -> EveCharacter:
    """A pilot who sees this fleet, by character id or name."""
    known = EveCharacter.objects.filter(
        user__isnull=False, user__is_active=True
    ).select_related("user")
    wanted = " ".join(wanted.split())
    if wanted.isascii() and wanted.isdigit() and len(wanted) < 19:
        found = known.filter(character_id=int(wanted))
    else:
        found = known.filter(character_name__iexact=wanted)
        if not found.exists() and len(wanted) >= 3:
            found = known.filter(character_name__icontains=wanted)
    return one_match(
        "pilots who see this fleet",
        wanted,
        {
            str(c.character_id): (c.character_name, c)
            for c in found.order_by("character_name")[:MOST_MATCHES]
            if can_use_feature(c.user, "fleets.view", fleet=fleet)
        },
    )


def _plan_commanders(user, args: dict) -> Plan:
    fleet = _command_fleet(user, args["fleet_id"])

    def co_fcs() -> dict[int, str]:
        voice = site_calls.call(user, get_fleet_voice, fleet_id=fleet.pk)
        return {
            row["character_id"]: row["character_name"]
            for row in voice["co_fcs"]
        }

    def words(rows: dict[int, str]) -> str:
        return "co-FCs: " + _listed(sorted(rows.values()))

    before = co_fcs()
    if args["action"] == "add":
        character = _new_co_fc(fleet, args["character"])
        character_id = character.character_id
        after = {**before, character_id: character.character_name}
        payload = VoiceCharacterRequest(character_id=character_id)

        def save():
            site_calls.call(
                user, post_fleet_co_fc, fleet_id=fleet.pk, payload=payload
            )

    else:
        character_id = one_match(
            "co-FC",
            args["character"],
            {str(pk): (name, pk) for pk, name in before.items()},
        )
        after = {k: v for k, v in before.items() if k != character_id}

        def save():
            site_calls.call(
                user,
                delete_fleet_co_fc,
                fleet_id=fleet.pk,
                character_id=character_id,
            )

    return Plan(
        target=f"Who shares command of fleet {fleet.pk} in voice",
        before=words(before),
        after=words(after),
        save=save,
        now=lambda: words(co_fcs()),
        old={"co_fcs": sorted(before)},
    )


# The tools ----------------------------------------------------------------

FLEET_ID = whole_id("The fleet, from list_fleets.")

FLEET_TOOLS = (
    ChangeTool(
        "schedule_fleet",
        AgentArea.FLEETS,
        "Schedule a fleet, change one that isn't over, or copy one to a new "
        "date. It never pings, cancels or starts a fleet. create needs "
        "start, briefing, and audience or host_group; copy needs fleet_id "
        "and start; edit needs fleet_id and what changes.",
        {
            "action": choice_of("What to do.", SCHEDULE),
            "fleet_id": whole_id(
                "For edit and copy: the fleet, from list_fleets."
            ),
            "start": text(
                "When it starts, in EVE time: 2027-01-15 19:30.", 40
            ),
            "type": choice_of(
                "The kind of fleet. create without it is non_strategic.",
                TYPES,
            ),
            "objective": text("What it is for, in one line."),
            "briefing": text("What pilots should know and bring.", 4000),
            "audience": text(
                "For an alliance fleet: who it is for, by name or id."
            ),
            "host_group": text(
                "For a tribe group's fleet: the group, by name or id."
            ),
            "location": text(
                "Where it forms up, by name or id. create without it uses "
                "the staging."
            ),
            "doctrine": text("The doctrine, by name or id, or none."),
            "campaign": text(
                "The campaign it counts towards, by name or id, or none."
            ),
            "hide_names": choice_of(
                "Hide who signed up from other pilots. create starts with on.",
                ON_OFF,
            ),
            "track_mining": choice_of("Track what pilots mine.", ON_OFF),
            "open_to_alliance": choice_of(
                "For a tribe group's fleet: let the whole alliance see it.",
                ON_OFF,
            ),
            "on_schedule": choice_of(
                "For an open tribe group fleet: list it in the schedule on "
                "Discord.",
                ON_OFF,
            ),
        },
        ("action",),
        "action",
        SCHEDULE,
        _plan_schedule,
        ("action", "fleet_id"),
    ),
    ChangeTool(
        "set_fleet_ships",
        AgentArea.FLEETS,
        "Change what a fleet wants pilots to bring: add or remove a ship on "
        "top of its doctrine, add or remove a refit, or set how many of a "
        "hull it wants. get_fleet, sections ships, refits and wanted, shows "
        "them.",
        {
            "fleet_id": FLEET_ID,
            "action": choice_of("What to change.", SHIPS),
            "ship": text(
                "The fit, by name or id. For set_wanted: the hull. Not with "
                "eft."
            ),
            "eft": text("For add_ship: a pasted fit, in EFT format.", 8000),
            "role": choice_of(
                "For add_ship: its place in the fleet. secondary is for the "
                "Academy.",
                [role for role, _ in EveFleetFitting.ROLE_CHOICES],
            ),
            "refit": text(
                "For add_refit: one of the fit's saved refits. For "
                "remove_refit: the refit to take off."
            ),
            "name": text(
                "For add_refit with swaps or cargo: what to call it.", 100
            ),
            "swaps": text(
                "For add_refit: modules to swap, such as Warp Scrambler II > "
                "Stasis Webifier II, with commas between.",
                2000,
            ),
            "cargo": text(
                "For add_refit: modules to carry, one a line, without a "
                "swap.",
                2000,
            ),
            "count": {
                "type": "integer",
                "minimum": 0,
                "maximum": 999,
                "description": "For set_wanted: how many. 0 takes the number "
                "off.",
            },
        },
        ("fleet_id", "action"),
        "action",
        SHIPS,
        _plan_ships,
        ("fleet_id", "action"),
    ),
    ChangeTool(
        "change_fleet_commanders",
        AgentArea.FLEETS,
        "Add or remove a co-FC in a Mumble fleet's voice: they join its "
        "command channel. get_fleet, section voice, lists them.",
        {
            "fleet_id": FLEET_ID,
            "action": choice_of("Add or remove.", COMMANDERS),
            "character": text("The character, by name or id."),
        },
        ("fleet_id", "action", "character"),
        "action",
        COMMANDERS,
        _plan_commanders,
        ("fleet_id",),
    ),
)
