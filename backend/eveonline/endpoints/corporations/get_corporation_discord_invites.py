"""GET /corporations/{corporation_id}/discord/invites - who isn't on the
corporation's Discord server (#3639)."""

from django.utils import timezone

from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.endpoints.corporations.schemas import (
    CorporationDiscordInvitePerson,
    CorporationDiscordInvites,
)
from eveonline.helpers.corporations.discord_member_invites import (
    INVITE_EVERY,
    MAX_PER_SEND,
    NOTE_MAX_LENGTH,
    Person,
    roster,
    sender_label,
)
from eveonline.helpers.corporations.permissions import (
    can_edit_corporation_settings,
)
from eveonline.helpers.corporations.profile import load_corporation

PATH = "corporations/{corporation_id}/discord/invites"
METHOD = "get"
ROUTE_SPEC = {
    "response": {
        200: CorporationDiscordInvites,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": "Members missing from the corporation's Discord (CEO and directors)",
}


def _person(person: Person, now) -> CorporationDiscordInvitePerson:
    return CorporationDiscordInvitePerson(
        user_id=person.user_id,
        name=person.name,
        has_discord=person.discord_id is not None,
        on_server=person.on_server,
        switched_off=person.switched_off,
        last_invited_at=person.last_invited_at,
        last_status=person.last_status,
        can_resend_at=person.can_resend_at,
        skip_reason=person.skip_reason(now),
    )


def get_corporation_discord_invites(request, corporation_id: int):
    corporation = load_corporation(corporation_id)
    if corporation is None:
        return 404, ErrorResponse(detail="Corporation not found")
    if not can_edit_corporation_settings(request.user, corporation):
        return 403, ErrorResponse(detail="Not authorised")
    current = roster(corporation)
    guild = corporation.discord_guild
    now = timezone.now()
    return CorporationDiscordInvites(
        state=current.state,
        server_name=guild.name if guild else None,
        corporation_name=corporation.name,
        sender=sender_label(request.user, corporation),
        members=len(current.people),
        on_server=len(current.on_server),
        unregistered=current.unregistered,
        list_read_at=guild.member_list_read_at if guild else None,
        note_max_length=NOTE_MAX_LENGTH,
        invite_every_days=INVITE_EVERY.days,
        max_per_send=MAX_PER_SEND,
        missing=[_person(p, now) for p in current.missing],
        without_discord=[_person(p, now) for p in current.without_discord],
    )
