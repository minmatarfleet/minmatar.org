"""GET /api/brs/preview — what our feed holds for a fight, before building."""

from datetime import datetime, timedelta

from django.utils import timezone

from app.errors import ErrorResponse
from authentication import AuthBearer
from feed.helpers.fleet_kills import killmail_isk
from feed.models import FeedKillmail

from battlereports.endpoints import schemas
from battlereports.endpoints.base import router
from battlereports.services import access, sources


@router.get(
    "/preview",
    response={
        200: schemas.BattleReportPreviewResponse,
        400: ErrorResponse,
        403: ErrorResponse,
    },
    auth=AuthBearer(),
)
def get_battle_report_preview(
    request, systems: str, start: datetime, end: datetime
):
    """Counts from the feed only: zKillboard fills gaps when the report
    builds. ``after`` counts the hour after the window, so the form can
    offer to extend it."""
    if not access.may_create(request.user):
        return 403, {"detail": "Battle reports are for fleet pilots."}
    try:
        system_ids = [int(s) for s in systems.split(",") if s.strip()]
        fight = sources.clean_fight(
            {"systems": system_ids, "start": start, "end": end},
            now=timezone.now(),
        )
    except (ValueError, sources.SourceError) as error:
        return 400, {"detail": str(error)}
    start, end = (
        datetime.fromisoformat(fight["start"]),
        datetime.fromisoformat(fight["end"]),
    )
    killmails = list(
        FeedKillmail.objects.filter(
            solar_system_id__in=fight["systems"],
            killmail_time__gte=start,
            killmail_time__lte=end + timedelta(hours=1),
        ).only(
            "killmail_time",
            "victim_character_id",
            "attacker_summary",
            "zkb_meta",
        )
    )
    inside = [k for k in killmails if k.killmail_time <= end]
    pilots = set()
    for killmail in inside:
        pilots.add(killmail.victim_character_id)
        pilots.update(
            a.get("character_id") for a in killmail.attacker_summary or []
        )
    pilots.discard(None)
    span = max(1, int((end - start).total_seconds() // 60) + 1)
    minutes = [0] * span
    for killmail in inside:
        index = int((killmail.killmail_time - start).total_seconds() // 60)
        minutes[min(max(index, 0), span - 1)] += 1
    return {
        "killmails": len(inside),
        "pilots": len(pilots),
        "isk": sum(killmail_isk(k) for k in inside),
        "minutes": minutes,
        "after": len(killmails) - len(inside),
    }
