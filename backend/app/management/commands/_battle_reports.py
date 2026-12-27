"""Battle reports for /brs/ (#3979): one of the admin's and one of the
member's, so each sees their own first. Everything in them is invented."""

from datetime import timedelta

from django.contrib.auth.models import User
from django.utils import timezone

from battlereports.models import BattleReport, BattleReportStatus

SYSTEM_ID = 30002537


def _killmail(number: int, at, victim: tuple, attackers: list) -> dict:
    pilot, alliance = victim
    return {
        "id": 900000000 + number,
        "t": at.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "system": SYSTEM_ID,
        "ship": 587,
        "isk": 1_300_000_000,
        "pod": False,
        "n": len(attackers),
        "victim": {
            "character": pilot,
            "corporation": alliance + 1,
            "alliance": alliance,
        },
        "attackers": [
            [character, group + 1, group, 587, 100, index == 0]
            for index, (character, group) in enumerate(attackers)
        ],
    }


def seed_battle_reports(admin: User, member: User) -> None:
    for owner, slug, title, days in (
        (admin, "e2ebradm", "Rifters on the Amamake gate", 3),
        (member, "e2ebrmem", "Siseide roam", 6),
    ):
        start = timezone.now() - timedelta(days=days)
        ours, theirs = (91000001, 99100001), (91000002, 99200001)
        BattleReport.objects.create(
            slug=slug,
            title=title,
            created_by=owner,
            status=BattleReportStatus.READY,
            built_at=start,
            started_at=start,
            system_ids=[SYSTEM_ID],
            killmails=[
                _killmail(1, start, theirs, [ours]),
                _killmail(2, start + timedelta(minutes=12), ours, [theirs]),
            ],
            killmail_count=2,
            isk_destroyed=2_600_000_000,
        )
