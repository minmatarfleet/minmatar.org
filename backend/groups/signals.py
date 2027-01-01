import logging

from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import signals
from django.dispatch import receiver

from discord.outbox import on_commit_enqueue
from groups.helpers import (
    reconcile_community_status_for_affiliation,
    sync_user_community_groups,
)
from groups.helpers.feature_access import clear_feature_cache
from groups.models import (
    PilotFeature,
    UserAffiliation,
    UserCommunityStatus,
    UserCommunityStatusHistory,
)
from tribes.helpers.offboarding import (
    offboard_from_tribes,
)

logger = logging.getLogger(__name__)

# Transient cache for previous status between pre_save and post_save (avoids protected attr).
_previous_status_cache = {}


def _user_being_deleted(origin, user_id: int) -> bool:
    """True when this row is removed because the user is being deleted."""
    if isinstance(origin, User):
        return origin.pk == user_id
    return getattr(origin, "model", None) is User


def _offboard_tribe_memberships_after_commit(user_id: int) -> None:
    """Offboard once the affiliation write has committed.

    Sync deletes the previous affiliation before inserting the new one.
    Offboarding in that gap sees no affiliation and clears every open
    application, including groups the new affiliation still allows.
    """

    def _run():
        user = User.objects.filter(pk=user_id).first()
        if user is None:
            return
        offboard_from_tribes(user)

    transaction.on_commit(_run)


@receiver(
    signals.post_delete,
    sender=UserAffiliation,
    dispatch_uid="user_affiliation_post_delete",
)
def user_affiliation_post_delete(sender, instance, origin=None, **kwargs):
    # Cascade from User.delete() still fires this signal. Inactivating tribe
    # memberships here writes a new history row after the collector already
    # removed the old ones, and MySQL then rejects the membership delete.
    if _user_being_deleted(origin, instance.user_id):
        return
    # Run after delete so sync_user_community_groups sees no affiliation row.
    logger.info("User affiliation deleted, syncing user community groups")
    reconcile_community_status_for_affiliation(instance.user)
    sync_user_community_groups(instance.user)
    _offboard_tribe_memberships_after_commit(instance.user_id)


@receiver(
    signals.post_save,
    sender=UserAffiliation,
    dispatch_uid="user_affiliation_post_save",
)
def user_affiliation_post_save(sender, instance, created, **kwargs):
    if instance.affiliation.requires_trial:
        UserCommunityStatus.objects.get_or_create(
            user=instance.user,
            defaults={"status": UserCommunityStatus.STATUS_TRIAL},
        )
    logger.info("User affiliation saved, syncing user community groups")
    instance.user.refresh_from_db()
    reconcile_community_status_for_affiliation(instance.user)
    sync_user_community_groups(instance.user)
    _offboard_tribe_memberships_after_commit(instance.user_id)


@receiver(
    signals.pre_save,
    sender=UserCommunityStatus,
    dispatch_uid="user_community_status_pre_save",
)
def user_community_status_pre_save(sender, instance, **kwargs):
    key = id(instance)
    if instance.pk:
        try:
            old = UserCommunityStatus.objects.get(pk=instance.pk)
            _previous_status_cache[key] = old.status
        except UserCommunityStatus.DoesNotExist:
            _previous_status_cache[key] = None
    else:
        _previous_status_cache[key] = None


@receiver(
    signals.post_save,
    sender=UserCommunityStatus,
    dispatch_uid="user_community_status_post_save",
)
def user_community_status_post_save(sender, instance, created, **kwargs):
    previous = _previous_status_cache.pop(id(instance), None)
    if created or previous != instance.status:
        UserCommunityStatusHistory.objects.create(
            user=instance.user,
            from_status=previous,
            to_status=instance.status,
            reason="",
            changed_by=None,
        )
    logger.info("User community status saved, syncing user community groups")
    sync_user_community_groups(instance.user)
    if (
        previous == UserCommunityStatus.STATUS_ON_LEAVE
        and instance.status not in UserCommunityStatus.AWAY_STATUSES
    ):
        _queue_restore_after_leave(instance.user_id)


def _queue_restore_after_leave(user_id: int) -> None:
    """Queued: giving tribe roles back calls Discord for each of them."""
    # pylint: disable-next=import-outside-toplevel
    from tribes.tasks import restore_tribe_memberships_after_leave

    on_commit_enqueue(
        restore_tribe_memberships_after_leave,
        (user_id,),
        f"tribe memberships after leave for user {user_id}",
    )


@receiver(
    signals.post_save,
    sender=PilotFeature,
    dispatch_uid="pilot_feature_post_save",
)
def pilot_feature_post_save(sender, instance, **kwargs):
    clear_feature_cache()


@receiver(
    signals.m2m_changed,
    sender=PilotFeature.affiliations.through,
    dispatch_uid="pilot_feature_affiliations_changed",
)
@receiver(
    signals.m2m_changed,
    sender=PilotFeature.tribe_groups.through,
    dispatch_uid="pilot_feature_tribe_groups_changed",
)
@receiver(
    signals.m2m_changed,
    sender=PilotFeature.auth_groups.through,
    dispatch_uid="pilot_feature_auth_groups_changed",
)
def pilot_feature_wiring_changed(sender, instance, **kwargs):
    clear_feature_cache()
