"""PATCH /settings/currencies/{id} - enable, disable or reprice an LP corp."""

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
from industry.models import IndustryLoyaltyPoint

PATH = "/settings/currencies/{currency_id}"
METHOD = "patch"
ROUTE_SPEC = {
    "summary": "Edit an LP corp",
    "auth": AuthBearer(),
    "response": {
        200: SettingsCurrency,
        403: ErrorResponse,
        404: ErrorResponse,
    },
}

FIELDS = (
    "name",
    "default_isk_per_lp",
    "express_isk_per_lp",
    "is_active",
    "allow_buy",
    "allow_sell",
    "conversion_fee_percent",
    "lp_for_sale",
    "purchase_contract_to",
    "notes",
)


@transaction.atomic
def patch_settings_currency(
    request, currency_id: int, payload: CurrencyPatchRequest
):
    if not can_edit_settings(request.user):
        return forbidden()
    # Locked, and only the changed fields saved: sending an order lowers
    # lp_for_sale meanwhile.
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
    if payload.clear_express and currency.express_isk_per_lp is not None:
        changes["express_isk_per_lp"] = f"{currency.express_isk_per_lp} -> off"
        currency.express_isk_per_lp = None
    if payload.clear_lp_for_sale and currency.lp_for_sale is not None:
        changes["lp_for_sale"] = f"{currency.lp_for_sale} -> not said"
        currency.lp_for_sale = None
    if changes:
        # The model writes price history with this actor.
        currency.history_changed_by = request.user
        currency.save(update_fields=[*changes, "updated_at"])
        record_change(
            request.user,
            f"LP corp {currency.name}: "
            + "; ".join(f"{field} {to}" for field, to in changes.items()),
        )
    return 200, currency_schema(currency)
