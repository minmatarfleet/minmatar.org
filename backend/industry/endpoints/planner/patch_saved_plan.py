"""PATCH /saved-plans/{plan_id} - move a build plan on."""

from django.db import transaction
from django.utils import timezone

from app.errors import ErrorResponse
from authentication import AuthBearer
from industry.endpoints.planner.saved_plan_helpers import (
    NOT_FOUND,
    find_plan,
    plan_response,
)
from industry.endpoints.planner.schemas import (
    PatchSavedPlanSchema,
    SavedPlanSchema,
)
from industry.helpers.saved_plans import (
    PlanError,
    go_to_stage,
    set_refiner,
    start_jobs,
    stop_jobs,
)

PATH = "saved-plans/{int:plan_id}"
METHOD = "patch"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "summary": (
        "Move one of the caller's build plans to a stage, say its jobs are "
        "running, pick who refines, switch its Discord message, or finish it"
    ),
    "response": {
        200: SavedPlanSchema,
        400: ErrorResponse,
        404: ErrorResponse,
    },
}


def patch_saved_plan(request, plan_id: int, payload: PatchSavedPlanSchema):
    with transaction.atomic():
        plan = find_plan(request.user, plan_id, lock=True)
        if plan is None:
            return 404, ErrorResponse(detail=NOT_FOUND)
        try:
            if payload.stage is not None:
                go_to_stage(plan, payload.stage)
            if payload.jobs_started is not None:
                (start_jobs if payload.jobs_started else stop_jobs)(plan)
            if payload.refiner is not None:
                set_refiner(plan, payload.refiner)
        except PlanError as exc:
            return 400, ErrorResponse(detail=str(exc))
        if payload.ping_on_discord is not None:
            plan.ping_on_discord = payload.ping_on_discord
        if payload.finished:
            plan.finished_at = timezone.now()
        plan.save()
    return 200, plan_response(plan)
