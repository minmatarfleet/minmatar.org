"""Admin's "Find a setting": settings by name or value, with what they are now.

``FIELDS`` are the settings a screen has one of ("Buyback, in demand").
``ROWS`` are the lists on a screen, found by a name ("Jita → Rens"). Only
the screens a person can open are searched, and only the rows those show them
(``visible_rows`` in settings_list.py, as in Changes). A new setting needs its line
here to be found; the screens themselves are found by the website, which has
their names.
"""

import re
from dataclasses import dataclass
from typing import Any, Callable, Optional

from django.apps import apps
from django.core.exceptions import FieldDoesNotExist
from django.db.models import (
    Case,
    F,
    FloatField,
    IntegerField,
    OuterRef,
    Q,
    Subquery,
    When,
)

from groups.helpers.feature_access import can_use_feature
from manage_hub.screens import reachable_screens, save_feature
from manage_hub.settings_list import SETTINGS
from freight.models import EveFreightRoute
from srp.models import ShipReimbursementProgramAmount
from taskboard.models import TaskRuleSetting

MIN_LENGTH = 2
ROW_LIMIT = 20

# How the website writes a value: "300 ISK per m³", "80%".
ISK, ISK_M3, ISK_LP = "ISK", "ISK per m³", "ISK per LP"
M3, DAYS, PERCENT = "m³", "days", "%"


@dataclass(frozen=True)
class Found:
    screen: str
    label: str
    value: Any = None
    unit: str = ""
    # The screen's ?section= the setting is on, where it has sections.
    section: str = ""


@dataclass(frozen=True)
class Field:
    screen: str
    # What the screen is about, which also counts when matching.
    area: str
    model: str
    name: str
    label: str
    unit: str = ""
    section: str = ""
    # Stored in millions, or as a share of one.
    scale: float = 1


@dataclass(frozen=True)
class Rows:
    screen: str
    area: str
    model: str
    # Every word has to be in one of these, or in the area's name.
    lookups: tuple[str, ...]
    label: Callable[[Any], str]
    value: Callable[[Any], Any] = lambda row: None
    unit: Callable[[Any], str] = lambda row: ""
    section: str = ""
    related: tuple[str, ...] = ()
    order: tuple[str, ...] = ("pk",)
    # Which rows the screen lists.
    where: Optional[Q] = None
    annotate: Optional[Callable[[], dict]] = None
    # The number each row shows, to find it by: lookup and scale.
    numbers: tuple[tuple[str, float], ...] = ()
    # The key in settings_list.SETTINGS that hides some rows from a manager.
    limited_by: str = ""
    # Shown only to who may save them, on a screen that others open too.
    savers_only: bool = False
    # What the list is called when its name alone was typed; the area if blank.
    title: str = ""


def _freight(section, model, *rows) -> list[Field]:
    return [
        Field("freight_routes", "Freight", model, *row, section=section)
        for row in rows
    ]


_PRICING = "freight.FreightPricingSettings"
_SERVICE = "freight.FreightSettings"
_BUYBACK = "buyback.EveBuybackSettings"
_WEEKLY = "taskboard.TaskDigestSettings"
_MILLION = 1_000_000

FIELDS: list[Field] = [
    *_freight(
        "pricing",
        _PRICING,
        ("jfc_level", "Jump Fuel Conservation level"),
        ("jf_level", "Jump Freighters level"),
        ("jdc_level", "Jump Drive Calibration level"),
        ("base_fuel_per_ly", "Base isotopes per LY"),
        ("capacity_m3", "Cargo per trip", M3),
        ("charge_return_leg", "Charge the trip home"),
    ),
    *(
        Field(
            "freight_routes",
            "Freight",
            _PRICING,
            name,
            label,
            ISK,
            section,
            _MILLION,
        )
        for name, label, section in (
            ("cyno_fee_millions", "Per cyno", "pricing"),
            ("highsec_gate_fee_millions", "Highsec gates", "pricing"),
            ("hauler_pay_millions", "Hauler pay", "pricing"),
            ("express_fee_millions", "Express fee", "addons"),
        )
    ),
    *_freight(
        "addons",
        _PRICING,
        ("express_expiration_days", "Express, days to accept", DAYS),
        ("express_days_to_complete", "Express, days to deliver", DAYS),
        ("show_savings", "Show savings against other haulers"),
    ),
    *_freight(
        "collateral",
        _PRICING,
        ("corporation_free_collateral", "Free corporation collateral", ISK),
        ("standard_max_collateral", "Max collateral", ISK),
    ),
    *(
        Field(
            "freight_routes",
            "Freight",
            _PRICING,
            name,
            label,
            PERCENT,
            "collateral",
            100,
        )
        for name, label in (
            ("standard_collateral_modifier", "Collateral fee"),
            ("highsec_collateral_modifier", "Highsec collateral fee"),
            ("corporation_collateral_modifier", "Corporation collateral fee"),
        )
    ),
    *_freight(
        "service",
        _SERVICE,
        ("default_max_m3", "New routes, max volume", M3),
        ("default_max_collateral", "New routes, max collateral", ISK),
        ("default_expiration_days", "New routes, days to accept", DAYS),
        ("default_days_to_complete", "New routes, days to deliver", DAYS),
        ("quote_disclaimer", "Quote disclaimer"),
    ),
    *_freight(
        "ships",
        _SERVICE,
        ("ships_hauler_limit", "Ships, a new hauler's limit", ISK),
        ("ships_program_limit", "Ships, limit for all haulers", ISK),
        ("ships_fee_per_m3", "Ships, fee", ISK_M3),
        ("ships_deliver_days", "Ships, days to deliver", DAYS),
    ),
    Field("buyback", "Buyback", _BUYBACK, "active", "Buyback open"),
    Field("buyback", "Buyback", _BUYBACK, "location", "Main station"),
    Field(
        "buyback", "Buyback", _BUYBACK, "extra_locations", "Further stations"
    ),
    Field("buyback", "Buyback", _BUYBACK, "coordinators", "Coordinators"),
    *(
        Field("buyback", "Buyback", _BUYBACK, name, label, PERCENT, scale=100)
        for name, label in (
            ("demand_jita_buy", "In demand, share of Jita buy"),
            ("surplus_jita_buy", "Surplus, share of Jita buy"),
            ("ore_refine", "Ore refining yield"),
        )
    ),
    Field("weekly_dm", "Weekly DM", _WEEKLY, "enabled", "Weekly DM"),
    Field("weekly_dm", "Weekly DM", _WEEKLY, "hour", "Weekly DM, EVE hour"),
]


def _place(location) -> str:
    return location.short_name or location.location_name if location else "?"


def _route_price(route):
    if not route.active:
        return "Off"
    if route.route_type == route.RouteType.FIXED:
        return route.fixed_fee_millions * _MILLION
    return route.isk_per_m3


def _route_unit(route) -> str:
    if not route.active:
        return ""
    return ISK if route.route_type == route.RouteType.FIXED else ISK_M3


def _shown_price() -> dict:
    """The number a route's row shows: a switched-off route shows none."""
    fixed = EveFreightRoute.RouteType.FIXED
    return {
        "shown_price": Case(
            When(active=False, then=None),
            When(route_type=fixed, then=F("fixed_fee_millions") * _MILLION),
            default=F("isk_per_m3"),
            output_field=FloatField(null=True),
        )
    }


def _latest_amount() -> dict:
    amounts = ShipReimbursementProgramAmount.objects.filter(
        program=OuterRef("pk")
    ).order_by("-created_at", "-id")
    return {"now_pays": Subquery(amounts.values("srp_value")[:1])}


def _stock(model: str, name: str, kind: str = "") -> Rows:
    return Rows(
        "market_hubs",
        "Keep in stock",
        model,
        (
            f"{name}__name",
            "location__location_name",
            "location__short_name",
        ),
        lambda row: f"{getattr(row, name).name}, {_place(row.location)}{kind}",
        lambda row: row.quantity,
        related=(name, "location"),
        order=(f"{name}__name",),
        numbers=(("quantity", 1),),
    )


ROWS: list[Rows] = [
    Rows(
        "freight_routes",
        "Freight routes",
        "freight.EveFreightRoute",
        (
            "origin_location__short_name",
            "origin_location__location_name",
            "destination_location__short_name",
            "destination_location__location_name",
        ),
        lambda route: f"{_place(route.origin_location)} → "
        f"{_place(route.destination_location)}",
        _route_price,
        _route_unit,
        section="routes",
        related=("origin_location", "destination_location"),
        order=("-active", "pk"),
        annotate=_shown_price,
        numbers=(("shown_price", 1),),
    ),
    Rows(
        "freight_routes",
        "Freight kickouts",
        "freight.FreightBlockedStationType",
        ("name",),
        lambda row: f"Kickout, {row.name}",
        lambda row: row.active,
        section="blocked",
        order=("name",),
    ),
    Rows(
        "buyback",
        "Buyback items",
        "buyback.BuybackAcceptedItem",
        ("eve_type__name",),
        lambda item: item.eve_type.name,
        lambda item: item.active,
        related=("eve_type",),
        order=("eve_type__name",),
    ),
    Rows(
        "lp_desk",
        "LP desk",
        "industry.IndustryLoyaltyPoint",
        ("name",),
        lambda row: row.name,
        lambda row: row.default_isk_per_lp,
        lambda row: ISK_LP,
        order=("name",),
        section="prices",
        numbers=(("default_isk_per_lp", 1),),
        savers_only=True,
    ),
    Rows(
        "market_hubs",
        "Market hubs",
        "eveonline.EveLocation",
        ("location_name", "short_name"),
        lambda row: row.location_name,
        where=Q(market_active=True) | Q(prices_active=True),
        order=("location_name",),
    ),
    _stock("market.EveMarketContractExpectation", "fitting", ", contracts"),
    _stock("market.EveMarketFittingExpectation", "fitting", ", sell orders"),
    _stock("market.EveMarketItemExpectation", "item"),
    Rows(
        "industry_settings",
        "Delivery locations",
        "eveonline.EveLocation",
        ("location_name", "short_name"),
        lambda row: row.location_name,
        where=Q(industry_delivery=True),
        order=("location_name",),
        limited_by="eveonline.EveLocation#delivery",
    ),
    Rows(
        "industry_settings",
        "Product strategy",
        "industry.IndustryProduct",
        ("eve_type__name",),
        lambda row: row.eve_type.name,
        lambda row: row.get_strategy_display(),
        related=("eve_type",),
        order=("eve_type__name",),
    ),
    Rows(
        "srp_amounts",
        "SRP Ship Reimbursement",
        "srp.ShipReimbursementProgram",
        ("eve_type__name",),
        lambda row: row.eve_type.name,
        lambda row: row.now_pays,
        lambda row: ISK,
        related=("eve_type",),
        order=("eve_type__name",),
        annotate=_latest_amount,
        title="Ship Reimbursement amounts",
        numbers=(("now_pays", 1),),
    ),
    Rows(
        "help_tickets",
        "Help tickets",
        "help_tickets.HelpRequestCategory",
        ("title", "tribe_group__name"),
        lambda row: row.title,
        lambda row: row.tribe_group.name if row.tribe_group else None,
        related=("tribe_group",),
        order=("title",),
    ),
    Rows(
        "post_tags",
        "Post tags",
        "posts.EveTag",
        ("tag",),
        lambda row: row.tag,
        order=("tag",),
    ),
    Rows(
        "npsi_feeds",
        "NPSI calendar feeds",
        "fleets.NpsiEventSource",
        ("name", "fc_character_name"),
        lambda row: row.name,
        lambda row: row.enabled,
        order=("name",),
    ),
    Rows(
        "esi_health",
        "ESI scopes",
        "esi_health.ScopeRollout",
        ("label", "scope"),
        lambda row: row.label,
        lambda row: row.get_mode_display(),
        order=("label",),
    ),
    Rows(
        "payout_codes",
        "Payout codes",
        "eveonline.FwPayoutEventCode",
        ("event_code", "label"),
        lambda row: str(row.event_code),
        lambda row: row.label or None,
        order=("event_code",),
    ),
    Rows(
        "surveys",
        "Surveys",
        "surveys.SurveyCampaign",
        ("title",),
        lambda row: row.title,
        lambda row: row.get_status_display(),
        order=("-pk",),
    ),
    Rows(
        "campaigns",
        "Campaigns",
        "campaigns.Campaign",
        ("name", "tagline"),
        lambda row: row.name,
        lambda row: row.get_status_display(),
        order=("-pk",),
        limited_by="campaigns.Campaign",
    ),
]


def _left_to_match(words: list[str], area: str) -> list[str]:
    """The words the area's name doesn't already answer."""
    return [word for word in words if word not in area.lower()]


_SCALES = {"": 1, "k": 1_000, "m": 1_000_000, "b": 1_000_000_000}


def _number(word: str) -> Optional[float]:
    """220,000,000, 220m and 80% as numbers, the way the page writes them."""
    match = re.fullmatch(r"(\d+(?:\.\d+)?)([kmb]?)%?", word.replace(",", ""))
    return float(match[1]) * _SCALES[match[2]] if match else None


def _is_value(word: str, value) -> bool:
    if isinstance(value, str):
        return word in value.lower()
    if value is None or isinstance(value, bool):
        return False
    number = _number(word)
    return number is not None and abs(float(value) - number) < 1e-6


def _field_value(field: Field, loaded: dict[str, Any]):
    if field.model not in loaded:
        loaded[field.model] = apps.get_model(field.model).load()
    extra = SETTINGS[field.model].extras.get(field.name)
    if extra and extra.text:
        return extra.text(loaded[field.model]) or None
    value = getattr(loaded[field.model], field.name)
    if field.name == "location":
        return _place(value) if value else None
    if value is not None and field.scale != 1:
        return round(value * field.scale, 4)
    return value


def _find_fields(words, screens) -> list[Found]:
    found = []
    loaded: dict[str, Any] = {}
    for field in FIELDS:
        if field.screen not in screens:
            continue
        value = _field_value(field, loaded)
        label = field.label.lower()
        matched = {
            word for word in words if word in label or _is_value(word, value)
        }
        if matched and matched.issuperset(_left_to_match(words, field.area)):
            found.append(
                Found(
                    field.screen, field.label, value, field.unit, field.section
                )
            )
    return found


def _find_rules(words, screens) -> list[Found]:
    """Every automatic task the screen lists, saved settings or not."""
    # The rules import the approvals, which import this module.
    # pylint: disable=import-outside-toplevel
    from taskboard.rules import RULES

    screen, area = "task_rules", "Automatic tasks"
    rest = _left_to_match(words, area)
    if screen not in screens:
        return []
    if not rest:
        return [Found(screen, area)]
    rules = [
        rule
        for rule in RULES.values()
        if all(word in rule.label.lower() for word in rest)
    ]
    if not rules:
        return []
    enabled = dict(TaskRuleSetting.objects.values_list("rule", "enabled"))
    return [
        Found(screen, rule.label, enabled.get(rule.code, True))
        for rule in rules
    ]


def _word_matches(kind: Rows, word: str) -> Q:
    matches = Q()
    for lookup in kind.lookups:
        matches |= Q(**{f"{lookup}__icontains": word})
    number = _number(word)
    if number is not None:
        for lookup, scale in kind.numbers:
            stored = number / scale
            # An integer column would match 0.5 as 0.
            if stored.is_integer() or not _is_integer(kind, lookup):
                matches |= Q(**{lookup: stored})
    return matches


def _is_integer(kind: Rows, lookup: str) -> bool:
    try:
        field = apps.get_model(kind.model)._meta.get_field(lookup)
    except FieldDoesNotExist:
        return lookup != "shown_price"
    return isinstance(field, IntegerField)


def _find_rows(user, words, screens) -> list[Found]:
    found = []
    for kind in ROWS:
        if kind.screen not in screens:
            continue
        if kind.savers_only and not can_use_feature(
            user, save_feature(kind.screen)
        ):
            continue
        rest = _left_to_match(words, kind.area)
        if not rest:
            # Only the list's name was typed: the list, not its rows.
            area = Found(
                kind.screen, kind.title or kind.area, section=kind.section
            )
            if area not in found:
                found.append(area)
            continue
        rows = apps.get_model(kind.model).objects.all()
        if kind.limited_by:
            seen = SETTINGS[kind.limited_by].visible_rows(user)
            rows = rows.filter(pk__in=seen.values("pk"))
        if kind.where is not None:
            rows = rows.filter(kind.where)
        if kind.annotate:
            rows = rows.annotate(**kind.annotate())
        for word in rest:
            rows = rows.filter(_word_matches(kind, word))
        rows = rows.select_related(*kind.related) if kind.related else rows
        found += [
            Found(
                kind.screen,
                kind.label(row),
                kind.value(row),
                kind.unit(row),
                kind.section,
            )
            for row in rows.order_by(*kind.order)[:ROW_LIMIT]
        ]
    return found


def find_settings(user, query: str) -> list[Found]:
    words = query.lower().split()
    if len(query.strip()) < MIN_LENGTH:
        return []
    screens = {
        screen.key: n for n, screen in enumerate(reachable_screens(user))
    }
    found = (
        _find_fields(words, screens)
        + _find_rows(user, words, screens)
        + _find_rules(words, screens)
    )
    # In the list's order, with a screen's own settings before its rows.
    return sorted(found, key=lambda row: screens[row.screen])
