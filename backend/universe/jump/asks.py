"""Asking pilots for the cynos of one move, and their answers."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from django.contrib.auth.models import User
from django.db import transaction
from django.utils import timezone

from notifications.service import notify_user, notify_users
from notifications.types.jumps import (
    CYNO_ANSWER,
    CYNO_ASK,
    CYNO_OFF,
)
from universe.jump.cynos import CynoShip
from universe.models import CynoAsk, CynoAskPilot, CynoAskStop

ASKS_AN_HOUR = 6
# One stop asks this many people at most: enough for a yes, and the messages
# (about one a second) are out within a minute or two.
PILOTS_A_STOP = 15
# And one ask sends this many messages at most, however long the route is.
MESSAGES_AN_ASK = 60
# A late jump still needs its cyno.
OVER_AFTER = timedelta(minutes=30)
KEEP = timedelta(days=30)
# Fatigue read a minute later moves a rest by as much: still the same move.
SAME_MOVE = timedelta(minutes=5)


class AskRefused(Exception):
    """Why nothing was asked, for the pilot."""


@dataclass(frozen=True)
class Wanted:
    system_id: int
    system_name: str
    at: datetime
    pilots: list[CynoShip]


def open_ask(user) -> CynoAsk | None:
    """The user's ask, until its last cyno is over or they take it back."""
    return (
        CynoAsk.objects.filter(
            user=user, taken_back_at=None, ends_at__gt=timezone.now()
        )
        .order_by("-id")
        .first()
    )


def clock(at: datetime) -> str:
    """19:20, or "19:20 tomorrow": a move can be planned a day ahead."""
    days = (at.date() - timezone.now().date()).days
    return f"{at:%H:%M}" + (" tomorrow" if days == 1 else "")


def same_stop(stop: CynoAskStop, system_id: int, at: datetime) -> bool:
    return stop.system_id == system_id and abs(stop.at - at) <= SAME_MOVE


def ask(user, wanted: list[Wanted], **details) -> CynoAsk:
    """Ask for these cynos. An open ask for the same ones is left alone, so
    a second press asks nobody twice; another one is taken back."""
    if not any(stop.pilots for stop in wanted):
        raise AskRefused("Nobody can light a cyno in those systems")
    with transaction.atomic():
        # One ask at a time for each user.
        User.objects.select_for_update().get(pk=user.pk)
        current = open_ask(user)
        if current and _same(current, wanted, details):
            return current
        recent = CynoAsk.objects.filter(
            user=user, created_at__gt=timezone.now() - timedelta(hours=1)
        ).count()
        if recent >= ASKS_AN_HOUR:
            raise AskRefused("You asked a lot this hour. Try again later")
        if current:
            take_back(current)
        made = CynoAsk.objects.create(
            user=user,
            ends_at=max(stop.at for stop in wanted) + OVER_AFTER,
            **details,
        )
        most = min(PILOTS_A_STOP, max(1, MESSAGES_AN_ASK // len(wanted)))
        for stop in wanted:
            row = CynoAskStop.objects.create(
                ask=made,
                system_id=stop.system_id,
                system_name=stop.system_name,
                at=stop.at,
            )
            asked = [
                CynoAskPilot.objects.create(
                    stop=row,
                    user_id=pilot.user_id,
                    character_id=pilot.character_id,
                    character_name=pilot.character_name,
                    ship_name=pilot.ship_name,
                )
                for pilot in stop.pilots[:most]
            ]
            _send(made, row, asked)
    return made


def _same(current: CynoAsk, wanted: list[Wanted], details: dict) -> bool:
    stops = list(current.stops.all())
    return (
        len(stops) == len(wanted)
        and all(
            any(same_stop(stop, w.system_id, w.at) for w in wanted)
            for stop in stops
        )
        and current.ship_type_id == details["ship_type_id"]
        and current.character_id == details["character_id"]
    )


def _send(
    made: CynoAsk, stop: CynoAskStop, asked: list[CynoAskPilot], again=""
) -> None:
    """Saved with the ask, so a message can't get lost between the two."""
    notify_users(
        [row.user for row in asked],
        CYNO_ASK.key,
        {
            "asked_id": None,
            "cyno_ship": "",
            "pilot": made.pilot_name,
            "ship": made.ship_name,
            "system": stop.system_name,
            "at": clock(stop.at),
        },
        idempotency_key=f"cyno-ask:{stop.pk}{again}",
        user_contexts={
            row.user_id: {"asked_id": row.pk, "cyno_ship": row.ship_name}
            for row in asked
        },
    )


def take_back(current: CynoAsk) -> None:
    """The ask is off. Only the pilots who said yes hear about it. Call it in
    a transaction: an answer waits for the ask's row (see `answer`)."""
    now = timezone.now()
    if not CynoAsk.objects.filter(pk=current.pk, taken_back_at=None).update(
        taken_back_at=now
    ):
        return
    coming = CynoAskPilot.objects.filter(
        stop__ask=current,
        says_yes=True,
        spare=False,
        stop__at__gt=now - OVER_AFTER,
    ).select_related("stop", "user")
    for row in coming:
        notify_user(
            row.user,
            CYNO_OFF.key,
            {
                "pilot": current.pilot_name,
                "system": row.stop.system_name,
                "at": clock(row.stop.at),
            },
            idempotency_key=f"cyno-off:{row.pk}",
        )


def answer(user_id: int, asked_id: int | None, says_yes: bool) -> str:
    """Save one pilot's answer, tell who asked, and say what to tell the
    pilot. The first yes takes the stop; when it becomes a no, the pilots who
    said yes too late are asked again."""
    with transaction.atomic():
        row = (
            CynoAskPilot.objects.filter(pk=asked_id, user_id=user_id)
            .select_related("stop")
            .first()
        )
        if row is None:
            return "This request is gone."
        stop = row.stop
        # Answers and taking the ask back go one after another.
        made = CynoAsk.objects.select_for_update().get(pk=stop.ask_id)
        row.refresh_from_db()
        if made.taken_back_at:
            return f"{made.pilot_name} doesn't need this cyno any more."
        if stop.at + OVER_AFTER < timezone.now():
            return "This cyno's time has passed."
        lit = row.says_yes and not row.spare
        others = stop.asked.exclude(pk=row.pk)
        row.says_yes = says_yes
        row.spare = (
            says_yes and others.filter(says_yes=True, spare=False).exists()
        )
        row.answered_at = timezone.now()
        row.save(update_fields=["says_yes", "spare", "answered_at"])
        if row.spare:
            return (
                "Someone else is lighting this one already. We'll ask you "
                "again if they can't."
            )
        if says_yes != bool(lit):
            _tell_asker(made, stop, row)
        if lit and not says_yes:
            spares = list(others.filter(spare=True).select_related("user"))
            others.filter(spare=True).update(says_yes=None, spare=False)
            _send(
                made,
                stop,
                spares,
                again=f":{int(row.answered_at.timestamp())}",
            )
    if not says_yes:
        return "Saved. Thanks for answering."
    return (
        f"Thanks! {made.pilot_name} knows you'll light it in "
        f"{stop.system_name} at {clock(stop.at)}. Press Not this time if "
        "that changes."
    )


def _tell_asker(made: CynoAsk, stop: CynoAskStop, row: CynoAskPilot) -> None:
    lit = CynoAskPilot.objects.filter(
        stop__ask=made, says_yes=True, spare=False
    ).values("stop_id")
    notify_user(
        made.user,
        CYNO_ANSWER.key,
        {
            "pilot": row.character_name,
            "system": stop.system_name,
            "at": clock(stop.at),
            "says_yes": row.says_yes,
            "waiting": list(
                made.stops.exclude(pk__in=lit).values_list(
                    "system_name", flat=True
                )
            ),
            "query": made.query,
        },
    )


def forget_old() -> int:
    """Where capitals went is nobody's business a month later."""
    deleted, _ = CynoAsk.objects.filter(
        ends_at__lt=timezone.now() - KEEP
    ).delete()
    return deleted
