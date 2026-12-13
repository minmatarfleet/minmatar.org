"""What kind of haul a courier contract is, from its issuer and description.

The calculator's contract instructions put ``EXPRESS`` and ``URGENT`` in
the contract's description; the contract sync reads them back here. A
description is free text, so each word also needs proof:

- ``urgent``: the description says URGENT and the issuer may mark a haul
  Urgent (a Fleet Commander, as ``freeform.can_mark_urgent``). From anyone
  else the word is ignored.
- ``express``: the reward check found the reward reaches the Express
  quote (``FreightContractCheck.express``), tagged or not; or the
  description says EXPRESS and the reward covers the Express fee
  (``FreightPricingSettings.express_fee_millions``), less any discount
  code the contract's check honoured.
- ``corporation``: an alliance logistics contract, issued for a listed
  corporation (``FreightServiceCorporation``).
- ``standard``: everything else.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from eveonline.models import EveCharacter
from freight.helpers.discounts import discount_isk
from freight.helpers.pricing import millions_to_isk
from freight.models import (
    FreightContractCheck,
    FreightPricingSettings,
    FreightServiceCorporation,
)
from tribes.models import TribeGroupMembership

STANDARD = "standard"
CORPORATION = "corporation"
EXPRESS = "express"
URGENT = "urgent"

# The group whose members may mark a haul Urgent.
FLEET_COMMANDERS_GROUP_CODE = "pulse.fleet-commanders"

_TAGS = re.compile(r"\b(urgent|express)\b", re.IGNORECASE)


@dataclass
class KindContext:
    """What a batch of contracts is checked against, loaded once."""

    service_ids: set[int] = field(default_factory=set)
    # Issuer character ids whose pilot may mark a haul Urgent.
    urgent_issuer_ids: set[int] = field(default_factory=set)
    # The Express fee in ISK: an Express contract's reward covers it.
    express_fee: int = 0
    # Contract id -> the discount percentage its check honoured.
    discounts: dict[int, int] = field(default_factory=dict)
    # Contracts whose reward check found the Express price paid.
    express_ids: set[int] = field(default_factory=set)


def _checks(contracts) -> tuple[dict[int, int], set[int]]:
    """Honoured discounts and Express-by-price, from the stored checks."""
    ids = [contract.contract_id for contract in contracts]
    if not ids:
        return {}, set()
    discounts, express_ids = {}, set()
    for contract_id, percent, express in FreightContractCheck.objects.filter(
        contract_id__in=ids
    ).values_list("contract_id", "discount_percent", "express"):
        if percent:
            discounts[contract_id] = percent
        if express:
            express_ids.add(contract_id)
    return discounts, express_ids


def service_corporation_ids() -> set[int]:
    return set(
        FreightServiceCorporation.objects.values_list(
            "corporation_id", flat=True
        )
    )


def fleet_commander_users():
    """User ids of active Fleet Commanders, as a subquery."""
    return TribeGroupMembership.objects.filter(
        tribe_group__code=FLEET_COMMANDERS_GROUP_CODE,
        status=TribeGroupMembership.STATUS_ACTIVE,
    ).values("user_id")


def urgent_issuer_ids(character_ids) -> set[int]:
    """The characters, of these, whose pilot is an active Fleet Commander."""
    ids = {int(cid) for cid in character_ids if cid}
    if not ids:
        return set()
    return set(
        EveCharacter.objects.filter(
            character_id__in=ids, user_id__in=fleet_commander_users()
        ).values_list("character_id", flat=True)
    )


def contract_tags(contract) -> set[str]:
    return {tag.lower() for tag in _TAGS.findall(contract.title or "")}


def kind_context(contracts) -> KindContext:
    """Load what ``contract_kind`` needs for these contracts."""
    urgent_issuers = [
        contract.issuer_id
        for contract in contracts
        if URGENT in contract_tags(contract)
    ]
    settings = FreightPricingSettings.load()
    discounts, express_ids = _checks(contracts)
    return KindContext(
        service_ids=service_corporation_ids(),
        urgent_issuer_ids=urgent_issuer_ids(urgent_issuers),
        express_fee=millions_to_isk(settings.express_fee_millions or 0),
        discounts=discounts,
        express_ids=express_ids,
    )


def is_corporation_service(contract, service_ids: set[int]) -> bool:
    return bool(
        contract.for_corporation
        and contract.issuer_corporation_id
        and int(contract.issuer_corporation_id) in service_ids
    )


def contract_kind(contract, context: KindContext) -> str:
    """The most specific kind: urgent, express, corporation or standard."""
    tags = contract_tags(contract)
    if (
        URGENT in tags
        and contract.issuer_id
        and int(contract.issuer_id) in context.urgent_issuer_ids
    ):
        return URGENT
    if contract.contract_id in context.express_ids:
        return EXPRESS
    if EXPRESS in tags:
        percent = context.discounts.get(contract.contract_id, 0)
        fee = context.express_fee - discount_isk(context.express_fee, percent)
        if int(contract.reward or 0) >= fee:
            return EXPRESS
    if is_corporation_service(contract, context.service_ids):
        return CORPORATION
    return STANDARD
