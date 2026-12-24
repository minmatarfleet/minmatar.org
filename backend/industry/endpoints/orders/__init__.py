"""Orders router: GET list/detail/orderitems, POST/PATCH assignments, POST/DELETE order."""

from ninja import Router

from industry.endpoints.orders.delete_order import (
    PATH as delete_order_path,
    ROUTE_SPEC as delete_order_spec,
    delete_order,
    METHOD as delete_order_method,
)
from industry.endpoints.orders.delete_order_blueprint_coordinator import (
    PATH as delete_order_blueprint_coordinator_path,
    ROUTE_SPEC as delete_order_blueprint_coordinator_spec,
    delete_order_blueprint_coordinator,
    METHOD as delete_order_blueprint_coordinator_method,
)
from industry.endpoints.orders.delete_order_mineral_coordinator import (
    PATH as delete_order_mineral_coordinator_path,
    ROUTE_SPEC as delete_order_mineral_coordinator_spec,
    delete_order_mineral_coordinator,
    METHOD as delete_order_mineral_coordinator_method,
)
from industry.endpoints.orders.delete_order_pi_coordinator import (
    PATH as delete_order_pi_coordinator_path,
    ROUTE_SPEC as delete_order_pi_coordinator_spec,
    delete_order_pi_coordinator,
    METHOD as delete_order_pi_coordinator_method,
)
from industry.endpoints.orders.get_order_claim_characters import (
    PATH as get_order_claim_characters_path,
    ROUTE_SPEC as get_order_claim_characters_spec,
    get_order_claim_characters,
    METHOD as get_order_claim_characters_method,
)
from industry.endpoints.orders.get_order_delivery_locations import (
    PATH as get_order_delivery_locations_path,
    ROUTE_SPEC as get_order_delivery_locations_spec,
    get_order_delivery_locations,
    METHOD as get_order_delivery_locations_method,
)
from industry.endpoints.orders.get_order_capabilities import (
    PATH as get_order_capabilities_path,
    ROUTE_SPEC as get_order_capabilities_spec,
    get_order_capabilities,
    METHOD as get_order_capabilities_method,
)
from industry.endpoints.orders.get_order_line_pricing import (
    PATH as get_order_line_pricing_path,
    ROUTE_SPEC as get_order_line_pricing_spec,
    get_order_line_pricing,
    METHOD as get_order_line_pricing_method,
)
from industry.endpoints.orders.get_order import (
    PATH as get_order_path,
    ROUTE_SPEC as get_order_spec,
    get_order,
    METHOD as get_order_method,
)
from industry.endpoints.orders.get_order_item_build_packs import (
    PATH as get_order_item_build_packs_path,
    ROUTE_SPEC as get_order_item_build_packs_spec,
    get_order_item_build_packs,
    METHOD as get_order_item_build_packs_method,
)
from industry.endpoints.orders.get_order_material_options import (
    PATH as get_order_material_options_path,
    ROUTE_SPEC as get_order_material_options_spec,
    get_order_material_options,
    METHOD as get_order_material_options_method,
)
from industry.endpoints.orders.get_orders import (
    PATH as get_orders_path,
    ROUTE_SPEC as get_orders_spec,
    get_orders,
    METHOD as get_orders_method,
)
from industry.endpoints.orders.get_orders_character_statistics import (
    PATH as get_orders_character_statistics_path,
    ROUTE_SPEC as get_orders_character_statistics_spec,
    get_orders_character_statistics,
    METHOD as get_orders_character_statistics_method,
)
from industry.endpoints.orders.get_orders_profit_summary import (
    PATH as get_orders_profit_summary_path,
    ROUTE_SPEC as get_orders_profit_summary_spec,
    get_orders_profit_summary,
    METHOD as get_orders_profit_summary_method,
)
from industry.endpoints.orders.get_order_orderitems import (
    PATH as get_order_orderitems_path,
    ROUTE_SPEC as get_order_orderitems_spec,
    get_order_orderitems,
    METHOD as get_order_orderitems_method,
)
from industry.endpoints.orders.patch_order import (
    PATH as patch_order_path,
    ROUTE_SPEC as patch_order_spec,
    patch_order,
    METHOD as patch_order_method,
)
from industry.endpoints.orders.patch_order_blueprint_coordinator import (
    PATH as patch_order_blueprint_coordinator_path,
    ROUTE_SPEC as patch_order_blueprint_coordinator_spec,
    patch_order_blueprint_coordinator,
    METHOD as patch_order_blueprint_coordinator_method,
)
from industry.endpoints.orders.patch_order_item_assignment import (
    PATH as patch_order_item_assignment_path,
    ROUTE_SPEC as patch_order_item_assignment_spec,
    patch_order_item_assignment,
    METHOD as patch_order_item_assignment_method,
)
from industry.endpoints.orders.patch_order_mineral_coordinator import (
    PATH as patch_order_mineral_coordinator_path,
    ROUTE_SPEC as patch_order_mineral_coordinator_spec,
    patch_order_mineral_coordinator,
    METHOD as patch_order_mineral_coordinator_method,
)
from industry.endpoints.orders.patch_order_pi_coordinator import (
    PATH as patch_order_pi_coordinator_path,
    ROUTE_SPEC as patch_order_pi_coordinator_spec,
    patch_order_pi_coordinator,
    METHOD as patch_order_pi_coordinator_method,
)
from industry.endpoints.orders.post_order import (
    PATH as post_order_path,
    ROUTE_SPEC as post_order_spec,
    post_order,
    METHOD as post_order_method,
)
from industry.endpoints.orders.post_order_cancel import (
    PATH as post_order_cancel_path,
    ROUTE_SPEC as post_order_cancel_spec,
    post_order_cancel,
    METHOD as post_order_cancel_method,
)
from industry.endpoints.orders.post_order_blueprint_coordinator import (
    PATH as post_order_blueprint_coordinator_path,
    ROUTE_SPEC as post_order_blueprint_coordinator_spec,
    post_order_blueprint_coordinator,
    METHOD as post_order_blueprint_coordinator_method,
)
from industry.endpoints.orders.post_order_item_assignment import (
    PATH as post_order_item_assignment_path,
    ROUTE_SPEC as post_order_item_assignment_spec,
    post_order_item_assignment,
    METHOD as post_order_item_assignment_method,
)
from industry.endpoints.orders.post_order_mineral_coordinator import (
    PATH as post_order_mineral_coordinator_path,
    ROUTE_SPEC as post_order_mineral_coordinator_spec,
    post_order_mineral_coordinator,
    METHOD as post_order_mineral_coordinator_method,
)
from industry.endpoints.orders.post_order_pi_coordinator import (
    PATH as post_order_pi_coordinator_path,
    ROUTE_SPEC as post_order_pi_coordinator_spec,
    post_order_pi_coordinator,
    METHOD as post_order_pi_coordinator_method,
)
from industry.endpoints.orders.post_order_profit_breakdown_refresh import (
    PATH as post_order_profit_breakdown_refresh_path,
    ROUTE_SPEC as post_order_profit_breakdown_refresh_spec,
    post_order_profit_breakdown_refresh,
    METHOD as post_order_profit_breakdown_refresh_method,
)
from industry.endpoints.orders.delete_order_lp_offer import (
    METHOD as delete_order_lp_offer_method,
    PATH as delete_order_lp_offer_path,
    ROUTE_SPEC as delete_order_lp_offer_spec,
    delete_order_lp_offer,
)
from industry.endpoints.orders.get_order_lp_needs import (
    METHOD as get_order_lp_needs_method,
    PATH as get_order_lp_needs_path,
    ROUTE_SPEC as get_order_lp_needs_spec,
    get_order_lp_needs,
)
from industry.endpoints.orders.get_order_supply import (
    METHOD as get_order_supply_method,
    PATH as get_order_supply_path,
    ROUTE_SPEC as get_order_supply_spec,
    get_order_supply,
)
from industry.endpoints.orders.post_order_lp_offer import (
    METHOD as post_order_lp_offer_method,
    PATH as post_order_lp_offer_path,
    ROUTE_SPEC as post_order_lp_offer_spec,
    post_order_lp_offer,
)
from industry.endpoints.orders.get_order_fittings import (
    METHOD as get_order_fittings_method,
    PATH as get_order_fittings_path,
    ROUTE_SPEC as get_order_fittings_spec,
    get_order_fittings,
)
from industry.endpoints.orders.get_order_fittings_access import (
    METHOD as get_order_fittings_access_method,
    PATH as get_order_fittings_access_path,
    ROUTE_SPEC as get_order_fittings_access_spec,
    get_order_fittings_access,
)
from industry.endpoints.orders.post_order_fittings import (
    METHOD as post_order_fittings_method,
    PATH as post_order_fittings_path,
    ROUTE_SPEC as post_order_fittings_spec,
    post_order_fittings,
)

router = Router(tags=["Industry - Orders"])

_ROUTES = (
    (get_orders_method, get_orders_path, get_orders_spec, get_orders),
    (
        get_orders_profit_summary_method,
        get_orders_profit_summary_path,
        get_orders_profit_summary_spec,
        get_orders_profit_summary,
    ),
    (
        get_orders_character_statistics_method,
        get_orders_character_statistics_path,
        get_orders_character_statistics_spec,
        get_orders_character_statistics,
    ),
    (
        get_order_capabilities_method,
        get_order_capabilities_path,
        get_order_capabilities_spec,
        get_order_capabilities,
    ),
    (
        get_order_line_pricing_method,
        get_order_line_pricing_path,
        get_order_line_pricing_spec,
        get_order_line_pricing,
    ),
    (
        get_order_delivery_locations_method,
        get_order_delivery_locations_path,
        get_order_delivery_locations_spec,
        get_order_delivery_locations,
    ),
    (post_order_method, post_order_path, post_order_spec, post_order),
    (get_order_method, get_order_path, get_order_spec, get_order),
    (
        get_order_claim_characters_method,
        get_order_claim_characters_path,
        get_order_claim_characters_spec,
        get_order_claim_characters,
    ),
    (
        get_order_material_options_method,
        get_order_material_options_path,
        get_order_material_options_spec,
        get_order_material_options,
    ),
    (delete_order_method, delete_order_path, delete_order_spec, delete_order),
    (patch_order_method, patch_order_path, patch_order_spec, patch_order),
    (
        post_order_cancel_method,
        post_order_cancel_path,
        post_order_cancel_spec,
        post_order_cancel,
    ),
    (
        post_order_profit_breakdown_refresh_method,
        post_order_profit_breakdown_refresh_path,
        post_order_profit_breakdown_refresh_spec,
        post_order_profit_breakdown_refresh,
    ),
    (
        get_order_orderitems_method,
        get_order_orderitems_path,
        get_order_orderitems_spec,
        get_order_orderitems,
    ),
    (
        get_order_item_build_packs_method,
        get_order_item_build_packs_path,
        get_order_item_build_packs_spec,
        get_order_item_build_packs,
    ),
    (
        post_order_item_assignment_method,
        post_order_item_assignment_path,
        post_order_item_assignment_spec,
        post_order_item_assignment,
    ),
    (
        patch_order_item_assignment_method,
        patch_order_item_assignment_path,
        patch_order_item_assignment_spec,
        patch_order_item_assignment,
    ),
    (
        post_order_blueprint_coordinator_method,
        post_order_blueprint_coordinator_path,
        post_order_blueprint_coordinator_spec,
        post_order_blueprint_coordinator,
    ),
    (
        patch_order_blueprint_coordinator_method,
        patch_order_blueprint_coordinator_path,
        patch_order_blueprint_coordinator_spec,
        patch_order_blueprint_coordinator,
    ),
    (
        delete_order_blueprint_coordinator_method,
        delete_order_blueprint_coordinator_path,
        delete_order_blueprint_coordinator_spec,
        delete_order_blueprint_coordinator,
    ),
    (
        post_order_mineral_coordinator_method,
        post_order_mineral_coordinator_path,
        post_order_mineral_coordinator_spec,
        post_order_mineral_coordinator,
    ),
    (
        patch_order_mineral_coordinator_method,
        patch_order_mineral_coordinator_path,
        patch_order_mineral_coordinator_spec,
        patch_order_mineral_coordinator,
    ),
    (
        delete_order_mineral_coordinator_method,
        delete_order_mineral_coordinator_path,
        delete_order_mineral_coordinator_spec,
        delete_order_mineral_coordinator,
    ),
    (
        post_order_pi_coordinator_method,
        post_order_pi_coordinator_path,
        post_order_pi_coordinator_spec,
        post_order_pi_coordinator,
    ),
    (
        patch_order_pi_coordinator_method,
        patch_order_pi_coordinator_path,
        patch_order_pi_coordinator_spec,
        patch_order_pi_coordinator,
    ),
    (
        delete_order_pi_coordinator_method,
        delete_order_pi_coordinator_path,
        delete_order_pi_coordinator_spec,
        delete_order_pi_coordinator,
    ),
    (
        delete_order_lp_offer_method,
        delete_order_lp_offer_path,
        delete_order_lp_offer_spec,
        delete_order_lp_offer,
    ),
    (
        get_order_lp_needs_method,
        get_order_lp_needs_path,
        get_order_lp_needs_spec,
        get_order_lp_needs,
    ),
    (
        get_order_supply_method,
        get_order_supply_path,
        get_order_supply_spec,
        get_order_supply,
    ),
    (
        post_order_lp_offer_method,
        post_order_lp_offer_path,
        post_order_lp_offer_spec,
        post_order_lp_offer,
    ),
    (
        get_order_fittings_method,
        get_order_fittings_path,
        get_order_fittings_spec,
        get_order_fittings,
    ),
    (
        get_order_fittings_access_method,
        get_order_fittings_access_path,
        get_order_fittings_access_spec,
        get_order_fittings_access,
    ),
    (
        post_order_fittings_method,
        post_order_fittings_path,
        post_order_fittings_spec,
        post_order_fittings,
    ),
)
for method, path, spec, view in _ROUTES:
    getattr(router, method)(path, **spec)(view)

__all__ = ["router"]
