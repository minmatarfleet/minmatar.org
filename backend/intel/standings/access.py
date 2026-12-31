"""Who sees and edits what on Affiliations.

Every saved thing has an audience. Diplomats see everything, Fleet
Commanders and Recon what is for them or for everyone, other pilots only what
is for everyone, and a writer always sees their own. A pilot who can't see
something must get no hint that it exists, so answers are built from
``visible_records`` only: counts, lines and search included.

Two kinds of pilot change things. An editor (``can_edit``) changes
everything. Recon fills in what they find: the kinds in ``adds``, for the
audiences in ``saves_for``, and answers to recommendations. What somebody
else saved, or decided, stays the editors' to change.
"""

from __future__ import annotations

from dataclasses import dataclass

from django.db.models import Q, QuerySet

from groups.helpers.feature_access import can_use_feature
from intel.models import IntelEntity, IntelRecord

VIEW_FEATURE = "intel.standings"
FC_FEATURE = "intel.standings.fleet_commanders"
DIPLOMAT_FEATURE = "intel.standings.diplomats"
RECON_FEATURE = "intel.standings.recon"
REVIEW_FEATURE = "intel.affiliations"

VIEW_FORBIDDEN = "Only pilots in the alliance can see affiliations."
EDIT_FORBIDDEN = "Only Fleet Commanders and Diplomats can change this."
FILL_FORBIDDEN = "Only Fleet Commanders, Diplomats and Recon can add to this."
ADD_FORBIDDEN = "Only Fleet Commanders and Diplomats can save this."
AUDIENCE_FORBIDDEN = (
    "Save it for everyone in the alliance, or for Fleet Commanders and Recon."
)
CHANGE_FORBIDDEN = (
    "Someone else saved this. Only Fleet Commanders and Diplomats can "
    "change it."
)

Audience = IntelRecord.Audience
Kind = IntelRecord.Kind
RECON_KINDS = (Kind.STRUCTURE, Kind.STAGING, Kind.SHIP_CACHE, Kind.NOTE)


@dataclass(frozen=True)
class Viewer:
    """What one pilot may see and do here."""

    user_id: int
    can_view: bool
    can_edit: bool
    can_review: bool
    # The audiences this pilot reads.
    audiences: tuple[str, ...]
    # The kinds of record this pilot can add, and who for.
    adds: tuple[str, ...]
    saves_for: tuple[str, ...]

    @property
    def can_fill(self) -> bool:
        """Adds at least something, and answers recommendations."""
        return bool(self.adds)


def viewer_for(user) -> Viewer:
    diplomat = can_use_feature(user, DIPLOMAT_FEATURE)
    # The intel team already reviews who flies for whom; they work here too.
    reviewer = can_use_feature(user, REVIEW_FEATURE)
    editor = diplomat or reviewer or can_use_feature(user, FC_FEATURE)
    filler = editor or can_use_feature(user, RECON_FEATURE)
    audiences = [Audience.ALLIANCE.value]
    if filler:
        audiences.append(Audience.FLEET_COMMANDERS.value)
    if diplomat:
        audiences.append(Audience.DIPLOMATS.value)
    return Viewer(
        user_id=user.id,
        can_view=filler or can_use_feature(user, VIEW_FEATURE),
        can_edit=editor,
        can_review=reviewer,
        audiences=tuple(audiences),
        adds=_adds(editor, filler),
        saves_for=_saves_for(editor, filler),
    )


def _adds(editor: bool, filler: bool) -> tuple[str, ...]:
    if editor:
        return tuple(Kind.values)
    return tuple(kind.value for kind in RECON_KINDS) if filler else ()


def _saves_for(editor: bool, filler: bool) -> tuple[str, ...]:
    # An editor may write for Diplomats without reading what they save.
    if editor:
        return tuple(Audience.values)
    if filler:
        return (Audience.ALLIANCE.value, Audience.FLEET_COMMANDERS.value)
    return ()


def add_refusal(viewer: Viewer, kind: str, audience: str) -> str:
    """Why this pilot can't save it; empty when they can."""
    if not viewer.can_fill:
        return FILL_FORBIDDEN
    if kind not in viewer.adds:
        return ADD_FORBIDDEN
    if audience not in viewer.saves_for:
        return AUDIENCE_FORBIDDEN
    return ""


def can_change(viewer: Viewer, record: IntelRecord) -> bool:
    """Change or remove it. Recon only does so to their own, and not once a
    Diplomat kept it for Diplomats: saving it again would show it."""
    return viewer.can_edit or (
        record.created_by_id == viewer.user_id
        and record.kind in viewer.adds
        and record.audience in viewer.saves_for
    )


def change_refusal(viewer: Viewer, record: IntelRecord, audience: str) -> str:
    """Why this pilot can't save the change; empty when they can."""
    if not can_change(viewer, record):
        return CHANGE_FORBIDDEN
    return add_refusal(viewer, record.kind, audience)


def visible_records(viewer: Viewer) -> QuerySet:
    if not viewer.can_view:
        return IntelRecord.objects.none()
    return IntelRecord.objects.filter(
        Q(audience__in=viewer.audiences) | Q(created_by_id=viewer.user_id)
    )


def has_records(viewer: Viewer) -> Q:
    """Groups with something saved about them that the viewer can see."""
    seen = visible_records(viewer)
    parties = IntelRecord.parties.through.objects.filter(
        intelrecord_id__in=seen.values("pk")
    )
    return Q(pk__in=seen.values("entity_id")) | Q(
        pk__in=parties.values("intelentity_id")
    )


def about(entity: IntelEntity) -> Q:
    """Records about a group. An agreement is about every group in it."""
    shared = IntelRecord.parties.through.objects.filter(
        intelentity_id=entity.pk
    )
    return Q(entity=entity) | Q(pk__in=shared.values("intelrecord_id"))
