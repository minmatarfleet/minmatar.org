"""Which models are settings, for Admin › Changes (changes.py).

One row per model, or ``Model#kind`` for a model two screens edit. A field
left out isn't logged, so a new setting on a screen needs its field here.
"""

from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from django.db.models import Q

# Settings that belong to one corporation or tribe group, not to a screen of
# manage_hub.screens. The people who run it see them.
CORPORATION = "corporation_settings"
TRIBE_GROUP = "tribe_group_settings"


@dataclass(frozen=True)
class Extra:
    """A setting kept in rows of its own, read and written as one value."""

    read: Callable[[Any], Any]
    write: Callable[[Any, Any], None]
    # What a person calls the value, when it is kept as ids.
    text: Optional[Callable[[Any], str]] = None


@dataclass(frozen=True)
class Setting:
    screen: str
    # What the change is about, as the list names it: "SRP, Guardian".
    title: Callable[[Any], str]
    fields: tuple[str, ...]
    extras: dict[str, Extra] = field(default_factory=dict)
    # Where the model's own name for a field isn't the one the screen uses.
    labels: dict[str, str] = field(default_factory=dict)
    # Whether Undo may delete a row that was added, or put back a removed one.
    undo_added: bool = False
    undo_removed: bool = False
    # A change to one of these can't be taken back from the list.
    kept_fields: frozenset[str] = frozenset()
    # Only a superuser may change these on the screen, so only they undo them.
    superuser_fields: frozenset[str] = frozenset()
    corporation_id: Optional[Callable[[Any], int]] = None
    # The rows this person may see, where the screen shows some and hides
    # others: a queryset of the model.
    visible_rows: Optional[Callable[[Any], Any]] = None
    # What the table has one row of, where the database doesn't enforce it.
    one_per: tuple[str, ...] = ()
    # Why what Undo wrote can't be right, given the row and its fields.
    problem: Optional[Callable[[Any, set[str]], Optional[str]]] = None
    # For what a screen does around its own save.
    before_undo: Optional[Callable] = None
    after_undo: Optional[Callable] = None


def _under(area: str, attribute: str) -> Callable[[Any], str]:
    def title(obj) -> str:
        value = obj
        for part in attribute.split("."):
            value = getattr(value, part, None)
        return f"{area}, {value}"

    return title


def _named(text: str) -> Callable[[Any], str]:
    return lambda obj: text


# --- Freight ----------------------------------------------------------------


def _freight_log(user, obj, rows) -> None:
    """Freight's own change log, shown to its chiefs, gets the undo too."""
    # pylint: disable=import-outside-toplevel
    from freight.helpers.changelog import log_changes
    from freight.models import (
        EveFreightRoute,
        FreightChangeLog,
        FreightSettings,
    )

    changes = [(row["field"], row["old"], row["new"]) for row in rows]
    if isinstance(obj, EveFreightRoute):
        log_changes(
            user,
            FreightChangeLog.Target.ROUTE,
            str(obj),
            changes,
            target_id=obj.pk,
        )
        return
    log_changes(
        user,
        FreightChangeLog.Target.SETTINGS,
        (
            "Service settings"
            if isinstance(obj, FreightSettings)
            else "Pricing"
        ),
        changes,
    )


# --- SRP --------------------------------------------------------------------


def _srp_amount(program) -> Optional[int]:
    return (
        program.amounts.order_by("-created_at", "-id")
        .values_list("srp_value", flat=True)
        .first()
    )


def _set_srp_amount(program, value) -> None:
    if value is not None:
        program.amounts.create(srp_value=value)


# --- Buyback ----------------------------------------------------------------


def _station_ids(settings) -> list[int]:
    return sorted(
        settings.extra_locations.values_list("location_id", flat=True)
    )


def _set_stations(settings, ids) -> None:
    # pylint: disable=import-outside-toplevel
    from eveonline.models import EveLocation

    settings.extra_locations.set(
        EveLocation.objects.filter(location_id__in=ids or [])
    )


def _station_names(settings) -> str:
    return ", ".join(
        settings.extra_locations.order_by("location_name").values_list(
            "location_name", flat=True
        )
    )


def _station_problem(settings, fields) -> Optional[str]:
    if not {"location", "extra_locations"} & fields:
        return None
    ids = _station_ids(settings)
    if settings.location_id is None and ids:
        return "Buyback needs a main station while it has further ones."
    if settings.location_id in ids:
        return "That is the main station now, so it stays."
    return None


def _coordinator_ids(settings) -> list[int]:
    return sorted(settings.coordinators.values_list("pk", flat=True))


def _set_coordinators(settings, ids) -> None:
    # pylint: disable=import-outside-toplevel
    from django.contrib.auth.models import User

    settings.coordinators.set(User.objects.filter(pk__in=ids or []))


def _coordinator_names(settings) -> str:
    # pylint: disable=import-outside-toplevel
    from buyback.endpoints.manage.common import coordinator_rows

    return ", ".join(row.name for row in coordinator_rows(settings))


# --- Loyalty points ---------------------------------------------------------


def _volume_discounts(currency) -> list[list[int]]:
    return [
        [row.from_lp, row.isk_per_lp]
        for row in currency.volume_discounts.order_by("from_lp")
    ]


def _set_volume_discounts(currency, rows) -> None:
    currency.volume_discounts.all().delete()
    for from_lp, isk_per_lp in rows or []:
        currency.volume_discounts.create(
            from_lp=from_lp, isk_per_lp=isk_per_lp
        )


def _guide_slugs(certificate) -> list[str]:
    # pylint: disable=import-outside-toplevel
    from learning.guide_lists import guide_slugs

    return guide_slugs(certificate)


def _set_guides(certificate, slugs) -> None:
    # pylint: disable=import-outside-toplevel
    from learning.guide_lists import set_guides

    set_guides(certificate, slugs or [])


def _certificate_problem(certificate, fields) -> Optional[str]:
    if certificate.published and not certificate.certificate_learnings.count():
        return "A published certificate needs at least one guide."
    return None


def _sync_class(user, mentor_class, rows) -> None:
    # pylint: disable=import-outside-toplevel
    from learning.mentors.service import sync_learning

    sync_learning(mentor_class)


def _mentor_title(profile) -> str:
    # pylint: disable=import-outside-toplevel
    from eveonline.helpers.characters import user_primary_character

    main = user_primary_character(profile.user)
    name = main.character_name if main else profile.user.username
    return f"Mentors, {name}"


def _price_history_actor(user, currency) -> None:
    currency.history_changed_by = user


def _lp_price_problem(currency, fields) -> Optional[str]:
    # pylint: disable=import-outside-toplevel
    from industry.helpers.loyalty_prices import PRICE_FIELDS, price_problem

    if not PRICE_FIELDS & fields:
        return None
    return price_problem(
        currency.default_isk_per_lp,
        currency.sell_isk_per_lp,
        _volume_discounts(currency),
    )


# --- Delivery locations -----------------------------------------------------


def _delivery_locations(user):
    # pylint: disable=import-outside-toplevel
    from industry.helpers.order_manage import locations_visible_to

    return locations_visible_to(user)


def _delivery_problem(location, fields) -> Optional[str]:
    if location.staging_active and not location.industry_delivery:
        return "The staging can't be turned off here."
    return None


def _industry_log(user, obj, rows) -> None:
    """The order managers' own audit rows get the undo too."""
    # pylint: disable=import-outside-toplevel
    from industry.helpers.order_manage import record
    from industry.models import IndustryManageAudit, IndustryProduct

    changes = {row["field"]: [row["old"], row["new"]] for row in rows}
    actions = IndustryManageAudit.Action
    if isinstance(obj, IndustryProduct):
        record(user, actions.PRODUCT_STRATEGY, obj.eve_type_id, changes)
        return
    action = actions.LOCATION_EDITED
    if "industry_delivery" in changes:
        action = (
            actions.LOCATION_ADDED
            if obj.industry_delivery
            else actions.LOCATION_DEACTIVATED
        )
    record(user, action, obj.location_id, changes)


# --- Help tickets and post tags ---------------------------------------------


def _help_title_problem(category, fields) -> Optional[str]:
    # pylint: disable=import-outside-toplevel
    from help_tickets.settings_router import TITLE_TAKEN, title_taken

    if "title" in fields and title_taken(category.title, category.pk):
        return TITLE_TAKEN
    return None


def _tag_problem(tag, fields) -> Optional[str]:
    # pylint: disable=import-outside-toplevel
    from posts.router import tag_name_error

    return tag_name_error(tag.tag, tag.pk)


# --- Campaigns --------------------------------------------------------------


def _campaign_problem(campaign, fields) -> Optional[str]:
    if not {"start_at", "end_at"} & fields:
        return None
    if campaign.end_at <= campaign.start_at:
        return "The end must be after the start."
    return None


def _known_campaigns(user):
    """An undisclosed campaign's name stays with the people who may see it."""
    # pylint: disable=import-outside-toplevel
    from campaigns.models import Campaign
    from campaigns.services.disclosure import coordinated_ids
    from groups.helpers.feature_access import can_use_feature

    if can_use_feature(user, "campaigns.manage"):
        return Campaign.objects.all()
    return Campaign.objects.filter(
        Q(undisclosed=False) | Q(pk__in=coordinated_ids(user))
    )


# --- Recruitment requirements -----------------------------------------------


def _requirement_problem(rule, fields) -> Optional[str]:
    # pylint: disable=import-outside-toplevel
    from applications.requirements.rules import MAX_RULES_PER_CORPORATION

    count = rule.corporation.recruitment_requirements.count()
    if count > MAX_RULES_PER_CORPORATION:
        return (
            f"A corporation can have up to {MAX_RULES_PER_CORPORATION} "
            "requirements."
        )
    return None


# --- Payout codes -----------------------------------------------------------


def _rescore(user, code, rows) -> None:
    # pylint: disable=import-outside-toplevel
    from campaigns.services.sites import rescore_completions

    rescore_completions(event_code=code.event_code)


def _action_label(key: str) -> str:
    # pylint: disable=import-outside-toplevel
    from manage_hub.assistant_actions import ACTIONS

    return ACTIONS[key].label.lower() if key in ACTIONS else key


SETTINGS: dict[str, Setting] = {
    "freight.EveFreightRoute": Setting(
        "freight_routes",
        lambda route: f"Freight, {route}".replace("->", "→"),
        (
            "active",
            "isk_per_m3",
            "alliance_isk_per_m3",
            "collateral_modifier",
            "fixed_fee_millions",
            "xl_fee_millions",
            "min_fee_millions",
            "max_m3",
            "max_collateral",
            "expiration_days",
            "days_to_complete",
            "route_type",
            "shadow_contracts",
            "is_core",
            "origin_location",
            "destination_location",
        ),
        after_undo=_freight_log,
        labels={
            "isk_per_m3": "ISK per m³",
            "alliance_isk_per_m3": "alliance rate",
            "collateral_modifier": "collateral fee",
            "fixed_fee_millions": "fixed fee",
            "xl_fee_millions": "XL fee",
            "min_fee_millions": "minimum fee",
            "max_m3": "max volume",
            "expiration_days": "days to accept",
            "days_to_complete": "days to deliver",
        },
    ),
    "freight.FreightSettings": Setting(
        "freight_routes",
        _named("Freight"),
        (
            "corporation_id",
            "default_max_m3",
            "default_max_collateral",
            "default_expiration_days",
            "default_days_to_complete",
            "quote_disclaimer",
            "ships_hauler_limit",
            "ships_program_limit",
            "ships_fee_per_m3",
            "ships_deliver_days",
        ),
        superuser_fields=frozenset({"corporation_id"}),
        after_undo=_freight_log,
    ),
    "freight.FreightPricingSettings": Setting(
        "freight_routes",
        _named("Freight"),
        (
            "jfc_level",
            "jf_level",
            "jdc_level",
            "base_fuel_per_ly",
            "cyno_fee_millions",
            "highsec_gate_fee_millions",
            "hauler_pay_millions",
            "capacity_m3",
            "charge_return_leg",
            "corporation_free_collateral",
            "corporation_collateral_modifier",
            "standard_collateral_modifier",
            "highsec_collateral_modifier",
            "standard_max_collateral",
            "express_fee_millions",
            "express_expiration_days",
            "express_days_to_complete",
            "show_savings",
            "pushx_base_millions",
            "pushx_per_system_millions",
            "pushx_express_millions",
            "blackfrog_express_millions",
            "blackfrog_1jump_1b_millions",
            "blackfrog_1jump_4b_millions",
            "blackfrog_1jump_10b_millions",
            "blackfrog_2jump_1b_millions",
            "blackfrog_2jump_4b_millions",
            "blackfrog_2jump_10b_millions",
            "blackfrog_max_m3",
        ),
        after_undo=_freight_log,
    ),
    "freight.FreightBlockedStationType": Setting(
        "freight_routes",
        _under("Freight kickouts", "name"),
        ("type_id", "name", "note", "active"),
        undo_added=True,
        undo_removed=True,
    ),
    "freight.FreightServiceCorporation": Setting(
        "freight_routes",
        _under("Freight corporations", "name"),
        ("corporation_id", "name", "ticker"),
        undo_added=True,
        undo_removed=True,
    ),
    "buyback.EveBuybackSettings": Setting(
        "buyback",
        _named("Buyback"),
        (
            "active",
            "location",
            "demand_jita_buy",
            "surplus_jita_buy",
            "ore_refine",
            "extra_locations",
            "coordinators",
        ),
        extras={
            "extra_locations": Extra(
                _station_ids, _set_stations, _station_names
            ),
            "coordinators": Extra(
                _coordinator_ids, _set_coordinators, _coordinator_names
            ),
        },
        labels={
            "location": "main station",
            "extra_locations": "further stations",
        },
        problem=_station_problem,
    ),
    "buyback.BuybackAcceptedItem": Setting(
        "buyback",
        _under("Buyback items", "eve_type.name"),
        ("eve_type", "active", "category"),
        undo_added=True,
        undo_removed=True,
    ),
    "eveonline.EveLocation#hub": Setting(
        "market_hubs",
        _under("Market hubs", "location_name"),
        ("market_active", "prices_active"),
    ),
    "eveonline.EveLocation#delivery": Setting(
        "industry_settings",
        _under("Delivery locations", "location_name"),
        ("short_name", "industry_delivery"),
        visible_rows=_delivery_locations,
        problem=_delivery_problem,
        after_undo=_industry_log,
    ),
    "market.EveMarketContractExpectation": Setting(
        "market_hubs",
        _under("Keep in stock", "fitting.name"),
        ("fitting", "location", "quantity"),
        one_per=("fitting", "location"),
        undo_added=True,
        undo_removed=True,
    ),
    "market.EveMarketFittingExpectation": Setting(
        "market_hubs",
        _under("Keep in stock", "fitting.name"),
        ("fitting", "location", "quantity"),
        one_per=("fitting", "location"),
        undo_added=True,
        undo_removed=True,
    ),
    "market.EveMarketItemExpectation": Setting(
        "market_hubs",
        _under("Keep in stock", "item.name"),
        ("item", "location", "quantity"),
        one_per=("item", "location"),
        undo_added=True,
        undo_removed=True,
    ),
    "industry.IndustryLoyaltyPoint": Setting(
        "lp_desk",
        _under("LP desk", "name"),
        (
            "default_isk_per_lp",
            "sell_isk_per_lp",
            "express_isk_per_lp",
            "conversion_fee_percent",
            "purchase_contract_to",
            "is_active",
            "allow_buy",
            "allow_sell",
            "notes",
            "volume_discounts",
        ),
        extras={
            "volume_discounts": Extra(_volume_discounts, _set_volume_discounts)
        },
        labels={"volume_discounts": "volume discounts"},
        before_undo=_price_history_actor,
        problem=_lp_price_problem,
    ),
    "industry.IndustryProduct": Setting(
        "industry_settings",
        _under("Product strategy", "eve_type.name"),
        ("strategy",),
        after_undo=_industry_log,
    ),
    "srp.ShipReimbursementProgram": Setting(
        "srp_amounts",
        _under("SRP", "eve_type.name"),
        ("amount", "fleet_role"),
        extras={"amount": Extra(_srp_amount, _set_srp_amount)},
        labels={"amount": "amount", "fleet_role": "fleet role"},
    ),
    "taskboard.TaskRuleSetting": Setting(
        "task_rules",
        lambda row: f"Automatic tasks, {row.rule.replace('_', ' ')}",
        (
            "enabled",
            "stop_after_days",
            "claim_expires_days",
            "remind_after_days",
        ),
    ),
    "manage_hub.AssistantActionMode": Setting(
        "assistants",
        lambda mode: f"Assistants, {_action_label(mode.action)}",
        ("needs_approval",),
    ),
    "taskboard.TaskDigestSettings": Setting(
        "weekly_dm",
        _named("Weekly DM"),
        ("enabled", "weekday", "hour"),
    ),
    "learning.Learning": Setting(
        "guides",
        _under("Guides", "title"),
        (
            "slug",
            "title",
            "summary",
            "url",
            "content_kind",
            "thumbnail_url",
            "estimated_minutes",
            "published",
        ),
    ),
    "learning.Certificate": Setting(
        "certificates",
        _under("Certificates", "title"),
        (
            "slug",
            "title",
            "summary",
            "published",
            "sort_order",
            "personas",
            "guides",
        ),
        extras={"guides": Extra(_guide_slugs, _set_guides)},
        labels={"guides": "guides"},
        problem=_certificate_problem,
    ),
    "learning.MentorClass": Setting(
        "guides",
        _under("Classes", "title"),
        (
            "title",
            "summary",
            "outline",
            "minutes",
            "where",
            "requirements",
            "cover_image_url",
            "status",
        ),
        # Publishing and hiding are for a person who looks at the class.
        kept_fields=frozenset({"status"}),
        after_undo=_sync_class,
    ),
    "learning.MentorProfile": Setting(
        "guides",
        _mentor_title,
        ("status",),
        kept_fields=frozenset({"status"}),
    ),
    "creators.CreatorItem": Setting(
        "creators",
        _under("Creators", "title"),
        ("hidden", "featured"),
    ),
    "help_tickets.HelpRequestCategory": Setting(
        "help_tickets",
        _under("Help tickets", "title"),
        (
            "title",
            "description",
            "section",
            "tribe_group",
            "is_active",
        ),
        labels={"tribe_group": "goes to"},
        problem=_help_title_problem,
    ),
    # The panel is a posted message: moving it back posts it again.
    "help_tickets.HelpTicketPanel": Setting(
        "help_tickets",
        _named("Help ticket panel"),
        ("channel_id",),
        kept_fields=frozenset({"channel_id"}),
    ),
    "posts.EveTag": Setting(
        "post_tags",
        _under("Post tags", "tag"),
        ("tag",),
        problem=_tag_problem,
    ),
    "fleets.NpsiEventSource": Setting(
        "npsi_feeds",
        _under("NPSI calendar feeds", "name"),
        (
            "name",
            "feed_url",
            "fc_character_name",
            "default_audience",
            "enabled",
        ),
    ),
    # A new mode asks pilots to log in again, so it isn't undone from here.
    "esi_health.ScopeRollout": Setting(
        "esi_health",
        _under("ESI health", "label"),
        ("mode",),
        kept_fields=frozenset({"mode"}),
    ),
    # Opening or closing a survey stamps dates and counts the answers.
    "surveys.SurveyCampaign": Setting(
        "surveys",
        _under("Surveys", "title"),
        ("title", "status", "opens_at", "closes_at", "spotlight_questions"),
        kept_fields=frozenset({"status", "opens_at", "closes_at"}),
    ),
    # A pause moves the end date, and going live tells pilots.
    "campaigns.Campaign": Setting(
        "campaigns",
        _under("Campaigns", "name"),
        (
            "name",
            "tagline",
            "description_md",
            "status",
            "start_at",
            "end_at",
            "undisclosed",
            "ally_fleet_audience",
            "ally_fleet_srp",
            "structures_enabled",
            "timers_enabled",
            "theater_enabled",
            "fleets_enabled",
            "destruction_enabled",
            "pilots_enabled",
            "weekly_progress_enabled",
            "coordinator_scopes",
            "phases",
            "phase_title",
            "phase_description",
            "notice_title",
            "notice_md",
        ),
        labels={
            "coordinator_scopes": "what coordinators see",
            "phases": "lead-up phases",
            "notice_md": "notice",
        },
        kept_fields=frozenset(
            {
                "status",
                "undisclosed",
                "ally_fleet_audience",
                "ally_fleet_srp",
                "coordinator_scopes",
            }
        ),
        visible_rows=_known_campaigns,
        problem=_campaign_problem,
    ),
    "eveonline.FwPayoutEventCode": Setting(
        "payout_codes",
        _under("Payout codes", "event_code"),
        ("site_kind", "label", "confirmed", "confirmed_by", "confirmed_at"),
        after_undo=_rescore,
    ),
    "eveonline.EveCorporation": Setting(
        CORPORATION,
        lambda corporation: corporation.name,
        (
            "tagline",
            "new_pilots_line",
            "introduction",
            "biography",
            "highlights",
            "activity_summary",
            "activity_focus",
            "recruitment_active",
            "requirements",
        ),
        labels={
            "recruitment_active": "takes applications",
            "requirements": "interview topics",
        },
        corporation_id=lambda corporation: corporation.corporation_id,
    ),
    "applications.CorporationRequirement": Setting(
        CORPORATION,
        lambda rule: f"{rule.corporation.name}, "
        f"{rule.get_kind_display().lower()}",
        ("corporation", "kind", "params", "who", "importance", "position"),
        labels={"params": "requirement"},
        problem=_requirement_problem,
        undo_added=True,
        undo_removed=True,
        corporation_id=lambda rule: rule.corporation.corporation_id,
    ),
}
