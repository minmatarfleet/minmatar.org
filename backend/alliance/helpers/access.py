"""Who can change community status."""

from django.contrib.auth.models import User

from eveonline.helpers.alliances import (
    alliance_corporations,
    member_corporations,
)
from eveonline.helpers.characters import user_primary_character
from eveonline.helpers.characters.identity import owned_by_q
from groups.helpers import PEOPLE_TEAM, user_in_team
from groups.helpers.feature_access import can_use_feature

EXECUTOR_FEATURE = "alliance.health.executor"


def mfa_corporation_qs():
    return alliance_corporations(include_holding_corporation=False)


def ceo_corp_ids(user: User) -> set[int]:
    """MFA corporation_ids where the user is CEO (not director)."""
    if not user or not user.is_authenticated:
        return set()
    return set(
        mfa_corporation_qs()
        .filter(owned_by_q(user.id, "ceo__"))
        .values_list("corporation_id", flat=True)
    )


def officer_corp_ids(user: User) -> set[int]:
    """MFA corporation_ids where the user is CEO or director."""
    if not user or not user.is_authenticated:
        return set()
    director_ids = set(
        mfa_corporation_qs()
        .filter(owned_by_q(user.id, "directors__"))
        .values_list("corporation_id", flat=True)
    )
    return ceo_corp_ids(user) | director_ids


def is_alliance_executor(user: User) -> bool:
    """People Team (and superusers) act alliance-wide.

    Through the feature evaluator, so a member who is on leave or whose
    account is deactivated does not.
    """
    if not user or not user.is_authenticated:
        return False
    return can_use_feature(user, EXECUTOR_FEATURE, allow_legacy=False)


def can_mutate_status(actor: User, target: User) -> bool:
    """Promote (and other People/officer mutations) for a target member."""
    if is_alliance_executor(actor):
        return True
    primary = user_primary_character(target)
    if primary is None or primary.corporation_id is None:
        return False
    return primary.corporation_id in officer_corp_ids(actor)


def trial_promotion_rights(actor: User):
    """Who may end a pilot's trial, for every Promote button and the task
    behind them (#4101): the CEO and directors of the corporation the pilot's
    main character is in, any member corporation, and the People team.
    Returns ``allowed(primary)``, with the actor's rights read once. Nobody
    promotes themselves: callers check ``is_self_promotion``."""
    # The People team by either name: the group the Members tab opens to,
    # or the alliance-wide feature.
    executor = is_alliance_executor(actor) or user_in_team(actor, PEOPLE_TEAM)
    led = set()
    if actor and actor.is_authenticated:
        led = set(
            member_corporations()
            .filter(
                owned_by_q(actor.id, "ceo__")
                | owned_by_q(actor.id, "directors__")
            )
            .values_list("corporation_id", flat=True)
        )

    def allowed(primary) -> bool:
        return executor or (
            primary is not None and primary.corporation_id in led
        )

    return allowed


def can_promote_pilot(actor: User, target: User) -> bool:
    return trial_promotion_rights(actor)(user_primary_character(target))


def can_put_on_leave(actor: User, target: User) -> bool:
    """Put on leave: superuser, or CEO of the target's primary corp."""
    if not actor or not actor.is_authenticated:
        return False
    if actor.is_superuser:
        return True
    primary = user_primary_character(target)
    if primary is None or primary.corporation_id is None:
        return False
    return primary.corporation_id in ceo_corp_ids(actor)


def status_rights(actor: User):
    """``can_put_on_leave`` and ``can_mutate_status`` for many members, with
    the actor's rights read once. Returns ``allowed(primary, ceo_only)``,
    where ``primary`` is the member's main character."""
    executor = is_alliance_executor(actor)
    ceo = ceo_corp_ids(actor)
    officer = officer_corp_ids(actor)

    def allowed(primary, ceo_only: bool) -> bool:
        corporation_id = primary.corporation_id if primary else None
        if ceo_only:
            return actor.is_superuser or corporation_id in ceo
        return executor or corporation_id in officer

    return allowed
