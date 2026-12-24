"""DELETE /jump-planner/asks/{ask_id} - take back an ask for cynos."""

from django.db import transaction
from ninja import Router

from app.errors import ErrorResponse
from authentication import AuthBearer
from universe.jump.asks import take_back
from universe.models import CynoAsk

router = Router(tags=["Universe"])


@router.delete(
    "/asks/{int:ask_id}",
    summary="Take back an ask for cynos",
    auth=AuthBearer(),
    response={204: None, 404: ErrorResponse},
)
def delete_cyno_ask(request, ask_id: int):
    made = CynoAsk.objects.filter(pk=ask_id, user=request.user).first()
    if made is None:
        return 404, ErrorResponse(detail="Ask not found")
    with transaction.atomic():
        take_back(made)
    return 204, None
