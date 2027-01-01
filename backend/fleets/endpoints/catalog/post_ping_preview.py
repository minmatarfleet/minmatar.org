"""POST /ping-preview — the start ping the fleet form's details would send."""

from django.utils import timezone

from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.helpers.characters import user_primary_character
from fittings.helpers.doctrine_variants import variant_for_fleet
from fittings.models import EveDoctrine
from groups.helpers.feature_access import require_feature

from fleets.endpoints.schemas import (
    FleetPingPreviewRequest,
    FleetPingPreviewResponse,
)
from fleets.helpers.ally_fleets import resolve_host_campaign
from fleets.helpers.fleet_location import resolve_scheduled_fleet_location
from fleets.helpers.schedule_fleet import (
    resolve_campaign,
    resolve_host_group,
)
from fleets.helpers.start_ping import build_start_ping
from fleets.helpers.start_ping_router import rule_names
from fleets.helpers.voice_channels import ping_voice
from fleets.helpers.voice_options import (
    resolve_fleet_voice,
    resolve_voice_option,
)
from fleets.models import EveFleet, EveFleetAudience

PATH = "/ping-preview"
METHOD = "post"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {
        200: FleetPingPreviewResponse,
        400: ErrorResponse,
        403: ErrorResponse,
    },
    "description": (
        "The Discord start ping for these fleet details, built by the same "
        "code as the real ping (a group fleet: the group's channel and "
        "role). channel_name is null when there is no channel to ping. "
        "Needs fleets.create, or, with host_group_id, the group's fleet "
        "publishing right, or, with host_campaign_id, a campaign role that "
        "edits fleets (the campaign's ally fleet audience)."
    ),
}

FLEET_TYPE_LABELS = dict(EveFleet.fleet_types)


def _preview_voice(payload):
    """The ping's (voice line, url) for the form's voice. A preview never
    fails on it: an unknown channel or option previews without one."""
    voice = resolve_fleet_voice(payload)
    if isinstance(voice, tuple):
        option = resolve_voice_option(payload.voice_option_id)
        if isinstance(option, tuple):
            return None, None
        voice = {"voice_option": option}
    return ping_voice(EveFleet(**voice))


def _previewed_fleet(payload: FleetPingPreviewRequest, **fields) -> EveFleet:
    """The unsaved fleet the form describes, for channel matching."""
    return EveFleet(
        type=payload.type.value,
        status="pending",
        start_time=timezone.now(),
        **fields,
    )


def _ally_fleet_preview(request, payload: FleetPingPreviewRequest):
    """An allied fleet's start ping as the campaign's Discord channels and
    the allies' servers get it (``campaign_ping_payload``). channel_name is
    the alliance channel it also pings, if the campaign picked one;
    has_channel is false when it would ping nowhere at all."""
    # pylint: disable-next=import-outside-toplevel
    from campaigns.services import discord_posts

    campaign = resolve_host_campaign(request.user, payload.host_campaign_id)
    if isinstance(campaign, tuple):
        return campaign
    location = resolve_scheduled_fleet_location(payload.location_id)
    fleet_type = payload.type.value
    ping = discord_posts.campaign_ping_payload(
        campaign,
        fleet_id=0,
        fleet_type=FLEET_TYPE_LABELS.get(fleet_type, fleet_type),
        location_name=(
            None if isinstance(location, tuple) else location.location_name
        ),
        fc=user_primary_character(request.user),
        alt=None,
        description=payload.description,
        objective=payload.objective,
        voice=_preview_voice(payload),
        relay=True,
    )
    audience = campaign.ally_fleet_audience
    channel = audience.discord_channel_id if audience else None
    registered = rule_names(
        _previewed_fleet(payload, campaign=campaign, ally_fleet=True),
        commander=user_primary_character(request.user),
        already=(channel,),
    )
    return FleetPingPreviewResponse(
        channel_name=audience.discord_channel_name if channel else None,
        has_channel=bool(channel or registered),
        payload=ping,
        also_posted_to=registered,
    )


def post_ping_preview(request, payload: FleetPingPreviewRequest):
    host_group = None
    audience = None
    if payload.host_campaign_id:
        return _ally_fleet_preview(request, payload)
    if payload.host_group_id:
        host_group = resolve_host_group(request.user, payload.host_group_id)
        if isinstance(host_group, tuple):
            return host_group
    else:
        denied = require_feature(request.user, "fleets.create")
        if denied:
            return denied
        if payload.audience_id:
            audience = EveFleetAudience.objects.filter(
                id=payload.audience_id
            ).first()
            if audience is None:
                return 400, ErrorResponse.new("Audience does not exist")

    location = resolve_scheduled_fleet_location(payload.location_id)
    if isinstance(location, tuple):
        location = None

    voice = _preview_voice(payload)
    fleet_type = payload.type.value
    previewed = EveFleet(
        doctrine=EveDoctrine.objects.filter(pk=payload.doctrine_id).first()
    )
    previewed.doctrine_variant = variant_for_fleet(
        previewed.doctrine, location, payload.doctrine_variant
    )
    ping = build_start_ping(
        fleet_id=0,
        fleet_type_label=FLEET_TYPE_LABELS.get(fleet_type, fleet_type),
        location_name=location.location_name if location else None,
        audience=audience,
        host_group=host_group,
        fc_character=user_primary_character(request.user),
        description=payload.description,
        objective=payload.objective,
        voice=voice,
        doctrine=previewed.doctrine,
        variant=previewed.variant,
    )
    if ping is None:
        return 400, ErrorResponse.new("Pick an audience or a tribe group")

    channel_name = ping.channel_name
    also_posted_to = []
    # As for the voice: a campaign the fleet couldn't take previews without one.
    campaign = resolve_campaign(payload.campaign_id, request.user)
    if isinstance(campaign, tuple):
        campaign = None
    if host_group is not None and ping.channel_id:
        # pylint: disable=import-outside-toplevel
        from tribes.helpers.discord_channels import channel_name as lookup
        from tribes.helpers.fleet_post_destinations import (
            forwarding_follows,
        )

        channel_name = lookup(ping.channel_id)
        # Only a fleet open to the alliance reaches corporation channels.
        if payload.open_to_alliance:
            also_posted_to = sorted(
                follow.corporation.name
                for follow in forwarding_follows(host_group)
            )
    registered = rule_names(
        _previewed_fleet(
            payload,
            audience=audience,
            host_group=host_group,
            open_to_alliance=payload.open_to_alliance,
            campaign=campaign,
        ),
        commander=user_primary_character(request.user),
        already=(ping.channel_id,),
    )
    return FleetPingPreviewResponse(
        channel_name=channel_name if ping.channel_id else None,
        has_channel=ping.channel_id is not None or bool(registered),
        payload=ping.payload,
        also_posted_to=sorted({*also_posted_to, *registered}),
    )
