"""Who may see a fleet's fights, and the response the API sends."""

from __future__ import annotations

from django.utils import timezone

from eveonline.helpers.characters import user_characters
from fleets.helpers.fights import timeline as fights


def flew_in(user, fleet) -> bool:
    """True when any of the user's characters was in the fleet."""
    # pylint: disable=import-outside-toplevel
    from fleets.models import EveFleetInstanceMember

    ids = [character.character_id for character in user_characters(user)]
    return EveFleetInstanceMember.objects.filter(
        eve_fleet_instance__eve_fleet=fleet, character_id__in=ids
    ).exists()


def may_view(user, fleet, *, manager: bool, live: bool) -> bool:
    """While the fleet is out, only its managers and its pilots see fights.

    Afterwards anyone who can see the fleet can.
    """
    if not live or manager:
        return True
    return flew_in(user, fleet)


def pilot_numbers(fleet, rows: list[dict] | None, *, opsec: bool) -> dict:
    """How many flew with us against how many we fought.

    Both count characters, not accounts. Ours is every character tracked in
    the fleet, across its instances; the Participants tab's pilots fold those
    into one per account. Theirs is every hostile character seen on the
    fleet's killmails: attackers on our losses and victims of our kills.
    None when there is nothing to count yet.

    ``opsec`` leaves out of ours every character who flew a capital, cyno
    or other sensitive hull, as the Participants tab does for viewers who
    are not Strategic FCs (fleets.helpers.opsec).
    """
    # pylint: disable=import-outside-toplevel
    from fleets.helpers.fights.rounds import OUTCOME_KILL
    from fleets.helpers.participants import opsec_visible_ids
    from fleets.models import EveFleetInstanceMember

    if opsec:
        ours = len(opsec_visible_ids(fleet))
    else:
        ours = (
            EveFleetInstanceMember.objects.filter(
                eve_fleet_instance__eve_fleet=fleet
            )
            .values("character_id")
            .distinct()
            .count()
        )
    hostiles = None
    if rows is not None:
        seen = set()
        for row in rows:
            seen.update(
                character for _, character in row.get("hostiles") or ()
            )
            if row["outcome"] == OUTCOME_KILL and row.get("victim"):
                seen.add(row["victim"])
        hostiles = len(seen)
    return {"our_pilots": ours or None, "hostile_pilots": hostiles}


def fights_response(fleet, *, can_edit: bool, live: bool, opsec: bool) -> dict:
    """``opsec`` is true for viewers who are not Strategic FCs."""
    # pylint: disable=import-outside-toplevel
    from fleets.models import EveFleetFightTimeline
    from fleets.tasks import rebuild_fight_timeline

    timeline = EveFleetFightTimeline.objects.filter(eve_fleet=fleet).first()
    if timeline is None or not timeline.payload:
        # Fleets from before the timeline existed, or one that just started.
        rebuild_fight_timeline.delay(fleet.id)
        return {"fleet_id": fleet.id, "status": "building", "live": live}
    if live:
        status = "live"
    elif timeline.settled_at:
        status = "settled"
    else:
        status = "settling"
    return {
        **timeline.payload,
        "fleet_id": fleet.id,
        "status": status,
        "live": live,
        "can_edit": can_edit,
        "computed_at": timeline.computed_at,
        "settled_at": timeline.settled_at,
        "feed_behind_since": (
            fights.feed_behind_since(timezone.now()) if live else None
        ),
        **pilot_numbers(fleet, timeline.killmails, opsec=opsec),
    }


def editable_fleet(request, fleet_id: int):
    """``(fleet, None)`` when the user may edit its rounds, else
    ``(None, (status, body))`` for the endpoint to return."""
    # pylint: disable=import-outside-toplevel
    from fleets.endpoints.helpers import _fleet_manager
    from fleets.models import EveFleet, EveFleetFightTimeline

    fleet = EveFleet.objects.filter(id=fleet_id).first()
    if not fleet:
        return None, (404, None)
    if not _fleet_manager(request, fleet):
        return None, (403, None)
    if not EveFleetFightTimeline.objects.filter(eve_fleet=fleet).exists():
        return None, (404, None)
    return fleet, None


def opsec_for(user) -> bool:
    """True when this viewer must not see capital and cyno pilots: anyone
    who is not a Strategic FC, as on the Participants tab."""
    # pylint: disable=import-outside-toplevel
    from fleets.endpoints.helpers import is_strategic_fc

    return not is_strategic_fc(user)


def recut_response(fleet, user) -> dict:
    """Re-cut after an edit and send the result back to ``user``."""
    fights.recut_fleet(fleet)
    return fights_response(
        fleet,
        can_edit=True,
        live=fights.is_live(fleet),
        opsec=opsec_for(user),
    )
