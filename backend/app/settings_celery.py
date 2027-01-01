from datetime import timedelta

from celery.schedules import crontab, schedule

CELERYD_HIJACK_ROOT_LOGGER = False
# Entries never set a queue: app.queues routes every task, beat included.
# See docs/architecture/celery-queues.md.

# Retain broker connection retries on worker startup (Celery 6+)
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True

# Entries that fire every 15 minutes or faster set options.expire_seconds
# (at most their interval), so runs queued while a worker is down are
# dropped instead of piling up. Every task also refuses a second queued
# copy of the same call (app.task_base.AppTask).
# DatabaseScheduler copies options into PeriodicTask when beat starts.

# Market
CELERYBEAT_MARKET = [
    (
        "[Market] Update Eve Universe Market Prices",
        {
            "task": "market.tasks.update_eve_market_prices",
            "schedule": crontab(minute=10, hour="*/2"),
        },
    ),
    (
        "[Market] Follow ship orders",
        {
            "task": "market.tasks.follow_ship_orders",
            "schedule": crontab(minute="9-59/10"),
            "options": {"expire_seconds": 10 * 60},
        },
    ),
    (
        "[Market] Follow sourcing claims",
        {
            "task": "market.tasks.follow_sourcing_claims",
            "schedule": crontab(minute="4-59/10"),
            "options": {"expire_seconds": 10 * 60},
        },
    ),
    (
        "[Market] Fetch Market Contracts",
        {
            "task": "market.tasks.fetch_eve_market_contracts",
            "schedule": schedule(timedelta(minutes=60)),
        },
    ),
    (
        "[Market] Fetch Structure Sell Orders",
        {
            "task": "market.tasks.fetch_structure_sell_orders",
            "schedule": schedule(timedelta(minutes=15)),
            "options": {"expire_seconds": 15 * 60},
        },
    ),
    (
        "[Market] Refresh Market Seeding",
        {
            "task": "market.tasks.refresh_market_seeding",
            "schedule": crontab(minute="*/5"),
            "options": {"expire_seconds": 4 * 60},
        },
    ),
    (
        "[Market] Fetch Attributed Market Orders",
        {
            "task": "market.tasks.fetch_attributed_market_orders",
            "schedule": schedule(timedelta(minutes=30)),
            "options": {"expire_seconds": 30 * 60},
        },
    ),
    (
        "[Market] Update Location Prices (sell/buy/split from ESI)",
        {
            "task": "market.tasks.fetch_market_location_prices",
            "schedule": crontab(minute=45, hour="*/4"),
        },
    ),
    (
        "[Market] Fetch Market Item History",
        {
            "task": "market.tasks.fetch_market_item_history",
            "schedule": crontab(minute=15, hour=12),
        },
    ),
    (
        "[Market] Update Moon Revenue",
        {
            "task": "moons.tasks.update_moon_revenues",
            "schedule": schedule(timedelta(hours=8)),
        },
    ),
    (
        "[Market] Sync Metenox Kills",
        {
            "task": "moons.tasks.sync_metenox_kills",
            "schedule": crontab(minute=40),
        },
    ),
]

# Characters
CELERYBEAT_CHARACTERS = [
    (
        "[Exits] Send exit surveys",
        {
            "task": "surveys.tasks.send_exit_surveys",
            "schedule": crontab(minute="*/15"),
            "options": {"expire_seconds": 15 * 60},
        },
    ),
    (
        "[Exits] Confirm departures",
        {
            "task": "exits.tasks.confirm_departures",
            "schedule": crontab(minute="*/15"),
            "options": {"expire_seconds": 15 * 60},
        },
    ),
    (
        "[Characters] Update Affiliations",
        {
            "task": "eveonline.tasks.affiliations.update_character_affilliations",
            "schedule": crontab(minute="*/15"),
            "options": {"expire_seconds": 15 * 60},
        },
    ),
    (
        # Fanout and shadow modes (CHARACTER_SYNC_MODE); returns early only
        # in scheduled mode. Its cron monitor follows the mode
        # (app.monitoring.monitored_schedules).
        "[Characters] Update Characters (assets, skills, killmails)",
        {
            "task": "eveonline.tasks.characters.update_alliance_characters",
            "schedule": crontab(minute=37, hour="*/4"),
        },
    ),
    (
        # Scheduled and shadow modes; returns early in fanout mode. Its cron
        # monitor follows the mode too: after a mode switch, retire the
        # other mode's monitor with `manage.py cron_monitors --disable`.
        "[Characters] Queue due character syncs",
        {
            "task": "eveonline.tasks.character_sync.queue_due_character_syncs",
            "schedule": crontab(minute="*"),
            "options": {"expire_seconds": 60},
        },
    ),
    (
        "[Characters] Character sync health",
        {
            "task": "eveonline.tasks.character_sync.report_character_sync_health",
            "schedule": crontab(minute="3,18,33,48"),
            "options": {"expire_seconds": 15 * 60},
        },
    ),
    (
        "[Characters] Update Public Data (security status)",
        {
            "task": "eveonline.tasks.characters.update_all_character_public_data",
            "schedule": crontab(minute=20, hour="*/8"),
        },
    ),
    (
        "[Characters] Queue stale corporation history",
        {
            "task": "eveonline.tasks.characters.queue_stale_character_corporation_history",
            "schedule": crontab(minute="5,35", hour="*"),
        },
    ),
    (
        "[Characters] Accept applications of pilots who joined",
        {
            "task": "applications.tasks.accept_applications_of_members_task",
            "schedule": crontab(minute="15,45", hour="*"),
        },
    ),
    (
        "[Applications] Nudge stalled applications in their threads",
        {
            "task": "applications.tasks.nudge_stalled_applications_task",
            # After the :15 join check, so pilots who joined are accepted
            # (and skipped) first.
            "schedule": crontab(minute=25, hour="*"),
        },
    ),
    (
        "[Applications] Finish requests to join Associates",
        {
            "task": "applications.tasks.sweep_associate_requests_task",
            # After the two-hourly corporation import on the hour.
            "schedule": crontab(minute=35, hour="*"),
        },
    ),
    (
        "[Characters] Update Players",
        {
            "task": "eveonline.tasks.players.update_players",
            "schedule": schedule(timedelta(hours=8)),
        },
    ),
]
# Corporations
CELERYBEAT_CORPORATIONS = [
    (
        "[Corporations] Sync freight contracts",
        {
            "task": "eveonline.tasks.corporations.sync_freight_contracts",
            # ESI caches corporation contracts for 5 minutes: no faster.
            "schedule": crontab(minute="*/5"),
            "options": {"expire_seconds": 5 * 60},
        },
    ),
    (
        "[Corporations] Freight daily contract summary",
        {
            "task": "freight.tasks.post_daily_freight_summary",
            # 18:00 EVE time: EU evening, US afternoon.
            "schedule": crontab(minute=0, hour=18),
        },
    ),
    (
        "[Corporations] Follow ship hauls",
        {
            "task": "freight.tasks.follow_ship_hauls",
            "schedule": crontab(minute="4-59/10"),
            "options": {"expire_seconds": 10 * 60},
        },
    ),
    (
        "[Community] Expire assistant requests",
        {
            "task": "manage_hub.tasks.expire_assistant_requests",
            "schedule": crontab(minute=52),
        },
    ),
    (
        "[Corporations] Sync freight delivery systems",
        {
            "task": "freight.tasks.sync_freight_systems",
            # An hour after downtime, when ESI has settled.
            "schedule": crontab(minute=20, hour=12),
        },
    ),
    (
        "[Corporations] Import Corporations",
        {
            "task": "eveonline.tasks.corporations.sync_alliance_corporations",
            "schedule": crontab(minute=0, hour="*/2"),
        },
    ),
    (
        "[Corporations] Refresh alliance executors",
        {
            "task": "eveonline.tasks.corporations.refresh_alliance_executors",
            "schedule": crontab(minute=17, hour=5),
        },
    ),
    (
        "[Corporations] Update Corporations",
        {
            "task": "eveonline.tasks.corporations.update_corporations",
            "schedule": crontab(minute=0, hour="*/1"),
        },
    ),
    (
        "[Corporations] Check Discord invites",
        {
            "task": "eveonline.tasks.corporations.check_corporation_discord_invites",
            "schedule": crontab(minute=20, hour=6),
        },
    ),
    (
        "[Corporations] Refresh Discord bot invites",
        {
            "task": "eveonline.tasks.corporations.refresh_corporation_discord_bots",
            "schedule": crontab(minute=50, hour="*/6"),
        },
    ),
    (
        "[Characters] Poll notifications",
        {
            "task": "eveonline.tasks.notifications.poll_character_notifications",
            "schedule": crontab(minute="*"),
            "options": {"expire_seconds": 60},
        },
    ),
    (
        "[Corporations] Structure Notifications",
        {
            "task": "structures.tasks.process_structure_notifications",
            "schedule": crontab(minute="*", hour="*/1"),
            "options": {"expire_seconds": 60},
        },
    ),
    (
        "[Corporations] Notify Low Fuel Structures",
        {
            "task": "structures.tasks.notify_low_fuel_structures",
            "schedule": crontab(minute=0, hour=12),
        },
    ),
    (
        "[Corporations] Update Structures",
        {
            "task": "structures.tasks.update_structures",
            # ESI caches corporation structures for an hour.
            "schedule": crontab(minute=19, hour="*"),
            "options": {"expire_seconds": 30 * 60},
        },
    ),
]

# Buyback stock ledger + weekly metrics
CELERYBEAT_BUYBACK = [
    (
        "[Buyback] Sync M-EXC contracts",
        {
            "task": "buyback.tasks.sync_buyback_contracts_task",
            "schedule": crontab(minute="*/10"),
            "options": {"expire_seconds": 10 * 60},
        },
    ),
    (
        "[Buyback] Sync stock ledger (contracts, sells, hangar)",
        {
            "task": "buyback.tasks.sync_buyback_ledger_task",
            "schedule": crontab(minute=25, hour="*"),
        },
    ),
    (
        "[Buyback] Sweep purchase orders (remind, auto-cancel, threads)",
        {
            "task": "buyback.tasks.sweep_buyback_purchase_orders_task",
            "schedule": crontab(minute=40, hour="*"),
        },
    ),
    (
        "[Buyback] Refresh accepted-item demand/stockpile metrics",
        {
            "task": "buyback.tasks.refresh_buyback_accepted_item_metrics_task",
            "schedule": crontab(minute=0, hour=14, day_of_week=1),
        },
    ),
]

# Industry (order assignees' jobs from ESI + cost-index cache)
CELERYBEAT_INDUSTRY = [
    (
        "[Assets] Rebuild When Hulls Were Last Used",
        {
            "task": "idle_assets.tasks.refresh_hull_uses_task",
            "schedule": crontab(minute=50, hour="1-23/4"),
        },
    ),
    (
        "[Industry] Sync Jobs for Order Assignees",
        {
            "task": "industry.tasks.sync_industry_jobs_for_order_assignees",
            "schedule": crontab(minute=5, hour="*/4"),
        },
    ),
    (
        "[Industry] Sync System Cost Indices",
        {
            "task": "industry.tasks.sync_industry_system_cost_indices_task",
            "schedule": crontab(minute=20),
        },
    ),
    (
        "[Industry] Reconcile Contract Associations",
        {
            "task": "industry.tasks.reconcile_industry_contract_associations_task",
            "schedule": crontab(minute=35, hour="*/2"),
        },
    ),
    (
        "[Industry] Sync Loyalty Store Offers",
        {
            "task": "industry.tasks.sync_loyalty_store_offers_task",
            "schedule": crontab(minute=40, hour=6),
        },
    ),
    (
        "[Industry] Sweep LP Buyback Orders",
        {
            "task": "industry.tasks.sweep_lp_buyback_orders_task",
            "schedule": crontab(minute=25),
        },
    ),
    (
        "[Industry] Rebuild LP Store Offer Economics",
        {
            "task": "industry.tasks.rebuild_lp_store_offer_economics_task",
            "schedule": crontab(minute=10),
        },
    ),
    (
        "[Industry] Rebuild Reaction Snapshots",
        {
            # After the :20 cost-index sync.
            "task": "industry.tasks.rebuild_reaction_snapshots_task",
            "schedule": crontab(minute=30),
        },
    ),
    (
        "[Industry] Refresh Product Insights",
        {
            "task": "industry.tasks.refresh_product_insights_task",
            "schedule": crontab(minute=50, hour="*/2"),
        },
    ),
    (
        "[Industry] Refresh Build Ideas",
        {
            # After the :20 cost-index sync.
            "task": "industry.tasks.refresh_build_ideas_task",
            "schedule": crontab(minute=35),
        },
    ),
    (
        "[Industry] Follow Build Plans",
        {
            "task": "industry.tasks.follow_build_plans_task",
            "schedule": crontab(minute="*/10"),
            "options": {"expire_seconds": 9 * 60},
        },
    ),
]

# Groups
CELERYBEAT_GROUPS = [
    (
        "[Groups] Sync Corporation Groups",
        {
            "task": "groups.tasks.sync_eve_corporation_groups",
            "schedule": crontab(minute="19,49", hour="*"),
        },
    ),
    (
        "[Groups] Update User Affiliations",
        {
            "task": "groups.tasks.update_affiliations",
            "schedule": crontab(minute="15,45", hour="*"),
        },
    ),
    (
        "[Groups] Sync Community Groups",
        {
            "task": "groups.tasks.sync_community_groups",
            "schedule": crontab(minute="20,50", hour="*"),
        },
    ),
    (
        "[Groups] Sync Tribe Chief group",
        {
            "task": "groups.tasks.sync_tribe_chief_group",
            "schedule": crontab(minute=12, hour="*/4"),
        },
    ),
    (
        "[Groups] Assess pilot timezones and sync timezone roles",
        {
            "task": "timezones.tasks.assess_timezones",
            "schedule": crontab(minute=37, hour="*/6"),
        },
    ),
]

# Tribes
CELERYBEAT_TRIBES = [
    (
        "[Tribes] Post group fleet roundups",
        {
            "task": "tribes.tasks.post_group_fleet_roundups",
            "schedule": crontab(minute=0),
        },
    ),
    (
        "[Tribes] Ensure tribe chiefs are group members",
        {
            "task": "tribes.tasks.ensure_tribe_chiefs_have_group_memberships",
            "schedule": crontab(minute=27, hour="*"),
        },
    ),
    (
        "[Tribes] Give every tribe and group its Discord role",
        {
            "task": "tribes.tasks.ensure_tribe_discord_roles",
            "schedule": crontab(minute=33, hour="*"),
        },
    ),
    (
        "[Tribes] Remove tribe members without tribe permission",
        {
            "task": "tribes.tasks.remove_tribe_members_without_permission",
            "schedule": crontab(minute=0, hour="*/2"),
        },
    ),
    (
        "[Tribes] Reconcile external Discord guild seats",
        {
            "task": "tribes.tasks.reconcile_tribe_external_guilds",
            "schedule": crontab(minute="5,20,35,50", hour="*"),
            "options": {"expire_seconds": 15 * 60},
        },
    ),
    (
        "[Tribes] Propose the Mining monthly goal",
        {
            "task": "tribes.tasks.propose_mining_goals",
            # Mid-EUTZ, so the message lands while chiefs are about.
            "schedule": crontab(minute=10, hour=17),
        },
    ),
    (
        "[Tribes] Warm the Mining tab's months",
        {
            "task": "tribes.tasks.warm_tribe_mining_months",
            "schedule": crontab(minute="4,34", hour="*"),
        },
    ),
    (
        "[Tribes] Warm tribe group Activity tabs",
        {
            "task": "tribes.tasks.warm_tribe_group_showcases",
            "schedule": crontab(minute="12,42", hour="*"),
        },
    ),
    (
        "[Tribes] Warm tribe About pages",
        {
            "task": "tribes.tasks.warm_tribe_about_pages",
            "schedule": crontab(minute=27, hour="*/3"),
        },
    ),
    (
        "[Tribes] Expire tribe invitations",
        {
            "task": "tribes.tasks.expire_tribe_invitations",
            "schedule": crontab(minute=17, hour=3),
        },
    ),
    (
        "[Tribes] Sync group event interest",
        {
            "task": "tribes.tasks.sync_tribe_event_interest",
            "schedule": crontab(minute="*/15"),
            "options": {"expire_seconds": 15 * 60},
        },
    ),
]

# Tasks (docs/tasks/README.md)
CELERYBEAT_TASKS = [
    (
        "[Tasks] Open and close automatic tasks",
        {
            "task": "taskboard.tasks.sync_automatic_tasks",
            "schedule": crontab(minute="*/15"),
            "options": {"expire_seconds": 15 * 60},
        },
    ),
    (
        "[Tasks] Stop asking, return quiet claims, ask still needed",
        {
            "task": "taskboard.tasks.sweep_tasks",
            "schedule": crontab(minute=40),
        },
    ),
    (
        "[Tasks] Send the weekly list (on its day and hour)",
        {
            "task": "taskboard.tasks.send_weekly_task_lists",
            "schedule": crontab(minute=0),
        },
    ),
    (
        "[Tasks] Send messages held during quiet hours",
        {
            "task": "taskboard.tasks.flush_task_message_holds",
            "schedule": crontab(minute=1),
        },
    ),
]

# Learning Center mentors (docs/learning/mentors.md)
CELERYBEAT_LEARNING = [
    (
        "[Learning] Mentor hand-offs, reminders and follow-ups",
        {
            "task": "learning.tasks.run_mentor_schedule",
            "schedule": crontab(minute="*/15"),
            "options": {"expire_seconds": 15 * 60},
        },
    ),
]

# Misc (Celery, Fleets, ESI, Reminders, Reddit, Discord)
# Capability engine (docs/capabilities/capability-engine-design.md)
CELERYBEAT_CAPABILITIES = [
    (
        "[Capabilities] Load new SDE builds",
        {
            "task": "capabilities.tasks.check_sde_build",
            "schedule": crontab(minute=40, hour=12),
        },
    ),
    (
        "[Industry] Load invention data from new SDE builds",
        {
            "task": "industry.tasks.refresh_invention_data_task",
            "schedule": crontab(minute=55, hour=12),
        },
    ),
    (
        "[Capabilities] Nightly readiness and capabilities",
        {
            "task": "capabilities.tasks.nightly_capabilities",
            "schedule": crontab(minute=15, hour=3),
        },
    ),
]

CELERYBEAT_OTHER = [
    (
        "[Misc] Backend Cleanup",
        {
            "task": "celery.backend_cleanup",
            "schedule": crontab(minute=0, hour=4),
            "options": {"expire_seconds": 43200},
        },
    ),
    (
        "[Alliance] Refresh health snapshot",
        {
            "task": "alliance.tasks.refresh_alliance_health_snapshot",
            "schedule": crontab(minute=25, hour="*"),
        },
    ),
    (
        "[Alliance] Warm the landing page",
        {
            "task": "alliance.tasks.warm_landing_pages",
            "schedule": crontab(minute="*/2"),
            "options": {"expire_seconds": 110},
        },
    ),
    (
        "[Alliance] Prune health snapshots",
        {
            "task": "alliance.tasks.prune_alliance_health_snapshots",
            "schedule": crontab(minute=40, hour=4),
        },
    ),
    (
        "[Corporations] Refresh public profile stats",
        {
            "task": "eveonline.tasks.corporations.refresh_corporation_profile_stats",
            "schedule": crontab(minute=40, hour="*/2"),
        },
    ),
    (
        "[Misc] Check Fleets",
        {
            "task": "fleets.tasks.update_fleet_instances",
            "schedule": schedule(timedelta(seconds=30)),
            "options": {"expire_seconds": 30},
        },
    ),
    (
        "[Voice] Leases and grant expiry",
        {
            "task": "voice.tasks.expire_grants",
            "schedule": schedule(timedelta(minutes=1)),
            "options": {"expire_seconds": 60},
        },
    ),
    (
        "[Voice] Voice service heartbeat",
        {
            "task": "voice.tasks.heartbeat_check",
            "schedule": schedule(timedelta(minutes=1)),
            "options": {"expire_seconds": 60},
        },
    ),
    (
        "[Voice] Rebuild access records",
        {
            "task": "voice.tasks.rebuild_records",
            "schedule": crontab(minute=17),
        },
    ),
    (
        "[Misc] Rebuild fleet fight timelines",
        {
            "task": "fleets.tasks.rebuild_fight_timelines",
            "schedule": schedule(timedelta(seconds=30)),
            "options": {"expire_seconds": 30},
        },
    ),
    (
        "[Misc] Scouting reminders and posts",
        {
            "task": "fleets.tasks.look_after_scouting",
            "schedule": schedule(timedelta(minutes=1)),
            "options": {"expire_seconds": 60},
        },
    ),
    (
        "[Misc] Poll Active Fleet Implants",
        {
            "task": "fleets.tasks.poll_active_fleet_implants",
            "schedule": schedule(timedelta(minutes=10)),
            "options": {"expire_seconds": 10 * 60},
        },
    ),
    (
        # Each open stint is read about every 15 minutes; this only queues
        # the readings that are due (docs/fleets/mining-tracking.md).
        "[Misc] Poll mining fleet ledgers",
        {
            "task": "fleets.tasks.poll_fleet_mining",
            "schedule": schedule(timedelta(minutes=5)),
            "options": {"expire_seconds": 5 * 60},
        },
    ),
    (
        "[Misc] Poll NPSI calendar feeds",
        {
            "task": "fleets.tasks.poll_npsi_events",
            "schedule": schedule(timedelta(hours=4)),
        },
    ),
    (
        "[Misc] How likely invited pilots are to come",
        {
            "task": "fleets.tasks.refresh_invite_chances",
            "schedule": crontab(minute=20, hour=9),
        },
    ),
    (
        "[Misc] ESI Cleanup Callback Redirect",
        {
            "task": "esi.tasks.cleanup_callbackredirect",
            "schedule": crontab(minute=0, hour="*/4"),
        },
    ),
    (
        "[Misc] ESI Cleanup Token",
        {
            "task": "esi.tasks.cleanup_token",
            "schedule": crontab(minute=0, hour=0),
        },
    ),
    (
        "[Misc] Rat Quotes every day at downtime",
        {
            "task": "reminders.tasks.get_rat_quote",
            "schedule": crontab(minute=0, hour=13),
        },
    ),
    (
        "[Misc] Industry order summary (Discord)",
        {
            "task": "reminders.tasks.send_industry_daily_summary",
            "schedule": crontab(minute=0, hour=14),
        },
    ),
    (
        "[Misc] Doctrine/fitting change request reminders (Discord DM)",
        {
            "task": "fittings.tasks.send_pending_change_request_reminders",
            "schedule": crontab(minute=0, hour=15),
        },
    ),
    (
        "[Misc] Fitting and doctrine change history check",
        {
            "task": "fittings.tasks.check_change_history",
            "schedule": crontab(minute=35),
        },
    ),
    (
        "[Misc] Clean up agent sign-ins",
        {
            # Expired codes and tokens, clients that never signed anyone in.
            "task": "agent_access.tasks.clean_up_agent_sign_ins",
            "schedule": crontab(minute=40, hour=4),
        },
    ),
    (
        "[Misc] Reddit scheduled post",
        {
            # Each post has its own day and time; this delivers the due ones.
            "task": "reddit.tasks.scheduled_reddit_posts",
            "schedule": crontab(minute="*/15"),
            "options": {"expire_seconds": 15 * 60},
        },
    ),
    (
        "[Creators] Poll Twitch live status",
        {
            "task": "creators.tasks.poll_creator_twitch_live",
            "schedule": crontab(minute="*/2"),
            "options": {"expire_seconds": 2 * 60},
        },
    ),
    (
        "[Creators] Sync Reddit / YouTube / Twitch media",
        {
            "task": "creators.tasks.sync_creator_media",
            "schedule": crontab(minute=20),
        },
    ),
    (
        "[Creators] Import Reddit / YouTube posts as EvePosts",
        {
            # CreatorItem sync only fills the creators feed. This pulls
            # posters / dispatches / videos onto /alliance/content.
            "task": "creators.tasks.import_creator_posts",
            "schedule": crontab(minute=35, hour="*/6"),
        },
    ),
    (
        "[Posts] Read the size of new posts' pictures",
        {
            # Our content leaves room for each poster before it loads. A run
            # with no new picture makes no request.
            "task": "posts.tasks.measure_post_covers",
            "schedule": crontab(minute="*/10"),
            "options": {"expire_seconds": 10 * 60},
        },
    ),
    (
        "[Discord] Reconcile corporation and tribe role mappings",
        {
            "task": "discord.tasks.reconcile_guild_role_mappings",
            "schedule": crontab(minute="7,22,37,52", hour="*"),
            "options": {"expire_seconds": 15 * 60},
        },
    ),
    (
        "[Discord] Enforce corporation server member policies",
        {
            "task": "discord.tasks.enforce_guild_member_policy",
            "schedule": crontab(minute=29, hour="*"),
        },
    ),
    (
        "[Discord] Strip roles from people who left corporation servers",
        {
            "task": "discord.tasks.strip_departed_guild_roles",
            "schedule": crontab(minute="12,27,42,57", hour="*"),
            "options": {"expire_seconds": 15 * 60},
        },
    ),
    (
        "[Discord] Read who is on corporation servers",
        {
            "task": "discord.tasks.snapshot_corporation_guild_members",
            "schedule": crontab(minute="17,47", hour="*"),
            "options": {"expire_seconds": 25 * 60},
        },
    ),
    (
        "[Misc] Remove orphan discord user roles",
        {
            "task": "discord.tasks.remove_roles_from_unregistered_guild_members",
            "schedule": crontab(minute=0, hour=14, day_of_week=1),
        },
    ),
    (
        "[Misc] Sync Discord Guilds",
        {
            "task": "discord.tasks.sync_discord_guilds_task",
            "schedule": crontab(minute=0, hour="*/6"),
        },
    ),
    (
        "[Misc] Sync Discord User Nicknames",
        {
            "task": "discord.tasks.sync_discord_user_nicknames",
            "schedule": crontab(minute="19,49", hour="*"),
        },
    ),
    (
        "[Misc] Sync Discord Users",
        {
            "task": "discord.tasks.sync_discord_users",
            "schedule": crontab(minute=0, hour=14, day_of_week=1),
        },
    ),
]

# Feed activity timeline
CELERYBEAT_FEED = [
    (
        "[Feed] Poll zKill R2Z2",
        {
            "task": "feed.tasks.poll_zkill_r2z2",
            # A poll works through new kills for up to 25s, and only one
            # copy is queued or running at a time.
            "schedule": schedule(timedelta(seconds=15)),
            "options": {"expire_seconds": 60},
        },
    ),
    (
        "[Feed] Detect kill/fleet clusters",
        {
            "task": "feed.tasks.detect_feed_clusters",
            "schedule": schedule(timedelta(minutes=3)),
            "options": {"expire_seconds": 3 * 60},
        },
    ),
    (
        "[Feed] Run feed rollups",
        {
            "task": "feed.tasks.run_feed_rollups",
            "schedule": schedule(timedelta(minutes=3)),
            "options": {"expire_seconds": 3 * 60},
        },
    ),
    (
        "[Feed] Poll FW contested %",
        {
            "task": "feed.tasks.poll_fw_contested_snapshots",
            "schedule": crontab(minute=50, hour="*"),
        },
    ),
    (
        # After the hourly reading of who holds what.
        "[Universe] Tell pilots their capital can undock",
        {
            "task": "universe.tasks.tell_undock_watchers",
            "schedule": crontab(minute=57, hour="*"),
        },
    ),
    (
        "[Feed] Populate affiliations",
        {
            "task": "feed.tasks.populate_feed_affiliations",
            "schedule": schedule(timedelta(minutes=3)),
            "options": {"expire_seconds": 3 * 60},
        },
    ),
    (
        "[Feed] Refresh affiliations",
        {
            "task": "feed.tasks.refresh_feed_affiliations",
            "schedule": crontab(minute=15, hour="*/6"),
        },
    ),
    (
        "[Feed] Purge old killmails",
        {
            "task": "feed.tasks.purge_feed_killmails",
            "schedule": crontab(minute=30, hour=4),
        },
    ),
]

# Intel affiliation database
CELERYBEAT_INTEL = [
    (
        "[Intel] Collect group sightings",
        {
            "task": "intel.tasks.collect_intel_sightings",
            "schedule": crontab(minute=5, hour="*"),
        },
    ),
    (
        "[Intel] Investigate queued groups",
        {
            "task": "intel.tasks.investigate_queued_groups",
            "schedule": schedule(timedelta(minutes=10)),
            "options": {"expire_seconds": 10 * 60},
        },
    ),
    (
        "[Intel] Score affiliations",
        {
            "task": "intel.tasks.score_intel_affiliations",
            "schedule": crontab(minute=40, hour=5),
        },
    ),
    (
        "[Intel] Gather capital pilots",
        {
            "task": "intel.tasks.sync_capital_intel",
            "schedule": schedule(timedelta(minutes=10)),
            "options": {"expire_seconds": 10 * 60},
        },
    ),
    (
        "[Intel] Read the kills of groups with a standing",
        {
            "task": "intel.tasks.read_standing_groups",
            "schedule": schedule(timedelta(minutes=10)),
            "options": {"expire_seconds": 10 * 60},
        },
    ),
    (
        "[Intel] Read the alliance's contacts",
        {
            "task": "intel.tasks.read_alliance_contacts",
            "schedule": schedule(timedelta(minutes=15)),
            "options": {"expire_seconds": 10 * 60},
        },
    ),
]

CELERYBEAT_SURVEYS = [
    (
        "[Surveys] Snapshot aggregates for open campaigns",
        {
            "task": "surveys.tasks.snapshot_survey_aggregates",
            "schedule": crontab(minute=15, hour="*"),
        },
    ),
]

CELERYBEAT_CAMPAIGNS = [
    (
        "[Campaigns] Mirror campaign roles from coordination Discord",
        {
            "task": "campaigns.tasks.sync_all_campaign_roles",
            "schedule": schedule(timedelta(minutes=15)),
            "options": {"expire_seconds": 15 * 60},
        },
    ),
    (
        "[Campaigns] Refresh Discord timerboards and fleet schedules",
        {
            "task": "campaigns.tasks.refresh_campaign_boards",
            "schedule": schedule(timedelta(minutes=15)),
            "options": {"expire_seconds": 15 * 60},
        },
    ),
    (
        "[Campaigns] Sweep killmails",
        {
            "task": "campaigns.tasks.sweep_campaign_killmails",
            "schedule": schedule(timedelta(minutes=10)),
            "options": {"expire_seconds": 10 * 60},
        },
    ),
    (
        "[Campaigns] Deep sweep killmails",
        {
            "task": "campaigns.tasks.deep_sweep_campaign_killmails",
            "schedule": schedule(timedelta(hours=1)),
        },
    ),
    (
        "[Campaigns] Poll system snapshots",
        {
            "task": "campaigns.tasks.poll_campaign_snapshots",
            "schedule": schedule(timedelta(minutes=30)),
        },
    ),
    (
        "[Campaigns] Poll frontlines advantage",
        {
            "task": "campaigns.tasks.poll_frontlines_advantage",
            "schedule": schedule(timedelta(minutes=10)),
            "options": {"expire_seconds": 10 * 60},
        },
    ),
    (
        "[Campaigns] Process LP payouts",
        {
            "task": "campaigns.tasks.process_campaign_payouts",
            "schedule": schedule(timedelta(minutes=10)),
            "options": {"expire_seconds": 10 * 60},
        },
    ),
    (
        "[Campaigns] Poll recent killmails",
        {
            "task": "campaigns.tasks.poll_campaign_recent_killmails",
            "schedule": schedule(timedelta(minutes=30)),
        },
    ),
    (
        "[Campaigns] Link fleets",
        {
            "task": "campaigns.tasks.link_campaign_fleets",
            "schedule": schedule(timedelta(minutes=10)),
            "options": {"expire_seconds": 10 * 60},
        },
    ),
    (
        "[Campaigns] Materialise stats",
        {
            "task": "campaigns.tasks.materialise_campaign_stats",
            "schedule": schedule(timedelta(minutes=10)),
            "options": {"expire_seconds": 10 * 60},
        },
    ),
    (
        "[Campaigns] Mirror feed events",
        {
            "task": "campaigns.tasks.mirror_campaign_feed_events",
            "schedule": schedule(timedelta(minutes=10)),
            "options": {"expire_seconds": 10 * 60},
        },
    ),
    (
        "[Campaigns] Lifecycle",
        {
            "task": "campaigns.tasks.run_campaign_lifecycle",
            "schedule": schedule(timedelta(minutes=1)),
            "options": {"expire_seconds": 60},
        },
    ),
    (
        "[Campaigns] Close the week",
        {
            "task": "campaigns.tasks.close_campaign_week",
            "schedule": crontab(hour=11, minute=2, day_of_week=4),
        },
    ),
    (
        "[Achievements] Refresh deployments and fleet roles",
        {
            "task": "achievements.tasks.refresh_achievements",
            "schedule": crontab(hour="*/3", minute=37),
        },
    ),
    (
        # Daily, so a missed week is decided the day after. It does nothing
        # on the other six.
        "[Achievements] Decide the weekly tops",
        {
            "task": "achievements.tasks.close_weekly_tops",
            "schedule": crontab(hour=12, minute=17),
        },
    ),
    (
        "[Campaigns] Propose weekly plan",
        {
            "task": "campaigns.tasks.propose_campaign_week",
            "schedule": crontab(hour=11, minute=4, day_of_week=4),
        },
    ),
    (
        "[Campaigns] Generate daily orders",
        {
            "task": "campaigns.tasks.generate_campaign_orders",
            "schedule": crontab(hour=11, minute=5),
        },
    ),
    (
        "[Campaigns] Health",
        {
            "task": "campaigns.tasks.campaign_health",
            "schedule": schedule(timedelta(minutes=5)),
            "options": {"expire_seconds": 5 * 60},
        },
    ),
]

# Platform
CELERYBEAT_QUEUES = [
    (
        "[Queues] Monitor queue health",
        {
            # Sentry cron monitor: a missed run means beat or the fast-lane
            # workers are down (app.monitoring.CRON_MONITORED_SCHEDULES).
            "task": "app.tasks.monitor_queue_health",
            "schedule": schedule(timedelta(minutes=1)),
            "options": {"expire_seconds": 60},
        },
    ),
]

# Member media publishing (publishing/, docs/media/README.md)
CELERYBEAT_PUBLISHING = [
    (
        "[Publishing] Reconcile uploads and posts",
        {
            # Resumes YouTube uploads and Instagram posts a deploy or a
            # killed worker left half done; never starts a second one.
            "task": "publishing.tasks.reconcile_publishing",
            "schedule": crontab(minute="*/10"),
            "options": {"expire_seconds": 10 * 60},
        },
    ),
    (
        "[Publishing] Send scheduled posts",
        {
            # Approved stories go out at their slots (publishing/stories.py).
            "task": "publishing.tasks.publish_due",
            "schedule": crontab(minute="*/5"),
            "options": {"expire_seconds": 5 * 60},
        },
    ),
    (
        "[Publishing] Check YouTube processing",
        {
            "task": "publishing.tasks.check_youtube_processing",
            "schedule": crontab(minute="3-59/10"),
            "options": {"expire_seconds": 10 * 60},
        },
    ),
    (
        "[Publishing] Media worker heartbeat",
        {
            "task": "publishing.tasks.media_worker_heartbeat",
            "schedule": crontab(minute="*/5"),
            "options": {"expire_seconds": 5 * 60},
        },
    ),
    (
        "[Publishing] Remind superusers",
        {
            "task": "publishing.tasks.remind_superusers",
            "schedule": crontab(minute=5, hour=17),
        },
    ),
    (
        "[Publishing] Close submissions waiting 30 days",
        {
            "task": "publishing.tasks.auto_deny_stale",
            "schedule": crontab(minute=25, hour=4),
        },
    ),
    (
        "[Publishing] Delete leftover media files",
        {
            "task": "publishing.tasks.sweep_orphan_files",
            "schedule": crontab(minute=45, hour=4),
        },
    ),
    (
        "[Publishing] Refresh the Instagram token",
        {
            "task": "publishing.tasks.refresh_instagram_token",
            "schedule": crontab(minute=15, hour=5, day_of_week=1),
        },
    ),
    (
        "[Publishing] Read post stats",
        {
            # Each run reads only the posts that are due: every run for a
            # post's first week, then daily, then weekly (publishing/stats.py).
            "task": "publishing.tasks.read_post_stats",
            "schedule": crontab(minute=20, hour="*/4"),
        },
    ),
    (
        "[Publishing] Check TikTok uploads",
        {
            "task": "publishing.tasks.check_tiktok_status",
            "schedule": crontab(minute="6-59/10"),
            "options": {"expire_seconds": 10 * 60},
        },
    ),
    (
        "[Publishing] Refresh the TikTok token",
        {
            # TikTok access tokens last hours; the refresh token 180 days
            # to a year, and a warning goes out two weeks before it ends.
            "task": "publishing.tasks.refresh_tiktok_token",
            "schedule": crontab(minute=35, hour=5),
        },
    ),
    (
        "[Publishing] Flag TikTok drafts left 14 days",
        {
            "task": "publishing.tasks.flag_stale_tiktok_drafts",
            "schedule": crontab(minute=10, hour=16),
        },
    ),
]

CELERYBEAT_SRP = [
    (
        "[SRP] Refresh what covered ships are worth",
        {
            # Hourly for new ships and failed reads; each ship weekly.
            "task": "srp.tasks.refresh_srp_coverage",
            "schedule": crontab(minute=25),
        },
    ),
]

CELERYBEAT_SCHEDULE = dict(
    CELERYBEAT_QUEUES
    + CELERYBEAT_MARKET
    + CELERYBEAT_CHARACTERS
    + CELERYBEAT_CORPORATIONS
    + CELERYBEAT_BUYBACK
    + CELERYBEAT_INDUSTRY
    + CELERYBEAT_GROUPS
    + CELERYBEAT_TRIBES
    + CELERYBEAT_LEARNING
    + CELERYBEAT_TASKS
    + CELERYBEAT_FEED
    + CELERYBEAT_INTEL
    + CELERYBEAT_SURVEYS
    + CELERYBEAT_CAMPAIGNS
    + CELERYBEAT_CAPABILITIES
    + CELERYBEAT_OTHER
    + CELERYBEAT_PUBLISHING
    + CELERYBEAT_SRP
)
