"""PATCH /freight/manage/ships/haulers/{user_id} - check, limit or remove."""

from typing import Literal, Optional

from django.db import transaction
from pydantic import BaseModel, Field

from app.errors import ErrorResponse
from audit.helpers import record_change
from authentication import AuthBearer
from eveonline.helpers.characters.identity import primary_character_for_user
from freight.endpoints.manage.common import can_manage, forbidden
from freight.endpoints.manage.settings_common import MAX_BIGINT
from freight.endpoints.ships.common import refused
from freight.helpers.changelog import log_changes
from freight.models import FreightChangeLog, FreightSettings, ShipHauler
from freight.ships import rules, service
from freight.ships.overview import ShipHaulingOverview, overview

PATH = "/manage/ships/haulers/{int:user_id}"
METHOD = "patch"
ROUTE_SPEC = {
    "summary": "Approve, decline, limit or remove a ship hauler",
    "auth": AuthBearer(),
    "response": {
        200: ShipHaulingOverview,
        400: ErrorResponse,
        403: ErrorResponse,
    },
}


class HaulerDecision(BaseModel):
    action: Literal["approve", "decline", "limit", "remove"]
    # What the hauler can carry up to, for "approve" and "limit".
    limit: Optional[int] = Field(default=None, ge=1, le=MAX_BIGINT)


def _name(user) -> str:
    main = primary_character_for_user(user)
    return main.character_name if main else user.username


def _seen(user_id: int) -> dict[str, object]:
    hauler = ShipHauler.objects.filter(user_id=user_id).first()
    if hauler is None:
        return {}
    return {
        "hauler_status": hauler.status,
        "hauler_limit": rules.hauler_limit(hauler, FreightSettings.load()),
    }


def patch_manage_ships_hauler(request, user_id: int, payload: HaulerDecision):
    by = request.user
    if not can_manage(by):
        return forbidden()
    try:
        with transaction.atomic():
            before = _seen(user_id)
            if payload.action == "decline":
                hauler = service.decline_hauler(by, user_id)
            elif payload.action == "remove":
                hauler = service.remove_hauler(by, user_id)
            elif payload.limit is None:
                raise service.ShipsError("Say how much they can carry.")
            elif payload.action == "approve":
                hauler = service.approve_hauler(by, user_id, payload.limit)
            else:
                hauler = service.limit_hauler(by, user_id, payload.limit)
            after = _seen(user_id)
            name = _name(hauler.user)
            changes = [
                (field, before.get(field), value)
                for field, value in after.items()
                if before.get(field) != value
            ]
            if changes:
                log_changes(
                    by,
                    FreightChangeLog.Target.SETTINGS,
                    f"Ship hauler {name}",
                    changes,
                )
                record_change(
                    by,
                    f"Ship hauler {name}: {payload.action}",
                    screen="freight_routes",
                )
    except service.ShipsError as exc:
        return refused(exc)
    return 200, overview()
