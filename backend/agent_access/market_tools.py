"""What a market hub keeps in stock (#3850, step 5): the fits whose
contracts are tracked, and the fits whose hull and modules are.

One call changes many fits at one hub. Each is saved by the website's own
endpoint, all of them or none.
"""

from __future__ import annotations

from django.db import transaction

from eveonline.models import EveLocation
from fittings.models import EveFitting
from market.endpoints.hubs.put_contract_expectation import (
    put_contract_expectation,
)
from market.endpoints.hubs.put_fitting_expectation import (
    put_fitting_expectation,
)
from market.endpoints.hubs.schemas import ContractTrackedRequest
from market.helpers.qualification import (
    get_all_doctrine_fittings,
    get_qualified_non_doctrine_sell_fittings,
)
from market.models import (
    EveMarketContractExpectation,
    EveMarketFittingExpectation,
)

from . import site_calls
from .arguments import choice_of, misfit, text, whole_id
from .models import AgentArea
from .rules import RIGHT_AWAY, Action, ChangeTool, Plan

MOST_FITS = 50

_QUESTIONS = (
    "Is this the hub the pilot named?",
    "Do the names under adds and removes match what the pilot asked for?",
)
TRACKING = {
    "contracts": Action(_QUESTIONS, RIGHT_AWAY),
    "market": Action(_QUESTIONS, RIGHT_AWAY),
}
MODELS = {
    "contracts": EveMarketContractExpectation,
    "market": EveMarketFittingExpectation,
}
ENDPOINTS = {
    "contracts": put_contract_expectation,
    "market": put_fitting_expectation,
}


def _offered(kind: str, location) -> set[int]:
    """The fits the hub's settings page lets a person pick."""
    fits = (
        get_all_doctrine_fittings()
        if kind == "contracts"
        else get_qualified_non_doctrine_sell_fittings(location)
    )
    return set(fits.values_list("pk", flat=True))


def _fitting_ids(args: dict, name: str) -> list[int]:
    """The ids in a comma-separated list, each once, in order."""
    parts = args.get(name, "").replace(",", " ").split()
    wrong = [p for p in parts if not (p.isascii() and p.isdigit())]
    if wrong:
        raise misfit(
            f"{name} takes fitting ids such as 12, 40, not “{wrong[0][:40]}”."
        )
    return sorted({int(part) for part in parts})


def _listed(ids) -> str:
    return ", ".join(str(i) for i in ids) or "none"


def _asked(args: dict) -> tuple[list[int], list[int]]:
    """The ids to track and to stop tracking."""
    track, untrack = _fitting_ids(args, "track"), _fitting_ids(args, "untrack")
    count = len({*track, *untrack})
    if not count:
        raise misfit("There are no fitting ids in track or untrack.")
    if count > MOST_FITS:
        raise misfit(
            f"That is {count} fits. One call takes {MOST_FITS}: split it."
        )
    both = set(track) & set(untrack)
    if both:
        raise misfit(f"In both track and untrack: {_listed(sorted(both))}.")
    return track, untrack


def _fits(track: list[int], untrack: list[int]) -> dict[int, EveFitting]:
    """The fits by id. A retired one can still be tracked from before, so
    it can be stopped, and not started."""
    asked = sorted({*track, *untrack})
    fits = {
        fit.pk: fit
        for fit in EveFitting.all_objects.filter(
            pk__in=[i for i in asked if i < 2**63]
        )
    }
    unknown = [i for i in asked if i not in fits]
    if unknown:
        raise misfit(f"No fitting has these ids: {_listed(unknown)}.")
    retired = [i for i in track if fits[i].deleted]
    if retired:
        raise misfit(f"Retired, so not to track: {_listed(retired)}.")
    return fits


def _plan_tracking(user, args: dict) -> Plan:
    kind = args["list"]
    model = MODELS[kind]
    track, untrack = _asked(args)
    fits = _fits(track, untrack)
    asked = sorted(fits)
    location = EveLocation.objects.filter(
        location_id=args["location_id"]
    ).first()
    if location is None:
        raise misfit("There is no hub with that location_id.")

    def tracked() -> set[int]:
        return set(
            model.objects.filter(
                location=location, fitting_id__in=asked
            ).values_list("fitting_id", flat=True)
        )

    def words(ids: set[int]) -> str:
        return (
            f"tracked: {_listed(sorted(ids))}; "
            f"not tracked: {_listed(i for i in asked if i not in ids)}"
        )

    before = tracked()
    adds = [i for i in track if i not in before]
    removes = [i for i in untrack if i in before]

    def save():
        with transaction.atomic():
            for fitting_id in (*adds, *removes):
                site_calls.call(
                    user,
                    ENDPOINTS[kind],
                    location_id=location.location_id,
                    fitting_id=fitting_id,
                    # No amount: the one already set is kept, or 1.
                    payload=ContractTrackedRequest(
                        tracked=fitting_id in track
                    ),
                )

    def rows(ids) -> list[dict]:
        return [{"fitting_id": i, "fitting_name": fits[i].name} for i in ids]

    about = {
        "adds": rows(adds),
        "removes": rows(removes),
        "already_so": rows(
            i for i in asked if i not in adds and i not in removes
        ),
    }
    offered = _offered(kind, location) if adds else set()
    unusual = [i for i in adds if i not in offered]
    if unusual:
        about["check_first"] = {
            "why": (
                "The hub's settings page doesn't offer these for contracts: "
                "they are in no doctrine."
                if kind == "contracts"
                else "The hub's settings page doesn't offer these for the "
                "market: they are in a doctrine, or not in a category this "
                "hub sells."
            ),
            "fits": rows(unusual),
        }
    if not location.market_active:
        about["hub"] = "This hub's market isn't being read now."
    return Plan(
        target=f"Fits in {kind} tracking at {location.location_name}",
        before=words(before),
        after=words((before | set(track)) - set(untrack)),
        save=save,
        now=lambda: words(tracked()),
        about=about,
        old={"tracked": sorted(before)},
    )


MARKET_TOOLS = (
    ChangeTool(
        "change_market_tracking",
        AgentArea.MARKET,
        "Change which fits a hub keeps in stock, many at once: all are "
        "saved or none. contracts tracks finished ships on contract; market "
        "tracks a fit's hull and modules on sell orders. get_market, "
        "sections tracked and not_tracked, has the ids.",
        {
            "location_id": whole_id("The hub, from get_market."),
            "list": choice_of("Which tracking to change.", TRACKING),
            "track": text(
                "Fitting ids to start tracking, with commas between. At "
                f"most {MOST_FITS} in track and untrack together.",
                1000,
            ),
            "untrack": text(
                "Fitting ids to stop tracking, with commas between.", 1000
            ),
        },
        ("location_id", "list"),
        "list",
        TRACKING,
        _plan_tracking,
        ("location_id", "list"),
    ),
)
