"""Give or take a rank's auth group (so its Discord role) pilot by pilot."""

import logging

from django.contrib.auth.models import Group, User
from django.db import transaction

from tribes.models import TribeGroupMembership

logger = logging.getLogger(__name__)


def sync_rank_role_for_users(group_id: int, user_ids: list[int]) -> None:
    """Match each user's ``group_id`` to the ranks they hold now, so running
    late or twice does no harm. A user Discord refuses is logged and
    skipped."""
    group = Group.objects.filter(pk=group_id).first()
    if group is None:
        return
    holders = set(
        TribeGroupMembership.objects.filter(
            user_id__in=user_ids,
            status=TribeGroupMembership.STATUS_ACTIVE,
            rank__group_id=group_id,
        ).values_list("user_id", flat=True)
    )
    for user in User.objects.filter(pk__in=user_ids):
        wanted = user.pk in holders
        try:
            with transaction.atomic():
                if wanted == user.groups.filter(pk=group_id).exists():
                    continue
                if wanted:
                    user.groups.add(group)
                else:
                    user.groups.remove(group)
        except Exception:  # pylint: disable=broad-exception-caught
            logger.warning(
                "Could not %s rank role %s for user %s",
                "give" if wanted else "take",
                group.name,
                user.pk,
                exc_info=True,
            )
