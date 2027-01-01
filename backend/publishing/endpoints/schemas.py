"""Request and response schemas for /api/publishing."""

from __future__ import annotations

from datetime import date, datetime
from typing import List, Optional

from ninja import Schema


class FileIn(Schema):
    content_type: str
    size: int
    alt_text: str = ""


class SubmissionIn(Schema):
    kind: str
    files: List[FileIn]
    title: str = ""
    summary: str = ""
    caption: str = ""
    chapters: str = ""
    credit_name: str = ""
    original_link: str = ""
    music: str = "none"
    music_source: str = ""
    ai_generated: bool = False
    accept_terms: bool = False


class UploadTargetOut(Schema):
    key: str
    url: str
    content_type: str
    size: int


class SubmissionCreatedOut(Schema):
    id: int
    uploads: List[UploadTargetOut]


class ImageOut(Schema):
    position: int
    width: int
    height: int
    rendered_width: int
    rendered_height: int
    alt_text: str
    url: str = ""


class ReviewOut(Schema):
    recommendation: str
    checklist: dict
    notes: str
    title: str
    description: str
    tags: List[str]
    caption: str
    by: str
    created_at: datetime


class SubmissionOut(Schema):
    id: int
    kind: str
    source: str
    status: str
    status_label: str
    title: str
    summary: str
    caption: str
    chapters: str
    credit_name: str
    original_link: str
    music: str
    music_source: str
    ai_generated: bool
    fit_line: str
    spec_problems: List[str]
    is_short: bool
    size_bytes: int
    decision_note: str
    created_at: datetime
    submitter: str
    link: str = ""


class ApprovalItemOut(SubmissionOut):
    thumbnail_url: str = ""
    frame_sheet_url: str = ""
    video_url: str = ""
    images: List[ImageOut] = []
    review: Optional[ReviewOut] = None
    draft_title: str = ""
    draft_description: str = ""
    draft_tags: List[str] = []
    draft_caption: str = ""
    publishing_error: str = ""
    upload_percent: int = 0
    # TikTok: the approved caption to paste in the app, and since when the
    # clip has waited in the drafts.
    post_caption: str = ""
    in_drafts_at: Optional[datetime] = None


class StatusOut(Schema):
    can_submit: bool
    can_approve: bool
    video_closed: str
    screenshots_closed: str
    clip_closed: str
    short_closed: str
    short_channels: List[str]
    daily_limit: int
    used_today: int
    credit_name: str
    terms_version: str
    terms_text: str


class CopyIn(Schema):
    title: str = ""
    description: str = ""
    tags: List[str] = []
    caption: str = ""
    # TikTok direct posts: the approver's choices (none preset).
    tiktok_privacy: str = ""
    tiktok_comment: bool = False
    tiktok_duet: bool = False
    tiktok_stitch: bool = False
    tiktok_brand_organic: bool = False
    tiktok_brand_content: bool = False


class NoteIn(Schema):
    note: str = ""


class PostedIn(Schema):
    url: str = ""


class DoneOut(Schema):
    id: int
    status: str


class SetupStepOut(Schema):
    key: str
    title: str
    done: bool
    detail: str
    checks: List[str] = []
    action_url: str = ""
    testable: bool = False


class SetupOut(Schema):
    steps: List[SetupStepOut]
    ready: bool
    youtube_redirect_url: str
    instagram_redirect_url: str
    tiktok_redirect_url: str
    cors_rules: List[dict]
    lifecycle_rules: List[dict]
    encryption_key_command: str
    youtube_discord_channel_id: str
    instagram_discord_channel_id: str
    tiktok_discord_channel_id: str
    news_discord_channel_id: str


class SetupTestOut(Schema):
    step: str
    ok: bool
    detail: str


class DiscordChannelsIn(Schema):
    youtube_channel_id: str = ""
    instagram_channel_id: str = ""
    tiktok_channel_id: str = ""
    news_channel_id: Optional[str] = None


# Stories ----------------------------------------------------------------------


class StoryChannelOut(ApprovalItemOut):
    scheduled_for: Optional[datetime] = None
    warnings: List[str] = []


class StoryHeadOut(Schema):
    id: int
    title: str
    origin_note: str
    origin_link: str
    source: str
    status: str
    proposed_for: Optional[datetime] = None
    discord_text: str
    discord_scheduled_for: Optional[datetime] = None
    discord_sent_at: Optional[datetime] = None
    private_first: bool
    human_touches: int
    sent_back_note: str
    created_at: datetime


class StoryOut(StoryHeadOut):
    channels: List[StoryChannelOut]


class StoryChannelIn(Schema):
    id: int
    include: bool = True
    scheduled_for: Optional[datetime] = None
    title: str = ""
    description: str = ""
    tags: List[str] = []
    caption: str = ""
    # TikTok direct posts: the approver's choices (none preset).
    tiktok_privacy: str = ""
    tiktok_comment: bool = False
    tiktok_duet: bool = False
    tiktok_stitch: bool = False
    tiktok_brand_organic: bool = False
    tiktok_brand_content: bool = False


class StoryDiscordIn(Schema):
    include: bool = False
    text: str = ""
    scheduled_for: Optional[datetime] = None


class StoryApproveIn(Schema):
    channels: List[StoryChannelIn] = []
    discord: Optional[StoryDiscordIn] = None
    private_first: bool = False


class StoryMoveIn(Schema):
    scheduled_for: datetime


class StoryDoneOut(Schema):
    id: int
    status: str


class ScheduleEntryOut(Schema):
    kind: str
    story_id: Optional[int] = None
    title: str
    at: datetime
    platforms: List[str]
    out: bool
    can_move: bool


class ScheduleDayOut(Schema):
    date: date
    entries: List[ScheduleEntryOut]


class ScheduleOut(Schema):
    start: date
    days: List[ScheduleDayOut]


class OutLinkOut(Schema):
    platform: str
    status: str
    status_label: str
    url: str
    at: Optional[datetime] = None


class OutStoryOut(StoryHeadOut):
    links: List[OutLinkOut]


class OutOut(Schema):
    attention: List[ApprovalItemOut]
    stories: List[OutStoryOut]


class TikTokCreatorOut(Schema):
    """What the approvals page shows before a direct TikTok post."""

    direct: bool
    problem: str = ""
    nickname: str = ""
    username: str = ""
    avatar_url: str = ""
    privacy_options: List[str] = []
    comment_disabled: bool = False
    duet_disabled: bool = False
    stitch_disabled: bool = False
    max_seconds: int = 0


class FootageFileOut(Schema):
    id: int
    name: str
    size: int
    status: str


class FootageUploadOut(Schema):
    part_bytes: int
    files: List[FootageFileOut]


class FootageLinksIn(Schema):
    redo: List[int] = []


class FootageHeldPart(Schema):
    number: int
    md5: str


class FootageSendPart(Schema):
    number: int
    size: int
    url: str


class FootageLinksOut(Schema):
    status: str
    held: List[FootageHeldPart]
    send: List[FootageSendPart]


class FootageFinishIn(Schema):
    md5s: List[str]


class FootageFinishOut(Schema):
    status: str
    redo: List[int]
