# ISK Generation guides and the reactions tracker

The Learning Center's ISK Generation guides: a hub and one page per way to make money, plus a live
reactions tracker inside the Industry guide.

## Pages

| URL | What |
|---|---|
| `/learning/guides/isk-generation/` | Hub, laid out like the Fleet Roles hub: where to start, how each guide works, the three guides as `RoleTile`s, then every guide on one ISK-an-hour axis |
| `/learning/guides/faction-warfare-isk-guide/` | Faction Warfare: plexes, ships, friends, alts, the math, selling LP |
| `/learning/guides/abyss-isk-guide/` | Abyssal Deadspace: filaments, ships, rooms, groups, alts, getting home |
| `/learning/guides/industry-isk-guide/` | Industry: what to build, skills, blueprints, costs, reactions, the tracker |

The guides are registered in `frontend/app/src/data/guides/index.ts` (category ISK Generation; only the hub
shows in the catalog). The hub's cards and figures are in `src/data/isk-guides/index.ts`; each guide's copy is
in `src/data/isk-guides/<slug>.ts`, rendered by its section components in
`src/components/blocks/isk-guide/<slug>/`.

Shared pieces in `src/components/blocks/isk-guide/`:

- `IskGuideRoute`: SEO, page progress, the ISK Generation breadcrumb and one `FittingView` for the ship cards.
- `IskHero`, `IskSection`: the lede, three headline figures, numbered section links, and each section's heading.
- Ship cards (`FwShips`, `AbyssShips`, `IndustryPath`) use row subgrid, so names, figures and buttons line up
  across a row of cards whatever a hull's name length.
- `IskAlts`, `IskMath`, `IskDeeper`: the multi-account table, the "alts pay for themselves" ledger, and the
  videos/reading list.
- `isk_guide.scss`: the shared label, figure, bar and panel classes, the `--isk-accent` colours, and the
  `.isk-loop` diagram (four steps with arrows, rows lined up) that every guide's loop section uses.

Figures are the ones reviewed in the design (December 2026), except the Faction Warfare Sell section, which
reads the Tribal Liberation Force standard and express rates from the loyalty desk when the page renders and
hides the express tile when express is off.

## Reactions tracker

Every reaction formula priced each hour at each alliance refinery, with how steady its profit has been.

- **Snapshot**: `IndustryReactionSnapshot` (`backend/industry/models/reactions.py`), one row per refinery
  with every formula in `rows`. Rebuilt by `rebuild_reaction_snapshots_task` hourly at :30, after the cost
  index sync (`industry/helpers/reaction_profit.py`).
- **Refineries**: public structure locations with a reactor rig. Tatara or Athanor from the hull, or from the
  rig size when the hull is unknown.
- **Per formula** (Reactions V): run time with the structure and rig bonuses, materials rounded per job, job
  fee from `job_installation_cost` (reaction cost index, FW system bonus, 4% SCC, facility tax), revenue at
  Jita sell less 4%. Also the instant-sale figure (Jita buy), the input capital, and Jita volume in slots a day.
- **Steadiness**: 90 days of Forge history for the product and every input give the share of days in profit
  and the 10th/50th/90th percentile per slot-day.
- **Rules** (`industry/helpers/reaction_plan.py`): steady = in profit on 81+ of 90 days. Depth by the slots a
  day Jita buys: Deep 20+, Medium 5–20, Shallow 1–5, Thin under 1. The slot plan fills 11 slots from steady
  reactions in Medium or Deep markets, each capped at a tenth of what Jita buys.
- **API**: `GET /api/industry/reactions?refinery=<location_id>&mode=sell|instant` (public). Without a
  refinery it picks the one whose plan does best on a typical day.
- **Site**: `/partials/reactions_tracker_component`, loaded lazily in the Industry guide's Tracker section;
  refinery and sell/instant chips re-request it with htmx. Components in
  `src/components/blocks/isk-guide/tracker/`, display maths in `src/helpers/isk_tracker.ts`.

Prices and history come from the existing market pipeline (see `docs/market-pricing.md`); the rebuild queues
history for reaction types that are missing it.
