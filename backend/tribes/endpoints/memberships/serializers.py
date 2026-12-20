"""Shared serializer helpers for membership endpoints."""

from eveonline.helpers.characters import user_primary_character

from tribes.endpoints.memberships.schemas import MembershipSchema
from tribes.helpers.membership_decisions import (
    chief_name,
    reapply_blocked_until,
    reason_label,
)
from tribes.helpers.requirements import check_character_meets_requirements
from tribes.helpers.token_requirements import character_has_required_token
from tribes.models import (
    TribeGroupMembership,
    TribeGroupMembershipCharacterHistory,
    TribeGroupMembershipHistory,
)


def _character_committed_at(membership_id: int, character_id: int) -> str:
    """
    Return the ISO timestamp when the character was committed (action=added).
    Falls back to an empty string if no history exists.
    """
    h = (
        TribeGroupMembershipCharacterHistory.objects.filter(
            membership_id=membership_id,
            character_id=character_id,
            action=TribeGroupMembershipCharacterHistory.ACTION_ADDED,
        )
        .order_by("at")
        .first()
    )
    return h.at.isoformat() if h else ""


_LOOKUP = object()


def latest_history_rows(memberships) -> dict:
    """The latest history row of each inactive membership, in one query,
    for list callers (serialize_membership's ``latest``)."""
    ids = [
        m.pk
        for m in memberships
        if m.status == TribeGroupMembership.STATUS_INACTIVE
    ]
    latest = {}
    rows = (
        TribeGroupMembershipHistory.objects.filter(membership_id__in=ids)
        .select_related("changed_by")
        .order_by("membership_id", "-changed_at", "-pk")
    )
    for row in rows:
        latest.setdefault(row.membership_id, row)
    return latest


def _decision_fields(m: TribeGroupMembership, row=_LOOKUP) -> dict:
    """The latest decline on an inactive membership: why, the message and
    when the pilot may apply again."""
    if m.status != TribeGroupMembership.STATUS_INACTIVE:
        return {}
    # Only while the decline is the latest event: a member who later left
    # or was removed isn't shown an old decline.
    if row is _LOOKUP:
        row = latest_history_rows([m]).get(m.pk)
    if row is None or row.reason != "denied":
        return {}
    wait = reapply_blocked_until(m)
    return {
        "reapply_after": wait.isoformat() if wait else None,
        "decision_reason": row.decision_reason or None,
        "decision_reason_label": reason_label(row.decision_reason) or None,
        "decision_message": row.message or None,
        "decided_at": row.changed_at.isoformat(),
        "decided_by_name": (
            chief_name(row.changed_by) if row.changed_by else None
        ),
    }


def serialize_membership(
    m: TribeGroupMembership,
    *,
    include_requirement_status: bool = False,
    include_characters: bool = True,
    primary=_LOOKUP,
    latest=None,
):
    """
    Serialize a TribeGroupMembership to MembershipSchema.

    List callers pass ``primary`` (the user's main, or None) and ``latest``
    (latest_history_rows) from one batch lookup each; otherwise they are
    looked up here.

    Always includes primary_character_id/primary_character_name for the
    membership's user. The characters list (committed alts) is only
    populated when include_characters is True (viewer has permission).
    """
    if primary is _LOOKUP:
        primary = user_primary_character(m.user)
    primary_character_id = primary.character_id if primary else None
    primary_character_name = (primary.character_name or "") if primary else ""

    character_list = []
    if include_characters:
        if "characters" in getattr(m, "_prefetched_objects_cache", {}):
            chars = m.characters.all()
        else:
            chars = m.characters.select_related("character__token").all()
        for c in chars:
            char_data = {
                "id": c.pk,
                "character_id": c.character.character_id,
                "character_name": c.character.character_name,
                "committed_at": _character_committed_at(m.pk, c.character_id),
                "left_at": None,
                "missing_token": not character_has_required_token(
                    c.character, m.tribe_group
                ),
            }
            if include_requirement_status:
                req_snapshot = check_character_meets_requirements(
                    c.character, m.tribe_group
                )
                # No requirements → everyone qualifies; otherwise at least one requirement must be met
                char_data["qualifies"] = not req_snapshot or any(
                    data["met"] for data in req_snapshot.values()
                )
                char_data["missing_skills"] = any(
                    data.get("skill_met") is False
                    for data in req_snapshot.values()
                )
                char_data["missing_assets"] = any(
                    data.get("asset_met") is False
                    for data in req_snapshot.values()
                )
            character_list.append(char_data)

    return MembershipSchema(
        id=m.pk,
        user_id=m.user_id,
        tribe_group_id=m.tribe_group_id,
        tribe_group_name=str(m.tribe_group),
        tribe_id=m.tribe_group.tribe_id,
        status=m.status,
        rank_id=m.rank_id,
        rank_code=m.rank.code if m.rank_id else None,
        rank_name=m.rank.name if m.rank_id else None,
        inactive_reason=m.history_inactive_reason or "",
        requirement_snapshot=m.requirement_snapshot,
        created_at=m.created_at.isoformat(),
        approved_by_id=m.approved_by_id,
        approved_at=m.approved_at.isoformat() if m.approved_at else None,
        left_at=m.left_at.isoformat() if m.left_at else None,
        primary_character_id=primary_character_id,
        primary_character_name=primary_character_name,
        characters=character_list,
        **_decision_fields(m, _LOOKUP if latest is None else latest.get(m.pk)),
    )
