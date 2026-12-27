"""Per-person buyback activity for a corporation's Members tab (#3266).

Finished item-exchange contracts to M-EXC (``BuybackContract``) issued by
the person's characters: how many, the ISK M-EXC paid (``price``) and the
m³ of ore in them (asteroid-category ``in_contract`` ledger lines, at raw
ore volume). Alts fold into one person, like ``about.member_facts``; a
contract from an issuer not in the list (another pilot, a corporation)
doesn't count.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta

from django.db.models import Max
from django.utils import timezone

from buyback.helpers.classify import CATEGORY_ASTEROID
from buyback.models import BuybackContract, BuybackLedgerEntry
from eveonline.helpers.corporations.about import (
    WEEKS,
    iso_or_none,
    person_owners,
)
from eveonline.helpers.corporations.mining_activity import (
    ACTIVITY_DAYS,
    ore_m3,
    ore_types,
)
from eveonline.models import EveCharacter


def _contract_m3(
    contract_ids: set[int], issuer_ids: list[int], since: datetime
) -> dict[int, float]:
    """contract_id -> m³ of ore in it. An in_contract line's counterparty
    is the contract's issuer (contracts_ledger), so the query reads only
    these issuers' lines, not the whole alliance ledger."""
    if not contract_ids:
        return {}
    lines = list(
        BuybackLedgerEntry.objects.filter(
            reason=BuybackLedgerEntry.Reason.IN_CONTRACT,
            counterparty_id__in=issuer_ids,
            occurred_at__gte=since - timedelta(days=1),
            eve_type__eve_group__eve_category_id=CATEGORY_ASTEROID,
        ).values_list("source_id", "eve_type_id", "quantity")
    )
    types = ore_types({type_id for _, type_id, _ in lines})
    m3: dict[int, float] = defaultdict(float)
    for source_id, type_id, quantity in lines:
        prefix = str(source_id).split(":", 1)[0]
        if not prefix.isdigit() or int(prefix) not in contract_ids:
            continue
        m3[int(prefix)] += ore_m3(type_id, quantity, types) or 0.0
    return m3


def member_buyback_m3(
    issuer_ids: list[int], start: datetime, end: datetime
) -> dict[int, float]:
    """character_id -> m³ of ore in its finished buyback contracts completed
    in ``[start, end)``."""
    contracts = dict(
        BuybackContract.objects.finished()
        .filter(
            issuer_id__in=issuer_ids,
            date_completed__gte=start,
            date_completed__lt=end,
        )
        .values_list("contract_id", "issuer_id")
    )
    # Lines are dated at or before completion; contracts stay open for weeks.
    m3 = _contract_m3(set(contracts), issuer_ids, start - timedelta(days=60))
    totals: dict[int, float] = defaultdict(float)
    for contract_id, volume in m3.items():
        totals[contracts[contract_id]] += volume
    return dict(totals)


def buyback_facts(
    characters: list[EveCharacter], now: datetime | None = None
) -> dict[int, dict]:
    """character_id -> its person's buyback facts over the last 90 days and
    13 weeks (oldest first)."""
    now = now or timezone.now()
    ids = [c.character_id for c in characters]
    owners = person_owners(characters)
    cutoff = now - timedelta(days=ACTIVITY_DAYS)
    week_start = now - timedelta(weeks=WEEKS)
    finished = BuybackContract.objects.finished().filter(issuer_id__in=ids)
    recent = list(
        finished.filter(
            date_completed__gte=min(cutoff, week_start)
        ).values_list("contract_id", "issuer_id", "price", "date_completed")
    )
    m3 = _contract_m3(
        {c for c, _, _, _ in recent}, ids, min(cutoff, week_start)
    )
    count: dict[int, int] = defaultdict(int)
    isk: dict[int, int] = defaultdict(int)
    volume: dict[int, float] = defaultdict(float)
    weeks: dict[int, list[int]] = defaultdict(lambda: [0] * WEEKS)
    for contract_id, issuer_id, price, completed in recent:
        owner = owners[issuer_id]
        paid = int(price or 0)
        if completed >= cutoff:
            count[owner] += 1
            isk[owner] += paid
            volume[owner] += m3.get(contract_id, 0.0)
        if completed >= week_start:
            age = (now - completed).days // 7
            weeks[owner][max(0, WEEKS - 1 - age)] += paid
    last: dict[int, datetime] = {}
    for issuer_id, completed in (
        finished.values("issuer_id")
        .annotate(last=Max("date_completed"))
        .values_list("issuer_id", "last")
    ):
        owner = owners[issuer_id]
        if completed and (owner not in last or completed > last[owner]):
            last[owner] = completed
    facts = {}
    for character_id in ids:
        owner = owners[character_id]
        facts[character_id] = {
            "buyback_contracts_90d": count.get(owner, 0),
            "buyback_isk_90d": isk.get(owner, 0),
            "buyback_m3_90d": round(volume.get(owner, 0.0), 1),
            "weekly_buyback_isk": (
                list(weeks[owner]) if owner in weeks else [0] * WEEKS
            ),
            "last_buyback_at": iso_or_none(last.get(owner)),
        }
    return facts
