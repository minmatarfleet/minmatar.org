"""What each side promised in an agreement.

Two columns on an agreement, ``we_promised`` and ``they_promised``, each
``{"no_shooting": [target], "regions": [{"id", "name"}], "no_warmongering"}``.
What kind of agreement it is follows from what is in them: a non-aggression
pact, a non-interference pact, no warmongering, or several at once.
"""

from __future__ import annotations

from collections.abc import Iterable

from eveuniverse.models import EveRegion

EVERYTHING = "everything"
# What a side doesn't shoot, in the order the form shows it.
TARGETS = (
    EVERYTHING,
    "xl_structures",
    "l_structures",
    "m_structures",
    "drills",
    "pocos",
    "miners",
    "capitals",
)


def _promises(
    targets: set[str], regions: dict[int, str], no_warmongering: bool
) -> dict:
    if EVERYTHING in targets:
        targets = {EVERYTHING}
    return {
        "no_shooting": [t for t in TARGETS if t in targets],
        "regions": [
            {"id": region_id, "name": name}
            for region_id, name in sorted(
                regions.items(), key=lambda region: region[1].lower()
            )
        ],
        "no_warmongering": no_warmongering,
    }


def read_promises(typed) -> dict | None:
    """One side of the form as it is stored; None when a region isn't one.

    Everything covers the other targets, so they aren't kept beside it.
    """
    wanted = set(typed.region_ids)
    regions = dict(
        EveRegion.objects.filter(id__in=wanted).values_list("id", "name")
    )
    if wanted - regions.keys():
        return None
    return _promises(set(typed.no_shooting), regions, typed.no_warmongering)


def any_promised(promises: dict) -> bool:
    return any(promises.values())


def together(several: Iterable[dict | None]) -> dict:
    """Everything one side promised over several agreements."""
    found = [promises for promises in several if promises]
    return _promises(
        {target for p in found for target in p["no_shooting"]},
        {r["id"]: r["name"] for p in found for r in p["regions"]},
        any(p["no_warmongering"] for p in found),
    )
