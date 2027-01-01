"""Request schemas for doctrine administration and proposals."""

from pydantic import BaseModel, Field

from fittings.endpoints.change_requests.schemas import (
    DoctrineCompositionRequest,
    CapitalOrderChoices,
    DefaultVariantChoices,
    FleetRoleChoices,
)
from fittings.helpers.fitting_specs import (
    MAX_DESCRIPTION_LENGTH,
    MAX_NAME_LENGTH,
    MAX_NOTE_LENGTH,
)


class DoctrineAdminBody(BaseModel):
    name: str = Field(max_length=MAX_NAME_LENGTH)
    type: str = Field(max_length=32)
    description: str = Field(default="", max_length=MAX_DESCRIPTION_LENGTH)
    composition: DoctrineCompositionRequest = DoctrineCompositionRequest()
    fleet_roles: FleetRoleChoices = None
    capital_order: CapitalOrderChoices = None
    navy_variant: bool | None = None
    default_variants: DefaultVariantChoices = None
    # Its Navy ships, when it has a Navy variant; composition is Open's then.
    # None keeps them, or starts them from composition when it is turned on.
    navy_composition: DoctrineCompositionRequest | None = None
    navy_fleet_roles: FleetRoleChoices = None


class DoctrineProposalBody(DoctrineAdminBody):
    note: str = Field(default="", max_length=MAX_NOTE_LENGTH)
    preview: bool = False


class ProtectionBody(BaseModel):
    """The protection level is the doctrine's type."""

    type: str = Field(max_length=32)
