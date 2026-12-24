from django.contrib import admin

from idle_assets.models import PrivateAssets


@admin.register(PrivateAssets)
class PrivateAssetsAdmin(admin.ModelAdmin):
    """Only the pilot chooses this, on their Assets page. Deletable, or a
    user who chose it couldn't be deleted."""

    list_display = ("user", "since")
    list_select_related = ("user",)
    search_fields = ("user__username",)
    ordering = ("-since",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
