from __future__ import annotations

import logging
from collections import Counter
from datetime import timedelta
from typing import Any

from django.utils import timezone
from django.utils.dateparse import parse_datetime

from discord.client import DiscordClient
from discord.models import DiscordChannel
from eveuniverse.models import EveSolarSystem

from feed.constants import (
    CAPITAL_PING_MAX_AGE_SECONDS,
    CAPITAL_PING_SESSION_SECONDS,
    FACTION_MINMATAR,
)
from feed.helpers.affiliations import lookup_character_militia_factions
from feed.helpers.capital_ships import (
    collect_killmail_ship_type_ids,
    filter_capital_ship_type_ids,
    killmail_involves_capital,
)
from feed.helpers.eve_names import (
    resolve_character_names,
    resolve_entity_names,
    resolve_type_names,
    without_capsule_ship_counts,
)
from feed.helpers.ingest import parse_r2z2_payload
from feed.helpers.killmail_classify import attacker_pilot_count, is_npc_kill
from feed.helpers.system_distance import light_years_between_systems
from feed.helpers.theaters import (
    HOME_ANCHOR_NAME,
    Theater,
    deployment_theaters,
    home_theater,
)
from feed.models import FeedCapitalAlert, FeedCapitalPing
from intel.affiliations.resolve import bloc_for_group, bloc_map
from requests.exceptions import HTTPError

logger = logging.getLogger(__name__)

CAPITAL_ALERT_TITLE = "Capital ship within jump range spotted"
CAPITAL_ALERT_COLOR = 0x18ED09
ZKILL_CHARACTER_URL = "https://zkillboard.com/character/{character_id}/"
# Concord NPC corp — skip when attributing capital attackers.
_CONCORD_CORPORATION_ID = 1000125
_DISCORD_EDIT_SOFT_FAIL_STATUSES = frozenset({400, 404, 500, 502, 503, 504})


def _is_discord_edit_soft_fail(exc: BaseException) -> bool:
    if not isinstance(exc, HTTPError) or exc.response is None:
        return False
    return exc.response.status_code in _DISCORD_EDIT_SOFT_FAIL_STATUSES


def _capital_ping_channel_ids() -> list[int]:
    return list(
        DiscordChannel.objects.filter(
            receive_capital_pings=True,
            guild__is_active=True,
        ).values_list("channel_id", flat=True)
    )


def _system_label(solar_system_id: int) -> str:
    system = EveSolarSystem.objects.filter(id=solar_system_id).first()
    if system is None:
        system, _ = EveSolarSystem.objects.get_or_create_esi(
            id=solar_system_id
        )
    return system.name or f"System {solar_system_id}"


def _killmail_time_hhmm(killmail_time: str | None) -> str:
    if not killmail_time:
        return "??:??"
    parsed = parse_datetime(killmail_time)
    if parsed is None:
        return "??:??"
    return parsed.strftime("%H:%M")


def _zkill_character_link(character_id: int, name: str) -> str:
    url = ZKILL_CHARACTER_URL.format(character_id=int(character_id))
    return f"[{name}]({url})"


def _character_entries(
    character_ids: list[int],
    names: dict[int, str],
) -> list[dict[str, Any]]:
    return [
        {
            "character_id": character_id,
            "name": names.get(character_id, f"Pilot {character_id}"),
        }
        for character_id in character_ids
    ]


def _merge_character_lists(
    existing: list[dict[str, Any]] | None,
    incoming: list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    merged: dict[int, dict[str, Any]] = {}
    for entry in list(existing or []) + list(incoming or []):
        character_id = entry.get("character_id")
        if not character_id:
            continue
        merged[int(character_id)] = {
            "character_id": int(character_id),
            "name": entry.get("name") or f"Pilot {character_id}",
        }
    return list(merged.values())


def _capital_character_ids(capitals: list[dict[str, Any]] | None) -> set[int]:
    character_ids: set[int] = set()
    for entry in capitals or []:
        for character in entry.get("characters") or []:
            character_id = character.get("character_id")
            if character_id:
                character_ids.add(int(character_id))
    return character_ids


def _system_entry(
    *,
    solar_system_id: int,
    system_name: str,
    distance_ly: float,
) -> dict[str, Any]:
    return {
        "solar_system_id": int(solar_system_id),
        "system_name": system_name,
        "distance_ly": float(distance_ly),
    }


def _append_system(
    systems: list[dict[str, Any]] | None,
    *,
    solar_system_id: int,
    system_name: str,
    distance_ly: float,
) -> list[dict[str, Any]]:
    """Extend the sighting chain; refresh tip if still in the same system."""
    entry = _system_entry(
        solar_system_id=solar_system_id,
        system_name=system_name,
        distance_ly=distance_ly,
    )
    chain = list(systems or [])
    if chain and int(chain[-1]["solar_system_id"]) == int(solar_system_id):
        chain[-1] = entry
        return chain
    chain.append(entry)
    return chain


def _systems_for_alert(alert: FeedCapitalAlert) -> list[dict[str, Any]]:
    """Return stored chain, or a single-entry fallback for older alerts."""
    if alert.systems:
        return list(alert.systems)
    return [
        _system_entry(
            solar_system_id=int(alert.solar_system_id),
            system_name=alert.system_name,
            distance_ly=float(alert.distance_ly),
        )
    ]


def _format_system_line(
    systems: list[dict[str, Any]] | None,
    fallback_name: str,
) -> str:
    names = [
        str(entry["system_name"])
        for entry in systems or []
        if entry.get("system_name")
    ]
    if not names:
        return fallback_name
    return " → ".join(names)


def _capital_participant_rows(
    raw: dict[str, Any],
) -> list[dict[str, Any]]:
    """Return victim/attacker rows flying capital hulls (excludes CONCORD)."""
    capital_type_ids = filter_capital_ship_type_ids(
        collect_killmail_ship_type_ids(raw)
    )
    if not capital_type_ids:
        return []

    rows: list[dict[str, Any]] = []
    victim = raw.get("victim") or {}
    victim_ship_type_id = victim.get("ship_type_id")
    if victim_ship_type_id and int(victim_ship_type_id) in capital_type_ids:
        rows.append(victim)

    for attacker in raw.get("attackers") or []:
        if attacker.get("corporation_id") == _CONCORD_CORPORATION_ID:
            continue
        ship_type_id = attacker.get("ship_type_id")
        if ship_type_id and int(ship_type_id) in capital_type_ids:
            rows.append(attacker)
    return rows


def _capital_pilot_killmail_factions(
    raw: dict[str, Any],
) -> dict[int, int | None]:
    """Map capital pilot IDs to killmail faction_id (None if untagged)."""
    pilots: dict[int, int | None] = {}
    for row in _capital_participant_rows(raw):
        character_id = row.get("character_id")
        if not character_id:
            continue
        character_id = int(character_id)
        faction_id = row.get("faction_id")
        if faction_id is not None:
            pilots[character_id] = int(faction_id)
        elif character_id not in pilots:
            pilots[character_id] = None
    return pilots


def _capital_pilot_is_minmatar_republic(raw: dict[str, Any]) -> bool:
    """True when any capital pilot is Minmatar Republic."""
    pilots = _capital_pilot_killmail_factions(raw)
    if not pilots:
        return False

    unresolved = {
        character_id
        for character_id, faction_id in pilots.items()
        if faction_id is None
    }
    affiliations = lookup_character_militia_factions(unresolved)

    for character_id, faction_id in pilots.items():
        resolved = (
            faction_id
            if faction_id is not None
            else affiliations.get(character_id)
        )
        if resolved == FACTION_MINMATAR:
            return True
    return False


def _capital_entries(raw: dict[str, Any]) -> list[dict[str, Any]]:
    capital_type_ids = filter_capital_ship_type_ids(
        collect_killmail_ship_type_ids(raw)
    )
    if not capital_type_ids:
        return []

    buckets: dict[tuple[int, str], dict[str, Any]] = {}

    def _bucket(type_id: int, role: str) -> dict[str, Any]:
        key = (int(type_id), role)
        bucket = buckets.get(key)
        if bucket is None:
            bucket = {"count": 0, "character_ids": []}
            buckets[key] = bucket
        return bucket

    victim = raw.get("victim") or {}
    victim_ship_type_id = victim.get("ship_type_id")
    if victim_ship_type_id and int(victim_ship_type_id) in capital_type_ids:
        bucket = _bucket(int(victim_ship_type_id), "victim")
        bucket["count"] = 1
        character_id = victim.get("character_id")
        if character_id:
            bucket["character_ids"].append(int(character_id))

    for attacker in raw.get("attackers") or []:
        if attacker.get("corporation_id") == _CONCORD_CORPORATION_ID:
            continue
        ship_type_id = attacker.get("ship_type_id")
        if not ship_type_id or int(ship_type_id) not in capital_type_ids:
            continue
        bucket = _bucket(int(ship_type_id), "attacker")
        bucket["count"] = int(bucket["count"]) + 1
        character_id = attacker.get("character_id")
        if character_id and int(character_id) not in bucket["character_ids"]:
            bucket["character_ids"].append(int(character_id))

    all_character_ids = [
        character_id
        for bucket in buckets.values()
        for character_id in bucket["character_ids"]
    ]
    ship_names = resolve_type_names([type_id for type_id, _ in buckets])
    character_names = resolve_character_names(all_character_ids)

    entries: list[dict[str, Any]] = []
    for (type_id, role), bucket in buckets.items():
        entries.append(
            {
                "type_id": int(type_id),
                "name": ship_names.get(int(type_id), f"Type {type_id}"),
                "role": role,
                "count": int(bucket["count"]),
                "characters": _character_entries(
                    bucket["character_ids"], character_names
                ),
            }
        )
    return entries


def _merge_capitals(
    existing: list[dict[str, Any]],
    incoming: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    merged: dict[tuple[int, str], dict[str, Any]] = {}
    for entry in existing + incoming:
        key = (int(entry["type_id"]), str(entry["role"]))
        prior = merged.get(key)
        if prior is None:
            merged[key] = {
                **dict(entry),
                "characters": list(entry.get("characters") or []),
            }
            continue
        prior["count"] = max(
            int(prior.get("count") or 1),
            int(entry.get("count") or 1),
        )
        prior["name"] = entry.get("name") or prior.get("name")
        prior["characters"] = _merge_character_lists(
            prior.get("characters"),
            entry.get("characters"),
        )
    return list(merged.values())


def _capital_character_links(entry: dict[str, Any]) -> str:
    links: list[str] = []
    for character in entry.get("characters") or []:
        character_id = character.get("character_id")
        name = character.get("name")
        if not character_id or not name:
            continue
        links.append(_zkill_character_link(int(character_id), str(name)))
    return ", ".join(links)


def _capital_labels(capitals: list[dict[str, Any]]) -> list[str]:
    """Label each capital hull with every involved pilot (victim or attacker)."""
    labels: list[str] = []
    for entry in capitals:
        name = entry.get("name") or f"Type {entry.get('type_id')}"
        count = int(entry.get("count") or 1)
        label = f"{name} ×{count}" if count > 1 else name
        character_links = _capital_character_links(entry)
        if character_links:
            label = f"{label} — {character_links}"
        labels.append(label)
    return labels


def _kill_entry(raw: dict[str, Any]) -> dict[str, Any]:
    victim = raw.get("victim") or {}
    ship_type_id = victim.get("ship_type_id")
    ship_names = resolve_type_names([ship_type_id] if ship_type_id else [])
    ship_name = (
        ship_names.get(int(ship_type_id), f"Type {ship_type_id}")
        if ship_type_id
        else "Unknown ship"
    )
    return {
        "killmail_id": int(raw["killmail_id"]),
        "ship_name": ship_name,
        "time_hhmm": _killmail_time_hhmm(raw.get("killmail_time")),
    }


def _attacker_rows_for_composition(
    raw: dict[str, Any],
) -> list[dict[str, Any]]:
    return [
        attacker
        for attacker in raw.get("attackers") or []
        if attacker.get("corporation_id") != _CONCORD_CORPORATION_ID
    ]


def _group_count_key(kind: str, entity_id: int) -> str:
    return f"{kind}:{int(entity_id)}"


def _parse_group_count_key(key: str) -> tuple[str, int] | None:
    kind, _, raw_id = str(key).partition(":")
    if kind not in ("alliance", "corporation") or not raw_id:
        return None
    try:
        return kind, int(raw_id)
    except (TypeError, ValueError):
        return None


def _composition_from_killmail(raw: dict[str, Any]) -> dict[str, Any]:
    """Summarize attacking fleet size, main group, and top ship for one mail."""
    attackers = _attacker_rows_for_composition(raw)
    group_counts: Counter[str] = Counter()
    ship_counts: Counter[str] = Counter()

    for attacker in attackers:
        alliance_id = attacker.get("alliance_id")
        corporation_id = attacker.get("corporation_id")
        if alliance_id:
            group_counts[_group_count_key("alliance", int(alliance_id))] += 1
        elif corporation_id:
            group_counts[
                _group_count_key("corporation", int(corporation_id))
            ] += 1
        ship_type_id = attacker.get("ship_type_id")
        if ship_type_id:
            ship_counts[str(int(ship_type_id))] += 1

    return _finalize_composition(
        attacker_count=attacker_pilot_count(raw),
        group_counts=dict(group_counts),
        ship_counts=dict(ship_counts),
    )


def _finalize_composition(
    *,
    attacker_count: int,
    group_counts: dict[str, int],
    ship_counts: dict[str, int],
) -> dict[str, Any]:
    composition: dict[str, Any] = {
        "attacker_count": int(attacker_count),
        "group_counts": {
            key: int(count) for key, count in group_counts.items() if count
        },
        "ship_counts": {
            key: int(count) for key, count in ship_counts.items() if count
        },
    }

    if group_counts:
        top_key, _ = max(group_counts.items(), key=lambda row: row[1])
        parsed = _parse_group_count_key(top_key)
        if parsed is not None:
            kind, entity_id = parsed
            names = resolve_entity_names([entity_id])
            composition["main_group"] = {
                "id": entity_id,
                "name": names.get(entity_id, f"Entity {entity_id}"),
                "kind": kind,
            }

    filtered_ships = without_capsule_ship_counts(ship_counts)
    if filtered_ships:
        top_type_key, top_count = max(
            filtered_ships.items(), key=lambda row: row[1]
        )
        type_id = int(top_type_key)
        ship_names = resolve_type_names([type_id])
        composition["top_ship"] = {
            "type_id": type_id,
            "name": ship_names.get(type_id, f"Type {type_id}"),
            "count": int(top_count),
        }

    return composition


def _merge_counts(
    existing: dict[str, int] | None,
    incoming: dict[str, int] | None,
) -> dict[str, int]:
    merged: Counter[str] = Counter()
    for key, count in dict(existing or {}).items():
        merged[str(key)] += int(count)
    for key, count in dict(incoming or {}).items():
        merged[str(key)] += int(count)
    return {key: value for key, value in merged.items() if value}


def _merge_composition(
    existing: dict[str, Any] | None,
    incoming: dict[str, Any] | None,
) -> dict[str, Any]:
    if not existing:
        return dict(incoming or {})
    if not incoming:
        return dict(existing)
    return _finalize_composition(
        attacker_count=max(
            int(existing.get("attacker_count") or 0),
            int(incoming.get("attacker_count") or 0),
        ),
        group_counts=_merge_counts(
            existing.get("group_counts"),
            incoming.get("group_counts"),
        ),
        ship_counts=_merge_counts(
            existing.get("ship_counts"),
            incoming.get("ship_counts"),
        ),
    )


def _bloc_line(composition: dict[str, Any]) -> str | None:
    """The confirmed bloc most of the attackers fly for, from the intel
    affiliation database (pings are never edited, so no guesses)."""
    blocs = bloc_map()
    attackers: Counter[int] = Counter()
    names: dict[int, str] = {}
    for key, count in (composition.get("group_counts") or {}).items():
        parsed = _parse_group_count_key(key)
        if parsed is None:
            continue
        entry = bloc_for_group(*parsed, confirmed_only=True, blocs=blocs)
        if entry is not None:
            attackers[entry["id"]] += int(count)
            names[entry["id"]] = entry["name"]
    if not attackers:
        return None
    bloc_id, count = attackers.most_common(1)[0]
    total = int(composition.get("attacker_count") or 0)
    of_total = f" of {total}" if total >= count else ""
    return f"**Bloc:** {names[bloc_id]} · {count}{of_total} attackers"


def _composition_description_lines(
    composition: dict[str, Any] | None,
) -> list[str]:
    if not composition:
        return []
    lines: list[str] = []
    attacker_count = int(composition.get("attacker_count") or 0)
    if attacker_count:
        lines.append(f"**Attackers:** {attacker_count}")
    main_group = composition.get("main_group") or {}
    main_group_name = main_group.get("name")
    if main_group_name:
        lines.append(f"**Main group:** {main_group_name}")
    bloc_line = _bloc_line(composition)
    if bloc_line:
        lines.append(bloc_line)
    top_ship = composition.get("top_ship") or {}
    top_ship_name = top_ship.get("name")
    if top_ship_name:
        top_count = int(top_ship.get("count") or 1)
        top_label = (
            f"{top_ship_name} ×{top_count}" if top_count > 1 else top_ship_name
        )
        lines.append(f"**Top attacking ship:** {top_label}")
    return lines


def build_capital_alert_payload(
    *,
    system_name: str,
    distance_ly: float,
    capitals: list[dict[str, Any]],
    kills: list[dict[str, Any]],
    systems: list[dict[str, Any]] | None = None,
    composition: dict[str, Any] | None = None,
    anchor_name: str = HOME_ANCHOR_NAME,
    campaign_name: str = "",
    campaign_url: str = "",
) -> dict[str, Any]:
    """Build Discord payload for a capital presence alert.

    The Kills line is only included once there is more than one killmail
    associated with the alert (follow-up activity edits the original message).
    ``systems`` is an ordered sighting chain; when present it is shown as
    ``Aset → Frerstorn → Amamake`` on the System line. A deployment
    alert measures from its staging system (``anchor_name``) and names the
    campaign in the footer, linking the title to the campaign page.
    """
    description_lines = [
        f"**System:** {_format_system_line(systems, system_name)}",
        f"**Distance from {anchor_name}:** {distance_ly:.1f} LY",
    ]
    description_lines.extend(_composition_description_lines(composition))
    capital_labels = _capital_labels(capitals)
    if capital_labels:
        description_lines.append(
            f"**Capital ships:** {', '.join(capital_labels)}"
        )
    if len(kills) > 1:
        kill_parts = [
            f"{kill['ship_name']} ({kill['time_hhmm']})" for kill in kills
        ]
        description_lines.append(f"Kills: {', '.join(kill_parts)}")

    embed: dict[str, Any] = {
        "type": "rich",
        "title": CAPITAL_ALERT_TITLE,
        "description": "\n".join(description_lines),
        "color": CAPITAL_ALERT_COLOR,
    }
    if campaign_name:
        embed["footer"] = {"text": campaign_name}
    if campaign_url:
        embed["url"] = campaign_url
    thumbnail_type_id = next(
        (int(entry["type_id"]) for entry in capitals if entry.get("type_id")),
        None,
    )
    if thumbnail_type_id:
        embed["thumbnail"] = {
            "url": (
                f"https://images.evetech.net/types/{thumbnail_type_id}"
                f"/render?size=64"
            ),
        }
    return {"embeds": [embed]}


# Backwards-compatible alias used by the smoke-test command.
def build_capital_ping_payload(
    raw: dict[str, Any],
    *,
    zkb: dict[str, Any],
    distance_ly: float,
) -> dict[str, Any]:
    del zkb  # presence alerts do not use zkb totals
    solar_system_id = int(raw["solar_system_id"])
    system_name = _system_label(solar_system_id)
    capitals = _capital_entries(raw)
    kills = [_kill_entry(raw)]
    systems = [
        _system_entry(
            solar_system_id=solar_system_id,
            system_name=system_name,
            distance_ly=distance_ly,
        )
    ]
    return build_capital_alert_payload(
        system_name=system_name,
        distance_ly=distance_ly,
        capitals=capitals,
        kills=kills,
        systems=systems,
        composition=_composition_from_killmail(raw),
    )


def _active_alert(
    solar_system_id: int,
    capital_character_ids: set[int],
    *,
    campaign_id: int | None = None,
) -> FeedCapitalAlert | None:
    """Find a live alert for this system, or the same capital pilot(s) nearby.

    Same-system matches win so unrelated caps in one system still coalesce.
    Otherwise match on overlapping capital character ids so a pilot crossing
    systems edits the original message instead of spamming new ones. Only
    alerts of the same theater (``campaign_id``, None for Home) match.
    """
    cutoff = timezone.now() - timedelta(seconds=CAPITAL_PING_SESSION_SECONDS)
    candidates = list(
        FeedCapitalAlert.objects.filter(
            last_activity_at__gte=cutoff, campaign_id=campaign_id
        ).order_by("-last_activity_at")
    )
    for alert in candidates:
        if int(alert.solar_system_id) == int(solar_system_id):
            return alert
    if not capital_character_ids:
        return None
    for alert in candidates:
        if _capital_character_ids(alert.capitals) & capital_character_ids:
            return alert
    return None


def _post_alert_messages(
    payload: dict[str, Any],
    *,
    channel_ids: tuple[int, ...],
    discord_client: DiscordClient,
) -> list[dict[str, int]]:
    messages: list[dict[str, int]] = []
    for channel_id in channel_ids:
        response = discord_client.create_message(
            channel_id=channel_id, payload=payload
        )
        message_id = response.json().get("id")
        if message_id:
            messages.append(
                {
                    "channel_id": int(channel_id),
                    "message_id": int(message_id),
                }
            )
    return messages


def _age_gate_blocks(raw: dict[str, Any]) -> bool:
    killmail_time_str = raw.get("killmail_time")
    killmail_time = (
        parse_datetime(killmail_time_str) if killmail_time_str else None
    )
    if killmail_time is None:
        return False
    age_seconds = (timezone.now() - killmail_time).total_seconds()
    return age_seconds > CAPITAL_PING_MAX_AGE_SECONDS


def _create_capital_alert(
    *,
    theater: Theater,
    solar_system_id: int,
    system_name: str,
    distance_ly: float,
    capitals: list[dict[str, Any]],
    kill: dict[str, Any],
    composition: dict[str, Any],
    discord_client: DiscordClient,
) -> FeedCapitalAlert | None:
    systems = [
        _system_entry(
            solar_system_id=solar_system_id,
            system_name=system_name,
            distance_ly=distance_ly,
        )
    ]
    discord_payload = build_capital_alert_payload(
        system_name=system_name,
        distance_ly=distance_ly,
        capitals=capitals,
        kills=[kill],
        systems=systems,
        composition=composition,
        anchor_name=theater.anchor_name,
        campaign_name=theater.campaign_name,
        campaign_url=theater.campaign_url,
    )
    discord_messages = _post_alert_messages(
        discord_payload,
        channel_ids=theater.channel_ids,
        discord_client=discord_client,
    )
    if not discord_messages:
        return None
    return FeedCapitalAlert.objects.create(
        solar_system_id=solar_system_id,
        system_name=system_name,
        distance_ly=distance_ly,
        systems=systems,
        capitals=capitals,
        kills=[kill],
        composition=composition,
        discord_messages=discord_messages,
        campaign_id=theater.campaign_id,
        last_activity_at=timezone.now(),
    )


def _update_capital_alert(
    alert: FeedCapitalAlert,
    *,
    solar_system_id: int,
    system_name: str,
    distance_ly: float,
    capitals: list[dict[str, Any]],
    kill: dict[str, Any],
    composition: dict[str, Any],
) -> FeedCapitalAlert:
    """Fold a follow-up kill into the alert; the Discord message is not edited."""
    alert.capitals = _merge_capitals(alert.capitals or [], capitals)
    alert.kills = list(alert.kills or []) + [kill]
    alert.composition = _merge_composition(alert.composition, composition)
    alert.systems = _append_system(
        _systems_for_alert(alert),
        solar_system_id=solar_system_id,
        system_name=system_name,
        distance_ly=distance_ly,
    )
    alert.solar_system_id = solar_system_id
    alert.distance_ly = distance_ly
    alert.system_name = system_name
    alert.last_activity_at = timezone.now()
    alert.save(
        update_fields=[
            "solar_system_id",
            "capitals",
            "kills",
            "composition",
            "systems",
            "distance_ly",
            "system_name",
            "last_activity_at",
        ]
    )
    return alert


def _record_capital_ping(
    *,
    theater: Theater,
    killmail_id: int,
    alert: FeedCapitalAlert,
    solar_system_id: int,
    distance_ly: float,
    created: bool,
) -> None:
    first_message_id = None
    if alert.discord_messages:
        first_message_id = alert.discord_messages[0].get("message_id")
    FeedCapitalPing.objects.create(
        killmail_id=killmail_id,
        scope=theater.scope,
        alert=alert,
        solar_system_id=solar_system_id,
        distance_ly=distance_ly,
        discord_message_id=first_message_id,
    )
    action = "created" if created else "updated with"
    logger.info(
        "Capital alert (%s) %s killmail %s in system %s (%.1f LY from %s)",
        theater.scope,
        action,
        killmail_id,
        solar_system_id,
        distance_ly,
        theater.anchor_name,
    )


def _upsert_capital_alert_for_notify(
    *,
    theater: Theater,
    killmail_id: int,
    existing: FeedCapitalAlert | None,
    solar_system_id: int,
    system_name: str,
    distance_ly: float,
    capitals: list[dict[str, Any]],
    kill: dict[str, Any],
    composition: dict[str, Any],
    discord_client: DiscordClient,
) -> FeedCapitalAlert | None:
    """Post a new capital alert, or fold the kill into the live one.

    Discord gets one message per alert; follow-up kills only update the row.
    Soft-fails expected Discord HTTP errors.
    """
    try:
        if existing is None:
            return _create_capital_alert(
                theater=theater,
                solar_system_id=solar_system_id,
                system_name=system_name,
                distance_ly=distance_ly,
                capitals=capitals,
                kill=kill,
                composition=composition,
                discord_client=discord_client,
            )
        return _update_capital_alert(
            existing,
            solar_system_id=solar_system_id,
            system_name=system_name,
            distance_ly=distance_ly,
            capitals=capitals,
            kill=kill,
            composition=composition,
        )
    except Exception as exc:
        # Transient Discord 4xx/5xx on post (CELERY-KD / JM).
        # Do not logger.exception — Sentry noise.
        if _is_discord_edit_soft_fail(exc):
            logger.warning(
                "Capital ping Discord HTTP %s for killmail %s: %s",
                getattr(exc.response, "status_code", "?"),
                killmail_id,
                exc,
            )
            return None
        logger.exception(
            "Failed to send/update capital ping for killmail %s", killmail_id
        )
        return None


def _capital_theaters(solar_system_id: int) -> list[Theater]:
    """Home (when any channel takes capital pings) plus every deployment
    with a staging system and a coordination intel channel."""
    theaters: list[Theater] = []
    home_channels = _capital_ping_channel_ids()
    if home_channels:
        theaters.append(home_theater(home_channels))
    theaters.extend(
        deployment_theaters(int(solar_system_id), capital_watch=True)
    )
    return theaters


def _theaters_in_range(
    theaters: list[Theater], solar_system_id: int
) -> list[tuple[Theater, float]]:
    in_range = []
    for theater in theaters:
        if theater.anchor_system_id is None or theater.max_light_years is None:
            continue
        try:
            distance_ly = light_years_between_systems(
                int(theater.anchor_system_id), int(solar_system_id)
            )
        except Exception:
            logger.exception(
                "Capital watch skipped theater %s (campaign %s): bad "
                "staging system %s",
                theater.scope,
                theater.campaign_id,
                theater.anchor_system_id,
            )
            continue
        if distance_ly is None or distance_ly > theater.max_light_years:
            continue
        in_range.append((theater, distance_ly))
    return in_range


def maybe_notify_capital_kill(
    payload: dict[str, Any],
    *,
    discord_client: DiscordClient | None = None,
    apply_age_gate: bool = False,
) -> bool | None:
    """Evaluate an R2Z2 payload and create/update capital presence alerts.

    Each theater is judged on its own: Home within 8 LY of Amamake, and every
    deployment the system belongs to within its range of the staging system.
    A kill in both alerts both, once each.

    Returns True if the kill was posted to Discord or folded into a live alert
    (whose message is left as posted) in any theater, False if skipped (not
    eligible), and None if skipped solely due to the killmail age gate.
    """
    raw, zkb, _ = parse_r2z2_payload(payload)
    if is_npc_kill(zkb):
        return False

    killmail_id = raw.get("killmail_id") or payload.get("killmail_id")
    solar_system_id = raw.get("solar_system_id")
    if not killmail_id or not solar_system_id:
        return False
    if not killmail_involves_capital(raw):
        return False
    if _capital_pilot_is_minmatar_republic(raw):
        return False

    theaters = _capital_theaters(int(solar_system_id))
    if not theaters:
        return False
    done_scopes = set(
        FeedCapitalPing.objects.filter(
            killmail_id=killmail_id,
            scope__in=[theater.scope for theater in theaters],
        ).values_list("scope", flat=True)
    )
    in_range = _theaters_in_range(
        [t for t in theaters if t.scope not in done_scopes],
        int(solar_system_id),
    )
    if not in_range:
        return False
    if apply_age_gate and _age_gate_blocks(raw):
        return None

    client = discord_client or DiscordClient()
    capitals = _capital_entries(raw)
    kill = _kill_entry(raw)
    composition = _composition_from_killmail(raw)
    system_name = _system_label(int(solar_system_id))
    notified = False
    for theater, distance_ly in in_range:
        existing = _active_alert(
            int(solar_system_id),
            _capital_character_ids(capitals),
            campaign_id=theater.campaign_id,
        )
        alert = _upsert_capital_alert_for_notify(
            theater=theater,
            killmail_id=int(killmail_id),
            existing=existing,
            solar_system_id=int(solar_system_id),
            system_name=system_name,
            distance_ly=distance_ly,
            capitals=capitals,
            kill=kill,
            composition=composition,
            discord_client=client,
        )
        if alert is None:
            continue
        _record_capital_ping(
            theater=theater,
            killmail_id=int(killmail_id),
            alert=alert,
            solar_system_id=int(solar_system_id),
            distance_ly=distance_ly,
            created=existing is None,
        )
        notified = True
    return notified
