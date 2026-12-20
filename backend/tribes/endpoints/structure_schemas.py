"""Request bodies for creating and changing tribes and groups."""

from typing import Optional

from pydantic import BaseModel


class TribeCreateRequest(BaseModel):
    name: str
    # Derived from the name when empty; never changes afterwards.
    slug: str = ""
    description: str = ""
    # Superusers (tribes.configure) only; anyone else sending them gets 403.
    discord_guild_id: int | None = None
    discord_channel_id: int | None = None


class TribeGroupCreateRequest(BaseModel):
    name: str
    description: str = ""


class StructurePatchRequest(BaseModel):
    """Rename, archive (``is_active: false``) or restore."""

    name: Optional[str] = None
    is_active: Optional[bool] = None
