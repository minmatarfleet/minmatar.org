"""What a pilot's assistant can change on the settings screens.

Each ``Action`` saves through the website's own endpoint, so its checks, its
transaction and its log are the site's. It has one mode: done right away,
or waiting for a person (docs/architecture/assistant-actions.md). ``needs_
approval`` here is where it starts; a superuser's choice is an
``AssistantActionMode`` row. An action this file doesn't know needs approval,
and can't be done.
"""

from dataclasses import dataclass, field
from importlib import import_module
from typing import Any, Callable, get_type_hints

from django.core.exceptions import ValidationError as InvalidValue
from django.db import DataError
from pydantic import ValidationError

from agent_access.site_calls import SiteRefused, call
from manage_hub.changes import plain, read_values, stored
from manage_hub.models import AssistantActionMode
from manage_hub.settings_list import SETTINGS

FREIGHTERS = "supply.freighters"
MINING = "supply.mining"
LOYALTY_POINTS = "supply.loyalty-points"
# The Supply group that builds what the alliance orders.
PRODUCTION = "supply.production"
# 12 is 12%.
WHOLE_PERCENT = "whole %"
# No group runs it: superusers decide.
SUPERUSERS = ""


@dataclass(frozen=True)
class Action:
    key: str
    # What its switch says under Admin › Site › Assistants.
    label: str
    # Keys of manage_hub.screens, for the area it is listed in.
    area: str
    screen: str
    # A key of SETTINGS: which row changes, and how its values are read.
    setting: str
    # "module:function" of the endpoint that saves it.
    endpoint: str
    # What may be asked for, by the setting's field, with the unit it is in.
    # A "%" is stored as a share of one: 0.8 is 80%. A WHOLE_PERCENT isn't.
    fields: dict[str, str]
    # Who approves: a tribe group's code, or SUPERUSERS.
    approver: str = SUPERUSERS
    needs_approval: bool = True
    # The endpoint's path parameter, and the row's attribute it takes.
    target_param: str = ""
    target_attribute: str = "pk"
    # The field a change is about when its title doesn't say.
    headline: str = ""
    # Where the endpoint's body calls a field something else.
    body_names: dict[str, str] = field(default_factory=dict)

    @property
    def model_setting(self):
        return SETTINGS[self.setting]


_ACTIONS = (
    Action(
        "freight.route",
        "Route prices and limits",
        "market",
        "freight_routes",
        "freight.EveFreightRoute",
        "freight.endpoints.manage.patch_manage_route:patch_manage_route",
        {
            "isk_per_m3": "ISK per m³",
            "alliance_isk_per_m3": "ISK per m³",
            "collateral_modifier": "%",
            "fixed_fee_millions": "M ISK",
            "xl_fee_millions": "M ISK",
            "min_fee_millions": "M ISK",
            "max_m3": "m³",
            "max_collateral": "ISK",
            "expiration_days": "days",
            "days_to_complete": "days",
            "active": "",
        },
        approver=FREIGHTERS,
        target_param="route_id",
        headline="isk_per_m3",
    ),
    Action(
        "freight.pricing",
        "Freeform, add-on and collateral prices",
        "market",
        "freight_routes",
        "freight.FreightPricingSettings",
        "freight.endpoints.manage.patch_manage_pricing:patch_manage_pricing",
        {
            "base_fuel_per_ly": "",
            "cyno_fee_millions": "M ISK",
            "highsec_gate_fee_millions": "M ISK",
            "hauler_pay_millions": "M ISK",
            "capacity_m3": "m³",
            "charge_return_leg": "",
            "corporation_free_collateral": "ISK",
            "corporation_collateral_modifier": "%",
            "standard_collateral_modifier": "%",
            "highsec_collateral_modifier": "%",
            "standard_max_collateral": "ISK",
            "express_fee_millions": "M ISK",
            "express_expiration_days": "days",
            "express_days_to_complete": "days",
        },
        approver=FREIGHTERS,
    ),
    Action(
        "buyback.rates",
        "Buyback rates",
        "market",
        "buyback",
        "buyback.EveBuybackSettings",
        "buyback.endpoints.manage.patch_manage_settings:patch_manage_settings",
        {
            "active": "",
            "demand_jita_buy": "%",
            "surplus_jita_buy": "%",
            "ore_refine": "%",
        },
        approver=MINING,
    ),
    Action(
        "buyback.item",
        "Items buyback takes",
        "market",
        "buyback",
        "buyback.BuybackAcceptedItem",
        "buyback.endpoints.manage.patch_manage_item:patch_manage_item",
        {"active": ""},
        approver=MINING,
        target_param="type_id",
        target_attribute="eve_type_id",
        headline="active",
    ),
    Action(
        "lp.prices",
        "LP prices",
        "market",
        "lp_desk",
        "industry.IndustryLoyaltyPoint",
        "industry.endpoints.loyalty.patch_settings_currency"
        ":patch_settings_currency",
        {
            "default_isk_per_lp": "ISK per LP",
            "sell_isk_per_lp": "ISK per LP",
            "conversion_fee_percent": WHOLE_PERCENT,
            "allow_buy": "",
            "allow_sell": "",
        },
        approver=LOYALTY_POINTS,
        target_param="currency_id",
    ),
    Action(
        "industry.strategy",
        "How products are sourced",
        "industry",
        "industry_settings",
        "industry.IndustryProduct",
        "industry.endpoints.manage.patch_pricing:patch_pricing",
        {"strategy": ""},
        approver=PRODUCTION,
        target_param="type_id",
        target_attribute="eve_type_id",
        headline="strategy",
    ),
    Action(
        "srp.amount",
        "Ship Reimbursement amounts",
        "ships",
        "srp_amounts",
        "srp.ShipReimbursementProgram",
        "srp.endpoints.programs.post_program_amount:post_program_amount",
        {"amount": "ISK"},
        target_param="program_id",
        headline="amount",
        body_names={"amount": "srp_value"},
    ),
    Action(
        "tasks.rule",
        "Automatic tasks",
        "site",
        "task_rules",
        "taskboard.TaskRuleSetting",
        "taskboard.endpoints.patch_rule:patch_rule",
        {
            "enabled": "",
            "stop_after_days": "days",
            "claim_expires_days": "days",
            "remind_after_days": "days",
        },
        target_param="rule",
        target_attribute="rule",
    ),
)
ACTIONS: dict[str, Action] = {action.key: action for action in _ACTIONS}


class ActionRefused(Exception):
    """Why an assistant's change can't be made, for the person or the app."""


def action_of(key: str) -> Action:
    try:
        return ACTIONS[key]
    except KeyError as error:
        raise ActionRefused("There is no such action.") from error


def needs_approval(key: str) -> bool:
    chosen = (
        AssistantActionMode.objects.filter(action=key)
        .values_list("needs_approval", flat=True)
        .first()
    )
    if chosen is not None:
        return chosen
    return ACTIONS[key].needs_approval if key in ACTIONS else True


def target_of(action: Action, target_id: int, lock: bool = False):
    from django.apps import apps  # pylint: disable=import-outside-toplevel

    model = apps.get_model(action.setting.split("#")[0])
    row = stored(model(pk=target_id), lock=lock)
    if row is None:
        raise ActionRefused("That no longer exists.")
    return row


def values_now(action: Action, target, fields) -> dict[str, Any]:
    unknown = set(fields) - set(action.fields)
    if unknown:
        raise ActionRefused(
            f"An assistant can't change {', '.join(sorted(unknown))} here. "
            f"It can change {', '.join(action.fields)}."
        )
    return read_values(target, action.model_setting, fields)


def _endpoint(action: Action) -> Callable:
    module, _, name = action.endpoint.partition(":")
    return getattr(import_module(module), name)


def body_of(action: Action, values: dict[str, Any]):
    """The endpoint's own body, checked by its own schema."""
    schema = get_type_hints(_endpoint(action))["payload"]
    body = {
        action.body_names.get(name, name): value
        for name, value in values.items()
    }
    try:
        return schema(**body)
    except ValidationError as error:
        first = error.errors()[0]
        raise ActionRefused(
            f"{'.'.join(map(str, first['loc']))}: {first['msg']}"
        ) from error


def as_saved(action: Action, values: dict[str, Any]) -> dict[str, Any]:
    """The values as the endpoint reads them: "350" for a price is 350."""
    body = body_of(action, values)
    return {
        name: plain(getattr(body, action.body_names.get(name, name)))
        for name in values
    }


def save(user, action: Action, target, values: dict[str, Any]) -> None:
    """Save as this person, the way the website does."""
    where = (
        {action.target_param: getattr(target, action.target_attribute)}
        if action.target_param
        else {}
    )
    try:
        call(user, _endpoint(action), payload=body_of(action, values), **where)
    except SiteRefused as error:
        raise ActionRefused(str(error)) from error
    except (DataError, InvalidValue) as error:
        # The caller's transaction is taken back.
        raise ActionRefused("The site can't store that value.") from error
