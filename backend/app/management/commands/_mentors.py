"""Mentors for the e2e site (#4002), called by seed_e2e.

The fleet commander mentors, with every state of "Your classes": two pilots
asking, a class that needs "How did it go?", two booked ones and one booked
with another mentor. The member has a class booked and a past one, and the
leader asked to mentor.
"""

from datetime import timedelta

from django.contrib.auth.models import User
from django.utils import timezone

from learning.mentors import service
from learning.models import (
    MentorClass,
    MentorClassTeacher,
    MentorProfile,
    MentorRequest,
)

EVERY_DAY = [0, 1, 2, 3, 4, 5, 6]
CLASSES = (
    ("fleet-basics", "Fleet basics", 60, MentorClass.STATUS_PUBLISHED),
    ("leading-a-fleet", "Leading a fleet", 90, MentorClass.STATUS_PUBLISHED),
    ("scanning", "Scanning", 45, MentorClass.STATUS_DRAFT),
)


def _mentor(user: User, brackets: list[str]) -> MentorProfile:
    return MentorProfile.objects.create(
        user=user,
        status=MentorProfile.STATUS_APPROVED,
        weekday_brackets=brackets,
        weekend_brackets=brackets,
        days=EVERY_DAY,
        classes_per_week=7,
    )


def seed_mentors(
    admin: User,
    *,
    mentor: User,
    other_mentor: User,
    member: User,
    asking: list[User],
    taught: User,
    applying: User,
) -> None:
    now = timezone.now()
    evening = now.replace(hour=1, minute=0, second=0, microsecond=0)
    classes = {}
    for slug, title, minutes, status in CLASSES:
        classes[slug] = MentorClass.objects.create(
            slug=slug,
            title=title,
            minutes=minutes,
            status=status,
            author=admin,
        )
        service.sync_learning(classes[slug])
    first = _mentor(mentor, ["USTZ"])
    second = _mentor(other_mentor, ["USTZ", "EUTZ"])
    for profile in (first, second):
        for slug in ("fleet-basics", "leading-a-fleet"):
            MentorClassTeacher.objects.create(
                mentor_class=classes[slug], mentor=profile
            )
    MentorProfile.objects.create(
        user=applying,
        status=MentorProfile.STATUS_APPLIED,
        application_note="Hauling, and how to not lose a freighter.",
    )

    def request(pilot, profile, slug, status, **fields):
        return MentorRequest.objects.create(
            pilot=pilot,
            mentor=profile,
            mentor_class=classes[slug],
            status=status,
            weekday_brackets=["USTZ"],
            weekend_brackets=["USTZ"],
            days=EVERY_DAY,
            **fields,
        )

    asked, booked = MentorRequest.STATUS_ASKED, MentorRequest.STATUS_BOOKED
    notes = ("I still get lost on the overview.", "How do I warp a fleet?")
    for pilot, note in zip(asking, notes):
        request(pilot, first, "fleet-basics", asked, note=note)
    request(
        taught,
        first,
        "fleet-basics",
        booked,
        starts_at=now - timedelta(days=1),
    )
    request(
        member,
        first,
        "leading-a-fleet",
        booked,
        starts_at=evening + timedelta(days=3),
        bring="Bring a cheap frigate.",
    )
    request(
        taught,
        first,
        "leading-a-fleet",
        booked,
        starts_at=evening + timedelta(days=4),
    )
    request(
        mentor,
        second,
        "leading-a-fleet",
        booked,
        starts_at=evening + timedelta(days=6),
    )
    request(
        member,
        second,
        "fleet-basics",
        MentorRequest.STATUS_DONE,
        starts_at=now - timedelta(days=10),
        closed_at=now - timedelta(days=9),
        pilot_rating=MentorRequest.RATING_REALLY,
        pilot_note="The overview finally makes sense.",
        pilot_answered_at=now - timedelta(days=9),
        mentor_outcome=MentorRequest.OUTCOME_DONE,
        mentor_answered_at=now - timedelta(days=9),
    )
