"""After action reports the FC writes on the site.

What a report starts with (times, systems, ships killed and lost), saving
it, its battle report and its screenshots. The #aars thread is
``fleets.helpers.aar_post``. See docs/fleets/after-action-reports.md.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone as dt_timezone

from django.db import transaction
from django.db.models import Min
from django.utils import timezone

from fleets.helpers.fights.timeline import is_live, parse_time
from fleets.helpers.private_visibility import is_hidden_private
from fleets.models import (
    EveFleet,
    EveFleetAar,
    EveFleetAarImage,
    EveFleetFightTimeline,
    EveFleetInstance,
    EveFleetInstanceMember,
)

MAX_IMAGES = 10
# The page scales a screenshot down to a JPEG before it uploads it.
MAX_IMAGE_BYTES = 5 * 1024 * 1024
IMAGE_TYPE = "image/jpeg"
JPEG_MAGIC = b"\xff\xd8\xff"
# Uploads started on one report, kept or not.
MAX_UPLOADS = 40
# A battle report window opens and closes this far around the fight.
WINDOW_PAD = timedelta(minutes=1)
# Late killmails can move an engagement's start by this much and it is still
# the same moment in the report.
SAME_MOMENT = timedelta(minutes=2)
MAX_BATTLE_SYSTEMS = 10
MAX_FIGHT_SYSTEMS = 5
GROUPS_KEPT = 5
# Fights a new report lists: the biggest, in order.
MAX_FIGHT_MOMENTS = 25
# Every retry of a post is over by then.
POSTING_TAKES = timedelta(hours=1)

NUMBERS = ("ships_destroyed", "isk_destroyed", "ships_lost", "isk_lost")


class AarError(ValueError):
    """Why the report can't be saved; the message is for the FC."""


def refusal(fleet: EveFleet) -> str:
    """Why nobody can write this fleet's report yet, or an empty string."""
    if fleet.status == "cancelled":
        return "This fleet was cancelled."
    if fleet.start_time > timezone.now() and not _started_at(fleet):
        return "This fleet hasn't flown yet."
    if is_live(fleet):
        return "Close the fleet first, then write its report."
    return ""


def site_only(fleet: EveFleet) -> str:
    """Who may see a fleet the whole alliance can't: "private", "group" or
    "campaign". Its report stays on the site, out of #aars. Else empty."""
    if is_hidden_private(fleet):
        return "private"
    if fleet.host_group_id and not fleet.open_to_alliance:
        return "group"
    if fleet.campaign_id and fleet.campaign.undisclosed:
        return "campaign"
    return ""


def _started_at(fleet: EveFleet) -> datetime | None:
    return EveFleetInstance.objects.filter(eve_fleet=fleet).aggregate(
        first=Min("start_time")
    )["first"]


def start_time(fleet: EveFleet) -> datetime:
    return (_started_at(fleet) or fleet.start_time).astimezone(dt_timezone.utc)


def _payload(fleet: EveFleet) -> dict:
    timeline = EveFleetFightTimeline.objects.filter(eve_fleet=fleet).first()
    return (timeline.payload if timeline else None) or {}


def engagements(fleet: EveFleet) -> list[dict]:
    """The fleet's rounds; its skirmishes when it had nothing bigger."""
    found = _payload(fleet).get("rounds") or []
    return [row for row in found if row["kind"] == "round"] or found


def default_title(fleet: EveFleet) -> str:
    name = " ".join(fleet.objective.split()) or f"Fleet {fleet.id}"
    return f"{start_time(fleet):%Y-%m-%d} {name}"[:100].rstrip()


def _clock(moment: datetime) -> str:
    return f"{moment.astimezone(dt_timezone.utc):%H:%M}"


def _fight_label(row: dict) -> str:
    place = row["systems"][0]["name"] if row["systems"] else ""
    return ", ".join(
        part
        for part in (
            place,
            f"{row['ships_destroyed']} killed",
            f"{row['ships_lost']} lost",
        )
        if part
    )


def opening_moments(fleet: EveFleet) -> list[dict]:
    """The form-up and each fight, for the FC to say what happened."""
    pilots = (
        EveFleetInstanceMember.objects.filter(
            eve_fleet_instance__eve_fleet=fleet
        )
        .values("character_id")
        .distinct()
        .count()
    )
    formup = fleet.formup_location
    place = (
        (formup.solar_system_name or formup.short_name or "") if formup else ""
    )
    formed = ""
    if pilots:
        formed = f"{pilots} {'pilot' if pilots == 1 else 'pilots'} formed"
    rows = [
        {
            "at": "",
            "time": _clock(start_time(fleet)),
            "label": ", ".join(part for part in (place, formed) if part),
            "text": "",
        }
    ]
    fights = engagements(fleet)
    biggest = sorted(fights, key=lambda row: -row["mails"])[:MAX_FIGHT_MOMENTS]
    for row in (row for row in fights if row in biggest):
        rows.append(
            {
                "at": row["start"],
                "time": _clock(parse_time(row["start"])),
                "label": _fight_label(row),
                "text": "",
            }
        )
    return rows


def current_moments(aar: EveFleetAar) -> list[dict]:
    """The report's moments with today's numbers: killmails keep arriving
    for hours after a fleet ends."""
    if aar.moments is None:
        return opening_moments(aar.eve_fleet)
    fights = [
        (parse_time(row["start"]), row) for row in engagements(aar.eve_fleet)
    ]
    rows = []
    for moment in aar.moments:
        at = parse_time(moment["at"]) if moment.get("at") else None
        match = next(
            (
                row
                for start, row in fights
                if at and abs(start - at) <= SAME_MOMENT
            ),
            None,
        )
        rows.append(
            {**moment, "label": _fight_label(match)} if match else moment
        )
    return rows


def draft(fleet: EveFleet) -> EveFleetAar:
    """The fleet's report, or an unsaved one to start from."""
    aar = EveFleetAar.objects.filter(eve_fleet=fleet).first()
    if aar is None:
        aar = EveFleetAar(eve_fleet=fleet)
    aar.title = aar.title or default_title(fleet)
    return aar


def _lines(values: list[str]) -> list[str]:
    return [text for value in values if (text := value.strip())]


def _parsed(value: str) -> datetime | None:
    try:
        moment = parse_time(value) if value else None
    except ValueError:
        return None
    return moment if moment and timezone.is_aware(moment) else None


def _clean_moments(fleet: EveFleet, moments: list[dict]) -> list[dict]:
    """In the order they happened, across midnight; one with nothing to say
    is dropped. ``label`` only stays on a moment the site filled in."""
    # An hour's grace: pilots note what happened while they formed.
    first = start_time(fleet) - timedelta(hours=1)
    offset = first.hour * 60 + first.minute
    saved = EveFleetAar.objects.filter(eve_fleet=fleet).first()
    known = opening_moments(fleet) + [
        row for row in (saved.moments if saved else None) or [] if row["label"]
    ]

    def filled_in(moment: dict) -> tuple[str, str]:
        """The ``at`` and label of a moment the site filled in."""
        if not moment["auto"]:
            return "", ""
        at = _parsed(moment["at"])
        for row in known:
            start = _parsed(row["at"])
            if (at is None and not moment["at"] and start is None) or (
                at and start and abs(start - at) <= SAME_MOMENT
            ):
                return row["at"], row["label"]
        return "", ""

    def since_start(row: dict) -> int:
        hours, minutes = row["time"].split(":")
        return (int(hours) * 60 + int(minutes) - offset) % (24 * 60)

    rows = []
    for moment in moments:
        at, label = filled_in(moment)
        row = {
            "at": at,
            "time": moment["time"],
            "label": label,
            "text": moment["text"].strip(),
        }
        if row["label"] or row["text"]:
            rows.append(row)
    return sorted(rows, key=since_start)


def _check_new_images(images: list[EveFleetAarImage]) -> None:
    """The bucket holds what the page said it would send, and it is a JPEG."""
    # pylint: disable=import-outside-toplevel
    from publishing import storage

    bucket = storage.storage()
    for image in images:
        try:
            sent = bucket.size(image.object_key)
            head = (
                bucket.read_range(image.object_key, 0, 2)
                if sent == image.size_bytes
                else b""
            )
        except storage.StorageError as error:
            raise AarError(
                "The screenshots can't be reached. Try again in a minute."
            ) from error
        if head != JPEG_MAGIC:
            raise AarError("A screenshot didn't upload. Remove it and retry.")


def _attach_images(aar: EveFleetAar, image_ids: list[int]) -> None:
    wanted = list(dict.fromkeys(image_ids))
    if len(wanted) > MAX_IMAGES:
        raise AarError(f"A report can have {MAX_IMAGES} screenshots at most.")
    found = {image.id: image for image in aar.images.filter(id__in=wanted)}
    kept = [found[pk] for pk in wanted if pk in found]
    new = [image for image in kept if not image.attached]
    if new:
        _check_new_images(new)
    aar.images.exclude(id__in=found).update(attached=False)
    for position, image in enumerate(kept):
        image.attached = True
        image.position = position
        image.save(update_fields=["attached", "position"])


def save(fleet: EveFleet, user, data: dict, *, post: bool) -> EveFleetAar:
    """Save what the FC wrote. ``post`` shows it to everyone who can see the
    fleet and sends it to #aars; a posted report stays posted."""
    # pylint: disable=import-outside-toplevel
    from fleets.helpers.aar_post import queue_sync

    with transaction.atomic():
        aar, _ = EveFleetAar.objects.get_or_create(eve_fleet=fleet)
        aar = EveFleetAar.objects.select_for_update().get(pk=aar.pk)
        if aar.posted_at and not post:
            # A draft save from a page left open would rewrite the thread.
            raise AarError("This report is posted. Reload the page.")
        editor = data["editor"]
        if editor and aar.saved_in not in (editor, data["loaded"]):
            raise AarError(
                "Someone else changed this report. Copy your words, then "
                "reload the page."
            )
        aar.title = " ".join(data["title"].split()) or default_title(fleet)
        aar.prologue = data["prologue"].strip()
        aar.moments = _clean_moments(fleet, data["moments"])
        aar.went_well = _lines(data["went_well"])
        aar.next_time = _lines(data["next_time"])
        aar.closing = data["closing"].strip()
        if not data["battle_report"]:
            aar.battle_report = None
            aar.battle_summary = {}
        if post and not aar.prologue:
            raise AarError("Write the prologue first.")
        _attach_images(aar, data["image_ids"])
        aar.updated_by = user
        aar.saved_in = editor
        if post:
            aar.posted_at = aar.posted_at or timezone.now()
            state = EveFleetAar.DiscordState
            if aar.thread_id is None and site_only(fleet):
                aar.discord_state = state.SITE
            elif aar.discord_state in (state.FAILED, state.SITE):
                aar.discord_state = state.OK
        # Not the thread's fields: a send may be writing them.
        aar.save(
            update_fields=[
                "title",
                "prologue",
                "moments",
                "went_well",
                "next_time",
                "closing",
                "battle_report",
                "battle_summary",
                "updated_by",
                "updated_at",
                "saved_in",
                "posted_at",
                "discord_state",
            ]
        )
        if aar.posted_at:
            queue_sync(aar)
    return aar


def start_image(fleet: EveFleet, size: int) -> tuple[EveFleetAarImage, str]:
    """A new screenshot and the signed link its file goes to."""
    # pylint: disable=import-outside-toplevel
    from publishing import storage

    if not storage.configured():
        raise AarError("Screenshots aren't set up on the site yet.")
    if not 0 < size <= MAX_IMAGE_BYTES:
        raise AarError("A screenshot can be 5 MB at most.")
    aar, _ = EveFleetAar.objects.get_or_create(eve_fleet=fleet)
    if aar.images.count() >= MAX_UPLOADS:
        raise AarError("This report has had too many screenshots.")
    image = EveFleetAarImage.objects.create(
        aar=aar,
        object_key=storage.new_key(f"aars/{fleet.id}", "jpg"),
        size_bytes=size,
    )
    return image, storage.storage().presign_put(
        image.object_key, IMAGE_TYPE, size
    )


def attached_keys():
    """Screenshots the bucket's sweep must keep."""
    return EveFleetAarImage.objects.filter(attached=True).values_list(
        "object_key", flat=True
    )


def _battle_sources(chosen: list[dict]) -> list[dict]:
    """Each fight's window and its busiest systems, inside the caps."""
    per_fight = min(
        MAX_FIGHT_SYSTEMS, max(1, MAX_BATTLE_SYSTEMS // len(chosen))
    )
    fights = []
    for row in chosen:
        systems = sorted(row["systems"], key=lambda item: -item["mails"])
        fights.append(
            {
                "systems": [item["id"] for item in systems[:per_fight]],
                "start": parse_time(row["start"]) - WINDOW_PAD,
                "end": parse_time(row["end"]) + WINDOW_PAD,
            }
        )
    return fights


def _battle_summary(chosen: list[dict]) -> dict:
    groups: dict = {}
    for row in chosen:
        for hostile in row["hostiles"]:
            if not hostile.get("group_id"):
                continue
            entry = groups.setdefault(
                hostile["group_id"],
                {
                    "id": hostile["group_id"],
                    "name": hostile["name"],
                    "kind": hostile.get("kind"),
                    "pilots": 0,
                },
            )
            entry["pilots"] += hostile["pilots"]
    systems = [
        item["name"]
        for row in chosen
        for item in sorted(row["systems"], key=lambda item: -item["mails"])[:1]
    ]
    return {
        "systems": list(dict.fromkeys(systems)),
        "groups": [
            {key: value for key, value in entry.items() if key != "pilots"}
            for entry in sorted(
                groups.values(), key=lambda entry: -entry["pilots"]
            )[:GROUPS_KEPT]
        ],
        **{key: sum(row[key] for row in chosen) for key in NUMBERS},
    }


def _and_list(names: list[str]) -> str:
    if len(names) < 2:
        return "".join(names)
    return f"{', '.join(names[:-1])} and {names[-1]}"


def battle_title(summary: dict) -> str:
    return f"Battle in {_and_list(summary['systems'])}"[:120]


def make_battle_report(
    fleet: EveFleet, user, starts: list[datetime], *, replace: bool = False
) -> dict:
    """A /brs report of the chosen fights. It goes on the fleet's AAR when
    ``replace`` is set, or when that is a draft without one. Raises
    ``CreateError`` when the report can't be started."""
    # pylint: disable=import-outside-toplevel
    from battlereports.models import BattleReportVisibility
    from battlereports.services.create import create_report
    from fleets.helpers.aar_post import queue_sync

    chosen = [
        row
        for row in _payload(fleet).get("rounds") or []
        if parse_time(row["start"]) in set(starts)
    ]
    if not chosen:
        raise AarError("Pick at least one fight.")
    if len(chosen) > MAX_BATTLE_SYSTEMS:
        raise AarError(f"Pick {MAX_BATTLE_SYSTEMS} fights at most.")
    summary = _battle_summary(chosen)
    with transaction.atomic():
        report = create_report(
            user,
            title=battle_title(summary),
            visibility=(
                BattleReportVisibility.MEMBERS
                if site_only(fleet)
                else BattleReportVisibility.PUBLIC
            ),
            fights=_battle_sources(chosen),
        )
        aar, _ = EveFleetAar.objects.get_or_create(eve_fleet=fleet)
        if replace or not (aar.posted_at or live_report(aar)):
            aar.battle_report = report
            aar.battle_summary = summary
            aar.save(
                update_fields=["battle_report", "battle_summary", "updated_at"]
            )
            if aar.posted_at:
                queue_sync(aar)
    return _battle_card(report, summary)


def _battle_card(report, summary: dict) -> dict:
    return {
        "slug": report.slug,
        "title": report.title,
        "systems": summary.get("systems", []),
        "groups": summary.get("groups", []),
    }


def live_report(aar: EveFleetAar):
    """The battle report on the AAR, unless its creator deleted it."""
    report = aar.battle_report
    return report if report and report.deleted is None else None


def pilots_by_name(fleet: EveFleet) -> dict[str, int]:
    """Everyone tracked in the fleet, by name, for @mentions."""
    return dict(
        EveFleetInstanceMember.objects.filter(
            eve_fleet_instance__eve_fleet=fleet
        )
        .exclude(character_name="")
        .values_list("character_name", "character_id")
        .distinct()
    )


def mention_pattern(names) -> re.Pattern | None:
    """Matches "@Name" for these names, the longest first, so "@Ann Lee"
    is never read as "@Ann"."""
    ordered = sorted((name for name in names if name), key=len, reverse=True)
    if not ordered:
        return None
    return re.compile(
        rf"@({'|'.join(re.escape(name) for name in ordered)})(?!\w)"
    )


def written(aar: EveFleetAar) -> str:
    """Everything the FC typed, as one text."""
    return "\n".join(
        [
            aar.prologue,
            *(row["text"] for row in aar.moments or []),
            *aar.went_well,
            *aar.next_time,
            aar.closing,
        ]
    )


def mentioned(aar: EveFleetAar, pilots: dict[str, int]) -> list[str]:
    pattern = mention_pattern(pilots)
    if pattern is None:
        return []
    return list(dict.fromkeys(pattern.findall(written(aar))))


def response(aar: EveFleetAar, *, can_edit: bool, pilots=None) -> dict:
    """The report as the API sends it. ``pilots`` are the names the FC can
    mention; readers don't get them."""
    # pylint: disable=import-outside-toplevel
    from publishing import storage

    fleet = aar.eve_fleet
    images = list(aar.images.filter(attached=True)) if aar.pk else []
    bucket = storage.storage() if images and _has_storage() else None
    report = live_report(aar)
    totals = _payload(fleet).get("totals") or {}
    return {
        "fleet_id": fleet.id,
        "title": aar.title,
        "prologue": aar.prologue,
        "moments": [
            {**row, "auto": bool(row["label"])} for row in current_moments(aar)
        ],
        "went_well": aar.went_well,
        "next_time": aar.next_time,
        "closing": aar.closing,
        "battle_report": (
            _battle_card(report, aar.battle_summary) if report else None
        ),
        "images": [
            {"id": image.id, "url": bucket.presign_get(image.object_key)}
            for image in images
            if bucket
        ],
        "mentions": mentioned(aar, pilots_by_name(fleet)),
        "totals": (
            {key: totals.get(key) or 0 for key in NUMBERS} if totals else None
        ),
        "posted_at": aar.posted_at,
        "updated_at": aar.updated_at,
        "can_edit": can_edit,
        "saved_in": aar.saved_in,
        "site_only": site_only(fleet),
        "discord": discord_status(aar),
        "pilots": pilots or [],
        "can_add_screenshots": can_edit and _has_storage(),
    }


def _has_storage() -> bool:
    # pylint: disable=import-outside-toplevel
    from publishing import storage

    return storage.configured()


def discord_status(aar: EveFleetAar) -> str:
    """ "" (not for #aars), posting, posted, failed, gone or site."""
    if aar.posted_at is None:
        return ""
    if aar.discord_state:
        hidden = aar.discord_state == "site" and site_only(aar.eve_fleet)
        return "" if hidden else aar.discord_state
    if aar.thread_id:
        return "posted"
    if aar.updated_at < timezone.now() - POSTING_TAKES:
        return "failed"
    return "posting"
