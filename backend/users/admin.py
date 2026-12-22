"""Custom admins for auth Group (deletion offboards the group and deletes its
Discord role) and User (deletion writes an audit entry, #3014)."""

from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin as BaseGroupAdmin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.models import Group, User
from django.core.exceptions import ObjectDoesNotExist

from audit.models import AuditEntry
from discord.client import DiscordClient

from .helpers import offboard_group
from .models import UserDesktopSettings, UserSignOut

discord = DiscordClient()


def delete_discord_role_for_group(group):
    """If this group has a linked Discord role, delete it on Discord."""
    try:
        discord_role = group.discord_group
        discord.delete_role(discord_role.role_id)
    except ObjectDoesNotExist:
        pass


# Unregister default Group admin so we can replace it with our custom delete behavior.
admin.site.unregister(Group)


@admin.register(Group)
class GroupAdmin(BaseGroupAdmin):
    """Group admin that deletes without m2m signal and deletes the Discord role."""

    def delete_model(self, request, obj):
        delete_discord_role_for_group(obj)
        self.log_deletion(request, obj, str(obj))
        offboard_group(obj.id)

    def delete_queryset(self, request, queryset):
        for obj in queryset:
            delete_discord_role_for_group(obj)
            self.log_deletion(request, obj, str(obj))
            offboard_group(obj.id)


def _audit_user_deletion(request, user):
    AuditEntry.objects.create(
        user=request.user,
        category="user_deleted",
        summary=f"User deleted in admin by {request.user.username}: {user.username}"[
            :255
        ],
    )


admin.site.unregister(User)


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    """Django's user admin; deleting writes a user_deleted audit entry, like
    self-deletion does. Django's own confirmation page lists what goes."""

    def delete_model(self, request, obj):
        _audit_user_deletion(request, obj)
        super().delete_model(request, obj)

    def delete_queryset(self, request, queryset):
        for user in queryset:
            _audit_user_deletion(request, user)
        super().delete_queryset(request, queryset)


@admin.register(UserDesktopSettings)
class UserDesktopSettingsAdmin(admin.ModelAdmin):
    list_display = ("user", "updated_at")
    search_fields = ("user__username",)
    readonly_fields = ("updated_at",)
    raw_id_fields = ("user",)


@admin.register(UserSignOut)
class UserSignOutAdmin(admin.ModelAdmin):
    """Sign a pilot out everywhere: their tokens issued before
    tokens_valid_after stop working."""

    list_display = ("user", "tokens_valid_after")
    search_fields = ("user__username",)
    raw_id_fields = ("user",)
