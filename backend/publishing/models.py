"""Member and agent media for the alliance's YouTube, Instagram and TikTok.

docs/media/member-uploads-design.md has the design; docs/media/README.md how
it runs. A submission's files live in a private B2 bucket only until the
post is public (or the submission is denied); the rows stay, so the site
still knows who made which post.
"""

from __future__ import annotations

from django.contrib.auth.models import User
from django.db import models
from django.utils import timezone


class SubmissionKind(models.TextChoices):
    VIDEO = "video", "Video (YouTube)"
    SCREENSHOTS = "screenshots", "Screenshots (Instagram)"
    CLIP = "clip", "Vertical clip (TikTok)"
    REEL = "reel", "Vertical clip (Instagram Reels)"


# One upload that goes out as a YouTube Short, a TikTok and a Reel (#3654).
SHORT = "short"
# Kinds whose file is one video.
MOVING_KINDS = (SubmissionKind.VIDEO, SubmissionKind.CLIP, SubmissionKind.REEL)


class SubmissionSource(models.TextChoices):
    MEMBER = "member", "Member upload"
    AGENT = "agent", "Agent draft"


class SubmissionStatus(models.TextChoices):
    UPLOADING = "uploading", "Uploading"
    CHECKING = "checking", "Checking"
    FAILED_CHECK = "failed_check", "Failed the spec check"
    WAITING = "waiting", "Waiting for approval"
    DENIED = "denied", "Denied"
    SCHEDULED = "scheduled", "Scheduled"
    PUBLISHING = "publishing", "Publishing"
    PRIVATE = "private", "Private on YouTube"
    DRAFTED = "drafted", "In TikTok drafts"
    PUBLISHED = "published", "Published"
    DISCARDED = "discarded", "Discarded"
    FAILED = "failed", "Publishing failed"


OPEN_STATUSES = (
    SubmissionStatus.UPLOADING,
    SubmissionStatus.CHECKING,
    SubmissionStatus.WAITING,
    SubmissionStatus.SCHEDULED,
    SubmissionStatus.PUBLISHING,
    SubmissionStatus.PRIVATE,
    SubmissionStatus.DRAFTED,
    SubmissionStatus.FAILED,
)


class Music(models.TextChoices):
    NONE = "none", "No music"
    EVE = "eve", "EVE's own audio"
    LICENSED = "licensed", "Outside music, licensed"


class StoryStatus(models.TextChoices):
    OPEN = "open", "To approve"
    APPROVED = "approved", "Approved"
    SENT_BACK = "sent_back", "Sent back"


class Story(models.Model):
    """One story and every channel's version of it: the submissions (YouTube,
    Instagram, TikTok) and a Discord #news announcement. One approval covers
    every channel and its time (docs/media/README.md, "Stories")."""

    title = models.CharField(max_length=200)
    origin_note = models.CharField(
        max_length=200,
        blank=True,
        help_text="Where the story came from, e.g. 'From the AAR, 13 Dec'.",
    )
    origin_link = models.URLField(blank=True)
    source = models.CharField(
        max_length=16,
        choices=SubmissionSource.choices,
        default=SubmissionSource.MEMBER,
    )
    created_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        help_text="The member, or the pilot whose agent drafted it.",
    )
    agent_key = models.ForeignKey(
        "agent_access.AgentKey",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    proposed_for = models.DateTimeField(
        null=True,
        blank=True,
        help_text="The agent's proposed time; channels without one use it.",
    )
    discord_text = models.CharField(max_length=1800, blank=True)
    discord_scheduled_for = models.DateTimeField(null=True, blank=True)
    discord_sent_at = models.DateTimeField(null=True, blank=True)
    private_first = models.BooleanField(
        default=False,
        help_text="Its video waits private for someone to press Make public.",
    )
    status = models.CharField(
        max_length=16,
        choices=StoryStatus.choices,
        default=StoryStatus.OPEN,
        db_index=True,
    )
    approved_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    sent_back_note = models.CharField(max_length=500, blank=True)
    sent_back_at = models.DateTimeField(null=True, blank=True)
    human_touches = models.PositiveSmallIntegerField(
        default=0,
        help_text=(
            "People's actions besides Approve or Send back: edits, moves, "
            "pull backs, Make public, Mark as posted, Try again."
        ),
    )
    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at", "id"]
        verbose_name_plural = "stories"

    def __str__(self):
        return str(self.title)


class Submission(models.Model):
    kind = models.CharField(max_length=16, choices=SubmissionKind.choices)
    story = models.ForeignKey(
        Story,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="submissions",
    )
    scheduled_for = models.DateTimeField(
        null=True,
        blank=True,
        db_index=True,
        help_text="When it goes out: proposed by the agent, set on approval.",
    )
    source = models.CharField(
        max_length=16,
        choices=SubmissionSource.choices,
        default=SubmissionSource.MEMBER,
    )
    submitter = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="media_submissions",
        help_text="The member who sent it, or the pilot whose agent did.",
    )
    agent_key = models.ForeignKey(
        "agent_access.AgentKey",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        help_text="The service key that drafted it, for agent drafts.",
    )
    title = models.CharField(max_length=100, blank=True)
    summary = models.CharField(max_length=500, blank=True)
    caption = models.CharField(max_length=2200, blank=True)
    chapters = models.TextField(blank=True)
    credit_name = models.CharField(max_length=100, blank=True)
    original_link = models.URLField(blank=True)
    music = models.CharField(
        max_length=16, choices=Music.choices, default=Music.NONE
    )
    music_source = models.CharField(max_length=300, blank=True)
    ai_generated = models.BooleanField(default=False)
    terms_version = models.CharField(max_length=16, blank=True)

    # Video: one object. Screenshots: SubmissionImage rows.
    object_key = models.CharField(max_length=200, blank=True)
    content_type = models.CharField(max_length=64, blank=True)
    size_bytes = models.BigIntegerField(default=0)
    checked_etag = models.CharField(
        max_length=128,
        blank=True,
        help_text="The file's ETag when it passed the check: publishing "
        "refuses a file that changed since.",
    )
    source_urls = models.JSONField(
        default=list,
        blank=True,
        help_text="Agent drafts: the links the media was fetched from.",
    )
    probe = models.JSONField(default=dict, blank=True)
    spec_problems = models.JSONField(default=list, blank=True)
    fit_line = models.CharField(max_length=200, blank=True)
    is_short = models.BooleanField(default=False)
    thumbnail_key = models.CharField(max_length=200, blank=True)
    frame_sheet_key = models.CharField(max_length=200, blank=True)

    status = models.CharField(
        max_length=16,
        choices=SubmissionStatus.choices,
        default=SubmissionStatus.UPLOADING,
        db_index=True,
    )
    decided_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.CharField(max_length=500, blank=True)
    auto_deny_warned_at = models.DateTimeField(null=True, blank=True)
    files_deleted_at = models.DateTimeField(null=True, blank=True)
    # Spec-check runs started; past MAX_CHECK_ATTEMPTS the check fails.
    check_attempts = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at", "id"]
        permissions = [
            (
                "approve_submission",
                "Approve, deny and publish media submissions",
            ),
            ("manage_setup", "Set up publishing (sign-ins, storage)"),
        ]

    def __str__(self):
        name = self.title or str(self.caption)[:40] or f"#{self.pk}"
        return f"{self.get_kind_display()}: {name}"

    @property
    def display_title(self) -> str:
        return self.title or str(self.caption)[:80] or f"Submission {self.pk}"


class SubmissionImage(models.Model):
    submission = models.ForeignKey(
        Submission, on_delete=models.CASCADE, related_name="images"
    )
    position = models.PositiveSmallIntegerField()
    original_key = models.CharField(max_length=200)
    rendered_key = models.CharField(max_length=200, blank=True)
    content_type = models.CharField(max_length=64, blank=True)
    size_bytes = models.BigIntegerField(default=0)
    width = models.PositiveIntegerField(default=0)
    height = models.PositiveIntegerField(default=0)
    rendered_width = models.PositiveIntegerField(default=0)
    rendered_height = models.PositiveIntegerField(default=0)
    rendered_size = models.PositiveIntegerField(default=0)
    alt_text = models.CharField(max_length=1000, blank=True)

    class Meta:
        ordering = ["submission", "position"]
        constraints = [
            models.UniqueConstraint(
                fields=["submission", "position"],
                name="publishing_image_position_unique",
            )
        ]


class Recommendation(models.TextChoices):
    APPROVE = "approve", "Approve"
    DENY = "deny", "Deny"
    NEEDS_CHANGES = "needs_changes", "Needs changes"


class AgentReview(models.Model):
    """An agent's (or a person's) review. It changes nothing public."""

    submission = models.ForeignKey(
        Submission, on_delete=models.CASCADE, related_name="reviews"
    )
    agent_key = models.ForeignKey(
        "agent_access.AgentKey",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    reviewer = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    recommendation = models.CharField(
        max_length=16, choices=Recommendation.choices
    )
    checklist = models.JSONField(default=dict, blank=True)
    notes = models.TextField(blank=True)
    title = models.CharField(max_length=100, blank=True)
    description = models.TextField(blank=True)
    tags = models.JSONField(default=list, blank=True)
    caption = models.CharField(max_length=2200, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at", "-id"]


class YouTubeStatus(models.TextChoices):
    UPLOADING = "uploading", "Uploading"
    PROCESSING = "processing", "Processing on YouTube"
    PRIVATE = "private", "Private, ready to check"
    PUBLIC = "public", "Public"
    DISCARDED = "discarded", "Discarded"
    FAILED = "failed", "Failed"


class PostStatsMixin(models.Model):
    """When a published post's numbers were last read (publishing.stats)."""

    stats_checked_at = models.DateTimeField(null=True, blank=True)
    stats_error = models.CharField(
        max_length=500,
        blank=True,
        default="",
        db_default="",
        help_text="Why the last read of its views, likes and comments failed.",
    )

    class Meta:
        abstract = True


class YouTubePost(PostStatsMixin):
    submission = models.OneToOneField(
        Submission, on_delete=models.CASCADE, related_name="youtube_post"
    )
    title = models.CharField(max_length=100)
    description = models.TextField(max_length=5000, blank=True)
    tags = models.JSONField(default=list, blank=True)
    contains_synthetic_media = models.BooleanField(default=False)
    approved_by = models.ForeignKey(
        User, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    approved_at = models.DateTimeField(default=timezone.now)
    # The resumable upload: a retry always continues this session.
    session_uri = models.TextField(blank=True)
    bytes_sent = models.BigIntegerField(default=0)
    total_bytes = models.BigIntegerField(default=0)
    video_id = models.CharField(max_length=32, blank=True)
    status = models.CharField(
        max_length=16,
        choices=YouTubeStatus.choices,
        default=YouTubeStatus.UPLOADING,
    )
    processing_status = models.CharField(max_length=32, blank=True)
    last_error = models.CharField(max_length=500, blank=True)
    attempts = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)
    made_public_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    made_public_at = models.DateTimeField(null=True, blank=True)
    publish_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Goes public by itself then; blank waits for Make public.",
    )

    @property
    def url(self) -> str:
        if not self.video_id:
            return ""
        return f"https://www.youtube.com/watch?v={self.video_id}"


class InstagramStatus(models.TextChoices):
    PENDING = "pending", "Waiting to post"
    CONTAINERS = "containers", "Containers made"
    PUBLISHED = "published", "Published"
    FAILED = "failed", "Failed"


class InstagramPost(PostStatsMixin):
    submission = models.OneToOneField(
        Submission, on_delete=models.CASCADE, related_name="instagram_post"
    )
    caption = models.CharField(max_length=2200)
    approved_by = models.ForeignKey(
        User, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    approved_at = models.DateTimeField(default=timezone.now)
    # Saved before publishing, so a retry publishes these, never new ones.
    container_ids = models.JSONField(default=list, blank=True)
    carousel_container_id = models.CharField(max_length=64, blank=True)
    containers_created_at = models.DateTimeField(null=True, blank=True)
    media_id = models.CharField(max_length=64, blank=True)
    permalink = models.URLField(blank=True)
    status = models.CharField(
        max_length=16,
        choices=InstagramStatus.choices,
        default=InstagramStatus.PENDING,
    )
    last_error = models.CharField(max_length=500, blank=True)
    attempts = models.PositiveIntegerField(default=0)
    published_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)


class TikTokStatus(models.TextChoices):
    UPLOADING = "uploading", "Uploading"
    PROCESSING = "processing", "Processing on TikTok"
    IN_DRAFTS = "in_drafts", "In TikTok drafts"
    AWAITING_LINK = "awaiting_link", "On TikTok, waiting for its link"
    POSTED = "posted", "Posted"
    DISCARDED = "discarded", "Not posted"
    FAILED = "failed", "Failed"


class TikTokPrivacy(models.TextChoices):
    """Who sees a direct post (TikTok's privacy_level)."""

    EVERYONE = "PUBLIC_TO_EVERYONE", "Everyone"
    FRIENDS = "MUTUAL_FOLLOW_FRIENDS", "Friends"
    FOLLOWERS = "FOLLOWER_OF_CREATOR", "Followers"
    ONLY_ME = "SELF_ONLY", "Only the account (private)"


class TikTokPost(models.Model):
    """A clip sent to the alliance TikTok: posted directly (`direct`) when
    PublishingSettings.tiktok_direct_post allows it, else sent to the
    account's drafts (the inbox upload), which the account holder posts from
    the TikTok app; TikTok doesn't say when, so a superuser pastes the post's
    link (`posted_url`). A private direct post waits the same way."""

    submission = models.OneToOneField(
        Submission, on_delete=models.CASCADE, related_name="tiktok_post"
    )
    caption = models.CharField(
        max_length=2200,
        help_text="The approved caption, copied into the app when posting.",
    )
    approved_by = models.ForeignKey(
        User, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    approved_at = models.DateTimeField(default=timezone.now)
    # The upload: saved before the first chunk, so a retry checks this
    # publish_id with TikTok before starting another.
    publish_id = models.CharField(max_length=64, blank=True)
    upload_url = models.CharField(max_length=512, blank=True)
    upload_started_at = models.DateTimeField(null=True, blank=True)
    chunk_size = models.BigIntegerField(default=0)
    bytes_sent = models.BigIntegerField(default=0)
    total_bytes = models.BigIntegerField(default=0)
    status = models.CharField(
        max_length=16,
        choices=TikTokStatus.choices,
        default=TikTokStatus.UPLOADING,
    )
    tiktok_status = models.CharField(max_length=32, blank=True)
    direct = models.BooleanField(
        default=False,
        help_text="Posted directly (video.publish), not sent to the drafts.",
    )
    # The approver's choices for a direct post (TikTok wants a person to
    # pick them, none preset); a draft upload ignores them.
    privacy_level = models.CharField(
        max_length=32, choices=TikTokPrivacy.choices, blank=True
    )
    allow_comment = models.BooleanField(default=False)
    allow_duet = models.BooleanField(default=False)
    allow_stitch = models.BooleanField(default=False)
    brand_organic = models.BooleanField(
        default=False, help_text="Promotes the account's own brand."
    )
    brand_content = models.BooleanField(
        default=False, help_text="A paid partnership (branded content)."
    )
    ai_label = models.BooleanField(
        default=False, help_text="Sent with TikTok's AI-generated label."
    )
    account_username = models.CharField(max_length=100, blank=True)
    drafts_reason = models.CharField(
        max_length=300,
        blank=True,
        help_text="Why direct posting was on but this went to the drafts.",
    )
    last_error = models.CharField(max_length=500, blank=True)
    attempts = models.PositiveIntegerField(default=0)
    uploaded_at = models.DateTimeField(
        null=True, blank=True, help_text="TikTok had every byte then."
    )
    in_drafts_at = models.DateTimeField(null=True, blank=True)
    stale_flagged_at = models.DateTimeField(null=True, blank=True)
    posted_url = models.URLField(blank=True)
    posted_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    posted_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)


class PostStats(models.Model):
    """A published post's numbers on one EVE day: a later read the same day
    replaces them. Empty means the platform didn't give that number, which
    is not the same as 0."""

    submission = models.ForeignKey(
        Submission, on_delete=models.CASCADE, related_name="stats"
    )
    day = models.DateField()
    views = models.PositiveBigIntegerField(null=True, blank=True)
    likes = models.PositiveBigIntegerField(null=True, blank=True)
    comments = models.PositiveBigIntegerField(null=True, blank=True)
    reach = models.PositiveBigIntegerField(
        null=True, blank=True, help_text="Instagram only."
    )
    saves = models.PositiveBigIntegerField(
        null=True, blank=True, help_text="Instagram only."
    )
    read_at = models.DateTimeField()

    class Meta:
        ordering = ["submission", "-day"]
        verbose_name_plural = "post stats"
        constraints = [
            models.UniqueConstraint(
                fields=["submission", "day"],
                name="publishing_post_stats_day_unique",
            )
        ]

    def __str__(self):
        return f"{self.submission_id} on {self.day}"


class Platform(models.TextChoices):
    YOUTUBE = "youtube", "YouTube"
    INSTAGRAM = "instagram", "Instagram"
    TIKTOK = "tiktok", "TikTok"


class PublishingCredential(models.Model):
    """The alliance's upload sign-in for one platform, encrypted at rest
    (publishing.crypto). Separate from the read-only creators link."""

    platform = models.CharField(
        max_length=16, choices=Platform.choices, unique=True
    )
    account_id = models.CharField(max_length=64)
    account_name = models.CharField(max_length=200, blank=True)
    access_token_encrypted = models.TextField(blank=True)
    refresh_token_encrypted = models.TextField(blank=True)
    token_expires_at = models.DateTimeField(null=True, blank=True)
    refresh_expires_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="TikTok: when the refresh token ends and it is linked again.",
    )
    scopes = models.JSONField(default=list, blank=True)
    linked_by = models.ForeignKey(
        User, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    linked_at = models.DateTimeField(default=timezone.now)
    last_ok_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=500, blank=True)
    last_error_at = models.DateTimeField(null=True, blank=True)
    # Reading post stats is kept apart from last_error: posting still works
    # when only the numbers can't be read.
    stats_read_at = models.DateTimeField(null=True, blank=True)
    stats_error = models.CharField(
        max_length=500, blank=True, default="", db_default=""
    )
    insights_granted = models.BooleanField(
        null=True,
        blank=True,
        help_text="Instagram: whether the sign-in may read views, reach and "
        "saves. Empty until the first read.",
    )

    def __str__(self):
        return f"{self.get_platform_display()}: {self.account_name}"


DEFAULT_DESCRIPTION_TEMPLATE = (
    "{summary}\n\n"
    "Created by {credit} for Minmatar Fleet{original}\n\n"
    "{chapters}"
    "Join us: {site}\n\n"
    "{hashtags}\n\n"
    "{notice}"
)
DEFAULT_CAPTION_TEMPLATE = (
    "{caption}\n\n"
    "Shot by {credit} for Minmatar Fleet{ai}\n"
    "Join us: link in bio\n\n"
    "{hashtags}\n\n"
    "{notice}"
)
DEFAULT_NOTICE = (
    "Fan-made content by {credit} for Minmatar Fleet. Not affiliated with or "
    "endorsed by Fenris Creations. EVE Online® is a trademark of Fenris "
    "Creations."
)
TERMS_VERSION = "2026-12-17"
TERMS_TEXT = (
    "You assign to Minmatar Fleet all your rights in this video or these "
    "screenshots (your edit, composition, framing, commentary and any "
    "original music), and we'll credit you as {credit} when we post it. EVE "
    "Online footage and assets belong to Fenris Creations and are used under "
    "its Content Creation Terms. You confirm you made this, that its music is "
    "yours, EVE's, or licensed for this use, and that nothing in it breaks "
    "OPSEC."
)


class PublishingSettings(models.Model):
    """One row (pk=1): channels, templates and limits superusers change."""

    instagram_discord_channel_id = models.CharField(
        max_length=32,
        blank=True,
        help_text="Where new Instagram posts are announced. Blank: not shared.",
    )
    tiktok_discord_channel_id = models.CharField(
        max_length=32,
        blank=True,
        help_text="Where new TikTok posts are announced. Blank: not shared.",
    )
    news_discord_channel_id = models.CharField(
        max_length=32,
        blank=True,
        help_text="Where stories' Discord versions post (#news). Blank: off.",
    )
    daily_submissions = models.PositiveSmallIntegerField(
        default=5, help_text="Per submitter, in a rolling 24 hours."
    )
    youtube_hashtags = models.CharField(
        max_length=300, default="#EVEOnline #Minmatar #FactionWarfare"
    )
    instagram_hashtags = models.CharField(
        max_length=300,
        default="#EVEOnline #Minmatar #FactionWarfare #EVEscreenshots",
    )
    tiktok_hashtags = models.CharField(
        max_length=300, default="#EVEOnline #Minmatar #gaming #pvp"
    )
    tiktok_direct_post = models.BooleanField(
        default=False,
        help_text=(
            "Post approved clips straight to TikTok instead of its drafts; "
            "the approver picks who sees each one. Needs TikTok linked again "
            "with video.publish; until TikTok's audit passes, posts can only "
            "be private. When TikTok refuses, the clip goes to the drafts."
        ),
    )
    description_template = models.TextField(
        default=DEFAULT_DESCRIPTION_TEMPLATE
    )
    caption_template = models.TextField(default=DEFAULT_CAPTION_TEMPLATE)
    notice = models.TextField(default=DEFAULT_NOTICE)
    arrivals_notified_at = models.DateTimeField(
        null=True,
        blank=True,
        editable=False,
        help_text="Superusers were last told about new arrivals then.",
    )

    class Meta:
        verbose_name = "Publishing settings"
        verbose_name_plural = "Publishing settings"

    def __str__(self):
        return "Publishing settings"

    @classmethod
    def get(cls) -> "PublishingSettings":
        row, _ = cls.objects.get_or_create(pk=1)
        return row


class SubmitterQuota(models.Model):
    """A row per submitter, locked while counting their last 24 hours, so
    two uploads at once can't both get past the limit."""

    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name="+"
    )


class FootageStatus(models.TextChoices):
    UPLOADING = "uploading", "Uploading"
    READY = "ready", "Ready"


class Footage(models.Model):
    """One original recording in the footage library's bucket
    (docs/media/footage-library.md). Nothing deletes these files."""

    batch = models.UUIDField(
        db_index=True,
        help_text="The upload it was last asked for in; its code names this.",
    )
    status = models.CharField(
        max_length=12,
        choices=FootageStatus.choices,
        default=FootageStatus.UPLOADING,
        db_index=True,
    )
    object_key = models.CharField(max_length=200, unique=True)
    # Backblaze's id for the upload in parts, until it is finished.
    upload_id = models.CharField(max_length=300, blank=True)
    # The checksum of each part of the stored file.
    part_md5s = models.JSONField(default=list, blank=True)
    file_name = models.CharField(
        max_length=300, help_text="Its path on the computer it came from."
    )
    content_type = models.CharField(max_length=64)
    size_bytes = models.BigIntegerField()
    recorded_by = models.CharField(
        max_length=100, blank=True, help_text="Credited on screen."
    )
    solar_system = models.CharField(max_length=64, blank=True)
    recorded_on = models.DateField(null=True, blank=True)
    description = models.TextField(blank=True)
    shows_interface = models.BooleanField(
        null=True, blank=True, help_text="Is the game's interface visible?"
    )
    tags = models.JSONField(default=list, blank=True)
    added_by = models.ForeignKey(
        User, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    agent_key = models.ForeignKey(
        "agent_access.AgentKey",
        null=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    created_at = models.DateTimeField(default=timezone.now)
    uploaded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-recorded_on", "-id"]
        verbose_name_plural = "Footage"

    def __str__(self):
        return str(self.file_name)
