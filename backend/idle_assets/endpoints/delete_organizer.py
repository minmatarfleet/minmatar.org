from django.db import transaction
from ninja import Router

from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.helpers.characters.identity import primary_refs_for_users
from idle_assets.endpoints.common import NOT_FOUND
from idle_assets.helpers.access import denied
from idle_assets.helpers.scopes import record
from idle_assets.models import AssetOrganizer, AssetsRecord

router = Router(tags=["Idle assets"])


@router.delete(
    "/organizers/{user_id}",
    response={204: None, 403: ErrorResponse, 404: ErrorResponse},
    auth=AuthBearer(),
    summary="Take a pilot off the organizers",
)
def delete_organizer(request, user_id: int):
    refused = denied(request.user)
    if refused:
        return refused
    row = AssetOrganizer.objects.filter(user_id=user_id).first()
    if not request.user.is_superuser or row is None:
        return 404, NOT_FOUND
    main = primary_refs_for_users([user_id]).get(user_id)
    with transaction.atomic():
        row.delete()
        record(
            request.user,
            AssetsRecord.Action.ORGANIZERS,
            f"Removed {main[1] if main else row.user.username}",
        )
    return 204, None
