from django.contrib import admin

from idle_assets.models import PrivateAssets


@admin.register(PrivateAssets)
class PrivateAssetsAdmin(admin.ModelAdmin):
    """Read only: only the pilot chooses this, on their Assets page."""

    list_display = ("user", "since")
    list_select_related = ("user",)
    search_fields = ("user__username",)
    ordering = ("-since",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
