"""How the contracts of an export offer stand in game.

Read from the contracts the site already mirrors, never set by anyone: a
contract is ready when it is from the right pilot to the right buyer, with
the right ships, at the right station and price.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import datetime

from django.utils import timezone
from eveuniverse.models import EveType

from eveonline.models import EveCharacterContract
from idle_assets.models import ExportContract, ExportOffer

SAID_YES, READY, BOUGHT, LAPSED = "said_yes", "ready", "bought", "lapsed"
ACCEPTED = frozenset({"finished", "finished_issuer", "finished_contractor"})
SHIP_CATEGORY = 6


def _in_game(rows: list[ExportContract]) -> list[EveCharacterContract]:
    """Every contract that could be one of these, the oldest first."""
    if not rows:
        return []
    sellers = {row.character for row in rows}
    buyers = {row.invite.offer.buyer for row in rows}
    return list(
        EveCharacterContract.objects.filter(
            # Mirrored from either side's list. The table is only indexed by
            # whose list it was.
            character__in=sellers | buyers,
            type="item_exchange",
            for_corporation=False,
            issuer_id__in={row.character_id for row in sellers},
            assignee_id__in={row.character_id for row in buyers},
            date_issued__gte=min(row.invite.accepted_at for row in rows),
            items_fetched_at__isnull=False,
        )
        .prefetch_related("items")
        .order_by("date_issued", "contract_id")
    )


def _hulls(contracts: list[EveCharacterContract]) -> set[int]:
    return set(
        EveType.objects.filter(
            id__in={
                item.type_id
                for contract in contracts
                for item in contract.items.all()
            },
            eve_group__eve_category_id=SHIP_CATEGORY,
        ).values_list("id", flat=True)
    )


def _is_for(
    contract: EveCharacterContract, row: ExportContract, hulls: set[int]
) -> bool:
    ships: Counter = Counter()
    for item in contract.items.all():
        # The buyer would have to hand something over.
        if not item.is_included:
            return False
        # A ship may be sold with its fit still on it.
        if item.type_id in hulls:
            ships[item.type_id] += item.quantity
    offer = row.invite.offer
    return (
        contract.issuer_id == row.character.character_id
        and contract.assignee_id == offer.buyer.character_id
        and contract.start_location_id == offer.location_id
        and contract.price == row.price
        and row.invite.accepted_at
        <= contract.date_issued
        <= row.invite.accepted_at + ExportOffer.YES_LASTS
        and ships
        == Counter({ship.type_id: ship.count for ship in row.ships.all()})
    )


def _state(contract: EveCharacterContract) -> str | None:
    if contract.status in ACCEPTED:
        return BOUGHT
    if contract.status == "outstanding" and (
        contract.date_expired is None or contract.date_expired > timezone.now()
    ):
        return READY
    return None


@dataclass(frozen=True)
class Standing:
    state: str
    # When the buyer took the contract.
    bought_at: datetime | None = None


def contract_standings(rows: list[ExportContract]) -> dict[int, Standing]:
    """Contract's pk -> how it stands. One in-game contract serves one row."""
    contracts = _in_game(rows)
    hulls = _hulls(contracts)
    lapsed = timezone.now() - ExportOffer.YES_LASTS
    taken: set[int] = set()
    out = {}
    for row in sorted(rows, key=lambda row: (row.invite.accepted_at, row.pk)):
        out[row.pk] = Standing(
            LAPSED if row.invite.accepted_at < lapsed else SAID_YES
        )
        fits = [
            contract
            for contract in contracts
            if contract.contract_id not in taken
            and _state(contract)
            and _is_for(contract, row, hulls)
        ]
        # One that was bought before one that waits.
        best = min(
            fits, key=lambda contract: _state(contract) != BOUGHT, default=None
        )
        if best is not None:
            taken.add(best.contract_id)
            state = _state(best)
            out[row.pk] = Standing(
                state,
                (
                    best.date_completed
                    or best.date_accepted
                    or best.updated_at
                    if state == BOUGHT
                    else None
                ),
            )
    return out
