"""Tools for intel pilots share, scouting for a fleet, and the intel team's
records (#3850).

Every one saves with the website's own endpoint function. A private fleet's
scouting answers like a fleet that doesn't exist.

Left to a person on the site: merging blocs, and pinging Recon. Putting a
group under a main alliance and confirming a likely link need approval, so
they aren't here: both delete the site's other guesses about the group.
"""

from __future__ import annotations

from eveonline.constants import MINMATAR_FLEET_ALLIANCE_ID
from fleets.endpoints.fleet.delete_fleet_scouting import delete_fleet_scouting
from fleets.endpoints.fleet.delete_fleet_scouting_claim import (
    delete_fleet_scouting_claim,
)
from fleets.endpoints.fleet.get_fleet_scouting import get_fleet_scouting
from fleets.endpoints.fleet.post_fleet_scouting import post_fleet_scouting
from fleets.endpoints.fleet.post_fleet_scouting_claim import (
    post_fleet_scouting_claim,
)
from fleets.endpoints.fleet.post_fleet_scouting_report import (
    post_fleet_scouting_report,
)
from fleets.endpoints.fleet.scouting_schemas import (
    FleetScoutingAskRequest,
    FleetScoutingReportRequest,
)
from fleets.helpers.scouting_options import NoAnswer, find
from intel.affiliations.constants import MANUAL_PRIORITY
from intel.endpoints.affiliations.common import FORBIDDEN, can_manage
from intel.endpoints.affiliations.get_bloc import get_bloc
from intel.endpoints.affiliations.patch_bloc import patch_bloc
from intel.endpoints.affiliations.post_decision import (
    post_affiliation_decision,
)
from intel.endpoints.affiliations.post_investigate import post_investigate
from intel.endpoints.affiliations.schemas import (
    BlocPatchRequest,
    DecisionRequest,
)
from intel.endpoints.capitals.delete_target import delete_target
from intel.endpoints.capitals.get_targets import get_targets
from intel.endpoints.capitals.post_target import post_target
from intel.endpoints.capitals.schemas import AddTargetRequest
from intel.models import IntelAffiliation, IntelEntity
from intel.router import (
    CreateReportRequest,
    PasteRequest,
    create_report,
    preview_report,
)
from intel.services.paste import (
    DSCAN,
    LOCAL,
    PasteError,
    detect_kind,
    parse_local,
)
from intel.services.systems import resolve_system

from . import site_calls
from .arguments import choice_of, misfit, need, text, whole_id
from .models import AgentArea
from .rules import RIGHT_AWAY, Action, ChangeTool, Plan, one_match
from .site_calls import SiteRefused
from .wording import WRITTEN_NOTE, one_line, said, shown

# Sharing a paste ----------------------------------------------------------

PASTES = {DSCAN: "D-scan", LOCAL: "Local list"}
NOT_SHARED = "not shared"


def _plan_share(user, args: dict) -> Plan:
    kind, paste = args["kind"], need(args, "paste", "Sharing")
    read = site_calls.call(
        user, preview_report, payload=PasteRequest(text=paste, kind=kind)
    )
    typed = one_line(args.get("system", ""))
    system = resolve_system(typed) if typed else None
    if typed and system is None:
        raise misfit(f"We don't know a system named “{typed[:40]}”.")
    where = system[1] if system else read["system_name"]
    if not where:
        raise misfit("The paste doesn't say which system it is from: system.")
    note = one_line(args.get("note", ""))
    words = said(
        {
            "shared": f"{PASTES[kind]}, {read['lines']} lines",
            "from": where,
            "note": note,
        }
    )
    made: list[bool] = []

    def save() -> None:
        site_calls.call(
            user,
            create_report,
            payload=CreateReportRequest(
                text=paste, kind=kind, system=where, note=note
            ),
        )
        made[:] = [True]

    return Plan(
        target=f"A {PASTES[kind]} from {where}",
        before=NOT_SHARED,
        after=words,
        save=save,
        now=lambda: words if made else NOT_SHARED,
        about={
            "what_it_shows": read["summary"],
            "who_sees_it": "Everyone who sees intel on the site.",
        },
        text=note,
    )


SHARE = dict.fromkeys(
    PASTES,
    Action(("When did the pilot copy this out of EVE?",), RIGHT_AWAY),
)


# Scouting for a fleet -------------------------------------------------------

NOT_ASKED = "not asked for"
NOBODY = "nobody has taken it"
NO_REPORT = "no report yet"


def _scouting(user, args: dict) -> dict:
    if site_calls.private_fleet(args["fleet_id"]):
        raise SiteRefused(site_calls.NOT_FOUND)
    return site_calls.call(user, get_fleet_scouting, fleet_id=args["fleet_id"])


def _asked(page: dict, name: str) -> dict | None:
    # Counting a group's capitals is another ask with the group's name.
    return next(
        (
            r
            for r in page["requests"]
            if r["name"] == name and not r["count_capitals"]
        ),
        None,
    )


def _request(page: dict, args: dict, verb: str) -> dict:
    if "request_id" not in args:
        raise misfit(
            f"{verb} needs request_id, from the scouting section of get_intel."
        )
    found = next(
        (r for r in page["requests"] if r["id"] == args["request_id"]), None
    )
    if found is None:
        raise SiteRefused("The FC took this request back.")
    return found


def _running(page: dict) -> None:
    if page["over"]:
        raise SiteRefused("This fleet is over.")


def _for_fc(page: dict) -> None:
    if not page["can_ask"]:
        raise SiteRefused("Only the FC can ask for scouting.")


def _for_recon(page: dict) -> None:
    if not page["can_scout"]:
        raise SiteRefused("Only Recon can take this.")


def _picked(page: dict, wanted: str) -> tuple[str, str]:
    """(name, key) of what to scout: one the site offers for this fleet, or
    any other system or alliance by its exact name, with no key."""
    options = {
        o["key"]: (o["name"], (o["name"], o["key"]))
        for o in (*page["locations"], *page["groups"])
    }
    wanted = one_line(wanted)
    named = {name.casefold() for name, _ in options.values()}
    if wanted in options or wanted.casefold() in named:
        return one_match("place or group", wanted, options)
    try:
        found = find(wanted)
    except NoAnswer as e:
        raise SiteRefused(
            f"EVE didn't answer about “{wanted}”. Try again."
        ) from e
    if found is None:
        raise misfit(f"We don't know a system or alliance named “{wanted}”.")
    return found.name, ""


def _plan_ask(user, args: dict, verb: str) -> Plan:
    page = _scouting(user, args)
    _running(page)
    _for_fc(page)
    name, key = _picked(page, need(args, "scout", verb))

    def state(found: dict | None) -> str:
        return "asked of Recon" if found else NOT_ASKED

    return Plan(
        target=f"Scouting {name} for fleet {args['fleet_id']}",
        before=state(_asked(page, name)),
        after="asked of Recon",
        save=lambda: site_calls.call(
            user,
            post_fleet_scouting,
            fleet_id=args["fleet_id"],
            payload=FleetScoutingAskRequest(
                keys=[key] if key else [], other="" if key else name
            ),
        ),
        now=lambda: state(_asked(_scouting(user, args), name)),
        about={
            "effect": (
                "The site doesn't tell Recon about this fleet's requests: "
                "they see them on the fleet's page."
                if page["silence"]
                else "The site posts it in Recon's channel, without a ping."
            )
        },
    )


def _plan_take_back(user, args: dict, verb: str) -> Plan:
    page = _scouting(user, args)
    # The page says nobody can ask once the fleet is over; the FC still
    # takes a request back.
    if not page["over"]:
        _for_fc(page)
    asked = _request(page, args, verb)
    if asked["report"]:
        raise SiteRefused("Recon already reported on this.")

    def now() -> str:
        there = any(
            r["id"] == asked["id"] for r in _scouting(user, args)["requests"]
        )
        return "asked of Recon" if there else "taken back"

    return Plan(
        target=f"Scouting {asked['name']} for fleet {args['fleet_id']}",
        before=now(),
        after="taken back",
        save=lambda: site_calls.call(
            user,
            delete_fleet_scouting,
            fleet_id=args["fleet_id"],
            request_id=asked["id"],
        ),
        now=now,
        about={"taken_by": _holder(asked)},
        old={"name": asked["name"]},
    )


def _holder(asked: dict) -> str:
    if asked["mine"]:
        return "taken by this pilot"
    if not asked["taken"]:
        return NOBODY
    scout = asked["scout"]
    return f"taken by {scout['character_name']}" if scout else "taken"


CLAIMS = {
    "take": ("taken by this pilot", post_fleet_scouting_claim),
    "hand_back": (NOBODY, delete_fleet_scouting_claim),
}


def _plan_claim(user, args: dict, verb: str) -> Plan:
    page = _scouting(user, args)
    if verb == "take":
        _running(page)
        _for_recon(page)
    asked = _request(page, args, verb)
    after, endpoint = CLAIMS[verb]
    if verb == "take":
        if asked["taken"] and not asked["mine"]:
            raise SiteRefused("Someone already took this.")
    elif not asked["mine"]:
        raise SiteRefused("You aren't scouting this any more.")
    return Plan(
        target=f"Scouting {asked['name']} for fleet {args['fleet_id']}",
        before=_holder(asked),
        after=after,
        save=lambda: site_calls.call(
            user,
            endpoint,
            fleet_id=args["fleet_id"],
            request_id=asked["id"],
        ),
        now=lambda: _holder(_request(_scouting(user, args), args, verb)),
        about=(
            {
                "effect": "It is theirs until the fleet, or until they hand it back."
            }
            if verb == "take"
            else {}
        ),
    )


def _report_words(asked: dict) -> str:
    report = asked["report"]
    if not report:
        return NO_REPORT
    return f"report {report['id']}"


def _plan_scout_report(user, args: dict, verb: str) -> Plan:
    page = _scouting(user, args)
    _running(page)
    _for_recon(page)
    asked = _request(page, args, verb)
    if not asked["mine"]:
        raise SiteRefused("Take this one first: you aren't scouting it.")
    nobody = args.get("nobody", False)
    paste = args.get("paste", "").strip()
    if nobody == bool(paste):
        raise misfit(
            "report needs the Local list as paste, or nobody when there was "
            "nobody to see."
        )
    pilots = 0
    if paste:
        if detect_kind(paste) == DSCAN:
            raise misfit("That is a D-scan. Paste the Local list.")
        try:
            pilots = len(parse_local(paste))
        except PasteError as e:
            raise misfit(str(e)) from e
    note = one_line(args.get("note", ""))
    system = one_line(args.get("system", ""))
    roams = asked["alliance_id"] and not nobody
    if roams and not system:
        raise misfit(f"Where is {asked['name']}? Send system.")
    if system and not roams:
        raise misfit(
            "Leave out system: it is only for where an alliance was seen."
        )
    where = resolve_system(system) if system else None
    if system and where is None:
        raise misfit(f"We don't know a system named “{system}”.")
    words = said(
        {
            "reported": "nobody there" if nobody else f"{pilots} pilots",
            "system": where[1] if where else "",
            "note": note,
        }
    )
    made: list[bool] = []

    def save() -> None:
        site_calls.call(
            user,
            post_fleet_scouting_report,
            fleet_id=args["fleet_id"],
            request_id=asked["id"],
            payload=FleetScoutingReportRequest(
                local=paste, system=system, note=note, nobody=nobody
            ),
        )
        made[:] = [True]

    before = _report_words(asked)
    return Plan(
        target=f"Scouting {asked['name']} for fleet {args['fleet_id']}",
        before=before,
        after=words,
        save=save,
        now=lambda: (
            words
            if made
            else _report_words(_request(_scouting(user, args), args, verb))
        ),
        about={"effect": "The FC gets a message about it."},
        text=note,
    )


SCOUT_PLANS = {
    "ask": _plan_ask,
    "take_back": _plan_take_back,
    "take": _plan_claim,
    "hand_back": _plan_claim,
    "report": _plan_scout_report,
}
SCOUT = {
    "ask": Action(("What does the FC need to know about it?",), RIGHT_AWAY),
    "take_back": Action(("Why is it no longer needed?",), RIGHT_AWAY),
    "take": Action(("When will the pilot be there?",), RIGHT_AWAY),
    "hand_back": Action(("Why can't the pilot scout it?",), RIGHT_AWAY),
    "report": Action(
        ("When did the pilot see this, and in which system?",), RIGHT_AWAY
    ),
}


# The intel team's records ---------------------------------------------------


def _team(user) -> None:
    if not can_manage(user):
        raise SiteRefused(FORBIDDEN)


def _bloc_words(bloc: dict) -> str:
    return said(
        {"name": bloc["name"], "notes": shown(bloc["notes"]) or "none"}
    )


def _plan_bloc(user, args: dict, verb: str) -> Plan:
    if "bloc_id" not in args:
        raise misfit(f"{verb} needs bloc_id, from the blocs of get_intel.")

    def saved() -> dict:
        return site_calls.call(user, get_bloc, bloc_id=args["bloc_id"])

    bloc = saved()
    fields = {}
    if "name" in args:
        fields["name"] = one_line(need(args, "name", verb))
    if "notes" in args:
        fields["notes"] = args["notes"].strip()
    if not fields:
        raise misfit(f"{verb} needs name or notes.")
    return Plan(
        target=f"The bloc {bloc['name']}",
        before=_bloc_words(bloc),
        after=_bloc_words({**bloc, **fields}),
        save=lambda: site_calls.call(
            user,
            patch_bloc,
            bloc_id=args["bloc_id"],
            payload=BlocPatchRequest(**fields),
        ),
        now=lambda: _bloc_words(saved()),
        about={"note": WRITTEN_NOTE},
        text="\n".join(fields.values()),
        old={name: bloc[name] for name in ("name", "notes", "manual")},
    )


def _link(user, args: dict, verb: str) -> IntelAffiliation:
    _team(user)
    if "affiliation_id" not in args:
        raise misfit(
            f"{verb} needs affiliation_id, from the review or bloc section "
            "of get_intel."
        )
    row = (
        IntelAffiliation.objects.select_related("entity", "bloc")
        .filter(pk=args["affiliation_id"])
        .first()
    )
    if row is None:
        raise SiteRefused("No such affiliation.")
    return row


def _link_words(row: IntelAffiliation) -> str:
    return said(
        {
            "link": IntelAffiliation.Status(row.status).label,
            "relation": IntelAffiliation.Relation(row.relation).label,
            "note": row.note,
        }
    )


def _plan_link(user, args: dict, verb: str) -> Plan:
    row = _link(user, args, verb)
    before = _link_words(row)
    old = {"status": row.status, "relation": row.relation, "note": row.note}
    typed = one_line(args.get("note", ""))
    status, relation = IntelAffiliation.Status, args.get("relation")
    if verb == "reject_link":
        if row.status != status.SUGGESTED:
            raise misfit("Only a suggested link is rejected here.")
        if relation:
            raise misfit("A rejected link has no relation.")
        row.status = status.REJECTED
    else:
        if row.status != status.CONFIRMED:
            raise misfit(
                "Only a confirmed link is corrected here. Confirming one is "
                "done on the site."
            )
        if IntelAffiliation.objects.filter(
            entity=row.entity, status=status.SUGGESTED
        ).exists():
            raise SiteRefused(
                "Saving this would delete the site's other guesses about "
                f"{row.entity.name}. Decide on those first."
            )
        row.relation = relation or row.relation
    if "note" in args:
        row.note = typed
    decision = DecisionRequest(
        status=str(row.status), relation=relation, note=row.note
    )
    return Plan(
        target=f"{row.entity.name} in {row.bloc.name}",
        before=before,
        after=_link_words(row),
        save=lambda: site_calls.call(
            user,
            post_affiliation_decision,
            affiliation_id=row.pk,
            payload=decision,
        ),
        now=lambda: _link_words(_link(user, args, verb)),
        about={"note": WRITTEN_NOTE},
        text=typed,
        old=old,
    )


def _plan_investigate(user, args: dict, verb: str) -> Plan:
    _team(user)
    kind = need(args, "kind", verb)
    if "eve_id" not in args:
        raise misfit(f"{verb} needs eve_id.")

    def now() -> str:
        found = IntelEntity.objects.filter(
            kind=kind, eve_id=args["eve_id"]
        ).first()
        first = found is not None and found.priority >= MANUAL_PRIORITY
        return (
            "first in the queue"
            if first
            and found.status
            in (IntelEntity.Status.QUEUED, IntelEntity.Status.INVESTIGATING)
            else "not waiting ahead of the others"
        )

    known = IntelEntity.objects.filter(kind=kind, eve_id=args["eve_id"])
    name = known.values_list("name", flat=True).first()
    if not name:
        raise misfit(
            f"The site has never seen a {kind} with that id. Find it with "
            "the search section of get_affiliations."
        )
    return Plan(
        target=f"Looking into who {name} flies with",
        before=now(),
        after="first in the queue",
        save=lambda: site_calls.call(
            user, post_investigate, kind=kind, eve_id=args["eve_id"]
        ),
        now=now,
    )


def _plan_track(user, args: dict, verb: str) -> Plan:
    """Capitals: which alliances the site keeps counting."""
    tracked = site_calls.call(user, get_targets)["targets"]
    wanted = one_line(need(args, "alliance", verb))
    on = verb == "track_alliance"
    if on:
        found = next(
            (t for t in tracked if t["name"].casefold() == wanted.casefold()),
            None,
        )
        name = found["name"] if found else _alliance_name(wanted)
    else:
        found = one_match(
            "tracked alliance",
            wanted,
            {str(t["alliance_id"]): (t["name"], t) for t in tracked},
        )
        name = found["name"]

    def now() -> str:
        there = site_calls.call(user, get_targets)["targets"]
        return (
            "tracked"
            if any(t["name"] == name for t in there)
            else "not tracked"
        )

    def save() -> None:
        if on:
            site_calls.call(
                user, post_target, payload=AddTargetRequest(name=name)
            )
        else:
            site_calls.call(
                user, delete_target, alliance_id=found["alliance_id"]
            )

    return Plan(
        target=f"Capital intel on {name}",
        before=now(),
        after="tracked" if on else "not tracked",
        save=save,
        now=now,
        about={
            "effect": (
                "The site reads its pilots' kills, which can take days."
                if on
                else "What was read stays, and tracking it again goes on "
                "from there."
            )
        },
    )


def _alliance_name(wanted: str) -> str:
    try:
        option = find(wanted)
    except NoAnswer as e:
        raise SiteRefused("ESI isn't answering. Try again in a minute.") from e
    if option is not None and option.alliance_id == MINMATAR_FLEET_ALLIANCE_ID:
        raise SiteRefused("Our own alliance isn't tracked.")
    if option is None or option.alliance_id is None:
        raise misfit(f"There is no alliance named “{wanted}”.")
    return option.name


RECORD_PLANS = {
    "change_bloc": _plan_bloc,
    "reject_link": _plan_link,
    "correct_link": _plan_link,
    "investigate": _plan_investigate,
    "track_alliance": _plan_track,
    "stop_tracking": _plan_track,
}
HOW_KNOWN = "What shows that this is right?"
RECORDS = {
    "change_bloc": Action((HOW_KNOWN,), RIGHT_AWAY),
    "reject_link": Action(
        ("What shows that this link is wrong?",), RIGHT_AWAY
    ),
    "correct_link": Action((HOW_KNOWN,), RIGHT_AWAY),
    "investigate": Action(("Why does this one go first?",), RIGHT_AWAY),
    "track_alliance": Action(
        ("What do we want to know about its capitals?",), RIGHT_AWAY
    ),
    "stop_tracking": Action(("Who still reads it?",), RIGHT_AWAY),
}


INTEL_TOOLS = (
    ChangeTool(
        "share_intel",
        AgentArea.STRUCTURES,
        "Read a pasted D-scan or Local list, and share it with the "
        "alliance. The preview says what is in it without sharing it.",
        {
            "kind": choice_of("What the paste is.", PASTES),
            "paste": text("The D-scan or Local list, as copied.", 40_000),
            "system": text(
                "The system it is from. A D-scan often says it itself.", 100
            ),
            "note": text("One line for the pilots who read it.", 200),
        },
        ("kind", "paste"),
        "kind",
        SHARE,
        _plan_share,
        ("kind", "system"),
    ),
    ChangeTool(
        "work_intel_task",
        AgentArea.STRUCTURES,
        "Scouting for a fleet. Its FC asks Recon to watch a system or an "
        "alliance and can take that back. Recon takes one, hands it back or "
        "reports what they see. Pinging Recon is done on the site.",
        {
            "fleet_id": whole_id("The fleet."),
            "action": choice_of("What to do.", SCOUT),
            "request_id": whole_id(
                "For all but ask: the request, from the scouting section of "
                "get_intel."
            ),
            "scout": text(
                "For ask: one system or alliance, by its key or its exact "
                "name.",
                200,
            ),
            "paste": text("For report: the Local list, as copied.", 40_000),
            "nobody": {
                "type": "boolean",
                "description": "For report: there was nobody, or no sign of "
                "the group.",
            },
            "system": text("For report on an alliance: where it is.", 100),
            "note": text("For report: what else the FC should know.", 500),
        },
        ("fleet_id", "action"),
        "action",
        SCOUT,
        lambda user, args: SCOUT_PLANS[args["action"]](
            user, args, args["action"]
        ),
        ("fleet_id", "action", "request_id", "scout"),
    ),
    ChangeTool(
        "change_intel_records",
        AgentArea.STRUCTURES,
        "The intel team's records: a bloc's name and notes, a wrong link "
        "between a group and a bloc, which group the site looks into next, "
        "and whose capitals it tracks. Fleet Commanders and Recon change the "
        "tracked alliances; the rest is the intel team's.",
        {
            "action": choice_of("What to do.", RECORDS),
            "bloc_id": whole_id("For change_bloc: from get_intel, blocs."),
            "name": text("For change_bloc: its new name.", 128),
            "notes": text(
                "For change_bloc: all of its notes. Empty clears them.", 4000
            ),
            "affiliation_id": whole_id(
                "For reject_link and correct_link: from get_intel, review "
                "or bloc."
            ),
            "relation": choice_of(
                "For correct_link: what the group is to the bloc.",
                IntelAffiliation.Relation.values,
            ),
            "note": text("For reject_link and correct_link: why.", 200),
            "kind": choice_of(
                "For investigate: what eve_id is.",
                ("alliance", "corporation"),
            ),
            "eve_id": whole_id("For investigate: the group's EVE id."),
            "alliance": text(
                "For track_alliance and stop_tracking: its exact name.", 100
            ),
        },
        ("action",),
        "action",
        RECORDS,
        lambda user, args: RECORD_PLANS[args["action"]](
            user, args, args["action"]
        ),
        ("action", "bloc_id", "affiliation_id", "eve_id", "alliance"),
    ),
)
