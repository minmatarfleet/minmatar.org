from django.contrib import admin

from achievements.models import PilotDeployment, PilotRoleCount, WeeklyTop


class ReadOnlyAdmin(admin.ModelAdmin):
    """Worked out by achievements.tasks, so nothing here is edited."""

    list_select_related = ("user",)
    search_fields = ("user__username",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(PilotDeployment)
class PilotDeploymentAdmin(ReadOnlyAdmin):
    list_display = ("deployment", "rank", "user", "days", "fleets", "kills")
    list_filter = ("deployment",)
    ordering = ("deployment", "rank")


@admin.register(PilotRoleCount)
class PilotRoleCountAdmin(ReadOnlyAdmin):
    list_display = ("user", "role", "fleets")
    list_filter = ("role",)


@admin.register(WeeklyTop)
class WeeklyTopAdmin(ReadOnlyAdmin):
    list_display = ("week_start", "code", "user", "value")
    list_filter = ("code",)
    date_hierarchy = "week_start"
