"""Who may see an undisclosed campaign, and what everyone else gets.

An undisclosed campaign is for its managers and the coordinators they
invite. Everyone else sees an Upcoming Campaign with its start time and an
Enlist button: no name, no slug, no sides, no end date. The redaction is
done here, in the API, so nothing the page leaves out is still in the JSON.

Pilots of an alliance or corporation on a campaign's Ally side read a
disclosed campaign as alliance members do. While it is undisclosed they are
treated like anyone else: only managers and coordinators see it.

A campaign is reached by its slug or by its ``public_key``. While it is
undisclosed, the slug only resolves for people who may see it, since the
slug is made from the name.
"""

from __future__ import annotations

from django.db.models import Q
from django.http import Http404

from campaigns.models import Campaign

GENERIC_NAME = "Upcoming Campaign"

MANAGER = "manager"
COORDINATOR = "coordinator"
MEMBER = "member"


def _user(user):
    return user if getattr(user, "is_authenticated", False) else None


def coordinated_ids(user) -> set[int]:
    """Campaign ids the user coordinates through any of their characters."""
    user = _user(user)
    if user is None:
        return set()
    # Imported here: eveonline imports campaigns models at load time.
    from eveonline.models import EveCharacter  # pylint: disable=C0415
    from campaigns.models import CampaignCoordinator  # pylint: disable=C0415

    from campaigns.services import roles  # pylint: disable=C0415

    character_ids = EveCharacter.objects.filter(user=user).values_list(
        "character_id", flat=True
    )
    by_invite = set(
        CampaignCoordinator.objects.filter(
            character_id__in=list(character_ids)
        ).values_list("campaign_id", flat=True)
    )
    # Holders of a campaign role (Coordinator, FC, Diplomat, Recon) see it
    # like an invited coordinator does.
    return by_invite | roles.campaign_ids(user)


def allied_ids(user) -> set[int]:
    """Disclosed campaigns whose Ally side lists one of the user's
    characters, their corporation or their alliance.

    Faction parties do not count: an allied militia would open the campaign
    to everyone in it.
    """
    user = _user(user)
    if user is None:
        return set()
    from eveonline.models import EveCharacter  # pylint: disable=C0415
    from campaigns.models import (  # pylint: disable=C0415
        CampaignParty,
        PartySide,
    )

    characters = list(
        EveCharacter.objects.filter(user=user).values_list(
            "character_id", "corporation_id", "alliance_id"
        )
    )
    if not characters:
        return set()
    character_ids = {row[0] for row in characters}
    corporation_ids = {row[1] for row in characters if row[1]}
    alliance_ids = {row[2] for row in characters if row[2]}
    return set(
        CampaignParty.objects.filter(
            side=PartySide.ALLY, campaign__undisclosed=False
        )
        .filter(
            Q(character_id__in=character_ids)
            | Q(corporation_id__in=corporation_ids)
            | Q(alliance_id__in=alliance_ids)
        )
        .values_list("campaign_id", flat=True)
    )


def is_ally(user, campaign: Campaign) -> bool:
    """Reads this campaign as an alliance member does, as an ally."""
    if campaign.undisclosed:
        return False
    return campaign.id in allied_ids(user)


def is_manager(user, campaign: Campaign) -> bool:
    user = _user(user)
    if user is None:
        return False
    # The manage module imports the public endpoints; keep it lazy.
    from campaigns.endpoints.manage import (  # pylint: disable=C0415
        _can_manage,
    )

    return _can_manage(user, campaign)


def role(user, campaign: Campaign) -> str:
    if is_manager(user, campaign):
        return MANAGER
    if campaign.id in coordinated_ids(user):
        return COORDINATOR
    return MEMBER


def sees_details(user, campaign: Campaign) -> bool:
    if not campaign.undisclosed:
        return True
    return role(user, campaign) != MEMBER


def address(campaign: Campaign, user) -> str:
    """The path segment this viewer uses for the campaign."""
    if sees_details(user, campaign):
        return campaign.slug
    return campaign.public_key


def display_name(campaign: Campaign, user) -> str:
    if sees_details(user, campaign):
        return campaign.name
    return GENERIC_NAME


def commander_order(campaign: Campaign, user) -> str:
    """The order pilots read. A draft is the managers' until published."""
    if campaign.commander_order_is_draft and not is_manager(user, campaign):
        return ""
    return campaign.commander_order_text


def coordinator_may(campaign: Campaign, scope: str) -> bool:
    """What the managers shared with invited coordinators and their linked
    Discord servers."""
    return scope in (campaign.coordinator_scopes or [])


def invited(user, campaign: Campaign) -> bool:
    """An invited coordinator (``CampaignCoordinator``), not a role holder."""
    from eveonline.models import EveCharacter  # pylint: disable=C0415

    user = _user(user)
    if user is None:
        return False
    return campaign.coordinators.filter(
        character_id__in=list(
            EveCharacter.objects.filter(user=user).values_list(
                "character_id", flat=True
            )
        )
    ).exists()


def scopes(user, campaign: Campaign) -> set[str]:
    """What a coordinator-view viewer may read: the scopes shared with
    invited coordinators, if they are one, plus what their roles read."""
    from campaigns.services import roles  # pylint: disable=C0415

    shared = (
        set(campaign.coordinator_scopes or [])
        if invited(user, campaign)
        else set()
    )
    return shared | roles.reads(user, campaign)


def may_add_timer(user, campaign: Campaign) -> bool:
    """The website's Add a timer, sent to this campaign: anyone taking part
    in it while it is live (managers any time): invited coordinators, role
    holders and, for a disclosed campaign, pilots with the campaigns feature
    and its allies. No campaign role is needed (``/campaign-timer`` on
    Discord still asks for Recon, FC or Coordinator)."""
    user = _user(user)
    if user is None:
        return False
    viewer = role(user, campaign)
    if viewer == MANAGER:
        return True
    # pylint: disable-next=import-outside-toplevel
    from campaigns.services.discord_reports import REPORTING_STATUSES

    if campaign.status not in REPORTING_STATUSES:
        return False
    if viewer == COORDINATOR:
        return True
    if campaign.undisclosed:
        return False
    if is_ally(user, campaign):
        return True
    # pylint: disable-next=import-outside-toplevel
    from groups.helpers.feature_access import can_use_feature

    return can_use_feature(user, "campaigns.view")


def user_may(user, campaign: Campaign, scope: str) -> bool:
    return scope in scopes(user, campaign)


def is_known_to(user, campaign: Campaign) -> bool:
    """Whether this viewer may learn that the campaign exists: not a draft
    or an undisclosed campaign, unless they have a part in it."""
    if is_manager(user, campaign):
        return True
    viewer = _user(user)
    staff = bool(viewer and (viewer.is_staff or viewer.is_superuser))
    if (
        campaign.status == "draft"
        and not staff
        and campaign.id not in coordinated_ids(user)
    ):
        return False
    return sees_details(user, campaign)


def campaign_or_404(user, slug: str) -> Campaign:
    """The campaign at ``slug`` for a manage endpoint, or 404.

    A campaign the caller may not see at all (a draft, or an undisclosed
    campaign) is a 404 like an unknown slug, so the answer to a permission
    check never says whether a slug exists. Managers always find it.
    """
    campaign = Campaign.objects.filter(slug=slug).first()
    if campaign is None or not is_known_to(user, campaign):
        raise Http404
    return campaign


def resolve(queryset, key: str, user) -> Campaign:
    """The campaign at ``key`` (slug or public key) for this viewer, or 404.

    The slug of an undisclosed campaign does not resolve for people who may
    not see it, so trying names in the URL tells them nothing.
    """
    campaign = queryset.filter(Q(slug=key) | Q(public_key=key)).first()
    if campaign is None:
        raise Http404
    if (
        campaign.undisclosed
        and key != campaign.public_key
        and not sees_details(user, campaign)
    ):
        raise Http404
    return campaign
