"""What a market hub keeps in stock (#3850, step 5): the fits whose
contracts are tracked, the fits whose hull and modules are, and single items.
Contracts and items also say how many to keep.

One call changes many at one hub. Each is saved by the website's own
endpoint, all of them or none.
"""

from __future__ import annotations

from django.db import transaction

from eveonline.models import EveLocation
from eveuniverse.models import EveType
from fittings.models import EveFitting
from market.endpoints.hubs.delete_item_expectation import (
    delete_item_expectation,
)
from market.endpoints.hubs.post_item_expectation import post_item_expectation
from market.endpoints.hubs.put_contract_expectation import (
    put_contract_expectation,
)
from market.endpoints.hubs.put_fitting_expectation import (
    put_fitting_expectation,
)
from market.endpoints.hubs.schemas import (
    MOST_WANTED,
    ContractTrackedRequest,
    ItemExpectationRequest,
)
from market.helpers.qualification import (
    get_all_doctrine_fittings,
    get_qualified_non_doctrine_sell_fittings,
)
from market.models import (
    EveMarketContractExpectation,
    EveMarketFittingExpectation,
    EveMarketItemExpectation,
)

from . import site_calls
from .arguments import choice_of, misfit, text, whole_id
from .models import AgentArea
from .rules import RIGHT_AWAY, Action, ChangeTool, Plan

MOST_ROWS = 50
ITEMS = "items"

_QUESTIONS = (
    "Is this the hub the pilot named?",
    "Do the names under adds, changes and removes match what the pilot asked "
    "for, with the amounts?",
)
TRACKING = {
    "contracts": Action(_QUESTIONS, RIGHT_AWAY),
    "market": Action(_QUESTIONS, RIGHT_AWAY),
    ITEMS: Action(_QUESTIONS, RIGHT_AWAY),
}
MODELS = {
    "contracts": EveMarketContractExpectation,
    "market": EveMarketFittingExpectation,
    ITEMS: EveMarketItemExpectation,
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


def _number(value: str) -> int | None:
    return int(value) if value.isascii() and value.isdigit() else None


def _ids(args: dict, name: str) -> dict[int, int | None]:
    """The ids in a comma-separated list, in order, each with the amount
    after its colon ("343:45"), or None."""
    asked = {}
    for part in args.get(name, "").replace(",", " ").split():
        first, colon, last = part.partition(":")
        row_id, amount = _number(first), _number(last)
        if row_id is None or (colon and amount is None):
            raise misfit(
                f"{name} takes ids such as 12, 40, or 12:45 to keep 45, not "
                f"“{part[:40]}”."
            )
        if colon and not 1 <= amount <= MOST_WANTED:
            raise misfit(f"An amount is 1 to {MOST_WANTED:,}: “{part[:40]}”.")
        if asked.get(row_id, amount) != amount:
            raise misfit(f"{row_id} is in {name} with two amounts.")
        asked[row_id] = amount
    return dict(sorted(asked.items()))


def _listed(ids) -> str:
    return ", ".join(str(i) for i in ids) or "none"


def _asked(args: dict) -> tuple[dict[int, int | None], list[int]]:
    """The ids to track, with their amounts, and to stop tracking."""
    track, untrack = _ids(args, "track"), _ids(args, "untrack")
    count = len({*track, *untrack})
    if not count:
        raise misfit("There are no ids in track or untrack.")
    if count > MOST_ROWS:
        raise misfit(
            f"That is {count} ids. One call takes {MOST_ROWS}: split it."
        )
    both = set(track) & set(untrack)
    if both:
        raise misfit(f"In both track and untrack: {_listed(sorted(both))}.")
    if any(amount is not None for amount in untrack.values()):
        raise misfit("untrack takes ids without an amount.")
    if args["list"] == "market" and any(
        amount is not None for amount in track.values()
    ):
        raise misfit("The market list has no amounts. contracts and items do.")
    return track, list(untrack)


def _fit_names(track, untrack: list[int]) -> dict[int, str]:
    """The fits' names by id. A retired one can still be tracked from before, so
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
    return {pk: fit.name for pk, fit in fits.items()}


def _item_names(track, untrack: list[int]) -> dict[int, str]:
    asked = sorted({*track, *untrack})
    names = dict(
        EveType.objects.filter(
            pk__in=[i for i in asked if i < 2**63]
        ).values_list("pk", "name")
    )
    unknown = [i for i in asked if i not in names]
    if unknown:
        raise misfit(f"No item has these type ids: {_listed(unknown)}.")
    return names


def _save_row(user, kind: str, location, row_id: int, tracked, amount) -> None:
    """One row, through the function the hub's settings page saves with."""
    hub = location.location_id
    if kind != ITEMS:
        site_calls.call(
            user,
            ENDPOINTS[kind],
            location_id=hub,
            fitting_id=row_id,
            # No amount: the one already set is kept, or 1.
            payload=ContractTrackedRequest(tracked=tracked, quantity=amount),
        )
    elif tracked:
        site_calls.call(
            user,
            post_item_expectation,
            location_id=hub,
            payload=ItemExpectationRequest(type_id=row_id, quantity=amount),
        )
    else:
        site_calls.call(
            user, delete_item_expectation, location_id=hub, type_id=row_id
        )


def _plan_tracking(user, args: dict) -> Plan:
    kind = args["list"]
    model = MODELS[kind]
    track, untrack = _asked(args)
    names = (_item_names if kind == ITEMS else _fit_names)(track, untrack)
    asked = sorted(names)
    column = "item_id" if kind == ITEMS else "fitting_id"
    location = EveLocation.objects.filter(
        location_id=args["location_id"]
    ).first()
    if location is None:
        raise misfit("There is no hub with that location_id.")

    def tracked() -> dict[int, int]:
        return dict(
            model.objects.filter(
                location=location, **{f"{column}__in": asked}
            ).values_list(column, "quantity")
        )

    def words(amounts: dict[int, int]) -> str:
        kept = (
            f"{i} (keep {amounts[i]})" if amounts[i] > 1 else str(i)
            for i in sorted(amounts)
        )
        return (
            f"tracked: {_listed(kept)}; "
            f"not tracked: {_listed(i for i in asked if i not in amounts)}"
        )

    before = tracked()
    after = {i: n for i, n in before.items() if i not in untrack}
    after.update({i: n or before.get(i, 1) for i, n in track.items()})
    adds = [i for i in track if i not in before]
    changes = [i for i in track if i in before and after[i] != before[i]]
    removes = [i for i in untrack if i in before]

    def save():
        with transaction.atomic():
            for row_id in (*adds, *changes, *removes):
                _save_row(
                    user,
                    kind,
                    location,
                    row_id,
                    row_id in track,
                    track.get(row_id),
                )

    def shows_amount(row_id: int) -> bool:
        return kind != "market" and row_id in after

    def rows(ids) -> list[dict]:
        id_key, name_key = (
            ("type_id", "item_name")
            if kind == ITEMS
            else ("fitting_id", "fitting_name")
        )
        return [
            {
                id_key: i,
                name_key: names[i],
                **({"keep": after[i]} if shows_amount(i) else {}),
            }
            for i in ids
        ]

    about = {
        "adds": rows(adds),
        "changes": rows(changes),
        "removes": rows(removes),
        "already_so": rows(
            i for i in asked if i not in {*adds, *changes, *removes}
        ),
    }
    unusual = []
    if adds and kind != ITEMS:
        offered = _offered(kind, location)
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
        target=f"{'Items' if kind == ITEMS else 'Fits in ' + kind} tracking at {location.location_name}",
        before=words(before),
        after=words(after),
        save=save,
        now=lambda: words(tracked()),
        about=about,
        old={"tracked": sorted(before)},
    )


MARKET_TOOLS = (
    ChangeTool(
        "change_market_tracking",
        AgentArea.MARKET,
        "Change what a hub keeps in stock and how many, many at once: all "
        "are saved or none. contracts tracks finished ships on contract; "
        "market tracks a fit's hull and modules on sell orders; items tracks "
        "single items on sell orders. get_market, sections tracked and "
        "not_tracked, has the fitting ids. Items go by EVE type id.",
        {
            "location_id": whole_id("The hub, from get_market."),
            "list": choice_of("Which tracking to change.", TRACKING),
            "track": text(
                "Ids to track, with commas between. For contracts and items, "
                "id:amount says how many to keep, such as 343:45 (no "
                "comma in the amount); without it the amount stays, or is 1. "
                "At most "
                f"{MOST_ROWS} in track and untrack together.",
                1000,
            ),
            "untrack": text(
                "Ids to stop tracking, with commas between.", 1000
            ),
        },
        ("location_id", "list"),
        "list",
        TRACKING,
        _plan_tracking,
        ("location_id", "list"),
    ),
)
