"""A tribe group's qualification requirements, edited by its chiefs (#3001)."""

from ninja import Router

from tribes.endpoints.requirements.delete_group_requirement import (
    PATH as REQUIREMENT_PATH,
    ROUTE_SPEC as DELETE_REQUIREMENT_SPEC,
    delete_group_requirement,
)
from tribes.endpoints.requirements.get_group_requirements import (
    PATH as REQUIREMENTS_PATH,
    ROUTE_SPEC as GET_REQUIREMENTS_SPEC,
    get_group_requirements,
)
from tribes.endpoints.requirements.post_group_requirement import (
    PATH as POST_REQUIREMENTS_PATH,
    ROUTE_SPEC as POST_REQUIREMENT_SPEC,
    post_group_requirement,
)
from tribes.endpoints.requirements.put_group_requirement import (
    PATH as PUT_REQUIREMENT_PATH,
    ROUTE_SPEC as PUT_REQUIREMENT_SPEC,
    put_group_requirement,
)

# These share paths, so they go on one router: ninja answers 405 when a
# second router repeats a path with another method.
router = Router(tags=["Tribes"])
router.get(REQUIREMENTS_PATH, **GET_REQUIREMENTS_SPEC)(get_group_requirements)
router.post(POST_REQUIREMENTS_PATH, **POST_REQUIREMENT_SPEC)(
    post_group_requirement
)
router.put(PUT_REQUIREMENT_PATH, **PUT_REQUIREMENT_SPEC)(put_group_requirement)
router.delete(REQUIREMENT_PATH, **DELETE_REQUIREMENT_SPEC)(
    delete_group_requirement
)

__all__ = ["router"]
