# What can be undone, and how

The `task-handoff` skill (`.claude/skills/task-handoff/SKILL.md`) uses this page to decide when an agent can act on its own and when a person has to approve, act, or be walked through a task. It is also a quick reference for people: before doing something to production, find it here and see what undoing it would take.

The test for each action is: **if this goes wrong, who can put it back, how long does it take, and does anything stay wrong in the meantime?** The backups ([backups.md](backups.md)) set the limit for everything stored in the database. Anything that leaves the database (a Discord message, a role change, a DM, a kick) is outside the backups, and restoring the database doesn't undo it.

## Tiers

| Tier | Meaning | Who decides |
| --- | --- | --- |
| **0 Read** | Changes nothing anywhere | The agent |
| **1 Undo in minutes** | The agent (or anyone) can put it back quickly with no lasting effect | The agent |
| **2 Undo by re-sync** | A documented sync, re-run or revert puts it back; something may be wrong for a while | The agent, when the blast radius is small and a dry run showed what changes; otherwise a person |
| **3 Undo only by restore** | Only a point-in-time restore by a key holder puts it back: hours of work, an isolated instance, an export | A person approves the exact command first |
| **4 Can't be undone** | Nothing puts it back | A person approves, or does it themselves |

When an action is in two tiers (a database change that also changes Discord roles), it is in the higher one.

## Map

| Action | Tier | How it is undone | Notes |
| --- | --- | --- | --- |
| Reading production: `production_readonly`, Metabase, Sentry, the agent's Discord, ESI and Reddit reads | 0 | | Data about pilots stays private to the alliance: use it for the task, don't post it |
| A `manage.py` command's `--dry-run`, `celery_queues status`, `cron_monitors` without `--disable` | 0 | | |
| A branch, a commit, a push to an agent branch, or a pull request | 1 | Close it, delete the branch | CI and the agent hooks gate it |
| A comment on a pull request or issue | 1 | Edit or delete it | Public repository: no pilot data, no exploit details |
| Merging to `main` | 2 | A revert pull request, which deploys again | Merging deploys production ([deploys.md](../architecture/deploys.md)), and migrations run before the new containers start. An agent admin squash-merges a pull request the `product-owner-review` skill finds `ready`, once CI is green; a person merges anything else, and any pull request whose migration drops or rewrites data |
| A migration that adds a table or column | 2 | A later migration | Old code keeps running against it during the deploy |
| A migration that drops or rewrites data (drop a column or table, a data migration that updates or deletes) | 3 | Restore the affected tables from backup | Two releases for a drop ([deploys.md](../architecture/deploys.md)) |
| Enqueueing an idempotent Celery task (`.delay()`), re-running a sync | 2 | Runs again, or the next scheduled run corrects it | Deduped: a second `.delay()` of the same call is rejected |
| Clearing a cache key, Redis data | 2 | Rebuilt on the next read or task | Redis is not backed up. Queued tasks in it are lost with it |
| A production write through the app's own flow (admin, a documented management command), a few rows | 2 or 3 | Undo through the same flow, or from rows exported before the change; otherwise a restore | Export the rows first (see below) and it is tier 2 |
| A production write outside the app's flow (`shell -c` with `.update()`, `.delete()`, raw SQL), or many rows | 3 | Point-in-time restore of the affected tables | [restore-runbook.md](restore-runbook.md), "Recover a dropped table" |
| Adding or removing someone from an `auth.Group` | 2 | Add or remove them again | Changes their Discord role at once ([discord-groups.md](../auth/discord-groups.md)): channel visibility and ping access change for real, and a restore of the database doesn't change Discord back |
| A Discord role change for many people (tribe, corporation, alliance groups) | 4 | | While it's wrong, people see channels or receive pings they shouldn't: an OPSEC leak can't be taken back |
| Removing someone from a corporation Discord (guild access) | 4 | They need a new invite | The hourly pass has a grace period and a brake ([`guild_access.py`](../../backend/discord/guild_access.py)) |
| Creating a Discord channel or role with a superuser's assistant | 1 | A person deletes it on Discord | The assistant has no tool that deletes ([agent-discord-access.md](../auth/agent-discord-access.md#channels-and-roles)) |
| Editing a Discord channel or role with a superuser's assistant | 1 | Set the old values again: the answer and Discord's audit log have them | |
| Letting a role or member see a Discord channel | 4 | Take it away again; what they read stays read | The person agrees to who gets in first |
| An agent message or reaction in a #help ticket thread | 1 | A moderator deletes it | The agent has no edit or delete tool |
| An agent message in any other channel the agent may post in | 4 | A moderator can delete it, but people have read it and may have been notified | Never `@everyone`, `@here` or roles (the endpoint refuses) |
| A DM to a pilot (`send_direct_message`), a notification (`notify_user`) | 4 | | Every DM already asks a person in the session |
| A Discord thread the agent opens (`create_thread`) or adds people to (`add_thread_members`) | 4 | A moderator can delete it, but the people added were notified and may have read it | Every call asks a person in the session; a `send_message` ping in a private thread, which can also add someone, doesn't |
| Closing a #help ticket | 2 | Reopen the thread | Posts a closing notice that stays |
| Approving a member's video (upload to YouTube as private) | 2 | Discard on the approvals page deletes the private video | Nobody outside sees it until Make public |
| Making a video public, or approving screenshots (posts to Instagram) | 4 | Delete the post on the platform; people have seen it and Discord announced it | A superuser presses the button on `/media/approvals/`; agents have no approve or publish tool ([media/README.md](../media/README.md)) |
| Denying or discarding a submission | 4 | | The files are deleted at once and the submitter gets a DM |
| Unlinking YouTube or Instagram on `/media/setup/` | 2 | Connect again | Posting stops until then |
| Revoking an agent key, rotating a credential | 2 | Issue a new one | Whatever used the old one stops at once |
| Affiliations: a standing, a saved record, ending an agreement, a decision on a recommendation or a rejected link | 1 | Set the old value again: `AgentChange` keeps it for an assistant's change. A recommendation can be undone for a day, and the intel team can confirm a rejected link. An ended agreement is added again | Showing a record to more pilots is 4: a leak can't be taken back |
| A tribe group's Discord channel, for its pings and posts | 1 | A superuser links the old channel again on the group's Discord settings; posts already sent stay where they went | `AgentChange` keeps the old channel |
| Fleets: scheduling, editing or copying one, its ships and co-FCs, sorting its fights, a battle report, with an assistant | 1 | Set the old value again: `AgentChange` keeps it. A fleet scheduled by mistake is cancelled on the site | Nobody is pinged, and assistants can't start a fleet. Pilots who signed up aren't told when a time changes |
| Fleets: a pre-ping, invites, a reminder, an after action report or a cancellation, asked for with an assistant | 4 | | Discord messages can't be taken back, so nothing goes out until the pilot approves the exact text on the site |
| Outside fleet calendars, asked for with an assistant | 1 | Turn it off again, or set the old value from `AgentChange` | A Fleet Commanders chief approves it first |
| Structure timers, structure reports, a structure's condition or target mark | 1 | A timer is corrected or deleted on the timer board; a report, condition or target is saved again with the old value | `AgentChange` keeps the old value for an assistant's change |
| Places to dock: details, who docks, uses, fees, retiring | 1 | Set the old value again. A retired place comes back when it is suggested and approved again. Freight routes that closed with it are opened again one by one | `AgentChange` keeps the routes that were open. Who sees a listed place is changed on the site only. Approving a suggested structure shows it to who the pilot chose, which the preview says; #3850 lets a Freighters chief's assistant do that right away |
| Shared scans, scouting requests and the intel team's records | 1 | Set the old value again, or ask again. A shared scan ages out | Confirming a link deletes the site's other guesses about the group, so a Diplomacy chief approves it |
| A campaign's name, dates, plan, order and week targets | 1 | Set the old value again. A retired system comes back with its history | `AgentChange` keeps the old value. Removing a structure or a doctrine is done on the site only |
| A campaign's status, who sees it, its coordinators and role members | 2 | Change the status back, show it again on the site, or invite them again. A removed coordinator's Discord servers must be linked again, and closing a campaign doesn't undo the awards | Superusers approve it when an assistant asks |
| Market hubs: the fits a hub tracks, on contract or on the market | 1 | Undo under Admin, Changes, or track them again: each fit has its own line | An assistant's call can hold 50 fits, and `AgentChange` keeps what was tracked before |
| Industry: a pilot takes a job on an order | 3 | The site can't hand a job back: someone with database access does | An assistant says so before it takes one |
| Industry: offers of materials, blueprints or LP, build plans, pasted stock, fitting buy orders, delivery locations | 1 | Set the old values again: `AgentChange` keeps them for an assistant's change | Finishing or deleting a plan or an order is for people on the site |
| Placing an industry, buyback or LP order | 1 | The pilot cancels or withdraws it, until someone works on it or pays | An assistant only fills it in: the pilot approves it on the site ([assistant-actions.md](../architecture/assistant-actions.md#one-off-actions)) |
| Cancelling an industry order, or a message to a refiner | 4 | A new order doesn't bring back who took work; a message can't be unsent | The pilot approves each on the site when an assistant asks |
| Guides, certificates and creators' items: text, guide list, featured or hidden | 1 | Undo under Admin, Changes | |
| A help ticket a pilot's assistant opens | 2 | Close it; the team was already pinged | One a minute for each pilot |
| A class with a mentor: asked, booked, moved, cancelled, passed on | 2 | Ask or book again; the other pilot was already messaged | An answer about how a class went can't be changed |
| Finishing a project | 3 | Its open tasks close, and nothing on the site opens either again. Django admin can; `AgentChange` keeps which tasks | The preview says so, and counts the tasks |
| Affiliations: setting a main alliance or confirming a likely link | 3 | Only a restore brings back the other guesses it deleted | People on the site; assistants have no action for it |
| Anything that moves ISK or items, changes a price, a buyback or freight quote, a payout | 4 | | Pilots act on it in game. A price a pilot's assistant asks for (freight, buyback, LP, SRP amounts) waits for the area's chief or a superuser ([assistant-actions.md](../architecture/assistant-actions.md)) |
| Anything in game (contracts, mail, fleet invites, standings) | 4 | | ESI writes have no agent tool: always a person |
| Restoring backups, the restore drill, backup keys | 3 | | Key holders only; the agent never holds the restore credential or the private key |
| Data older than the backup retention window, Mumble changes since the last nightly backup | 4 | | Not recoverable from backups |

## Making a tier 3 change safer

Before a production write that only a restore could undo:

1. **Dry run first**, and read what it would change: the rows, the count.
2. **Check the backups are healthy**: the nightly backup and binary-log shipping monitors in Sentry show a recent good check-in. If either has missed a run, stop: the restore that would undo this may not exist.
3. **Export what will change**, read-only, before changing it (`production_readonly`, or `dumpdata` for those rows). Putting a few rows back from an export takes minutes; a restore takes hours.
4. **Write down the time** (UTC, and the database server's time) just before running it. That is the restore target if it goes wrong.
5. Run it, then read the rows back and compare with what the dry run said.
