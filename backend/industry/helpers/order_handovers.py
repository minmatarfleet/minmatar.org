"""Which finished contracts only handed over an industry order.

A delivery is recorded twice: on the order, and as the contract that carried
the ships. Anything that adds the two up has to leave the contract out.

A contract is a handover when its title holds the invoice link the order page
gives the builder, or when the builder's own pilot issued it to the order's
side for no more ships than were delivered.
"""

from __future__ import annotations

import re
import string
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta

from django.db.models import Q

from eveonline.helpers.characters.identity import owner_user_ids
from eveonline.models import EveAlliance, EveCharacter, EveCorporation
from industry.models import IndustryOrderItemAssignment

# Builders sometimes mark a delivery first and send the contract later.
LATE_CONTRACT = timedelta(days=14)

# Same alphabet and packing as frontend/app/src/helpers/url_encoding.ts.
_BASE62 = string.digits + string.ascii_lowercase + string.ascii_uppercase
_INVOICE_RE = re.compile(r"/invoice/([0-9A-Za-z]+)")


@dataclass(frozen=True)
class FinishedContract:
    contract_id: int
    title: str
    issued_at: datetime | None
    completed_at: datetime
    issuer_id: int
    recipient_ids: frozenset[int]
    units: dict[int, int]  # hull type id -> units


def invoice_ids(title: str) -> tuple[int, int, int] | None:
    """(order id, item id, assignment id) from an invoice link."""
    match = _INVOICE_RE.search(title or "")
    if not match:
        return None
    packed = 0
    for char in match.group(1):
        packed = packed * 62 + _BASE62.index(char)
    mask = 0xFFFFFF
    return (packed >> 48) & mask, (packed >> 24) & mask, packed & mask


def _entity_ids_by_name(names: set[str]) -> dict[str, set[int]]:
    """Lower-cased name -> ids of the pilots and groups that carry it."""
    found = defaultdict(set)
    if not names:
        return found
    for model, id_field, name_field in (
        (EveCharacter, "character_id", "character_name"),
        (EveCorporation, "corporation_id", "name"),
        (EveAlliance, "alliance_id", "name"),
    ):
        match = Q()
        for name in names:
            match |= Q(**{f"{name_field}__iexact": name})
        for entity_id, name in model.objects.filter(match).values_list(
            id_field, name_field
        ):
            found[(name or "").lower()].add(entity_id)
    return found


class _Deliveries:
    """Finished deliveries, and how much of each has no contract yet."""

    def __init__(self, contracts: list[FinishedContract]):
        first = min(c.issued_at or c.completed_at for c in contracts)
        self.by_id = {
            a.pk: a
            for a in IndustryOrderItemAssignment.objects.filter(
                delivered_at__gte=first - LATE_CONTRACT,
                delivered_quantity__gt=0,
            ).select_related("character", "order_item__order__character")
        }
        self.left = {pk: a.delivered_quantity for pk, a in self.by_id.items()}
        self.by_order = defaultdict(list)
        for a in self.by_id.values():
            self.by_order[a.order_item.order_id].append(a)
        orders = [a.order_item.order for a in self.by_id.values()]
        self.named = _entity_ids_by_name(
            {(o.contract_to or "").strip() for o in orders} - {""}
        )
        self.users = owner_user_ids(
            {c.issuer_id for c in contracts}
            | {i for c in contracts for i in c.recipient_ids}
            | {a.character.character_id for a in self.by_id.values()}
            | {o.character.character_id for o in orders if o.character_id}
        )

    def same_pilot(self, one: int, other: int) -> bool:
        if one == other:
            return True
        user = self.users.get(one)
        return user is not None and user == self.users.get(other)

    def invoiced(self, contract: FinishedContract):
        ids = invoice_ids(contract.title)
        assignment = self.by_id.get(ids[2]) if ids else None
        if assignment is None:
            return None
        item = assignment.order_item
        if (item.order_id, item.pk) != ids[:2]:
            return None
        return assignment if item.eve_type_id in contract.units else None

    def is_order_side(self, order, recipient_ids) -> bool:
        named = self.named[(order.contract_to or "").strip().lower()]
        if named & recipient_ids:
            return True
        if not order.character_id:
            return False
        owner = order.character
        return owner.corporation_id in recipient_ids or any(
            self.same_pilot(owner.character_id, i) for i in recipient_ids
        )

    def carried(self, order, contract: FinishedContract) -> dict | None:
        """assignment id -> units, when the contract's ships all belong to
        this order's deliveries by the pilot who issued it."""
        issued = contract.issued_at or contract.completed_at
        if contract.completed_at < order.created_at:
            return None
        taken = {}
        for type_id, units in contract.units.items():
            for a in self.by_order[order.pk]:
                if (
                    a.order_item.eve_type_id != type_id
                    or issued > a.delivered_at + LATE_CONTRACT
                    or not self.same_pilot(
                        a.character.character_id, contract.issuer_id
                    )
                ):
                    continue
                part = min(units, self.left[a.pk])
                if part:
                    taken[a.pk] = part
                    units -= part
            if units:
                return None
        return taken


def handover_contract_ids(contracts: list[FinishedContract]) -> set[int]:
    """Ids of the contracts that only handed over an order's delivery."""
    contracts = [c for c in contracts if c.units]
    if not contracts:
        return set()
    deliveries = _Deliveries(contracts)
    handovers = set()
    rest = []
    for contract in contracts:
        assignment = deliveries.invoiced(contract)
        if assignment is None:
            rest.append(contract)
            continue
        handovers.add(contract.contract_id)
        units = contract.units[assignment.order_item.eve_type_id]
        deliveries.left[assignment.pk] = max(
            0, deliveries.left[assignment.pk] - units
        )
    for contract in sorted(rest, key=lambda c: c.completed_at):
        for assignments in deliveries.by_order.values():
            order = assignments[0].order_item.order
            if not deliveries.is_order_side(order, contract.recipient_ids):
                continue
            taken = deliveries.carried(order, contract)
            if taken:
                for pk, units in taken.items():
                    deliveries.left[pk] -= units
                handovers.add(contract.contract_id)
                break
    return handovers
