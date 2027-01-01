"""/api/dual-citizens: the character a flagged pilot flies elsewhere (#4232)."""

from ninja import Router

from dual_citizens.endpoints import (
    delete_applicant,
    delete_member,
    get_applicant,
    get_me,
    post_applicant,
    post_me_answer,
    post_me_character,
    post_member,
)

router = Router(tags=["Dual citizens"])

for module in (
    get_me,
    post_me_character,
    post_me_answer,
    post_member,
    delete_member,
    get_applicant,
    post_applicant,
    delete_applicant,
):
    handler = getattr(module, module.__name__.rsplit(".", 1)[1])
    getattr(router, module.METHOD)(module.PATH, **module.ROUTE_SPEC)(handler)
