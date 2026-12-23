"""Associates, and corporations on their way in, for their specs (#3791).

The admin answers the BUILD help category, so both requests wait in their
tasks. The first ticket has no Discord message, so acting on it posts nothing
to Discord. Everything here is invented.
"""

from datetime import timedelta

from django.contrib.auth.models import User
from django.utils import timezone

from applications.models import AssociateRequest
from eveonline.constants import MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID
from eveonline.models import EveAlliance, EveCorporation
from help_tickets.models import HelpRequestCategory, HelpTicket

# Corporation: (name, members, days since the site first saw it).
ASSOCIATES = {
    98003781: ("Harbour Freight Union", 64, 400),
    98003782: ("Amber Gas Works", 21, 200),
    98003783: ("Two Rifters", 2, 3),
}
# Corporation: (name, CEO's character id, CEO).
CORPORATIONS = {
    98003791: ("Boreal Foundry", 90003791, "Arda Vell"),
    98003792: ("Quiet Harbour Holdings", 90003792, "Tovi Karsk"),
}


def seed_associates(admin: User, ceos: list[User]) -> None:
    alliance, _ = EveAlliance.objects.get_or_create(
        alliance_id=MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID,
        defaults={"name": "Minmatar Fleet Associates"},
    )
    for corporation_id, (name, members, days) in ASSOCIATES.items():
        EveCorporation.objects.create(
            corporation_id=corporation_id,
            name=name,
            alliance=alliance,
            member_count=members,
        )
        EveCorporation.objects.filter(corporation_id=corporation_id).update(
            created_at=timezone.now() - timedelta(days=days)
        )
    category, _ = HelpRequestCategory.objects.get_or_create(
        code="build", defaults={"title": "Submit a corporation application"}
    )
    category.assignees.add(admin)
    for (
        message_id,
        ceo,
        (corporation_id, (name, character_id, ceo_name)),
    ) in zip((None, 1), ceos, CORPORATIONS.items()):
        ticket = HelpTicket.objects.create(
            category=category,
            opener=ceo,
            opener_discord_id=900000000000000000 + ceo.id,
            thread_id=1_100_000_000_000_000_000 + corporation_id,
            thread_name=f"build-{ceo_name.lower().replace(' ', '-')}",
            body=f"Bring {name} into Associates",
        )
        AssociateRequest.objects.create(
            corporation_id=corporation_id,
            corporation_name=name,
            member_count=4,
            user=ceo,
            ceo_character_id=character_id,
            ceo_name=ceo_name,
            structures_checked=True,
            ticket=ticket,
            ticket_message_id=message_id,
        )
