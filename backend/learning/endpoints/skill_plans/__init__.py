"""Skill plan endpoints: one file per endpoint.

The pilot's own readiness views are a router mounted at
/api/learning/skill-plans. The author-facing skillset write views live under
/api/learning/manage, so they register on the manage router (see
register_manage) rather than a router of their own: two routers cannot share
a path with different methods.
"""

from ninja import Router

from authentication import AuthBearer

from learning.endpoints.skill_plans import delete_skillset
from learning.endpoints.skill_plans import delete_skillset_link
from learning.endpoints.skill_plans import get_doctrine
from learning.endpoints.skill_plans import get_doctrine_skill_plans
from learning.endpoints.skill_plans import get_fitting
from learning.endpoints.skill_plans import get_fitting_skill_plan
from learning.endpoints.skill_plans import post_skillset_import_preview
from learning.endpoints.skill_plans import post_skillset_link
from learning.endpoints.skill_plans import put_doctrine_skill_plans
from learning.endpoints.skill_plans import put_fitting_skill_plan

_MANAGE_MODULES = (
    post_skillset_import_preview,
    delete_skillset,
    post_skillset_link,
    delete_skillset_link,
    get_doctrine_skill_plans,
    put_doctrine_skill_plans,
    get_fitting_skill_plan,
    put_fitting_skill_plan,
)
_READ_MODULES = (get_doctrine, get_fitting)


def _register(target, modules):
    for module in modules:
        view = getattr(module, module.__name__.rsplit(".", 1)[-1])
        getattr(target, module.METHOD)(module.PATH, **module.ROUTE_SPEC)(view)


def register_manage(manage_router) -> None:
    """Add the skillset write views to the /manage router."""
    _register(manage_router, _MANAGE_MODULES)


router = Router(tags=["Learning Center"], auth=AuthBearer())
_register(router, _READ_MODULES)

__all__ = ["register_manage", "router"]
