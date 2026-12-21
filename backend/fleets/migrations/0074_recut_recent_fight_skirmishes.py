"""Re-cut the five latest fleets' fight timelines without pod-only skirmishes.

A segment now needs two real ships (not pods, shuttles or corvettes) to show
as a skirmish. Timelines store which hulls are minor in ``names`` from their
next rebuild on, but settled fleets are never rebuilt, so the latest ones are
re-cut here. The cut itself is fleets.helpers.fights.rounds.build_payload,
which is pure; everything else comes from the stored timeline.
"""

from django.db import migrations
from django.utils import timezone

RECENT_FLEETS = 5
# Capsule, Shuttle, Corvette (fleets.helpers.fights.collect).
MINOR_SHIP_GROUP_IDS = (29, 31, 237)


def _edits(EveFleetFightEdit, timeline) -> list[dict]:
    """The fleet's FC edits, with the names the stored payload showed."""
    shown = {
        edit["id"]: edit.get("created_by")
        for edit in (timeline.payload or {}).get("edits") or []
    }
    return [
        {
            "id": edit.id,
            "kind": edit.kind,
            "start": edit.start,
            "end": edit.end,
            "created_by": shown.get(edit.id),
            "created_at": edit.created_at.isoformat(),
        }
        for edit in EveFleetFightEdit.objects.filter(
            eve_fleet_id=timeline.eve_fleet_id
        ).order_by("id")
    ]


def recut_recent(apps, schema_editor):
    # pylint: disable=import-outside-toplevel,invalid-name
    EveFleetFightTimeline = apps.get_model("fleets", "EveFleetFightTimeline")
    EveFleetFightEdit = apps.get_model("fleets", "EveFleetFightEdit")
    EveType = apps.get_model("eveuniverse", "EveType")

    timelines = (
        EveFleetFightTimeline.objects.exclude(payload={})
        .exclude(payload__isnull=True)
        .order_by("-eve_fleet__start_time")[:RECENT_FLEETS]
    )
    if not timelines:
        return
    # After the early return, so a fresh database never imports app code.
    from fleets.helpers.fights.rounds import build_payload, parse_time

    now = timezone.now()
    for timeline in timelines:
        payload = timeline.payload
        if not payload.get("start"):
            continue
        rows = timeline.killmails or []
        ships = {r["ship"] for r in rows if r.get("ship")}
        names = dict(timeline.names or {})
        names["minor_ships"] = sorted(
            EveType.objects.filter(
                id__in=ships, eve_group_id__in=MINOR_SHIP_GROUP_IDS
            ).values_list("id", flat=True)
        )
        end = parse_time(payload["end"]) if payload.get("end") else None
        timeline.names = names
        timeline.payload = build_payload(
            rows,
            events=timeline.events or [],
            names=names,
            edits=_edits(EveFleetFightEdit, timeline),
            battles=timeline.battle_links or {},
            start=parse_time(payload["start"]),
            end=end,
            now=now,
        )
        timeline.save(update_fields=["names", "payload"])


class Migration(migrations.Migration):

    dependencies = [
        ("fleets", "0073_fleet_mail"),
        ("eveuniverse", "0012_alter_evebloodline_eve_ship_type"),
    ]

    operations = [
        migrations.RunPython(recut_recent, migrations.RunPython.noop),
    ]
