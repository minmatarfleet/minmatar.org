"""Tools for what happened in a fight (#3850, step 4): the fights of a past
fleet, battle reports, and a pasted combat log.

The changes save through the website's own endpoints, for whoever may make
them there. Reading a combat log keeps nothing.
"""

from __future__ import annotations

from datetime import datetime

from django.utils import timezone
from eveuniverse.models import EveSolarSystem

from app.links import site_url
from battlereports.endpoints.patch_report import patch_battle_report
from battlereports.endpoints.post_report import post_battle_report
from battlereports.endpoints.schemas import (
    BattleReportCreateRequest,
    BattleReportFightIn,
    BattleReportMoveIn,
    BattleReportPatchRequest,
)
from battlereports.models import (
    BattleReport,
    BattleReportStatus,
    BattleReportVisibility,
)
from battlereports.services import access as report_access
from battlereports.services import report as report_service
from battlereports.services import sources as report_sources
from combatlog.combatlog import (
    LogTooLarge,
    analyze_parsed_log,
    check_log_size,
)
from fleets.endpoints.fleet.delete_fleet_battle_segment import (
    delete_fleet_battle_segment,
)
from fleets.endpoints.fleet.delete_fleet_fights_edit import (
    undo_fleet_fights_edit,
)
from fleets.endpoints.fleet.delete_fleet_fights_edits import (
    reset_fleet_fights,
)
from fleets.endpoints.fleet.get_fleet_fights import get_fleet_fights
from fleets.endpoints.fleet.post_fleet_battle_segment import (
    create_fleet_battle_segment,
)
from fleets.endpoints.fleet.post_fleet_fights_merge import merge_fleet_fights
from fleets.endpoints.fleet.post_fleet_fights_split import split_fleet_fights
from fleets.endpoints.schemas import (
    FleetBattleSegmentRequest,
    FleetFightMergeRequest,
    FleetFightSplitRequest,
)
from fleets.helpers.fc_rights import is_fleet_fc
from fleets.helpers.fights.segments import NAME_LENGTH
from fleets.models import EveFleetBattleSegment, EveFleetFightEdit

from . import site_calls
from .arguments import choice_of, misfit, need, text, whole_id
from .fleet_tools import NOT_THE_FC, at, eve_time, led_fleet, said
from .models import AgentArea
from .rules import RIGHT_AWAY, Action, ChangeTool, Plan, one_match
from .site_calls import NOT_FOUND, SiteRefused

# A pasted log: a call to the server holds 64 KB in all.
MAX_LOG_CHARS = 50_000


def _right_away(*questions: str) -> Action:
    return Action(questions, RIGHT_AWAY)


# The fights of a past fleet -----------------------------------------------

_SAME_FIGHT = "How do you know where one fight ends and the next starts?"
FIGHTS = {
    "merge": _right_away(_SAME_FIGHT),
    "split": _right_away(_SAME_FIGHT),
    "undo": _right_away("Is this the merge or split the pilot named?"),
    "reset": _right_away(
        "Does the pilot know every merge and split goes, also those made by "
        "someone else?"
    ),
    "name": _right_away("Is the name one every pilot may read?"),
    "remove_name": _right_away("Is this the named part the pilot means?"),
}


def _edits(fleet) -> list[EveFleetFightEdit]:
    return list(
        EveFleetFightEdit.objects.filter(eve_fleet=fleet).order_by(
            "start", "id"
        )
    )


def _edit_words(kind: str, start: datetime, end: datetime | None) -> str:
    if kind == EveFleetFightEdit.Kind.MERGE and end:
        return f"merged {at(start, True)} to {at(end, True)}"
    return f"split at {at(start, True)}"


def _edits_text(rows) -> str:
    return (
        "; ".join(_edit_words(*row) for row in sorted(rows, key=_when))
        or "no merges or splits"
    )


def _when(row) -> tuple:
    return row[1], row[0]


def _rows(edits) -> list[tuple]:
    return [(e.kind, e.start, e.end) for e in edits]


def _moment(value) -> datetime:
    return eve_time(str(value).replace("Z", "+00:00"), "A fight's time")


def _rounds(user, fleet) -> list[dict]:
    fights = site_calls.call(user, get_fleet_fights, fleet_id=fleet.pk)
    if fights["status"] == "building":
        raise SiteRefused(
            "The site is still reading this fleet's fights. Try again in a "
            "minute."
        )
    if fights["live"]:
        raise SiteRefused(
            "This fleet is still out. Its fights are sorted afterwards."
        )
    return [
        {**row, "start": _moment(row["start"]), "end": _moment(row["end"])}
        for row in fights["rounds"]
    ]


def _time(args: dict, name: str, verb: str) -> datetime:
    return eve_time(need(args, name, verb), name)


def _listed_fights(rounds) -> str:
    return (
        "; ".join(
            f"{at(row['start'], True)} to {at(row['end'], True)}"
            for row in rounds[:20]
        )
        or "none"
    )


def _merge(user, fleet, rounds, args: dict):
    start, end = _time(args, "start", "merge"), _time(args, "end", "merge")
    inside = [r for r in rounds if r["start"] >= start and r["end"] <= end]
    if (
        len(inside) < 2
        or start != min(r["start"] for r in inside)
        or end != max(r["end"] for r in inside)
    ):
        raise misfit(
            "merge takes the start of one fight and the end of a later one. "
            f"The fights are: {_listed_fights(rounds)}."
        )
    split = EveFleetFightEdit.Kind.SPLIT
    after = [
        row
        for row in _rows(_edits(fleet))
        if not (row[0] == split and start < row[1] <= end)
    ]
    after.append((EveFleetFightEdit.Kind.MERGE, start, end))
    payload = FleetFightMergeRequest(start=start, end=end)
    return after, lambda: site_calls.call(
        user, merge_fleet_fights, fleet_id=fleet.pk, payload=payload
    )


def _split(user, fleet, rounds, args: dict):
    start = _time(args, "start", "split")
    gaps = sorted(
        _moment(gap["at"]) for row in rounds for gap in row["split_gaps"]
    )
    if start not in gaps:
        listed = ", ".join(at(gap, True) for gap in gaps[:20]) or "none"
        raise misfit(
            "split takes the start of the later fight: one of the times "
            f"under split_gaps. There is: {listed}."
        )
    after = [
        *_rows(_edits(fleet)),
        (EveFleetFightEdit.Kind.SPLIT, start, None),
    ]
    payload = FleetFightSplitRequest(at=start)
    return after, lambda: site_calls.call(
        user, split_fleet_fights, fleet_id=fleet.pk, payload=payload
    )


def _undo(user, fleet, _rounds_now, args: dict):
    edits = _edits(fleet)
    edit = next((e for e in edits if e.pk == args.get("edit_id")), None)
    if edit is None:
        listed = "; ".join(
            f"{e.pk}: {_edit_words(e.kind, e.start, e.end)}" for e in edits
        )
        raise misfit(f"undo needs an edit_id. There is: {listed or 'none'}.")
    return _rows(e for e in edits if e != edit), lambda: site_calls.call(
        user, undo_fleet_fights_edit, fleet_id=fleet.pk, edit_id=edit.pk
    )


def _reset(user, fleet, _rounds_now, _args):
    return [], lambda: site_calls.call(
        user, reset_fleet_fights, fleet_id=fleet.pk
    )


EDITS = {"merge": _merge, "split": _split, "undo": _undo, "reset": _reset}


def _named_parts(fleet) -> list[EveFleetBattleSegment]:
    return list(
        EveFleetBattleSegment.objects.filter(eve_fleet=fleet).order_by(
            "start", "id"
        )
    )


def _part(name: str, start: datetime, end: datetime) -> str:
    return f"“{name}”, {at(start, True)} to {at(end, True)}"


def _parts_text(parts: list[str]) -> str:
    return "named parts: " + ("; ".join(sorted(parts)) or "none")


def _plan_named(user, fleet, rounds, args: dict) -> Plan:
    """The FC's own names for parts of the battle report."""
    if not is_fleet_fc(user, fleet):
        raise SiteRefused(NOT_THE_FC)
    rows = _named_parts(fleet)
    parts = {row.pk: _part(row.name, row.start, row.end) for row in rows}
    words = ""
    if args["action"] == "name":
        words = " ".join(need(args, "name", "name").split())
        start, end = _time(args, "start", "name"), _time(args, "end", "name")
        if start >= end or not any(
            r["start"] <= end and r["end"] >= start for r in rounds
        ):
            raise misfit(
                "name takes a start and a later end, with a fight between. "
                f"The fights are: {_listed_fights(rounds)}."
            )
        after = [*parts.values(), _part(words, start, end)]
        payload = FleetBattleSegmentRequest(name=words, start=start, end=end)

        def save():
            site_calls.call(
                user,
                create_fleet_battle_segment,
                fleet_id=fleet.pk,
                payload=payload,
            )

    else:
        gone = one_match(
            "named part",
            need(args, "name", "remove_name"),
            {str(row.pk): (row.name, row.pk) for row in rows},
        )
        after = [part for pk, part in parts.items() if pk != gone]

        def save():
            site_calls.call(
                user,
                delete_fleet_battle_segment,
                fleet_id=fleet.pk,
                segment_id=gone,
            )

    return Plan(
        target=f"Named parts of fleet {fleet.pk}'s battle",
        before=_parts_text(list(parts.values())),
        after=_parts_text(after),
        save=save,
        now=lambda: _parts_text(
            [_part(r.name, r.start, r.end) for r in _named_parts(fleet)]
        ),
        text=words,
    )


def _plan_fights(user, args: dict) -> Plan:
    fleet = led_fleet(user, args["fleet_id"])
    rounds = _rounds(user, fleet)
    if args["action"] not in EDITS:
        return _plan_named(user, fleet, rounds, args)
    before = _rows(_edits(fleet))
    after, save = EDITS[args["action"]](user, fleet, rounds, args)
    return Plan(
        target=f"How fleet {fleet.pk}'s fights are cut",
        before=_edits_text(before),
        after=_edits_text(after),
        save=save,
        now=lambda: _edits_text(_rows(_edits(fleet))),
        about={
            "fights_now": [
                {
                    "start": at(row["start"], True),
                    "end": at(row["end"], True),
                    "killmails": row["mails"],
                }
                for row in rounds[:40]
            ]
        },
        old={"edits": [_edit_words(*row) for row in before]},
    )


# Battle reports -----------------------------------------------------------

REPORTS = {
    "create": _right_away(
        "Do these systems, times, links or killmails cover the fight the "
        "pilot means, and nothing else?",
        "Did the pilot say who may open the report?",
    ),
    "edit": _right_away(
        "Is this the report the pilot means?",
        "If more people may open it after this, did the pilot ask for that?",
    ),
    "move_group": _right_away("How do you know which side the group was on?"),
    "reset_sides": _right_away(
        "Does the pilot know that the sides set by hand, with their names, "
        "are lost?"
    ),
}
# What an assistant's argument calls it, and what the site does.
WHO = {
    "members": BattleReportVisibility.MEMBERS,
    "anyone": BattleReportVisibility.PUBLIC,
}
NO_REPORT = "no report"


def _who(visibility: str) -> str:
    return BattleReportVisibility(visibility).label.lower()


def _systems(wanted: str) -> list[int]:
    names = [name.strip() for name in wanted.split(",") if name.strip()]
    ids = []
    for name in names:
        system = EveSolarSystem.objects.filter(name__iexact=name).first()
        if system is None:
            raise misfit(f"There is no system called “{name[:40]}”.")
        ids.append(system.pk)
    return ids


def _sources(args: dict) -> tuple[list[BattleReportFightIn], dict]:
    """(the website's fights, what the report will be built from)"""
    fights = []
    if args.get("systems"):
        start = _time(args, "start", "A fight in systems")
        end = _time(args, "end", "A fight in systems")
        if end > timezone.now():
            raise misfit("end is in the future: a report is of a past fight.")
        fights.append(
            BattleReportFightIn(
                systems=_systems(args["systems"]), start=start, end=end
            )
        )
    elif "start" in args or "end" in args:
        raise misfit("start and end need systems.")
    try:
        return fights, report_sources.clean(
            fights=[fight.model_dump() for fight in fights],
            url=args.get("url"),
            killmails=args.get("killmails"),
        )
    except report_sources.SourceError as e:
        raise misfit(str(e)) from e


def _sources_text(sources: dict) -> str:
    fights = sources.get("fights") or []
    names = dict(
        EveSolarSystem.objects.filter(
            id__in={i for fight in fights for i in fight["systems"]}
        ).values_list("id", "name")
    )
    parts = [
        ", ".join(names.get(i, str(i)) for i in fight["systems"])
        + f" from {at(_moment(fight['start']))} to {at(_moment(fight['end']))}"
        for fight in fights
    ]
    if sources.get("url"):
        parts.append(sources["url"])
    ids = sources.get("killmail_ids") or []
    if ids:
        shown = ", ".join(str(i) for i in ids[:10])
        more = f" and {len(ids) - 10} more" if len(ids) > 10 else ""
        parts.append(f"killmails {shown}{more}")
    return "; ".join(parts)


def _report_text(report: BattleReport, own: bool) -> str:
    return (
        f"title: {said(report.title, own)}; description: "
        f"{said(report.description, own)}; for: {_who(report.visibility)}"
    )


def _plan_create_report(user, args: dict) -> Plan:
    if not report_access.may_create(user):
        raise SiteRefused("Battle reports are for fleet pilots.")
    title = args.get("title", "").strip()
    description = args.get("description", "").strip()
    fights, sources = _sources(args)
    draft = BattleReport(
        title=title,
        description=description,
        visibility=WHO[args.get("who", "members")],
        sources=sources,
    )
    payload = BattleReportCreateRequest(
        title=title,
        description=description,
        visibility=draft.visibility,
        fights=fights,
        url=args.get("url", ""),
        killmails=args.get("killmails", ""),
    )
    made: list[str] = []

    def words(report: BattleReport) -> str:
        return f"{_report_text(report, True)}; {_sources_text(report.sources)}"

    def save():
        made.append(
            site_calls.call(user, post_battle_report, payload=payload)["slug"]
        )

    return Plan(
        target="A new battle report",
        before=NO_REPORT,
        after=words(draft),
        save=save,
        now=lambda: (
            words(BattleReport.objects.get(slug=made[0]))
            if made
            else NO_REPORT
        ),
        text=f"{title}\n{description}",
        made=lambda: {
            "slug": made[0],
            "url": site_url(f"/brs/{made[0]}/"),
            "building": "The site reads the killmails now, which can take a "
            "few minutes.",
        },
    )


def _own_report(user, slug: str) -> BattleReport:
    report = (
        BattleReport.objects.filter(slug=slug)
        # The site opens one for each big fight of a campaign.
        .exclude(campaign_battles__campaign__undisclosed=True).first()
    )
    if report is None or not report_access.may_view(user, report):
        raise SiteRefused(NOT_FOUND)
    if not report_access.may_manage(user, report):
        raise SiteRefused("Only the report's creator can change it.")
    return report


def _saves(user, report: BattleReport, payload: BattleReportPatchRequest):
    return lambda: site_calls.call(
        user, patch_battle_report, slug=report.slug, payload=payload
    )


def _plan_edit_report(user, report: BattleReport, args: dict) -> Plan:
    fields = {
        name: args[name].strip()
        for name in ("title", "description")
        if name in args
    }
    if "who" in args:
        fields["visibility"] = WHO[args["who"]]
    if not fields:
        raise misfit("edit needs title, description or who.")
    own = report.created_by_id == user.pk
    before = _report_text(report, own)
    old = {
        name: getattr(report, name)
        for name in ("title", "description", "visibility")
    }
    for name, value in fields.items():
        setattr(report, name, value)
    return Plan(
        target=f"Battle report {report.slug}",
        before=before,
        after=_report_text(report, own),
        save=_saves(user, report, BattleReportPatchRequest(**fields)),
        now=lambda: _report_text(BattleReport.objects.get(pk=report.pk), own),
        text="\n".join(
            fields.get(name, "") for name in ("title", "description")
        ),
        old=old,
    )


def _sides(report: BattleReport, saved) -> list[dict]:
    return report_service.report_sides(
        report.killmails or [], report.names or {}, saved
    )[0]


def _sides_text(sides: list[dict], by_hand: bool) -> str:
    """The sides by their groups: a side's name is someone's own words."""
    text_of = "; ".join(
        f"side {number}: "
        + (", ".join(sorted(g["name"] for g in side["groups"])) or "nobody")
        for number, side in enumerate(sides, start=1)
    )
    return f"{'set by hand' if by_hand else 'automatic'}, {text_of}"


def _plan_sides(user, report: BattleReport, args: dict) -> Plan:
    if report.status != BattleReportStatus.READY:
        raise SiteRefused("This report isn't built yet.")
    now_sides = _sides(report, report.sides)
    if args["action"] == "move_group":
        groups = {
            str(g["id"]): (g["name"], g["id"])
            for side in now_sides
            for g in side["groups"]
        }
        group = one_match("group", need(args, "group", "move_group"), groups)
        if "side" not in args:
            raise misfit("move_group needs side.")
        try:
            after = report_service.move_group(
                report.killmails or [],
                report.names or {},
                report.sides,
                group,
                args["side"] - 1,
            )
        except ValueError as e:
            raise misfit(str(e)) from e
        payload = BattleReportPatchRequest(
            move=BattleReportMoveIn(group=group, side=args["side"] - 1)
        )
    else:
        after = None
        payload = BattleReportPatchRequest(reset_sides=True)

    def now() -> str:
        saved = BattleReport.objects.get(pk=report.pk)
        return _sides_text(_sides(saved, saved.sides), bool(saved.sides))

    return Plan(
        target=f"The sides of battle report {report.slug}",
        before=_sides_text(now_sides, bool(report.sides)),
        after=_sides_text(_sides(report, after), bool(after)),
        save=_saves(user, report, payload),
        now=now,
        old={"sides": report.sides},
    )


def _plan_report(user, args: dict) -> Plan:
    if args["action"] == "create":
        return _plan_create_report(user, args)
    report = _own_report(user, need(args, "slug", args["action"]).strip())
    if args["action"] == "edit":
        return _plan_edit_report(user, report, args)
    return _plan_sides(user, report, args)


FIGHT_TOOLS = (
    ChangeTool(
        "sort_fleet_fights",
        AgentArea.FLEETS,
        "Sort the fights of a past fleet: merge fights that were one, split "
        "one that was two, undo a merge or split, reset all of them, or name "
        "a part of the battle and take a name off. get_fleet, section "
        "fights, has the times and edits.",
        {
            "fleet_id": whole_id("The fleet, from list_fleets."),
            "action": choice_of("What to do.", FIGHTS),
            "start": text(
                "In EVE time, with seconds. merge: the start of the first "
                "fight. split: the start of the later fight. name: the start "
                "of the part.",
                40,
            ),
            "end": text(
                "merge: the end of the last fight. name: the end of the part.",
                40,
            ),
            "edit_id": whole_id("For undo: the merge or split."),
            "name": text(
                "For name: what to call it. For remove_name: the name, or "
                "its id.",
                NAME_LENGTH,
            ),
        },
        ("fleet_id", "action"),
        "action",
        FIGHTS,
        _plan_fights,
        ("fleet_id", "action"),
    ),
    ChangeTool(
        "make_battle_report",
        AgentArea.FLEETS,
        "Make a battle report, or change one of the pilot's own: its title, "
        "description and who may open it, or which side a group was on. "
        "create needs systems with start and end, url, or killmails.",
        {
            "action": choice_of("What to do.", REPORTS),
            "slug": text(
                "The report to change, from list_battle_reports.", 40
            ),
            "title": text("The report's title.", 120),
            "description": text("What happened, in short.", 2000),
            "who": choice_of(
                "Who may open it: alliance members, or anyone with the link. "
                "create without it is members.",
                WHO,
            ),
            "systems": text(
                "For create: the systems of one fight, by name, with commas "
                "between."
            ),
            "start": text(
                "The fight's start, in EVE time: 2027-01-15 19:30.", 40
            ),
            "end": text("The fight's end, at most 6 hours later.", 40),
            "url": text(
                "For create: a zKillboard related link or a br.evetools "
                "report link.",
                500,
            ),
            "killmails": text(
                "For create: killmail ids or links, one a line.", 20_000
            ),
            "group": text(
                "For move_group: the alliance or corporation, by name or id."
            ),
            "side": {
                "type": "integer",
                "minimum": 1,
                "maximum": 20,
                "description": "For move_group: the number of its new side, "
                "as the preview counts them.",
            },
        },
        ("action",),
        "action",
        REPORTS,
        _plan_report,
        ("action", "slug"),
    ),
)


# A combat log -------------------------------------------------------------

LOG_DESCRIPTION = (
    "Read a combat log the pilot pasted: damage done and taken, by weapon, "
    "enemy and time, and repairs. Nothing is kept. A long log is pasted in "
    "parts, or uploaded on the site."
)
LOG_PROPERTIES = {
    "log": text("The log's text, as EVE saved it.", MAX_LOG_CHARS)
}


def analyze_combat_log(args: dict):
    """(output, error): what the website's log page answers, not saved."""
    try:
        check_log_size(args["log"])
    except LogTooLarge:
        return None, "Combat log is too large"
    analysis = analyze_parsed_log(args["log"])
    if not analysis.times:
        return None, "There is no combat in that text. Paste the log itself."
    return site_calls.clean(analysis.model_dump(mode="json")), ""
