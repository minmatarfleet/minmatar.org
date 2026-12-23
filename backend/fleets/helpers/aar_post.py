"""The #aars thread of an after action report, kept the same as the report.

The bot starts one forum thread per report ("YYYY-MM-DD Title") and edits
its own messages when the report is saved again. A report longer than one
Discord message continues in the thread. The stored-message pattern of
``intel.tasks.sync_intel_task_post``: one sender at a time, claimed under
the row lock, Discord called outside it.
"""

from __future__ import annotations

import logging
from datetime import timedelta

import requests
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from ratelimit import RateLimitException
from urllib3.exceptions import NewConnectionError

from app.links import fleet_url, site_url
from discord.client import DiscordClient
from discord.models import DiscordUser
from discord.outbox import on_commit_enqueue
from eveonline.models import EveCharacter
from feed.rollups.fleet_kills import format_isk
from fleets.helpers import aar as reports
from fleets.helpers.close_mail import aars_channel_id
from fleets.models import EveFleet, EveFleetAar

logger = logging.getLogger(__name__)

# Discord's limit on a message's text, and on the users one may ping.
MESSAGE_LENGTH = 2000
MAX_PINGS = 100
# Screenshots one message carries, together; the rest are on the site.
MAX_UPLOAD_BYTES = 20 * 1024 * 1024
EMBED_COLOR = 0xB7321E
# A sender silent for this long has died.
SEND_CLAIM = timedelta(minutes=5)

State = EveFleetAar.DiscordState


def queue_sync(aar: EveFleetAar) -> None:
    # pylint: disable=import-outside-toplevel
    from fleets.tasks import sync_fleet_aar_post

    on_commit_enqueue(sync_fleet_aar_post, (aar.pk,), "fleet AAR")


def split_text(text: str, limit: int = MESSAGE_LENGTH) -> list[str]:
    """The text in pieces of at most ``limit``: between paragraphs when it
    can, else lines, else words."""
    pieces = []
    rest = text.strip()
    while len(rest) > limit:
        for mark in ("\n\n", "\n", " "):
            cut = rest.rfind(mark, 0, limit + 1)
            # A cut near the start would leave an almost empty message.
            if cut > limit // 4:
                break
        else:
            cut = limit
        pieces.append(rest[:cut].rstrip())
        rest = rest[cut:].lstrip()
    return pieces + [rest]


def _bullets(rows: list[str]) -> str:
    return "\n".join(f"- {' '.join(row.split())}" for row in rows)


def report_text(aar: EveFleetAar, fc: str) -> str:
    """The report in Discord's Markdown, in the usual #aars format. A moment
    the FC didn't describe says what the site knows about it."""
    moments = [
        f"**{row['time']}** {' '.join((row['text'] or row['label']).split())}"
        for row in reports.current_moments(aar)
    ]
    learnings = "\n".join(
        f"**{title}**\n{_bullets(rows)}"
        for title, rows in (
            ("Went well", aar.went_well),
            ("Next time", aar.next_time),
        )
        if rows
    )
    sections = [
        ("Prologue", aar.prologue),
        ("Battle report", "\n".join(f"- {row}" for row in moments)),
        ("Learnings", learnings),
        ("Closing", aar.closing),
    ]
    return "\n\n".join(
        [f"FC: {fc}"]
        + [f"### {title}\n{text}" for title, text in sections if text]
    )


def _discord_ids(names: list[str], pilots: dict[str, int]) -> dict[str, int]:
    users = dict(
        EveCharacter.objects.filter(
            character_id__in=[pilots[name] for name in names],
            user__discord_user__isnull=False,
        ).values_list("character_id", "user__discord_user__id")
    )
    return {
        name: users[pilots[name]] for name in names if pilots[name] in users
    }


def _fc(fleet: EveFleet) -> tuple[str, int | None]:
    # pylint: disable-next=import-outside-toplevel
    from eveonline.helpers.characters import user_primary_character

    user = fleet.created_by
    if user is None:
        return "—", None
    discord_id = (
        DiscordUser.objects.filter(user=user)
        .values_list("id", flat=True)
        .first()
    )
    if discord_id:
        return f"<@{discord_id}>", discord_id
    character = user_primary_character(user)
    return character.character_name if character else user.username, None


def _battle_embed(aar: EveFleetAar) -> list[dict]:
    report, summary = reports.live_report(aar), aar.battle_summary
    if not report or not summary:
        return []
    return [
        {
            "title": report.title or reports.battle_title(summary),
            "url": site_url(f"/brs/{report.slug}"),
            "color": EMBED_COLOR,
            "description": (
                f"Destroyed {format_isk(summary['isk_destroyed'])} ISK, "
                f"{summary['ships_destroyed']} ships\n"
                f"Lost {format_isk(summary['isk_lost'])} ISK, "
                f"{summary['ships_lost']} ships"
            ),
        }
    ]


def render(aar: EveFleetAar) -> dict:
    """The thread as it should be: its title, its messages, and the
    screenshots on the last one."""
    fleet = aar.eve_fleet
    fc, fc_id = _fc(fleet)
    pilots = reports.pilots_by_name(fleet)
    ids = _discord_ids(reports.mentioned(aar, pilots), pilots)
    text = report_text(aar, fc)
    # Every pilot's name, so "@Ann Lee" without a Discord account isn't "@Ann".
    pattern = reports.mention_pattern(pilots)
    if pattern:
        text = pattern.sub(
            lambda match: (
                f"<@{ids[match[1]]}>" if match[1] in ids else match[0]
            ),
            text,
        )
    pings = list(dict.fromkeys(([fc_id] if fc_id else []) + [*ids.values()]))
    messages: list[dict] = [
        {
            "content": piece,
            "embeds": [],
            "components": [],
            # Only the people the report names, whatever it says.
            "allowed_mentions": {
                "parse": [],
                "users": [str(pk) for pk in pings[:MAX_PINGS]],
            },
        }
        for piece in split_text(text)
    ]
    messages[-1]["embeds"] = _battle_embed(aar)
    messages[-1]["components"] = [
        {
            "type": 1,
            "components": [
                {
                    "type": 2,
                    "style": 5,
                    "label": "Fleet page",
                    "url": fleet_url(fleet.id, ended=True),
                }
            ],
        }
    ]
    return {
        "title": aar.title,
        "messages": messages,
        "images": _images_that_fit(aar),
    }


def _images_that_fit(aar: EveFleetAar) -> list[str]:
    keys, room = [], MAX_UPLOAD_BYTES
    for image in aar.images.filter(attached=True):
        room -= image.size_bytes
        if room < 0:
            break
        keys.append(image.object_key)
    return keys


def nothing_was_posted(error: Exception) -> bool:
    """Whether a failed create surely left no message, so it may be retried.
    A timeout or most 5xx may come after Discord made it."""
    if isinstance(error, (RateLimitException, requests.ConnectTimeout)):
        return True
    response = getattr(error, "response", None)
    if response is not None:
        return response.status_code in (429, 503)
    if isinstance(error, requests.ConnectionError) and error.args:
        reason = getattr(error.args[0], "reason", None)
        return isinstance(reason, NewConnectionError)
    return False


class TryLater(Exception):
    """Discord or the bucket is down and nothing was left half done."""


def _locked(aar_id: int, claim) -> EveFleetAar | None:
    """The report, or None when there is nothing for this run to do."""
    aar = (
        EveFleetAar.objects.select_for_update(of=("self",))
        .select_related("eve_fleet", "battle_report")
        .filter(pk=aar_id, posted_at__isnull=False)
        .first()
    )
    if aar is None or aar.discord_state != State.OK:
        return None
    # A fleet that was never the alliance's to see stays out of #aars; one
    # already there is still kept right.
    if aar.thread_id is None and reports.site_only(aar.eve_fleet):
        return None
    if aar.sending_at not in (None, claim):
        if aar.sending_at > timezone.now() - SEND_CLAIM:
            return None
        if aar.thread_id is None:
            # A sender died starting the thread, which may exist.
            EveFleetAar.objects.filter(pk=aar_id).update(
                discord_state=State.FAILED, sending_at=None
            )
            return None
    return aar


def sync(aar_id: int) -> None:
    """Start the thread, or edit it to match the report.

    The sender reads the report again before it lets go, so a save made
    during a send isn't lost. Raises ``TryLater`` when trying again is safe.
    """
    claim, sent = None, None
    try:
        while True:  # ends once a read finds nothing new to send
            with transaction.atomic():
                aar = _locked(aar_id, claim)
                current = render(aar) if aar else None
                if current is None or current == sent:
                    # Let go under the row's lock: a save after this one
                    # finds nobody sending, and sends itself.
                    EveFleetAar.objects.filter(
                        pk=aar_id, sending_at=claim
                    ).update(sending_at=None)
                    return
                claim = timezone.now()
                EveFleetAar.objects.filter(pk=aar_id).update(sending_at=claim)
            if not _send(aar, current):
                return
            sent = current
    finally:
        EveFleetAar.objects.filter(pk=aar_id, sending_at=claim).update(
            sending_at=None
        )


def _files(keys: list[str]) -> list[tuple[str, bytes, str]]:
    # pylint: disable-next=import-outside-toplevel
    from publishing import storage

    if not keys:
        return []
    bucket = storage.storage()
    try:
        return [
            (
                f"screenshot-{index}.jpg",
                bucket.read(key, reports.MAX_IMAGE_BYTES),
                reports.IMAGE_TYPE,
            )
            for index, key in enumerate(keys, start=1)
        ]
    except storage.StorageError as error:
        raise TryLater(str(error)) from error


def _forum_tags(client: DiscordClient, channel_id: int) -> list[str]:
    """The forum's first tag when it refuses posts without one."""
    channel = client.get_channel(channel_id).json()
    require_tag = 1 << 4
    tags = channel.get("available_tags") or []
    if not int(channel.get("flags") or 0) & require_tag or not tags:
        return []
    return [str(tags[0]["id"])]


def _send(aar: EveFleetAar, current: dict) -> bool:
    """Make the thread match; False when this run should stop."""
    row = EveFleetAar.objects.filter(pk=aar.pk)
    files = _files(current["images"])
    messages = current["messages"]
    ids = [int(pk) for pk in aar.message_ids]
    creating = False
    try:
        client = DiscordClient()
        if aar.thread_id is None:
            channel_id = aars_channel_id()
            tags = _forum_tags(client, channel_id)
            creating = True
            thread = client.create_forum_post(
                channel_id,
                current["title"],
                messages[0],
                files if len(messages) == 1 else (),
                applied_tags=tags,
            ).json()
            aar.thread_id = int(thread["id"])
            ids = [aar.thread_id]
            row.update(thread_id=aar.thread_id, message_ids=ids)
            creating = False
            EveFleet.objects.filter(pk=aar.eve_fleet_id).update(
                aar_link=(
                    f"https://discord.com/channels/{settings.DISCORD_GUILD_ID}"
                    f"/{aar.thread_id}"
                )
            )
            start = 1
        else:
            thread = client.get_channel(aar.thread_id).json()
            # Renames are limited to two in ten minutes: only when needed.
            name = current["title"]
            client.reopen_thread(
                aar.thread_id, "" if thread.get("name") == name else name
            )
            start = 0
        for index in range(start, len(messages)):
            attached = files if index == len(messages) - 1 else ()
            if index < len(ids):
                try:
                    client.replace_message(
                        aar.thread_id, ids[index], messages[index], attached
                    )
                    continue
                except requests.HTTPError as error:
                    if index == 0 or _status(error) != 404:
                        raise
                # Someone deleted this one: the rest is sent again, in order.
                _delete_after(client, aar, ids, index)
            creating = True
            made = client.create_message_with_files(
                aar.thread_id, messages[index], attached
            ).json()
            ids.append(int(made["id"]))
            row.update(message_ids=ids)
            creating = False
        _delete_after(client, aar, ids, len(messages))
    except Exception as error:  # pylint: disable=broad-exception-caught
        # expected: _failed logs and records it, or raises TryLater.
        return _failed(aar, error, creating=creating)
    return True


def _status(error: Exception) -> int | None:
    return getattr(getattr(error, "response", None), "status_code", None)


def _delete_after(client, aar: EveFleetAar, ids: list[int], keep: int):
    """Delete the thread's messages past ``keep``, the last first. Each is
    forgotten as it goes, so a retry doesn't look for it."""
    while len(ids) > keep:
        try:
            client.delete_message(aar.thread_id, ids[-1])
        except requests.HTTPError as error:
            if _status(error) != 404:
                raise
        ids.pop()
        EveFleetAar.objects.filter(pk=aar.pk).update(message_ids=ids)


def _failed(aar: EveFleetAar, error: Exception, *, creating: bool) -> bool:
    row = EveFleetAar.objects.filter(pk=aar.pk)
    status = _status(error)
    if aar.thread_id is not None and status == 404 and not creating:
        row.update(discord_state=State.GONE, sending_at=None)
        EveFleet.objects.filter(
            pk=aar.eve_fleet_id, aar_link__endswith=f"/{aar.thread_id}"
        ).update(aar_link=None)
        return False
    refused = status is not None and 400 <= status < 500 and status != 429
    if refused or (creating and not nothing_was_posted(error)):
        logger.exception("Could not send AAR %s to Discord", aar.pk)
        row.update(discord_state=State.FAILED, sending_at=None)
        return False
    raise TryLater(str(error)) from error


def give_up(aar_id: int) -> None:
    """Every retry failed: the page tells the FC, and a save tries again."""
    logger.error("Gave up sending AAR %s to Discord", aar_id)
    EveFleetAar.objects.filter(pk=aar_id, discord_state=State.OK).update(
        discord_state=State.FAILED
    )
