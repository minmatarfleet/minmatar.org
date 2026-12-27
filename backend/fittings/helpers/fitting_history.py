"""A fitting's history for its History tab (GET /api/fittings/{id}/changes):
one row per person and day, with module swaps instead of fit text.

Anyone may read it, signed out too (BearThatCares, 2026-12-27). It names
people by their main character only, never by username, and says nothing
about who approved a change. The versions it reads are explained in
docs/fittings.md, "Change history"."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timezone as dt_timezone

from django.contrib.admin.models import LogEntry
from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType
from eveuniverse.models import EveType

from eveonline.helpers.characters.identity import primary_refs_for_users
from fittings.eft import EftItem, parse_eft_items
from fittings.models import ChangeRevision, EveFitting, RevisionSource
from fittings.revisions import ASSISTANT_NOTE, FITTING, LEGACY_MATCH
from fleets.helpers.eft_items import module_slots_for

# The first day an edit kept the state it replaced.
HISTORY_BEGAN = date(2026, 4, 5)

# What a pilot flying the fit notices. Tags, other names, pods, module swaps,
# skill corrections and catalog fields are on the edit page only.
SHOWN_FIELDS = ("name", "description", "eft_format", "refits")

_DRONE_CATEGORIES = {18, 87}  # drones and fighters
_DRONES = "drones"
_CARGO = "cargo"
_SLOT_ORDER = (
    "high",
    "mid",
    "low",
    "rig",
    "subsystem",
    "service",
    "",  # a module the universe data doesn't know
)


@dataclass
class _Universe:
    types: dict[str, EveType]
    slots: dict[str, str]

    def group(self, name: str) -> str:
        eve_type = self.types.get(name)
        return eve_type.eve_group.name if eve_type else name

    def is_drone(self, name: str) -> bool:
        eve_type = self.types.get(name)
        return (
            eve_type is not None
            and eve_type.eve_group.eve_category_id in _DRONE_CATEGORIES
        )


@dataclass
class _Run:
    """Versions in a row by one person on one day."""

    day: date
    user_id: int | None
    before: dict
    after: dict
    notes: list[str]


# What changed --------------------------------------------------------------


def _item(name: str | None, count: int, universe: _Universe) -> dict | None:
    if name is None:
        return None
    eve_type = universe.types.get(name)
    return {
        "type_id": eve_type.id if eve_type else None,
        "name": name,
        "count": count,
    }


def _module_swaps(old: Counter, new: Counter, universe: _Universe) -> list:
    """(old name, new name, count) in one slot: modules of the same group
    first, then what is left in order. None is an empty slot."""
    removed, added = old - new, new - old
    swaps = []
    for same_group in (True, False):
        for before in removed:
            for after in added:
                count = min(removed[before], added[after])
                if count and (
                    not same_group
                    or universe.group(before) == universe.group(after)
                ):
                    swaps.append((before, after, count))
                    removed[before] -= count
                    added[after] -= count
    swaps += [(None, name, count) for name, count in added.items() if count]
    swaps += [(name, None, count) for name, count in removed.items() if count]
    return swaps


def _stack_swaps(old: Counter, new: Counter, universe: _Universe) -> list:
    """(old name, new name, old count, new count) of drones or cargo: a
    stack that grew or shrank, or one replaced by another of its group."""
    swaps = [
        (name, name, old[name], new[name])
        for name in new
        if name in old and old[name] != new[name]
    ]
    gone = [name for name in old if name not in new]
    for name in new:
        if name in old:
            continue
        match = next(
            (g for g in gone if universe.group(g) == universe.group(name)),
            None,
        )
        if match is not None:
            gone.remove(match)
        swaps.append((match, name, old.get(match, 0), new[name]))
    swaps += [(name, None, old[name], 0) for name in gone]
    return swaps


def _charge_swaps(
    old: list[EftItem], new: list[EftItem], universe: _Universe
) -> list:
    """Other ammo or scripts loaded in modules that stayed."""

    def loaded(items) -> dict[str, Counter]:
        charges = defaultdict(Counter)
        for item in items:
            if not item.stacked:
                charges[item.name][item.charge] += 1
        return charges

    before, after = loaded(old), loaded(new)
    changed = Counter()
    for name in after:
        if before.get(name, Counter()).total() == after[name].total():
            changed.update(
                {
                    (was, now): count
                    for was, now, count in _module_swaps(
                        before[name], after[name], universe
                    )
                }
            )
    return [(was, now, n, n) for (was, now), n in changed.items()]


def _eft_changes(old: str, new: str, universe: _Universe) -> dict:
    before, after = parse_eft_items(old), parse_eft_items(new)

    def split(items) -> dict[str, Counter]:
        places = defaultdict(Counter)
        for item in items:
            if not item.stacked:
                place = universe.slots.get(item.name, "")
            else:
                place = _DRONES if universe.is_drone(item.name) else _CARGO
            places[place][item.name] += item.quantity
        return places

    was, now = split(before), split(after)
    modules = [
        (slot, a, b, count, count)
        for slot in _SLOT_ORDER
        for a, b, count in _module_swaps(was[slot], now[slot], universe)
    ]
    modules += [
        (_DRONES, *swap)
        for swap in _stack_swaps(was[_DRONES], now[_DRONES], universe)
    ]
    cargo = _charge_swaps(before, after, universe)
    cargo += _stack_swaps(was[_CARGO], now[_CARGO], universe)
    return {
        # EVE's own names for what changed, each once, in slot order.
        "groups": list(
            dict.fromkeys(universe.group(b or a) for _, a, b, *_ in modules)
        ),
        "modules": [
            {
                "in_slot": slot != _DRONES,
                "old": _item(a, old_count, universe),
                "new": _item(b, new_count, universe),
            }
            for slot, a, b, old_count, new_count in modules
        ],
        "cargo": [
            {
                "in_slot": False,
                "old": _item(a, old_count, universe),
                "new": _item(b, new_count, universe),
            }
            for a, b, old_count, new_count in cargo
        ],
    }


def _refit_changes(old: list[dict], new: list[dict]) -> list[dict]:
    before = {row["name"]: row for row in old}
    after = {row["name"]: row for row in new}
    names = {
        "added": after.keys() - before.keys(),
        "changed": {
            name
            for name in after.keys() & before.keys()
            if before[name] != after[name]
        },
        "removed": before.keys() - after.keys(),
    }
    return [
        {"name": name, "change": change}
        for change, changed in names.items()
        for name in sorted(changed)
    ]


def _description_change(old: str, new: str) -> str | None:
    if (old or "").strip() == (new or "").strip():
        return None
    return "changed" if (new or "").strip() else "removed"


def _changes(before: dict, after: dict, universe: _Universe) -> dict | None:
    """None when nothing a pilot would notice changed."""
    changes = {
        "new_name": (
            after["name"] if after["name"] != before["name"] else None
        ),
        "description": _description_change(
            before["description"], after["description"]
        ),
        "refits": _refit_changes(before["refits"], after["refits"]),
        **_eft_changes(before["eft_format"], after["eft_format"], universe),
    }
    return changes if any(changes.values()) else None


# Who and when ---------------------------------------------------------------


def _admin_log(fitting_id: int, revisions) -> dict[int, int]:
    """{version number: user id} for older versions nobody was recorded for,
    from the Django admin's own log at the same moment."""
    unnamed = [
        revision
        for revision in revisions
        if revision.source == RevisionSource.LEGACY
        and not revision.actor_id
        and not revision.proposed_by_name
    ]
    if not unnamed:
        return {}
    entries = list(
        LogEntry.objects.filter(
            content_type=ContentType.objects.get_for_model(EveFitting),
            object_id=str(fitting_id),
        ).values_list("action_time", "user_id")
    )
    found = {}
    for revision in unnamed:
        near = [
            (abs(at - revision.created_at), user_id)
            for at, user_id in entries
            if abs(at - revision.created_at) <= LEGACY_MATCH
        ]
        if near:
            found[revision.number] = min(near)[1]
    return found


def _authors(fitting_id: int, revisions) -> dict[int, int | None]:
    """{version number: user id}: who asked for the change, else who made it."""
    proposers = dict(
        User.objects.filter(
            username__in={r.proposed_by_name for r in revisions} - {""}
        ).values_list("username", "pk")
    )
    logged = _admin_log(fitting_id, revisions)
    return {
        # A proposer who is gone isn't replaced by whoever approved it.
        r.number: (
            proposers.get(r.proposed_by_name)
            if r.proposed_by_name
            else r.actor_id or logged.get(r.number)
        )
        for r in revisions
    }


def _states(revisions) -> list[dict]:
    """The shown fields of each version, oldest first. A field a version
    didn't record yet has the first value known after it: no change."""
    states, known = [], {"refits": []}
    for revision in reversed(revisions):
        known = {
            **known,
            **{
                field: revision.snapshot[field]
                for field in SHOWN_FIELDS
                if field in revision.snapshot
            },
        }
        states.append(known)
    return states[::-1]


def _day(at: datetime) -> date:
    return at.astimezone(dt_timezone.utc).date()


def _runs(fitting_id: int, revisions) -> list[_Run]:
    authors = _authors(fitting_id, revisions)
    states = _states(revisions)
    runs: list[_Run] = []
    for revision, before, after in zip(revisions[1:], states, states[1:]):
        if before == after:
            continue
        day, user_id = _day(revision.created_at), authors[revision.number]
        last = runs[-1] if runs else None
        if last is None or (last.day, last.user_id) != (day, user_id):
            last = _Run(day, user_id, before, after, [])
            runs.append(last)
        last.after = after
        note = revision.note.strip()
        if note and note not in (ASSISTANT_NOTE, *last.notes):
            last.notes.append(note)
    return runs


def _universe(runs: list[_Run]) -> _Universe:
    items = [
        item
        for eft in {
            state["eft_format"]
            for run in runs
            for state in (run.before, run.after)
        }
        for item in parse_eft_items(eft)
    ]
    names = {item.name for item in items}
    names |= {item.charge for item in items if item.charge}
    types = {
        eve_type.name: eve_type
        for eve_type in EveType.objects.filter(name__in=names).select_related(
            "eve_group"
        )
    }
    slots = module_slots_for({item.name for item in items if not item.stacked})
    return _Universe(types, slots)


def fitting_history(fitting: EveFitting) -> dict:
    """Newest first. It only reads: the hourly check brings a history up to
    date, not a visitor opening the page."""
    revisions = list(
        ChangeRevision.objects.filter(
            kind=FITTING, object_id=fitting.pk
        ).order_by("number")
    )
    runs = _runs(fitting.pk, revisions)
    universe = _universe(runs)
    mains = primary_refs_for_users(
        run.user_id for run in runs if run.user_id is not None
    )
    rows = []
    for run in reversed(runs):
        changes = _changes(run.before, run.after, universe)
        if changes is None:
            continue
        character_id, name = mains.get(run.user_id, (None, None))
        rows.append(
            {
                "date": run.day,
                "pilot": (
                    {"character_id": character_id, "name": name}
                    if name
                    else None
                ),
                "notes": run.notes,
                **changes,
            }
        )
    return {
        "changes": rows,
        "kept_since": (
            HISTORY_BEGAN if _day(fitting.created_at) < HISTORY_BEGAN else None
        ),
    }
