"""GET /manage/discount-codes/{code_id} - one code's usage and history."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from freight.endpoints.get_contracts import prepare_contract_responses
from freight.endpoints.manage.common import can_manage, forbidden
from freight.endpoints.manage.discount_common import (
    DiscountCodeDetail,
    DiscountCodeEvent,
    DiscountContract,
    code_schema,
    codes_with_counts,
    user_names,
)
from freight.models import FreightContract, FreightContractCheck

# The newest contracts listed; the totals count every one.
CONTRACTS_SHOWN = 200

PATH = "/manage/discount-codes/{code_id}"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "A discount code's contracts, totals and history",
    "auth": AuthBearer(),
    "response": {
        200: DiscountCodeDetail,
        403: ErrorResponse,
        404: ErrorResponse,
    },
}


def get_manage_discount_code(request, code_id: int):
    if not can_manage(request.user):
        return forbidden()
    row = (
        codes_with_counts()
        .select_related("created_by")
        .filter(pk=code_id)
        .first()
    )
    if row is None:
        return 404, ErrorResponse.new("Discount code not found")
    events = list(
        row.events.select_related("user").order_by("-created_at", "-pk")
    )
    names = user_names([row.created_by] + [event.user for event in events])
    discounts = dict(
        FreightContractCheck.objects.filter(discount_code=row).values_list(
            "contract_id", "discount"
        )
    )
    visible = FreightContract.objects.visible_to(request.user).filter(
        contract_id__in=discounts
    )
    contracts = list(
        visible.order_by("-date_issued", "-contract_id")[:CONTRACTS_SHOWN]
    )
    return 200, DiscountCodeDetail(
        code=code_schema(row, names),
        history=[
            DiscountCodeEvent(
                action=event.action,
                user=names.get(event.user_id),
                old_last_day=event.old_last_day,
                new_last_day=event.new_last_day,
                created_at=event.created_at,
            )
            for event in events
        ],
        contracts=[
            DiscountContract(
                **response.model_dump(),
                discount=discounts.get(response.contract_id, 0),
            )
            for response in prepare_contract_responses(contracts, request.user)
        ],
        delivered_discount=sum(
            discounts.get(contract_id, 0)
            for contract_id in visible.finished().values_list(
                "contract_id", flat=True
            )
        ),
    )
