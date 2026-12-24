"""Fleet tools that wait for a person (#3850, step 4): pings and invites, the
after action report, cancelling a fleet, and the outside calendars.

Confirming a preview files one request (``one_offs.py``). A fleet's own are
approved by the pilot who asked, on the site; a calendar by the Fleet
Commanders chiefs. Each saves through the website's own endpoint.
"""

from __future__ import annotations

import re

from django.utils import timezone

from eveonline.models import EveCharacter, EveCorporation
from fleets.endpoints.fleet.patch_fleet import _payload_for, update_fleet
from fleets.endpoints.fleet.post_fleet_missing_signups_nudge import (
    nudge_fleet_missing_signups,
)
from fleets.endpoints.fleet.post_fleet_pre_ping import send_pre_ping
from fleets.endpoints.fleet.put_fleet_aar import put_fleet_aar
from fleets.endpoints.npsi.sources import (
    FEATURE as FEED_FEATURE,
    FORBIDDEN as FEED_FORBIDDEN,
    NpsiSourceCreate,
    NpsiSourcePatch,
    patch_npsi_source,
    post_npsi_source,
)
from fleets.endpoints.private.invites import (
    can_manage_invites,
    post_wave,
    post_wave_preview,
)
from fleets.endpoints.private.schemas import WaveRequest
from fleets.endpoints.schemas import FleetAarRequest, UpdateEveFleetRequest
from fleets.helpers import aar as reports
from fleets.helpers.cancel_notice import ship_picker_users
from fleets.helpers.fc_rights import is_fleet_fc
from fleets.helpers.missing_signups import live_instance, missing_signups
from fleets.helpers.npsi_ingest import public_feed_url
from fleets.helpers.private_fleets import MAX_WAVE_SIZE
from fleets.models import EveFleet, EveFleetAudience, NpsiEventSource
from groups.helpers.feature_access import can_use_feature
from manage_hub.assistant_requests import THE_PILOT
from tribes.models import TribeGroup

from . import site_calls
from .arguments import choice_of, misfit, need, text
from .fleet_tools import (
    FLEET_ID,
    MOST_MATCHES,
    NOT_THE_FC,
    _described,
    _listed,
    _not_over,
    _passes,
    led_fleet,
    said,
    seen_fleet,
)
from .models import AgentArea
from .rules import Action, ChangeTool, Plan, one_match
from .site_calls import SiteRefused

FLEET_COMMANDERS = "pulse.fleet-commanders"


def manages_feeds(user) -> bool:
    """Runs the outside fleet calendars on the site."""
    return can_use_feature(user, FEED_FEATURE)


# Pings --------------------------------------------------------------------

PINGS = {
    "pre_ping": Action(
        (
            "Did the pilot ask to ping now, and not only to schedule?",
            "Has the pilot read what the ping says?",
        ),
        approver=THE_PILOT,
    ),
    "invite": Action(
        (
            "Did the pilot name everyone this goes to?",
            "Does the pilot know that each of them gets a Discord message?",
        ),
        approver=THE_PILOT,
    ),
    "remind": Action(
        ("Did the pilot ask to message those who aren't in fleet yet?",),
        approver=THE_PILOT,
    ),
}

NEW_PILOTS = {
    "first_week": "new pilots who need a fleet in their first week",
    "more_fleets": "new pilots who need more fleets",
}


def _channel(fleet: EveFleet) -> str:
    """Where the site posts this fleet's pre-ping, and whom it wakes."""
    group = fleet.host_group
    if group:
        if not group.effective_discord_channel_id:
            raise SiteRefused("The group has no Discord channel to post in.")
        return f"{group.name}'s Discord channel, without a mention"
    audience = fleet.effective_audience
    if audience is None or not audience.discord_channel_id:
        raise SiteRefused("This fleet's audience has no Discord channel.")
    name = audience.discord_channel_name
    where = f"#{name}" if name else "its Discord channel"
    return f"{where}, for {audience.name}, with @everyone"


def _plan_pre_ping(user, args: dict) -> Plan:
    fleet = seen_fleet(user, args["fleet_id"])
    if not is_fleet_fc(user, fleet):
        raise SiteRefused(NOT_THE_FC)
    if fleet.ally_fleet:
        raise SiteRefused("An allied fleet never pre-pings")
    if fleet.status != "pending" or fleet.start_time <= timezone.now():
        raise SiteRefused("A pre-ping is for a fleet that hasn't started")
    if fleet.fleet_commander is None:
        raise SiteRefused("Choose your main character first: a ping names it")
    # The whole text: this can't be taken back.
    words = (
        f"{_described(fleet, True, ('type', 'start', 'location'))}; "
        f"objective: “{fleet.objective}”; "
        f"briefing: “{fleet.description.strip()}”"
    )
    return Plan(
        target=f"Pre-ping of fleet {fleet.pk}",
        before="not sent by this request",
        after=f"a ping in {_channel(fleet)}. {words}",
        save=lambda: site_calls.call(user, send_pre_ping, fleet_id=fleet.pk),
        now=lambda: "",
        text=f"{fleet.objective}\n{fleet.description}",
    )


def _names(value: str) -> list[str]:
    return [name for part in value.split(",") if (name := part.strip())]


def _groups(value: str) -> list[TribeGroup]:
    rows = {
        str(group.pk): (f"{group.tribe.name} / {group.name}", group)
        for group in TribeGroup.objects.filter(is_active=True)
        .select_related("tribe")
        .order_by("tribe__name", "name")
    }
    return [one_match("tribe group", name, rows) for name in _names(value)]


def _corporations(value: str) -> list[EveCorporation]:
    found = []
    for name in _names(value):
        rows = EveCorporation.objects.filter(name__icontains=name)
        if name.isascii() and name.isdigit():
            rows = EveCorporation.objects.filter(corporation_id=int(name))
        found.append(
            one_match(
                "corporation",
                name,
                {
                    str(row.corporation_id): (row.name, row)
                    for row in rows.order_by("name")[:MOST_MATCHES]
                },
            )
        )
    return found


def _pilots(value: str) -> list[EveCharacter]:
    found = []
    known = EveCharacter.objects.filter(
        user__isnull=False, user__is_active=True
    )
    for name in _names(value):
        rows = known.filter(character_name__iexact=name)
        if name.isascii() and name.isdigit():
            rows = known.filter(character_id=int(name))
        elif not rows.exists() and len(name) >= 3:
            rows = known.filter(character_name__icontains=name)
        found.append(
            one_match(
                "pilot",
                name,
                {
                    str(row.character_id): (row.character_name, row)
                    for row in rows.order_by("character_name")[:MOST_MATCHES]
                },
            )
        )
    return found


def _plan_invite(user, args: dict) -> Plan:
    fleet = seen_fleet(user, args["fleet_id"])
    if not can_manage_invites(user, fleet):
        raise SiteRefused(NOT_THE_FC)
    _not_over(fleet)
    groups = _groups(args.get("groups", ""))
    corporations = _corporations(args.get("corporations", ""))
    pilots = _pilots(args.get("pilots", ""))
    new_pilots = args.get("new_pilots")
    who = [
        *(f"{group.tribe.name} / {group.name}" for group in groups),
        *(corporation.name for corporation in corporations),
        *(pilot.character_name for pilot in pilots),
        *([NEW_PILOTS[new_pilots]] if new_pilots else []),
    ]
    if not who:
        raise misfit(
            "invite needs groups, corporations, pilots or new_pilots."
        )
    note = args.get("note", "").strip()
    payload = WaveRequest(
        tribe_group_ids=[group.pk for group in groups],
        corporation_ids=[c.corporation_id for c in corporations],
        user_ids=sorted({pilot.user_id for pilot in pilots}),
        onboarding=[new_pilots] if new_pilots else [],
        note=note,
    )
    reach = site_calls.call(
        user, post_wave_preview, fleet_id=fleet.pk, payload=payload
    )
    if not reach["new"]:
        raise SiteRefused(
            "Nobody new would get this: they are invited already, turned "
            "invites off, had one this week or play in another timezone."
        )
    if reach["new"] > MAX_WAVE_SIZE:
        raise SiteRefused(
            f"One send can reach at most {MAX_WAVE_SIZE} players, and this "
            f"would reach {reach['new']}. Name fewer groups."
        )
    zones = (
        ". From groups, corporations and new pilots, only those who play in "
        "the fleet's timezones"
        if groups or corporations or new_pilots
        else ""
    )
    return Plan(
        target=f"Invites to fleet {fleet.pk}",
        # The number moves with the roster, so the page checks it again.
        before=(
            f"{reach['new']} of them not invited yet, "
            f"{reach['will_dm']} with Discord"
        ),
        after=(
            f"a Discord message to {_listed(who)}{zones}. Note: {f'“{note}”' if note else 'none'}"
        ),
        save=lambda: site_calls.call(
            user, post_wave, fleet_id=fleet.pk, payload=payload
        ),
        now=lambda: "",
        text=note,
        about={
            "skipped": {
                "invited_already": reach["already_invited"],
                "other_timezones": reach["other_timezones"],
                "invites_off": reach["opted_out"],
                "invited_elsewhere_this_week": reach["capped"],
            }
        },
    )


def _plan_remind(user, args: dict) -> Plan:
    fleet = led_fleet(user, args["fleet_id"])
    if not live_instance(fleet):
        raise SiteRefused("Fleet is not being tracked")
    missing = len(missing_signups(fleet))
    if not missing:
        raise SiteRefused("Everyone who signed up is in fleet")
    return Plan(
        target=f"Reminder for fleet {fleet.pk}",
        before="not sent by this request",
        after=(
            "a Discord message to every pilot who signed up and isn't in "
            "fleet when this is approved"
        ),
        save=lambda: site_calls.call(
            user, nudge_fleet_missing_signups, fleet_id=fleet.pk
        ),
        now=lambda: "",
        about={"characters_missing_now": missing},
    )


PING_PLANS = {
    "pre_ping": _plan_pre_ping,
    "invite": _plan_invite,
    "remind": _plan_remind,
}


def _plan_ping(user, args: dict) -> Plan:
    return PING_PLANS[args["action"]](user, args)


# The after action report --------------------------------------------------

REPORT = {
    "post": Action(
        (
            "Has the pilot read the whole report?",
            "How do you know that what it says happened?",
        ),
        approver=THE_PILOT,
    )
}
REPORT_PARTS = {
    "title": "Title",
    "prologue": "Prologue",
    "moments": "What happened",
    "went_well": "Went well",
    "next_time": "Next time",
    "closing": "Closing",
}
_MOMENT = re.compile(r"([01]\d|2[0-3]):([0-5]\d)\s+(\S.*)")


def _lines(value: str) -> list[str]:
    return [line for row in value.splitlines() if (line := row.strip())]


def _moments(aar, args: dict) -> list[dict]:
    """The report's moments. The site fills in the form-up and each fight:
    a line with the time of one says what happened then."""
    rows = [
        {**row, "auto": bool(row["label"])}
        for row in reports.current_moments(aar)
    ]
    if "moments" not in args:
        return rows
    happened: dict[str, list[str]] = {}
    for line in _lines(args["moments"]):
        found = _MOMENT.fullmatch(line)
        if not found:
            raise misfit(
                "moments takes one moment a line, with its EVE time first, "
                f"such as 19:22 Warped to the sun, not “{line[:60]}”."
            )
        happened.setdefault(line[:5], []).append(found[3])
    kept = []
    for row in rows:
        if row["auto"]:
            waiting = happened.get(row["time"])
            kept.append({**row, "text": waiting.pop(0) if waiting else ""})
    return kept + [
        {"at": "", "time": time, "text": words, "auto": False}
        for time, texts in happened.items()
        for words in texts
    ]


def _report_words(report: dict, whole=lambda name: True) -> str:
    """The report, as its approver reads it before it is posted. A part
    someone else wrote (``whole`` says no) is only named by its length."""
    # The site's own numbers move while killmails arrive, so they aren't here.
    moments = [
        f"{row['time']} {row['text']}"
        for row in sorted(report["moments"], key=lambda row: row["time"])
        if row["text"]
    ]
    parts = {
        "title": report["title"],
        "prologue": report["prologue"],
        "moments": "\n".join(moments),
        "went_well": "; ".join(report["went_well"]),
        "next_time": "; ".join(report["next_time"]),
        "closing": report["closing"],
    }
    return (
        "\n".join(
            f"{REPORT_PARTS[name]}: "
            f"{words if whole(name) else said(words, False)}"
            for name, words in parts.items()
            if words
        )
        or "nothing written"
    )


def _plan_report(user, args: dict) -> Plan:
    fleet = led_fleet(user, args["fleet_id"])
    if reason := reports.refusal(fleet):
        raise SiteRefused(reason)
    aar = reports.draft(fleet)
    mine = aar.updated_by_id in (None, user.pk)
    now = {
        "title": aar.title,
        "prologue": aar.prologue,
        "moments": _moments(aar, {}),
        "went_well": list(aar.went_well),
        "next_time": list(aar.next_time),
        "closing": aar.closing,
    }
    new = {
        **now,
        **{
            name: args[name].strip()
            for name in ("title", "prologue", "closing")
            if name in args
        },
        **{
            name: _lines(args[name])
            for name in ("went_well", "next_time")
            if name in args
        },
        "moments": _moments(aar, args),
    }
    new["title"] = " ".join(new["title"].split()) or reports.default_title(
        fleet
    )
    if not new["prologue"]:
        raise misfit(
            "A report needs a prologue: what the fleet set out to do."
        )
    images = aar.images.filter(attached=True) if aar.pk else []
    try:
        payload = FleetAarRequest(
            **new, image_ids=[image.pk for image in images], post=True
        )
    except ValueError as e:
        raise misfit(
            "went_well and next_time take 30 lines of 500 characters, and "
            "moments 60 lines of 2,000."
        ) from e
    if reports.site_only(fleet):
        where = "on the fleet's page only"
    elif aar.thread_id:
        where = "on the fleet's page, and its #aars thread is edited"
    else:
        where = "on the fleet's page and in #aars"
    return Plan(
        target=f"After action report of fleet {fleet.pk}",
        before=(
            f"{'posted' if aar.posted_at else 'not posted'}: "
            f"{_report_words(now, lambda name: mine)}"
        ),
        after=f"{where}\n{_report_words(new, lambda n: mine or n in args)}",
        save=lambda: site_calls.call(
            user, put_fleet_aar, fleet_id=fleet.pk, payload=payload
        ),
        now=lambda: "",
        text="\n".join(args[name] for name in REPORT_PARTS if name in args),
    )


# Cancelling ---------------------------------------------------------------

CANCEL = {
    "cancel": Action(
        (
            "Is this the fleet the pilot means?",
            "Does the pilot know that everyone who signed up is told?",
        ),
        approver=THE_PILOT,
    )
}


def _plan_cancel(user, args: dict) -> Plan:
    fleet = led_fleet(user, args["fleet_id"])
    if fleet.status != "pending":
        raise SiteRefused(
            "Only a fleet that hasn't started is cancelled with an "
            "assistant. Close a fleet that is out on the site."
        )
    if fleet.location is None:
        raise SiteRefused("This fleet has no form-up: cancel it on the site.")
    payload = UpdateEveFleetRequest(status="cancelled")
    _passes(
        _payload_for(site_calls.site_request(user, "PATCH"), fleet, payload)
    )
    return Plan(
        target=f"Fleet {fleet.pk}",
        before="scheduled. "
        + _described(
            fleet,
            fleet.created_by_id == user.pk,
            ("type", "start", "objective", "audience"),
        ),
        after=(
            "cancelled, and every pilot who signed up gets a Discord message"
        ),
        save=lambda: site_calls.call(
            user, update_fleet, fleet_id=fleet.pk, payload=payload
        ),
        now=lambda: "",
        old={"status": fleet.status},
        about={"pilots_signed_up_now": len(ship_picker_users(fleet))},
    )


# Outside calendars --------------------------------------------------------

_FEED = "Is this the calendar's own address, and who gave it?"
FEEDS = {
    "add": Action((_FEED,), approver=FLEET_COMMANDERS),
    "edit": Action(
        ("Is this the calendar the pilot means?",), approver=FLEET_COMMANDERS
    ),
    "turn_on": Action(
        ("Does the pilot know its fleets go on our schedule?",),
        approver=FLEET_COMMANDERS,
    ),
    "turn_off": Action(
        ("Is this the calendar the pilot means?",), approver=FLEET_COMMANDERS
    ),
}


def _feed_words(feed: NpsiEventSource) -> str:
    audience = feed.default_audience
    return (
        f"{feed.name}, {'on' if feed.enabled else 'off'}; address: "
        f"{feed.feed_url}; FC when a fleet names none: "
        f"{feed.fc_character_name}; for: "
        f"{audience.name if audience else 'no audience'}"
    )


def _feed_fields(args: dict) -> dict:
    fields = {
        field: args[name].strip()
        for name, field in (
            ("name", "name"),
            ("address", "feed_url"),
            ("fc", "fc_character_name"),
        )
        if name in args
    }
    if any(not value for value in fields.values()):
        raise misfit("name, address and fc can't be empty.")
    if "feed_url" in fields and not public_feed_url(fields["feed_url"]):
        raise SiteRefused("Enter a public http(s) feed URL.")
    if "audience" in args:
        audience = None
        if args["audience"].strip().casefold() != "none":
            audience = one_match(
                "audience",
                args["audience"],
                {
                    str(row.pk): (row.name, row)
                    for row in EveFleetAudience.objects.filter(hidden=False)
                },
            )
        fields["default_audience_id"] = audience.pk if audience else None
    return fields


def _plan_feed(user, args: dict) -> Plan:
    if not manages_feeds(user):
        raise SiteRefused(FEED_FORBIDDEN)
    verb = args["action"]
    if verb == "add":
        for name in ("name", "address", "fc"):
            need(args, name, "add")
        fields = _feed_fields(args)
        feed, before = NpsiEventSource(enabled=True), "not on the site"
    else:
        feed = one_match(
            "calendar",
            need(args, "calendar", verb),
            {
                str(row.pk): (row.name, row)
                for row in NpsiEventSource.objects.select_related(
                    "default_audience"
                )
            },
        )
        before = _feed_words(feed)
        fields = _feed_fields(args)
        if verb == "edit" and not fields:
            raise misfit("edit needs name, address, fc or audience.")
        if verb != "edit":
            if fields:
                raise misfit(f"{verb} takes calendar only.")
            fields = {"enabled": verb == "turn_on"}
    name = fields.get("name", feed.name)
    if NpsiEventSource.objects.filter(name=name).exclude(pk=feed.pk).exists():
        raise SiteRefused("A source with that name exists.")
    target = f"Outside calendar {name if verb == 'add' else feed.name}"
    old = {field: getattr(feed, field) for field in fields if feed.pk}
    for field, value in fields.items():
        setattr(feed, field, value)

    def save():
        if verb == "add":
            site_calls.call(
                user, post_npsi_source, payload=NpsiSourceCreate(**fields)
            )
        else:
            site_calls.call(
                user,
                patch_npsi_source,
                source_id=feed.pk,
                payload=NpsiSourcePatch(**fields),
            )

    return Plan(
        target=target,
        before=before,
        after=_feed_words(feed),
        save=save,
        now=lambda: "",
        text=fields.get("name", ""),
        old=old,
    )


# The tools ----------------------------------------------------------------

REQUEST_TOOLS = (
    ChangeTool(
        "send_fleet_ping",
        AgentArea.FLEETS,
        "Ask to message pilots about a fleet. pre_ping: the fleet's ping in "
        "its Discord channel, before it starts. invite: a Discord message to "
        "groups, corporations or pilots. remind: a message to those who "
        "signed up and aren't in fleet. The pilot approves it on the site.",
        {
            "fleet_id": FLEET_ID,
            "action": choice_of("What to send.", PINGS),
            "groups": text(
                "For invite: tribe groups by name, with commas between.", 500
            ),
            "corporations": text(
                "For invite: corporations by name, with commas between.", 500
            ),
            "pilots": text(
                "For invite: characters by name, with commas between.", 1000
            ),
            "new_pilots": choice_of(
                "For invite: new pilots who need a fleet.", NEW_PILOTS
            ),
            "note": text("For invite: a line from the FC.", 300),
        },
        ("fleet_id", "action"),
        "action",
        PINGS,
        _plan_ping,
        ("fleet_id", "action"),
    ),
    ChangeTool(
        "write_fleet_report",
        AgentArea.FLEETS,
        "Ask to post a past fleet's after action report, or to change the "
        "one it has. What you leave out stays as it is, screenshots and "
        "battle report too. get_fleet, section report_draft, has what is "
        "written and the times the site filled in. The pilot approves it on "
        "the site, and the bot posts it.",
        {
            "fleet_id": FLEET_ID,
            "action": choice_of("What to do.", REPORT),
            "title": text("Its title.", 100),
            "prologue": text("What the fleet set out to do.", 6000),
            "moments": text(
                "What happened, one moment a line with its EVE time first: "
                "19:22 Warped to the sun.",
                12_000,
            ),
            "went_well": text("What went well, one a line.", 6000),
            "next_time": text("What to do better, one a line.", 6000),
            "closing": text("The last words.", 6000),
        },
        ("fleet_id", "action"),
        "action",
        REPORT,
        _plan_report,
        ("fleet_id",),
    ),
    ChangeTool(
        "cancel_fleet",
        AgentArea.FLEETS,
        "Ask to cancel a fleet that hasn't started. The pilot approves it on "
        "the site, and everyone who signed up is told.",
        {
            "fleet_id": FLEET_ID,
            "action": choice_of("What to do.", CANCEL),
        },
        ("fleet_id", "action"),
        "action",
        CANCEL,
        _plan_cancel,
        ("fleet_id",),
    ),
    ChangeTool(
        "change_fleet_feed",
        AgentArea.FLEETS,
        "Ask to add an outside calendar whose fleets go on our schedule, "
        "change one, or turn it on or off. The Fleet Commanders chiefs "
        "approve it.",
        {
            "action": choice_of("What to do.", FEEDS),
            "calendar": text("For all but add: the calendar, by name.", 100),
            "name": text("Its name.", 100),
            "address": text("The feed's public http(s) address.", 500),
            "fc": text("The FC's character, when a fleet names none.", 100),
            "audience": text("Who its fleets are for, or none.", 100),
        },
        ("action",),
        "action",
        FEEDS,
        _plan_feed,
        ("action", "calendar", "name"),
    ),
)
