"""PATCH /manage/settings - rates, stations, coordinators and on/off."""

from functools import partial

from authentication import AuthBearer
from app.errors import ErrorResponse
from buyback.endpoints.manage.common import (
    ManageSettings,
    SettingsPatchRequest,
    can_manage,
    coordinator_rows,
    forbidden,
    settings_schema,
)
from buyback.models import EveBuybackSettings
from django.db import transaction
from eveonline.models import EveCharacter, EveLocation
from manage_hub.changes import saving

PATH = "/manage/settings"
METHOD = "patch"
ROUTE_SPEC = {
    "summary": "Edit buyback rates, stations and coordinators",
    "auth": AuthBearer(),
    "response": {
        200: ManageSettings,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
}

RATE_FIELDS = ("ore_refine", "demand_jita_buy", "surplus_jita_buy")


class Refused(Exception):
    """Why nothing is saved: the status and the words for the page."""

    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


def _location(location_id: int) -> EveLocation:
    location = EveLocation.objects.filter(location_id=location_id).first()
    if location is None:
        raise Refused(404, "Location not found")
    return location


# Each plan is what the log says and the writes that do it. Nothing is written
# until all of it is known to be allowed.


def _plan_values(settings, payload):
    for field in ("active", *RATE_FIELDS):
        value = getattr(payload, field)
        if value is not None and value != getattr(settings, field):
            yield (
                f"{field} {getattr(settings, field)} -> {value}",
                [partial(setattr, settings, field, value)],
            )


def _plan_main_station(settings, payload):
    main, extras = settings.location, settings.extra_locations
    if payload.location_id is not None:
        location = _location(payload.location_id)
        if location == main:
            return
        writes = [partial(setattr, settings, "location", location)]
        if extras.filter(pk=location.pk).exists():
            # A further station becomes the main one: the two swap.
            writes.append(partial(extras.remove, location))
            if main:
                writes.append(partial(extras.add, main))
        yield f"location -> {location.location_name}", writes
    elif payload.clear_location and main:
        yield "location cleared", [
            partial(setattr, settings, "location", None)
        ]


def _plan_stations(settings, payload):
    main, extras = settings.location, settings.extra_locations
    if payload.add_location_id is not None:
        location = _location(payload.add_location_id)
        if main is None:
            yield (
                f"location -> {location.location_name}",
                [
                    partial(setattr, settings, "location", location),
                    partial(extras.remove, location),
                ],
            )
        elif location != main and not extras.filter(pk=location.pk).exists():
            yield (
                f"station added: {location.location_name}",
                [partial(extras.add, location)],
            )
    if payload.remove_location_id is not None:
        if main and payload.remove_location_id == main.location_id:
            raise Refused(400, "Make another station the main one first.")
        location = extras.filter(
            location_id=payload.remove_location_id
        ).first()
        if location is not None:
            yield (
                f"station removed: {location.location_name}",
                [partial(extras.remove, location)],
            )


def _plan_coordinators(settings, payload):
    names = {row.user_id: row.name for row in coordinator_rows(settings)}
    if payload.add_coordinator_character_id is not None:
        character = EveCharacter.objects.filter(
            character_id=payload.add_coordinator_character_id,
            user__isnull=False,
        ).first()
        if character is None:
            raise Refused(404, "That pilot hasn't signed in to the site.")
        if character.user_id not in names:
            yield (
                f"coordinator added: {character.character_name}",
                [partial(settings.coordinators.add, character.user_id)],
            )
    removed = payload.remove_coordinator_user_id
    if removed in names:
        yield (
            f"coordinator removed: {names[removed]}",
            [partial(settings.coordinators.remove, removed)],
        )


PLANS = (_plan_values, _plan_main_station, _plan_stations, _plan_coordinators)


def patch_manage_settings(request, payload: SettingsPatchRequest):
    if not can_manage(request.user):
        return forbidden()
    EveBuybackSettings.load()
    with transaction.atomic():
        # Locked, so two people's changes follow each other.
        settings = EveBuybackSettings.objects.select_for_update().get(pk=1)
        try:
            planned = [
                step for plan in PLANS for step in plan(settings, payload)
            ]
        except Refused as refused:
            return refused.status, ErrorResponse.new(refused.detail)
        if planned:
            summary = "; ".join(line for line, _ in planned)
            with saving(
                request.user, settings, f"Buyback settings: {summary}"
            ):
                for _, writes in planned:
                    for write in writes:
                        write()
                settings.save()
    return 200, settings_schema()
