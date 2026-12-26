"""POST "/{tribe_id}/groups/{group_id}/memberships" - apply to a tribe group."""

import logging
from datetime import timedelta

from django.utils import timezone

from authentication import AuthBearer
from eveonline.models import EveCharacter
from groups.helpers.feature_access import require_feature
from notifications.service import notify_user
from notifications.types.tribes import TRIBE_MEMBERSHIP_REQUESTED_KEY
from tribes.endpoints.memberships.schemas import (
    ApplyToGroupRequest,
    MembershipSchema,
)
from tribes.endpoints.memberships.serializers import serialize_membership
from tribes.helpers import (
    build_membership_snapshot,
    characters_missing_required_token,
    token_requirement_error_detail,
    application_blocked_by_trial,
    OFF_TRIAL_REQUIRED_DETAIL,
    user_can_manage_group,
)
from tribes.helpers.membership_decisions import (
    reapply_blocked_until,
    short_date,
)
from tribes.models import (
    TribeGroup,
    TribeGroupMembership,
    TribeGroupMembershipCharacter,
    TribeGroupMembershipCharacterHistory,
)

logger = logging.getLogger(__name__)


def _notify_chief_of_new_request(membership):
    """Tell every group chief (each timezone seat) a new application came in.

    A group without a chief tells whoever stands in: the tribe chief, else
    the alliance executor (docs/tribes/interim-chiefs.md).

    Goes through the notifications service: chiefs can mute it, and the
    Discord DM is sent by a worker, never inside this request.
    """
    # pylint: disable-next=import-outside-toplevel
    from tribes.helpers.chiefs import ChiefResolver

    # pylint: disable-next=import-outside-toplevel
    from tribes.helpers.invitations import members_page_url

    tg = membership.tribe_group
    url = members_page_url(tg)
    for chief in ChiefResolver().for_group(tg).users:
        try:
            notify_user(
                chief,
                TRIBE_MEMBERSHIP_REQUESTED_KEY,
                {
                    "group_name": tg.name,
                    "tribe_name": tg.tribe.name,
                    "applicant": membership.user.username,
                    "url": url,
                },
            )
        except Exception:  # pylint: disable=broad-except
            logger.warning(
                "Failed to queue tribe request notification to chief %s "
                "for group %s",
                chief,
                tg,
                exc_info=True,
            )


INVITE_ONLY_DETAIL = (
    "This group is invite only. Its chiefs invite pilots to join."
)
REAPPLY_WAIT = timedelta(hours=1)

PATH = "/{tribe_id}/groups/{group_id}/memberships"
METHOD = "post"
ROUTE_SPEC = {
    "summary": "Apply to join a tribe group.",
    "response": {200: MembershipSchema, 400: dict, 403: dict, 404: dict},
    "auth": AuthBearer(),
}


def post_membership(
    request, tribe_id: int, group_id: int, payload: ApplyToGroupRequest
):
    tg = TribeGroup.objects.filter(
        pk=group_id, tribe_id=tribe_id, is_active=True
    ).first()
    if not tg:
        return 404, {"detail": "TribeGroup not found."}

    denied = require_feature(request.user, "tribes.apply", tribe_group=tg)
    if denied:
        return denied

    if tg.invite_only:
        return 400, {"detail": INVITE_ONLY_DETAIL}

    if application_blocked_by_trial(request.user, tg):
        return 400, {"detail": OFF_TRIAL_REQUIRED_DETAIL}

    owned_characters = list(
        EveCharacter.objects.filter(
            character_id__in=payload.character_ids, user=request.user
        ).select_related("token")
    )
    missing_token = characters_missing_required_token(owned_characters, tg)
    if missing_token:
        return 400, {
            "detail": token_requirement_error_detail(
                missing_token, tg.required_token_type
            )
        }

    existing = TribeGroupMembership.objects.filter(
        user=request.user, tribe_group=tg
    ).first()

    if existing:
        if existing.status in (
            TribeGroupMembership.STATUS_PENDING,
            TribeGroupMembership.STATUS_ACTIVE,
        ):
            return 400, {
                "detail": f"Existing membership in status '{existing.status}' already exists."
            }

        wait = reapply_blocked_until(existing)
        if wait:
            return 400, {
                "detail": "A chief declined your last application. You can "
                f"apply again from {short_date(wait)}."
            }
        # status == inactive — reset to pending (re-application). Chiefs are
        # told of each one, so leaving and applying again waits a while.
        if (
            existing.left_at
            and timezone.now() - existing.left_at < REAPPLY_WAIT
        ):
            return 400, {
                "detail": "You left this group a moment ago. Try applying "
                "again in an hour."
            }
        membership = existing
        snapshot = build_membership_snapshot(
            request.user, tg, payload.character_ids
        )
        membership.status = TribeGroupMembership.STATUS_PENDING
        membership.requirement_snapshot = snapshot
        membership.approved_by = None
        membership.approved_at = None
        membership.left_at = None
        membership.removed_by = None
        membership.history_changed_by = request.user
        membership.save()

        # Clear any stale current-roster links (should be empty after leave,
        # but guard anyway) before attaching the new characters.
        membership.characters.all().delete()
    else:
        snapshot = build_membership_snapshot(
            request.user, tg, payload.character_ids
        )
        membership = TribeGroupMembership.objects.create(
            user=request.user,
            tribe_group=tg,
            status=TribeGroupMembership.STATUS_PENDING,
            requirement_snapshot=snapshot,
        )

    for char_id in payload.character_ids:
        character = EveCharacter.objects.filter(
            character_id=char_id, user=request.user
        ).first()
        if not character:
            logger.warning(
                "Character character_id=%s not found for user %s; skipping commit.",
                char_id,
                request.user,
            )
            continue
        _, created = TribeGroupMembershipCharacter.objects.get_or_create(
            membership=membership,
            character=character,
        )
        if created:
            TribeGroupMembershipCharacterHistory.objects.create(
                membership=membership,
                character=character,
                action=TribeGroupMembershipCharacterHistory.ACTION_ADDED,
                by=request.user,
            )

    _notify_chief_of_new_request(membership)
    can_manage = user_can_manage_group(request.user, tg)
    return 200, serialize_membership(
        membership,
        include_requirement_status=False,
        include_characters=can_manage,
    )
