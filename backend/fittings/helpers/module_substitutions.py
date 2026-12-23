"""Helpers for per-fitting module substitution admin filtering."""

from __future__ import annotations

import re
from collections.abc import Iterable

from django.db.models import Q, QuerySet
from eveuniverse.models import EveType

from fittings.eft import item_quantities, parse_eft_header

# Size / capacity tokens that distinguish families within an Eve group
# (e.g. 5MN MWDs vs 50MN MWDs; Medium extenders vs Large).
_SIZE_RE = re.compile(
    r"\b("
    r"\d+\s*MN|"
    r"\d+\s*GJ|"
    r"X-Large|Extra\s*Large|XX-Large|"
    r"Small|Medium|Large|Capital|Micro|Heavy|Civilian|Orbital"
    r")\b",
    re.IGNORECASE,
)

# Words that do not distinguish one module family from another.
_NOISE_WORDS = frozenset(
    {
        "ii",
        "i",
        "iii",
        "compact",
        "enduring",
        "restrained",
        "precise",
        "scoped",
        "limited",
        "ample",
        "focused",
        "modal",
        "gated",
        "anoding",
        "aftiles",
        "quad",
        "lif",
        "type",
        "a",
        "b",
        "c",
        "x",
        "y",
        "t8",
        "t6",
        "t2",
        "the",
        "and",
        "of",
        "mk",
        "mk1",
        "mk2",
        "mk3",
        "mk5",
    }
)

# Shared category nouns: alone they are not enough to call two types variants.
_GENERIC_WORDS = frozenset(
    {
        "laser",
        "missile",
        "launcher",
        "rocket",
        "torpedo",
        "bomb",
        "shield",
        "armor",
        "armour",
        "capacitor",
        "cargo",
        "drone",
        "sensor",
        "warp",
        "ship",
        "module",
        # Product-family nouns shared across damage-type siblings
        "hardener",
        "hardening",
        "membrane",
        "coating",
        "plating",
        "field",
        "resistance",
        "resist",
        "energized",
        "nano",
        "invulnerability",
        "dissipation",
        "warding",
        "amplifier",
    }
)

# Damage / spectrum tokens that must match when present on either name.
# Aliases collapse alternate EVE naming (Heat Dissipation = thermal, etc.).
_FAMILY_KEY_WORDS = frozenset(
    {
        "em",
        "thermal",
        "heat",
        "kinetic",
        "explosive",
        "multispectrum",
        "adaptive",
    }
)
_FAMILY_KEY_NORMALIZE = {
    "heat": "thermal",
    "adaptive": "omni",
    "multispectrum": "omni",
}


def fitting_item_names(eft_format: str) -> list[str]:
    """Unique EFT item names (modules, charges, drones, cargo) minus the hull."""
    ship, _ = parse_eft_header(eft_format or "")
    return sorted(
        name for name in item_quantities(eft_format or "") if name != ship
    )


def fitting_item_types(fitting) -> QuerySet[EveType]:
    """EveTypes present on the fitting's EFT (excluding the hull)."""
    names = fitting_item_names(getattr(fitting, "eft_format", "") or "")
    if not names:
        return EveType.objects.none()
    return EveType.objects.filter(name__in=names, published=True).order_by(
        "name"
    )


def size_token(name: str) -> str | None:
    match = _SIZE_RE.search(name or "")
    if not match:
        return None
    return re.sub(r"\s+", "", match.group(1)).upper()


def family_words(name: str) -> frozenset[str]:
    cleaned = _SIZE_RE.sub(" ", name or "")
    cleaned = re.sub(r"[^a-zA-Z\s]", " ", cleaned)
    words = []
    for raw in cleaned.lower().split():
        if raw in _NOISE_WORDS or len(raw) < 2:
            continue
        words.append(raw)
    return frozenset(words)


def family_keys(name: str) -> frozenset[str]:
    """Normalized damage/spectrum keys present in a module name."""
    keys: set[str] = set()
    for word in family_words(name) & _FAMILY_KEY_WORDS:
        keys.add(_FAMILY_KEY_NORMALIZE.get(word, word))
    return frozenset(keys)


def names_are_variants(preferred: str, candidate: str) -> bool:
    """True when two names of one Eve group are the same module in another
    quality (T1, compact, T2, faction)."""
    if size_token(preferred) != size_token(candidate):
        return False
    preferred_keys = family_keys(preferred)
    candidate_keys = family_keys(candidate)
    # Explosive hardeners must not match Kinetic / EM / omni siblings.
    if preferred_keys or candidate_keys:
        if preferred_keys != candidate_keys:
            return False
    preferred_words = family_words(preferred)
    candidate_words = family_words(candidate)
    if not preferred_words or not candidate_words:
        return False
    distinctive_preferred = preferred_words - _GENERIC_WORDS
    distinctive_candidate = candidate_words - _GENERIC_WORDS
    if distinctive_preferred or distinctive_candidate:
        return bool(distinctive_preferred & distinctive_candidate)
    return bool(preferred_words & candidate_words)


def types_are_variants(preferred: EveType, candidate: EveType) -> bool:
    """True when candidate is a meta/faction/T1–T2 sibling of preferred."""
    if preferred.pk == candidate.pk:
        return False
    if preferred.eve_group_id != candidate.eve_group_id:
        return False
    return names_are_variants(preferred.name, candidate.name)


def variant_types_for(eve_type: EveType) -> QuerySet[EveType]:
    """Published types in the same group that look like variants of eve_type."""
    if not eve_type or not eve_type.eve_group_id:
        return EveType.objects.none()
    candidates = EveType.objects.filter(
        eve_group_id=eve_type.eve_group_id,
        published=True,
    ).exclude(pk=eve_type.pk)
    size = size_token(eve_type.name)
    if size:
        # \b5MN\b must not match 50MN; allow optional space between digits and MN/GJ.
        if size.endswith("MN"):
            digits = size[:-2]
            pattern = rf"(?i)\b{re.escape(digits)}\s*MN\b"
        elif size.endswith("GJ"):
            digits = size[:-2]
            pattern = rf"(?i)\b{re.escape(digits)}\s*GJ\b"
        else:
            pattern = rf"(?i)\b{re.escape(size)}\b"
        candidates = candidates.filter(name__regex=pattern)

    preferred_words = family_words(eve_type.name)
    distinctive = preferred_words - _GENERIC_WORDS
    match_words = distinctive or preferred_words
    # Prefer damage-type tokens so the DB prefilter stays on the same resist.
    key_words = preferred_words & _FAMILY_KEY_WORDS
    if key_words:
        match_words = key_words
    if not match_words:
        return EveType.objects.none()

    name_q = Q()
    for word in match_words:
        name_q |= Q(name__icontains=word)
    # Omni aliases: Adaptive <-> Multispectrum
    if family_keys(eve_type.name) == frozenset({"omni"}):
        name_q |= Q(name__icontains="adaptive") | Q(
            name__icontains="multispectrum"
        )
    # Thermal shield hardeners are often named Heat Dissipation Field.
    if "thermal" in family_keys(eve_type.name) or "heat" in preferred_words:
        name_q |= Q(name__icontains="thermal") | Q(name__icontains="heat")
    candidates = candidates.filter(name_q)

    matching_ids = [
        row.pk
        for row in candidates.only("id", "name", "eve_group_id")
        if types_are_variants(eve_type, row)
    ]
    if not matching_ids:
        return EveType.objects.none()
    return EveType.objects.filter(pk__in=matching_ids).order_by("name")


def variant_types_for_fitting_items(
    fit_types: Iterable[EveType],
) -> QuerySet[EveType]:
    """Union of variants for every type on the fitting (for new-row dropdowns)."""
    fit_list = list(fit_types)
    if not fit_list:
        return EveType.objects.none()
    ids: set[int] = set()
    for eve_type in fit_list:
        ids.update(variant_types_for(eve_type).values_list("pk", flat=True))
    if not ids:
        return EveType.objects.none()
    return EveType.objects.filter(pk__in=ids).order_by("name")
