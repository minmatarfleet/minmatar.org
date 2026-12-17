# Intel tasks

Fleet commanders ask for scouting, Recon (the `intel.scouts` group in the Support tribe, once Intel's Scouts) is told in Discord, and a scout takes the task and delivers what they found on **Intel > Tasks** (`/intel/tasks`). The code is `backend/intel/services/tasks.py`, `backend/intel/endpoints/tasks/` and `frontend/app/src/pages/partials/intel_tasks_component.astro`.

## Flow

1. **Create.** Scan a system, check a structure, or other; normal or urgent; instructions optional. Several systems, or a whole constellation, make one task per system.
2. **Take.** One scout holds a task at a time. **Hand back** reopens it.
3. **Deliver** any number of things: a structure report, "still there" (when the task names a structure), a timer, a d-scan or Local, or a note.
4. **Done** asks to confirm and needs at least one delivery by that scout. "Found nothing" is a note.

A manager (see Access) can cancel any open or taken task (**Remove task**). One request names up to 50 systems.

Reports, timers and scans are saved in their usual places; the task only links to them. They are linked only while the scout's claim is live, and are saved either way. When the task doesn't take a structure report, "still there", condition, timer or scan, the API answers `task_linked: false` and the page says it wasn't attached (a d-scan also shows its link).

A report, "still there" or condition must also fit the task:

| Task | Takes |
| --- | --- |
| Check structure | that structure, and only from a scout who can see it |
| Scan system | a structure in that system |
| Other | any structure |

For a hidden structure the task takes none of them, so the answer can't show whether a report matched it. The scout delivers a note instead. A report reaches an existing structure the scout can see only when they pick it in the dialog. A task also lets a scout without the timers feature add a timer, for the task's system only and never on a campaign.

A timer that is already on the board is not added again. The API answers 409 (with `timer: null` to a scout who may not see the timer board) and links the existing timer to the scout's task, so it still counts as their delivery (`task_linked`). Sending it again adds nothing.

## Timers

| Limit | What happens |
| --- | --- |
| 24 hours after the take or the newest delivery, whichever is later | the claim lapses and the task reopens |
| 7 days after creation | the task expires, taken or not |

`intel.tasks.lapse_intel_tasks` applies both every 15 minutes. Delivering and Done also refuse a claim that has run out. The board keeps done tasks for 7 days. It shows when an open task expires and when a claim lapses.

## Access

| Who | May |
| --- | --- |
| `intel.tasks` (by default, members of `intel.scouts`) | see, take and deliver |
| `intel.tasks.manage` (by default, members of `pulse.fleet-commanders`) and `fleets.manage_any` (Strategic FCs) | all of that, plus create, cancel and mark targets |
| Strategic FCs and the chief of the tribe that holds `intel.scouts` (Support) | see tasks done per scout this month |

Delivering a structure, "still there" or a scan also needs the usual right (`structures.view`, `intel.report`). Superusers may do everything.

A task's structure, and delivered structures, are named only to pilots who can already see them. Others see "a structure". A delivered timer shows its name, type, state and time only to pilots who can see its structure (or, with no structure, who have the timer board), and never to the scout who delivered it. A scout sees their own wording for what they reported. So a fleet commander may need structure visibility to read results.

## Discord posts

A new task, or batch of tasks, gets one message when the Scouts group is active, its **post intel tasks** switch is on, and it or its tribe has a Discord channel. Otherwise the tasks are still created and the page says nothing was posted.

- The message has the type, urgency, each system and its status, who asked, and a link. It never names a structure or carries instructions. It lists up to 40 systems.
- Urgent tasks ping the group's Discord role, unless the message is first posted after none of its tasks are open.
- One sync sends at a time: it marks the post (`sending_at`) under a row lock, calls Discord with no lock held, then reads the tasks again before letting go. A sender silent for 5 minutes is taken over by the next sync or the lapse run; if it died during the first post, the batch is never posted, since the message may exist. A failed edit waits for the next status change. The sync runs on the fast queue.
- The same message is edited on take, hand back, done, cancel, lapse and expiry. If someone deletes it, it is not posted again.
- If the first post fails without creating a message (429, 503, no connection), the 15-minute lapse run tries again while the batch has an open task and the post switch is on. After any other failure it is never posted.

## Structure hitlist and condition

Both are on **Universe > Structures** and show on a check-structure task. Only Scouts and task managers get them, and only for structures they can see.

- **Target**: task managers mark and unmark it, with an optional note.
- **Condition**: Scouts and task managers record reinforced, low power or abandoned, with who and when. "Nothing unusual" clears it. It is separate from the ESI state; the Reinforced filter includes both.

## Admin setup

After the first deploy. The deploy itself seeds the Intel tribe and its Scouts group (migration `tribes.0061_intel_tribe`; `tribes.0063_support_tribe` later folds it into Support as Recon) and runs `manage.py sync_pilot_features`.

1. Set the chief of the tribe that holds `intel.scouts` (Support since December 2026). Use the tribe's chief: the scout activity list reads that, not the group's. The chief must also be an approved member of Recon, or they can't open the board and scout activity.
2. Give the Recon group its Discord role and channel.
3. On the group's Settings tab, in the Discord section, turn on **Post intel tasks to this group's channel**.

Pilots then apply to Recon like any other group. Fleet commanders and Strategic FCs need no setup.
