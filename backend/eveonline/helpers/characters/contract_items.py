"""Read the items of a character's contracts from ESI, once per contract.

Run by the ``contract_items`` character sync section, after ``contracts``
has stored the headers. Items can't change once a contract is issued, so a
contract whose items were read (``items_fetched_at``) is never read again.

Each contract costs one call in the ``char-contract`` group (600 tokens per
15 minutes per character). A run reads at most ``MAX_CONTRACTS_PER_RUN``,
newest first, and stops at the first call ESI or django-esi refuses for
rate, token or server reasons; the rest wait for the next run. A contract
ESI answers 404 for is marked read with no items, so it isn't asked for
again (docs/architecture/external-limits.md). A 403 stops the run instead:
it can mean the token lost access, which would hit every contract.
"""

from __future__ import annotations

import logging
from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from eveonline import esi_budget
from eveonline.client import EsiClient
from eveonline.models import (
    EveCharacter,
    EveCharacterContract,
    EveCharacterContractItem,
)

logger = logging.getLogger(__name__)

# 200 reads is 400 of the bucket's 600 tokens, leaving room for the
# contracts list (an earlier section) and industry's contract reconcile.
MAX_CONTRACTS_PER_RUN = 200
# ESI has no items for these.
SKIPPED_STATUSES = ("deleted",)
# ESI lists a character's contracts for 30 days (open ones for longer).
# Older stored contracts are left alone: asking would mostly earn 404s,
# and each one counts against the app-wide error limit.
LISTED_FOR = timedelta(days=30)
OPEN_STATUSES = ("outstanding", "in_progress")
# The contract is gone: don't ask again.
GIVE_UP_CODES = (404,)


def _items(contract, rows) -> list[EveCharacterContractItem]:
    items = {}
    for raw in rows or []:
        if raw.get("record_id") is None or raw.get("type_id") is None:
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
    """The character's contracts whose items haven't been read and that
    ESI still lists, newest first."""
    return (
        EveCharacterContract.objects.filter(
            Q(date_issued__gte=timezone.now() - LISTED_FOR)
            | Q(status__in=OPEN_STATUSES),
            character=character,
            items_fetched_at__isnull=True,
        )
        .exclude(status__in=SKIPPED_STATUSES)
        .order_by("-date_issued", "-contract_id")
    )


def update_character_contract_items(character_id: int) -> dict:
    """Read items for up to MAX_CONTRACTS_PER_RUN unread contracts.

    Returns ``{"read": n, "items": n, "left": n}``: contracts read (with or
    without items), item rows stored, and unread contracts still waiting.
    """
    character = EveCharacter.objects.filter(character_id=character_id).first()
    if character is None or character.esi_suspended:
        return {}
    client = EsiClient(character)
    pending = list(pending_contracts(character)[:MAX_CONTRACTS_PER_RUN])
    read = stored = 0
    for contract in pending:
        if (
            esi_budget.pause_remaining(None) > 0
            or esi_budget.error_budget() < esi_budget.ERROR_BUDGET_FLOOR
        ):
            logger.info(
                "Contract items for %s paused: ESI budget", character_id
            )
            break
        response = client.get_character_contract_items(contract.contract_id)
        if response.success():
            rows = _items(contract, response.results())
        elif response.response_code in GIVE_UP_CODES:
            rows = []
        else:
            logger.info(
                "Contract items for %s stopped at contract %s: %s",
                character_id,
                contract.contract_id,
                response.response_code,
            )
            break
        with transaction.atomic():
            EveCharacterContractItem.objects.filter(contract=contract).delete()
            EveCharacterContractItem.objects.bulk_create(rows)
            EveCharacterContract.objects.filter(pk=contract.pk).update(
                items_fetched_at=timezone.now()
            )
        read += 1
        stored += len(rows)
    return {
        "read": read,
        "items": stored,
        "left": pending_contracts(character).count(),
    }
