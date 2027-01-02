"""Doctrine and fitting tools for the pilot MCP: Readiness's work.

Readiness owns doctrines, fittings and skill plans. Its members propose
changes and its chief reviews them. Each tool calls the same endpoint
function the website calls, so the website's rules apply unchanged.

- Whoever may propose on the site (`can_propose`) reads doctrines, fits and
  the queue, and proposes. Every proposal is a pending change request marked
  as submitted by an assistant, never a live change, and a fit is checked by
  the fitting engine before it is filed.
- Both proposers and reviewers set a fit's tags (`set_fitting_tags`). Tags only
  place a fit on the site, so that applies at once, with no change request.
- Whoever has `fittings.doctrine.approve` (the Readiness chief by default,
  and superusers) also reviews. An assistant can get a change wrong, so
  `review_change_request` refuses what an assistant proposed: a person
  decides those on the site's review page.

Input schemas stay flat (one level, simple types) so ChatGPT, Gemini and
Claude all accept them: `tests/test_pilot_tools_schema.py`.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import List

from django.db import transaction
from pydantic import TypeAdapter, ValidationError

from app.errors import ErrorResponse
from app.limits import (
    MAX_DESCRIPTION_CHARS,
    MAX_FITTING_CHARS,
    MAX_NOTE_CHARS,
)
from app.links import site_url
from eveonline.models import EveLocation
from eveuniverse.models import EveType
from fittings.eft import item_quantities, parse_eft_header
from fittings.endpoints.change_requests.get_change_requests import (
    get_change_requests,
)
from fittings.endpoints.change_requests.post_review_change_request import (
    post_review_change_request,
)
from fittings.endpoints.change_requests.post_withdraw_proposal import (
    post_withdraw_proposal,
)
from fittings.endpoints.change_requests.schemas import (
    ChangePreviewResponse,
    ChangeRequestResponse,
    DoctrineChangeRequestBody,
    FittingChangeRequest,
    ReviewRequest,
)
from fittings.endpoints.doctrines.admin_schemas import DoctrineProposalBody
from fittings.endpoints.doctrines.get_doctrine import get_doctrine
from fittings.endpoints.doctrines.get_doctrines import get_doctrines
from fittings.endpoints.doctrines.post_doctrine_change_request import (
    doctrine_change_request,
)
from fittings.endpoints.doctrines.post_doctrine_proposal import (
    doctrine_proposal,
)
from fittings.endpoints.doctrines.post_doctrine_retire_proposal import (
    post_doctrine_retire_proposal,
)
from fittings.endpoints.doctrines.schemas import DoctrineResponse
from fittings.endpoints.eve_fittings.admin_schemas import (
    FittingProposalBody,
    RefitProposalBody,
    RetireProposalBody,
    SubstitutionProposalBody,
)
from fittings.endpoints.eve_fittings.get_fitting import get_fitting
from fittings.endpoints.eve_fittings.post_fitting_change_request import (
    post_fitting_change_request,
)
from fittings.endpoints.eve_fittings.post_fitting_proposal import (
    post_fitting_proposal,
)
from fittings.endpoints.eve_fittings.post_fitting_refit_proposal import (
    post_fitting_refit_proposal,
)
from fittings.endpoints.eve_fittings.post_fitting_retire_proposal import (
    post_fitting_retire_proposal,
)
from fittings.endpoints.eve_fittings.post_fitting_substitution_proposal import (
    post_fitting_substitution_proposal,
)
from fittings.endpoints.eve_fittings.schemas import FittingResponse
from fittings.helpers.change_request_api import (
    REQUEST_MODELS,
    unknown_eft_items,
)
from fittings.helpers.fit_check import check_eft
from fittings.helpers.fitting_admin import change_fitting_tags
from fittings.helpers.fitting_specs import (
    MAX_DESCRIPTION_LENGTH,
    MAX_NAME_LENGTH,
    MAX_NOTE_LENGTH,
    SpecError,
    with_header_name,
)
from fittings.helpers.permissions import (
    can_propose_doctrine_change,
    can_propose_fitting_change,
)
from fittings.models import (
    DOCTRINE_FITTING_ROLES,
    FITTING_AREAS,
    PROTECTION_TIER_NON_STRATEGIC,
    PROTECTION_TIER_STRATEGIC,
    ChangeRequestSource,
    EveDoctrine,
    EveFitting,
    FittingTag,
    composition_snapshot_for_doctrine,
    location_ids_for_doctrine,
)
from groups.helpers.feature_access import can_use_feature, feature_batch
from structures.stagings import known_location_ids

REVIEW_FEATURE = "fittings.doctrine.approve"

REVIEW_PATH = "/ships/doctrines/review/"

# A filter for list_fittings: what nobody has placed yet.
NO_AREA = "no_area"
MAX_TAGGED_FITTINGS = 100

ROLES = ("primary", "secondary", "support", "utility", "alts", "capitals")


def is_readiness_chief(user) -> bool:
    """May review doctrine and fitting changes (the Readiness chief)."""
    return can_use_feature(user, REVIEW_FEATURE)


def can_propose(user) -> bool:
    """May propose doctrine or fitting changes on the site, at any tier
    (Readiness members by default; the endpoint checks the exact tier)."""
    with feature_batch(user):
        return any(
            check(user, tier)
            for check in (
                can_propose_doctrine_change,
                can_propose_fitting_change,
            )
            for tier in (
                PROTECTION_TIER_NON_STRATEGIC,
                PROTECTION_TIER_STRATEGIC,
            )
        )


def may_read(user) -> bool:
    """Proposers and reviewers read doctrines, fits and the queue."""
    return can_propose(user) or is_readiness_chief(user)


def _site_request(user):
    return SimpleNamespace(auth=user, user=user)


def _answer(result, schema):
    """(output, error) from an endpoint function's return value."""
    if isinstance(result, tuple) and len(result) == 2:
        status, body = result
        if status != 200:
            if isinstance(body, ErrorResponse):
                return None, body.detail
            return None, (body or {}).get("detail", "Refused")
        result = body
    adapter = TypeAdapter(schema)
    return (
        adapter.dump_python(adapter.validate_python(result), mode="json"),
        "",
    )


def _ships_by_role(doctrine: dict) -> dict:
    """{"fittings": {role: fits}}, and the Navy variant's own next to it."""

    def listed(variant):
        by_role = {
            role: [
                {"id": fitting["id"], "name": fitting["name"]}
                for fitting in doctrine[f"{role}_fittings"]
                if variant is None or variant in fitting["variants"]
            ]
            for role in ROLES
        }
        return {role: fits for role, fits in by_role.items() if fits}

    if not doctrine["navy_variant"]:
        return {"fittings": listed(None)}
    return {"fittings": listed("open"), "navy_fittings": listed("navy")}


def list_doctrines(user, args: dict):  # pylint: disable=unused-argument
    output, error = _answer(
        get_doctrines(_site_request(user)), List[DoctrineResponse]
    )
    if error:
        return None, error
    doctrines = [
        {
            "id": doctrine["id"],
            "name": doctrine["name"],
            "type": doctrine["type"],
            "updated_at": doctrine["updated_at"],
            **_ships_by_role(doctrine),
        }
        for doctrine in output
    ]
    return {"doctrines": doctrines}, ""


def doctrine_tool(user, args: dict):
    output, error = _answer(
        get_doctrine(_site_request(user), args["doctrine_id"]),
        DoctrineResponse,
    )
    if error:
        return None, error
    # Only the ones this pilot may know about: get_doctrine left out the rest.
    names = dict(
        EveLocation.objects.filter(pk__in=output["location_ids"]).values_list(
            "pk", "location_name"
        )
    )
    output["locations"] = [
        {"id": location_id, "name": names.get(location_id, "")}
        for location_id in output["location_ids"]
    ]
    return output, ""


def fitting_tool(user, args: dict):
    return _answer(
        get_fitting(_site_request(user), args["fitting_id"]), FittingResponse
    )


def list_fittings(user, args: dict):  # pylint: disable=unused-argument
    fittings = (
        EveFitting.objects.prefetch_related("tags")
        .filter(name__icontains=args.get("search", "").strip())
        .order_by("name", "pk")
    )
    rows = [
        {"id": fit.pk, "name": fit.name, "tags": fit.tag_slugs()}
        for fit in fittings
    ]
    tag = args.get("tag")
    if tag == NO_AREA:
        rows = [r for r in rows if not set(FITTING_AREAS) & set(r["tags"])]
    elif tag:
        rows = [r for r in rows if tag in r["tags"]]
    return {"fittings": rows}, ""


def list_change_requests(user, args: dict):
    status = "pending" if args.get("status", "pending") == "pending" else "all"
    output, error = _answer(
        get_change_requests(_site_request(user), status=status),
        List[ChangeRequestResponse],
    )
    if error:
        return None, error
    for row in output:
        if row["submitted_via"] == ChangeRequestSource.ASSISTANT:
            row["can_review"] = False
    return {"change_requests": output}, ""


def review_change_request(user, args: dict):
    if (
        REQUEST_MODELS[args["kind"]]
        .objects.filter(
            pk=args["request_id"],
            submitted_via=ChangeRequestSource.ASSISTANT,
        )
        .exists()
    ):
        return None, (
            "An assistant proposed this change, so a person has to review it "
            f"on the site: {site_url(REVIEW_PATH)}"
        )
    try:
        payload = ReviewRequest(
            action=args["action"], review_note=args.get("review_note", "")
        )
    except ValidationError:
        return None, "Invalid arguments"
    return _answer(
        post_review_change_request(
            _site_request(user), args["kind"], args["request_id"], payload
        ),
        ChangeRequestResponse,
    )


# Proposals ----------------------------------------------------------------


_PROBLEMS = {
    "high_slots": "too many high-slot modules",
    "mid_slots": "too many mid-slot modules",
    "low_slots": "too many low-slot modules",
    "rig_slots": "too many rigs",
    "turrets": "too many turrets",
    "launchers": "too many launchers",
    "rig_size": "a rig made for another hull size",
    "drones": "more drones than it can control",
}


def _checked_fit(
    eft: str, pod: str = "", substitutes: dict[int, int] | None = None
) -> dict:
    """The engine's check of a fit that goes together; SpecError if not."""
    if not parse_eft_header(eft)[1]:
        raise SpecError("EFT header must be [Ship, Name].")
    unknown = unknown_eft_items(eft)
    if unknown:
        raise SpecError("Unknown items: " + ", ".join(unknown))
    check = check_eft(eft, pod, substitutes)
    if check is None:
        raise SpecError(
            "The fitting engine can't check this fit. Propose it on the "
            "site instead."
        )
    if not check["fits"]:
        short = [
            _PROBLEMS.get(name)
            or f"{name} {check[f'{name}_used']} of {check[f'{name}_output']}"
            for name in check["problems"]
        ]
        raise SpecError(
            "This doesn't fit even with every skill at V: " + ", ".join(short)
        )
    return check


def _file(user, submit, check: dict | None = None):
    """Run a website submit and mark its request as an assistant's.

    One transaction, so no request is ever reviewable without its mark.
    """
    with transaction.atomic():
        output, error = _answer(
            submit(_site_request(user)), ChangePreviewResponse
        )
        if error:
            return None, error
        request = output["request"]
        REQUEST_MODELS[request["kind"]].objects.filter(
            pk=request["id"]
        ).update(submitted_via=ChangeRequestSource.ASSISTANT)
    request["submitted_via"] = ChangeRequestSource.ASSISTANT.value
    request["can_review"] = False
    result = {
        "change_request": request,
        "next_step": "Pending. A person reviews it on the site.",
        "review_url": site_url(REVIEW_PATH),
    }
    if check is not None:
        result["fit_check"] = check
    return result, ""


def _proposal(handler):
    """A refused fit or argument is a tool error with its reason."""

    def run(user, args: dict):
        try:
            return handler(user, args)
        except ValidationError as exc:
            problem = exc.errors()[0]
            field = ".".join(str(part) for part in problem["loc"])
            return None, f"Invalid {field}: {problem['msg']}"
        except SpecError as exc:
            return None, str(exc)

    return run


def _words(text: str) -> list[str]:
    return [word.strip() for word in text.split(",") if word.strip()]


def _live_fitting(fitting_id: int) -> EveFitting:
    fitting = EveFitting.objects.filter(pk=fitting_id).first()
    if fitting is None:
        raise SpecError("Fitting not found")
    return fitting


def _module_id(name: str) -> int:
    type_id = (
        EveType.objects.filter(name=name.strip())
        .values_list("id", flat=True)
        .first()
    )
    if type_id is None:
        raise SpecError(f"Unknown module: {name}")
    return type_id


@_proposal
def propose_fitting(user, args: dict):
    body = FittingProposalBody(
        eft_format=args["eft_format"],
        name=args.get("name"),
        description=args.get("description", ""),
        tags=_words(args.get("tags", "")),
        note=args["note"],
    )
    check = _checked_fit(with_header_name(body.eft_format, body.name))
    return _file(
        user, lambda request: post_fitting_proposal(request, body), check
    )


@_proposal
def propose_fitting_change(user, args: dict):
    fitting = _live_fitting(args["fitting_id"])
    eft = with_header_name(
        args.get("eft_format", fitting.eft_format), args.get("name")
    )
    body = FittingChangeRequest(
        eft_format=eft,
        description=args.get("description", fitting.description),
        tags=fitting.tag_slugs(),
        note=args["note"],
    )
    check = _checked_fit(eft, fitting.minimum_pod or "")
    return _file(
        user,
        lambda request: post_fitting_change_request(request, fitting.pk, body),
        check,
    )


def _tag_words(args: dict, name: str) -> list[str]:
    words = _words(args.get(name, ""))
    unknown = sorted(set(words) - set(FittingTag.values))
    if unknown:
        raise SpecError(f"Unknown tags in {name}: {', '.join(unknown)}")
    return words


@_proposal
def set_fitting_tags(user, args: dict):
    ids = list(dict.fromkeys(_words(args["fitting_ids"])))
    if not ids or not all(_is_id(word) for word in ids):
        raise SpecError("fitting_ids must be fitting ids, such as 12, 45")
    if len(ids) > MAX_TAGGED_FITTINGS:
        raise SpecError(f"At most {MAX_TAGGED_FITTINGS} fittings at a time")
    add, remove = _tag_words(args, "add"), _tag_words(args, "remove")
    if not add and not remove:
        raise SpecError("Give the tags to add or remove")
    if set(add) & set(remove):
        raise SpecError("A tag can't be both added and removed")
    rows = []
    # All or none, so a wrong id leaves nothing half done.
    with transaction.atomic():
        for fitting_id in map(int, ids):
            name, tags = change_fitting_tags(
                user, fitting_id, add=add, remove=remove, assistant=True
            )
            rows.append({"id": fitting_id, "name": name, "tags": tags})
    return {"fittings": rows}, ""


@_proposal
def propose_refit(user, args: dict):
    fitting = _live_fitting(args["fitting_id"])
    refit = None
    if args["action"] != "create":
        refit = fitting.refits.filter(pk=args.get("refit_id")).first()
        if refit is None:
            raise SpecError("Unknown refit: give the refit_id of this fitting")
    body = RefitProposalBody(
        action=args["action"],
        refit_id=args.get("refit_id"),
        eft_format=args.get("eft_format", refit.eft_format if refit else ""),
        description=args.get("description", refit.description if refit else "")
        or "",
        note=args["note"],
    )
    check = None
    if body.action != "delete":
        check = _checked_fit(body.eft_format, fitting.minimum_pod or "")
    return _file(
        user,
        lambda request: post_fitting_refit_proposal(request, fitting.pk, body),
        check,
    )


@_proposal
def propose_module_substitution(user, args: dict):
    fitting = _live_fitting(args["fitting_id"])
    body = SubstitutionProposalBody(
        action=args["action"],
        preferred_module_id=_module_id(args["preferred_module"]),
        substitute_module_id=_module_id(args["substitute_module"]),
        notes=args.get("notes", ""),
    )
    check = None
    if body.action == "add":
        if args["preferred_module"].strip() not in item_quantities(
            fitting.eft_format
        ):
            raise SpecError(f"{args['preferred_module']} isn't in this fit")
        check = _checked_fit(
            fitting.eft_format,
            fitting.minimum_pod or "",
            {body.preferred_module_id: body.substitute_module_id},
        )
    return _file(
        user,
        lambda request: post_fitting_substitution_proposal(
            request, fitting.pk, body
        ),
        check,
    )


def _is_id(word: str) -> bool:
    return word.isascii() and word.isdigit() and len(word) < 10


def _composition(args: dict, current: dict) -> dict:
    """Each role's fitting ids: the ones given, else the current ones."""
    composition = {}
    for role in DOCTRINE_FITTING_ROLES:
        if role not in args:
            composition[role] = current.get(role) or []
            continue
        words = _words(args[role])
        if not all(_is_id(word) for word in words):
            raise SpecError(f"{role} must be fitting ids, such as 12, 45")
        composition[role] = [int(word) for word in words]
    return composition


def _locations(user, args: dict, current=()) -> list[int] | None:
    """The whole new list of location ids; None when it was left out."""
    if "locations" not in args:
        return None
    words = _words(args["locations"])
    # A structure's id has 13 digits; 18 always fit the column.
    if not all(
        word.isascii() and word.isdigit() and len(word) <= 18 for word in words
    ):
        raise SpecError("locations must be location ids, such as 60004588")
    wanted = {int(word) for word in words}
    known = known_location_ids(user, wanted | set(current))
    unknown = wanted - known
    if unknown:
        # The same words for one that is hidden from them, missing or retired.
        raise SpecError(
            "Unknown location: " + ", ".join(map(str, sorted(unknown)))
        )
    # The pilot can't mean to remove a location they can't see.
    return sorted(wanted | (set(current) - known))


@_proposal
def propose_doctrine(user, args: dict):
    body = DoctrineProposalBody(
        name=args["name"],
        type=args["type"],
        description=args.get("description", ""),
        composition=_composition(args, {}),
        note=args["note"],
    )
    location_ids = _locations(user, args) or []
    return _file(
        user,
        lambda request: doctrine_proposal(
            request, body, location_ids=location_ids
        ),
    )


@_proposal
def propose_doctrine_change(user, args: dict):
    doctrine = EveDoctrine.objects.filter(pk=args["doctrine_id"]).first()
    if doctrine is None:
        raise SpecError("Doctrine not found")
    body = DoctrineChangeRequestBody(
        name=args.get("name", doctrine.name),
        type=args.get("type", doctrine.type),
        description=args.get("description", doctrine.description),
        composition=_composition(
            args, composition_snapshot_for_doctrine(doctrine)
        ),
        note=args["note"],
    )
    location_ids = _locations(user, args, location_ids_for_doctrine(doctrine))
    # An experimental doctrine's edits skip review on the site: never here.
    return _file(
        user,
        lambda request: doctrine_change_request(
            request,
            doctrine.pk,
            body,
            always_review=True,
            location_ids=location_ids,
        ),
    )


@_proposal
def propose_retirement(user, args: dict):
    body = RetireProposalBody(note=args["note"].strip())
    if not body.note:
        raise SpecError("Say why it should be retired.")
    submit = (
        post_doctrine_retire_proposal
        if args["kind"] == "doctrine"
        else post_fitting_retire_proposal
    )
    return _file(user, lambda request: submit(request, args["id"], body))


def withdraw_proposal(user, args: dict):
    return _answer(
        post_withdraw_proposal(
            _site_request(user), args["kind"], args["request_id"]
        ),
        ChangeRequestResponse,
    )


_ID = {"type": "integer", "minimum": 1}


def _text(description: str, limit: int) -> dict:
    return {
        "type": "string",
        "maxLength": limit,
        "description": description,
    }


_FITTING_ID = {**_ID, "description": "The fitting's id."}
_NOTE = _text(
    "Why the change is needed, shown to the reviewer.", MAX_NOTE_LENGTH
)
_EFT = "The whole fit in EFT format, cargo included."
_TAGS = "Tags, separated by commas: " + ", ".join(FittingTag.values) + "."
_DOCTRINE_TYPE = {
    "type": "string",
    "enum": [value for value, _ in EveDoctrine.type_choices],
}
_KIND = {"type": "string", "enum": ["doctrine", "fitting"]}


def _role_properties(rule: str) -> dict:
    return {
        role: _text(
            f"Ids of the {role} fittings, separated by commas. {rule}", 2000
        )
        for role in DOCTRINE_FITTING_ROLES
    }


def _locations_property(rule: str) -> dict:
    return {
        "locations": _text(
            "Ids of the locations it is flown from, separated by commas: "
            f"find them in list_structures, places. {rule}",
            2000,
        )
    }


_PENDING = (
    " Files a pending change request that a person reviews on the site: "
    "nothing changes until then. Only after the pilot agreed to it."
)

# (name, description, properties, required, handler)
READ_SPECS = [
    (
        "list_doctrines",
        "The alliance's live doctrines: name, type, and each role's "
        "fittings (id and name). For a doctrine with a Navy variant these "
        "are its Open ships, and navy_fittings are the Navy ones. Use "
        "get_doctrine or get_fitting for the details.",
        {},
        [],
        list_doctrines,
    ),
    (
        "get_doctrine",
        "One doctrine with every fitting by role (EFT included), its "
        "description, SIGs and the locations it is flown from. With a Navy variant, each "
        "fitting's variants say if it is a Navy or an Open ship, or both. "
        "Retired doctrines too.",
        {"doctrine_id": {**_ID, "description": "The doctrine's id."}},
        ["doctrine_id"],
        doctrine_tool,
    ),
    (
        "get_fitting",
        "One fitting: EFT, description, pods, fleet role, tags and refits.",
        {"fitting_id": {**_ID, "description": "The fitting's id."}},
        ["fitting_id"],
        fitting_tool,
    ),
    (
        "list_fittings",
        "Every live fitting, in a doctrine or not: id, name and tags. Tags "
        "say where a fit is listed (areas: "
        + ", ".join(FITTING_AREAS)
        + ") and how it is flown.",
        {
            "search": _text("Only names with this text.", 100),
            "tag": {
                "type": "string",
                "enum": [*FittingTag.values, NO_AREA],
                "description": "Only fittings with this tag, or no_area for "
                "those that no area tag places yet.",
            },
        },
        [],
        list_fittings,
    ),
    (
        "list_change_requests",
        "Doctrine and fitting changes pilots proposed, newest first, each "
        "with its diff against the live version and whether you may review "
        "it. Pending only by default.",
        {
            "status": {
                "type": "string",
                "enum": ["pending", "all"],
                "description": "pending (default), or all for the latest 25 "
                "of each kind.",
            }
        },
        [],
        list_change_requests,
    ),
]

TAG_SPECS = [
    (
        "set_fitting_tags",
        "Add or remove tags (categories: areas and styles) on one or more "
        "fittings. Applies at once, with no review. Tags left out of add "
        "and remove stay. Only after the pilot agreed to the change.",
        {
            "fitting_ids": _text(
                f"Up to {MAX_TAGGED_FITTINGS} fitting ids, separated by "
                "commas. All get the same change.",
                2000,
            ),
            "add": _text(_TAGS, 1000),
            "remove": _text("Tags to take off, separated by commas.", 1000),
        },
        ["fitting_ids"],
        set_fitting_tags,
    ),
]

PROPOSE_SPECS = [
    (
        "propose_fitting",
        "Propose a new fitting. Refused if an item is unknown or it doesn't "
        "fit with every skill at V (slots, hardpoints, CPU, power grid, "
        "calibration, drones)." + _PENDING,
        {
            "eft_format": _text(_EFT, MAX_FITTING_CHARS),
            "name": _text(
                "The fitting's name. The EFT header's by default.",
                MAX_NAME_LENGTH,
            ),
            "description": _text(
                "The guide text pilots read.", MAX_DESCRIPTION_LENGTH
            ),
            "tags": _text(_TAGS, 1000),
            "note": _NOTE,
        },
        ["eft_format", "note"],
        propose_fitting,
    ),
    (
        "propose_fitting_change",
        "Propose an edit to a fitting: its EFT and cargo, name or "
        "description. What you leave out stays as it is. For tags, use "
        "set_fitting_tags." + _PENDING,
        {
            "fitting_id": _FITTING_ID,
            "eft_format": _text(_EFT, MAX_FITTING_CHARS),
            "name": _text("A new name.", MAX_NAME_LENGTH),
            "description": _text(
                "The new guide text, replacing all of it.",
                MAX_DESCRIPTION_CHARS,
            ),
            "note": _NOTE,
        },
        ["fitting_id", "note"],
        propose_fitting_change,
    ),
    (
        "propose_refit",
        "Propose adding, changing or removing a refit of a fitting."
        + _PENDING,
        {
            "fitting_id": _FITTING_ID,
            "action": {
                "type": "string",
                "enum": ["create", "update", "delete"],
            },
            "refit_id": {
                **_ID,
                "description": "The refit, from get_fitting. Needed to "
                "update or delete one.",
            },
            "eft_format": _text(
                _EFT + " Its header names the refit.", MAX_FITTING_CHARS
            ),
            "description": _text(
                "What the refit is for.", MAX_DESCRIPTION_LENGTH
            ),
            "note": _NOTE,
        },
        ["fitting_id", "action", "note"],
        propose_refit,
    ),
    (
        "propose_module_substitution",
        "Propose a module pilots may use in place of one in a fitting, or "
        "removing such a swap." + _PENDING,
        {
            "fitting_id": _FITTING_ID,
            "action": {"type": "string", "enum": ["add", "remove"]},
            "preferred_module": _text(
                "Exact name of the module in the fitting.", 200
            ),
            "substitute_module": _text(
                "Exact name of the module used instead.", 200
            ),
            "notes": _text("When to use it, shown to pilots.", 255),
        },
        ["fitting_id", "action", "preferred_module", "substitute_module"],
        propose_module_substitution,
    ),
    (
        "propose_doctrine",
        "Propose a new doctrine from existing fittings." + _PENDING,
        {
            "name": _text("The doctrine's name.", MAX_NAME_LENGTH),
            "type": _DOCTRINE_TYPE,
            "description": _text(
                "The guide text pilots read.", MAX_DESCRIPTION_LENGTH
            ),
            **_role_properties("Empty if left out."),
            **_locations_property("None if left out."),
            "note": _NOTE,
        },
        ["name", "type", "note"],
        propose_doctrine,
    ),
    (
        "propose_doctrine_change",
        "Propose an edit to a doctrine: add, move or remove fittings, or "
        "change its name, type, description or the locations it is flown "
        "from. What you leave out stays as "
        "it is. With a Navy variant this changes the Open ships only; the "
        "Navy ones are changed on the site." + _PENDING,
        {
            "doctrine_id": {**_ID, "description": "The doctrine's id."},
            "name": _text("A new name.", MAX_NAME_LENGTH),
            "type": _DOCTRINE_TYPE,
            "description": _text(
                "The new guide text, replacing all of it.",
                MAX_DESCRIPTION_CHARS,
            ),
            **_role_properties(
                "The role's whole new list: read it with list_doctrines first."
            ),
            **_locations_property(
                "The whole new list: read it with get_doctrine first. An "
                "empty text removes them all."
            ),
            "note": _NOTE,
        },
        ["doctrine_id", "note"],
        propose_doctrine_change,
    ),
    (
        "propose_retirement",
        "Propose retiring a doctrine or a fitting, so pilots no longer see "
        "it." + _PENDING,
        {
            "kind": {**_KIND, "description": "Which of the two it is."},
            "id": {**_ID, "description": "The doctrine's or fitting's id."},
            "note": _NOTE,
        },
        ["kind", "id", "note"],
        propose_retirement,
    ),
    (
        "withdraw_proposal",
        "Take back one of the pilot's own pending proposals.",
        {
            "kind": {**_KIND, "description": "From list_change_requests."},
            "request_id": {**_ID, "description": "From list_change_requests."},
        },
        ["kind", "request_id"],
        withdraw_proposal,
    ),
]

REVIEW_SPECS = [
    (
        "review_change_request",
        "Approve or reject a pending doctrine or fitting change request. "
        "Approving changes the live doctrine or fitting. Only after the "
        "pilot asked for this exact decision. Refused for a change an "
        "assistant proposed: a person reviews those on the site.",
        {
            "kind": {**_KIND, "description": "From list_change_requests."},
            "request_id": {**_ID, "description": "From list_change_requests."},
            "action": {"type": "string", "enum": ["approve", "reject"]},
            "review_note": {
                "type": "string",
                "maxLength": MAX_NOTE_CHARS,
                "description": "Why, shown to the pilot who proposed it.",
            },
        },
        ["kind", "request_id", "action"],
        review_change_request,
    ),
]
