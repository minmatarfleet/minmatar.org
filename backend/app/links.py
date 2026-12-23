"""Links to the website (the Astro frontend), built from WEB_LINK_URL.

Use site_url() for every link the backend hands out (Discord messages, MOTDs,
redirects, payloads) so dev and staging point at their own frontend, never at
production. ``settings.SITE_URL`` is the backend's own origin, not the
website's. PRODUCTION_SITE_URL is only for places that must name production
regardless of environment (CORS defaults, outbound User-Agent strings).

The named routes below are the website pages other surfaces also open: the
desktop app builds the same paths in ``desktop/src/main/web_routes.js``.
Installed desktop versions can't be changed, so the website keeps these paths
working, or redirects them, when its pages move.
"""

from urllib.parse import urlencode, urlsplit

from django.conf import settings

PRODUCTION_SITE_URL = "https://my.minmatar.org"


def site_url(path: str = "") -> str:
    """Absolute frontend URL for ``path`` ("/fleets/1" or "fleets/1").

    With no path, returns the base URL without a trailing slash.
    """
    base = settings.WEB_LINK_URL.rstrip("/")
    if not path:
        return base
    path = path.lstrip("/")
    return f"{base}/{path}"


def is_safe_link(url: str, site_paths: bool = True) -> bool:
    """True for a link a pilot may give the site to show as an href.

    An http(s) URL with a host, or (with ``site_paths``) a path on the site
    such as "/fleets/1". Anything else, ``javascript:`` above all, would run
    as script when someone clicks it.
    """
    value = (url or "").strip()
    if site_paths and value.startswith("/"):
        return not value.startswith(("//", "/\\"))
    parts = urlsplit(value)
    return parts.scheme in ("http", "https") and bool(parts.netloc)


def jump_planner_url(query: str = "") -> str:
    """The jump planner, with a move filled in."""
    return site_url("/universe/jump-planner/") + (f"?{query}" if query else "")


def upcoming_fleets_url() -> str:
    return site_url("/fleets/upcoming/")


def fleet_url(fleet_id: int, ended: bool = False) -> str:
    """A fleet's page: upcoming while it can still be joined, else history."""
    section = "history" if ended else "upcoming"
    return site_url(f"/fleets/{section}/{int(fleet_id)}")


def fleet_share_url(fleet_id: int, form: str) -> str:
    """A finished fleet's page with one of its share forms open: "video",
    "log" or "screenshots"."""
    return f"{fleet_url(fleet_id, ended=True)}/?share={form}"


def fleet_scouting_url(fleet_id: int) -> str:
    """A fleet's page with its Scouting tab open."""
    return f"{fleet_url(fleet_id)}/#scouting"


def account_url() -> str:
    """The pilot's account page: sign in, characters, Discord."""
    return site_url("/account/")


def fleet_edit_url(fleet_id: int) -> str:
    return site_url(f"/fleets/upcoming/edit/{int(fleet_id)}")


def fitting_url(fitting_id: int) -> str:
    return site_url(f"/ships/fittings/{int(fitting_id)}")


def doctrine_url(doctrine_id: int) -> str:
    return site_url(f"/ships/doctrines/list/{int(doctrine_id)}")


def build_plan_url(plan_id: int) -> str:
    return site_url(f"/industry/planner/plans/{int(plan_id)}/")


def voice_url() -> str:
    """The Mumble page: download, sign in, connect (linked from fleet MOTDs)."""
    return site_url("/voice")


def new_player_fleet_guide_url() -> str:
    return site_url("/learning/guides/new-player-fleet-guide/")


def first_fleet_guide_url() -> str:
    return site_url("/learning/guides/onboarding-first-fleet/")


def mentor_calendar_ics_url(request_id: int, key: str) -> str:
    """A booked mentor class as an .ics file; the key is its access check.
    Handed out in DMs and calendar events, so the path must keep working."""
    query = urlencode({"request": int(request_id), "key": key})
    return site_url(f"/api/mentors/calendar.ics?{query}")
