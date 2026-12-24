"""Tools for structure timers and the structures pilots report (#3850).

Every one saves with the website's own endpoint function. A report answers
the same whether or not it matched a structure the pilot may not see, as on
the site: the preview is worked out from what they can see alone.

Correcting a timer waits for a Fleet Commanders chief.

Left to a person on the site: deleting a timer, who may see a structure,
taking a drill off a moon, and which moon a Metenox belongs to.
"""

from __future__ import annotations

from datetime import datetime
from datetime import timezone as zone

from campaigns.models import Campaign
from groups.helpers.feature_access import can_use_feature
from moons.parser import MAX_MOON_LINES
from moons.parser import _parse_eve_moon_format as moon_rows
from structures.models import EveStructureTimer
from structures.reported import (
    REPORTABLE_TYPES,
    normalise_name,
)
from structures.router import (
    CORRECT_FEATURE,
    EveStructureTimerPatch,
    EveStructureTimerRequest,
    EveStructureTimerVerificationRequest,
    create_structure_timer,
    update_structure_timer,
    verify_structure_timer,
)
from universe.access import (
    MOONS_FEATURE,
    can_mark_targets,
    can_record_condition,
)
from universe.endpoints.put_structure_condition import (
    StructureConditionRequest,
    put_structure_condition,
)
from universe.endpoints.put_structure_target import (
    StructureTargetRequest,
    put_structure_target,
)
from universe.router import (
    MoonReportRequest,
    StructureMatchRequest,
    StructureReportRequest,
    confirm_structure,
    get_structure,
    match_structures,
    report_moons,
    report_structure,
)

from . import site_calls
from .arguments import EVE_TIME, choice_of, eve_time, misfit, need
from .arguments import text, whole_id
from .models import AgentArea
from .rules import RIGHT_AWAY, Action, ChangeTool, Plan
from .site_calls import SiteRefused
from .trial import adding, tried
from .wording import WRITTEN_NOTE, marked, one_line, said, shown

# Timers -------------------------------------------------------------------

TIMER_STATES = dict(EveStructureTimer.state_choices)
TIMER_TYPES = dict(EveStructureTimer.type_choices)


def _timer_words(timer: dict) -> str:
    when = datetime.fromisoformat(timer["timer"])
    return said(
        {
            "name": timer["name"],
            "system": timer["system_name"],
            "structure": TIMER_TYPES.get(timer["type"], timer["type"]),
            "timer": TIMER_STATES.get(timer["state"], timer["state"]),
            "comes out": f"{when:{EVE_TIME}} EVE time",
            "owner": timer["corporation_name"],
            "fit": "saved with it" if timer["fitting"] else "",
        }
    )


def _campaign(slug: str) -> Campaign | None:
    """The campaign to file it under. An undisclosed one answers like one
    that doesn't exist."""
    if not slug:
        return None
    campaign = Campaign.objects.filter(slug=slug, undisclosed=False).first()
    if campaign is None:
        raise SiteRefused("No such campaign.")
    return campaign


def _plan_timer(user, args: dict) -> Plan:
    paste = args.get("paste", "")
    typed = [n for n in ("name", "system", "time") if n in args]
    if paste and typed:
        raise misfit(
            f"Send the paste or {' and '.join(typed)}, not both: the paste "
            "has them."
        )
    fields = {}
    if not paste:
        verb = "A timer without a paste"
        fields = {
            "structure_name": one_line(need(args, "name", verb)),
            "location": one_line(need(args, "system", verb)),
            "timer": eve_time(need(args, "time", verb)),
        }
    campaign = _campaign(args.get("campaign", ""))
    payload = EveStructureTimerRequest(
        selected_item_window=paste,
        corporation_name=one_line(args.get("corporation", "")),
        state=args["state"],
        type=args["structure"],
        campaign_id=campaign.pk if campaign else None,
        fitting=args.get("fitting") or None,
        **fields,
    )
    save, now, after = adding(
        # The site fills in the owner on the payload it gets.
        lambda: site_calls.call(
            user, create_structure_timer, payload=payload.model_copy()
        ),
        _timer_words,
        "not on the timer board",
    )
    return Plan(
        target=f"A {TIMER_STATES[args['state']].lower()} timer for a "
        f"{TIMER_TYPES[args['structure']]}",
        before=now(),
        after=after,
        save=save,
        now=now,
        about={
            "campaign": campaign.name if campaign else "none",
            "effect": "Everyone who sees structure timers sees it, on the "
            "site and on Discord.",
        },
        text=f"{after}\n{args.get('fitting', '')}",
    )


TIMER = dict.fromkeys(
    TIMER_STATES,
    Action(
        (
            "Where does the time come from, and is it EVE time?",
            "Which kind of timer is it, and how do you know?",
        ),
        RIGHT_AWAY,
    ),
)


# Structures pilots saw -----------------------------------------------------

TYPE_IDS = {name: type_id for type_id, name in REPORTABLE_TYPES.items()}
CONDITIONS = {
    "nothing": "",
    "reinforced": "reinforced",
    "low_power": "low_power",
    "abandoned": "abandoned",
}
CONDITION_WORDS = {saved: name for name, saved in CONDITIONS.items()}
NOT_REPORTED = "not reported"
REPORTED = "reported"


def _seen(user, args: dict, verb: str) -> dict:
    """The structure as this pilot sees it on the site."""
    if "structure_id" not in args:
        raise misfit(f"{verb} needs structure_id, from list_structures.")
    return site_calls.call(
        user, get_structure, structure_id=args["structure_id"]
    )


def _named(structure: dict) -> str:
    return (
        f"{structure['name']} ({structure['type_name']} in "
        f"{structure['system_name']})"
    )


def _structure_words(structure: dict) -> str:
    hour = structure["reinforce_hour"]
    return said(
        {
            "name": structure["name"],
            "type": structure["type_name"],
            "owner": structure["corporation_name"],
            "alliance": structure["alliance_name"],
            "reinforced at": (
                f"{hour:02d}:00 EVE time" if hour is not None else ""
            ),
            "fit": marked(structure["fitting"] or ""),
        }
    )


def _reported(args: dict, structure: dict | None) -> StructureReportRequest:
    """What the site gets. A field left out of an update stays as it is."""
    kind = args.get("type") or (structure or {}).get("type_name", "")
    if kind not in TYPE_IDS:
        raise misfit("This structure needs type: what kind it is.")
    system = structure["system_name"] if structure else args.get("system", "")
    if not one_line(system):
        raise misfit("A new structure needs system.")
    return StructureReportRequest(
        structure_id=structure["id"] if structure else None,
        system_name=one_line(system),
        type_id=TYPE_IDS[kind],
        name=one_line(args.get("name", "")),
        corporation_name=one_line(args.get("corporation", "")),
        reinforce_hour=args.get("reinforce_hour"),
        fitting=args.get("fitting", ""),
    )


def _typed(args: dict) -> str:
    return "\n".join(
        args.get(name, "") for name in ("name", "corporation", "fitting")
    )


def _plan_new(user, args: dict) -> Plan:
    payload = _reported(args, None)
    known = site_calls.call(
        user,
        match_structures,
        payload=StructureMatchRequest(
            system_name=payload.system_name,
            type_id=payload.type_id,
            name=payload.name,
        ),
    )
    wanted = normalise_name(payload.name, payload.system_name)
    for found in known["candidates"]:
        theirs = normalise_name(found["name"], found["system_name"])
        if wanted and theirs == wanted:
            raise misfit(
                f"{_named(found)} is on the site already: structure_id "
                f"{found['id']}. Report on that one."
            )
    hour = payload.reinforce_hour
    words = said(
        {
            "name": payload.name or "none given",
            "type": REPORTABLE_TYPES[payload.type_id],
            "system": payload.system_name,
            "owner": payload.corporation_name or "unknown",
            "reinforced at": (
                f"{hour:02d}:00 EVE time" if hour is not None else ""
            ),
            "fit": "saved with it" if payload.fitting.strip() else "",
        }
    )
    # The site's answer never says what it did with a report, so neither
    # does this one.
    save, now, after = adding(
        lambda: site_calls.call(
            user, report_structure, payload=payload.model_copy()
        ),
        lambda _: f"{REPORTED}: {words}",
        NOT_REPORTED,
    )
    return Plan(
        target=f"A {REPORTABLE_TYPES[payload.type_id]} in "
        f"{payload.system_name}",
        before=now(),
        after=after,
        save=save,
        now=now,
        about={
            "maybe_the_same": [
                {"structure_id": s["id"], "name": _named(s)}
                for s in known["candidates"][:20]
            ],
            "effect": "Alliance and Associate pilots see it.",
        },
        text=_typed(args),
    )


def _plan_structure(user, args: dict, verb: str) -> Plan:
    if "structure_id" not in args:
        return _plan_new(user, args)
    if "system" in args:
        raise misfit("A structure doesn't move. Leave out system.")
    structure = _seen(user, args, verb)
    payload = _reported(args, structure)

    def now() -> str:
        return _structure_words(_seen(user, args, verb))

    def save() -> None:
        site_calls.call(user, report_structure, payload=payload.model_copy())

    return Plan(
        target=_named(structure),
        before=_structure_words(structure),
        after=tried(save, now),
        save=save,
        now=now,
        about={
            "effect": "What EVE itself told the site stays: a report only "
            "fills in what it doesn't know.",
            "note": WRITTEN_NOTE,
        },
        text=_typed(args),
        old={
            name: structure[name]
            for name in (
                "name",
                "type_id",
                "corporation_name",
                "alliance_name",
                "reinforce_hour",
                "fitting",
            )
        },
    )


def _plan_still_there(user, args: dict, verb: str) -> Plan:
    def now() -> str:
        found = _seen(user, args, verb)
        when, pilot = found["last_confirmed_at"], found["last_confirmed_by"]
        if not when:
            return "never confirmed"
        by = f" by {pilot['name']}" if pilot and pilot["name"] else ""
        return f"seen on {when[:10]}{by}"

    def save() -> None:
        site_calls.call(
            user, confirm_structure, structure_id=args["structure_id"]
        )

    structure = _seen(user, args, verb)
    return Plan(
        target=_named(structure),
        before=now(),
        after=tried(save, now),
        save=save,
        now=now,
        old={
            name: structure[name]
            for name in ("last_confirmed_at", "last_confirmed_by")
        },
    )


def _plan_condition(user, args: dict, verb: str) -> Plan:
    if not can_record_condition(user):
        raise SiteRefused("You cannot record a condition")
    wanted = CONDITIONS[need(args, "condition", verb)]
    structure = _seen(user, args, verb)
    return Plan(
        target=f"The condition of {_named(structure)}",
        before=CONDITION_WORDS[structure["condition"]],
        after=CONDITION_WORDS[wanted],
        save=lambda: site_calls.call(
            user,
            put_structure_condition,
            structure_id=args["structure_id"],
            payload=StructureConditionRequest(condition=wanted),
        ),
        now=lambda: CONDITION_WORDS[_seen(user, args, verb)["condition"]],
        old={
            name: structure[name]
            for name in ("condition", "condition_by", "condition_at")
        },
    )


def _target_words(structure: dict) -> str:
    if not structure["is_target"]:
        return "not a target"
    note = one_line(structure["target_note"])
    return f"a target: {note}" if note else "a target"


def _plan_target(user, args: dict, verb: str) -> Plan:
    if not can_mark_targets(user):
        raise SiteRefused("You cannot mark targets")
    is_target = verb == "target"
    note = one_line(args.get("note", ""))
    if note and not is_target:
        raise misfit("Only a target has a note.")
    structure = _seen(user, args, verb)
    if is_target and "note" not in args:
        note = one_line(structure["target_note"])
    return Plan(
        target=_named(structure),
        before=_target_words(structure),
        after=_target_words({"is_target": is_target, "target_note": note}),
        save=lambda: site_calls.call(
            user,
            put_structure_target,
            structure_id=args["structure_id"],
            payload=StructureTargetRequest(is_target=is_target, note=note),
        ),
        now=lambda: _target_words(_seen(user, args, verb)),
        about={
            "who_sees_it": "Fleet Commanders and Recon.",
            "note": WRITTEN_NOTE,
        },
        text=note if "note" in args else "",
        old={
            name: structure[name]
            for name in (
                "is_target",
                "target_note",
                "targeted_by",
                "targeted_at",
            )
        },
    )


def _plan_moons(user, args: dict, verb: str) -> Plan:
    if not can_use_feature(user, MOONS_FEATURE):
        raise SiteRefused("You cannot report moons")
    paste = need(args, "paste", verb)
    if len(paste.splitlines()) > MAX_MOON_LINES:
        raise misfit(f"The site reads {MAX_MOON_LINES} lines at once.")
    errors: list[str] = []
    moons = {row.moon_id for row in moon_rows(paste, errors)}
    if errors:
        raise misfit(f"{len(errors)} lines can't be read: {errors[0]}")
    if not moons:
        raise misfit("The paste has no moons. Copy the survey's results.")
    made: list[int] = []

    def save() -> None:
        answer = site_calls.call(
            user, report_moons, payload=MoonReportRequest(paste=paste)
        )
        if not answer["ids_added"]:
            raise SiteRefused(
                "No moon was saved. "
                + (answer["errors"] or ["EVE didn't answer."])[0]
            )
        made[:] = [len(answer["ids_added"])]

    def words(count: int) -> str:
        return f"{REPORTED}: {count} moon{'s' if count != 1 else ''}"

    return Plan(
        target="A moon survey",
        before=NOT_REPORTED,
        after=words(len(moons)),
        save=save,
        now=lambda: words(made[0]) if made else NOT_REPORTED,
        about={
            "effect": "The site keeps each moon's scan. Only Strategic FCs "
            "and the alliance's structure managers see what is in it."
        },
    )


STRUCTURE_PLANS = {
    "structure": _plan_structure,
    "still_there": _plan_still_there,
    "condition": _plan_condition,
    "target": _plan_target,
    "not_target": _plan_target,
    "moons": _plan_moons,
}
SAW_IT = "Who saw it, and when?"
REPORT = {
    "structure": Action(
        (
            SAW_IT,
            "Is it one of maybe_the_same, or one list_structures has?",
        ),
        RIGHT_AWAY,
    ),
    "still_there": Action((SAW_IT,), RIGHT_AWAY),
    "condition": Action((SAW_IT,), RIGHT_AWAY),
    "target": Action(("Who decided that it is a target?",), RIGHT_AWAY),
    "not_target": Action(("Why is it no longer a target?",), RIGHT_AWAY),
    "moons": Action(("Who scanned these moons, and when?",), RIGHT_AWAY),
}


# Correcting a timer --------------------------------------------------------

FLEET_COMMANDERS = "pulse.fleet-commanders"


TIMER_FIELDS = (
    "name",
    "state",
    "type",
    "system_name",
    "corporation_name",
    "alliance_name",
    "fitting",
)


def _timer_row(user, args: dict) -> dict:
    """The timer, for whoever sees the site's list and may correct it."""
    if not can_use_feature(user, CORRECT_FEATURE) or not can_use_feature(
        user, "structures.timers.view"
    ):
        raise SiteRefused("Permission denied")
    timer = EveStructureTimer.objects.filter(pk=args["timer_id"]).first()
    if timer is None:
        raise SiteRefused(site_calls.NOT_FOUND)
    return {
        **{name: getattr(timer, name) for name in TIMER_FIELDS},
        "timer": timer.timer.isoformat(),
        "checked": timer.updated_by_id is not None,
    }


def _checked_words(row: dict) -> str:
    return said(
        {
            "timer": _timer_words({**row, "fitting": ""}),
            "alliance": row["alliance_name"],
            "fit": shown(row["fitting"] or ""),
            "checked": "yes" if row["checked"] else "no",
        }
    )


def _plan_change_timer(user, args: dict) -> Plan:
    row, number = _timer_row(user, args), args["timer_id"]
    fields = {
        field: args[name].strip()
        for name, field in {
            "name": "name",
            "state": "state",
            "structure": "type",
            "system": "system_name",
            "corporation": "corporation_name",
            "alliance": "alliance_name",
            "fitting": "fitting",
        }.items()
        if name in args
    }
    if "time" in args:
        fields["timer"] = eve_time(args["time"]).replace(tzinfo=zone.utc)
    if args["action"] == "confirm":
        if fields:
            raise misfit("confirm takes timer_id alone. Use correct.")

        def save() -> None:
            site_calls.call(
                user,
                verify_structure_timer,
                timer_id=number,
                payload=EveStructureTimerVerificationRequest(
                    corporation_name=row["corporation_name"] or "",
                    alliance_name=row["alliance_name"] or "",
                ),
            )

    else:
        if not fields:
            raise misfit("correct needs at least one thing to change.")

        def save() -> None:
            site_calls.call(
                user,
                update_structure_timer,
                timer_id=number,
                payload=EveStructureTimerPatch(**fields),
            )

    def now() -> str:
        return _checked_words(_timer_row(user, args))

    return Plan(
        target=f"Timer {number}, {row['name']} in {row['system_name']}",
        before=_checked_words(row),
        after=tried(save, now),
        save=save,
        now=now,
        about={"note": WRITTEN_NOTE},
        text="\n".join(v for v in fields.values() if isinstance(v, str)),
        old=row,
    )


CHANGE_TIMER = {
    "correct": Action(
        ("How do we know what is right, and since when?",),
        approver=FLEET_COMMANDERS,
    ),
    "confirm": Action(
        ("Who checked it, and when?",), approver=FLEET_COMMANDERS
    ),
}


STRUCTURE_TOOLS = (
    ChangeTool(
        "change_timer",
        AgentArea.STRUCTURES,
        "Corrects a structure timer, or confirms that it is right. correct "
        "keeps what you leave out. Deleting one is done on the site.",
        {
            "timer_id": whole_id("The timer, from list_timers."),
            "action": choice_of("What to do.", CHANGE_TIMER),
            "name": text("The structure's name.", 255),
            "state": choice_of("Which timer it is.", TIMER_STATES),
            "structure": choice_of("What it is.", TIMER_TYPES),
            "system": text("The system, by name.", 100),
            "time": text(
                "When it comes out, like 2027-01-31 18:05, in EVE time.", 20
            ),
            "corporation": text("Its owner. Empty clears it.", 255),
            "alliance": text("The owner's alliance. Empty clears it.", 255),
            "fitting": text("Its fit. Empty clears it.", 10_000),
        },
        ("timer_id", "action"),
        "action",
        CHANGE_TIMER,
        _plan_change_timer,
        ("timer_id", "action"),
    ),
    ChangeTool(
        "add_timer",
        AgentArea.STRUCTURES,
        "Add a structure timer to the board, from what the pilot copied out "
        "of EVE's Selected Item window, or from its name, system and time. "
        "change_timer corrects one. Deleting is done on the site.",
        {
            "state": choice_of("What comes out.", TIMER_STATES),
            "structure": choice_of("The kind of structure.", TIMER_TYPES),
            "paste": text(
                "The Selected Item window, as copied: name, distance and "
                "“Reinforced until” line.",
                4000,
            ),
            "name": text("Without a paste: the structure's name.", 255),
            "system": text("Without a paste: the solar system.", 255),
            "time": text(
                "Without a paste: when it comes out, 2027-01-31 18:05, in "
                "EVE time.",
                20,
            ),
            "corporation": text(
                "The corporation that owns it. A skyhook's paste names it.",
                255,
            ),
            "campaign": text(
                "The campaign it belongs to: its slug, from get_campaign.",
                100,
            ),
            "fitting": text("Its fit, if known.", 10_000),
        },
        ("state", "structure"),
        "state",
        TIMER,
        _plan_timer,
        ("state", "structure", "name", "system"),
    ),
    ChangeTool(
        "report_structure",
        AgentArea.STRUCTURES,
        "Report what a pilot saw in space: a new structure or more about a "
        "known one, that it still stands, its condition, that it is a "
        "target, or a moon survey. Recon and Fleet Commanders record "
        "conditions; Fleet Commanders mark targets.",
        {
            "action": choice_of("What to report.", REPORT),
            "structure_id": {
                "type": "integer",
                "description": "The structure, from the known section of "
                "list_structures. Leave it out for a new one.",
                "minimum": -(2**63),
                "maximum": 2**63 - 1,
            },
            "system": text("For a new structure: its solar system.", 255),
            "type": choice_of("What kind of structure it is.", TYPE_IDS),
            "name": text("Its name, without the system.", 255),
            "corporation": text("The corporation that owns it.", 255),
            "reinforce_hour": {
                "type": "integer",
                "description": "The hour it is reinforced to, 0 to 23, in "
                "EVE time.",
                "minimum": 0,
                "maximum": 23,
            },
            "fitting": text("Its fit, in EFT format.", 10_000),
            "condition": choice_of("For condition.", CONDITIONS),
            "note": text("For target: why, in one line.", 200),
            "paste": text(
                "For moons: the results copied from the moon survey probe.",
                40_000,
            ),
        },
        ("action",),
        "action",
        REPORT,
        lambda user, args: STRUCTURE_PLANS[args["action"]](
            user, args, args["action"]
        ),
        ("action", "structure_id", "system", "name"),
    ),
)
