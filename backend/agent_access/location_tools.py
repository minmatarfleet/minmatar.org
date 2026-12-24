"""Tools for the site's list of places to dock, and their fees (#3850).

Every one saves with the website's own endpoint function. A suggestion waits
for a Freighters chief, and `decide_location` never decides on one that an
assistant sent: a person does that on the site.

Left to a person on the site: who sees a listed place and which tribe groups
do, the campaign a deployment serves, the staging system, the price
baseline, and Market and Price tracking.
"""

from __future__ import annotations

from datetime import timedelta

from eveonline.models import EveLocation
from freight.models import EveFreightRoute
from structures import locations as places
from structures import tax_requests
from structures.dock_access import (
    dock_entries,
    dock_tickers_of,
    resolve_dock_names,
)
from structures.endpoints.tax_requests.post_approve_tax_request import (
    post_approve_tax_request,
)
from structures.endpoints.tax_requests.post_decline_tax_request import (
    post_decline_tax_request,
)
from structures.endpoints.tax_requests.post_tax_request import post_tax_request
from structures.endpoints.tax_requests.schemas import LocationTaxRequestBody
from structures.location_router import (
    SITE_FLAGS,
    LocationDecline,
    LocationPaste,
    LocationPatch,
    LocationRetire,
    LocationSubmissionRequest,
    approve,
    decline,
    get_location,
    patch_location,
    post_parse,
    post_submission,
    retire,
)
from structures.models import LocationSubmission, LocationTaxRequest

from . import site_calls
from .arguments import choice_of, misfit, need, text, whole_id
from .models import AgentArea, AgentChange
from .rules import RIGHT_AWAY, Action, ChangeTool, Plan
from .site_calls import SiteRefused
from .trial import adding, tried
from .wording import WRITTEN_NOTE, listed, one_line, said, shown

# Who sees a suggested place. The site has a third choice, tribe groups.
SEEN_BY = {
    EveLocation.AUDIENCE_PUBLIC: "everyone",
    EveLocation.AUDIENCE_ALLIANCE: "the alliance",
    EveLocation.AUDIENCE_GROUPS: "some tribe groups",
}
SUGGESTED_FOR = (EveLocation.AUDIENCE_PUBLIC, EveLocation.AUDIENCE_ALLIANCE)
NOT_SENT = "not sent"
WAITING = "waiting for approval"
NOBODY_YET = "A Freighters chief decides on it on the site."
HOUR = {
    "type": "integer",
    "description": "The hour it is reinforced to, 0 to 23, in EVE time.",
    "minimum": 0,
    "maximum": 23,
}


def _good_for(value: str) -> list[str]:
    uses = [use.lower() for use in listed(value) if use.lower() != "none"]
    unknown = [use for use in uses if use not in places.GOOD_FOR_CHOICES]
    if unknown:
        raise misfit(
            f"good_for doesn't take {', '.join(unknown)}. It takes "
            f"{', '.join(places.GOOD_FOR_CHOICES)}, or none."
        )
    return list(dict.fromkeys(uses))


def _hour_words(hour: int | None) -> str:
    return "" if hour is None else f"{hour:02d}:00 EVE time"


# Suggesting ---------------------------------------------------------------


def _suggested_words(row: LocationSubmission) -> str:
    return said(
        {
            "structure": row.name,
            "short name": row.short_name,
            "seen by": SEEN_BY.get(row.audience, row.audience),
            "good for": ", ".join(row.good_for),
            "reinforced at": _hour_words(row.reinforce_hour),
            "modules": len(row.fitting) or "",
            "about": shown(row.description),
        }
    )


def _plan_suggest_structure(user, args: dict, verb: str) -> Plan:
    paste = need(args, "paste", verb)
    audience = need(args, "seen_by", verb)
    found = site_calls.call(
        user, post_parse, payload=LocationPaste(text=paste)
    )
    name, match = found["name"], found["match"]
    if not name:
        raise misfit(
            "The paste has no structure name. It must have the line with "
            "“System - Name”."
        )
    if match["status"] in ("listed", "pending"):
        raise SiteRefused(
            "This structure is already on the list."
            if match["status"] == "listed"
            else "Someone already sent this structure for approval."
        )
    payload = LocationSubmissionRequest(
        paste_text=paste,
        name=name[:255],
        location_id=match["location_id"],
        id_source=match["source"] or "",
        type_id=match["type_id"],
        short_name=one_line(args.get("short_name", "")),
        reinforce_hour=args.get("reinforce_hour"),
        audience=audience,
        good_for=_good_for(args.get("good_for", "")),
        description=args.get("about_it", "").strip(),
    )
    save, now, after = adding(
        lambda: site_calls.call(user, post_submission, payload=payload),
        lambda sent: f"{WAITING}: "
        + _suggested_words(LocationSubmission.objects.get(pk=sent["id"])),
        NOT_SENT,
    )
    return Plan(
        target=f"{name}, for the site's list",
        before=now(),
        after=after,
        save=save,
        now=now,
        about={
            "effect": NOBODY_YET
            + (
                ""
                if match["location_id"]
                else " The site didn't find its ID in EVE, so it can't be "
                "approved until one of our pilots docks there."
            )
        },
        text="\n".join(
            (name, payload.short_name, payload.description),
        ),
    )


FEES = tuple(tax_requests.FIELDS)


def _place(user, args: dict, verb: str) -> dict:
    if "location_id" not in args:
        raise misfit(f"{verb} needs location_id, from list_structures.")
    return site_calls.call(user, get_location, location_id=args["location_id"])


def _fees_words(row: dict) -> str:
    return ", ".join(
        f"{tax_requests.LABELS[c['field']]} from "
        + (
            "not set"
            if c["current"] is None
            else tax_requests.percent(c["current"])
        )
        + f" to {tax_requests.percent(c['proposed'])}"
        for c in row["changes"]
    )


def _plan_suggest_fees(user, args: dict, verb: str) -> Plan:
    place = _place(user, args, verb)
    values = {
        name: round(args[name] / 100, 6) for name in FEES if name in args
    }
    if not values:
        raise misfit(f"{verb} needs one of {', '.join(FEES)}, in percent.")
    note = one_line(args.get("note", ""))
    body = LocationTaxRequestBody(**values, note=note)
    save, now, after = adding(
        lambda: site_calls.call(
            user,
            post_tax_request,
            location_id=args["location_id"],
            payload=body,
        ),
        lambda sent: f"{WAITING}: {_fees_words(sent)}",
        NOT_SENT,
    )
    return Plan(
        target=f"The fees of {place['name']}",
        before=now(),
        after=after,
        save=save,
        now=now,
        about={"effect": NOBODY_YET},
        text=note,
    )


SUGGEST_PLANS = {
    "structure": _plan_suggest_structure,
    "fees": _plan_suggest_fees,
}
SUGGEST = {
    "structure": Action(
        (
            "How do we know that our pilots can dock there?",
            "Who should see it, and who said so?",
        ),
        RIGHT_AWAY,
    ),
    "fees": Action(("Where did you see these fees, and when?",), RIGHT_AWAY),
}


# Deciding -----------------------------------------------------------------

# A suggestion is saved right after its change is claimed.
SAVED_WITHIN = timedelta(minutes=2)


def _an_assistant_sent(row) -> bool:
    """Did an assistant send this suggestion?"""
    return AgentChange.objects.filter(
        user_id=row.submitted_by_id,
        tool="suggest_location",
        status__in=(AgentChange.Status.SAVING, AgentChange.Status.SAVED),
        saved_at__gt=row.created_at - SAVED_WITHIN,
        saved_at__lte=row.created_at,
    ).exists()


def _manager(user) -> None:
    if not places.can_manage(user):
        raise SiteRefused("You can't manage locations.")


STATUS_WORDS = {
    LocationSubmission.STATUS_PENDING: WAITING,
    LocationSubmission.STATUS_APPROVED: "approved",
    LocationSubmission.STATUS_DECLINED: "declined",
}
DECISIONS = {
    "approve_structure": (LocationSubmission, "approved"),
    "decline_structure": (LocationSubmission, "declined"),
    "approve_fees": (LocationTaxRequest, "approved"),
    "decline_fees": (LocationTaxRequest, "declined"),
}


def _decide(user, args: dict, verb: str, why: str) -> None:
    number = args["suggestion_id"]
    if verb == "approve_structure":
        site_calls.call(user, approve, submission_id=number)
    elif verb == "decline_structure":
        site_calls.call(
            user,
            decline,
            submission_id=number,
            payload=LocationDecline(reason=why),
        )
    elif verb == "approve_fees":
        site_calls.call(user, post_approve_tax_request, request_id=number)
    else:
        site_calls.call(user, post_decline_tax_request, request_id=number)


def _try_approving(user, row) -> None:
    """Refuse now what the site would refuse to approve."""

    def save() -> None:
        # Not the endpoint: its answer is the place's page, which would put
        # a price from the trial in the planner's cache.
        if isinstance(row, LocationSubmission):
            places.approve_submission(row, user)
        else:
            tax_requests.approve(row.pk, user)

    try:
        tried(save, lambda: "")
    except (places.ApprovalError, tax_requests.TaxRequestError) as e:
        raise SiteRefused(str(e)) from e


def _plan_decide(user, args: dict) -> Plan:
    _manager(user)
    verb = args["action"]
    model, after = DECISIONS[verb]
    why = one_line(args.get("why_declined", ""))
    if why and verb != "decline_structure":
        raise misfit("Only decline_structure has why_declined.")

    def suggestion():
        row = model.objects.filter(pk=args["suggestion_id"]).first()
        if row is None:
            raise SiteRefused("Suggestion not found.")
        return row

    row = suggestion()
    if row.status != model.STATUS_PENDING:
        raise SiteRefused("This suggestion was already decided.")
    if _an_assistant_sent(row):
        raise SiteRefused(
            "An assistant sent this suggestion, so a person decides on it, "
            "on the site: Structures, Manage."
        )
    if model is LocationSubmission:
        target, what = f"{row.name}, on the site's list", _suggested_words(row)
        effect = f"Once approved, {SEEN_BY.get(row.audience)} can see it."
    else:
        fees = tax_requests.one(row.pk)
        target = f"The fees of {fees['location_name']}"
        what = _fees_words(fees)
        effect = "Once approved, the industry planner uses them."
    if after == "approved":
        _try_approving(user, suggestion())
    return Plan(
        target=target,
        before=f"{WAITING}: {what}",
        after=f"{after}: {what}",
        save=lambda: _decide(user, args, verb, why),
        # A fee's current value is part of `what`, and approving changes it.
        now=lambda: f"{STATUS_WORDS[suggestion().status]}: {what}",
        about={
            "effect": effect,
            "from_the_pilot": shown(getattr(row, "note", "")),
            "note": WRITTEN_NOTE,
        },
        text=why,
    )


DECIDE = {
    "approve_structure": Action(
        (
            "How did you check that our pilots can dock there?",
            "Is who can see it right?",
        ),
        RIGHT_AWAY,
    ),
    "decline_structure": Action(("What is wrong with it?",), RIGHT_AWAY),
    "approve_fees": Action(
        ("How did you check these fees in EVE?",), RIGHT_AWAY
    ),
    "decline_fees": Action(("What is wrong with them?",), RIGHT_AWAY),
}


# Changing a listed place ----------------------------------------------------

USES = {
    "freight": "freight_active",
    "freight_route": "freight_route_active",
    "fleets": "fleets_active",
    "deployment": "deployment_active",
    "industry_delivery": "industry_delivery",
}
ANYONE = "anyone in the alliance"
ON_THE_LIST = "on the list"
RETIRED = "retired"


def _listed_place(user, args: dict) -> EveLocation:
    _manager(user)
    location = EveLocation.objects.filter(
        location_id=args["location_id"]
    ).first()
    if location is None:
        raise SiteRefused("Location not found.")
    return location


def _patch(user, args: dict, **fields) -> None:
    site_calls.call(
        user,
        patch_location,
        location_id=args["location_id"],
        payload=LocationPatch(**fields),
    )


def _details_words(location) -> str:
    return said(
        {
            "short name": location.short_name,
            "good for": ", ".join(sorted(location.good_for or [])) or "none",
            "reinforced at": _hour_words(location.reinforce_hour) or "unknown",
            "about": shown(location.description) or "none",
        }
    )


def _plan_details(user, args: dict, verb: str) -> Plan:
    location = _listed_place(user, args)
    before = _details_words(location)
    old = {
        "short_name": location.short_name,
        "description": location.description,
        "good_for": location.good_for,
        "reinforce_hour": location.reinforce_hour,
    }
    fields = {}
    if "short_name" in args:
        fields["short_name"] = one_line(need(args, "short_name", verb))
    if "good_for" in args:
        fields["good_for"] = _good_for(args["good_for"])
    if "reinforce_hour" in args:
        fields["reinforce_hour"] = args["reinforce_hour"]
    if "about_it" in args:
        fields["description"] = args["about_it"].strip()
    if not fields:
        raise misfit(
            f"{verb} needs short_name, good_for, reinforce_hour or about_it."
        )
    for name, value in fields.items():
        setattr(location, name, value)
    return Plan(
        target=location.location_name,
        before=before,
        after=_details_words(location),
        save=lambda: _patch(user, args, **fields),
        now=lambda: _details_words(_listed_place(user, args)),
        about={"note": WRITTEN_NOTE},
        text="\n".join(
            fields.get(name, "") for name in ("short_name", "description")
        ),
        old=old,
    )


def _dock_words(entries: list[dict]) -> str:
    return ", ".join(sorted(dock_tickers_of(entries))) or ANYONE


def _plan_docking(user, args: dict, verb: str) -> Plan:
    location = _listed_place(user, args)
    names = listed(need(args, "who_docks", verb))
    if not names:
        raise misfit("who_docks needs a name, or anyone.")
    if [name.lower() for name in names] == ["anyone"]:
        names = []
    entries, unknown = resolve_dock_names(names)
    if unknown:
        raise misfit(f"Unknown corporation or alliance: {', '.join(unknown)}.")
    before = dock_entries(location)
    return Plan(
        target=f"Who can dock at {location.location_name}",
        before=_dock_words(before),
        after=_dock_words(entries),
        save=lambda: _patch(user, args, dock_access_names=names),
        now=lambda: _dock_words(dock_entries(_listed_place(user, args))),
        about={
            "effect": "This is what the site tells pilots. It changes "
            "nothing in EVE."
        },
        old={"dock_access": location.dock_access},
    )


def _routes(location) -> list[int]:
    """The freight routes that switching Freight off here would close."""
    return list(
        (
            EveFreightRoute.objects.filter(
                active=True, origin_location=location
            )
            | EveFreightRoute.objects.filter(
                active=True, destination_location=location
            )
        ).values_list("pk", flat=True)
    )


def _routes_note(location, freight_off: bool) -> dict:
    routes = _routes(location) if freight_off else []
    if not routes:
        return {}
    return {
        "effect": f"This also closes {len(routes)} freight route"
        f"{'s' if len(routes) != 1 else ''}. Turning Freight on again "
        "doesn't open them."
    }


def _plan_use(user, args: dict, verb: str) -> Plan:
    location = _listed_place(user, args)
    use = need(args, "use", verb)
    flag, on = USES[use], verb == "turn_on"
    label = dict(SITE_FLAGS)[flag]
    if flag == "deployment_active" and on:
        active = places.other_active_deployment(location)
        if active is not None:
            raise SiteRefused(places.deployment_conflict_detail(active))

    def words(value: bool) -> str:
        return "on" if value else "off"

    closes = flag == "freight_active" and not on
    return Plan(
        target=f"{label} at {location.location_name}",
        before=words(getattr(location, flag)),
        after=words(on),
        save=lambda: _patch(user, args, **{flag: on}),
        now=lambda: words(getattr(_listed_place(user, args), flag)),
        about=_routes_note(location, closes),
        old={"routes": _routes(location)} if closes else {},
    )


def _plan_retire(user, args: dict, verb: str) -> Plan:
    location = _listed_place(user, args)
    if any(getattr(location, flag) for flag in places.MARKET_FLAGS):
        raise SiteRefused(
            "Market or Price tracking is on here. Turn it off on the site "
            f"before you {verb} it."
        )
    if location.staging_active:
        raise SiteRefused(
            "This is the staging system. Move staging somewhere else first."
        )
    if location.price_baseline:
        raise SiteRefused(
            "This is the price baseline. Pick another baseline first."
        )
    why = one_line(need(args, "why_retired", verb))

    def now() -> str:
        there = EveLocation.objects.filter(pk=location.pk).exists()
        return ON_THE_LIST if there else RETIRED

    return Plan(
        target=location.location_name,
        before=now(),
        after=RETIRED,
        save=lambda: site_calls.call(
            user,
            retire,
            location_id=args["location_id"],
            payload=LocationRetire(reason=why),
        ),
        now=now,
        about={
            "effect": "It leaves the list with everything it was used for "
            "switched off. Fleets, orders and contracts keep their link, "
            "and suggesting it again brings it back.",
            "freight": _routes_note(location, location.freight_active).get(
                "effect", "No freight route uses it."
            ),
        },
        text=why,
        old={
            "uses": [f for f in places.RETIRE_FLAGS if getattr(location, f)],
            "routes": _routes(location),
        },
    )


CHANGE_PLANS = {
    "details": _plan_details,
    "docking": _plan_docking,
    "turn_on": _plan_use,
    "turn_off": _plan_use,
    "retire": _plan_retire,
}
CHANGE = {
    "details": Action(("How do you know that this is right?",), RIGHT_AWAY),
    "docking": Action(("Who said who can dock there, and when?",), RIGHT_AWAY),
    "turn_on": Action(("What will it be used for?",), RIGHT_AWAY),
    "turn_off": Action(
        ("Who still uses it, and where do they go instead?",), RIGHT_AWAY
    ),
    "retire": Action(
        (
            "Why do we stop using this place?",
            "Who still has things there, and did they hear?",
        ),
        RIGHT_AWAY,
    ),
}


def _fee(what: str, least: float, most: float) -> dict:
    return {
        "type": "number",
        "description": f"For fees: {what}, in percent.",
        "minimum": least,
        "maximum": most,
    }


LOCATION_TOOLS = (
    ChangeTool(
        "suggest_location",
        AgentArea.STRUCTURES,
        "Suggest a structure for the site's list of places to dock, or the "
        "fees of one on it. A Freighters chief decides on it on the site.",
        {
            "action": choice_of("What to suggest.", SUGGEST),
            "paste": text(
                "For structure: the Selected Item window or a ship scan, "
                "with the line “System - Name”.",
                20_000,
            ),
            "seen_by": choice_of(
                "For structure: who should see it on the site. A few tribe "
                "groups only is a choice on the site.",
                SUGGESTED_FOR,
            ),
            "short_name": text("For structure: a short name.", 32),
            "good_for": text(
                "For structure: any of "
                f"{', '.join(places.GOOD_FOR_CHOICES)}."
            ),
            "reinforce_hour": HOUR,
            "about_it": text("For structure: what pilots should know.", 2000),
            "location_id": whole_id(
                "For fees: the place, from list_structures."
            ),
            "facility_tax": _fee("its tax on industry jobs", 0, 100),
            "reprocessing_tax": _fee("its tax on reprocessing", 0, 100),
            "system_cost_bonus": _fee(
                "the system's faction warfare change to job costs: -50 is "
                "half off",
                -100,
                0,
            ),
            "note": text("For fees: where they come from.", 255),
        },
        ("action",),
        "action",
        SUGGEST,
        lambda user, args: SUGGEST_PLANS[args["action"]](
            user, args, args["action"]
        ),
        ("action", "location_id"),
    ),
    ChangeTool(
        "decide_location",
        AgentArea.STRUCTURES,
        "Approve or decline a structure or fees that a pilot suggested. One "
        "that an assistant sent is decided on the site.",
        {
            "action": choice_of("What to do.", DECIDE),
            "suggestion_id": whole_id(
                "The suggestion's id, from the suggestions section of "
                "list_structures: submissions for a structure, tax_requests "
                "for fees."
            ),
            "why_declined": text(
                "For decline_structure: why, kept with it.", 255
            ),
        },
        ("action", "suggestion_id"),
        "action",
        DECIDE,
        _plan_decide,
        ("action", "suggestion_id"),
    ),
    ChangeTool(
        "change_location",
        AgentArea.STRUCTURES,
        "Change or retire a place on the site's list. Who sees it, the "
        "staging system, and Market and Price tracking are changed on the "
        "site.",
        {
            "location_id": whole_id("The place, from list_structures."),
            "action": choice_of("What to do.", CHANGE),
            "short_name": text("For details.", 32),
            "good_for": text(
                f"For details: any of {', '.join(places.GOOD_FOR_CHOICES)}, "
                "or none."
            ),
            "reinforce_hour": HOUR,
            "about_it": text(
                "For details: what pilots should know. Empty clears it.", 2000
            ),
            "who_docks": text(
                "For docking: corporations and alliances by name or ticker, "
                "with commas, or anyone.",
                1000,
            ),
            "use": choice_of("For turn_on and turn_off.", USES),
            "why_retired": text(
                "For retire: why, for the place's history.", 255
            ),
        },
        ("location_id", "action"),
        "action",
        CHANGE,
        lambda user, args: CHANGE_PLANS[args["action"]](
            user, args, args["action"]
        ),
        ("location_id", "action"),
    ),
)
