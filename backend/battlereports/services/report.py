"""A battle report's sides and numbers, worked out from its snapshot
(about 300 ms of CPU at 2,000 mails, so the serializer caches it per saved
version of the report).

Sides come from ``fleets.helpers.fights.battle.assign_sides``: team 0
holds our alliance's pilots, or the most involved group when we weren't
there. A creator's saved sides (``BattleReport.sides``, any number, each
named) override the split group by group; a group the saved sides don't
name (a mail a rebuild added) stays on its automatic side, or the last
side when there are fewer saved sides.
"""

from __future__ import annotations

from collections import Counter

from eveonline.constants import (
    MINMATAR_FLEET_ALLIANCE_ID,
    MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID,
)
from fleets.helpers.fights.battle import (
    CHARACTER,
    CORPORATION,
    ALLIANCE,
    assign_sides,
    group_of,
    report_for_teams,
    side_weights,
)
from fleets.helpers.fights.rounds import parse_time

OUR_ALLIANCES = frozenset(
    {MINMATAR_FLEET_ALLIANCE_ID, MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID}
)
MAX_SIDES = 12
MAX_SIDE_NAME = 60


def _everyone(rows: list[dict]):
    """(character, group) for every victim and attacker."""
    for row in rows:
        victim = row["victim"]
        yield victim["character"], group_of(
            victim["corporation"], victim["alliance"]
        ), victim["alliance"]
        for attacker in row["attackers"]:
            yield attacker[CHARACTER], group_of(
                attacker[CORPORATION], attacker[ALLIANCE]
            ), attacker[ALLIANCE]


def anchor_characters(rows: list[dict]) -> set[int]:
    """The pilots team 0 starts from: ours, else the most involved
    group's."""
    ours = {
        character
        for character, _, alliance in _everyone(rows)
        if character and alliance in OUR_ALLIANCES
    }
    if ours or not rows:
        return ours
    _, _, involvement = side_weights(rows)
    if not involvement:
        return set()
    top = max(involvement, key=lambda g: (involvement[g], -g))
    return {
        character
        for character, group, _ in _everyone(rows)
        if character and group == top
    }


def side_teams(
    rows: list[dict], saved: list[dict] | None
) -> tuple[dict[int, int], set[int], int]:
    """({group: side index}, anchor pilots, number of sides)."""
    ours = anchor_characters(rows)
    auto, _ = assign_sides(rows, ours)
    if not saved:
        count = max([1, *auto.values()]) + 1
        return auto, ours, count
    count = len(saved)
    teams = {group: min(index, count - 1) for group, index in auto.items()}
    for index, side in enumerate(saved):
        for group in side.get("groups") or []:
            teams[int(group)] = index
    return teams, ours, count


def _auto_name(team: dict, index: int) -> str:
    groups = team["groups"]
    if not groups:
        return f"Side {chr(65 + index)}"
    return groups[0]["name"]


def _activity(rows, payload_killmails, count: int) -> list[dict]:
    minutes: dict[str, list[int]] = {}
    for row, mail in zip(rows, payload_killmails):
        minute = parse_time(row["t"]).replace(second=0, microsecond=0)
        isk = minutes.setdefault(minute.isoformat(), [0] * count)
        isk[min(mail["team"], count - 1)] += row["isk"] or 0
    return [
        {"minute": minute, "isk": isk}
        for minute, isk in sorted(minutes.items())
    ]


def report_sides(rows: list[dict], names: dict, saved: list[dict] | None):
    """(sides, killmails, systems, activity) for the payload."""
    teams, ours, count = side_teams(rows, saved)
    built = report_for_teams(rows, names, teams, ours)
    by_index = {team["index"]: team for team in built["teams"]}
    count = max(count, max(by_index, default=0) + 1)
    sides = []
    for index in range(count):
        team = by_index.get(index) or {
            "index": index,
            "ours": False,
            "totals": {
                "pilots": 0,
                "damage": 0,
                "ships_lost": 0,
                "pods_lost": 0,
                "isk_lost": 0,
                "isk_destroyed": 0,
                "efficiency": None,
            },
            "groups": [],
            "pilots": [],
        }
        name = (
            (saved[index].get("name") or "").strip()
            if saved and index < len(saved)
            else ""
        )
        sides.append(
            {
                **team,
                "ours": _has_ours(rows, team),
                "name": name or _auto_name(team, index),
            }
        )
    for side, stance in zip(sides, side_stances(rows, sides, teams)):
        side["stance"] = stance
    return (
        sides,
        built["killmails"],
        built["systems"],
        _activity(rows, built["killmails"], count),
    )


def side_stances(rows: list[dict], sides: list[dict], teams: dict) -> list:
    """ "us", "them" or "other" for each side, for the report's colors.

    "us" is the side holding Minmatar Fleet, else its associates. "them" is
    the side on the most mails against it, so allies on a side of their own
    aren't the enemy. Every side is "other" when we weren't there."""
    present = [{group["id"] for group in side["groups"]} for side in sides]
    us = next(
        (
            index
            for alliance in (
                MINMATAR_FLEET_ALLIANCE_ID,
                MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID,
            )
            for index, groups in enumerate(present)
            if alliance in groups
        ),
        None,
    )
    if us is None:
        return ["other"] * len(sides)
    against: Counter = Counter()
    for row in rows:
        victim = teams.get(
            group_of(row["victim"]["corporation"], row["victim"]["alliance"])
        )
        shooters = {
            teams.get(group_of(a[CORPORATION], a[ALLIANCE]))
            for a in row["attackers"]
        }
        if victim == us:
            against.update(shooters)
        elif us in shooters:
            against[victim] += 1
    foes = [
        index
        for index, side in enumerate(sides)
        if against[index] and not side["ours"]
    ]
    them = max(foes, key=lambda index: (against[index], -index), default=None)
    return [
        "us" if index == us else "them" if index == them else "other"
        for index in range(len(sides))
    ]


def _has_ours(rows, team) -> bool:
    return any(group["id"] in OUR_ALLIANCES for group in team["groups"])


def clean_sides(sides: list[dict], groups_present: set[int]) -> list[dict]:
    """Saved sides from a PATCH: names trimmed, unknown groups dropped, each
    group on one side. Raises ValueError for the pilot."""
    if not sides:
        raise ValueError("A report needs at least one side.")
    if len(sides) > MAX_SIDES:
        raise ValueError(f"A report can have {MAX_SIDES} sides at most.")
    seen: set[int] = set()
    cleaned = []
    for side in sides:
        name = (side.get("name") or "").strip()[:MAX_SIDE_NAME]
        groups = []
        for group in side.get("groups") or []:
            group = int(group)
            if group in groups_present and group not in seen:
                seen.add(group)
                groups.append(group)
        cleaned.append({"name": name, "groups": groups})
    return cleaned


def move_group(
    rows: list[dict],
    names: dict,
    saved: list[dict] | None,
    group: int,
    side: int,
) -> list[dict]:
    """Saved sides with ``group`` on side ``side`` and every other group
    where the report shows it now. Moving from the automatic split saves
    it, with the automatic names left blank so they stay automatic.
    Raises ValueError for the pilot."""
    if group not in group_ids(rows):
        raise ValueError("That group isn't in this report.")
    sides, _, _, _ = report_sides(rows, names, saved)
    if not 0 <= side < len(sides):
        raise ValueError("Pick one of the report's sides.")
    current = [
        {
            "name": (
                (saved[index].get("name") or "")
                if saved and index < len(saved)
                else ""
            ),
            "groups": [g["id"] for g in entry["groups"] if g["id"] != group],
        }
        for index, entry in enumerate(sides)
    ]
    current[side]["groups"].append(group)
    return clean_sides(current, group_ids(rows))


def group_ids(rows: list[dict]) -> set[int]:
    return {group for _, group, _ in _everyone(rows) if group}


def pilot_count(rows: list[dict]) -> int:
    return len(Counter(c for c, _, _ in _everyone(rows) if c))
