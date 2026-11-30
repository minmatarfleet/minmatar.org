"""Request and response bodies of the group ranks editor (#3001)."""

from typing import List, Optional

from pydantic import BaseModel, Field

from tribes.endpoints.groups.schemas import TribeGroupRankSchema
from tribes.helpers.rank_edit import SORT_ORDER_MAX


class RankOut(TribeGroupRankSchema):
    """The group page's rank (id, code, name, sort_order) and what the
    Chiefs tab shows with it."""

    # The Discord role (auth group) the rank's holders get, if any.
    discord_role: Optional[str] = None
    # Active members holding the rank.
    holders: int


class TribeGroupRanksResponse(BaseModel):
    ranks: List[RankOut]
    # The viewer may give a rank a Discord role (People Team).
    can_link_roles: bool


class RankIn(BaseModel):
    name: str
    code: str = ""
    sort_order: Optional[int] = Field(default=None, ge=0, le=SORT_ORDER_MAX)
    discord_role: bool = False


class RankPatch(BaseModel):
    name: Optional[str] = None
    sort_order: Optional[int] = Field(default=None, ge=0, le=SORT_ORDER_MAX)
    discord_role: Optional[bool] = None
