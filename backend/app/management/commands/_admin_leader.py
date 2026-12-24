"""Seed the pilot who runs one corporation and one tribe group (#3844).

Lena Corvus is a director of the member corporation and a chief of Capitals /
Carriers, with no other right, so Admin lists those two in place of the ten
areas.
"""

from datetime import timedelta

from django.contrib.auth.models import User
from django.utils import timezone

from agent_access.models import (
    SCOPE_PILOT,
    AgentArea,
    AgentAreaSwitch,
    AgentGrant,
    AgentOAuthClient,
    AgentPilotSettings,
)
from discord.models import DiscordUser
from eveonline.models import EveCharacter, EveCorporation
from freight.models import EveFreightRoute
from manage_hub.assistant_requests import Ask, change_settings
from tech import testdata
from tribes.models import Tribe, TribeGroup, TribeGroupChief

LEADER_ID = 3844
LEADER_CHARACTER_ID = 2113844
CARRIERS_GROUP_ID = 3844


def seed_admin_leader(corp: EveCorporation, tribe_id: int) -> User:
    user = User.objects.create(id=LEADER_ID, username="LenaCorvus")
    DiscordUser.objects.create(
        id=900000000000000000 + user.id,
        user=user,
        discord_tag=f"{user.username}#0",
    )
    character = EveCharacter.objects.create(
        character_id=LEADER_CHARACTER_ID, character_name="Lena Corvus"
    )
    testdata.setup_char(character, corp, user)
    character.save()
    testdata.set_primary_character(user, character)
    corp.directors.add(character)
    group = TribeGroup.objects.create(
        id=CARRIERS_GROUP_ID,
        tribe=Tribe.objects.get(id=tribe_id),
        name="Carriers",
    )
    TribeGroupChief.objects.create(tribe_group=group, user=user)
    return user


def seed_assistant_requests(asker: User) -> None:
    """A pilot's assistant asks for freight changes, three times: one request
    to approve, one to withdraw and one to look at. Superusers decide here,
    because the seeded site has no Freighters chief. They ask about the way
    back, so approving one leaves the prices the freight tests count on."""
    route = EveFreightRoute.objects.latest("pk")
    for step in range(1, 4):
        change_settings(
            asker,
            "Claude",
            [
                Ask(
                    "freight.route",
                    route.pk,
                    {
                        "isk_per_m3": route.isk_per_m3 + 50 * step,
                        "min_fee_millions": route.min_fee_millions + 5 * step,
                        "expiration_days": route.expiration_days + step,
                    },
                )
            ],
        )


def seed_ask_claude(connected: User) -> None:
    """Assistants may change freight and corporation settings, and one pilot
    has connected Claude. The other areas stay off, as on a new site."""
    AgentPilotSettings.objects.update_or_create(
        pk=1, defaults={"enabled": True}
    )
    for area in (AgentArea.FREIGHT, AgentArea.CORPORATIONS):
        AgentAreaSwitch.objects.update_or_create(
            area=area, defaults={"enabled": True, "changes": True}
        )
    AgentGrant.objects.create(
        user=connected,
        client=AgentOAuthClient.objects.create(
            client_id="e2e-claude",
            name="Claude",
            redirect_uris=["https://claude.ai/api/mcp/auth_callback"],
        ),
        scope=SCOPE_PILOT,
        expires_at=timezone.now() + timedelta(days=30),
    )
