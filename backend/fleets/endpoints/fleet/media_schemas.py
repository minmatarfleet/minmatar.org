"""What the fleet media endpoints take and answer."""

from typing import List

from pydantic import BaseModel, Field


class FleetMediaPilot(BaseModel):
    character_id: int
    character_name: str
    # What they flew; empty when they weren't tracked in the fleet.
    ship_name: str = ""


class FleetMediaItem(BaseModel):
    id: int
    # A video's id on YouTube and its title; empty on a screenshot.
    video_id: str = ""
    title: str = ""
    # A screenshot's signed link, for ten minutes; empty on a video.
    url: str = ""
    pilot: FleetMediaPilot
    mine: bool
    can_remove: bool
    # The viewer asked to be muted in it or removed from it.
    asked: bool


class FleetMediaResponse(BaseModel):
    """What a fleet's pilots shared, and what the viewer still can."""

    fleet_id: int
    can_share: bool
    # The viewer flew in it or runs it, so the page asks them.
    asks_me: bool
    shared_video: bool
    shared_log: bool
    shared_screenshots: bool
    videos: List[FleetMediaItem]
    screenshots: List[FleetMediaItem]
    # Characters with a combat log, of all the pilots in the fleet.
    combat_logs: int
    pilots: int
    can_add_screenshots: bool


class FleetVideoRequest(BaseModel):
    url: str = Field(max_length=500)
    # Only say whether it can be shared.
    check: bool = False


class FleetVideoResponse(BaseModel):
    video_id: str
    title: str


class FleetScreenshotUploadRequest(BaseModel):
    # The JPEG's exact size in bytes.
    size: int


class FleetScreenshotUpload(BaseModel):
    id: int
    url: str
    content_type: str


class FleetScreenshotsRequest(BaseModel):
    ids: List[int] = Field(min_length=1, max_length=30)


class FleetScreenshotsResponse(BaseModel):
    shared: int


class FleetMediaChangeRequest(BaseModel):
    note: str = Field(default="", max_length=500)


class FleetMediaChangeResponse(BaseModel):
    # False when the pilot had already asked about this video.
    sent: bool
