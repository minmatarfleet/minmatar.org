"""Freight settings editor."""

from ninja import Router

from freight.endpoints.manage.get_manage_routes import (
    METHOD as get_manage_routes_method,
    PATH as get_manage_routes_path,
    ROUTE_SPEC as get_manage_routes_spec,
    get_manage_routes,
)
from freight.endpoints.manage.post_manage_route import (
    METHOD as post_manage_route_method,
    PATH as post_manage_route_path,
    ROUTE_SPEC as post_manage_route_spec,
    post_manage_route,
)
from freight.endpoints.manage.post_manage_route_quote import (
    METHOD as post_manage_route_quote_method,
    PATH as post_manage_route_quote_path,
    ROUTE_SPEC as post_manage_route_quote_spec,
    post_manage_route_quote,
)
from freight.endpoints.manage.patch_manage_route import (
    METHOD as patch_manage_route_method,
    PATH as patch_manage_route_path,
    ROUTE_SPEC as patch_manage_route_spec,
    patch_manage_route,
)

from freight.endpoints.manage.get_manage_pricing import (
    METHOD as get_manage_pricing_method,
    PATH as get_manage_pricing_path,
    ROUTE_SPEC as get_manage_pricing_spec,
    get_manage_pricing,
)
from freight.endpoints.manage.get_manage_pricing_preview import (
    METHOD as get_manage_pricing_preview_method,
    PATH as get_manage_pricing_preview_path,
    ROUTE_SPEC as get_manage_pricing_preview_spec,
    get_manage_pricing_preview,
)
from freight.endpoints.manage.patch_manage_pricing import (
    METHOD as patch_manage_pricing_method,
    PATH as patch_manage_pricing_path,
    ROUTE_SPEC as patch_manage_pricing_spec,
    patch_manage_pricing,
)
from freight.endpoints.manage.get_manage_systems import (
    METHOD as get_manage_systems_method,
    PATH as get_manage_systems_path,
    ROUTE_SPEC as get_manage_systems_spec,
    get_manage_systems,
)
from freight.endpoints.manage.post_manage_systems import (
    METHOD as post_manage_systems_method,
    PATH as post_manage_systems_path,
    ROUTE_SPEC as post_manage_systems_spec,
    post_manage_systems,
)
from freight.endpoints.manage.delete_manage_system import (
    METHOD as delete_manage_system_method,
    PATH as delete_manage_system_path,
    ROUTE_SPEC as delete_manage_system_spec,
    delete_manage_system,
)
from freight.endpoints.manage.get_manage_blocked_station_types import (
    METHOD as get_manage_blocked_station_types_method,
    PATH as get_manage_blocked_station_types_path,
    ROUTE_SPEC as get_manage_blocked_station_types_spec,
    get_manage_blocked_station_types,
)
from freight.endpoints.manage.post_manage_blocked_station_type import (
    METHOD as post_manage_blocked_station_type_method,
    PATH as post_manage_blocked_station_type_path,
    ROUTE_SPEC as post_manage_blocked_station_type_spec,
    post_manage_blocked_station_type,
)
from freight.endpoints.manage.delete_manage_blocked_station_type import (
    METHOD as delete_manage_blocked_station_type_method,
    PATH as delete_manage_blocked_station_type_path,
    ROUTE_SPEC as delete_manage_blocked_station_type_spec,
    delete_manage_blocked_station_type,
)

from freight.endpoints.manage.get_manage_service_corporations import (
    METHOD as get_manage_service_corporations_method,
    PATH as get_manage_service_corporations_path,
    ROUTE_SPEC as get_manage_service_corporations_spec,
    get_manage_service_corporations,
)
from freight.endpoints.manage.post_manage_service_corporation import (
    METHOD as post_manage_service_corporation_method,
    PATH as post_manage_service_corporation_path,
    ROUTE_SPEC as post_manage_service_corporation_spec,
    post_manage_service_corporation,
)
from freight.endpoints.manage.delete_manage_service_corporation import (
    METHOD as delete_manage_service_corporation_method,
    PATH as delete_manage_service_corporation_path,
    ROUTE_SPEC as delete_manage_service_corporation_spec,
    delete_manage_service_corporation,
)
from freight.endpoints.manage.get_manage_discount_codes import (
    METHOD as get_manage_discount_codes_method,
    PATH as get_manage_discount_codes_path,
    ROUTE_SPEC as get_manage_discount_codes_spec,
    get_manage_discount_codes,
)
from freight.endpoints.manage.post_manage_discount_code import (
    METHOD as post_manage_discount_code_method,
    PATH as post_manage_discount_code_path,
    ROUTE_SPEC as post_manage_discount_code_spec,
    post_manage_discount_code,
)
from freight.endpoints.manage.get_manage_discount_code import (
    METHOD as get_manage_discount_code_method,
    PATH as get_manage_discount_code_path,
    ROUTE_SPEC as get_manage_discount_code_spec,
    get_manage_discount_code,
)
from freight.endpoints.manage.patch_manage_discount_code import (
    METHOD as patch_manage_discount_code_method,
    PATH as patch_manage_discount_code_path,
    ROUTE_SPEC as patch_manage_discount_code_spec,
    patch_manage_discount_code,
)
from freight.endpoints.manage.delete_manage_route import (
    METHOD as delete_manage_route_method,
    PATH as delete_manage_route_path,
    ROUTE_SPEC as delete_manage_route_spec,
    delete_manage_route,
)
from freight.endpoints.manage.get_manage_settings import (
    METHOD as get_manage_settings_method,
    PATH as get_manage_settings_path,
    ROUTE_SPEC as get_manage_settings_spec,
    get_manage_settings,
)
from freight.endpoints.manage.patch_manage_settings import (
    METHOD as patch_manage_settings_method,
    PATH as patch_manage_settings_path,
    ROUTE_SPEC as patch_manage_settings_spec,
    patch_manage_settings,
)
from freight.endpoints.manage.get_manage_changelog import (
    METHOD as get_manage_changelog_method,
    PATH as get_manage_changelog_path,
    ROUTE_SPEC as get_manage_changelog_spec,
    get_manage_changelog,
)

router = Router(tags=["Freight"])

_ROUTES = (
    (
        get_manage_routes_method,
        get_manage_routes_path,
        get_manage_routes_spec,
        get_manage_routes,
    ),
    (
        post_manage_route_method,
        post_manage_route_path,
        post_manage_route_spec,
        post_manage_route,
    ),
    (
        post_manage_route_quote_method,
        post_manage_route_quote_path,
        post_manage_route_quote_spec,
        post_manage_route_quote,
    ),
    (
        patch_manage_route_method,
        patch_manage_route_path,
        patch_manage_route_spec,
        patch_manage_route,
    ),
    (
        get_manage_pricing_method,
        get_manage_pricing_path,
        get_manage_pricing_spec,
        get_manage_pricing,
    ),
    (
        get_manage_pricing_preview_method,
        get_manage_pricing_preview_path,
        get_manage_pricing_preview_spec,
        get_manage_pricing_preview,
    ),
    (
        patch_manage_pricing_method,
        patch_manage_pricing_path,
        patch_manage_pricing_spec,
        patch_manage_pricing,
    ),
    (
        get_manage_systems_method,
        get_manage_systems_path,
        get_manage_systems_spec,
        get_manage_systems,
    ),
    (
        post_manage_systems_method,
        post_manage_systems_path,
        post_manage_systems_spec,
        post_manage_systems,
    ),
    (
        delete_manage_system_method,
        delete_manage_system_path,
        delete_manage_system_spec,
        delete_manage_system,
    ),
    (
        get_manage_blocked_station_types_method,
        get_manage_blocked_station_types_path,
        get_manage_blocked_station_types_spec,
        get_manage_blocked_station_types,
    ),
    (
        post_manage_blocked_station_type_method,
        post_manage_blocked_station_type_path,
        post_manage_blocked_station_type_spec,
        post_manage_blocked_station_type,
    ),
    (
        delete_manage_blocked_station_type_method,
        delete_manage_blocked_station_type_path,
        delete_manage_blocked_station_type_spec,
        delete_manage_blocked_station_type,
    ),
    (
        get_manage_service_corporations_method,
        get_manage_service_corporations_path,
        get_manage_service_corporations_spec,
        get_manage_service_corporations,
    ),
    (
        post_manage_service_corporation_method,
        post_manage_service_corporation_path,
        post_manage_service_corporation_spec,
        post_manage_service_corporation,
    ),
    (
        delete_manage_service_corporation_method,
        delete_manage_service_corporation_path,
        delete_manage_service_corporation_spec,
        delete_manage_service_corporation,
    ),
    (
        get_manage_discount_codes_method,
        get_manage_discount_codes_path,
        get_manage_discount_codes_spec,
        get_manage_discount_codes,
    ),
    (
        post_manage_discount_code_method,
        post_manage_discount_code_path,
        post_manage_discount_code_spec,
        post_manage_discount_code,
    ),
    (
        get_manage_discount_code_method,
        get_manage_discount_code_path,
        get_manage_discount_code_spec,
        get_manage_discount_code,
    ),
    (
        patch_manage_discount_code_method,
        patch_manage_discount_code_path,
        patch_manage_discount_code_spec,
        patch_manage_discount_code,
    ),
    (
        delete_manage_route_method,
        delete_manage_route_path,
        delete_manage_route_spec,
        delete_manage_route,
    ),
    (
        get_manage_settings_method,
        get_manage_settings_path,
        get_manage_settings_spec,
        get_manage_settings,
    ),
    (
        patch_manage_settings_method,
        patch_manage_settings_path,
        patch_manage_settings_spec,
        patch_manage_settings,
    ),
    (
        get_manage_changelog_method,
        get_manage_changelog_path,
        get_manage_changelog_spec,
        get_manage_changelog,
    ),
)
for method, path, spec, view in _ROUTES:
    getattr(router, method)(path, **spec)(view)

__all__ = ["router"]
