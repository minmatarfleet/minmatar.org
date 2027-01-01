"""Django admin for publishing: read-mostly. Decisions happen on the site
(/media/approvals/), linking on /media/setup/; tokens are never shown."""

from django.contrib import admin

from publishing.models import (
    AgentReview,
    Footage,
    InstagramPost,
    PostStats,
    PublishingCredential,
    PublishingSettings,
    Submission,
    SubmissionImage,
    TikTokPost,
    YouTubePost,
)


class SubmissionImageInline(admin.TabularInline):
    model = SubmissionImage
    extra = 0
    can_delete = False
    readonly_fields = (
        "position",
        "original_key",
        "rendered_key",
        "width",
        "height",
        "rendered_size",
        "alt_text",
    )
    fields = readonly_fields


@admin.register(Submission)
class SubmissionAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "kind",
        "source",
        "status",
        "submitter",
        "title",
        "created_at",
        "decided_by",
    )
    list_filter = ("kind", "source", "status")
    search_fields = ("title", "caption", "credit_name", "submitter__username")
    date_hierarchy = "created_at"
    inlines = (SubmissionImageInline,)
    list_select_related = ("submitter", "decided_by")

    def has_add_permission(self, request):
        return False

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in self.model._meta.fields]


@admin.register(AgentReview)
class AgentReviewAdmin(admin.ModelAdmin):
    list_display = (
        "submission",
        "recommendation",
        "agent_key",
        "reviewer",
        "created_at",
    )
    list_filter = ("recommendation",)

    def has_add_permission(self, request):
        return False


@admin.register(YouTubePost)
class YouTubePostAdmin(admin.ModelAdmin):
    list_display = (
        "submission",
        "status",
        "video_id",
        "bytes_sent",
        "total_bytes",
        "updated_at",
    )
    list_filter = ("status",)
    exclude = ("session_uri",)

    def has_add_permission(self, request):
        return False


@admin.register(InstagramPost)
class InstagramPostAdmin(admin.ModelAdmin):
    list_display = (
        "submission",
        "status",
        "media_id",
        "permalink",
        "published_at",
    )
    list_filter = ("status",)

    def has_add_permission(self, request):
        return False


@admin.register(PostStats)
class PostStatsAdmin(admin.ModelAdmin):
    list_display = (
        "submission",
        "day",
        "views",
        "likes",
        "comments",
        "reach",
        "saves",
    )
    list_filter = ("submission__kind",)
    list_select_related = ("submission",)
    date_hierarchy = "day"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(TikTokPost)
class TikTokPostAdmin(admin.ModelAdmin):
    list_display = (
        "submission",
        "status",
        "direct",
        "tiktok_status",
        "in_drafts_at",
        "posted_url",
    )
    list_filter = ("status", "direct")
    exclude = ("upload_url",)

    def has_add_permission(self, request):
        return False


@admin.register(PublishingCredential)
class PublishingCredentialAdmin(admin.ModelAdmin):
    list_display = (
        "platform",
        "account_name",
        "account_id",
        "linked_by",
        "linked_at",
        "last_ok_at",
        "last_error",
    )
    exclude = ("access_token_encrypted", "refresh_token_encrypted")
    readonly_fields = (
        "platform",
        "account_id",
        "account_name",
        "token_expires_at",
        "refresh_expires_at",
        "scopes",
        "linked_by",
        "linked_at",
        "last_ok_at",
        "last_error",
        "last_error_at",
        "stats_read_at",
        "stats_error",
        "insights_granted",
    )

    def has_add_permission(self, request):
        return False


@admin.register(PublishingSettings)
class PublishingSettingsAdmin(admin.ModelAdmin):
    list_display = (
        "__str__",
        "daily_submissions",
        "instagram_discord_channel_id",
    )

    def has_add_permission(self, request):
        return not PublishingSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Footage)
class FootageAdmin(admin.ModelAdmin):
    """Read-only: deleting a row would leave its file with no record."""

    list_display = (
        "id",
        "file_name",
        "status",
        "recorded_by",
        "solar_system",
        "recorded_on",
        "added_by",
    )
    list_filter = ("status",)
    search_fields = ("file_name", "recorded_by", "solar_system", "description")
    list_select_related = ("added_by",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
