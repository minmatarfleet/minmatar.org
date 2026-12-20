import re
import logging
from datetime import datetime, timedelta, timezone
from typing import Tuple

from pydantic import BaseModel

from eveonline.client import EsiClient
from eveuniverse.models import EvePlanet, EveSolarSystem, EveType

from structures.models import EveStructure, EveStructurePing

logger = logging.getLogger(__name__)


class StructureResponse(BaseModel):
    structure_name: str
    location: str
    timer: datetime
    owner: str = ""


def get_generic_details(structure_name: str, location: str, timer: datetime):
    return StructureResponse(
        structure_name=structure_name,
        location=location,
        timer=timer,
    )


_SKYHOOK_SHAPE = (
    "Paste the skyhook as 'Name (System) [Owner]', its distance, "
    "and 'state until date time'."
)
_STRUCTURE_SHAPE = (
    "Paste the structure as 'System - Name', its distance, "
    "and 'state until date time'."
)
# The first line of a paste names the structure; it is short, holds no
# newline, and the location and owner hold no closing bracket of their own.
_STRUCTURE_LINE = re.compile(r"([^\n]*) - ([^\n]*)")
_UNTIL = re.compile(r" until ([^\n]*)")
MAX_NAME_LINE_CHARS = 500
# A pilot copying from Discord brings the poster's line along, so a skyhook
# line is looked for in the first few lines, not only the first.
MAX_LEADING_LINES = 5
ORBITAL_NAMES = ("Orbital Skyhook", "Customs Office", "Mercenary Den")
# The orbital's own name holds no brackets or parentheses, so a Discord
# poster line such as "[A-RAT] Bob (alt) [RAT]" is not taken for it.
_ORBITAL_LINE = re.compile(r"([^\n\[\]()]*) \(([^()\n]*)\) \[([^\]\n]*)\]")
# A skyhook's location is its planet ("KBP7-G III"); the system is the rest.
_PLANET_SUFFIX = re.compile(r" [IVXLC]+( - Moon \d+)?$")


def _first_line(selected_item_window: str) -> str:
    line = (selected_item_window or "").split("\n", 1)[0]
    if len(line) > MAX_NAME_LINE_CHARS:
        raise ValueError("The structure's name line is too long.")
    return line


def _orbital_match(selected_item_window: str):
    """The `Name (Location) [Owner]` match in the paste's first lines, or
    None. Lines over MAX_NAME_LINE_CHARS are skipped unread."""
    lines = [
        line.strip()
        for line in (selected_item_window or "").split("\n")[
            :MAX_LEADING_LINES
        ]
    ]
    for line in lines:
        if not line or len(line) > MAX_NAME_LINE_CHARS:
            continue
        match = _ORBITAL_LINE.match(line)
        if match is not None:
            return match
    return None


def is_orbital_paste(selected_item_window: str) -> bool:
    """Whether the paste is a skyhook, customs office or mercenary den."""
    match = _orbital_match(selected_item_window)
    return match is not None and match.group(1).strip().endswith(ORBITAL_NAMES)


def _parse_until(selected_item_window: str) -> datetime:
    """The ``until <date time>`` of a pasted timer; ValueError if absent."""
    timer_match = _UNTIL.search(selected_item_window)
    if timer_match is None:
        raise ValueError("The paste has no 'until <date time>' line.")
    return datetime.strptime(timer_match.group(1).strip(), "%Y.%m.%d %H:%M:%S")


def get_skyhook_details(selected_item_window: str):
    """
    Orbital Skyhook (KBP7-G III) [Sukanan Inititive]
    0.5 AU
    Reinforced until 2024.07.17 11:10:47


    Structure (Location) [Owner], distance, state until datetime. The name
    keeps its location, "Orbital Skyhook (KBP7-G III)": the planet is what
    tells one skyhook in a system from the next. The system is the location
    without its planet.
    """
    # Each part holds no newline and only short leading lines are read, so
    # the pattern cannot run over a long multi-line paste.
    structure_match = _orbital_match(selected_item_window)
    if structure_match is None:
        raise ValueError(_SKYHOOK_SHAPE)
    name = structure_match.group(1).strip()
    location = structure_match.group(2).strip()

    return StructureResponse(
        structure_name=f"{name} ({location})",
        location=_PLANET_SUFFIX.sub("", location),
        owner=structure_match.group(3).strip(),
        timer=_parse_until(selected_item_window),
    )


def get_structure_details(selected_item_window: str):
    """
    Sosala - WATERMELLON
    0 m
    Reinforced until 2024.06.23 23:20:58

    Parse the following using regex:
    system_name - structure_name
    distance
    state until datetime
    """
    structure_pattern = _STRUCTURE_LINE

    # parse the structure name, location, and owner
    structure_match = structure_pattern.match(
        _first_line(selected_item_window)
    )
    if structure_match is None:
        raise ValueError(_STRUCTURE_SHAPE)
    system_name = structure_match.group(1)
    structure_name = structure_match.group(2)

    return StructureResponse(
        structure_name=structure_name,
        location=system_name,
        timer=_parse_until(selected_item_window),
    )


def parse_esi_time(time) -> datetime:
    if time is None:
        return None
    if isinstance(time, datetime):
        return time
    if time[10] == "T":
        return datetime.strptime(time, "%Y-%m-%dT%H:%M:%S%z")
    else:
        return datetime.strptime(time, "%Y-%m-%d %H:%M:%S%z")


# Windows epoch for EVE notification timestamps (100-nanosecond ticks since this time)
_WINDOWS_EPOCH = datetime(1601, 1, 1, tzinfo=timezone.utc)


def _parse_windows_filetime(value: int) -> datetime | None:
    """Convert EVE notification timestamp from Windows FileTime (100-ns ticks since 1601-01-01) to UTC datetime."""
    if value is None or value <= 0:
        return None
    # 100-nanosecond ticks -> microseconds (divide by 10)
    try:
        total_microseconds = value // 10
        return _WINDOWS_EPOCH + timedelta(microseconds=total_microseconds)
    except (OSError, ValueError, OverflowError):
        return None


def _parse_timestamp_ms(value: int) -> datetime | None:
    """Convert EVE notification timestamp to timezone-aware datetime. Handles Unix ms and Windows FileTime."""
    if value is None or value <= 0:
        return None
    # EVE often uses Windows FileTime (100-ns since 1601): 17–18 digit values
    if value >= 1e15:
        return _parse_windows_filetime(value)
    # Otherwise treat as Unix time (seconds or ms)
    if value < 1e12:
        value = value * 1000  # assume seconds -> ms
    try:
        dt = datetime.fromtimestamp(value / 1000.0, tz=timezone.utc)
        # If Unix interpretation gives far-future year, try Windows FileTime (e.g. 9000000000)
        if dt.year > 2100 and value < 1e15:
            alt = _parse_windows_filetime(value)
            if alt and 2000 <= alt.year <= 2100:
                return alt
        return dt
    except (OSError, ValueError):
        return None


_STRUCTURE_NOTIFICATION_KEYS = (
    ("structureID:", "structure_id"),
    ("solarSystemID:", "solar_system_id"),
    ("solarsystemID:", "solar_system_id"),
    ("planetID:", "planet_id"),
    ("typeID:", "type_id"),
    ("structureTypeID:", "type_id"),
    ("timestamp:", "notification_timestamp_raw"),
    ("vulnerableTime:", "vulnerable_time_raw"),
    ("reinforceExitTime:", "reinforce_exit_raw"),
)


def _parse_structure_notification_lines(text: str) -> dict:
    """Parse key-value lines from notification text. Returns dict of raw values."""
    parsed = {
        "structure_id": -1,
        "solar_system_id": None,
        "planet_id": None,
        "type_id": None,
        "notification_timestamp_raw": None,
        "vulnerable_time_raw": None,
        "reinforce_exit_raw": None,
    }
    try:
        for line in text.splitlines():
            line = line.strip()
            for prefix, key in _STRUCTURE_NOTIFICATION_KEYS:
                if line.startswith(prefix):
                    parsed[key] = int(line.split()[-1])
                    break
    except (ValueError, IndexError) as e:
        logger.warning("Error parsing structure notification, %s", e)
    return parsed


def _resolve_timer_end_from_parsed(parsed: dict) -> datetime | None:
    """Compute timer_end from parsed vulnerableTime/reinforceExitTime and optional timestamp."""
    raw = parsed.get("reinforce_exit_raw") or parsed.get("vulnerable_time_raw")
    if raw is None:
        return None
    timer_end = _parse_timestamp_ms(raw)
    ts_raw = parsed.get("notification_timestamp_raw")
    if ts_raw is not None and 1e9 <= raw <= 1e14:
        base = _parse_windows_filetime(ts_raw)
        if base is not None and (timer_end is None or timer_end.year > 2100):
            timer_end = base + timedelta(milliseconds=raw)
            logger.debug(
                "Interpreted vulnerableTime/reinforceExitTime as ms offset from notification timestamp"
            )
    return timer_end


def parse_structure_notification(text: str):
    """
    Parse ESI notification text. Supports:
    - Structure* types: structureID (with optional YAML anchor)
    - OrbitalAttacked / OrbitalReinforced: solarSystemID, planetID, typeID
      (no structureID); we use a synthetic negative id for deduplication.
    - Timer: vulnerableTime (StructureLost*) or reinforceExitTime (OrbitalReinforced).
      EVE may send these as Windows FileTime (100-ns since 1601) or as ms offset from
      notification timestamp; we parse timestamp from text when needed.
    """
    parsed = _parse_structure_notification_lines(text)
    structure_id = parsed["structure_id"]
    solar_system_id = parsed["solar_system_id"]
    planet_id = parsed["planet_id"]
    type_id = parsed["type_id"]

    timer_end = _resolve_timer_end_from_parsed(parsed)

    if (
        structure_id == -1
        and solar_system_id is not None
        and planet_id is not None
    ):
        type_val = type_id if type_id is not None else 0
        synthetic = (
            solar_system_id * 10**9 + planet_id * 10**6 + type_val
        ) % (2**63 - 1)
        structure_id = -synthetic

    return {
        "data": text[0:200],
        "structure_id": structure_id,
        "timer_end": timer_end,
        "solar_system_id": solar_system_id,
        "type_id": type_id,
    }


# Higher rank is a later stage of the same fight. A repeat of the same
# stage inside an hour is noise. A higher stage (reinforce, armor, hull,
# destroyed) is a new fact and must still ping.
_EVENT_SEVERITY = {
    "StructureUnderAttack": 1,
    "StructureLostShields": 2,
    "StructureLostArmor": 3,
    "StructureDestroyed": 4,
    "OrbitalAttacked": 1,
    "OrbitalReinforced": 2,
}


def _event_severity(notification_type: str) -> int:
    return _EVENT_SEVERITY.get(notification_type, 0)


def is_new_event(
    event: EveStructurePing, current_time: datetime | None = None
) -> bool:
    if not current_time:
        current_time = datetime.now(timezone.utc)

    now_delta = current_time - event.event_time
    if now_delta.total_seconds() > 1200:
        # Event is more than 20 minutes old, so not new
        return False

    latest = (
        EveStructurePing.objects.filter(structure_id=event.structure_id)
        .exclude(notification_id=event.notification_id)
        .order_by("-event_time")
        .first()
    )
    if not latest:
        # First event for this structure
        return True

    latest_delta = event.event_time - latest.event_time
    if latest_delta.total_seconds() < 3600:
        return _event_severity(event.notification_type) > _event_severity(
            latest.notification_type
        )

    return True


def _apply_aggressor_simple_key(
    stripped: str,
    out: dict,
    key: str,
    prefix: str,
    allow_if_none: bool = False,
) -> bool:
    """If line starts with prefix, set out[key] and return True. If allow_if_none, only set when out[key] is None."""
    if not stripped.startswith(prefix):
        return False
    if allow_if_none and out.get(key) is not None:
        return True
    try:
        out[key] = int(stripped.split()[-1])
    except (ValueError, IndexError):
        pass
    return True


def _apply_aggressor_line(
    stripped: str,
    out: dict,
    in_corp_link_data: bool,
    last_numeric_in_list: int | None,
) -> Tuple[bool, int | None]:
    """Process one line of notification text; return (in_corp_link_data, last_numeric_in_list)."""
    if _apply_aggressor_simple_key(
        stripped, out, "aggressor_character_id", "aggressorID:"
    ):
        return in_corp_link_data, last_numeric_in_list
    if _apply_aggressor_simple_key(
        stripped, out, "aggressor_corporation_id", "aggressorCorpID:"
    ):
        return in_corp_link_data, last_numeric_in_list
    if _apply_aggressor_simple_key(
        stripped, out, "aggressor_alliance_id", "aggressorAllianceID:"
    ):
        return in_corp_link_data, last_numeric_in_list
    if _apply_aggressor_simple_key(
        stripped, out, "aggressor_character_id", "charID:", allow_if_none=True
    ):
        return in_corp_link_data, last_numeric_in_list
    if _apply_aggressor_simple_key(
        stripped,
        out,
        "aggressor_alliance_id",
        "allianceID:",
        allow_if_none=True,
    ):
        return in_corp_link_data, last_numeric_in_list
    if stripped.startswith("corpLinkData:"):
        return True, None
    if in_corp_link_data:
        return _apply_aggressor_corp_link_line(
            stripped, out, last_numeric_in_list
        )
    return in_corp_link_data, last_numeric_in_list


def _apply_aggressor_corp_link_line(
    stripped: str, out: dict, last_numeric_in_list: int | None
) -> Tuple[bool, int | None]:
    """Process a line inside corpLinkData block. Return (in_block, last_numeric)."""
    if stripped.startswith("-"):
        part = stripped[1:].strip()
        if part.isdigit():
            return True, int(part)
        return True, last_numeric_in_list
    if (
        last_numeric_in_list is not None
        and out["aggressor_corporation_id"] is None
    ):
        out["aggressor_corporation_id"] = last_numeric_in_list
    return False, last_numeric_in_list


def _parse_aggressor_from_notification_text(text: str | None) -> dict:
    """Extract aggressor character/corp/alliance IDs from ESI notification body.
    Supports both Orbital* style (aggressorID, aggressorCorpID, aggressorAllianceID)
    and StructureUnderAttack style (charID, allianceID, corpLinkData with corp ID in list).
    """
    out = {
        "aggressor_character_id": None,
        "aggressor_corporation_id": None,
        "aggressor_alliance_id": None,
    }
    if not text:
        return out
    try:
        in_corp_link_data = False
        last_numeric_in_list = None
        for line in text.splitlines():
            in_corp_link_data, last_numeric_in_list = _apply_aggressor_line(
                line.strip(), out, in_corp_link_data, last_numeric_in_list
            )
        if in_corp_link_data and last_numeric_in_list is not None:
            if out["aggressor_corporation_id"] is None:
                out["aggressor_corporation_id"] = last_numeric_in_list
    except (ValueError, IndexError):
        pass
    return out


def _attacker_line_from_notification_text(text: str | None) -> str:
    """Build a single line 'Character (Corp) [Alliance]' for the attacker from notification text, resolving IDs via ESI. Returns empty string if no aggressor or on resolve failure."""
    agg = _parse_aggressor_from_notification_text(text)
    ids = []
    if agg["aggressor_character_id"]:
        ids.append(agg["aggressor_character_id"])
    if agg["aggressor_corporation_id"]:
        ids.append(agg["aggressor_corporation_id"])
    if agg["aggressor_alliance_id"]:
        ids.append(agg["aggressor_alliance_id"])
    if not ids:
        return ""

    try:
        response = EsiClient(None).resolve_universe_names(ids)
        if not response.success():
            return ""
        resolved = {r["id"]: r["name"] for r in response.results()}
    except Exception:
        logger.debug(
            "Failed to resolve aggressor names for Discord ping", exc_info=True
        )
        return ""

    char_name = resolved.get(agg["aggressor_character_id"] or 0) or "?"
    corp_name = resolved.get(agg["aggressor_corporation_id"] or 0) or "?"
    alliance_name = (
        resolved.get(agg["aggressor_alliance_id"] or 0)
        if agg["aggressor_alliance_id"]
        else None
    )
    if alliance_name:
        return f"{char_name} ({corp_name}) [{alliance_name}]"
    return f"{char_name} ({corp_name})"


def _catalog_name(model, object_id: int | None) -> str | None:
    if not object_id:
        return None
    return (
        model.objects.filter(id=object_id)
        .values_list("name", flat=True)
        .first()
    )


def _parse_shield_level(text: str | None) -> float | None:
    if not text:
        return None
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("shieldLevel:"):
            try:
                return float(stripped.split()[-1])
            except (ValueError, IndexError):
                return None
    return None


def _orbital_ping_lines(ping: EveStructurePing) -> str:
    """Customs offices and skyhooks have no EveStructure row.

    The notification carries typeID and solarSystemID. Name those from
    the eveuniverse catalog instead of calling every orbital a skyhook.
    """
    parsed = _parse_structure_notification_lines(ping.text or "")
    type_name = _catalog_name(EveType, parsed["type_id"]) or "Orbital"
    lines = [f"Structure: {type_name} \n"]
    system_name = _catalog_name(EveSolarSystem, parsed["solar_system_id"])
    if system_name:
        lines.append(f"Location: {system_name} \n")
    elif parsed["solar_system_id"]:
        lines.append(f"Location: {parsed['solar_system_id']} \n")
    planet_name = _catalog_name(EvePlanet, parsed["planet_id"])
    if planet_name:
        lines.append(f"Planet: {planet_name} \n")
    elif parsed["planet_id"]:
        lines.append(f"Planet: {parsed['planet_id']} \n")
    shield = _parse_shield_level(ping.text)
    if shield is not None:
        lines.append(f"Shield: {shield * 100:.1f}% \n")
    return "".join(lines)


def discord_message_for_ping(ping: EveStructurePing) -> str:
    ping_text = ":scream: STRUCTURE UNDER ATTACK :scream: \n"

    structure = EveStructure.objects.filter(id=ping.structure_id).first()
    if structure:
        ping_text += (
            f"Structure: {structure.name} ({ping.structure_id}) \n"
            f"Type: {structure.type_name} ({structure.type_id}) \n"
            f"Location: {structure.system_name} \n"
        )
    elif ping.structure_id is not None and ping.structure_id < 0:
        ping_text += _orbital_ping_lines(ping)
    else:
        ping_text += f"Structure: {ping.structure_id} (not in database) \n"

    ping_text += (
        f"Event: {ping.notification_type} ({ping.notification_id}) \n"
        f"Time: {ping.event_time} \n"
    )
    # Include attacker (who is shooting) when present in notification text
    attacker_line = _attacker_line_from_notification_text(ping.text)
    if attacker_line:
        ping_text += f"Attacker: {attacker_line} \n"

    return ping_text
