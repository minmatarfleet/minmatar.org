"""Who can see corporation admin (roster, activity, Discord status)."""

from django.contrib.auth.models import User

from eveonline.helpers.alliances import (
    executor_corporations,
    member_corporations,
)
from eveonline.helpers.characters.identity import owned_by_q
from eveonline.models import EveCharacter, EveCorporation
from groups.helpers import PEOPLE_TEAM, TECH_TEAM, user_in_team
from groups.helpers.feature_access import can_use_feature


def _owns(user: User, character: EveCharacter | None) -> bool:
    """Ownership rule from eveonline.helpers.characters.identity: the
    character's user, or its token's user only when it has no user."""
    if character is None:
        return False
    if character.user_id:
        return character.user_id == user.id
    token = character.token
    return bool(token and token.user_id == user.id)


def ceo_user(corporation: EveCorporation) -> User | None:
    """The site user who owns the CEO character, matched like user_is_ceo."""
    ceo = corporation.ceo
    if ceo is None:
        return None
    if ceo.user_id:
        return ceo.user
    token = ceo.token
    return token.user if token and token.user_id else None


def user_is_ceo(user: User, corporation: EveCorporation) -> bool:
    return _owns(user, corporation.ceo)


def can_manage_corporation(user: User, corporation: EveCorporation) -> bool:
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    if user.is_superuser or user_is_ceo(user, corporation):
        return True
    if any(_owns(user, director) for director in corporation.directors.all()):
        return True
    if user_in_team(user, PEOPLE_TEAM) or user_in_team(user, TECH_TEAM):
        return True
    return False


def can_promote_corporation_trials(
    user: User, corporation: EveCorporation
) -> bool:
    """The CEO, directors and the People team move the corp's trial members
    to active from the Members tab."""
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    if user.is_superuser or user_is_ceo(user, corporation):
        return True
    return user_is_director(user, corporation) or user_in_team(
        user, PEOPLE_TEAM
    )


def _holds_role(user: User, characters) -> bool:
    return characters.filter(owned_by_q(user.id)).exists()


def user_is_recruiter(user: User, corporation: EveCorporation) -> bool:
    return _holds_role(user, corporation.recruiters)


def user_is_director(user: User, corporation: EveCorporation) -> bool:
    return _holds_role(user, corporation.directors)


def can_view_corporation_members(
    user: User, corporation: EveCorporation
) -> bool:
    """Members tab: corp leadership, recruiters, People and Tech teams,
    and site superusers."""
    if can_manage_corporation(user, corporation):
        return True
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    return user.is_superuser or user_is_recruiter(user, corporation)


def can_view_member_characters(
    user: User, corporation: EveCorporation
) -> bool:
    """Which characters belong to whom: CEO, directors, recruiters, superusers.

    Everyone else who can see the roster gets one row per person with a
    character count, never the characters themselves.
    """
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    if user.is_superuser or user_is_ceo(user, corporation):
        return True
    return user_is_director(user, corporation) or user_is_recruiter(
        user, corporation
    )


def can_view_alt_links(user: User, corporation: EveCorporation) -> bool:
    """Which alt belongs to which main: corporation leadership who may see
    member characters, and holders of the alliance-wide member lists."""
    if can_view_member_characters(user, corporation):
        return True
    return can_use_feature(user, "corporations.members.view_all")


def can_view_member_economics(user: User, corporation: EveCorporation) -> bool:
    """Per-pilot ISK and ore (mining and buyback, #3266): the CEO, directors
    and superusers. Recruiters and the People and Tech teams see the Members
    tab without them."""
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    if user.is_superuser or user_is_ceo(user, corporation):
        return True
    return user_is_director(user, corporation)


def can_manage_corporation_projects(
    user: User, corporation: EveCorporation
) -> bool:
    """CEO, directors and superusers put the corporation's projects toward
    campaigns."""
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    if user.is_superuser:
        return True
    return user_is_ceo(user, corporation) or user_is_director(
        user, corporation
    )


def can_view_corporation_projects(
    user: User, corporation: EveCorporation
) -> bool:
    """Projects tab: corp leadership, People and Tech teams, superusers."""
    if can_manage_corporation(user, corporation):
        return True
    return bool(
        user is not None
        and getattr(user, "is_authenticated", False)
        and user.is_superuser
    )


def can_edit_corporation_settings(
    user: User, corporation: EveCorporation
) -> bool:
    """The Settings tab (Reddit post, forum thread, Discord server): the CEO,
    directors and superusers."""
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    if user.is_superuser:
        return True
    return user_is_ceo(user, corporation) or user_is_director(
        user, corporation
    )


def _is_academy(corporation: EveCorporation) -> bool:
    # Imported here: applications imports eveonline at load time.
    from applications.l3arn import (  # pylint: disable=import-outside-toplevel
        is_l3arn_corporation,
    )

    return is_l3arn_corporation(corporation)


def can_view_academy_graduation(
    user: User, corporation: EveCorporation
) -> bool:
    """The Academy's Graduation tab: whoever sees its Members tab (corp
    leadership, recruiters, People and Tech teams, superusers)."""
    return _is_academy(corporation) and can_view_corporation_members(
        user, corporation
    )


def can_review_academy_graduation(
    user: User, corporation: EveCorporation
) -> bool:
    """Recording a graduation decision: the Academy's CEO and directors, the
    People team and superusers (the people who move trials to active)."""
    return _is_academy(corporation) and can_promote_corporation_trials(
        user, corporation
    )


def led_member_corporations(user: User):
    """FL33T and BUILD corporations where the user is CEO or director, by
    the same ownership rule as user_is_ceo and user_is_director."""

    uid = user.id
    return (
        member_corporations()
        .filter(owned_by_q(uid, "ceo__") | owned_by_q(uid, "directors__"))
        .distinct()
    )


def user_is_executor_ceo(user: User) -> bool:
    """CEO of FL33T's or BUILD's executor corporation, as ESI last said.

    Not the People team's alliance-wide rights
    (alliance.helpers.access.is_alliance_executor)."""

    return (
        executor_corporations().filter(owned_by_q(user.id, "ceo__")).exists()
    )
