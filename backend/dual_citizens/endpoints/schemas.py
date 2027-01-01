from typing import Annotated, Optional

from ninja import Schema
from pydantic import Field

from dual_citizens.leaders import DualCitizenCharacter
from dual_citizens.models import DualCitizenFlag


class MyDualCitizenResponse(Schema):
    """What the pilot may see: never who flagged them, or why."""

    flagged: bool
    linked: Optional[DualCitizenCharacter] = None
    # On their account already and in another group: ask about it first.
    suggested: Optional[DualCitizenCharacter] = None
    # They said they aren't one, and their CEO hasn't decided.
    answered: bool = False


class LinkDualCitizenRequest(Schema):
    character_id: int


class DualCitizenAnswerRequest(Schema):
    answer: Annotated[str, Field(max_length=DualCitizenFlag.REASON_MAX_LENGTH)]
