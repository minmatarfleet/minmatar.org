# Structure hitlist, and what is left of intel tasks

FCs ask Recon to scout on the fleet itself since December 2026: [../fleets/scouting.md](../fleets/scouting.md). The page Intel > Tasks is gone and `/intel/tasks/` leads to the fleets.

The old tasks' tables, API (`/api/intel/tasks`), the `task_id` that structure reports, timers and scans accept, the 15-minute lapse run and the group's **Post intel tasks** switch are still in the backend and nothing on the website uses them. They go in the next pull request for #3871.

## Structure hitlist and condition

Both are on **Universe > Structures**. Only Recon (`intel.tasks`), fleet commanders (`intel.tasks.manage`) and Strategic FCs (`fleets.manage_any`) get them, and only for structures they can see.

- **Target**: fleet commanders and Strategic FCs mark and unmark it, with an optional note. A target near a fleet is offered to its FC as something to [scout](../fleets/scouting.md).
- **Condition**: all of them record reinforced, low power or abandoned, with who and when. "Nothing unusual" clears it. It is separate from the ESI state; the Reinforced filter includes both.
