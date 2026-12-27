"""
Fits as one file in EVE's fitting XML, which pyfa and the EVE client import.

The layout is the one pyfa writes (``service/port/xml.py``)::

    <fittings count="1">
      <fitting name="AC Rifter">
        <description value="..." />
        <shipType value="Rifter" />
        <hardware slot="hi slot 0" type="200mm AutoCannon II" />
        <hardware slot="drone bay" qty="5" type="Hobgoblin II" />
        <hardware slot="cargo" qty="1000" type="Fusion S" />
      </fitting>
    </fittings>

It has no place for a loaded charge, so a full load of it goes in the cargo.
"""

import logging
import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from xml.etree import ElementTree

from eveuniverse.models import EveType, EveTypeDogmaAttribute

from fittings.eft import EftItem, parse_eft_items
from fittings.models import EveFitting
from fleets.helpers.eft_items import module_slots_for

logger = logging.getLogger(__name__)

# EveCategory ids.
_DRONE = 18
_STRUCTURE = 65
_FIGHTER = 87

_BAYS = {_DRONE: "drone bay", _FIGHTER: "fighter bay"}
_CARGO = "cargo"
_SLOTS = {
    "low": "low slot",
    "mid": "med slot",
    "high": "hi slot",
    "rig": "rig slot",
    "subsystem": "subsystem slot",
}

# Dogma attribute that says which subsystem slot a subsystem goes in, from 125.
_SUBSYSTEM_SLOT_ATTRIBUTE = 1366
_FIRST_SUBSYSTEM_SLOT = 125

# What pyfa cuts a description to for the EVE client.
_DESCRIPTION_LIMIT = 400
# Characters XML 1.0 can't hold, even escaped: one would break the whole file.
_NOT_XML = re.compile(
    r"[^\t\n\r\x20-\uD7FF\uE000-\uFFFD\U00010000-\U0010FFFF]"
)


@dataclass
class _Entry:
    name: str
    ship_id: int
    description: str
    items: list[EftItem]


@dataclass
class _Universe:
    """What the entries' names mean, read once for the whole file."""

    types: dict[str, EveType]
    slots: dict[str, str]
    subsystem_slots: dict[int, int]


def _entries(fittings: Iterable[EveFitting]) -> list[_Entry]:
    entries = []
    for fitting in fittings:
        entries.append(
            _Entry(
                name=fitting.name,
                ship_id=fitting.ship_id,
                description=fitting.description or "",
                items=parse_eft_items(fitting.eft_format),
            )
        )
        for refit in fitting.refits.all():
            about = [f"Refit of {fitting.name}", refit.description or ""]
            entries.append(
                _Entry(
                    name=refit.name,
                    ship_id=fitting.ship_id,
                    description="\n".join(about).strip(),
                    items=parse_eft_items(refit.eft_format),
                )
            )
    return entries


def _read_universe(entries: list[_Entry]) -> _Universe:
    items = [item for entry in entries for item in entry.items]
    names = {item.name for item in items}
    names |= {item.charge for item in items if item.charge}
    types = {
        eve_type.name: eve_type
        for eve_type in EveType.objects.filter(name__in=names).select_related(
            "eve_group"
        )
    }
    slots = module_slots_for({item.name for item in items if not item.stacked})
    subsystems = [
        types[name].id
        for name, slot in slots.items()
        if slot == "subsystem" and name in types
    ]
    subsystem_slots = {
        type_id: int(value) - _FIRST_SUBSYSTEM_SLOT
        for type_id, value in EveTypeDogmaAttribute.objects.filter(
            eve_type_id__in=subsystems,
            eve_dogma_attribute_id=_SUBSYSTEM_SLOT_ATTRIBUTE,
        ).values_list("eve_type_id", "value")
    }
    return _Universe(types, slots, subsystem_slots)


def _full_load(module: EveType, charge: EveType) -> int:
    """How many of the charge the module holds; 1 for a script or no data."""
    if not module.capacity or not charge.volume:
        return 1
    # The nudge keeps 0.3 / 0.1 at 3.
    return max(1, int(module.capacity / charge.volume + 1e-6))


def _text(value: str) -> str:
    return _NOT_XML.sub("", value)


def _description(entry: _Entry, unknown: list[str]) -> str:
    text = entry.description.strip()
    if unknown:
        text = f"Left out, unknown item: {', '.join(unknown)}\n{text}".strip()
    if len(text) > _DESCRIPTION_LIMIT:
        text = f"{text[:_DESCRIPTION_LIMIT - 3]}..."
    return re.sub(r"[\r\n]+", "<br>", _text(text))


def _add_fitting(
    root: ElementTree.Element,
    entry: _Entry,
    ship_name: str,
    universe: _Universe,
) -> None:
    fitted: list[tuple[str, str]] = []
    bays: dict[str, Counter] = {
        bay: Counter() for bay in (*_BAYS.values(), _CARGO)
    }
    next_index: Counter = Counter()
    unknown: list[str] = []

    for item in entry.items:
        eve_type = universe.types.get(item.name)
        if not eve_type:
            unknown.append(item.name)
            continue
        slot = None if item.stacked else universe.slots.get(item.name)
        if slot in _SLOTS:
            index = next_index[slot]
            next_index[slot] += 1
            if slot == "subsystem":
                index = universe.subsystem_slots.get(eve_type.id, index)
            fitted.append((f"{_SLOTS[slot]} {index}", item.name))
        else:
            bay = _BAYS.get(eve_type.eve_group.eve_category_id, _CARGO)
            bays[bay][item.name] += item.quantity
        if not item.charge:
            continue
        charge = universe.types.get(item.charge)
        if charge:
            bays[_CARGO][item.charge] += _full_load(eve_type, charge)
        else:
            unknown.append(item.charge)

    unknown = list(dict.fromkeys(unknown))
    if unknown:
        logger.info(
            "Fitting XML: %s has items the site doesn't know: %s",
            entry.name,
            ", ".join(unknown),
        )

    fitting = ElementTree.SubElement(root, "fitting", name=_text(entry.name))
    ElementTree.SubElement(
        fitting, "description", value=_description(entry, unknown)
    )
    ElementTree.SubElement(fitting, "shipType", value=ship_name)
    for place, name in fitted:
        ElementTree.SubElement(fitting, "hardware", slot=place, type=name)
    for bay, contents in bays.items():
        for name, quantity in contents.items():
            ElementTree.SubElement(
                fitting, "hardware", qty=str(quantity), slot=bay, type=name
            )


def fittings_xml(fittings: Iterable[EveFitting]) -> bytes | None:
    """
    The fits and their refits as one XML file, each refit as its own entry.

    Structures are left out, and so is a hull the site doesn't know. An
    unknown item is left out of its fit, whose description then names it.
    None when no fit is left. Prefetch ``refits``.
    """
    fittings = list(fittings)
    hulls = {
        eve_type.id: eve_type.name
        for eve_type in EveType.objects.filter(
            id__in={fitting.ship_id for fitting in fittings}
        ).exclude(eve_group__eve_category_id=_STRUCTURE)
    }
    entries = _entries(f for f in fittings if f.ship_id in hulls)
    if not entries:
        return None
    universe = _read_universe(entries)
    root = ElementTree.Element("fittings", count=str(len(entries)))
    for entry in entries:
        _add_fitting(root, entry, hulls[entry.ship_id], universe)
    ElementTree.indent(root)
    return ElementTree.tostring(root, encoding="utf-8", xml_declaration=True)
