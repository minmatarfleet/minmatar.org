"""Request and response bodies of the group requirements editor (#3001)."""

from typing import List

from pydantic import BaseModel, Field

from tribes.endpoints.groups.schemas import RequirementSchema


class RequirementSkillIn(BaseModel):
    skill_type_id: int
    minimum_level: int = 5


class RequirementShipIn(BaseModel):
    type_id: int
    # Staging locations it must be at; empty means anywhere.
    location_ids: List[int] = Field(default_factory=list)


class RequirementIn(BaseModel):
    qualifying_skills: List[RequirementSkillIn] = Field(default_factory=list)
    asset_types: List[RequirementShipIn] = Field(default_factory=list)


class StagingLocationSchema(BaseModel):
    location_id: int
    name: str
    # False for a location that is no longer a staging but a requirement
    # still names: the editor shows it so a chief can untick it.
    active: bool = True


class TribeGroupRequirementsResponse(BaseModel):
    # Each requirement is enough on its own (OR); inside one, every skill
    # and any ship.
    requirements: List[RequirementSchema]
    # Where a ship requirement can say the ship must be (active), and the
    # inactive stagings the requirements still name.
    locations: List[StagingLocationSchema]
