"""What the site can check about a corporation before it joins Associates.

Everything is read from ESI when the CEO asks, with one attempt each: the
CEO is waiting on the page, and "Check again" must see what they just did in
EVE. See docs/applications/associates.md.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from eveuniverse.models import EveSolarSystem, EveType

from eveonline.client import (
    CHAR_ESI_SUSPENDED,
    EsiClient,
    NO_VALID_ACCESS_TOKEN,
    NO_VALID_ESI_TOKEN,
)
from eveonline.constants import FL33T_MEMBER_ALLIANCE_IDS
from eveonline.helpers.characters.identity import owned_by_q
from eveonline.models import EveCharacter

# NPC corporations; nobody on the site is their CEO.
NPC_CORPORATION_IDS = range(1_000_000, 2_000_000)
CUSTOMS_OFFICE_TYPE_ID = 2233
# The affiliation route takes 1,000 characters at a time.
MAX_CHARACTERS = 1000

# The CEO's token can't answer (no scope, broken, or 403 for a missing
# role): not a fault, the CEO is asked instead.
_CANT_READ = {
    CHAR_ESI_SUSPENDED,
    NO_VALID_ACCESS_TOKEN,
    NO_VALID_ESI_TOKEN,
    403,
}


class EsiUnavailable(Exception):
    """ESI didn't answer; the pilot can only try again."""


@dataclass(frozen=True)
class LedCorporation:
    corporation_id: int
    name: str
    member_count: int
    ceo_character_id: int
    ceo_name: str
    alliance_id: int | None = None


@dataclass(frozen=True)
class OwnedStructure:
    name: str
    type_id: int
    type_name: str


@dataclass
class Checks:
    corporation: LedCorporation
    alliance_name: str = ""
    structures: list[OwnedStructure] = field(default_factory=list)
    # Structures and customs offices could both be read.
    structures_checked: bool = False

    @property
    def ready(self) -> bool:
        return not self.corporation.alliance_id and not self.structures


def _results(response):
    if not response.success():
        raise EsiUnavailable(response.error_text())
    return response.results()


def _names(ids: set[int], model) -> dict[int, str]:
    """Names from our own data, and from ESI for the ids it lacks."""
    names = dict(model.objects.filter(id__in=ids).values_list("id", "name"))
    missing = sorted(ids - names.keys())
    if missing:
        response = EsiClient(None).resolve_universe_names(missing)
        # A name is a nicety: the row still says there is a structure.
        for row in (response.results() or []) if response.success() else []:
            names[row["id"]] = row["name"]
    return names


def led_corporations(
    user, only_corporation_id: int | None = None
) -> list[LedCorporation]:
    """Corporations outside our alliances whose CEO is on this account.

    One affiliation call for all the characters, then one public call per
    corporation they are in.
    """
    names = dict(
        EveCharacter.objects.filter(owned_by_q(user.id), esi_deleted=False)
        .order_by("id")
        .values_list("character_id", "character_name")[:MAX_CHARACTERS]
    )
    if not names:
        return []
    client = EsiClient(None)
    rows = _results(client.get_character_affiliations(sorted(names)))
    corporation_ids = {
        row["corporation_id"]
        for row in rows
        if row["corporation_id"] not in NPC_CORPORATION_IDS
        and row.get("alliance_id") not in FL33T_MEMBER_ALLIANCE_IDS
    }
    if only_corporation_id is not None:
        corporation_ids &= {only_corporation_id}
    led = []
    for corporation_id in corporation_ids:
        public = _results(client.get_corporation(corporation_id))
        ceo_id = public["ceo_id"]
        if ceo_id in names:
            led.append(
                LedCorporation(
                    corporation_id=corporation_id,
                    name=public["name"],
                    member_count=public["member_count"],
                    ceo_character_id=ceo_id,
                    ceo_name=names[ceo_id],
                    alliance_id=public.get("alliance_id"),
                )
            )
    return sorted(led, key=lambda row: row.name.lower())


def _owned(response) -> list[dict] | None:
    """The rows, or None when this CEO's token can't read them."""
    if response.response_code in _CANT_READ:
        return None
    return _results(response) or []


def run_checks(corporation: LedCorporation) -> Checks:
    checks = Checks(corporation)
    if corporation.alliance_id:
        alliance = _results(
            EsiClient(None).get_alliance(corporation.alliance_id)
        )
        checks.alliance_name = alliance["name"]
        # They leave it first; the structures are read on the next check.
        return checks
    client = EsiClient(corporation.ceo_character_id)
    structures = _owned(client.get_corp_structures(corporation.corporation_id))
    offices = _owned(
        client.get_corp_customs_offices(corporation.corporation_id)
    )
    checks.structures_checked = structures is not None and offices is not None
    types = _names({row["type_id"] for row in structures or []}, EveType)
    systems = _names(
        {row["system_id"] for row in offices or []}, EveSolarSystem
    )
    checks.structures = [
        OwnedStructure(
            name=row.get("name") or types.get(row["type_id"], ""),
            type_id=row["type_id"],
            type_name=types.get(row["type_id"], ""),
        )
        for row in structures or []
    ] + [
        OwnedStructure(
            name=systems.get(row["system_id"], ""),
            type_id=CUSTOMS_OFFICE_TYPE_ID,
            type_name="Customs office",
        )
        for row in offices or []
    ]
    return checks
