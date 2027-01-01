"""Other corporations in a corporation's Discord setup (#4236).

A corporation sets up its own server. Its leaders can add corporations from
the alliance or the Associates, each with the role its members get:

- a leader of the added corporation accepts first. Someone who leads both
  adds it in one step;
- once accepted, its members get the role (discord.guild_roles), and count
  as corporation members for who can join and who left
  (discord.guild_access, discord.guild_departures);
- only its members: its directors and recruiters get no role of their own.

The server's corporation keeps every setting. The added one's own Discord
settings don't change, and it can have its own server.
"""

from django.db import IntegrityError, transaction
from django.utils import timezone

from discord.guild_roles import (
    MappingError,
    guild_owner,
    pick_role,
    queue_reconcile,
)
from discord.models import DiscordGuild, DiscordGuildCorporation
from eveonline.models import EveCorporation

# Each added corporation is one more query per pass.
MAX_ADDED = 20


def _leads(user, corporation: EveCorporation) -> bool:
    """The CEO or a director. Site teams can open every corporation's
    settings, but don't answer for it here."""
    # eveonline's permissions import groups, which imports discord.
    # pylint: disable-next=import-outside-toplevel
    from eveonline.helpers.corporations.permissions import (
        user_is_ceo,
        user_is_director,
    )

    return user_is_ceo(user, corporation) or user_is_director(
        user, corporation
    )


def _addable(guild: DiscordGuild, corporation: EveCorporation):
    # pylint: disable-next=import-outside-toplevel
    from eveonline.helpers.alliances import member_corporations

    return (
        member_corporations()
        .exclude(pk=corporation.pk)
        .exclude(added_to_guilds__guild=guild)
    )


def addable_corporations(
    guild: DiscordGuild, corporation: EveCorporation, user
) -> list[dict]:
    """What the pop-up offers, the ones this person leads first."""
    # pylint: disable-next=import-outside-toplevel
    from eveonline.helpers.characters.identity import owned_by_q

    addable = _addable(guild, corporation)
    led = set(
        addable.filter(
            owned_by_q(user.id, "ceo__") | owned_by_q(user.id, "directors__")
        ).values_list("pk", flat=True)
    )
    rows = [
        {**party(row), "leads": row.pk in led}
        for row in addable.order_by("name")
    ]
    return sorted(rows, key=lambda row: not row["leads"])


def add_corporation(
    guild: DiscordGuild,
    corporation: EveCorporation,
    added_id: int,
    role_id,
    user,
) -> DiscordGuildCorporation:
    """Add a corporation to this server's setup, and ask its CEO unless the
    person adding it leads it too."""
    if not guild.can_manage_roles or guild.roles_checked_at is None:
        raise MappingError("cannot_manage_roles")
    if guild.added_corporations.count() >= MAX_ADDED:
        raise MappingError("too_many_corporations")
    added = (
        _addable(guild, corporation)
        .select_related("alliance", "ceo__user", "ceo__token__user")
        .filter(corporation_id=added_id)
        .first()
    )
    if added is None:
        raise MappingError("corporation_not_available")
    role = pick_role(guild, role_id)
    if role is not None and (
        guild.role_mappings.filter(role_id=role).exists()
        or guild.added_corporations.filter(role_id=role).exists()
    ):
        raise MappingError("duplicate_role")
    leads = _leads(user, added)
    try:
        with transaction.atomic():
            row = DiscordGuildCorporation.objects.create(
                guild=guild,
                corporation=added,
                role_id=role,
                added_by=user,
                accepted_by=user if leads else None,
                accepted_at=timezone.now() if leads else None,
            )
    except IntegrityError as error:
        # Two people added it at the same moment.
        raise MappingError("corporation_not_available") from error
    if leads:
        transaction.on_commit(lambda: queue_reconcile(guild.pk))
    else:
        _ask_ceo(row, corporation)
    return row


def _ask_ceo(row: DiscordGuildCorporation, server_corporation) -> None:
    # pylint: disable-next=import-outside-toplevel
    from eveonline.helpers.corporations.permissions import ceo_user

    # pylint: disable-next=import-outside-toplevel
    from notifications.service import notify_user

    # pylint: disable-next=import-outside-toplevel
    from notifications.types.corporations import (
        DISCORD_ADDED_KEY,
        corporation_settings_url,
    )

    user = ceo_user(row.corporation)
    if user is None:
        # Any of its directors can still accept in Settings.
        return
    notify_user(
        user,
        DISCORD_ADDED_KEY,
        {
            "corporation": row.corporation.name,
            "from_corporation": server_corporation.name,
            "server": row.guild.name,
            "url": corporation_settings_url(row.corporation),
        },
        # Once a day at most, however often it is added and taken off.
        idempotency_key=(
            f"discord-added:{row.guild_id}:{row.corporation_id}"
            f":{timezone.now():%Y%m%d}:{user.pk}"
        ),
    )


def answer_offer(
    corporation: EveCorporation, offer_id: int, accept: bool, user
) -> DiscordGuildCorporation:
    """A leader of the added corporation accepts, or takes it off."""
    with transaction.atomic():
        row = (
            DiscordGuildCorporation.objects.select_for_update()
            .filter(
                pk=offer_id, corporation=corporation, accepted_at__isnull=True
            )
            .first()
        )
        if row is None:
            raise MappingError("offer_gone")
        if not accept:
            row.delete()
            return row
        row.accepted_by = user
        row.accepted_at = timezone.now()
        row.save(update_fields=["accepted_by", "accepted_at", "updated_at"])
    guild_pk = row.guild_id
    transaction.on_commit(lambda: queue_reconcile(guild_pk))
    return row


def party(corporation: EveCorporation) -> dict:
    return {
        "corporation_id": corporation.corporation_id,
        "name": corporation.name,
        "ticker": corporation.ticker or "",
    }


def added_payload(guild: DiscordGuild | None) -> list[dict]:
    """The added corporations on this server, for the Settings form."""
    if guild is None:
        return []
    return [
        {
            **party(row.corporation),
            "role_id": str(row.role_id) if row.role_id else None,
            "problem": row.problem or None,
            "accepted": row.accepted_at is not None,
        }
        for row in guild.added_corporations.select_related("corporation")
    ]


def offers_payload(corporation: EveCorporation) -> list[dict]:
    """Servers this corporation was added to and hasn't answered."""
    offers = []
    for row in DiscordGuildCorporation.objects.filter(
        corporation=corporation, accepted_at__isnull=True
    ).select_related("guild"):
        owned = guild_owner(row.guild)
        if owned is None or owned[0] != "corporation":
            continue
        names = {
            str(role.get("id")): role.get("name")
            for role in row.guild.roles or []
        }
        offers.append(
            {
                "id": row.pk,
                "guild_name": row.guild.name,
                "role_name": names.get(str(row.role_id)),
                "from_corporation": party(owned[1]),
            }
        )
    return offers
