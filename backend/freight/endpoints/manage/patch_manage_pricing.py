"""PATCH /manage/pricing - edit the freeform pricing settings."""

from authentication import AuthBearer
from app.errors import ErrorResponse
from freight.endpoints.manage.common import can_manage, forbidden
from freight.endpoints.manage.pricing_common import (
    NULLABLE_PRICING_FIELDS,
    PRICING_FIELDS,
    PricingSettings,
    PricingSettingsPatch,
    pricing_schema,
)
from freight.helpers.changelog import log_changes
from freight.models import FreightChangeLog, FreightPricingSettings
from manage_hub.changes import saving

PATH = "/manage/pricing"
METHOD = "patch"
ROUTE_SPEC = {
    "summary": "Edit freight pricing settings",
    "auth": AuthBearer(),
    "response": {200: PricingSettings, 403: ErrorResponse},
}


def patch_manage_pricing(request, payload: PricingSettingsPatch):
    if not can_manage(request.user):
        return forbidden()
    settings = FreightPricingSettings.load()
    sent = payload.model_fields_set
    changes = []
    rows = []
    for field in PRICING_FIELDS:
        if field not in sent:
            continue
        value = getattr(payload, field)
        if value is None and field not in NULLABLE_PRICING_FIELDS:
            continue
        if value != getattr(settings, field):
            changes.append(f"{field} {getattr(settings, field)} -> {value}")
            rows.append((field, getattr(settings, field), value))
            setattr(settings, field, value)
    if changes:
        settings.updated_by = request.user
        summary = "Freight pricing: " + "; ".join(changes)
        with saving(request.user, settings, summary):
            settings.save()
            log_changes(
                request.user,
                FreightChangeLog.Target.SETTINGS,
                "Pricing",
                rows,
            )
    return 200, pricing_schema(settings)
