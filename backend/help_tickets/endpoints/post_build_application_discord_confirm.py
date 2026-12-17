"""POST "/build-applications/{application_id}/discord-confirm".

The applicant pressed I've done these on their BUILD checklist (bot): structure
transfers are off and the application was sent in game.
"""

from ninja import Router
from pydantic import BaseModel

from authentication import AuthBearer, require_service_account
from discord.outbox import on_commit_enqueue
from help_tickets.build_applications import confirm
from help_tickets.models import BuildApplication
from help_tickets.tasks import process_build_ticket_task

PATH = "/build-applications/{application_id}/discord-confirm"
METHOD = "post"


class BuildConfirmRequest(BaseModel):
    discord_user_id: int


class BuildConfirmResponse(BaseModel):
    id: int
    confirmed: bool


class ErrorResponse(BaseModel):
    detail: str


ROUTE_SPEC = {
    "summary": "Confirm the BUILD steps the game doesn't share (bot).",
    "response": {
        200: BuildConfirmResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
}

router = Router(tags=["Help tickets"])


def post_build_application_discord_confirm(
    request, application_id: int, payload: BuildConfirmRequest
):
    require_service_account(request)
    try:
        application = confirm(application_id, payload.discord_user_id)
    except BuildApplication.DoesNotExist:
        return 404, {"detail": "That application no longer exists."}
    except PermissionError:
        return 403, {
            "detail": "Only the person who opened this ticket can confirm."
        }
    on_commit_enqueue(
        process_build_ticket_task,
        args=(application.ticket_id,),
        context=f"BUILD application {application.pk} confirmed",
    )
    return 200, {"id": application.pk, "confirmed": True}


router.post(PATH, **ROUTE_SPEC)(post_build_application_discord_confirm)
