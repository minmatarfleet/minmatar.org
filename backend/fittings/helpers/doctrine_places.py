"""Where each doctrine is flown from, as one viewer may know it.

A place's name is left out for a viewer who may not see it
(structures.stagings), so no page can show it by mistake."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from fittings.models import EveDoctrine
from structures.stagings import ViewerStagings

PlaceKind = Literal["deployed", "home", "elsewhere"]


@dataclass
class DoctrinePlace:
    """A place and the doctrines listed under it. ``elsewhere`` holds the
    doctrines flown from neither the home staging nor a deployment."""

    kind: PlaceKind
    name: str | None = None
    location_id: int | None = None
    doctrines: list[EveDoctrine] = field(default_factory=list)


def place_name(name: str | None) -> str | None:
    """ "Amamake - Keepstar" -> "Amamake": what pilots call it."""
    return (name or "").split(" - ")[0].strip() or None


def _named(kind: PlaceKind, row: dict) -> DoctrinePlace:
    return DoctrinePlace(
        kind=kind,
        name=place_name(row["short_name"] or row["name"]),
        location_id=row["location_id"],
    )


def doctrine_places(
    doctrines, stagings: ViewerStagings
) -> list[DoctrinePlace]:
    """The doctrines by place: each deployment, home, then the rest. A
    doctrine flown from several places is under the first of them only."""
    deployments = [_named("deployed", row) for row in stagings.deployments]
    unnamed = DoctrinePlace(kind="deployed")
    home = (
        _named("home", stagings.home)
        if stagings.home
        else DoctrinePlace(kind="home")
    )
    elsewhere = DoctrinePlace(kind="elsewhere")
    for doctrine in doctrines:
        ids = {location.location_id for location in doctrine.locations.all()}
        place = next(
            (place for place in deployments if place.location_id in ids), None
        )
        if place is None and ids & stagings.deployed_ids:
            place = unnamed
        if place is None and home.location_id in ids:
            place = home
        (place or elsewhere).doctrines.append(doctrine)
    return [
        place
        for place in (*deployments, unnamed, home, elsewhere)
        if place.doctrines
    ]
