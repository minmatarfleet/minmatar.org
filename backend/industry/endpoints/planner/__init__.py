"""Planner router: facilities, system industry, job plans, invention, profit,
and who refines."""

from ninja import Router

from industry.endpoints.planner.get_facilities import (
    METHOD as get_facilities_method,
    PATH as get_facilities_path,
    ROUTE_SPEC as get_facilities_spec,
    get_facilities,
)
from industry.endpoints.planner.get_facility import (
    METHOD as get_facility_method,
    PATH as get_facility_path,
    ROUTE_SPEC as get_facility_spec,
    get_facility,
)
from industry.endpoints.planner.get_ideas import (
    METHOD as get_ideas_method,
    PATH as get_ideas_path,
    ROUTE_SPEC as get_ideas_spec,
    get_ideas,
)
from industry.endpoints.planner.get_invention import (
    METHOD as get_invention_method,
    PATH as get_invention_path,
    ROUTE_SPEC as get_invention_spec,
    get_invention,
)
from industry.endpoints.planner.get_invention_quote import (
    METHOD as get_invention_quote_method,
    PATH as get_invention_quote_path,
    ROUTE_SPEC as get_invention_quote_spec,
    get_invention_quote,
)
from industry.endpoints.planner.get_system_industry import (
    METHOD as get_system_industry_method,
    PATH as get_system_industry_path,
    ROUTE_SPEC as get_system_industry_spec,
    get_system_industry,
)
from industry.endpoints.planner.post_ask_refiner import (
    METHOD as post_ask_refiner_method,
    PATH as post_ask_refiner_path,
    ROUTE_SPEC as post_ask_refiner_spec,
    post_ask_refiner,
)
from industry.endpoints.planner.post_build_list import (
    METHOD as post_build_list_method,
    PATH as post_build_list_path,
    ROUTE_SPEC as post_build_list_spec,
    post_build_list,
)
from industry.endpoints.planner.post_improvements import (
    METHOD as post_improvements_method,
    PATH as post_improvements_path,
    ROUTE_SPEC as post_improvements_spec,
    post_improvements,
)
from industry.endpoints.planner.post_plan import (
    METHOD as post_plan_method,
    PATH as post_plan_path,
    ROUTE_SPEC as post_plan_spec,
    post_plan,
)
from industry.endpoints.planner.post_profit import (
    METHOD as post_profit_method,
    PATH as post_profit_path,
    ROUTE_SPEC as post_profit_spec,
    post_profit,
)
from industry.endpoints.planner.post_refine_rate import (
    METHOD as post_refine_rate_method,
    PATH as post_refine_rate_path,
    ROUTE_SPEC as post_refine_rate_spec,
    post_refine_rate,
)
from industry.endpoints.planner.put_refining_help import (
    METHOD as put_refining_help_method,
    PATH as put_refining_help_path,
    ROUTE_SPEC as put_refining_help_spec,
    put_refining_help,
)

router = Router(tags=["Industry - Planner"])

_ROUTES = (
    (
        get_facilities_method,
        get_facilities_path,
        get_facilities_spec,
        get_facilities,
    ),
    (get_facility_method, get_facility_path, get_facility_spec, get_facility),
    (
        get_system_industry_method,
        get_system_industry_path,
        get_system_industry_spec,
        get_system_industry,
    ),
    (
        get_invention_method,
        get_invention_path,
        get_invention_spec,
        get_invention,
    ),
    (
        get_invention_quote_method,
        get_invention_quote_path,
        get_invention_quote_spec,
        get_invention_quote,
    ),
    (get_ideas_method, get_ideas_path, get_ideas_spec, get_ideas),
    (
        post_build_list_method,
        post_build_list_path,
        post_build_list_spec,
        post_build_list,
    ),
    (post_profit_method, post_profit_path, post_profit_spec, post_profit),
    (
        post_improvements_method,
        post_improvements_path,
        post_improvements_spec,
        post_improvements,
    ),
    (
        post_ask_refiner_method,
        post_ask_refiner_path,
        post_ask_refiner_spec,
        post_ask_refiner,
    ),
    (
        put_refining_help_method,
        put_refining_help_path,
        put_refining_help_spec,
        put_refining_help,
    ),
    (post_plan_method, post_plan_path, post_plan_spec, post_plan),
    (
        post_refine_rate_method,
        post_refine_rate_path,
        post_refine_rate_spec,
        post_refine_rate,
    ),
)
for method, path, spec, view in _ROUTES:
    getattr(router, method)(path, **spec)(view)

__all__ = ["router"]
