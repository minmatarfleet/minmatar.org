"""Shared auth checks for planner endpoints."""

from app.errors import ErrorResponse
from eveonline.models import EveCharacter


def auth_required_for_character(
    request, character_id, *, check_owner: bool = True
):
    """Character skill lookups require a logged-in user, for their own
    characters only.

    Returns ``None`` when allowed, or ``(status, ErrorResponse)``. A
    character that is not the caller's answers like an unknown one (callers
    that run their own ownership check pass ``check_owner=False``).
    """
    if character_id is None:
        return None
    auth = getattr(request, "auth", None)
    if auth is None or getattr(auth, "is_anonymous", True):
        return 401, ErrorResponse(
            detail="Authentication required to use character skills"
        )
    if (
        check_owner
        and not EveCharacter.objects.filter(
            character_id=character_id, user_id=auth.pk
        ).exists()
    ):
        return 400, ErrorResponse(
            detail=f"Unknown character_id {character_id}"
        )
    return None
