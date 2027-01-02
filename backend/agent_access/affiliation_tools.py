"""Tools that change Affiliations (#3850): where we stand with a group, and
what we know about it.

They are for whoever may change them on the site (`viewer_for`): Recon only
fills in what they find, so each action checks who asks. Every one
saves with the website's own endpoint function, and what is saved now is
read through `visible_records`, so a record the pilot can't see answers
like one that doesn't exist.

Left to a person on the site: removing a group or a record, undoing a
decision, starting from a campaign's sides, and showing a saved record to
more pilots than now, since a leak can't be taken back. Setting a main
alliance and confirming a likely link both delete the site's other guesses
about the group, so a Diplomacy chief approves them (assistant-actions.md).
"""

from __future__ import annotations

from datetime import date

from django.utils import timezone
from pydantic import ValidationError

from eveuniverse.models import EveRegion, EveSolarSystem
from intel.affiliations.names import know_groups
from intel.endpoints.affiliations.post_decision import (
    post_affiliation_decision,
)
from intel.endpoints.affiliations.schemas import DecisionRequest
from intel.endpoints.standings.common import ESI_DOWN, NO_GROUP, NO_RECORD
from intel.endpoints.standings.get_group import get_standing_group
from intel.endpoints.standings.patch_coalition import patch_coalition
from intel.endpoints.standings.patch_record import patch_record
from intel.endpoints.standings.post_coalition import post_coalition
from intel.endpoints.standings.post_end import post_end
from intel.endpoints.standings.post_recommendation import post_recommendation
from intel.endpoints.standings.post_record import post_record
from intel.endpoints.standings.put_standing import put_standing
from intel.endpoints.standings.schemas import (
    MAX_GROUPS,
    CoalitionChangeRequest,
    CoalitionRequest,
    GroupRef,
    PromisesRequest,
    RecommendationRequest,
    RecordFields,
    RecordRequest,
    StandingRequest,
)
from intel.models import (
    IntelEntity,
    IntelRecommendationDecision,
    IntelRecord,
    IntelStanding,
)
from intel.services.fixtures import system_ids_by_name
from intel.standings.access import (
    AGREEMENT_AUDIENCES,
    EDIT_FORBIDDEN,
    FILL_FORBIDDEN,
    RECORD_AUDIENCES,
    about,
    add_refusal,
    change_refusal,
    viewer_for,
    visible_records,
)
from intel.standings.agreements import ended_on, groups_in
from intel.standings.coalitions import MAX_NAME, options
from intel.standings.groups import (
    GROUP_KINDS,
    PAGE_KINDS,
    EsiUnavailable,
    alliance_named,
    entity_for,
)
from intel.standings.members import COALITION, joined_problem
from intel.standings.page import main_alliance_problem
from intel.standings.promises import TARGETS
from intel.standings.recommendations import starting_audience
from intel.standings.records import RecordError, check_groups, fill
from intel.standings.structures import STRUCTURE_TYPES

from . import site_calls
from .arguments import choice_of, misfit, need, text, whole_id
from .models import AgentArea
from .rules import RIGHT_AWAY, Action, ChangeTool, Plan, one_match
from .site_calls import SiteRefused
from .wording import WRITTEN_NOTE, listed, one_line, said, shown

Kind = IntelRecord.Kind
NOT_LISTED = "not on the list"
NOT_SAVED = "not saved"
UNDECIDED = "waiting for a decision"
NONE = "none"


def _page(user, args: dict) -> dict:
    """The group's page as this pilot sees it on the site."""
    return site_calls.call(
        user, get_standing_group, kind=args["kind"], eve_id=args["eve_id"]
    )


def _editor(user):
    viewer = viewer_for(user)
    if not viewer.can_edit:
        raise SiteRefused(EDIT_FORBIDDEN)
    return viewer


def _filler(user):
    """Whoever adds what they find: the editors, and Recon."""
    viewer = viewer_for(user)
    if not viewer.can_fill:
        raise SiteRefused(FILL_FORBIDDEN)
    return viewer


# Where we stand ----------------------------------------------------------


def _standing_words(standing: str | None, talking_about: str) -> str:
    if not standing:
        return NOT_LISTED
    if talking_about:
        return f"{standing}, talking about: {talking_about}"
    return standing


def _not_joined(args: dict) -> None:
    """The coalition's standing counts for an alliance in one."""
    entity = entity_for(args["kind"], args["eve_id"], save=False)
    if entity and (problem := joined_problem(entity)):
        raise SiteRefused(problem)


def _plan_standing(user, args: dict, verb: str) -> Plan:
    _editor(user)
    _not_joined(args)
    page = _page(user, args)
    standing = need(args, "standing", verb)
    developing = standing == IntelStanding.Standing.DEVELOPING
    if "talking_about" in args and not developing:
        raise misfit("Only a developing group has a talking_about line.")
    typed = one_line(args.get("talking_about", ""))
    line = ""
    if developing:
        line = typed if "talking_about" in args else page["talking_about"]

    def now() -> str:
        saved = _page(user, args)
        return _standing_words(saved["standing"], saved["talking_about"])

    return Plan(
        target=f"Where we stand with {page['name']}",
        before=_standing_words(page["standing"], page["talking_about"]),
        after=_standing_words(standing, line),
        save=lambda: site_calls.call(
            user,
            put_standing,
            kind=args["kind"],
            eve_id=args["eve_id"],
            payload=StandingRequest(
                standing=standing, talking_about=line if developing else None
            ),
        ),
        now=now,
        about={
            "who_sees_it": "Everyone in the alliance.",
            "note": WRITTEN_NOTE,
        },
        text=typed,
    )


def _plan_reject_link(user, args: dict, verb: str) -> Plan:
    """A likely link is a guess: rejecting it stops the site guessing it."""
    _editor(user)
    if "affiliation_id" not in args:
        raise misfit(f"{verb} needs affiliation_id.")

    def likely(page: dict) -> dict | None:
        return next(
            (
                row
                for row in page["flies_with"]
                if row["likely"]
                and row["affiliation_id"] == args["affiliation_id"]
            ),
            None,
        )

    page = _page(user, args)
    found = likely(page)
    if found is None:
        raise misfit(
            f"{page['name']}'s page has no likely group with that "
            "affiliation_id. The group section of get_affiliations lists "
            "them under flies_with."
        )
    return Plan(
        target=f"{page['name']} flies with {found['name']}",
        before="likely",
        after="no",
        save=lambda: site_calls.call(
            user,
            post_affiliation_decision,
            affiliation_id=args["affiliation_id"],
            payload=DecisionRequest(status="rejected"),
        ),
        now=lambda: "likely" if likely(_page(user, args)) else "no",
        about={"effect": "The site doesn't suggest it again."},
    )


VERDICTS = {
    "confirm_recommendation": "confirmed",
    "reject_recommendation": "rejected",
}


def _theirs(count: int, audience: str) -> str:
    """Who sees it is part of the value: it follows the group's standing,
    which can change between the preview and the save."""
    label = IntelRecord.Audience(audience).label
    return f"theirs: {count} saved, seen by {label}"


def _decided(viewer, decision: dict) -> str:
    if decision["verdict"] == "rejected":
        return "not theirs"
    row = IntelRecommendationDecision.objects.filter(pk=decision["id"]).first()
    saved = visible_records(viewer).filter(
        pk__in=row.record_ids if row else []
    )
    audiences = list(saved.values_list("audience", flat=True))
    return _theirs(len(audiences), audiences[0]) if audiences else "theirs"


def _plan_recommendation(user, args: dict, verb: str) -> Plan:
    viewer = _filler(user)
    key = need(args, "recommendation", verb)

    def state(page: dict) -> str:
        found = page["recommendations"] or {"items": [], "decided": []}
        if any(r["key"] == key for r in found["items"]):
            return UNDECIDED
        return next(
            (_decided(viewer, r) for r in found["decided"] if r["key"] == key),
            "gone",
        )

    page = _page(user, args)
    before = state(page)
    if before != UNDECIDED:
        raise misfit(
            f"{page['name']}'s page has no recommendation with that key to "
            "decide on. The group section of get_affiliations lists them."
        )
    item = next(r for r in page["recommendations"]["items"] if r["key"] == key)
    kind = Kind(item["kind"])
    what = item["type_name"] or kind.label
    after = "not theirs"
    if verb == "confirm_recommendation":
        entity = entity_for(args["kind"], args["eve_id"], save=False)
        after = _theirs(item["count"], starting_audience(entity, kind))
    return Plan(
        target=f"{item['count']} × {what} of {page['name']} in "
        f"{', '.join([item['system_name'], *item['places']])}",
        before=before,
        after=after,
        save=lambda: site_calls.call(
            user,
            post_recommendation,
            kind=args["kind"],
            eve_id=args["eve_id"],
            payload=RecommendationRequest(key=key, verdict=VERDICTS[verb]),
        ),
        now=lambda: state(_page(user, args)),
        about={
            "effect": "Editors aren't asked again unless there is new "
            "evidence.",
            "note": WRITTEN_NOTE,
        },
    )


STANDING_PLANS = {
    "set_standing": _plan_standing,
    "reject_flies_with": _plan_reject_link,
    **dict.fromkeys(VERDICTS, _plan_recommendation),
}


# What we know ------------------------------------------------------------

PLACE = ("system", "place")
# The arguments each kind of record takes.
KIND_FIELDS = {
    Kind.STRUCTURE.value: (*PLACE, "structure"),
    Kind.STAGING.value: (*PLACE, "purpose"),
    Kind.SHIP_CACHE.value: (*PLACE, "ships"),
    Kind.AGREEMENT.value: (
        "we_promise",
        "they_promise",
        "blue",
        "until",
        "text",
        "agreed_with",
        "groups",
    ),
    Kind.CONTACT.value: ("pilot", "role", "discord_name", "our_pilot"),
    Kind.NOTE.value: ("text",),
}
MAX_REGIONS = 30
ALL_FIELDS = tuple(dict.fromkeys(f for fs in KIND_FIELDS.values() for f in fs))
# Text the site stores as typed, which pilots read.
TYPED = ("place", "text", "agreed_with", "role", "discord_name")
NO_WARMONGERING = "no_warmongering"
PROMISES = (*TARGETS, NO_WARMONGERING)


def _audiences(kind: str) -> tuple[str, ...]:
    """From most pilots to fewest."""
    return AGREEMENT_AUDIENCES if kind == Kind.AGREEMENT else RECORD_AUDIENCES


def _promised(promises: dict | None) -> str:
    """One side's promises in words."""
    if not promises:
        return NONE
    words = [
        f"don't shoot {target.replace('_', ' ')}"
        for target in promises["no_shooting"]
    ]
    words += [
        f"stay out of fights in {region['name']}"
        for region in promises["regions"]
    ]
    if promises["no_warmongering"]:
        words.append("no warmongering")
    return ", ".join(words) or NONE


def _described(record: IntelRecord, groups: list[IntelEntity]) -> str:
    """The record in words: the same for one that is saved and one that
    would be."""
    ended = ended_on(record)
    parts = {
        "seen by": IntelRecord.Audience(record.audience).label,
        "system": record.system_name,
        "place": record.place,
        "structure": STRUCTURE_TYPES.get(record.type_id, ""),
        "purpose": record.purpose,
        "ships": ", ".join(f"{s['count']} {s['name']}" for s in record.ships),
        "their pilot": record.character_name,
        "role": record.role,
        "Discord": record.discord_name,
        "our pilot": record.our_character_name,
    }
    if record.kind == Kind.AGREEMENT:
        named = {f"{g.name} ({g.kind} {g.eve_id})" for g in groups}
        parts["groups"] = ", ".join(sorted(named, key=str.lower))
        parts["we promise"] = _promised(record.we_promised)
        parts["they promise"] = _promised(record.they_promised)
        parts["blue in EVE"] = "yes" if record.blue else "no"
        parts["last day"] = str(record.until or NONE)
        parts["agreed with"] = record.agreed_with
        parts["ended"] = str(ended) if ended else ""
    parts["text"] = shown(record.text)
    return f"{Kind(record.kind).label}. {said(parts)}"


def _system_id(name: str) -> int:
    name = one_line(name)
    # The map leaves out much of high-sec, wormholes and more.
    found = system_ids_by_name().get(name.lower()) or (
        EveSolarSystem.objects.filter(name__iexact=name)
        .values_list("id", flat=True)
        .first()
    )
    if found is None:
        raise misfit(f"There's no system called {name}. Use its full name.")
    return found


def _structure_id(name: str) -> int:
    return one_match(
        "structure",
        name,
        {str(i): (label, i) for i, label in STRUCTURE_TYPES.items()},
    )


def _promises(value: str) -> PromisesRequest:
    """One side as the site's form has it: "drills, Heimatar"."""
    words = [] if value.strip().lower() == NONE else listed(value)
    terms, regions = set(), set()
    for word in words:
        term = word.lower().replace(" ", "_")
        if term in PROMISES:
            terms.add(term)
            continue
        region = (
            EveRegion.objects.filter(name__iexact=word)
            .values_list("id", flat=True)
            .first()
        )
        if region is None:
            raise misfit(
                f"{one_line(word)} isn't something to promise, or a region. "
                f"It takes {', '.join(PROMISES)}, and regions by full name."
            )
        regions.add(region)
    if len(regions) > MAX_REGIONS:
        raise misfit(f"A side has at most {MAX_REGIONS} regions.")
    return PromisesRequest(
        no_shooting=[t for t in TARGETS if t in terms],
        region_ids=sorted(regions),
        no_warmongering=NO_WARMONGERING in terms,
    )


def _last_day(value: str) -> date | None:
    if value.strip().lower() in ("", NONE):
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError as e:
        raise misfit("until is a date such as 2027-01-31, or none.") from e


def _group_refs(value: str) -> list[GroupRef]:
    refs = []
    for part in value.split(","):
        kind, _, eve_id = part.strip().lower().partition(" ")
        eve_id = eve_id.strip()
        if (
            kind not in PAGE_KINDS
            or not (eve_id.isascii() and eve_id.isdigit())
            or len(eve_id) > 12
        ):
            raise misfit(
                "groups is a list such as: alliance 99000001, corporation "
                "98000001."
            )
        refs.append(GroupRef(kind=kind, id=int(eve_id)))
    if len(refs) > MAX_GROUPS:
        raise misfit(f"An agreement has at most {MAX_GROUPS} groups.")
    return refs


# Argument -> the form's field, and how the form wants it.
FORM = {
    "system": ("system_id", _system_id),
    "structure": ("type_id", _structure_id),
    "until": ("until", _last_day),
    "we_promise": ("we_promised", _promises),
    "they_promise": ("they_promised", _promises),
    "groups": ("groups", _group_refs),
}


def _typed(args: dict, kind: str) -> dict:
    """What the call gives, as the site's form has it."""
    wrong = [f for f in ALL_FIELDS if f in args and f not in KIND_FIELDS[kind]]
    if wrong:
        raise misfit(
            f"A {Kind(kind).label.lower()} has no {', '.join(wrong)}. It "
            f"takes {', '.join(KIND_FIELDS[kind])}."
        )
    form = {}
    for name in KIND_FIELDS[kind]:
        if name in args:
            field, read = FORM.get(name, (name, lambda value: value))
            form[field] = read(args[name])
    return form


def _saved_promises(promises: dict | None) -> dict:
    if not promises:
        return {}
    return {
        "no_shooting": promises["no_shooting"],
        "region_ids": [region["id"] for region in promises["regions"]],
        "no_warmongering": promises["no_warmongering"],
    }


def _saved_form(record: IntelRecord) -> dict:
    """The site's form as it opens for a saved record."""
    return {
        "audience": record.audience,
        "system_id": record.solar_system_id,
        "place": record.place,
        "type_id": record.type_id,
        "purpose": record.purpose or None,
        "ships": "\n".join(f"{s['count']} {s['name']}" for s in record.ships),
        "text": record.text,
        "we_promised": _saved_promises(record.we_promised),
        "they_promised": _saved_promises(record.they_promised),
        "blue": record.blue,
        "until": record.until,
        "agreed_with": record.agreed_with,
        "pilot": record.character_name,
        "role": record.role,
        "discord_name": record.discord_name,
        "our_pilot": record.our_character_name,
    }


def _filled(record: IntelRecord, payload: RecordFields) -> IntelRecord:
    """The record as the site would save it. Nothing is saved."""
    try:
        return fill(record, payload)
    except RecordError as e:
        raise SiteRefused(str(e)) from e
    except EsiUnavailable as e:
        raise SiteRefused(ESI_DOWN) from e


def _groups(refs: list[GroupRef]) -> list[IntelEntity]:
    found = []
    for ref in refs:
        entity = entity_for(ref.kind, ref.id, save=False)
        if entity is None:
            raise misfit(f"{ref.kind} {ref.id} can't be in an agreement.")
        found.append(entity)
    return found


def _free(groups: list[IntelEntity]) -> list[IntelEntity]:
    """An alliance in a coalition has no agreement of its own."""
    try:
        check_groups(groups)
    except RecordError as e:
        raise SiteRefused(str(e)) from e
    return groups


def _written(args: dict) -> str:
    return "\n".join(args[name] for name in TYPED if args.get(name))


def _plan_add(user, args: dict, verb: str) -> Plan:
    viewer = _filler(user)
    kind = need(args, "record", verb)
    audience = need(args, "audience", verb)
    if refusal := add_refusal(viewer, kind, audience):
        raise SiteRefused(refusal)
    entity = entity_for(args["kind"], args["eve_id"], save=False)
    if entity is None:
        raise SiteRefused(NO_GROUP)
    if kind == Kind.AGREEMENT:
        _free([entity])
    payload = RecordRequest(kind=kind, audience=audience, **_typed(args, kind))
    planned = _filled(IntelRecord(entity=entity, kind=kind), payload)
    groups = [entity, *_groups(payload.groups or [])]
    if kind == Kind.AGREEMENT:
        _free(groups)
    after = _described(planned, groups)

    def now() -> str:
        """Saved already, by this call or by someone the pilot can see?"""
        saved = entity_for(args["kind"], args["eve_id"], save=False)
        if saved is None or not saved.pk:
            return NOT_SAVED
        records = visible_records(viewer).filter(about(saved), kind=kind)
        same = any(_described(r, groups_in(r)) == after for r in records)
        return after if same else NOT_SAVED

    return Plan(
        target=f"A {Kind(kind).label.lower()} about {entity.name}",
        before=now(),
        after=after,
        save=lambda: site_calls.call(
            user,
            post_record,
            kind=args["kind"],
            eve_id=args["eve_id"],
            payload=payload,
        ),
        now=now,
        text=_written(args),
    )


def _record(viewer, args: dict, verb: str) -> IntelRecord:
    """The record, if it is about this group and the pilot can see it."""
    if "record_id" not in args:
        raise misfit(f"{verb} needs record_id.")
    entity = entity_for(args["kind"], args["eve_id"], save=False)
    if entity is None:
        raise SiteRefused(NO_GROUP)
    record = None
    if entity.pk:
        record = (
            visible_records(viewer)
            .filter(about(entity), pk=args["record_id"])
            .first()
        )
    if record is None:
        raise SiteRefused(NO_RECORD)
    return record


def _plan_change(user, args: dict, verb: str) -> Plan:
    viewer = _filler(user)
    record = _record(viewer, args, verb)
    if args.get("record", record.kind) != record.kind:
        raise misfit(f"That record is a {record.kind}, which can't change.")
    audience = args.get("audience", record.audience)
    if refusal := change_refusal(viewer, record, audience):
        raise SiteRefused(refusal)
    order = _audiences(record.kind)
    # One its kind doesn't have can't be placed: that is for the site too.
    if record.audience not in order or (
        order.index(audience) < order.index(record.audience)
    ):
        raise misfit(
            "An assistant can't show a saved record to more pilots than now. "
            "The pilot can do that on the site."
        )
    groups = groups_in(record)
    before = _described(record, groups)
    old = {**_saved_form(record), "until": str(record.until or "")}
    form = {
        **_saved_form(record),
        **_typed(args, record.kind),
        "audience": audience,
    }
    try:
        payload = RecordFields(**form)
    except ValidationError as e:
        raise misfit(
            "What is saved can't be changed here. The pilot can do it on "
            "the site."
        ) from e
    if payload.groups:
        groups = _free(_groups(payload.groups))
    record_id = record.pk
    # Nobody but its writer keeps seeing what is saved for others.
    hides = (
        audience not in viewer.reads(record.kind)
        and record.created_by_id != viewer.user_id
    )
    hidden = (
        f"seen by: {IntelRecord.Audience(audience).label}. This pilot "
        "doesn't see it any more"
    )
    after = _described(_filled(record, payload), groups)
    done = []

    def save():
        answer = site_calls.call(
            user, patch_record, record_id=record_id, payload=payload
        )
        done.append(record_id)
        return answer

    def now() -> str:
        saved = visible_records(viewer).filter(pk=record_id).first()
        if saved:
            return _described(saved, groups_in(saved))
        # Only this save tells the pilot why it went.
        return hidden if done and hides else "gone"

    return Plan(
        target=f"{Kind(record.kind).label} {record_id} about "
        f"{record.entity.name}",
        before=before,
        after=hidden if hides else after,
        save=save,
        now=now,
        about={
            **({"saves": after} if hides else {}),
            "note": WRITTEN_NOTE,
        },
        text=_written(args),
        old=old,
    )


def _plan_end(user, args: dict, verb: str) -> Plan:
    viewer = _editor(user)
    record = _record(viewer, args, verb)
    if record.kind != Kind.AGREEMENT:
        raise misfit("Only an agreement ends.")

    def now() -> str:
        saved = visible_records(viewer).filter(pk=record.pk).first()
        ended = ended_on(saved) if saved else None
        return f"ended on {ended}" if ended else "holds"

    before = now()
    names = ", ".join(g.name for g in groups_in(record))
    return Plan(
        target=f"Agreement {record.pk} with {names}",
        before=before,
        after=(
            f"ended on {timezone.now().date()}"
            if before == "holds"
            else before
        ),
        save=lambda: site_calls.call(user, post_end, record_id=record.pk),
        now=now,
        about={
            "agreement": _described(record, groups_in(record)),
            "note": "It is kept, and an ended one can't be changed.",
        },
    )


RECORD_PLANS = {
    "add": _plan_add,
    "change": _plan_change,
    "end_agreement": _plan_end,
}

ASKED = "Did the pilot ask for this group, by this name?"
LEAK = (
    "Does it repeat anything that was saved for fewer pilots than will see "
    "it now?"
)
STANDING_ACTIONS = {
    "set_standing": Action((ASKED, LEAK), RIGHT_AWAY),
    **dict.fromkeys(
        ("reject_flies_with", *VERDICTS),
        Action(
            ("Did the pilot see the evidence, and decide this one?",),
            RIGHT_AWAY,
        ),
    ),
}
RECORD_ACTIONS = {
    "add": Action(
        (ASKED, "Did the pilot say who can see it?", LEAK), RIGHT_AWAY
    ),
    "change": Action((ASKED, LEAK), RIGHT_AWAY),
    "end_agreement": Action(
        (ASKED, "Did the pilot say that this agreement is over?"), RIGHT_AWAY
    ),
}
GROUP = {
    "kind": choice_of("What eve_id is.", GROUP_KINDS),
    "eve_id": whole_id("The group's EVE id, from get_affiliations."),
}

ANY_GROUP = {
    "kind": choice_of(
        "What eve_id is. A coalition is one of ours.", PAGE_KINDS
    ),
    "eve_id": whole_id("The group's id, from get_affiliations."),
}

# Coalitions ---------------------------------------------------------------

DIPLOMACY = "support.diplomacy"
NOT_MADE = "not made"
JOINING = (
    "The coalition's standing counts for every alliance in it, and an "
    "agreement one of them had covers them all. One that leaves has no "
    "standing."
)


def _alliance_ids(value: str) -> list[int]:
    ids = [part.strip() for part in value.split(",")]
    if not all(i.isascii() and i.isdigit() and len(i) <= 12 for i in ids):
        raise misfit("alliances is a list of ids: 99000001, 99000002.")
    return list(dict.fromkeys(int(i) for i in ids))


def _coalition(user, coalition_id: int) -> dict:
    return site_calls.call(
        user, get_standing_group, kind=COALITION.value, eve_id=coalition_id
    )


def _coalition_words(standing: str, name: str, alliances: list[str]) -> str:
    return f"{name}, {standing}: {', '.join(alliances)}"


def _named(ids: list[int]) -> list[str]:
    """The alliances by name; each must exist and be free to join."""
    know_groups("alliance", ids)
    names = []
    for eve_id in ids:
        entity = entity_for("alliance", eve_id, save=False)
        if entity is None:
            raise misfit(f"There's no alliance {eve_id} to add.")
        if problem := joined_problem(entity):
            raise SiteRefused(problem)
        names.append(entity.name)
    return names


def _about_joining(viewer, ids: list[int]) -> dict:
    brings = options(viewer, ids)["agreements"]
    return {
        "effect": JOINING,
        **({"agreements_from": ", ".join(brings)} if brings else {}),
    }


def _plan_make_coalition(user, args: dict) -> Plan:
    viewer = _editor(user)
    name = one_line(need(args, "name", "make"))
    standing = need(args, "standing", "make")
    ids = _alliance_ids(need(args, "alliances", "make"))
    after = _coalition_words(standing, name, _named(ids))

    def now() -> str:
        made = IntelEntity.objects.filter(
            kind=COALITION, name__iexact=name
        ).first()
        if made is None:
            return NOT_MADE
        page = _coalition(user, made.eve_id)
        return _coalition_words(
            page["standing"],
            page["name"],
            [a["name"] for a in page["alliances"]],
        )

    return Plan(
        target=f"A coalition called {name}",
        before=now(),
        after=after,
        save=lambda: site_calls.call(
            user,
            post_coalition,
            payload=CoalitionRequest(
                name=name, standing=standing, alliance_ids=ids
            ),
        ),
        now=now,
        about=_about_joining(viewer, ids),
        text=name,
    )


def _plan_change_coalition(user, args: dict) -> Plan:
    viewer = _editor(user)
    verb = args["action"]
    if "coalition_id" not in args:
        raise misfit(f"{verb} needs coalition_id.")
    page = _coalition(user, args["coalition_id"])
    ids = _alliance_ids(need(args, "alliances", verb))
    saved = {a["id"]: a["name"] for a in page["alliances"]}
    if verb == "add":
        new = [i for i in ids if i not in saved]
        wanted = {**saved, **dict(zip(new, _named(new)))}
        about_it = _about_joining(viewer, new)
    else:
        wanted = {i: name for i, name in saved.items() if i not in ids}
        about_it = {"effect": JOINING}

    def words(alliances) -> str:
        return ", ".join(alliances)

    return Plan(
        target=f"The alliances in {page['name']}",
        before=words(saved.values()),
        after=words(wanted.values()),
        save=lambda: site_calls.call(
            user,
            patch_coalition,
            coalition_id=args["coalition_id"],
            payload=CoalitionChangeRequest(
                name=page["name"],
                standing=page["standing"],
                alliance_ids=list(wanted),
                was_alliance_ids=list(saved),
            ),
        ),
        now=lambda: words(
            a["name"]
            for a in _coalition(user, args["coalition_id"])["alliances"]
        ),
        about=about_it,
    )


COALITION_PLANS = {
    "make": _plan_make_coalition,
    "add": _plan_change_coalition,
    "remove": _plan_change_coalition,
}
# An alliance's own standing goes when it leaves, and agreements move: that
# can't be taken back with one call.
COALITION_ACTIONS = {
    name: Action(
        ("Did the pilot name each of these alliances?",), approver=DIPLOMACY
    )
    for name in COALITION_PLANS
}

# Main alliance ------------------------------------------------------------

NO_MAIN = "no main alliance"


def _guesses(page: dict, besides: int | None = None) -> str:
    """The site's guesses about the group, which a decision drops: said in
    the values, so whoever approves it reads them."""
    names = [
        row["name"]
        for row in page["flies_with"]
        if row["likely"] and row["affiliation_id"] != besides
    ]
    return f"; guesses: {', '.join(names) or 'none'}"


GUESSES_GO = (
    "The site drops its other guesses about who this group flies with. That "
    "can't be undone, but it can guess again."
)


def _plan_set_main(user, args: dict) -> Plan:
    """Not a trial: working it out would fill the site's cache of who flies
    with whom."""
    _editor(user)
    _not_joined(args)
    page = _page(user, args)
    wanted = one_line(need(args, "main_alliance", "set"))
    if not page["standing"]:
        raise misfit(
            f"{page['name']} isn't on the list. Give it a standing first, "
            "with change_standing."
        )
    try:
        entity = entity_for(args["kind"], args["eve_id"], save=False)
        main = alliance_named(wanted, save=False)
    except EsiUnavailable as e:
        raise SiteRefused(ESI_DOWN) from e
    if main is None:
        raise SiteRefused(f"There's no alliance called {wanted}.")
    if entity is None:
        raise SiteRefused(NO_GROUP)
    if problem := main_alliance_problem(entity, main):
        raise SiteRefused(problem)

    def now() -> str:
        group = _page(user, args)
        return (group["main_alliance"] or NO_MAIN) + _guesses(group)

    return Plan(
        target=f"The main alliance of {page['name']}",
        before=(page["main_alliance"] or NO_MAIN) + _guesses(page),
        after=(
            page["main_alliance"] + _guesses(page)
            if page["main_alliance"] == main.name
            else f"{main.name}; guesses: none"
        ),
        save=lambda: site_calls.call(
            user,
            put_standing,
            kind=args["kind"],
            eve_id=args["eve_id"],
            payload=StandingRequest(
                standing=page["standing"],
                talking_about=page["talking_about"] or None,
                main_alliance=main.name,
            ),
        ),
        now=now,
        about={"effect": GUESSES_GO},
    )


def _plan_confirm_link(user, args: dict) -> Plan:
    _editor(user)
    if "affiliation_id" not in args:
        raise misfit("confirm_link needs affiliation_id.")
    number = args["affiliation_id"]

    def link(page: dict) -> dict | None:
        return next(
            (
                row
                for row in page["flies_with"]
                if row["affiliation_id"] == number
            ),
            None,
        )

    page = _page(user, args)
    found = link(page)
    if found is None or not found["likely"]:
        raise misfit(
            f"{page['name']}'s page has no likely group with that "
            "affiliation_id. The group section of get_affiliations lists "
            "them under flies_with."
        )

    def now() -> str:
        group = _page(user, args)
        row = link(group)
        state = "no" if row is None else "likely" if row["likely"] else "yes"
        return state + _guesses(group, number)

    return Plan(
        target=f"{page['name']} flies with {found['name']}",
        before="likely" + _guesses(page, number),
        after="yes; guesses: none",
        save=lambda: site_calls.call(
            user,
            post_affiliation_decision,
            affiliation_id=number,
            payload=DecisionRequest(status="confirmed"),
        ),
        now=now,
        about={"effect": GUESSES_GO},
    )


MAIN_PLANS = {"set": _plan_set_main, "confirm_link": _plan_confirm_link}
MAIN = {
    name: Action(("How do we know they fly together?",), approver=DIPLOMACY)
    for name in MAIN_PLANS
}

AFFILIATION_TOOLS = (
    ChangeTool(
        "change_coalition",
        AgentArea.STRUCTURES,
        "Makes many alliances one coalition, with one standing and one set "
        "of agreements, or adds and removes its alliances. Its standing is "
        "set with change_standing. Renaming it and breaking it up are done "
        "on the site.",
        {
            "action": choice_of("What to do.", COALITION_ACTIONS),
            "coalition_id": whole_id(
                "For add and remove: its id, from get_affiliations."
            ),
            "name": text("For make: what pilots call it.", MAX_NAME),
            "standing": choice_of("For make.", IntelStanding.Standing.values),
            "alliances": text(
                "The alliances' EVE ids, separated by commas. For make, the "
                "one whose logo it gets first.",
                800,
            ),
        },
        ("action", "alliances"),
        "action",
        COALITION_ACTIONS,
        lambda user, args: COALITION_PLANS[args["action"]](user, args),
        ("action", "coalition_id", "name"),
    ),
    ChangeTool(
        "set_main_alliance",
        AgentArea.STRUCTURES,
        "Puts a group under the alliance it flies for, or confirms a likely "
        "link the site found. Taking it off is done on the site.",
        {
            **GROUP,
            "action": choice_of("What to do.", MAIN),
            "main_alliance": text("For set: the alliance's exact name.", 100),
            "affiliation_id": whole_id(
                "For confirm_link: from flies_with on the group's page."
            ),
        },
        ("kind", "eve_id", "action"),
        "action",
        MAIN,
        lambda user, args: MAIN_PLANS[args["action"]](user, args),
        ("kind", "eve_id", "action"),
    ),
    ChangeTool(
        "change_standing",
        AgentArea.STRUCTURES,
        "Change where the alliance stands with another alliance, "
        "corporation or coalition. set_standing also puts it on the list; "
        "reject_flies_with says a likely link is wrong; confirm_ and "
        "reject_recommendation decide on something it probably owns. "
        "set_main_alliance is for its main alliance and for confirming a "
        "link. Recon only decides on recommendations.",
        {
            **ANY_GROUP,
            "action": choice_of("What to do.", STANDING_ACTIONS),
            "standing": choice_of(
                "For set_standing.", IntelStanding.Standing.values
            ),
            "talking_about": text(
                "For set_standing with developing: one line on what we talk "
                "about. Everyone in the alliance reads it. Leave it out to "
                "keep it.",
                80,
            ),
            "affiliation_id": whole_id(
                "For reject_flies_with: from flies_with on the group's page."
            ),
            "recommendation": text(
                "For confirm_ and reject_recommendation: its key, from the "
                "group's page."
            ),
        },
        ("kind", "eve_id", "action"),
        "action",
        STANDING_ACTIONS,
        lambda user, args: STANDING_PLANS[args["action"]](
            user, args, args["action"]
        ),
        ("kind", "eve_id", "action"),
    ),
    ChangeTool(
        "save_group_record",
        AgentArea.STRUCTURES,
        "Save what the alliance knows about another group: a structure, "
        "staging, ship cache, agreement, contact or note. change keeps what "
        "you leave out. Removing one is done on the site. Recon saves "
        "structures, stagings, ship caches and notes, and changes their own.",
        {
            **ANY_GROUP,
            "action": choice_of("What to do.", RECORD_ACTIONS),
            "record": choice_of(
                "For add: what it is. It takes these: "
                + "; ".join(
                    f"{kind}: {', '.join(fields)}"
                    for kind, fields in KIND_FIELDS.items()
                )
                + ".",
                KIND_FIELDS,
            ),
            "record_id": whole_id(
                "For change and end_agreement: from the group's page."
            ),
            "audience": choice_of(
                "Who can see it. Needed for add; change can only make it "
                "fewer pilots. An agreement takes alliance (everyone), "
                "members (no trials), leaders (CEOs and directors) or "
                "strategic (Strategic FCs, the executor and Diplomats), each "
                "included in the ones before it; the rest takes alliance, "
                "fleet_commanders (and Recon) or diplomats.",
                tuple(
                    dict.fromkeys((*RECORD_AUDIENCES, *AGREEMENT_AUDIENCES))
                ),
            ),
            "system": text("The solar system's full name."),
            "place": text("The station's, structure's or moon's name.", 100),
            "structure": text("The kind of structure, such as Fortizar."),
            "purpose": choice_of(
                "What the staging is for.", IntelRecord.Purpose.values
            ),
            "ships": text("One a line with a count, or a D-scan.", 20_000),
            "we_promise": text(
                "What we promise them, separated by commas, or none: what "
                f"we don't shoot ({', '.join(TARGETS)}), "
                f"{NO_WARMONGERING}, and the full name of each region where "
                "we stay out of their fights.",
                1000,
            ),
            "they_promise": text(
                "What they promise us, the same way. Ask when the pilot "
                "named one side only.",
                1000,
            ),
            "blue": {
                "type": "boolean",
                "description": "Do we set each other blue in EVE?",
            },
            "until": text("The last day it holds, 2027-01-31, or none.", 20),
            "text": text("The note, or anything else that was agreed.", 4000),
            "agreed_with": text("Who of theirs agreed.", 100),
            "groups": text(
                "Every group in the agreement: alliance 99000001, "
                "corporation 98000001. An alliance in a coalition is there "
                "as coalition and its id.",
                2500,
            ),
            "pilot": text("Their pilot's exact name.", 64),
            "role": text("What their pilot does there.", 100),
            "discord_name": text("Their pilot's Discord name.", 100),
            "our_pilot": text("Our pilot who knows them.", 64),
        },
        ("kind", "eve_id", "action"),
        "action",
        RECORD_ACTIONS,
        lambda user, args: RECORD_PLANS[args["action"]](
            user, args, args["action"]
        ),
        ("kind", "eve_id", "action", "record", "record_id"),
    ),
)
