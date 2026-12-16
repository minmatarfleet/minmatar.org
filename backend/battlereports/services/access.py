"""Who may open, create and change battle reports.

- Anyone opens a report shared with anyone who has the link.
- Alliance and Associate pilots open members-only reports.
- Pilots with ``fleets.view`` (the website's gate for the New report
  button) create reports.
- The creator, and staff with ``battlereports.manage``, change, rebuild
  and delete a report.
"""

from __future__ import annotations

from django.contrib.auth.models import AnonymousUser

from battlereports.models import BattleReport, BattleReportVisibility
from groups.helpers.feature_access import can_use_feature, user_affiliation

CREATE_FEATURE = "fleets.view"
MANAGE_FEATURE = "battlereports.manage"

MEMBER_AFFILIATIONS = frozenset({"Alliance", "Associate"})


def signed_in(user) -> bool:
    return (
        user is not None
        and not isinstance(user, AnonymousUser)
        and getattr(user, "is_authenticated", False)
    )


def is_member(user) -> bool:
    if not signed_in(user):
        return False
    affiliation = user_affiliation(user)
    return bool(affiliation and affiliation.name in MEMBER_AFFILIATIONS)


def may_view(user, report: BattleReport) -> bool:
    if report.visibility == BattleReportVisibility.PUBLIC:
        return True
    return is_member(user) or may_manage(user, report)


def may_create(user) -> bool:
    return signed_in(user) and can_use_feature(user, CREATE_FEATURE)


def may_manage(user, report: BattleReport) -> bool:
    if not signed_in(user):
        return False
    return report.created_by_id == user.id or can_use_feature(
        user, MANAGE_FEATURE
    )
