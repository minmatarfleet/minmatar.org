"""A tribe group's own settings, for assistants (#3850, step 4): what it
asks for, its page, its events and its rules.

Each saves with the website's own endpoint, for whoever may do it there.
What needs approval waits on the approval page (one_offs.py).
"""

from __future__ import annotations

from datetime import timezone as dt_timezone

from django.utils.dateparse import parse_datetime

from eveonline.helpers.universe import resolve_types_by_name
from groups.models import AffiliationType
from manage_hub.assistant_actions import SUPERUSERS
from manage_hub.assistant_requests import THE_PILOT
from tribes.endpoints.configuration.patch_group_about import patch_group_about
from tribes.endpoints.configuration.patch_group_rules import patch_group_rules
from tribes.endpoints.configuration.schemas import (
    GroupAboutPatch,
    GroupRulesPatch,
)
from tribes.endpoints.events.patch_event import patch_event
from tribes.endpoints.events.post_event_cancel import post_event_cancel
from tribes.endpoints.events.post_group_event import post_group_event
from tribes.endpoints.events.schemas import TribeEventCreate, TribeEventPatch
from tribes.endpoints.events.validation import apply_event_fields
from tribes.endpoints.publishing.get_group_corporation_follows import (
    get_group_corporation_follows,
)
from tribes.endpoints.publishing.post_group_corporation_follow_decision import (
    post_group_corporation_follow_decision,
)
from tribes.endpoints.publishing.schemas import (
    CorporationFollowDecision,
    CorporationFollowDecisionRequest,
)
from tribes.endpoints.requirements.get_group_requirements import (
    get_group_requirements,
)
from tribes.endpoints.requirements.post_group_requirement import (
    post_group_requirement,
)
from tribes.endpoints.requirements.put_group_requirement import (
    put_group_requirement,
)
from tribes.endpoints.requirements.schemas import (
    RequirementIn,
    RequirementShipIn,
    RequirementSkillIn,
)
from tribes.helpers import config
from tribes.helpers.discord_channels import channels_of_kind
from tribes.helpers.publishing import KIND_EVENT, can_publish
from tribes.helpers.requirement_edit import (
    SHIP_CATEGORY_ID,
    SKILL_CATEGORY_ID,
)
from tribes.models import TribeEvent, TribeGroup

from . import site_calls
from .arguments import choice_of, misfit, need, text, told_apart, whole_id
from .models import AgentArea
from .rules import RIGHT_AWAY, Action, ChangeTool, Plan, one_match
from .site_calls import WRITTEN
from .tribe_member_tools import GROUP_ID, led_group, names_in, where

NONE = "none"


# change_group_requirement ------------------------------------------------

REQUIREMENT = {
    "add": Action(
        (
            "Did the chief name these skills and ships?",
            "Is it a new way in? A pilot needs to meet only one of the "
            "group's requirements.",
        ),
        RIGHT_AWAY,
    ),
    "edit": Action(
        ("Did the chief name this requirement and what it should ask for?",),
        RIGHT_AWAY,
    ),
}


def _types(names: list[str], category: int, kind: str) -> list:
    """The ship or skill each name is."""
    found = resolve_types_by_name(names, case_insensitive=True, published=True)
    wrong = [
        name
        for name, eve_type in found.items()
        if eve_type is None
        or getattr(eve_type.eve_group, "eve_category_id", None) != category
    ]
    if wrong:
        raise misfit(f"Not the full name of a {kind}: {', '.join(wrong)}.")
    return [found[name] for name in names]


def _skills(value: str) -> list[dict]:
    levels = {}
    for part in names_in(value):
        name, _, level = part.rpartition(" ")
        if not name or level not in ("1", "2", "3", "4", "5"):
            raise misfit(
                f"“{part[:80]}” isn't a skill and its level, such as "
                "Interceptors 5."
            )
        levels[name] = int(level)
    skills = _types(list(levels), SKILL_CATEGORY_ID, "skill")
    return [
        {
            "skill_type_id": skill.pk,
            "skill_name": skill.name,
            "minimum_level": level,
        }
        for skill, level in zip(skills, levels.values())
    ]


def _ships(value: str, location_id: int | None, saved: list) -> list[dict]:
    """The ships named. One the requirement has already keeps where it must
    be, unless a location is given."""
    places = {ship["type_id"]: ship["location_ids"] for ship in saved}
    return [
        {
            "type_id": ship.pk,
            "type_name": ship.name,
            "location_ids": (
                [location_id] if location_id else places.get(ship.pk, [])
            ),
        }
        for ship in _types(names_in(value), SHIP_CATEGORY_ID, "ship")
    ]


def _asks_for(skills: list, ships: list, locations: dict) -> str:
    parts = sorted(f"{s['skill_name']} {s['minimum_level']}" for s in skills)
    owned = []
    for ship in ships:
        at = [locations.get(i, str(i)) for i in ship["location_ids"]]
        owned.append(
            ship["type_name"] + (f" at {' or '.join(at)}" if at else "")
        )
    if owned:
        parts.append(f"owning {' or '.join(sorted(owned))}")
    return ", and ".join(parts) or "nothing"


def _plan_requirement(user, args: dict) -> Plan:
    group = led_group(user, args)
    pk = args.get("requirement_id") if args["action"] == "edit" else None

    def saved():
        return site_calls.call(user, get_group_requirements, group_id=group.pk)

    listed = saved()
    locations = {
        row["location_id"]: row["name"] for row in listed["locations"]
    }
    skills, ships, before, old = [], [], "no such requirement", {}

    known = {row["id"] for row in listed["requirements"]} - {pk}

    def words(page) -> str:
        """The requirement edited, or the one added since."""
        row = next(
            (r for r in page["requirements"] if r["id"] not in known), None
        )
        if row is None:
            return "no such requirement"
        return _asks_for(
            row["qualifying_skills"], row["asset_types"], locations
        )

    if args["action"] == "edit":
        row = next((r for r in listed["requirements"] if r["id"] == pk), None)
        if row is None:
            ids = ", ".join(str(r["id"]) for r in listed["requirements"])
            raise misfit(
                f"edit needs the requirement_id of one of {where(group)}'s: "
                f"{ids or 'it has none'}."
            )
        skills, ships = row["qualifying_skills"], row["asset_types"]
        before, old = words(listed), {"skills": skills, "ships": ships}
    location_id = None
    if args.get("location"):
        location_id = one_match(
            "staging location",
            args["location"],
            {
                str(row["location_id"]): (row["name"], row["location_id"])
                for row in listed["locations"]
                if row["active"]
            },
        )
        if not args.get("ships"):
            raise misfit("location goes with ships: name the ships too.")
    if args.get("skills"):
        clear = args["skills"].strip().casefold() == NONE
        skills = [] if clear else _skills(args["skills"])
    if args.get("ships"):
        clear = args["ships"].strip().casefold() == NONE
        ships = [] if clear else _ships(args["ships"], location_id, ships)
    if not skills and not ships:
        raise misfit("A requirement needs at least one skill or ship.")
    payload = RequirementIn(
        qualifying_skills=[
            RequirementSkillIn(
                skill_type_id=s["skill_type_id"],
                minimum_level=s["minimum_level"],
            )
            for s in skills
        ],
        asset_types=[
            RequirementShipIn(
                type_id=s["type_id"], location_ids=s["location_ids"]
            )
            for s in ships
        ],
    )
    after = _asks_for(skills, ships, locations)

    def save():
        if pk is None:
            return site_calls.call(
                user,
                post_group_requirement,
                group_id=group.pk,
                payload=payload,
            )
        return site_calls.call(
            user,
            put_group_requirement,
            group_id=group.pk,
            requirement_id=pk,
            payload=payload,
        )

    return Plan(
        target=(
            f"Requirement {pk} of {where(group)}"
            if pk
            else f"A new requirement of {where(group)}"
        ),
        before=before,
        after=after,
        save=save,
        now=lambda: words(saved()),
        old=old,
    )


# change_group_page -------------------------------------------------------

PAGE = {
    "description": Action(
        ("Did the chief agree to these exact words?",), RIGHT_AWAY
    ),
    "about": Action(
        (
            "Did the chief agree to these exact words?",
            "Is anything of the old text lost that should stay?",
        ),
        RIGHT_AWAY,
    ),
    "allow_corporation": Action(
        (
            "Did the chief name this corporation?",
            "Does the chief know its Discord gets the group's fleet posts?",
        ),
        RIGHT_AWAY,
    ),
    "stop_corporation": Action(
        ("Did the chief name this corporation?",), RIGHT_AWAY
    ),
}
_PAGE_FIELDS = {"description": "description", "about": "content"}


def _plan_page(user, args: dict) -> Plan:
    group, verb = led_group(user, args), args["action"]
    if verb not in _PAGE_FIELDS:
        return _plan_follow(user, args, group, verb)
    field = _PAGE_FIELDS[verb]
    if "text" not in args:
        raise misfit(f"{verb} needs text.")
    new = args["text"].strip()
    longest = config.DESCRIPTION_MAX if verb == "description" else None
    if longest and len(new) > longest:
        raise misfit(f"Keep the description under {longest} characters.")
    old = getattr(group, field)

    def now() -> str:
        return told_apart(
            TribeGroup.objects.values_list(field, flat=True).get(pk=group.pk)
        )

    return Plan(
        target=f"The {'description' if longest else 'About text'} of "
        f"{where(group)}",
        before=told_apart(old),
        after=told_apart(new),
        save=lambda: site_calls.call(
            user,
            patch_group_about,
            group_id=group.pk,
            payload=GroupAboutPatch(**{field: new}),
        ),
        now=now,
        about={"text_now": {WRITTEN: old}, "new_text": new},
        text=new,
        old={field: old},
    )


def _plan_follow(user, args: dict, group: TribeGroup, verb: str) -> Plan:
    def follows():
        return site_calls.call(
            user, get_group_corporation_follows, group_id=group.pk
        )

    follow = one_match(
        "corporation",
        need(args, "corporation", verb),
        {
            str(row["corporation_id"]): (row["corporation_name"], row)
            for row in follows()
        },
    )
    decision = (
        CorporationFollowDecision.APPROVE
        if verb == "allow_corporation"
        else CorporationFollowDecision.REVOKE
    )
    after = "approved" if verb == "allow_corporation" else "revoked"

    def now() -> str:
        return next(
            (
                row["status"]
                for row in follows()
                if row["follow_id"] == follow["follow_id"]
            ),
            "gone",
        )

    return Plan(
        target=f"{follow['corporation_name']} getting the fleet posts of "
        f"{where(group)}",
        before=follow["status"],
        after=after,
        save=lambda: site_calls.call(
            user,
            post_group_corporation_follow_decision,
            group_id=group.pk,
            follow_id=follow["follow_id"],
            payload=CorporationFollowDecisionRequest(decision=decision),
        ),
        now=now,
    )


# change_group_event ------------------------------------------------------

EVENT = {
    "create": Action(
        (
            "Did the chief agree to the title, the words, the time and the "
            "place?",
            "Is the time in EVE time (UTC)?",
            "Did the chief want it announced on Discord?",
        ),
        approver=THE_PILOT,
    ),
    "edit": Action(
        (
            "Did the chief name this event and each change?",
            "Is the time in EVE time (UTC)?",
        ),
        approver=THE_PILOT,
    ),
    "cancel": Action(
        ("Did the chief say to cancel this event?",), approver=THE_PILOT
    ),
}
_REPEATS = dict(TribeEvent.RECURRENCE_CHOICES)


def _when(name: str, value: str):
    try:
        moment = parse_datetime(value.strip())
    except ValueError:
        moment = None
    if moment is None:
        raise misfit(f"{name} must look like 2027-01-20T19:00 (EVE time).")
    if moment.tzinfo is None:
        return moment.replace(tzinfo=dt_timezone.utc)
    return moment.astimezone(dt_timezone.utc)


def _voice_channel(wanted: str) -> int:
    """The one voice channel with exactly this name or id. A miss doesn't
    list the others: chiefs learn no channel names here."""
    name = wanted.strip().removeprefix("#").casefold()
    found = [
        int(channel["id"])
        for channel in channels_of_kind("voice")
        if name in (str(channel["id"]), channel["name"].casefold())
    ]
    if len(found) != 1:
        raise misfit(
            "voice_channel must be the exact name or the id of one of our "
            f"voice channels. {len(found) or 'None'} match."
        )
    return found[0]


def _event_values(args: dict) -> dict:
    """The event's fields this call sets."""
    values = {
        name: args[name].strip()
        for name in ("title", "description", "recurrence")
        if name in args
    }
    for name in ("starts_at", "ends_at"):
        if name in args:
            values[name] = _when(name, args[name])
    if args.get("voice_channel") and args.get("location"):
        raise misfit("Give voice_channel or location, not both.")
    if args.get("voice_channel"):
        values["where_kind"] = TribeEvent.WHERE_VOICE
        values["voice_channel_id"] = _voice_channel(args["voice_channel"])
    elif args.get("location"):
        values["where_kind"] = TribeEvent.WHERE_PLACE
        values["location"] = args["location"].strip()
    if "members_only" in args:
        values["members_only"] = args["members_only"]
    return values


def _event_words(event: TribeEvent, said: bool) -> str:
    """An event in words: with its text for the person who approves, or
    (`said`) only told apart."""
    if event.status != TribeEvent.STATUS_SCHEDULED:
        return event.status
    ends = f" to {event.ends_at:%Y-%m-%d %H:%M}" if event.ends_at else ""
    title = told_apart(event.title) if said else event.title
    body = told_apart(event.description) if said else event.description
    return ". ".join(
        part
        for part in (
            f"Title: {title}",
            f"{event.starts_at:%Y-%m-%d %H:%M}{ends} EVE time",
            _REPEATS[event.recurrence],
            (
                f"In voice, {event.voice_channel_name or 'a voice channel'}"
                if event.where_kind == TribeEvent.WHERE_VOICE
                else f"At {told_apart(event.location) if said else event.location}"
            ),
            "Members only" if event.members_only else "Open to everyone",
            f"Description: {body or 'none'}",
        )
    )


def _checked(event: TribeEvent, values: dict) -> TribeEvent:
    error = apply_event_fields(event, values)
    if error:
        raise misfit(error)
    return event


def _plan_event(user, args: dict) -> Plan:
    group, verb = led_group(user, args), args["action"]
    if not can_publish(user, group, KIND_EVENT):
        raise misfit(f"Events are switched off for {where(group)}.")
    if verb == "create":
        return _plan_new_event(user, args, group)

    def saved() -> TribeEvent | None:
        return TribeEvent.objects.filter(
            pk=args.get("event_id"), tribe_group=group
        ).first()

    event = saved()
    if event is None:
        raise misfit(
            f"{verb} needs the event_id of one of {where(group)}'s events, "
            "from get_tribe, section events."
        )
    if event.status != TribeEvent.STATUS_SCHEDULED:
        raise misfit(f"That event is {event.status}.")
    before = _event_words(event, True)
    title, starts = event.title, event.starts_at
    if verb == "cancel":
        after, spoken = "cancelled, on the site and on Discord", ""

        def save():
            return site_calls.call(user, post_event_cancel, event_id=event.pk)

    else:
        values = _event_values(args)
        if not values:
            raise misfit("edit needs at least one thing to change.")
        changed = _checked(event, values)
        spoken = _spoken(values)
        after = _event_words(changed, False)
        if _event_words(changed, True) == before:
            after = before

        def save():
            return site_calls.call(
                user,
                patch_event,
                event_id=event.pk,
                payload=TribeEventPatch(**values),
            )

    return Plan(
        target=f"Event {event.pk} of {where(group)} on "
        f"{starts:%Y-%m-%d %H:%M} EVE time",
        before=before,
        after=after,
        save=save,
        now=lambda: _event_words(saved(), True),
        about={"title_now": {WRITTEN: title}},
        text=spoken,
    )


def _spoken(values: dict) -> str:
    return "\n".join(
        values[name]
        for name in ("title", "description", "location")
        if values.get(name)
    )


def _plan_new_event(user, args: dict, group: TribeGroup) -> Plan:
    if args.get("event_id"):
        raise misfit("create makes a new event: leave out event_id.")
    need(args, "title", "create")
    need(args, "starts_at", "create")
    values = _event_values(args)
    if "where_kind" not in values:
        raise misfit("create needs a voice_channel or a location.")
    event = _checked(TribeEvent(tribe_group=group), values)
    announce = args.get("announce", True)
    return Plan(
        target=f"New event of {where(group)} on "
        f"{event.starts_at:%Y-%m-%d %H:%M} EVE time",
        before="no event",
        after=_event_words(event, False)
        + (
            ". Announced in the group's channel"
            if announce
            else ". Not announced"
        ),
        save=lambda: site_calls.call(
            user,
            post_group_event,
            group_id=group.pk,
            payload=TribeEventCreate(**values, announce=announce),
        ),
        now=lambda: "no event",
        text=_spoken(values),
    )


# change_group_rules ------------------------------------------------------

_RULE = Action(
    (
        "Did a person who manages tribes choose this?",
        "What does it change for the group's members and applicants?",
    ),
    approver=SUPERUSERS,
)
RULES = {
    name: _RULE
    for name in (
        "required_token_type",
        "require_off_trial",
        "allowed_affiliations",
        *config.TOGGLES,
    )
}
_ON_OFF = {"on": True, "off": False}


def _rule_words(group: TribeGroup, rule: str) -> str:
    rules = config.group_rules(group)
    if rule == "allowed_affiliations":
        ids = rules["allowed_affiliation_ids"]
        names = AffiliationType.objects.filter(pk__in=ids).values_list(
            "name", flat=True
        )
        return ", ".join(sorted(names)) or NONE
    if rule == "required_token_type":
        return rules[rule] or NONE
    return "on" if rules[rule] else "off"


def _plan_rules(user, args: dict) -> Plan:
    group = (
        TribeGroup.objects.select_related("tribe")
        .filter(pk=args["group_id"])
        .first()
    )
    if group is None or not config.can_configure(user):
        raise misfit("This pilot sets the rules of no group with that id.")
    rule, wanted = args["rule"], args["value"].strip()
    if rule == "allowed_affiliations":
        options = {
            str(row.pk): (row.name, row)
            for row in AffiliationType.objects.order_by("name")
        }
        picked = (
            []
            if wanted.casefold() == NONE
            else [
                one_match("affiliation", name, options)
                for name in names_in(wanted)
            ]
        )
        after = ", ".join(sorted({row.name for row in picked})) or NONE
        values = {"allowed_affiliation_ids": sorted({r.pk for r in picked})}
    elif rule == "required_token_type":
        after = (
            NONE
            if wanted.casefold() == NONE
            else one_match(
                "token type",
                wanted,
                {t.casefold(): (t, t) for t in config.TOKEN_TYPES},
            )
        )
        values = {rule: None if after == NONE else after}
    else:
        after = wanted.casefold()
        if after not in _ON_OFF:
            raise misfit(f"{rule} is on or off.")
        values = {rule: _ON_OFF[after]}

    def now() -> str:
        return _rule_words(TribeGroup.objects.get(pk=group.pk), rule)

    return Plan(
        target=f"{rule.replace('_', ' ').capitalize()} of {where(group)}",
        before=now(),
        after=after,
        save=lambda: site_calls.call(
            user,
            patch_group_rules,
            group_id=group.pk,
            payload=GroupRulesPatch(**values),
        ),
        now=now,
    )


GROUP_TOOLS = (
    ChangeTool(
        "change_group_requirement",
        AgentArea.TRIBES,
        "For a group's chiefs: add a requirement to join, or edit one. A "
        "pilot meets it with every skill and any one of the ships. Removing "
        "one is done on the site.",
        {
            "group_id": GROUP_ID,
            "action": choice_of("What to do.", REQUIREMENT),
            "requirement_id": whole_id(
                "For edit: the requirement, from get_tribe, section "
                "requirements."
            ),
            "skills": text(
                "Skills with levels: Interceptors 5, Gunnery 4. For edit it "
                "replaces the list, none empties it, left out keeps it.",
                2000,
            ),
            "ships": text(
                "Ships, any one of which counts: Rifter, Slasher. For edit, "
                "as with skills.",
                3000,
            ),
            "location": text(
                "The staging where every ship named must be. Left out, "
                "anywhere, or where edit's ship had to be.",
                200,
            ),
        },
        ("group_id", "action"),
        "action",
        REQUIREMENT,
        _plan_requirement,
        ("group_id", "action", "requirement_id"),
    ),
    ChangeTool(
        "change_group_page",
        AgentArea.TRIBES,
        "For a group's chiefs: the group's short description, its About "
        "text, and which corporations get its fleet posts in their Discord.",
        {
            "group_id": GROUP_ID,
            "action": choice_of("What to change.", PAGE),
            "text": text(
                "For description and about: the whole new text. About takes "
                "Markdown.",
                config.CONTENT_MAX,
            ),
            "corporation": text(
                "For allow_corporation and stop_corporation: one that asked "
                "for the posts.",
                200,
            ),
        },
        ("group_id", "action"),
        "action",
        PAGE,
        _plan_page,
        ("group_id", "action"),
    ),
    ChangeTool(
        "change_group_event",
        AgentArea.TRIBES,
        "For a group's chiefs: create, edit or cancel an event on the site "
        "and on Discord.",
        {
            "group_id": GROUP_ID,
            "action": choice_of("What to do.", EVENT),
            "event_id": whole_id(
                "For edit and cancel: from get_tribe, section events."
            ),
            "title": text("The event's title."),
            "description": text("What it is, for pilots.", 1000),
            "starts_at": text("EVE time, such as 2027-01-20T19:00.", 40),
            "ends_at": text("EVE time. Needed with a location.", 40),
            "recurrence": choice_of("How it repeats.", _REPEATS),
            "voice_channel": text(
                "The exact name or id of one of our voice channels, as the "
                "chief gave it.",
                100,
            ),
            "location": text("Where, if not in voice."),
            "members_only": {
                "type": "boolean",
                "description": "Only the group's members see it. Voice only.",
            },
            "announce": {
                "type": "boolean",
                "description": "For create: post it in the group's channel. "
                "True when left out.",
            },
        },
        ("group_id", "action"),
        "action",
        EVENT,
        _plan_event,
        ("group_id", "action", "event_id"),
    ),
    ChangeTool(
        "change_group_rules",
        AgentArea.TRIBES,
        "For people who manage tribes: one rule on who may join a group, or "
        "one of its switches.",
        {
            "group_id": GROUP_ID,
            "rule": choice_of("Which rule.", RULES),
            "value": text(
                "on or off. For allowed_affiliations, the affiliations "
                "separated by commas; for required_token_type, the token "
                "type. none empties either.",
                500,
            ),
        },
        ("group_id", "rule", "value"),
        "rule",
        RULES,
        _plan_rules,
        ("group_id", "rule"),
    ),
)
