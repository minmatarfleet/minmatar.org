"""Shared helpers for the market hub editor."""

from django.db import transaction
from app.errors import ErrorResponse
from eveonline.models import EveLocation
from fittings.models import EveFitting
from groups.helpers.feature_access import can_use_feature
from manage_hub.changes import added, removed
from market.endpoints.hubs.schemas import FittingExpectationRow, HubResponse
from market.models import (
    EveMarketContractExpectation,
    EveMarketFittingExpectation,
    EveMarketItemExpectation,
)

FEATURE = "market.manage"


def allowed(request) -> bool:
    return can_use_feature(request.user, FEATURE)


def forbidden():
    return 403, ErrorResponse.new("Market management permission required")


def hub_response(location: EveLocation) -> HubResponse:
    return HubResponse(
        location_id=location.location_id,
        location_name=location.location_name,
        short_name=location.short_name,
        solar_system_name=location.solar_system_name,
        market_active=location.market_active,
        prices_active=location.prices_active,
        price_baseline=location.price_baseline,
        fitting_expectations=EveMarketFittingExpectation.objects.filter(
            location=location
        ).count(),
        contract_expectations=EveMarketContractExpectation.objects.filter(
            location=location
        ).count(),
        item_expectations=EveMarketItemExpectation.objects.filter(
            location=location
        ).count(),
    )


def set_fitting_tracked(
    request, location_id, fitting_id, tracked, model, label
):
    if not allowed(request):
        return forbidden()
    location = EveLocation.objects.filter(location_id=location_id).first()
    # A retired fit can still be tracked from before: let a person stop it.
    fits = EveFitting.objects if tracked else EveFitting.all_objects
    fitting = fits.filter(pk=fitting_id).first()
    if location is None or fitting is None:
        return 404, ErrorResponse.new("Hub or fitting not found")
    summary = (
        f"{label} {'tracked' if tracked else 'untracked'}: "
        f"{fitting.name} at {location.location_name}"
    )
    with transaction.atomic():
        rows = model.objects.filter(location=location, fitting=fitting)
        if not tracked:
            for row in rows:
                removed(request.user, row, summary)
                row.delete()
        elif not rows.update(quantity=1):
            row = model.objects.create(
                location=location, fitting=fitting, quantity=1
            )
            added(request.user, row, summary)
    return 200, FittingExpectationRow(
        fitting_id=fitting.pk, fitting_name=fitting.name, tracked=tracked
    )
