"""PATCH "/rules/{rule}" - turn an automatic task on or off, set timers."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from manage_hub.changes import saving
from taskboard.access import can_manage_settings
from taskboard.endpoints.get_rules import rule_rows
from taskboard.models import TaskRuleSetting
from taskboard.rules import RULES
from taskboard.schemas import RuleSettingPatch, RuleSettingResponse

DAY_FIELDS = ("stop_after_days", "claim_expires_days", "remind_after_days")

PATH = "/rules/{rule}"
METHOD = "patch"
ROUTE_SPEC = {
    "tags": ["Tasks - Settings"],
    "response": {
        200: RuleSettingResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": "Change one automatic task's settings",
}


def patch_rule(request, rule: str, payload: RuleSettingPatch):
    if not can_manage_settings(request.user):
        return 403, ErrorResponse(detail="Only task admins change this.")
    if rule not in RULES:
        return 404, ErrorResponse(detail="No such automatic task.")
    for days in (
        payload.stop_after_days,
        payload.claim_expires_days,
        payload.remind_after_days,
    ):
        if days is not None and not 1 <= days <= 365:
            return 400, ErrorResponse(detail="Days must be 1 to 365.")
    setting, _ = TaskRuleSetting.objects.get_or_create(rule=rule)
    if payload.enabled is not None:
        setting.enabled = payload.enabled
    # A day field left out stays as it is; one sent as null is cleared
    # back to its default ("never", or 14 days for reminders) (#3458).
    for name in DAY_FIELDS:
        if name in payload.model_fields_set:
            setattr(setting, name, getattr(payload, name))
    with saving(request.user, setting):
        setting.save()
    return 200, next(row for row in rule_rows() if row["rule"] == rule)
