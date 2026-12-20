"""PATCH /manage/settings - edit the freight service settings."""

from django.db import transaction

from audit.helpers import record_change
from authentication import AuthBearer
from app.errors import ErrorResponse
from freight.endpoints.manage.common import can_manage, forbidden
from freight.endpoints.manage.discount_common import user_names
from freight.endpoints.manage.settings_common import (
    NULLABLE_SETTINGS_FIELDS,
    SETTINGS_FIELDS,
    FreightServiceSettings,
    FreightServiceSettingsPatch,
    can_edit_corporation,
    settings_schema,
)
from freight.helpers.changelog import log_changes
from freight.models import FreightChangeLog, FreightSettings

PATH = "/manage/settings"
METHOD = "patch"
ROUTE_SPEC = {
    "summary": "Edit freight service settings",
    "auth": AuthBearer(),
    "response": {200: FreightServiceSettings, 403: ErrorResponse},
}


def patch_manage_settings(request, payload: FreightServiceSettingsPatch):
    if not can_manage(request.user):
        return forbidden()
    settings = FreightSettings.load()
    sent = payload.model_fields_set
    if (
        "corporation_id" in sent
        and payload.corporation_id is not None
        and payload.corporation_id != settings.corporation_id
        and not can_edit_corporation(request.user)
    ):
        return 403, ErrorResponse(
            detail="Only superusers can change the contract corporation."
        )
    rows = []
    for field in SETTINGS_FIELDS:
        if field not in sent:
            continue
        value = getattr(payload, field)
        if field == "quote_disclaimer" and value is not None:
            value = value.strip()
        if value is None and field not in NULLABLE_SETTINGS_FIELDS:
            continue
        old = getattr(settings, field)
        if value != old:
            rows.append((field, old, value))
            setattr(settings, field, value)
    if rows:
        settings.updated_by = request.user
        with transaction.atomic():
            settings.save()
            log_changes(
                request.user,
                FreightChangeLog.Target.SETTINGS,
                "Service settings",
                rows,
            )
            # The audit line names the fields, never the disclaimer text.
            record_change(
                request.user,
                "Freight settings changed: "
                + ", ".join(field for field, _, _ in rows),
            )
    return 200, settings_schema(
        settings, user_names([settings.updated_by]), request.user
    )
