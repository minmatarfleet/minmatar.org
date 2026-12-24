"""Tools that ask for a change on a settings screen (#3850, step 3): freight
prices and SRP amounts.

Who may use one is who may change the setting on the site (the gates in
``pilot.py``), and it is saved, now or once approved, by the site's own
endpoint (``manage_hub.assistant_actions``). One call changes one value. What
needs approval goes on the pilot's draft (``drafts.py``).
"""

from __future__ import annotations

import copy
import re
from datetime import timedelta

from django.utils import timezone

from freight.endpoints.get_freight_popular_routes import (
    freight_popular_routes,
)
from freight.helpers.freeform import (
    CORPORATION,
    HELIUM_ISOTOPES,
    HYDROGEN_ISOTOPES,
    NITROGEN_ISOTOPES,
    OXYGEN_ISOTOPES,
    STANDARD,
    FreightQuoteError,
    bank_systems,
    freeform_price,
    isotope_price,
    jump_path,
)
from freight.helpers.pricing import (
    STANDARD_MAX_M3,
    millions_to_isk,
    route_cost_isk,
    route_max_m3,
)
from freight.models import (
    EveFreightRoute,
    FreightChangeLog,
    FreightPricingSettings,
)
from manage_hub.assistant_actions import (
    ACTIONS,
    WHOLE_PERCENT,
    as_saved,
    target_of,
    values_now,
)
from manage_hub.assistant_requests import Ask
from srp.coverage import covered_percent
from srp.models import ShipReimbursementProgram

from .arguments import choice_of, misfit, need, text
from .models import AgentArea
from .price_rules import (
    EVIDENCE_PROPERTY,
    About,
    Price,
    check_evidence,
    check_price,
)
from .rules import PRICE_DRIFT_DAYS, Action, ChangeTool, Plan, one_match

NONE = "none"
SWITCH = {"on": True, "off": False}
NUMBER = re.compile(r"-?\d{1,18}(\.\d{1,6})?")

ISOTOPES = {
    HELIUM_ISOTOPES: "Helium Isotopes",
    OXYGEN_ISOTOPES: "Oxygen Isotopes",
    NITROGEN_ISOTOPES: "Nitrogen Isotopes",
    HYDROGEN_ISOTOPES: "Hydrogen Isotopes",
}

ROUTE = "freight.route"
PRICING = "freight.pricing"
SRP_AMOUNT = "srp.amount"
BUYBACK_RATES = "buyback.rates"
LP_PRICES = "lp.prices"

# What changes the price of a haul. The rest are limits, days and switches.
PRICES = {
    ROUTE: frozenset(
        {
            "isk_per_m3",
            "alliance_isk_per_m3",
            "collateral_modifier",
            "fixed_fee_millions",
            "xl_fee_millions",
            "min_fee_millions",
        }
    ),
    PRICING: frozenset(
        {
            "base_fuel_per_ly",
            "cyno_fee_millions",
            "highsec_gate_fee_millions",
            "hauler_pay_millions",
            "charge_return_leg",
            "corporation_free_collateral",
            "corporation_collateral_modifier",
            "standard_collateral_modifier",
            "highsec_collateral_modifier",
            "express_fee_millions",
        }
    ),
    SRP_AMOUNT: frozenset({"amount"}),
    BUYBACK_RATES: frozenset(
        {"demand_jita_buy", "surplus_jita_buy", "ore_refine"}
    ),
    LP_PRICES: frozenset(
        {"default_isk_per_lp", "sell_isk_per_lp", "conversion_fee_percent"}
    ),
}


# Values --------------------------------------------------------------------


def show(value, unit: str) -> str:
    """A value in the words the pilot uses: "8%", "300 ISK per m³"."""
    if value is None:
        return NONE
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return "on" if value else "off"
    if unit in ("%", WHOLE_PERCENT):
        return f"{value * 100 if unit == '%' else value:.10g}%"
    if isinstance(value, str):
        return value
    number = f"{value:,.6f}".rstrip("0").rstrip(".")
    return f"{number} {unit}".strip()


def read(value: str, unit: str, switch: bool):
    """What the assistant sent, as the site stores it."""
    sent = value.strip()
    if switch:
        if sent.casefold() not in SWITCH:
            raise misfit(f"value must be on or off, not “{sent[:40]}”.")
        return SWITCH[sent.casefold()]
    if sent.casefold() == NONE:
        return None
    number = sent.replace(",", "").removesuffix("%").strip()
    if (
        not NUMBER.fullmatch(number)
        or sent.endswith("%")
        and unit not in ("%", WHOLE_PERCENT)
    ):
        raise misfit(
            f"value must be a plain number in {unit or 'units'}, such as "
            f"{'1.5' if '%' in unit else '350'}, not “{sent[:40]}”."
        )
    if unit == "%":
        return round(float(number) / 100, 10)
    return float(number) if "." in number else int(number)


def _is_switch(target, name: str) -> bool:
    return isinstance(getattr(target, name, None), bool)


def _plan(user, key: str, target_id: int, name: str, args: dict, **about):
    """One value of one row: checked against every price rule.

    ``about`` says how this setting is judged: ``title``, ``lately(target)``,
    ``base(target)`` for an empty price, ``effect(target, name, value)`` and
    ``evidence``, what may speak for it."""
    action = ACTIONS[key]
    unit = action.fields[name]
    target = target_of(action, target_id)
    old = values_now(action, target, [name])[name]
    asked = read(need(args, "value", "This"), unit, _is_switch(target, name))
    new = as_saved(action, {name: asked})[name]
    if new is None and old is not None:
        # The site's form reads an empty box as "leave it" for the rest.
        field = target._meta.get_field(name) if name != "amount" else None
        if field is None or not field.null:
            raise misfit(f"{name} can't be none.")

    needed, warning, effect = 0, "", []
    if name in PRICES.get(key, ()) and new != old:
        if isinstance(old, bool):
            needed, warning = 2, "It turns part of the price on or off"
        else:
            base = about["base"](target) if "base" in about else None
            warning = check_price(
                Price(
                    about["title"],
                    base if old is None else old,
                    base if new is None else new,
                    lambda value: show(value, unit),
                    [
                        (
                            base if before is None else before,
                            base if after is None else after,
                        )
                        for before, after in about["lately"](target)
                    ],
                )
            )
            needed = 2 if warning else 1
        effect = about["effect"](target, name, new)
    evidence = check_evidence(
        args.get("evidence", ""), about["evidence"], needed
    )
    case = {
        name: value
        for name, value in (
            ("evidence", evidence),
            ("effect", effect),
            ("warning", warning),
        )
        if value
    }

    def now() -> str:
        fresh = target_of(action, target_id)
        return show(values_now(action, fresh, [name])[name], unit)

    return Plan(
        target=about["title"],
        before=show(old, unit),
        after=show(new, unit),
        save=None,
        now=now,
        about=case,
        old={name: old},
        ask=Ask(key, target_id, {name: new}, why=case),
    )


def _week_ago():
    return timezone.now() - timedelta(days=PRICE_DRIFT_DAYS)


# Freight ---------------------------------------------------------------------


def _logged(value: str) -> float | None:
    try:
        return float(value)
    except ValueError:
        return None


def _freight_log(target: str, name: str, target_id: int | None = None):
    rows = FreightChangeLog.objects.filter(
        target=target,
        field=name,
        action=FreightChangeLog.Action.CHANGED,
        created_at__gte=_week_ago(),
    )
    if target_id is not None:
        rows = rows.filter(target_id=target_id)
    return [
        (_logged(old), _logged(new))
        for old, new in rows.values_list("old_value", "new_value")
    ]


def _route_log(route: EveFreightRoute, name: str) -> list[tuple]:
    rows = _freight_log(FreightChangeLog.Target.ROUTE, name, route.pk)
    if name == "alliance_isk_per_m3" and route.alliance_isk_per_m3 is None:
        # Until now it moved with the standard price.
        rows += _freight_log(
            FreightChangeLog.Target.ROUTE, "isk_per_m3", route.pk
        )
    return rows


def _isk(value: float) -> str:
    return f"{value / 1_000_000:,.1f}M ISK"


# Five hauls, from a small one to a full load.
HAUL_SHARES = (0.05, 0.15, 0.3, 0.6, 1)
HAUL_COLLATERAL = 1_000_000_000


def _route_effect(route: EveFreightRoute, name: str, value) -> list[str]:
    changed = copy.copy(route)
    setattr(changed, name, value)
    if name == "alliance_isk_per_m3":
        before, after = copy.copy(route), changed
        for priced in (before, after):
            if priced.alliance_isk_per_m3 is not None:
                priced.isk_per_m3 = priced.alliance_isk_per_m3
    else:
        before, after = route, changed
    most = route_max_m3(route) or STANDARD_MAX_M3
    collateral = min(HAUL_COLLATERAL, route.max_collateral or HAUL_COLLATERAL)
    volumes = [round(most * share) for share in HAUL_SHARES]
    if name == "xl_fee_millions":
        # Charged only above a jump freighter's standard load.
        volumes[-1] = max(volumes[-1], STANDARD_MAX_M3 + 1)
    return [
        f"{m3:,} m³ with {collateral / 1e9:g}B collateral: "
        f"{_isk(route_cost_isk(before, m3, collateral))} → "
        f"{_isk(route_cost_isk(after, m3, collateral))}"
        for m3 in volumes
    ]


def _pricing_effect(settings, name: str, value) -> list[str]:
    """The busiest lanes, with freeform's price for a full load."""
    changed = copy.copy(settings)
    setattr(changed, name, value)
    service = CORPORATION if name.startswith("corporation_") else STANDARD
    # Alliance logistics carries the first billions free.
    collateral = 10_000_000_000 if service == CORPORATION else HAUL_COLLATERAL
    systems, price = bank_systems(), isotope_price()

    def cost(origin, destination, priced) -> int:
        path = jump_path(
            origin, destination, priced, price=price, systems=systems
        )
        _, parts = freeform_price(
            path, 0, collateral, service=service, settings=priced, price=price
        )
        total = parts["volume_cost"] + parts["collateral"]
        if name == "express_fee_millions":
            total += millions_to_isk(priced.express_fee_millions)
        return total

    lines = []
    for origin, destination in _lanes(systems):
        try:
            before = cost(origin, destination, settings)
            after = cost(origin, destination, changed)
        except FreightQuoteError:
            continue
        lines.append(
            f"{origin.name} → {destination.name}, a full load with "
            f"{collateral / 1e9:g}B collateral: {_isk(before)} → {_isk(after)}"
        )
    return lines


def _lanes(systems: dict) -> list[tuple]:
    """Up to five pairs of systems: the busiest, then others we serve."""
    pairs = [
        (route.origin.solar_system_id, route.destination.solar_system_id)
        for route in freight_popular_routes()
    ]
    hub = 30000142  # Jita
    if hub in systems:
        pairs += [(hub, pk) for pk in sorted(systems) if pk != hub]
    lanes = [
        (systems[start], systems[end])
        for start, end in dict.fromkeys(pairs)
        if start in systems and end in systems
    ]
    return lanes[:5]


def _plan_route(user, args: dict, name: str) -> Plan:
    routes = {
        str(route.pk): (str(route).replace("->", "→"), route)
        for route in EveFreightRoute.objects.select_related(
            "origin_location", "destination_location"
        ).order_by("pk")
    }
    route = one_match("route", need(args, "route", "route"), routes)
    places = {route.origin_location_id, route.destination_location_id} - {None}
    label = str(route).replace("->", "→")
    return _plan(
        user,
        ROUTE,
        route.pk,
        name,
        args,
        title=f"{label}, {name}",
        # An empty alliance price is the standard one.
        base=lambda row: (
            row.isk_per_m3 if name == "alliance_isk_per_m3" else None
        ),
        lately=lambda row: _route_log(row, name),
        effect=_route_effect,
        evidence=About(user, places=frozenset(places), items=ISOTOPES),
    )


def _plan_pricing(user, args: dict, name: str) -> Plan:
    if args.get("route"):
        raise misfit("freeform_prices are for every freeform haul: no route.")
    return _plan(
        user,
        PRICING,
        FreightPricingSettings.load().pk,
        name,
        args,
        title=f"Freeform freight, {name}",
        lately=lambda row: _freight_log(
            FreightChangeLog.Target.SETTINGS, name
        ),
        effect=_pricing_effect,
        evidence=About(user, places=None, items=ISOTOPES),
    )


def _plan_freight(user, args: dict) -> Plan:
    verb, name = args["change"], args["field"]
    key = FREIGHT_ACTIONS[verb].setting
    if name not in ACTIONS[key].fields:
        raise misfit(
            f"{verb} has no {name}. It has {', '.join(ACTIONS[key].fields)}."
        )
    return (_plan_route if verb == "route" else _plan_pricing)(
        user, args, name
    )


FREIGHT_ACTIONS = {
    "route": Action(
        (
            "Does the return route change too?",
            "What does a common haul cost a pilot before and after?",
            "Did the pilot name this route and this value?",
        ),
        setting=ROUTE,
    ),
    "freeform_prices": Action(
        (
            "Which hauls does this change?",
            "What does a common haul cost a pilot before and after?",
            "Did the pilot name this setting and this value?",
        ),
        setting=PRICING,
    ),
}


# SRP -------------------------------------------------------------------------


def _amounts_lately(program: ShipReimbursementProgram) -> list[tuple]:
    values = list(
        program.amounts.order_by("created_at", "id").values_list(
            "created_at", "srp_value"
        )
    )
    since = _week_ago()
    return [
        (old, new)
        for (_, old), (created, new) in zip(values, values[1:])
        if created and created >= since
    ]


def _amount_effect(program, name: str, value) -> list[str]:
    # pylint: disable=unused-argument
    now = values_now(ACTIONS[SRP_AMOUNT], program, ["amount"])["amount"]
    before, after = (
        covered_percent(amount, program.typical_value)
        for amount in (now, value)
    )
    lines = [f"One loss pays {_isk(now)} → {_isk(value)}"]
    if before and after:
        lines.append(f"Share of a fitted ship: about {before}% → {after}%")
    return lines


def _plan_srp(user, args: dict) -> Plan:
    programs = {
        str(program.pk): (program.eve_type.name, program)
        for program in ShipReimbursementProgram.objects.select_related(
            "eve_type"
        ).order_by("pk")
    }
    program = one_match("ship", need(args, "ship", "amount"), programs)
    ship = program.eve_type
    return _plan(
        user,
        SRP_AMOUNT,
        program.pk,
        "amount",
        args,
        title=f"SRP for a {ship.name}",
        lately=_amounts_lately,
        effect=_amount_effect,
        evidence=About(user, ship_type_id=ship.pk, items={ship.pk: ship.name}),
    )


SRP_ACTIONS = {
    "amount": Action(
        (
            "What does a loss of this ship cost, and where is that from?",
            "Should other ships of its class change too?",
            "Did the pilot name this ship and this amount?",
        ),
        setting=SRP_AMOUNT,
    ),
}


def _units(key: str) -> str:
    return ", ".join(
        f"{name} ({unit})" if unit else name
        for name, unit in ACTIONS[key].fields.items()
    )


SETTING_TOOLS = (
    ChangeTool(
        "change_freight",
        AgentArea.FREIGHT,
        "Ask for a change to a freight route's price or limits, or to the "
        "prices of freeform hauls. One value a call. A price needs evidence. "
        "It goes on a draft for approval, and send_request sends it.",
        {
            "change": choice_of(
                "route for one route, freeform_prices for hauls without one.",
                FREIGHT_ACTIONS,
            ),
            "route": text(
                "For route: its name, such as Jita → Rens, or its id."
            ),
            "field": choice_of(
                f"Which value. Of a route: {_units(ROUTE)}. Of "
                f"freeform_prices: {_units(PRICING)}.",
                dict.fromkeys(
                    [*ACTIONS[ROUTE].fields, *ACTIONS[PRICING].fields]
                ),
            ),
            "value": text(
                "The new value: a plain number in the field's unit (1.5 for "
                "1.5%), on or off, or none for no limit.",
                40,
            ),
            "evidence": EVIDENCE_PROPERTY,
        },
        ("change", "field", "value"),
        "change",
        FREIGHT_ACTIONS,
        _plan_freight,
        ("change", "route", "field"),
    ),
    ChangeTool(
        "change_srp_amount",
        AgentArea.SRP,
        "Ask for a change to what ship reimbursement (SRP) pays for one "
        "ship. Needs evidence. It goes on a draft for approval, and "
        "send_request sends it. It never approves or pays a claim.",
        {
            "change": choice_of("What changes: the amount.", SRP_ACTIONS),
            "ship": text("The ship, by name, as SRP lists it."),
            "value": text(
                "The new amount in ISK, a plain number: 250000000.", 40
            ),
            "evidence": EVIDENCE_PROPERTY,
        },
        ("change", "ship", "value"),
        "change",
        SRP_ACTIONS,
        _plan_srp,
        ("ship",),
    ),
)
