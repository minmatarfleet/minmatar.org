"""Read the items of a character's contracts from ESI, once per contract.

Run by the ``contract_items`` character sync section, after ``contracts``
has stored the headers. Items can't change once a contract is issued, so a
contract whose items were read (``items_fetched_at``) is never read again.

Only contracts the contracts list returned lately (``updated_at`` within
``LISTED_FOR``) are asked for: ESI drops contracts after 30 days, and a
stored header it no longer lists would mostly earn a 404.

Each contract costs one call in the ``char-contract`` group (600 tokens per
15 minutes per character). A run reads at most ``MAX_CONTRACTS_PER_RUN``,
newest first, and stops when ESI or django-esi refuses for rate, error
limit, token or server reasons (420, 429, 5xx, 9xx), or when the app-wide
error budget is low; the rest wait for the next run. A 404 marks the
contract read with no items. Any other 4xx counts against that contract
only (``items_failures``): it moves to the back of the line, and after
``MAX_FAILURES`` it is marked read with no items. Two such refusals in a
row stop the run without counting the second, since a token refused for
everything would otherwise spend an error per contract
(docs/architecture/external-limits.md).
"""

from __future__ import annotations

import logging
from datetime import timedelta

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from eveonline import esi_budget
from eveonline.client import EsiClient
from eveonline.models import (
    EveCharacter,
    EveCharacterContract,
    EveCharacterContractItem,
)
from market.helpers.contract_match import valid_contract_item_rows

logger = logging.getLogger(__name__)

# 200 reads is 400 of the bucket's 600 tokens, leaving room for the
# contracts list (an earlier section) and industry's contract reconcile.
MAX_CONTRACTS_PER_RUN = 200
# ESI has no items for these.
SKIPPED_STATUSES = ("deleted",)
# A header the contracts list returned this recently is one ESI still
# lists. The contracts section runs every 4 hours; two days rides out a
# day of failed runs.
LISTED_FOR = timedelta(days=2)
# The contract is gone: don't ask again.
GIVE_UP_CODES = (404,)
# Refusals that are about the token, the rate or ESI, not the contract.
STOP_CODES = (420, 429)
MAX_FAILURES = 3


def _items(contract, rows) -> list[EveCharacterContractItem]:
    items = {}
    for raw in valid_contract_item_rows(rows or [], contract.contract_id):
        if raw.get("record_id") is None:
            continue
        item = EveCharacterContractItem(
            contract=contract,
            record_id=int(raw["record_id"]),
            type_id=int(raw["type_id"]),
            quantity=int(raw.get("quantity") or 0),
            raw_quantity=raw.get("raw_quantity"),
            is_included=bool(raw.get("is_included")),
            is_singleton=bool(raw.get("is_singleton")),
        )
        items[item.record_id] = item
    return list(items.values())


def pending_contracts(character: EveCharacter):
    """The character's contracts ESI still lists whose items haven't been
    read: contracts that failed before go last, then newest first."""
    return (
        EveCharacterContract.objects.filter(
            character=character,
            items_fetched_at__isnull=True,
            updated_at__gte=timezone.now() - LISTED_FOR,
        )
        .exclude(status__in=SKIPPED_STATUSES)
        .order_by("items_failures", "-date_issued", "-contract_id")
    )


def _stops_run(code: int) -> bool:
    return code in STOP_CODES or not 400 <= code < 500


def _store(contract, rows) -> None:
    with transaction.atomic():
        EveCharacterContractItem.objects.filter(contract=contract).delete()
        EveCharacterContractItem.objects.bulk_create(rows)
        EveCharacterContract.objects.filter(pk=contract.pk).update(
            items_fetched_at=timezone.now()
        )


def _count_failure(contract) -> bool:
    """Count a refusal against the contract; True when it is given up."""
    if contract.items_failures + 1 >= MAX_FAILURES:
        _store(contract, [])
        return True
    EveCharacterContract.objects.filter(pk=contract.pk).update(
        items_failures=F("items_failures") + 1
    )
    return False


def _budget_low() -> bool:
    return (
        esi_budget.pause_remaining(None) > 0
        or esi_budget.error_budget() < esi_budget.ERROR_BUDGET_FLOOR
    )


def update_character_contract_items(character_id: int) -> dict:
    """Read items for up to MAX_CONTRACTS_PER_RUN unread contracts.

    Returns ``{"read": n, "items": n, "left": n}``: contracts marked read
    (with or without items), item rows stored, and contracts still waiting.
    """
    character = EveCharacter.objects.filter(character_id=character_id).first()
    if character is None or character.esi_suspended:
        return {}
    client = EsiClient(character)
    pending = list(pending_contracts(character)[:MAX_CONTRACTS_PER_RUN])
    read = stored = refused_in_a_row = 0
    for contract in pending:
        if _budget_low():
            logger.info(
                "Contract items for %s paused: ESI budget", character_id
            )
            break
        response = client.get_character_contract_items(contract.contract_id)
        code = response.response_code
        if response.success() or code in GIVE_UP_CODES:
            rows = (
                _items(contract, response.results())
                if response.success()
                else []
            )
            _store(contract, rows)
            read += 1
            stored += len(rows)
            refused_in_a_row = 0
        elif _stops_run(code) or refused_in_a_row:
            logger.info(
                "Contract items for %s stopped at contract %s: %s",
                character_id,
                contract.contract_id,
                code,
            )
            break
        else:
            refused_in_a_row += 1
            if _count_failure(contract):
                read += 1
    return {
        "read": read,
        "items": stored,
        "left": pending_contracts(character).count(),
    }
