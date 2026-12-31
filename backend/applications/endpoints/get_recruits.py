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
from eveonline.helpers.characters.identity import (
    primary_characters_for_users,
)
from groups.helpers.feature_access import can_use_feature, require_feature
from users.endpoints.get_me_gates import led_corporations

PATH = "/recruits"
METHOD = "get"


class RecruitResponse(Schema):
    application_id: int
    # Their main; None without one.
    character_id: Optional[int] = None
    character_name: Optional[str] = None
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
        "applications gets the pilots they accepted. A leader who manages "
        "applications too gets those with mine. With neither parameter they "
        "get their main's corporation if they lead it, else the pilots they "
        "accepted; when that list is empty, the other one."
    ),
}


def get_recruits(
    request, corporation_id: Optional[int] = None, mine: bool = False
):
    user = request.user
    led = [row.corporation_id for row in led_corporations(user.id)]
    if mine or not led:
        denied = require_feature(user, "applications.manage")
        if denied:
            return denied
    if corporation_id is not None and corporation_id not in led:
        return 403, ErrorResponse(detail="You don't lead this corporation.")
    if mine or not led:
        return 200, _accepted_by_caller(user)
    if corporation_id is not None:
        return 200, _accepted_into(corporation_id)
    return 200, _opens_on(user, led)


def _opens_on(user, led: list[int]) -> RecruitsResponse:
    """The list a leader starts on when they haven't picked one.

    Many recruiters lead a small alt corporation while their main recruits
    for another one, so the pilots they accepted come first unless their
    main is in a corporation they lead. An empty list gives way to the other.
    """
    if not can_use_feature(user, "applications.manage"):
        return _accepted_into(led[0])
    main = primary_characters_for_users([user.id]).get(user.id)
    if main is not None and main.corporation_id in led:
        corporation = _accepted_into(main.corporation_id)
        if corporation.recruits:
            return corporation
        own = _accepted_by_caller(user)
        return own if own.recruits else corporation
    own = _accepted_by_caller(user)
    return own if own.recruits else _accepted_into(led[0])


def _accepted_into(corporation_id: int) -> RecruitsResponse:
    return RecruitsResponse(
        view="corporation",
        corporation_id=corporation_id,
        recruits=recruit_rows(accepted_into(corporation_id)),
    )


def _accepted_by_caller(user) -> RecruitsResponse:
    return RecruitsResponse(
        view="recruiter",
        recruits=[
            {**row, "recruited_by": None}
            for row in recruit_rows(accepted_by(user))
        ],
    )
