"""Flag open buyback contracts that hold items whose Jita price jumped.

The appraisal refuses such an item, but a pilot can still contract it. The
coordinators get one thread per contract in the buyback forum, before anyone
accepts it.
"""

from __future__ import annotations

import logging
from collections import defaultdict

from django.db.models import Q
from django.utils import timezone

from app.links import site_url
from buyback.helpers.appraise import appraise_paste
from buyback.helpers.purchase_discord import (
    MIRROR,
    STARTER_CONTENT_LIMIT,
    buyback_channel_id,
    buyback_team_mentions,
)
from buyback.models import (
    BuybackContract,
    BuybackContractFlag,
    BuybackLedgerEntry,
)
from industry.helpers.compressed_ore import ORE_BATCH_SIZE

logger = logging.getLogger(__name__)


def _open_contracts() -> dict[int, BuybackContract]:
    """ESI leaves an expired contract outstanding, so the date decides."""
    return {
        contract.contract_id: contract
        for contract in BuybackContract.objects.active().filter(
            Q(date_expired__isnull=True) | Q(date_expired__gt=timezone.now())
        )
    }


def _contract_items(
    contract_ids: list[int],
) -> tuple[dict[int, dict[int, int]], dict[int, str], dict[int, str]]:
    """Recorded items of the contracts: amounts per contract and type, item
    names, and who each contract is from."""
    of_contracts = Q()
    for contract_id in contract_ids:
        of_contracts |= Q(source_id__startswith=f"{contract_id}:")
    amounts: dict[int, dict[int, int]] = defaultdict(lambda: defaultdict(int))
    names: dict[int, str] = {}
    issuers: dict[int, str] = {}
    for entry in BuybackLedgerEntry.objects.filter(
        of_contracts, reason=BuybackLedgerEntry.Reason.IN_CONTRACT
    ).select_related("eve_type"):
        contract_id = int(entry.source_id.split(":", 1)[0])
        amounts[contract_id][entry.eve_type_id] += entry.quantity
        names[entry.eve_type_id] = entry.eve_type.name
        issuers[contract_id] = entry.counterparty_name
    return amounts, names, issuers


def _jumped_items(names: dict[int, str]) -> dict[int, dict]:
    """The items an appraisal refuses right now because their price jumped."""
    if not names:
        return {}
    paste = "\n".join(f"{name}\t{ORE_BATCH_SIZE}" for name in names.values())
    return {
        line.type_id: {
            "type_id": line.type_id,
            "name": line.name,
            "price": line.jita_buy,
            "usual_price": line.usual_price,
            "jump": line.price_jump,
        }
        for line in appraise_paste(paste).lines
        if line.price_jump is not None
    }


def _starter_message(
    contract: BuybackContract, issuer: str, items: list[dict]
) -> str:
    head = [
        buyback_team_mentions() or "Buyback team",
        "",
        f"**Contract from {issuer or 'an unknown pilot'} has items whose "
        "price jumped**",
        f"Contract price: **{int(contract.price or 0):,} ISK**",
        "Check the price before you accept it. Buyback isn't taking these "
        "items for now:",
        "",
    ]
    lines = [
        f"- {item['quantity']:,}× {item['name']}: "
        f"{int(item['jump'] * 100)}% above usual "
        f"({item['price']:,.2f} ISK, usually {item['usual_price']:,.2f})"
        for item in items
    ]
    link = f"{site_url()}/market/buyback/history/"
    kept = len(lines)
    while True:
        more = [f"- and {len(lines) - kept} more"] if kept < len(lines) else []
        message = "\n".join(head + lines[:kept] + more + [link])
        if len(message) <= STARTER_CONTENT_LIMIT or not kept:
            return message
        kept -= 1


def _close_finished(open_ids: set[int]) -> int:
    """Archive the threads of contracts nobody can accept any more."""
    finished = BuybackContractFlag.objects.filter(
        closed_at__isnull=True
    ).exclude(contract_id__in=open_ids)
    closed = 0
    for flag in finished:
        MIRROR.post_then_close(
            flag.discord_thread_id, "This contract is no longer open."
        )
        flag.closed_at = timezone.now()
        flag.save(update_fields=["closed_at"])
        closed += 1
    return closed


def sync_contract_flags() -> dict[str, int]:
    """Flag each open contract once, and close flags of finished ones."""
    contracts = _open_contracts()
    closed = _close_finished(set(contracts))
    if not contracts or not buyback_channel_id():
        return {"flagged": 0, "closed": closed}

    # A flag without a thread is one Discord didn't take: post it again.
    posted = set(
        BuybackContractFlag.objects.filter(
            contract_id__in=contracts, discord_thread_id__isnull=False
        ).values_list("contract_id", flat=True)
    )
    unflagged = [cid for cid in contracts if cid not in posted]
    if not unflagged:
        return {"flagged": 0, "closed": closed}

    amounts, names, issuers = _contract_items(unflagged)
    jumped = _jumped_items(names)
    flagged = 0
    for contract_id, quantities in amounts.items():
        items = [
            {**jumped[type_id], "quantity": quantity}
            for type_id, quantity in quantities.items()
            if type_id in jumped
        ]
        if not items:
            continue
        items.sort(key=lambda item: item["price"] * item["quantity"])
        items.reverse()
        flag, _ = BuybackContractFlag.objects.update_or_create(
            contract_id=contract_id, defaults={"items": items}
        )
        issuer = issuers.get(contract_id, "")
        flag.discord_thread_id = MIRROR.create_thread(
            f"Price jump · {issuer or 'Contract'} · {items[0]['name']}"[:100],
            _starter_message(contracts[contract_id], issuer, items),
        )
        if flag.discord_thread_id:
            flag.save(update_fields=["discord_thread_id"])
            flagged += 1
    if flagged:
        logger.info("Flagged %s buyback contract(s) for price jumps", flagged)
    return {"flagged": flagged, "closed": closed}
