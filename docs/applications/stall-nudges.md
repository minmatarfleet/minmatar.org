# Application stall nudges

Corporation applications get a Discord forum thread in #applications (`backend/applications/discord.py`). An hourly task (`nudge_stalled_applications_task` in `backend/applications/tasks.py`, logic in `backend/applications/nudges.py`) checks every pending application that has a thread. When one side has gone quiet, it posts one nudge **in that thread**. Nothing goes to other channels or DMs, and the bot never closes, accepts or rejects an application (#3446).

## Whose turn it is

The task reads the thread's last 100 messages and takes the newest one a person typed (bot messages, joins, pins and other system messages don't count). If the applicant posted it, the thread is waiting on recruiters; if anyone else did, it is waiting on the applicant. With no such message since the application, it is waiting on recruiters, who haven't replied yet.

The quiet stretch starts at `quiet_since`: the later of that message, the application (or its latest transfer, `EveCorporationApplication.transferred_at`) and the end of a pause.

| Waiting on | After | Bot posts | Step |
| --- | --- | --- | --- |
| Recruiters, no reply yet | 24h quiet | Pings the corp's recruiter role: no reply yet | `recruiters` |
| Recruiters, mid-conversation | 48h quiet | Pings the recruiter role | `recruiters` |
| Recruiters, still nothing | 48h after that nudge | Pings the recruiter role again with how long the applicant has waited | `recruiters_again` |
| Applicant | 48h quiet | Pings the applicant: recruiters are waiting on them | `applicant` |
| Applicant, still nothing | 5 days after that nudge | Pings the recruiter role: the application can be closed | `closable` |

Each message sets `allowed_mentions` so it pings only the one role or user it names. When the corporation has no recruiter role linked (an `EveCorporationGroup` of type recruiter with a Discord role), the recruiter steps post without a ping.

## Never twice for the same stall

Every nudge is an `ApplicationNudge` row (application, step, `quiet_since`), unique per application, step and stretch. The task claims the row before posting, so a repeated, overlapping or retried run fails the constraint instead of pinging again. A message from a person starts a new stretch, and the steps start over. The row stays when the post fails: Discord may have accepted a post that timed out, and losing one nudge is better than pinging twice.

## What is skipped

- Applications that aren't pending, or have no thread.
- Applicants who already joined the corporation in game (`pending_applications_of_members` in `backend/applications/joined.py`). `accept_applications_of_members_task` accepts them at :15 and :45; the nudge task runs at :25.
- Locked threads (closed by a decision or by hand). An archived but unlocked thread is still nudged: Discord auto-archives quiet forum posts, and posting reopens it. To stop nudges on a thread by hand, lock it or pause it; archiving alone doesn't.
- Threads Discord answers 403 or 404 for (deleted, or the bot lost access): logged as a warning, one read an hour until the application is decided.
- Applicants with no linked Discord account.
- Paused applications.

## Pausing

`nudges_paused_until` is set on the application in the Django admin, so staff (the People Team) set it when a recruiter asks; there is no site button yet. Use it for example while an applicant leaves their current corporation. No nudges are posted until then. When it passes, the quiet clock restarts from that moment, so nobody is pinged at once for the time the pause covered.

## Transfers

The transfer endpoint sets `transferred_at`. Until someone other than the applicant posts after it, the receiving corporation hasn't replied, so its recruiters get the 24-hour "no reply yet" nudge.

## Cost

About 15 open threads (Dec 2026), two Discord reads each per run (`get_channel`, `get_messages`): about 30 reads and at most 15 posts an hour, on the `community` queue. The first run after the feature deploys nudges every thread already past a threshold at once (at most one post per thread). See [external-limits.md](../architecture/external-limits.md#discord).
