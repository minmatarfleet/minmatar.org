import logging

from django.core.cache import cache
from django.db.models import F, Q
from django.utils import timezone
from celery import chord, group

from app.celery import app
from buyback.helpers.accepted_items import get_active_accepted_type_ids
from eveonline.client import EsiClient
from eveonline.models import (
    EveCharacterContract,
    EveCorporationContract,
    EveLocation,
)
from industry.helpers.lp_catalog import lp_market_history_type_ids
from market.helpers import (
    clear_structure_sell_orders_for_location,
    create_or_update_contract,
    create_or_update_contract_from_db_contract,
    fetch_and_update_market_location_prices,
    get_character_with_structure_markets_scope,
    known_contract_issuer_ids,
    name_finished_contracts,
    process_structure_sell_orders_page,
    update_completed_contracts,
    update_expired_contracts,
    update_region_market_history_for_type,
)
from market.helpers import eve_market_prices
from market.helpers.contract_items import fetch_and_match_contract_items
from market.helpers.health_snapshot import (
    record_contract_health_snapshots,
    record_sell_order_health_snapshots,
)
from market.helpers.attributed_orders import (
    allied_corporation_ids_for_order_sync,
    character_ids_for_attributed_order_sync,
    sync_character_orders,
    sync_corporation_orders,
)
from market.helpers.order_book_sync import (
    sync_order_book_for_location,
)
from market.helpers.seeding.refresh import refresh_seeding
from market.models import (
    EveMarketContract,
    EveMarketContractError,
    EveMarketItemOrder,
    ShipOrder,
)
from market.ship_orders.follow import follow_orders
from market.ship_orders.messages import tell_suppliers
from market.sourcing.follow import follow_claims
from market.sourcing.recommend import refresh_recommendations

logger = logging.getLogger(__name__)

# Global item-fetch pacing (Celery rate_limit is per-process; prod has multiple
# market workers). Staggered countdown keeps ~10/m cluster-wide.
CONTRACT_ITEMS_FETCH_CAP = 60
CONTRACT_ITEMS_FETCH_INTERVAL_SECONDS = 6
CONTRACT_ITEMS_SCHEDULE_CACHE_TTL = 3600


@app.task(expires=110 * 60)
def update_eve_market_prices():
    """Refresh CCP's average and adjusted prices from ESI."""
    return eve_market_prices.update_eve_market_prices()


@app.task()
def run_fitting_buy_jita_check_task(check_id: int):
    # pylint: disable=import-outside-toplevel
    from market.helpers.fitting_buy_check import run_fitting_buy_jita_check

    run_fitting_buy_jita_check(check_id)


@app.task()
def expire_unknown_eve_market_contracts():
    """
    Mark outstanding market contracts as expired when the issuer is not
    a known alliance character or corporation (or public).
    """
    known = known_contract_issuer_ids()
    updated = (
        EveMarketContract.objects.filter(status="outstanding")
        .exclude(
            Q(issuer_external_id__in=known)
            | Q(issuer_external_id__isnull=True)
        )
        .update(status="expired")
    )
    logger.info("Expired %s market contracts with unknown issuers", updated)


@app.task()
def clear_structure_sell_orders_for_location_task(
    location_id: int, task_uid: str
) -> int:
    """Celery task: delete sell orders for a structure that were not imported by task_uid."""
    return clear_structure_sell_orders_for_location(location_id, task_uid)


@app.task()
def process_structure_sell_orders_page_task(
    character_id: int, location_id: int, page: int, task_uid: str
) -> tuple[int, int]:
    """Celery task: fetch one page of structure market orders and insert sell orders."""
    orders_created, total_volume = process_structure_sell_orders_page(
        character_id, location_id, page, task_uid
    )
    logger.info(
        "Structure sell orders page task complete: location_id=%s page=%s "
        "orders_created=%s total_volume=%s",
        location_id,
        page,
        orders_created,
        total_volume,
    )
    return orders_created, total_volume


@app.task()
def fetch_market_location_prices():
    """
    For each prices-active location, fetch market orders from ESI (structure
    or region API per location.is_structure), compute lowest sell / highest
    buy (station-range) / split per item, and update EveMarketItemLocationPrice.
    Does not touch EveMarketItemOrder.

    Uses prices_active (not market_active) so baseline stations like Jita are
    synced for appraisals without enabling alliance market sell-order flows.
    """
    locations_list = list(EveLocation.objects.filter(prices_active=True))
    has_structure = any(loc.is_structure for loc in locations_list)
    character_id = (
        get_character_with_structure_markets_scope() if has_structure else None
    )
    if has_structure and not character_id:
        logger.warning(
            "No character with structure market scope; structure locations will be skipped"
        )
    total = 0
    for location in locations_list:
        try:
            n = fetch_and_update_market_location_prices(
                character_id, location.location_id
            )
            total += n
        except Exception as e:
            logger.exception(
                "Failed to update location prices for %s: %s",
                location.location_name,
                e,
            )
    logger.info(
        "fetch_market_location_prices complete: %s location(s), %s price row(s)",
        len(locations_list),
        total,
    )


@app.task()
def fetch_market_location_prices_for_type(type_id: int) -> int:
    """
    For each prices-active location, fetch market orders for the given type_id
    from ESI and update EveMarketItemLocationPrice for that item at that location.
    Returns total price rows updated.
    """
    logger.info(
        "fetch_market_location_prices_for_type type_id=%s — starting",
        type_id,
    )
    locations_list = list(EveLocation.objects.filter(prices_active=True))
    if not locations_list:
        logger.info(
            "fetch_market_location_prices_for_type type_id=%s — no prices-active locations, skipping",
            type_id,
        )
        return 0
    logger.info(
        "fetch_market_location_prices_for_type type_id=%s — loaded %s prices-active location(s): %s",
        type_id,
        len(locations_list),
        [
            f"{loc.location_id}({loc.location_name}, structure={loc.is_structure})"
            for loc in locations_list
        ],
    )
    has_structure = any(loc.is_structure for loc in locations_list)
    character_id = (
        get_character_with_structure_markets_scope() if has_structure else None
    )
    logger.info(
        "fetch_market_location_prices_for_type type_id=%s — has_structure=%s character_id=%s",
        type_id,
        has_structure,
        character_id,
    )
    if has_structure and not character_id:
        logger.warning(
            "fetch_market_location_prices_for_type type_id=%s — no character with structure scope; structure locations will be skipped",
            type_id,
        )
    total = 0
    for idx, location in enumerate(locations_list):
        logger.info(
            "fetch_market_location_prices_for_type type_id=%s — processing location %s/%s location_id=%s %s",
            type_id,
            idx + 1,
            len(locations_list),
            location.location_id,
            location.location_name,
        )
        try:
            n = fetch_and_update_market_location_prices(
                character_id, location.location_id, type_id=type_id
            )
            total += n
            logger.info(
                "fetch_market_location_prices_for_type type_id=%s location_id=%s — updated %s price row(s)",
                type_id,
                location.location_id,
                n,
            )
        except Exception as e:
            logger.exception(
                "fetch_market_location_prices_for_type type_id=%s location_id=%s — %s",
                type_id,
                location.location_id,
                e,
            )
    logger.info(
        "fetch_market_location_prices_for_type type_id=%s — %s location(s), %s price row(s)",
        type_id,
        len(locations_list),
        total,
    )
    return total


@app.task()
def record_contract_health_snapshot_task(
    location_id: int | None = None,
) -> int:
    return record_contract_health_snapshots(location_id=location_id)


@app.task()
def record_sell_order_health_snapshot_task(
    location_id: int | None = None,
) -> int:
    return record_sell_order_health_snapshots(location_id=location_id)


@app.task(expires=4 * 60, exclusive=4 * 60)
def refresh_market_seeding() -> int:
    """What to bring to each market, for the seeding pages and /market/."""
    return refresh_seeding()


@app.task()
def spawn_structure_sell_orders_pages(
    _clear_result,  # pylint: disable=invalid-name
    character_id: int,
    location_id: int,
    total_pages: int,
    task_uid: str,
) -> None:
    """
    Legacy page-fanout helper (kept for compatibility). Prefer
    sync_order_book_for_location via fetch_structure_sell_orders.
    """
    header = group(
        process_structure_sell_orders_page_task.s(
            character_id, location_id, page, task_uid
        )
        for page in range(1, total_pages + 1)
    )
    chord(header)(record_sell_order_health_snapshot_task.si(location_id))


@app.task()
def fetch_structure_sell_orders():
    """
    Fetch market sell orders for all market-active locations.

    Per location: atomic order-book sync (infer sales + replace snapshot),
    then record a sell-order health snapshot from local DB.
    A structure needs a character with esi-markets.structure_markets.v1 and
    docking access; without one only the stations are read.
    """
    logger.info("Starting fetch_structure_sell_orders")

    character_id = get_character_with_structure_markets_scope()
    if not character_id:
        logger.warning(
            "No character with structure market scope, skipping the structures"
        )
    else:
        logger.info(
            "Using character_id=%s for structure market orders",
            character_id,
        )

    locations_list = list(EveLocation.objects.filter(market_active=True))
    if not locations_list:
        logger.info("No market-active locations configured, nothing to sync")
        return

    logger.info(
        "Syncing structure sell orders for %s location(s): %s",
        len(locations_list),
        [loc.location_name for loc in locations_list],
    )

    synced = 0
    skipped = 0

    for location in locations_list:
        try:
            result = sync_order_book_for_location(
                character_id, location.location_id
            )
        except Exception as e:
            logger.exception(
                "Failed to sync order book for location %s: %s",
                location.location_name,
                e,
            )
            skipped += 1
            continue

        if result is None:
            skipped += 1
            continue

        sales_created, orders_written = result
        synced += 1
        logger.info(
            "Synced location %s: sales=%s orders=%s",
            location.location_name,
            sales_created,
            orders_written,
        )
        record_sell_order_health_snapshot_task.delay(
            location.location_id,
        )

    logger.info(
        "fetch_structure_sell_orders complete: %s synced, %s skipped",
        synced,
        skipped,
    )


# Beat fans these out every 30 minutes, on the market workers. ESI caches
# open orders for 20 minutes, so a copy that waited 25 is not worth running.
@app.task(expires=25 * 60, cooldown=15 * 60)
def sync_character_attributed_orders(character_id: int):
    """Sync personal open orders for one character."""
    result = sync_character_orders(character_id)
    logger.info(
        "Character attributed orders %s: status=%s rows=%s",
        character_id,
        result.status.value,
        result.rows,
    )
    return result.status.value


@app.task(expires=25 * 60, cooldown=15 * 60)
def sync_corporation_attributed_orders(corporation_id: int):
    """Sync corp open orders for one corporation (issued_by attribution)."""
    result = sync_corporation_orders(corporation_id)
    logger.info(
        "Corporation attributed orders %s: status=%s rows=%s",
        corporation_id,
        result.status.value,
        result.rows,
    )
    return result.status.value


@app.task(expires=30 * 60, cooldown=15 * 60)
def fetch_attributed_market_orders():
    """Enqueue per-character and per-corp attributed order syncs."""
    character_ids = character_ids_for_attributed_order_sync()
    corporation_ids = allied_corporation_ids_for_order_sync()
    logger.info(
        "Queueing attributed market order sync: %s characters, %s corporations",
        len(character_ids),
        len(corporation_ids),
    )
    for character_id in character_ids:
        sync_character_attributed_orders.delay(character_id)
    for corporation_id in corporation_ids:
        sync_corporation_attributed_orders.delay(corporation_id)
    return {
        "characters_queued": len(character_ids),
        "corporations_queued": len(corporation_ids),
    }


@app.task()
def fetch_eve_market_contracts():
    start_time = timezone.now()
    logger.info("fetch_eve_market_contracts starting")

    EveMarketContractError.objects.all().delete()
    logger.info("Cleared previous contract errors")

    market_locations = list(EveLocation.objects.filter(market_active=True))
    location_ids = [loc.location_id for loc in market_locations]
    locations_by_id = {loc.location_id: loc for loc in market_locations}
    logger.info(
        "Loaded %s market-active location(s): %s",
        len(market_locations),
        [loc.location_name for loc in market_locations],
    )

    # 1. Fetch public contracts from ESI and store them
    logger.info("Step 1: Fetching public contracts from ESI")
    for location in market_locations:
        logger.info(
            "Fetching public contracts for %s (region_id=%s)",
            location.location_name,
            location.region_id,
        )
        if not location.region_id:
            logger.info(
                "Skipping contract update for location without region: %s",
                location.location_name,
            )
            continue
        esi_response = EsiClient(None).get_public_contracts(location.region_id)
        if not esi_response.success():
            logger.warning(
                "ESI error %s fetching public contracts for %s (region_id=%s)",
                esi_response.response_code,
                location.location_name,
                location.region_id,
            )
            continue
        contracts = list(esi_response.results())
        for contract in contracts:
            create_or_update_contract(contract, location)
        logger.info(
            "Processed %s public contract(s) for %s",
            len(contracts),
            location.location_name,
        )

    logger.info("Step 1 complete: public contracts from ESI updated")

    # Contract IDs already stored as finished (private) never change state; skip them
    finished_private_contract_ids = set(
        EveMarketContract.objects.filter(
            status="finished", is_public=False
        ).values_list("id", flat=True)
    )
    logger.info(
        "Excluding %s finished private contract ID(s) from character/corp sync",
        len(finished_private_contract_ids),
    )

    # 2. Fetch character contracts from our database, store if they match parameters
    logger.info("Step 2: Fetching character contracts from database")
    if not location_ids:
        logger.info("No market locations, skipping character contracts")
    else:
        char_contracts = EveCharacterContract.objects.filter(
            type=EveMarketContract.esi_contract_type,
            start_location_id__in=location_ids,
        ).exclude(contract_id__in=finished_private_contract_ids)
        char_contracts_list = list(char_contracts)
        logger.info(
            "Found %s character contract(s) to process",
            len(char_contracts_list),
        )
        char_stored = 0
        for db_contract in char_contracts_list:
            location = locations_by_id.get(db_contract.start_location_id)
            if location and create_or_update_contract_from_db_contract(
                db_contract, location
            ):
                char_stored += 1
        logger.info(
            "Step 2 complete: stored %s character contract(s) into EveMarketContract",
            char_stored,
        )

    # 3. Fetch corporation contracts from our database, store if they match parameters
    logger.info("Step 3: Fetching corporation contracts from database")
    if not location_ids:
        logger.info("No market locations, skipping corporation contracts")
    else:
        corp_contracts = EveCorporationContract.objects.filter(
            type=EveMarketContract.esi_contract_type,
            start_location_id__in=location_ids,
        ).exclude(contract_id__in=finished_private_contract_ids)
        corp_contracts_list = list(corp_contracts)
        logger.info(
            "Found %s corporation contract(s) to process",
            len(corp_contracts_list),
        )
        corp_stored = 0
        for db_contract in corp_contracts_list:
            location = locations_by_id.get(db_contract.start_location_id)
            if location and create_or_update_contract_from_db_contract(
                db_contract, location
            ):
                corp_stored += 1
        logger.info(
            "Step 3 complete: stored %s corporation contract(s) into EveMarketContract",
            corp_stored,
        )

    logger.info("Updating completed contract statuses (since %s)", start_time)
    update_completed_contracts(start_time)
    logger.info("Updating expired contract statuses (since %s)", start_time)
    update_expired_contracts(start_time)
    name_finished_contracts()

    outstanding_without_items = list(
        EveMarketContract.objects.filter(
            items_fetched=False,
            status="outstanding",
        )
        .order_by(F("fitting_id").asc(nulls_last=True), "issued_at", "id")
        .values_list("id", flat=True)[:CONTRACT_ITEMS_FETCH_CAP]
    )
    scheduled = 0
    for i, contract_id in enumerate(outstanding_without_items):
        # A schedule marker, not a lock: never released, it lapses so each
        # contract is queued at most once per TTL (see app.locks).
        cache_key = f"market:contract_items_scheduled:{contract_id}"
        if not cache.add(
            cache_key, "1", timeout=CONTRACT_ITEMS_SCHEDULE_CACHE_TTL
        ):
            continue
        fetch_contract_items_task.apply_async(
            args=[contract_id],
            countdown=i * CONTRACT_ITEMS_FETCH_INTERVAL_SECONDS,
        )
        scheduled += 1
    logger.info(
        "Scheduled %s contract item fetch(es) (capped at %s)",
        scheduled,
        CONTRACT_ITEMS_FETCH_CAP,
    )

    duration = (timezone.now() - start_time).total_seconds()
    logger.info("fetch_eve_market_contracts complete in %.1fs", duration)

    record_contract_health_snapshot_task.delay()


@app.task()
def fetch_contract_items_task(contract_id: int) -> bool:
    return fetch_and_match_contract_items(contract_id)


@app.task(rate_limit="1/s")
def fetch_market_item_history_for_type(type_id: int) -> int:
    """
    Update EveMarketItemHistory for one type_id across all unique region_ids
    from market-active locations. Returns total history rows updated.
    """
    region_ids = list(
        EveLocation.objects.filter(prices_active=True, region_id__isnull=False)
        .values_list("region_id", flat=True)
        .distinct()
    )
    if not region_ids:
        logger.info(
            "fetch_market_item_history_for_type type_id=%s — no active regions found, skipping",
            type_id,
        )
        return 0

    logger.info(
        "fetch_market_item_history_for_type type_id=%s — starting across %s region(s): %s",
        type_id,
        len(region_ids),
        region_ids,
    )

    total_updated = 0
    for region_id in region_ids:
        updated, _ = update_region_market_history_for_type(region_id, type_id)
        total_updated += updated
        logger.info(
            "fetch_market_item_history_for_type type_id=%s region_id=%s — updated %s rows",
            type_id,
            region_id,
            updated,
        )

    logger.info(
        "fetch_market_item_history_for_type type_id=%s — completed: %s region(s), %s total rows updated",
        type_id,
        len(region_ids),
        total_updated,
    )
    return total_updated


@app.task()
def fetch_market_item_history():
    """
    Fire a task per unique type_id we track for Forge/Jita guide history.

    Union of EveMarketItemOrder items, LP store catalog types (offers +
    required items) and the items buyback takes, whose usual price decides
    whether it buys them. Runs daily.
    """
    logger.info("Starting fetch_market_item_history")

    type_ids = set(
        EveMarketItemOrder.objects.values_list("item_id", flat=True).distinct()
    )
    try:
        type_ids.update(lp_market_history_type_ids())
    except Exception:
        logger.exception(
            "Failed to load LP catalog type ids for market history"
        )
    type_ids.update(get_active_accepted_type_ids())

    if not type_ids:
        logger.info("No item types for market history, skipping")
        return

    for type_id in sorted(type_ids):
        fetch_market_item_history_for_type.apply_async(args=[type_id])

    logger.info(
        "fetch_market_item_history scheduled %s type_id task(s)",
        len(type_ids),
    )


@app.task(expires=10 * 60, exclusive=10 * 60)
def follow_ship_orders() -> int:
    """Match suppliers' contracts to ship orders, and end those nobody took
    or accepted. Reads stored contracts: no ESI."""
    return follow_orders()


@app.task
def tell_ship_suppliers(order_id: int, but_id: int | None = None) -> None:
    """Message everyone who can supply an order that opened."""
    order = ShipOrder.objects.filter(
        pk=order_id, status=ShipOrder.Status.OPEN
    ).first()
    if order is not None:
        tell_suppliers(order, but_id)


@app.task(expires=10 * 60, exclusive=10 * 60)
def follow_sourcing_claims() -> int:
    """Match pilots' contracts to sourcing claims, and end the claims nobody
    acted on. Reads stored orders, purchases and contracts: no ESI."""
    return follow_claims()


@app.task
def refresh_sourcing_recommendations() -> int:
    """Work out which parts spiked or were substituted in past orders."""
    return refresh_recommendations()
