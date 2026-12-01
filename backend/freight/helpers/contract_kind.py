"""What kind of haul a courier contract is, from its issuer and description.

The calculator's "Copy contract details" puts ``EXPRESS`` and ``URGENT`` in
the contract's description; the contract sync reads them back here.

- ``corporation``: a corporation contract from a service corporation
  (``FreightServiceCorporation``), hauled at cost.
- ``express``: the description says EXPRESS (the Express fee is in the
  reward and the contract runs on the short Express windows).
- ``urgent``: a corporation contract whose description says URGENT. Only
  freight managers and Fleet Commanders may quote one; the Discord post
  pings the Freighters only when the issuer is one of them.
- ``standard``: everything else.
"""

from __future__ import annotations

import re

from freight.models import FreightServiceCorporation

STANDARD = "standard"
CORPORATION = "corporation"
EXPRESS = "express"
URGENT = "urgent"

_TAGS = re.compile(r"\b(urgent|express)\b", re.IGNORECASE)


def service_corporation_ids() -> set[int]:
    return set(
        FreightServiceCorporation.objects.values_list(
            "corporation_id", flat=True
        )
    )


def contract_tags(contract) -> set[str]:
    return {tag.lower() for tag in _TAGS.findall(contract.title or "")}


def is_corporation_service(contract, service_ids: set[int]) -> bool:
    return bool(
        contract.for_corporation
        and contract.issuer_corporation_id
        and int(contract.issuer_corporation_id) in service_ids
    )


def contract_kind(contract, service_ids: set[int]) -> str:
    """The most specific kind: urgent, express, corporation or standard."""
    tags = contract_tags(contract)
    corporation = is_corporation_service(contract, service_ids)
    if corporation and URGENT in tags:
        return URGENT
    if EXPRESS in tags:
        return EXPRESS
    if corporation:
        return CORPORATION
    return STANDARD
