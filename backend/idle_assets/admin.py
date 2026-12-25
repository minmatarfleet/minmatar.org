from django.contrib import admin
from django.db import transaction

from idle_assets.helpers.scopes import record
from idle_assets.models import (
    AssetAsk,
    AssetOrganizer,
    AssetsRecord,
    ExportContract,
    ExportOffer,
    PrivateAssets,
)


class SuperuserReadsAdmin(admin.ModelAdmin):
    """Read only, and only for superusers: a staff permission isn't enough
    to see whose assets these are. Deletable, or a user with a row couldn't
    be deleted."""

    def has_view_permission(self, request, obj=None):
        return request.user.is_active and request.user.is_superuser

    has_module_permission = has_view_permission
    has_delete_permission = has_view_permission

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(PrivateAssets)
class PrivateAssetsAdmin(SuperuserReadsAdmin):
    """Only the pilot chooses this, on their Assets page."""

    list_display = ("user", "since")
    list_select_related = ("user",)
    search_fields = ("user__username",)
    ordering = ("-since",)


@admin.register(AssetOrganizer)
class AssetOrganizerAdmin(SuperuserReadsAdmin):
    """Changed on the site (/assets/settings/), which records who did it."""

    list_display = ("user", "added_by", "added_at")
    list_select_related = ("user", "added_by")

    def delete_model(self, request, obj):
        self.delete_queryset(request, AssetOrganizer.objects.filter(pk=obj.pk))

    def delete_queryset(self, request, queryset):
        """Deleted here instead: still in the record."""
        names = list(queryset.values_list("user__username", flat=True))
        with transaction.atomic():
            queryset.delete()
            for name in names:
                record(
                    request.user,
                    AssetsRecord.Action.ORGANIZERS,
                    f"Removed {name}",
                )


@admin.register(AssetAsk)
class AssetAskAdmin(SuperuserReadsAdmin):
    list_display = ("created_at", "asked_by", "pilot", "type_name", "answer")
    list_select_related = ("asked_by", "pilot")
    list_filter = ("kind", "answer")


@admin.register(AssetsRecord)
class AssetsRecordAdmin(SuperuserReadsAdmin):
    list_display = ("at", "by", "action", "what")
    list_select_related = ("by",)
    list_filter = ("action",)
    search_fields = ("by__username", "what")

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ExportOffer)
class ExportOfferAdmin(SuperuserReadsAdmin):
    list_display = ("created_at", "hauler", "percent", "until", "stopped_at")
    list_select_related = ("hauler",)


@admin.register(ExportContract)
class ExportContractAdmin(SuperuserReadsAdmin):
    list_display = ("invite", "character", "price")
    list_select_related = ("invite", "character")
