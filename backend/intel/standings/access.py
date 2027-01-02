"""Who sees and edits what on Affiliations.

Every saved thing has an audience. Diplomats see everything, Fleet
Commanders and Recon what is for them or for everyone, other pilots only what
is for everyone, and a writer always sees their own. A pilot who can't see
something must get no hint that it exists, so answers are built from
``visible_records`` only: counts, lines and search included.

Agreements have audiences of their own, each including the ones above it:
Strategic FCs, the executor and Diplomats; CEOs and directors; full members;
everyone. Who records one may save it for pilots they aren't one of, and
still sees it as its writer.

Two kinds of pilot change things. An editor (``can_edit``) changes
everything. Recon fills in what they find: the kinds in ``adds``, for the
audiences in ``saves_for``, and answers to recommendations. What somebody
else saved, or decided, stays the editors' to change.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cached_property

from django.contrib.auth.models import User
from django.db.models import Q, QuerySet

from eveonline.helpers.alliances import alliance_corporations
from eveonline.helpers.characters.identity import owned_by_q
from groups.helpers.feature_access import can_use_feature
from groups.models import UserCommunityStatus
from intel.models import IntelEntity, IntelRecord
from intel.standings.members import coalition_of
from tribes.helpers.executor import executor_user_id

VIEW_FEATURE = "intel.standings"
FC_FEATURE = "intel.standings.fleet_commanders"
DIPLOMAT_FEATURE = "intel.standings.diplomats"
RECON_FEATURE = "intel.standings.recon"
REVIEW_FEATURE = "intel.affiliations"
STRATEGIC_FEATURE = "fleets.manage_any"

VIEW_FORBIDDEN = "Only pilots in the alliance can see affiliations."
EDIT_FORBIDDEN = "Only Fleet Commanders and Diplomats can change this."
FILL_FORBIDDEN = "Only Fleet Commanders, Diplomats and Recon can add to this."
ADD_FORBIDDEN = "Only Fleet Commanders and Diplomats can save this."
AUDIENCE_FORBIDDEN = (
    "Save it for everyone in the alliance, or for Fleet Commanders and Recon."
)
AGREEMENT_AUDIENCE_FORBIDDEN = "Pick who can see the agreement."
CHANGE_FORBIDDEN = (
    "Someone else saved this. Only Fleet Commanders and Diplomats can "
    "change it."
)

Audience = IntelRecord.Audience
Kind = IntelRecord.Kind
# Both from most pilots to fewest.
RECORD_AUDIENCES = (
    Audience.ALLIANCE.value,
    Audience.FLEET_COMMANDERS.value,
    Audience.DIPLOMATS.value,
)
AGREEMENT_AUDIENCES = (
    Audience.ALLIANCE.value,
    Audience.MEMBERS.value,
    Audience.LEADERS.value,
    Audience.STRATEGIC.value,
)
RECON_KINDS = (Kind.STRUCTURE, Kind.STAGING, Kind.SHIP_CACHE, Kind.NOTE)


@dataclass(frozen=True)
class Viewer:
    """What one pilot may see and do here."""

    user: User = field(repr=False)
    can_view: bool
    can_edit: bool
    can_review: bool
    diplomat: bool
    # The audiences this pilot reads, agreements aside.
    audiences: tuple[str, ...]
    # The kinds of record this pilot can add, and who for.
    adds: tuple[str, ...]
    saves_for: tuple[str, ...]

    @property
    def can_fill(self) -> bool:
        """Adds at least something, and answers recommendations."""
        return bool(self.adds)

    @property
    def user_id(self) -> int:
        return self.user.pk

    @cached_property
    def agreement_audiences(self) -> tuple[str, ...]:
        """The audiences whose agreements this pilot reads. Looked up when
        an answer needs it: most questions about a viewer don't."""
        return AGREEMENT_AUDIENCES[: _agreement_level(self)]

    def reads(self, kind: str) -> tuple[str, ...]:
        if kind == Kind.AGREEMENT:
            return self.agreement_audiences
        return self.audiences

    def saves(self, kind: str) -> tuple[str, ...]:
        """Who this pilot can save a record of that kind for."""
        if kind == Kind.AGREEMENT:
            return self.saves_agreements_for
        return self.saves_for

    @property
    def saves_agreements_for(self) -> tuple[str, ...]:
        return AGREEMENT_AUDIENCES if self.can_edit else ()


def _agreement_level(viewer: Viewer) -> int:
    """How many of the audiences, from everyone down, include the pilot."""
    user = viewer.user
    if (
        viewer.diplomat
        or can_use_feature(user, STRATEGIC_FEATURE)
        or executor_user_id() == user.pk
    ):
        return 4
    if (
        alliance_corporations()
        .filter(
            owned_by_q(user.pk, "ceo__") | owned_by_q(user.pk, "directors__")
        )
        .exists()
    ):
        return 3
    # A Fleet Commander or Recon from outside the alliance can open the page.
    full = can_use_feature(user, VIEW_FEATURE) and (
        UserCommunityStatus.objects.filter(
            user_id=user.pk,
            # Not a trial. Pilots on leave can't open the page at all.
            status=UserCommunityStatus.STATUS_ACTIVE,
        ).exists()
    )
    return 2 if full else 1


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
        user=user,
        can_view=filler or can_use_feature(user, VIEW_FEATURE),
        can_edit=editor,
        can_review=reviewer,
        diplomat=diplomat,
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
        return RECORD_AUDIENCES
    if filler:
        return (Audience.ALLIANCE.value, Audience.FLEET_COMMANDERS.value)
    return ()


def add_refusal(viewer: Viewer, kind: str, audience: str) -> str:
    """Why this pilot can't save it; empty when they can."""
    if not viewer.can_fill:
        return FILL_FORBIDDEN
    if kind not in viewer.adds:
        return ADD_FORBIDDEN
    if audience not in viewer.saves(kind):
        if kind == Kind.AGREEMENT:
            return AGREEMENT_AUDIENCE_FORBIDDEN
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
    agreement = Q(kind=Kind.AGREEMENT)
    return IntelRecord.objects.filter(
        (~agreement & Q(audience__in=viewer.audiences))
        | (agreement & Q(audience__in=viewer.agreement_audiences))
        | Q(created_by_id=viewer.user_id)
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


def _naming(entity: IntelEntity) -> Q:
    shared = IntelRecord.parties.through.objects.filter(
        intelentity_id=entity.pk
    )
    return Q(entity=entity) | Q(pk__in=shared.values("intelrecord_id"))


def about(entity: IntelEntity) -> Q:
    """Records about a group. An agreement is about every group in it, and
    a coalition's about every alliance in the coalition."""
    coalition = coalition_of(entity)
    if coalition is None:
        return _naming(entity)
    return _naming(entity) | (Q(kind=Kind.AGREEMENT) & _naming(coalition))
