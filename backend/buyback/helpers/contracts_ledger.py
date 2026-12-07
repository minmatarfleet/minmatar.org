"""Sync buyback contract line items into the ledger (in + sold_contract)."""

from __future__ import annotations

import logging
from datetime import datetime

from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from app.cache import cache_add, cache_get
from buyback.helpers.counterparty import resolve_counterparties
from buyback.models import (
    BUYBACK_CONTRACT_TYPE,
    BUYBACK_CORPORATION_ID,
    BuybackLedgerEntry,
)
from eveonline.client import EsiClient
from eveonline.helpers.corporations import (
    SCOPE_CORPORATION_CONTRACTS,
    get_director_with_scope,
)
from eveonline.helpers.universe import ensure_eve_types
from eveonline.models import EveCorporation, EveCorporationContract

logger = logging.getLogger(__name__)

# A contract left unrecorded because a type did not load is fetched again
# after this long, not every 10-minute run: a type that never loads would
# otherwise spend a corp-contract token and a type lookup on every run.
UNRECORDED_RETRY_SECONDS = 60 * 60


def _unrecorded_key(contract_id: int) -> str:
    return f"buyback:contract-unrecorded:{contract_id}"


def _as_datetime(value) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        if timezone.is_naive(value):
            return timezone.make_aware(value, timezone.utc)
        return value
    parsed = parse_datetime(str(value))
    if parsed is None:
        return None
    if timezone.is_naive(parsed):
        return timezone.make_aware(parsed, timezone.utc)
    return parsed


def classify_contract_direction(
    contract: EveCorporationContract,
) -> str | None:
    """Return ledger reason for an M-EXC item_exchange, or None if irrelevant."""
    if contract.type != BUYBACK_CONTRACT_TYPE:
        return None
    if contract.assignee_id == BUYBACK_CORPORATION_ID:
        return BuybackLedgerEntry.Reason.IN_CONTRACT
    if (
        contract.issuer_corporation_id == BUYBACK_CORPORATION_ID
        and contract.assignee_id != BUYBACK_CORPORATION_ID
    ):
        return BuybackLedgerEntry.Reason.SOLD_CONTRACT
    return None


def contract_occurred_at(contract: EveCorporationContract) -> datetime:
    return (
        _as_datetime(contract.date_completed)
        or _as_datetime(contract.date_accepted)
        or _as_datetime(contract.date_issued)
        or timezone.now()
    )


def _in_or_out_q() -> Q:
    return Q(assignee_id=BUYBACK_CORPORATION_ID) | (
        Q(issuer_corporation_id=BUYBACK_CORPORATION_ID)
        & ~Q(assignee_id=BUYBACK_CORPORATION_ID)
    )


def mexc_item_exchange_contracts():
    """M-EXC in/out item exchanges, whoever last stored the row.

    ``update_corporation_contracts`` upserts by contract_id and sets
    ``corporation`` to the corp being synced. A sale assigned to another
    corp we ingest (or an inbound contract issued by one) is then no
    longer filed under M-EXC. Direction comes from the ESI issuer and
    assignee ids, not that foreign key.
    """
    return EveCorporationContract.objects.filter(
        type=BUYBACK_CONTRACT_TYPE,
    ).filter(_in_or_out_q())


class ContractItemsRateLimited(Exception):
    """The M-EXC director's corp-contract ESI bucket is empty."""

    def __init__(self, retry_after: int | None = None):
        self.retry_after = retry_after
        super().__init__(
            f"corp-contract bucket empty, retry in {retry_after}s"
        )


def fetch_contract_items(contract_id: int) -> list[dict]:
    """Items of one M-EXC contract; ``[]`` when ESI has none for it.

    Raises ContractItemsRateLimited when the bucket is empty, so a loop over
    contracts stops instead of failing every remaining one the same way.
    """
    try:
        corp = EveCorporation.objects.get(
            corporation_id=BUYBACK_CORPORATION_ID
        )
    except EveCorporation.DoesNotExist:
        return []
    character = get_director_with_scope(corp, SCOPE_CORPORATION_CONTRACTS)
    if character is None:
        logger.warning("No director with corp contracts scope for M-EXC")
        return []
    response = EsiClient(character).get_corporation_contract_items(
        BUYBACK_CORPORATION_ID, contract_id
    )
    if response.rate_limited():
        raise ContractItemsRateLimited(response.retry_after)
    if not response.success():
        logger.warning(
            "Contract items ESI failed contract=%s code=%s",
            contract_id,
            response.response_code,
        )
        return []
    return list(response.results() or [])


def refresh_recorded_contract_rows(
    contract: EveCorporationContract, reason: str
) -> int:
    """Move a recorded contract's rows to its current header values.

    A contract's items never change, so rows already recorded need no ESI
    call. Only the header moves: ``occurred_at`` becomes the completion
    time once the contract is accepted. Counterparties are refreshed by
    ``backfill_contract_counterparties``.
    """
    return (
        BuybackLedgerEntry.objects.filter(
            reason=reason,
            source_id__startswith=f"{contract.contract_id}:",
        )
        .exclude(
            occurred_at=contract_occurred_at(contract),
            location_id=contract.start_location_id,
        )
        .update(
            occurred_at=contract_occurred_at(contract),
            location_id=contract.start_location_id,
        )
    )


def recorded_contract_headers(
    contracts: list[EveCorporationContract],
) -> dict[tuple[str, int], tuple[datetime, int | None]]:
    """``(reason, contract_id)`` -> recorded (occurred_at, location_id).

    One query for every contract row instead of one per contract. A
    contract's rows share one header, so any row stands for all of them.
    """
    contract_ids = {str(contract.contract_id) for contract in contracts}
    recorded: dict[tuple[str, int], tuple[datetime, int | None]] = {}
    rows = (
        BuybackLedgerEntry.objects.filter(
            reason__in=[
                BuybackLedgerEntry.Reason.IN_CONTRACT,
                BuybackLedgerEntry.Reason.SOLD_CONTRACT,
            ]
        )
        .order_by()
        .values_list("reason", "source_id", "occurred_at", "location_id")
    )
    for reason, source_id, occurred_at, location_id in rows.iterator():
        contract_id = str(source_id).split(":", 1)[0]
        if contract_id not in contract_ids:
            continue
        key = (reason, int(contract_id))
        header = (occurred_at, location_id)
        # Rows that disagree mean a refresh is due: keep a mismatch.
        if recorded.get(key, header) != header:
            header = (None, None)
        recorded[key] = header
    return recorded


def upsert_ledger_from_contract_items(
    *,
    contract: EveCorporationContract,
    reason: str,
    items: list[dict],
    counterparties: dict | None = None,
) -> int:
    """Persist included item lines as ledger rows. Returns created count."""
    occurred_at = contract_occurred_at(contract)
    if reason == BuybackLedgerEntry.Reason.IN_CONTRACT:
        counterparty_entity_id = contract.issuer_id
    else:
        counterparty_entity_id = contract.assignee_id

    if counterparties is None and counterparty_entity_id:
        counterparties = resolve_counterparties({int(counterparty_entity_id)})
    counterparties = counterparties or {}
    party = (
        counterparties.get(int(counterparty_entity_id))
        if counterparty_entity_id
        else None
    )

    included = [
        item
        for item in items
        if item.get("is_included", True) and int(item.get("quantity") or 0) > 0
    ]
    type_ids = {
        int(item["type_id"]) for item in included if item.get("type_id")
    }
    types_by_id = ensure_eve_types(type_ids)
    unresolved = type_ids - types_by_id.keys()
    if unresolved:
        # A contract with any rows counts as recorded and is never fetched
        # again, so writing the other lines would lose these ones for good.
        # Write nothing: the contract stays missing and is retried after
        # UNRECORDED_RETRY_SECONDS.
        if cache_add(
            _unrecorded_key(contract.contract_id),
            sorted(unresolved),
            UNRECORDED_RETRY_SECONDS,
        ):
            logger.warning(
                "Contract %s not recorded: EveType(s) %s did not load",
                contract.contract_id,
                sorted(unresolved),
            )
        return 0
    created = 0
    for item in included:
        type_id = int(item["type_id"])
        eve_type = types_by_id[type_id]
        record_id = item.get("record_id")
        source_id = (
            f"{contract.contract_id}:{record_id}"
            if record_id is not None
            else f"{contract.contract_id}:{type_id}:{item.get('quantity')}"
        )
        _, was_created = BuybackLedgerEntry.objects.update_or_create(
            reason=reason,
            source_id=str(source_id),
            eve_type=eve_type,
            defaults={
                "quantity": int(item["quantity"]),
                "occurred_at": occurred_at,
                "unit_price": None,
                "isk_total": None,
                "location_id": contract.start_location_id,
                "counterparty_id": (
                    party.id if party else counterparty_entity_id
                ),
                "counterparty_name": party.name if party else "",
                "counterparty_kind": party.kind if party else "",
            },
        )
        if was_created:
            created += 1
    return created


def _counterparty_ids(contracts) -> set[int]:
    """Issuers of inbound contracts and assignees of sales."""
    party_ids: set[int] = set()
    for contract in contracts:
        reason = classify_contract_direction(contract)
        if (
            reason == BuybackLedgerEntry.Reason.IN_CONTRACT
            and contract.issuer_id
        ):
            party_ids.add(int(contract.issuer_id))
        elif (
            reason == BuybackLedgerEntry.Reason.SOLD_CONTRACT
            and contract.assignee_id
        ):
            party_ids.add(int(contract.assignee_id))
    return party_ids


@transaction.atomic
def sync_contract_ledger_entries(
    *,
    contract_ids: list[int] | None = None,
    only_missing: bool = True,
) -> dict[str, int]:
    """
    Fetch ESI items for M-EXC in/out item_exchange contracts and upsert ledger.

    With ``only_missing`` (the default) a contract that already has ledger
    rows is not fetched again; its rows take the header's current time and
    location instead. Newest contracts are fetched first, and the loop stops
    at the first rate-limited call: the rest wait for the next run.
    """
    qs = mexc_item_exchange_contracts()
    if contract_ids is not None:
        qs = qs.filter(contract_id__in=contract_ids)

    contracts = list(
        qs.order_by(F("date_issued").desc(nulls_last=True), "-contract_id")
    )
    counterparties = resolve_counterparties(_counterparty_ids(contracts))

    scanned = 0
    created = 0
    skipped = 0
    refreshed = 0
    deferred = 0
    held = 0
    retry_after = None
    recorded = recorded_contract_headers(contracts) if only_missing else {}
    for contract in contracts:
        reason = classify_contract_direction(contract)
        if reason is None:
            skipped += 1
            continue
        scanned += 1
        header = recorded.get((reason, contract.contract_id))
        if header is not None:
            if header != (
                contract_occurred_at(contract),
                contract.start_location_id,
            ):
                refreshed += refresh_recorded_contract_rows(contract, reason)
            continue
        if cache_get(_unrecorded_key(contract.contract_id)):
            held += 1
            continue
        if deferred:
            # The bucket is empty: every further call would fail the same
            # way. Recorded contracts above still refresh from the header.
            deferred += 1
            continue
        try:
            items = fetch_contract_items(contract.contract_id)
        except ContractItemsRateLimited as limited:
            retry_after = limited.retry_after
            deferred = 1
            continue
        created += upsert_ledger_from_contract_items(
            contract=contract,
            reason=reason,
            items=items,
            counterparties=counterparties,
        )

    if deferred:
        logger.info(
            "Buyback contract items rate-limited: %s contract(s) wait for "
            "the next run (retry in %ss)",
            deferred,
            retry_after,
        )
    return {
        "scanned": scanned,
        "created": created,
        "skipped": skipped,
        "refreshed": refreshed,
        "deferred": deferred,
        "held": held,
    }


def backfill_contract_counterparties() -> dict[str, int]:
    """Fill counterparty fields on existing contract ledger rows from headers."""
    qs = mexc_item_exchange_contracts()
    by_contract_id = {c.contract_id: c for c in qs}
    counterparties = resolve_counterparties(
        _counterparty_ids(by_contract_id.values())
    )

    updated = 0
    for entry in BuybackLedgerEntry.objects.filter(
        reason__in=[
            BuybackLedgerEntry.Reason.IN_CONTRACT,
            BuybackLedgerEntry.Reason.SOLD_CONTRACT,
        ]
    ).iterator():
        try:
            contract_id = int(str(entry.source_id).split(":", 1)[0])
        except (TypeError, ValueError):
            continue
        contract = by_contract_id.get(contract_id)
        if contract is None:
            continue
        if entry.reason == BuybackLedgerEntry.Reason.IN_CONTRACT:
            entity_id = contract.issuer_id
        else:
            entity_id = contract.assignee_id
        if not entity_id:
            continue
        party = counterparties.get(int(entity_id))
        new_id = party.id if party else int(entity_id)
        new_name = party.name if party else str(entity_id)
        new_kind = party.kind if party else ""
        if (
            entry.counterparty_id == new_id
            and entry.counterparty_name == new_name
            and entry.counterparty_kind == new_kind
        ):
            continue
        entry.counterparty_id = new_id
        entry.counterparty_name = new_name
        entry.counterparty_kind = new_kind
        entry.save(
            update_fields=[
                "counterparty_id",
                "counterparty_name",
                "counterparty_kind",
            ]
        )
        updated += 1
    return {"updated": updated}
