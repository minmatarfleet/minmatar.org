# Mining leaderboard and monthly goal

The Mining group's (`supply.mining`) Activity tab shows one calendar month in EVE time: the tribe goal, the
viewer's own progress, the next mining fleet and top lists. No other group has it. Design:
[boards](../design/mining-leaderboard/README.md).

## What is counted

| Part | Source |
| --- | --- |
| Tribe goal, Ore mined | m³ from the EVE mining ledger of active members' added characters |
| Sold to buyback | Ore m³ on finished buyback contracts. No ISK |
| Fleets led, joined | Group fleets that have started and weren't cancelled |
| Most improved | m³ gained against the same days of the month before; needs mining in both |
| First fleet | Pilots whose first group fleet was this month |

The ledger needs the Industry token and reaches the site up to a day late. A pilot without mining access sees a dash and a grant button, never zero, and is left out of the mining lists.
Past months are worked out from today's members, so last month's total can move as people join or leave.

## Who sees what

- Everyone: the goal and the tribe's total.
- Members: their own figures and place.
- People who may see the group's roster: the names and lists, and the next open fleet.
- Members only: the Sold to buyback list and members-only fleets. Outside the group, per-pilot buyback figures
  stay with corporation CEOs, directors and superusers.
- Fleets led and First fleet also count members-only fleets, so roster viewers outside the group see those
  numbers and dates, without the fleets themselves.

## The goal

`tribes.tasks.propose_mining_goals` runs daily at 17:10 EVE. Seven days before a month it proposes a goal: the
middle of the three months before (the running one scaled to its full length) plus 5%, to the nearest 5M m³.
It needs two finished months with mining. A current month with no goal is proposed too, so chiefs may get a
message for it on the first run after a deploy. The tribe chief and group chiefs (the interim chief when there are none) get a `tribes.goal_proposed`
message and confirm or change the number in the group's Settings, **Monthly goal**, which they can do at any
time for this month and the next. With no answer the proposal is the goal from the 1st. Changes are in the
group's change log.

## How it stays current

Figures are computed in Celery and cached for each group and month (`tribes/helpers/mining_month.py`).
`warm_tribe_mining_months` runs at :04 and :34; a page that finds no figures queues them and says they are
being worked out. No request computes them.

API: `GET /api/tribes/{tribe_id}/groups/{group_id}/mining-month?month=YYYY-MM` and, for chiefs,
`GET`/`PUT /api/tribes/groups/{group_id}/mining-goal`.
