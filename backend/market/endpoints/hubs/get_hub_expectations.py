"""get_hub_expectations"""

from django.db.models import Count

from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.models import EveLocation
from fittings.models import EveDoctrine
from market.helpers.expectations_admin import (
    build_contract_expectation_rows,
    build_fitting_expectation_rows,
)
from market.helpers.contract_stock import outstanding_stock_q
from market.models import (
    EveMarketContract,
    EveMarketContractExpectation,
    EveMarketFittingExpectation,
    EveMarketItemExpectation,
)
from market.endpoints.hubs.common import (
    allowed,
    forbidden,
)
from market.endpoints.hubs.schemas import (
    FittingExpectationRow,
    ItemExpectationRow,
    DoctrineOption,
    HubExpectationsResponse,
)

PATH = "/hubs/{location_id}/expectations"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Stocking expectations at a hub",
    "auth": AuthBearer(),
    "response": {
        200: HubExpectationsResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
}


def _tracked_but_not_offered(model, location, rows) -> list:
    """Tracked fits a person couldn't pick any more: retired, or moved in or
    out of a doctrine since. They still count, so they can be untracked."""
    return list(
        model.objects.filter(location=location)
        .exclude(fitting_id__in=[row.fitting_id for row in rows])
        .select_related("fitting")
        .order_by("fitting__name")
    )


def get_hub_expectations(request, location_id: int):
    if not allowed(request):
        return forbidden()
    location = EveLocation.objects.filter(location_id=location_id).first()
    if location is None:
        return 404, ErrorResponse.new("Hub not found")
    fittings = [
        FittingExpectationRow(
            fitting_id=row["fitting_id"],
            fitting_name=row["fitting_name"],
            tracked=row["quantity"] is not None,
            quantity=row["quantity"],
            ship_id=row.get("ship_id"),
        )
        for row in build_fitting_expectation_rows(location)
    ]
    contracts = [
        FittingExpectationRow(
            fitting_id=row["fitting_id"],
            fitting_name=row["fitting_name"],
            tracked=row["quantity"] is not None,
            quantity=row["quantity"],
            current=row["current"],
            ship_id=row.get("ship_id"),
            doctrine_ids=row.get("doctrine_ids", []),
        )
        for row in build_contract_expectation_rows(location)
    ]
    fittings += [
        FittingExpectationRow(
            fitting_id=e.fitting_id,
            fitting_name=e.fitting.name,
            tracked=True,
            quantity=e.quantity,
            ship_id=e.fitting.ship_id,
        )
        for e in _tracked_but_not_offered(
            EveMarketFittingExpectation, location, fittings
        )
    ]
    extra_contracts = _tracked_but_not_offered(
        EveMarketContractExpectation, location, contracts
    )
    on_contract = dict(
        EveMarketContract.objects.filter(
            outstanding_stock_q(),
            location=location,
            fitting_id__in=[e.fitting_id for e in extra_contracts],
        )
        .values_list("fitting_id")
        .annotate(count=Count("id"))
        .order_by()
    )
    contracts += [
        FittingExpectationRow(
            fitting_id=e.fitting_id,
            fitting_name=e.fitting.name,
            tracked=True,
            quantity=e.quantity,
            current=on_contract.get(e.fitting_id, 0),
            ship_id=e.fitting.ship_id,
        )
        for e in extra_contracts
    ]
    items = [
        ItemExpectationRow(
            type_id=e.item_id, name=e.item.name, quantity=e.quantity
        )
        for e in EveMarketItemExpectation.objects.filter(location=location)
        .select_related("item")
        .order_by("item__name")
    ]
    doctrines = [
        DoctrineOption(id=d.id, name=d.name)
        for d in EveDoctrine.objects.order_by("name")
    ]
    return 200, HubExpectationsResponse(
        location_id=location.location_id,
        fittings=fittings,
        contracts=contracts,
        items=items,
        doctrines=doctrines,
    )
