from django.contrib import admin, messages
from django import forms
from django.db.models import Sum
from django.utils.safestring import mark_safe
from eveuniverse.models import EveType

from .helpers import OUTSTANDING_STATUS, recalculate_outstanding
from .models import (
    EveFleetShipReimbursement,
    PodReimbursementProgram,
    PodReimbursementProgramAmount,
    ReimbursementAmountChange,
    ShipReimbursementProgram,
    ShipReimbursementProgramAmount,
)

SHIP_CATEGORY_NAME = "Ship"


@admin.action(
    description="Recalculate payout for selected pending SRP requests"
)
def recalculate_selected_amounts(modeladmin, request, queryset):
    ids = list(queryset.values_list("id", flat=True))
    updated = recalculate_outstanding(request.user, ids=ids)["updated"]
    skipped = len(ids) - updated
    modeladmin.message_user(
        request,
        f"Recalculated {updated} request(s)."
        + (
            f" Left {skipped} alone: only pending requests change."
            if skipped
            else ""
        ),
        messages.WARNING if skipped else messages.SUCCESS,
    )


@admin.action(description="Refresh ALL pending SRP requests")
def refresh_all_outstanding(modeladmin, request, queryset):
    updated = recalculate_outstanding(request.user)["updated"]
    modeladmin.message_user(
        request, f"Refreshed {updated} pending request(s).", messages.SUCCESS
    )


class AmountChangeInline(admin.TabularInline):
    """What a claim's amount was before each recalculation, and who did it."""

    model = ReimbursementAmountChange
    extra = 0
    can_delete = False
    fields = ("created_at", "old_amount", "new_amount", "changed_by")
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(EveFleetShipReimbursement)
class SrpAdmin(admin.ModelAdmin):
    """Admin page for SRP"""

    list_display = (
        "user__username",
        "fleet__created_by__username",
        "character_name",
        "ship_name",
        "killmail_id",
        "status",
        "amount",
    )
    search_fields = ("character_name", "ship_name", "killmail_id")
    list_filter = ["status"]
    actions = [recalculate_selected_amounts, refresh_all_outstanding]
    inlines = [AmountChangeInline]

    def changelist_view(self, request, extra_context=None):
        outstanding = EveFleetShipReimbursement.objects.filter(
            status=OUTSTANDING_STATUS
        )
        agg = outstanding.aggregate(total=Sum("amount"))
        extra_context = extra_context or {}
        extra_context["outstanding_count"] = outstanding.count()
        extra_context["outstanding_total"] = agg["total"] or 0
        return super().changelist_view(request, extra_context=extra_context)


class ShipReimbursementProgramAdminForm(forms.ModelForm):
    new_srp_value = forms.IntegerField(
        required=False,
        min_value=0,
        help_text="Enter a value and save to append a new price history row.",
        label="New SRP value",
    )

    class Meta:
        model = ShipReimbursementProgram
        fields = "__all__"


class ShipClassFilter(admin.SimpleListFilter):
    title = "Ship class"
    parameter_name = "ship_class"

    def lookups(self, request, model_admin):
        rows = (
            EveType.objects.filter(
                eve_group__eve_category__name=SHIP_CATEGORY_NAME
            )
            .exclude(eve_group__name__isnull=True)
            .values_list("eve_group__name", flat=True)
            .distinct()
            .order_by("eve_group__name")
        )
        return [(name, name) for name in rows if name]

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(eve_type__eve_group__name=self.value())
        return queryset


@admin.register(ShipReimbursementProgram)
class SrpValuesAdmin(admin.ModelAdmin):
    """Admin page for SRP ship values"""

    form = ShipReimbursementProgramAdminForm
    list_display = (
        "id",
        "eve_type",
        "ship_class",
        "fleet_role",
        "current_srp_value",
    )
    list_select_related = ("eve_type__eve_group__eve_category",)
    search_fields = ["eve_type__name", "=eve_type__id"]
    autocomplete_fields = ("eve_type",)
    list_filter = [ShipClassFilter, "fleet_role"]
    readonly_fields = ("current_srp_value", "price_history")
    fields = (
        "eve_type",
        "fleet_role",
        "current_srp_value",
        "new_srp_value",
        "price_history",
    )

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .filter(eve_type__eve_group__eve_category__name=SHIP_CATEGORY_NAME)
        )

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "eve_type":
            kwargs["queryset"] = EveType.objects.filter(
                eve_group__eve_category__name=SHIP_CATEGORY_NAME
            ).select_related("eve_group")
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    @admin.display(description="Ship Class")
    def ship_class(self, obj):
        return obj.eve_type.eve_group.name if obj.eve_type_id else ""

    @admin.display(description="Current SRP Value")
    def current_srp_value(self, obj):
        if not obj or not obj.pk:
            return None
        latest = obj.amounts.order_by("-created_at", "-id").first()
        return latest.srp_value if latest else None

    @admin.display(description="Price history")
    def price_history(self, obj):
        if not obj or not obj.pk:
            return "Save program first to see history."
        rows = obj.amounts.order_by("-created_at", "-id")[:25]
        if not rows:
            return "No history yet."
        lines = [
            f"{row.created_at:%Y-%m-%d %H:%M:%S} - {row.srp_value:,} ISK"
            for row in rows
        ]
        return mark_safe("<br>".join(lines))

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        new_srp_value = form.cleaned_data.get("new_srp_value")
        if new_srp_value is not None:
            ShipReimbursementProgramAmount.objects.create(
                program=obj,
                srp_value=new_srp_value,
            )


class PodReimbursementProgramAdminForm(forms.ModelForm):
    new_srp_value = forms.IntegerField(
        required=False,
        min_value=0,
        help_text="Enter a value and save to append a new price history row.",
        label="New SRP value",
    )

    class Meta:
        model = PodReimbursementProgram
        fields = "__all__"


@admin.register(PodReimbursementProgram)
class PodReimbursementProgramAdmin(admin.ModelAdmin):
    form = PodReimbursementProgramAdminForm
    list_display = (
        "id",
        "fitting_pod",
        "current_srp_value",
    )
    search_fields = ("fitting_pod__name",)
    autocomplete_fields = ("fitting_pod",)
    readonly_fields = ("current_srp_value", "price_history")
    fields = (
        "fitting_pod",
        "current_srp_value",
        "new_srp_value",
        "price_history",
    )

    @admin.display(description="Current SRP Value")
    def current_srp_value(self, obj):
        if not obj or not obj.pk:
            return None
        latest = obj.amounts.order_by("-created_at", "-id").first()
        return latest.srp_value if latest else None

    @admin.display(description="Price history")
    def price_history(self, obj):
        if not obj or not obj.pk:
            return "Save program first to see history."
        rows = obj.amounts.order_by("-created_at", "-id")[:25]
        if not rows:
            return "No history yet."
        lines = [
            f"{row.created_at:%Y-%m-%d %H:%M:%S} - {row.srp_value:,} ISK"
            for row in rows
        ]
        return mark_safe("<br>".join(lines))

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        new_srp_value = form.cleaned_data.get("new_srp_value")
        if new_srp_value is not None:
            PodReimbursementProgramAmount.objects.create(
                program=obj,
                srp_value=new_srp_value,
            )
