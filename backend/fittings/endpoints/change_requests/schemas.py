from typing import List

from pydantic import BaseModel, Field

from app.limits import (
    MAX_DESCRIPTION_CHARS,
    MAX_FITTING_CHARS,
    MAX_NOTE_CHARS,
)


class DiffLineResponse(BaseModel):
    kind: str
    text: str


class FieldDiffResponse(BaseModel):
    field: str
    label: str
    lines: List[DiffLineResponse]


class ChangeRequestResponse(BaseModel):
    """A doctrine or fitting change request with its diff against live data."""

    kind: str
    id: int
    target_id: int
    target_name: str
    status: str
    tier: str
    change_kind: str
    submitted_by: str | None
    submitted_at: str
    reviewed_by: str | None
    reviewed_at: str | None
    review_note: str
    submit_note: str = ""
    can_review: bool
    can_cancel: bool
    diffs: List[FieldDiffResponse]


class ChangePreviewResponse(BaseModel):
    """Diff of a proposed edit. `request` is set once it was submitted."""

    diffs: List[FieldDiffResponse]
    request: ChangeRequestResponse | None = None
    applied: bool = False


class FittingChangeRequest(BaseModel):
    eft_format: str = Field(max_length=MAX_FITTING_CHARS)
    description: str = Field(max_length=MAX_DESCRIPTION_CHARS)
    tags: List[str] = Field(max_length=50)
    preview: bool = False


class DoctrineCompositionRequest(BaseModel):
    primary: List[int] = []
    secondary: List[int] = []
    support: List[int] = []
    utility: List[int] = []
    alts: List[int] = []
    capitals: List[int] = []


class DoctrineChangeRequestBody(BaseModel):
    name: str = Field(max_length=255)
    type: str = Field(max_length=64)
    description: str = Field(max_length=MAX_DESCRIPTION_CHARS)
    composition: DoctrineCompositionRequest
    # None keeps the doctrine's current state (older clients send nothing).
    retired: bool | None = None
    note: str = Field(default="", max_length=MAX_NOTE_CHARS)
    preview: bool = False


class ReviewRequest(BaseModel):
    action: str = Field(max_length=32)
    review_note: str = Field(default="", max_length=MAX_NOTE_CHARS)


class RestoreBody(BaseModel):
    note: str = Field(default="", max_length=MAX_NOTE_CHARS)


class HistoryVersionResponse(BaseModel):
    """An earlier version, with the diff that restoring it would make."""

    id: int
    version_id: str
    created_at: str
    name: str
    diffs: List[FieldDiffResponse]
