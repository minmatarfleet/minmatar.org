"""GET "/recruits" - how the pilots accepted in the last 6 months are getting
on (Corporation applications > Recruits)."""

from datetime import datetime
from typing import List, Literal, Optional

from ninja import Schema

from app.errors import ErrorResponse
from applications.recruits import (
    accepted_by,
    accepted_into,
    recruit_rows,
)
from authentication import AuthBearer
from groups.helpers.feature_access import require_feature
from users.endpoints.get_me_gates import led_corporations

PATH = "/recruits"
METHOD = "get"


class RecruitResponse(Schema):
    application_id: int
    # Their main; None without one, and character_name is the username.
    character_id: Optional[int] = None
    character_name: str
    # The main of whoever pressed Accept. "corporation" view: None when it
    # isn't recorded. "recruiter" view: always None.
    recruited_by: Optional[str] = None
    status: Literal[
        "not_in_game", "trial", "on_leave", "member", "moved", "left"
    ]
    # "trial" only.
    trial_day: Optional[int] = None
    # "member" only.
    member_since: Optional[datetime] = None
    # "moved" only: the corporation of ours their main is in now.
    moved_to: Optional[str] = None
    # Text: the number is too long for JavaScript. None when they left.
    discord_id: Optional[str] = None


class RecruitsResponse(Schema):
    # "corporation": everyone accepted into a corporation the caller leads.
    # "recruiter": the pilots the caller accepted.
    view: Literal["corporation", "recruiter"]
    # The corporation shown; None in the "recruiter" view.
    corporation_id: Optional[int] = None
    # Newest accepted first.
    recruits: List[RecruitResponse]


ROUTE_SPEC = {
    "response": {200: RecruitsResponse, 403: ErrorResponse},
    "auth": AuthBearer(),
    "summary": "How the pilots accepted in the last 6 months are getting on",
    "description": (
        "A CEO or director gets everyone accepted into one corporation they "
        "lead: corporation_id, or their main's. Anyone else who manages "
        "applications gets the pilots they accepted."
    ),
}


def get_recruits(request, corporation_id: Optional[int] = None):
    led = [row.corporation_id for row in led_corporations(request.user.id)]
    if not led:
        denied = require_feature(request.user, "applications.manage")
        if denied:
            return denied
    if corporation_id is not None and corporation_id not in led:
        return 403, ErrorResponse(detail="You don't lead this corporation.")
    if not led:
        return 200, RecruitsResponse(
            view="recruiter",
            recruits=[
                {**row, "recruited_by": None}
                for row in recruit_rows(accepted_by(request.user))
            ],
        )
    shown = corporation_id if corporation_id is not None else led[0]
    return 200, RecruitsResponse(
        view="corporation",
        corporation_id=shown,
        recruits=recruit_rows(accepted_into(shown)),
    )
