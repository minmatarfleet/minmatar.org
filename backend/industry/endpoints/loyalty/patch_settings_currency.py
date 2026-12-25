"""PATCH /settings/currencies/{id} - what an LP corp's LP is bought and sold for."""

from django.db import transaction

from authentication import AuthBearer
from app.errors import ErrorResponse
from industry.endpoints.loyalty.settings_common import (
    CurrencyPatchRequest,
    SettingsCurrency,
    can_edit_settings,
    currency_schema,
    forbidden,
)
from industry.helpers.loyalty_prices import PRICE_FIELDS, price_problem
from industry.models import (
    IndustryLoyaltyPoint,
    IndustryLoyaltyPointVolumeDiscount,
)
from manage_hub.changes import saving

PATH = "/settings/currencies/{currency_id}"
METHOD = "patch"
ROUTE_SPEC = {
    "summary": "Edit an LP corp's prices",
    "auth": AuthBearer(),
    "response": {
        200: SettingsCurrency,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
}

FIELDS = (
    "default_isk_per_lp",
    "sell_isk_per_lp",
    "conversion_fee_percent",
    "purchase_contract_to",
    "allow_buy",
    "allow_sell",
)


@transaction.atomic
def patch_settings_currency(
    request, currency_id: int, payload: CurrencyPatchRequest
):
    if not can_edit_settings(request.user):
        return forbidden()
    currency = (
        IndustryLoyaltyPoint.objects.select_for_update()
        .filter(pk=currency_id)
        .first()
    )
    if currency is None:
        return 404, ErrorResponse.new("LP corp not found")
    changes = {}
    for field in FIELDS:
        value = getattr(payload, field)
        if value is not None and value != getattr(currency, field):
            changes[field] = f"{getattr(currency, field)} -> {value}"
            setattr(currency, field, value)
    fields = [*changes]

    old = [(d.from_lp, d.isk_per_lp) for d in currency.volume_discounts.all()]
    new = old
    if payload.volume_discounts is not None:
        new = sorted(
            (d.from_lp, d.isk_per_lp) for d in payload.volume_discounts
        )
    if len({from_lp for from_lp, _ in new}) < len(new):
        return 400, ErrorResponse.new("Two discounts start at the same LP.")
    if new != old:
        changes["volume_discounts"] = f"{old} -> {new}"
    if PRICE_FIELDS & changes.keys():
        problem = price_problem(
            currency.default_isk_per_lp, currency.sell_isk_per_lp, new
        )
        if problem:
            return 400, ErrorResponse.new(problem)

    summary = f"LP corp {currency.name}: " + "; ".join(
        f"{field} {to}" for field, to in changes.items()
    )
    with saving(request.user, currency, summary):
        if fields:
            # The model writes price history with this actor.
            currency.history_changed_by = request.user
            currency.save(update_fields=[*fields, "updated_at"])
        if new != old:
            currency.volume_discounts.all().delete()
            IndustryLoyaltyPointVolumeDiscount.objects.bulk_create(
                IndustryLoyaltyPointVolumeDiscount(
                    loyalty_point=currency, from_lp=from_lp, isk_per_lp=rate
                )
                for from_lp, rate in new
            )
    return 200, currency_schema(currency)
