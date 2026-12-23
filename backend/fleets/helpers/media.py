"""What pilots share from a fleet: YouTube videos and screenshots.

Combat logs are ``combatlog.CombatLog`` rows; this counts them. See
docs/fleets/share-the-fight.md.
"""

from __future__ import annotations

from django.contrib.auth.models import User
from django.db import transaction
from django.utils import timezone

from app.links import fleet_share_url, fleet_url
from eveonline.helpers.characters.identity import (
    primary_characters_for_users,
)
from eveonline.models import EveCharacter
from fleets.helpers import youtube_check
from fleets.helpers.aar import IMAGE_TYPE, JPEG_MAGIC, MAX_IMAGE_BYTES
from fleets.models import (
    EveFleet,
    EveFleetInstance,
    EveFleetInstanceMember,
    EveFleetMedia,
    EveFleetMediaRequest,
)

# What one pilot may share from one fleet.
MAX_VIDEOS = 10
MAX_SCREENSHOTS = 30
# Uploads started, kept or not.
MAX_UPLOADS = 90

Kind = EveFleetMedia.Kind


class MediaError(ValueError):
    """Why it can't be shared; the message is for the pilot."""


def refusal(fleet: EveFleet) -> str:
    """Why nothing can be shared from this fleet, or an empty string."""
    if fleet.status == "cancelled":
        return "This fleet was cancelled."
    if (
        fleet.start_time > timezone.now()
        and not EveFleetInstance.objects.filter(eve_fleet=fleet).exists()
    ):
        return "This fleet hasn't flown yet."
    return ""


def shown(fleet: EveFleet):
    return EveFleetMedia.objects.filter(eve_fleet=fleet, attached=True)


def screenshot_keys():
    """Screenshots the bucket's sweep must keep."""
    return EveFleetMedia.objects.filter(
        kind=Kind.SCREENSHOT, attached=True
    ).values_list("object_key", flat=True)


def _checked_video(link: str) -> tuple[str, str]:
    found = youtube_check.video_id(link)
    if found is None:
        raise MediaError("Paste a link to a YouTube video.")
    try:
        return found, youtube_check.read_title(found)
    except youtube_check.CannotOpen as error:
        raise MediaError("private") from error


def _refuse_repeat(fleet: EveFleet, video_id: str) -> None:
    if fleet.media.filter(video_id=video_id).exists():
        raise MediaError("This video is already on the fleet.")


def check_video(fleet: EveFleet, link: str) -> tuple[str, str]:
    """``(video id, title)`` of a link that can be shared here."""
    found, title = _checked_video(link)
    _refuse_repeat(fleet, found)
    return found, title


def share_video(fleet: EveFleet, user: User, link: str) -> EveFleetMedia:
    found, title = check_video(fleet, link)
    with transaction.atomic():
        # One share at a time on a fleet, so the checks below hold.
        EveFleet.objects.select_for_update().get(pk=fleet.pk)
        _refuse_repeat(fleet, found)
        mine = fleet.media.filter(user=user, kind=Kind.VIDEO)
        if mine.count() >= MAX_VIDEOS:
            raise MediaError(f"You can share {MAX_VIDEOS} videos at most.")
        return EveFleetMedia.objects.create(
            eve_fleet=fleet,
            user=user,
            kind=Kind.VIDEO,
            video_id=found,
            title=title[:200],
            attached=True,
        )


def start_screenshot(
    fleet: EveFleet, user: User, size: int
) -> tuple[EveFleetMedia, str]:
    """A new screenshot and the signed link its file goes to."""
    # pylint: disable-next=import-outside-toplevel
    from publishing import storage

    if not storage.configured():
        raise MediaError("Screenshots aren't set up on the site yet.")
    if not 0 < size <= MAX_IMAGE_BYTES:
        raise MediaError("A screenshot can be 5 MB at most.")
    mine = fleet.media.filter(user=user, kind=Kind.SCREENSHOT)
    if mine.filter(attached=True).count() >= MAX_SCREENSHOTS:
        raise MediaError(
            f"You can share {MAX_SCREENSHOTS} screenshots at most."
        )
    if mine.count() >= MAX_UPLOADS:
        raise MediaError("You've uploaded too many screenshots here.")
    shot = EveFleetMedia.objects.create(
        eve_fleet=fleet,
        user=user,
        kind=Kind.SCREENSHOT,
        object_key=storage.new_key(f"fleets/{fleet.id}", "jpg"),
        size_bytes=size,
    )
    return shot, storage.storage().presign_put(
        shot.object_key, IMAGE_TYPE, size
    )


def _check_uploaded(shots: list[EveFleetMedia]) -> None:
    """The bucket holds what the page said it would send, and it is a JPEG."""
    # pylint: disable-next=import-outside-toplevel
    from publishing import storage

    bucket = storage.storage()
    for shot in shots:
        try:
            whole = bucket.size(shot.object_key) == shot.size_bytes
            head = bucket.read_range(shot.object_key, 0, 2) if whole else b""
        except storage.StorageError as error:
            raise MediaError(
                "The screenshots can't be reached. Try again in a minute."
            ) from error
        if head != JPEG_MAGIC:
            raise MediaError(
                "A screenshot didn't upload. Remove it and retry."
            )


def share_screenshots(fleet: EveFleet, user: User, ids: list[int]) -> int:
    """Show the pilot's uploads on the fleet; how many were shared."""
    mine = fleet.media.filter(user=user, kind=Kind.SCREENSHOT)
    shots = list(mine.filter(pk__in=ids, attached=False))
    if not shots:
        raise MediaError("Add a screenshot first.")
    _check_uploaded(shots)
    with transaction.atomic():
        EveFleet.objects.select_for_update().get(pk=fleet.pk)
        if mine.filter(attached=True).count() + len(shots) > MAX_SCREENSHOTS:
            raise MediaError(
                f"You can share {MAX_SCREENSHOTS} screenshots at most."
            )
        return mine.filter(pk__in=[shot.pk for shot in shots]).update(
            attached=True
        )


def media_team():
    """Whoever approves what goes on the alliance's own channels."""
    # pylint: disable-next=import-outside-toplevel
    from publishing.service import approvers

    return approvers()


def may_remove(user: User, media: EveFleetMedia, manages: bool) -> bool:
    return (
        manages
        or media.user_id == user.pk
        or media_team().filter(pk=user.pk).exists()
    )


def remove(media: EveFleetMedia) -> None:
    """Take it off the fleet. A screenshot's file goes with the sweep of
    the bucket's orphans."""
    media.delete()


def ask_for_change(media: EveFleetMedia, user: User, note: str) -> bool:
    """Tell the pilot who shared the video, the FC and the media team that
    this pilot asks to be muted or removed. False when they already asked."""
    # pylint: disable-next=import-outside-toplevel
    from notifications.service import notify_users

    fleet = media.eve_fleet
    with transaction.atomic():
        request, created = EveFleetMediaRequest.objects.get_or_create(
            media=media, user=user, defaults={"note": note.strip()}
        )
        if not created:
            return False
        name = _pilots([user.pk]).get(user.pk, {}).get("character_name")
        said = f"\nThey say: {request.note}" if request.note else ""
        told = {media.user_id, fleet.created_by_id}
        told.update(media_team().values_list("pk", flat=True))
        people = User.objects.filter(
            pk__in=told - {None, user.pk}, is_active=True
        )
        notify_users(
            people,
            "fleets.media_request",
            {
                "title": "A pilot asks to be muted or removed",
                "message": (
                    f"{name or user.username} is in "
                    f"https://youtu.be/{media.video_id}, shared from "
                    f"{fleet.objective or f'fleet {fleet.id}'}. Mute or cut "
                    "them, or remove the video from the fleet page, and "
                    f"don't post it as it is.{said}"
                ),
                "url": f"{fleet_url(fleet.id, ended=True)}/#media",
            },
            idempotency_key=f"fleet-media-request:{request.pk}",
        )
    return True


def send_log_link(fleet: EveFleet, user: User) -> bool:
    """DM the pilot the link to the combat log form, to open on their PC.
    False when their Discord DMs from us are off."""
    # pylint: disable-next=import-outside-toplevel
    from notifications.service import notify_user

    sent = notify_user(
        user,
        "fleets.log_link",
        {
            "title": "Share your combat log",
            "message": "Open this on the PC you play on.",
            "url": fleet_share_url(fleet.id, "log"),
        },
    )
    return bool(sent)


def _pilots(user_ids, fleet: EveFleet | None = None) -> dict[int, dict]:
    """Who each user is on this fleet: the character and ship they flew, or
    their main when they weren't in it."""
    found: dict[int, dict] = {}
    if fleet is not None:
        owners = dict(
            EveCharacter.objects.filter(user_id__in=user_ids).values_list(
                "character_id", "user_id"
            )
        )
        members = EveFleetInstanceMember.objects.filter(
            eve_fleet_instance__eve_fleet=fleet, character_id__in=owners
        ).order_by("id")
        for member in members:
            found.setdefault(
                owners[member.character_id],
                {
                    "character_id": member.character_id,
                    "character_name": member.character_name,
                    "ship_name": member.ship_name,
                },
            )
    mains = primary_characters_for_users(set(user_ids) - set(found))
    for user_id, main in mains.items():
        found[user_id] = {
            "character_id": main.character_id,
            "character_name": main.character_name,
            "ship_name": "",
        }
    return found


UNKNOWN_PILOT = {
    "character_id": 0,
    "character_name": "Unknown pilot",
    "ship_name": "",
}


def _flew(fleet: EveFleet, user: User) -> bool:
    """Whether the ask is for this pilot: they were in the fleet, or nobody
    was tracked in it, so anyone may have been."""
    members = EveFleetInstanceMember.objects.filter(
        eve_fleet_instance__eve_fleet=fleet
    )
    mine = EveCharacter.objects.filter(user=user).values("character_id")
    return (
        members.filter(character_id__in=mine).exists() or not members.exists()
    )


def response(fleet: EveFleet, user: User, *, manages: bool) -> dict:
    # pylint: disable=import-outside-toplevel
    from combatlog.models import CombatLog
    from publishing import storage

    items = list(shown(fleet))
    pilots = _pilots({item.user_id for item in items}, fleet)
    moderates = (
        manages or not items or media_team().filter(pk=user.pk).exists()
    )
    asked = set(
        EveFleetMediaRequest.objects.filter(
            media__in=items, user=user
        ).values_list("media_id", flat=True)
    )
    bucket = (
        storage.storage()
        if any(item.kind == Kind.SCREENSHOT for item in items)
        else None
    )

    def row(item: EveFleetMedia) -> dict:
        return {
            "id": item.id,
            "video_id": item.video_id,
            "title": item.title,
            "url": (
                bucket.presign_get(item.object_key)
                if bucket and item.object_key
                else ""
            ),
            "pilot": pilots.get(item.user_id, UNKNOWN_PILOT),
            "mine": item.user_id == user.pk,
            "can_remove": moderates or item.user_id == user.pk,
            "asked": item.id in asked,
        }

    videos = [item for item in items if item.kind == Kind.VIDEO]
    screenshots = [item for item in items if item.kind == Kind.SCREENSHOT]
    logs = CombatLog.objects.filter(fleet=fleet)
    return {
        "fleet_id": fleet.id,
        "can_share": not refusal(fleet),
        "asks_me": manages or _flew(fleet, user),
        "shared_video": any(item.user_id == user.pk for item in videos),
        "shared_screenshots": any(
            item.user_id == user.pk for item in screenshots
        ),
        "shared_log": logs.filter(created_by=user).exists(),
        "videos": [row(item) for item in videos],
        "screenshots": [row(item) for item in screenshots],
        # A pilot who sent two logs from one character counts once.
        "combat_logs": logs.values("created_by", "character_name")
        .distinct()
        .count(),
        "pilots": EveFleetInstanceMember.objects.filter(
            eve_fleet_instance__eve_fleet=fleet
        )
        .values("character_id")
        .distinct()
        .count(),
        "can_add_screenshots": storage.configured(),
    }
