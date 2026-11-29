"""Request and response bodies of the group ranks editor (#3001)."""

from typing import List, Optional

from pydantic import BaseModel


class RankOut(BaseModel):
    id: int
    name: str
    # Stable key within the group; set once.
    code: str
    sort_order: int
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
    sort_order: Optional[int] = None
    discord_role: bool = False


class RankPatch(BaseModel):
    name: Optional[str] = None
    sort_order: Optional[int] = None
    discord_role: Optional[bool] = None
