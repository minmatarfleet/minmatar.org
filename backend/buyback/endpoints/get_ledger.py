"""GET /ledger – buyback stock movements."""

from ninja import Query, Router

from app.paging import MAX_OFFSET
from authentication import AuthLenient
from eveonline.helpers.characters.identity import (
    primary_characters_for_characters,
)
from buyback.endpoints.schemas import (
    BuybackLedgerEntryResponse,
    BuybackLedgerResponse,
)
from buyback.helpers.history import sees_every_trade
from buyback.helpers.valuation import batch_estimate_guide_isk
from buyback.models import BuybackLedgerEntry

router = Router(tags=["Buyback"])

_VALID_REASONS = {choice.value for choice in BuybackLedgerEntry.Reason}


def _trader(entry: BuybackLedgerEntry, main) -> dict:
    return {
        "counterparty_id": (
            main.character_id if main else entry.counterparty_id
        ),
        "counterparty_name": (
            main.character_name if main else entry.counterparty_name or None
        ),
        "counterparty_kind": entry.counterparty_kind or None,
    }


@router.get(
    "/ledger",
    auth=AuthLenient(),
    description=(
        "Buyback stock ledger movements (in / sold / unknown). Who traded "
        "shows only to members."
    ),
    response=BuybackLedgerResponse,
)
def get_ledger(
    request,
    reason: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0, le=MAX_OFFSET),
):
    qs = (
        BuybackLedgerEntry.objects.accepted()
        .select_related("eve_type")
        .order_by("-occurred_at", "-id")
    )
    if reason:
        reasons = [part.strip() for part in reason.split(",") if part.strip()]
        reasons = [r for r in reasons if r in _VALID_REASONS]
        if reasons:
            qs = qs.filter(reason__in=reasons)

    names_traders = sees_every_trade(request.auth)
    count = qs.count()
    page = list(qs[offset : offset + limit])
    estimates = batch_estimate_guide_isk(
        [
            (entry.eve_type_id, entry.eve_type.name, int(entry.quantity))
            for entry in page
        ]
    )

    # A counterparty who is a pilot on the site shows as their main, never
    # as the alt that traded.
    mains = primary_characters_for_characters(
        {
            entry.counterparty_id
            for entry in page
            if names_traders
            and entry.counterparty_id
            and entry.counterparty_kind == "character"
        }
    )

    entries = []
    for entry, estimate in zip(page, estimates):
        main = (
            mains.get(entry.counterparty_id)
            if entry.counterparty_kind == "character"
            else None
        )
        recorded = (
            float(entry.isk_total) if entry.isk_total is not None else None
        )
        entries.append(
            BuybackLedgerEntryResponse(
                id=entry.pk,
                reason=entry.reason,
                type_id=entry.eve_type_id,
                name=entry.eve_type.name,
                quantity=int(entry.quantity),
                occurred_at=entry.occurred_at.isoformat(),
                unit_price=(
                    float(entry.unit_price)
                    if entry.unit_price is not None
                    else None
                ),
                isk_total=recorded,
                isk_value=recorded if recorded is not None else estimate,
                source_id=entry.source_id,
                location_id=entry.location_id,
                **(_trader(entry, main) if names_traders else {}),
            )
        )
    return BuybackLedgerResponse(entries=entries, count=count)
