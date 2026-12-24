"""POST "/admin/mentors" - make a pilot a mentor directly."""

from django.db import transaction
from django.utils import timezone

from authentication import AuthBearer
from eveonline.models import EvePlayer
from learning.endpoints.mentors.common import (
    ERRORS,
    handles_errors,
    ok,
    require_manage,
)
from learning.mentors import service
from learning.mentors.schemas import InviteTeacherBody, MentorActionResponse
from learning.mentors.service import MentorError
from learning.models import MentorProfile
from manage_hub.changes import added, saving

PATH = "/admin/mentors"
METHOD = "post"
ROUTE_SPEC = {
    "summary": "Make a pilot a mentor by their main character's name.",
    "auth": AuthBearer(),
    "response": {200: MentorActionResponse, **ERRORS},
}


def _approve(request, profile: MentorProfile) -> None:
    profile.status = MentorProfile.STATUS_APPROVED
    profile.decided_by = request.user
    profile.decided_at = timezone.now()
    profile.save()


@handles_errors
def post_admin_mentor(request, payload: InviteTeacherBody):

    require_manage(request.user)
    name = (payload.character_name or "").strip()
    player = (
        EvePlayer.objects.filter(
            primary_character__character_name__iexact=name
        )
        .select_related("user")
        .first()
    )
    if player is None or player.user is None:
        raise MentorError(f"No pilot with the main character {name}.", 404)
    profile = MentorProfile.objects.filter(user=player.user).first()
    with transaction.atomic():
        if profile is None:
            profile = MentorProfile(user=player.user)
            service.seed_mentor_availability(profile)
            _approve(request, profile)
            added(request.user, profile)
        else:
            with saving(request.user, profile):
                _approve(request, profile)
    return ok(f"{name} is a mentor.")
