"""Saving one thing we know about a group, and showing it."""

from __future__ import annotations

import re
from itertools import chain

from django.db import transaction
from django.utils import timezone

from discord.models import DiscordUser
from eveonline.client import EsiClient
from eveonline.helpers.characters.identity import (
    primary_characters_for_users,
)
from eveonline.models import EveCharacter
from eveuniverse.models import EveSolarSystem, EveType
from intel.models import IntelEntity, IntelRecord
from intel.services.fixtures import load_map, load_types
from intel.services.paste import PasteError, parse_dscan
from intel.services.ships import hull_list, summarize_dscan, type_info
from intel.standings.access import Viewer, can_change
from intel.standings.agreements import ended_on, groups_in
from intel.standings.groups import EsiUnavailable, entity_for, is_us
from intel.standings.members import group_refs, joined_problem, logos_of
from intel.standings.promises import any_promised, read_promises, together
from intel.standings.structures import STRUCTURE_TYPES

Kind = IntelRecord.Kind
PLACED = (Kind.STRUCTURE, Kind.STAGING, Kind.SHIP_CACHE)
SHIP_CATEGORY = 6
MAX_HULLS = 60
MAX_COUNT = 100_000
# "40 Abaddon", "40x Abaddon", "Abaddon x40", "Abaddon 40" and "Abaddon".
COUNT_FIRST = re.compile(r"^([\d,]+)\s*x?\s+(.+)$", re.IGNORECASE)
COUNT_LAST = re.compile(r"^(.+?)\s+x?\s*([\d,]+)$", re.IGNORECASE)


class RecordError(ValueError):
    """What the pilot typed can't be saved; the message says why."""


def _line(value: str, limit: int) -> str:
    return " ".join((value or "").split())[:limit]


def _ship_ids(names: set[str]) -> dict[str, int]:
    """lower-case name -> type id, for ships only."""
    wanted = {name.lower() for name in names}
    found = {
        row[0].lower(): int(type_id)
        for type_id, row in load_types().items()
        if row[0].lower() in wanted and row[2] == SHIP_CATEGORY
    }
    if missing := wanted - found.keys():
        found.update(
            {
                name.lower(): int(type_id)
                for type_id, name in EveType.objects.filter(
                    name__in=missing,
                    eve_group__eve_category_id=SHIP_CATEGORY,
                ).values_list("id", "name")
            }
        )
    return found


def _typed_line(line: str) -> tuple[str, int]:
    if match := COUNT_FIRST.match(line):
        count, name = match.groups()
    elif match := COUNT_LAST.match(line):
        name, count = match.groups()
    else:
        return line, 1
    return name, min(int(count.replace(",", "") or 0), MAX_COUNT)


def parse_ships(text: str) -> list[dict]:
    """The ships in a pasted D-scan, or typed one a line with a count."""
    try:
        hulls = summarize_dscan(parse_dscan(text))["hulls"]
    except PasteError:
        hulls = []
    if not hulls:
        lines = [_line(line, 100) for line in text.splitlines()]
        typed = [_typed_line(line) for line in lines if line]
        # A hull can end in a number of its own; the whole line wins.
        ids = _ship_ids({name for name, _ in typed} | {x for x in lines if x})
        counts: dict[int, int] = {}
        for line, (name, count) in zip([x for x in lines if x], typed):
            type_id = ids.get(line.lower())
            if type_id:
                count = 1
            else:
                type_id = ids.get(name.lower())
            if not type_id:
                raise RecordError(f"“{line}” isn't a ship.")
            counts[type_id] = counts.get(type_id, 0) + count
        hulls = hull_list(counts, type_info(counts))
    if not hulls:
        raise RecordError("Paste a D-scan with ships on it, or type them.")
    return [
        {"type_id": h["type_id"], "name": h["name"], "count": h["count"]}
        for h in hulls[:MAX_HULLS]
    ]


def _pilot(name: str) -> tuple[int, str]:
    """A pilot by exact name: one of ours, or one EVE knows."""
    known = (
        EveCharacter.objects.filter(character_name__iexact=name)
        .values_list("character_id", "character_name")
        .first()
    )
    if known:
        return int(known[0]), known[1]
    response = EsiClient(None).resolve_universe_ids([name])
    if not response.success():
        raise EsiUnavailable()
    for row in (response.results() or {}).get("characters") or []:
        if row.get("name", "").lower() == name.lower():
            return int(row["id"]), row["name"]
    raise RecordError(f"There's no pilot called {name}.")


def discord_of(character_ids) -> dict[int, tuple[int, str]]:
    """character id -> (Discord id, Discord name), when they signed in."""
    ids = {i for i in character_ids if i}
    owners = dict(
        EveCharacter.objects.filter(
            character_id__in=ids, user__isnull=False
        ).values_list("character_id", "user_id")
    )
    accounts = {
        row.user_id: (int(row.id), row.discord_tag)
        for row in DiscordUser.objects.filter(user_id__in=owners.values())
    }
    return {
        int(character_id): accounts[user_id]
        for character_id, user_id in owners.items()
        if user_id in accounts
    }


def system_name(system_id: int | None) -> str:
    """The system's name, from the map; a system it lacks from eveuniverse."""
    name = load_map()["systems"].get(str(system_id or 0))
    if name:
        return name
    return (
        EveSolarSystem.objects.filter(id=system_id or 0)
        .values_list("name", flat=True)
        .first()
        or ""
    )


def _fill_place(record: IntelRecord, payload) -> None:
    record.system_name = system_name(payload.system_id)
    if not record.system_name:
        raise RecordError("Pick a system from the list.")
    record.solar_system_id = payload.system_id
    record.place = _line(payload.place, 100)


def _fill_contact(record: IntelRecord, payload) -> None:
    name = _line(payload.pilot, 64)
    if not name:
        raise RecordError("Enter their pilot's name.")
    record.character_id, record.character_name = _pilot(name)
    record.role = _line(payload.role, 100)
    record.discord_name = _line(payload.discord_name, 100).lstrip("@")
    if not record.discord_name:
        account = discord_of([record.character_id]).get(record.character_id)
        record.discord_name = account[1] if account else ""
    ours = _line(payload.our_pilot, 64)
    record.our_character_id, record.our_character_name = (
        _pilot(ours) if ours else (None, "")
    )


def _fill_agreement(record: IntelRecord, payload) -> None:
    if ended_on(record):
        raise RecordError("That agreement has ended.")
    we, they = (
        read_promises(payload.we_promised),
        read_promises(payload.they_promised),
    )
    if we is None or they is None:
        raise RecordError("Pick a region from the list.")
    if not any_promised(we) and not any_promised(they):
        raise RecordError("Tick what each side promised.")
    if payload.blue is None:
        raise RecordError("Say if we set each other blue in EVE.")
    if payload.until and payload.until < timezone.now().date():
        raise RecordError("Pick a last day that isn't over yet.")
    record.we_promised = we
    record.they_promised = they
    record.text = payload.text.strip()
    record.blue = payload.blue
    record.until = payload.until
    record.agreed_with = _line(payload.agreed_with, 100)


def _groups(record: IntelRecord, payload) -> list[IntelEntity] | None:
    """Every group in the agreement, or None to keep them."""
    if record.kind != Kind.AGREEMENT or payload.groups is None:
        return None
    groups = {record.entity_id: record.entity} if record.pk is None else {}
    for ref in payload.groups:
        if is_us(ref.kind, ref.id):
            raise RecordError("We are in every agreement already.")
        # The search found it, so without a name EVE didn't answer.
        entity = entity_for(ref.kind, ref.id)
        if entity is None:
            raise EsiUnavailable()
        groups[entity.pk] = entity
    if not groups:
        raise RecordError("Pick a group.")
    return list(groups.values())


def check_groups(groups: list[IntelEntity]) -> None:
    """An alliance in a coalition has no agreement of its own."""
    for group in groups:
        if problem := joined_problem(group):
            raise RecordError(problem)


def save(record: IntelRecord, payload) -> IntelRecord:
    fill(record, payload)
    groups = _groups(record, payload)
    with transaction.atomic():
        # A new record's group, or the agreement's.
        named = groups or ([] if record.pk else [record.entity])
        if named:
            # Joining a coalition locks them too (``coalitions.lock``), and
            # breaking one up deletes it.
            held = list(
                IntelEntity.objects.select_for_update()
                .filter(pk__in=[g.pk for g in named])
                .order_by("pk")
            )
            if len(held) != len({g.pk for g in named}):
                raise RecordError(
                    "Someone else changed this. Load the page again."
                )
        if groups:
            check_groups(groups)
        if record.pk:
            # It moves when a coalition is made or broken up.
            record.entity = (
                IntelRecord.all_objects.select_for_update()
                .select_related("entity")
                .get(pk=record.pk)
                .entity
            )
        elif record.kind == Kind.AGREEMENT and groups is None:
            check_groups([record.entity])
        if groups and record.entity not in groups:
            record.entity = groups[0]
        record.save()
        if groups is not None:
            record.parties.set([g for g in groups if g != record.entity])
    return record


def fill(record: IntelRecord, payload) -> IntelRecord:
    """Put the form's values on the record; nothing is saved here."""
    record.audience = payload.audience
    if record.kind in PLACED:
        _fill_place(record, payload)
    if record.kind == Kind.STRUCTURE:
        if payload.type_id not in STRUCTURE_TYPES:
            raise RecordError("Pick what kind of structure it is.")
        record.type_id = payload.type_id
    elif record.kind == Kind.STAGING:
        record.purpose = payload.purpose or IntelRecord.Purpose.MAIN
    elif record.kind == Kind.SHIP_CACHE:
        record.ships = parse_ships(payload.ships)
    elif record.kind == Kind.AGREEMENT:
        _fill_agreement(record, payload)
    elif record.kind == Kind.CONTACT:
        _fill_contact(record, payload)
    elif record.kind == Kind.NOTE:
        record.text = payload.text.strip()
        if not record.text:
            raise RecordError("Write the note first.")
    return record


def records_out(records: list[IntelRecord], viewer: Viewer) -> list[dict]:
    writers = primary_characters_for_users(
        {r.created_by_id for r in records if r.created_by_id}
    )
    accounts = discord_of(r.character_id for r in records)
    groups = {r.id: groups_in(r) for r in records if r.kind == Kind.AGREEMENT}
    logos = logos_of(chain.from_iterable(groups.values()))
    found = []
    for record in records:
        writer = writers.get(record.created_by_id)
        account = accounts.get(record.character_id)
        agreement = record.kind == Kind.AGREEMENT
        same = account and account[1].lower() == record.discord_name.lower()
        found.append(
            {
                "id": record.id,
                "kind": record.kind,
                "audience": record.audience,
                "system_id": record.solar_system_id,
                "system_name": record.system_name,
                "place": record.place,
                "type_id": record.type_id,
                "purpose": record.purpose,
                "ships": record.ships,
                "text": record.text,
                "we_promised": (
                    together([record.we_promised]) if agreement else None
                ),
                "they_promised": (
                    together([record.they_promised]) if agreement else None
                ),
                "blue": record.blue,
                "until": record.until,
                "ended_on": ended_on(record),
                "agreed_with": record.agreed_with,
                "about": record.entity.name,
                "groups": (
                    group_refs(groups[record.id], logos) if agreement else []
                ),
                "character_id": record.character_id,
                "character_name": record.character_name,
                "role": record.role,
                "discord_name": record.discord_name,
                "discord_id": str(account[0]) if same else None,
                "our_character_id": record.our_character_id,
                "our_character_name": record.our_character_name,
                "writer_id": writer.character_id if writer else None,
                "writer_name": writer.character_name if writer else "",
                "created_at": record.created_at,
                "updated_at": record.updated_at,
                "can_change": can_change(viewer, record),
            }
        )
    return found
