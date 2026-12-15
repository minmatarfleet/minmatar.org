from datetime import timezone as dt_timezone

from django.contrib import admin
from django.db.models import F, OrderBy
from django.utils import timezone
from safedelete.admin import SafeDeleteAdmin, SafeDeleteAdminFilter

from campaigns.models import Campaign
from campaigns.services import structures as structure_service

from .forms import EveStructureTimerForm
from .models import (
    EveStructure,
    EveStructureTimer,
    EveStructurePing,
)


@admin.register(EveStructure)
class EveStructureAdmin(SafeDeleteAdmin):
    """Admin page for EveStructure"""

    field_to_highlight = "name"

    list_display = (
        "highlight_deleted_field",
        "system_name",
        "corporation",
        "type_name",
        "reinforced_time_display",
        "fuel_expires_days",
        "deleted",
    )
    list_filter = (
        SafeDeleteAdminFilter,
        "type_name",
        ("corporation", admin.RelatedOnlyFieldListFilter),
    )
    list_per_page = 50
    search_fields = ("name", "system_name", "corporation__name", "type_name")
    list_display_links = ("highlight_deleted_field", "system_name")
    readonly_fields = ("id", "system_id", "type_id")

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs.order_by(OrderBy(F("state_timer_end"), nulls_last=True))

    @admin.display(description="Reinforced time")
    def reinforced_time_display(self, obj):
        if obj.state_timer_end is None:
            return "—"
        dt = obj.state_timer_end
        if timezone.is_naive(dt):
            dt = timezone.make_aware(dt)
        utc = dt.astimezone(dt_timezone.utc)
        return f"{utc.strftime('%Y-%m-%d %H:%M')} UTC"

    @admin.display(description="Fuel (days)")
    def fuel_expires_days(self, obj):
        if obj.fuel_expires is None:
            return "—"
        delta = obj.fuel_expires - timezone.now()
        days = delta.days
        if days < 0:
            return "Expired"
        if days == 0:
            return "<1 day"
        return f"{days} day{'s' if days != 1 else ''}"


EveStructureAdmin.highlight_deleted_field.short_description = "Name"


@admin.register(EveStructureTimer)
class StructureTimerAdmin(admin.ModelAdmin):
    form = EveStructureTimerForm
    list_display = ("name", "state", "system_name", "timer", "campaign")
    search_fields = (
        "name",
        "system_name",
        "alliance_name",
        "corporation_name",
    )
    list_filter = ("state", "type")
    raw_id_fields = ("structure", "campaign", "created_by", "updated_by")

    def save_model(self, request, obj, form, change):
        """Keep campaign recon in sync when an operator sets timer.campaign.

        The public timer API already calls attach_timer; Django admin only
        wrote the FK, so structures never appeared on the campaign page.
        """
        super().save_model(request, obj, form, change)
        if not obj.campaign_id:
            return
        campaign = Campaign.objects.filter(id=obj.campaign_id).first()
        if campaign:
            structure_service.attach_timer(
                campaign, obj, created_by=request.user
            )


@admin.register(EveStructurePing)
class StructurePingAdmin(admin.ModelAdmin):
    """Admin page for structure pings"""

    list_display = (
        "id",
        "notification_id",
        "notification_type",
        "event_time",
        "structure_id",
        "reported_by",
        "discord_success",
    )
