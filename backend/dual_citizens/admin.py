from django.contrib import admin

from dual_citizens.models import DualCitizenFlag


@admin.register(DualCitizenFlag)
class DualCitizenFlagAdmin(admin.ModelAdmin):
    """Read only: flags are set and ended on the site, which tells the pilot."""

    list_display = (
        "user",
        "source",
        "flagged_by",
        "flagged_at",
        "character",
        "ending",
    )
    list_filter = ("source", "ending")
    list_select_related = ("user", "flagged_by", "character")
    search_fields = ("user__username", "character__character_name")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
