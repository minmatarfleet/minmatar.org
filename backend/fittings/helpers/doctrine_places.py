"""Where each doctrine is flown from, as one viewer may know it.

A place's name is left out for a viewer who may not see it
(structures.stagings), so no page can show it by mistake."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from fittings.models import EveDoctrine
from structures.stagings import ViewerStagings

PlaceKind = Literal["deployed", "home"]


@dataclass
class DoctrinePlace:
    """A place and the doctrines listed under it."""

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
    """The doctrines by place: each deployment, then home. A doctrine flown
    from several places is under each of them, and one flown from none that
    this viewer may know about is under home."""
    deployments = [_named("deployed", row) for row in stagings.deployments]
    unnamed = DoctrinePlace(kind="deployed")
    home = (
        _named("home", stagings.home)
        if stagings.home
        else DoctrinePlace(kind="home")
    )
    unnamed_ids = stagings.deployed_ids - {
        place.location_id for place in deployments
    }
    for doctrine in doctrines:
        ids = {location.location_id for location in doctrine.locations.all()}
        places = [place for place in deployments if place.location_id in ids]
        if ids & unnamed_ids:
            places.append(unnamed)
        if home.location_id in ids or not places:
            places.append(home)
        for place in places:
            place.doctrines.append(doctrine)
    return [
        place for place in (*deployments, unnamed, home) if place.doctrines
    ]
