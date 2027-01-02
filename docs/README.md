# Documentation index

Every document under `docs/`, with its status. **Current** describes the code on `main` and is kept up to date. **Historical** records a plan or a removed system; it is kept for its reasoning, and the code wins where they disagree. `backend/app/tests/test_docs.py` fails when a file under `docs/` is missing from this index, and checks the repo paths and `manage.py` commands that current docs mention.

When a plan ships, change its status here to historical and give it a header saying what shipped and what changed (see `docs/archive/plans/` for examples).

Other entry points: the [root README](../README.md) (local setup, quickstart), [backend/README.md](../backend/README.md), [frontend/app/README.md](../frontend/app/README.md), [desktop/README.md](../desktop/README.md), [mobile/README.md](../mobile/README.md), [mcps/README.md](../mcps/README.md), [bot/README.md](../bot/README.md), [backend/campaigns/README.md](../backend/campaigns/README.md). Agent rules live in `.claude/rules/` (the source of truth; `.cursor/` is generated from it by `scripts/sync_agent_config.py`). Pull requests follow `.github/pull_request_template.md` (the issue they close or refer to, frontend, usability, backend and architecture reviews, Rust and new-pattern justifications, docs, the test plan), checked by `scripts/check_pull_request.py` and `scripts/verify_test_plan.py`; see `.claude/rules/pull-requests.md`. Issues use the forms in `.github/ISSUE_TEMPLATE/` and the type labels in `.github/labels.json`; significant features need a design or a person's sign-off (`scripts/check_issue.py`, `.claude/rules/issues.md`).

## Development setup

| Document | Status | About |
| --- | --- | --- |
| [developer_discord_setup.md](developer_discord_setup.md) | current | Discord application and test server for local development |
| [developer_data_seeding.md](developer_data_seeding.md) | current | Seeding a dev database: users, roles, pilot features, reference data |
| [runtime-profiles.md](runtime-profiles.md) | current | How the app runs locally vs in production |
| [agent-ci-hooks.md](agent-ci-hooks.md) | current | `scripts/ci_local.py` (the CI checks a diff needs, run locally) and the Claude/Cursor hooks (PR and issue checklists, issue claims, per-file lint) |
| [testing/verification.md](testing/verification.md) | current | Showing a change works: the pull request's test plan, new tests that fail on the base branch, changed-line coverage, regression rules, where each check runs |
| [testing/e2e.md](testing/e2e.md) | current | End-to-end tests: the seeded stack, personas, the smoke matrix, feature specs, CI and nightly runs |

## Architecture and conventions

| Document | Status | About |
| --- | --- | --- |
| [frontend-design.md](frontend-design.md) | current | Frontend source of truth: htmx/Alpine split, tokens, compositions, components |
| [link-previews.md](link-previews.md) | current | What a shared link shows in Discord, Reddit and Google, how its picture is made, and what the sitemap lists |
| [design/design-process-learnings.md](design/design-process-learnings.md) | current | The checklist to run before sharing a design, and lessons from design reviews: running a round, answers over tools, layout, content, colour, messages to pilots, and flows between a pilot and the alliance |
| [design/fittings-page/README.md](design/fittings-page/README.md) | current | The approved fittings page, not built yet (#3802): what changed while designing it, structure, phone layout, style and what it builds on |
| [design/learning-center/README.md](design/learning-center/README.md) | current | The Learning Center design (#3804): what it changed, the structure and sizes, and what it builds on |
| [design/jump-planner/README.md](design/jump-planner/README.md) | current | The approved jump planner for capital ships (#3877). The routes are built ([universe/jump-planner.md](universe/jump-planner.md)), asking for cynos isn't yet: what changed while designing it, structure, phone layout, style, the timer rules and what it builds on |
| [design/our-content/README.md](design/our-content/README.md) | current | The Our content page (#4019): newest work first, a tab for each kind of content, structure, style and how it is built |
| [design/doctrines/README.md](design/doctrines/README.md) | current | The approved doctrines list and doctrine page, not built yet (#3806): each small change and why, structure, phone layout and what it builds on |
| [design/market-seeding/README.md](design/market-seeding/README.md) | current | The Market seeding page (#3886), which replaced Market ops: Basic and Advanced views, seeding orders and the live Market Report: what changed while designing it, structure, phone layout, style, how the numbers work and what it builds on |
| [design/share-the-fight/README.md](design/share-the-fight/README.md) | current | The approved call on every fleet for a video, combat logs and screenshots, built in #3809: what changed while designing it, structure, phone layout, style and what it builds on |
| [design/corporation-page/README.md](design/corporation-page/README.md) | current | The approved corporation page and application flow (#3815): what changed and why, structure, phone layout, style and where the data comes from |
| [design/buyback-and-orders/README.md](design/buyback-and-orders/README.md) | current | The approved Buyback and industry order pages (#3817): what changed while designing them, structure, phone layout, the spacing, and what they build on |
| [design/buyback-sell/README.md](design/buyback-sell/README.md) | current | The Sell tab on Buyback (#4079): paste, offer and contract on one page, and the ships behind each item in demand: where everything went, what changed while designing it, sizes and how it is built |
| [design/mining-leaderboard/README.md](design/mining-leaderboard/README.md) | current | The approved Mining Activity tab boards (#3976) and what changed in the build |
| [design/freight-minimum-fee/README.md](design/freight-minimum-fee/README.md) | current | The approved note for hauls under the freight minimum fee, not built yet (#3833): what changed while designing it, structure, style and what it builds on |
| [design/phone-filters/README.md](design/phone-filters/README.md) | current | The Filters drawer on phones for Market seeding and Loyalty Points (#3981): what was wrong, structure, style and how it is built |
| [design/phone-drawers/README.md](design/phone-drawers/README.md) | current | The bottom drawers every modal is on phones (#3987): what was wrong, structure, style, how it is built and what was settled |
| [design/phone-page-previews/README.md](design/phone-page-previews/README.md) | current | The approved phone layouts for reports, the newsletter, guides and posts opened over a page, and the icon that opens the full page, not built yet (#3991): what is wrong today, structure, style and what it builds on |
| [design/fitting-history/README.md](design/fitting-history/README.md) | current | The approved History tab on a fit, not built yet (#3993): one row per change with the date, what and who, and the details on a click: what changed while designing it, structure, style and what it builds on |
| [design/quiz-links/README.md](design/quiz-links/README.md) | current | The approved screens for making named quiz links and reading what came of them (#3838): structure, who may use them and what differs from the boards |
| [design/recruits-tab/README.md](design/recruits-tab/README.md) | current | The design of the Recruits tab on Corporation applications, built in #4111 ([how it works](applications/recruits.md)): how accepted pilots are getting on, for CEOs, directors and recruiters |
| [design/corporation-quiz/README.md](design/corporation-quiz/README.md) | current | The approved quiz that picks a corporation, and the bot's reply to "apply" (#3838): what changed while designing it, structure, the matching rule, style and what it builds on |
| [design/quiz-when-you-play/README.md](design/quiz-when-you-play/README.md) | current | The approved "When do you play?" step of that quiz (#4010): several times, weekdays and weekends apart, in the pilot's time and EVE time, and the test of its matching rule |
| [design/admin/README.md](design/admin/README.md) | current | The approved Admin page, being built in parts (#3844): one place for every setting, asking Claude, approving what it asks for, and undoing changes: what changed while designing it, structure, phone layout, style and what it builds on |
| [design/order-fittings/README.md](design/order-fittings/README.md) | current | The approved Fittings tab on industry orders, not built yet (#3891): using the fitting orders tool from inside an order: what changed while designing it, structure and what it builds on |
| [design/ship-orders/README.md](design/ship-orders/README.md) | current | The approved Ship orders page, not built yet (#3882): ordering fitted doctrine ships to a destination and filling those orders: what changed while designing it, structure and what it builds on |
| [design/ship-reimbursement/README.md](design/ship-reimbursement/README.md) | current | The Ship Reimbursement page as approved and built (#3862): tabs, a card for each fleet role, what a pilot has been paid, and the bar at the bottom: what changed while designing it, structure, phone layout, style and what it builds on |
| [design/pilot-achievements/README.md](design/pilot-achievements/README.md) | current | The approved pilot achievements, not built yet (#3869): stamps for deployments, fleet roles and weekly tops, administration cards, and a page for every pilot: what changed while designing them, structure, phone layout, style, the stamp files and what it builds on |
| [design/affiliations/README.md](design/affiliations/README.md) | current | The approved Affiliations pages (#3875, built), and the second round, not built yet (#4191): the list as tiles, adding a group, and Recon filling in what they find. Where we stand with each group, agreements, contacts, stagings, ship caches, structures and recommendations from kills: what changed while designing it, structure, phone layout, style and what it builds on |
| [design/timers-page/README.md](design/timers-page/README.md) | current | The Timers tabs on Universe and on a campaign (#4050): one row for each timer, what is active on top, what went where, sizes, phone layout and what it builds on |
| [design/fleet-scouting/README.md](design/fleet-scouting/README.md) | current | The approved Scouting tab on the fleet page, built (#3871), which replaced Intel > Tasks: what changed while designing it, structure, phone layout, style, Discord and what it builds on |
| [design/ship-hauling/README.md](design/ship-hauling/README.md) | current | The approved Ships tab in Freight for moving fitted ships by capital, built (#3883, [freight/ships.md](freight/ships.md)), and the shared "Who can see it" setting: what changed while designing it, structure, phone layout, style, contract limits and what it builds on |
| [design/ship-orders/README.md](design/ship-orders/README.md) | current | The approved Ship orders pages, built (#3882, [ship-orders.md](ship-orders.md)), and what differs from the images |
| [design/idle-assets/README.md](design/idle-assets/README.md) | current | The approved idle assets pages (#3880). All of it is built, hidden ([idle-assets.md](idle-assets.md)): pilots, directors, executors and freighter exports, who sees what, why it launches hidden, phone layout and what it builds on |
| [design/restock-task/README.md](design/restock-task/README.md) | current | The approved restock task: what to buy, then which ship gets what, on desktop and phone |
| [design/sourcing/README.md](design/sourcing/README.md) | current | The approved Sourcing tab on Fitting orders, built (#3889, [market-sourcing.md](market-sourcing.md)): items that spike or run out, posted for pilots to buy ahead at a fixed price: what changed while designing it, structure, how the numbers work, phone layout and what it builds on |
| [design/share-and-headers/README.md](design/share-and-headers/README.md) | current | The approved share icon on page titles and the header rule, not built yet (#3979): only tabs under a title, and every view of a shared link counted for the pilot: what changed while designing it, structure, phone layout, style and what it builds on |
| [design/page-layouts/README.md](design/page-layouts/README.md) | current | The approved standard page layouts, not built yet (#4006, #4007): five layouts, where every button goes, button wording, one bottom bar: what changed while designing it, sizes, phone layout and what it builds on |
| [design/mentors-page/README.md](design/mentors-page/README.md) | current | The approved Mentors page without its row of buttons (#4002): your classes on top, settings behind the gear, the program and its metrics in Admin: where each button went, structure, phone layout, style and what it builds on |
| [design/our-values/README.md](design/our-values/README.md) | current | The approved Our values page, not built yet (#4029): seven cards with a Sneak each, the exact words, sizes, the rules for drawing Sneak, and new pictures for two Alliance cards |
| [design/past-fleets/README.md](design/past-fleets/README.md) | current | The Fleet history list as built (#4017): mining fleets show what they mined, other fleets ISK destroyed and lost: what went where, sizes, phone layout and what it builds on |
| [design/our-story/README.md](design/our-story/README.md) | current | The Our story front page and chapters as built (#4024): a cover for every chapter, and chapters that start with the story: what changed while designing it, structure, phone layout, style and what it builds on |
| [design/fittings-cards-and-tabs/README.md](design/fittings-cards-and-tabs/README.md) | current | The changes to the fittings list (#4046): four tabs and a More menu, cards that open with one tap, and Download as an icon after share: what changed while designing it, structure, style and what it builds on |
| [design/link-previews/README.md](design/link-previews/README.md) | current | The approved link previews for Discord, Reddit and Google (#4025), built as described in [link-previews.md](link-previews.md): one picture template, corporation pictures made from their slides, the words and art for 20 pages, sitemap gaps: what changed while designing it, sizes and what it builds on |
| [design/fitting-detail-view/README.md](design/fitting-detail-view/README.md) | current | The approved page and viewer for one fit, not built yet (#4062): the game's fitting ring with CPU and power grid in use, a Skill plan with the swaps, one page for every screen size: what changed while designing it, sizes, the ring's spacing and what it builds on |
| [design/fitting-viewer/README.md](design/fitting-viewer/README.md) | current | The approved simpler fitting viewer, not built yet (#4287): no Copy on a doctrine's ships, four tabs with Purchase and History, what went where, sizes and what it builds on |
| [design/supply-chain/README.md](design/supply-chain/README.md) | current | The Supply Chain list and product pages (#4053): ISK moved a month and how it moves, for ships, components and materials: what changed while designing it, structure, phone layout, style and what it builds on |
| [design/corporation-members/README.md](design/corporation-members/README.md) | current | The approved Members tab on a corporation page, not built yet (#4066): a list that fits the page, checkboxes with an action bar, and an opened pilot in columns: where everything went, what changed while designing it, sizes, phone layout and what it builds on |
| [design/corporation-slides/README.md](design/corporation-slides/README.md) | current | The approved limits for the slides on Our corporations, not built yet (#4064): 160 characters of text, two-line names, sizes that follow the window's height: why, sizes and what it builds on |
| [design/our-corporations-page/README.md](design/our-corporations-page/README.md) | current | The approved simpler Our corporations page, not built yet (#4282): five logos with arrows, timezones on the slide, the quiz and Bring your corporation beside the row: sizes and what it builds on |
| [design/fleet-schedule-filters/README.md](design/fleet-schedule-filters/README.md) | current | The approved filters on Fleet Schedule, not built yet (#4075): one row with only the kinds on the schedule, and a menu for the place: where everything went, sizes and what it builds on |
| [design/cancelled-fleets/README.md](design/cancelled-fleets/README.md) | current | How cancelled fleets leave Fleet Schedule once seen (#4230): what counts as seen, the link that shows them again, filters and the empty page, and what it builds on |
| [design/doctrine-variants/README.md](design/doctrine-variants/README.md) | current | The approved Navy variant for doctrines, not built yet (#4255): a toggle that swaps the ships, a list of ships for each variant, a default for each staging, and a fleet that says which it is: the rules, the words and what it builds on |
| [design/doctrine-tabs/README.md](design/doctrine-tabs/README.md) | current | The approved doctrines list in tabs, not built yet (#4280): one tab for the deployment and one for the home staging, no search: why it changed, the rules, sizes and what it builds on |
| [design/fleet-seats/README.md](design/fleet-seats/README.md) | current | The approved Invites tab on a fleet, not built yet (#4201): ship cards, the pilots most likely to come first, picks for several ships in one send: where everything went, how the chance of coming is worked out, sizes and what it builds on |
| [design/guide-covers/README.md](design/guide-covers/README.md) | current | The approved guide covers, not built yet (#4048): a picture for every guide in Mim's three skies, the rule for any cover and the check that measures it, full row cards for overview guides: what changed while designing it, sizes and what it builds on |
| [design/deployment-update/README.md](design/deployment-update/README.md) | current | The approved Deployment Update card (#4168): a card that pops in with the campaign's art and leaves by itself, instead of the tab on the bottom bar: behavior, sizes, how the picture is made and what it builds on |
| [design/visual-character/README.md](design/visual-character/README.md) | current | The approved return of art, backgrounds and motion to Fittings, the fit page, the menu pages and the shared header, not built yet (#4177): what was lost, sizes, which background each page has, motion rules and what it builds on |
| [design/inviting-members/README.md](design/inviting-members/README.md) | current | How the way to invite pilots to a tribe group was designed (#4198, built): a pop-up that opens empty, one shared toast and when to use it, and invited pilots in the member lists: what is wrong today, where everything went, sizes and what it builds on |
| [design/retire-intel/README.md](design/retire-intel/README.md) | current | The approved end of the Intel page (#4246, built): Universe as cards, Affiliations with a Capitals tab, capitals as a scouting task, combat logs inside the fleet: where everything went, what is dropped, redirects and what the build needs |
| [design/agreements/README.md](design/agreements/README.md) | current | The approved agreements with other groups (#4253, built): an Agreements tab, terms for each side, the four audiences and how the site knows them, and what the build settled |
| [design/coalitions/README.md](design/coalitions/README.md) | current | The approved coalitions and the Agreements tab on Affiliations, not built yet (#4278): many alliances with one standing, one page and one set of agreements, and every agreement in one list: what changes, structure, phone layout, what it builds on and what is open |
| [design/toasts/README.md](design/toasts/README.md) | current | The approved standard for toasts on every page, not built yet (#4243): what becomes a toast, what stays in the page, the words, sizes, what the build needs, and an audit of all 261 messages |
| [design/toasts/audit.md](design/toasts/audit.md) | current | Every message and action on the website on January 1, 2027, by area: what it says today, what it becomes, and the file (#4243) |
| [design/discord-bot-permissions/README.md](design/discord-bot-permissions/README.md) | current | The approved choices for what our Discord bot may do on a server (#4210, built): what each use asks for, changing and reducing it, taking Administrator off, and what it builds on |
| [design/shared-corporation-discord/README.md](design/shared-corporation-discord/README.md) | current | The approved screens for adding other corporations to a corporation's Discord (#4236, built) |
| [design/search-and-filters/README.md](design/search-and-filters/README.md) | current | The approved standard for search, filters, menus and sort on every list, not built yet (#4196): one line at one height, the order of its parts, open menus, phones, sizes and what it builds on |
| [design/scouting-posts/README.md](design/scouting-posts/README.md) | current | The scouting posts in Discord (#4188): one post for each fleet that updates itself, Take in Discord, and reminders up to the fleet time: behavior, reminder rules, Discord's limits and what it builds on |
| [design/dual-citizens/README.md](design/dual-citizens/README.md) | current | The approved dual citizen flag, not built yet (#4232): who can flag a pilot, the box on the account page that asks for their other character, what recruiters and leaders see, and what it builds on |
| [frontend-sde.md](frontend-sde.md) | current | The frontend's local SDE SQLite snapshot: where it lives, the pinned build, upgrading it |
| [architecture/patterns.md](architecture/patterns.md) | current | The patterns to reuse (tasks, queues, caching, ESI, Discord, auth, htmx, Rust) and how a new one is justified |
| [architecture/settings-changes.md](architecture/settings-changes.md) | current | Admin › Changes: how a settings save records its old and new values, who sees which change, what Undo does and refuses, and how to add a setting |
| [architecture/assistant-actions.md](architecture/assistant-actions.md) | current | What a pilot's assistant may change (#3850): done right away or approved by the area's chief, how a request works, and what a setting needs before a tool can change it |
| [architecture/external-limits.md](architecture/external-limits.md) | current | ESI error limit and token buckets, Discord and zKillboard pacing, worker, memory and deploy limits a feature must fit |
| [architecture/feed-and-rollups.md](architecture/feed-and-rollups.md) | current | Killmail feed: ingest, monitored systems, rollups and their readers |
| [intel/affiliations.md](intel/affiliations.md) | current | Intel affiliation database: blocs, pets and associates learned from kill history, review, and who reads it |
| [intel/structure-hitlist.md](intel/structure-hitlist.md) | current | Structure hitlist and condition: who marks targets and records what a scout saw |
| [intel/capital-intel.md](intel/capital-intel.md) | current | Capital intel for FCs: tracked alliances' capital pilots, the zKill job that gathers them, who may see it |
| [learning/mentors.md](learning/mentors.md) | current | Learning Center tabs and one-to-one mentor classes: matching, request life, Discord DMs, classes, metrics |
| [learning/skill-plans.md](learning/skill-plans.md) | current | Skill plans owned by Readiness: import from EVE, retire, delete, links to doctrines and fittings, and the pilot's readiness view |
| [notifications/channel-forwarding.md](notifications/channel-forwarding.md) | current | Which Discord channel gets the fleet schedule, pings, timerboards and intel: one table of rules, boards, pings and who can see corporation channels |
| [architecture/character-sync.md](architecture/character-sync.md) | current | Character ESI sync: per-section intervals and audiences, the paced scheduler, freshness tracking, the fanout/shadow/scheduled rollout |
| [eveonline/character-roles.md](eveonline/character-roles.md) | current | Character roles: the grid pilots set them in, who set them, and which skills fill them in |
| [architecture/celery-queues.md](architecture/celery-queues.md) | current | Celery queues and workers, task standards (dedupe, routing, fast lane), Sentry queue monitoring |
| [architecture/cached-aggregates.md](architecture/cached-aggregates.md) | current | Heavy aggregates: computed by Celery, read from the cache (`CachedRollup`), Redis-tolerant |
| [mumble-architecture.md](mumble-architecture.md) | current | Fleet voice on Mumble: access rules, leases, sign-in, the voice service and its Redis contract |
| [achievements.md](achievements.md) | current | Pilots' stamps: deployments, fleet roles, weekly tops, positions; what counts, adding a deployment's stamp, who sees a pilot's page |
| [campaigns/ally-fleets.md](campaigns/ally-fleets.md) | current | Allied FCs scheduling fleets for a campaign: who may, pings, live audience, auto-cancel, SRP |
| [campaigns/timeline.md](campaigns/timeline.md) | current | The Overview's timeline of phases and the first-visit notice, set in Settings › Basics |
| [campaigns/timer-api.md](campaigns/timer-api.md) | current | Tokens that let an ally or third party send timers to a campaign: minting, revoking, the endpoint, rate limit |
| [architecture/monitoring.md](architecture/monitoring.md) | current | Website error monitoring: the browser Sentry tunnel (`/api/relay`), what the SDK filters and why, the opaque user id |
| [architecture/deploys.md](architecture/deploys.md) | current | Production deploys without downtime: `docker rollout`, the Traefik `edge` proxy, healthchecks, migration rules |
| [architecture/nav-click-latency-plan.md](architecture/nav-click-latency-plan.md) | current | Faster nav clicks: gates cache, parallel backend calls, Campaigns and Fleets skeletons, and what was measured |
| [market-pricing.md](market-pricing.md) | current | Which market price source to use where |
| [market-seeding.md](market-seeding.md) | current | What to bring to a staging market, seeding orders, the live market report |
| [market-sourcing.md](market-sourcing.md) | current | Sourcing: parts for fitting orders that pilots buy ahead of time: what is recommended, prices, limits, claims and how they end |
| [ship-orders.md](ship-orders.md) | current | Ship orders: ordering fitted doctrine ships, supplying them, prices, contract checks, and turning it on |
| [freight/pricing.md](freight/pricing.md) | current | Freight quotes: freeform formula, core routes, system bank, blocked stations, discount codes, PushX check |
| [freight/ships.md](freight/ships.md) | current | Freight › Ships: moving doctrine ships in a capital's ship bay; booking, limits, contract checks, haulers, messages, and turning it on |
| [industry/lp-buyback.md](industry/lp-buyback.md) | current | LP buyback orders: tiers, states, timers, Discord threads |
| [industry/orders.md](industry/orders.md) | current | An industry order's page: its tabs, informal LP offers, and how what it needs is worked out |
| [industry/lp-sales.md](industry/lp-sales.md) | current | Pilots buying LP or blueprints from us: prices, settings, states, tickets |
| [industry/invention-planner.md](industry/invention-planner.md) | current | T2/T3 in the build planner: invention data, maths, root copy, costs, API and UI |
| [industry/build-profit.md](industry/build-profit.md) | current | The build planner: profit of one or several items at every location, what is built or bought, invention, settings, ships worth building, and saved plans with their steps |
| [industry/planner-facilities.md](industry/planner-facilities.md) | current | Planner facilities from reported structures and their scanned fits: bonuses, taxes, FW bonus, which structure runs a job |
| [industry/order-fits.md](industry/order-fits.md) | current | "Fitting included" on an order line: the hull plus a fit the builder delivers, m3, copy EFT, Jita fitting order |
| [capabilities/capability-engine-design.md](capabilities/capability-engine-design.md) | current | Character capability engine: computed skill requirements per doctrine fitting, the fit check, readiness, accounts, SDE updates |
| [fittings.md](fittings.md) | current | Change history of fittings and doctrines: what is recorded, who and why, the hash chain, the hourly check, restoring, its limits |
| [idle-assets.md](idle-assets.md) | current | Every ship our pilots own, by pilot, corporation and alliance: why one is idle, who sees what, privacy, what the asset sync keeps for it, and how to open it |
| [fleet-ships-and-refits.md](fleet-ships-and-refits.md) | current | Fleet ship lists, refits and in-game fittings |
| [fleets/after-action-reports.md](fleets/after-action-reports.md) | current | After action reports: writing one on the fleet, the #aars thread the bot keeps, screenshots, drafts |
| [fleets/scouting.md](fleets/scouting.md) | current | Scouting a fleet's FC asks Recon for: the Scouting tab, who counts as hostile, the Discord post and DM, setup |
| [universe/jump-planner.md](universe/jump-planner.md) | current | Planning a capital's jumps: the plans and timer rules, where it can dock, the warzone, losses, how it works |
| [fleets/share-the-fight.md](fleets/share-the-fight.md) | current | Asking every fleet for a video, combat logs and screenshots: the cards, the Media tab, the Discord post, who may share, see and remove |
| [fleets/battle-reports.md](fleets/battle-reports.md) | current | Battle reports at /brs: sources, limits, the build, named sides, API |
| [fleets/fc-mail.md](fleets/fc-mail.md) | current | FC mail: an FC mails their fleet's pilots from their own character: who, recipients, batches of 50, ESI limits, retries, CSPA refusals |
| [fleets/fleet-on-alt.md](fleets/fleet-on-alt.md) | current | Running a fleet on an alt: the start finds the boss character, the main stays the FC, public pages show only the alt |
| [fleets/invite-rsvp.md](fleets/invite-rsvp.md) | current | Answering a fleet invite: I'm available / I'm not available buttons, the 10-minute sign-up link with no login, High/Medium/Low confidence |
| [fleets/mining-tracking.md](fleets/mining-tracking.md) | current | Mining fleets: Track mining, per-stint ESI ledger readings (start, every 15 minutes, end), results per pilot on the Mining tab |
| [fleets/private-fleets.md](fleets/private-fleets.md) | current | Private (invite-only) fleets: waves of Discord invites, the coordination thread, seats and who is likely to fill them, declassifying |
| [learning/isk-generation-guides.md](learning/isk-generation-guides.md) | current | ISK Generation guides (hub, Faction Warfare, Abyss, Industry) and the live reactions tracker: snapshot, rules, API, partial |
| [fleets/srp-claims.md](fleets/srp-claims.md) | current | SRP claims: submitting a loss from the fleet, the 7 days, the fit check, what the SRP team sees, and where the numbers on the Ship Reimbursement page come from |
| [fleets/fleet-role-training-plan.md](fleets/fleet-role-training-plan.md) | current | Fleet Roles guides: the template, simulators, certificates, Training tab links, and what is not built yet |
| [tribes/tribe-publishing.md](tribes/tribe-publishing.md) | current | Tribe groups publishing posts, fleets and Discord events: rules, data, permissions, API |
| [tribes/group-fleet-roundup.md](tribes/group-fleet-roundup.md) | current | Daily 5-day roundup of a group's fleets, and forwarding group fleet posts to a corporation's own Discord |
| [tribes/tribe-invitations.md](tribes/tribe-invitations.md) | current | Chiefs inviting pilots to a tribe group: Discord DM, join without review, API |
| [tribes/interim-chiefs.md](tribes/interim-chiefs.md) | current | Chiefless tribes and groups: interim chief fallback, chief seats on the Members tab, the 30-day rule, volunteers the executor appoints |
| [tribes/tribe-structure.md](tribes/tribe-structure.md) | current | Creating, renaming and archiving tribes and groups, and changing chiefs, on the site: who (People Team), the API, Discord roles |
| [tribes/moving-groups.md](tribes/moving-groups.md) | current | Moving groups to another tribe (move_tribe_groups): what stays on the group, tribe roles, the Combat move, undoing it |
| [tribes/group-settings.md](tribes/group-settings.md) | current | What a group's chiefs change on its Settings tab: requirements (skills, ships, staging locations), ranks and their Discord roles, giving members ranks on the Members tab, API |
| [tribes/membership-review.md](tribes/membership-review.md) | current | Chiefs reviewing applications and members: the queue, why a pilot qualifies (hulls and where they are, skills, activity, trial), approve with a note, decline with a reason and a wait, Discord DMs, the audit log, API |
| [tribes/mining-leaderboard.md](tribes/mining-leaderboard.md) | current | The Mining Activity tab: what each figure counts, who sees names, the monthly goal proposal and confirmation |
| [applications/rejection-reasons.md](applications/rejection-reasons.md) | current | Corporation applications: why a reviewer denied one, recruiters only; the applicant's notice points to other corporations |
| [applications/own-application.md](applications/own-application.md) | current | The signed-in pilot's own application on a corporation's page: its states, moving it to another corporation, suggestions after a no |
| [dual-citizens.md](dual-citizens.md) | current | Dual citizens: who gets flagged, the character their account page asks for, the login with public scopes, and when the flag ends |
| [applications/corporation-quiz.md](applications/corporation-quiz.md) | current | The corporation quiz: its matching rule, named recruitment links and what they count, and the bot's reply to "apply" with its go-live steps |
| [applications/recruits.md](applications/recruits.md) | current | Corporation applications > Recruits: how the pilots accepted in the last 6 months are getting on, who sees which, what each status means |
| [applications/associates.md](applications/associates.md) | current | Bringing a corporation into Associates: what the site checks in ESI, the request, the BUILD help ticket and its buttons, who accepts, the hourly sweep |
| [applications/stall-nudges.md](applications/stall-nudges.md) | current | Corporation application threads: hourly stall nudges to recruiters or the applicant, once per quiet stretch, pausing |
| [exits/exit-flow-design.md](exits/exit-flow-design.md) | current | Corporation exit flow (#3198): departures, CEO answers, can't-rejoin flags, recruiter alerts, exit surveys |
| [exits/exit-flow-plan.md](exits/exit-flow-plan.md) | historical | Corporation exit flow (#3198): the build plan |
| [tasks/README.md](tasks/README.md) | current | Tasks: what waits on each pilot, team work up for grabs, projects and templates, and the rules that keep it light |
| [esi_health.md](esi_health.md) | current | ESI health: characters to re-add, director tokens, scope changes and the Discord message superusers send |
| [corporation-member-activity.md](corporation-member-activity.md) | current | A corporation's Members tab measuring PvP, mining or both: the setting, mining ledger and buyback figures, API |
| [timezones.md](timezones.md) | current | Pilot timezones (declared and inferred from activity) and the USTZ/EUTZ/AUTZ Discord roles |
| [page-progress/architecture.md](page-progress/architecture.md) | current | Page progress tracking: data model and API |
| [page-progress/frontend.md](page-progress/frontend.md) | current | Wiring page progress into a page |
| [notifications/README.md](notifications/README.md) | current | The notifications system |
| [notifications/adding-a-notification.md](notifications/adding-a-notification.md) | current | Adding a notification type |
| [notifications/eve-mail.md](notifications/eve-mail.md) | current | EVE mail to any character, on the site or not: which call to use, and adding a mail |
| [notifications/industry-orders.md](notifications/industry-orders.md) | current | Industry order notifications |

## Auth

| Document | Status | About |
| --- | --- | --- |
| [auth/README.md](auth/README.md) | current | Overview of authentication and authorization |
| [auth/authentication.md](auth/authentication.md) | current | Login, JWTs, Discord identity |
| [auth/authorization.md](auth/authorization.md) | current | PilotFeature evaluation |
| [auth/feature-catalog.md](auth/feature-catalog.md) | current | Every feature code, its scope and default wiring |
| [auth/frontend-feature-gating.md](auth/frontend-feature-gating.md) | current | Frontend gates and how they map to features |
| [auth/migration.md](auth/migration.md) | current | Retiring legacy permissions |
| [auth/discord-groups.md](auth/discord-groups.md) | current | Discord roles and auth group membership |
| [auth/discord-groups-verification.md](auth/discord-groups-verification.md) | current | Live Discord sync verification playbook |
| [auth/discord-bot-permissions.md](auth/discord-bot-permissions.md) | current | What our bot may do on a Discord server: picking it, changing it, reading it back, taking Administrator off |
| [auth/agent-discord-access.md](auth/agent-discord-access.md) | current | Claude reading and posting in Discord through the backend's MCP endpoint: keys, tools, post targets, audit |
| [auth/agent-esi-access.md](auth/agent-esi-access.md) | current | Claude calling ESI as any character (or granted ones) through the backend's MCP endpoint: grants, tools, limits, audit |
| [auth/agent-pilot-sign-in.md](auth/agent-pilot-sign-in.md) | current | Pilots connecting Claude to their own account: OAuth 2.1 sign-in, tools by role, the permission matrix, tokens, kill switches |
| [auth/agent-reddit-access.md](auth/agent-reddit-access.md) | current | Claude reading allowed subreddits, posts and comments through the backend's MCP endpoint: tools, allowlist, limits, audit |
| [auth/agent-media-access.md](auth/agent-media-access.md) | current | Agents reviewing member media and drafting posts through the media MCP tools; never approving or publishing |

## Operations

| Document | Status | About |
| --- | --- | --- |
| [operations/infrastructure-overview.md](operations/infrastructure-overview.md) | current | The system on one page: the sites pilots reach, the layers on the host, the outside services we depend on and what breaks when each is down |
| [operations/production-host.md](operations/production-host.md) | current | What runs on the production server and where: nginx, `edge`, the Compose services, the host MariaDB, the deploy gate, host scheduled jobs, monitoring, rebuild order |
| [operations/maintenance.md](operations/maintenance.md) | current | Routine upkeep: what runs on its own, weekly, monthly and quarterly checks, reboots, image pinning and upgrades |
| [operations/access-and-secrets.md](operations/access-and-secrets.md) | current | Access by role, where each kind of secret lives, rotation, and the offboarding checklist |
| [operations/backups.md](operations/backups.md) | current | Database backups and point-in-time recovery: what is protected, how it works, monitoring, limits, who holds the keys |
| [operations/restore-runbook.md](operations/restore-runbook.md) | current | Step-by-step restore to an isolated instance, the dropped-table variant, validation checklist |
| [operations/restore-drill.md](operations/restore-drill.md) | current | The quarterly restore drill checklist |
| [operations/reversibility.md](operations/reversibility.md) | current | What each production action takes to undo (read, re-sync, restore, never), and when a person has to approve; used by the `task-handoff` skill |
| [operations/incident-response.md](operations/incident-response.md) | current | Incident response: severities, roles, the steps from noticing to review, and first moves for the incidents we expect |
| [operations/disaster-recovery.md](operations/disaster-recovery.md) | current | Disaster recovery targets (RPO and RTO per system, agreed for the site and database), recovery order after losing the host, and the gaps to close |
| [creators/official-accounts.md](creators/official-accounts.md) | current | Linking the alliance's own YouTube, Twitch and Reddit accounts (superusers, Django admin) |
| [media/README.md](media/README.md) | current | Member videos to YouTube and screenshots to Instagram: submit, spec check, agent review, superuser approval, the publishing setup page |
| [media/footage-library.md](media/footage-library.md) | current | The footage library: storing original recordings in parts from any computer, finding and describing them, setting up its bucket |
| [media/member-uploads-design.md](media/member-uploads-design.md) | historical | The design behind member media publishing: quality gates, retention, ownership, cost, risks |

## Desktop app

| Document | Status | About |
| --- | --- | --- |
| [desktop/ccp-third-party-guidelines.md](desktop/ccp-third-party-guidelines.md) | current | CCP third-party rules every desktop feature must pass |
| [desktop/overlay-technology.md](desktop/overlay-technology.md) | current | Why the overlay is built the way it is |

## Historical

| Document | Status | About |
| --- | --- | --- |
| [campaigns/fw-campaigns-plan.md](campaigns/fw-campaigns-plan.md) | historical | Original FW campaigns plan (built in #2787); current behaviour is in `backend/campaigns/README.md` |
| [archive/mumble-removed-stack.md](archive/mumble-removed-stack.md) | historical | The old, removed Mumble voice stack |
| [archive/plans/pilotfeature_authorization_1115fb1f.plan.md](archive/plans/pilotfeature_authorization_1115fb1f.plan.md) | historical | PilotFeature authorization plan (shipped in #2430) |
| [archive/plans/planetary_interaction_alliance_feature_85238dfb.plan.md](archive/plans/planetary_interaction_alliance_feature_85238dfb.plan.md) | historical | Planetary interaction plan (shipped in #2021) |
| [archive/plans/tribes_app_overhaul_1199c279.plan.md](archive/plans/tribes_app_overhaul_1199c279.plan.md) | historical | Tribes app plan (shipped in #1977) |
| [archive/runbooks/supply-tribe-merge.md](archive/runbooks/supply-tribe-merge.md) | historical | One-off Industry + Market → Supply tribe merge runbook |

Working notes under docs/research are not indexed.
