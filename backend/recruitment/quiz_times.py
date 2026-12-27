"""When a pilot plays, as they picked it in the corporation quiz (#4010).

They pick times of day on their own clock, on weekdays and on weekends. Kills
are counted in EVE time, so the picks become EVE hours of the week.
"""

from __future__ import annotations

from timezones.brackets import REGIONS

# The hour each time of day starts, on the pilot's clock, and how long it is.
# Together they are the whole day.
TIMES = {
    "mornings": (6, 6),
    "afternoons": (12, 6),
    "evenings": (18, 5),
    "late_nights": (23, 7),
}
# Days from Monday. A late night belongs to the day it starts on.
DAYS = {"weekday": range(5), "weekend": range(5, 7)}

# "weekday_mornings", "weekend_mornings", "weekday_afternoons", ...
WHEN_CHOICES = tuple(f"{days}_{time}" for time in TIMES for days in DAYS)

# The furthest any clock is from EVE time, in minutes.
MAX_OFFSET = 14 * 60

DAY = 24 * 60
WEEK_HOURS = 7 * 24

# The middle of each region's evening (18:00 to 23:00 in New York, Berlin and
# Sydney), in minutes of the EVE day.
_EVENINGS = {"US": 90, "EU": 19 * 60 + 30, "AU": 9 * 60 + 30}


def _split(choice: str) -> tuple[range, int, int]:
    days, time = choice.split("_", 1)
    return DAYS[days], *TIMES[time]


def hours_played(when: tuple[str, ...], offset: int) -> list[float]:
    """How much of each EVE hour of the week, from Monday 00:00, the picks
    cover: 1 for all of it. A clock that is half an hour off EVE time covers
    half of the first and the last hour."""
    hours = [0.0] * WEEK_HOURS
    for days, start, length in map(_split, dict.fromkeys(when)):
        for day in days:
            for hour in range(start, start + length):
                eve_hour, past = divmod(day * DAY + hour * 60 - offset, 60)
                hours[eve_hour % WEEK_HOURS] += 1 - past / 60
                hours[(eve_hour + 1) % WEEK_HOURS] += past / 60
    return hours


def regions_played(when: tuple[str, ...], offset: int) -> list[str]:
    """The region whose evening is closest to each pick, without repeats and
    in the order of REGIONS."""

    def region(choice: str) -> str:
        _, start, length = _split(choice)
        middle = start * 60 + length * 30 - offset

        def minutes_apart(name: str) -> int:
            apart = (middle - _EVENINGS[name]) % DAY
            return min(apart, DAY - apart)

        return min(_EVENINGS, key=minutes_apart)

    played = {region(choice) for choice in when}
    return [name for name in REGIONS if name in played]
