"""PATCH /freight/manage/ships - the limits and the fee."""

from typing import Optional

from django.db import transaction
from pydantic import BaseModel, Field

from app.errors import ErrorResponse
from authentication import AuthBearer
from freight.endpoints.manage.common import can_manage, forbidden
from freight.endpoints.manage.settings_common import MAX_BIGINT
from freight.helpers.changelog import log_changes
from freight.models import FreightChangeLog, FreightSettings
from freight.ships.overview import ShipHaulingOverview, overview
from manage_hub.changes import saving

PATH = "/manage/ships"
METHOD = "patch"
ROUTE_SPEC = {
    "summary": "Change the ship hauling limits and fee",
    "auth": AuthBearer(),
    "response": {200: ShipHaulingOverview, 403: ErrorResponse},
}
LABEL = "Ship haulers"


class ShipSettingsPatch(BaseModel):
    hauler_limit: Optional[int] = Field(default=None, ge=1, le=MAX_BIGINT)
    program_limit: Optional[int] = Field(default=None, ge=0, le=MAX_BIGINT)
    # A Typhoon is 414,000 m³: this still fits a big integer many times over.
    fee_per_m3: Optional[int] = Field(default=None, ge=0, le=1_000_000)
    deliver_days: Optional[int] = Field(default=None, ge=1, le=30)


@transaction.atomic
def patch_manage_ships(request, payload: ShipSettingsPatch):
    if not can_manage(request.user):
        return forbidden()
    settings = FreightSettings.objects.select_for_update().get(
        pk=FreightSettings.load().pk
    )
    rows = []
    for name, value in payload.model_dump(exclude_none=True).items():
        field = f"ships_{name}"
        old = getattr(settings, field)
        if value != old:
            rows.append((field, old, value))
            setattr(settings, field, value)
    if rows:
        settings.updated_by = request.user
        summary = "Ship hauling settings changed: " + ", ".join(
            field for field, _, _ in rows
        )
        with saving(request.user, settings, summary):
            settings.save()
            log_changes(
                request.user, FreightChangeLog.Target.SETTINGS, LABEL, rows
            )
    return 200, overview()
