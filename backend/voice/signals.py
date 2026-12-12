"""Republish voice records when the data behind them changes.

Everything here is cheap when nobody uses voice: work is only queued for
pilots with a ``VoiceIdentity`` or fleets holding a branch.
"""

from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver

from campaigns.models import (
    Campaign,
    CampaignParty,
    CampaignStatus,
    PartySide,
)
from discord.outbox import on_commit_enqueue
from eveonline.models import EveCharacter, EvePlayer
from fleets.models import (
    EveFleetInvite,
    EveFleetRoleVolunteer,
    EveFleetShipVolunteer,
)
from groups.models import UserAffiliation, UserCommunityStatus
from tribes.models import TribeGroupMembership
from voice.models import (
    VoiceBan,
    VoiceChannelLease,
    VoiceExemption,
    VoiceIdentity,
)
from voice.tasks import (
    publish_all_identities,
    publish_character_task,
    publish_user_characters,
    sync_fleet_task,
)


def _user_has_identity(user_id) -> bool:
    if not user_id:
        return False
    return VoiceIdentity.objects.filter(
        character_id__in=EveCharacter.objects.filter(user_id=user_id).values(
            "character_id"
        )
    ).exists()


def _republish_user(user_id):
    if _user_has_identity(user_id):

        on_commit_enqueue(
            publish_user_characters,
            (user_id,),
            context=f"voice user {user_id}",
        )


# EvePlayer: a new main is the only character that may connect.
@receiver([post_save, post_delete], sender=EvePlayer)
@receiver([post_save, post_delete], sender=TribeGroupMembership)
@receiver([post_save, post_delete], sender=UserAffiliation)
@receiver([post_save, post_delete], sender=UserCommunityStatus)
def user_access_changed(
    sender, instance, **kwargs
):  # pylint: disable=unused-argument
    _republish_user(instance.user_id)


@receiver([post_save, post_delete], sender=EveFleetRoleVolunteer)
@receiver([post_save, post_delete], sender=EveFleetShipVolunteer)
@receiver([post_save, post_delete], sender=EveFleetInvite)
def fleet_signup_changed(
    sender, instance, **kwargs
):  # pylint: disable=unused-argument
    fleet_id = instance.eve_fleet_id
    if VoiceChannelLease.active().filter(fleet_id=fleet_id).exists():

        on_commit_enqueue(
            sync_fleet_task, (fleet_id,), context=f"voice fleet {fleet_id}"
        )


def _republish_allies(campaign_id):
    if VoiceIdentity.objects.exists():
        on_commit_enqueue(
            publish_all_identities,
            (),
            context=f"voice campaign {campaign_id} allies",
        )


# Allies of an active campaign get community voice and its fleets' branches.
@receiver([post_save, post_delete], sender=CampaignParty)
def campaign_party_changed(
    sender, instance, **kwargs
):  # pylint: disable=unused-argument
    campaign_id = instance.campaign_id
    if (
        Campaign.objects.filter(
            id=campaign_id, status=CampaignStatus.ACTIVE
        ).exists()
        or VoiceChannelLease.active()
        .filter(fleet__campaign_id=campaign_id)
        .exists()
    ):
        _republish_allies(campaign_id)


@receiver(pre_save, sender=Campaign, dispatch_uid="voice_campaign_status")
def campaign_status_before(
    sender, instance, **kwargs
):  # pylint: disable=unused-argument
    instance._voice_was_active = (  # pylint: disable=protected-access
        instance.pk is not None
        and Campaign.objects.filter(
            pk=instance.pk, status=CampaignStatus.ACTIVE
        ).exists()
    )


@receiver(post_save, sender=Campaign, dispatch_uid="voice_campaign_status")
def campaign_status_changed(
    sender, instance, **kwargs
):  # pylint: disable=unused-argument
    was_active = getattr(instance, "_voice_was_active", False)
    if was_active == (instance.status == CampaignStatus.ACTIVE):
        return
    if CampaignParty.objects.filter(
        campaign_id=instance.id, side=PartySide.ALLY
    ).exists():
        _republish_allies(instance.id)


@receiver([post_save, post_delete], sender=VoiceBan)
def ban_changed(sender, instance, **kwargs):  # pylint: disable=unused-argument
    if VoiceIdentity.objects.filter(
        character_id=instance.character_id
    ).exists():

        on_commit_enqueue(
            publish_character_task,
            (instance.character_id,),
            context=f"voice ban {instance.character_id}",
        )


@receiver([post_save, post_delete], sender=VoiceExemption)
def exemption_changed(
    sender, instance, **kwargs
):  # pylint: disable=unused-argument
    if VoiceIdentity.objects.filter(
        character_id=instance.character_id
    ).exists():
        on_commit_enqueue(
            publish_character_task,
            (instance.character_id,),
            context=f"voice exemption {instance.character_id}",
        )
