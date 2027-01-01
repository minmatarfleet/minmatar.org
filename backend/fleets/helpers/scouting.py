"""Scouting a fleet's FC asks Recon for (docs/fleets/scouting.md).

The FC names locations or alliances, a Recon pilot takes one and sends the
Local list they see. Endpoints turn a ``ScoutError`` into its status.
"""

from __future__ import annotations

import logging
from collections import Counter
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from discord.outbox import on_commit_enqueue
from eveonline.constants import MINMATAR_FACTION_ID, MINMATAR_FLEET_ALLIANCE_ID
from fleets.helpers.fc_rights import is_fleet_fc
from fleets.helpers.scouted_capitals import count_capitals, hull_counts
from fleets.helpers.scouting_options import (
    NoAnswer,
    Option,
    find,
    option_for_key,
    sees_capitals,
)
from fleets.helpers.visibility import alliance_fleets_q
from fleets.models import (
    EveFleet,
    EveFleetScoutPost,
    EveFleetScoutReport,
    EveFleetScoutRequest,
)
from groups.helpers.feature_access import can_use_feature
from intel.affiliations.resolve import bloc_for, bloc_map
from intel.constants import INTEL_SCOUTS_CODE
from intel.models import IntelBloc, IntelEntity
from intel.services.local import FRIENDLY, HOSTILE, NEUTRAL, summarize_local
from intel.services.paste import DSCAN, PasteError, detect_kind, parse_local
from intel.services.systems import resolve_system
from tribes.models import TribeGroup

logger = logging.getLogger(__name__)

SCOUT_FEATURE = "intel.tasks"
STRATEGIC_FEATURE = "fleets.manage_any"

# A fleet nobody closed stops asking a day after it formed up.
FORGOTTEN = timedelta(hours=24)
MAX_REQUESTS = 50
MAX_NOTE = 500
# Rows a card has room for; everyone is on the pilot list.
MAX_GROUPS = 12

# As the site names them (``capital_intel.hull`` in its words).
HULL_NAMES = {
    485: "Dreads",
    4594: "Lancers",
    547: "Carriers",
    1538: "FAX",
    659: "Supers",
    30: "Titans",
}

GONE = "The FC took this request back."


class ScoutError(ValueError):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code


def can_scout(user) -> bool:
    return can_use_feature(user, SCOUT_FEATURE)


def can_ask(user, fleet: EveFleet) -> bool:
    """The fleet's own FC and Strategic FCs."""
    return is_fleet_fc(user, fleet) or can_use_feature(user, STRATEGIC_FEATURE)


def is_over(fleet: EveFleet) -> bool:
    return (
        fleet.status in ("complete", "cancelled")
        or fleet.start_time < timezone.now() - FORGOTTEN
    )


def running_fleets():
    """The fleets ``is_over`` says no to."""
    return EveFleet.objects.exclude(
        status__in=("complete", "cancelled")
    ).filter(start_time__gte=timezone.now() - FORGOTTEN)


def _check_running(fleet: EveFleet) -> None:
    if is_over(fleet):
        raise ScoutError(409, "This fleet is over.")


# Telling Recon


def recon_group() -> TribeGroup | None:
    return (
        TribeGroup.objects.filter(code=INTEL_SCOUTS_CODE, is_active=True)
        .select_related("tribe")
        .first()
    )


def silence(fleet: EveFleet) -> str:
    """Why Recon isn't told about this fleet's requests, "" when it is:
    "hidden" (a private or members-only fleet) or "no_channel"."""
    if not EveFleet.objects.filter(alliance_fleets_q(), pk=fleet.pk).exists():
        return "hidden"
    group = recon_group()
    if group is None or not group.effective_discord_channel_id:
        return "no_channel"
    return ""


def _tell_recon(fleet: EveFleet, ping: bool) -> None:
    """Something was asked: the fleet's post goes up, or is edited. A ping
    moves it to the bottom of the channel, since an edit notifies nobody."""
    # A post that couldn't be sent, or was of a fleet that ended, starts
    # again with the next ask.
    fields = {"failed": False, "closed": False}
    if ping and not silence(fleet):
        fields |= {"ping_due_at": timezone.now(), "ping_reminds": False}
    EveFleetScoutPost.objects.update_or_create(
        eve_fleet=fleet, defaults=fields
    )
    _update_post(fleet)


def _update_post(fleet: EveFleet) -> None:
    # Imported here: the tasks import fleet helpers.
    # pylint: disable-next=import-outside-toplevel
    from fleets.tasks import sync_scout_post

    on_commit_enqueue(sync_scout_post, (fleet.pk,), "scouting post")


# The FC


@transaction.atomic
def ask(
    user, fleet: EveFleet, keys: list[str], other: str, ping: bool
) -> list[EveFleetScoutRequest]:
    """Ask for what was picked (``keys``) and typed (``other``)."""
    if not can_ask(user, fleet):
        raise ScoutError(403, "Only the FC can ask for scouting.")
    _check_running(fleet)
    options: list[Option] = []
    for key in keys:
        option = option_for_key(user, fleet, key)
        if option is None:
            raise ScoutError(400, "That can't be scouted any more.")
        options.append(option)
    if other.strip():
        options += _typed(other)
    if not options:
        raise ScoutError(400, "Pick a location or group.")

    # Two asks at once would both pass the limit and race for a system.
    EveFleet.objects.select_for_update().get(pk=fleet.pk)
    existing = list(
        fleet.scout_requests.values_list(
            "solar_system_id", "alliance_id", "count_capitals"
        )
    )
    created = []
    for option in options:
        if option.target in existing:
            continue
        existing.append(option.target)
        created.append(
            EveFleetScoutRequest.objects.create(
                eve_fleet=fleet,
                solar_system_id=option.solar_system_id,
                alliance_id=option.alliance_id,
                count_capitals=option.count_capitals,
                name=option.name,
                timer=option.timer,
                structure=option.structure,
                created_by=user,
            )
        )
    if not created:
        raise ScoutError(409, "You already asked for that.")
    if len(existing) > MAX_REQUESTS:
        raise ScoutError(400, f"A fleet can ask for {MAX_REQUESTS} at most.")
    _tell_recon(fleet, ping)
    return created


def _typed(text: str) -> list[Option]:
    """One name, or several with commas (an alliance may have one in its
    own name)."""
    names = [name for name in text.split(",") if name.strip()]
    try:
        whole = find(text)
    except NoAnswer as error:
        if len(names) < 2:
            raise _not_looked_up(text) from error
        whole = None
    if whole is not None:
        return [whole]
    found = []
    for name in names:
        try:
            option = find(name) if len(names) > 1 else None
        except NoAnswer as error:
            raise _not_looked_up(name) from error
        if option is None:
            raise ScoutError(
                400,
                f'We don\'t know a system or alliance named "{name.strip()}".',
            )
        found.append(option)
    return found


def _not_looked_up(name: str) -> ScoutError:
    return ScoutError(
        400, f'EVE didn\'t answer about "{name.strip()}". Try again.'
    )


@transaction.atomic
def take_back(user, fleet: EveFleet, request_id: int) -> None:
    if not can_ask(user, fleet):
        raise ScoutError(403, "Only the FC can take this back.")
    request = _locked(fleet, request_id)
    if request.reports.exists():
        raise ScoutError(409, "Recon already reported on this.")
    request.delete()
    _update_post(fleet)


# The scout


def _locked(fleet: EveFleet, request_id: int) -> EveFleetScoutRequest:
    request = (
        fleet.scout_requests.select_for_update().filter(pk=request_id).first()
    )
    if request is None:
        raise ScoutError(404, GONE)
    return request


@transaction.atomic
def take(user, fleet: EveFleet, request_id: int) -> None:
    if not can_scout(user):
        raise ScoutError(403, "Only Recon can take this.")
    _check_running(fleet)
    request = _locked(fleet, request_id)
    _check_capitals(user, request)
    if request.taken_by_id not in (None, user.pk):
        raise ScoutError(409, "Someone already took this.")
    _hold(request, user)
    _update_post(fleet)


def _check_capitals(user, request: EveFleetScoutRequest) -> None:
    if request.count_capitals and not sees_capitals(user):
        raise ScoutError(404, GONE)


def _hold(request: EveFleetScoutRequest, user) -> None:
    request.taken_by = user
    request.active_at = timezone.now() if user else None
    request.save(update_fields=["taken_by", "active_at"])


def _own(user, fleet: EveFleet, request_id: int) -> EveFleetScoutRequest:
    request = _locked(fleet, request_id)
    if request.taken_by_id != user.pk:
        raise ScoutError(409, "You aren't scouting this any more.")
    return request


@transaction.atomic
def hand_back(user, fleet: EveFleet, request_id: int) -> None:
    _hold(_own(user, fleet, request_id), None)
    _update_post(fleet)


def report(
    user,
    fleet: EveFleet,
    request_id: int,
    *,
    local: str = "",
    system: str = "",
    note: str = "",
    nobody: bool = False,
) -> EveFleetScoutReport:
    """Save what the scout saw and tell the FC."""
    if not can_scout(user):
        raise ScoutError(403, "Only Recon can report on this.")
    _check_running(fleet)
    request = fleet.scout_requests.filter(pk=request_id).first()
    if request is None:
        raise ScoutError(404, GONE)
    _check_capitals(user, request)
    note = note.strip()
    if len(note) > MAX_NOTE:
        raise ScoutError(400, f"Keep the note to {MAX_NOTE} characters.")
    where = _where(request, system, nobody)
    # ESI is asked before the row is locked.
    seen = {} if nobody else _count(fleet, request, local)
    with transaction.atomic():
        request = _own(user, fleet, request_id)
        saved = EveFleetScoutReport.objects.create(
            request=request,
            user=user,
            solar_system_id=where[0],
            system_name=where[1],
            note=note,
            **seen,
        )
        _hold(request, user)
        _tell_fc(fleet, request, saved)
        _update_post(fleet)
    return saved


def _where(
    request: EveFleetScoutRequest, system: str, nobody: bool
) -> tuple[int | None, str]:
    if request.solar_system_id:
        return request.solar_system_id, request.name
    if nobody:
        return None, ""
    if not system.strip():
        raise ScoutError(400, "Say which system they are in.")
    found = resolve_system(system)
    if found is None:
        raise ScoutError(400, f'We don\'t know the system "{system.strip()}".')
    return found


def _count(fleet: EveFleet, request: EveFleetScoutRequest, local: str) -> dict:
    if not local.strip():
        raise ScoutError(400, "Paste Local first.")
    if detect_kind(local) == DSCAN:
        raise ScoutError(400, "That is a d-scan. Paste Local.")
    try:
        names = parse_local(local)
    except PasteError as error:
        raise ScoutError(400, str(error)) from error
    summary = summarize_local(names)
    seen = _sides(fleet, names, summary)
    if request.count_capitals:
        seen |= count_capitals(
            request.alliance_id, names, summary.get("characters", [])
        )
    return seen


def _sides(fleet: EveFleet, names: list[str], summary: dict) -> dict:
    """Everyone in Local, by side and group."""
    unknown = sum(
        pilot["standing"] is None for pilot in summary.get("characters", [])
    )
    # Mostly strangers means ESI answered in part: a low hostile count would
    # be good news that isn't true.
    if not summary["resolved"] or unknown * 2 > len(names):
        return {
            "pilots": len(names),
            "resolved": False,
            "characters": [
                {"id": None, "name": name, "group": "", "standing": None}
                for name in names
            ],
        }
    watched = set(
        fleet.scout_requests.filter(alliance_id__isnull=False).values_list(
            "alliance_id", flat=True
        )
    )
    blocs = bloc_map()
    friends = _friendly_blocs(blocs)
    group_names = _group_names(summary)
    sides: Counter = Counter()
    alliances: Counter = Counter()
    hostile_groups: Counter = Counter()
    characters = []
    for pilot in summary["characters"]:
        side = _side(pilot, watched, blocs, friends)
        alliance_id = pilot["alliance_id"]
        group_id = alliance_id or pilot["corporation_id"]
        # Someone ESI doesn't know is nobody's enemy yet.
        sides[side or NEUTRAL] += 1
        if alliance_id:
            alliances[alliance_id] += 1
        if side == HOSTILE and group_id:
            kind = "alliance" if alliance_id else "corporation"
            hostile_groups[(kind, group_id)] += 1
        characters.append(
            {
                "id": pilot["id"],
                "name": pilot["name"],
                "group": group_names.get(group_id, ""),
                "standing": side,
            }
        )
    return {
        "pilots": len(names),
        "hostile": sides[HOSTILE],
        "neutral": sides[NEUTRAL],
        "friendly": sides[FRIENDLY],
        "groups": [
            {
                "kind": kind,
                "id": group_id,
                "name": group_names.get(group_id)
                or f"{kind.title()} {group_id}",
                "count": count,
            }
            for (kind, group_id), count in hostile_groups.most_common(
                MAX_GROUPS
            )
        ],
        "alliances": {str(pk): count for pk, count in alliances.items()},
        # Hostiles first; the list came sorted by name.
        "characters": sorted(
            characters,
            key=lambda row: (row["standing"] != HOSTILE)
            + (row["standing"] == FRIENDLY),
        ),
    }


def _group_names(summary: dict) -> dict[int, str]:
    """The summary names only its biggest groups; intel knows most others."""
    names = {
        row["id"]: row["name"]
        for row in summary["alliances"] + summary["all_corporations"]
        if row["id"]
    }
    missing = {
        pilot["alliance_id"] or pilot["corporation_id"]
        for pilot in summary["characters"]
    } - {None, *names}
    if missing:
        names |= dict(
            IntelEntity.objects.filter(eve_id__in=missing)
            .exclude(kind=IntelEntity.Kind.CHARACTER)
            .exclude(name="")
            .values_list("eve_id", "name")
        )
    return names


def _friendly_blocs(blocs: dict) -> set[int]:
    """Our own bloc and those led from the Minmatar militia."""
    friends = set(
        IntelBloc.objects.filter(
            anchor__faction_id=MINMATAR_FACTION_ID
        ).values_list("pk", flat=True)
    )
    ours = bloc_for(alliance_id=MINMATAR_FLEET_ALLIANCE_ID, blocs=blocs)
    return friends | ({ours["id"]} if ours else set())


def _side(
    pilot: dict, watched: set[int], blocs: dict, friends: set[int]
) -> str | None:
    """Hostile: the Amarr militia, an alliance this fleet watches, and every
    group in a bloc intel tracks, except friendly blocs."""
    side = pilot["standing"]
    if side in (None, FRIENDLY, HOSTILE):
        return side
    if pilot["alliance_id"] in watched:
        return HOSTILE
    bloc = bloc_for(
        character_id=pilot["id"],
        corporation_id=pilot["corporation_id"],
        alliance_id=pilot["alliance_id"],
        blocs=blocs,
    )
    if bloc is None or bloc["id"] in friends:
        return side
    return HOSTILE


def capitals_found(
    request: EveFleetScoutRequest, report: EveFleetScoutReport
) -> int | None:
    """How many capital pilots a report found; None when nobody asked, or
    the group was nowhere to be seen."""
    if not request.count_capitals or not report.solar_system_id:
        return None
    return len(report.capitals or [])


def _tell_fc(
    fleet: EveFleet,
    request: EveFleetScoutRequest,
    saved: EveFleetScoutReport,
) -> None:
    # Imported here: the notification types import fleet helpers.
    # pylint: disable-next=import-outside-toplevel
    from notifications.service import notify_user

    if fleet.created_by_id == saved.user_id or not is_fleet_fc(
        fleet.created_by, fleet
    ):
        return
    groups = saved.groups
    if request.count_capitals:
        if not sees_capitals(fleet.created_by):
            return
        groups = [
            {"count": row["count"], "name": HULL_NAMES[row["group_id"]]}
            for row in hull_counts(saved)
        ]
    count = None
    if request.alliance_id and saved.resolved:
        count = saved.alliances.get(str(request.alliance_id), 0)
    notify_user(
        fleet.created_by,
        "fleets.scout_report",
        {
            "fleet_id": fleet.pk,
            "target": request.title,
            "watched": count,
            "system": saved.system_name,
            "pilots": saved.pilots,
            "resolved": saved.resolved,
            "hostile": saved.hostile,
            "groups": groups,
            "capitals": capitals_found(request, saved),
            "note": saved.note,
        },
        idempotency_key=f"fleet-scout-report:{saved.pk}",
    )
