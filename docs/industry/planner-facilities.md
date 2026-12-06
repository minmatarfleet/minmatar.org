# Planner facilities

The industry planner, order pricing and the buyback refine estimate cost builds with **reported locations and their scanned fittings**. Before December 2026 they used six hardcoded profiles (#3436). Huola's Tatara was assumed to have a Reprocessing Monitor II, but the scan showed a Monitor I, so the planner showed about three points of refine yield pilots could not get.

## What a facility is

A facility is a solar system that has at least one **public** reported structure (`EveLocation`, audience "Everyone") that the planner can cost jobs in:

- its scan (`EveLocation.fitting`) has industry rigs or industry services (`structures.capabilities.is_industry`), or
- it is an engineering complex or refinery (`type_id` Raitaru, Azbel, Sotiyo, Athanor, Tatara) with no scan yet.

The key is the system name in lower case (`amamake`, `old-man-star`). The six original keys (`amamake`, `auner`, `basgerin`, `gukarla`, `huola`, `resbroko`) always resolve, even with no reported structure, so saved plans, order pricing (`plan_costing.DEFAULT_FACILITY_KEY`) and the guide export keep working. Such a facility has no structure or rig bonuses.

Code: `backend/industry/helpers/reported_facilities.py`. `facility_profiles.py` keeps the data types and the getters everything else calls (`get_facility_profile`, `get_facility_reprocessing`, `get_facility_refine_rate`, `facility_exists`).

## Where the numbers come from

| Input | Source |
|---|---|
| Role bonuses (ME, TE, job cost) | The hull (`HULLS` in `reported_facilities.py`) |
| Rig bonuses and tier | The scanned rigs, through `structures.capabilities.rig_bonuses`, so the structure cards and the planner show the same numbers |
| Security band | `EveSolarSystem.security_status` (missing: lowsec) |
| Facility tax | `EveLocation.industry_facility_tax` (empty: 0.75%) |
| Reprocessing tax | `EveLocation.reprocessing_tax` (empty: 2.5%) |
| Faction warfare cost bonus | `IndustrySystemCostBonus` per system (none: 0%) |
| Cost indices | ESI, cached in `IndustrySystemCostIndex` (unchanged) |

Managers edit the taxes in the Django admin under the location's **Industry planner** section, and the FW bonus under **Industry system cost bonuses**. The migrations keep today's values: −50% in Amamake, Huola, Gukarla and Resbroko, and the EveGuru taxes (1% and 3%) on the Auner "Guru" structures.

## Which structure runs a job

Each job class (ships, components, modules, reactions, science) runs in the structure in the system that does it best: highest combined ME, then TE, then job-cost bonus, then lowest tax. A structure runs the jobs its scanned services allow. A scan without services, or no scan, falls back to what the hull is for (engineering complex: manufacturing and science; refinery: reactions and reprocessing) and what its rigs speed up.

Reprocessing uses the refinery with the best base yield: `(50 + Rm) × (1 + Sec) × (1 + Sm)`. Rm comes from a Reprocessing Monitor or an Asteroid Ore Grading Processor (T1 1, T2 3), Sec from the security band (only with a rig), and Sm from the hull (Tatara 5.5%, Athanor 2%).

Known simplifications:
- The planner has one ship class, so a Capital Ship Manufacturing rig counts for every ship build, as it did for the Hydra Azbels.
- Thukker component rigs are costed with their normal material bonus, not the larger capital-part one.
- One reactor rig counts for every reaction, whichever family it is for.

## What pilots see

The facility card lists the scanned structures by their real names, links each one to its location page, and shows when its fit was scanned. A structure with no scan says it is costed without rig bonuses. The refine yield tooltip names the rig and structure the yield comes from (for example "L Reprocessing Monitor I — Huola - Hydra Reactor and Refinery").

Scans are pasted by pilots on the location page (`POST /api/structures/locations/{id}/fitting`). The planner reads the latest one; there is no ESI fitting sync.
