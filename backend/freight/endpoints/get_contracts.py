"""GET /contracts – outstanding and in-progress freight contracts."""

from typing import List

from ninja import Router

from authentication import AuthLenient
from eveonline.models import EveCharacter
from freight.endpoints.schemas import FreightContractResponse
from freight.helpers.contract_display import (
    FREIGHT_CORP_FALLBACK_NAME,
    completed_by_display,
    display_character,
    freight_corp_display_name,
    resolve_characters,
    resolve_location_names,
)
from freight.helpers.contract_kind import (
    EXPRESS,
    STANDARD,
    URGENT,
    KindContext,
    contract_kind,
    kind_context,
)
from freight.helpers.permissions import (
    can_view_all_contracts,
)
from freight.helpers.reward_check import checks_for, verdict
from freight.models import freight_corporation_id, FreightContract

router = Router(tags=["Freight"])

# Re-export for any callers that still import these from get_contracts.
_resolve_location_names = resolve_location_names
_resolve_characters = resolve_characters
_display_character = display_character
_completed_by_display = completed_by_display
_freight_corp_display_name = freight_corp_display_name


def _build_contract_response(
    c,
    location_names,
    char_lookup,
    freight_corp_name=None,
    context=None,
    checks=None,
):
    start_name = (
        location_names.get(int(c.start_location_id), "Unknown")
        if c.start_location_id
        else "Unknown"
    )
    end_name = (
        location_names.get(int(c.end_location_id), "Unknown")
        if c.end_location_id
        else "Unknown"
    )

    issuer_display = display_character(char_lookup.get(c.issuer_id))
    # An issuer with no EveCharacter row (a customer not on the site) keeps
    # the ESI id, like the acceptor below; the website hides rows without one.
    issuer_id = (
        issuer_display.character_id if issuer_display else c.issuer_id or None
    )

    completed_by_id = None
    completed_by_character_name = None
    if c.acceptor_id == freight_corporation_id():
        # Corp-accepted: no character portrait; name only for servicing column.
        completed_by_character_name = (
            freight_corp_name or FREIGHT_CORP_FALLBACK_NAME
        )
    elif c.acceptor_id:
        acceptor_char = char_lookup.get(c.acceptor_id)
        completed_by = completed_by_display(acceptor_char)
        if completed_by:
            completed_by_id = completed_by.character_id
            completed_by_character_name = completed_by.character_name
        else:
            # Acceptor known from ESI but not in EveCharacter yet.
            completed_by_id = c.acceptor_id

    # None: the viewer may not see the check; {}: no contract checked yet.
    reward_check = expected_reward = None
    if checks is not None:
        check = checks.get(c.contract_id)
        reward_check = verdict(c.reward, check)
        if check is not None:
            expected_reward = check.expected_reward

    return FreightContractResponse(
        kind=contract_kind(c, context or KindContext()),
        contract_id=c.contract_id,
        status=c.status,
        start_location_name=start_name,
        end_location_name=end_name,
        volume=int(c.volume or 0),
        collateral=int(c.collateral or 0),
        reward=int(c.reward or 0),
        date_issued=c.date_issued.isoformat() if c.date_issued else "",
        date_completed=(
            c.date_completed.isoformat() if c.date_completed else None
        ),
        date_expired=c.date_expired.isoformat() if c.date_expired else None,
        issuer_id=issuer_id,
        issuer_character_name=(
            issuer_display.character_name if issuer_display else None
        ),
        # The ESI name is for issuers with no pilot on the site; a known
        # issuer is shown by their main (``issuer_character_name``) only.
        issuer_name=(
            (c.issuer_name or None) if issuer_display is None else None
        ),
        completed_by_id=completed_by_id,
        completed_by_character_name=completed_by_character_name,
        updated_at=c.updated_at.isoformat() if c.updated_at else None,
        reward_check=reward_check,
        expected_reward=expected_reward,
    )


# What only the people who see every contract get (#3784): the amounts on any
# contract, and on a finished one everything its History row opens to.
AMOUNTS = ("reward", "collateral")
FINISHED_DETAILS = (
    "start_location_name",
    "end_location_name",
    "date_completed",
    # The sync time can give the delivery away, and History doesn't show it.
    "updated_at",
)


def _without_details(response):
    update = dict.fromkeys(AMOUNTS)
    if response.status == "finished":
        # Express can be told from the reward, so the kind goes too.
        update |= dict.fromkeys(FINISHED_DETAILS) | {"kind": STANDARD}
    return response.model_copy(update=update)


def prepare_contract_responses(contracts, user=None):
    """Bulk-resolve related data and build FreightContractResponse list.

    The amounts, a finished contract's details and the reward checks are
    there only when ``user`` may see every contract.
    """
    can_view_details = can_view_all_contracts(user)
    location_ids = set()
    character_ids = set()
    has_freight_corp_acceptor = False
    for c in contracts:
        if c.start_location_id:
            location_ids.add(int(c.start_location_id))
        if c.end_location_id:
            location_ids.add(int(c.end_location_id))
        if c.issuer_id:
            character_ids.add(c.issuer_id)
        if c.acceptor_id == freight_corporation_id():
            has_freight_corp_acceptor = True
        elif c.acceptor_id:
            character_ids.add(c.acceptor_id)

    location_names = resolve_location_names(location_ids)
    char_lookup = resolve_characters(character_ids)
    freight_corp_name = (
        freight_corp_display_name() if has_freight_corp_acceptor else None
    )
    context = kind_context(contracts)
    checks = (
        checks_for(c.contract_id for c in contracts)
        if can_view_details
        else None
    )

    responses = [
        _build_contract_response(
            c, location_names, char_lookup, freight_corp_name, context, checks
        )
        for c in contracts
    ]
    if can_view_details:
        return responses
    return [_without_details(response) for response in responses]


def own_contracts(contracts, user):
    """Only the contracts this pilot's characters issued."""
    if not getattr(user, "is_authenticated", False):
        return contracts.none()
    return contracts.filter(
        issuer_id__in=EveCharacter.objects.filter(user=user).values(
            "character_id"
        )
    )


def queue_order(responses):
    """The order haulers take contracts in, from the top.

    Contracts still waiting for a hauler come before those in progress.
    Among them, Express and Urgent go first, then everything else; each
    group oldest first (first in, first out).
    """

    def key(response):
        return (
            response.status != "outstanding",
            response.kind not in (EXPRESS, URGENT),
            response.date_issued,
            response.contract_id,
        )

    return sorted(responses, key=key)


@router.get(
    "/contracts",
    auth=AuthLenient(),
    description=(
        "Fetch outstanding and in-progress freight contracts, in queue "
        "order. Haulers see every contract; anyone else sees only their "
        "own, without reward and collateral."
    ),
    response=List[FreightContractResponse],
)
def get_contracts(request):
    contracts = FreightContract.objects.visible_to(request.auth).active()
    if not can_view_all_contracts(request.auth):
        contracts = own_contracts(contracts, request.auth)
    return queue_order(
        prepare_contract_responses(list(contracts), request.auth)
    )
