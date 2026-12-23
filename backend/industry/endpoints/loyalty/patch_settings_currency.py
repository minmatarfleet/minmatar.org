"""PATCH /settings/currencies/{id} - what an LP corp's LP is bought and sold for."""

from django.db import transaction

from audit.helpers import record_change
from authentication import AuthBearer
from app.errors import ErrorResponse
from industry.endpoints.loyalty.settings_common import (
    CurrencyPatchRequest,
    SettingsCurrency,
    can_edit_settings,
    currency_schema,
    forbidden,
)
from industry.models import (
    IndustryLoyaltyPoint,
    IndustryLoyaltyPointVolumeDiscount,
)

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
PRICE_FIELDS = {"default_isk_per_lp", "sell_isk_per_lp", "volume_discounts"}


def _price_problem(buy: int, sell: int | None, discounts) -> str | None:
    """Why these prices can't be right, for the person setting them."""
    if sell is None:
        return "Set what we sell at first." if discounts else None
    if sell < buy:
        return "We'd sell for less than we pay."
    last = sell
    for from_lp, rate in discounts:
        if rate >= last:
            return f"{from_lp:,} LP or more must cost less than {last:,}."
        if rate < buy:
            return (
                f"At {from_lp:,} LP we'd sell for less than we pay "
                f"({buy:,})."
            )
        last = rate
    return None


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
        problem = _price_problem(
            currency.default_isk_per_lp, currency.sell_isk_per_lp, new
        )
        if problem:
            return 400, ErrorResponse.new(problem)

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
    if changes:
        record_change(
            request.user,
            f"LP corp {currency.name}: "
            + "; ".join(f"{field} {to}" for field, to in changes.items()),
        )
    return 200, currency_schema(currency)
