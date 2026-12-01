"""Add a booked mentor class to a calendar, without storing anything.

Each booked class gets three links: Google Calendar and Outlook "add event"
pages, and an .ics file every other calendar (Apple, Yahoo, Thunderbird,
Outlook desktop) opens. The .ics link carries a signature of the request id
instead of a login, so it works from a Discord DM in any browser. Pilots'
email addresses are never asked for (#3191).

The website serves the file (``/api/mentors/calendar.ics``) by passing the
key on to ``GET /api/learning/mentors/requests/{id}/calendar``.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone as dt_timezone
from urllib.parse import urlencode

from django.core import signing
from django.utils import timezone
from django.utils.crypto import constant_time_compare

from app.links import site_url
from learning.models import MentorClass, MentorRequest

ICS_PATH = "/api/mentors/calendar.ics"
MENTEES_PATH = "/learning/mentors/mentees/"
HOME_PATH = "/learning/mentors/"
_SALT = "learning.mentors.calendar"
_PRODID = "-//Minmatar Fleet//Mentor classes//EN"
_WHERE = {
    MentorClass.WHERE_VOICE: "Discord voice",
    MentorClass.WHERE_SCREEN_SHARE: "Discord screen share",
    MentorClass.WHERE_IN_SPACE: "In space (EVE Online)",
}


def calendar_key(request_id: int) -> str:
    """The signature that lets anyone holding the link read the file."""
    return signing.Signer(salt=_SALT).signature(str(int(request_id)))


def key_matches(request_id: int, key: str) -> bool:
    return bool(key) and constant_time_compare(
        calendar_key(request_id), str(key)
    )


def _ends_at(req: MentorRequest) -> datetime:
    return req.starts_at + timedelta(minutes=req.mentor_class.minutes or 60)


def _summary(req: MentorRequest) -> str:
    return f"Mentor class: {req.mentor_class.title}"


def _details(req: MentorRequest, mentor_name: str, pilot_name: str) -> str:
    lines = [f"{mentor_name} teaches {pilot_name}."]
    if req.bring:
        lines.append(f"Bring: {req.bring}")
    lines.append(f"Class details: {site_url(HOME_PATH)}")
    return "\n".join(lines)


def _location(req: MentorRequest) -> str:
    return _WHERE.get(req.mentor_class.where, "Discord")


def _utc(value: datetime) -> datetime:
    if timezone.is_naive(value):
        value = value.replace(tzinfo=dt_timezone.utc)
    return value.astimezone(dt_timezone.utc)


def _stamp(value: datetime) -> str:
    return _utc(value).strftime("%Y%m%dT%H%M%SZ")


def calendar_links(
    req: MentorRequest, mentor_name: str, pilot_name: str
) -> dict | None:
    """Google, Outlook and .ics links for a booked class, or None."""
    if req.status != MentorRequest.STATUS_BOOKED or req.starts_at is None:
        return None
    starts_at, ends_at = _utc(req.starts_at), _utc(_ends_at(req))
    summary = _summary(req)
    details = _details(req, mentor_name, pilot_name)
    location = _location(req)
    google = "https://calendar.google.com/calendar/render?" + urlencode(
        {
            "action": "TEMPLATE",
            "text": summary,
            "dates": f"{_stamp(starts_at)}/{_stamp(ends_at)}",
            "details": details,
            "location": location,
        }
    )
    outlook = (
        "https://outlook.live.com/calendar/0/action/compose?"
        + urlencode(
            {
                "subject": summary,
                "startdt": starts_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "enddt": ends_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "body": details,
                "location": location,
                "path": "/calendar/action/compose",
                "rru": "addevent",
            }
        )
    )
    ics = (
        site_url(ICS_PATH)
        + "?"
        + urlencode({"request": req.pk, "key": calendar_key(req.pk)})
    )
    return {"google": google, "outlook": outlook, "ics": ics}


def _escape(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


def _fold(line: str) -> list[str]:
    """RFC 5545: lines over 75 octets continue on the next, after a space."""
    folded, current = [], ""
    for char in line:
        limit = 75 if not folded else 74
        if len((current + char).encode("utf-8")) > limit:
            folded.append(current)
            current = char
        else:
            current += char
    folded.append(current)
    return [folded[0]] + [f" {part}" for part in folded[1:]]


def ics_text(
    req: MentorRequest, mentor_name: str, pilot_name: str, now=None
) -> str:
    """One VEVENT for the class. A cancelled class reads as cancelled, so
    importing the file again takes it off the calendar."""
    now = now or timezone.now()
    cancelled = req.status != MentorRequest.STATUS_BOOKED
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        f"PRODID:{_PRODID}",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:mentor-request-{req.pk}@minmatar.org",
        # Every download is newer than the last, so a moved class replaces
        # the copy already on the calendar.
        f"SEQUENCE:{int(_utc(now).timestamp())}",
        f"DTSTAMP:{_stamp(now)}",
        f"DTSTART:{_stamp(req.starts_at)}",
        f"DTEND:{_stamp(_ends_at(req))}",
        f"SUMMARY:{_escape(_summary(req))}",
        f"DESCRIPTION:{_escape(_details(req, mentor_name, pilot_name))}",
        f"LOCATION:{_escape(_location(req))}",
        f"URL:{site_url(HOME_PATH)}",
        f"STATUS:{'CANCELLED' if cancelled else 'CONFIRMED'}",
    ]
    if not cancelled:
        lines += [
            "BEGIN:VALARM",
            "ACTION:DISPLAY",
            f"DESCRIPTION:{_escape(_summary(req))}",
            "TRIGGER:-PT30M",
            "END:VALARM",
        ]
    lines += ["END:VEVENT", "END:VCALENDAR"]
    out = []
    for line in lines:
        out.extend(_fold(line))
    return "\r\n".join(out) + "\r\n"
