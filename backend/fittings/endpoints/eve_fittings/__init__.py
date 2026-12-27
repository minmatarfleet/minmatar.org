"""EveFitting list/detail routes (mounted at /api/fittings/)."""

from ninja import Router

from fittings.endpoints.eve_fittings import (
    post_admin_fitting,
    get_admin_retired_fittings,
    get_admin_fitting,
    put_admin_fitting,
    post_admin_fitting_retire,
    post_admin_fitting_restore,
    put_fitting_skill_overrides,
    post_fitting_proposal,
    post_fitting_retire_proposal,
    post_fitting_refit_proposal,
    post_fitting_substitution_proposal,
    get_fitting_changes,
    get_fitting_history,
    post_fitting_history_restore,
    get_fitting_check,
    get_fitting_pilots,
    get_fitting_skill_plan,
    get_fitting_supply,
    get_fittings_xml,
    post_fitting_change_request,
)

from fittings.endpoints.eve_fittings.get_fitting import (
    PATH as get_fitting_path,
    ROUTE_SPEC as get_fitting_spec,
    get_fitting,
    METHOD as get_fitting_method,
)
from fittings.endpoints.eve_fittings.get_fittings import (
    PATH as get_fittings_path,
    ROUTE_SPEC as get_fittings_spec,
    get_fittings,
    METHOD as get_fittings_method,
)

router = Router(tags=["Ships"])

_ROUTES = (
    (get_fittings_method, get_fittings_path, get_fittings_spec, get_fittings),
    (
        get_fittings_xml.METHOD,
        get_fittings_xml.PATH,
        get_fittings_xml.ROUTE_SPEC,
        get_fittings_xml.get_fittings_xml,
    ),
    (get_fitting_method, get_fitting_path, get_fitting_spec, get_fitting),
    (
        get_fitting_skill_plan.METHOD,
        get_fitting_skill_plan.PATH,
        get_fitting_skill_plan.ROUTE_SPEC,
        get_fitting_skill_plan.get_fitting_skill_plan,
    ),
    (
        get_fitting_check.METHOD,
        get_fitting_check.PATH,
        get_fitting_check.ROUTE_SPEC,
        get_fitting_check.get_fitting_check,
    ),
    (
        get_fitting_supply.METHOD,
        get_fitting_supply.PATH,
        get_fitting_supply.ROUTE_SPEC,
        get_fitting_supply.get_fitting_supply,
    ),
    (
        get_fitting_pilots.METHOD,
        get_fitting_pilots.PATH,
        get_fitting_pilots.ROUTE_SPEC,
        get_fitting_pilots.get_fitting_pilots,
    ),
    (
        post_fitting_change_request.METHOD,
        post_fitting_change_request.PATH,
        post_fitting_change_request.ROUTE_SPEC,
        post_fitting_change_request.post_fitting_change_request,
    ),
    (
        post_admin_fitting.METHOD,
        post_admin_fitting.PATH,
        post_admin_fitting.ROUTE_SPEC,
        post_admin_fitting.post_admin_fitting,
    ),
    (
        get_admin_retired_fittings.METHOD,
        get_admin_retired_fittings.PATH,
        get_admin_retired_fittings.ROUTE_SPEC,
        get_admin_retired_fittings.get_admin_retired_fittings,
    ),
    (
        get_admin_fitting.METHOD,
        get_admin_fitting.PATH,
        get_admin_fitting.ROUTE_SPEC,
        get_admin_fitting.get_admin_fitting,
    ),
    (
        put_admin_fitting.METHOD,
        put_admin_fitting.PATH,
        put_admin_fitting.ROUTE_SPEC,
        put_admin_fitting.put_admin_fitting,
    ),
    (
        post_admin_fitting_retire.METHOD,
        post_admin_fitting_retire.PATH,
        post_admin_fitting_retire.ROUTE_SPEC,
        post_admin_fitting_retire.post_admin_fitting_retire,
    ),
    (
        post_admin_fitting_restore.METHOD,
        post_admin_fitting_restore.PATH,
        post_admin_fitting_restore.ROUTE_SPEC,
        post_admin_fitting_restore.post_admin_fitting_restore,
    ),
    (
        put_fitting_skill_overrides.METHOD,
        put_fitting_skill_overrides.PATH,
        put_fitting_skill_overrides.ROUTE_SPEC,
        put_fitting_skill_overrides.put_fitting_skill_overrides,
    ),
    (
        post_fitting_proposal.METHOD,
        post_fitting_proposal.PATH,
        post_fitting_proposal.ROUTE_SPEC,
        post_fitting_proposal.post_fitting_proposal,
    ),
    (
        post_fitting_retire_proposal.METHOD,
        post_fitting_retire_proposal.PATH,
        post_fitting_retire_proposal.ROUTE_SPEC,
        post_fitting_retire_proposal.post_fitting_retire_proposal,
    ),
    (
        post_fitting_refit_proposal.METHOD,
        post_fitting_refit_proposal.PATH,
        post_fitting_refit_proposal.ROUTE_SPEC,
        post_fitting_refit_proposal.post_fitting_refit_proposal,
    ),
    (
        post_fitting_substitution_proposal.METHOD,
        post_fitting_substitution_proposal.PATH,
        post_fitting_substitution_proposal.ROUTE_SPEC,
        post_fitting_substitution_proposal.post_fitting_substitution_proposal,
    ),
    (
        get_fitting_changes.METHOD,
        get_fitting_changes.PATH,
        get_fitting_changes.ROUTE_SPEC,
        get_fitting_changes.get_fitting_changes,
    ),
    (
        get_fitting_history.METHOD,
        get_fitting_history.PATH,
        get_fitting_history.ROUTE_SPEC,
        get_fitting_history.get_fitting_history,
    ),
    (
        post_fitting_history_restore.METHOD,
        post_fitting_history_restore.PATH,
        post_fitting_history_restore.ROUTE_SPEC,
        post_fitting_history_restore.post_fitting_history_restore,
    ),
)
for method, path, spec, view in _ROUTES:
    getattr(router, method)(path, **spec)(view)


__all__ = ["router"]
