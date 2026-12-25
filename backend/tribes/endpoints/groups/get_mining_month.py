"""GET /{tribe_id}/groups/{group_id}/mining-month — the Mining group's month."""

from datetime import datetime, timezone
from typing import List, Optional

from ninja import Router, Schema

from authentication import AuthOptional
from tribes.helpers import user_can_view_group_roster
from tribes.helpers.mining_goal import effective_goal
from tribes.helpers.mining_month import (
    MINING_GROUP_CODE,
    MINING_MONTH,
    previous_month,
    top_lists,
)
from tribes.helpers.permissions import (
    user_can_manage_group,
    user_in_tribe_group,
)
from tribes.models import TribeGroup, TribeGroupGoal

PATH = "/{tribe_id}/groups/{group_id}/mining-month"
LIST_LENGTHS = {
    "mined": 5,
    "buyback": 5,
    "fleets_led": 5,
    "improved": 3,
    "first_fleet": 3,
}
PLACED = ("mined", "buyback", "fleets_led")


class MiningFleetSchema(Schema):
    id: int
    start_time: str
    fc_name: str


class MiningRowSchema(Schema):
    user_id: int
    name: str
    character_id: Optional[int] = None
    value: int


class MiningFirstFleetRowSchema(Schema):
    user_id: int
    name: str
    character_id: Optional[int] = None
    value: str


class MiningListsSchema(Schema):
    mined: List[MiningRowSchema]
    # Members only: buyback figures are otherwise for CEOs and directors.
    buyback: Optional[List[MiningRowSchema]] = None
    fleets_led: List[MiningRowSchema]
    improved: List[MiningRowSchema]
    first_fleet: List[MiningFirstFleetRowSchema]


class MiningPlacesSchema(Schema):
    mined: Optional[int] = None
    buyback: Optional[int] = None
    fleets_led: Optional[int] = None


class MiningYouSchema(Schema):
    grant_character_id: Optional[int] = None
    character_id: Optional[int] = None
    user_id: int
    mined_m3: int
    previous_m3: int
    previous_same_days_m3: int
    buyback_m3: int
    fleets_led: int
    fleets_joined: int
    has_mining_access: bool
    characters_counted: int
    characters_total: int
    uncounted_names: List[str]
    places: MiningPlacesSchema


class MiningGoalSchema(Schema):
    """The month's goal in force; ``status`` is "confirmed" or "proposed"."""

    m3: int
    status: str


class MiningMonthSchema(Schema):
    month: str
    as_of: Optional[str] = None
    warming: bool = False
    total_m3: int = 0
    same_days_previous_m3: int = 0
    goal: Optional[MiningGoalSchema] = None
    next_fleet: Optional[MiningFleetSchema] = None
    can_manage: bool = False
    you: Optional[MiningYouSchema] = None
    lists: Optional[MiningListsSchema] = None


router = Router(tags=["Tribes - Groups"])


def _goal(group: TribeGroup, month) -> dict | None:
    goal = TribeGroupGoal.objects.filter(
        tribe_group=group, month=month
    ).first()
    if goal is None:
        return None
    m3 = effective_goal(goal, datetime.now(timezone.utc).date())
    if m3 is None:
        return None
    status = "confirmed" if goal.goal_m3 is not None else "proposed"
    return {"m3": m3, "status": status}


@router.get(
    PATH,
    summary="The Mining group's month: goal and totals for all, "
    "names for roster viewers.",
    response={200: MiningMonthSchema, 404: dict},
    auth=AuthOptional(),
)
def get_mining_month(
    request, tribe_id: int, group_id: int, month: str | None = None
):
    group = (
        TribeGroup.objects.filter(
            pk=group_id, tribe_id=tribe_id, code=MINING_GROUP_CODE
        )
        .select_related("tribe")
        .first()
    )
    current = datetime.now(timezone.utc).date().replace(day=1)
    offered = {f"{m:%Y-%m}": m for m in (current, previous_month(current))}
    month = month or f"{current:%Y-%m}"
    if not group or month not in offered:
        return 404, {"detail": "Not found."}

    can_manage = bool(
        request.user.is_authenticated
        and user_can_manage_group(request.user, group)
    )
    goal = _goal(group, offered[month])
    figures = MINING_MONTH.get_or_queue(group_id=group.pk, month=month)
    if figures is None:
        return 200, {
            "month": month,
            "warming": True,
            "goal": goal,
            "can_manage": can_manage,
        }

    member = bool(request.user.is_authenticated) and user_in_tribe_group(
        request.user, group
    )
    body = {
        "month": month,
        "as_of": figures["as_of"],
        "total_m3": figures["total_m3"],
        "same_days_previous_m3": figures["same_days_previous_m3"],
        "can_manage": can_manage,
        "goal": goal,
    }
    ranked = top_lists(figures["pilots"])
    # Your own row names nobody else, so membership is enough for it.
    pilot = figures["pilots"].get(request.user.pk) if member else None
    if pilot:
        places = {
            name: next(
                (
                    place
                    for place, row in enumerate(ranked[name], start=1)
                    if row["user_id"] == request.user.pk
                ),
                None,
            )
            for name in PLACED
        }
        body["you"] = {
            **pilot,
            "user_id": request.user.pk,
            "places": places,
        }
    if user_can_view_group_roster(request.user, group):
        body["lists"] = {
            name: rows[: LIST_LENGTHS[name]]
            for name, rows in ranked.items()
            if member or name != "buyback"
        }
        # A members-only fleet is never shown outside the group.
        body["next_fleet"] = figures[
            "next_fleet" if member else "next_open_fleet"
        ]
    return 200, body
