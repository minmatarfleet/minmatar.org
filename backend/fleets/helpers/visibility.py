"""Which fleets a list may show, now that tribe groups host fleets.

A fleet with no host group is unaffected. A group fleet is visible to
everyone when it is open to the alliance; otherwise only to the group's
active members, the people who manage the group and its FC. Alliance
metrics count only fleets anyone in the alliance could see.
See docs/tribes/tribe-publishing.md.

A private (invite-only) fleet is left out of every list and count until it
is declassified, except for the people who may see it
(fleets.helpers.private_visibility).

A pilot without fleets.view_alliance (associates, and anyone whose
affiliation lacks it) sees only the fleets of their own tribe groups, the ones
forwarded to their corporation, the ones of a campaign they are in (ally,
role holder or coordinator), and the ones they created, were invited to or
flew in.
"""

from __future__ import annotations

from django.db.models import Q

from eveonline.helpers.characters import user_primary_character
from eveonline.models import EveCharacter
from fleets.helpers.private_visibility import (
    is_hidden_private,
    is_invited,
    listed_private_q,
    private_hidden_q,
)
from tribes.helpers.publishing import can_view_group_items, visible_group_ids
from tribes.models import TribeGroupCorporationFollow

VIEW_ALLIANCE_FEATURE = "fleets.view_alliance"


def _is_strategic_fc(user) -> bool:
    """Strategic FCs see every fleet (fleets.endpoints.helpers)."""
    # Imported here: the feature registry imports fleet models.
    from groups.helpers.feature_access import (  # pylint: disable=import-outside-toplevel
        can_use_feature,
    )

    return can_use_feature(user, "fleets.manage_any")


def limited_to_own_groups(user) -> bool:
    """True when the user may only see their own tribe groups' fleets.

    Only a pilot whose affiliation lacks fleets.view_alliance is limited:
    one with no affiliation keeps the audience rules. Nobody is limited until
    the feature is wired to an affiliation (sync_pilot_features).
    """
    # Imported here: the feature registry imports fleet models.
    from groups.helpers.feature_access import (  # pylint: disable=import-outside-toplevel
        can_use_feature,
        feature_configured,
        user_affiliation,
    )

    if not getattr(user, "is_authenticated", False) or not user.pk:
        return False
    if not feature_configured(VIEW_ALLIANCE_FEATURE):
        return False
    if user_affiliation(user) is None:
        return False
    return not (
        can_use_feature(user, VIEW_ALLIANCE_FEATURE) or _is_strategic_fc(user)
    )


def _campaign_ids(user) -> set[int]:
    """Campaigns the user is in: an Ally party, or a role or coordination."""
    # Imported here: campaigns import fleet models.
    from campaigns.services.disclosure import (  # pylint: disable=import-outside-toplevel
        allied_ids,
        coordinated_ids,
    )

    return allied_ids(user) | coordinated_ids(user)


def outside_own_groups(user, fleet) -> bool:
    """True when a limited user may not see this fleet."""
    if not limited_to_own_groups(user) or fleet.created_by_id == user.pk:
        return False
    if (
        fleet.campaign_id
        and (fleet.host_group_id is None or fleet.open_to_alliance)
        and not is_hidden_private(fleet)
        and fleet.campaign_id in _campaign_ids(user)
    ):
        return False
    if (
        is_invited(user, fleet)
        or _flown_ids(user)
        .filter(eve_fleet_instance__eve_fleet_id=fleet.pk)
        .exists()
    ):
        return False
    if (
        fleet.open_to_alliance
        and not fleet.invite_only
        and fleet.host_group_id in _forwarded_group_ids(user)
    ):
        return False
    return not (
        fleet.host_group_id and can_view_group_items(user, fleet.host_group)
    )


def outside_own_groups_by_id(user, fleet_id) -> bool:
    """``outside_own_groups`` for a route's fleet id. A missing fleet is
    left to the view."""
    if not limited_to_own_groups(user):
        return False
    # pylint: disable-next=import-outside-toplevel
    from fleets.models import EveFleet

    fleet = EveFleet.objects.filter(pk=fleet_id).first()
    return fleet is not None and outside_own_groups(user, fleet)


def _forwarded_group_ids(user) -> set[int]:
    """Groups whose fleet posts are forwarded to the corporation of the
    user's main."""
    character = user_primary_character(user)
    if character is None or not character.corporation_id:
        return set()
    follows = TribeGroupCorporationFollow.objects.filter(
        corporation__corporation_id=character.corporation_id,
        status=TribeGroupCorporationFollow.STATUS_APPROVED,
    ).select_related("corporation__alliance", "corporation__faction")
    return {f.tribe_group_id for f in follows if f.is_forwarding()}


def _invited_ids(user):
    # pylint: disable-next=import-outside-toplevel
    from fleets.models import EveFleetInvite

    return EveFleetInvite.objects.filter(user_id=user.pk).values(
        "eve_fleet_id"
    )


def _flown_ids(user):
    """Fleets any of the user's characters was tracked in."""
    # pylint: disable-next=import-outside-toplevel
    from fleets.models import EveFleetInstanceMember

    return EveFleetInstanceMember.objects.filter(
        character_id__in=EveCharacter.objects.filter(user=user).values(
            "character_id"
        )
    ).values_list("eve_fleet_instance__eve_fleet_id", flat=True)


def alliance_fleets_q() -> Q:
    """Fleets that are not members-only group fleets or private fleets."""
    return (Q(host_group__isnull=True) | Q(open_to_alliance=True)) & ~(
        private_hidden_q()
    )


def alliance_metric_fleets_q() -> Q:
    """Fleets alliance numbers count: alliance fleets our own FCs ran. An
    allied FC's campaign fleet (``ally_fleet``) is listed and visible
    but never counted (docs/campaigns/ally-fleets.md)."""
    return alliance_fleets_q() & Q(ally_fleet=False)


def visible_fleets_q(user) -> Q:
    """Filter for fleet lists shown to ``user``."""
    q = alliance_fleets_q()
    if not getattr(user, "is_authenticated", False) or not user.pk:
        return q
    if user.is_superuser or _is_strategic_fc(user):
        return Q()
    if limited_to_own_groups(user):
        own = Q(host_group_id__in=visible_group_ids(user)) & ~(
            private_hidden_q()
        )
        # Only what the corporation channel gets: never a members-only fleet.
        forwarded = Q(
            host_group_id__in=_forwarded_group_ids(user),
            open_to_alliance=True,
        ) & ~(private_hidden_q())
        # An invite to a normal fleet lists it before it is answered; a
        # private one is listed as for anyone else (listed_private_q).
        invited = Q(pk__in=_invited_ids(user)) & ~private_hidden_q()
        flown = Q(pk__in=_flown_ids(user)) & alliance_fleets_q()
        # A campaign they are in shows its fleets, never a members-only or
        # private one. Only the campaign Fleets tab ignores the fleet's
        # audience; the hub list and the fleet page still apply it.
        campaign = Q(campaign_id__in=_campaign_ids(user)) & alliance_fleets_q()
        return (
            own
            | forwarded
            | campaign
            | invited
            | flown
            | Q(created_by_id=user.pk)
            | listed_private_q(user)
        )
    group_ids = visible_group_ids(user)
    if group_ids:
        q |= Q(host_group_id__in=group_ids)
    q |= Q(created_by_id=user.pk)
    return q | (private_hidden_q() & listed_private_q(user))


def srp_candidate_fleets_q(user) -> Q:
    """Fleets a pilot may be offered when filing a loss: the ones they can
    see, plus any fleet one of their characters was tracked in."""
    q = visible_fleets_q(user)
    if getattr(user, "is_authenticated", False) and user.pk:
        q |= Q(pk__in=_flown_ids(user))
    return q


def public_kills_allowed(fleet) -> bool:
    """Whether anyone with the link may see the fleet's kills page."""
    if fleet.status == "cancelled":
        return False
    if fleet.host_group_id and not fleet.open_to_alliance:
        return False
    audience = fleet.effective_audience
    if audience is not None and audience.hidden:
        return False
    return True
