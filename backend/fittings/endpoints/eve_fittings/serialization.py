from fittings.endpoints.eve_fittings.schemas import (
    FittingResponse,
    RefitResponse,
)
from fittings.models import (
    FITTING_AREAS,
    FITTING_STYLES,
    EveFitting,
    EveFittingRefit,
    FittingTag,
)


def make_refit_response(refit: EveFittingRefit) -> RefitResponse:
    return RefitResponse(
        id=refit.id,
        name=refit.name,
        eft_format=refit.eft_format,
        description=refit.description or "",
        created_at=refit.created_at,
        updated_at=refit.updated_at,
    )


def _known_fitting_tags(slugs: list[str]) -> list[str]:
    allowed = {c.value for c in FittingTag}
    return [slug for slug in slugs if slug in allowed]


def make_fitting_response(fitting: EveFitting) -> FittingResponse:
    refits = [make_refit_response(refit) for refit in fitting.refits.all()]
    tags = _known_fitting_tags(fitting.tag_slugs())
    return FittingResponse(
        id=fitting.id,
        name=fitting.name,
        ship_id=fitting.ship_id,
        description=fitting.description,
        created_at=fitting.created_at,
        updated_at=fitting.updated_at,
        eft_format=fitting.eft_format,
        minimum_pod=fitting.minimum_pod,
        recommended_pod=fitting.recommended_pod,
        latest_version=fitting.latest_version,
        known_key=fitting.known_key or None,
        fleet_role=fitting.fleet_role or None,
        tags=tags,
        areas=[area for area in FITTING_AREAS if area in tags],
        style=next((s for s in FITTING_STYLES if s in tags), None),
        refits=refits,
    )
