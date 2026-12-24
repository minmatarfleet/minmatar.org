import logging

from django.contrib import admin, messages
from django.utils import timezone

from . import oauth
from .keys import assign_new_key
from .models import (
    AgentAreaSwitch,
    AgentChange,
    AgentGrant,
    AgentPilotCall,
    AgentPilotSettings,
    AgentDiscordCall,
    AgentDiscordPostTarget,
    AgentDiscordReadBlock,
    AgentDiscordSettings,
    AgentEsiCall,
    AgentEsiCharacter,
    AgentEsiSettings,
    AgentKey,
    AgentMediaCall,
    AgentMediaSettings,
    AgentRedditCall,
    AgentRedditSettings,
)

logger = logging.getLogger(__name__)


@admin.register(AgentKey)
class AgentKeyAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "key_prefix",
        "can_write",
        "can_send_dms",
        "can_use_esi",
        "can_review_media",
        "esi_all_characters",
        "active",
        "expires_at",
        "last_used_at",
        "last_used_ip",
    )
    readonly_fields = (
        "key_prefix",
        "created_by",
        "created_at",
        "revoked_at",
        "last_used_at",
        "last_used_ip",
    )
    actions = ("revoke",)

    @admin.display(boolean=True)
    def active(self, obj):
        return obj.is_active

    def save_model(self, request, obj, form, change):
        if not change:
            raw = assign_new_key(obj)
            obj.created_by = request.user
            super().save_model(request, obj, form, change)
            messages.warning(
                request,
                f"New agent key (shown once, copy it now): {raw}",
            )
            return
        super().save_model(request, obj, form, change)

    @admin.action(description="Revoke selected keys")
    def revoke(self, request, queryset):
        count = queryset.filter(revoked_at__isnull=True).update(
            revoked_at=timezone.now()
        )
        messages.success(request, f"Revoked {count} key(s).")


@admin.register(AgentDiscordSettings)
class AgentDiscordSettingsAdmin(admin.ModelAdmin):
    list_display = (
        "__str__",
        "enabled",
        "writes_enabled",
        "writes_per_minute",
        "writes_per_day",
    )

    def has_add_permission(self, request):
        return not AgentDiscordSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AgentDiscordPostTarget)
class AgentDiscordPostTargetAdmin(admin.ModelAdmin):
    list_display = ("guild_id", "channel_id", "include_threads", "note")
    search_fields = ("guild_id", "channel_id", "note")


@admin.register(AgentDiscordReadBlock)
class AgentDiscordReadBlockAdmin(admin.ModelAdmin):
    list_display = ("guild_id", "channel_id", "note")
    search_fields = ("guild_id", "channel_id", "note")


@admin.register(AgentDiscordCall)
class AgentDiscordCallAdmin(admin.ModelAdmin):
    list_display = (
        "created_at",
        "key",
        "tool",
        "is_write",
        "ok",
        "guild_id",
        "channel_id",
        "error",
        "ip",
    )
    list_filter = ("tool", "is_write", "ok", "key")
    search_fields = ("guild_id", "channel_id", "error")
    date_hierarchy = "created_at"
    list_select_related = ("key",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(AgentEsiSettings)
class AgentEsiSettingsAdmin(admin.ModelAdmin):
    list_display = (
        "__str__",
        "enabled",
        "calls_per_minute",
        "calls_per_day",
    )

    def has_add_permission(self, request):
        return not AgentEsiSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AgentEsiCharacter)
class AgentEsiCharacterAdmin(admin.ModelAdmin):
    list_display = (
        "character_id",
        "character_name",
        "key",
        "note",
        "expires_at",
        "created_by",
        "created_at",
    )
    list_filter = ("key",)
    search_fields = ("character_id", "note")
    readonly_fields = ("created_by", "created_at")
    list_select_related = ("key",)

    @admin.display(description="Character")
    def character_name(self, obj):
        # pylint: disable=import-outside-toplevel
        from eveonline.models import EveCharacter

        character = EveCharacter.objects.filter(
            character_id=obj.character_id
        ).first()
        return character.character_name if character else "-"

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(AgentEsiCall)
class AgentEsiCallAdmin(admin.ModelAdmin):
    list_display = (
        "created_at",
        "key",
        "tool",
        "character_id",
        "method",
        "path",
        "esi_status",
        "ok",
        "error",
        "ip",
    )
    list_filter = ("tool", "ok", "key")
    search_fields = ("character_id", "path", "error")
    date_hierarchy = "created_at"
    list_select_related = ("key",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(AgentRedditSettings)
class AgentRedditSettingsAdmin(admin.ModelAdmin):
    list_display = (
        "__str__",
        "enabled",
        "calls_per_minute",
        "calls_per_day",
    )

    def has_add_permission(self, request):
        return not AgentRedditSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AgentRedditCall)
class AgentRedditCallAdmin(admin.ModelAdmin):
    list_display = (
        "created_at",
        "key",
        "tool",
        "subreddit",
        "path",
        "reddit_status",
        "ok",
        "error",
        "ip",
    )
    list_filter = ("tool", "ok", "subreddit", "key")
    search_fields = ("path", "error")
    date_hierarchy = "created_at"
    list_select_related = ("key",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(AgentMediaSettings)
class AgentMediaSettingsAdmin(admin.ModelAdmin):
    list_display = (
        "__str__",
        "enabled",
        "writes_enabled",
        "calls_per_minute",
    )

    def has_add_permission(self, request):
        return not AgentMediaSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AgentMediaCall)
class AgentMediaCallAdmin(admin.ModelAdmin):
    list_display = (
        "created_at",
        "key",
        "tool",
        "is_write",
        "submission_id",
        "ok",
        "error",
        "ip",
    )
    list_filter = ("tool", "ok", "is_write", "key")
    search_fields = ("error",)
    date_hierarchy = "created_at"
    list_select_related = ("key",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(AgentPilotSettings)
class AgentPilotSettingsAdmin(admin.ModelAdmin):
    list_display = (
        "__str__",
        "enabled",
        "admin_enabled",
        "calls_per_minute",
        "calls_per_day",
        "changes_per_day",
        "refusals_to_revoke",
        "allow_loopback_redirects",
    )

    def has_add_permission(self, request):
        return not AgentPilotSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if "allowed_redirect_uris" in form.changed_data:
            # Who changed which callbacks is also in the admin history.
            logger.warning(
                "Agent sign-in callbacks changed by %s: %s",
                request.user.username,
                obj.redirect_uri_list,
            )
        if not obj.admin_enabled:
            count = oauth.revoke_admin_grants("admin sign-ins switched off")
            if count:
                messages.warning(request, f"Revoked {count} admin sign-ins.")


@admin.register(AgentAreaSwitch)
class AgentAreaSwitchAdmin(admin.ModelAdmin):
    """One row for each area, made by a migration: only the switch changes."""

    list_display = ("area", "enabled", "changes")
    list_editable = ("enabled", "changes")
    readonly_fields = ("area",)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AgentChange)
class AgentChangeAdmin(admin.ModelAdmin):
    """What pilots' assistants previewed and saved. Read-only."""

    list_display = (
        "created_at",
        "user",
        "tool",
        "action",
        "target",
        "before",
        "after",
        "status",
    )
    list_filter = ("status", "tool", "action")
    search_fields = ("user__username", "target", "reason")
    date_hierarchy = "created_at"
    list_select_related = ("user",)
    exclude = ("code_hash",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AgentGrant)
class AgentGrantAdmin(admin.ModelAdmin):
    """Pilot sign-ins. Revoke here; nothing else is editable."""

    list_display = (
        "created_at",
        "user",
        "client",
        "scope",
        "created_ip",
        "expires_at",
        "revoked_at",
        "revoke_reason",
        "last_used_at",
    )
    list_filter = ("scope", ("revoked_at", admin.EmptyFieldListFilter))
    search_fields = ("user__username", "created_ip", "client__name")
    list_select_related = ("user", "client")
    actions = ("revoke", "revoke_all_for_these_pilots")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        # Revoke instead: the row is the record of the sign-in.
        return False

    @admin.action(description="Revoke the selected sign-ins")
    def revoke(self, request, queryset):
        for grant in queryset:
            oauth.revoke_grant(grant, f"revoked by {request.user.username}")
        messages.success(request, f"Revoked {queryset.count()} sign-ins.")

    @admin.action(description="Revoke every sign-in of these pilots")
    def revoke_all_for_these_pilots(self, request, queryset):
        total = 0
        for user in {grant.user for grant in queryset}:
            total += oauth.revoke_all_for_user(
                user, f"revoked by {request.user.username}"
            )
        messages.success(request, f"Revoked {total} sign-ins.")


@admin.register(AgentPilotCall)
class AgentPilotCallAdmin(admin.ModelAdmin):
    list_display = (
        "created_at",
        "user",
        "tool",
        "ok",
        "refused",
        "error",
        "ip",
    )
    list_filter = ("tool", "ok", "refused")
    search_fields = ("user__username", "error", "ip")
    date_hierarchy = "created_at"
    list_select_related = ("user",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
