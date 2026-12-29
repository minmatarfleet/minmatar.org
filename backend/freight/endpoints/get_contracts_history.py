"""GET /contracts/history – finished freight contracts, a page at a time."""

from ninja import Query, Router

from app.paging import MAX_OFFSET
from authentication import AuthLenient
from freight.endpoints.get_contracts import prepare_contract_responses
from freight.endpoints.schemas import FreightContractHistoryResponse
from freight.helpers.contracts_history import contracts_history_page

router = Router(tags=["Freight"])

DEFAULT_LIMIT = 50
MAX_LIMIT = 100


@router.get(
    "/history",
    auth=AuthLenient(),
    description=(
        "Fetch finished (completed) freight contracts, newest first, a page "
        "at a time. `q` searches every contract by the words its row shows. "
        "Only haulers and freight managers get, and can search by, the route; "
        "only they get the reward, collateral, delivery date and quote check."
    ),
    response=FreightContractHistoryResponse,
)
def get_contracts_history(
    request,
    q: str = Query("", max_length=100),
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    offset: int = Query(0, ge=0, le=MAX_OFFSET),
):
    contracts, total = contracts_history_page(
        request.auth, query=q, limit=limit, offset=offset
    )
    return FreightContractHistoryResponse(
        items=prepare_contract_responses(contracts, request.auth),
        total=total,
        limit=limit,
        offset=offset,
    )
