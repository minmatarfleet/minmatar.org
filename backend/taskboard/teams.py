"""Who belongs to which team, for shared tasks and the Team tab.

A team is a corporation, a tribe group, or a manage screen ("staff").
Membership is decided by the checks the rest of the site already uses:
corporation leaders and recruiters, tribe and group chiefs (with the
interim executor), and the gates of each manage screen.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cached_property
from typing import Optional

from django.contrib.auth.models import User
from django.db.models import Q

from eveonline.helpers.corporations.applications import can_review_applications
from eveonline.helpers.corporations.permissions import (
    can_manage_corporation,
    user_is_tracked_ceo,
)
from eveonline.helpers.alliances import member_corporations
from eveonline.models import EveCharacter, EveCorporation
from manage_hub.screens import reachable_screens
from tribes.helpers.permissions import user_can_manage_group
from tribes.models import Tribe, TribeGroup, TribeGroupMembership
from users.endpoints.get_me_gates import led_corporations
from taskboard.models import TeamKind

# The role of a group's task that only the people who answer its assistant
# requests may take (manage_hub/assistant_requests.py).
REQUEST_APPROVERS = "request_approvers"


@dataclass(frozen=True)
class TeamRef:
    kind: str
    id: Optional[int]
    label: str
    # Group ids for a tribe: its members' tasks roll up to it.
    group_ids: tuple[int, ...] = field(default_factory=tuple)


class Membership:
    """One user's teams, worked out once per request."""

    def __init__(self, user):
        self.user = user

    @cached_property
    def staff_screens(self) -> set[str]:

        return {
            screen.key
            for screen in reachable_screens(self.user)
            if screen.team
        }

    @cached_property
    def led_corporation_ids(self) -> set[int]:

        return {row.corporation_id for row in led_corporations(self.user.id)}

    def can_act(self, kind: str, team_id: Optional[int], role: str) -> bool:
        """May this user see and take a task shared by this team?"""
        user = self.user
        if not getattr(user, "is_authenticated", False):
            return False
        if kind == TeamKind.STAFF:
            return role in self.staff_screens
        if kind == TeamKind.CORPORATION:
            return self._corporation(team_id, role)
        if kind == TeamKind.TRIBE_GROUP:
            if role == REQUEST_APPROVERS:
                return self._approves_for(team_id)
            return self._group(team_id)
        return False

    def _corporation(self, corporation_id: Optional[int], role: str) -> bool:
        if role == "ceo":
            # Only the CEO, superuser or not, tracked corporations outside
            # the alliance included (#3198).
            corporation = (
                EveCorporation.objects.select_related("ceo__token")
                .filter(corporation_id=corporation_id)
                .first()
            )
            return corporation is not None and user_is_tracked_ceo(
                self.user, corporation
            )
        if self.user.is_superuser:
            # Admins pass every check below; their tasks are the
            # corporations they lead, like anyone else's.
            return corporation_id in self.led_corporation_ids

        corporation = EveCorporation.objects.filter(
            corporation_id=corporation_id
        ).first()
        if corporation is None:
            return False
        if role == "recruiters":
            return can_review_applications(self.user, corporation)
        return can_manage_corporation(self.user, corporation)

    def _approves_for(self, group_id: Optional[int]) -> bool:
        """Only who can answer an assistant's request: the seated chiefs."""
        # pylint: disable=import-outside-toplevel
        from manage_hub.assistant_requests import approvers, group_chiefs

        group = TribeGroup.objects.filter(pk=group_id).first()
        return bool(group) and self.user.pk in {
            person.pk for person in approvers(group_chiefs(group.pk))
        }

    def _group(self, group_id: Optional[int]) -> bool:

        group = (
            TribeGroup.objects.select_related("tribe")
            .filter(pk=group_id)
            .first()
        )
        return bool(group) and user_can_manage_group(self.user, group)

    @cached_property
    def corporations(self) -> list[TeamRef]:
        """Corporations this user is CEO or a director of.

        Superusers too: an admin's Team tab lists the corporations they
        lead, not every corporation in the alliance.
        """
        rows = led_corporations(self.user.id)
        names = dict(
            EveCorporation.objects.filter(
                corporation_id__in=[row.corporation_id for row in rows]
            ).values_list("corporation_id", "name")
        )
        return sorted(
            (
                TeamRef(
                    TeamKind.CORPORATION,
                    row.corporation_id,
                    names.get(row.corporation_id, row.name),
                )
                for row in rows
            ),
            key=lambda team: team.label.lower(),
        )

    @cached_property
    def tribes(self) -> list[TeamRef]:
        """Tribes (with their groups) whose Team view this user sees.

        A group chief sees their group as a one-group tribe.
        """

        teams = []
        groups = list(
            TribeGroup.objects.select_related("tribe")
            .prefetch_related("chief_seats")
            .order_by("tribe__name", "name")
        )
        by_tribe: dict[int, list] = {}
        for group in groups:
            by_tribe.setdefault(group.tribe_id, []).append(group)
        for tribe in Tribe.objects.order_by("name"):
            tribe_groups = by_tribe.get(tribe.pk, [])
            managed = [
                group
                for group in tribe_groups
                if user_can_manage_group(self.user, group)
            ]
            if not managed:
                continue
            # A one-group tribe is listed as its group (kind "tribe_group"),
            # so it must carry the group's id, not the tribe's: the two only
            # matched while test databases numbered them alike.
            whole = len(managed) == len(tribe_groups) and len(managed) > 1
            teams.append(
                TeamRef(
                    "tribe",
                    tribe.pk if whole else managed[0].pk,
                    tribe.name if whole else managed[0].name,
                    tuple(group.pk for group in managed),
                )
            )
        return teams

    def assignable_users(self):
        """The users this leader may give a task to (#3458).

        Admins: anyone. Everyone else: themselves, the pilots with a
        character in a corporation they lead, the active members of the
        tribe groups they manage, and, for manage-screen staff, the pilots
        of the member alliances.
        """
        users = User.objects.all()
        if self.user.is_superuser:
            return users
        corporation_ids = set(self.led_corporation_ids)
        if self.staff_screens:
            corporation_ids |= set(
                member_corporations().values_list("corporation_id", flat=True)
            )
        group_ids = {
            group_id for team in self.tribes for group_id in team.group_ids
        }
        scope = Q(pk=self.user.pk)
        if corporation_ids:
            scope |= Q(
                pk__in=EveCharacter.objects.filter(
                    corporation_id__in=corporation_ids, user__isnull=False
                ).values("user_id")
            )
        if group_ids:
            scope |= Q(
                pk__in=TribeGroupMembership.objects.filter(
                    tribe_group_id__in=group_ids,
                    status=TribeGroupMembership.STATUS_ACTIVE,
                ).values("user_id")
            )
        return users.filter(scope)

    def can_assign_to(self, assignee) -> bool:
        return self.assignable_users().filter(pk=assignee.pk).exists()

    @property
    def leads_anything(self) -> bool:
        return bool(
            self.user.is_superuser
            or self.staff_screens
            or self.led_corporation_ids
            or self.tribes
        )


def can_assign(user) -> bool:
    """Leaders write tasks; everyone else only receives them."""
    if not getattr(user, "is_authenticated", False):
        return False
    return Membership(user).leads_anything
