"""Shared pieces of the freeform freight endpoints."""

from freight.endpoints.schemas import (
    FreightQuoteCorporation,
    FreightQuoteBreakdown,
    FreightQuoteDiscount,
    FreightQuoteLeg,
    FreightQuotePlace,
    FreightQuoteResponse,
    FreightSystemResponse,
)
from freight.helpers.freeform import FreightQuote
from freight.models import FreightSystem


def system_schema(system: FreightSystem) -> FreightSystemResponse:
    return FreightSystemResponse(
        solar_system_id=system.solar_system_id,
        name=system.name,
        security=system.security,
        region_name=system.region_name,
        is_hub=system.source == FreightSystem.Source.HUB,
        is_highsec=system.is_highsec,
    )


def _system_names(result: FreightQuote) -> dict[int, str]:
    names = {}
    if result.path is not None:
        for system in result.path.systems():
            names[system.solar_system_id] = system.name
    for system in FreightSystem.objects.filter(
        solar_system_id__in=[
            result.origin.solar_system_id,
            result.destination.solar_system_id,
        ]
    ):
        names.setdefault(system.solar_system_id, system.name)
    return names


def quote_schema(result: FreightQuote) -> FreightQuoteResponse:
    names = _system_names(result)

    def place(p):
        return FreightQuotePlace(
            location_id=p.location_id,
            name=p.name,
            solar_system_id=p.solar_system_id,
            solar_system_name=names.get(p.solar_system_id, ""),
        )

    path = result.path
    legs = [
        FreightQuoteLeg(
            from_system_id=leg.origin.solar_system_id,
            from_system_name=leg.origin.name,
            to_system_id=leg.destination.solar_system_id,
            to_system_name=leg.destination.name,
            security=leg.destination.security,
            ly=round(leg.ly, 2),
        )
        for leg in (path.legs if path else [])
    ]
    return FreightQuoteResponse(
        kind=result.kind,
        service=result.service,
        corporation=(
            FreightQuoteCorporation(
                corporation_id=result.corporation.corporation_id,
                name=result.corporation.name,
                ticker=result.corporation.ticker,
            )
            if result.corporation is not None
            else None
        ),
        express=result.express,
        urgent=result.urgent,
        contract_title=result.contract_title,
        discount=(
            FreightQuoteDiscount(
                code=result.discount.code,
                error=result.discount.error,
                percent=result.discount.percent,
                amount=result.discount.amount,
                last_day=result.discount.last_day,
            )
            if result.discount is not None
            else None
        ),
        route_id=result.route_id,
        origin=place(result.origin),
        destination=place(result.destination),
        m3=result.m3,
        collateral=result.collateral,
        reward=result.reward,
        isk_per_m3=result.isk_per_m3,
        total_ly=round(path.total_ly, 2) if path else 0,
        cynos=path.cynos if path else 0,
        highsec_gates=path.highsec_gates if path else 0,
        path=legs,
        breakdown=FreightQuoteBreakdown(**result.breakdown),
        pushx_estimate=result.pushx_estimate,
        savings_pct=result.savings_pct,
        blackfrog_estimate=result.blackfrog_estimate,
        show_savings=result.show_savings,
        isotope_price=result.isotope_price,
        fuel_per_ly=result.fuel_per_ly,
        return_ly=round(result.return_ly, 2),
        max_m3=result.max_m3,
        max_collateral=result.max_collateral,
        expiration_days=result.expiration_days,
        days_to_complete=result.days_to_complete,
    )
