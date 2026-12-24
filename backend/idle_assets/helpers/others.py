"""Other pilots' fitting items that our orders need, inside what the viewer may
see (`Scope`), and the names behind a pile of ships or items."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta

from django.contrib.auth.models import User
from django.db.models import F, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone
from eveuniverse.models import EveType

from eveonline.helpers.characters.identity import primary_refs_for_users
from idle_assets.helpers.places import Place, places
from idle_assets.helpers.scopes import Scope
from idle_assets.models import AssetAsk
from industry.models import CharacterStock
from market.helpers.fitting_buy_needs import order_needs
from market.helpers.pricing import get_prices_by_type_id

# An answer, or none, is out of date after this, and we may ask again.
ASK_LASTS = timedelta(days=30)
SHIP_CATEGORY_ID = 6


@dataclass(frozen=True)
class Pile:
    """What one pilot has of one kind in one place, over their characters."""

    user_id: int
    type_id: int
    location_id: int
    count: int

    @property
    def key(self) -> tuple[int, int, int]:
        return (self.user_id, self.type_id, self.location_id)


@dataclass(frozen=True)
class PilotRow:
    pile: Pile
    pilot_id: int
    pilot_name: str
    type_name: str
    place: Place
    last_used: datetime | None
    # None when nobody asked lately, "" while there is no answer.
    answer: str | None


def _piles(rows, location: str, units: str, scope: Scope) -> list[Pile]:
    """One row per owner, type and place. The database adds them up."""
    grouped = (
        rows.filter(
            scope.characters_q("character__"), character__esi_deleted=False
        )
        .annotate(
            owner=Coalesce(
                F("character__user_id"), F("character__token__user_id")
            ),
            place=(
                Coalesce(F(location), F("location_id"))
                if location != "location_id"
                else F("location_id")
            ),
        )
        .filter(owner__isnull=False)
        .order_by()
        .values_list("owner", "type_id", "place")
        .annotate(units=Sum(units))
    )
    piles = [
        Pile(*row)
        for row in grouped
        if row[0] not in scope.hidden_user_ids
        and row[2] not in scope.hidden_location_ids
    ]
    if not scope.hidden_system_ids:
        return piles
    found = places({pile.location_id for pile in piles})
    return [
        pile
        for pile in piles
        if found[pile.location_id].system_id not in scope.hidden_system_ids
    ]


def _latest_answers(piles: list[Pile]) -> dict[tuple[int, int, int], str]:
    asks = AssetAsk.objects.filter(
        pilot_id__in={pile.user_id for pile in piles},
        created_at__gte=timezone.now() - ASK_LASTS,
    ).order_by("created_at", "id")
    return {
        (ask.pilot_id, ask.type_id, ask.from_location_id): ask.answer
        for ask in asks
    }


def pilot_rows(
    piles: list[Pile], used: dict[tuple[int, int], datetime] | None = None
) -> list[PilotRow]:
    """With names, the biggest pile first."""
    user_ids = {pile.user_id for pile in piles}
    # Somebody without a main is still somebody: they are in the totals.
    mains = {
        user_id: (0, username)
        for user_id, username in User.objects.filter(
            id__in=user_ids
        ).values_list("id", "username")
    } | primary_refs_for_users(user_ids)
    names = dict(
        EveType.objects.filter(
            id__in={pile.type_id for pile in piles}
        ).values_list("id", "name")
    )
    found = places({pile.location_id for pile in piles})
    answers = _latest_answers(piles)
    rows = [
        PilotRow(
            pile=pile,
            pilot_id=mains[pile.user_id][0],
            pilot_name=mains[pile.user_id][1],
            type_name=names.get(pile.type_id, str(pile.type_id)),
            place=found[pile.location_id],
            last_used=(used or {}).get((pile.user_id, pile.type_id)),
            answer=answers.get(pile.key),
        )
        for pile in piles
        if pile.user_id in mains
    ]
    rows.sort(key=lambda row: (-row.pile.count, row.pilot_name))
    return rows


# Fitting items --------------------------------------------------------------


@dataclass(frozen=True)
class NeededFromPilots:
    type_id: int
    type_name: str
    need: int
    have: int
    # At Jita's price, for all the pilots have.
    worth: int


def needed_from_pilots(
    scope: Scope, type_id: int | None = None
) -> tuple[list[NeededFromPilots], list[Pile]]:
    need: Counter = Counter()
    own: dict[int, Counter] = defaultdict(Counter)
    for order in order_needs():
        need.update(order.units)
        own[order.owner_id].update(order.units)
    if type_id is not None:
        need = Counter({type_id: need[type_id]} if need[type_id] else {})
    # An order can want the hull too. Whose hulls lie where is for the other
    # lists, which know which ones to leave out.
    hulls = EveType.objects.filter(
        id__in=list(need), eve_group__eve_category_id=SHIP_CATEGORY_ID
    ).values_list("id", flat=True)
    for hull in hulls:
        del need[hull]
    piles = _piles(
        CharacterStock.objects.filter(type_id__in=list(need)),
        "location_id",
        "quantity",
        scope,
    )
    # Nobody sells to their own order.
    piles = [
        pile
        for pile in piles
        if need[pile.type_id] > own[pile.user_id][pile.type_id]
    ]
    have: Counter = Counter()
    for pile in piles:
        have[pile.type_id] += pile.count
    names = dict(
        EveType.objects.filter(id__in=list(have)).values_list("id", "name")
    )
    prices = get_prices_by_type_id(sorted(have))
    items = [
        NeededFromPilots(
            type_id=key,
            type_name=names.get(key, str(key)),
            need=need[key],
            have=units,
            worth=units * prices.get(key, 0),
        )
        for key, units in have.items()
    ]
    items.sort(key=lambda item: (-item.worth, item.type_name))
    return items, piles
