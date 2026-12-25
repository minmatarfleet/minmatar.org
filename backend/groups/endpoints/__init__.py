"""Characters added to a feature in testing, mounted at /api/features/."""

from ninja import Router

from groups.endpoints import delete_character, get_characters, post_character

router = Router(tags=["Features"])

# One router: GET and POST share a path.
for module, view in (
    (get_characters, get_characters.get_characters),
    (post_character, post_character.post_character),
    (delete_character, delete_character.delete_character),
):
    getattr(router, module.METHOD)(module.PATH, **module.ROUTE_SPEC)(view)

__all__ = ["router"]
