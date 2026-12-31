"""Loyalty / LP buyback router."""

from ninja import Router

from industry.endpoints.loyalty.delete_order_claim import (
    PATH as delete_order_claim_path,
    ROUTE_SPEC as delete_order_claim_spec,
    delete_order_claim,
    METHOD as delete_order_claim_method,
)
from industry.endpoints.loyalty.get_capabilities import (
    PATH as get_capabilities_path,
    ROUTE_SPEC as get_capabilities_spec,
    get_capabilities,
    METHOD as get_capabilities_method,
)
from industry.endpoints.loyalty.get_currencies import (
    PATH as get_currencies_path,
    ROUTE_SPEC as get_currencies_spec,
    get_currencies,
    METHOD as get_currencies_method,
)
from industry.endpoints.loyalty.get_ledger import (
    PATH as get_ledger_path,
    ROUTE_SPEC as get_ledger_spec,
    get_ledger,
    METHOD as get_ledger_method,
)
from industry.endpoints.loyalty.get_offers import (
    PATH as get_offers_path,
    ROUTE_SPEC as get_offers_spec,
    get_offers,
    METHOD as get_offers_method,
)
from industry.endpoints.loyalty.get_order import (
    PATH as get_order_path,
    ROUTE_SPEC as get_order_spec,
    get_order,
    METHOD as get_order_method,
)
from industry.endpoints.loyalty.get_orders import (
    PATH as get_orders_path,
    ROUTE_SPEC as get_orders_spec,
    get_orders,
    METHOD as get_orders_method,
)
from industry.endpoints.loyalty.get_stats import (
    PATH as get_stats_path,
    ROUTE_SPEC as get_stats_spec,
    get_stats,
    METHOD as get_stats_method,
)
from industry.endpoints.loyalty.patch_order import (
    PATH as patch_order_path,
    ROUTE_SPEC as patch_order_spec,
    patch_order,
    METHOD as patch_order_method,
)
from industry.endpoints.loyalty.post_order_claim import (
    PATH as post_order_claim_path,
    ROUTE_SPEC as post_order_claim_spec,
    post_order_claim,
    METHOD as post_order_claim_method,
)
from industry.endpoints.loyalty.post_order_discord_ack import (
    PATH as post_order_discord_ack_path,
    ROUTE_SPEC as post_order_discord_ack_spec,
    post_order_discord_ack,
    METHOD as post_order_discord_ack_method,
)
from industry.endpoints.loyalty.post_orders import (
    PATH as post_orders_path,
    ROUTE_SPEC as post_orders_spec,
    post_orders,
    METHOD as post_orders_method,
)
from industry.endpoints.loyalty.get_settings import (
    PATH as get_settings_path,
    ROUTE_SPEC as get_settings_spec,
    get_settings,
    METHOD as get_settings_method,
)
from industry.endpoints.loyalty.patch_settings_currency import (
    PATH as patch_settings_currency_path,
    ROUTE_SPEC as patch_settings_currency_spec,
    patch_settings_currency,
    METHOD as patch_settings_currency_method,
)
from industry.endpoints.loyalty.get_buy_options import (
    PATH as get_buy_options_path,
    ROUTE_SPEC as get_buy_options_spec,
    get_buy_options,
    METHOD as get_buy_options_method,
)
from industry.endpoints.loyalty.get_sell_options import (
    PATH as get_sell_options_path,
    ROUTE_SPEC as get_sell_options_spec,
    get_sell_options,
    METHOD as get_sell_options_method,
)
from industry.endpoints.loyalty.get_my_lp import (
    PATH as get_my_lp_path,
    ROUTE_SPEC as get_my_lp_spec,
    get_my_lp,
    METHOD as get_my_lp_method,
)
from industry.endpoints.loyalty.get_my_purchases import (
    PATH as get_my_purchases_path,
    ROUTE_SPEC as get_my_purchases_spec,
    get_my_purchases,
    METHOD as get_my_purchases_method,
)
from industry.endpoints.loyalty.get_purchases import (
    PATH as get_purchases_path,
    ROUTE_SPEC as get_purchases_spec,
    get_purchases,
    METHOD as get_purchases_method,
)
from industry.endpoints.loyalty.post_purchases import (
    PATH as post_purchases_path,
    ROUTE_SPEC as post_purchases_spec,
    post_purchases,
    METHOD as post_purchases_method,
)
from industry.endpoints.loyalty.post_purchase_action import (
    PATH as post_purchase_action_path,
    ROUTE_SPEC as post_purchase_action_spec,
    post_purchase_action,
    METHOD as post_purchase_action_method,
)
from industry.endpoints.loyalty.post_purchase_discord_action import (
    PATH as post_purchase_discord_action_path,
    ROUTE_SPEC as post_purchase_discord_action_spec,
    post_purchase_discord_action,
    METHOD as post_purchase_discord_action_method,
)
from industry.endpoints.loyalty.get_my_orders import (
    PATH as get_my_orders_path,
    ROUTE_SPEC as get_my_orders_spec,
    get_my_orders,
    METHOD as get_my_orders_method,
)

router = Router(tags=["Industry - Loyalty"])

_ROUTES = (
    (
        get_currencies_method,
        get_currencies_path,
        get_currencies_spec,
        get_currencies,
    ),
    (get_ledger_method, get_ledger_path, get_ledger_spec, get_ledger),
    (get_offers_method, get_offers_path, get_offers_spec, get_offers),
    (
        get_capabilities_method,
        get_capabilities_path,
        get_capabilities_spec,
        get_capabilities,
    ),
    (get_orders_method, get_orders_path, get_orders_spec, get_orders),
    # Before /orders/{order_id}, which would read "mine" as an id.
    (
        get_my_orders_method,
        get_my_orders_path,
        get_my_orders_spec,
        get_my_orders,
    ),
    (get_order_method, get_order_path, get_order_spec, get_order),
    (get_stats_method, get_stats_path, get_stats_spec, get_stats),
    (post_orders_method, post_orders_path, post_orders_spec, post_orders),
    (
        post_order_claim_method,
        post_order_claim_path,
        post_order_claim_spec,
        post_order_claim,
    ),
    (
        delete_order_claim_method,
        delete_order_claim_path,
        delete_order_claim_spec,
        delete_order_claim,
    ),
    (
        post_order_discord_ack_method,
        post_order_discord_ack_path,
        post_order_discord_ack_spec,
        post_order_discord_ack,
    ),
    (patch_order_method, patch_order_path, patch_order_spec, patch_order),
    (
        get_buy_options_method,
        get_buy_options_path,
        get_buy_options_spec,
        get_buy_options,
    ),
    (
        get_sell_options_method,
        get_sell_options_path,
        get_sell_options_spec,
        get_sell_options,
    ),
    (get_my_lp_method, get_my_lp_path, get_my_lp_spec, get_my_lp),
    (
        get_my_purchases_method,
        get_my_purchases_path,
        get_my_purchases_spec,
        get_my_purchases,
    ),
    (
        get_purchases_method,
        get_purchases_path,
        get_purchases_spec,
        get_purchases,
    ),
    (
        post_purchases_method,
        post_purchases_path,
        post_purchases_spec,
        post_purchases,
    ),
    (
        post_purchase_action_method,
        post_purchase_action_path,
        post_purchase_action_spec,
        post_purchase_action,
    ),
    (
        post_purchase_discord_action_method,
        post_purchase_discord_action_path,
        post_purchase_discord_action_spec,
        post_purchase_discord_action,
    ),
    (get_settings_method, get_settings_path, get_settings_spec, get_settings),
    (
        patch_settings_currency_method,
        patch_settings_currency_path,
        patch_settings_currency_spec,
        patch_settings_currency,
    ),
)
for method, path, spec, view in _ROUTES:
    getattr(router, method)(path, **spec)(view)

__all__ = ["router"]
