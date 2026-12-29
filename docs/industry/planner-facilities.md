# Planner facilities

The industry planner, order pricing and the buyback refine estimate cost builds with **reported locations and their scanned fittings**. Before December 2026 they used six hardcoded profiles (#3436). Huola's Tatara was assumed to have a Reprocessing Monitor II, but the scan showed a Monitor I, so the planner showed about three points of refine yield pilots could not get.

## What a facility is

A facility is a solar system that has at least one reported structure (`EveLocation`) that the planner can cost jobs in:

- its scan (`EveLocation.fitting`) has industry rigs or industry services (`structures.capabilities.is_industry`), or
- it is an engineering complex or refinery (`type_id` Raitaru, Azbel, Sotiyo, Athanor, Tatara) with no scan yet.

A structure with no `type_id` is costed without any hull bonus. One with scanned rigs and no type is listed under **Needs attention** on `/structures/manage/`. A ship scan paste on its page that also holds the structure's own d-scan line fills the missing type; it never changes a type already set. A structure manager corrects a wrong type in the Django admin or with `type_id` / `clear_type_id` on `PATCH /api/structures/locations/{id}`.

Which structures count depends on who sees the result:

- **The planner** (facility list, facility card, plans, invention quotes, refine rate) names structures to whoever opens it, so it only uses public structures (audience "Everyone").
- **Internal costing** names no structure, so it uses every reported location that isn't deleted, whatever its audience: the buyback refine rate (`fill_purchase`), order pricing (`plan_product_unit_cost`) and the order profit summaries (`build_orders_profit_summary`). These run under `reported_facilities.internal_costing()` (or the `costs_internally` decorator). An alliance-only refinery therefore sets the buyback refine rate but is never named on the planner card.

The key is the system name in lower case (`amamake`, `old-man-star`). The six original keys (`amamake`, `auner`, `basgerin`, `gukarla`, `huola`, `resbroko`) always resolve, even with no reported structure, so saved plans, order pricing (`plan_costing.DEFAULT_FACILITY_KEY`) and the guide export keep working. Such a facility has no structure or rig bonuses.

Code: `backend/industry/helpers/reported_facilities.py`. `facility_profiles.py` keeps the data types and the getters everything else calls (`get_facility_profile`, `get_facility_reprocessing`, `get_facility_refine_rate`, `facility_exists`).

## Where the numbers come from

| Input | Source |
|---|---|
| Role bonuses (ME, TE, job cost) | The hull (`HULLS` in `reported_facilities.py`) |
| Rig bonuses and tier | The scanned rigs, through `structures.capabilities.rig_bonuses`, so the structure cards and the planner show the same numbers |
| Security band | `EveSolarSystem.security_status` (missing: lowsec) |
| Facility tax | `EveLocation.industry_facility_tax` (empty: 0.75%, assumed) |
| Reprocessing tax | `EveLocation.reprocessing_tax` (empty: 2.5%, assumed) |
| Faction warfare cost bonus | `IndustrySystemCostBonus` per system (none: 0%) |
| Cost indices | ESI, cached in `IndustrySystemCostIndex` (unchanged) |

An empty tax is unknown. The structure browser cards show no tax for it (`facility_tax: null`). The planner still costs with the freeport default and labels it: the facility API sends `facility_tax_assumed` (and `reprocessing.facility_tax_assumed`), and the card shows "0.75% (assumed)".

Any signed-in pilot who can see a structure can suggest its facility tax, reprocessing tax or the system's faction warfare discount on its page (`/structures/<id>/#structure-taxes`; the planner's facility card links there as "Wrong tax?"). The suggestion (`structures.LocationTaxRequest`) waits on `/structures/manage/` until a structure manager approves or declines it; nothing changes before that. Approving writes the taxes to the location and the discount to `IndustrySystemCostBonus`, which covers every structure in the system, and adds who suggested and who approved it to the structure's history. A pilot can have one suggestion waiting per structure. Code: `backend/structures/tax_requests.py`.

Managers can also edit the taxes in the Django admin under the location's **Industry planner** section, and the FW bonus under **Industry system cost bonuses**. The migrations keep today's values: −50% in Amamake, Huola, Gukarla and Resbroko, and the EveGuru taxes (1% and 3%) on the Auner "Guru" structures.

## Which structure runs a job

Each job class (ships, components, modules, reactions, science) runs in the structure in the system that does it best for that product: highest combined ME, then TE, then job-cost bonus, then lowest tax. A structure runs the jobs its scanned services allow. A scan without services, or no scan, falls back to what the hull is for (engineering complex: manufacturing and science; refinery: reactions and reprocessing) and what its rigs speed up.

Reprocessing uses the refinery with the best base yield: `(50 + Rm) × (1 + Sec) × (1 + Sm)`. Rm comes from a Reprocessing Monitor or an Asteroid Ore Grading Processor (T1 1, T2 3), Sec from the security band (only with a rig), and Sm from the hull (Tatara 5.5%, Athanor 2%).

Narrow rigs only speed up their own products (`NARROW_RIG_CATEGORY_JOBS` in `facility_profiles.py`, product groups in `build_planner.classify_job`):

| Rig category | Counts for |
|---|---|
| Basic small, medium, large ships | T1 hulls of that size; freighters are large |
| Advanced small, medium, large ships | T2 hulls of that size; subsystems are advanced medium, jump freighters advanced large |
| Capital ships | Carriers, dreadnoughts (lancers too), FAX, capital industrials, command carriers. Not supers or titans: only the XL ship rig covers them |
| Capital components | Capital Construction Components (group 873) |
| Advanced capital components | Advanced Capital Construction Components (group 913) |
| Ammunition | Charges (category 8) |
| Drones and fighters | Drones and fighters (categories 18, 87) |

The hull lists are the game's rig target filters (`SHIP_RIG_GROUP_CATEGORY` in `build_planner.py`). Group 4902 is in both medium lists, so either medium rig counts for it. Only the XL ship rig, which names no size, counts for every ship.

Any other job gets only its class's broad rigs (Ships, Structure components, Advanced components, Modules); with none fitted it gets the hull's role bonuses. A Basic Capital Component rig gives a T2 component nothing, and a Thukker rig gives capital parts its larger capital-part bonus but other components its normal one.

Known simplifications:
- The facility card's one facility tax is from the structure that runs ship jobs with no sized rig in play. With sized rigs in different structures, a hull's job can run, and be taxed, elsewhere; job costs use the right tax.
- Broad rigs count for every job of their class: the XL Ships rig also counts for a product built as a ship job that isn't a ship, and a Structure components or Advanced components rig for every component (fuel blocks, R.A.M., T2 and capital parts).
- One reactor rig counts for every reaction, whichever family it is for, and an Invention rig counts for copying too.

## Caching

Each facility is built once (about four queries plus parsing every rig) and cached per process for `PLANNER_FACILITY_CACHE_SECONDS` (60 by default), keyed by audience and key; so is the key-to-system map. Saving or deleting an `EveLocation` or an `IndustrySystemCostBonus` clears the cache in the process that saved it; other workers see the change when their copy expires. Tests set the period to 0 (`app/settings_test.py`) because rolled-back rows send no signal; the cache tests turn it back on.

## What pilots see

The facility card lists the scanned structures by their real names, links each one to its location page, and shows when its fit was scanned. A structure with no scan says it is costed without rig bonuses. A manufacturing or reaction rig in the structure the planner uses says what that rig alone gives, not the best of the rigs beside it; the planner's rig tooltips show the same text. The refine yield tooltip names the rig and structure the yield comes from (for example "L Reprocessing Monitor I — Huola - Hydra Reactor and Refinery").

Scans are pasted by pilots on the location page (`POST /api/structures/locations/{id}/fitting`). The planner reads the latest one; there is no ESI fitting sync.
