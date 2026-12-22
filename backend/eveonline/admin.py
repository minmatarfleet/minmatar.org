from django.contrib import admin
from django.contrib import messages
from django import forms
from django.db.models import F, Q
from django.http import HttpResponseRedirect
from django.urls import NoReverseMatch, path, reverse
from django.utils.html import format_html_join

from safedelete.admin import SafeDeleteAdmin, SafeDeleteAdminFilter

from fittings.models import FittingTag

from esi.models import CallbackRedirect, Scope, Token

from .constants import MINMATAR_FLEET_ALLIANCE_ID
from .models import (
    EveCharacterFwLpPayout,
    FwPayoutEventCode,
    EvePlayer,
    EveAlliance,
    EveCharacter,
    EveCharacterBlueprint,
    EveCharacterClone,
    EveCharacterContract,
    EveCharacterContractItem,
    EveCharacterIndustryJob,
    EveCharacterPlanet,
    EveCharacterPlanetOutput,
    EveCorporation,
    EveCorporationBlueprint,
    EveCorporationContract,
    EveCorporationIndustryJob,
    EveCorporationMedia,
    EveCorporationProject,
    EveCorporationProjectContributor,
    EveCorporationWalletJournalEntry,
    EveCharacterMarketOrder,
    EveCharacterWallet,
    EveCharacterWalletJournalEntry,
    EveCharacterWalletTransaction,
    EveSkillset,
    EveTag,
    EveCharacterTag,
    EveLocation,
    EveCharacterAsset,
    EveCharacterSkill,
    EveUniverseSchematic,
)
from .helpers.characters import character_changed_owner, user_primary_character
from .helpers.corporations.discord_invite import (
    INVITE_FIELDS,
    recheck_discord_invite,
)
from .helpers.corporations.alliance_override import apply_alliance_override
from .helpers.corporations.discord_bot import unlink_guild
from .tasks import update_corporation
from .utils import get_esi_downtime_countdown
from .tasks.corporations import release_corporation_discord_guild
from groups.helpers import (
    ensure_corporation_groups_for_corp,
    offboard_corporation_groups,
)
from exits.helpers.snapshots import stop_tracking
import eveonline.admin_history  # noqa: F401  # pylint: disable=unused-import

admin.site.unregister(CallbackRedirect)
admin.site.unregister(Token)
admin.site.unregister(Scope)


# ---------------------------------------------------------------------------
# Characters
# ---------------------------------------------------------------------------


@admin.register(EvePlayer)
class EvePlayerAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "nickname",
        "user__username",
        "primary_character__character_name",
    )
    list_display_links = ("id", "nickname")
    search_fields = (
        "user__username",
        "primary_character__character_name",
        "nickname",
    )
    readonly_fields = ["id", "characters", "related"]

    def characters(self, instance):
        return [c.character_name for c in instance.characters()]

    # A support case starts here (#3014): one click to each list about
    # this pilot, instead of five searches.
    RELATED = (
        ("eveonline", "evecharacter", "Characters"),
        ("discord", "discorduser", "Discord user"),
        ("groups", "usercommunitystatus", "Community status"),
        ("groups", "usercommunitystatushistory", "Status history"),
        ("tribes", "tribegroupmembership", "Tribe memberships"),
        ("audit", "auditentry", "Audit entries"),
    )

    @admin.display(description="Related")
    def related(self, instance):
        if not instance.user_id:
            return "—"
        links = []
        for app_label, model_name, label in self.RELATED:
            try:
                url = reverse(f"admin:{app_label}_{model_name}_changelist")
            except NoReverseMatch:
                continue
            links.append((f"{url}?user__id__exact={instance.user_id}", label))
        return format_html_join(" · ", '<a href="{}">{}</a>', links)


class EveCharacterTagInline(admin.TabularInline):
    model = EveCharacterTag
    extra = 1
    autocomplete_fields = ("tag",)


def _format_corp_label(name, ticker, corp_id):
    if name and ticker:
        return f"{name} ({ticker})"
    if name:
        return name
    return str(corp_id)


def _minmatar_fleet_corporations():
    return EveCorporation.objects.filter(
        alliance__alliance_id=MINMATAR_FLEET_ALLIANCE_ID
    )


class EveCharacterCorporationFilter(admin.SimpleListFilter):
    title = "corporation"
    parameter_name = "corporation"

    def lookups(self, request, model_admin):
        corp_ids = (
            EveCharacter.objects.exclude(corporation_id__isnull=True)
            .values_list("corporation_id", flat=True)
            .distinct()
        )
        corps = (
            _minmatar_fleet_corporations()
            .filter(corporation_id__in=corp_ids)
            .order_by("name")
            .values_list("corporation_id", "name", "ticker")
        )
        return [
            (corp_id, _format_corp_label(name, ticker, corp_id))
            for corp_id, name, ticker in corps
        ]

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(corporation_id=self.value())
        return queryset


class EveCharacterAllianceFilter(admin.SimpleListFilter):
    title = "alliance"
    parameter_name = "alliance"

    def lookups(self, request, model_admin):
        alliance_ids = (
            EveCharacter.objects.exclude(alliance_id__isnull=True)
            .filter(alliance_id=MINMATAR_FLEET_ALLIANCE_ID)
            .values_list("alliance_id", flat=True)
            .distinct()
        )
        alliances = (
            EveAlliance.objects.filter(alliance_id__in=alliance_ids)
            .order_by("name")
            .values_list("alliance_id", "name", "ticker")
        )
        return [
            (
                alliance_id,
                _format_corp_label(name, ticker, alliance_id),
            )
            for alliance_id, name, ticker in alliances
        ]

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(alliance_id=self.value())
        return queryset


class EveCharacterPrimaryFilter(admin.SimpleListFilter):
    title = "primary character"
    parameter_name = "is_primary"

    def lookups(self, request, model_admin):
        return (
            ("yes", "Yes"),
            ("no", "No"),
        )

    def queryset(self, request, queryset):
        if self.value() == "yes":
            return queryset.filter(
                user__eveplayer__primary_character_id=F("pk")
            )
        if self.value() == "no":
            return queryset.exclude(
                user__eveplayer__primary_character_id=F("pk")
            )
        return queryset


class EveCharacterDiscordFilter(admin.SimpleListFilter):
    title = "discord"
    parameter_name = "discord"

    def lookups(self, request, model_admin):
        return (
            ("linked", "Linked"),
            ("not_linked", "Not linked"),
        )

    def queryset(self, request, queryset):
        if self.value() == "linked":
            return queryset.filter(user__discord_user__isnull=False)
        if self.value() == "not_linked":
            return queryset.filter(
                Q(user__isnull=True) | Q(user__discord_user__isnull=True)
            )
        return queryset


RESYNC_LIMIT = 200


@admin.action(description="Re-sync from ESI", permissions=["change"])
def resync_characters_action(modeladmin, request, queryset):
    """Queue each character's public data and ESI sections (#3014): the fix
    for a wrong mirrored row, instead of editing it. ESI-deleted characters
    are skipped (the task ignores them), and nothing is queued during ESI
    downtime (the task returns without updating)."""
    # pylint: disable-next=import-outside-toplevel
    from eveonline.tasks.characters import update_character

    downtime = get_esi_downtime_countdown()
    if downtime > 0:
        modeladmin.message_user(
            request,
            "ESI is in its daily downtime: nothing was queued. "
            f"Try again in {downtime // 60 + 1} minute(s).",
            messages.WARNING,
        )
        return

    rows = list(
        queryset.values_list("character_id", "esi_deleted")[: RESYNC_LIMIT + 1]
    )
    truncated = len(rows) > RESYNC_LIMIT
    rows = rows[:RESYNC_LIMIT]
    ids = [character_id for character_id, deleted in rows if not deleted]
    skipped = len(rows) - len(ids)
    for character_id in ids:
        # The fan-out may already hold a queued copy for hours; skip its
        # dedupe so the admin's re-sync runs now (the task is safe to repeat).
        update_character.apply_async(args=[character_id], dedupe=False)
    message = f"Queued an ESI re-sync for {len(ids)} character(s)" + (
        f" (of the first {RESYNC_LIMIT} selected)." if truncated else "."
    )
    if skipped:
        message += f" Skipped {skipped} deleted from ESI."
    modeladmin.message_user(
        request,
        message,
        messages.SUCCESS if ids else messages.WARNING,
    )


@admin.register(EveCharacter)
class EveCharacterAdmin(admin.ModelAdmin):
    actions = [resync_characters_action]
    list_display = (
        "character_name",
        "corporation_display",
        "alliance_display",
        "primary_eve_character",
        "user",
        "esi_deleted",
    )
    readonly_fields = (
        "esi_deleted_at",
        "corporation_history_synced_at",
        "roles_set_by",
    )
    search_fields = (
        "character_name",
        "=character_id",
        "user__username",
        "user__eveplayer__primary_character__character_name",
        "user__discord_user__discord_tag",
        "user__discord_user__nickname",
    )
    list_filter = (
        EveCharacterCorporationFilter,
        EveCharacterAllianceFilter,
        EveCharacterPrimaryFilter,
        EveCharacterDiscordFilter,
        "esi_deleted",
        "esi_suspended",
    )
    list_per_page = 50
    inlines = [EveCharacterTagInline]

    def save_model(self, request, obj, form, change):
        old_owner = None
        if change:
            old_owner = (
                EveCharacter.objects.select_related("user").get(pk=obj.pk).user
            )
        super().save_model(request, obj, form, change)
        if change and "user" in form.changed_data:
            character_changed_owner(
                obj,
                old_owner,
                obj.user,
                actor=request.user,
                how=f"changed in the admin by {request.user.username}",
            )

    def save_formset(self, request, form, formset, change):
        super().save_formset(request, form, formset, change)
        if formset.model is EveCharacterTag and formset.has_changed():
            # Roles changed here are a person's: skills never refill them.
            EveCharacter.objects.filter(pk=form.instance.pk).update(
                roles_set_by=EveCharacter.RolesSetBy.PERSON
            )

    @admin.display(description="Corporation")
    def corporation_display(self, obj):
        if not obj.corporation_id:
            return "-"
        corp = EveCorporation.objects.filter(
            corporation_id=obj.corporation_id
        ).first()
        if not corp:
            return obj.corporation_id
        return _format_corp_label(corp.name, corp.ticker, obj.corporation_id)

    @admin.display(description="Alliance")
    def alliance_display(self, obj):
        if not obj.alliance_id:
            return "-"
        alliance = EveAlliance.objects.filter(
            alliance_id=obj.alliance_id
        ).first()
        if not alliance:
            return obj.alliance_id
        return _format_corp_label(
            alliance.name, alliance.ticker, obj.alliance_id
        )

    @admin.display(description="Primary character")
    def primary_eve_character(self, obj):
        if obj.user:
            return user_primary_character(obj.user)


@admin.register(EveCharacterAsset)
class EveCharacterAssetAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "character__character_name",
        "type_name",
        "location_name",
        "item_id",
        "updated",
    )
    search_fields = ("character__character_name", "type_name", "location_name")


@admin.register(EveCharacterSkill)
class EveCharacterSkillAdmin(admin.ModelAdmin):
    list_display = (
        "character__character_name",
        "skill_name",
        "skill_level",
    )
    search_fields = ("character__character_name", "skill_name")


@admin.register(EveTag)
class EveTagAdmin(admin.ModelAdmin):
    list_display = ("title", "description")
    search_fields = ("title", "description")


class EveCharacterContractItemInline(admin.TabularInline):
    model = EveCharacterContractItem
    fields = (
        "record_id",
        "type_id",
        "quantity",
        "is_included",
        "is_singleton",
    )
    readonly_fields = fields
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(EveCharacterContract)
class EveCharacterContractAdmin(admin.ModelAdmin):
    inlines = [EveCharacterContractItemInline]
    list_display = (
        "contract_id",
        "character",
        "type",
        "status",
        "price",
        "date_issued",
        "date_expired",
    )
    list_filter = ("type", "status")
    search_fields = ("contract_id", "character__character_name")
    readonly_fields = ("updated_at", "items_fetched_at")
    autocomplete_fields = ("character",)
    date_hierarchy = "date_issued"


@admin.register(EveCharacterIndustryJob)
class EveCharacterIndustryJobAdmin(admin.ModelAdmin):
    list_display = (
        "job_id",
        "character",
        "activity_id",
        "blueprint_type_id",
        "status",
        "runs",
        "start_date",
        "end_date",
        "updated_at",
    )
    list_filter = ("status", "activity_id", "character")
    search_fields = ("job_id", "character__character_name")
    readonly_fields = ("updated_at",)
    autocomplete_fields = ("character",)


@admin.register(EveCharacterBlueprint)
class EveCharacterBlueprintAdmin(admin.ModelAdmin):
    list_display = (
        "item_id",
        "character",
        "type_id",
        "location_id",
        "location_flag",
        "material_efficiency",
        "time_efficiency",
        "quantity",
        "runs",
        "updated_at",
    )
    list_filter = ("character", "location_flag")
    search_fields = ("character__character_name", "item_id", "type_id")
    readonly_fields = ("updated_at",)
    autocomplete_fields = ("character",)


@admin.register(EveCharacterClone)
class EveCharacterCloneAdmin(admin.ModelAdmin):
    list_display = (
        "character",
        "name",
        "clone_id",
        "location_name",
        "total_value_isk",
        "is_active",
    )
    list_filter = ("is_active",)
    search_fields = ("character__character_name", "name", "location_name")
    autocomplete_fields = ("character",)
    readonly_fields = ("implants", "total_value_isk")


class EveCharacterPlanetOutputInline(admin.TabularInline):
    model = EveCharacterPlanetOutput
    extra = 0
    readonly_fields = ("eve_type", "output_type", "daily_quantity")
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(EveCharacterPlanet)
class EveCharacterPlanetAdmin(admin.ModelAdmin):
    list_display = (
        "character",
        "planet_id",
        "planet_type",
        "solar_system_id",
        "upgrade_level",
        "num_pins",
        "last_update",
    )
    list_filter = ("planet_type", "upgrade_level")
    search_fields = (
        "character__character_name",
        "planet_id",
        "solar_system_id",
    )
    autocomplete_fields = ("character",)
    readonly_fields = ("last_update",)
    inlines = [EveCharacterPlanetOutputInline]


@admin.register(EveUniverseSchematic)
class EveUniverseSchematicAdmin(admin.ModelAdmin):
    list_display = ("schematic_id", "schematic_name", "cycle_time")
    search_fields = ("schematic_name",)
    ordering = ("schematic_id",)


# ---------------------------------------------------------------------------
# Corporations
# ---------------------------------------------------------------------------


def refresh_corporations_action(modeladmin, request, queryset):
    """Queue refresh (update) for selected corporations."""
    for corp in queryset:
        update_corporation.delay(corp.corporation_id)
    n = queryset.count()
    modeladmin.message_user(
        request,
        f"Refresh queued for {n} corporation(s).",
        level=messages.SUCCESS,
    )


refresh_corporations_action.short_description = "Refresh selected corporations"


class EveCorporationMediaInline(admin.TabularInline):
    model = EveCorporationMedia
    extra = 0
    fields = ("sort_order", "kind", "url", "post_id", "caption")


@admin.register(EveCorporation)
class EveCorporationAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "ticker",
        "alliance",
        "alliance_override_to",
        "trial",
        "track_exits",
        "generate_corporation_groups",
    )
    search_fields = ("name", "ticker")
    list_filter = (
        "alliance",
        "trial",
        "track_exits",
        "generate_corporation_groups",
    )
    filter_horizontal = ("directors", "recruiters", "stewards")
    autocomplete_fields = (
        "discord_guild",
        "alliance_override_from",
        "alliance_override_to",
    )
    # Filled from Discord; the invite link itself stays editable.
    readonly_fields = (
        "discord_invite_status",
        "discord_invite_guild_id",
        "discord_invite_guild_name",
        "discord_invite_icon",
        "discord_invite_checked_at",
        # Set by the bot install on the Settings tab and its Celery refresh.
        "discord_bot_status",
        "discord_bot_guild_icon",
        "discord_bot_channel_id",
        "discord_bot_channel_name",
        "discord_bot_invite_code",
        "discord_bot_invite_expires_at",
        "discord_bot_checked_at",
        "discord_bot_linked_at",
        "discord_bot_linked_by",
    )
    inlines = [EveCorporationMediaInline]
    actions = [refresh_corporations_action]
    change_form_template = "admin/eveonline/evecorporation/change_form.html"

    def get_urls(self):
        urls = super().get_urls()
        extra = [
            path(
                "<path:object_id>/refresh/",
                self.admin_site.admin_view(self.refresh_corporation_view),
                name="eveonline_evecorporation_refresh",
            ),
        ]
        return extra + urls

    def refresh_corporation_view(self, request, object_id):
        corp = EveCorporation.objects.get(pk=object_id)
        update_corporation.delay(corp.corporation_id)
        self.message_user(
            request,
            f"Refresh queued for corporation \u201c{corp.name}\u201d.",
            level=messages.SUCCESS,
        )
        url = reverse(
            "admin:eveonline_evecorporation_change",
            args=[object_id],
            current_app=self.admin_site.name,
        )
        return HttpResponseRedirect(url)

    def change_view(self, request, object_id, form_url="", extra_context=None):
        extra_context = extra_context or {}
        if object_id != "add":
            extra_context["refresh_url"] = reverse(
                "admin:eveonline_evecorporation_refresh",
                args=[object_id],
                current_app=self.admin_site.name,
            )
        return super().change_view(request, object_id, form_url, extra_context)

    def save_model(self, request, obj, form, change):
        bot_release = None
        if change and obj.pk:
            old = EveCorporation.objects.get(pk=obj.pk)
            if (
                old.generate_corporation_groups
                and not obj.generate_corporation_groups
            ):
                offboard_corporation_groups(old)
            if old.track_exits and not obj.track_exits:
                stop_tracking(old)
            if "discord_guild" in form.changed_data:
                # A hand-picked server ends the bot's link: its invite
                # and channel belong to the old one.
                bot_release = unlink_guild(old)
                obj.discord_bot_status = ""
                obj.discord_bot_invite_code = ""
                obj.discord_bot_invite_expires_at = None
                obj.discord_bot_channel_id = None
                obj.discord_bot_channel_name = ""
        super().save_model(request, obj, form, change)
        if bot_release is not None:
            release_corporation_discord_guild.delay(
                bot_release.guild_id, bot_release.invite_code
            )
        if obj.generate_corporation_groups and obj.ticker:
            ensure_corporation_groups_for_corp(obj)
        if {"alliance_override_from", "alliance_override_to"} & set(
            form.changed_data
        ):
            apply_alliance_override(obj)
        if "discord_invite_url" in form.changed_data:
            # The old link's status says nothing about the new one.
            obj.discord_invite_status = ""
            obj.discord_invite_checked_at = None
            obj.save(update_fields=INVITE_FIELDS)
            recheck_discord_invite(obj)


@admin.register(EveCorporationContract)
class EveCorporationContractAdmin(admin.ModelAdmin):
    list_display = (
        "contract_id",
        "corporation",
        "type",
        "status",
        "price",
        "date_issued",
        "date_expired",
    )
    list_filter = ("type", "status")
    search_fields = ("contract_id", "corporation__name")
    readonly_fields = ("updated_at",)
    autocomplete_fields = ("corporation",)
    date_hierarchy = "date_issued"


@admin.register(EveCorporationIndustryJob)
class EveCorporationIndustryJobAdmin(admin.ModelAdmin):
    list_display = (
        "job_id",
        "corporation",
        "activity_id",
        "blueprint_type_id",
        "status",
        "runs",
        "start_date",
        "end_date",
        "updated_at",
    )
    list_filter = ("status", "activity_id", "corporation")
    search_fields = ("job_id", "corporation__name")
    readonly_fields = ("updated_at",)
    autocomplete_fields = ("corporation",)


@admin.register(EveCorporationWalletJournalEntry)
class EveCorporationWalletJournalEntryAdmin(admin.ModelAdmin):
    list_display = (
        "ref_id",
        "corporation",
        "division",
        "date",
        "ref_type",
        "amount",
        "balance",
        "first_party_id",
        "second_party_id",
    )
    list_filter = ("ref_type", "corporation", "division")
    search_fields = ("ref_id", "corporation__name", "description")
    readonly_fields = ("updated_at",)
    autocomplete_fields = ("corporation",)
    date_hierarchy = "date"


@admin.register(EveCharacterWallet)
class EveCharacterWalletAdmin(admin.ModelAdmin):
    list_display = ("character", "balance", "synced_at")
    search_fields = ("character__character_name", "character__character_id")
    autocomplete_fields = ("character",)


@admin.register(EveCharacterWalletJournalEntry)
class EveCharacterWalletJournalEntryAdmin(admin.ModelAdmin):
    list_display = (
        "ref_id",
        "character",
        "date",
        "ref_type",
        "amount",
        "balance",
        "first_party_id",
        "second_party_id",
    )
    list_filter = ("ref_type",)
    search_fields = ("ref_id", "character__character_name")
    autocomplete_fields = ("character",)


@admin.register(EveCharacterWalletTransaction)
class EveCharacterWalletTransactionAdmin(admin.ModelAdmin):
    list_display = (
        "transaction_id",
        "character",
        "date",
        "type_id",
        "quantity",
        "unit_price",
        "is_buy",
        "location_id",
    )
    list_filter = ("is_buy", "is_personal")
    search_fields = ("transaction_id", "character__character_name")
    autocomplete_fields = ("character",)


@admin.register(EveCharacterMarketOrder)
class EveCharacterMarketOrderAdmin(admin.ModelAdmin):
    list_display = (
        "order_id",
        "character",
        "type_id",
        "is_buy_order",
        "price",
        "volume_remain",
        "volume_total",
        "state",
        "issued",
    )
    list_filter = ("state", "is_buy_order", "is_corporation")
    search_fields = ("order_id", "character__character_name")
    readonly_fields = ("updated_at",)
    autocomplete_fields = ("character",)


class EveCorporationProjectContributorInline(admin.TabularInline):
    model = EveCorporationProjectContributor
    extra = 0
    can_delete = False
    readonly_fields = ("character_id", "character_name", "contributed")


@admin.register(EveCorporationProject)
class EveCorporationProjectAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "corporation",
        "kind",
        "state",
        "progress_current",
        "progress_desired",
        "reward_remaining",
        "last_modified",
    )
    list_filter = ("state", "kind")
    search_fields = ("name", "corporation__name", "project_id")
    autocomplete_fields = ("corporation",)
    readonly_fields = ("detail_synced_at", "updated_at")
    inlines = [EveCorporationProjectContributorInline]


@admin.register(EveCorporationBlueprint)
class EveCorporationBlueprintAdmin(admin.ModelAdmin):
    list_display = (
        "item_id",
        "corporation",
        "type_id",
        "location_id",
        "location_flag",
        "material_efficiency",
        "time_efficiency",
        "quantity",
        "runs",
        "updated_at",
    )
    list_filter = ("corporation", "location_flag")
    search_fields = ("corporation__name", "item_id", "type_id")
    readonly_fields = ("updated_at",)
    autocomplete_fields = ("corporation",)


# ---------------------------------------------------------------------------
# Alliances
# ---------------------------------------------------------------------------


@admin.register(EveAlliance)
class EveAllianceAdmin(admin.ModelAdmin):
    list_display = ("name", "alliance_id")
    search_fields = ("name",)


@admin.register(EveSkillset)
class EveSkillsetAdmin(admin.ModelAdmin):
    list_display = ("name", "total_skill_points")


@admin.register(EveLocation)
class EveLocationAdmin(SafeDeleteAdmin):
    field_to_highlight = "location_name"

    class EveLocationAdminForm(forms.ModelForm):
        market_categories = forms.MultipleChoiceField(
            choices=FittingTag.choices,
            required=False,
            widget=forms.CheckboxSelectMultiple,
            label="Market order categories",
            help_text="Fittings sharing ANY of these tags qualify for sell orders.",
        )

        class Meta:
            model = EveLocation
            fields = "__all__"

        def clean(self):
            """Refuse a second deployment, as the site does (the site's
            PATCH also holds a row lock against concurrent requests)."""
            cleaned = super().clean()
            was_active = bool(
                self.instance.pk
                and EveLocation.objects.filter(
                    pk=self.instance.pk, deployment_active=True
                ).exists()
            )
            if cleaned.get("deployment_active") and not was_active:
                active = (
                    EveLocation.objects.filter(
                        deployment_active=True, staging_active=False
                    )
                    .exclude(pk=self.instance.pk)
                    .order_by("location_name")
                    .first()
                )
                if active is not None:
                    name = active.short_name or active.location_name
                    raise forms.ValidationError(
                        {
                            "deployment_active": (
                                f"{name} is already the deployment, and only "
                                "one runs at a time. Turn off Deployment on "
                                f"{name} first."
                            )
                        }
                    )
            return cleaned

    form = EveLocationAdminForm

    list_display = (
        "highlight_deleted_field",
        "location_id",
        "solar_system_name",
        "is_structure",
        "market_active",
        "prices_active",
        "price_baseline",
        "freight_active",
        "fleets_active",
        "staging_active",
        "deployment_active",
        "industry_delivery",
        "freight_route_active",
        "deleted",
    )
    search_fields = ("location_name", "short_name", "solar_system_name")
    list_filter = (
        SafeDeleteAdminFilter,
        "is_structure",
        "market_active",
        "prices_active",
        "price_baseline",
        "freight_active",
        "fleets_active",
        "staging_active",
        "deployment_active",
        "industry_delivery",
        "freight_route_active",
    )
    ordering = ("location_name",)
    fieldsets = (
        (
            None,
            {
                "fields": (
                    "location_id",
                    "location_name",
                    "short_name",
                    "solar_system_id",
                    "solar_system_name",
                    "region_id",
                    "is_structure",
                )
            },
        ),
        (
            "Market",
            {
                "fields": (
                    "market_active",
                    "prices_active",
                    "price_baseline",
                    "market_categories",
                )
            },
        ),
        (
            "Other",
            {
                "fields": (
                    "freight_active",
                    "freight_route_active",
                    "fleets_active",
                    "staging_active",
                    "deployment_active",
                    "deployment_campaign",
                    "industry_delivery",
                    "dock_access",
                )
            },
        ),
        (
            "Industry planner",
            {
                "description": "Taxes a ship scan can't show. The planner "
                "costs jobs in this structure with them.",
                "fields": ("industry_facility_tax", "reprocessing_tax"),
            },
        ),
    )


EveLocationAdmin.highlight_deleted_field.short_description = "Location name"


# ---------------------------------------------------------------------------
# Admin index grouping
#
# Split the single "eveonline" app section on the admin index page into logical
# groups. Other apps are folded in: applications → Corporations,
# structures/srp/fleets/alliance → Alliance, community-related apps → Community,
# fittings → Readiness, industry/freight → Supply, market/evelocation →
# Staging Systems (first on the index), auth/django_celery_beat → System,
# industry extras → Experimental (last).
# ---------------------------------------------------------------------------

_CHARACTER_MODELS = {
    "evecharacter",
    "eveplayer",
    "evecharacterasset",
    "evecharacterskill",
    "evecharactercontract",
    "evecharacterindustryjob",
    "evecharacterclone",
    "evecharacterplanet",
}

_SYSTEM_EVEONLINE_MODELS = {
    "evetag",
}

_CORPORATION_MODELS = {
    "evecorporation",
    "evecorporationapplication",
}

_ALLIANCE_MODELS = {
    "evealliance",
    "eveskillset",
}

_STAGING_SYSTEMS_APPS = {"market"}

_STAGING_SYSTEMS_EVEONLINE_MODELS = {
    "evelocation",
}

_ALLIANCE_EXTRA_APPS = {
    "alliance",
    "fleets",
    "structures",
    "srp",
}

_COMMUNITY_APPS = {
    "groups",
    "help_tickets",
    "reddit",
    "referrals",
    "tribes",
}

_EXPERIMENTAL_APPS = set()

_HIDDEN_ABSORBED_APPS = {
    "posts",
    "access_lists",
    "sovereignty",
}

_HIDDEN_NAV_MODELS = {
    "evefleetinstance",
    "evefleetinstancemember",
    "evefleetinstancememberimplantsnapshot",
    "evefleetinstancemembershipsnapshot",
    "evefleetshipreimbursement",
    "evecorporationcontract",
    "evecorporationindustryjob",
    "industryorderitem",
    "industryorderitemassignment",
}

_EXPERIMENTAL_MODELS = {
    "industryproduct",
}

_SUPPLY_INDUSTRY_MODELS = {
    "industryorder",
}

_SYSTEM_APPS = {
    "audit",
    "auth",
    "discord",
    "django_celery_beat",
    "onboarding",
    "subscriptions",
}

_READINESS_APPS = {"fittings"}

_SUPPLY_APPS = {"industry", "freight"}

_ABSORBED_APPS = (
    _COMMUNITY_APPS
    | _SYSTEM_APPS
    | _READINESS_APPS
    | _STAGING_SYSTEMS_APPS
    | _SUPPLY_APPS
    | _ALLIANCE_EXTRA_APPS
    | _EXPERIMENTAL_APPS
    | _HIDDEN_ABSORBED_APPS
    | {"applications"}
)

_SYNTHETIC_APP_GROUPS = {
    "Community": ("groups", _COMMUNITY_APPS),
    "Readiness": ("fittings", _READINESS_APPS),
    "Supply": ("industry", _SUPPLY_APPS),
}

_MAIN_GROUPS = [
    ("Characters", _CHARACTER_MODELS),
    ("Corporations", _CORPORATION_MODELS),
    ("Alliance", _ALLIANCE_MODELS),
    ("Community", None),
]

_STAGING_AREA_GROUPS = [
    ("Readiness", None),
    ("Supply", None),
]


def _filter_nav_models(models):
    return [
        model
        for model in models
        if model["object_name"].lower() not in _HIDDEN_NAV_MODELS
    ]


def _build_synthetic_group(
    group_name,
    *,
    absorbed,
    eveonline_app,
):
    base_label, app_labels = _SYNTHETIC_APP_GROUPS[group_name]
    group_models = []
    for group_app_label in sorted(app_labels):
        app_models = absorbed.get(group_app_label, {}).get("models", [])
        if group_name == "Supply" and group_app_label == "industry":
            app_models = [
                model
                for model in app_models
                if model["object_name"].lower() in _SUPPLY_INDUSTRY_MODELS
            ]
        group_models.extend(app_models)
    group_models = _filter_nav_models(group_models)
    if not group_models:
        return None
    base_app = absorbed.get(base_label) or eveonline_app
    return {**base_app, "name": group_name, "models": group_models}


def _build_named_model_group(
    group_name,
    model_names,
    *,
    absorbed,
    eveonline_app,
    all_eveonline_models,
):
    group_models = [
        m
        for m in all_eveonline_models
        if m["object_name"].lower() in model_names
    ]
    if group_name == "Corporations":
        group_models.extend(
            m
            for m in absorbed.get("applications", {}).get("models", [])
            if m["object_name"].lower() in model_names
        )
    elif group_name == "Alliance":
        for extra_app_label in sorted(_ALLIANCE_EXTRA_APPS):
            group_models.extend(
                absorbed.get(extra_app_label, {}).get("models", [])
            )
    group_models = _filter_nav_models(group_models)
    if not group_models:
        return None
    return {**eveonline_app, "name": group_name, "models": group_models}


def _build_experimental_section(*, absorbed, eveonline_app):
    experimental_models = []
    for app_label in sorted(_EXPERIMENTAL_APPS):
        experimental_models.extend(
            model
            for model in absorbed.get(app_label, {}).get("models", [])
            if model["object_name"].lower() in _EXPERIMENTAL_MODELS
        )
    experimental_models.extend(
        model
        for model in absorbed.get("industry", {}).get("models", [])
        if model["object_name"].lower() in _EXPERIMENTAL_MODELS
    )
    experimental_models = _filter_nav_models(experimental_models)
    if not experimental_models:
        return None
    return {
        **(absorbed.get("industry") or eveonline_app),
        "name": "Experimental",
        "models": experimental_models,
    }


_original_get_app_list = admin.AdminSite.get_app_list


def _grouped_get_app_list(self, request, app_label=None):  # noqa: C901
    app_list = _original_get_app_list(self, request, app_label)
    absorbed = {}
    eveonline_app = None
    other_apps = []
    for app in app_list:
        label = app["app_label"]
        if label == "eveonline":
            eveonline_app = app
        elif label in _ABSORBED_APPS:
            absorbed[label] = app
        else:
            other_apps.append(app)

    result = list(other_apps)
    if not eveonline_app:
        return result

    all_eveonline_models = eveonline_app["models"]
    main_sections = []
    for group_name, model_names in _MAIN_GROUPS:
        if model_names is None:
            section = _build_synthetic_group(
                group_name,
                absorbed=absorbed,
                eveonline_app=eveonline_app,
            )
        else:
            section = _build_named_model_group(
                group_name,
                model_names,
                absorbed=absorbed,
                eveonline_app=eveonline_app,
                all_eveonline_models=all_eveonline_models,
            )
        if section:
            main_sections.append(section)

    staging_area_sections = []
    for group_name, _ in _STAGING_AREA_GROUPS:
        section = _build_synthetic_group(
            group_name,
            absorbed=absorbed,
            eveonline_app=eveonline_app,
        )
        if section:
            staging_area_sections.append(section)

    staging_models = [
        m
        for m in all_eveonline_models
        if m["object_name"].lower() in _STAGING_SYSTEMS_EVEONLINE_MODELS
    ]
    for staging_app_label in sorted(_STAGING_SYSTEMS_APPS):
        staging_models.extend(
            absorbed.get(staging_app_label, {}).get("models", [])
        )

    system_models = []
    for system_app_label in sorted(_SYSTEM_APPS):
        system_models.extend(
            absorbed.get(system_app_label, {}).get("models", [])
        )
    system_models.extend(
        m
        for m in all_eveonline_models
        if m["object_name"].lower() in _SYSTEM_EVEONLINE_MODELS
    )

    final = list(result)
    final.extend(main_sections)
    if system_models:
        final.append(
            {
                **(absorbed.get("auth") or eveonline_app),
                "name": "System",
                "models": system_models,
            }
        )

    experimental_section = _build_experimental_section(
        absorbed=absorbed,
        eveonline_app=eveonline_app,
    )
    if experimental_section:
        final.append(experimental_section)

    prefix_sections = []
    if staging_models:
        prefix_sections.append(
            {
                **(absorbed.get("market") or eveonline_app),
                "name": "Staging Systems",
                "models": staging_models,
            }
        )
    prefix_sections.extend(staging_area_sections)
    return prefix_sections + final


admin.AdminSite.get_app_list = _grouped_get_app_list


@admin.register(FwPayoutEventCode)
class FwPayoutEventCodeAdmin(admin.ModelAdmin):
    """The Faction Warfare payout calibration table.

    An unconfirmed code is stored and displayed but never scored. Use
    `manage.py confirm_fw_event_code` rather than editing `confirmed` here,
    so the sites already recorded are rescored with it.
    """

    list_display = (
        "event_code",
        "site_kind",
        "label",
        "confirmed",
        "confirmed_by",
    )
    list_filter = ("confirmed", "site_kind")
    search_fields = ("event_code", "label", "notes")


@admin.register(EveCharacterFwLpPayout)
class EveCharacterFwLpPayoutAdmin(admin.ModelAdmin):
    list_display = (
        "occurred_at",
        "character",
        "event_code",
        "amount_lp",
        "location_id",
    )
    list_filter = ("event_code", "notification_type")
    search_fields = ("character__character_name", "notification_id")
    raw_id_fields = ("character",)
