"""Whether a courier contract's reward matches the calculator's quote.

When the contract sync first sees a contract, ``check_new_contracts``
prices it with the calculator (``freeform.standard_and_express_quotes``)
from what the contract holds: its route, volume and collateral, a
discount code in its description (judged as it stood when the contract
was issued), and alliance logistics when it was issued for a listed
corporation. It is
priced with and without Express: a contract tagged ``EXPRESS``, or whose
reward reaches the Express quote, is compared with the Express quote and,
in the second case, marked Express by its price (``check.express``). The
expected reward is stored (``FreightContractCheck``)
and ``verdict`` compares it with the reward on read, so a later change to
the isotope price or the settings never re-judges an old contract.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

from django.utils import timezone

from freight.helpers.contract_kind import (
    EXPRESS,
    contract_tags,
    is_corporation_service,
)
from freight.helpers.discounts import contract_discount
from freight.helpers.freeform import (
    ALL_ROUTES,
    FreightQuoteError,
    QuoteOptions,
    standard_and_express_quotes,
)
from freight.models import (
    FreightContract,
    FreightContractCheck,
    FreightServiceCorporation,
)

logger = logging.getLogger(__name__)

CORRECT = "correct"
UNDERPAID = "underpaid"
ABOVE = "above"
UNCHECKED = "unchecked"

# A reward within 1% of the quote is correct: the pilot quoted minutes
# before the sync saw the contract, and the isotope price moves.
TOLERANCE = 0.01
# Only contracts issued this recently are checked, so a deploy never
# quotes old contracts at today's prices. Syncs run every 10 minutes.
CHECK_WINDOW = timedelta(hours=2)


def _service_corporations() -> dict[int, FreightServiceCorporation]:
    return {
        corp.corporation_id: corp
        for corp in FreightServiceCorporation.objects.all()
    }


def quote_options(contract, corporations) -> QuoteOptions:
    """What the calculator was asked for, read back from the contract.

    The ``EXPRESS`` tag counts even when the reward doesn't cover the fee
    (``contract_kind`` calls that contract standard): it was meant as
    Express, so it is compared with the Express quote.
    """
    corporation = None
    if is_corporation_service(contract, set(corporations)):
        corporation = corporations[int(contract.issuer_corporation_id)]
    return QuoteOptions(
        corporation=corporation, express=EXPRESS in contract_tags(contract)
    )


def paid_express(reward, standard_reward: int, express_reward: int) -> bool:
    """The reward reaches the Express quote, within the tolerance.

    With no Express fee the two quotes are equal and the price can't tell
    them apart: only the tag can.
    """
    if express_reward <= standard_reward:
        return False
    return int(reward or 0) >= express_reward * (1 - TOLERANCE)


def check_contract(contract, corporations) -> FreightContractCheck:
    """Quote one contract. Unquotable contracts keep the error code."""
    check = FreightContractCheck(contract_id=contract.contract_id)
    if not contract.start_location_id or not contract.end_location_id:
        check.error_code = "unknown_location"
        return check
    options = quote_options(contract, corporations)
    # Alliance logistics is at cost: a code in its description means nothing.
    discount = (
        contract_discount(contract) if options.corporation is None else None
    )
    if discount is not None:
        check.discount_code = discount.row
        check.discount_percent = discount.percent
        options.discount_code = discount.code
        options.discount_at = contract.date_issued
    try:
        standard, express = standard_and_express_quotes(
            int(contract.start_location_id),
            int(contract.end_location_id),
            int(contract.volume or 0),
            int(contract.collateral or 0),
            ALL_ROUTES,
            options,
        )
    except FreightQuoteError as error:
        check.error_code = error.code
        return check
    check.express = paid_express(
        contract.reward, standard.reward, express.reward
    )
    result = express if options.express or check.express else standard
    if result.discount is not None:
        check.discount = result.discount.amount
    check.expected_reward = result.reward
    check.kind = result.kind
    return check


def check_new_contracts(now: datetime | None = None) -> int:
    """Store a quote for each recent contract not checked yet."""
    now = now or timezone.now()
    contracts = list(
        FreightContract.objects.filter(
            date_issued__gte=now - CHECK_WINDOW
        ).exclude(
            contract_id__in=FreightContractCheck.objects.values("contract_id")
        )
    )
    if not contracts:
        return 0
    corporations = _service_corporations()
    checks = []
    for contract in contracts:
        try:
            checks.append(check_contract(contract, corporations))
        except Exception:  # pylint: disable=broad-exception-caught
            # Left unchecked; the next sync tries again inside the window.
            logger.exception(
                "Reward check failed for contract %s", contract.contract_id
            )
    FreightContractCheck.objects.bulk_create(checks, ignore_conflicts=True)
    return len(checks)


def verdict(reward, check: FreightContractCheck | None) -> str:
    """correct, underpaid, above, or unchecked when there is no quote."""
    if check is None or check.expected_reward is None:
        return UNCHECKED
    expected = int(check.expected_reward)
    reward = int(reward or 0)
    margin = expected * TOLERANCE
    if reward < expected - margin:
        return UNDERPAID
    if reward > expected + margin:
        return ABOVE
    return CORRECT


def checks_for(contract_ids) -> dict[int, FreightContractCheck]:
    """The stored checks for these contracts, in one query."""
    ids = [int(cid) for cid in contract_ids]
    if not ids:
        return {}
    return {
        check.contract_id: check
        for check in FreightContractCheck.objects.filter(contract_id__in=ids)
    }
