"""GET /me/deletion - what deleting your account removes (#3225, #3226)."""

from typing import Optional

from ninja import Router, Schema

from authentication import AuthBearer
from users import deletion

router = Router(tags=["Authentication"])


class AccountDeletionSummarySchema(Schema):
    """What deleting the account changes, and what the pilot types."""

    # Unlinked, not deleted; their ESI tokens are deleted.
    characters: int
    # Kept on record (SET_NULL), with the character names.
    srp_requests: int
    discord_tag: Optional[str] = None
    discord_roles: int
    has_main: bool
    # The main character's name, or DELETE without a main.
    confirm_name: str


@router.get(
    "/me/deletion",
    summary="What deleting your account removes",
    description=(
        "For the delete confirmation: characters unlinked, SRP requests kept, "
        "the Discord link removed, and the name to type (the main character's, or DELETE without a main)."
    ),
    auth=AuthBearer(),
    response={200: AccountDeletionSummarySchema},
)
def get_account_deletion_summary(request):
    return deletion.summary(request.user)
