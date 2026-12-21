from django import forms
from django.conf import settings
from django.contrib import admin, messages

from eveonline.helpers.characters import user_primary_character

from .forms import DiscordChannelAdminForm
from .guilds import sync_discord_guilds
from .models import (
    DiscordChannel,
    DiscordChannelForwardingRule,
    DiscordGuild,
    DiscordRole,
    DiscordUser,
)
from .forwarding.matching import Event, Owner


@admin.register(DiscordUser)
class DiscordUserAdmin(admin.ModelAdmin):
    list_display = ("discord_tag", "nickname", "primary_eve_character", "id")
    search_fields = ("discord_tag", "nickname", "id")

    def primary_eve_character(self, obj):
        return user_primary_character(obj.user)


@admin.register(DiscordRole)
class DiscordRoleAdmin(admin.ModelAdmin):
    list_display = ("role_id", "name")
    search_fields = ("role_id", "name")


@admin.register(DiscordGuild)
class DiscordGuildAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "guild_id",
        "is_primary",
        "is_active",
        "last_seen_at",
        "updated_at",
    )
    list_filter = ("is_primary", "is_active")
    search_fields = ("name", "guild_id")
    readonly_fields = (
        "guild_id",
        "name",
        "is_primary",
        "is_active",
        "last_seen_at",
        "created_at",
        "updated_at",
    )
    actions = ("sync_guilds",)

    def has_add_permission(self, request):
        return False

    @admin.action(description="Sync guilds from Discord")
    def sync_guilds(self, request, queryset):
        del queryset
        try:
            count = sync_discord_guilds()
        except Exception as error:
            self.message_user(
                request,
                f"Failed to sync Discord guilds: {error}",
                level=messages.ERROR,
            )
            return
        self.message_user(
            request,
            f"Synced {count} guild(s) from Discord.",
            level=messages.SUCCESS,
        )


@admin.register(DiscordChannel)
class DiscordChannelAdmin(admin.ModelAdmin):
    form = DiscordChannelAdminForm
    list_display = (
        "name",
        "guild",
        "channel_type",
        "track_voice_activity",
        "hide_from_fleets",
        "receive_capital_pings",
        "receive_amarr_fleet_pings",
        "receive_lp_buyback",
        "receive_buyback",
        "receive_lp_conversion_alerts",
        "receive_recruiter_alerts",
        "channel_id",
        "updated_at",
    )
    list_filter = (
        "guild",
        "channel_type",
        "track_voice_activity",
        "hide_from_fleets",
        "receive_capital_pings",
        "receive_amarr_fleet_pings",
        "receive_lp_buyback",
        "receive_buyback",
        "receive_lp_conversion_alerts",
        "receive_recruiter_alerts",
    )
    search_fields = ("name", "channel_id", "guild__name")
    readonly_fields = (
        "channel_id",
        "name",
        "channel_type",
        "created_at",
        "updated_at",
    )

    def get_fields(self, request, obj=None):
        if obj:
            return (
                "guild",
                "channel_id",
                "name",
                "channel_type",
                "track_voice_activity",
                "hide_from_fleets",
                "receive_capital_pings",
                "receive_amarr_fleet_pings",
                "receive_lp_buyback",
                "receive_buyback",
                "receive_lp_conversion_alerts",
                "receive_recruiter_alerts",
                "created_at",
                "updated_at",
            )
        return (
            "discord_channel_pick",
            "track_voice_activity",
            "hide_from_fleets",
            "receive_capital_pings",
            "receive_amarr_fleet_pings",
            "receive_lp_buyback",
            "receive_buyback",
            "receive_lp_conversion_alerts",
            "receive_recruiter_alerts",
        )

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if (
            not change
            and not DiscordGuild.objects.filter(is_active=True).exists()
        ):
            messages.warning(
                request,
                "No active Discord guilds are synced yet. Run “Sync guilds from Discord”.",
            )


class ForwardingRuleForm(forms.ModelForm):
    """Any owner's rules can be made, changed and paused here; corporations
    and campaigns also set their own on their screens. The model says which
    rules can exist."""

    def clean(self):
        data = super().clean()
        channel = data.get("channel")
        if (
            channel
            and data.get("owner") == Owner.ALLIANCE
            and channel.guild.guild_id != settings.DISCORD_GUILD_ID
        ):
            raise forms.ValidationError(
                "The channel must be on the alliance server."
            )
        if data.get("audience") and data.get("event") == Event.FLEET_PING:
            if not data.get("campaign"):
                raise forms.ValidationError(
                    "Set an audience's ping channel on the fleet audience."
                )
        if channel:
            fields = {
                name: data.get(name)
                for name in (
                    "channel",
                    "event",
                    "owner",
                    "campaign",
                    "audience",
                    "tribe_group",
                )
            }
            others = DiscordChannelForwardingRule.objects.filter(
                rule_key=DiscordChannelForwardingRule(**fields).key()
            ).exclude(pk=self.instance.pk)
            if others.exists():
                raise forms.ValidationError("This rule already exists.")
        return data


@admin.register(DiscordChannelForwardingRule)
class DiscordChannelForwardingRuleAdmin(admin.ModelAdmin):
    """Rules of every owner are made and paused here (#3556)."""

    form = ForwardingRuleForm
    list_display = (
        "channel",
        "event",
        "owner",
        "corporation",
        "last_posted_at",
        "last_error",
    )
    list_filter = ("event", "owner")
    raw_id_fields = (
        "channel",
        "corporation",
        "campaign",
        "campaign_link",
        "audience",
        "tribe_group",
        "registered_by",
    )
    readonly_fields = ("registered_by", "last_posted_at", "last_error")

    def save_model(self, request, obj, form, change):
        obj.registered_by = obj.registered_by or request.user
        super().save_model(request, obj, form, change)
