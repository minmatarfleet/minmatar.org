"""GET and PUT /groups/{group_id}/mining-goal — chiefs read and set goals."""

from datetime import date
from typing import List, Optional

from django.utils import timezone
from ninja import Router, Schema

from app.errors import ErrorResponse
from authentication import AuthBearer
from tribes.helpers.mining_goal import set_goal
from tribes.helpers.mining_month import MINING_GROUP_CODE, next_month
from tribes.helpers.permissions import load_managed_group
from tribes.helpers.structure import StructureError
from tribes.models import TribeGroupGoal

PATH = "/groups/{group_id}/mining-goal"
REFUSED = "Only the group's chiefs can set its goal."


class GoalSchema(Schema):
    month: str
    goal_m3: Optional[int] = None
    proposed_m3: Optional[int] = None
    reasoning: str = ""
    # "confirmed", "proposed" or null (nothing yet).
    status: Optional[str] = None


class GoalsSchema(Schema):
    goals: List[GoalSchema]


class GoalIn(Schema):
    month: str
    m3: int


class GoalSetSchema(Schema):
    m3: int
    status: str


router = Router(tags=["Tribes - Groups"])


def _mining_group(request, group_id: int):
    group, refused = load_managed_group(request.user, group_id, REFUSED)
    if refused:
        return None, refused
    if group.code != MINING_GROUP_CODE:
        return None, (404, {"detail": "This group has no monthly goal."})
    return group, None


def _row(month: date, goal: TribeGroupGoal | None) -> dict:
    row = {"month": f"{month:%Y-%m}"}
    if goal is None:
        return row
    status = None
    if goal.goal_m3 is not None:
        status = "confirmed"
    elif goal.proposed_m3 is not None:
        status = "proposed"
    return {
        **row,
        "goal_m3": goal.goal_m3,
        "proposed_m3": goal.proposed_m3,
        "reasoning": goal.reasoning,
        "status": status,
    }


@router.get(
    PATH,
    summary="This and next month's goal (chiefs)",
    response={200: GoalsSchema, 403: ErrorResponse, 404: ErrorResponse},
    auth=AuthBearer(),
)
def get_mining_goals(request, group_id: int):
    group, refused = _mining_group(request, group_id)
    if refused:
        return refused
    current = timezone.now().date().replace(day=1)
    months = (current, next_month(current))
    goals = {
        goal.month: goal
        for goal in TribeGroupGoal.objects.filter(
            tribe_group=group, month__in=months
        )
    }
    return 200, {"goals": [_row(m, goals.get(m)) for m in months]}


@router.put(
    PATH,
    summary="Confirm or change a month's goal (chiefs)",
    response={
        200: GoalSetSchema,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AuthBearer(),
)
def put_mining_goal(request, group_id: int, payload: GoalIn):
    group, refused = _mining_group(request, group_id)
    if refused:
        return refused
    try:
        month = date.fromisoformat(f"{payload.month}-01")
    except ValueError:
        return 400, {"detail": "Month is YYYY-MM."}
    try:
        goal = set_goal(request.user, group, month, payload.m3)
    except StructureError as exc:
        return exc.status_code, {"detail": str(exc)}
    return 200, {"m3": goal.goal_m3, "status": "confirmed"}
