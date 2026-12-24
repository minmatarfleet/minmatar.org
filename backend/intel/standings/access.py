"""Who sees and edits what on Affiliations.

Every saved thing has an audience. Diplomats see everything, Fleet
Commanders what is for them or for everyone, other pilots only what is for
everyone, and a writer always sees their own. A pilot who can't see
something must get no hint that it exists, so answers are built from
``visible_records`` only: counts, lines and search included.
"""

from __future__ import annotations

from dataclasses import dataclass

from django.db.models import Q, QuerySet

from groups.helpers.feature_access import can_use_feature
from intel.models import IntelEntity, IntelRecord

VIEW_FEATURE = "intel.standings"
FC_FEATURE = "intel.standings.fleet_commanders"
DIPLOMAT_FEATURE = "intel.standings.diplomats"
REVIEW_FEATURE = "intel.affiliations"

VIEW_FORBIDDEN = "Only pilots in the alliance can see affiliations."
EDIT_FORBIDDEN = "Only Fleet Commanders and Diplomats can change this."

Audience = IntelRecord.Audience


@dataclass(frozen=True)
class Viewer:
    """What one pilot may see and do here."""

    user_id: int
    can_view: bool
    can_edit: bool
    can_review: bool
    audiences: tuple[str, ...]


def viewer_for(user) -> Viewer:
    diplomat = can_use_feature(user, DIPLOMAT_FEATURE)
    # The intel team already reviews who flies for whom; they work here too.
    reviewer = can_use_feature(user, REVIEW_FEATURE)
    editor = diplomat or reviewer or can_use_feature(user, FC_FEATURE)
    audiences = [Audience.ALLIANCE.value]
    if editor:
        audiences.append(Audience.FLEET_COMMANDERS.value)
    if diplomat:
        audiences.append(Audience.DIPLOMATS.value)
    return Viewer(
        user_id=user.id,
        can_view=editor or can_use_feature(user, VIEW_FEATURE),
        can_edit=editor,
        can_review=reviewer,
        audiences=tuple(audiences),
    )


def visible_records(viewer: Viewer) -> QuerySet:
    if not viewer.can_view:
        return IntelRecord.objects.none()
    return IntelRecord.objects.filter(
        Q(audience__in=viewer.audiences) | Q(created_by_id=viewer.user_id)
    )


def about(entity: IntelEntity) -> Q:
    """Records about a group. An agreement is about every group in it."""
    shared = IntelRecord.parties.through.objects.filter(
        intelentity_id=entity.pk
    )
    return Q(entity=entity) | Q(pk__in=shared.values("intelrecord_id"))
