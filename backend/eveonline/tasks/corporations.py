import logging

from app.celery import app
from eveonline.helpers.corporations import (
    SCOPE_CORPORATION_BLUEPRINTS,
    SCOPE_CORPORATION_CONTRACTS,
    SCOPE_CORPORATION_INDUSTRY_JOBS,
    SCOPE_CORPORATION_MEMBERSHIP,
    SCOPE_CORPORATION_WALLET,
    refresh_alliance_executors as refresh_executors_from_esi,
    resolve_directors_by_scope,
    sync_alliance_corporations_from_esi,
    update_corporation_blueprints as refresh_corporation_blueprints,
    update_corporation_contracts as refresh_corporation_contracts,
    update_corporation_industry_jobs as refresh_corporation_industry_jobs,
    update_corporation_members_and_roles as refresh_corporation_members_and_roles,
    update_corporation_populate as refresh_corporation_populate,
    update_corporation_wallet_journal as refresh_corporation_wallet_journal,
)
from eveonline.helpers.alliances import member_corporations
from eveonline.helpers.standings import (
    SCOPE_CORPORATION_STANDINGS,
    update_corporation_standings,
)
from eveonline.helpers.corporations import projects
from eveonline.helpers.corporations.discord_bot import (
    refresh_bot_invite,
    release_guild,
)
from eveonline.helpers.corporations.discord_invite import (
    recheck_discord_invite,
)
from eveonline.models import EveCharacter, EveCorporation
from eveonline.utils import get_esi_downtime_countdown

logger = logging.getLogger(__name__)


@app.task
def update_corporations():
    """Queue update_corporation for each allied corporation, and each
    corporation whose exits are tracked (#3198)."""
    corporation_ids = [c.corporation_id for c in member_corporations()]
    corporation_ids += [
        corporation_id
        for corporation_id in EveCorporation.objects.filter(
            track_exits=True
        ).values_list("corporation_id", flat=True)
        if corporation_id not in corporation_ids
    ]
    for corporation_id in corporation_ids:
        update_corporation.apply_async(args=[corporation_id])


@app.task
def sync_corporations_projects():
    """Queue a projects sync for each allied corporation."""
    for corporation_id in member_corporations().values_list(
        "corporation_id", flat=True
    ):
        sync_corporation_projects.apply_async(args=[corporation_id])


@app.task(exclusive=60 * 60, expires=6 * 60 * 60)
def check_corporation_discord_invites():
    """Ask Discord about every corporation's invite, so the page stops
    showing ones that expired or were deleted."""
    corporations = EveCorporation.objects.exclude(discord_invite_url="")
    dead = 0
    for corporation in corporations:
        if recheck_discord_invite(corporation) == (
            EveCorporation.DISCORD_INVITE_DEAD
        ):
            dead += 1
    logger.info("Checked corporation Discord invites, %s dead", dead)
    return dead


@app.task(expires=10 * 60)
def refresh_corporation_discord_bot(corporation_id: int):
    """Set up or renew one corporation's bot invite. Queued when the CEO or
    a director connects the bot, and waited on by their Settings tab."""
    corporation = (
        EveCorporation.objects.select_related("discord_guild")
        .filter(corporation_id=corporation_id)
        .first()
    )
    if corporation is None:
        return None
    return refresh_bot_invite(corporation)


@app.task(exclusive=60 * 60, expires=3 * 60 * 60)
def refresh_corporation_discord_bots():
    """Renew bot invites with under three days left and replace any the
    server deleted. Usually one invite check per corporation; a new invite
    every four days or so."""
    corporations = (
        EveCorporation.objects.exclude(discord_bot_status="")
        .filter(discord_guild__isnull=False)
        .select_related("discord_guild")
    )
    statuses = {}
    for corporation in corporations:
        status = refresh_bot_invite(corporation)
        statuses[status or "unchanged"] = (
            statuses.get(status or "unchanged", 0) + 1
        )
    logger.info("Refreshed corporation Discord bot invites: %s", statuses)
    return statuses


@app.task
def release_corporation_discord_guild(guild_id: int, invite_code: str = ""):
    """After a corporation or a tribe disconnects the bot: revoke its invite,
    and leave the server unless another corporation uses it."""
    return release_guild(guild_id, invite_code)


@app.task(rate_limit="20/m")
def sync_corporation_projects(corporation_id):
    """Mirror one corporation's in-game projects and their contributors."""
    status = projects.sync_corporation_projects(corporation_id)
    logger.info("Corporation %s projects sync: %s", corporation_id, status)
    return status


@app.task
def sync_alliance_corporations():
    """
    For each EveAlliance, fetch corporation IDs from ESI, get_or_create
    EveCorporation for each, and populate new ones. Returns number created.
    """
    total_created = sync_alliance_corporations_from_esi()
    logger.info(
        "sync_alliance_corporations complete: %d new corporations created",
        total_created,
    )
    return total_created


@app.task
def refresh_alliance_executors():
    """Store FL33T's and BUILD's executor corporations from ESI (daily)."""
    refreshed = refresh_executors_from_esi()
    logger.info("refresh_alliance_executors: %d alliances", refreshed)
    return refreshed


@app.task(rate_limit="10/m")
def update_corporation(corporation_id):
    """Update a corporation's public info and, when a director has scope, members/roles, contracts, industry jobs."""
    corporation = EveCorporation.objects.filter(
        corporation_id=corporation_id
    ).first()
    if not corporation:
        logger.warning("Corporation %s not found", corporation_id)
        return
    logger.info(
        "Updating corporation %s (%s)",
        corporation.name or corporation_id,
        corporation_id,
    )
    refresh_corporation_populate(corporation_id)
    corporation = (
        EveCorporation.objects.filter(corporation_id=corporation_id)
        .select_related("ceo")
        .prefetch_related("directors")
        .first()
    )
    if not corporation:
        return

    directors = resolve_directors_by_scope(
        corporation,
        [
            SCOPE_CORPORATION_MEMBERSHIP,
            SCOPE_CORPORATION_CONTRACTS,
            SCOPE_CORPORATION_INDUSTRY_JOBS,
            SCOPE_CORPORATION_BLUEPRINTS,
            SCOPE_CORPORATION_WALLET,
            SCOPE_CORPORATION_STANDINGS,
        ],
    )
    if directors[tuple(SCOPE_CORPORATION_MEMBERSHIP)] and (
        corporation.track_exits
        or (
            corporation.active
            and corporation.type in ["alliance", "associate"]
        )
    ):
        refresh_corporation_members_and_roles(corporation_id)
    if directors[tuple(SCOPE_CORPORATION_CONTRACTS)]:
        refresh_corporation_contracts(corporation_id)
    if directors[tuple(SCOPE_CORPORATION_INDUSTRY_JOBS)]:
        refresh_corporation_industry_jobs(corporation_id)
    if directors[tuple(SCOPE_CORPORATION_BLUEPRINTS)]:
        refresh_corporation_blueprints(corporation_id)
    if directors[tuple(SCOPE_CORPORATION_WALLET)]:
        refresh_corporation_wallet_journal(corporation_id)
    standings_director = directors[tuple(SCOPE_CORPORATION_STANDINGS)]
    if standings_director:
        update_corporation_standings(corporation, standings_director)


# A CEO's or director's "Refresh now" reads one corporation at most once per
# window (#3244).
MANUAL_REFRESH_COOLDOWN = 10 * 60


@app.task(cooldown=MANUAL_REFRESH_COOLDOWN)
def refresh_corporation_on_request(corporation_id):
    """Run update_corporation for one corporation now, at most once per
    MANUAL_REFRESH_COOLDOWN. Its own task, so clicks don't queue behind or
    hold up the hourly fan-out, and admin or override refreshes of
    update_corporation never hit this cooldown."""
    update_corporation(corporation_id)


@app.task
def refresh_corporation_profile_stats(corporation_id=None):
    """Recompute cached public profile stats for one or all allied corps."""
    # Imported here to keep task module import light for Celery autodiscovery.
    from eveonline.helpers.corporations.stats_cache import (  # pylint: disable=import-outside-toplevel
        refresh_corporation_stats,
    )

    from eveonline.helpers.corporations.kills import (  # pylint: disable=import-outside-toplevel
        RecentKills,
    )
    from eveonline.helpers.corporations.typical_month import (  # pylint: disable=import-outside-toplevel
        FULL_MONTHS,
    )

    corporations = EveCorporation.objects.all()
    if corporation_id is not None:
        corporations = corporations.filter(corporation_id=corporation_id)
    else:
        corporations = member_corporations()
    corporations = list(corporations)
    # One pass over recent killmails for every character involved, instead
    # of one per corporation.
    kills = RecentKills(
        EveCharacter.objects.filter(
            corporation_id__in=[c.corporation_id for c in corporations]
        ).values_list("character_id", flat=True),
        months=FULL_MONTHS,
    )
    refreshed = 0
    for corporation in corporations:
        try:
            refresh_corporation_stats(corporation, kills)
            refreshed += 1
        except Exception:  # pylint: disable=broad-exception-caught
            logger.exception(
                "Failed to refresh profile stats for corporation %s",
                corporation.corporation_id,
            )
    return refreshed


@app.task(expires=5 * 60, exclusive=5 * 60)
def sync_freight_contracts() -> int:
    """Refresh the freight corporation's contracts every 5 minutes.

    Freight reads EveCorporationContract for this one corporation; the
    hourly update_corporation fan-out is too slow for pilots waiting on a
    courier. ESI caches corporation contracts for 5 minutes, so a faster
    poll would only read the cache.
    """
    # pylint: disable=import-outside-toplevel
    from freight.models import freight_corporation_id

    if get_esi_downtime_countdown() > 0:
        return 0
    synced = refresh_corporation_contracts(freight_corporation_id()) or 0
    # Store the issuers' names here, so the contracts page never calls ESI
    # (#3511). Contracts synced earlier without one are named too.
    # pylint: disable-next=import-outside-toplevel
    from freight.helpers.issuer_names import fill_issuer_names

    try:
        fill_issuer_names()
    except Exception:  # pylint: disable=broad-exception-caught
        logger.exception("Naming freight contract issuers failed")
    if synced:
        # pylint: disable-next=import-outside-toplevel
        from freight.tasks import announce_new_freight_contracts

        announce_new_freight_contracts.delay()
    return synced
