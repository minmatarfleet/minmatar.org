"""The timezone seats group chiefs had until migration 0066 (US, EU).

Only migrations and the one-off group moves use this now: a group has any
number of chiefs, shown with their own timezones.

Kept free of model imports so migrations can use it with historical models.
Groups had an AU seat until migration 0062; migrations written before it
pass their own ``regions``.
"""

from __future__ import annotations

REGIONS = ("US", "EU")
LABELS = {"US": "USTZ", "EU": "EUTZ"}
# A pilot with no known timezone lands here until someone moves them.
FALLBACK_REGION = "US"


def clean_region(value, regions=REGIONS) -> str | None:
    """``"eu"``/``"EUTZ"``/``"EUTZ+"`` -> ``"EU"``; anything else -> None."""
    text = str(value or "").strip().upper()
    code = text[:2]
    return code if code in regions else None


def home_region(
    home: str | None, brackets=None, regions=REGIONS
) -> str | None:
    """A pilot's region from their PilotTimezone home, else first bracket."""
    region = clean_region(home, regions)
    if region:
        return region
    for code in brackets or ():
        region = clean_region(code, regions)
        if region:
            return region
    return None


def pick_region(preferred: str | None, taken, regions=REGIONS) -> str | None:
    """``preferred`` if free, else the first free seat, else None."""
    taken = set(taken)
    if preferred in regions and preferred not in taken:
        return preferred
    for region in regions:
        if region not in taken:
            return region
    return None
