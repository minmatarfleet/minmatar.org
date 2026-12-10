from typing import List, Optional
from datetime import datetime
from django.contrib import admin, messages

from .models import (
    EveFleet,
    EveFleetAudience,
    EveFleetInstance,
    EveFleetInstanceMember,
    EveFleetInstanceMemberImplantSnapshot,
    EveFleetFitting,
    EveFleetInstanceMemberShipSnapshot,
    EveFleetFittingRefit,
    EveFleetMiningSegment,
    EveFleetRoleVolunteer,
    EveFleetShipVolunteer,
    FleetVoiceOption,
    NpsiEventSource,
    NpsiExternalEvent,
)

_HIDDEN_FLEETS_INDEX_MODELS = {
    "evefleetinstance",
    "evefleetinstancemember",
    "evefleetinstancememberimplantsnapshot",
    "evefleetinstancemembershipsnapshot",
    "evefleetminingsegment",
}


class FleetMemberInline(admin.TabularInline):
    model = EveFleetInstanceMember
    extra = 0
    can_delete = False
    show_change_link = True
    verbose_name = "Pilot"
    verbose_name_plural = "Pilots in this session"
    readonly_fields = (
        "character_name",
        "character_id",
        "role",
        "role_name",
        "ship_name",
        "solar_system_name",
        "join_time",
    )
    fields = readonly_fields

    def has_add_permission(self, request, obj=None):
        return False


class FleetMemberImplantSnapshotInline(admin.TabularInline):
    model = EveFleetInstanceMemberImplantSnapshot
    extra = 0
    fields = ("implants", "estimated_value_isk", "created_at")
    readonly_fields = ("implants", "estimated_value_isk", "created_at")
    can_delete = False
    show_change_link = True
    max_num = 50
    verbose_name = "Implant snapshot"
    verbose_name_plural = "Implant snapshots"

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


class FleetMemberShipSnapshotInline(admin.TabularInline):
    model = EveFleetInstanceMemberShipSnapshot
    extra = 0
    fields = (
        "ship_type_id",
        "ship_name",
        "solar_system_id",
        "solar_system_name",
        "created_at",
    )
    readonly_fields = fields
    can_delete = False
    show_change_link = True
    max_num = 50
    verbose_name = "Ship snapshot"
    verbose_name_plural = "Ship snapshots"

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


class FleetInstanceInline(admin.TabularInline):
    model = EveFleetInstance
    extra = 0
    can_delete = False
    show_change_link = True
    verbose_name = "Tracking session"
    verbose_name_plural = "In-game tracking sessions"
    readonly_fields = (
        "id",
        "start_time",
        "end_time",
        "boss_id",
        "is_free_move",
        "is_registered",
        "last_updated",
    )
    fields = readonly_fields

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(EveFleetInstance)
class EveFleetInstanceAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "eve_fleet",
        "start_time",
        "end_time",
        "boss_id",
        "last_updated",
    )
    list_filter = ("is_registered", "is_free_move")
    search_fields = ("id", "eve_fleet__description", "eve_fleet__objective")
    readonly_fields = (
        "id",
        "eve_fleet",
        "start_time",
        "end_time",
        "is_free_move",
        "is_registered",
        "motd",
        "boss_id",
        "last_updated",
        "created_at",
    )
    inlines = [FleetMemberInline]
    date_hierarchy = "start_time"

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class FleetRoleVolunteerInline(admin.TabularInline):
    model = EveFleetRoleVolunteer
    extra = 0
    fields = (
        "character_name",
        "character_id",
        "role",
        "subtype",
        "solar_system_name",
        "solar_system_id",
    )
    verbose_name = "Role volunteer"
    verbose_name_plural = "Role volunteers"


class FleetFittingInline(admin.TabularInline):
    model = EveFleetFitting
    extra = 0
    autocomplete_fields = ("fitting",)
    fields = (
        "role",
        "order",
        "fitting",
        "name",
        "ship_id",
        "eft_format",
        "esi_fitting_id",
    )
    readonly_fields = ("esi_fitting_id",)
    verbose_name = "Fleet fitting"
    verbose_name_plural = "Fleet fittings (makeshift doctrine / manual fits)"


class FleetShipVolunteerInline(admin.TabularInline):
    model = EveFleetShipVolunteer
    extra = 0
    autocomplete_fields = ("fitting",)
    raw_id_fields = ("fleet_fitting",)
    fields = (
        "character_name",
        "character_id",
        "fitting",
        "fleet_fitting",
        "ship_type_id",
        "ship_name",
        "bursts",
        "solar_system_name",
        "solar_system_id",
    )
    verbose_name = "Ship volunteer"
    verbose_name_plural = "Ship volunteers"


class FleetRefitInline(admin.TabularInline):
    model = EveFleetFittingRefit
    extra = 0
    autocomplete_fields = ("fitting",)
    raw_id_fields = ("refit", "fleet_fitting")
    fields = (
        "fitting",
        "fleet_fitting",
        "refit",
        "name",
        "cargo_modules",
        "notes",
        "esi_fitting_id",
    )
    readonly_fields = ("esi_fitting_id",)
    verbose_name = "Refit"
    verbose_name_plural = "Refits (cargo to carry)"


# The batch pages zKill by month for its fleets' groups, so one click is
# bounded.
BACKFILL_LIMIT = 50


@admin.action(
    description="Re-run fleet history backfill", permissions=["change"]
)
def backfill_fleet_history_action(modeladmin, request, queryset):
    """Queue one fleet history backfill (``backfill_fleet_history``) for the
    picked fleets: the fix for a wrong kills card or fight timeline, instead
    of editing it.  Live fleets, fleets that ended under two hours ago (the
    tick still settles them), untracked ones and types without a history
    are skipped."""
    # pylint: disable=import-outside-toplevel
    from fleets.helpers.fights.backfill import rebuildable_fleets
    from fleets.tasks import backfill_fleet_history

    picked = list(queryset.values_list("id", flat=True)[: BACKFILL_LIMIT + 1])
    truncated = len(picked) > BACKFILL_LIMIT
    picked = picked[:BACKFILL_LIMIT]
    fleet_ids = sorted(fleet.id for fleet in rebuildable_fleets(picked))
    if fleet_ids:
        backfill_fleet_history.delay(fleet_ids)
    message = f"Queued the history backfill for {len(fleet_ids)} fleet(s)" + (
        f" (of the first {BACKFILL_LIMIT} selected)." if truncated else "."
    )
    skipped = len(picked) - len(fleet_ids)
    if skipped:
        message += (
            f" Skipped {skipped}: live, ended under two hours ago, not"
            " tracked, or a type without a history."
        )
    modeladmin.message_user(
        request,
        message,
        messages.SUCCESS if fleet_ids else messages.WARNING,
    )


@admin.register(EveFleet)
class FleetAdmin(admin.ModelAdmin):
    """Custom admin model for EveFleet entities"""

    date_hierarchy = "start_time"
    list_display = [
        "start_time",
        "status",
        "objective",
        "description",
        "created_by__username",
    ]
    list_filter = ["status"]
    search_fields = ["description", "objective"]
    actions = [backfill_fleet_history_action]
    readonly_fields = (
        "id",
        "end_time",
        "boss",
        "members",
        "updated",
    )
    inlines = [
        FleetInstanceInline,
        FleetFittingInline,
        FleetRoleVolunteerInline,
        FleetShipVolunteerInline,
        FleetRefitInline,
    ]

    def end_time(self, instance) -> Optional[datetime]:
        efi = EveFleetInstance.objects.filter(eve_fleet=instance).first()
        if efi:
            return efi.end_time
        return None

    def boss(self, instance) -> Optional[int]:
        efi = EveFleetInstance.objects.filter(eve_fleet=instance).first()
        if efi:
            return efi.boss_id
        return None

    def updated(self, instance) -> Optional[datetime]:
        efi = EveFleetInstance.objects.filter(eve_fleet=instance).first()
        if efi:
            return efi.last_updated
        return None

    def members(self, instance) -> List[str]:
        members = []
        efi = EveFleetInstance.objects.filter(eve_fleet=instance).first()
        if efi:
            for member in EveFleetInstanceMember.objects.filter(
                eve_fleet_instance=efi
            ):
                members.append(
                    f"{member.character_name} ({member.character_id})"
                )
        return members


admin.site.register(EveFleetAudience)


@admin.register(FleetVoiceOption)
class FleetVoiceOptionAdmin(admin.ModelAdmin):
    """Where fleets talk. Switch Mumble on here at go-live."""

    list_display = ("name", "kind", "is_default", "is_active", "order")
    list_editable = ("is_default", "is_active", "order")
    list_filter = ("kind", "is_active")


@admin.register(NpsiEventSource)
class NpsiEventSourceAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "fc_character_name",
        "default_audience",
        "enabled",
        "updated_at",
    )
    list_filter = ("enabled",)
    search_fields = ("name", "fc_character_name", "feed_url")


@admin.register(NpsiExternalEvent)
class NpsiExternalEventAdmin(admin.ModelAdmin):
    list_display = (
        "summary",
        "source",
        "start_time",
        "character_name",
        "status",
        "eve_fleet",
    )
    list_filter = ("status", "source")
    search_fields = ("summary", "character_name", "fingerprint")
    readonly_fields = (
        "fingerprint",
        "created_at",
        "updated_at",
        "discord_channel_id",
        "discord_message_id",
    )
    date_hierarchy = "start_time"


@admin.register(EveFleetInstanceMember)
class EveFleetInstanceMemberAdmin(admin.ModelAdmin):
    list_display = (
        "character_name",
        "character_id",
        "eve_fleet_instance",
        "ship_name",
        "solar_system_name",
        "role_name",
        "join_time",
    )
    list_filter = ("role_name",)
    search_fields = ("character_name", "character_id", "ship_name")
    readonly_fields = (
        "eve_fleet_instance",
        "character_id",
        "character_name",
        "join_time",
        "role",
        "role_name",
        "ship_type_id",
        "ship_name",
        "solar_system_id",
        "solar_system_name",
        "squad_id",
        "station_id",
        "takes_fleet_warp",
        "wing_id",
        "created_at",
        "updated_at",
    )
    inlines = [
        FleetMemberImplantSnapshotInline,
        FleetMemberShipSnapshotInline,
    ]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


def _filter_fleet_sidebar_models(app_list):
    for app in app_list:
        if app["app_label"] == "fleets" or app.get("name") == "Alliance":
            app["models"] = [
                model
                for model in app["models"]
                if model["object_name"].lower()
                not in _HIDDEN_FLEETS_INDEX_MODELS
            ]
    return app_list


def _fleets_get_app_list(request, app_label=None):
    """Hide fleet instance models from the admin sidebar; manage them on Eve fleets."""
    app_list = fleets_previous_get_app_list(request, app_label)
    return _filter_fleet_sidebar_models(app_list)


fleets_previous_get_app_list = admin.site.get_app_list
admin.site.get_app_list = _fleets_get_app_list


@admin.register(EveFleetMiningSegment)
class EveFleetMiningSegmentAdmin(admin.ModelAdmin):
    """Mining fleet ledger readings, for debugging (read only)."""

    list_display = (
        "id",
        "member",
        "status",
        "started_at",
        "ended_at",
        "since_date",
        "latest_read_at",
    )
    list_filter = ("status",)
    search_fields = ("member__character_name", "member__character_id")
    raw_id_fields = ("member",)
