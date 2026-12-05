from ninja import Router

from alliance.endpoints.health.get_attention import (
    METHOD as get_attention_method,
    PATH as get_attention_path,
    ROUTE_SPEC as get_attention_spec,
    get_health_attention,
)
from alliance.endpoints.health.get_cohorts import (
    METHOD as get_cohorts_method,
    PATH as get_cohorts_path,
    ROUTE_SPEC as get_cohorts_spec,
    get_health_cohorts,
)
from alliance.endpoints.health.get_corporations import (
    METHOD as get_corporations_method,
    PATH as get_corporations_path,
    ROUTE_SPEC as get_corporations_spec,
    get_health_corporations,
)
from alliance.endpoints.health.get_leave import (
    METHOD as get_leave_method,
    PATH as get_leave_path,
    ROUTE_SPEC as get_leave_spec,
    get_health_leave,
)
from alliance.endpoints.health.get_onboarding import (
    METHOD as get_onboarding_method,
    PATH as get_onboarding_path,
    ROUTE_SPEC as get_onboarding_spec,
    get_health_onboarding,
)
from alliance.endpoints.health.get_overview import (
    METHOD as get_overview_method,
    PATH as get_overview_path,
    ROUTE_SPEC as get_overview_spec,
    get_health_overview,
)
from alliance.endpoints.health.get_unknowns import (
    METHOD as get_unknowns_method,
    PATH as get_unknowns_path,
    ROUTE_SPEC as get_unknowns_spec,
    get_health_unknowns,
)
from alliance.endpoints.health.post_status import (
    METHOD as post_status_method,
    PATH as post_status_path,
    ROUTE_SPEC as post_status_spec,
    post_health_status,
)
from alliance.endpoints.health.post_status_bulk import (
    METHOD as post_status_bulk_method,
    PATH as post_status_bulk_path,
    ROUTE_SPEC as post_status_bulk_spec,
    post_health_status_bulk,
)
from alliance.endpoints.health.get_status_history import (
    METHOD as get_status_history_method,
    PATH as get_status_history_path,
    ROUTE_SPEC as get_status_history_spec,
    get_health_status_history,
)
from alliance.endpoints.health.get_timezone_roles import (
    METHOD as get_timezone_roles_method,
    PATH as get_timezone_roles_path,
    ROUTE_SPEC as get_timezone_roles_spec,
    get_health_timezone_roles,
)
from alliance.endpoints.health.get_trials import (
    METHOD as get_trials_method,
    PATH as get_trials_path,
    ROUTE_SPEC as get_trials_spec,
    get_health_trials,
)

router = Router(tags=["Alliance - Health"])

_ROUTES = (
    (
        get_overview_method,
        get_overview_path,
        get_overview_spec,
        get_health_overview,
    ),
    (
        get_attention_method,
        get_attention_path,
        get_attention_spec,
        get_health_attention,
    ),
    (
        get_trials_method,
        get_trials_path,
        get_trials_spec,
        get_health_trials,
    ),
    (
        get_leave_method,
        get_leave_path,
        get_leave_spec,
        get_health_leave,
    ),
    (
        get_onboarding_method,
        get_onboarding_path,
        get_onboarding_spec,
        get_health_onboarding,
    ),
    (
        get_corporations_method,
        get_corporations_path,
        get_corporations_spec,
        get_health_corporations,
    ),
    (
        get_cohorts_method,
        get_cohorts_path,
        get_cohorts_spec,
        get_health_cohorts,
    ),
    (
        get_unknowns_method,
        get_unknowns_path,
        get_unknowns_spec,
        get_health_unknowns,
    ),
    (
        post_status_method,
        post_status_path,
        post_status_spec,
        post_health_status,
    ),
    (
        post_status_bulk_method,
        post_status_bulk_path,
        post_status_bulk_spec,
        post_health_status_bulk,
    ),
    (
        get_status_history_method,
        get_status_history_path,
        get_status_history_spec,
        get_health_status_history,
    ),
    (
        get_timezone_roles_method,
        get_timezone_roles_path,
        get_timezone_roles_spec,
        get_health_timezone_roles,
    ),
)
for method, path, spec, view in _ROUTES:
    getattr(router, method)(path, **spec)(view)

__all__ = ["router"]
