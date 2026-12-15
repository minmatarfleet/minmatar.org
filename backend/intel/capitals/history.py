"""Which pilots flew capitals: for a target alliance, and for one pilot."""

from __future__ import annotations

from datetime import date, timedelta

from django.utils import timezone

from intel.capitals.constants import CAPITAL_GROUP_IDS, HISTORY_START
from intel.capitals.extract import record_mails
from intel.capitals.zkill import fetch_mails, fetch_page
from intel.models import CapitalPilot, CapitalTarget

SIDES = ("kills", "losses")


def previous_month(month: date) -> date:
    return (month - timedelta(days=1)).replace(day=1)


def next_month(month: date) -> date:
    return (month + timedelta(days=31)).replace(day=1)


def read_month(target: CapitalTarget, month: date) -> None:
    for group_id in CAPITAL_GROUP_IDS:
        for side in SIDES:
            record_mails(
                fetch_mails(
                    f"{side}/allianceID/{target.alliance_id}/groupID/{group_id}"
                    f"/year/{month.year}/month/{month.month}"
                ),
                alliance_id=target.alliance_id,
            )


def read_history_step(
    target: CapitalTarget, *, today: date | None = None
) -> bool:
    """Read one more month of history; False when there is nothing left."""
    if target.history_complete:
        return False
    today = today or timezone.now().date()
    month = (
        previous_month(target.history_cursor)
        if target.history_cursor
        else today.replace(day=1)
    )
    first = max(target.founded_on or HISTORY_START, HISTORY_START)
    read_month(target, month)
    # The daily increment carries on from the day history was started.
    if target.history_cursor is None:
        target.synced_on = today
    target.history_cursor = month
    target.history_complete = month <= first.replace(day=1)
    target.save(
        update_fields=["history_cursor", "history_complete", "synced_on"]
    )
    return True


def read_pilot_history(pilot: CapitalPilot) -> None:
    """The capitals a pilot has flown anywhere (newest page per group)."""
    for group_id in CAPITAL_GROUP_IDS:
        record_mails(
            fetch_page(
                f"kills/characterID/{pilot.character_id}"
                f"/groupID/{group_id}/page/1"
            ),
            character_id=pilot.character_id,
        )
    pilot.history_read_at = timezone.now()
    pilot.save(update_fields=["history_read_at"])
